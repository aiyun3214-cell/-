"""n8n 워크플로 '상가 API 수집 · 지표 갱신'(JSON)을 만든다.

 소상공인시장진흥공단 상가(상권)정보 API(공공데이터포털 15012005, 행정동별 상가업소)로 광주 96개 행정동의 점포를 받아
 stores · store_road 를 DB와 비교해 달라진 것만 반영하고(새 점포·바뀐 점포 저장, 사라진 점포 삭제),
 점포에서 상권 지표(metric_* 6개 표)를 다시 계산해 역시 달라진 것만 반영한다. 계산식은 data/compute_metrics.py 와 같다.

실행:  .venv\\Scripts\\python.exe -I -X utf8 tools\\build_n8n_workflows_4.py     →  n8n/상가_API_수집_지표_갱신.json
키와 프로젝트 주소는 JSON에 넣지 않는다(n8n/README_자동화.md).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_n8n_workflows_2 import BASE_PLACEHOLDER, CRED_SUPABASE, OUT_DIR, node, sticky  # noqa: E402
from build_n8n_workflows_3 import link, workflow  # noqa: E402

CRED_DATA_GO_KR = {"httpQueryAuth": {"id": "ssg-data-go-kr", "name": "공공데이터포털 인증키"}}
API_URL = "https://apis.data.go.kr/B553077/api/open/sdsc2/storeListInDong"

JS_P_DBPLAN = r"""
// DB에서 읽을 표와 쪽(1,000행씩) 목록. 프로젝트 주소는 여기 한 곳에서만 고친다.
const base = '__BASE__';
const T = [
  ['dong_population', 'select=adong_code,sigungu_code,adong_name&order=adong_code', 1],
  ['metric_diversity', 'select=adong_code,n_stores&order=adong_code', 1],
  ['stores', 'select=*&order=store_id', 80],
  ['store_road', 'select=*&order=store_id', 80],
  ['metric_store_grid', 'select=*&order=store_id', 80],
  ['metric_grid', 'select=*&order=grid_id', 4],
  ['metric_competition', 'select=*&order=store_id', 28],
  ['metric_comp_summary', 'select=*&order=scope_type,scope_code,sub_code', 2],
  ['metric_diversity_full', 'select=*&order=adong_code', 1],
  ['metric_lq', 'select=*&order=sigungu_code,sub_code', 1],
];
const out = [];
for (const [table, query, pages] of T) for (let p = 0; p < pages; p++) {
  const real = table === 'metric_diversity_full' ? 'metric_diversity' : table;
  out.push({ json: { base, table, page: p, url: `${base}/rest/v1/${real}?${query}&limit=1000&offset=${p * 1000}` } });
}
return out;
"""

JS_P_DBJOIN = r"""
// DB에서 받은 쪽을 표별로 합친다. 쪽이 모자라 일부만 읽었으면 멈춘다(그대로 두면 멀쩡한 점포를 '사라졌다'고 지우게 된다).
// 빈 쪽은 건너뛰고, 쪽 수가 모자랄 때만 오류를 낸다.
const plan = $('DB 읽을 목록 만들기').all();
const D = {}, total = {};
$input.all().forEach((it, i) => {
  const p = plan[i].json, r = it.json;
  // 200 = 전부, 206 = 일부(쪽을 나눠 받을 때 정상), 416 = 이 쪽에는 행이 없음(마지막 쪽 뒤)
  if (r.statusCode === 416) { (D[p.table] = D[p.table] || []); return; }
  if (![200, 206].includes(r.statusCode) || !Array.isArray(r.body)) throw new Error(`${p.table} 읽기 실패(HTTP ${r.statusCode}). 인증 정보와 주소를 확인하세요.`);
  (D[p.table] = D[p.table] || []).push(...r.body);
  const m = /\/(\d+)$/.exec((r.headers && r.headers['content-range']) || '');
  if (m) total[p.table] = Number(m[1]);
});
for (const t of Object.keys(D)) {
  if (total[t] != null && total[t] !== D[t].length) throw new Error(`${t}: DB에 ${total[t]}행이 있는데 ${D[t].length}행만 읽었습니다(읽을 쪽 수가 모자랍니다). 'DB 읽을 목록 만들기'의 쪽 수를 늘리세요.`);
}
const dongs = D.dong_population;
if (!dongs || dongs.length !== 96) throw new Error(`dong_population 이 ${dongs ? dongs.length : 0}행입니다(기대 96).`);
const prev = Object.fromEntries(D.metric_diversity.map((r) => [r.adong_code, r.n_stores]));
const base = plan[0].json.base;
const out = [];
for (const d of dongs) {
  const pages = Math.max(1, Math.ceil(((prev[d.adong_code] || 0) * 1.3) / 1000));   // 점포가 30%까지 늘어도 읽을 만큼
  for (let p = 1; p <= pages; p++) {
    out.push({ json: { base, dong: d.adong_code, page: p,
      url: `__API__?divId=adongCd&key=${d.adong_code}&type=json&numOfRows=1000&pageNo=${p}` } });
  }
}
return out;
"""

JS_P_BUILD = r"""
// ① API 응답을 stores·store_road 행으로 바꾸고 DB와 비교한다. ② 점포에서 지표 6개를 다시 계산하고 DB와 비교한다.
// ③ 달라진 것만 쓰는 요청 목록을 만든다. (이 노드는 아무것도 쓰지 않는다)
const MAX_CHANGE_RATIO = 0.05;   // 점포 수가 이만큼(5%) 넘게 바뀌면 API가 일부만 준 것으로 보고 멈춘다. 일부러 크게 바뀐 달이면 올린다.
const SUBS14 = ['I21201', 'I20101', 'I20107', 'I21006', 'I21007', 'I21001', 'I21104', 'S20701', 'S20702', 'S20703', 'G20405', 'P10603', 'R10307', 'P10501'];
const RADIUS = 300, GRID = 250, LAT_REF = 35.15, M_PER_DEG = 111194.9, DIV_MIN = 300, LOW = 33, HIGH = 67;
const KX = M_PER_DEG * Math.cos((LAT_REF * Math.PI) / 180), KY = M_PER_DEG;

// ── DB 현재 값 ──
const dbPlan = $('DB 읽을 목록 만들기').all();
const dbRes = $('DB 읽기').all();
const DB = {};
dbRes.forEach((it, i) => { (DB[dbPlan[i].json.table] = DB[dbPlan[i].json.table] || []).push(...(Array.isArray(it.json.body) ? it.json.body : [])); });
const base = dbPlan[0].json.base;

// ── API 응답 ──
const apiPlan = $('상가 API 요청 목록 만들기').all();
const apiRes = $input.all();
let stdrYm = null; const apiItems = {}, apiTotal = {};
apiRes.forEach((it, i) => {
  const p = apiPlan[i].json, r = it.json;
  const body = r.body && (typeof r.body === 'string' ? JSON.parse(r.body) : r.body);
  const h = body && body.header;
  if (!h || (h.resultCode !== '00' && h.resultCode !== '03')) throw new Error(`상가 API 오류(동 ${p.dong}, ${p.page}쪽): ${JSON.stringify(h || r.body).slice(0, 200)}`);
  if (stdrYm && h.stdrYm && h.stdrYm !== stdrYm) throw new Error(`기준월이 쪽마다 다릅니다(${stdrYm} / ${h.stdrYm}). 갱신 도중에 API 자료가 바뀐 것 같습니다. 다시 실행하세요.`);
  stdrYm = stdrYm || h.stdrYm;
  if (p.page === 1) apiTotal[p.dong] = body.body.totalCount;
  (apiItems[p.dong] = apiItems[p.dong] || []).push(...((body.body && body.body.items) || []));
});
for (const [dong, n] of Object.entries(apiTotal)) {
  if ((apiItems[dong] || []).length !== n) throw new Error(`동 ${dong}: API 전체 ${n}건인데 ${(apiItems[dong] || []).length}건만 받았습니다(쪽 수 부족 또는 응답 누락).`);
}
if (!/^\d{6}$/.test(stdrYm || '')) throw new Error('API 기준월(stdrYm)을 읽지 못했습니다.');
const baseMonth = `${stdrYm.slice(0, 4)}-${stdrYm.slice(4, 6)}`;

// ── API → 행 ──
const road = (adr) => { const t = String(adr || '').split(/\s+/).filter(Boolean); return t.length >= 4 ? t[2] : (t.length ? t[t.length - 1] : null); };
const nz = (s) => (s == null || s === '' ? null : s);
const seen = new Set(); const stores = [], roads = [];
for (const items of Object.values(apiItems)) for (const i of items) {
  if (seen.has(i.bizesId)) continue; seen.add(i.bizesId);
  stores.push({ store_id: i.bizesId, region: '광주', sigungu_code: i.signguCd, sigungu_name: i.signguNm, adong_code: i.adongCd, adong_name: i.adongNm,
    large_code: i.indsLclsCd, large_name: i.indsLclsNm, mid_code: i.indsMclsCd, mid_name: i.indsMclsNm,
    sub_code: i.indsSclsCd, sub_name: String(i.indsSclsNm || '').replace(/,/g, ';'),     // DB의 CSV 값은 쉼표 대신 ';'
    name: String(i.bizesNm || '').replace(/,/g, ';'), branch: nz(String(i.brchNm || '').replace(/,/g, ';')), lat: Number(i.lat), lon: Number(i.lon) });
  roads.push({ store_id: i.bizesId, road: road(i.rdnmAdr) });
}
// 길이·좌표 점검(DB 칸 크기)
const LIM = { store_id: 30, region: 10, sigungu_code: 5, sigungu_name: 20, adong_code: 10, adong_name: 30, large_code: 4, large_name: 20, mid_code: 6, mid_name: 40, sub_code: 8, sub_name: 60, name: 200, branch: 100 };
for (const s of stores) {
  for (const [k, n] of Object.entries(LIM)) if (s[k] != null && String(s[k]).length > n) throw new Error(`${s.store_id} ${k} 가 ${n}자를 넘습니다: ${String(s[k]).slice(0, 40)}`);
  if (!isFinite(s.lat) || !isFinite(s.lon) || s.lat < 33 || s.lat > 36.5 || s.lon < 125.5 || s.lon > 128) throw new Error(`${s.store_id} 좌표가 이상합니다(${s.lat}, ${s.lon}).`);
}
const dbStores = new Map(DB.stores.map((r) => [r.store_id, r]));
if (Math.abs(stores.length - dbStores.size) / dbStores.size > MAX_CHANGE_RATIO) {
  throw new Error(`점포 수가 ${dbStores.size} → ${stores.length}(${(100 * (stores.length - dbStores.size) / dbStores.size).toFixed(1)}%)로 5%를 넘게 바뀌었습니다. API가 일부만 준 것이 아닌지 확인하세요(맞다면 MAX_CHANGE_RATIO 를 올리세요).`);
}

// ── 비교 도구 ──
const same = (a, b) => (a == null || a === '' ? b == null || b === '' : typeof a === 'number' && typeof b === 'number' ? Math.abs(a - b) <= 1e-9 * Math.max(1, Math.abs(a)) : a === b);
function diff(newRows, dbRows, keyOf, cols) {
  const old = new Map(dbRows.map((r) => [keyOf(r), r]));
  const up = [], keys = new Set();
  for (const r of newRows) {
    const k = keyOf(r); keys.add(k);
    const o = old.get(k);
    if (!o) { up.push({ r, kind: 'new' }); continue; }
    if (cols.some((c) => !same(r[c], o[c]))) up.push({ r, kind: 'changed' });
  }
  const gone = dbRows.filter((r) => !keys.has(keyOf(r)));
  return { up, gone };
}

// ── stores · store_road ──
const SCOLS = ['region', 'sigungu_code', 'sigungu_name', 'adong_code', 'adong_name', 'large_code', 'large_name', 'mid_code', 'mid_name', 'sub_code', 'sub_name', 'name', 'branch', 'lat', 'lon'];
for (const s of stores) {          // API는 개인 이름 상호를 '***'로 가린다. 이미 있는 점포는 DB의 이름을 지키고, 새 점포는 가린 이름 그대로 넣는다.
  const o = dbStores.get(s.store_id);
  if (o && s.name.includes('***')) s.name = o.name;
}
const dS = diff(stores, DB.stores, (r) => r.store_id, SCOLS);
const dR = diff(roads, DB.store_road, (r) => r.store_id, ['road']);

// ── 지표 계산 (data/compute_metrics.py 와 같은 식) ──
const xy = (s) => [s.lon * KX, s.lat * KY];
const grids = {}; const storeGrid = [];
for (const s of stores) {
  const [x, y] = xy(s);
  const gx = Math.floor(x / GRID), gy = Math.floor(y / GRID), gid = `${gx}_${gy}`;
  storeGrid.push({ store_id: s.store_id, grid_id: gid });
  const g = (grids[gid] = grids[gid] || { gx, gy, c: {} });
  g.c[s.adong_code] = (g.c[s.adong_code] || 0) + 1;
}
const gridRows = Object.entries(grids).map(([gid, g]) => {
  const modal = Object.entries(g.c).sort((a, b) => (b[1] - a[1]) || (a[0] < b[0] ? -1 : 1))[0][0];
  return { grid_id: gid, center_lat: Math.round(((g.gy + 0.5) * GRID / KY) * 1e6) / 1e6, center_lon: Math.round(((g.gx + 0.5) * GRID / KX) * 1e6) / 1e6, adong_code: modal };
});
const comp = [];
for (const code of SUBS14) {
  const sub = stores.filter((s) => s.sub_code === code);
  if (!sub.length) continue;
  const pts = sub.map(xy), cell = new Map();
  pts.forEach(([x, y], i) => { const k = `${Math.floor(x / RADIUS)},${Math.floor(y / RADIUS)}`; (cell.get(k) || cell.set(k, []).get(k)).push(i); });
  const r2 = RADIUS * RADIUS;
  pts.forEach(([x, y], i) => {
    const cx = Math.floor(x / RADIUS), cy = Math.floor(y / RADIUS);
    let n = -1;
    for (let dx = -1; dx <= 1; dx++) for (let dy = -1; dy <= 1; dy++) for (const j of (cell.get(`${cx + dx},${cy + dy}`) || [])) {
      const ddx = pts[j][0] - x, ddy = pts[j][1] - y;
      if (ddx * ddx + ddy * ddy <= r2) n++;
    }
    comp.push({ store_id: sub[i].store_id, sub_code: code, neighbors: n });
  });
}
const median = (v) => { const a = v.slice().sort((p, q) => p - q), n = a.length; return n % 2 ? a[(n - 1) / 2] : (a[n / 2 - 1] + a[n / 2]) / 2; };
const pctLinear = (v, q) => { const a = v.slice().sort((p, r) => p - r), k = (a.length - 1) * q / 100, f = Math.floor(k), c = Math.min(f + 1, a.length - 1); return a[f] + (a[c] - a[f]) * (k - f); };
const pool = comp.map((c) => c.neighbors).sort((a, b) => a - b), npool = pool.length;
const lower = (a, x) => { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] < x) lo = m + 1; else hi = m; } return lo; };
const upper = (a, x) => { let lo = 0, hi = a.length; while (lo < hi) { const m = (lo + hi) >> 1; if (a[m] <= x) lo = m + 1; else hi = m; } return lo; };
const info = new Map(stores.map((s) => [s.store_id, [s.sigungu_code, s.adong_code]]));
const bySub = {};
for (const c of comp) {
  const [gu, dong] = info.get(c.store_id);
  const d = (bySub[c.sub_code] = bySub[c.sub_code] || {});
  for (const k of [`city|GJ`, `gu|${gu}`, `dong|${dong}`]) (d[k] = d[k] || []).push(c.neighbors);
}
const r1 = (x) => Math.round(x * 10) / 10;
const summary = [];
for (const sub of Object.keys(bySub).sort()) for (const [k, v] of Object.entries(bySub[sub])) {
  const [stype, scode] = k.split('|');
  const med = median(v), pct = r1((lower(pool, med) + upper(pool, med)) * (50 / npool));
  summary.push({ scope_type: stype, scope_code: scode, sub_code: sub, n_stores: v.length, median: med, mean: v.reduce((a, b) => a + b, 0) / v.length,
    p90: pctLinear(v, 90), share_ge5: v.filter((x) => x >= 5).length / v.length, share_zero: v.filter((x) => x === 0).length / v.length,
    percentile: pct, grade: pct < LOW ? '낮음' : pct >= HIGH ? '높음' : '보통' });
}
const dm = {};
for (const s of stores) (dm[s.adong_code] = dm[s.adong_code] || []).push(s.mid_code);
const divRows = Object.entries(dm).map(([dong, mids]) => {
  const c = {}; for (const m of mids) c[m] = (c[m] || 0) + 1;
  const n = mids.length; let ent = 0; for (const k of Object.values(c)) ent -= (k / n) * Math.log(k / n);
  return { adong_code: dong, n_stores: n, n_mid: Object.keys(c).length, entropy: ent, rank_city: null };
});
const elig = divRows.filter((r) => r.n_stores >= DIV_MIN);
for (const r of elig) r.rank_city = 1 + elig.filter((o) => o.entropy > r.entropy).length;
for (const r of divRows) r.entropy = Math.round(r.entropy * 1e4) / 1e4;
divRows.sort((a, b) => (a.adong_code < b.adong_code ? -1 : 1));
const guTot = {}, subTot = {}, cnt = {};
for (const s of stores) { guTot[s.sigungu_code] = (guTot[s.sigungu_code] || 0) + 1; subTot[s.sub_code] = (subTot[s.sub_code] || 0) + 1;
  if (SUBS14.includes(s.sub_code)) cnt[`${s.sigungu_code}|${s.sub_code}`] = (cnt[`${s.sigungu_code}|${s.sub_code}`] || 0) + 1; }
const lqRows = Object.entries(cnt).sort().map(([k, n]) => { const [g, c] = k.split('|'); return { sigungu_code: g, sub_code: c, lq: Math.round(((n / guTot[g]) / (subTot[c] / stores.length)) * 1e4) / 1e4 }; });

const dSG = diff(storeGrid, DB.metric_store_grid, (r) => r.store_id, ['grid_id']);
const dG = diff(gridRows, DB.metric_grid, (r) => r.grid_id, ['center_lat', 'center_lon', 'adong_code']);
const dC = diff(comp, DB.metric_competition, (r) => r.store_id, ['sub_code', 'neighbors']);
const dCS = diff(summary, DB.metric_comp_summary, (r) => `${r.scope_type}|${r.scope_code}|${r.sub_code}`, ['n_stores', 'median', 'mean', 'p90', 'share_ge5', 'share_zero', 'percentile', 'grade']);
const dD = diff(divRows, DB.metric_diversity_full, (r) => r.adong_code, ['n_stores', 'n_mid', 'entropy', 'rank_city']);
const dL = diff(lqRows, DB.metric_lq, (r) => `${r.sigungu_code}|${r.sub_code}`, ['lq']);

// ── 쓰기 요청 목록 ──
const ops = [];
const post = (table, conflict, rows, note) => { for (let i = 0; i < rows.length; i += 1000) ops.push({ base, op: 'POST', table, url: `${base}/rest/v1/${table}?on_conflict=${conflict}`, rows: rows.slice(i, i + 1000), note }); };
const delIn = (table, col, keys) => { for (let i = 0; i < keys.length; i += 100) ops.push({ base, op: 'DELETE', table, url: `${base}/rest/v1/${table}?${col}=in.(${keys.slice(i, i + 100).join(',')})`, rows: null, note: '삭제' }); };
const delEach = (table, goneRows, cols) => { for (const r of goneRows) ops.push({ base, op: 'DELETE', table, url: `${base}/rest/v1/${table}?${cols.map((c) => `${c}=eq.${encodeURIComponent(r[c])}`).join('&')}`, rows: null, note: '삭제' }); };
post('stores', 'store_id', dS.up.map((x) => x.r), '점포');
post('store_road', 'store_id', dR.up.map((x) => x.r), '도로명');
post('metric_grid', 'grid_id', dG.up.map((x) => x.r), '격자');
post('metric_store_grid', 'store_id', dSG.up.map((x) => x.r), '점포 격자');
post('metric_competition', 'store_id', dC.up.map((x) => x.r), '점포별 경쟁');
post('metric_comp_summary', 'scope_type,scope_code,sub_code', dCS.up.map((x) => x.r), '경쟁 요약');
post('metric_diversity', 'adong_code', dD.up.map((x) => x.r), '다양성');
post('metric_lq', 'sigungu_code,sub_code', dL.up.map((x) => x.r), '입지계수');
delIn('metric_store_grid', 'store_id', dSG.gone.map((r) => r.store_id));
delIn('metric_competition', 'store_id', dC.gone.map((r) => r.store_id));
delIn('store_road', 'store_id', dR.gone.map((r) => r.store_id));
delIn('stores', 'store_id', dS.gone.map((r) => r.store_id));
delIn('metric_grid', 'grid_id', dG.gone.map((r) => r.grid_id));
if (dCS.gone.length > 300 || dL.gone.length > 300) throw new Error('지표 요약에서 사라진 행이 너무 많습니다. 계산을 확인하세요.');
delEach('metric_comp_summary', dCS.gone, ['scope_type', 'scope_code', 'sub_code']);
delEach('metric_diversity', dD.gone, ['adong_code']);
delEach('metric_lq', dL.gone, ['sigungu_code', 'sub_code']);
const now = new Date().toISOString().slice(0, 19);
const meta = [{ key: 'base_month', value: baseMonth }, { key: 'source_file', value: `소상공인시장진흥공단 상가(상권)정보 API ${stdrYm}` },
  { key: 'loaded_at', value: now }, { key: 'store_rows', value: String(stores.length) }];
post('data_meta', 'key', meta, '적재 정보');
const count = (d) => ({ 새로: d.up.filter((x) => x.kind === 'new').length, 바뀜: d.up.filter((x) => x.kind === 'changed').length, 삭제: d.gone.length });
const summ = { 기준월: baseMonth, API점포수: stores.length, DB점포수: dbStores.size, 동수: Object.keys(apiTotal).length,
  stores: count(dS), store_road: count(dR), metric_store_grid: count(dSG), metric_grid: count(dG), metric_competition: count(dC),
  metric_comp_summary: count(dCS), metric_diversity: count(dD), metric_lq: count(dL), 쓰기요청수: ops.length };
ops[0] = { ...ops[0], summary: summ };
return ops.map((o) => ({ json: o }));
"""

JS_P_DONE = r"""
const first = $('변경 계획 만들기').first().json;
return [{ json: { 결과: '완료', ...first.summary } }];
"""


def build() -> dict:
    nodes = [
        sticky("## 상가 API 수집 · 지표 갱신 (매달)\n"
               "소상공인시장진흥공단 **상가(상권)정보 API**(공공데이터포털)로 광주 96개 동의 점포를 받아 **DB와 비교하고, 달라진 것만** 저장합니다"
               "(새 점포·바뀐 점포 저장, 사라진 점포 삭제). 이어서 점포로 **상권 지표 6개 표**를 다시 계산해 역시 달라진 것만 저장합니다. "
               "계산식은 `data/compute_metrics.py`와 같습니다.\n\n"
               "- API는 개인 이름 상호를 `***`로 가려 줍니다. **이미 있는 점포의 이름은 DB 값을 지키고**, 새 점포는 가린 이름 그대로 저장합니다.\n"
               "- 점포 수가 5% 넘게 바뀌면 API가 일부만 준 것으로 보고 **쓰기 전에 멈춥니다**.\n"
               "- 인구·유동인구는 이 워크플로가 하지 않습니다: 인구(연령별)는 `인구_월간_갱신`, 유동인구는 소상공인365 파일(자동 수집 불가)입니다.\n\n"
               "**처음 한 번 할 일**: 인증 정보 `공공데이터포털 인증키`(Query Auth, 이름 `serviceKey`), `Supabase secret 키` → '.. 목록 만들기'의 `base` 주소 → 수동 시험", [-140, -420], w=700, h=440),
        node("수동 시험", "n8n-nodes-base.manualTrigger", 1, [0, 0], {}),
        node("매달 실행", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 180], {
            "rule": {"interval": [{"field": "months", "monthsInterval": 1, "triggerAtDayOfMonth": 3, "triggerAtHour": 5}]}}),
        node("DB 읽을 목록 만들기", "n8n-nodes-base.code", 2, [260, 90], {"jsCode": JS_P_DBPLAN.replace("__BASE__", BASE_PLACEHOLDER).strip()}),
        node("DB 읽기", "n8n-nodes-base.httpRequest", 4.2, [520, 90], {
            "method": "GET", "url": "={{ $json.url }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True, "headerParameters": {"parameters": [{"name": "Prefer", "value": "count=exact"}]},
            "options": {"timeout": 60000, "response": {"response": {"fullResponse": True, "neverError": True, "responseFormat": "json"}}}},
            retryOnFail=True, maxTries=2, waitBetweenTries=2000, credentials=CRED_SUPABASE),
        node("상가 API 요청 목록 만들기", "n8n-nodes-base.code", 2, [780, 90], {"jsCode": JS_P_DBJOIN.replace("__API__", API_URL).strip()}),
        node("상가 API 호출", "n8n-nodes-base.httpRequest", 4.2, [1300, 90], {
            "method": "GET", "url": "={{ $json.url }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpQueryAuth",
            "options": {"timeout": 90000, "batching": {"batch": {"batchSize": 1, "batchInterval": 200}},
                        "response": {"response": {"fullResponse": True, "neverError": True, "responseFormat": "json"}}}},
            retryOnFail=True, maxTries=3, waitBetweenTries=4000, credentials=CRED_DATA_GO_KR),
        node("변경 계획 만들기", "n8n-nodes-base.code", 2, [1560, 90], {"jsCode": JS_P_BUILD.strip()}),
        node("Supabase에 쓰기", "n8n-nodes-base.httpRequest", 4.2, [1820, 90], {
            "method": "={{ $json.op }}", "url": "={{ $json.url }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True,
            "headerParameters": {"parameters": [{"name": "Prefer", "value": "={{ $json.op === 'POST' ? 'resolution=merge-duplicates,return=minimal' : 'return=minimal' }}"}]},
            "sendBody": True, "specifyBody": "json", "jsonBody": "={{ $json.op === 'POST' ? JSON.stringify($json.rows) : '{}' }}",
            "options": {"timeout": 90000}},
            retryOnFail=True, maxTries=2, waitBetweenTries=3000, credentials=CRED_SUPABASE),
        node("결과 남기기", "n8n-nodes-base.code", 2, [2080, 90], {"jsCode": JS_P_DONE.strip()}),
    ]
    conns = {t: {"main": [[{"node": "DB 읽을 목록 만들기", "type": "main", "index": 0}]]} for t in ("수동 시험", "매달 실행")}
    conns.update(link("DB 읽을 목록 만들기", "DB 읽기", "상가 API 요청 목록 만들기", "상가 API 호출", "변경 계획 만들기", "Supabase에 쓰기", "결과 남기기"))
    return workflow("상가 API 수집 · 지표 갱신 (매달 · 달라진 것만 저장)", nodes, conns)


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT_DIR.mkdir(exist_ok=True)
    wf = build()
    (OUT_DIR / "상가_API_수집_지표_갱신.json").write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
    print("만듦: 상가_API_수집_지표_갱신.json | 노드", len(wf["nodes"]))


if __name__ == "__main__":
    main()

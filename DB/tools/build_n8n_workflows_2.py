"""n8n 워크플로 '상권분석보고서 자동 생성'(JSON)을 만든다. n8n에서 Import from File 로 불러온다.
(SNS 참고자료·쇼츠 릴스는 build_n8n_workflows_3.py, 상가 API·지표는 build_n8n_workflows_4.py)

 Supabase 표(점포 경쟁·입지·인구·유동·사업체·폐업·SNS)를 읽어 동 × 업종별 보고서를 만들고, OpenAI가 해설을 붙여 analysis_reports 에 저장한다.
키와 프로젝트 주소는 JSON에 넣지 않는다. 주소는 맨 앞 코드 노드 한 곳(base)에서 고친다(n8n/README_자동화.md).
"""
from __future__ import annotations

import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "n8n"
CRED_SUPABASE = {"httpHeaderAuth": {"id": "ssg-supabase-secret", "name": "Supabase secret 키"}}
CRED_OPENAI = {"httpHeaderAuth": {"id": "ssg-openai", "name": "OpenAI 키"}}      # Header Auth: 이름 Authorization, 값 Bearer 키
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
JS_CHECK_NUMBERS = r"""
// LLM이 통계에 없는 숫자를 지어내지 않았는지 점검한다. 통계(facts)에 없는 두 자리 이상 숫자가 있으면 그 글은 버린다.
// 글자를 자르다 이모지가 반쪽이 되면 Postgres가 거부한다. 반쪽 글자와 NUL을 지운다.
const fix = (s) => String(s).replace(/\u0000/g, '').replace(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])/g, '').replace(/(^|[^\uD800-\uDBFF])[\uDC00-\uDFFF]/g, '$1');
const numbersIn = (t) => (String(t).match(/\d[\d,]*\.?\d*/g) || []).map((x) => x.replace(/,/g, '')).filter((x) => x !== '' && x !== '.');
function wrongNumbers(text, facts) {
  const allowed = numbersIn(facts).map(Number).filter((v) => isFinite(v));
  const fixed = new Set([33, 67, 250, 300]);               // 등급 기준·반경처럼 보고서에 항상 나오는 값
  return numbersIn(text).map(Number).filter((v) => {
    if (!isFinite(v) || v <= 10 || (v >= 2020 && v <= 2030) || fixed.has(v)) return false;
    return !allowed.some((a) => Math.abs(a - v) <= 0.051 || Math.round(a) === v || Math.round(a * 10) / 10 === v);
  });
}
"""

BASE_PLACEHOLDER = "https://여기에_프로젝트참조.supabase.co"

# 상가정보 세부 업종(소분류) 14개: stores.sub_name 과 같은 이름, 그리고 SNS에서 찾을 말(광주 && (말 || 말 ...))
SUBS = [
    ("G20405", "편의점", "소매", ["편의점"]),
    ("I20101", "백반/한정식", "음식", ["백반", "한정식", "한식당"]),
    ("I20107", "돼지고기 구이/찜", "음식", ["삼겹살", "돼지갈비", "고기집"]),
    ("I21001", "빵/도넛", "음식", ["빵집", "베이커리", "도넛"]),
    ("I21006", "치킨", "음식", ["치킨"]),
    ("I21007", "김밥/만두/분식", "음식", ["분식", "김밥", "떡볶이"]),
    ("I21104", "요리 주점", "음식", ["이자카야", "요리주점", "술집"]),
    ("I21201", "카페", "음식", ["카페"]),
    ("P10501", "입시·교과학원", "교육", ["입시학원", "수학학원", "영어학원"]),
    ("P10603", "요가/필라테스 학원", "교육", ["요가", "필라테스"]),
    ("R10307", "헬스장", "예술·스포츠", ["헬스장", "헬스클럽"]),
    ("S20701", "미용실", "수리·개인", ["미용실", "헤어샵"]),
    ("S20702", "피부 관리실", "수리·개인", ["피부관리", "에스테틱"]),
    ("S20703", "네일숍", "수리·개인", ["네일"]),
]
SUBS_JS = json.dumps([{"code": c, "name": n, "large": l, "words": w} for c, n, l, w in SUBS], ensure_ascii=False)


def node(name, type_, version, pos, params, **extra):
    n = {"parameters": params, "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "sosung-n8n2-" + name)), "name": name,
         "type": type_, "typeVersion": version, "position": pos}
    n.update(extra)
    return n


def sticky(text, pos, w=560, h=340):
    return node("설명", "n8n-nodes-base.stickyNote", 1, pos, {"content": text, "height": h, "width": w})


def wire(chain, triggers):
    conn = {t: {"main": [[{"node": chain[0], "type": "main", "index": 0}]]} for t in triggers}
    for a, b in zip(chain, chain[1:]):
        conn[a] = {"main": [[{"node": b, "type": "main", "index": 0}]]}
    return conn


def workflow(name, nodes, chain, triggers):
    names = [n["name"] for n in nodes]
    assert len(names) == len(set(names)), "노드 이름이 겹칩니다"
    conn = wire(chain, triggers)
    for s, d in conn.items():
        assert s in names, s
        for t in d["main"][0]:
            assert t["node"] in names, t
    return {"name": name, "nodes": nodes, "connections": conn, "active": False,
            "settings": {"executionOrder": "v1", "timezone": "Asia/Seoul"}, "pinData": {}, "tags": []}


# ═════════════════════════ ① 상권분석보고서 자동 생성 ═════════════════════════
JS_R_PLAN = r"""
// 읽을 표와 쪽(1,000행씩)을 목록으로 만든다. 프로젝트 주소는 여기 한 곳에서만 고친다.
const base = '__BASE__';
const T = [
  ['data_meta', 'select=*', 1],
  ['metric_comp_summary', 'select=*&order=scope_type,scope_code,sub_code', 2],
  ['metric_lq', 'select=*&order=sigungu_code,sub_code', 1],
  ['metric_diversity', 'select=*&order=adong_code', 1],
  ['dong_population', 'select=*&order=adong_code', 1],
  ['dong_population_age', 'select=*&order=adong_code,base_month', 1],
  ['dong_floating_population', 'select=*&order=adong_code,base_month', 1],
  ['dong_business_stats', 'select=adong_code,year,industry,establishments,workers,flag,note&order=adong_code,year,industry', 9],
  ['gu_closure_stats', 'select=*&order=sigungu_code,year', 1],
  ['sns_keyword_stats', 'select=*&topic_type=eq.industry&order=topic_key,source,period_end', 1],   // 아직 없거나 비어 있어도 괜찮다(SNS 문단만 빠진다)
];
const out = [];
for (const [table, query, pages] of T) for (let p = 0; p < pages; p++) {
  out.push({ json: { base, table, offset: p * 1000, url: `${base}/rest/v1/${table}?${query}&limit=1000&offset=${p * 1000}` } });
}
return out;
"""

JS_R_BUILD = r"""
// 받은 표를 합쳐 동 × 업종 보고서를 만든다. 문장은 규칙으로 만든다(AI가 쓰지 않는다).
const SUBS = __SUBS__;
const SUB = Object.fromEntries(SUBS.map((s) => [s.code, s]));
const GU = { '12210': '동구', '12240': '서구', '12270': '남구', '12300': '북구', '12330': '광산구' };
const INDUSTRY_OF = { '소매': '도매 및 소매업', '음식': '숙박 및 음식점업', '교육': '교육 서비스업',
  '예술·스포츠': '예술, 스포츠 및 여가관련 서비스업', '수리·개인': '협회 및 단체, 수리 및 기타개인서비스업' };

// ── 표 모으기 ──
const plan = $('읽을 목록 만들기').all();
const res = $input.all();
const T = {};
res.forEach((it, i) => {
  const table = plan[i].json.table;
  const status = it.json.statusCode;
  const body = it.json.body;
  if (status !== 200 || !Array.isArray(body)) {
    if (table === 'sns_keyword_stats') return;           // 선택 표: 없어도 진행
    throw new Error(`${table} 읽기 실패(HTTP ${status}). 인증 정보와 주소를 확인하세요. ${JSON.stringify(body).slice(0, 200)}`);
  }
  (T[table] = T[table] || []).push(...body);
});
for (const need of ['data_meta', 'metric_comp_summary', 'metric_lq', 'metric_diversity', 'dong_population', 'dong_population_age',
  'dong_floating_population', 'dong_business_stats', 'gu_closure_stats']) {
  if (!T[need] || !T[need].length) throw new Error(`${need} 에 읽은 행이 없습니다.`);
}
const meta = Object.fromEntries(T.data_meta.map((r) => [r.key, r.value]));
const baseMonth = meta.base_month;
if (!/^\d{4}-\d{2}$/.test(baseMonth || '')) throw new Error('data_meta 의 base_month 를 읽지 못했습니다.');

const num = (v) => (v == null ? null : Number(v));
const f0 = (v) => (v == null ? '–' : Math.round(Number(v)).toLocaleString('ko-KR'));
const f1 = (v) => (v == null ? '–' : (Math.round(Number(v) * 10) / 10).toLocaleString('ko-KR'));
const pct = (a, b) => (b ? (100 * a) / b : null);
const sgn = (v) => (v == null ? '–' : (v > 0 ? '+' : '') + f1(v) + '%');

const cs = {};
for (const r of T.metric_comp_summary) cs[`${r.scope_type}|${r.scope_code}|${r.sub_code}`] = r;
const lq = {};
for (const r of T.metric_lq) lq[`${r.sigungu_code}|${r.sub_code}`] = r.lq;
const div = Object.fromEntries(T.metric_diversity.map((r) => [r.adong_code, r]));
const pop = Object.fromEntries(T.dong_population.map((r) => [r.adong_code, r]));
const latest = (rows) => {                                  // 동마다 가장 최근 월 행
  const m = {};
  for (const r of rows) if (!m[r.adong_code] || r.base_month > m[r.adong_code].base_month) m[r.adong_code] = r;
  return m;
};
const age = latest(T.dong_population_age);
const flo = latest(T.dong_floating_population);
const biz = {};                                              // 동 → 산업 → 연도 → 행
for (const r of T.dong_business_stats) ((biz[r.adong_code] = biz[r.adong_code] || {})[r.industry] = (biz[r.adong_code][r.industry] || {}))[r.year] = r;
const closure = {};
for (const r of T.gu_closure_stats) (closure[r.sigungu_code] = closure[r.sigungu_code] || {})[r.year] = r;
const sns = {};                                              // 업종 → 출처 → 월 → 행
for (const r of (T.sns_keyword_stats || [])) (((sns[r.topic_key] = sns[r.topic_key] || {})[r.source] = sns[r.topic_key][r.source] || {})[r.period_end] = r);

const gradeText = {
  '낮음': '경쟁이 약한 편입니다. 같은 업종 가게가 가까이에 적게 모여 있어 손님을 나눌 일이 비교적 적습니다.',
  '보통': '경쟁이 중간 정도입니다. 같은 업종 가게가 어느 정도 있어 차별점(메뉴·서비스·홍보)이 필요합니다.',
  '높음': '경쟁이 센 편입니다. 가까운 곳에 같은 업종 가게가 많아 손님을 나누게 됩니다. 뚜렷한 차별점이 없으면 어렵습니다.',
};
const sourceName = { naver_blog: '네이버 블로그', insta: '인스타그램' };
const roundDeep = (v) => (typeof v === 'number' ? Math.round(v * 100) / 100
  : Array.isArray(v) ? v.map(roundDeep)
  : v && typeof v === 'object' ? Object.fromEntries(Object.entries(v).map(([k, x]) => [k, roundDeep(x)])) : v);

const reports = [];
const generatedAt = new Date().toISOString().replace('T', ' ').slice(0, 19);
for (const d of T.metric_comp_summary.filter((r) => r.scope_type === 'dong')) {
  const code = d.scope_code, sub = SUB[d.sub_code];
  if (!sub) throw new Error(`업종 코드 ${d.sub_code} 의 이름이 이 워크플로에 없습니다(SUBS를 고치세요).`);
  const p = pop[code];
  if (!p) throw new Error(`dong_population 에 ${code} 가 없습니다.`);
  const gu = p.sigungu_code, guName = GU[gu] || gu, name = p.adong_name;
  const city = cs[`city|GJ|${d.sub_code}`], guRow = cs[`gu|${gu}|${d.sub_code}`];
  const L = lq[`${gu}|${d.sub_code}`] ?? null;
  const dv = div[code], a = age[code], fl = flo[code];
  const M = { 기준월: baseMonth, 동: { 코드: code, 이름: name, 구: guName }, 업종: { 코드: d.sub_code, 이름: sub.name, 대분류: sub.large } };

  // 경쟁
  M.경쟁 = { 점포수: d.n_stores, 주변점포_중앙값: d.median, 주변점포_평균: num(d.mean), 상위90값: d.p90, '5곳이상비중': d.share_ge5,
    주변점포없는비중: d.share_zero, 백분위: d.percentile, 등급: d.grade,
    광주중앙값: city ? city.median : null, 구중앙값: guRow ? guRow.median : null, 구점포수: guRow ? guRow.n_stores : null };
  let S = '';
  S += `# ${name} ${sub.name} 상권분석 (${guName})\n\n기준: 상가 자료 ${baseMonth}. 이 보고서는 DB의 통계로 자동 작성했습니다.\n\n`;
  S += `## 1. 한눈에 보기\n`;
  const sum = [];
  sum.push(`${name}(${guName})의 ${sub.name} 가게는 ${f0(d.n_stores)}곳이고, 경쟁 강도는 **${d.grade}**(광주 전체 기준 백분위 ${f1(d.percentile)})입니다.`);
  S += `- ${sum[0]}\n`;
  S += `- 한 가게에서 300m 안에 있는 같은 업종 가게는 중앙값 ${f1(d.median)}곳, 가장 몰린 상위 10%는 ${f1(d.p90)}곳 이상입니다.\n\n`;
  S += `## 2. 경쟁 상황\n`;
  S += `| 구분 | 점포 수 | 300m 안 같은 업종(중앙값) | 5곳 이상 몰린 가게 | 근처에 같은 업종이 없는 가게 |\n|---|---|---|---|---|\n`;
  S += `| ${name} | ${f0(d.n_stores)} | ${f1(d.median)} | ${f1(100 * d.share_ge5)}% | ${f1(100 * d.share_zero)}% |\n`;
  if (guRow) S += `| ${guName} 전체 | ${f0(guRow.n_stores)} | ${f1(guRow.median)} | ${f1(100 * guRow.share_ge5)}% | ${f1(100 * guRow.share_zero)}% |\n`;
  if (city) S += `| 광주 전체 | ${f0(city.n_stores)} | ${f1(city.median)} | ${f1(100 * city.share_ge5)}% | ${f1(100 * city.share_zero)}% |\n`;
  S += `\n${gradeText[d.grade] || ''}\n\n`;
  S += `(등급은 이 동의 주변 점포 수 중앙값이 광주 전체 점포의 분포에서 어디쯤인지로 정했습니다: 백분위 33 미만 낮음, 67 이상 높음.)\n\n`;
  if (d.n_stores < 5) S += `> 주의: ${name}의 ${sub.name} 점포가 ${d.n_stores}곳뿐이라 통계가 흔들릴 수 있습니다.\n\n`;

  // 입지
  S += `## 3. 입지와 업종 구성\n`;
  if (L != null) {
    const t = L >= 1.2 ? '다른 구보다 이 업종이 몰려 있는 구입니다(경쟁도 함께 높을 수 있음).' : L <= 0.8 ? '광주 평균보다 이 업종이 적은 구입니다(수요가 적을 수도, 빈 시장일 수도 있음).' : '광주 평균과 비슷한 수준입니다.';
    S += `- ${guName}의 ${sub.name} 입지계수는 **${f1(L)}** (1보다 크면 광주 평균보다 몰려 있음). ${t}\n`;
    M.입지 = { 구입지계수: L };
  }
  if (dv) {
    const rk = dv.rank_city != null ? `광주 ${dv.rank_city}위(점포 300곳 이상인 동 기준)` : '점포가 300곳 미만이라 순위 대상이 아닙니다';
    S += `- ${name}에는 업종이 ${f0(dv.n_mid)}종 있고 점포는 모두 ${f0(dv.n_stores)}곳입니다. 업종 다양성 지수 ${f1(dv.entropy)}, ${rk}.\n`;
    M.다양성 = { 지수: num(dv.entropy), 순위: dv.rank_city, 업종수: dv.n_mid, 전체점포수: dv.n_stores };
  }
  S += `\n`;

  // 사람
  S += `## 4. 동네 사람들\n`;
  S += `- 주민등록 인구 ${f0(p.population)}명, ${f0(p.households)}세대 (${p.base_month}).\n`;
  M.주민 = { 인구: p.population, 세대: p.households, 기준월: p.base_month };
  if (a && a.total) {
    const young = a.age_20_29 + a.age_30_39, old = a.age_60_69 + a.age_70_79 + a.age_80_89 + a.age_90_up;
    const groups = [['10대 미만', a.age_00_09], ['10대', a.age_10_19], ['20대', a.age_20_29], ['30대', a.age_30_39], ['40대', a.age_40_49], ['50대', a.age_50_59], ['60대 이상', old]];
    const top = groups.slice().sort((x, y) => y[1] - x[1])[0];
    S += `- 연령: 20~30대 ${f1(pct(young, a.total))}%, 60대 이상 ${f1(pct(old, a.total))}%. 가장 많은 연령대는 ${top[0]}(${f1(pct(top[1], a.total))}%).\n`;
    M.주민연령 = { '20_30대비중': pct(young, a.total), '60대이상비중': pct(old, a.total), 최다연령대: top[0], 기준월: a.base_month };
  }
  if (fl && fl.floating_total) {
    const g = [['10대', fl.age_10s], ['20대', fl.age_20s], ['30대', fl.age_30s], ['40대', fl.age_40s], ['50대', fl.age_50s], ['60대 이상', fl.age_60_up]];
    const top = g.slice().sort((x, y) => y[1] - x[1])[0];
    const ratio = p.population ? fl.floating_total / p.population : null;
    S += `- 유동인구(${fl.base_month}, 소상공인365): ${f0(fl.floating_total)} (주민 인구의 ${f1(ratio)}배), 남성 ${f1(pct(fl.male, fl.floating_total))}%, 가장 많은 연령대 ${top[0]}(${f1(pct(top[1], fl.floating_total))}%).\n`;
    M.유동 = { 합계: fl.floating_total, 주민대비배수: ratio, 남성비중: pct(fl.male, fl.floating_total), 최다연령대: top[0], 기준월: fl.base_month };
  }
  S += `\n`;

  // 장사 환경
  S += `## 5. 장사 환경\n`;
  const ind = INDUSTRY_OF[sub.large];
  const years = (rows) => Object.keys(rows || {}).map(Number).sort((x, y) => x - y);
  const trend = (industry, label) => {
    const r = (biz[code] || {})[industry]; const ys = years(r);
    if (ys.length < 2) return null;
    const y0 = ys[0], y1 = ys[ys.length - 1];
    if (r[y0].establishments == null || r[y1].establishments == null) return null;
    const dc = pct(r[y1].establishments - r[y0].establishments, r[y0].establishments);
    const notes = ys.map((y) => r[y].note).filter(Boolean)[0];
    return { label, y0, y1, e0: r[y0].establishments, e1: r[y1].establishments, w1: r[y1].workers, dc, note: notes || null };
  };
  const tAll = trend('합계', '전체 사업체'), tInd = trend(ind, `${ind}`);
  M.사업체 = {};
  for (const t of [tAll, tInd]) if (t) {
    S += `- ${t.label}: ${t.y0}년 ${f0(t.e0)}곳 → ${t.y1}년 ${f0(t.e1)}곳 (${sgn(t.dc)}), ${t.y1}년 종사자 ${f0(t.w1)}명.${t.note ? ' ※ ' + t.note : ''}\n`;
    M.사업체[t.label] = { 시작연도: t.y0, 끝연도: t.y1, 시작: t.e0, 끝: t.e1, 증감률: t.dc };
  }
  if (!tAll && !tInd) S += `- 이 동의 사업체 통계가 부족합니다(비밀보장 등으로 비어 있음).\n`;
  const cl = closure[gu];
  if (cl) {
    const cy = years(cl), c0 = cl[cy[0]], c1 = cl[cy[cy.length - 1]];
    S += `- ${guName} 전체 폐업자(모든 업종 합계, 연 단위): ${cy[0]}년 ${f0(c0.closed_total)}명 → ${cy[cy.length - 1]}년 ${f0(c1.closed_total)}명 (${sgn(pct(c1.closed_total - c0.closed_total, c0.closed_total))}). 동·업종별 폐업은 자료에 없습니다.\n`;
    M.폐업 = { 구: guName, 시작연도: cy[0], 끝연도: cy[cy.length - 1], 시작: c0.closed_total, 끝: c1.closed_total };
  }
  const sx = sns[d.sub_code];
  if (sx) {
    const parts = [];
    M.SNS = {};
    for (const src of ['naver_blog', 'insta']) {
      const months = Object.keys(sx[src] || {}).sort();
      if (!months.length) continue;
      const cur = sx[src][months[months.length - 1]], prev = months.length > 1 ? sx[src][months[months.length - 2]] : null;
      const ch = prev && prev.total_cnt ? pct(cur.total_cnt - prev.total_cnt, prev.total_cnt) : null;
      parts.push(`${sourceName[src]} ${f0(cur.total_cnt)}건(${cur.period_days}일, ${cur.period_end}까지${ch != null ? ', 직전 수집 대비 ' + sgn(ch) : ''})`);
      M.SNS[src] = { 기간끝: cur.period_end, 기간일수: cur.period_days, 게시물수: cur.total_cnt, 직전대비: ch };
    }
    if (parts.length) S += `- SNS 관심도(광주 + ${sub.name} 관련 게시물 수, 업종 수집 주기 2주): ${parts.join(', ')}.\n`;
  }
  S += `\n## 6. 읽을 때 주의\n`;
  S += `- 상가 자료는 ${baseMonth} 한 시점이라 가게가 늘고 준 변화는 보이지 않습니다.\n`;
  S += `- 경쟁 강도는 가게 수만 본 값이며 매출·임대료는 반영하지 않았습니다. 등급은 통계 초안 기준이라 참고용입니다.\n`;
  S += `- 폐업은 구 단위·연 단위·전 업종 합계입니다(폐업률이 아님). 유동인구는 한 달치 단위 불명 값이라 동끼리 비교에만 쓰세요.\n`;
  S += `- 사업체 증감은 행정동 개편의 영향을 받을 수 있습니다.\n`;

  if (fl) sum.push(`유동인구는 ${f0(fl.floating_total)}명(${fl.base_month})으로 ${name} 주민 ${f0(p.population)}명의 ${f1(fl.floating_total / p.population)}배입니다.`);
  const summary = sum.join(' ').slice(0, 399);
  reports.push({ json: {
    adong_code: code, sub_code: d.sub_code, base_month: baseMonth, sigungu_code: gu, adong_name: name, sub_name: sub.name,
    n_stores: d.n_stores, grade: d.grade, percentile: d.percentile, summary, report_md: S, metrics: roundDeep(M),
    ai_commentary: null, llm_model: null, generator: 'n8n-rule-v1', generated_at: generatedAt,
  } });
}
if (!reports.length) throw new Error('만든 보고서가 없습니다.');
return reports;
"""

JS_R_LLM_REQ = r"""
// 보고서마다 OpenAI(LLM)에 보낼 요청을 만든다. 아래 MODEL 과 MAX_REPORTS 를 고쳐 쓴다.
// LLM에는 이 보고서의 통계(JSON)만 보낸다. 가게·개인 정보는 없다.
const MODEL = 'gpt-4o-mini';      // 쓸 모델 이름. 계정에서 쓸 수 있는 모델로 바꾸세요.
const MAX_REPORTS = 100000;       // 시험할 때는 5처럼 작게 두면 앞에서부터 이만큼만 요청합니다.
const SYSTEM = `당신은 광주광역시 소상공인을 돕는 상권 분석가입니다.
- 사용자가 준 통계(JSON)에 있는 사실만 근거로 쓰세요. 통계에 없는 숫자나 사실을 만들지 마세요.
- 매출·수익·폐업 가능성을 예측하거나 보장하지 마세요.
- 자료의 한계를 기억하세요: 상가 자료는 한 시점, 폐업은 구 단위 합계, 유동인구는 단위가 불분명합니다.
- 형식: 먼저 "해설" 3~4문장, 빈 줄 하나, 이어서 "제안" 3줄(각 줄은 "- "로 시작, 창업·운영자가 바로 해볼 수 있는 행동). 한국어 존댓말. 제목·굵은 글씨 없이.`;
const all = $input.all().slice(0, MAX_REPORTS);
return all.map((it) => {
  const r = it.json;
  const facts = JSON.stringify({ 동: r.adong_name, 업종: r.sub_name, 통계: r.metrics });
  const body = { model: MODEL, max_completion_tokens: 700, messages: [
    { role: 'system', content: SYSTEM }, { role: 'user', content: '통계(JSON):\n' + facts }] };
  return { json: { model: MODEL, facts, body: JSON.stringify(body) } };
});
"""

JS_R_ATTACH = r"""
// LLM 답을 보고서에 붙인다. 답이 없거나(키·모델 문제) 통계에 없는 숫자가 있으면 그 보고서는 해설 없이 규칙 보고서만 저장한다.
__CHECK__
const reports = $('보고서 만들기').all().map((i) => i.json);
const reqs = $('AI 해설 요청 만들기').all().map((i) => i.json);
const res = $input.all();
const out = reports.map((r, i) => {
  const q = reqs[i];
  if (!q) return { json: r };
  const j = (res[i] && res[i].json) || {};
  let text = j.choices && j.choices[0] && j.choices[0].message && j.choices[0].message.content;
  if (!text) return { json: r };
  text = String(text).trim();
  if (wrongNumbers(text, q.facts).length) return { json: { ...r, _dropped: true } };
  return { json: { ...r, ai_commentary: fix(text.slice(0, 2000)), llm_model: q.model, generator: 'n8n-rule+llm-v1',
    report_md: r.report_md + `\n## 7. AI 해설 (참고용)\n${text}\n\n> 위 해설은 AI(${q.model})가 이 보고서의 통계만 보고 쓴 글입니다. 통계에 없는 숫자는 걸러냈지만 판단은 참고용으로만 쓰세요.\n` } };
});
return out.map((o) => { const { _dropped, ...row } = o.json; return { json: row }; });
"""

JS_R_CHUNK = r"""
// 100개씩 묶어 Supabase에 보낸다(한 번에 너무 크지 않게).
const base = $('읽을 목록 만들기').first().json.base;
const rows = $input.all().map((i) => i.json);
const out = [];
for (let i = 0; i < rows.length; i += 100) out.push({ json: { base, rows: rows.slice(i, i + 100), total: rows.length } });
return out;
"""

JS_R_DONE = r"""
const chunks = $('100개씩 묶기').all();
const total = chunks[0].json.total;
const rows = chunks.flatMap((c) => c.json.rows);
const grades = {};
for (const r of rows) grades[r.grade] = (grades[r.grade] || 0) + 1;
const ai = rows.filter((r) => r.ai_commentary).length;
const first = $('OpenAI에 해설 요청').all()[0];
const err = first && first.json && first.json.error ? JSON.stringify(first.json.error).slice(0, 200) : null;
return [{ json: { 결과: '저장 완료', 기준월: rows[0].base_month, 보고서수: total, 등급별: grades,
  AI해설: `${ai}/${total}개`, AI오류예시: err } }];
"""


def build_report_workflow() -> dict:
    nodes = [
        sticky("## 상권분석보고서 자동 생성\n"
               "Supabase에 있는 점포 경쟁·입지·인구·유동인구·사업체·폐업·(있으면) SNS 표를 읽어 **행정동 × 업종(14개) 보고서**를 만들고 "
               "`analysis_reports` 표에 저장합니다. 본문은 규칙으로 만들고, 끝의 'AI 해설'만 OpenAI가 통계를 보고 씁니다(통계에 없는 숫자가 있으면 그 해설은 버림).\n\n"
               "**처음 한 번 할 일**\n"
               "1. SQL Editor에서 `20261209_a_create_report_and_sns_tables.sql` 실행\n"
               "2. 인증 정보 2개: `Supabase secret 키`(Header Auth, 이름 `apikey`), `OpenAI 키`(Header Auth, 이름 `Authorization`, 값 `Bearer 키`)\n"
               "3. '읽을 목록 만들기'의 `base` 주소를 내 프로젝트 주소로 바꾸기\n"
               "4. 'AI 해설 요청 만들기'의 MODEL 을 쓸 수 있는 모델로 바꾸고, 처음엔 MAX_REPORTS 를 5로 줄여 시험\n"
               "5. '수동 시험'으로 실행 → 확인 후 활성화. AI 없이 쓰려면 'OpenAI에 해설 요청' 노드를 끄면 됩니다", [-120, -300]),
        node("수동 시험", "n8n-nodes-base.manualTrigger", 1, [0, 0], {}),
        node("매달 실행", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 180], {
            "rule": {"interval": [{"field": "months", "monthsInterval": 1, "triggerAtDayOfMonth": 6, "triggerAtHour": 7}]}}),
        node("읽을 목록 만들기", "n8n-nodes-base.code", 2, [260, 90], {"jsCode": JS_R_PLAN.replace("__BASE__", BASE_PLACEHOLDER).strip()}),
        node("Supabase에서 읽기", "n8n-nodes-base.httpRequest", 4.2, [520, 90], {
            "method": "GET", "url": "={{ $json.url }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "options": {"timeout": 60000, "response": {"response": {"fullResponse": True, "neverError": True, "responseFormat": "json"}}}},
            retryOnFail=True, maxTries=2, waitBetweenTries=2000, credentials=CRED_SUPABASE),
        node("보고서 만들기", "n8n-nodes-base.code", 2, [780, 90], {"jsCode": JS_R_BUILD.replace("__SUBS__", SUBS_JS).strip()}),
        node("AI 해설 요청 만들기", "n8n-nodes-base.code", 2, [1040, 90], {"jsCode": JS_R_LLM_REQ.strip()}),
        node("OpenAI에 해설 요청", "n8n-nodes-base.httpRequest", 4.2, [1300, 90], {
            "method": "POST", "url": OPENAI_URL,
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendBody": True, "specifyBody": "json", "jsonBody": "={{ $json.body }}",
            "options": {"timeout": 90000, "batching": {"batch": {"batchSize": 5, "batchInterval": 1000}}}},
            retryOnFail=True, maxTries=3, waitBetweenTries=4000, onError="continueRegularOutput", credentials=CRED_OPENAI),
        node("해설 붙이기", "n8n-nodes-base.code", 2, [1560, 90], {"jsCode": JS_R_ATTACH.replace("__CHECK__", JS_CHECK_NUMBERS.strip()).strip()}),
        node("100개씩 묶기", "n8n-nodes-base.code", 2, [1820, 90], {"jsCode": JS_R_CHUNK.strip()}),
        node("Supabase에 저장", "n8n-nodes-base.httpRequest", 4.2, [2080, 90], {
            "method": "POST",
            "url": "={{ $json.base + '/rest/v1/analysis_reports?on_conflict=adong_code,sub_code,base_month' }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True,
            "headerParameters": {"parameters": [{"name": "Prefer", "value": "resolution=merge-duplicates,return=minimal"}]},
            "sendBody": True, "specifyBody": "json", "jsonBody": "={{ JSON.stringify($json.rows) }}",
            "options": {"timeout": 90000}},
            retryOnFail=True, maxTries=2, waitBetweenTries=3000, credentials=CRED_SUPABASE),
        node("결과 남기기", "n8n-nodes-base.code", 2, [2340, 90], {"jsCode": JS_R_DONE.strip()}),
    ]
    chain = ["읽을 목록 만들기", "Supabase에서 읽기", "보고서 만들기", "AI 해설 요청 만들기", "OpenAI에 해설 요청", "해설 붙이기",
             "100개씩 묶기", "Supabase에 저장", "결과 남기기"]
    return workflow("상권분석보고서 자동 생성 (Supabase → 보고서 표)", nodes, chain, ["수동 시험", "매달 실행"])


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    OUT_DIR.mkdir(exist_ok=True)
    wf = build_report_workflow()
    (OUT_DIR / "상권분석보고서_자동생성.json").write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
    print("만듦: 상권분석보고서_자동생성.json | 노드", len(wf["nodes"]))


if __name__ == "__main__":
    main()

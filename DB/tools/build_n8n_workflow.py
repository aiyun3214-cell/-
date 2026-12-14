"""n8n 워크플로 '인구 월간 갱신'(JSON)을 만든다. n8n에서 Import from File 로 불러온다.

흐름:  (매달 / 수동 시험) → 공공데이터포털 Swagger 문서에서 가장 최근 월 파일 찾기 → 전국 행정동 인구를 1,000행씩 받기
       → 광주 5개 구 96개 동만 골라 10세 단위 연령대로 묶기(합계 검증) → Supabase dong_population_age 에 upsert

실행:  .venv\\Scripts\\python.exe -I tools\\build_n8n_workflow.py
출력:  n8n/인구_월간_갱신.json
키와 프로젝트 주소는 JSON에 넣지 않는다. n8n에서 인증 정보(Credential)를 연결하고 주소만 고친다(n8n/README.md).
"""
from __future__ import annotations

import json
import uuid
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "n8n" / "인구_월간_갱신.json"

SWAGGER_URL = "https://infuser.odcloud.kr/oas/docs?namespace=15097972/v1"
# n8n 인증 정보(Credential)의 고정 ID와 이름. 가져온 뒤 같은 ID의 인증 정보를 만들면 노드가 자동으로 연결된다(키 값은 JSON에 넣지 않는다).
CRED_DATA_GO_KR = {"httpQueryAuth": {"id": "ssg-data-go-kr", "name": "공공데이터포털 인증키"}}
CRED_SUPABASE = {"httpHeaderAuth": {"id": "ssg-supabase-secret", "name": "Supabase secret 키"}}
SUPABASE_URL = "https://여기에_프로젝트참조.supabase.co"

JS_PICK_LATEST = r"""
// 월별 파일이 경로마다 하나씩 있다. summary 끝의 _YYYYMMDD 로 가장 최근 것을 고른다.
const doc = $input.first().json;
const found = [];
for (const [path, ops] of Object.entries(doc.paths || {})) {
  const op = (ops && ops.get) || {};
  const m = String(op.summary || '').match(/_(\d{8})\s*$/);
  if (m) found.push({ path, date: m[1] });
}
if (!found.length) throw new Error('Swagger 문서에서 월별 인구 파일을 찾지 못했습니다. 문서 구조가 바뀌었는지 확인하세요.');
found.sort((a, b) => b.date.localeCompare(a.date));
const latest = found[0];
return [{ json: {
  path: latest.path,
  baseDate: latest.date,
  baseMonth: latest.date.slice(0, 4) + '-' + latest.date.slice(4, 6),
  filesInDoc: found.length,
} }];
"""

JS_MAKE_PAGES = r"""
// 한 페이지 1,000행. 전국 행정동이 약 3,600개라 4페이지면 되고, 여유로 5페이지까지 요청한다.
const { path } = $input.first().json;
const MAX_PAGES = 5;
return Array.from({ length: MAX_PAGES }, (_, i) => ({ json: { path, page: i + 1 } }));
"""

JS_TO_GWANGJU = r"""
// 광주 5개 구(시군구 코드 12210·12240·12270·12300·12330)의 행정동만 골라 10세 단위로 묶는다.
const GU = new Set(['12210', '12240', '12270', '12300', '12330']);
const base = $('최신 월 파일 고르기').first().json;
const rows = [];
for (const it of $input.all()) for (const r of (it.json.data || [])) rows.push(r);
if (!rows.length) throw new Error('받은 인구 행이 없습니다. 인증키와 주소를 확인하세요.');

const out = [];
for (const r of rows) {
  const code = String(r['행정기관코드']);
  if (!GU.has(code.slice(0, 5))) continue;
  const age = new Array(10).fill(0);
  const sex = { m: new Array(10).fill(0), f: new Array(10).fill(0) };
  for (const [k, v] of Object.entries(r)) {
    const m = k.match(/^(\d+)세(?:\s*이상)?\s*(남자|여자)$/);
    if (!m) continue;
    const g = Math.min(9, Math.floor(Number(m[1]) / 10));
    age[g] += Number(v) || 0;
    sex[m[2] === '남자' ? 'm' : 'f'][g] += Number(v) || 0;
  }
  const sum = age.reduce((a, b) => a + b, 0);
  if (sum !== r['계']) throw new Error(`${r['읍면동명']}: 연령별 합 ${sum} 이(가) 총인구 ${r['계']} 와 다릅니다.`);
  out.push({ json: {
    adong_code: code.slice(0, 8),
    base_month: base.baseMonth,
    sigungu_code: code.slice(0, 5),
    adong_name: r['읍면동명'],
    total: r['계'], male: r['남자'], female: r['여자'],
    age_00_09: age[0], age_10_19: age[1], age_20_29: age[2], age_30_39: age[3], age_40_49: age[4],
    age_50_59: age[5], age_60_69: age[6], age_70_79: age[7], age_80_89: age[8], age_90_up: age[9],
    age_sex: sex,
  } });
}
if (out.length !== 96) throw new Error(`광주 행정동이 ${out.length}개입니다(기대 96개). 코드 체계나 동 수가 바뀌었는지 확인하세요.`);
return out;
"""

JS_PACK = r"""
// Supabase에 한 번에 보내려고 96행을 한 묶음으로 만든다.
const rows = $input.all().map((i) => i.json);
return [{ json: { rows, count: rows.length, baseMonth: rows[0].base_month } }];
"""

JS_SUMMARY = r"""
// 저장이 끝나면 결과를 한 줄로 남긴다(알림 노드를 이어 붙이기 좋은 자리).
const p = $('96개 동 묶음 만들기').first().json;
return [{ json: { 결과: '저장 완료', 기준월: p.baseMonth, 저장한동수: p.count } }];
"""


def node(name, type_, version, pos, params, **extra):
    n = {"parameters": params, "id": str(uuid.uuid5(uuid.NAMESPACE_URL, "sosung-n8n-" + name)), "name": name,
         "type": type_, "typeVersion": version, "position": pos}
    n.update(extra)
    return n


def build() -> dict:
    nodes = [
        node("설명", "n8n-nodes-base.stickyNote", 1, [-120, -260], {
            "content": "## 인구 월간 갱신\n"
                       "행정안전부 행정동 성별·연령별 인구(공공데이터포털 15097972)를 매달 받아 Supabase `dong_population_age`에 저장합니다.\n\n"
                       "**처음 한 번 할 일**\n"
                       "1. Supabase SQL Editor에서 `20261203_c_create_dong_population_age.sql` 실행\n"
                       "2. 인증 정보 2개 만들기: 공공데이터포털 키(Query Auth, 이름 `serviceKey`), Supabase 키(Header Auth, 이름 `apikey`)\n"
                       "3. 'Supabase에 저장' 노드의 주소에서 `여기에_프로젝트참조`를 내 프로젝트 참조로 바꾸기\n"
                       "4. 맨 앞 '수동 시험' 노드로 Execute workflow를 눌러 96행 저장 확인 후 활성화",
            "height": 300, "width": 520}),
        node("수동 시험", "n8n-nodes-base.manualTrigger", 1, [0, 0], {}),
        node("매달 실행", "n8n-nodes-base.scheduleTrigger", 1.2, [0, 180], {
            "rule": {"interval": [{"field": "months", "monthsInterval": 1, "triggerAtDayOfMonth": 5, "triggerAtHour": 6}]}}),
        node("Swagger 문서 받기", "n8n-nodes-base.httpRequest", 4.2, [260, 90], {
            "method": "GET", "url": SWAGGER_URL, "options": {"timeout": 60000}}),
        node("최신 월 파일 고르기", "n8n-nodes-base.code", 2, [520, 90], {"jsCode": JS_PICK_LATEST.strip()}),
        node("페이지 목록 만들기", "n8n-nodes-base.code", 2, [780, 90], {"jsCode": JS_MAKE_PAGES.strip()}),
        node("인구 데이터 받기", "n8n-nodes-base.httpRequest", 4.2, [1040, 90], {
            "method": "GET",
            "url": "={{ 'https://api.odcloud.kr/api' + $json.path }}",
            "authentication": "genericCredentialType", "genericAuthType": "httpQueryAuth",
            "sendQuery": True,
            "queryParameters": {"parameters": [
                {"name": "page", "value": "={{ $json.page }}"},
                {"name": "perPage", "value": "1000"},
                {"name": "returnType", "value": "JSON"}]},
            "options": {"timeout": 60000}},
            retryOnFail=True, maxTries=3, waitBetweenTries=3000, credentials=CRED_DATA_GO_KR),
        node("광주 96개 동으로 정리", "n8n-nodes-base.code", 2, [1300, 90], {"jsCode": JS_TO_GWANGJU.strip()}),
        node("96개 동 묶음 만들기", "n8n-nodes-base.code", 2, [1560, 90], {"jsCode": JS_PACK.strip()}),
        node("Supabase에 저장", "n8n-nodes-base.httpRequest", 4.2, [1820, 90], {
            "method": "POST",
            "url": SUPABASE_URL + "/rest/v1/dong_population_age?on_conflict=adong_code,base_month",
            "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
            "sendHeaders": True,
            "headerParameters": {"parameters": [{"name": "Prefer", "value": "resolution=merge-duplicates,return=minimal"}]},
            "sendBody": True, "specifyBody": "json",
            "jsonBody": "={{ JSON.stringify($json.rows) }}",
            "options": {"timeout": 60000}},
            retryOnFail=True, maxTries=2, waitBetweenTries=3000, credentials=CRED_SUPABASE),
        node("결과 남기기", "n8n-nodes-base.code", 2, [2080, 90], {"jsCode": JS_SUMMARY.strip()}),
    ]
    chain = ["Swagger 문서 받기", "최신 월 파일 고르기", "페이지 목록 만들기", "인구 데이터 받기",
             "광주 96개 동으로 정리", "96개 동 묶음 만들기", "Supabase에 저장", "결과 남기기"]
    conn = {"수동 시험": {"main": [[{"node": chain[0], "type": "main", "index": 0}]]},
            "매달 실행": {"main": [[{"node": chain[0], "type": "main", "index": 0}]]}}
    for a, b in zip(chain, chain[1:]):
        conn[a] = {"main": [[{"node": b, "type": "main", "index": 0}]]}
    return {"name": "인구 월간 갱신 (행안부 → Supabase)", "nodes": nodes, "connections": conn,
            "active": False, "settings": {"executionOrder": "v1"}, "pinData": {}, "tags": []}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    wf = build()
    OUT.parent.mkdir(exist_ok=True)
    OUT.write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
    names = [n["name"] for n in wf["nodes"]]
    assert len(names) == len(set(names)), "노드 이름이 겹칩니다"
    for src, d in wf["connections"].items():
        assert src in names, src
        for tgt in d["main"][0]:
            assert tgt["node"] in names, tgt
    print("만듦:", OUT.relative_to(ROOT), "| 노드", len(names))


if __name__ == "__main__":
    main()

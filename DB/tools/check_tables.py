"""Supabase 표 점검 (읽기 전용). 아무것도 쓰거나 지우지 않는다.

점검 항목
  A. 구조    설계(supabase/migrations/*.sql)와 DB의 표 목록, 컬럼 이름·타입·길이·NOT NULL·기본키가 같은가
  B. 행 수   설계서(tools/build_design_docs.py ROWS)에 적은 행 수와 DB가 같은가(적지 않은 표는 0행이어야 함)
  C. 무결성  동 코드가 모두 dong_population 안에 있는가, 1:1 표의 건수, 합계 검사, 값의 범위, 표본 대조
  D. 문서    docs/DB설계서.md 1절의 표 목록·컬럼 수·행 수가 DB와 같은가
  E. 못 하는 것  RLS 켜짐·인덱스는 이 방법으로 읽을 수 없다(점검 SQL을 알려 준다)

실행:  .venv\\Scripts\\python.exe -I tools\\check_tables.py          (-X utf8 을 붙이면 콘솔 글자가 안 깨진다)
종료 코드: 실패(FAIL)가 하나라도 있으면 1, 아니면 0. 경고(WARN)는 종료 코드에 영향 없음.
키는 .env 에서만 읽고 출력하지 않는다.
"""
from __future__ import annotations

import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_design_docs as B  # noqa: E402  (ROWS: 설계서에 적은 행 수)
import design_content as D  # noqa: E402
import schema_spec as S  # noqa: E402

FORMAT = {"integer": "int32", "bigint": "int64", "varchar": "character varying", "text": "text",
          "timestamp": "timestamp without time zone", "double precision": "double precision",
          "jsonb": "jsonb", "boolean": "boolean"}
RESULTS: list[tuple[str, str, str]] = []


def rec(level: str, area: str, msg: str) -> None:
    RESULTS.append((level, area, msg))


# ───────────────── 연결 ─────────────────
def load_env() -> dict[str, str]:
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*([A-Z_0-9]+)\s*=\s*(.*)", line)
        if m:
            env[m.group(1)] = m.group(2).strip().strip("\"'")
    return env


class Api:
    def __init__(self, env):
        u = urllib.parse.urlparse(env["SUPABASE_URL"])
        self.base = f"{u.scheme}://{u.netloc}/rest/v1"
        self.key = env["SUPABASE_SERVICE_ROLE_KEY"]

    def _req(self, path, headers):
        req = urllib.request.Request(self.base + path, headers={"apikey": self.key, **headers})
        return urllib.request.urlopen(req, timeout=120)

    def schema(self):
        return json.load(self._req("/", {"Accept": "application/openapi+json"}))

    def rows(self, table, params, rng="0-999"):
        q = urllib.parse.urlencode(params, safe="*.,()")
        return json.load(self._req(f"/{table}?{q}", {"Range": rng}))

    def count(self, table, params=None):
        q = urllib.parse.urlencode({"select": "*", "limit": 1, **(params or {})}, safe="*.,()")
        return int(self._req(f"/{table}?{q}", {"Prefer": "count=exact"}).headers["Content-Range"].split("/")[-1])

    def all_rows(self, table, select, order):
        out, i = [], 0
        while True:
            r = self.rows(table, {"select": select, "order": order}, f"{i}-{i + 999}")
            out += r
            if len(r) < 1000:
                return out
            i += 1000


# ───────────────── A. 구조 ─────────────────
def check_structure(api, spec_db, sp):
    defs = spec_db["definitions"]
    live, designed = set(defs), set(sp)
    for t in sorted(designed - live):
        rec("FAIL", "A 구조", f"설계에 있는 표가 DB에 없음: {t}")
    for t in sorted(live - designed):
        rec("FAIL", "A 구조", f"DB에만 있는 표(설계 SQL에 없음): {t}")
    if live == designed:
        rec("OK", "A 구조", f"표 목록 일치: {len(live)}개")
    bad = 0
    for t in sorted(live & designed):
        d = defs[t]
        props, req = d.get("properties", {}), set(d.get("required", []))
        want = {c.name: c for c in sp[t].columns}
        for name in sorted(set(want) - set(props)):
            rec("FAIL", "A 구조", f"{t}.{name}: 설계에는 있으나 DB에 없음"); bad += 1
        for name in sorted(set(props) - set(want)):
            rec("FAIL", "A 구조", f"{t}.{name}: DB에만 있음(설계 SQL에 없음)"); bad += 1
        for name, c in want.items():
            p = props.get(name)
            if p is None:
                continue
            fmt = FORMAT.get(c.type)
            if fmt and p.get("format") != fmt:
                rec("FAIL", "A 구조", f"{t}.{name}: 타입 {c.type} 이어야 하는데 DB는 {p.get('format')}"); bad += 1
            if c.length and not c.length.count(",") and p.get("maxLength") != int(c.length):
                rec("FAIL", "A 구조", f"{t}.{name}: 길이 {c.length} 이어야 하는데 DB는 {p.get('maxLength')}"); bad += 1
            if c.nn != (name in req):
                rec("FAIL", "A 구조", f"{t}.{name}: NOT NULL 설계 {c.nn} / DB {name in req}"); bad += 1
            if c.pk != ("<pk/>" in p.get("description", "")):
                rec("FAIL", "A 구조", f"{t}.{name}: 기본키 설계 {c.pk} / DB {'<pk/>' in p.get('description', '')}"); bad += 1
    if bad == 0:
        total = sum(len(sp[t].columns) for t in sp)
        rec("OK", "A 구조", f"컬럼 {total}개의 이름·타입·길이·NOT NULL·기본키가 모두 설계와 같음")


# ───────────────── B. 행 수 ─────────────────
def check_rowcounts(api, sp):
    counts = {}
    for t in sorted(sp):
        try:
            counts[t] = api.count(t)
        except urllib.error.HTTPError as e:   # DB에 표가 없으면(설계에만 있음) 멈추지 않고 실패로 보고한다. 구조 점검(A)에도 나온다
            rec("FAIL", "B 행 수", f"{t}: 행 수를 세지 못함(HTTP {e.code}, DB에 표가 없는 것으로 보임)")
            continue
        want = B.ROWS.get(t, 0)
        if counts[t] != want:
            rec("FAIL", "B 행 수", f"{t}: 설계서 {want:,}행 / DB {counts[t]:,}행")
    if len(counts) == len(sp) and all(counts[t] == B.ROWS.get(t, 0) for t in sp):
        loaded = sum(v for v in counts.values())
        rec("OK", "B 행 수", f"모든 표의 행 수가 설계서와 같음(합계 {loaded:,}행)")
    empty = sorted(t for t, v in counts.items() if v == 0)
    rec("INFO", "B 행 수", f"비어 있는 표 {len(empty)}개: {', '.join(empty)}")
    return counts


# ───────────────── C. 무결성 ─────────────────
def check_integrity(api, counts):
    dong = api.rows("dong_population", {"select": "adong_code,population,sigungu_code"})
    codes = sorted(r["adong_code"] for r in dong)
    notin = "not.in.(" + ",".join(codes) + ")"
    rec("OK" if len(codes) == 96 else "FAIL", "C 무결성", f"행정동 기준 표(dong_population) {len(codes)}개 동(기대 96)")

    # 동 코드가 기준 표 안에 있는가
    for t in ("stores", "dong_population_age", "dong_floating_population", "dong_business_stats", "metric_diversity"):
        n = api.count(t, {"adong_code": notin})
        rec("OK" if n == 0 else "FAIL", "C 무결성", f"{t}: 기준 표에 없는 행정동 코드를 가진 행 {n}개")
    for t in ("dong_population_age", "dong_floating_population", "metric_diversity"):
        have = {r["adong_code"] for r in api.rows(t, {"select": "adong_code", "limit": 200})}
        miss = set(codes) - have
        rec("OK" if not miss else "FAIL", "C 무결성", f"{t}: 96개 동을 모두 담음" if not miss else f"{t}: 빠진 동 {len(miss)}개 {sorted(miss)[:3]}")

    # 1:1 표의 건수
    for t in ("store_road", "metric_store_grid"):
        rec("OK" if counts[t] == counts["stores"] else "FAIL", "C 무결성", f"{t} 행 수 = stores 행 수({counts['stores']:,})" if counts[t] == counts["stores"] else f"{t} {counts[t]:,} ≠ stores {counts['stores']:,}")
    ids = [r["store_id"] for r in api.rows("metric_competition", {"select": "store_id", "order": "store_id", "limit": 300})]
    n = api.count("stores", {"store_id": "in.(" + ",".join(ids) + ")"})
    rec("OK" if n == len(ids) else "FAIL", "C 무결성", f"metric_competition 표본 {len(ids)}건이 모두 stores에 있음" if n == len(ids) else f"metric_competition 표본 중 stores에 없는 것 {len(ids) - n}건")
    gids = [r["grid_id"] for r in api.rows("metric_store_grid", {"select": "grid_id", "order": "store_id", "limit": 300})]
    n = api.count("metric_grid", {"grid_id": "in.(" + ",".join(sorted(set(gids))) + ")"})
    rec("OK" if n == len(set(gids)) else "FAIL", "C 무결성", f"metric_store_grid 표본의 격자 번호가 모두 metric_grid에 있음" if n == len(set(gids)) else f"metric_store_grid 표본 격자 중 metric_grid에 없는 것 {len(set(gids)) - n}개")

    # 값의 범위
    for label, params in (("위도·경도가 광주 범위(35.0~35.3, 126.6~127.1) 밖", None),):
        n = (api.count("stores", {"lat": "lt.35.0"}) + api.count("stores", {"lat": "gt.35.3"})
             + api.count("stores", {"lon": "lt.126.6"}) + api.count("stores", {"lon": "gt.127.1"}))
        rec("OK" if n == 0 else "FAIL", "C 무결성", f"stores: {label} {n}행")
    n = api.count("stores", {"sigungu_code": "not.in.(12210,12240,12270,12300,12330)"})
    rec("OK" if n == 0 else "FAIL", "C 무결성", f"stores: 광주 5개 구 밖의 시군구 코드 {n}행")
    div = api.rows("metric_diversity", {"select": "n_stores,entropy,rank_city", "limit": 200})
    s = sum(r["n_stores"] for r in div)
    rec("OK" if s == counts["stores"] else "FAIL", "C 무결성", f"metric_diversity 점포 수 합계 {s:,} = stores 행 수" if s == counts["stores"] else f"metric_diversity 합계 {s:,} ≠ stores {counts['stores']:,}")
    ranked = sum(1 for r in div if r["rank_city"] is not None)
    rec("OK" if ranked == sum(1 for r in div if r["n_stores"] >= 300) else "FAIL", "C 무결성", f"metric_diversity 순위는 점포 300곳 이상 동에만({ranked}개)")

    # 경쟁 요약
    for scope, want in (("city", 14), ("gu", 70), ("dong", None)):
        n = api.count("metric_comp_summary", {"scope_type": f"eq.{scope}"})
        if want is not None:
            rec("OK" if n == want else "FAIL", "C 무결성", f"metric_comp_summary {scope} 행 {n}개(기대 {want})")
        else:
            rec("INFO", "C 무결성", f"metric_comp_summary dong 행 {n:,}개")
    n = api.count("metric_comp_summary", {"percentile": "lt.0"}) + api.count("metric_comp_summary", {"percentile": "gt.100"})
    rec("OK" if n == 0 else "FAIL", "C 무결성", f"metric_comp_summary: 백분위가 0~100 밖인 행 {n}개")
    n = api.count("metric_comp_summary", {"grade": "not.in.(낮음,보통,높음)"})
    rec("OK" if n == 0 else "FAIL", "C 무결성", f"metric_comp_summary: 등급이 낮음/보통/높음이 아닌 행 {n}개")
    rec("OK" if counts["metric_lq"] == 70 else "FAIL", "C 무결성", f"metric_lq {counts['metric_lq']}행(기대 5개 구 × 14종 = 70)")

    # 인구·연령·유동인구
    pop = {r["adong_code"]: r["population"] for r in dong}
    bad = []
    for r in api.rows("dong_population_age", {"select": "*", "limit": 200}):
        s = sum(r[k] for k in r if k.startswith("age_") and k != "age_sex")
        if s != r["total"] or r["total"] != pop.get(r["adong_code"]) or r["male"] + r["female"] != r["total"]:
            bad.append(r["adong_code"])
    rec("OK" if not bad else "FAIL", "C 무결성", "dong_population_age: 연령 합 = 총인구 = dong_population 인구, 남+여 = 총인구(96/96)" if not bad else f"dong_population_age: 합계가 안 맞는 동 {bad[:5]}")
    fl = api.rows("dong_floating_population", {"select": "*", "limit": 200})
    worst = max(max(abs(r["male"] + r["female"] - r["floating_total"]),
                    abs(sum(r[k] for k in ("age_10s", "age_20s", "age_30s", "age_40s", "age_50s", "age_60_up")) - r["floating_total"])) for r in fl)
    rec("OK" if worst <= 5 else "FAIL", "C 무결성", f"dong_floating_population: 남녀·연령 합과 총합의 최대 차이 {worst}명(원본 반올림 허용 5명)")
    months = {r["base_month"] for r in fl}
    rec("INFO", "C 무결성", f"dong_floating_population 기준월 {sorted(months)}, 합계 {sum(r['floating_total'] for r in fl):,}명")

    # 사업체·폐업자
    n = api.count("dong_business_stats", {"establishments": "lt.0"}) + api.count("dong_business_stats", {"workers": "lt.0"})
    rec("OK" if n == 0 else "FAIL", "C 무결성", f"dong_business_stats: 음수 값 {n}행")
    nx = api.count("dong_business_stats", {"flag": "eq.X"})
    # 사업체만 공개하고 종사자만 비밀보장인 경우는 정상. 둘 다 값이 있는데 X 표시가 있으면 합산하는 동 중 한쪽이 비밀보장이었던 불완전한 합이다.
    nv = api.count("dong_business_stats", {"flag": "eq.X", "establishments": "not.is.null", "workers": "not.is.null"})
    rec("OK" if nv == 0 else "FAIL", "C 무결성", f"dong_business_stats: 비밀보장('X') 표시 {nx}행, 그중 사업체·종사자가 둘 다 값이 있는(불완전한 합 의심) 행 {nv}개")
    yrs = Counter()
    for r in api.rows("dong_business_stats", {"select": "year,adong_code", "industry": "eq.합계", "order": "year,adong_code", "limit": 1000}):
        yrs[r["year"]] += 1
    rec("INFO", "C 무결성", f"dong_business_stats '합계' 산업 행 수(동 수) 연도별 {dict(sorted(yrs.items()))} (2020은 진월동, 2024는 남구 17개 동 자료가 없어 적은 것이 정상)")
    clo = api.rows("gu_closure_stats", {"select": "*", "limit": 100})
    bad = [f"{r['sigungu_code']} {r['year']}" for r in clo
           if r["closed_total"] != r["closed_corp"] + r["closed_indiv"] or r["closed_indiv"] != r["closed_indiv_general"] + r["closed_indiv_simple"] + r["closed_indiv_exempt"]]
    rec("OK" if not bad and len(clo) == 15 else "FAIL", "C 무결성", f"gu_closure_stats: 15행, 총계 = 법인+개인, 개인 = 일반+간이+면세" if not bad and len(clo) == 15 else f"gu_closure_stats: 문제 {bad or len(clo)}")

    # 트렌드 영상·관리자
    tv = api.rows("trend_videos", {"select": "platform,video_id,review_status,embeddable", "limit": 200})
    dup = [k for k, v in Counter((r["platform"], r["video_id"]) for r in tv).items() if v > 1]
    rec("OK" if not dup else "FAIL", "C 무결성", f"trend_videos: (플랫폼, 영상 ID) 중복 {len(dup)}건, 검수 상태 {dict(Counter(r['review_status'] for r in tv))}")
    n = api.count("members", {"password_hash": "is.null"})
    rec("OK" if n == 0 else "FAIL", "C 무결성", f"members: 비밀번호 해시가 비어 있는(null) 행 {n}개")
    n = sum(counts.get(t, 0) for t in ("admin_users", "admin_audit_log", "access_grants", "content_request_events"))
    rec("INFO", "C 무결성", f"관리자 표 4개의 행 합계 {n}(비어 있음). 검사 제약(access_grants_target_check 등)은 쓰기 없이 확인할 수 없음")


# ───────────────── D. 문서 ─────────────────
def check_docs(counts, sp):
    md = (ROOT / "docs" / "DB설계서.md").read_text(encoding="utf-8")
    sec = md[md.index("## 1."):md.index("## 2.")]
    doc = {}
    for m in re.finditer(r"^\| `(\w+)` \|.*\| (\d+) \| ([\d,]+)(?: \(.*\))? \|$", sec, re.M):
        doc[m.group(1)] = (int(m.group(2)), int(m.group(3).replace(",", "")))
    if set(doc) != set(sp):
        rec("FAIL", "D 문서", f"설계서 1절의 표 목록이 다름: 문서에만 {sorted(set(doc) - set(sp))}, 설계에만 {sorted(set(sp) - set(doc))}")
    bad = [t for t, (c, r) in doc.items() if t in sp and (c != len(sp[t].columns) or r != counts.get(t))]
    if bad:
        rec("FAIL", "D 문서", f"설계서 1절의 컬럼 수·행 수가 DB와 다른 표: {bad}")
    if set(doc) == set(sp) and not bad:
        rec("OK", "D 문서", f"docs/DB설계서.md 1절이 DB와 같음(표 {len(doc)}개의 컬럼 수·행 수)")
    ver = re.search(r"문서 버전: (\S+)", md)
    rec("INFO", "D 문서", f"설계서 버전 {ver.group(1) if ver else '?'}, 설계 표 {len(D.ORDER)}개")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    api = Api(load_env())
    sp = S.parse_migrations()
    spec_db = api.schema()
    check_structure(api, spec_db, sp)
    counts = check_rowcounts(api, sp)
    check_integrity(api, counts)
    check_docs(counts, sp)
    rec("WARN", "E 못 하는 것", "RLS 켜짐 여부는 읽을 수 없음. Supabase SQL Editor에서 확인: select tablename, rowsecurity from pg_tables where schemaname='public' order by 1;  (모두 true여야 함)")
    rec("WARN", "E 못 하는 것", "인덱스는 읽을 수 없음. SQL Editor에서 확인: select tablename, indexname from pg_indexes where schemaname='public' order by 1,2;")
    order = {"FAIL": 0, "WARN": 1, "OK": 2, "INFO": 3}
    mark = {"OK": "✔", "FAIL": "✘", "WARN": "!", "INFO": "·"}
    area = None
    for level, a, msg in sorted(RESULTS, key=lambda r: (r[1], order[r[0]])):
        if a != area:
            print(f"\n[{a}]")
            area = a
        print(f"  {mark[level]} {level:<4} {msg}")
    c = Counter(r[0] for r in RESULTS)
    print(f"\n요약: 통과 {c['OK']} · 실패 {c['FAIL']} · 경고 {c['WARN']} · 참고 {c['INFO']}")
    return 1 if c["FAIL"] else 0


if __name__ == "__main__":
    sys.exit(main())

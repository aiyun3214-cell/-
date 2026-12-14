"""필요한 데이터를 Supabase에 적재한다. 기본은 dry-run(검사만, 아무것도 쓰지 않음). 쓰려면 --apply.

적재 대상 (웹사이트 `python -m app.loader`와 같은 규칙으로 만든다. 상권분석 보고서가 읽는 표 위주):
  stores              상가(상권)정보 광주 5개 구 점포   ← 전남광주 CSV(2026-09)에서 시군구코드 5개만
  store_road          점포의 도로명                      ← 같은 CSV의 도로명주소
  dong_population     행정동 인구·세대수 96개            ← 웹사이트 저장소 data/dong_population.csv
  data_meta           적재 정보
  dong_population_age 행정동 연령대별 인구 96개           ← 행안부 API(15097972) 최신 월
  trend_videos        트렌드 영상 목록 10건              ← 웹사이트 저장소 data/trend_videos.json
  dong_floating_population 행정동 유동인구 96개(2026-09)  ← data/광주_동별_유동인구.xlsx (표는 20261204_b SQL로 먼저 만든다)
적재하지 않는 것: metric_* 6개(격자·경쟁·다양성·입지계수 계산 결과). 웹사이트의 분석 코드(pandas)로 계산해야 한다.
                  상권분석 보고서(report.py)는 stores, store_road, dong_population만 읽는다.

실행:  .venv\\Scripts\\python.exe -I data\\load_to_supabase.py            (검사만)
       .venv\\Scripts\\python.exe -I data\\load_to_supabase.py --apply    (검사 통과 후 적재)
       --only stores,dong_population  처럼 일부만 고를 수 있다.
키는 .env 에서만 읽고 출력하지 않는다.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
# 이 PC에만 있는 입력 경로. 다른 PC에서는 환경변수로 바꾼다(DB/README.md 참고).
#   SSG_ANALYSIS_DIR  분석 프로젝트 폴더(상가정보 원본 CSV와 팀 분석 결과가 있는 곳)
#   SSG_STORE_CSV     상가(상권)정보 전남광주 CSV 파일 경로(지정하면 위 폴더보다 우선)
#   SSG_WEB_REPO      웹사이트 저장소 복사본(origin/main에서 인구 CSV·트렌드 영상 JSON을 읽음). 없으면 이 폴더의 부모 폴더에서 읽는다
OTHER = Path(os.environ.get("SSG_ANALYSIS_DIR", r"C:\Users\user\Desktop\실전프로젝트"))
STORE_CSV = Path(os.environ["SSG_STORE_CSV"]) if os.environ.get("SSG_STORE_CSV") else (
    OTHER / "data" / "raw" / "소상공인시장진흥공단_상가(상권)정보_20260930" / "소상공인시장진흥공단_상가(상권)정보_전남광주_202609.csv")
REPO = Path(os.environ["SSG_WEB_REPO"]) if os.environ.get("SSG_WEB_REPO") else None
GU = {"12210": "동구", "12240": "서구", "12270": "남구", "12300": "북구", "12330": "광산구"}
EXPECT_GU = {"12210": 9490, "12240": 17779, "12270": 9096, "12300": 20947, "12330": 19133}   # 실전프로젝트 수집 로그·R1 검증 기준
BASE_MONTH = "2026-09"

COLUMN_MAP = {"상가업소번호": "store_id", "상호명": "name", "지점명": "branch",
              "상권업종대분류코드": "large_code", "상권업종대분류명": "large_name",
              "상권업종중분류코드": "mid_code", "상권업종중분류명": "mid_name",
              "상권업종소분류코드": "sub_code", "상권업종소분류명": "sub_name",
              "시군구코드": "sigungu_code", "시군구명": "sigungu_name",
              "행정동코드": "adong_code", "행정동명": "adong_name", "경도": "lon", "위도": "lat"}
LIMITS = {"stores": {"store_id": 30, "region": 10, "sigungu_code": 5, "sigungu_name": 20, "adong_code": 10, "adong_name": 30,
                     "large_code": 4, "large_name": 20, "mid_code": 6, "mid_name": 40, "sub_code": 8, "sub_name": 60,
                     "name": 200, "branch": 100},
          "store_road": {"store_id": 30, "road": 60},
          "dong_population": {"adong_code": 10, "sigungu_code": 5, "adong_name": 30, "base_month": 7},
          "trend_videos": {"url": 500, "platform": 12, "kind": 10, "video_id": 60, "title": 200, "thumbnail_url": 500,
                           "meta_source": 10, "field": 20, "embed_url": 500, "analysis_model": 60}}


def load_env():
    env = {}
    for line in (ROOT / ".env").read_text(encoding="utf-8").splitlines():
        m = re.match(r"\s*([A-Z_0-9]+)\s*=\s*(.*)", line)
        if m:
            env[m.group(1)] = m.group(2).strip().strip("\"'")
    return env


# ─────────────── 자료 만들기 ───────────────
def build_stores():
    rows, seen, dropped = [], set(), {"좌표없음": 0, "중복": 0, "다른지역": 0}
    with STORE_CSV.open(encoding="utf-8-sig", newline="") as f:
        rd = csv.DictReader(f)
        for r in rd:
            if r["시군구코드"] not in GU:
                dropped["다른지역"] += 1
                continue
            try:
                lat, lon = float(r["위도"]), float(r["경도"])
            except ValueError:
                dropped["좌표없음"] += 1
                continue
            sid = r["상가업소번호"]
            if sid in seen:
                dropped["중복"] += 1
                continue
            seen.add(sid)
            row = {COLUMN_MAP[k]: r[k] for k in COLUMN_MAP if k not in ("위도", "경도")}
            row.update(region="광주", lat=lat, lon=lon)
            for k in ("name", "branch"):
                row[k] = row[k] or None
            road_toks = (r["도로명주소"] or "").split()
            road = road_toks[2] if len(road_toks) >= 4 else (road_toks[-1] if road_toks else None)
            rows.append((row, {"store_id": sid, "road": road}))
    return [a for a, _ in rows], [b for _, b in rows], dropped


def git_show(path: str) -> bytes:
    """웹사이트 저장소의 파일을 읽는다. SSG_WEB_REPO 가 있으면 그 저장소의 origin/main 에서, 없으면 이 폴더의 부모 폴더
    (팀 저장소 안의 DB/ 폴더에서 돌릴 때 부모가 저장소 최상위)에서 읽는다."""
    if REPO is not None:
        return subprocess.run(["git", "-c", "core.quotepath=off", "show", f"origin/main:{path}"], cwd=REPO,
                              capture_output=True, check=True).stdout
    f = ROOT.parent / path
    if not f.is_file():
        raise SystemExit(f"웹사이트 저장소 파일을 찾지 못했습니다: {f}\nSSG_WEB_REPO 환경변수에 웹사이트 저장소 복사본 경로를 지정하세요.")
    return f.read_bytes()


def build_population():
    text = git_show("웹사이트/data/dong_population.csv").decode("utf-8-sig")
    out = []
    for r in csv.DictReader(text.splitlines()):
        out.append({"adong_code": r["adong_code"], "sigungu_code": r["sigungu_code"], "adong_name": r["adong_name"],
                    "population": int(r["population"]), "households": int(r["households"]), "base_month": r["base_month"]})
    return out


def odcloud_get(url, key):
    req = urllib.request.Request(url + ("&" if "?" in url else "?") + urllib.parse.urlencode({"serviceKey": key}))
    return json.loads(urllib.request.urlopen(req, timeout=60).read().decode("utf-8"))


def build_age(key):
    doc = json.loads(urllib.request.urlopen("https://infuser.odcloud.kr/oas/docs?namespace=15097972/v1", timeout=60).read().decode("utf-8"))
    found = []
    for path, ops in doc["paths"].items():
        m = re.search(r"_(\d{8})\s*$", (ops.get("get") or {}).get("summary", ""))
        if m:
            found.append((m.group(1), path))
    date, path = max(found)
    rows, page = [], 1
    while True:
        d = odcloud_get(f"https://api.odcloud.kr/api{path}?page={page}&perPage=1000&returnType=JSON", key)
        rows += d["data"]
        if len(rows) >= d["totalCount"] or not d["data"]:
            break
        page += 1
    pat = re.compile(r"^(\d+)세(?:\s*이상)?\s*(남자|여자)$")
    out = []
    for r in rows:
        code = str(r["행정기관코드"])
        if code[:5] not in GU:
            continue
        age, sex = [0] * 10, {"m": [0] * 10, "f": [0] * 10}
        for k, v in r.items():
            m = pat.match(k)
            if m:
                g = min(9, int(m.group(1)) // 10)
                age[g] += int(v)
                sex["m" if m.group(2) == "남자" else "f"][g] += int(v)
        assert sum(age) == r["계"], r["읍면동명"]
        row = {"adong_code": code[:8], "base_month": f"{date[:4]}-{date[4:6]}", "sigungu_code": code[:5], "adong_name": r["읍면동명"],
               "total": r["계"], "male": r["남자"], "female": r["여자"], "age_sex": sex}
        for i, n in enumerate(["00_09", "10_19", "20_29", "30_39", "40_49", "50_59", "60_69", "70_79", "80_89", "90_up"]):
            row["age_" + n] = age[i]
        out.append(row)
    return out, date


def read_xlsx_rows(path: Path, sheet: str = "sheet1") -> list[list[str | None]]:
    """openpyxl 없이 xlsx 한 시트를 읽는다(문자열은 inlineStr 또는 sharedStrings 모두 처리)."""
    import zipfile
    import xml.etree.ElementTree as ET
    ns = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
    tag = "{%s}" % ns["m"]
    z = zipfile.ZipFile(path)
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        shared = ["".join(t.text or "" for t in si.iter(tag + "t")) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).findall("m:si", ns)]
    rows = []
    for r in ET.fromstring(z.read(f"xl/worksheets/{sheet}.xml")).iter(tag + "row"):
        vals = []
        for c in r.findall("m:c", ns):
            v = c.find("m:v", ns)
            if c.get("t") == "inlineStr":
                vals.append("".join(x.text or "" for x in c.iter(tag + "t")))
            elif v is None:
                vals.append(None)
            else:
                vals.append(shared[int(v.text)] if c.get("t") == "s" else v.text)
        rows.append(vals)
    return rows


FLOAT_XLSX = ROOT / "data" / "광주_동별_유동인구.xlsx"


def build_floating(pop):
    """소상공인365 지역별 유동인구현황(광주 96개 동, 월 값). 구·동 이름으로 행정동 코드를 붙인다."""
    rows = read_xlsx_rows(FLOAT_XLSX)
    note = next((r[0] for r in rows if r and r[0] and str(r[0]).startswith("출처")), "")
    m = re.search(r"기준월:\s*(\d{4})년\s*(\d{1,2})월", note)
    if not m:
        raise SystemExit("유동인구 파일에서 기준월을 찾지 못했습니다(출처 줄의 '기준월: 2026년 9월').")
    base = f"{m.group(1)}-{int(m.group(2)):02d}"
    gu_by_name = {v: k for k, v in GU.items()}
    code = {(p["sigungu_code"], p["adong_name"]): p["adong_code"] for p in pop}
    out, miss = [], []
    for r in rows[1:]:
        if not r or r[0] not in gu_by_name:
            continue
        sg = gu_by_name[r[0]]
        if (sg, r[1]) not in code:
            miss.append((r[0], r[1]))
            continue
        n = [int(x) for x in r[2:12]]
        out.append({"adong_code": code[(sg, r[1])], "base_month": base, "sigungu_code": sg, "adong_name": r[1],
                    "floating_total": n[0], "store_count": n[1], "male": n[2], "female": n[3],
                    "age_10s": n[4], "age_20s": n[5], "age_30s": n[6], "age_40s": n[7], "age_50s": n[8], "age_60_up": n[9]})
    return out, base, miss


def build_trend():
    data = json.loads(git_show("웹사이트/data/trend_videos.json").decode("utf-8"))
    out = []
    for d in sorted(data, key=lambda x: x["id"]):
        row = {k: d.get(k) for k in ("url", "platform", "kind", "video_id", "title", "thumbnail_url", "meta_source", "field",
                                     "rank", "embed_url", "embeddable", "analysis_model", "analysis_at", "created_at", "fetched_at")}
        aj = d.get("analysis_json")
        row["analysis_json"] = json.dumps(aj, ensure_ascii=False) if isinstance(aj, (dict, list)) else aj
        row["embeddable"] = int(row["embeddable"] if row["embeddable"] is not None else 1)
        out.append({k: v for k, v in row.items() if not (k == "created_at" and v is None)})
    return out


# ─────────────── 검사 ───────────────
def check_lengths(table, rows):
    bad = []
    for col, lim in LIMITS.get(table, {}).items():
        mx = max((len(str(r[col])) for r in rows if r.get(col) is not None), default=0)
        if mx > lim:
            bad.append(f"{col} 최대 {mx}자 > 허용 {lim}자")
    return bad


class Supa:
    def __init__(self, env):
        self.root = "https://" + urllib.parse.urlparse(env["SUPABASE_URL"]).netloc
        k = env["SUPABASE_SERVICE_ROLE_KEY"]
        self.h = {"apikey": k, "Authorization": "Bearer " + k, "Content-Type": "application/json"}

    def count(self, table):
        req = urllib.request.Request(f"{self.root}/rest/v1/{table}?select=*&limit=0", headers={**self.h, "Prefer": "count=exact"})
        try:
            return int(urllib.request.urlopen(req, timeout=60).headers["Content-Range"].split("/")[-1])
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "표 없음(SQL 먼저 실행)"
            raise

    def upsert(self, table, rows, conflict, batch):
        for i in range(0, len(rows), batch):
            part = rows[i:i + batch]
            req = urllib.request.Request(f"{self.root}/rest/v1/{table}?on_conflict={conflict}", data=json.dumps(part).encode("utf-8"),
                                         headers={**self.h, "Prefer": "resolution=merge-duplicates,return=minimal"}, method="POST")
            try:
                urllib.request.urlopen(req, timeout=120)
            except urllib.error.HTTPError as e:
                raise SystemExit(f"{table} {i}~{i + len(part)}행 저장 실패 HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:300]}")
            print(f"    {table}: {min(i + batch, len(rows)):,}/{len(rows):,}", end="\r")
        print()


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--only", default="")
    args = ap.parse_args()
    only = set(filter(None, args.only.split(",")))
    want = lambda t: not only or t in only
    env = load_env()
    sb = Supa(env)
    problems: list[str] = []
    plan: list[tuple[str, list, str, int]] = []   # (표, 행, 충돌 키, 묶음 크기)

    if want("stores") or want("store_road") or want("data_meta"):
        stores, roads, dropped = build_stores()
        per = {c: sum(1 for s in stores if s["sigungu_code"] == c) for c in GU}
        print(f"[stores] {len(stores):,}행 | 제외 {dropped} | 구별 {per}")
        if per != EXPECT_GU:
            problems.append(f"구별 점포 수가 기대와 다릅니다: 기대 {EXPECT_GU}")
        problems += [f"stores: {m}" for m in check_lengths("stores", stores)]
        problems += [f"store_road: {m}" for m in check_lengths("store_road", roads)]
        print(f"[store_road] {len(roads):,}행 | 도로명 있음 {sum(1 for r in roads if r['road']):,}")
        pop_for_check = None
        if want("stores"):
            plan.append(("stores", stores, "store_id", 2000))
        if want("store_road"):
            plan.append(("store_road", roads, "store_id", 5000))
    if want("dong_population") or want("data_meta"):
        pop = build_population()
        print(f"[dong_population] {len(pop)}행 | 인구 합계 {sum(p['population'] for p in pop):,}")
        problems += [f"dong_population: {m}" for m in check_lengths("dong_population", pop)]
        if len(pop) != 96:
            problems.append("행정동 인구가 96행이 아닙니다.")
        if want("stores"):
            miss = {s["adong_code"] for s in stores} - {p["adong_code"] for p in pop}
            print(f"  인구 자료에 없는 행정동: {len(miss)}개")
            if miss:
                problems.append(f"인구 자료에 없는 행정동 {sorted(miss)[:5]}")
        if want("dong_population"):
            plan.append(("dong_population", pop, "adong_code", 200))
    if want("data_meta"):
        meta = [{"key": "base_month", "value": BASE_MONTH}, {"key": "source_file", "value": STORE_CSV.name},
                {"key": "loaded_at", "value": datetime.now().isoformat(timespec="seconds")},
                {"key": "store_rows", "value": str(len(stores))}, {"key": "population_month", "value": pop[0]["base_month"]}]
        print(f"[data_meta] {len(meta)}행")
        plan.append(("data_meta", meta, "key", 50))
    if want("dong_population_age"):
        age, date = build_age(env["DATA_GO_KR_SERVICE_KEY"])
        tot = sum(a["total"] for a in age)
        print(f"[dong_population_age] {len(age)}행 | 기준 {date} | 인구 합계 {tot:,}")
        if len(age) != 96:
            problems.append("연령 인구가 96행이 아닙니다.")
        plan.append(("dong_population_age", age, "adong_code,base_month", 100))
    if want("dong_floating_population"):
        fl, fl_month, fl_miss = build_floating(build_population())
        print(f"[dong_floating_population] {len(fl)}행 | 기준 {fl_month} | 유동인구 합계 {sum(f['floating_total'] for f in fl):,}")
        if len(fl) != 96 or fl_miss:
            problems.append(f"유동인구 행이 96개가 아니거나 행정동 코드를 못 찾았습니다: {fl_miss[:5]}")
        # 원본의 반올림 때문에 남녀·연령 합이 총합과 조금 다를 수 있다. 크게 다르면 파일이 잘못된 것이다.
        worst = max(max(abs(f["male"] + f["female"] - f["floating_total"]),
                        abs(sum(f[k] for k in ("age_10s", "age_20s", "age_30s", "age_40s", "age_50s", "age_60_up")) - f["floating_total"])) for f in fl)
        print(f"  남녀·연령 합과 총합의 최대 차이 {worst}명 (원본 반올림)")
        if worst > 5:
            problems.append(f"유동인구 합계 차이가 {worst}명으로 큽니다. 파일을 확인하세요.")
        plan.append(("dong_floating_population", fl, "adong_code,base_month", 100))
    if want("trend_videos"):
        tv = build_trend()
        print(f"[trend_videos] {len(tv)}행")
        problems += [f"trend_videos: {m}" for m in check_lengths("trend_videos", tv)]
        plan.append(("trend_videos", tv, "platform,video_id", 50))

    print("\n현재 Supabase 행 수:", {t: sb.count(t) for t, *_ in plan})
    if problems:
        print("\n문제:")
        for p in problems:
            print("  -", p)
        raise SystemExit("문제가 있어 적재하지 않습니다.")
    if not args.apply:
        print("\n검사 통과. dry-run이라 아무것도 쓰지 않았습니다. 적재하려면 --apply 를 붙이세요.")
        return
    print("\n적재 시작")
    for table, rows, conflict, batch in plan:
        sb.upsert(table, rows, conflict, batch)
    print("\n적재 후 행 수:", {t: sb.count(t) for t, *_ in plan})


if __name__ == "__main__":
    main()

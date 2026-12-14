"""사업체·종사자(동 단위)와 폐업자(구 단위) 파일을 정리해 Supabase에 적재한다. 기본은 검사만(dry-run), 쓰려면 --apply.

입력(모두 data/ 폴더, KOSIS에서 받은 CSV):
  산업별*_사업체수_및_종사자수_*.csv  5개(서구·동구·북구·남구·광산구, 동별, 2020~2024. 남구는 2020~2023)
  9.8.16__폐업자_현황_Ⅶ__시·군·구_*.csv  (광주 5개 구, 2023~2025년, 연 단위)
출력 표: dong_business_stats(동×연도×산업), gu_closure_stats(구×연도)  ← supabase/migrations/20261205_a_*.sql 로 먼저 만든다.

정리 규칙
  - 행정동 코드는 dong_population의 (구, 동 이름)으로 붙인다. 북구 중흥2동·중흥3동은 2024년에 중흥동으로 통합되어, 중흥동으로 합산한다(note에 표시).
  - 값이 '-'(해당 없음)인 행은 넣지 않고, 'X'/'Ⅹ'(비밀보장)는 값 없이 flag='X'로 넣는다.
  - 산업 이름은 KOSIS 대분류 이름으로 통일한다(공백·쉼표·알파벳 머리표 차이를 없앰).
  - 파일의 '합계' 행과 동 합산이 다르면 중단한다.
실행:  .venv\\Scripts\\python.exe -I data\\load_business_stats.py            (검사만)
       .venv\\Scripts\\python.exe -I data\\load_business_stats.py --apply    (표를 만든 뒤 적재)
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import re
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
GU_NAME = {"12210": "동구", "12240": "서구", "12270": "남구", "12300": "북구", "12330": "광산구"}
GU_CODE = {v: k for k, v in GU_NAME.items()}
SRC_BIZ = "KOSIS 산업별 동별 사업체수 및 종사자수"
SRC_CLOSE = "KOSIS 폐업자 현황(시·군·구)"


def load_loader():
    spec = importlib.util.spec_from_file_location("lts", DATA / "load_to_supabase.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def read_csv(path: Path):
    for enc in ("utf-8-sig", "cp949"):
        try:
            return list(csv.reader(path.read_text(encoding=enc).splitlines()))
        except UnicodeDecodeError:
            continue
    raise SystemExit(f"인코딩을 읽지 못했습니다: {path.name}")


def parse_num(s):
    """(값, 표시). 숫자면 (정수, None), '-'는 (None,'-'), 'X'/'Ⅹ'는 (None,'X')."""
    s = (s or "").strip()
    if s in ("-", ""):
        return None, "-"
    if s in ("X", "Ⅹ", "x"):
        return None, "X"
    return int(float(s.replace(",", ""))), None


ALIAS = {"사업시설관리및사업지원및임대서비스업": "사업시설관리사업지원및임대서비스업"}   # 북구 파일만 표기가 다름(같은 산업 N)


def key(s: str) -> str:
    k = re.sub(r"[\s,·]", "", re.sub(r"^[A-Z]\.\s*", "", s))
    return ALIAS.get(k, k)


# ─────────────── 동 단위 사업체·종사자 ───────────────
def build_dong_stats(pop):
    code = {(GU_NAME[p["sigungu_code"]], p["adong_name"]): p["adong_code"] for p in pop}
    cells = defaultdict(lambda: {"est": None, "wk": None, "male": None, "female": None, "fceo": None, "flags": set(), "parts": set(), "supp": set()})
    gu_total = {}            # (구, 연도) → 파일의 합계 행 사업체수
    industry_name: dict[str, str] = {}
    files = sorted(DATA.glob("산업별*.csv"))
    if len(files) != 5:
        raise SystemExit(f"산업별 파일이 5개가 아닙니다({len(files)}개).")

    def put(gu, dong, year, ind, metric, sub, token):
        val, flag = parse_num(token)
        if dong == "합계":
            if ind == "합계" and metric == "사업체" and sub == "소계" and val is not None:
                gu_total[(gu, year)] = val
            return
        name = dong
        if gu == "북구" and dong in ("중흥2동", "중흥3동"):
            name = "중흥동"
        c = code.get((gu, name))
        if c is None:
            raise SystemExit(f"행정동 코드를 찾지 못했습니다: {gu} {dong}")
        cell = cells[(c, int(year), ind)]
        cell["parts"].add(dong)
        field = {("사업체", "소계"): "est", ("종사자", "소계"): "wk", ("종사자", "남"): "male", ("종사자", "여"): "female",
                 ("사업체", "여성대표자"): "fceo"}.get((metric, sub))
        if field is None:
            return
        if val is None:
            cell["flags"].add(flag)
            if flag == "X" and field:
                cell["supp"].add(field)   # 합산하는 동 중 한쪽이 비밀보장이면 합이 일부만 더해지므로 이 칸은 비운다
        else:
            cell[field] = (cell[field] or 0) + val

    for f in files:
        rows = read_csv(f)
        if len(rows[0]) == 8:   # 세로형(남구): 행정구역, 산업(1)~(3), 2020~2023
            for r in rows[1:]:
                ind = key(r[1])
                industry_name.setdefault(ind, re.sub(r"\s+", " ", r[1]).strip())
                metric = "사업체" if r[2].startswith("사업체") else "종사자"
                sub = r[3].replace(" ", "")
                for y, t in zip(rows[0][4:], r[4:]):
                    put("남구", r[0], y, ind, metric, sub, t)
        else:                   # 가로형: 머리글 4줄(연도, 산업, 지표, 세부)
            h0, h1, h2, h3 = rows[:4]
            names = [r[0] for r in rows[4:]]
            gu = "서구" if "양동" in names else "동구" if "충장동" in names else "북구" if "용봉동" in names else "광산구"
            for r in rows[4:]:
                for i in range(1, len(r)):
                    ind = key(h1[i])
                    metric = "사업체" if h2[i].startswith("사업체") else "종사자"
                    put(gu, r[0], h0[i], ind, metric, h3[i].replace(" ", ""), r[i])
    # 산업 이름 통일(남구 세로형 파일의 이름이 가장 완전하다)
    known = {k: v for k, v in industry_name.items()}
    out, unresolved = [], set()
    for (c, y, ind), cell in sorted(cells.items()):
        if ind not in known:
            unresolved.add(ind)
            continue
        for fld in cell["supp"]:
            cell[fld] = None
        has = [cell[k] is not None for k in ("est", "wk", "male", "female", "fceo")]
        if not any(has) and cell["flags"] <= {"-"}:
            continue   # 전부 '-'(해당 없음)인 행은 넣지 않는다
        note = None
        flag = "X" if "X" in cell["flags"] else ("-" if cell["flags"] and not any(has[:2]) else None)
        out.append({"adong_code": c, "year": y, "industry": known[ind], "establishments": cell["est"], "workers": cell["wk"],
                    "workers_male": cell["male"], "workers_female": cell["female"], "female_ceo_establishments": cell["fceo"],
                    "flag": flag, "note": note, "source": SRC_BIZ, "_parts": sorted(cell["parts"])})
    if unresolved:
        raise SystemExit(f"산업 이름을 맞추지 못했습니다: {sorted(unresolved)}")
    # 개편 메모
    pop_by = {p["adong_code"]: p for p in pop}
    for r in out:
        nm = pop_by[r["adong_code"]]["adong_name"]
        gu = GU_NAME[pop_by[r["adong_code"]]["sigungu_code"]]
        if gu == "북구" and nm == "중흥동" and r["year"] <= 2023:
            r["note"] = "중흥2동·중흥3동 합산(2024년 중흥동으로 통합)"
        elif gu == "남구" and nm == "효덕동" and r["year"] == 2020:
            r["note"] = "진월동 분동 전 값(진월동은 2021년 신설)"
        elif gu == "남구" and nm == "진월동" and r["year"] >= 2021:
            r["note"] = "2021년 효덕동에서 분동"
    # 합계 행 대조: 동 합산 사업체수(합계 산업) = 파일의 합계 행
    sums = defaultdict(int)
    for r in out:
        if r["industry"] == "합계" and r["establishments"] is not None:
            sums[(GU_NAME[pop_by[r["adong_code"]]["sigungu_code"]], r["year"])] += r["establishments"]
    bad = [f"{g} {y}: 합계행 {gu_total[(g, str(y))] if (g, str(y)) in gu_total else '?'} / 동 합산 {v}" for (g, y), v in sums.items()
           if gu_total.get((g, str(y))) != v]
    for r in out:
        r.pop("_parts")
    return out, bad


# ─────────────── 구 단위 폐업자 ───────────────
def build_closure():
    f = next(DATA.glob("9.8.16*.csv"))
    rows = read_csv(f)
    yr, tp, sub = rows[0][2:], rows[1][2:], rows[2][2:]
    val = {}
    for r in rows[3:]:
        gu = r[1] if r[1] != "소계" else "광주"
        for i, t in enumerate(r[2:]):
            v, _ = parse_num(t)
            val[(gu, int(yr[i]), f"{tp[i]}/{sub[i]}")] = v
    out, bad = [], []
    for g in GU_CODE:
        for y in sorted({k[1] for k in val}):
            k = lambda t: val[(g, y, t)]
            rec = {"sigungu_code": GU_CODE[g], "year": y, "closed_total": k("총계/소계"), "closed_corp": k("법인/소계"),
                   "closed_indiv": k("개인사업자/소계"), "closed_indiv_general": k("개인사업자/일반사업자"),
                   "closed_indiv_simple": k("개인사업자/간이사업자"), "closed_indiv_exempt": k("개인사업자/면세사업자"), "source": SRC_CLOSE}
            if rec["closed_total"] != rec["closed_corp"] + rec["closed_indiv"]:
                bad.append(f"{g} {y}: 총계 ≠ 법인+개인")
            if rec["closed_indiv"] != rec["closed_indiv_general"] + rec["closed_indiv_simple"] + rec["closed_indiv_exempt"]:
                bad.append(f"{g} {y}: 개인 ≠ 일반+간이+면세")
            out.append(rec)
    for y in sorted({k[1] for k in val}):
        s = sum(val[(g, y, "총계/소계")] for g in GU_CODE)
        if s != val[("광주", y, "총계/소계")]:
            bad.append(f"{y}: 5개 구 합 {s} ≠ 광주 소계 {val[('광주', y, '총계/소계')]}")
    return out, bad


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    lts = load_loader()
    pop = lts.build_population()
    biz, bad1 = build_dong_stats(pop)
    clo, bad2 = build_closure()
    by_year = defaultdict(int)
    for r in biz:
        by_year[r["year"]] += 1
    flags = defaultdict(int)
    for r in biz:
        flags[r["flag"]] += 1
    print(f"[dong_business_stats] {len(biz):,}행 | 연도별 {dict(sorted(by_year.items()))} | flag {dict(flags)} | 동 {len({r['adong_code'] for r in biz})}개 | 산업 {len({r['industry'] for r in biz})}종")
    print(f"[gu_closure_stats] {len(clo)}행 | 연도 {sorted({r['year'] for r in clo})}")
    problems = bad1 + bad2
    if len({r["adong_code"] for r in biz}) != 96:
        problems.append("동이 96개가 아닙니다.")
    for p in problems:
        print("  문제:", p)
    if problems:
        raise SystemExit("검증에 문제가 있어 적재하지 않습니다.")
    print("검증 통과: 동 합산 = 파일 합계 행(모든 구·연도), 폐업자 총계 = 법인+개인, 개인 = 일반+간이+면세, 5개 구 합 = 광주 소계")
    if not args.apply:
        print("검사만 했습니다. 표를 만든 뒤 --apply 로 적재하세요.")
        return
    env = lts.load_env()
    sb = lts.Supa(env)
    print("적재 전 행 수:", {"dong_business_stats": sb.count("dong_business_stats"), "gu_closure_stats": sb.count("gu_closure_stats")})
    sb.upsert("gu_closure_stats", clo, "sigungu_code,year", 100)
    sb.upsert("dong_business_stats", biz, "adong_code,year,industry", 1000)
    print("적재 후 행 수:", {"dong_business_stats": sb.count("dong_business_stats"), "gu_closure_stats": sb.count("gu_closure_stats")})


if __name__ == "__main__":
    main()

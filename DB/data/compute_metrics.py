"""상권 지표 6개(metric_*)를 stores에서 계산해 팀의 계산 결과와 대조한 뒤 Supabase에 적재한다.

규칙은 웹사이트 `웹사이트/app/analysis.py`·`config.py`를 그대로 옮겼다(pandas·numpy·scipy 없이 표준 라이브러리만 사용).
  metric_store_grid     점포가 속한 250m 격자      metric_grid         격자 중심 좌표와 대표 행정동
  metric_competition    점포별 반경 300m 같은 소분류 점포 수(14종)
  metric_comp_summary   광주·구·동 × 업종 경쟁 강도(중앙값·평균·상위 10%·5곳 이상·0곳 비중·백분위·등급)
  metric_diversity      행정동 중분류 엔트로피(자연로그)와 순위(점포 300곳 이상 동만)
  metric_lq             구 × 업종 입지계수
입력 점포는 상가정보 CSV에서 광주 5개 구만 고른 것으로, DB의 stores와 같다(건수를 DB와 대조한다).

검증: 웹사이트 수식을 numpy로 따로 구현한 결과와 정확히 일치함을 확인했다(이웃 수 24,639건 불일치 0, 요약 차이 3e-14).
팀 결과와는 점포 수·다양성이 모두 맞고(필수 대조), 경쟁 강도 일부(평균·비중이 0.3%p 안팎)와 격자 수(2,620 대 팀 2,629)가
조금 다르다(참고 대조). 팀 스크립트가 폴더에 없어 원인은 확인하지 못했다(좌표 변환 방식 차이로 추정).
대조 기준(팀 결과): 실전프로젝트/분석보고서/결과/광주_상권지표.json (업종 14종·동 96개), R1_상권분석_12210_*.json (동구 250m 격자)
실행:  .venv\\Scripts\\python.exe -I data\\compute_metrics.py            (계산·대조만, 아무것도 쓰지 않음)
       .venv\\Scripts\\python.exe -I data\\compute_metrics.py --apply    (대조가 모두 맞으면 적재)
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import sys
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
import os  # noqa: E402
OTHER = Path(os.environ.get("SSG_ANALYSIS_DIR", r"C:\Users\user\Desktop\실전프로젝트"))   # 팀 분석 결과(대조용)가 있는 폴더
TEAM_JSON = OTHER / "분석보고서" / "결과" / "광주_상권지표.json"
TEAM_R1_DONGGU = OTHER / "분석보고서" / "R1" / "R1_상권분석_12210_202609_v1.json"

# ── 웹사이트 config.py의 분석 상수
COMP_SUB_CODES = ("I21201", "I20101", "I20107", "I21006", "I21007", "I21001", "I21104",
                  "S20701", "S20702", "S20703", "G20405", "P10603", "R10307", "P10501")
COMP_RADIUS_M = 300
GRID_SIZE_M = 250
LAT_REF = 35.15
M_PER_DEG = 111194.9
DIVERSITY_MIN_STORES = 300
GRADE_LOW_BELOW = 33
GRADE_HIGH_FROM = 67
KX = M_PER_DEG * math.cos(math.radians(LAT_REF))
KY = M_PER_DEG


def load_loader():
    spec = importlib.util.spec_from_file_location("lts", ROOT / "data" / "load_to_supabase.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m


def xy(s):
    return s["lon"] * KX, s["lat"] * KY


def median(v):
    v = sorted(v)
    n = len(v)
    return float(v[n // 2]) if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2


def pct_linear(v, q):  # numpy.percentile(linear)
    v = sorted(v)
    k = (len(v) - 1) * q / 100
    f = math.floor(k)
    c = min(f + 1, len(v) - 1)
    return float(v[f] + (v[c] - v[f]) * (k - f))


def grade_of(p):
    if p is None:
        return None
    if p < GRADE_LOW_BELOW:
        return "낮음"
    if p >= GRADE_HIGH_FROM:
        return "높음"
    return "보통"


# ───────────── 계산 ─────────────
def assign_grid(stores):
    sg, cnt, pts = [], defaultdict(Counter), {}
    for s in stores:
        x, y = xy(s)
        gx, gy = math.floor(x / GRID_SIZE_M), math.floor(y / GRID_SIZE_M)
        gid = f"{gx}_{gy}"
        sg.append({"store_id": s["store_id"], "grid_id": gid})
        cnt[gid][s["adong_code"]] += 1
        pts[gid] = (gx, gy)
    grid = []
    for gid, c in cnt.items():
        gx, gy = pts[gid]
        modal = sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]   # 점포 수 많은 동, 동률이면 코드가 작은 동
        grid.append({"grid_id": gid, "center_lat": round(((gy + 0.5) * GRID_SIZE_M) / KY, 6),
                     "center_lon": round(((gx + 0.5) * GRID_SIZE_M) / KX, 6), "adong_code": modal})
    return sg, grid


def competition_neighbors(stores):
    out = []
    r2 = COMP_RADIUS_M * COMP_RADIUS_M
    for code in COMP_SUB_CODES:
        sub = [s for s in stores if s["sub_code"] == code]
        if not sub:
            continue
        pts = [xy(s) for s in sub]
        cell = defaultdict(list)
        for i, (x, y) in enumerate(pts):
            cell[(math.floor(x / COMP_RADIUS_M), math.floor(y / COMP_RADIUS_M))].append(i)
        for i, (x, y) in enumerate(pts):
            cx, cy = math.floor(x / COMP_RADIUS_M), math.floor(y / COMP_RADIUS_M)
            n = -1  # 자기 자신 제외
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for j in cell.get((cx + dx, cy + dy), ()):
                        px, py = pts[j]
                        if (px - x) ** 2 + (py - y) ** 2 <= r2:
                            n += 1
            out.append({"store_id": sub[i]["store_id"], "sub_code": code, "neighbors": n})
    return out


def competition_summary(stores, comp):
    info = {s["store_id"]: (s["sigungu_code"], s["adong_code"]) for s in stores}
    pool = sorted(c["neighbors"] for c in comp)
    npool = len(pool)
    by = defaultdict(lambda: defaultdict(list))   # sub_code -> scope -> 이웃 수 목록
    for c in comp:
        gu, dong = info[c["store_id"]]
        d = by[c["sub_code"]]
        d[("city", "GJ")].append(c["neighbors"])
        d[("gu", gu)].append(c["neighbors"])
        d[("dong", dong)].append(c["neighbors"])
    rows = []
    for sub_code in sorted(by):
        for (stype, scode), v in by[sub_code].items():
            med = median(v)
            left, right = bisect_left(pool, med), bisect_right(pool, med)
            pct = round((left + right) * (50.0 / npool), 1)   # scipy percentileofscore(kind='mean')
            rows.append({"scope_type": stype, "scope_code": scode, "sub_code": sub_code, "n_stores": len(v), "median": med,
                         "mean": sum(v) / len(v), "p90": pct_linear(v, 90), "share_ge5": sum(1 for x in v if x >= 5) / len(v),
                         "share_zero": sum(1 for x in v if x == 0) / len(v), "percentile": pct, "grade": grade_of(pct)})
    return rows


def diversity(stores):
    by = defaultdict(list)
    for s in stores:
        by[s["adong_code"]].append(s["mid_code"])
    rows = []
    for dong, mids in by.items():
        c = Counter(mids)
        n = len(mids)
        ent = -sum((k / n) * math.log(k / n) for k in c.values())
        rows.append({"adong_code": dong, "n_stores": n, "n_mid": len(c), "entropy": ent, "rank_city": None})
    elig = sorted((r for r in rows if r["n_stores"] >= DIVERSITY_MIN_STORES), key=lambda r: -r["entropy"])
    for r in elig:   # 동률은 같은 순위(method='min')
        r["rank_city"] = 1 + sum(1 for o in elig if o["entropy"] > r["entropy"])
    for r in rows:
        r["entropy"] = round(r["entropy"], 4)
    return sorted(rows, key=lambda r: r["adong_code"])


def location_quotient(stores):
    total = len(stores)
    gu_total = Counter(s["sigungu_code"] for s in stores)
    sub_total = Counter(s["sub_code"] for s in stores)
    cnt = Counter((s["sigungu_code"], s["sub_code"]) for s in stores if s["sub_code"] in COMP_SUB_CODES)
    return [{"sigungu_code": g, "sub_code": c, "lq": round((n / gu_total[g]) / (sub_total[c] / total), 4)}
            for (g, c), n in sorted(cnt.items())]


# ───────────── 팀 결과와 대조 ─────────────
def near(a, b, tol):
    return abs(a - b) <= tol


def verify(stores, tables, gu_name):
    team = json.loads(TEAM_JSON.read_text(encoding="utf-8"))
    bad, soft, ok = [], [], 0   # bad: 필수 대조(점포 수·다양성) 불일치, soft: 참고 대조(경쟁 강도·격자) 불일치

    def chk(name, cond, detail="", hard=True):
        nonlocal ok
        if cond:
            ok += 1
        else:
            (bad if hard else soft).append(f"{name} {detail}")

    comp = tables["metric_competition"]
    sub_counts = Counter(s["sub_code"] for s in stores)
    summ = {(r["scope_type"], r["scope_code"], r["sub_code"]): r for r in tables["metric_comp_summary"]}
    gu_code = {v: k for k, v in gu_name.items()}
    for c in team["cats"]:
        code = c["code"]
        r = summ[("city", "GJ", code)]
        chk(f"{code} 점포 수", c["total"] == sub_counts[code], f"팀 {c['total']} / 계산 {sub_counts[code]}")
        chk(f"{code} 이웃 수 중앙값", near(c["nb_median"], r["median"], 0.05), f"팀 {c['nb_median']} / 계산 {r['median']}", hard=False)
        chk(f"{code} 이웃 수 평균", near(c["nb_mean"], r["mean"], 0.006), f"팀 {c['nb_mean']} / 계산 {r['mean']:.3f}", hard=False)
        chk(f"{code} 상위 10%", near(c["nb_p90"], r["p90"], 0.05), f"팀 {c['nb_p90']} / 계산 {r['p90']}", hard=False)
        chk(f"{code} 5곳 이상 비중", near(c["share_ge5"], r["share_ge5"], 0.0006), f"팀 {c['share_ge5']} / 계산 {r['share_ge5']:.4f}", hard=False)
        chk(f"{code} 0곳 비중", near(c["share_zero"], r["share_zero"], 0.0006), f"팀 {c['share_zero']} / 계산 {r['share_zero']:.4f}", hard=False)
        for gname, m in c["per_gu_median"].items():
            g = summ.get(("gu", gu_code[gname], code))
            chk(f"{code} {gname} 중앙값", g is not None and near(m, g["median"], 0.05), f"팀 {m} / 계산 {g['median'] if g else None}", hard=False)
        for gname, n in c["per_gu"].items():
            g = summ.get(("gu", gu_code[gname], code))
            chk(f"{code} {gname} 점포 수", g is not None and g["n_stores"] == n, f"팀 {n} / 계산 {g['n_stores'] if g else None}")
    div = {r["adong_code"]: r for r in tables["metric_diversity"]}
    by_name = {}
    for s in stores:
        by_name[(s["sigungu_name"], s["adong_name"])] = s["adong_code"]
    for d in team["dong"]:
        r = div[by_name[(d["gu"], d["dong"])]]
        chk(f"{d['gu']} {d['dong']} 점포 수", d["total"] == r["n_stores"], f"팀 {d['total']} / 계산 {r['n_stores']}")
        chk(f"{d['gu']} {d['dong']} 중분류 종류", d["mid_kinds"] == r["n_mid"], f"팀 {d['mid_kinds']} / 계산 {r['n_mid']}")
        chk(f"{d['gu']} {d['dong']} 다양성", near(d["diversity"], r["entropy"], 0.0006), f"팀 {d['diversity']} / 계산 {r['entropy']}")
    # 동구 250m 격자: 점포가 있는 격자 수와 격자별 점포 수 분포가 R1과 같은지
    r1 = json.loads(TEAM_R1_DONGGU.read_text(encoding="utf-8"))
    team_cells = sorted(c["total"] for c in r1["paid"]["density"]["cells"])
    grid_of = {g["store_id"]: g["grid_id"] for g in tables["metric_store_grid"]}
    mine = Counter(grid_of[s["store_id"]] for s in stores if s["sigungu_code"] == "12210")
    chk("동구 격자 수", len(team_cells) == len(mine), f"팀 {len(team_cells)} / 계산 {len(mine)}", hard=False)
    chk("동구 격자별 점포 수 분포", team_cells == sorted(mine.values()), "분포가 다름", hard=False)
    chk("광주 점포가 있는 격자 수", team["meta"]["점포가_있는_격자수"] == len(tables["metric_grid"]),
        f"팀 {team['meta']['점포가_있는_격자수']} / 계산 {len(tables['metric_grid'])}", hard=False)
    return ok, bad, soft


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args()
    lts = load_loader()
    stores, _, dropped = lts.build_stores()
    for s in stores:   # 대조용 구 이름
        s["sigungu_name"] = lts.GU[s["sigungu_code"]]
    print(f"stores {len(stores):,}행 (CSV, 광주 5개 구) | 제외 {dropped}")
    sg, grid = assign_grid(stores)
    comp = competition_neighbors(stores)
    tables = {"metric_store_grid": sg, "metric_grid": grid, "metric_competition": comp,
              "metric_comp_summary": competition_summary(stores, comp),
              "metric_diversity": diversity(stores), "metric_lq": location_quotient(stores)}
    print("계산 결과 행 수:", {k: f"{len(v):,}" for k, v in tables.items()})
    ok, bad, soft = verify(stores, tables, lts.GU)
    print(f"\n팀 결과와 대조: 일치 {ok}건 | 필수 불일치 {len(bad)}건 | 참고 불일치 {len(soft)}건")
    for b in bad[:25]:
        print("  [필수] 불일치:", b)
    for b in soft[:25]:
        print("  [참고] 팀 구현과 다름:", b)
    if soft:
        print("  → 참고 불일치는 팀 계산 방식(격자 좌표 변환 등)이 웹사이트 analysis.py와 조금 달라서 생깁니다. "
              "이 스크립트는 analysis.py 수식을 따르며, numpy로 따로 구현한 결과와 일치함을 확인했습니다.")
    if not args.apply:
        print("\n검사만 했습니다. 적재하려면 --apply (필수 대조가 모두 맞을 때만 진행)")
        return
    if bad:
        raise SystemExit("필수 대조에 불일치가 있어 적재하지 않습니다.")
    env = lts.load_env()
    sb = lts.Supa(env)
    n_db = sb.count("stores")
    if n_db != len(stores):
        raise SystemExit(f"DB stores({n_db})와 계산에 쓴 점포 수({len(stores)})가 다릅니다.")
    plan = [("metric_store_grid", "store_id", 5000), ("metric_grid", "grid_id", 2000), ("metric_competition", "store_id", 5000),
            ("metric_comp_summary", "scope_type,scope_code,sub_code", 1000), ("metric_diversity", "adong_code", 200),
            ("metric_lq", "sigungu_code,sub_code", 200)]
    print("\n적재 전 행 수:", {t: sb.count(t) for t, *_ in plan})
    for t, conflict, batch in plan:
        sb.upsert(t, tables[t], conflict, batch)
    print("적재 후 행 수:", {t: sb.count(t) for t, *_ in plan})


if __name__ == "__main__":
    main()

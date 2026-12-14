"""상권 지표 계산(보고서 부록 A). DB를 모르는 순수 계산부.

입력은 점포 DataFrame(models.Store와 같은 컬럼명), 출력은 DataFrame이다.
영남·순관의 계산 결과를 받으면 이 파일 대신 그 결과를 metric_* 테이블 모양으로
넘기면 된다(loader.py 참고).
"""
import numpy as np
import pandas as pd
from scipy.spatial import cKDTree
from scipy.stats import percentileofscore

from .config import (
    COMP_RADIUS_M, COMP_SUB_CODES, DIVERSITY_MIN_STORES, GRADE_HIGH_FROM,
    GRADE_LOW_BELOW, GRID_SIZE_M, LAT_REF, M_PER_DEG,
)

_KX = M_PER_DEG * np.cos(np.radians(LAT_REF))   # 경도 1도당 미터
_KY = M_PER_DEG


def to_xy(lat, lon):
    """위경도 -> 미터 (위도 35.15도 기준 평면 근사)."""
    return np.asarray(lon) * _KX, np.asarray(lat) * _KY


def grade_of(percentile: float | None) -> str | None:
    if percentile is None or np.isnan(percentile):
        return None
    if percentile < GRADE_LOW_BELOW:
        return "낮음"
    if percentile >= GRADE_HIGH_FROM:
        return "높음"
    return "보통"


# ---------------- 격자 핵심지 ----------------
def assign_grid(stores: pd.DataFrame):
    """250m 격자 배정. (store_id별 grid_id 표, 격자 중심 좌표 표)를 돌려준다."""
    x, y = to_xy(stores["lat"].to_numpy(), stores["lon"].to_numpy())
    gx = np.floor(x / GRID_SIZE_M).astype(np.int64)
    gy = np.floor(y / GRID_SIZE_M).astype(np.int64)
    grid_id = pd.Series([f"{a}_{b}" for a, b in zip(gx, gy)], index=stores.index)
    store_grid = pd.DataFrame({"store_id": stores["store_id"].to_numpy(),
                               "grid_id": grid_id.to_numpy()})

    tmp = pd.DataFrame({"grid_id": grid_id, "gx": gx, "gy": gy,
                        "adong_code": stores["adong_code"]})
    modal = (tmp.groupby(["grid_id", "adong_code"]).size().reset_index(name="n")
             .sort_values(["grid_id", "n", "adong_code"], ascending=[True, False, True])
             .drop_duplicates("grid_id")[["grid_id", "adong_code"]])
    cells = tmp.drop_duplicates("grid_id")[["grid_id", "gx", "gy"]].merge(modal, on="grid_id")
    cells["center_lat"] = ((cells["gy"] + 0.5) * GRID_SIZE_M) / _KY
    cells["center_lon"] = ((cells["gx"] + 0.5) * GRID_SIZE_M) / _KX
    grid = cells[["grid_id", "center_lat", "center_lon", "adong_code"]].round(
        {"center_lat": 6, "center_lon": 6})
    return store_grid, grid


# ---------------- 경쟁 강도 ----------------
def competition_neighbors(stores: pd.DataFrame, sub_codes=COMP_SUB_CODES,
                          radius_m: float = COMP_RADIUS_M) -> pd.DataFrame:
    """점포마다 반경 radius_m 안의 같은 소분류 다른 점포 수(자기 자신 제외)."""
    parts = []
    for code in sub_codes:
        sub = stores[stores["sub_code"] == code]
        if sub.empty:
            continue
        x, y = to_xy(sub["lat"].to_numpy(), sub["lon"].to_numpy())
        pts = np.c_[x, y]
        counts = cKDTree(pts).query_ball_point(pts, r=radius_m, return_length=True) - 1
        parts.append(pd.DataFrame({"store_id": sub["store_id"].to_numpy(),
                                   "sub_code": code, "neighbors": counts.astype(int)}))
    if not parts:
        return pd.DataFrame(columns=["store_id", "sub_code", "neighbors"])
    return pd.concat(parts, ignore_index=True)


def competition_summary(stores: pd.DataFrame, comp: pd.DataFrame) -> pd.DataFrame:
    """광주 전체·구·행정동 x 업종별 이웃 수 분포와 등급.

    등급: 해당 범위의 중앙값을, 14종 업종 점포 전체의 이웃 수 분포(광주 전체)와
    비교한 백분위(동률은 절반 반영). 33 미만 낮음, 67 이상 높음, 그 사이 보통.
    인구·매출이 없으므로 '점포 수 기준 상대 위치'일 뿐 수요 대비 포화가 아니다.
    """
    d = comp.merge(stores[["store_id", "sigungu_code", "adong_code"]], on="store_id")
    pool = d["neighbors"].to_numpy()
    rows = []

    def add(scope_type, scope_code, sub_code, vals):
        v = np.asarray(vals)
        med = float(np.median(v))
        pct = float(percentileofscore(pool, med, kind="mean"))
        rows.append((scope_type, scope_code, sub_code, int(len(v)), med, float(v.mean()),
                     float(np.percentile(v, 90)), float((v >= 5).mean()),
                     float((v == 0).mean()), round(pct, 1), grade_of(pct)))

    for sub_code, g in d.groupby("sub_code"):
        add("city", "GJ", sub_code, g["neighbors"])
        for code, gg in g.groupby("sigungu_code"):
            add("gu", code, sub_code, gg["neighbors"])
        for code, gg in g.groupby("adong_code"):
            add("dong", code, sub_code, gg["neighbors"])
    return pd.DataFrame(rows, columns=[
        "scope_type", "scope_code", "sub_code", "n_stores", "median", "mean", "p90",
        "share_ge5", "share_zero", "percentile", "grade"])


# ---------------- 업종 다양성 ----------------
def diversity(stores: pd.DataFrame) -> pd.DataFrame:
    """행정동별 중분류 Shannon 엔트로피 -sum(p ln p). 점포 300곳 이상 동만 순위."""
    def ent(s: pd.Series) -> float:
        p = s.value_counts(normalize=True).to_numpy()
        return float(-(p * np.log(p)).sum())

    g = stores.groupby("adong_code")
    out = pd.DataFrame({
        "n_stores": g.size(),
        "n_mid": g["mid_code"].nunique(),
        "entropy": g["mid_code"].apply(ent),
    }).reset_index()
    elig = out["n_stores"] >= DIVERSITY_MIN_STORES
    out["rank_city"] = pd.NA
    out.loc[elig, "rank_city"] = out.loc[elig, "entropy"].rank(ascending=False, method="min")
    out["rank_city"] = out["rank_city"].astype("Int64")
    out["entropy"] = out["entropy"].round(4)
    return out


# ---------------- 입지 계수(LQ) ----------------
def location_quotient(stores: pd.DataFrame, sub_codes=COMP_SUB_CODES) -> pd.DataFrame:
    """(구 내 업종 점포 수 / 구 전체) / (전체 업종 점포 수 / 전체)."""
    total = len(stores)
    gu_total = stores.groupby("sigungu_code").size()
    sub_total = stores.groupby("sub_code").size()
    cnt = (stores[stores["sub_code"].isin(sub_codes)]
           .groupby(["sigungu_code", "sub_code"]).size().rename("n").reset_index())
    cnt["lq"] = (cnt["n"] / cnt["sigungu_code"].map(gu_total)) / (
        cnt["sub_code"].map(sub_total) / total)
    cnt["lq"] = cnt["lq"].round(4)
    return cnt[["sigungu_code", "sub_code", "lq"]]


def compute_all(stores: pd.DataFrame) -> dict:
    """적재할 분석 테이블을 한 번에 만든다. 범위(광주 5개 구 전체)가 stores에 들어 있다고 본다."""
    store_grid, grid = assign_grid(stores)
    comp = competition_neighbors(stores)
    return {
        "metric_store_grid": store_grid,
        "metric_grid": grid,
        "metric_competition": comp,
        "metric_comp_summary": competition_summary(stores, comp),
        "metric_diversity": diversity(stores),
        "metric_lq": location_quotient(stores),
    }

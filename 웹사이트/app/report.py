"""행정동 상권 분석 보고서 계산. 행정동 코드와 업종 코드를 받아 보고서 한 건의 값을 만든다.

stores, store_road, dong_population 테이블만 읽는다. 화면(templates/report.html)과
PDF는 이 결과를 그대로 그린다. 기준값은 config.py의 REPORT_* 상수다.
"""
import math
from datetime import date

import numpy as np
import pandas as pd
from sqlalchemy.orm import Session

from .config import (
    REPORT_CELL_M, REPORT_CELL_MIN, REPORT_INFLOW_RATIO, REPORT_LQ_HIGH, REPORT_LQ_LOW,
    REPORT_NEAR_M, REPORT_SAMPLE,
)

_CACHE: dict = {}          # {"key": 적재 시각, "stores": DataFrame, "pop": DataFrame}
_LEVEL_COL = {2: ("large", "large_code"), 4: ("mid", "mid_code"), 6: ("sub", "sub_code")}


class ReportError(ValueError):
    """잘못된 동·업종 코드, 또는 적재되지 않은 자료."""


# ---------------------------------------------------------------- 자료

def _frames(db: Session):
    """점포·인구 표를 메모리에 올려 둔다. 다시 적재하면(loaded_at이 바뀌면) 새로 읽는다."""
    conn = db.connection()
    key = pd.read_sql("select value from data_meta where key='loaded_at'", conn)
    key = key["value"].iloc[0] if len(key) else None
    if _CACHE.get("key") != key or "stores" not in _CACHE:
        stores = pd.read_sql(
            "select s.store_id, s.sigungu_code, s.sigungu_name, s.adong_code, s.adong_name, "
            "s.large_code, s.large_name, s.mid_code, s.mid_name, s.sub_code, s.sub_name, "
            "s.name, s.branch, s.lat, s.lon, r.road "
            "from stores s left join store_road r using(store_id) where s.region='광주'", conn)
        pop = pd.read_sql("select * from dong_population", conn)
        _CACHE.clear()
        _CACHE.update(key=key, stores=stores, pop=pop)
    if _CACHE["pop"].empty:
        raise ReportError("인구 자료가 적재되지 않았습니다. `python -m app.loader`를 다시 실행해 주세요.")
    return _CACHE["stores"], _CACHE["pop"]


def clear_cache() -> None:
    _CACHE.clear()


def dong_options(db: Session) -> dict:
    """{구 코드: [{code, name}]} 행정동 선택 목록."""
    stores, _ = _frames(db)
    d = stores.drop_duplicates("adong_code").sort_values("adong_name")
    out: dict = {}
    for r in d.itertuples():
        out.setdefault(r.sigungu_code, []).append({"code": r.adong_code, "name": r.adong_name})
    return out


def sample(db: Session) -> dict | None:
    """랜딩 미리보기용 보고서 한 건. 적재할 때마다 한 번만 계산한다. 자료가 없으면 None."""
    try:
        _frames(db)
        if "sample" not in _CACHE:
            r = build(db, *REPORT_SAMPLE)
            _CACHE["sample"] = {k: r[k] for k in ("meta", "summary", "diagnosis")}
        return _CACHE["sample"]
    except Exception:
        return None


def industry_info(stores: pd.DataFrame, code: str) -> dict:
    """업종 코드 길이로 대(2)·중(4)·소(6)분류를 가린다."""
    if len(code or "") not in _LEVEL_COL:
        raise ReportError("업종을 다시 선택해 주세요.")
    level, col = _LEVEL_COL[len(code)]
    hit = stores[stores[col] == code]
    if hit.empty:
        raise ReportError("업종을 다시 선택해 주세요.")
    r = hit.iloc[0]
    path = [r["large_name"], r["mid_name"], r["sub_name"]][: {"large": 1, "mid": 2, "sub": 3}[level]]
    return {"code": code, "level": level, "col": col, "name": path[-1], "path": " > ".join(path)}


def _xy(lat, lon, lat0):
    """위경도를 미터 좌표로 바꾼다(동 크기에서는 평면 근사로 충분하다)."""
    return lon * math.cos(math.radians(lat0)) * 111_320.0, lat * 110_540.0


def _pct(a, b) -> float:
    return float(a) / float(b) * 100 if b else 0.0


# ---------------------------------------------------------------- 계산

def build(db: Session, dong: str, industry: str) -> dict:
    stores, pop = _frames(db)
    ind = industry_info(stores, industry)
    if dong not in set(stores["adong_code"]):
        raise ReportError("행정동을 다시 선택해 주세요.")
    is_ind = stores[ind["col"]] == ind["code"]
    d = stores[stores["adong_code"] == dong]
    r0 = d.iloc[0]
    gu_code, gu_name, dong_name = r0["sigungu_code"], r0["sigungu_name"], r0["adong_name"]
    gu = stores[stores["sigungu_code"] == gu_code]
    same = d[is_ind.loc[d.index]]

    # 행정동별 집계표(광주 전체 비교용)
    t = stores.groupby("adong_code").agg(
        gu=("sigungu_name", "first"), dong=("adong_name", "first"), total=("store_id", "size"))
    t["same"] = stores[is_ind].groupby("adong_code").size()
    t["same"] = t["same"].fillna(0).astype(int)
    t = t.join(pop.set_index("adong_code")[["population", "households"]])
    city_share = _pct(is_ind.sum(), len(stores))
    t["share"] = t["same"] / t["total"] * 100
    t["lq"] = t["share"] / city_share if city_share else 0.0
    t["per1k"] = t["same"] / t["population"] * 1000
    t["res_per_store"] = (t["population"] / t["same"]).where(t["same"] > 0)
    t["rank_same"] = t["same"].rank(ascending=False, method="min").astype(int)
    t["rank_total"] = t["total"].rank(ascending=False, method="min").astype(int)
    me = t.loc[dong]
    has_pop = not pd.isna(me["population"])

    def scope(label, df, population):
        n, s = len(df), int(is_ind.loc[df.index].sum())
        population = None if population is None or pd.isna(population) else int(population)
        return {"label": label, "total": n, "same": s, "share": _pct(s, n), "population": population,
                "per1k": s / population * 1000 if population else None,
                "res_per_store": population / s if population and s else None}

    scopes = [
        scope(dong_name, d, me["population"]),
        scope(f"{gu_name} 전체", gu, pop.loc[pop["sigungu_code"] == gu_code, "population"].sum()),
        scope("광주광역시 5개 구", stores, pop["population"].sum()),
    ]

    # 업종 대분류 구성: 동 비중과 광주 비중
    comp = (d["large_name"].value_counts().rename("n").to_frame()
            .join((stores["large_name"].value_counts(normalize=True) * 100).rename("city"), how="outer")
            .fillna({"n": 0}))
    comp["share"] = comp["n"] / len(d) * 100
    comp = comp.sort_values("share", ascending=False)
    composition = [{"name": k, "n": int(v.n), "share": float(v.share), "city": float(v.city)}
                   for k, v in comp.iterrows()]

    # 이 동에 많은 업종(소분류) 상위 10
    top_sub = d.groupby(["sub_code", "sub_name"]).size().sort_values(ascending=False).head(10)
    city_sub = stores["sub_code"].value_counts(normalize=True) * 100
    top_subs = [{"name": nm, "n": int(n), "share": _pct(n, len(d)), "city": float(city_sub[cd]),
                 "is_target": ind["level"] == "sub" and cd == ind["code"]}
                for (cd, nm), n in top_sub.items()]

    # 광주 안 순위(상위 10 + 해당 동)
    rk = t.sort_values(["same", "total"], ascending=False)
    ranking = [{"gu": v.gu, "dong": v.dong, "same": int(v.same), "rank": int(v.rank_same),
                "is_me": cd == dong} for cd, v in rk.head(10).iterrows()]
    if dong not in rk.head(10).index:
        ranking.append({"gu": me["gu"], "dong": me["dong"], "same": int(me["same"]),
                        "rank": int(me["rank_same"]), "is_me": True})

    # 좌표 기반 경쟁 밀도와 밀집 구역
    lat0 = float(d["lat"].mean())
    geo = {"nn_median": None, "near_mean": None, "hotspots": []}
    if len(same) >= 2:
        x, y = _xy(same["lat"].to_numpy(), same["lon"].to_numpy(), lat0)
        dist = np.hypot(x[:, None] - x[None, :], y[:, None] - y[None, :])
        np.fill_diagonal(dist, np.inf)
        geo["nn_median"] = float(np.median(dist.min(axis=1)))
        geo["near_mean"] = float((dist <= REPORT_NEAR_M).sum(axis=1).mean())
        cell = pd.DataFrame({"cx": np.floor(x / REPORT_CELL_M), "cy": np.floor(y / REPORT_CELL_M),
                             "lat": same["lat"].to_numpy(), "lon": same["lon"].to_numpy(),
                             "road": same["road"].fillna("-").to_numpy()})
        g = cell.groupby(["cx", "cy"]).agg(n=("lat", "size"), lat=("lat", "mean"), lon=("lon", "mean"),
                                           road=("road", lambda s: s.value_counts().index[0]))
        g = g[g["n"] >= REPORT_CELL_MIN].sort_values("n", ascending=False).head(3)
        geo["hotspots"] = [{"no": i + 1, "n": int(v.n), "lat": float(v.lat), "lon": float(v.lon),
                            "road": v.road, "share": _pct(v.n, len(same))}
                           for i, (_, v) in enumerate(g.iterrows())]

    # 지점명이 적힌 점포(가맹·다점포 추정)
    branch = same["branch"].notna() & (same["branch"].astype(str).str.strip() != "")
    city_same = stores[is_ind]
    city_branch = city_same["branch"].notna() & (city_same["branch"].astype(str).str.strip() != "")
    multi = {"n": int(branch.sum()), "share": _pct(branch.sum(), len(same)),
             "city_share": _pct(city_branch.sum(), len(city_same)),
             "names": [{"name": k, "n": int(v)} for k, v in
                       same.loc[branch, "name"].value_counts().head(6).items()]}

    # 업종 구성이 비슷한 행정동 5곳(대분류 비중의 유클리드 거리)
    mix = pd.crosstab(stores["adong_code"], stores["large_name"], normalize="index") * 100
    near = np.sqrt(((mix - mix.loc[dong]) ** 2).sum(axis=1)).drop(dong).sort_values().head(5)
    similar = [{"gu": t.loc[cd, "gu"], "dong": t.loc[cd, "dong"], "distance": float(dv),
                "total": int(t.loc[cd, "total"]), "same": int(t.loc[cd, "same"]),
                "lq": float(t.loc[cd, "lq"]),
                "per1k": None if pd.isna(t.loc[cd, "per1k"]) else float(t.loc[cd, "per1k"])}
               for cd, dv in near.items()]

    summary = {
        "total": int(me["total"]), "rank_total": int(me["rank_total"]),
        "same": int(me["same"]), "rank_same": int(me["rank_same"]), "n_dong": len(t),
        "share": float(me["share"]), "city_share": city_share, "lq": float(me["lq"]),
        "population": int(me["population"]) if has_pop else None,
        "households": int(me["households"]) if has_pop else None,
        "per1k": float(me["per1k"]) if has_pop else None,
        "res_per_store": None if pd.isna(me["res_per_store"]) else float(me["res_per_store"]),
        "city_res_per_store_median": float(t["res_per_store"].median()),
    }
    meta = pd.read_sql("select key, value from data_meta", db.connection()).set_index("key")["value"]
    result = {
        "meta": {"dong_code": dong, "gu_code": gu_code, "gu": gu_name, "dong": dong_name,
                 "industry": {k: ind[k] for k in ("code", "level", "name", "path")},
                 "store_month": meta.get("base_month", "-"),
                 "pop_month": str(pop["base_month"].iloc[0]),
                 "generated": date.today().isoformat()},
        "summary": summary, "scopes": scopes, "composition": composition, "top_subs": top_subs,
        "ranking": ranking, "geo": geo, "multi": multi, "similar": similar,
        "rules": {"lq_high": REPORT_LQ_HIGH, "lq_low": REPORT_LQ_LOW, "cell_m": REPORT_CELL_M,
                  "cell_min": REPORT_CELL_MIN, "near_m": REPORT_NEAR_M},
    }
    result["diagnosis"] = _diagnose(result)
    result["map"] = _map(stores, d, same, geo["hotspots"], lat0)
    return result


def _diagnose(r: dict) -> list[dict]:
    """집계값을 기준값과 비교해 문장을 만든다. 숫자를 새로 만들지 않는다."""
    s, ind = r["summary"], r["meta"]["industry"]["name"]
    out = []
    lq = s["lq"]
    if lq >= REPORT_LQ_HIGH:
        out.append({"title": f"{ind} 밀집 상권",
                    "body": f"{ind} 비중이 광주광역시 평균의 {lq:.1f}배입니다. 이미 {ind} 수요가 모이는 "
                            f"상권이지만 그만큼 같은 업종끼리의 경쟁도 강합니다."})
    elif lq < REPORT_LQ_LOW:
        out.append({"title": f"{ind} 희소 상권",
                    "body": f"{ind} 비중이 광주광역시 평균의 {lq:.1f}배에 그칩니다. 같은 업종 경쟁은 약하지만 "
                            f"{ind} 수요가 확인된 상권은 아닙니다."})
    else:
        out.append({"title": f"{ind} 평균 상권",
                    "body": f"{ind} 비중이 광주광역시 평균의 {lq:.1f}배로 평균 수준입니다."})

    rps, med = s["res_per_store"], s["city_res_per_store_median"]
    if rps is not None:
        if rps < med * REPORT_INFLOW_RATIO:
            out.append({"title": "유입 의존형",
                        "body": f"{ind} 1곳당 주민이 {rps:,.0f}명으로 광주광역시 행정동 중앙값({med:,.0f}명)의 "
                                f"{rps / med * 100:.0f}% 수준입니다. 주민만으로는 유지되기 어려운 점포 "
                                f"수여서 외부에서 찾아오는 손님이 매출을 좌우합니다."})
        elif rps > med:
            out.append({"title": "주거 배후형",
                        "body": f"{ind} 1곳당 주민이 {rps:,.0f}명으로 광주광역시 행정동 중앙값({med:,.0f}명)보다 "
                                f"많습니다. 주민 수에 비해 {ind} 점포가 적은 편입니다."})
        else:
            out.append({"title": "주민·유입 혼합형",
                        "body": f"{ind} 1곳당 주민이 {rps:,.0f}명으로 광주광역시 행정동 중앙값({med:,.0f}명)과 "
                                f"비슷하거나 조금 적습니다."})

    hs = r["geo"]["hotspots"]
    if hs:
        out.append({"title": f"{hs[0]['road']} 일대 집중",
                    "body": f"{ind} {s['same']}곳 중 {sum(h['n'] for h in hs)}곳"
                            f"({sum(h['share'] for h in hs):.0f}%)이 밀집 구역 {len(hs)}곳"
                            f"(한 변 {REPORT_CELL_M}m)에 모여 있습니다. 가장 많은 곳은 "
                            f"{hs[0]['road']} 주변 {hs[0]['n']}곳입니다."})
    elif s["same"]:
        out.append({"title": "분산 분포",
                    "body": f"{ind} 점포가 한 구역에 {REPORT_CELL_MIN}곳 이상 모인 곳이 없습니다."})
    return out


def _map(stores, d, same, hotspots, lat0, width=680, height=520, pad=28) -> dict:
    """점포 좌표를 SVG 좌표로 바꾼다. 배경 지도 없이 점 분포로 길과 블록이 드러난다."""
    lo_lat, hi_lat = d["lat"].quantile([0.005, 0.995])
    lo_lon, hi_lon = d["lon"].quantile([0.005, 0.995])
    x0, y0 = _xy(lo_lat, lo_lon, lat0)
    x1, y1 = _xy(hi_lat, hi_lon, lat0)
    mx, my = (x1 - x0) * 0.08 + 30, (y1 - y0) * 0.08 + 30
    x0, x1, y0, y1 = x0 - mx, x1 + mx, y0 - my, y1 + my
    scale = min((width - 2 * pad) / (x1 - x0), (height - 2 * pad) / (y1 - y0))
    ox, oy = (width - (x1 - x0) * scale) / 2, (height - (y1 - y0) * scale) / 2

    def proj(lat, lon):
        x, y = _xy(lat, lon, lat0)
        return round(ox + (x - x0) * scale, 1), round(height - oy - (y - y0) * scale, 1)

    def pts(df):
        out = (proj(a, b) for a, b in zip(df["lat"], df["lon"]))
        return [p for p in out if 0 <= p[0] <= width and 0 <= p[1] <= height]

    dong = d["adong_code"].iloc[0]
    around = stores[(stores["adong_code"] != dong)
                    & stores["lat"].between(lo_lat - 0.01, hi_lat + 0.01)
                    & stores["lon"].between(lo_lon - 0.01, hi_lon + 0.01)]
    bar_m = 200 if (x1 - x0) < 1500 else 500
    return {"w": width, "h": height, "around": pts(around), "other": pts(d.drop(same.index)),
            "same": pts(same),
            "hotspots": [{"no": h["no"], "xy": proj(h["lat"], h["lon"]),
                          "r": round(REPORT_CELL_M * 0.75 * scale, 1)} for h in hotspots],
            "bar_px": round(bar_m * scale, 1), "bar_m": bar_m}

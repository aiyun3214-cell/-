"""화면·API가 쓰는 조회. stores와 metric_* 테이블만 읽는다(계산은 analysis.py).

공개 범위(무료)와 상세 보고서(유료)를 함수 단위로 나눠 두었다.
무료 함수: gu_overview, selection_summary, competition_line, large_composition, food_mid_composition
유료 함수: detail_report (행정동·격자·소분류 전체·구 비교·경쟁 분포·입지 계수)
"""
from sqlalchemy import text
from sqlalchemy.orm import Session

from .config import COMP_SUB_CODES, DIVERSITY_MIN_STORES, FOOD_LARGE_CODE, GWANGJU_GU

_CAT_CACHE: dict | None = None


def _rows(db: Session, sql: str, **params) -> list[dict]:
    return [dict(r._mapping) for r in db.execute(text(sql), params)]


def _one(db: Session, sql: str, **params):
    r = db.execute(text(sql), params).first()
    return dict(r._mapping) if r else None


def _pct(n, d):
    return round(n * 100 / d, 1) if d else None


# ---------------- 메타 ----------------
def gu_list() -> list[dict]:
    return [{"code": c, "name": n} for c, n in GWANGJU_GU.items()]


def categories(db: Session) -> dict:
    """대·중·소분류 목록(점포가 있는 것만)과 14종 여부."""
    global _CAT_CACHE
    if _CAT_CACHE is None:
        rows = _rows(db, "select large_code lc, large_name ln, mid_code mc, mid_name mn, "
                         "sub_code sc, sub_name sn, count(*) n from stores "
                         "group by 1,2,3,4,5,6 order by lc, mc, sc")
        large, mid, sub = {}, {}, {}
        for r in rows:
            large.setdefault(r["lc"], {"code": r["lc"], "name": r["ln"]})
            mid.setdefault(r["mc"], {"code": r["mc"], "name": r["mn"], "large": r["lc"]})
            sub[r["sc"]] = {"code": r["sc"], "name": r["sn"], "mid": r["mc"], "large": r["lc"],
                            "analyzable": r["sc"] in COMP_SUB_CODES}
        _CAT_CACHE = {"large": list(large.values()), "mid": list(mid.values()),
                      "sub": list(sub.values()),
                      "_large": large, "_mid": mid, "_sub": sub}
    return _CAT_CACHE


def clear_cache() -> None:
    global _CAT_CACHE
    _CAT_CACHE = None


def resolve_selection(db: Session, large: str | None, mid: str | None, sub: str | None) -> dict:
    """가장 구체적인 선택을 기준으로 상위 분류를 맞춘다. 없는 코드는 무시한다."""
    cat = categories(db)
    sel = {"large": None, "mid": None, "sub": None, "level": "all", "label": "전체 업종"}
    if sub and sub in cat["_sub"]:
        s = cat["_sub"][sub]
        sel.update(large=s["large"], mid=s["mid"], sub=sub, level="sub", label=s["name"])
    elif mid and mid in cat["_mid"]:
        m = cat["_mid"][mid]
        sel.update(large=m["large"], mid=mid, level="mid", label=m["name"])
    elif large and large in cat["_large"]:
        sel.update(large=large, level="large", label=cat["_large"][large]["name"])
    return sel


def _where(sel: dict, gu: str, alias: str = "") -> tuple[str, dict]:
    a = f"{alias}." if alias else ""
    cond, p = [f"{a}sigungu_code = :gu"], {"gu": gu}
    for key, col in (("large", "large_code"), ("mid", "mid_code"), ("sub", "sub_code")):
        if sel[key]:
            cond.append(f"{a}{col} = :{key}")
            p[key] = sel[key]
    return " and ".join(cond), p


def data_meta(db: Session) -> dict:
    return {r["key"]: r["value"] for r in _rows(db, "select key, value from data_meta")}


# ---------------- 무료 ----------------
def gu_overview(db: Session, gu: str) -> dict:
    r = _one(db, "select count(*) total, sum(case when large_code=:f then 1 else 0 end) food, "
                 "count(distinct adong_code) dongs from stores where sigungu_code=:gu",
             gu=gu, f=FOOD_LARGE_CODE)
    return {"gu": gu, "gu_name": GWANGJU_GU[gu], "total": r["total"], "food": r["food"],
            "food_share": _pct(r["food"], r["total"]), "dongs": r["dongs"]}


def selection_summary(db: Session, gu: str, sel: dict) -> dict:
    where, p = _where(sel, gu)
    n = _one(db, f"select count(*) n from stores where {where}", **p)["n"]
    total = _one(db, "select count(*) n from stores where sigungu_code=:gu", gu=gu)["n"]
    return {"label": sel["label"], "level": sel["level"], "count": n,
            "share_of_gu": _pct(n, total)}


def large_composition(db: Session, gu: str) -> list[dict]:
    rows = _rows(db, "select large_code code, large_name name, count(*) n from stores "
                     "where sigungu_code=:gu group by 1,2 order by n desc", gu=gu)
    total = sum(r["n"] for r in rows)
    return [{**r, "share": _pct(r["n"], total)} for r in rows]


def food_mid_composition(db: Session, gu: str) -> list[dict]:
    rows = _rows(db, "select mid_code code, mid_name name, count(*) n from stores "
                     "where sigungu_code=:gu and large_code=:f group by 1,2 order by n desc",
                 gu=gu, f=FOOD_LARGE_CODE)
    total = sum(r["n"] for r in rows)
    return [{**r, "share": _pct(r["n"], total)} for r in rows]


def competition_line(db: Session, gu: str, sub: str | None) -> dict | None:
    """선택 업종이 14종일 때 구 단위 경쟁 강도 한 줄. 그 밖의 업종은 None."""
    if not sub or sub not in COMP_SUB_CODES:
        return None
    r = _one(db, "select n_stores, median, percentile, grade from metric_comp_summary "
                 "where scope_type='gu' and scope_code=:gu and sub_code=:s", gu=gu, s=sub)
    return r  # 점포가 없으면 None


# ---------------- 유료(상세 보고서) ----------------
def detail_report(db: Session, gu: str, sel: dict) -> dict:
    where, p = _where(sel, gu)
    where_s, _ = _where(sel, gu, "s")
    out: dict = {}

    # 행정동 단위: 선택 업종 점포 수 상위 동 + 해당 동 안 비중
    out["top_dongs"] = _rows(db, f"""
        select a.adong_code code, a.adong_name name, a.n, d.total,
               round(100.0*a.n/d.total,1) share
        from (select adong_code, adong_name, count(*) n from stores where {where}
              group by 1,2) a
        join (select adong_code, count(*) total from stores group by 1) d using(adong_code)
        order by a.n desc limit 10""", **p)

    # 업종 다양성(중분류 엔트로피). 점포 300곳 이상 동만 광주 전체 순위
    out["diversity"] = _rows(db, """
        select s.adong_name name, m.n_stores, m.entropy, m.rank_city
        from metric_diversity m
        join (select distinct adong_code, adong_name from stores where sigungu_code=:gu) s
          using(adong_code)
        order by (m.rank_city is null), m.rank_city, m.n_stores desc""", gu=gu)
    out["diversity_min_stores"] = DIVERSITY_MIN_STORES

    # 핵심지: 250m 격자별 선택 업종 점포 수 순위
    grids = _rows(db, f"""
        select g.grid_id, g.center_lat lat, g.center_lon lon, count(*) n
        from stores s join metric_store_grid sg using(store_id)
        join metric_grid g using(grid_id)
        where {where_s} group by 1,2,3 order by n desc limit 8""", **p)
    if grids:
        ids = {f"g{i}": g["grid_id"] for i, g in enumerate(grids)}
        ph = ",".join(f":{k}" for k in ids)
        top = _rows(db, f"""
            select sg.grid_id, s.sub_name name, count(*) n
            from stores s join metric_store_grid sg using(store_id)
            where {where_s} and sg.grid_id in ({ph})
            group by 1,2 order by sg.grid_id, n desc""", **p, **ids)
        dongs = _rows(db, f"""
            select sg.grid_id, s.adong_name name, count(*) n
            from stores s join metric_store_grid sg using(store_id)
            where {where_s} and sg.grid_id in ({ph})
            group by 1,2 order by sg.grid_id, n desc""", **p, **ids)
        for g in grids:
            g["top_subs"] = [f"{t['name']} {t['n']}" for t in top if t["grid_id"] == g["grid_id"]][:3]
            g["dong"] = next((d["name"] for d in dongs if d["grid_id"] == g["grid_id"]), "-")
    out["hotspots"] = grids

    # 선택 업종 하위 구성(중·소분류 전체)
    if sel["level"] in ("all", "large", "mid"):
        col, name = ("large_code", "large_name") if sel["level"] == "all" else (
            ("mid_code", "mid_name") if sel["level"] == "large" else ("sub_code", "sub_name"))
        rows = _rows(db, f"select {col} code, {name} name, count(*) n from stores where {where} "
                         "group by 1,2 order by n desc", **p)
        tot = sum(r["n"] for r in rows)
        out["children"] = [{**r, "share": _pct(r["n"], tot)} for r in rows]
        out["children_level"] = {"all": "대분류", "large": "중분류", "mid": "소분류"}[sel["level"]]
    else:
        out["children"], out["children_level"] = [], ""

    # 구 비교표: 선택 업종 점포 수와 구 안 비중
    gcond, gp = [], {}
    for key, col in (("large", "large_code"), ("mid", "mid_code"), ("sub", "sub_code")):
        if sel[key]:
            gcond.append(f"{col} = :{key}")
            gp[key] = sel[key]
    cond = " and ".join(gcond) or "1=1"
    sel_counts = {r["c"]: r["n"] for r in _rows(
        db, f"select sigungu_code c, count(*) n from stores where {cond} group by 1", **gp)}
    totals = {r["c"]: r["n"] for r in _rows(
        db, "select sigungu_code c, count(*) n from stores group by 1")}
    out["gu_compare"] = [{"code": c, "name": n, "count": sel_counts.get(c, 0),
                          "share": _pct(sel_counts.get(c, 0), totals.get(c, 0)),
                          "selected": c == gu} for c, n in GWANGJU_GU.items()]

    # 경쟁 강도 상세와 입지 계수(14종만)
    out["competition"] = None
    sub = sel["sub"]
    if sub in COMP_SUB_CODES:
        cols = ("scope_code, n_stores, median, mean, p90, share_ge5, share_zero, "
                "percentile, grade")
        city = _one(db, f"select {cols} from metric_comp_summary where scope_type='city' "
                        "and sub_code=:s", s=sub)
        gus = _rows(db, f"select {cols} from metric_comp_summary where scope_type='gu' "
                        "and sub_code=:s", s=sub)
        for r in gus:
            r["name"] = GWANGJU_GU.get(r["scope_code"], r["scope_code"])
            r["selected"] = r["scope_code"] == gu
        dongs = _rows(db, f"""
            select c.n_stores, c.median, c.grade, a.adong_name name
            from metric_comp_summary c
            join (select distinct adong_code, adong_name from stores where sigungu_code=:gu) a
              on a.adong_code = c.scope_code
            where c.scope_type='dong' and c.sub_code=:s order by c.n_stores desc""",
                     gu=gu, s=sub)
        lq = {r["c"]: r["lq"] for r in _rows(
            db, "select sigungu_code c, lq from metric_lq where sub_code=:s", s=sub)}
        for r in gus:
            r["lq"] = lq.get(r["scope_code"])
        out["competition"] = {"city": city, "gus": gus, "dongs": dongs}
    return out

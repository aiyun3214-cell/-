"""적재 결과 검증. 실행: python -m app.verify
광주상권분석보고서(20261124)의 기준값과 DB 값을 비교한다. 하나라도 다르면 종료 코드 1."""
import sys

import pandas as pd
from sqlalchemy import text

from .config import COMP_SUB_CODES, GWANGJU_GU
from .db import engine

GU_TOTAL = {"동구": 9490, "서구": 17779, "남구": 9096, "북구": 20947, "광산구": 19133}
GU_FOOD = {"동구": 2671, "서구": 4707, "남구": 2539, "북구": 5698, "광산구": 5841}
TOP_DONG = [("치평동", 3494), ("충장동", 3388), ("수완동", 3171), ("용봉동", 2462), ("첨단2동", 2422)]
COMP_MEDIAN = {"I20101": 22, "S20701": 17, "I21201": 12}   # 백반/한정식, 미용실, 카페
CAFE_DONGGU_MEDIAN = 28


def q(sql, **p):
    with engine.connect() as c:
        return pd.read_sql(text(sql), c, params=p)


def main() -> int:
    results = []

    def check(label, got, want):
        ok = got == want
        results.append(ok)
        print(("PASS " if ok else "FAIL ") + f"{label}: {got} (기준 {want})")

    total = int(q("select count(*) n from stores").n[0])
    check("광주 점포 합계", total, 76445)
    check("광주 외 지역 행", int(q("select count(*) n from stores where region != '광주'").n[0]), 0)
    check("광주 5개 구 코드만", int(q(
        "select count(*) n from stores where sigungu_code not in "
        f"({','.join(repr(k) for k in GWANGJU_GU)})").n[0]), 0)
    check("행정동 수", int(q("select count(distinct adong_code) n from stores").n[0]), 96)

    by_gu = q("select sigungu_name g, count(*) n from stores group by 1").set_index("g").n.to_dict()
    check("구별 점포 수", {k: by_gu.get(k) for k in GU_TOTAL}, GU_TOTAL)
    food = q("select count(*) n from stores where large_code='I2'").n[0]
    check("음식점 합계", int(food), 21456)
    fg = q("select sigungu_name g, count(*) n from stores where large_code='I2' group by 1"
           ).set_index("g").n.to_dict()
    check("구별 음식점", {k: fg.get(k) for k in GU_FOOD}, GU_FOOD)

    top = q("select adong_name d, count(*) n from stores group by adong_code, adong_name "
            "order by n desc limit 5")
    check("점포 수 상위 5개 동", list(zip(top.d, top.n.astype(int))), TOP_DONG)

    n_sub = int(q("select count(distinct sub_code) n from stores where sub_code in "
                  f"({','.join(repr(c) for c in COMP_SUB_CODES)})").n[0])
    check("분석 소분류 14종 존재", n_sub, 14)

    city = q("select sub_code, median from metric_comp_summary where scope_type='city'"
             ).set_index("sub_code")["median"].to_dict()
    check("경쟁 강도 중앙값(백반/미용실/카페)", {k: city.get(k) for k in COMP_MEDIAN}, COMP_MEDIAN)
    cafe = q("select median from metric_comp_summary where scope_type='gu' "
             "and sub_code='I21201' and scope_code='12210'")["median"].iloc[0]
    check("카페 동구 중앙값", float(cafe), float(CAFE_DONGGU_MEDIAN))

    # --- 보고서의 그 밖의 수치(참고 대조) ---
    lq = q("select sigungu_code c, sub_code s, lq from metric_lq")
    pick = lambda c, s: round(float(lq[(lq.c == c) & (lq.s == s)].lq.iloc[0]), 2)
    check("LQ 남구 입시·교과학원 / 동구 카페 / 광산구 치킨",
          (pick("12270", "P10501"), pick("12210", "I21201"), pick("12330", "I21006")),
          (1.85, 1.34, 1.23))
    dv = q("select a.adong_name d, m.entropy e, m.rank_city r from metric_diversity m "
           "join (select distinct adong_code, adong_name from stores) a using(adong_code)")
    ent = dv.set_index("d").e.round(2).to_dict()
    check("업종 다양성 치평동/농성1동/지산2동", (ent["치평동"], ent["농성1동"], ent["지산2동"]),
          (3.55, 3.72, 2.69))
    top5 = list(dv.dropna(subset=["r"]).sort_values("r").d.head(5))
    check("다양성 상위 5개 동", top5, ["농성1동", "신안동", "월산4동", "중앙동", "월산동"])
    gu_cnt = q("select sigungu_code c, count(distinct adong_code) n from stores group by 1"
               ).set_index("c").n.to_dict()
    check("구별 행정동 수", [gu_cnt[k] for k in GWANGJU_GU], [13, 18, 17, 27, 21])

    print(f"\n{sum(results)}/{len(results)} 일치")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

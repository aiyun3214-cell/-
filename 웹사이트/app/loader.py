"""CSV -> DB 적재. 실행: python -m app.loader [CSV경로]

1) 상가(상권)정보 CSV를 읽어 광주 5개 구(시군구코드)만 stores에 적재
2) analysis.py로 지표를 계산해 metric_* 테이블에 적재
계산(analysis.py)과 DB 쓰기(db.replace_tables)가 분리돼 있다.
"""
import sys
from datetime import datetime

import pandas as pd

from . import analysis
from .config import (
    DATA_BASE_MONTH, GWANGJU_GU, LOAD_REGIONS, POPULATION_CSV, STORE_CSV, region_of,
)
from .db import replace_tables

# CSV 컬럼 -> stores 컬럼. 필요한 컬럼만 읽는다.
COLUMN_MAP = {
    "상가업소번호": "store_id",
    "상호명": "name",
    "지점명": "branch",
    "상권업종대분류코드": "large_code",
    "상권업종대분류명": "large_name",
    "상권업종중분류코드": "mid_code",
    "상권업종중분류명": "mid_name",
    "상권업종소분류코드": "sub_code",
    "상권업종소분류명": "sub_name",
    "시군구코드": "sigungu_code",
    "시군구명": "sigungu_name",
    "행정동코드": "adong_code",
    "행정동명": "adong_name",
    "경도": "lon",
    "위도": "lat",
}


def read_roads(path, store_ids) -> pd.DataFrame:
    """도로명주소에서 도로명만 뽑는다. 예: '… 동구 동명로 21' -> '동명로'."""
    df = pd.read_csv(path, encoding="utf-8-sig", dtype=str, usecols=["상가업소번호", "도로명주소"])
    df = df[df["상가업소번호"].isin(set(store_ids))].drop_duplicates("상가업소번호")
    toks = df["도로명주소"].fillna("").str.split()
    road = toks.map(lambda t: t[2] if len(t) >= 4 else (t[-1] if t else None))
    return pd.DataFrame({"store_id": df["상가업소번호"].to_numpy(), "road": road.to_numpy()})


def read_population(path=POPULATION_CSV) -> pd.DataFrame:
    df = pd.read_csv(path, encoding="utf-8-sig", dtype={"adong_code": str, "sigungu_code": str})
    return df[["adong_code", "sigungu_code", "adong_name", "population", "households", "base_month"]]


def read_csv(path=STORE_CSV) -> pd.DataFrame:
    # 코드·번호 컬럼이 숫자로 바뀌지 않도록 전부 문자열로 읽는다.
    df = pd.read_csv(path, encoding="utf-8-sig", dtype=str, usecols=list(COLUMN_MAP))
    return df.rename(columns=COLUMN_MAP)


def prepare_stores(df: pd.DataFrame) -> pd.DataFrame:
    """지역 구분을 붙이고 적재 대상 지역만 남긴다. 시도명이 아니라 시군구코드로 가른다."""
    df = df.copy()
    df["region"] = df["sigungu_code"].map(region_of)
    df = df[df["region"].isin(LOAD_REGIONS)]
    if "광주" in LOAD_REGIONS:  # 광주는 5개 구 코드에 속한 행만(안전 점검)
        df = df[(df["region"] != "광주") | df["sigungu_code"].isin(GWANGJU_GU)]
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    df = df.dropna(subset=["lat", "lon"])
    df = df.drop_duplicates("store_id")
    cols = ["store_id", "region", "sigungu_code", "sigungu_name", "adong_code", "adong_name",
            "large_code", "large_name", "mid_code", "mid_name", "sub_code", "sub_name",
            "name", "branch", "lat", "lon"]
    return df[cols].reset_index(drop=True)


def main(path=None) -> None:
    path = path or STORE_CSV
    raw = read_csv(path)
    print(f"CSV {len(raw):,}행 읽음")
    other = raw[~raw["sigungu_code"].isin(GWANGJU_GU)]
    stores = prepare_stores(raw)
    print(f"적재 대상(광주) {len(stores):,}행, 적재 제외(전남 등) {len(raw) - len(stores):,}행"
          f" (전남 시군구 {other['sigungu_code'].nunique()}개)")

    frames = {"stores": stores}
    for region in LOAD_REGIONS:
        # 지표는 지역별로 따로 계산한다(광주 전체 비교 기준이 섞이지 않게).
        part = analysis.compute_all(stores[stores["region"] == region])
        for name, f in part.items():
            frames[name] = pd.concat([frames[name], f]) if name in frames else f

    frames["store_road"] = read_roads(path, stores["store_id"])
    frames["dong_population"] = read_population()
    missing = set(stores["adong_code"]) - set(frames["dong_population"]["adong_code"])
    if missing:
        print(f"  주의: 인구 자료에 없는 행정동 {len(missing)}개 {sorted(missing)[:5]}")

    frames["data_meta"] = pd.DataFrame([
        ("base_month", DATA_BASE_MONTH),
        ("source_file", str(path).replace("\\", "/").split("/")[-1]),
        ("loaded_at", datetime.now().isoformat(timespec="seconds")),
        ("store_rows", str(len(stores))),
        ("population_month", str(frames["dong_population"]["base_month"].iloc[0])),
    ], columns=["key", "value"])

    replace_tables(frames)
    for name, f in frames.items():
        print(f"  {name}: {len(f):,}행")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else None)

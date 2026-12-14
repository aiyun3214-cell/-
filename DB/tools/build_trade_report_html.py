"""고객이 볼 수 있는 '동네 상권 분석서' HTML(무료 요약 / 유료 상세)을 만든다.

입력: 실전프로젝트\\분석보고서\\R1\\R1_상권분석_<시군구코드>_202609_v1.json (광주 5개 구, 읽기만 함)
      R1 파일은 free(무료) 블록과 paid(유료) 블록이 나뉘어 있다.
출력: docs/상권분석서_시연.html (데이터를 안에 넣은 한 파일. 서버 없이 열린다)

실행:  .venv\\Scripts\\python.exe -I tools\\build_trade_report_html.py [--src 폴더]

주의: 이 파일은 시연용이라 유료 데이터도 같은 파일에 들어 있다. 실제 서비스에서는 서버가 신청자에게만
      유료 블록을 내려보내야 한다(웹사이트의 access.py 방식).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_SRC = Path(r"C:\Users\user\Desktop\실전프로젝트\분석보고서\R1")
TEMPLATE = Path(__file__).with_name("trade_report_template.html")
OUT = ROOT / "docs" / "상권분석서_시연.html"

# 화면의 업종 선택 목록(상권업종 중분류). 이름은 데이터의 이름을 쓴다.
INDUSTRIES = [
    ("음식·카페", ["I201", "I202", "I203", "I204", "I210", "I211", "I212"]),
    ("소매·서비스", ["G205", "G209", "S207", "P105"]),
]
LABEL_HINT = {"I212": "비알코올 (카페 등)"}   # 데이터 이름에 설명을 덧붙일 곳(소분류 I21201이 카페)
TOP_COMP = 10      # 동 업종 구성에 보여 줄 상위 개수
TOP_SMALL = 10     # 유료: 세부 업종 상위 개수


def load(src: Path):
    files = sorted(src.glob("R1_상권분석_*_202609_v1.json"))
    if len(files) != 5:
        raise SystemExit(f"R1 파일 5개를 찾지 못했습니다: {src} ({len(files)}개)")
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def compact(docs):
    inds = [c for _, cs in INDUSTRIES for c in cs]
    mids: dict[str, str] = {}
    smalls: dict[str, str] = {}
    gus = []
    dong: dict[str, dict] = {}
    meta0 = docs[0]["meta"]
    for d in docs:
        fr, pd_ = d["free"], d["paid"]
        scope = d["meta"]["scope"]
        mids.update({x["code"]: x["name"] for x in fr["lookup_mid"]})
        smalls.update({x["code"]: x["name"] for x in pd_["composition_small"]})
        rows = []
        for r in fr["dong_ranking"]:
            rows.append([r["admin_dong_cd"], r["admin_dong"], r["total"], r["rank_in_region"], r["rank_in_gu"],
                         r["population"], r["households"], r["stores_per_1000"], 1 if r["low_population"] else 0,
                         r["per_capita_rank_in_region"]])
        cells = [[round(c["lat"], 5), round(c["lon"], 5), c["total"]] for c in pd_["density"]["cells"]]
        gus.append({"code": scope["sigungu_cd"], "name": scope["sigungu_nm"], "dongs": rows, "cells": cells})
        for r in fr["dong_ranking"]:
            k = r["admin_dong_cd"]
            comp = sorted(fr["dong_composition_mid"].get(k, []), key=lambda x: -x["count"])
            by_code = {x["code"]: x for x in comp}
            grades = {x["code"]: x for x in fr["grades"].get(k, [])}
            free_ind = {}
            for c in inds:
                x = by_code.get(c)
                g = grades.get(c, {})
                free_ind[c] = [x["count"] if x else 0, x["share_pct"] if x else 0,
                               g.get("saturation_grade"), g.get("competition_grade")]
            comp_idx = {x["code"]: x for x in pd_["competition"].get(k, [])}
            sat = {x["code"]: x for x in pd_["saturation"].get(k, [])}
            lq = {x["code"]: x["lq"] for x in pd_["location_quotient"].get(k, [])}
            cmp_ = {x["code"]: x for x in pd_["dong_compare"].get(k, [])}
            pc = {x["code"]: x for x in pd_["per_capita"].get(k, [])}
            paid_ind = {}
            for c in inds:
                ci, sa, cm, p = comp_idx.get(c), sat.get(c), cmp_.get(c), pc.get(c)
                paid_ind[c] = {
                    "r": [ci["r300"], ci["r500"], ci["r1000"], ci["index"]] if ci else None,
                    "sat": [sa["count"], sa["pctile"], sa["rank_in_region"]] if sa else None,
                    "lq": lq.get(c),
                    "cmp": [cm["count_rank_in_gu"], cm["r500_rank_in_gu"], cm["n_dong_in_gu"]] if cm else None,
                    "pc": [p["per_1000"], p["pctile"], p["grade"]] if p else None,
                }
            div = pd_["diversity"].get(k) or {}
            small = pd_["dong_small"].get(k, [])[:TOP_SMALL]
            dong[k] = {
                "comp": [[x["code"], x["count"], x["share_pct"]] for x in comp[:TOP_COMP]],
                "ind": free_ind,
                "paid": {
                    "ind": paid_ind,
                    "div": [div.get("entropy_norm"), div.get("mid_kinds")] if div else None,
                    "small": [[x["code"], x["count"]] for x in small],
                },
            }
    used_mid = {c for v in dong.values() for c, *_ in v["comp"]} | set(inds)
    used_small = {c for v in dong.values() for c, _ in v["paid"]["small"]}
    return {
        "meta": {
            "storeBase": meta0["source_date"],
            "popBase": meta0["population"]["source_date"],
            "storeSource": meta0["source_label"],
            "popSource": meta0["population"]["source_label"],
            "regionDongs": meta0["counts"]["dongs_in_region"],
            "regionPlaces": meta0["counts"]["region_places"],
            "limitations": meta0["limitations"],
            "defs": {k: meta0["definitions"][k] for k in ("grade", "M8", "M12")},
        },
        "industries": [{"group": g, "codes": cs} for g, cs in INDUSTRIES],
        "labelHint": LABEL_HINT,
        "mids": {c: mids[c] for c in sorted(used_mid) if c in mids},
        "smalls": {c: smalls[c] for c in sorted(used_small) if c in smalls},
        "gus": gus,
        "dong": dong,
    }


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", default=str(DEFAULT_SRC))
    args = ap.parse_args()
    data = compact(load(Path(args.src)))
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    tpl = TEMPLATE.read_text(encoding="utf-8")
    if "/*DATA*/" not in tpl:
        raise SystemExit("템플릿에 /*DATA*/ 자리가 없습니다.")
    OUT.write_text(tpl.replace("/*DATA*/", blob.replace("</", "<\\/")), encoding="utf-8", newline="")
    print(f"만듦: {OUT.relative_to(ROOT)} | 데이터 {len(blob)//1024}KB | 구 {len(data['gus'])} | 동 {len(data['dong'])}")


if __name__ == "__main__":
    main()

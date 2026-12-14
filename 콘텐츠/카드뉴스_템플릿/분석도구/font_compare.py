"""레퍼런스 글자와 후보 글꼴을 같은 문장·같은 크기로 나란히 찍은 글꼴 비교판을 만든다. 명세(JSON) 파일로 돌아간다.

  python font_compare.py 명세.json --out 글꼴비교/

명세 예시는 examples/font_compare.example.json. 항목마다:
  id, title     비교판 이름
  ref, box      레퍼런스 캡처 경로(명세 파일 기준)와 오려 낼 영역(카드 좌표 x0 y0 x1 y1)
  text          찍을 문장(HTML 가능, 줄바꿈은 <br>)
  size, line_height, weight   fit_size.py로 구한 폰트 크기 등
  candidates    후보 글꼴 이름 목록
  bg, color     후보를 찍을 바탕색·글자색(레퍼런스 바탕과 비슷하게)
  stroke        선택. 외곽선 있는 글씨체일 때 예: "10px #1b1b1b"
  box_h         선택. 후보 한 줄의 높이(기본 130)

보는 법: 맨 위가 레퍼런스(분홍 테두리), 아래가 후보. 획 굵기·글자 끝 모양·자간·글줄 폭을 눈으로 비교한다.
이름을 확정하는 것이 아니라 '가장 비슷한 무료 글꼴'을 고르는 것이다.
"""
import argparse
import html
import json
from pathlib import Path

from PIL import Image

from common import GOOGLE_FONTS, PRETENDARD, TMP, Card, edge_screenshot

CSS = f"""@import url('{GOOGLE_FONTS}');@import url('{PRETENDARD}');
*{{box-sizing:border-box;margin:0;padding:0}}body{{background:#f2f2f4;font-family:'Noto Sans KR',sans-serif;padding:30px;word-break:keep-all}}
h2{{font-size:30px;margin:0 0 14px;color:#111}}section{{background:#fff;border-radius:16px;padding:24px 28px;width:fit-content;min-width:900px}}
.row{{display:flex;align-items:center;gap:20px;margin-bottom:12px}}.lab{{width:190px;flex:none;font-size:22px;font-weight:700;color:#444;line-height:1.3}}
.lab.ref{{color:#d4145a}}.t{{padding:6px 10px;overflow:hidden}}img{{display:block;border:3px solid #d4145a}}"""


def board(item: dict, spec_dir: Path, crops: Path) -> str:
    ref = Card(spec_dir / item["ref"])
    x0, y0, x1, y1 = item["box"]
    w, h = x1 - x0, y1 - y0
    crops.mkdir(parents=True, exist_ok=True)
    cp = crops / f"{item['id']}.png"
    ref.crop(x0, y0, x1, y1).resize((w, h), Image.LANCZOS).save(cp)
    st = f"-webkit-text-stroke:{item['stroke']};paint-order:stroke fill;" if item.get("stroke") else ""
    rows = ""
    for name in item["candidates"]:
        fam = f"'{html.escape(name)}'"
        rows += (f'<div class="row"><div class="lab">{html.escape(name)}</div><div class="t" style="width:{w}px;min-height:{item.get("box_h", 130)}px;'
                 f'background:{item.get("bg", "#555")};font-family:{fam},\'Noto Sans KR\',sans-serif;font-weight:{item.get("weight", 400)};'
                 f'font-size:{item["size"]}px;line-height:{item.get("line_height", int(item["size"] * 1.4))}px;color:{item.get("color", "#fff")};{st}">'
                 f'{item["text"]}</div></div>')
    return (f'<section><h2>{html.escape(item["id"])}. {html.escape(item["title"])}</h2><div class="row"><div class="lab ref">레퍼런스<br>(실제)</div>'
            f'<img src="{cp.resolve().as_uri()}" width="{w}"></div>{rows}</section>')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    spec_path = Path(a.spec).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    out = Path(a.out)
    crops = TMP / "font_compare_crops"
    for item in spec["items"]:
        doc = f"<!doctype html><html lang='ko'><head><meta charset='utf-8'><style>{CSS}</style></head><body>{board(item, spec_path.parent, crops)}</body></html>"
        src = TMP / f"font_compare_{item['id']}.html"
        src.write_text(doc, encoding="utf-8")
        w = item["box"][2] - item["box"][0]
        height = 160 + (item.get("box_h", 130) + 24) * (len(item["candidates"]) + 1)
        edge_screenshot(src, max(1500, w + 400), height, out / f"{item['id']}.png")
        print("완료:", out / f"{item['id']}.png")


if __name__ == "__main__":
    main()

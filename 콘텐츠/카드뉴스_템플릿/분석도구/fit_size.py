"""글자 크기를 '폭 맞춤'으로 정한다. 레퍼런스에서 잰 글줄의 폭과 같은 문장을 후보 글꼴로 찍었을 때의 폭을 맞춰서 폰트 크기를 구한다.

  python fit_size.py --text "금남로 쿠로시로" --ref-width 655 --weight 300
  python fit_size.py --text "라드유 짜장면을 찾아서" --ref-width 835 --weight 700 --fonts "Pretendard,Noto Sans KR,Jua"

왜 폭인가: 글자 높이로 환산하면 받침 유무·글꼴에 따라 20% 넘게 틀린다(이 프로젝트에서 실제로 틀렸다). 폭은 글줄 끝과 끝만 정확히 읽으면 된다.
ref-width는 measure.py lines 로 읽은 '폭'(카드 좌표). 후보 글꼴마다 '필요한 폰트 크기'를 표로 보여 준다.
같은 크기가 여러 글꼴에서 비슷하게 나오면 글꼴 모양(비교판)으로 가린다. 글꼴 이름은 확정하는 것이 아니라 '가장 비슷한 무료 글꼴'을 고르는 것이다.
"""
import argparse
import html
from pathlib import Path

import numpy as np

from common import GOOGLE_FONTS, PRETENDARD, TMP, edge_screenshot

DEFAULT_FONTS = ["Pretendard", "Noto Sans KR", "Gothic A1", "IBM Plex Sans KR", "Nanum Gothic", "Jua", "Do Hyeon", "Black Han Sans",
                 "Gaegu", "Gamja Flower", "Hi Melody", "Single Day", "Poor Story", "Nanum Pen Script"]
ROW_H = 220
PROBE = 100          # 이 크기로 찍어서 폭을 잰다


def measure_widths(text: str, fonts: list, weight: int, letter_spacing: float = 0.0) -> dict:
    rows = "".join(
        f'<div style="height:{ROW_H}px;overflow:hidden;white-space:nowrap;font-family:\'{html.escape(f)}\',\'Noto Sans KR\',sans-serif;'
        f'font-weight:{weight};font-size:{PROBE}px;line-height:{ROW_H}px;letter-spacing:{letter_spacing}em;color:#000;background:#fff">'
        f'<span style="padding-left:40px">{html.escape(text)}</span></div>' for f in fonts)
    doc = (f"<!doctype html><html><head><meta charset='utf-8'><style>@import url('{GOOGLE_FONTS}');@import url('{PRETENDARD}');"
           f"body{{margin:0;background:#fff}}</style></head><body>{rows}</body></html>")
    src = TMP / "fit_size.html"
    src.write_text(doc, encoding="utf-8")
    width = 2400
    shot = edge_screenshot(src, width, ROW_H * len(fonts), TMP / "fit_size.png")
    from PIL import Image
    a = np.asarray(Image.open(shot).convert("L")).astype(int)
    out = {}
    for i, f in enumerate(fonts):
        seg = a[i * ROW_H:(i + 1) * ROW_H] < 128
        cols = np.where(seg.any(axis=0))[0]
        out[f] = int(cols.max() - cols.min() + 1) if len(cols) else 0
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--text", required=True, help="레퍼런스와 같은 문장(한 줄)")
    ap.add_argument("--ref-width", type=float, required=True, help="레퍼런스에서 잰 글줄 폭(카드 좌표 px)")
    ap.add_argument("--weight", type=int, default=400)
    ap.add_argument("--fonts", help="쉼표로 구분한 글꼴 이름(기본은 후보 14개)")
    ap.add_argument("--letter-spacing", type=float, default=0.0, help="자간(em). 레퍼런스가 자간이 넓으면 지정")
    a = ap.parse_args()
    fonts = [f.strip() for f in a.fonts.split(",")] if a.fonts else DEFAULT_FONTS
    w = measure_widths(a.text, fonts, a.weight, a.letter_spacing)
    print(f"문장 '{a.text}' · 레퍼런스 폭 {a.ref_width:.0f}px · 굵기 {a.weight}")
    print("글꼴                필요한 폰트 크기")
    for f, px in sorted(w.items(), key=lambda kv: kv[1]):
        size = a.ref_width / px * PROBE if px else float("nan")
        print(f"  {f:<18} {size:6.1f}px   (100px에서 폭 {px})")
    print("※ 글꼴이 설치되지 않았거나 불러오지 못하면 기본 글꼴 폭이 나온다. 결과가 모두 같으면 글꼴 불러오기를 의심한다.")


if __name__ == "__main__":
    main()

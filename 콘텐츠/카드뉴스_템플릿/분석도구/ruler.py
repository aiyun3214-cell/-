"""캡처한 레퍼런스 위에 눈금자(카드 좌표 1080x1350 기준)를 그려서, 글자·상자의 위치와 크기를 눈으로 읽게 한다.

  python ruler.py 캡처.png --box 0 850 1080 1350 --step 50 --out 눈금.png

--box 는 눈금을 그릴 영역(x0 y0 x1 y1, 카드 좌표). 숫자는 항상 카드 좌표다(분홍=가로 x, 하늘색=세로 y).
위치를 읽을 때는 글자 '획의 왼쪽 끝'과 '줄의 위·아래 끝'을 읽는다. 글자 크기는 높이가 아니라 폭 맞춤(fit_size.py)으로 정한다.
"""
import argparse
from pathlib import Path

from PIL import ImageDraw, ImageFont

from common import Card

FONT = None
for f in ("C:/Windows/Fonts/malgunbd.ttf", "C:/Windows/Fonts/arialbd.ttf"):
    if Path(f).exists():
        FONT = f
        break


def draw_ruler(card: Card, box, step=50, scale=1.0):
    x0, y0, x1, y1 = box
    c = card.crop(x0, y0, x1, y1)
    d = ImageDraw.Draw(c, "RGBA")
    font = ImageFont.truetype(FONT, 22) if FONT else None
    kx, ky = card.kx, card.ky
    X = -(-x0 // step) * step
    while X <= x1:
        px = int((X - x0) * kx)
        d.line([(px, 0), (px, c.height)], fill=(255, 0, 90, 120), width=1)
        d.text((px + 3, 2), str(X), fill=(255, 255, 0, 255), font=font, stroke_width=2, stroke_fill=(0, 0, 0, 255))
        X += step
    Y = -(-y0 // step) * step
    while Y <= y1:
        py = int((Y - y0) * ky)
        d.line([(0, py), (c.width, py)], fill=(0, 200, 255, 120), width=1)
        d.text((2, py + 2), str(Y), fill=(0, 255, 255, 255), font=font, stroke_width=2, stroke_fill=(0, 0, 0, 255))
        Y += step
    if scale != 1.0:
        c = c.resize((int(c.width * scale), int(c.height * scale)))
    return c


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("image")
    ap.add_argument("--box", nargs=4, type=int, default=[0, 0, 1080, 1350], metavar=("X0", "Y0", "X1", "Y1"))
    ap.add_argument("--step", type=int, default=50)
    ap.add_argument("--scale", type=float, default=1.0)
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    card = Card(a.image)
    print(f"이미지 영역 {card.b} (배율 가로 {card.kx:.3f} · 세로 {card.ky:.3f})")
    out = draw_ruler(card, a.box, a.step, a.scale)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    out.save(a.out)
    print("저장:", a.out, out.size)


if __name__ == "__main__":
    main()

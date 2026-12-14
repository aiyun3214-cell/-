"""레퍼런스 캡처에서 눈대중이 아니라 픽셀로 재는 도구 모음. 좌표는 모두 카드 좌표(1080x1350 기준).

  python measure.py tone        캡처1.png 캡처2.png ...             # 사진 밝기·채도(전체 / 위 20% / 아래 35%)
  python measure.py color       캡처.png --box 60 1005 600 1100 [--mask yellow|white|dark]
                                                                    # 영역의 대표 색(중앙값 HEX). 글자색은 --mask로 글자 픽셀만 골라서
  python measure.py box         캡처.png --inside 335 1045 1050 1054 --outside 335 1020 1050 1034 [--fill "#E8E8E8"]
                                                                    # 반투명 박스: 안쪽이 바깥보다 밝은지 어두운지, 채움색 가정 시 투명도
  python measure.py gradient    캡처1.png 캡처2.png ... [--from 30]  # 위에서 아래로 밝기 변화(어두운 그라데이션 농도 추정)
  python measure.py composition 캡처1.png ...                         # 윤곽이 모인 중심과 위·중·아래 비율(구도)
  python measure.py lines       캡처.png --box 60 850 1010 1110 [--kind white|yellow|dark]
                                                                    # 글줄의 위·아래·좌·우 끝(글자 높이·줄 간격·시작 x를 읽는 데 씀)

주의: 사진 내용이 섞이므로 그라데이션·투명도는 '범위(±15%)'로 읽는다. 글자 크기는 높이로 환산하지 말고 fit_size.py(폭 맞춤)로 정한다.
"""
import argparse
import sys
from collections import Counter

import numpy as np

from common import CARD_H, CARD_W, Card, hexs, luminance


def _hex_to_rgb(h):
    h = h.lstrip("#")
    return np.array([int(h[i:i + 2], 16) for i in (0, 2, 4)], dtype=float)


def cmd_tone(a):
    rows = []
    for p in a.images:
        c = Card(p)
        arr = c.array()
        lum = luminance(arr)
        mx, mn = arr.max(2), arr.min(2)
        sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0)
        H = lum.shape[0]
        rows.append((lum.mean(), lum[:int(H * .2)].mean(), lum[int(H * .65):].mean(), sat.mean()))
        print(f"{c.path.name}: 밝기 {rows[-1][0]:.0f} (위 {rows[-1][1]:.0f} / 아래 {rows[-1][2]:.0f}) 채도 {rows[-1][3]:.2f}")
    r = np.array(rows)
    print(f"평균: 밝기 {r[:, 0].mean():.0f} (위 {r[:, 1].mean():.0f} / 아래 {r[:, 2].mean():.0f}) 채도 {r[:, 3].mean():.2f}  [{len(r)}장]")


def cmd_color(a):
    arr = Card(a.image).array(tuple(a.box)).reshape(-1, 3)
    if a.mask == "yellow":
        m = (arr[:, 0] > 225) & (arr[:, 1] > 215) & (arr[:, 2] < 110)
    elif a.mask == "white":
        m = arr.min(1) > 235
    elif a.mask == "dark":
        m = arr.max(1) < 70
    else:
        m = np.ones(len(arr), bool)
    sel = arr[m]
    if len(sel) == 0:
        print("고른 픽셀이 없습니다. --mask를 바꾸거나 영역을 확인하세요.")
        return
    print(f"대표색(중앙값) {hexs(np.median(sel, axis=0))} · 고른 픽셀 {len(sel):,}개 / 전체 {len(arr):,}개")
    q = (sel // 16 * 16 + 8).astype(int)
    for col, n in Counter(map(tuple, q)).most_common(5):
        print(f"  자주 나온 색 {hexs(col)}  {n / len(sel):.0%}")


def cmd_box(a):
    c = Card(a.image)
    i, o = c.array(tuple(a.inside)).reshape(-1, 3).mean(0), c.array(tuple(a.outside)).reshape(-1, 3).mean(0)
    ratio = i.mean() / o.mean()
    print(f"안 {hexs(i)} · 바깥 {hexs(o)} · 안÷바깥 밝기 {ratio:.2f} ({'안쪽이 더 밝음(밝은 반투명 박스)' if ratio > 1.03 else '안쪽이 더 어두움(어두운 반투명 박스)' if ratio < 0.97 else '차이 거의 없음'})")
    if a.fill:
        f = _hex_to_rgb(a.fill)
        alpha = np.clip((i - o) / (f - o + 1e-6), 0, 1)
        print(f"채움색 {a.fill}로 가정하면 투명도(알파) 약 {alpha.mean():.2f} (채널별 {np.round(alpha, 2)})")
    print("※ 바깥은 안쪽과 배경이 비슷한 가까운 줄을 고를수록 정확하다.")


def cmd_gradient(a):
    start = a.__dict__["from"]
    prof = []
    for p in a.images:
        lum = luminance(Card(p).array())
        H = lum.shape[0]
        prof.append([lum[int(H * y / 100):int(H * (y + 5) / 100)].mean() for y in range(start, 100, 5)])
    P = np.mean(prof, axis=0)
    base = P[:3].mean()
    print(f"평균 밝기 프로파일 ({len(a.images)}장, 처음 3띠 평균 = 100%)")
    for y, v in zip(range(start, 100, 5), P):
        print(f"  y {y:3d}~{y + 5:3d}%  밝기 {v:5.1f}  상대 {v / base * 100:5.1f}%")
    print("※ 사진 자체가 아래쪽이 어두울 수 있어 오버레이 농도는 '상대 70~85%면 검정 0.15~0.3 안팎'처럼 범위로 읽는다.")


def cmd_composition(a):
    rows = []
    for p in a.images:
        arr = Card(p).array()
        g = arr.mean(2)
        e = (np.abs(np.diff(g, axis=1))[:-1, :] + np.abs(np.diff(g, axis=0))[:, :-1])
        H, W = e.shape
        ys, xs = np.mgrid[0:H, 0:W]
        s = e.sum()
        rows.append(((xs * e).sum() / s / W, (ys * e).sum() / s / H, e[:H // 3].sum() / s, e[H // 3:2 * H // 3].sum() / s, e[2 * H // 3:].sum() / s))
    r = np.array(rows)
    print(f"윤곽 중심 x {r[:, 0].mean() * 100:.0f}% y {r[:, 1].mean() * 100:.0f}% | 윤곽 비율 위 {r[:, 2].mean() * 100:.0f}% 중 {r[:, 3].mean() * 100:.0f}% 아래 {r[:, 4].mean() * 100:.0f}% [{len(r)}장]")
    print("※ 중심이 가운데(50%)에 가까우면 피사체를 가운데에 꽉 채운 구도. 글자 자체의 윤곽도 섞인다.")


def cmd_lines(a):
    c = Card(a.image)
    x0, y0, x1, y1 = a.box
    arr = c.array(tuple(a.box))
    if a.kind == "yellow":
        m = (arr[..., 0] > 225) & (arr[..., 1] > 215) & (arr[..., 2] < 110)
    elif a.kind == "dark":
        m = arr.max(2) < 70
    else:
        m = arr.min(2) > 235
    rows = m.sum(axis=1) > a.minrow
    out, i = [], 0
    while i < len(rows):
        if rows[i]:
            j = i
            while j < len(rows) and (rows[j] or rows[j:j + a.gap].any()):
                j += 1
            cols = np.where(m[i:j].sum(axis=0) > 0)[0]
            out.append((y0 + i / c.ky, y0 + j / c.ky, x0 + cols.min() / c.kx, x0 + cols.max() / c.kx))
            i = j
        else:
            i += 1
    if not out:
        print("글줄을 찾지 못했습니다. --kind나 영역을 확인하세요.")
    for t, b, l, r in out:
        print(f"  y {t:6.0f}~{b:6.0f} (높이 {b - t:4.0f})  x {l:5.0f}~{r:5.0f} (폭 {r - l:4.0f})")
    if len(out) > 1:
        print("  줄 시작 간격(위 줄 위끝 → 다음 줄 위끝):", ", ".join(f"{out[k + 1][0] - out[k][0]:.0f}" for k in range(len(out) - 1)))
    print("※ 높이로 폰트 크기를 환산하지 말 것(받침·자음에 따라 달라진다). 폭이 정확하면 fit_size.py로 크기를 구한다.")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sp = ap.add_subparsers(dest="cmd", required=True)
    p = sp.add_parser("tone"); p.add_argument("images", nargs="+"); p.set_defaults(f=cmd_tone)
    p = sp.add_parser("color"); p.add_argument("image"); p.add_argument("--box", nargs=4, type=int, required=True)
    p.add_argument("--mask", choices=["yellow", "white", "dark", "all"], default="all"); p.set_defaults(f=cmd_color)
    p = sp.add_parser("box"); p.add_argument("image"); p.add_argument("--inside", nargs=4, type=int, required=True)
    p.add_argument("--outside", nargs=4, type=int, required=True); p.add_argument("--fill"); p.set_defaults(f=cmd_box)
    p = sp.add_parser("gradient"); p.add_argument("images", nargs="+"); p.add_argument("--from", type=int, default=30); p.set_defaults(f=cmd_gradient)
    p = sp.add_parser("composition"); p.add_argument("images", nargs="+"); p.set_defaults(f=cmd_composition)
    p = sp.add_parser("lines"); p.add_argument("image"); p.add_argument("--box", nargs=4, type=int, required=True)
    p.add_argument("--kind", choices=["white", "yellow", "dark"], default="white")
    p.add_argument("--minrow", type=int, default=4); p.add_argument("--gap", type=int, default=6); p.set_defaults(f=cmd_lines)
    a = ap.parse_args()
    a.f(a)


if __name__ == "__main__":
    sys.exit(main())

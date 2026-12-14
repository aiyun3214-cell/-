# -*- coding: utf-8 -*-
"""카드 이미지(PNG) 생성. PIL만 사용한다.

- 메뉴·가격 카드, 형식 요약 카드(5개 항목), 점주 사진 자리 표시 이미지.
- 음식·가게 사진처럼 보이는 이미지는 만들지 않는다. 글자와 도형만 그린다.
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONT_DIR = Path("C:/Windows/Fonts")
_REG = ["malgun.ttf", "NanumGothic.ttf", "gulim.ttc"]
_BOLD = ["malgunbd.ttf", "NanumGothicBold.ttf", "malgun.ttf"]

BG = (255, 248, 236)
INK = (60, 45, 35)
SUB = (130, 115, 100)
ACCENT = (192, 80, 40)
LINE = (225, 205, 180)
GRAY = (170, 165, 160)

W = 1080


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    for name in (_BOLD if bold else _REG):
        p = FONT_DIR / name
        if p.exists():
            return ImageFont.truetype(str(p), size)
    return ImageFont.load_default()


def _wrap(draw: ImageDraw.ImageDraw, text: str, font, max_w: int) -> list[str]:
    lines, cur = [], ""
    for ch in text:
        if draw.textlength(cur + ch, font=font) > max_w and cur:
            lines.append(cur)
            cur = ch
        else:
            cur += ch
    if cur:
        lines.append(cur)
    return lines or [""]


def _fmt_price(p) -> str:
    return f"{int(p):,}원" if isinstance(p, (int, float)) else ""


def menu_card(store: dict, out_path: Path, sample: bool = False) -> Path:
    """메뉴·가격 카드. 입력의 menus 목록 그대로 그린다(최대 8개)."""
    name = store.get("name") or "우리 가게"
    menus = (store.get("menus") or [])[:8]
    strengths = store.get("strengths") or []
    row_h = 100
    h = 230 + max(len(menus), 1) * row_h + (150 if strengths else 60) + 100
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([24, 24, W - 24, h - 24], outline=LINE, width=4)
    d.text((70, 70), name, font=_font(54, True), fill=INK)
    d.text((70, 150), "메뉴 · 가격", font=_font(34), fill=ACCENT)
    y = 230
    f_n, f_p = _font(44), _font(44, True)
    for m in menus:
        d.text((70, y), str(m.get("name", "")), font=f_n, fill=INK)
        price = _fmt_price(m.get("price"))
        pw = d.textlength(price, font=f_p)
        d.text((W - 70 - pw, y), price, font=f_p, fill=ACCENT)
        d.line([70, y + 78, W - 70, y + 78], fill=LINE, width=2)
        y += row_h
    if not menus:
        d.text((70, y), "(메뉴 입력 없음)", font=f_n, fill=GRAY)
        y += row_h
    if strengths:
        y += 20
        d.text((70, y), "강점", font=_font(32, True), fill=ACCENT)
        f_s = _font(40)
        text = " · ".join(strengths)
        for i, ln in enumerate(_wrap(d, text, f_s, W - 140)[:2]):
            d.text((70, y + 50 + i * 52), ln, font=f_s, fill=INK)
    if sample:
        d.text((70, h - 80), "시연용 샘플 데이터", font=_font(26), fill=GRAY)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path


FORMAT_ITEMS = [
    ("hook", "훅"),
    ("cut_rhythm", "컷 리듬"),
    ("transition", "전환"),
    ("composition", "구도"),
    ("caption_style", "자막 스타일"),
]


def format_card(trend: dict, out_path: Path, sample: bool = False) -> Path:
    """형식 요약 카드. 훅·컷 리듬·전환·구도·자막 스타일 5개 항목. 값이 없으면 비워 둔다."""
    items = trend.get("items") or {}
    head = " · ".join(x for x in [trend.get("platform"), f"분야 {trend['field']}" if trend.get("field") else None] if x)
    f_v = _font(36)
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    rows = []
    for key, label in FORMAT_ITEMS:
        val = (items.get(key) or "").strip()
        lines = _wrap(probe, val, f_v, W - 340) if val else []
        rows.append((label, val, lines))
    row_hs = [max(110, 50 + len(ln) * 50) for _, _, ln in rows]
    prompt = (trend.get("store_prompt") or "").strip()
    p_lines = _wrap(probe, prompt, _font(34), W - 140) if prompt else []
    h = 270 + sum(row_hs) + (130 + len(p_lines) * 46 if prompt else 40) + 60
    img = Image.new("RGB", (W, h), BG)
    d = ImageDraw.Draw(img)
    d.rectangle([24, 24, W - 24, h - 24], outline=LINE, width=4)
    d.text((70, 66), "트렌드 형식 요약", font=_font(54, True), fill=INK)
    d.text((70, 142), head, font=_font(32), fill=ACCENT)
    if trend.get("format_summary"):
        d.text((70, 190), f"형식: {trend['format_summary']}", font=_font(30), fill=SUB)
    y = 270
    for (label, val, lines), rh in zip(rows, row_hs):
        d.rounded_rectangle([70, y, 270, y + 70], radius=14, fill=ACCENT if val else LINE)
        lw = d.textlength(label, font=_font(32, True))
        d.text((170 - lw / 2, y + 14), label, font=_font(32, True), fill=(255, 255, 255) if val else SUB)
        if val:
            for i, ln in enumerate(lines):
                d.text((300, y + 8 + i * 50), ln, font=f_v, fill=INK)
        else:
            d.line([300, y + 35, 560, y + 35], fill=GRAY, width=3)  # 빈 항목은 선만
        d.line([70, y + rh - 14, W - 70, y + rh - 14], fill=LINE, width=2)
        y += rh
    if prompt:
        y += 20
        d.text((70, y), "우리 가게용", font=_font(32, True), fill=ACCENT)
        for i, ln in enumerate(p_lines):
            d.text((70, y + 52 + i * 46), ln, font=_font(34), fill=INK)
    if sample:
        d.text((70, h - 80), "시연용 샘플 데이터", font=_font(26), fill=GRAY)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path


def photo_slot(out_path: Path, label: str = "점주 사진 자리") -> Path:
    """점주 사진이 없을 때 쓰는 빈 자리 표시. 사진 대용 그림이 아니라 안내 문구만 있다."""
    img = Image.new("RGB", (W, 640), (240, 238, 235))
    d = ImageDraw.Draw(img)
    x0, y0, x1, y1 = 30, 30, W - 30, 610
    step = 24
    for x in range(x0, x1, step * 2):
        d.line([x, y0, min(x + step, x1), y0], fill=GRAY, width=3)
        d.line([x, y1, min(x + step, x1), y1], fill=GRAY, width=3)
    for y in range(y0, y1, step * 2):
        d.line([x0, y, x0, min(y + step, y1)], fill=GRAY, width=3)
        d.line([x1, y, x1, min(y + step, y1)], fill=GRAY, width=3)
    f = _font(48, True)
    tw = d.textlength(label, font=f)
    d.text(((W - tw) / 2, 290), label, font=f, fill=SUB)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path)
    return out_path

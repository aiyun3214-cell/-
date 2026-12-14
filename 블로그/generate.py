# -*- coding: utf-8 -*-
"""가게 정보 + 트렌드 형식 -> 네이버 블로그 에디터에 붙일 HTML 한 덩어리 + 메타 JSON.

LLM 키가 없으므로 템플릿 + 입력 채우기 방식이다. 문장 다듬기 호출 지점은 polish_with_llm()
함수로 분리해 두었고 지금은 호출하지 않는다(use_llm 기본값 False).

사용:
  python generate.py                       # 샘플 3개 모두 생성
  python generate.py --sample 1            # 샘플 1개만
  python generate.py --input 신청건.json   # 웹사이트에서 넘어온 신청 건(JSON)
  python generate.py --no-ai-note          # 하단 AI 활용 문구 끄기

웹사이트에서 부를 때:  generate_post(request: dict) -> dict (메타. html_file 경로 포함)
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from datetime import datetime
from pathlib import Path

from charts import format_card, menu_card, photo_slot

BASE = Path(__file__).resolve().parent
OUT_DIR = BASE / "출력"

AI_NOTE = "AI의 도움을 받아 작성한 글입니다."
PROMO_NOTE = "이 글은 가게 홍보를 위해 작성했습니다."

# ---------------------------------------------------------------- 샘플 입력
# 시연용 샘플. 샘플 1은 기획서 예시 값, 2·3은 메뉴·강점·톤을 바꾼 가상 값이다.
# 샘플에 없는 항목(주소, 영업시간, SNS, 가게 이름 등)은 None 으로 두고 글에 넣지 않는다.
SAMPLES = {
    "sample1": {
        "id": "sample1",
        "sample": True,
        "store": {
            "name": None,
            "menus": [{"name": "순대국밥", "price": 9000}],
            "strengths": ["20년 같은 육수"],
            "hours": None, "address": None, "sns": None,
            "tone": "정겹게",
            "photos": [],
        },
        "trend": {
            "platform": "릴스", "field": "패션",
            "format_summary": "전·후 전환 + 비트 컷 0.5초",
            "store_prompt": "빈 그릇 → 비트에 맞춰 완성된 국밥으로 전환, 0.5초 컷 6개",
            "items": {"hook": "", "cut_rhythm": "0.5초 컷 6개",
                      "transition": "빈 그릇 → 비트에 맞춰 완성된 국밥으로 전환",
                      "composition": "", "caption_style": ""},
        },
    },
    "sample2": {
        "id": "sample2",
        "sample": True,
        "store": {
            "name": "샘플분식",
            "menus": [{"name": "떡볶이", "price": 4500}, {"name": "김밥", "price": 3500},
                      {"name": "어묵", "price": 2000}],
            "strengths": ["주문 즉시 조리"],
            "hours": None, "address": None, "sns": None,
            "tone": "활기차게",
            "photos": [],
        },
        "trend": {
            "platform": "릴스", "field": "패션",
            "format_summary": "전·후 전환 + 비트 컷 0.5초",
            "store_prompt": "빈 접시 → 비트에 맞춰 완성된 떡볶이로 전환, 0.5초 컷 6개",
            "items": {"hook": "", "cut_rhythm": "0.5초 컷 6개",
                      "transition": "빈 접시 → 비트에 맞춰 완성된 떡볶이로 전환",
                      "composition": "", "caption_style": ""},
        },
    },
    "sample3": {
        "id": "sample3",
        "sample": True,
        "store": {
            "name": "샘플카페",
            "menus": [{"name": "아메리카노", "price": 4000}, {"name": "수제 쿠키", "price": 3000}],
            "strengths": ["직접 구운 쿠키", "매일 아침 로스팅"],
            "hours": "10:00~20:00", "address": None, "sns": "@sample_cafe",
            "tone": "차분하게",
            "photos": [],
        },
        "trend": {
            "platform": "릴스", "field": "패션",
            "format_summary": "전·후 전환 + 비트 컷 0.5초",
            "store_prompt": "빈 컵 → 비트에 맞춰 완성된 음료로 전환, 0.5초 컷 8개",
            "items": {"hook": "첫 컷은 빈 컵 클로즈업", "cut_rhythm": "0.5초 컷 8개",
                      "transition": "빈 컵 → 비트에 맞춰 완성된 음료로 전환",
                      "composition": "위에서 내려다본 구도", "caption_style": ""},
        },
    },
}

# ---------------------------------------------------------------- 말투 템플릿
TONES = {
    "정겹게": {
        "emo": ["😊", "🎬", "✂️", "🏡"],
        "greet": "안녕하세요, {name}입니다.",
        "lead": "오늘은 요즘 영상에서 보이는 '{fmt}' 형식을 저희 가게 식으로 바꿔서 소개해 드릴게요.",
        "pride": "저희 가게가 내세우는 건 '{s}'예요.",
        "menu_line": "대표 메뉴는 {menus}이에요.",
        "hours_line": "영업시간은 {hours}이에요.",
        "addr_line": "가게 위치는 {address}예요.",
        "h1": "{name}는 이런 곳이에요", "h2": "요즘 보이는 영상 형식", "h3": "저희 가게 버전으로 바꾸면", "h4": "마치며",
        "s2": ["{platform}에서 쓰이는 형식을 하나 가져왔어요.", "참고한 형식은 '{fmt}'이고, 분야는 {field}예요.",
               "다른 분야의 형식이지만 구조만 빌려 와서 저희 메뉴에 맞게 바꿔 보려고 해요."],
        "s3": "우리 가게용으로 정리한 한 줄은 '{prompt}'예요. 아래 표에 항목별로 나눠 적어 봤어요.",
        "cut": "{n}개 컷을 이어 붙이면 영상은 약 {total}초 분량이 돼요.",
        "close": ["여기까지 읽어 주셔서 고맙습니다.", "편하게 들러 주세요."],
        "title_suffix": "{platform} 영상으로 담아 봅니다",
    },
    "활기차게": {
        "emo": ["🔥", "🎬", "✂️", "🙌"],
        "greet": "안녕하세요, {name}입니다!",
        "lead": "오늘은 요즘 영상에서 보이는 '{fmt}' 형식을 우리 가게에 맞게 바꿔 소개합니다!",
        "pride": "우리 가게의 자랑은 '{s}'입니다!",
        "menu_line": "메뉴는 {menus}입니다.",
        "hours_line": "영업시간은 {hours}입니다.",
        "addr_line": "위치는 {address}입니다.",
        "h1": "{name}, 이런 가게예요!", "h2": "요즘 뜨는 영상 형식 한눈에", "h3": "우리 가게 버전은 이렇게!", "h4": "마무리",
        "s2": ["이번에는 {platform}에서 쓰이는 형식을 가져왔습니다.", "형식 이름은 '{fmt}', 분야는 {field}입니다.",
               "분야는 달라도 구조는 그대로 옮길 수 있게 바꿔 봤어요!"],
        "s3": "우리 가게용 한 줄 요약은 '{prompt}'입니다! 항목별 계획은 아래 표에서 확인해 주세요.",
        "cut": "컷이 {n}개라서 이어 붙이면 약 {total}초짜리 영상이 됩니다.",
        "close": ["끝까지 읽어 주셔서 감사합니다!", "많이 찾아 주세요!"],
        "title_suffix": "{platform} 영상으로 이렇게 찍어 봅니다",
    },
    "차분하게": {
        "emo": ["☕", "🎞️", "📝", "🌿"],
        "greet": "안녕하세요, {name}입니다.",
        "lead": "이번 글에서는 최근 영상에서 쓰이는 '{fmt}' 형식을 저희 가게에 맞게 옮겨 소개합니다.",
        "pride": "저희 가게의 강점은 '{s}'입니다.",
        "menu_line": "메뉴는 {menus}입니다.",
        "hours_line": "영업시간은 {hours}입니다.",
        "addr_line": "위치는 {address}입니다.",
        "h1": "{name} 소개", "h2": "참고한 영상 형식", "h3": "저희 가게에 맞춘 구성", "h4": "마치며",
        "s2": ["{platform}에서 쓰이는 형식을 참고했습니다.", "형식은 '{fmt}'이며 분야는 {field}입니다.",
               "분야가 다르므로 구조만 가져와 저희 메뉴에 맞게 조정했습니다."],
        "s3": "저희 가게용으로 정리한 내용은 '{prompt}'입니다. 항목별 내용은 표로 나누어 적었습니다.",
        "cut": "컷 {n}개를 이으면 영상 길이는 약 {total}초입니다.",
        "close": ["읽어 주셔서 감사합니다.", "방문해 주시면 감사하겠습니다."],
        "title_suffix": "{platform} 영상으로 소개합니다",
    },
}

ITEM_LABELS = [("hook", "훅"), ("cut_rhythm", "컷 리듬"), ("transition", "전환"),
               ("composition", "구도"), ("caption_style", "자막 스타일")]

BANNED = ["무조건", "100%", "반드시", "보장", "최고", "1위", "대박", "폭발", "매출", "수익", "조회수"]

_NUM_RE = re.compile(r"\d+(?:[.,]\d+)*")


# ---------------------------------------------------------------- 유틸
def _price(p) -> str:
    return f"{int(p):,}원"


def _esc(s) -> str:
    return html.escape(str(s), quote=False)


def _attr(s) -> str:
    return html.escape(str(s), quote=True)


def _nums(text: str) -> set[str]:
    return {m.replace(",", "") for m in _NUM_RE.findall(text)}


def _s(v) -> str:
    return (v or "").strip() if isinstance(v, str) else ""


def _fmt_g(x: float) -> str:
    return f"{x:g}"


def polish_with_llm(blocks: list[tuple], tone: str) -> list[tuple]:
    """LLM 문장 다듬기 호출 지점. 지금은 호출하지 않는다.

    LLM 키가 데이터\\.env 에 들어가면 여기서 ("p", 문장) 블록의 문장만 다듬어 반환한다.
    숫자·메뉴명·가격은 바꾸지 않아야 하며, 반환 후 lint_post() 를 다시 통과해야 한다.
    """
    raise NotImplementedError("LLM 키 입력 후 구현")


def refine(blocks: list[tuple], tone: str, use_llm: bool = False) -> list[tuple]:
    return polish_with_llm(blocks, tone) if use_llm else blocks


# ---------------------------------------------------------------- 본문 구성
def build_blocks(req: dict, images: dict) -> tuple[list[tuple], dict]:
    """(블록 목록, 추적 정보). 블록: (종류, ...). 종류 h1/h2/p/table/img/hr."""
    store, trend = req["store"], req.get("trend") or {}
    tone = store.get("tone") or "정겹게"
    T = TONES.get(tone) or TONES["정겹게"]
    e1, e2, e3, e4 = T["emo"]
    name = _s(store.get("name")) or "우리 가게"
    menus = [m for m in (store.get("menus") or []) if _s(m.get("name"))]
    strengths = [x for x in (store.get("strengths") or []) if _s(x)]
    platform, field = _s(trend.get("platform")), _s(trend.get("field"))
    fmt, prompt = _s(trend.get("format_summary")), _s(trend.get("store_prompt"))
    items = {k: _s((trend.get("items") or {}).get(k)) for k, _ in ITEM_LABELS}
    omitted, numbers = [], []

    def num(text, source, derived=False):
        numbers.append({"text": text, "source": source, "derived": derived, "sample": bool(req.get("sample"))})

    # 제목
    lead = strengths[0] if strengths else name
    main_menu = menus[0]["name"] if menus else ""
    title = " ".join(x for x in [lead, main_menu] if x) + ", " + T["title_suffix"].format(platform=platform or "짧은")
    if strengths:
        num(strengths[0], "입력 store.strengths[0]")
    for i, m in enumerate(menus):
        if m.get("price") is not None:
            num(_price(m["price"]), f"입력 store.menus[{i}].price")

    B: list[tuple] = []
    B.append(("h1", title))
    # 도입
    B.append(("p", f"{T['greet'].format(name=name)} {e1}"))
    if fmt:
        B.append(("p", T["lead"].format(fmt=fmt)))
    if strengths:
        B.append(("p", T["pride"].format(s=strengths[0])))

    # 소제목 1: 가게
    B.append(("h2", f"{e1} " + T["h1"].format(name=name)))
    if menus:
        ml = ", ".join(f"{m['name']}({_price(m['price'])})" if m.get("price") is not None else m["name"] for m in menus)
        B.append(("p", T["menu_line"].format(menus=ml)))
    else:
        omitted.append("store.menus")
    if len(strengths) > 1:
        B.append(("p", "그 밖의 강점: " + ", ".join(f"'{x}'" for x in strengths[1:]) + "."))
        for j, x in enumerate(strengths[1:], 1):
            num(x, f"입력 store.strengths[{j}]")
    if _s(store.get("hours")):
        B.append(("p", T["hours_line"].format(hours=store["hours"].strip())))
        num(store["hours"].strip(), "입력 store.hours")
    else:
        omitted.append("store.hours")
    if _s(store.get("address")):
        B.append(("p", T["addr_line"].format(address=store["address"].strip())))
    else:
        omitted.append("store.address")
    B.append(("img", images["photo"]))
    if menus:
        rows = [[m["name"], _price(m["price"]) if m.get("price") is not None else ""] for m in menus]
        B.append(("table", "메뉴 · 가격", ["메뉴", "가격"], rows))
    B.append(("img", images["menu_card"]))

    # 소제목 2: 트렌드
    B.append(("h2", f"{e2} " + T["h2"]))
    if fmt or platform:
        for sent in T["s2"]:
            if "{field}" in sent and not field:
                continue
            if "{platform}" in sent and not platform:
                continue
            if "{fmt}" in sent and not fmt:
                continue
            B.append(("p", sent.format(platform=platform, fmt=fmt, field=field)))
    else:
        omitted.append("trend.platform/format_summary")

    # 소제목 3: 우리 가게 버전
    B.append(("h2", f"{e3} " + T["h3"]))
    if prompt:
        B.append(("p", T["s3"].format(prompt=prompt)))
    else:
        omitted.append("trend.store_prompt")
    plan = []
    if platform or fmt or field:
        plan.append(["트렌드 형식", " · ".join(x for x in [platform, f"분야 {field}" if field else "", fmt] if x)])
    if prompt:
        plan.append(["우리 가게용", prompt])
    for k, label in ITEM_LABELS:
        if items[k]:
            plan.append([label, items[k]])
        else:
            omitted.append(f"trend.items.{k}")
    if plan:
        B.append(("table", "트렌드 형식 → 우리 가게용 콘텐츠 계획", ["구분", "내용"], plan))
    B.append(("img", images["format_card"]))
    m = re.search(r"(\d+(?:\.\d+)?)\s*초\s*컷\s*(\d+)\s*개", items["cut_rhythm"])
    if m:
        sec, n = float(m.group(1)), int(m.group(2))
        total = _fmt_g(round(sec * n, 2))
        B.append(("p", T["cut"].format(n=n, total=total)))
        num(f"{_fmt_g(sec)}초", "입력 trend.items.cut_rhythm")
        num(f"{n}개", "입력 trend.items.cut_rhythm")
        num(f"{total}초", f"계산: {_fmt_g(sec)}초 x {n}개 (trend.items.cut_rhythm)", derived=True)
    elif items["cut_rhythm"]:
        num(items["cut_rhythm"], "입력 trend.items.cut_rhythm")

    # 소제목 4: 마치며
    B.append(("h2", f"{e4} " + T["h4"]))
    B.append(("p", " ".join(T["close"])))
    if _s(store.get("sns")):
        B.append(("p", f"가게 소식: {store['sns'].strip()}"))
    else:
        omitted.append("store.sns")

    opts = req.get("options") or {}
    B.append(("hr",))
    if opts.get("promo_notice", True):
        B.append(("note", PROMO_NOTE))
    if opts.get("ai_note", True):
        B.append(("note", AI_NOTE))
    return B, {"title": title, "omitted_fields": sorted(set(omitted)), "numbers": numbers}


# ---------------------------------------------------------------- HTML 렌더
def _render(blocks: list[tuple]) -> str:
    out = []
    for b in blocks:
        k = b[0]
        if k == "h1":
            out.append(f'<h1 style="font-size:24px;">{_esc(b[1])}</h1>')
        elif k == "h2":
            out.append(f'<h2 style="font-size:20px;margin-top:28px;">{_esc(b[1])}</h2>')
        elif k == "p":
            out.append(f"<p>{_esc(b[1])}</p>")
        elif k == "note":
            out.append(f'<p style="font-size:13px;color:#777;">{_esc(b[1])}</p>')
        elif k == "hr":
            out.append("<hr>")
        elif k == "table":
            _, cap, head, rows = b
            t = [f"<p><b>{_esc(cap)}</b></p>", '<table border="1" cellpadding="8" style="border-collapse:collapse;width:100%;">',
                 "<tr>" + "".join(f'<th style="background:#f6efe4;">{_esc(h)}</th>' for h in head) + "</tr>"]
            for r in rows:
                t.append("<tr>" + "".join(f"<td>{_esc(c)}</td>" for c in r) + "</tr>")
            t.append("</table>")
            out.append("\n".join(t))
        elif k == "img":
            im = b[1]
            slot = ' data-slot="unfilled"' if im["kind"] == "placeholder" else ""
            out.append(f'<p style="text-align:center;"><img src="{_attr(im["file"])}" alt="{_attr(im["alt"])}" '
                       f'width="720"{slot}></p>')
    return "\n".join(out)


def _plain(blocks: list[tuple], include_notes: bool = False) -> str:
    parts = []
    for b in blocks:
        if b[0] in ("h1", "h2", "p"):
            parts.append(b[1])
        elif b[0] == "table":
            parts.append(b[1])
            parts += [c for r in b[3] for c in r]
        elif b[0] == "note" and include_notes:
            parts.append(b[1])
    return "\n".join(parts)


# ---------------------------------------------------------------- 점검
def lint_post(req: dict, blocks: list[tuple], derived_nums: set[str]) -> dict:
    issues = []
    body = _plain(blocks)
    inp = json.dumps(req.get("store", {}), ensure_ascii=False) + json.dumps(req.get("trend", {}), ensure_ascii=False)
    for w in BANNED:
        if w in body or w in inp:
            issues.append(f"금지·과장 표현: {w}")
    # 입력에 없는 숫자
    allowed = _nums(inp)
    for m in (req.get("store", {}).get("menus") or []):
        if m.get("price") is not None:
            allowed.add(str(int(m["price"])))
    allowed |= derived_nums
    for n in sorted(_nums(body) - allowed):
        issues.append(f"입력에 없는 숫자: {n}")
    # 같은 문장 반복
    prose = "\n".join(b[1] for b in blocks if b[0] in ("h1", "h2", "p"))
    sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n", prose) if len(s.strip()) >= 6]
    dup = {s for s in sents if sents.count(s) > 1}
    for s in sorted(dup):
        issues.append(f"반복 문장: {s}")
    return {"ok": not issues, "issues": issues}


# ---------------------------------------------------------------- 진입점
def generate_post(req: dict, out_dir: Path | None = None) -> dict:
    """신청 건 하나 -> HTML·PNG·메타 생성. 메타(dict)를 반환한다."""
    out = Path(out_dir) if out_dir else OUT_DIR
    out.mkdir(parents=True, exist_ok=True)
    pid = re.sub(r"[^\w\-]", "_", str(req.get("id") or datetime.now().strftime("post_%Y%m%d_%H%M%S")))
    store, trend = req["store"], req.get("trend") or {}
    sample = bool(req.get("sample"))
    name = _s(store.get("name")) or "우리 가게"
    menus = [m for m in (store.get("menus") or []) if _s(m.get("name"))]
    main_menu = menus[0]["name"] if menus else "대표 메뉴"
    warnings = []

    # 이미지 3자리: 점주 사진(또는 빈 자리), 메뉴·가격 카드, 형식 요약 카드
    photo_alt = f"{name}의 {main_menu} 사진"
    photos = [p for p in (store.get("photos") or []) if _s(p)]
    if photos and Path(photos[0]).is_file():
        dst = out / f"{pid}_photo1{Path(photos[0]).suffix.lower()}"
        shutil.copyfile(photos[0], dst)
        photo = {"slot": "photo", "kind": "owner_photo", "file": dst.name, "alt": photo_alt}
    else:
        if photos:
            warnings.append(f"사진 경로를 찾을 수 없음: {photos[0]}")
        photo_slot(out / f"{pid}_photo_slot.png", "점주 사진 자리 (" + main_menu + ")")
        photo = {"slot": "photo", "kind": "placeholder", "file": f"{pid}_photo_slot.png", "alt": photo_alt}
    menu_card(store, out / f"{pid}_menu_card.png", sample)
    format_card(trend, out / f"{pid}_format_card.png", sample)
    images = {
        "photo": photo,
        "menu_card": {"slot": "menu_card", "kind": "card", "file": f"{pid}_menu_card.png", "alt": f"{name} 메뉴·가격 카드"},
        "format_card": {"slot": "format_card", "kind": "card", "file": f"{pid}_format_card.png", "alt": "트렌드 형식 요약 카드(훅·컷 리듬·전환·구도·자막 스타일)"},
    }

    tone = store.get("tone") or "정겹게"
    if tone not in TONES:
        warnings.append(f"알 수 없는 톤 '{tone}': 정겹게 템플릿 사용")
    blocks, trace = build_blocks(req, images)
    blocks = refine(blocks, tone, use_llm=bool((req.get("options") or {}).get("use_llm", False)))

    derived = {_nums(n["text"]).pop() for n in trace["numbers"] if n["derived"] and _nums(n["text"])}
    lint = lint_post(req, blocks, derived)

    fragment = _render(blocks)
    html_doc = (
        '<!DOCTYPE html>\n<html lang="ko"><head><meta charset="utf-8">'
        f"<title>{_esc(trace['title'])}</title></head><body>\n"
        + (f"<!-- sample: true (시연용 샘플 데이터) -->\n" if sample else "")
        + "<!--BLOG_START-->\n" + fragment + "\n<!--BLOG_END-->\n</body></html>\n"
    )
    html_path = out / f"{pid}_post.html"
    html_path.write_text(html_doc, encoding="utf-8")

    unfilled = [im["slot"] for im in images.values() if im["kind"] == "placeholder"]
    meta = {
        "id": pid,
        "sample": sample,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "generator": {"method": "template+input", "llm_used": False},
        "title": trace["title"],
        "tone": tone,
        "html_file": str(html_path),
        "images": list(images.values()),
        "unfilled_image_slots": unfilled,
        "ai_note": bool((req.get("options") or {}).get("ai_note", True)),
        "promo_notice": bool((req.get("options") or {}).get("promo_notice", True)),
        "numbers": trace["numbers"],
        "omitted_fields": trace["omitted_fields"],
        "lint": lint,
        "warnings": warnings,
        "input": {"store": store, "trend": trend},
        "data_sources": "입력(가게 정보·트렌드 형식)만 사용. 데이터\\광주 파일·상권분석 숫자 미사용",
    }
    meta_path = out / f"{pid}_post.meta.json"
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    meta["meta_file"] = str(meta_path)
    return meta


def main(argv=None):
    ap = argparse.ArgumentParser(description="가게 홍보 블로그 글 생성")
    ap.add_argument("--sample", choices=["1", "2", "3", "all"], default="all")
    ap.add_argument("--input", help="신청 건 JSON 경로 (지정하면 샘플 대신 사용)")
    ap.add_argument("--no-ai-note", action="store_true", help="하단 AI 활용 문구 제외")
    ap.add_argument("--out", help="출력 폴더(기본: 블로그\\출력)")
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    if a.input:
        reqs = [json.loads(Path(a.input).read_text(encoding="utf-8"))]
    elif a.sample == "all":
        reqs = [json.loads(json.dumps(v)) for v in SAMPLES.values()]
    else:
        reqs = [json.loads(json.dumps(SAMPLES[f"sample{a.sample}"]))]
    for r in reqs:
        if a.no_ai_note:
            r.setdefault("options", {})["ai_note"] = False
        meta = generate_post(r, a.out)
        status = "점검 통과" if meta["lint"]["ok"] else "점검 문제: " + "; ".join(meta["lint"]["issues"])
        print(f"{meta['id']}: {meta['html_file']} ({status})")
        for w in meta["warnings"]:
            print("  주의:", w)
        if meta["unfilled_image_slots"]:
            print("  비어 있는 이미지 자리:", ", ".join(meta["unfilled_image_slots"]))


if __name__ == "__main__":
    main()

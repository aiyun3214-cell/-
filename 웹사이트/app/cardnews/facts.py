"""규칙 1: 사실 제한. AI가 쓴 모든 문구가 사장님 입력 사실(facts)에 근거하는지 코드가 검사한다.

막는 것(blocker, 하나라도 있으면 카드를 만들 수 없다):
  - 근거 사실 번호(fact_ids)가 없거나 존재하지 않는 번호를 인용
  - 문구 속 숫자(연도·가격·인원·시간 등)가 인용한 사실에 없는 경우
  - '최고·유일·유명·인증' 같은 단정 표현이 인용한 사실에 없는 경우
  - 글자 수 상한 초과(카드에서 넘침)
  - 주소·전화번호·영업시간을 AI가 직접 쓴 경우(이 값은 코드가 입력값 그대로 채운다)
알리는 것(warn, 사람이 눈으로 확인):
  - 인용한 사실과 글자 조각이 거의 겹치지 않는 문구(바꿔 쓰다가 뜻이 달라졌을 수 있음)
  - 사장님이 직접 넣은 문구(owner)
  - 사진 해상도가 낮음 등
"""
import re

from . import config as C

OWNER = "owner"          # 사장님이 직접 넣은 문구의 표시(사실 번호 대신). 허용하되 경고로 남긴다.
_num = re.compile(r"\d[\d,]*\.?\d*")


def _digits(text: str) -> set:
    return {m.group(0).replace(",", "").rstrip(".") for m in _num.finditer(text)}


def _bigrams(text: str) -> set:
    t = re.sub(r"[^0-9A-Za-z가-힣]", "", text)
    return {t[i:i + 2] for i in range(len(t) - 1)}


def _facts_by_id(job_input: dict) -> dict:
    return {f["id"]: f["text"] for f in job_input.get("facts", [])}


def _check_text(text: str, fact_ids: list, where: str, facts: dict, fixed_blob: str, out: list, limit_key=None):
    text = (text or "").strip()
    if not text:
        return
    if limit_key and len(text) > C.LIMITS[limit_key]:
        out.append(("blocker", where, f"글자 수 초과({len(text)}자 > {C.LIMITS[limit_key]}자): '{text}'"))
    if not fact_ids:
        out.append(("blocker", where, f"근거 사실 번호(fact_ids)가 없습니다: '{text}'"))
        return
    if OWNER in fact_ids:
        out.append(("warn", where, f"사장님이 직접 넣은 문구입니다(근거 없음, 사장님 확인): '{text}'"))
        return
    unknown = [i for i in fact_ids if i not in facts]
    if unknown:
        out.append(("blocker", where, f"없는 사실 번호를 인용했습니다 {unknown}: '{text}'"))
        return
    cited = " ".join(facts[i] for i in fact_ids)
    # 숫자
    extra = _digits(text) - _digits(cited)
    if extra:
        out.append(("blocker", where, f"인용한 사실에 없는 숫자 {sorted(extra)}: '{text}'"))
    # 단정 표현
    for w in C.CLAIM_WORDS:
        if w in text and w not in cited:
            out.append(("blocker", where, f"근거 없는 단정 표현 '{w}': '{text}'"))
    # 주소·전화·영업시간은 AI가 쓰면 안 됨(코드가 입력값으로 채움)
    for key in ("address", "phone", "hours"):
        v = (fixed_blob and fixed_blob.get(key)) or ""
        if v and v.replace(" ", "") in text.replace(" ", ""):
            out.append(("blocker", where, f"{key} 값은 AI가 쓰지 않습니다(코드가 입력값으로 채움): '{text}'"))
    # 겹침(바꿔 쓴 정도)
    b = _bigrams(text)
    if b:
        overlap = len(b & _bigrams(cited)) / len(b)
        if overlap < C.MIN_OVERLAP:
            out.append(("warn", where, f"인용한 사실과 거의 겹치지 않습니다({overlap:.0%}). 뜻이 달라졌는지 확인: '{text}'"))


def validate(copy: dict, job_input: dict, photos_meta: dict | None = None) -> list:
    """문제 목록 [(level, where, message)]를 돌려준다. level은 'blocker' 또는 'warn'."""
    out: list = []
    facts = _facts_by_id(job_input)
    fixed = job_input.get("fixed", {})
    photo_ids = {p["id"] for p in job_input.get("photos", [])}
    if not copy.get("slides"):
        out.append(("blocker", "전체", "만들 장이 없습니다(사실이 부족해 AI가 모두 건너뛴 경우일 수 있음)."))
    n = len(copy.get("slides", []))
    for i, s in enumerate(copy.get("slides", []), 1):
        w = f"{i}장({s['kind']})"
        if s["kind"] == "info" and i != n:
            out.append(("blocker", w, "info(정보) 장은 맨 마지막이어야 합니다."))
        for key in ("photo_id", "detail_photo_id"):
            pid = s.get(key) or ""
            if pid and pid not in photo_ids:
                out.append(("blocker", w, f"없는 사진 번호입니다: {key}={pid}"))
        if s["kind"] in ("cover", "place", "process", "menu") and not s.get("photo_id"):
            out.append(("blocker", w, "사진이 지정되지 않았습니다."))
        sf = s.get("fact_ids", [])
        _check_text(s.get("label", ""), sf, w + " 라벨", facts, fixed, out, "label")
        _check_text(s.get("name", ""), sf, w + " 이름", facts, fixed, out, "name")
        for j, h in enumerate(s.get("headline", []), 1):
            _check_text(h["text"], sf, w + f" 제목{j}", facts, fixed, out, "headline_line")
        for j, ln in enumerate(s.get("lines", []), 1):
            _check_text(ln["text"], ln.get("fact_ids", []), w + f" 설명{j}", facts, fixed, out, "line")
        if s.get("chip_text"):
            _check_text(s["chip_text"], s.get("chip_fact_ids", []), w + " 칸", facts, fixed, out, "chip")
        for it in s.get("items", []):
            _check_text(it["name"], it.get("fact_ids", []), w + " 항목", facts, fixed, out, "name")
            if it.get("photo_id") and it["photo_id"] not in photo_ids:
                out.append(("blocker", w, f"없는 사진 번호입니다: {it['photo_id']}"))
        if len(s.get("lines", [])) > 3:
            out.append(("blocker", w, "설명이 3줄을 넘습니다."))
        if s["kind"] == "menu_list" and not (1 <= len(s.get("items", [])) <= 3):
            out.append(("blocker", w, "menu_list는 항목이 1~3개여야 합니다."))
    if photos_meta:
        for pid, m in photos_meta.items():
            if m.get("low_res"):
                out.append(("warn", f"사진 {pid}", "해상도가 낮아 크게 쓰면 흐려집니다(띠 모양으로 배치됨)."))
    return out

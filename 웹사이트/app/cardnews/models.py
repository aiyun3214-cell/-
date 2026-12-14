"""AI 응답 형식(JSON 스키마)과 작업 폴더 파일 읽기·쓰기."""
import hashlib
import json
from pathlib import Path

PHOTO_CATEGORIES = ["exterior", "interior", "process", "menu", "detail", "unusable"]
SLIDE_KINDS = ["cover", "place", "process", "menu", "menu_list", "info"]

_s = {"type": "string"}
_fact_ids = {"type": "array", "items": _s}

OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {
        "photos": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "id": _s,
                "category": {"type": "string", "enum": PHOTO_CATEGORIES},
                "quality": {"type": "string", "enum": ["good", "ok", "poor"]},
                "white_background": {"type": "boolean"},
                "focus_x": {"type": "number"},
                "focus_y": {"type": "number"},
                "note": _s},
            "required": ["id", "category", "quality", "white_background", "focus_x", "focus_y", "note"],
            "additionalProperties": False}},
        "slides": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": SLIDE_KINDS},
                "photo_id": _s,
                "detail_photo_id": _s,
                "label": _s,
                "name": _s,
                "headline": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"text": _s, "highlight": {"type": "boolean"}},
                    "required": ["text", "highlight"], "additionalProperties": False}},
                "fact_ids": _fact_ids,
                "lines": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"text": _s, "fact_ids": _fact_ids},
                    "required": ["text", "fact_ids"], "additionalProperties": False}},
                "chip_text": _s,
                "chip_fact_ids": _fact_ids,
                "items": {"type": "array", "items": {
                    "type": "object",
                    "properties": {"photo_id": _s, "name": _s, "fact_ids": _fact_ids},
                    "required": ["photo_id", "name", "fact_ids"], "additionalProperties": False}}},
            "required": ["kind", "photo_id", "detail_photo_id", "label", "name", "headline", "fact_ids",
                         "lines", "chip_text", "chip_fact_ids", "items"],
            "additionalProperties": False}},
        "skipped": {"type": "array", "items": {
            "type": "object",
            "properties": {"what": _s, "reason": _s},
            "required": ["what", "reason"], "additionalProperties": False}},
    },
    "required": ["photos", "slides", "skipped"],
    "additionalProperties": False,
}


def load_json(p: Path):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def save_json(p: Path, data) -> None:
    Path(p).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def content_hash(copy: dict, job_input: dict) -> str:
    """사람이 확인한 내용의 지문. 문구·사진 배치·고정 정보(주소 등)가 하나라도 바뀌면 달라진다."""
    body = {"slides": copy["slides"], "photos": copy["photos"], "store_name": job_input["store_name"],
            "fixed": job_input.get("fixed", {}), "credits": job_input.get("credits", ""),
            "handle": job_input.get("handle", "")}
    return hashlib.sha256(json.dumps(body, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def check_shape(data, schema=None, path="응답") -> list:
    """응답 JSON이 OUTPUT_SCHEMA 모양인지 검사한다(필수 칸, 형식, 허용 값, 모르는 칸). 사람·코딩 에이전트가 쓴 파일의 실수를 알려 주려는 용도."""
    schema = OUTPUT_SCHEMA if schema is None else schema
    errs = []
    t = schema.get("type")
    if t == "object":
        if not isinstance(data, dict):
            return [f"{path}: 객체여야 합니다"]
        for k in schema.get("required", []):
            if k not in data:
                errs.append(f"{path}: 필수 칸 '{k}'가 없습니다")
        props = schema.get("properties", {})
        for k, v in data.items():
            if k.startswith("_"):                       # '_설명' 같은 메모 칸은 허용
                continue
            if k not in props:
                errs.append(f"{path}: 모르는 칸 '{k}'가 있습니다")
            else:
                errs += check_shape(v, props[k], f"{path}.{k}")
    elif t == "array":
        if not isinstance(data, list):
            return [f"{path}: 목록이어야 합니다"]
        for i, v in enumerate(data):
            errs += check_shape(v, schema["items"], f"{path}[{i}]")
    elif t == "string":
        if not isinstance(data, str):
            errs.append(f"{path}: 글자여야 합니다")
        elif "enum" in schema and data not in schema["enum"]:
            errs.append(f"{path}: '{data}'는 허용 값이 아닙니다 {schema['enum']}")
    elif t == "boolean":
        if not isinstance(data, bool):
            errs.append(f"{path}: true/false여야 합니다")
    elif t == "number":
        if isinstance(data, bool) or not isinstance(data, (int, float)):
            errs.append(f"{path}: 숫자여야 합니다")
    return errs

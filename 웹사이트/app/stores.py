"""기준 가게(페르소나) 목록과 가게별 자료 위치.

data\\stores\\stores.json 에 가게를 적는다. 첫 가게(gukbap)의 가이드·실루엣·가이드 영상은 data\\ 바로 아래,
다른 가게는 data\\stores\\<가게>\\ 아래에 둔다. 분석(원본 영상 설명)은 가게와 상관없이 함께 쓴다.
"""
import json

from .config import BASE_DIR

DATA = BASE_DIR / "data"
DEFAULT = "gukbap"


def all_stores() -> list[dict]:
    path = DATA / "stores" / "stores.json"
    if not path.is_file():
        return [{"id": DEFAULT, "name": "청년국밥", "persona": "20년째 국밥집을 운영 중인 사장"}]
    return json.loads(path.read_text(encoding="utf-8"))


def normalize(store: str | None) -> str:
    """목록에 있는 가게만 통과시킨다(경로에 쓰는 값이므로)."""
    return store if any(s["id"] == store for s in all_stores()) else DEFAULT


def get(store: str | None) -> dict:
    key = normalize(store)
    return next(s for s in all_stores() if s["id"] == key)


def folder(store: str | None, kind: str):
    """kind: guides | overlays | previews"""
    key = normalize(store)
    return DATA / kind if key == DEFAULT else DATA / "stores" / key / kind


def shop_versions(store: str | None) -> dict | None:
    """가게별 "우리 가게용으로 바꾸면" 문장(영상 ID -> 문장). 기본 가게는 분석 결과의 값을 그대로 쓴다."""
    key = normalize(store)
    if key == DEFAULT:
        return None
    path = DATA / "stores" / key / "shop_versions.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}

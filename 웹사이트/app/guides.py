"""촬영 가이드(data\\guides\\<영상 ID>.json) 읽기와 검사.

가이드 하나에는 촬영자용 지시(shots)와 편집 에이전트용 구성(edit)이 함께 있다.
공통 원칙·설정·편집 규칙은 data\\guides\\_common.json에 있다.

    python -m app.guides        # 모든 가이드 검사
"""
import json
import re
import sys

from . import stores

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{3,40}$")


def _path(video_id: str, store: str | None = None):
    # 유튜브 ID는 '_'로 시작할 수 있으므로 공통 파일 이름(_common)만 따로 막는다
    if not video_id or video_id == "_common" or not _ID_RE.match(video_id):
        return None
    return stores.folder(store, "guides") / f"{video_id}.json"


def exists(video_id: str, store: str | None = None) -> bool:
    p = _path(video_id, store)
    return bool(p and p.is_file())


def load(video_id: str, store: str | None = None) -> dict | None:
    p = _path(video_id, store)
    if not p or not p.is_file():
        return None
    overlay = stores.folder(store, "overlays") / p.name
    return {
        "common": json.loads((p.parent / "_common.json").read_text(encoding="utf-8")),
        "guide": json.loads(p.read_text(encoding="utf-8")),
        # 촬영 화면의 실루엣. 아직 안 만든 영상은 None
        "overlay": json.loads(overlay.read_text(encoding="utf-8")) if overlay.is_file() else None,
    }


def check(guide: dict, common: dict) -> list[str]:
    """편집이 가능한 구성인지 검사한다. 문제 목록을 돌려준다(없으면 빈 목록)."""
    errors = []
    shots = {s["id"]: s for s in guide["shots"]}
    edit = guide["edit"]
    safe = common["edit"]["safe_area_px"]
    low, high = safe["top"], common["edit"]["output"]["height"] - safe["bottom"]
    band = edit.get("top_band_px", 0)

    for s in guide["shots"]:
        t = 0
        for step in s["steps"]:
            if step["from"] != t or step["to"] <= step["from"]:
                errors.append(f"{s['id']}: 순서의 시간이 이어지지 않음 ({step['from']}~{step['to']})")
            t = step["to"]
        if t != s["length_sec"]:
            errors.append(f"{s['id']}: 순서 합계 {t}초와 촬영 길이 {s['length_sec']}초가 다름")
        for box in s["layout"]:
            if box["x"] + box["w"] > 100 or box["y"] + box["h"] > 100:
                errors.append(f"{s['id']}: 배치 상자가 화면 밖 ({box['label']})")

    t = 0.0
    used = set()
    for seg in edit["timeline"]:
        if abs(seg["start"] - t) > 1e-6:
            errors.append(f"편집 {seg['start']}초: 앞 구간과 이어지지 않음")
        t = seg["end"]
        shot = shots.get(seg["source"])
        if not shot:
            errors.append(f"편집 {seg['start']}초: 없는 원본 {seg['source']}")
            continue
        used.add(shot["id"])
        if shot["type"] == "video":
            need = seg["source_at"] + (seg["end"] - seg["start"]) * seg["speed"]
            if need > shot["length_sec"] + 1e-6:
                errors.append(f"편집 {seg['start']}초: {shot['id']} 원본이 모자람 ({need:.1f} > {shot['length_sec']})")
        for cap in seg["captions"]:
            if cap["style"] not in edit["styles"]:
                errors.append(f"편집 {seg['start']}초: 없는 자막 스타일 {cap['style']}")
    if abs(t - edit["duration_sec"]) > 1e-6:
        errors.append(f"편집 끝 {t}초와 완성 길이 {edit['duration_sec']}초가 다름")
    for sid in set(shots) - used:
        errors.append(f"{sid}: 찍었는데 편집에 쓰지 않음")
    for cap in edit.get("persistent", []):
        if cap["style"] not in edit["styles"]:
            errors.append(f"고정 자막: 없는 스타일 {cap['style']}")
    for name, st in edit["styles"].items():
        in_band = band and st["y"] < band
        if not in_band and not (low <= st["y"] <= high):
            errors.append(f"자막 스타일 {name}: y={st['y']}가 안전 영역({low}~{high}) 밖")
    return errors


def main() -> int:
    bad = total = 0
    for store in stores.all_stores():
        folder = stores.folder(store["id"], "guides")
        common = json.loads((folder / "_common.json").read_text(encoding="utf-8"))
        for p in sorted(x for x in folder.glob("*.json") if x.name != "_common.json"):
            errs = check(json.loads(p.read_text(encoding="utf-8")), common)
            total += 1
            bad += bool(errs)
            print(("OK   " if not errs else "FAIL ") + f"{store['id']}/{p.name}")
            for e in errs:
                print("     " + e)
    print(f"{total}개 중 {bad}개 문제")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

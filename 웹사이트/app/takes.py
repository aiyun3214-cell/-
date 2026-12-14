"""폰 촬영 원본 저장. data\\uploads\\<영상 ID>\\<촬영 회차>\\ 에 파일과 manifest.json을 둔다.

manifest.json은 편집 에이전트의 입력이다: 가이드의 컷 번호(C1…)마다 테이크 파일, 실제 해상도·길이,
통과 여부(passed)와 사용할 테이크(picked)를 담는다. 웹으로는 이 폴더를 제공하지 않는다.
"""
import json
import shutil
import subprocess
import threading
from datetime import datetime
from pathlib import Path

from .config import BASE_DIR

UPLOAD_DIR = BASE_DIR / "data" / "uploads"
MAX_BYTES = 2 * 1024 ** 3
_lock = threading.Lock()


def folder(video_id: str, session: str) -> Path:
    return UPLOAD_DIR / video_id / session


def read_manifest(video_id: str, session: str) -> dict | None:
    path = folder(video_id, session) / "manifest.json"
    with _lock:
        return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def sessions() -> list[tuple[str, dict]]:
    """(영상 ID, 목록 파일) 전체. 최근 것부터."""
    found = [(p.parent.parent.name, read_manifest(p.parent.parent.name, p.parent.name))
             for p in UPLOAD_DIR.glob("*/*/manifest.json")]
    return sorted(found, key=lambda x: x[1]["session"], reverse=True)


def probe(path: Path) -> dict | None:
    """ffprobe가 있으면 파일에서 실제 값을 읽는다."""
    exe = shutil.which("ffprobe")
    if not exe:
        return None
    try:
        out = subprocess.run(
            [exe, "-v", "error", "-show_entries",
             "stream=codec_type,codec_name,width,height,avg_frame_rate:stream_side_data=rotation:format=duration",
             "-of", "json", str(path)],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60, check=True).stdout
        d = json.loads(out)
    except (subprocess.SubprocessError, ValueError, OSError):
        return None
    info = {"duration": float(d["format"]["duration"]) if d.get("format", {}).get("duration") else None, "has_audio": False}
    for s in d.get("streams", []):
        if s.get("codec_type") == "audio":
            info["has_audio"] = True
        elif s.get("codec_type") == "video":
            info.update(codec=s.get("codec_name"), width=s.get("width"), height=s.get("height"),
                        avg_frame_rate=s.get("avg_frame_rate"),
                        rotation=next((x.get("rotation") for x in s.get("side_data_list", []) if "rotation" in x), 0))
    return info


def update_manifest(video_id: str, session: str, header: dict, shot: str, take: int, values: dict) -> None:
    path = folder(video_id, session) / "manifest.json"
    with _lock:
        m = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {
            "video_id": video_id, "session": session, "created_at": datetime.now().isoformat(timespec="seconds"),
            **header, "takes": []}
        row = next((t for t in m["takes"] if t["shot"] == shot and t["take"] == take), None)
        if row is None:
            row = {"shot": shot, "take": take, "passed": False, "picked": False}
            m["takes"].append(row)
        row.update(values)
        m["takes"].sort(key=lambda t: (t["shot"], t["take"]))
        path.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")

"""업로드가 끝난 촬영 회차의 자동 초안 만들기.

서버는 start()로 작업을 적어 두고 별도 프로세스(python -m app.editing.auto <영상ID> <회차>)를 띄운다.
결과는 data/edits/<영상ID>/<회차>/draft/ 에만 쓰므로, 편집 에이전트가 만든 final.mp4는 건드리지 않는다.
"""
import json
import msvcrt
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

from .. import guides, takes
from ..config import BASE_DIR
from .draft import build_edl

EDIT_DIR = BASE_DIR / "data" / "edits"
STALE_SEC = 600                     # 이만큼 소식이 없으면 중단된 작업으로 본다
BUSY = ("queued", "rendering")
_lock = threading.Lock()


def session_dir(video_id: str, session: str) -> Path:
    return EDIT_DIR / video_id / session


def _status_path(video_id: str, session: str) -> Path:
    return session_dir(video_id, session) / "draft" / "status.json"


def _read(path: Path) -> dict | None:
    for _ in range(5):
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError):       # 다른 프로세스가 바꿔 쓰는 순간
            time.sleep(0.05)
    return None


def _write(path: Path, data: dict) -> None:
    data["updated_at"] = time.time()
    temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    for _ in range(20):
        try:
            os.replace(temp, path)
            return
        except PermissionError:             # 읽는 중이면 잠깐 뒤 다시
            time.sleep(0.05)
    os.replace(temp, path)


def status(video_id: str, session: str) -> dict:
    """state: none / queued / rendering / done / failed. agent: 사람이 다듬은 편집본이 있는지."""
    data = _read(_status_path(video_id, session)) or {"state": "none"}
    if data["state"] in BUSY and time.time() - data.get("updated_at", 0) > STALE_SEC:
        data = {**data, "state": "failed", "message": "작업이 중간에 멈췄습니다. 다시 만들어 주세요."}
    data["agent"] = (session_dir(video_id, session) / "final.mp4").is_file()
    return data


def video_path(video_id: str, session: str, kind: str = "") -> Path | None:
    """kind: "agent" / "draft" / ""(다듬은 편집본이 있으면 그것, 없으면 초안)."""
    base = session_dir(video_id, session)
    agent, draft = base / "final.mp4", base / "draft" / "final.mp4"
    order = {"agent": [agent], "draft": [draft]}.get(kind, [agent, draft])
    return next((p for p in order if p.is_file()), None)


def start(video_id: str, session: str, picks: dict[str, str]) -> dict:
    """picks: {컷 번호: 원본 파일 이름}. 같은 원본으로 만드는 중이거나 만든 것이 있으면 그대로 둔다."""
    path = _status_path(video_id, session)
    with _lock:
        now = status(video_id, session)
        same = now.get("picks") == picks
        if same and (now["state"] in BUSY or (now["state"] == "done" and video_path(video_id, session, "draft"))):
            return now
        path.parent.mkdir(parents=True, exist_ok=True)
        _write(path, {"state": "queued", "picks": picks, "done": 0, "total": 0})
        with (path.parent / "render.log").open("ab") as log:
            subprocess.Popen([sys.executable, "-m", "app.editing.auto", video_id, session], cwd=BASE_DIR,
                             stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                             env={**os.environ, "PYTHONIOENCODING": "utf-8"},
                             creationflags=subprocess.CREATE_NO_WINDOW)
    return status(video_id, session)


def _wait_turn(path: Path):
    """렌더는 한 번에 하나만. 기다리는 동안에도 살아 있음을 알린다."""
    EDIT_DIR.mkdir(parents=True, exist_ok=True)
    handle = open(EDIT_DIR / ".render.lock", "a+b")
    while True:
        try:
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            return handle
        except OSError:
            data = _read(path)
            if data:
                _write(path, data)
            time.sleep(3)


def run(video_id: str, session: str) -> None:
    from . import render as renderer        # OpenCV 등은 작업 프로세스에서만 불러온다

    path = _status_path(video_id, session)
    handle = _wait_turn(path)
    try:
        job = _read(path)
        if not job or job["state"] == "done":
            return
        picks = job["picks"]
        _write(path, {**job, "state": "rendering"})
        try:
            sources = takes.folder(video_id, session)
            manifest = json.loads((sources / "manifest.json").read_text(encoding="utf-8"))
            guide = guides.load(video_id, manifest.get("store"))["guide"]
            edl = build_edl(guide, manifest, picks)
            edl_path = path.parent / "edl.json"
            edl_path.write_text(json.dumps(edl, ensure_ascii=False, indent=1), encoding="utf-8")

            def progress(done: int, total: int) -> None:
                if (_read(path) or {}).get("picks") == picks:
                    _write(path, {"state": "rendering", "picks": picks, "done": done, "total": total})

            progress(0, len(edl["segments"]))
            renderer.render(edl_path, sources, progress)
            result = {"state": "done", "picks": picks, "notes": edl["deviations"],
                      "sound": bool(edl["audio"]["lines"])}
        except Exception as e:              # 어떤 실패든 화면에 알린다
            import traceback
            traceback.print_exc()
            result = {"state": "failed", "picks": picks, "message": f"영상을 만들지 못했습니다. ({type(e).__name__})"}
        # 만드는 사이에 다시 찍어 새 작업이 들어왔으면 그 작업에 맡긴다.
        if (_read(path) or {}).get("picks") == picks:
            _write(path, result)
    finally:
        handle.close()


if __name__ == "__main__":
    run(sys.argv[1], sys.argv[2])

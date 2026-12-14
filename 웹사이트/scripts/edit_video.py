"""촬영 원본 편집 도구 (영상-편집 에이전트가 쓴다).

    python scripts/edit_video.py inspect <영상ID> <회차>     # 프레임 모음, 받아쓰기
    python scripts/edit_video.py draft   <영상ID> <회차>     # 가이드 편집 구성으로 edl.json 초안
    python scripts/edit_video.py render  <영상ID> <회차>     # data/edits/.../final.mp4 + 확인용 preview.jpg
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app.editing import inspect as look  # noqa: E402
from app.editing import render as renderer  # noqa: E402
from app.editing.draft import build_edl  # noqa: E402
from app.guides import load  # noqa: E402


def paths(video_id: str, session: str) -> tuple[Path, Path, dict]:
    sources = ROOT / "data" / "uploads" / video_id / session
    out = ROOT / "data" / "edits" / video_id / session
    manifest = json.loads((sources / "manifest.json").read_text(encoding="utf-8"))
    out.mkdir(parents=True, exist_ok=True)
    return sources, out, manifest


def cmd_inspect(video_id: str, session: str) -> None:
    sources, out, manifest = paths(video_id, session)
    files = []
    for take in manifest["takes"]:
        src = sources / take["file"]
        files.append(src)
        duration = (take.get("probe") or {}).get("duration") or take["phone"]["duration"]
        look.contact_sheet(src, out / f"{src.stem}.jpg", duration)
        probe = take.get("probe") or {}
        print(take["file"], f"{probe.get('width')}x{probe.get('height')}", f"{duration:.1f}s", "passed" if take["passed"] else "", "picked" if take["picked"] else "")
    speech = look.transcribe(files)
    (out / "transcript.json").write_text(json.dumps(speech, ensure_ascii=False, indent=1), encoding="utf-8")
    for name, segments in speech.items():
        print("==", name)
        for s in segments:
            print(f"  {s['start']:6.2f}~{s['end']:6.2f}  {s['text']}")
    print("확인할 파일:", out)


def cmd_draft(video_id: str, session: str) -> None:
    sources, out, manifest = paths(video_id, session)
    guide = load(video_id, manifest.get("store"))["guide"]
    usable = [t for t in manifest["takes"] if t["passed"]]
    picked = {t["shot"]: t["file"] for t in usable}
    picked.update({t["shot"]: t["file"] for t in usable if t["picked"]})
    missing = [s["id"] for s in guide["shots"] if s["id"] not in picked]
    if missing:
        sys.exit(f"통과한 원본이 없는 컷: {', '.join(missing)} (다른 것으로 채우지 않습니다)")
    edl = build_edl(guide, manifest, picked)
    path = out / "edl.draft.json"
    path.write_text(json.dumps(edl, ensure_ascii=False, indent=1), encoding="utf-8")
    print("초안:", path, "\n원본을 보고 고친 뒤 edl.json으로 저장하세요.")


def cmd_render(video_id: str, session: str) -> None:
    sources, out, _ = paths(video_id, session)
    final = renderer.render(out / "edl.json", sources)
    duration = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(final)],
                                    capture_output=True, text=True, check=True).stdout)
    look.contact_sheet(final, out / "preview.jpg", duration, step=0.75)
    print(f"완성: {final} ({duration:.2f}초, {final.stat().st_size / 1e6:.1f}MB)")


if __name__ == "__main__":
    commands = {"inspect": cmd_inspect, "draft": cmd_draft, "render": cmd_render}
    if len(sys.argv) != 4 or sys.argv[1] not in commands:
        sys.exit(__doc__)
    commands[sys.argv[1]](sys.argv[2], sys.argv[3])

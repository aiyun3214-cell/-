"""찍기 전에 보는 가이드 애니메이션을 컷마다 만든다. data\\previews\\<영상ID>\\<컷>.mp4

    python scripts/build_previews.py <영상ID> [컷 ...] [--store=가게]
    python scripts/build_previews.py <영상ID> --stills      # 동작별 대표 그림만(눈으로 확인용)

구성: 카메라 놓는 법 -> 시작 화면 -> 동작을 하나씩 천천히 -> 처음부터 이어서(실제 속도) -> 정리.
장면은 scripts/preview_scene.js(시간 값만으로 정해지는 SVG 애니메이션), 음성은 Windows 한국어(Heami).
장면이 없는 영상은 preview_scene.js에 장면을 먼저 만들어야 한다.
"""
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import stores  # noqa: E402

# preview_scene.js에 장면이 있는 (가게, 영상)
SCENES = {("gukbap", "Ry6ZmZmY8MY"): "gukbap", ("clothes", "_QKm4AZ4CH8"): "look"}
W, H, FPS = 540, 960, 24
# 음성이 "1번"을 "한 번"(횟수)으로 읽으므로 순서말을 쓴다
ORDINAL = ["첫 번째", "두 번째", "세 번째", "네 번째", "다섯 번째", "여섯 번째", "일곱 번째", "여덟 번째"]

PAGE = """<!doctype html><meta charset="utf-8"><style>
html,body{margin:0;width:540px;height:960px;background:#07080a;color:#fff;font-family:'Noto Sans KR','Malgun Gothic',sans-serif;word-break:keep-all;overflow:hidden}
#head{position:absolute;left:22px;right:22px;top:10px;height:176px;display:flex;flex-direction:column;justify-content:center;text-align:center}
#kicker{font-size:19px;color:#A4F4FD;font-weight:700}
#big{font-size:33px;font-weight:800;line-height:1.35;margin-top:6px}
#small{font-size:17px;color:#FFE469;line-height:1.5;margin-top:8px}
#tag{position:absolute;left:0;right:0;top:192px;text-align:center;font-size:15px;color:#9aa3b5}
#frame{position:absolute;left:61px;top:218px;width:418px;height:716px;border:2px solid rgba(255,255,255,.4);border-radius:22px;background:#000;overflow:hidden}
#frame svg{display:block;width:100%;height:100%}
#list{position:absolute;inset:0;padding:40px 28px;font-size:25px;line-height:1.55;background:#101217}
#list div{display:flex;gap:14px;margin-bottom:24px}#list b{color:#A4F4FD;flex:none}
#bar{position:absolute;left:61px;right:61px;bottom:10px;height:6px;background:rgba(255,255,255,.15);border-radius:6px}#bar i{display:block;height:100%;background:#A4F4FD;border-radius:6px}
</style>
<div id="head"><div id="kicker"></div><div id="big"></div><div id="small"></div></div><div id="tag"></div>
<div id="frame"><svg viewBox="0 0 1080 1920" preserveAspectRatio="xMidYMid slice"></svg><div id="list" hidden></div></div><div id="bar"><i></i></div>"""

DRAW = """(s) => {
  const set = (id, v) => { const e = document.getElementById(id); if (e.textContent !== (v || '')) e.textContent = v || ''; };
  set('kicker', s.kicker); set('big', s.big); set('small', s.small); set('tag', s.tag);
  document.querySelector('#bar i').style.width = (s.done * 100) + '%';
  const list = document.getElementById('list'), svg = document.querySelector('#frame svg');
  list.hidden = !s.list;
  if (s.list) {
    list.replaceChildren(...s.list.map((t, i) => { const d = document.createElement('div'), b = document.createElement('b'), x = document.createElement('span'); b.textContent = i + 1; x.textContent = t; d.append(b, x); return d; }));
  } else svg.innerHTML = window.drawScene(s.scene);
}"""


def moves_of(shot: dict) -> list[tuple[int, dict]]:
    return [(i, s) for i, s in enumerate((s for s in shot["steps"] if "기다리기" not in s["action"]), 1)]


def speak(lines: list[str], folder: Path) -> list[Path]:
    (folder / "lines.json").write_text(json.dumps(lines, ensure_ascii=False), encoding="utf-8")
    script = folder / "speak.ps1"
    script.write_text(
        "param($dir)\n"
        "Add-Type -AssemblyName System.Speech\n"
        "$lines = Get-Content -Raw -Encoding UTF8 (Join-Path $dir 'lines.json') | ConvertFrom-Json\n"
        "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer\n"
        "$s.SelectVoice('Microsoft Heami Desktop')\n"
        "$s.Rate = -1\n"
        "$i = 0\n"
        "foreach ($line in $lines) { $s.SetOutputToWaveFile((Join-Path $dir \"say$i.wav\")); $s.Speak($line); $i++ }\n"
        "$s.Dispose()\n", encoding="ascii")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(script), str(folder)], check=True)
    return [folder / f"say{i}.wav" for i in range(len(lines))]


def wav_seconds(path: Path) -> float:
    with wave.open(str(path)) as f:
        return f.getnframes() / f.getframerate()


def cards(shot: dict, setup: str, number: int, total: int) -> list[dict]:
    moves = moves_of(shot)
    kicker = f"촬영 {number}/{total} · {shot['title']}"
    camera = "카메라 화면에 보이는 모습"
    out = [{"kind": "setup", "kicker": kicker, "big": "휴대폰을 이렇게 놓으세요", "small": setup, "tag": "옆에서 본 그림",
            "say": f"{ORDINAL[number - 1]} 촬영. {shot['title']}. {setup}", "min": 6.0},
           {"kind": "start", "kicker": kicker, "big": "화면에 이렇게 보이면 됩니다", "small": "선에 맞춰 자리를 잡으세요", "tag": camera,
            "say": "화면에 이렇게 보이도록 자리를 잡으세요.", "min": 4.0}]
    for i, step in moves:
        out.append({"kind": "move", "step": i, "kicker": f"동작 {i} / {len(moves)}", "big": step["action"], "small": step["screen"],
                    "tag": camera + " (천천히)", "say": f"{ORDINAL[i - 1]} 동작. {step['action']}.", "min": 5.5})
    real = [max(3.0, step["to"] - step["from"]) for _, step in moves]
    out.append({"kind": "run", "moves": moves, "real": real, "kicker": "처음부터 이어서", "tag": camera + " (실제 속도)",
                "say": "이제 처음부터 이어서 보세요.", "min": sum(real) + 1.0})
    out.append({"kind": "end", "kicker": "정리", "big": "이 순서대로 천천히", "small": "녹화를 누르고 3초 뒤 시작, 끝나면 3초 뒤 멈춤",
                "tag": "", "list": [s["action"] for _, s in moves],
                "say": "녹화 버튼을 누르고 삼 초 기다렸다가 시작하세요. 서두르지 않아도 됩니다. 다 끝나면 삼 초 기다렸다가 멈춤 버튼을 누르세요. "
                       + f"소리는 {shot['sound']}.", "min": 8.0})
    return out


def state(card: dict, shot_id: str, scene_set: str, t: float, seconds: float, clock: float) -> dict:
    """카드 안의 t초 시점에 화면에 보일 것."""
    s = {key: card.get(key) for key in ("kicker", "big", "small", "tag", "list")}
    scene = {"set": scene_set, "shot": shot_id, "step": 0, "p": 0.0, "t": round(clock, 3)}
    if card["kind"] == "setup":
        scene["setup"] = True
    elif card["kind"] == "move":
        scene.update(step=card["step"], p=min(1.0, max(0.0, (t - 0.8) / max(1.0, seconds - 2.2))))
    elif card["kind"] == "run":
        at = max(0.0, t - 0.5)
        for (i, step), length in zip(card["moves"], card["real"]):
            if at <= length or i == len(card["moves"]):
                scene.update(step=i, p=min(1.0, at / (length * 0.85)))
                s.update(big=step["action"], small=f"{i} / {len(card['moves'])}")
                break
            at -= length
    s["scene"] = scene
    return s


def new_page(browser):
    page = browser.new_page(viewport={"width": W, "height": H})
    page.set_content(PAGE)
    page.add_script_tag(content=(ROOT / "scripts" / "preview_scene.js").read_text(encoding="utf-8"))
    return page


def build(video_id: str, only: list[str], stills: bool, store: str) -> None:
    scene_set = SCENES.get((store, video_id))
    if not scene_set:
        sys.exit(f"{video_id}의 애니메이션 장면이 아직 없습니다. scripts/preview_scene.js에 먼저 만들어 주세요.")
    guide = json.loads((stores.folder(store, "guides") / f"{video_id}.json").read_text(encoding="utf-8"))
    overlay = json.loads((stores.folder(store, "overlays") / f"{video_id}.json").read_text(encoding="utf-8"))
    out_dir = stores.folder(store, "previews") / video_id
    out_dir.mkdir(parents=True, exist_ok=True)
    shots = [(n, s) for n, s in enumerate(guide["shots"], 1) if not only or s["id"] in only]

    with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
        browser = p.chromium.launch(channel="chrome", headless=True)
        page = new_page(browser)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        for number, shot in shots:
            deck = cards(shot, overlay["shots"][shot["id"]]["setup"], number, len(guide["shots"]))
            if stills:
                for i, card in enumerate(deck):
                    for k, part in enumerate([0.45, 0.9] if card["kind"] == "move" else [0.5]):
                        page.evaluate(DRAW, {**state(card, shot["id"], scene_set, part * 6.0, 6.0, part * 6.0), "done": 0})
                        page.screenshot(path=str(out_dir / f"still_{shot['id']}_{i}{'ab'[k]}.png"))
                continue
            folder = Path(tmp) / shot["id"]
            folder.mkdir()
            voices = speak([c["say"] for c in deck], folder)
            lengths = [max(c["min"], wav_seconds(v) + 1.0) for c, v in zip(deck, voices)]
            audios = []
            for i, (voice, seconds) in enumerate(zip(voices, lengths)):
                padded = folder / f"a{i}.wav"
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(voice), "-af", f"apad,atrim=0:{seconds}",
                                "-ar", "44100", "-ac", "1", str(padded)], check=True)
                audios.append(padded)
            (folder / "a.txt").write_text("".join(f"file '{a.name}'\n" for a in audios), encoding="utf-8")
            target = out_dir / f"{shot['id']}.mp4"
            total = sum(lengths)
            encoder = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "image2pipe", "-framerate", str(FPS), "-i", "-",
                                        "-f", "concat", "-safe", "0", "-i", str(folder / "a.txt"), "-vf", "format=yuv420p",
                                        "-c:v", "libx264", "-crf", "23", "-c:a", "aac", "-b:a", "128k", "-shortest",
                                        "-movflags", "+faststart", str(target)], stdin=subprocess.PIPE)
            clock = 0.0
            for card, seconds in zip(deck, lengths):
                for f in range(round(seconds * FPS)):
                    page.evaluate(DRAW, {**state(card, shot["id"], scene_set, f / FPS, seconds, clock), "done": min(1.0, clock / total)})
                    encoder.stdin.write(page.screenshot(type="jpeg", quality=88))
                    clock += 1 / FPS
            encoder.stdin.close()
            if encoder.wait() != 0:
                raise RuntimeError(f"{shot['id']} 인코딩 실패")
            print(f"{shot['id']}: {target.name} {total:.0f}초 {target.stat().st_size / 1e6:.1f}MB", flush=True)
        browser.close()
    if errors:
        sys.exit("장면 오류: " + errors[0])


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        sys.exit(__doc__)
    chosen = next((a.split("=", 1)[1] for a in args if a.startswith("--store=")), stores.DEFAULT)
    build(args[0], [a for a in args[1:] if not a.startswith("--")], "--stills" in args, stores.normalize(chosen))

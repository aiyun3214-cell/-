"""시안 E(궁전제과) 카드뉴스 7장(1080x1350)을 HTML로 만들어 PNG로 저장한다.
이 파일은 손으로 짠 시안 E를 다시 그리는 용도다. 가게별 자동 제작은 웹사이트/app/cardnews(python -m app.cardnews)를 쓴다.
글자는 코드로 넣어 틀리지 않게 한다. 실행: python build.py  (Edge가 있어야 함)
스타일은 style_e_v3.py, 사진은 photos/ 에 있다(사진은 저장소에 올리지 않는다)."""
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from PIL import Image

HERE = Path(__file__).resolve().parent
OUT = HERE.parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
TMP = Path(tempfile.gettempdir())            # 영문 경로: 한글 경로에는 Edge가 캡처를 못 저장하는 경우가 있다
W, H = 1080, 1350


def render(name: str, css: str, pages: list) -> None:
    html = f"<!doctype html><html lang='ko'><head><meta charset='utf-8'><style>{css}</style></head><body>{''.join(pages)}</body></html>"
    src = HERE / f"{name}.html"
    src.write_text(html, encoding="utf-8")
    shot = TMP / f"ssg_card_{abs(hash(name))}.png"
    shot.unlink(missing_ok=True)
    # Edge 실행 명령은 바로 끝나고 캡처 파일은 몇 초 뒤에 만들어지므로, 파일이 생길 때까지 기다린다
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={TMP / 'ssg_edge_profile'}",
                    f"--window-size={W},{H * len(pages)}", "--virtual-time-budget=9000", f"--screenshot={shot}", src.as_uri()],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120)
    for _ in range(60):
        if shot.exists():
            time.sleep(1)
            break
        time.sleep(1)
    if not shot.exists():
        sys.exit(f"[실패] {name} 화면을 저장하지 못했습니다.")
    img = Image.open(shot).convert("RGB")
    out = OUT / name
    out.mkdir(exist_ok=True)
    for i in range(len(pages)):
        img.crop((0, i * H, W, (i + 1) * H)).save(out / f"{i + 1:02d}.png")
    shot.unlink()
    print(name, img.size, "->", out)


if __name__ == "__main__":
    import style_e_v3
    css, pages = style_e_v3.build()
    render("시안E_궁전제과", css, pages)

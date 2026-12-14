"""레퍼런스 분석 도구의 공통 부분.

- 모든 도구는 레퍼런스 이미지를 '카드 좌표(1080x1350 기준)'로 읽는다. 캡처한 이미지에 여백이 있어도 이미지 영역을 자동으로 찾아 맞춘다.
- 헤드리스 Edge로 화면을 저장한다(명령은 바로 끝나고 파일은 몇 초 뒤에 생기므로 생길 때까지 기다린다).
"""
import os
import subprocess
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

CARD_W, CARD_H = 1080, 1350
EDGE = os.environ.get("EDGE_PATH", r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe")
TMP = Path(tempfile.gettempdir())
GOOGLE_FONTS = ("https://fonts.googleapis.com/css2?family=Noto+Sans+KR:wght@100;300;400;500;700;900&family=Gothic+A1:wght@300;400;700;900"
                "&family=IBM+Plex+Sans+KR:wght@300;400;700&family=Nanum+Gothic:wght@400;700;800&family=Black+Han+Sans&family=Do+Hyeon&family=Jua"
                "&family=Gaegu:wght@400;700&family=Gamja+Flower&family=Hi+Melody&family=Single+Day&family=Poor+Story&family=Nanum+Pen+Script"
                "&family=Yeon+Sung&family=Cute+Font&family=Dongle:wght@400;700&family=Stylish&display=swap")
PRETENDARD = "https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.css"


def content_bounds(im: Image.Image) -> tuple:
    """캡처 이미지에서 실제 게시물 이미지 영역(x0, y0, x1, y1)을 찾는다. 흰 여백·검은 여백을 걷어 낸다."""
    a = np.asarray(im.convert("RGB")).astype(int)
    mn, mx = a.min(axis=2), a.max(axis=2)
    ok = (mn < 235) & (mx > 12)                         # 흰색도 검은색도 아닌 픽셀
    cols = np.where(ok.mean(axis=0) > 0.5)[0]
    rows = np.where(ok.mean(axis=1) > 0.5)[0]
    if len(cols) < 50 or len(rows) < 50:
        return 0, 0, im.width, im.height
    return int(cols.min()), int(rows.min()), int(cols.max()) + 1, int(rows.max()) + 1


class Card:
    """레퍼런스 한 장. x, y는 1080x1350 카드 좌표로 말한다. 원본 해상도를 그대로 써서 자른다."""

    def __init__(self, path):
        self.path = Path(path)
        self.im = Image.open(path).convert("RGB")
        self.b = content_bounds(self.im)
        self.kx = (self.b[2] - self.b[0]) / CARD_W
        self.ky = (self.b[3] - self.b[1]) / CARD_H

    def crop(self, x0, y0, x1, y1) -> Image.Image:
        return self.im.crop((int(self.b[0] + x0 * self.kx), int(self.b[1] + y0 * self.ky),
                             int(self.b[0] + x1 * self.kx), int(self.b[1] + y1 * self.ky)))

    def array(self, box=(0, 0, CARD_W, CARD_H)) -> np.ndarray:
        return np.asarray(self.crop(*box)).astype(float)

    def card(self) -> Image.Image:
        """1080x1350으로 맞춘 전체 이미지."""
        return self.crop(0, 0, CARD_W, CARD_H).resize((CARD_W, CARD_H), Image.LANCZOS)


def hexs(c) -> str:
    return "#%02X%02X%02X" % tuple(int(round(v)) for v in c)


def luminance(a: np.ndarray) -> np.ndarray:
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def edge_screenshot(html: Path, width: int, height: int, out: Path, budget: int = 9000, wait_s: int = 90) -> Path:
    """HTML 파일을 헤드리스 Edge로 캡처한다. 한글 경로에서는 저장이 안 되는 경우가 있어 영문 임시 경로에 먼저 저장한다."""
    if not Path(EDGE).exists():
        raise SystemExit(f"[중단] Edge를 찾지 못했습니다: {EDGE} (환경변수 EDGE_PATH로 지정)")
    shot = TMP / f"refanalysis_{abs(hash(str(out)))}.png"
    shot.unlink(missing_ok=True)
    subprocess.run([EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={TMP / 'refanalysis_edge_profile'}",
                    f"--window-size={width},{height}", f"--virtual-time-budget={budget}", f"--screenshot={shot}", Path(html).resolve().as_uri()],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    for _ in range(wait_s):
        if shot.exists():
            time.sleep(1.5)
            break
        time.sleep(1)
    if not shot.exists():
        raise SystemExit("[실패] 화면을 저장하지 못했습니다(Edge 실행 확인).")
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    Image.open(shot).convert("RGB").save(out)
    shot.unlink()
    return out

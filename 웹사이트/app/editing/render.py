"""edl.json대로 1080x1920 영상을 만든다.

영상: ffmpeg로 4K 프레임을 풀어 (안내판 가림 -> 확대·따라가기 -> 색 -> 자막) 처리한 뒤 H.264로 묶는다.
소리: 원본 소리는 edl이 지정한 구간만 쓰고, 나머지는 조용한 구간(room_tone)을 낮게 깐다.
"""
import json
import subprocess
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS = 1080, 1920, 30
# OpenCV 공식 모델 저장소(opencv_zoo)의 YuNet 얼굴 검출 모델
FACE_MODEL = Path(__file__).resolve().parents[2] / "data" / "models" / "face_detection_yunet_2023mar.onnx"
FONTS = {"sans": r"C:\Windows\Fonts\NotoSansKR-VF.ttf", "serif": r"C:\Windows\Fonts\NotoSerifKR-VF.ttf"}


# ---------------- 자막 ----------------
def _font(style: dict):
    family = "serif" if "Serif" in style.get("font", "") else "sans"
    font = ImageFont.truetype(FONTS[family], style["size"])
    # 가변 글꼴의 굵기 축을 직접 지정한다(이름 지정은 적용되지 않는 경우가 있다)
    name = style.get("font", "")
    font.set_variation_by_axes([800 if "ExtraBold" in name else 700 if "Bold" in name else 500])
    return font


def caption_layer(captions: list[dict], styles: dict) -> np.ndarray:
    """RGBA 한 장. 글이 화면 폭(오른쪽 안전 영역 고려)을 넘으면 글씨를 줄인다."""
    image = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for cap in captions:
        style = dict(styles[cap["style"]])
        y = cap.get("y", style["y"])
        stroke = style.get("outline_px", 0)
        while True:
            font = _font(style)
            box = draw.textbbox((W / 2, y), cap["text"], font=font, anchor="mm", stroke_width=stroke, align="center")
            if box[2] - box[0] <= W - 100 or style["size"] <= 30:
                break
            style["size"] -= 4
        if style.get("box"):
            draw.rounded_rectangle((box[0] - 22, box[1] - 12, box[2] + 22, box[3] + 12), radius=14, fill=style["box"])
        draw.text((W / 2, y), cap["text"], font=font, anchor="mm", align="center", fill=style["color"],
                  stroke_width=stroke, stroke_fill=style.get("outline", "#000000"))
    return np.array(image)


def _composite(frame: np.ndarray, layer: np.ndarray) -> np.ndarray:
    ys, xs = np.nonzero(layer[..., 3])
    if not len(ys):
        return frame
    y0, y1, x0, x1 = ys.min(), ys.max() + 1, xs.min(), xs.max() + 1
    alpha = layer[y0:y1, x0:x1, 3:4].astype(np.float32) / 255
    region = frame[y0:y1, x0:x1].astype(np.float32)
    frame[y0:y1, x0:x1] = (region * (1 - alpha) + layer[y0:y1, x0:x1, :3] * alpha).astype(np.uint8)
    return frame


# ---------------- 가림·따라가기 ----------------
class BoardBlur:
    """파란 안내판을 색으로 찾아, 안내판 폭을 기준으로 한 칸(표, QR)을 흐리게 한다. 얼굴은 남긴다."""

    def __init__(self, spec: dict):
        self.rects = spec["rects"]            # [x0, x1, y0, y1] : 안내판 폭에 대한 비율 (y는 위 가장자리부터)
        self.box = None
        self.face = None
        if not FACE_MODEL.exists():
            raise RuntimeError(f"얼굴 검출 모델이 없습니다: {FACE_MODEL}")
        # 모델 경로에 한글이 있으면 OpenCV가 못 열어서 바이트로 넘긴다.
        self.detector = cv2.FaceDetectorYN.create("onnx", np.frombuffer(FACE_MODEL.read_bytes(), np.uint8), np.empty(0, np.uint8), (320, 320), 0.6)
        self.misses = 0

    def __call__(self, frame: np.ndarray) -> np.ndarray:
        scale = 540 / frame.shape[1]
        small = cv2.resize(frame, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
        hsv = cv2.cvtColor(small, cv2.COLOR_RGB2HSV)
        mask = cv2.inRange(hsv, (98, 140, 80), (118, 255, 255))
        mask[int(mask.shape[0] * 0.6):] = 0                      # 아래쪽의 파란 물건(생수통)은 뺀다
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8))
        contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        # 사람이 앞에 서면 판이 좌우로 갈라지므로 큰 조각들을 합친 범위를 쓴다
        pieces = [c for c in contours if cv2.contourArea(c) > small.shape[0] * small.shape[1] * 0.004]
        found = None
        if pieces:
            x, y, w, _ = cv2.boundingRect(np.vstack(pieces))
            if w > small.shape[1] * 0.45:
                found = np.array([x, y, w], dtype=np.float32) / scale
        if found is not None:
            self.box = found if self.box is None else 0.4 * self.box + 0.6 * found
        else:
            self.misses += 1
        if self.box is None:
            return frame
        self.detector.setInputSize((small.shape[1], small.shape[0]))
        _, faces = self.detector.detect(cv2.cvtColor(small, cv2.COLOR_RGB2BGR))
        if faces is not None and len(faces):
            self.face = max(faces, key=lambda f: f[2] * f[3])[:4].astype(np.float32) / scale
        x, y, w = self.box
        keep = self._head_mask(frame)
        for rx0, rx1, ry0, ry1 in self.rects:
            x0, x1 = max(0, int(x + rx0 * w)), min(frame.shape[1], int(x + rx1 * w))
            y0, y1 = max(0, int(y + ry0 * w)), min(frame.shape[0], int(y + ry1 * w))
            if x1 - x0 < 8 or y1 - y0 < 8:
                continue
            region = frame[y0:y1, x0:x1]
            tiny = cv2.resize(region, (max(1, (x1 - x0) // 60), max(1, (y1 - y0) // 60)), interpolation=cv2.INTER_AREA)
            blurred = cv2.GaussianBlur(cv2.resize(tiny, (x1 - x0, y1 - y0), interpolation=cv2.INTER_LINEAR), (0, 0), 12)
            if keep is not None:
                alpha = keep[y0:y1, x0:x1, None].astype(np.float32) / 255
                blurred = (region * alpha + blurred * (1 - alpha)).astype(np.uint8)
            frame[y0:y1, x0:x1] = blurred
        return frame

    def _head_mask(self, frame: np.ndarray):
        """얼굴 타원 + 머리카락(얼굴 둘레의 어두운 덩어리)을 남길 영역으로 만든다."""
        if self.face is None:
            return None
        fx, fy, fw, fh = self.face
        keep = np.zeros(frame.shape[:2], np.uint8)
        cx = int(fx + fw / 2)
        cv2.ellipse(keep, (cx, int(fy + fh * 0.48)), (int(fw * 0.54), int(fh * 0.62)), 0, 0, 360, 255, -1)
        x0, x1 = max(0, int(cx - fw * 0.95)), min(frame.shape[1], int(cx + fw * 0.95))
        y0, y1 = max(0, int(fy - fh * 0.55)), min(frame.shape[0], int(fy + fh * 1.15))
        if x1 > x0 and y1 > y0:
            dark = (cv2.cvtColor(frame[y0:y1, x0:x1], cv2.COLOR_RGB2HSV)[..., 2] < 105).astype(np.uint8) * 255
            k = max(3, int(fw * 0.025)) | 1
            dark = cv2.morphologyEx(dark, cv2.MORPH_OPEN, np.ones((k, k), np.uint8))   # 표의 가는 글자·선은 뺀다
            count, labels = cv2.connectedComponents(dark)
            head = labels[keep[y0:y1, x0:x1] > 0]
            hair = np.isin(labels, np.unique(head[head > 0])).astype(np.uint8) * 255
            hair = cv2.dilate(hair, np.ones((k, k), np.uint8))
            keep[y0:y1, x0:x1] = np.maximum(keep[y0:y1, x0:x1], hair)
        cv2.rectangle(keep, (int(fx + fw * 0.15), int(fy + fh * 0.9)), (int(fx + fw * 0.85), int(fy + fh * 1.5)), 255, -1)  # 목
        return cv2.GaussianBlur(keep, (0, 0), 3)


def yellow_center(frame: np.ndarray):
    """노란 그릇의 중심(비율). 못 찾으면 None."""
    small = cv2.resize(frame, (270, 480), interpolation=cv2.INTER_AREA)
    mask = cv2.inRange(cv2.cvtColor(small, cv2.COLOR_RGB2HSV), (18, 140, 120), (36, 255, 255))
    contours, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    c = max(contours, key=cv2.contourArea)
    if cv2.contourArea(c) < 400:
        return None
    (cx, cy), _radius = cv2.minEnclosingCircle(c)
    return np.array([cx / 270, cy / 480])


def crop(frame: np.ndarray, zoom: float, center) -> np.ndarray:
    fh, fw = frame.shape[:2]
    base = min(fw, fh * W / H)                 # 원본이 9:16이 아니어도 찌그러지지 않게 9:16으로 잘라낸다
    cw, ch = int(base / zoom), int(base * H / W / zoom)
    x = int(np.clip(center[0] * fw - cw / 2, 0, fw - cw))
    y = int(np.clip(center[1] * fh - ch / 2, 0, fh - ch))
    return cv2.resize(frame[y:y + ch, x:x + cw], (W, H), interpolation=cv2.INTER_AREA if cw >= W else cv2.INTER_CUBIC)


# ---------------- 렌더 ----------------
def _frames(src: Path, start: float, duration: float, speed: float, size: tuple[int, int]):
    sw, sh = size
    vf = f"setpts=(PTS-STARTPTS)/{speed},fps={FPS},scale=in_color_matrix=bt601:in_range=full"
    process = subprocess.Popen(["ffmpeg", "-v", "error", "-ss", str(start), "-t", str(duration * speed + 0.3), "-i", str(src),
                                "-an", "-vf", vf, "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    bytes_per = sw * sh * 3
    last = None
    for _ in range(round(duration * FPS)):
        raw = process.stdout.read(bytes_per)
        if len(raw) == bytes_per:
            last = np.frombuffer(raw, np.uint8).reshape(sh, sw, 3).copy()
        if last is None:
            raise RuntimeError(f"{src.name} {start}초에서 프레임을 읽지 못했습니다.")
        yield last.copy()
    process.stdout.close()
    process.terminate()


def _size(src: Path) -> tuple[int, int]:
    """ffmpeg가 풀어 주는 프레임 크기. 회전 정보가 있으면 가로세로가 바뀐다."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                          "stream=width,height:stream_side_data=rotation", "-of", "json", str(src)],
                         capture_output=True, text=True, encoding="utf-8", errors="replace", check=True).stdout
    stream = json.loads(out)["streams"][0]
    rotation = next((x["rotation"] for x in stream.get("side_data_list", []) if "rotation" in x), 0)
    size = int(stream["width"]), int(stream["height"])
    return size[::-1] if abs(int(rotation)) % 180 == 90 else size


def _audio(edl: dict, sources: Path, total: float, out: Path) -> None:
    inputs, parts, labels = [], [], []
    tone = edl["audio"].get("room_tone")
    index = 0
    if tone:
        inputs += ["-i", str(sources / tone["file"])]
        parts.append(f"[{index}:a]atrim={tone['from']}:{tone['to']},asetpts=PTS-STARTPTS,aloop=loop=-1:size=2e9,"
                     f"atrim=0:{total},volume={tone.get('gain_db', 0)}dB,afade=t=in:d=0.3,afade=t=out:st={total - 0.5}:d=0.5[tone]")
        labels.append("[tone]")
        index += 1
    for n, line in enumerate(edl["audio"].get("lines", [])):
        inputs += ["-i", str(sources / line["file"])]
        length = line["to"] - line["from"]
        delay = int(line["at"] * 1000)
        parts.append(f"[{index}:a]atrim={line['from']}:{line['to']},asetpts=PTS-STARTPTS,highpass=f=90,"
                     f"volume={line.get('gain_db', 0)}dB,afade=t=in:d=0.05,afade=t=out:st={length - 0.12}:d=0.12,"
                     f"adelay={delay}|{delay}[line{n}]")
        labels.append(f"[line{n}]")
        index += 1
    if not labels:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", str(total),
                        "-c:a", "aac", str(out)], check=True)
        return
    graph = ";".join(parts) + ";" + "".join(labels) + (
        f"amix=inputs={len(labels)}:duration=longest:normalize=0,alimiter=limit=0.89,aresample=48000,"
        f"apad,atrim=0:{total}[a]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inputs, "-filter_complex", graph, "-map", "[a]", "-ac", "2",
                    "-c:a", "aac", "-b:a", "192k", str(out)], check=True)


def render(edl_path: Path, sources: Path, progress=None) -> Path:
    """progress(끝난 구간 수, 전체 구간 수): 구간 하나를 마칠 때마다 부른다."""
    edl = json.loads(edl_path.read_text(encoding="utf-8"))
    out_dir = edl_path.parent
    video, audio, final = out_dir / "video_only.mp4", out_dir / "audio.m4a", out_dir / "final.mp4"
    total = sum(s["duration"] for s in edl["segments"])
    gain = np.array(edl.get("color", {}).get("gain", [1, 1, 1]), dtype=np.float32)
    lut = np.clip(np.arange(256, dtype=np.float32)[:, None] * gain, 0, 255).astype(np.uint8)

    encoder = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                                "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p",
                                "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-color_primaries", "bt709",
                                "-color_trc", "bt709", "-colorspace", "bt709", str(video)], stdin=subprocess.PIPE)
    for number, seg in enumerate(edl["segments"], 1):
        src = sources / seg["file"]
        layer = caption_layer(seg.get("captions", []) + edl.get("persistent", []), edl["styles"])
        blur = BoardBlur(edl["board_blur"]) if seg.get("blur_board") else None
        center = np.array(seg.get("center", [0.5, 0.5]), dtype=np.float64)
        followed = None
        count = round(seg["duration"] * FPS)
        for i, frame in enumerate(_frames(src, seg["in"], seg["duration"], seg.get("speed", 1.0), _size(src))):
            if blur:
                frame = blur(frame)
            if seg.get("follow") == "yellow":
                found = yellow_center(frame)
                if found is not None:
                    target = found + np.array(seg.get("offset", [0, 0]))
                    followed = target if followed is None else 0.85 * followed + 0.15 * target
                if followed is not None:
                    center = followed
            zoom = seg.get("zoom", 1.0) + (seg.get("zoom_to", seg.get("zoom", 1.0)) - seg.get("zoom", 1.0)) * i / max(1, count - 1)
            picture = cv2.LUT(crop(frame, zoom, center), lut.reshape(256, 1, 3))
            encoder.stdin.write(_composite(picture, layer).tobytes())
        extra = f" (안내판을 못 찾은 프레임 {blur.misses})" if blur and blur.misses else ""
        print(f"구간 {number}/{len(edl['segments'])} {seg['file']} {seg['in']}초부터 {seg['duration']}초{extra}", flush=True)
        if progress:
            progress(number, len(edl["segments"]))
    encoder.stdin.close()
    if encoder.wait() != 0:
        raise RuntimeError("영상 인코딩에 실패했습니다.")
    _audio(edl, sources, total, audio)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-i", str(audio), "-c", "copy", "-shortest",
                    "-movflags", "+faststart", str(final)], check=True)
    video.unlink()
    audio.unlink()
    return final

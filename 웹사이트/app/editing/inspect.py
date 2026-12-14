"""편집 전에 원본을 파악한다: 테이크별 프레임 모음(시각 표시), 음성 받아쓰기(이 PC에서)."""
import subprocess
from pathlib import Path

import numpy as np

FONT = r"C\:/Windows/Fonts/malgunbd.ttf"


def contact_sheet(src: Path, out: Path, duration: float, step: float = 0.5) -> None:
    count = max(1, int(duration / step))
    cols = 10
    rows = (count + cols - 1) // cols
    vf = (f"fps={1 / step},scale=216:384,drawtext=fontfile='{FONT}':text='%{{pts\\:hms}}':fontcolor=yellow:"
          f"fontsize=22:x=4:y=4:box=1:boxcolor=black,tile={cols}x{rows}:padding=4:color=magenta")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vf", vf, "-frames:v", "1", str(out)], check=True)


def pcm(src: Path, rate: int = 16000) -> np.ndarray:
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(src), "-vn", "-ac", "1", "-ar", str(rate), "-f", "f32le", "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32).copy()


def transcribe(files: list[Path]) -> dict[str, list[dict]]:
    """faster-whisper가 있으면 단어 시각까지 받아쓴다. 없으면 빈 결과."""
    try:
        from faster_whisper import WhisperModel
    except ImportError:
        return {}
    model = WhisperModel("small", device="cpu", compute_type="int8")
    result = {}
    for f in files:
        segments, _ = model.transcribe(pcm(f), language="ko", word_timestamps=True, condition_on_previous_text=False,
                                       vad_filter=True)
        result[f.name] = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip(),
                           "words": [{"start": round(w.start, 2), "end": round(w.end, 2), "word": w.word.strip()} for w in s.words]}
                          for s in segments]
    return result

"""재고 사진 읽기 명령. 웹사이트 폴더에서 실행한다.

  python -m app.stock plan 사진1.jpg [사진2.jpg]    # AI를 부르지 않고 예상 비용만
  python -m app.stock read 사진1.jpg [사진2.jpg]    # GPT로 읽기(비용이 든다). 결과는 화면에만 보여 주고 저장하지 않는다
"""
import argparse
import json
import sys
from pathlib import Path

from . import reader


def main(argv=None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(prog="python -m app.stock")
    ap.add_argument("cmd", choices=["plan", "read"])
    ap.add_argument("photos", nargs="+")
    a = ap.parse_args(argv)
    try:
        blobs = [Path(p).read_bytes() for p in a.photos]
        if a.cmd == "plan":
            est = reader.estimate([reader.prepare_image(b)[1:] for b in blobs])
            print(json.dumps(est, ensure_ascii=False, indent=1))
            print("키:", "설정됨" if reader.enabled() else "없음(OPENAI_API_KEY)")
            return 0
        result, usage = reader.read_photos(blobs)
        print(json.dumps({"result": result, "usage": usage}, ensure_ascii=False, indent=1))
        return 0
    except (reader.StockError, OSError) as e:
        print(f"[중단] {e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())

"""YouTube Data API 시험 호출.

- 키는 데이터\\.env 의 YOUTUBE_API_KEY 에서만 읽고, 어디에도 출력하지 않는다.
- 키는 URL이 아니라 x-goog-api-key 헤더로 보내서 오류 메시지에 키가 섞이지 않게 한다.
"""
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent.parent / "데이터" / ".env"
BASE = "https://www.googleapis.com/youtube/v3/"


def load_key() -> str:
    # YOUTUBE_API_KEY 한 줄만 읽는다 (다른 변수는 읽지도, 출력하지도 않는다)
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*YOUTUBE_API_KEY\s*=\s*(.*)$", line)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    return ""


def call(key: str, endpoint: str, **params):
    url = BASE + endpoint + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, json.load(r)
    except urllib.error.HTTPError as e:
        try:
            body = json.load(e)
        except Exception:
            body = {}
        err = body.get("error", {})
        return e.code, {"error": {"code": err.get("code"), "status": err.get("status"),
                                  "reason": [x.get("reason") for x in err.get("errors", [])],
                                  "message": err.get("message")}}


def iso_to_sec(d: str) -> int:
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return -1
    h, mi, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # 윈도우 콘솔(cp949) 깨짐/이모지 오류 방지
    key = load_key()
    print("키 읽기:", "성공 (길이 %d)" % len(key) if key else "실패 - 비어 있음")
    if not key:
        sys.exit(1)

    print("\n[1] videos.list chart=mostPopular regionCode=KR")
    st, data = call(key, "videos", part="snippet,statistics,contentDetails",
                    chart="mostPopular", regionCode="KR", maxResults=50)
    print("HTTP", st)
    if "error" in data:
        print(json.dumps(data["error"], ensure_ascii=False))
    else:
        items = data.get("items", [])
        print("건수:", len(items), "| 다음 페이지 토큰:", bool(data.get("nextPageToken")))
        short = [i for i in items if 0 < iso_to_sec(i["contentDetails"]["duration"]) <= 180]
        print("180초 이하:", len(short))
        for i in items[:8]:
            sn, stt = i["snippet"], i["statistics"]
            print(" -", iso_to_sec(i["contentDetails"]["duration"]), "초 |", stt.get("viewCount"), "회 |",
                  sn["channelTitle"], "|", sn["title"][:40])

    print("\n[2] search.list (키워드 q 없음) regionCode=KR order=viewCount videoDuration=short")
    st, data = call(key, "search", part="snippet", type="video", regionCode="KR",
                    order="viewCount", videoDuration="short", maxResults=10,
                    publishedAfter="2026-11-18T00:00:00Z")
    print("HTTP", st)
    if "error" in data:
        print(json.dumps(data["error"], ensure_ascii=False))
    else:
        items = data.get("items", [])
        print("건수:", len(items))
        for i in items[:5]:
            print(" -", i["snippet"]["channelTitle"], "|", i["snippet"]["title"][:40])


if __name__ == "__main__":
    main()

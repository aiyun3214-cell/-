"""보정안 시험.

1) 한국어 검색(relevanceLanguage=ko) + 최근 7일 + 조회수순 (키워드 q 없음)
2) 한글 포함 여부 / 광고·Topic 채널 제외 / 180초 이하 선별
3) youtube.com/shorts/ID 주소로 쇼츠 판별 (리다이렉트 없이 상태코드만 확인)
4) 채널 1곳으로 '같은 채널 대조' 가능한지 시험 (구독자 수 + 최근 업로드 조회수 중앙값)

키는 데이터\\.env 에서 YOUTUBE_API_KEY 한 줄만 읽고, x-goog-api-key 헤더로만 보낸다. 출력하지 않는다.
"""
import json
import re
import statistics
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ENV_PATH = Path(__file__).resolve().parent.parent / "데이터" / ".env"
BASE = "https://www.googleapis.com/youtube/v3/"
HANGUL = re.compile(r"[가-힣]")
EXCLUDE_CHANNEL = ("YouTube Presents", "- Topic")


def load_key() -> str:
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*YOUTUBE_API_KEY\s*=\s*(.*)$", line)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    return ""


def call(key, endpoint, **params):
    url = BASE + endpoint + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            err = json.load(e).get("error", {})
        except Exception:
            err = {}
        print("  API 오류:", e.code, err.get("status"), [x.get("reason") for x in err.get("errors", [])])
        return {}


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def is_short(video_id: str):
    """/shorts/ID 가 200이면 쇼츠, 3xx 리다이렉트면 일반 영상. 판별 불가면 None."""
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(f"https://www.youtube.com/shorts/{video_id}",
                                 headers={"User-Agent": "Mozilla/5.0"}, method="HEAD")
    try:
        with opener.open(req, timeout=15) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        if 300 <= e.code < 400:
            return False
        return None
    except Exception:
        return None


def iso_to_sec(d):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return -1
    h, mi, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    key = load_key()
    if not key:
        print("키가 비어 있습니다.")
        sys.exit(1)

    after = (datetime.now(timezone.utc) - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")

    print("[1] search.list: ko, KR, 최근7일, 조회수순, 최대 3페이지")
    ids, token = [], None
    for page in range(3):
        params = dict(part="id", type="video", regionCode="KR", relevanceLanguage="ko", order="viewCount",
                      videoDuration="short", maxResults=50, publishedAfter=after)
        if token:
            params["pageToken"] = token
        d = call(key, "search", **params)
        ids += [i["id"]["videoId"] for i in d.get("items", []) if i.get("id", {}).get("videoId")]
        token = d.get("nextPageToken")
        if not token:
            break
    ids = list(dict.fromkeys(ids))
    print("  수집 영상 ID:", len(ids))

    print("[2] videos.list 상세 + 필터")
    vids = []
    for i in range(0, len(ids), 50):
        d = call(key, "videos", part="snippet,statistics,contentDetails", id=",".join(ids[i:i + 50]))
        vids += d.get("items", [])
    print("  상세 조회:", len(vids))
    ko = [v for v in vids if HANGUL.search(v["snippet"]["title"] + v["snippet"].get("channelTitle", ""))]
    print("  제목/채널에 한글 포함:", len(ko))
    ko = [v for v in ko if not any(x in v["snippet"]["channelTitle"] for x in EXCLUDE_CHANNEL)]
    print("  광고·Topic 채널 제외 후:", len(ko))
    ko = [v for v in ko if 0 < iso_to_sec(v["contentDetails"]["duration"]) <= 180]
    print("  180초 이하:", len(ko))

    print("[3] 쇼츠 주소 판별")
    res = {}
    for v in ko:
        res[v["id"]] = is_short(v["id"])
    yes = [v for v in ko if res[v["id"]] is True]
    no = sum(1 for x in res.values() if x is False)
    unk = sum(1 for x in res.values() if x is None)
    print(f"  쇼츠 확인: {len(yes)} / 일반 영상: {no} / 판별 불가: {unk}")
    yes.sort(key=lambda v: -int(v["statistics"].get("viewCount", 0)))
    for v in yes[:10]:
        print("   -", v["statistics"].get("viewCount"), "회 |", v["snippet"]["channelTitle"], "|", v["snippet"]["title"][:36])

    if not yes:
        print("쇼츠로 확인된 영상이 없어 4단계를 건너뜁니다.")
        return

    print("[4] 채널 대조 시험 (상위 1개 채널)")
    ch_id = yes[0]["snippet"]["channelId"]
    ch = call(key, "channels", part="statistics,contentDetails,snippet", id=ch_id).get("items", [{}])[0]
    subs = ch.get("statistics", {}).get("subscriberCount")
    hidden = ch.get("statistics", {}).get("hiddenSubscriberCount")
    print("  채널:", ch.get("snippet", {}).get("title"), "| 구독자:", subs, "| 숨김:", hidden)
    up = ch.get("contentDetails", {}).get("relatedPlaylists", {}).get("uploads")
    pl = call(key, "playlistItems", part="contentDetails", playlistId=up, maxResults=20)
    vid_ids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
    st = call(key, "videos", part="statistics,contentDetails", id=",".join(vid_ids)).get("items", [])
    views = [int(x["statistics"].get("viewCount", 0)) for x in st]
    print("  최근 업로드:", len(views), "개 | 조회수 중앙값:", int(statistics.median(views)) if views else None,
          "| 최대:", max(views) if views else None, "| 최소:", min(views) if views else None)


if __name__ == "__main__":
    main()

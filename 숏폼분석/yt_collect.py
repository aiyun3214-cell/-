"""한국 유튜브 쇼츠 수집기 (키워드 없이, 비개인화).

흐름
  1) 입구: search.list 로 한국어 쇼츠 후보 채널을 찾는다 (조회수순 + 최신순, 키워드 q 없음)
  2) 채널 정보: channels.list (구독자 수 등, 50개씩 묶음)
  3) 채널별 쇼츠 전용 목록(UUSH...)에서 쇼츠 최대 50개 ID 수집 (playlistItems, 1회 1단위)
  4) videos.list 로 조회수·좋아요·길이 등 (50개씩 묶음)
  5) 180초 이하만 남기고, 같은 채널 조회수 중앙값 대비 배수로 히트/부진 분류
  6) 무작위 표본을 /shorts/ID 주소로 확인해 '쇼츠 순도'를 기록
  7) shorts.csv / channels.csv 저장, 캐시(yt_cache.json) 저장

보안
  - 키는 데이터\\.env 의 YOUTUBE_API_KEY 한 줄만 읽고, x-goog-api-key 헤더로만 보낸다. 출력·저장하지 않는다.

사용 예
  python -I yt_collect.py --max-channels 20          # 소량 시험
  python -I yt_collect.py --max-channels 100 --search-pages 2
"""
import argparse
import csv
import json
import random
import re
import statistics
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
ENV_PATH = HERE.parent / "데이터" / ".env"
CACHE_PATH = HERE / "yt_cache.json"
SHORTS_CSV = HERE / "shorts.csv"
CHANNELS_CSV = HERE / "channels.csv"
BASE = "https://www.googleapis.com/youtube/v3/"
KST = timezone(timedelta(hours=9))

COST = {"search": 100, "videos": 1, "channels": 1, "playlistItems": 1}
HANGUL = re.compile(r"[가-힣]")
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-➿]")
EXCLUDE_CHANNEL = ("YouTube Presents", "- Topic")


# ---------------------------------------------------------------- 공통
class QuotaStop(Exception):
    pass


class Api:
    def __init__(self, key: str, budget: int):
        self.key, self.budget, self.used = key, budget, 0

    def call(self, endpoint: str, **params):
        cost = COST[endpoint]
        if self.used + cost > self.budget:
            raise QuotaStop(f"예산 {self.budget} 단위 초과 직전 (사용 {self.used})")
        url = BASE + endpoint + "?" + urllib.parse.urlencode(params)
        req = urllib.request.Request(url, headers={"x-goog-api-key": self.key})
        self.used += cost
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            try:
                err = json.load(e).get("error", {})
            except Exception:
                err = {}
            reasons = [x.get("reason") for x in err.get("errors", [])]
            if "quotaExceeded" in reasons or "dailyLimitExceeded" in reasons:
                raise QuotaStop("API 일일 한도 초과")
            if e.code == 404:
                return {"_notfound": True}
            print(f"  [API 오류] {endpoint} HTTP {e.code} {reasons}")
            return {"_error": True}


def load_key() -> str:
    for line in ENV_PATH.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s*YOUTUBE_API_KEY\s*=\s*(.*)$", line)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    return ""


def iso_to_sec(d):
    m = re.fullmatch(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return -1
    h, mi, s = (int(x) if x else 0 for x in m.groups())
    return h * 3600 + mi * 60 + s


def parse_time(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def chunks(seq, n):
    for i in range(0, len(seq), n):
        yield seq[i:i + n]


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def is_short_by_url(video_id):
    """/shorts/ID 가 200이면 쇼츠, 3xx 이면 일반 영상, 판별 불가는 None (비공식 방식)."""
    opener = urllib.request.build_opener(NoRedirect)
    req = urllib.request.Request(f"https://www.youtube.com/shorts/{video_id}",
                                 headers={"User-Agent": "Mozilla/5.0"}, method="HEAD")
    try:
        with opener.open(req, timeout=15) as r:
            return r.status == 200
    except urllib.error.HTTPError as e:
        return False if 300 <= e.code < 400 else None
    except Exception:
        return None


def load_cache():
    if CACHE_PATH.exists():
        try:
            return json.loads(CACHE_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"channels": {}, "no_shorts": []}


def save_cache(cache):
    CACHE_PATH.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")


# ---------------------------------------------------------------- 1) 입구
def discover(api, pages, cache):
    """입구 검색. 반환: {channel_id: {"title":..., "entrances": set}}"""
    found = {}
    now = datetime.now(timezone.utc)
    entrances = {
        # 조회수순: 최근 7일 가장 많이 본 쇼츠 후보 (성과 편향 있음)
        "view": dict(order="viewCount", publishedAfter=(now - timedelta(days=7)).strftime("%Y-%m-%dT%H:%M:%SZ")),
        # 최신순: 성과와 무관한 중립 입구
        "date": dict(order="date", publishedAfter=(now - timedelta(days=3)).strftime("%Y-%m-%dT%H:%M:%SZ")),
    }
    for name, extra in entrances.items():
        token = None
        for _ in range(pages):
            params = dict(part="snippet", type="video", regionCode="KR", relevanceLanguage="ko",
                          videoDuration="short", maxResults=50, **extra)
            if token:
                params["pageToken"] = token
            d = api.call("search", **params)
            for it in d.get("items", []):
                sn = it.get("snippet", {})
                cid, ctitle = sn.get("channelId"), sn.get("channelTitle", "")
                if not cid or any(x in ctitle for x in EXCLUDE_CHANNEL):
                    continue
                if not HANGUL.search(sn.get("title", "") + ctitle):
                    continue
                rec = found.setdefault(cid, {"title": ctitle, "entrances": set()})
                rec["entrances"].add(name)
            token = d.get("nextPageToken")
            if not token:
                break
        print(f"  입구 '{name}' 후 누적 채널 {len(found)}개 (사용 {api.used}단위)")
    return found


# ---------------------------------------------------------------- 2) 채널 정보
def fetch_channels(api, ids, cache):
    need = [c for c in ids if c not in cache["channels"]]
    for batch in chunks(need, 50):
        d = api.call("channels", part="snippet,statistics", id=",".join(batch))
        for it in d.get("items", []):
            st = it.get("statistics", {})
            cache["channels"][it["id"]] = {
                "title": it["snippet"].get("title", ""),
                "country": it["snippet"].get("country", ""),
                "subs": int(st["subscriberCount"]) if st.get("subscriberCount") else None,
                "subs_hidden": bool(st.get("hiddenSubscriberCount")),
                "video_count": int(st.get("videoCount", 0)),
            }
    return cache["channels"]


# ---------------------------------------------------------------- 3) 쇼츠 전용 목록
def fetch_short_ids(api, channel_id, cache):
    if not channel_id.startswith("UC") or channel_id in cache["no_shorts"]:
        return []
    d = api.call("playlistItems", part="contentDetails", playlistId="UUSH" + channel_id[2:], maxResults=50)
    if d.get("_notfound"):
        cache["no_shorts"].append(channel_id)
        return []
    return [i["contentDetails"]["videoId"] for i in d.get("items", []) if i.get("contentDetails", {}).get("videoId")]


# ---------------------------------------------------------------- 4) 영상 상세
def fetch_videos(api, ids):
    out = []
    for batch in chunks(ids, 50):
        d = api.call("videos", part="snippet,statistics,contentDetails", id=",".join(batch))
        out += d.get("items", [])
    return out


# ---------------------------------------------------------------- 5) 가공
def build_rows(videos, channels, entrance_of, args):
    now = datetime.now(timezone.utc)
    by_channel = {}
    for v in videos:
        sec = iso_to_sec(v["contentDetails"].get("duration"))
        if not (0 < sec <= 180):
            continue
        by_channel.setdefault(v["snippet"]["channelId"], []).append(v)

    rows = []
    for cid, vs in by_channel.items():
        views_all = [int(v["statistics"].get("viewCount", 0)) for v in vs]
        # 채널 중앙값은 '충분히 오래된' 영상으로만 계산 (갓 올린 영상은 조회수가 덜 쌓임)
        old = [int(v["statistics"].get("viewCount", 0)) for v in vs
               if (now - parse_time(v["snippet"]["publishedAt"])).total_seconds() >= args.min_age_days * 86400]
        median = statistics.median(old) if len(old) >= args.min_videos else None
        ch = channels.get(cid, {})
        for v in vs:
            sn, st = v["snippet"], v["statistics"]
            pub = parse_time(sn["publishedAt"])
            age_days = (now - pub).total_seconds() / 86400
            views = int(st.get("viewCount", 0))
            likes = int(st["likeCount"]) if st.get("likeCount") else None
            comments = int(st["commentCount"]) if st.get("commentCount") else None
            title = sn.get("title", "")
            desc = sn.get("description", "")
            text = title + " " + desc
            if median is None:
                perf, rel = "표본부족(채널 영상<%d)" % args.min_videos, None
            elif age_days < args.min_age_days:
                perf, rel = "너무 최근", None
            else:
                rel = views / median if median else None
                if rel is None:
                    perf = "판정불가"
                elif rel >= args.hit:
                    perf = "히트"
                elif rel <= args.miss:
                    perf = "부진"
                else:
                    perf = "중간"
            kst = pub.astimezone(KST)
            rows.append({
                "video_id": v["id"],
                "url": f"https://www.youtube.com/shorts/{v['id']}",
                "channel_id": cid,
                "channel_title": sn.get("channelTitle", ""),
                "입구": "+".join(sorted(entrance_of.get(cid, []))) or "",
                "subs": ch.get("subs"),
                "subs_hidden": ch.get("subs_hidden"),
                "published_kst": kst.strftime("%Y-%m-%d %H:%M"),
                "age_days": round(age_days, 1),
                "duration_sec": iso_to_sec(v["contentDetails"]["duration"]),
                "views": views,
                "likes": likes,
                "comments": comments,
                "like_per_view": round(likes / views, 4) if likes is not None and views else None,
                "comment_per_view": round(comments / views, 5) if comments is not None and views else None,
                "views_per_sub": round(views / ch["subs"], 3) if ch.get("subs") else None,
                "channel_median_views": int(median) if median is not None else None,
                "rel_perf": round(rel, 2) if rel is not None else None,
                "perf_class": perf,
                # 자동 추출 형식 항목
                "title_len": len(title),
                "has_question": "?" in title or "？" in title,
                "has_digit": bool(re.search(r"\d", title)),
                "has_pov": "pov" in title.lower(),
                "has_emoji": bool(EMOJI.search(title)),
                "hashtag_count": len(re.findall(r"#\S+", text)),
                "has_shorts_tag": "#shorts" in text.lower(),
                "desc_len": len(desc),
                "publish_hour_kst": kst.hour,
                "publish_weekday_kst": kst.weekday(),  # 0=월
                "title": title,
            })
    return rows


def write_csv(path, rows):
    if not rows:
        return
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


# ---------------------------------------------------------------- main
def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--max-channels", type=int, default=20)
    ap.add_argument("--search-pages", type=int, default=1, help="입구 1종당 검색 페이지 수 (페이지당 100단위)")
    ap.add_argument("--budget", type=int, default=800, help="이번 실행에서 쓸 API 단위 상한")
    ap.add_argument("--hit", type=float, default=2.0)
    ap.add_argument("--miss", type=float, default=0.5)
    ap.add_argument("--min-age-days", type=float, default=3.0)
    ap.add_argument("--min-videos", type=int, default=10)
    ap.add_argument("--purity-sample", type=int, default=100)
    args = ap.parse_args()

    key = load_key()
    if not key:
        print("YOUTUBE_API_KEY 가 데이터\\.env 에 비어 있습니다.")
        sys.exit(1)

    api = Api(key, args.budget)
    cache = load_cache()
    rows, summary_note = [], ""
    try:
        print("[1] 입구 검색")
        found = discover(api, args.search_pages, cache)

        # 두 입구가 골고루 들어가도록 번갈아 선택
        by_ent = {"view": [], "date": []}
        for cid, rec in found.items():
            for e in rec["entrances"]:
                by_ent[e].append(cid)
        chosen, seen = [], set()
        random.Random(42).shuffle(by_ent["view"])
        random.Random(43).shuffle(by_ent["date"])
        i = 0
        while len(chosen) < args.max_channels and (i < len(by_ent["view"]) or i < len(by_ent["date"])):
            for e in ("view", "date"):
                if i < len(by_ent[e]) and by_ent[e][i] not in seen and len(chosen) < args.max_channels:
                    chosen.append(by_ent[e][i])
                    seen.add(by_ent[e][i])
            i += 1
        entrance_of = {c: found[c]["entrances"] for c in chosen}
        print(f"  선택 채널 {len(chosen)}개 (조회수순 {sum('view' in entrance_of[c] for c in chosen)}, "
              f"최신순 {sum('date' in entrance_of[c] for c in chosen)})")

        print("[2] 채널 정보")
        channels = fetch_channels(api, chosen, cache)

        print("[3] 채널별 쇼츠 전용 목록")
        all_ids, empty = [], 0
        for cid in chosen:
            ids = fetch_short_ids(api, cid, cache)
            if not ids:
                empty += 1
            all_ids += ids
        all_ids = list(dict.fromkeys(all_ids))
        print(f"  쇼츠 ID {len(all_ids)}개 (쇼츠 없음/조회불가 채널 {empty}개, 사용 {api.used}단위)")

        print("[4] 영상 상세")
        videos = fetch_videos(api, all_ids)
        print(f"  상세 {len(videos)}개 (사용 {api.used}단위)")

        print("[5] 가공")
        rows = build_rows(videos, channels, entrance_of, args)
        dur_drop = len(videos) - len(rows)
        print(f"  180초 이하 {len(rows)}개 (180초 초과로 제외 {dur_drop}개 -> 쇼츠 목록 순도 {len(rows) / max(1, len(videos)):.1%})")
    except QuotaStop as e:
        summary_note = f"중단: {e}"
        print("  !!", summary_note)
    finally:
        save_cache(cache)

    if not rows:
        print("저장할 행이 없습니다.", summary_note)
        return

    print("[6] 쇼츠 순도 표본 검사 (/shorts/ 주소, 비공식)")
    sample = random.Random(7).sample(rows, min(args.purity_sample, len(rows)))
    res = []
    for r in sample:
        res.append(is_short_by_url(r["video_id"]))
        time.sleep(0.3)
    yes, no, unk = res.count(True), res.count(False), res.count(None)
    print(f"  표본 {len(sample)}개: 쇼츠 {yes} / 일반 {no} / 판별불가 {unk}  (순도 {yes / max(1, yes + no):.1%})")

    write_csv(SHORTS_CSV, rows)
    ch_rows = []
    for cid in {r["channel_id"] for r in rows}:
        c = channels.get(cid, {})
        vs = [r for r in rows if r["channel_id"] == cid]
        ch_rows.append({"channel_id": cid, "title": c.get("title"), "subs": c.get("subs"),
                        "subs_hidden": c.get("subs_hidden"), "country": c.get("country"),
                        "입구": "+".join(sorted(entrance_of.get(cid, []))), "수집_쇼츠수": len(vs),
                        "중앙값_조회수": vs[0]["channel_median_views"]})
    write_csv(CHANNELS_CSV, ch_rows)

    from collections import Counter
    cnt = Counter(r["perf_class"] for r in rows)
    print("\n== 요약 ==")
    print("저장:", SHORTS_CSV.name, f"({len(rows)}행),", CHANNELS_CSV.name, f"({len(ch_rows)}행)")
    print("히트/부진 분류:", dict(cnt))
    print(f"API 사용량: {api.used}단위 (예산 {args.budget})", summary_note)


if __name__ == "__main__":
    main()

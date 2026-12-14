"""최근 N일 한국 쇼츠 풀 수집 (판정 없음, 원자료만).

- 키워드 q 없음. 날짜를 하루씩 쪼개서 검색한다 (조회수순 1페이지 + 최신순 1페이지 / 하루).
- 영상 단위로 수집한다 (채널을 먼저 고정하지 않음).
- 히트/부진 판정, 채널 중앙값 대비 배수는 계산하지 않는다.
- 쇼츠 판별: 한글 포함 + 180초 이하 + /shorts/ID 주소 확인 (비공식, 병렬 6개)
- 키는 데이터\\.env 의 YOUTUBE_API_KEY 한 줄만 읽고 출력·저장하지 않는다.

사용: python -I yt_pool.py --days 14
"""
import argparse
import csv
import importlib.util
import random
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("yc", HERE / "yt_collect.py")
yc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(yc)

OUT_CSV = HERE / "shorts_2weeks.csv"
KST = yc.KST


def day_windows(days):
    """한국 시간 기준 오늘 포함 최근 days일을 하루씩 (UTC 문자열 쌍)으로."""
    today0 = datetime.now(KST).replace(hour=0, minute=0, second=0, microsecond=0)
    wins = []
    for k in range(days):
        start = today0 - timedelta(days=k)
        end = start + timedelta(days=1)
        wins.append((start.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     end.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                     start.strftime("%m-%d")))
    return wins


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--budget", type=int, default=3400)
    args = ap.parse_args()

    key = yc.load_key()
    if not key:
        print("YOUTUBE_API_KEY 가 비어 있습니다.")
        sys.exit(1)
    api = yc.Api(key, args.budget)

    cand = {}  # video_id -> {"entrance": set()}
    stop_note = ""
    try:
        print(f"[1] 날짜별 검색 ({args.days}일 × 조회수순/최신순)")
        for after, before, label in day_windows(args.days):
            for order in ("viewCount", "date"):
                d = api.call("search", part="snippet", type="video", regionCode="KR", relevanceLanguage="ko",
                             videoDuration="short", maxResults=50, order=order,
                             publishedAfter=after, publishedBefore=before)
                tag = ("조회수순" if order == "viewCount" else "최신순")
                for it in d.get("items", []):
                    vid = it.get("id", {}).get("videoId")
                    sn = it.get("snippet", {})
                    if not vid or any(x in sn.get("channelTitle", "") for x in yc.EXCLUDE_CHANNEL):
                        continue
                    if not yc.HANGUL.search(sn.get("title", "") + sn.get("channelTitle", "")):
                        continue
                    cand.setdefault(vid, set()).add(f"{label}-{tag}")
            print(f"  {label} 완료: 후보 누적 {len(cand)}개 (사용 {api.used}단위)")

        print("[2] 영상 상세")
        vids = yc.fetch_videos(api, list(cand))
        print(f"  상세 {len(vids)}개 (사용 {api.used}단위)")

        vids = [v for v in vids if 0 < yc.iso_to_sec(v["contentDetails"].get("duration")) <= 180]
        print(f"  180초 이하 {len(vids)}개")

        print("[3] 채널 정보")
        cache = yc.load_cache()
        chs = yc.fetch_channels(api, list({v["snippet"]["channelId"] for v in vids}), cache)
        yc.save_cache(cache)
        print(f"  채널 {len({v['snippet']['channelId'] for v in vids})}개 (사용 {api.used}단위)")
    except yc.QuotaStop as e:
        stop_note = f"중단: {e}"
        print("  !!", stop_note)
        return

    print("[4] /shorts/ 주소 판별 (병렬 6)")

    def check(v):
        time.sleep(random.uniform(0.05, 0.2))
        return v["id"], yc.is_short_by_url(v["id"])

    with ThreadPoolExecutor(max_workers=6) as ex:
        res = dict(ex.map(check, vids))
    yes = sum(1 for x in res.values() if x is True)
    no = sum(1 for x in res.values() if x is False)
    unk = sum(1 for x in res.values() if x is None)
    print(f"  쇼츠 {yes} / 일반 영상 {no} / 판별불가 {unk}")

    now = datetime.now(timezone.utc)
    rows = []
    for v in vids:
        if res.get(v["id"]) is not True:
            continue
        sn, st = v["snippet"], v["statistics"]
        pub = yc.parse_time(sn["publishedAt"])
        age = (now - pub).total_seconds() / 86400
        views = int(st.get("viewCount", 0))
        likes = int(st["likeCount"]) if st.get("likeCount") else None
        comments = int(st["commentCount"]) if st.get("commentCount") else None
        title, desc = sn.get("title", ""), sn.get("description", "")
        text = title + " " + desc
        ch = chs.get(sn["channelId"], {})
        kst = pub.astimezone(KST)
        th = sn.get("thumbnails", {})
        thumb = (th.get("high") or th.get("medium") or th.get("default") or {}).get("url", "")
        rows.append({
            "video_id": v["id"],
            "url": f"https://www.youtube.com/shorts/{v['id']}",
            "channel_id": sn["channelId"],
            "channel_title": sn.get("channelTitle", ""),
            "검색입구": "|".join(sorted(cand.get(v["id"], []))),
            "subs": ch.get("subs"),
            "subs_hidden": ch.get("subs_hidden"),
            "published_kst": kst.strftime("%Y-%m-%d %H:%M"),
            "age_days": round(age, 2),
            "duration_sec": yc.iso_to_sec(v["contentDetails"]["duration"]),
            "views": views,
            "views_per_day": round(views / max(age, 0.25), 1),
            "likes": likes,
            "comments": comments,
            "like_per_view": round(likes / views, 4) if likes is not None and views else None,
            "comment_per_view": round(comments / views, 5) if comments is not None and views else None,
            "views_per_sub": round(views / ch["subs"], 3) if ch.get("subs") else None,
            "title_len": len(title),
            "has_question": "?" in title or "？" in title,
            "has_digit": any(c.isdigit() for c in title),
            "has_pov": "pov" in title.lower(),
            "has_emoji": bool(yc.EMOJI.search(title)),
            "hashtag_count": len(yc.re.findall(r"#\S+", text)),
            "has_shorts_tag": "#shorts" in text.lower(),
            "desc_len": len(desc),
            "publish_hour_kst": kst.hour,
            "publish_weekday_kst": kst.weekday(),
            "category_id": sn.get("categoryId"),
            "audio_language": sn.get("defaultAudioLanguage", ""),
            "title": title,
            "tags": "|".join(sn.get("tags", [])[:15]),
            "description_300": desc.replace("\n", " ")[:300],
            "thumbnail_url": thumb,
        })
    rows.sort(key=lambda r: r["published_kst"], reverse=True)
    yc.write_csv(OUT_CSV, rows)

    print("\n== 요약 ==")
    print(f"저장: {OUT_CSV.name} ({len(rows)}행, {len({r['channel_id'] for r in rows})}개 채널)")
    per_day = Counter(r["published_kst"][:10] for r in rows)
    print("업로드 날짜별 개수:", dict(sorted(per_day.items())))
    per_ch = Counter(r["channel_id"] for r in rows)
    print("채널당 영상 수 분포: 1개", sum(1 for c in per_ch.values() if c == 1),
          "/ 2~3개", sum(1 for c in per_ch.values() if 2 <= c <= 3),
          "/ 4개 이상", sum(1 for c in per_ch.values() if c >= 4))
    print("구독자 숨김/없음 행:", sum(1 for r in rows if not r["subs"]))
    print(f"API 사용량: {api.used}단위 (예산 {args.budget})")


if __name__ == "__main__":
    main()

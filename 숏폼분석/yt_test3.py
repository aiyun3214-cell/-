"""'UUSH' 쇼츠 전용 업로드 목록 시험 + 할당량 사용 추정.

채널 ID 가 UCxxxx 일 때 'UUSHxxxx' 재생목록이 그 채널의 쇼츠만 담고 있다는 비공식 방식이 되는지 확인한다.
키는 데이터\\.env 에서만 읽고 출력하지 않는다.
"""
import importlib.util
import sys
from pathlib import Path

here = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("t2", here / "yt_test2.py")
t2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(t2)

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
key = t2.load_key()
units = 0

# 1) 채널 ID 를 얻기 위해 한국 인기 영상 목록 (1 단위)
d = t2.call(key, "videos", part="snippet", chart="mostPopular", regionCode="KR", maxResults=50)
units += 1
chs = {}
for v in d.get("items", []):
    chs.setdefault(v["snippet"]["channelId"], v["snippet"]["channelTitle"])
print("채널 후보:", len(chs))

tested = 0
for cid, title in chs.items():
    if not cid.startswith("UC") or tested >= 3:
        continue
    tested += 1
    for label, prefix in (("전체 업로드", "UU"), ("쇼츠 전용(UUSH)", "UUSH")):
        pid = prefix + cid[2:]
        pl = t2.call(key, "playlistItems", part="contentDetails", playlistId=pid, maxResults=20)
        units += 1
        ids = [i["contentDetails"]["videoId"] for i in pl.get("items", [])]
        if not ids:
            print(f"  {title} | {label}: 항목 없음/오류")
            continue
        det = t2.call(key, "videos", part="contentDetails", id=",".join(ids)).get("items", [])
        units += 1
        secs = [t2.iso_to_sec(x["contentDetails"]["duration"]) for x in det]
        short_by_url = sum(1 for i in ids[:10] if t2.is_short(i) is True)
        print(f"  {title} | {label}: {len(ids)}개, 180초 이하 {sum(1 for s in secs if 0 < s <= 180)}개, "
              f"주소판별 쇼츠 {short_by_url}/{min(10, len(ids))}")

print("이번 시험에서 쓴 API 할당량(추정):", units, "단위")

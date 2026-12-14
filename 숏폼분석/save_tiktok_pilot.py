import csv, datetime
KST = datetime.timezone(datetime.timedelta(hours=9))
# 틱톡 탐색 탭에서 읽은 기록 중 '한국어/한국 업로드 + 최근 14일(2026-11-11 00:00 UTC 이후)'만 (판정 없음)
R = [
 ("7706789802397404437","liongslimer",328300,1794376838,61,338100,16500,264,754,2257,"오리지널 사운드 - 라이옹","라이옹",True,"ko","KR","샤프심으로 왁뿌 만들기 도전. #샤프심 #왁뿌 #말랑이 #슬라임 #슬라임계","샤프심|왁뿌|말랑이|슬라임|슬라임계"),
 ("7711339842323647764","krishnaveni.m4",11100,1795436226,101,209300,4642,72,223,861,"오리지널 사운드","Krishnaveni M",True,"ko","KR","POV: 학원 끝나고 일곱 명이 엘리베이터에 탔는데 \"정원 초과\"가 떴다. 관리 아저씨를 믿을래, 인터폰을 믿을래? #pov #povstory #엘리베이터 #공포 #미스터리 ※ 이 영상은 픽션입니다.","pov|povstory|엘리베이터|공포|미스터리"),
 ("7711264169428880660","rodolfokeung",10800,1795418523,207,179700,3349,25,92,314,"오리지널 사운드","행운",True,"ko","KR","남은 세 페이지",""),
 ("7709360503344172309","movingmovieee",30100,1794975379,141,494700,6534,47,128,587,"오리지널 사운드 - 무빙무비","무빙무비",True,"ko","KR","이름만 적으면 끝나는 노트 📓 #데스노트 #DeathNote #후지와라타츠야 #영화리뷰 #스릴러영화","데스노트|deathnote|후지와라타츠야|영화리뷰|스릴러영화"),
 ("7710482208426872071","wowttgi",87200,1795236545,67,183700,11100,299,728,1559,"오리지널 사운드","wowttgi",False,"ko","KR","슬라임 먹방 👅💙💙💙 내가 만든 식용 슬라임 ,, !!!!🤓 #슬라임 #먹방 #mukbang #slime #スライム","슬라임|먹방|mukbang|slime|スライム"),
 ("7707015873168526613","po4u2",58700,1794429475,54,483200,15800,353,263,983,"오리지널 사운드 - 풍청월랑","풍청월랑",True,"ko","KR","남편꿈 지키며 엄마로만 10년 #부부의응원 #감동실화 #수상소감 #청룡영화상","부부의응원|감동실화|수상소감|청룡영화상"),
 ("7709127325777956117","vino28711",16300,1794921082,222,259500,4487,35,125,680,"原創音樂","vino",True,"un","KR","#영화 #영화추천 #fyp #1millionstories","영화|영화추천|fyp|1millionstories"),
 ("7710470159474920724","conmonleo5123",24600,1795303200,66,221300,1991,117,169,307,"âm thanh gốc - Con mon leo","Con mon leo",True,"ko","KR","11월 22일부터 로또 당첨금 수령 '이렇게' 바뀝니다!! 25년 만에 결국 시행!!",""),
]
cols = ["video_id","url","author","followers","posted_kst","age_days","duration_sec","views","likes","comments","shares","saves","like_per_view","views_per_follower","music_title","music_author","music_original","text_language","location_created","caption","hashtags"]
now = datetime.datetime.now(datetime.timezone.utc)
rows=[]
for r in R:
    vid,au,fo,ct,du,pl,lk,cm,sh,sv,mt,ma,mo,lg,lc,cap,tg = r
    t = datetime.datetime.fromtimestamp(ct, datetime.timezone.utc)
    rows.append([vid,f"https://www.tiktok.com/@{au}/video/{vid}",au,fo,t.astimezone(KST).strftime("%Y-%m-%d %H:%M"),round((now-t).total_seconds()/86400,2),du,pl,lk,cm,sh,sv,round(lk/pl,4),round(pl/fo,2),mt,ma,mo,lg,lc,cap,tg])
with open("tiktok_2weeks.csv","w",newline="",encoding="utf-8-sig") as f:
    w=csv.writer(f); w.writerow(cols); w.writerows(rows)
print(len(rows),"rows saved")

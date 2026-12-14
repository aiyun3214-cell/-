import csv, datetime
KST = datetime.timezone(datetime.timedelta(hours=9))
O = "오리지널 오디오"
# (code,user,verified,taken_at,like,comment,share,repost,likes_hidden,music,artist,original_audio,caption)
R = [
("DgHt-xZytF_","mean_ingless",True,1795515773,2291,20,976,99,False,"Abracadabra","Diana Decker","","머리 더 짜르고 염색한 기 - 념 요즘 하는 고데기 법 공유합디다 (1탄보다 좀 더 데일리한 ver…) 1단 고데기 세워서 안쪽/바깥쪽 번갈아 말기 …"),
("DgIK_VwC1Oe","raho.film",False,1795530608,2260,36,1366,302,False,"Never Not","Lauv","","누구나 성공하는 달사진 찍는법🌕 아이폰으로 달 찍는법 1. 사진-비디오 2. 노출 -2.0 3. 확대 최대 …"),
("DgJ8vUjMS5q","bormi2514",False,1795590321,3520,45,0,77,False,"貴方の恋人になりたい","チョーキューメイ","","숨 질듯 플러팅 #애니메이션 #일상"),
("DgKDq_pxhyB","yexxn_zz",False,1795593964,5955,55,0,122,False,"Ouran Concerto for oboe, 2 horns, violin and string","平野義久","","생일파티 준비 브이로그🎂😙👏🌷💕 나랑 친구 할 사람?"),
("DgJ8eZozwC_","illit_official",True,1795590006,175836,2471,0,15275,False,"체포하겠어","ILLIT","","#체포하겠어 🚨 with @le_sserafim @_chaechae_1 #KIMCHAEWON 🩷 #You_re_Under_Arrest #ILLIT #아일릿"),
("DgJS1EeCG-2","mbcnews_official",True,1795568255,1174,104,610,36,False,"","",O,"영공 코앞까지 초근접‥러시아 \"계획된 비행\""),
("DgHj4xITDZu","beloved_ccino",False,1795510113,26230,95,4599,448,False,"","",O,"눈나랑 미끄럼틀 스릴 넘쳤어"),
("DgJfNJWBAli","gorillapick1",False,1795574704,2765,18,727,49,False,"fish in the pool・花屋敷","ヘクとパスカル","","온천을 즐기는 일본원숭이 Snow Monkeys in Hot Springs 눈이 내리는 추운 겨울 온천에 몸을 담그고 …"),
("DgHlYgNyCiY","sinsabunker",False,1795511027,67670,491,45586,1062,False,"","",O,"5탄까지 하는 거 어려웠다.. 같이 노래 들을래? 누구랑 듣고 싶어? #GD #태양 #빅뱅 #지드래곤 … #꿈꾸던어른이되었나요 #PTSD #연기 #fyp"),
("DgJn6KmAuWZ","tving.official",True,1795579312,24173,44,3058,499,False,"","",O,"무조건 환영하는 미남과 아기 조합 <나 혼자 산다> 지금 TVING에서 #TVING #티빙 #나혼자산다 #ILiveAlone #투바투 #연준"),
("DgHmT3nhSL-","seoultwindent",False,1795511480,74,23,2,1,False,"","",O,"아니...나름 2분 형인데... 📍 경기도 김포시 … #김포치과 #사우역치과 #쌍둥이치과 #형제 #유머"),
("DgH58dEhfvd","bing_ol_",True,1795521604,1371,25,848,96,False,"Dolce Nonna","Italian Music","","저 요즘 김치 칼국수에 빠졌어요..🤤 저번 주에도 두 번이나 만들어 먹었는데 오늘 또 생각이 나더라고요..? …"),
("DgHxxB0MOXI","6almy",True,1795517588,5766,18,121,146,False,"Summer Samba (So Nice) (Single Version)","Walter Wanderley","","무지 위크 아주 소소한 문구 하울 요즘 손이 자주 가는 키 작은 펜들을 수납할 펜컵, … 11월 22일은 일요일이었어요"),
("DgHliSPgs7N","withmbc",True,1795510959,9342,18,852,334,False,"","",O,"#구성환 에 수줍은 팬심 고백😍 #연준 이렇게 구라인으로....? <#나혼자산다> [금] 밤 11:10 방송🧸 MBC 261120 방송"),
("DfoKYqlvTlA","dewdewbbu",False,1794456543,112576,207,30362,2491,False,"","",O,"골댕이 끌어안고 자기... 숙녀가 대낮부터 코를 골아🔊🔊"),
("DfyTY1zp01J","bbok._.dori",False,1794796817,166062,826,16980,9956,False,"","",O,""),
("DgHbFOdALMD","seoyoung_644",False,1795505404,13225,3,1418,594,False,"Go-Go Tamagotchi!","Yuria Nara","","다마고치 후르츠산도로 변신?!★>(,,･ε´-,,)⌒🍊🫒"),
("DgIAMTgyjTG","gardenofniiya",False,1795525335,62542,339,7895,583,False,"","",O,"태어나서 이렇게 스케일이 큰 깜짝 카메라는 처음이였어요ㄷㄷ 정말 정말 감사합니다 전 아직도 그날에 멈춰있습니다..🥹"),
("DgJymlpC6qb","yeonsooya._",True,1795585191,3168,22,764,112,False,"","",O,"토라탕 사랑단 #토마토마라탕 #마라탕 #eatingshow #먹방 #muckbang"),
("DgIPcH0TZVh","1dowjf",False,1795532961,3,15,157,87,True,"Kung Fu Fighting","Carl Douglas","","휴지백만개쓴날 . . #고양이릴스"),
("DgJ27Whp9PK","cloudbaby.gureum",False,1795587222,475,6,91,6,False,"","",O,"구름이 새로운 개인기 공개! 🤍 손으로 하트를 만들면 그 사이에 얼굴 쏙 넣기❤️ … #cloudbabygureum #구름이일상 #강아지개인기 #강아지"),
("DgJ40iBT4hl","rhdqnsil0",False,1795588343,3,1,0,9,True,"","","믹스: Agnie, 김꾸이 • 레츠고 꾸이 (Let's Go GGOOII) | BGM President • 내 시중을 들거라","최근 짭 판매자가 늘었기에 미리 판매자에게 연락해서 정품이 맞는지 확인하는 절차 거치기는 필수!!! … #치이카와 #해외직구 #치이카와마켓 #직구 #타오바오"),
("DgJ4lOUBZEJ","_akkikki",False,1795588250,195,8,148,49,False,"","",O,"[🐵아끼끼의 식비 아끼기 40/100] 담백한 닭전골 찬 바람 불기 시작하면 제일 먼저 생각나는게 담백한 국물이 일품인 닭전골인데 …"),
("DgKGoilz0oH","jho52353",False,1795595709,1,0,None,None,False,"","",O,"^^ 신곡 \"어떤 그림\"의 의미를 소개하는 범석... #우리들의발라드 #팬콘서트 #천범석 #어떤그림"),
("DgJuwNkn30M","triplescosmos",True,1795582875,7909,52,486,513,False,"연애의 조건","베스티 (BESTie)","","내가 바라는 거? 🫵 #tripleS #트리플에스 #Mayu #마유"),
("DgJnGljBRbL","chutie_room",False,1795579080,478,7,94,42,False,"","",O,"저 빵집 오픈했어요..🍞🥖빵쿵즈 장난감 가지구 놀깅 얼른 빵 다 모으고 팝업 차리고 싶어용 @decodeco.official"),
("DgKGOyzxUar","road__travel",False,1795595212,0,0,None,None,False,"다들 이렇게 사는걸까","머무르","","강원도 속초에서 양양오는길에 마주친 하늘 진짜 너무 예뻤어요 실시간!"),
]
cols = ["code","url","account","verified","posted_kst","age_days","likes","comments","shares","reposts","likes_hidden","music_title","music_artist","original_audio","caption"]
now = datetime.datetime.now(datetime.timezone.utc)
rows = []
for c,u,v,t,lk,cm,sh,rp,hd,mt,ma,oa,cap in R:
    d = datetime.datetime.fromtimestamp(t, datetime.timezone.utc)
    rows.append([c,f"https://www.instagram.com/reel/{c}/",u,v,d.astimezone(KST).strftime("%Y-%m-%d %H:%M"),round((now-d).total_seconds()/86400,2),lk,cm,sh,rp,hd,mt,ma,oa,cap])
with open("instagram_2weeks.csv","w",newline="",encoding="utf-8-sig") as f:
    w=csv.writer(f); w.writerow(cols); w.writerows(rows)
print(len(rows),"rows saved")

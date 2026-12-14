"""시안 E 세 번째 구성(7장). 글꼴·크기는 글꼴비교판에서 레퍼런스와 같은 문장을 같은 폭으로 맞춰 고른 값이다.
(글꼴 이름을 확정한 것이 아니라 '가장 비슷한 무료 글꼴'을 고른 것)
- R1(blimp.taste) 틀: Pretendard. 제목 92px Bold(줄 136), 번호 40px, 이름 63px Bold, 설명 31px Regular(줄 58), 위치 칸 높이 50px, 모두 왼쪽 x 68
- R3·R4(bbo.log) 틀: 만드는 과정 장의 가는 손글씨(Poor Story 37px) + 큰 원형 확대 사진
사진 출처와 이용 조건은 build.py의 style_e 설명과 같다(공식몰 사진은 시안용)."""

STORE = "궁전제과"
N = 7

CSS = """
@import url('https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/static/pretendard.css');
@import url('https://fonts.googleapis.com/css2?family=Poor+Story&family=Jua&family=Gaegu:wght@700&display=swap');
*{box-sizing:border-box;margin:0;padding:0}
body{width:1080px;font-family:Pretendard,'Noto Sans KR','Malgun Gothic',sans-serif;word-break:keep-all;-webkit-font-smoothing:antialiased}
.page{width:1080px;height:1350px;position:relative;overflow:hidden;background:#101010;color:#fff}
.full{position:absolute;inset:0;background-size:cover;background-position:center}
.abs{position:absolute}
.brand{position:absolute;left:68px;top:116px;font-size:30px;font-weight:700;letter-spacing:.06em;text-shadow:0 2px 12px rgba(0,0,0,.55)}
.y{color:#fdff3c}
.badge{position:absolute;left:866px;top:58px;width:169px;height:169px;border-radius:50%;background:#fdff3c;color:#0b1d5b;display:flex;flex-direction:column;align-items:center;justify-content:center}
.badge i{font-style:normal;font-size:24px;font-weight:600;letter-spacing:.22em;margin-left:.22em}
.badge b{font-size:62px;font-weight:800;line-height:1.05;letter-spacing:-.02em}
.title{position:absolute;left:68px;top:858px;font-size:92px;line-height:136px;font-weight:700;letter-spacing:-.03em;text-shadow:0 3px 18px rgba(0,0,0,.45)}
.no{position:absolute;left:68px;top:905px;font-size:40px;line-height:50px;font-weight:500;text-shadow:0 2px 10px rgba(0,0,0,.4)}
.nm{position:absolute;left:68px;top:978px;font-size:63px;line-height:80px;font-weight:700;letter-spacing:-.02em;text-shadow:0 2px 14px rgba(0,0,0,.4)}
.ds{position:absolute;left:68px;top:1085px;width:944px;font-size:31px;line-height:58px;font-weight:400;color:rgba(255,255,255,.92);text-shadow:0 1px 10px rgba(0,0,0,.4)}
.pill{position:absolute;left:68px;top:1255px;height:50px;padding:0 22px;display:flex;align-items:center;font-size:22px;font-weight:500;background:rgba(232,232,232,.9);color:#333;border-radius:6px}
.hand{font-family:'Poor Story','Noto Sans KR',cursive;font-weight:400;text-shadow:0 2px 10px rgba(0,0,0,.5)}
.dots{position:absolute;left:0;right:0;top:1294px;display:flex;justify-content:center;gap:8px}
.dots span{width:14px;height:14px;border-radius:50%;background:rgba(255,255,255,.4)}
.dots span.on{background:#fff}
.dark .dots span,.dots.dark span{background:rgba(42,29,18,.25)}.dark .dots span.on,.dots.dark span.on{background:#2a1d12}
.cream{background:#f4ece0;color:#2a1d12}
.cream .brand,.cream .no,.cream .nm,.cream .ds{text-shadow:none}
.cream .ds{color:rgba(42,29,18,.85)}
.cream .pill{background:#2a1d12;color:#f4ece0}
.mult{mix-blend-mode:multiply}
.shade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.3) 0%,rgba(0,0,0,0) 16%,rgba(0,0,0,0) 48%,rgba(0,0,0,.4) 68%,rgba(0,0,0,.62) 100%)}
.glass{position:absolute;left:68px;right:68px;border-radius:30px;background:rgba(190,190,190,.22);border:1px solid rgba(255,255,255,.3);padding:6px 44px}
.irow{display:flex;gap:30px;align-items:baseline;padding:22px 0;border-top:1px solid rgba(255,255,255,.16)}
.irow:first-child{border-top:0}
.irow .k{width:150px;flex:none;font-size:28px;font-weight:700;color:#fdff3c}
.irow .v{font-size:38px;font-weight:700;line-height:1.35}
.irow .v small{display:block;font-size:26px;font-weight:400;color:rgba(255,255,255,.72);margin-top:4px}
.r2{font-family:Jua,'Noto Sans KR',sans-serif;font-weight:400;color:#fbfbf7;-webkit-text-stroke:9px #0b3a14;paint-order:stroke fill;text-shadow:3px 4px 0 rgba(11,58,20,.45)}
.r2 .h{color:#c6e640}
.r2box{position:absolute;left:48px;top:1125px;width:984px;height:180px;background:#fbfbf7;border:6px solid #0b3a14;border-radius:16px;box-shadow:7px 8px 0 rgba(11,58,20,.55);font-family:Gaegu,'Noto Sans KR',cursive;font-weight:700;font-size:36px;line-height:60px;color:#0b3a14;padding:28px 0 0 62px}
.r2circ{position:absolute;width:300px;height:300px;border-radius:50%;background:#fff;border:4px solid #fbfbf7;box-shadow:0 8px 28px rgba(60,40,20,.28);background-size:contain;background-repeat:no-repeat;background-position:center}
.r2nm{position:absolute;width:300px;text-align:center;font-family:Gaegu,'Noto Sans KR',cursive;font-weight:700;font-size:32px;line-height:40px;color:#0b3a14}
.strip{background:rgba(200,200,200,.16);padding:2px 12px;border-radius:2px;box-decoration-break:clone;-webkit-box-decoration-break:clone}
.tiny{position:absolute;left:68px;right:68px;bottom:70px;font-size:21px;color:rgba(255,255,255,.5);line-height:1.4}
"""


def photo(n):
    return f"url('photos/{n}.jpg')"


def dots(i, dark=False):
    return f'<div class="dots{" dark" if dark else ""}">' + "".join(f'<span class="{"on" if k == i else ""}"></span>' for k in range(N)) + "</div>"


def build():
    P = []
    # 1 표지 (R1 1/8)
    P.append(f"""<div class="page"><div class="full" style="background-image:{photo('gj_entrance')};background-position:38% center"></div><div class="shade"></div>
 <div class="brand">{STORE}</div>
 <div class="badge"><i>SINCE</i><b>1973</b></div>
 <div class="title">충장로에서 시작한<br><span class="y">향토 제과점</span></div>{dots(0)}</div>""")
    # 2 공간 (R1 2~7/8 틀)
    P.append(f"""<div class="page"><div class="full" style="background-image:{photo('gj_cafe')};background-position:center 40%"></div><div class="shade"></div>
 <div class="brand">{STORE}</div>
 <div class="no">01</div><div class="nm">2층 카페</div>
 <div class="ds">충장로 매장 2층에는 카페 공간이 있어요.<br>광주 시민들에게 향토 제과점으로 알려진 곳이에요.</div>
 <div class="pill">위치 &nbsp;|&nbsp; 광주 동구 충장로 93-6</div>{dots(1)}</div>""")
    # 3 나비파이 (R1 틀 + 사진은 위쪽 띠)
    P.append(f"""<div class="page"><div class="full" style="bottom:auto;height:900px;background-image:{photo('shop_napi_layers')};background-position:center 40%"></div>
 <div class="abs" style="left:0;right:0;top:500px;height:420px;background:linear-gradient(180deg,rgba(16,16,16,0),#101010)"></div>
 <div class="abs" style="left:0;right:0;top:0;height:230px;background:linear-gradient(180deg,rgba(0,0,0,.5),rgba(0,0,0,0))"></div>
 <div class="brand">{STORE}</div>
 <div class="no">02</div><div class="nm">나비파이</div>
 <div class="ds">궁전제과의 시그니처 메뉴예요.<br>반죽을 여러 번 접어 겹겹이 쌓아 올린 파이입니다.</div>
 <div class="pill">공식몰 &nbsp;|&nbsp; 6개입 · 10개입</div>{dots(2)}</div>""")
    # 4 만드는 과정 (R3 4/10 · R4 3/6)
    P.append(f"""<div class="page"><div class="full" style="bottom:auto;height:860px;background-image:{photo('proc_fold')};background-position:center center"></div>
 <div class="abs" style="left:0;right:0;top:560px;height:330px;background:linear-gradient(180deg,rgba(16,16,16,0),#101010)"></div>
 <div class="abs" style="left:0;right:0;top:0;height:230px;background:linear-gradient(180deg,rgba(0,0,0,.5),rgba(0,0,0,0))"></div>
 <div class="brand">{STORE}</div>
 <div class="abs" style="left:540px;top:470px;width:500px;height:500px;border-radius:50%;background-size:cover;background-position:center;background-image:{photo('proc_tray')};border:3px solid rgba(255,255,255,.55);box-shadow:0 8px 40px rgba(0,0,0,.5)"></div>
 <div class="no">03</div><div class="nm">만드는 과정</div>
 <div class="ds hand" style="font-size:37px;line-height:64px;top:1070px"><span class="strip"><span style="color:#ffe45c">★</span> 반죽을 접고 또 접어서 구워 내요 !</span><br><span class="strip">HACCP 인증을 받은 시설에서 만들어요</span></div>
 <div class="pill">나비파이 기준 &nbsp;|&nbsp; 공식몰 안내</div>{dots(3)}</div>""")
    # 5 이거시 러스크
    P.append(f"""<div class="page cream dark"><div class="full mult" style="bottom:auto;height:900px;background-size:contain;background-repeat:no-repeat;background-position:center 55%;background-image:{photo('shop_rusk')}"></div>
 <div class="brand">{STORE}</div>
 <div class="no">04</div><div class="nm">이거시 러스크</div>
 <div class="ds">식빵이 아닌 바게트를 한 번 더 구워<br>고소하고 바삭한 러스크예요.</div>
 <div class="pill">공식몰 &nbsp;|&nbsp; 5,500원</div>{dots(4, True)}</div>""")
    # 6 케이크 (R2 본문 스타일: 둥근 외곽선 키워드 + 흰 설명 상자 + 원형 사진)
    circs=""
    for k,(nm,ph) in enumerate((("과일 생크림","cake_fruit"),("블루베리 요거트","cake_blueberry"),("키르쉬 토르테","cake_kirsch"))):
        x=60+k*330
        circs+=f'<div class="r2circ" style="left:{x}px;top:430px;background-image:{photo(ph)}"></div><div class="r2nm" style="left:{x}px;top:752px">{nm}</div>'
    P.append(f"""<div class="page cream dark"><div class="brand">{STORE}</div>
 <div class="abs r2" style="right:68px;top:150px;text-align:right;font-size:50px;line-height:70px">생크림 · 요거트 · 초콜릿<br>케이크 <span class="h">3</span>가지</div>
 <div class="abs" style="left:96px;top:300px;font-size:44px;color:#c6e640;-webkit-text-stroke:0">✦</div><div class="abs" style="left:980px;top:700px;font-size:36px;color:#e8a317">✦</div>
 {circs}
 <div class="abs r2" style="left:92px;top:1038px;font-size:77px;line-height:90px"><span class="h">#</span> 케이크도 만들어요</div>
 <div class="r2box">과일 생크림·블루베리 요거트·키르쉬 토르테 3가지예요 !<br>케이크는 최소 2일 전에 주문해 주세요 (공식몰 안내)</div>{dots(5, True)}</div>""")
    # 7 정보
    P.append(f"""<div class="page"><div class="full" style="background-image:{photo('gj_entrance')};filter:blur(16px) brightness(.45);transform:scale(1.15)"></div>
 <div class="brand">{STORE}</div>
 <div class="title" style="top:190px">충장로 오시면<br><span class="y">들러 보세요</span></div>
 <div class="glass" style="top:520px">
  <div class="irow"><span class="k">위치</span><div class="v">광주 동구 충장로 93-6</div></div>
  <div class="irow"><span class="k">시작</span><div class="v">1973년 충장로 1호점</div></div>
  <div class="irow"><span class="k">인정</span><div class="v">백년가게<small>중소벤처기업부 인증 (공식몰 안내)</small></div></div>
  <div class="irow"><span class="k">대표 메뉴</span><div class="v">나비파이 · 공룡알</div></div>
  <div class="irow"><span class="k">주문</span><div class="v">일부 제품은 공식몰에서 택배 주문<small>gungjeon.co.kr · 평일 12시 이전 주문은 당일 출고(지역별 상이)</small></div></div></div>
 <div class="tiny">사진: 광주인문스토리플랫폼사업단(CC BY-SA), 궁전제과 공식몰 상품 페이지 · 글: 위 플랫폼 '궁전제과' 문서(CC BY-SA), 공식몰 상품 안내</div>{dots(6)}</div>""")
    return CSS, P

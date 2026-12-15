# 소성공인 웹사이트

1. 설치: `pip install -r requirements.txt`
2. 데이터 적재(처음 1회, 약 5초): `python -m app.loader` 후 `python -m app.verify`로 기준값 대조
3. 실행: `python -m uvicorn app.main:app --port 8000` 후 http://127.0.0.1:8000 접속
4. 상세 보고서 해제 상태로 보기(점검용): 환경변수 `SSG_UNLOCK_ALL=1`을 주고 실행
5. 모든 명령은 이 `웹사이트` 폴더에서 실행. CSV 경로·DB 주소는 `SSG_STORE_CSV`, `SSG_DATABASE_URL`로 바꿀 수 있음

## 카드뉴스 확인·승인

사진과 가게 사실로 카드뉴스를 만들고(`python -m app.cardnews ...`, 자세한 내용은 `app/cardnews/README.md`), 사이트에 로그인한 가게 주인 또는 팀 담당자가 `/app/cards`에서 확인·승인합니다. 카드 그림에는 승인 상태를 적지 않으며, 승인 전 카드는 올리지 않습니다. 팀 담당자는 환경변수 `SSG_STAFF_MEMBER_IDS`(회원 번호, 쉼표로 구분)로 지정합니다. 작업 폴더 `data/cardnews/`는 저장소에 올라가지 않습니다.

## 트렌드 영상 목록

DB(`data/sosung.db`)는 저장소에 없습니다. 저장소를 받았으면 서버를 켜기 전에 `python -m app.trends import-list`를 한 번 실행해야 랭킹에 영상이 나옵니다. 영상이나 분석을 바꾼 뒤에는 `python -m app.trends export-list`로 `data/trend_videos.json`을 다시 만들어 함께 올립니다.

상권분석 화면의 데이터(`python -m app.loader`)는 저장소에 없는 CSV가 있어야 합니다.

## 메인 화면 합치기 (2026-12-15)

- 메인 `/`, 상권 보고서 `/report.html`, 게시글 만들기 `/posts.html`, 요금제 `/plans.html` 등은 **`HTML/랜딩_v2/`의 정적 화면**을 서버가 그대로 냅니다(`app/main.py`의 마운트, 파일은 그 폴더에만 둡니다).
- 릴스 제작기는 서버 화면입니다: 트렌드 랭킹 `/ranking` → 촬영 가이드 `/guide/<번호>` → (폰) 촬영 `/shoot/<번호>` → 만든 영상 `/results`. 메뉴의 '릴스 제작기'가 `/ranking`으로 갑니다.
- 위쪽 메뉴는 `HTML/랜딩_v2/assets/app.js`가 그리고 스타일은 `assets/site-header.css`입니다. `/ranking`, `/guide`, `/results`가 같은 메뉴를 씁니다. `/shoot`(폰 카메라 화면)에는 넣지 않았습니다.
- v2의 가입·로그인·플랜은 아직 브라우저 저장소로 흉내 내는 시안입니다. 서버의 실제 가입·로그인(`/signup`, `/login`)과는 이어져 있지 않습니다.
- v2의 `reels.html`(시뮬레이션)은 메뉴에서 뺐습니다. 파일은 남아 있습니다.

## 화면 구성 (2026-11-27 기준, 위 합치기 이전)

- 랜딩 `/`: 디자인 시안 화면에 예시 숫자, 요약 바로 보기, 무료 신청 폼을 끼워 보여 줍니다(`app/landing_page.py`). 트렌드 랭킹은 3위까지만 보입니다.
- 트렌드 랭킹 `/ranking`: 같은 시안에서 소개 구역을 떼어 낸 랭킹 전체.
- 유저 페이지(무료 신청을 마친 사람만): 홈 `/app`, 콘텐츠 신청 `/app/content/new`, 내 신청 현황 `/app/content`, 결제 `/app/pay`.
- 돈을 받는 것은 콘텐츠 신청뿐이고 **테스트 결제**입니다. '테스트 결제하기'를 누르면 `content_payments`에 기록만 남기고 신청 건(`content_requests`)을 '접수'로 바꿉니다. **결제 대행사와 연결되지 않고 카드 정보도 받지 않습니다.** 금액은 `config.CONTENT_PRICES`(시험용 임시값, `SSG_PRICE_POST`·`SSG_PRICE_REELS`로 변경).
- 신청 건의 제작·게시 상태를 바꾸는 관리자 화면은 아직 없습니다.

## 회원가입과 마케팅 설정 (2026-11-27 기획 변경)

- 회원가입 `/signup`(랜딩의 가입 폼도 여기로 보냅니다), 로그인 `/login`. 로그인하면 `/app/new`부터 지역·업종 → 플랫폼(인스타그램·네이버 블로그만 활성, 나머지는 '개발중') → 사진/동영상 → 올리기 순서로 갑니다(`app/routers/campaign.py`).
- **Supabase 인증**: 환경변수 `SSG_SUPABASE_URL`, `SSG_SUPABASE_KEY`를 주면 가입과 비밀번호 확인을 Supabase Auth에 맡깁니다(`app/supa.py`). 가입하면 Supabase가 확인 메일을 보내고, 링크를 누른 뒤 로그인됩니다. 사이트 DB에는 이름·이메일·Supabase 사용자 ID만 두고 비밀번호는 저장하지 않습니다. **키는 저장소에 올리지 않습니다.**
- 확인 메일의 링크가 돌아올 주소는 `SSG_PUBLIC_URL`(없으면 접속한 주소) + `/login?confirmed=1`입니다. Supabase 대시보드의 Authentication → URL Configuration → Redirect URLs에 이 주소를 넣어야 합니다.
- 두 환경변수가 없으면 사이트 DB의 자체 계정(비밀번호 해시 저장, 메일 확인 없음)으로 동작합니다.
- 올린 사진·동영상은 `data/uploads/_members/<설정 번호>/`에 저장하며 저장소에는 올라가지 않습니다(`SSG_UPLOAD_DIR`로 변경).

## 동 단위 상권 분석 보고서

- 화면: `/report?dong=<행정동 코드>&industry=<업종 코드>`. 업종 코드는 대(2자리)·중(4자리)·소(6자리)분류 모두 가능. 예: `/report?dong=12210545&industry=I21201`
- 들어가는 길: 랜딩 무료 신청에서 '관심 동'을 고르면 신청 직후 화면에 보고서 버튼이 나오고, 상권분석 화면에서 구와 업종을 고르면 행정동 선택 상자가 나옵니다.
- 요약(1쪽, `&tier=free`)은 **누구나** 봅니다. 랜딩의 '우리 동네 요약 바로 보기'에서 동·업종을 고르면 열립니다.
- 리드마그넷: 상세본(5쪽 안팎)은 **무료 신청을 마친 사람**이 봅니다. 신청할 때 만든 열람 키를 쿠키 `ssg_lead`(30일)로 확인하고, 주소에 `&key=<열람 키>`를 붙여도 됩니다(메일·문자로 보낼 링크용). 신청 전에 상세본 주소로 오면 요약이 나오고, 요약에서 고른 동·업종이 채워진 신청 폼으로 이어집니다(`app/access.py`). 점검용으로 `SSG_UNLOCK_ALL=1`을 주면 신청 없이도 열립니다.
- 랜딩의 예시 숫자는 `config.REPORT_SAMPLE`(동구 동명동, 카페)을 실제 자료로 계산한 값입니다.
- PDF: `/report.pdf?...`. 서버 PC의 Chrome이나 Edge로 변환합니다(경로를 못 찾으면 `SSG_CHROME`에 실행 파일 경로). 없으면 화면의 '인쇄 · PDF로 저장' 버튼으로 대신합니다.
- 계산은 `app/report.py`, 화면은 `app/templates/report.html`, 기준값은 `app/config.py`의 `REPORT_*`(2026-11-27 초안, 검증 전)입니다.
- 자료: `stores`와 새 테이블 `store_road`(도로명), `dong_population`(행정동 주민등록 인구, `data/dong_population.csv`, 2026-10). **코드를 받은 뒤 `python -m app.loader`를 한 번 다시 실행해야** 두 테이블이 채워집니다.
- 매출·유동인구·개폐업 추이는 들어 있지 않습니다. `leads`에 열 3개(`adong_code`, `adong_name`, `access_token`)가 늘었습니다. 기존 DB에는 서버를 켤 때 자동으로 붙습니다(`db.init_db`).

## 촬영 가이드 (트렌드 랭킹의 '이걸로 만들기')

- 화면: `/guide/<영상 번호>`, 데이터: `data/guides/<영상 ID>.json`(영상별)과 `_common.json`(공통 원칙·설정·편집 규칙)
- 고친 뒤 `python -m app.guides`로 검사(편집 구간 연결, 원본 길이, 자막 안전 영역)
- 편집 에이전트는 각 파일의 `edit`(컷 순서·자막 스타일·소리)와 `shots`를 읽습니다.

## 폰 촬영 화면 (안드로이드, 현재 4위 영상만)

1. 폰: 설정 → 휴대전화 정보 → 소프트웨어 정보 → 빌드번호 7번 누르기 → 개발자 옵션 → USB 디버깅 켜기
2. USB로 PC와 연결하고 폰의 'USB 디버깅 허용' 누르기
3. PC 크롬: `chrome://inspect/#devices` → Port forwarding → Port `8000`, 주소 `localhost:8000` → Enable port forwarding 체크 (이 탭은 열어 두기)
4. 폰 크롬: `http://localhost:8000/shoot/1` → 카메라·마이크 허용
5. 원본은 PC의 `data/uploads/<영상 ID>/<회차>/`에 저장되고, `manifest.json`이 편집 에이전트의 입력입니다.

실루엣 위치는 `data/overlays/<영상 ID>.json`, 선 그림은 `app/static/shoot_shapes.js`에서 고칩니다.

### USB 없이 접속 (인터넷 임시 주소 + 암호)

- `python scripts/phone_server.py`를 켜 두면 PC의 `http://127.0.0.1:8000/guide/1`에 새 QR과 접속 암호가 나옵니다. 끄면(Ctrl+C) 바깥 접속이 닫힙니다.
- 바깥에 열리는 것은 촬영 화면·가이드·원본 업로드뿐이고(`app/phone.py`) 모두 암호가 필요합니다. 본 웹사이트는 이 PC에서만 열립니다.
- 암호는 `data/phone_password.txt`(지우면 새로 생성) 또는 환경변수 `SSG_PHONE_PASSWORD`. 주소는 켤 때마다 바뀝니다.

- 컷별 가이드 영상: `python scripts/build_previews.py <영상 ID>` → `data/previews/`. 가이드나 실루엣을 고치면 다시 만듭니다.

## 업로드 뒤 자동 초안

- 폰에서 모든 컷이 올라오면 PC가 가이드의 `edit.timeline`대로 1080×1920 초안을 만듭니다(15초 영상, 4K 원본 기준 약 1분). 폰 마무리 화면과 PC의 `http://127.0.0.1:8000/results`에서 재생·저장합니다.
- 결과: `data/edits/<영상 ID>/<회차>/draft/`(`final.mp4`, `edl.json`, `status.json`, `render.log`). 편집 에이전트의 `data/edits/<영상 ID>/<회차>/final.mp4`가 있으면 화면은 그것을 먼저 보여 줍니다.
- 초안은 화면 내용을 보지 않습니다. 컷 지점 고르기, 확대 중심, 가림은 편집 에이전트가 합니다. 원본 소리는 가이드에 `"draft_sound": "live"`가 있는 영상만 넣습니다.
- 가이드를 고친 뒤 같은 원본으로 다시 만들려면 `draft` 폴더를 지우고 `/results`에서 만듭니다.
- 렌더러는 Windows 글꼴을 쓰므로 Windows에서만 동작하고, ffmpeg가 PATH에 있어야 합니다.

## 기준 가게(페르소나)

- 목록: `data/stores/stores.json`. 랭킹 화면의 "우리 가게용으로 바꾸면" 상자나 가이드 화면 위에서 고릅니다(`?store=<id>`).
- `gukbap`(청년국밥) 자료는 `data/guides·overlays·previews`, 그 밖의 가게는 `data/stores/<id>/` 아래 `guides·overlays·previews`와 `shop_versions.json`.
- 폰 촬영 화면·애니메이션: 청년국밥은 4위, 금남로4가 옷가게는 1위. 새 장면은 `scripts/preview_scene.js`에 만들고 `python scripts/build_previews.py <영상 ID> --store=<id>`.

## 화면 저장본

서버를 켠 상태에서 `python scripts/export_html.py`를 실행하면 `HTML\저장본_<날짜>\`에 더블클릭으로 열리는 화면 묶음이 만들어집니다. 시작 파일은 `index.html`입니다.

# 카드뉴스 자동 제작 + 사이트 승인

사진과 가게 사실을 넣으면 사진 분류·장 구성·문구 쓰기를 **AI API(Claude)** 또는 **코딩 에이전트(바이브 코딩)** 가 하고,
코드가 사실을 검사해 카드(1080×1350)로 그린다. 디자인은 시안 E(`style_e.py`).
**게시 전에 사이트에 로그인한 사장님 또는 팀 담당자가 카드를 확인하고 승인한다. 카드 그림에는 승인 상태를 적지 않는다.**

## 준비
1. `pip install anthropic pillow` (AI API 방식을 쓸 때 `ANTHROPIC_API_KEY` 환경변수. 키는 코드·파일에 쓰지 않는다)
2. 작업 폴더 `data/cardnews/c<마케팅 번호>/` 에 `input.json` 작성(저장소에는 올라가지 않는 폴더): `store_name`, `facts`(사실 목록, 각 id·text·source), `photos`(id·path·선택 hint/caption), `fixed`(주소·전화·영업시간·시작 연도·추가 항목), `handle`, `credits`
   - 예시 입력: `samples/` 의 응답 파일과 같은 형식. 마케팅 번호는 사이트의 `/app/c/<번호>/…` 의 번호.
3. 팀 담당자 지정(승인 권한): 환경변수 `SSG_STAFF_MEMBER_IDS`(회원 번호, 쉼표로 구분). Supabase 이메일 확인을 쓰는 경우 `SSG_STAFF_EMAILS`(이메일)도 가능.

## 순서 (`웹사이트` 폴더에서 실행)
```
python -m app.cardnews plan    data/cardnews/c12        # API를 부르지 않고 예상 비용만 확인
python -m app.cardnews draft   data/cardnews/c12        # AI 1회 호출 -> copy.json, review.html(문구와 근거)
python -m app.cardnews check   data/cardnews/c12        # copy.json을 고친 뒤 사실 검사 다시 실행
python -m app.cardnews render  data/cardnews/c12        # 차단 문제가 없으면 카드로 그림 -> out/01.png...
```
시험용: `draft --mock app/cardnews/samples/mock_good.json` (API를 부르지 않고 녹화한 응답 사용)

## 승인 (사이트에서만)
- 주소: `/app/cards`(목록), `/app/c/<번호>/cards`(확인·승인). 사이트에 로그인해야 한다. 내 페이지(`/app`)에도 바로가기가 있다.
- **승인할 수 있는 사람: 그 가게의 주인(마케팅 설정을 만든 회원)과 팀 담당자.** 다른 회원은 볼 수도 없다.
- **승인한 사람은 로그인 정보로 자동 기록**된다(이름·회원 번호·역할·시각, `approval.json`). 이름을 따로 입력하지 않는다.
- **승인 뒤에 문구·사진·주소가 바뀌면 승인이 무효가 되어 다시 승인해야 한다.**
- 사실 검사에서 '차단' 문제가 있으면 승인할 수 없고 카드도 만들어지지 않는다. 승인 취소도 같은 화면에서 한다.
- 명령줄에는 승인 기능이 없다(누가 실행했는지 알 수 없기 때문).

## 바이브 코딩으로 하기 (API 키 없이)
같은 도구를 코딩 에이전트(Claude Code 등)가 AI 단계를 대신하는 방식으로도 쓸 수 있다. 에이전트 정의는 `.claude/agents/카드뉴스-제작.md`.
```
python -m app.cardnews brief   data/cardnews/c12                    # 작업 안내서 brief.md + 사진 목록판 photo_sheet.png
(에이전트가 brief.md를 읽고, photo_sheet.png를 보고, response.json을 씀)
python -m app.cardnews draft   data/cardnews/c12 --from response.json   # 형식·사실 검사 후 copy.json (API 호출 없음)
python -m app.cardnews check / render                                 # 이후는 같음. 승인은 사이트에서
```
응답 형식이 틀리면 어디가 틀렸는지 알려 주고 멈춘다. 검수 화면에 초안을 누가 썼는지(API/코딩 에이전트) 표시된다.

## 지키는 규칙 (코드가 강제)
**1. 사실 제한** (`facts.py`)
- 모든 문구에 근거 사실 번호(`fact_ids`)가 있어야 한다. 없거나 없는 번호면 차단.
- 문구 속 숫자(연도·가격·시간 등)가 인용한 사실에 없으면 차단.
- 최고·1위·유일·유명·인증 같은 단정 표현은 인용한 사실에 같은 말이 있을 때만 허용.
- 주소·전화·영업시간은 AI가 쓰지 못한다. 코드가 `fixed` 값 그대로 채운다.
- 글자 수 상한 초과 차단. 인용한 사실과 거의 안 겹치는 문구는 경고.
- 사장님이 직접 넣는 문구는 `fact_ids: ["owner"]`로 표시하며 경고로 남는다.

**2. 사람 확인 = 사이트 승인** (`approval.py`, `routers/cards.py`)
- 위 '승인' 항목. 승인자는 로그인으로 자동 기록, 변경 시 무효.

**4. 비용·속도** (`ai.py`, `config.py`)
- 사진은 긴 변 768px로 줄여 보내고, 한 번에 12장까지만 받는다.
- 사진 전체를 묶어 호출 1번. 장마다 따로 부르지 않는다.
- 같은 입력이면 `ai_cache`의 저장된 결과를 쓴다(`--force`로만 다시 호출).
- 호출 전에 최악 비용을 계산해 상한(`CARDNEWS_MAX_COST_USD`, 기본 $0.50)을 넘으면 멈춘다(`--allow-cost`로 허용).
- 응답 길이 상한 4,000토큰. 호출 기록은 작업 폴더의 `usage_log.jsonl`.
- 자동 재시도와 AI 검수 호출은 하지 않는다.

## 모델 바꾸기
기본은 `claude-opus-5-5`. 더 싼 모델은 환경변수로: `CARDNEWS_MODEL=claude-sonnet-5-5` 또는 `claude-haiku-5-5`. 모델마다 결과 품질이 다르니 바꾸면 `review.html`로 확인한다.

## 새 형태의 카드뉴스를 만들 때
참고용 게시물(URL)의 글꼴·크기·위치·색·구도를 숫자로 분석하는 절차와 도구는 `콘텐츠/카드뉴스_템플릿/분석도구/README.md`에 있다. 분석한 값으로 `style_e.py`를 바꾸거나 `render.py`에 장 종류를 추가한다.

## 한계
- 실제 AI API 호출은 시험하지 못했다(키 없음). 호출 코드는 공식 SDK 문서 기준이고, 나머지 흐름은 녹화한 응답으로 시험했다.
- 사실 검사는 숫자·단정 표현·근거 번호를 기계적으로 막는다. 바꿔 쓰다 뜻이 달라진 문장은 모두 잡지 못한다. 승인하는 사람이 카드를 보고 확인한다.
- 카드 그림은 승인 전후가 같다. 승인 전에 파일을 내려받아 올리는 것은 도구가 막지 못하므로, 승인 화면의 상태를 확인하고 올린다.
- 카드를 그리는 데 이 컴퓨터의 Edge(`config.EDGE` 경로)를 쓴다. 다른 서버로 옮기면 그리는 방식을 바꿔야 한다.
- 사이트에서 올린 사진(`data/uploads/_members/…`)을 `input.json`으로 옮기는 부분은 아직 자동이 아니다. 지금은 사람이 `input.json`을 만든다.
- 승인 화면은 카드를 볼 때 내용이 바뀐 것을 발견하면 그 자리에서 다시 그린다(몇 초 걸림).

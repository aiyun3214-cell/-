# 재고 입력과 사진 읽기

로그인한 회원이 `/app/stock`에서 남은 재고를 적는다. **직접 입력이 기본**이고, 사진을 올리면 GPT가 읽어 표를 채운다.
사장님이 확인하고 고친 값만 저장한다.

## 켜는 법

1. OpenAI API 키를 환경변수에 넣는다. 키는 코드·파일·채팅에 쓰지 않는다. 본인 PowerShell에서:

       [Environment]::SetEnvironmentVariable('OPENAI_API_KEY', (Read-Host 'OpenAI API key'), 'User')

2. 터미널(VS Code)을 다시 열고 `웹사이트` 폴더에서 서버를 켠다.

키가 없으면 사진 읽기만 꺼지고 직접 입력은 그대로 쓸 수 있다.

## 명령으로 시험

    python -m app.stock plan 사진.jpg     # 호출 없이 예상 비용
    python -m app.stock read 사진.jpg     # GPT 호출(비용 발생)

## 설정 (환경변수)

| 이름 | 기본값 | 뜻 |
|---|---|---|
| `STOCK_MODEL` | `gpt-6-luna` | 모델. 바꾸면 `config.PRICES`에 가격을 더해야 한다 |
| `STOCK_EFFORT` | `low` | 추론 강도 |
| `STOCK_MAX_COST_USD` | `0.02` | 호출 1회 최악 예상 비용 상한 |
| `STOCK_DAILY_LIMIT` | `20` | 회원 1명의 하루 사진 읽기 횟수 |
| `STOCK_DAILY_TOTAL` | `200` | 사이트 전체의 하루 횟수 |

## 지키는 것

- 사진은 서버에 저장하지 않는다. 긴 변 1536px로 줄이고 촬영 정보를 지운 사본을 보낸 뒤 버린다.
- 사진은 OpenAI로 전송된다. 요청에는 `store: false`를 넣는다.
- 긴 숫자(전화번호·카드번호 모양)는 결과에서 지운다.
- 진열대 실물 사진의 수량은 모두 "확인 필요"로 표시한다.
- 사진을 읽은 횟수와 토큰·예상 비용을 `stock_reads` 표에 남긴다.

## 아직 시험하지 않은 것

- 실제 API 호출과 사진 종류별 정확도. 한글 사진은 OpenAI 안내에서도 정확도가 낮을 수 있다고 한다.
- 사진 토큰 수는 어림값이다(`config.PATCH_MULTIPLIER`).
- 저장 위치는 사이트 DB(SQLite)다. 팀 Supabase DB에는 표를 만들지 않았다.

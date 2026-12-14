# 웹사이트(FastAPI)와 Supabase DB 연결 가이드

- 대상: 웹사이트(`웹사이트/` 폴더, 저장소 `main`의 `app/models.py`, `app/db.py` 등)와 이 프로젝트의 Supabase DB
- 상태(2026-12-03): **연결 준비 완료(필요한 표 18개가 모두 DB에 있음), 연결은 아직 안 함.** 웹사이트 코드는 고치지 않았고, 아래 순서대로 환경변수만 바꾸면 연결됩니다.
- 쓰는 사람: 웹사이트를 돌리는 담당자. DB 비밀번호가 필요하므로 본인 PC에서만 설정합니다.

## 1. 확인한 것 (실제 DB와 웹사이트 모델 비교)

웹사이트 모델의 표 18개를 DB와 컬럼 단위로 비교했습니다(칸 이름, 글자 수, 필수 여부).

| 결과 | 표 |
|---|---|
| **그대로 호환 15개** | `stores`, `metric_store_grid`, `metric_grid`, `metric_competition`, `metric_comp_summary`, `metric_diversity`, `metric_lq`, `store_road`, `dong_population`, `data_meta`, `leads`, `content_requests`, `members`, `member_sessions`, `trend_videos` |
| **처음에는 DB에 없던 3개** | `content_payments`, `campaigns`, `campaign_files` → 2026-12-03에 SQL(`20261210_a`)로 만들어 지금은 18개 모두 있음 |

- DB에는 웹사이트가 모르는 칸이 더 있습니다(`members`의 요금제·내 가게 칸, `trend_videos`의 검수·조회수 칸 등). 모두 비워 둘 수 있거나 기본값이 있어서 웹사이트가 저장할 때 문제가 되지 않습니다.
- 웹사이트가 쓰지 않는 표(관리자 4개, 통계 5개, 자동화 5개 등)는 그대로 둡니다.

## 2. 연결하기 전에 할 일

1. **SQL 실행(완료)**: `supabase/migrations/20261210_a_restore_payments_and_campaigns.sql`을 2026-12-03에 실행했습니다(표 3개, 빈 표, RLS 켬). 다른 DB에 연결할 때만 다시 실행합니다.
   - 왜 미리 만드나: 웹사이트는 서버를 켤 때 없는 표를 스스로 만듭니다(`db.init_db`의 `create_all`). 그렇게 만들어진 표는 **RLS가 꺼져서** Supabase의 공개 키로 읽을 수 있게 됩니다. 미리 RLS를 켠 채로 만들어 두면 이 일이 생기지 않습니다.
2. **`psycopg2-binary` 설치**: 웹사이트 `requirements.txt`에는 PostgreSQL 드라이버가 없습니다. `pip install psycopg2-binary`를 합니다(저장소의 `requirements.txt`에도 한 줄 추가를 권합니다).

## 3. 연결하기

웹사이트의 DB 주소는 환경변수 `SSG_DATABASE_URL`이고, 없으면 SQLite(`data/sosung.db`)를 씁니다(`app/config.py`).

1. Supabase 대시보드 → **Connect**(또는 Project Settings → Database) → **Connection string**에서 접속 주소를 복사합니다.
   - 내 PC 인터넷이 IPv6를 지원하지 않으면 직접 접속(`db.<프로젝트참조>.supabase.co`)이 안 될 수 있습니다. 그때는 **Session pooler** 주소(`aws-…pooler.supabase.com:5432`, 사용자 이름 `postgres.<프로젝트참조>`)를 씁니다.
2. 주소의 드라이버 부분을 `postgresql+psycopg2://`로 바꿉니다.
   ```
   postgresql+psycopg2://postgres:<DB 비밀번호>@<호스트>:5432/postgres
   ```
   `<DB 비밀번호>`는 프로젝트를 만들 때 정한 **데이터베이스 비밀번호**입니다(Supabase의 secret 키와 다릅니다). 잊었으면 Database 설정에서 재설정할 수 있습니다.
3. 웹사이트 폴더에서 환경변수를 주고 서버를 켭니다(PowerShell 예).
   ```
   $env:SSG_DATABASE_URL = "postgresql+psycopg2://postgres:<비밀번호>@<호스트>:5432/postgres"
   python -m uvicorn app.main:app --port 8000
   ```
   비밀번호가 들어간 주소는 **채팅, 문서, 코드, 저장소에 붙이지 마세요.** `.env` 파일을 쓸 때도 저장소에 올라가지 않게 합니다.
4. 접속 점검(읽기 전용): `tools/check_web_db.py`(아래 5절)로 연결과 표·칸이 맞는지 먼저 확인할 수 있습니다.

## 4. 연결한 뒤 알아 둘 것

- **`python -m app.loader`는 Supabase에 대고 함부로 돌리지 마세요.** 이 명령은 분석용 표 10개(`stores`, `metric_*`, `store_road`, `dong_population`, `data_meta`)를 **지우고 CSV로 다시 채웁니다.** 지금 DB에는 이미 같은 값이 들어 있고(점포 76,445곳, 지표 6개 표), 상가 API로 매달 갱신하는 n8n 워크플로가 따로 있습니다. 로더는 CSV 파일이 있는 PC에서 필요할 때만, DB를 바꿔도 되는지 확인한 뒤 돌립니다.
- **회원 인증(Supabase Auth)**: 웹사이트의 `SSG_SUPABASE_URL`, `SSG_SUPABASE_KEY`는 가입·비밀번호 확인용이며 DB 접속 주소와 별개입니다. DB 접속 비밀번호나 secret 키를 `SSG_SUPABASE_KEY`에 넣지 마세요(공개용 anon/publishable 키만).
- **RLS**: 웹사이트 서버는 DB 계정으로 직접 접속하므로 RLS의 영향을 받지 않습니다. 브라우저에서 Supabase로 직접 읽게 만들 때만 정책이 필요합니다.
- **SQLite의 기존 데이터**: 웹사이트를 시험하며 SQLite에 쌓인 회원·신청 데이터는 자동으로 옮겨지지 않습니다. 필요하면 따로 옮겨야 합니다(지금 Supabase의 `members`, `leads`, `content_requests`는 모두 0행).
- **연결 전 확인**: 표는 31개입니다(2026-12-03 SQL 실행 확인, 설계서·명세서·ERD도 31개 기준).

## 5. 접속 점검 도구

`tools/check_web_db.py`: `SSG_DATABASE_URL`로 접속해 (1) 연결, (2) 웹사이트 모델의 표 18개가 있는지, (3) 모델의 칸이 DB에 있는지를 **읽기만** 해서 보여 줍니다. 값은 출력하지 않습니다.

```
pip install sqlalchemy psycopg2-binary
python tools/check_web_db.py <웹사이트 폴더 경로>
```

(이 도구는 연결 비밀번호를 모르는 환경에서 만들어서, **실제 접속으로는 아직 시험하지 못했습니다.** 처음 돌릴 때 오류가 나면 알려 주세요.)

## 6. 문제가 생기면

| 증상 | 확인할 것 |
|---|---|
| `could not translate host name` / 연결 시간 초과 | 인터넷이 IPv6를 지원하지 않을 수 있음 → Session pooler 주소 사용 |
| `password authentication failed` | DB 비밀번호 확인(secret 키가 아님). 비밀번호에 `@`, `/` 등이 있으면 주소에서 `%40`처럼 바꿔 써야 함 |
| `No module named psycopg2` | `pip install psycopg2-binary` |
| 표가 새로 생김(`content_payments` 등) | 2절의 SQL을 먼저 실행하지 않았기 때문. 생겼다면 `alter table public.<표> enable row level security;`로 RLS를 켬 |
| 로더가 너무 오래 걸림 | 76,445행을 원격 DB에 넣는 작업이라 오래 걸림. 4절 참고(보통은 돌릴 필요 없음) |

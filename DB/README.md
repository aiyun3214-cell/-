# DB — Supabase 데이터베이스와 적재·점검 도구

소성공인(지역산업연계 데이터 분석 서비스)이 쓰는 **Supabase(PostgreSQL) 한 곳**의 표 구조(SQL), 데이터를 넣는 스크립트, 설계 문서, 점검 도구입니다. 웹사이트(`../웹사이트`)와 같은 DB를 쓰도록 합쳤고, 표 구조는 웹사이트의 `models.py`를 기준으로 했습니다.

- 상태(2026-12-03): 표 31개, 컬럼 316개. 광주 5개 구·행정동 96개. 점포 76,445개와 상권 지표는 상가(상권)정보 API로도 받아 비교·갱신할 수 있고, 보고서·SNS·영상 트렌드는 n8n 자동화가 채웁니다.
- **웹사이트는 아직 이 DB에 연결하지 않았습니다**(웹사이트 `SSG_DATABASE_URL`은 기본이 SQLite).
- 처음 읽을 문서: [docs/DB_구조와_설계근거.md](docs/DB_구조와_설계근거.md)(쉬운 요약), 전체 컬럼 명세는 [docs/DB설계서.md](docs/DB설계서.md).

## 폴더 지도

| 폴더·파일 | 내용 |
|---|---|
| `supabase/migrations/` | 표를 만드는 SQL. Supabase 대시보드 > SQL Editor에 붙여 넣어 실행(아래 표) |
| `data/` | 적재·계산·연결 확인 스크립트(`load_to_supabase.py`, `compute_metrics.py`, `load_business_stats.py`, `check_connection.py`) |
| `tools/` | 문서 생성 도구(`build_design_docs.py`, `build_deliverables.py`), **표 점검(`check_tables.py`)** 등 |
| `docs/` | DB 설계서(md·html), 근거 문서, DB 통합 계획, 이전 버전 |
| `산출문서/`, `산출문서양식/` | 제출용 hwpx(테이블 명세서, 요구사항 분석서, 데이터 명세서)와 양식 |
| `n8n/` | n8n 워크플로 5개(상가 API·지표 갱신, 연령별 인구, 상권분석보고서, SNS 게시글 참고자료, 쇼츠·릴스 트렌드)와 사용법([n8n/README_자동화.md](n8n/README_자동화.md)) |
| `제출자료/` | 보낼 자료: 산출문서 hwpx 3종(테이블 명세서·요구사항 분석서·데이터 명세서)과 ERD 그림 6장(png·svg) |
| `.claude/agents/` | 이 폴더에서 Claude Code로 일할 때 쓰는 에이전트: `agent-db-manager`, `doc-producer`, `db-table-checker`(읽기 전용 표 점검) |

## 처음 쓰는 법

1. `.env.example`을 `.env`로 복사해 값을 채웁니다. **`.env`는 저장소에 올리지 않습니다.** `SUPABASE_URL`은 `https://프로젝트참조.supabase.co`까지만 적습니다.
2. 파이썬 환경: `python -m venv .venv` → `.venv\Scripts\pip install -r requirements.txt`
3. 연결 확인(읽기 전용): `.venv\Scripts\python.exe -I data\check_connection.py`
4. 표 점검(읽기 전용, 설계·문서와 DB가 같은지): `.venv\Scripts\python.exe -I -X utf8 tools\check_tables.py`

## SQL 실행 순서와 상태

팀 DB에는 아래가 **이미 실행되어 있습니다. 다시 실행하지 마세요**(여러 번 실행해도 안전하게 썼지만, 삭제 SQL은 표가 비어 있을 때만 지우도록 막아 두었을 뿐입니다).

| 파일 | 하는 일 | 상태 |
|---|---|---|
| `20261126_create_shortform_videos.sql` | 숏폼 원자료 표(이후 삭제됨) | 실행함 → 삭제됨 |
| `20261203_a_retire_old_tables.sql` | 옛 설계 표 8개 삭제 | 실행함 |
| `20261203_b_create_web_app_tables.sql` | 웹사이트 표 18개(`models.py` 그대로) | 실행함 |
| `20261203_c_create_dong_population_age.sql` | 연령별 인구 표 | 실행함 |
| `20261204_a_member_plan_and_links.sql` | 회원 요금제·내 가게 칸, `member_id` 칸 | 실행함 |
| `20261204_b_create_dong_floating_population.sql` | 유동인구 표 | 실행함 |
| `20261205_a_create_business_and_closure_stats.sql` | 사업체·종사자, 폐업자 표 | 실행함 |
| `20261206_a_remove_empty_tables.sql` | 비어 있던 표 6개 삭제 | 실행함 |
| `20261207_a_create_admin_tables.sql` | 관리자 표 4개, 트렌드 영상 검수 칸 | 실행함 |
| `20261208_a_restore_leads_and_content_requests.sql` | 신청 표 2개(`leads`, `content_requests`) 복구 | 실행함 |
| `20261209_a_create_automation_tables.sql` | 자동 수집·분석 표 5개(`analysis_reports`, `sns_keyword_stats`, `sns_trend_posts`, `content_references`, `video_trend_reports`), `trend_videos`에 조회수·좋아요·댓글·길이·올린 일시·검색어·수집 기간 칸 7개 | 실행함 |
| `20261210_a_restore_payments_and_campaigns.sql` | 결제·마케팅 표 3개(`content_payments`, `campaigns`, `campaign_files`) 복구(웹사이트 연결 준비, RLS 켬) | 실행함 |
| `20261125_*`, `20261202_*` | 옛 설계·보류한 SQL | **실행하지 않음**(대체됨) |

## 데이터를 넣는 스크립트

모두 **기본은 검사만(dry-run)** 이고, 값을 쓰려면 `--apply`를 붙입니다. 키는 `.env`에서만 읽고 출력하지 않습니다.

| 스크립트 | 넣는 표 |
|---|---|
| `data/load_to_supabase.py` | `stores`, `store_road`, `dong_population`, `dong_population_age`, `dong_floating_population`, `trend_videos`, `data_meta` |
| `data/compute_metrics.py` | `metric_*` 6개(`stores`에서 계산, numpy로 따로 구현한 값과 일치함을 확인) |
| `data/load_business_stats.py` | `dong_business_stats`, `gu_closure_stats` |

입력 파일은 이 PC에만 있던 경로를 기본값으로 씁니다. 다른 PC에서는 환경변수로 바꿉니다.

| 환경변수 | 뜻 |
|---|---|
| `SSG_STORE_CSV` | 상가(상권)정보 전남광주 CSV 파일 경로 |
| `SSG_ANALYSIS_DIR` | 상가정보 원본과 팀 분석 결과(대조용)가 있는 폴더 |
| `SSG_WEB_REPO` | 웹사이트 저장소 복사본(인구 CSV, 트렌드 영상 JSON을 읽음). 없으면 이 폴더의 부모 폴더(`../웹사이트/data/`)에서 읽음 |

## 올리지 않은 파일 (필요하면 직접 받으세요)

| 파일 | 이유 |
|---|---|
| `.env` | 키가 들어 있음 |
| `data/숏폼_최근2주_원자료.xlsx` | 이메일 형태 문자열이 섞여 있고 이용 조건 미정 |
| `data/광주_동별_유동인구.xlsx` | 소상공인365 빅데이터에서 받은 파일. 저장·재배포 조건 미확인 |
| `data/산업별*_사업체수_및_종사자수_*.csv`, `data/9.8.16__폐업자_현황_*.csv` | KOSIS에서 받은 파일. 이용 조건 미확인 |
| `_archive_sqlite/`, `발표자료/` | 옛 SQLite 시안, 발표용 데이터 묶음 |

## 알아두세요

- **지웠다가 다시 만든 표**: 2026-12-02에 비어 있던 표 6개를 지웠고, 웹사이트 연결 준비를 위해 2026-12-03에 5개(`leads`, `content_requests`, `content_payments`, `campaigns`, `campaign_files`)를 다시 만들었습니다(모두 비어 있음, RLS 켬). `shortform_videos`만 지운 채입니다. 웹사이트 연결 방법은 [docs/웹사이트_DB연결_가이드.md](docs/웹사이트_DB연결_가이드.md).
- **n8n 자동화**(`n8n/README_자동화.md`): 워크플로 JSON에는 키와 프로젝트 주소가 없습니다(주소는 `여기에_프로젝트참조` 자리표시). 키는 n8n 인증 정보에만 넣습니다. 소상공인365 유동인구는 API로 받을 수 없어 파일 적재입니다. 인스타그램은 릴스 전용 API가 없어 영상 게시물만, 유튜브는 일일 검색 한도(쿼터)가 있습니다. OpenAI가 쓰는 글(보고서 해설·참고자료·트렌드 분석)은 통계에 없는 숫자가 있으면 버립니다.
- **개인 이름 상호**: CSV로 넣은 `stores.name`에는 개인 이름이 들어간 상호가 있습니다(상가 API는 `***`로 가려 줌). 서비스를 공개하기 전에 가릴지 정해야 합니다.
- **관리자 표 4개**(`admin_users`, `admin_audit_log`, `access_grants`, `content_request_events`)와 `trend_videos`의 검수 칸은 기획서 F07을 바탕으로 만들었지만 **아직 쓰이지 않습니다.** 팀의 관리자 화면(`feature/admin-page` 브랜치)은 공유 비밀번호 쿠키로 로그인하고 `leads`·`content_requests`만 읽습니다. 사람별 권한·작업 기록을 남기려면 그 화면과 맞춰야 합니다.
- **자료의 한계**: 상가정보는 2026-09 한 시점뿐이고, 폐업자는 구 단위·연 단위·전 업종 합계라 **폐업률이 아닙니다.** 유동인구는 한 달치이며 단위가 불명확합니다. 자세한 내용은 [docs/DB_구조와_설계근거.md](docs/DB_구조와_설계근거.md) 7절.
- **RLS(행 단위 보안)**: 모든 표에 켜는 SQL을 썼지만 DB에서 실제로 켜져 있는지는 아직 직접 확인하지 못했습니다. Supabase SQL Editor에서 `select tablename, rowsecurity from pg_tables where schemaname='public' order by 1;`로 확인하세요(모두 `true`여야 함).
- **키**: `service_role`(secret) 키는 내 컴퓨터·서버 스크립트 전용입니다. 브라우저·프런트엔드 코드, 채팅, 문서, 커밋에 넣지 않습니다.

"""DB 설계서(docs/DB설계서.md, docs/DB설계서.html)를 만든다.

테이블·컬럼 설명은 tools/design_content.py, 컬럼 이름·개수는 supabase/migrations/*.sql 에서 읽는다.
옛 문서(docs/_이전버전/)에서 결정 기록과 변경 이력의 지난 줄을 가져와 새 줄을 덧붙인다(여러 번 실행해도 같은 결과).

실행:  .venv\\Scripts\\python.exe -I tools\\build_design_docs.py
"""
from __future__ import annotations

import html
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import design_content as D  # noqa: E402
import schema_spec as S  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
OLD_MD = DOCS / "_이전버전" / "DB설계서_v0.6_20261203.md"
OLD_HTML = DOCS / "_이전버전" / "DB설계서_v0.6_20261203.html"
OUT_MD = DOCS / "DB설계서.md"
OUT_HTML = DOCS / "DB설계서.html"

VERSION, DATE = "v1.8", "2026-12-03"
N = len(D.ORDER)
REMOVED = "`shortform_videos`"   # 2026-12-02 비어 있어 지운 표   # 설계서에 담긴 테이블 수(SQL 파일에서 읽은 표와 일치하는지 specs()가 확인)
TODAY_STATUS = "Supabase에 생성됨 (2026-12-02)"
# 2026-12-02 읽기 전용 점검(PostgREST count)으로 센 행 수. 적재하면 이 값을 고쳐 다시 만든다.
ROWS = {"stores": 76445, "store_road": 76445, "dong_population": 96, "dong_population_age": 96, "dong_floating_population": 96, "data_meta": 5, "trend_videos": 156,
        "metric_store_grid": 76445, "metric_grid": 2620, "metric_competition": 24639, "metric_comp_summary": 1350, "metric_diversity": 96, "metric_lq": 70,
        "dong_business_stats": 8438, "gu_closure_stats": 15,
        "analysis_reports": 1266, "sns_keyword_stats": 0, "sns_trend_posts": 0, "content_references": 0, "video_trend_reports": 1}
STATUS_OVERRIDE = {
    "members": "Supabase에 생성됨, 새 칸 8개 추가됨. 비어 있지만 요청으로 유지 (2026-12-02)",
    "member_sessions": "Supabase에 생성됨. 비어 있고 `members`와 함께 유지 (2026-12-02)",
    "trend_videos": "Supabase에 생성됨. 관리자 검수 칸 4개 추가됨 (2026-12-03)",
    "leads": "Supabase에 다시 생성됨. 비어 있음 (2026-12-03)",
    "content_requests": "Supabase에 다시 생성됨. 비어 있음 (2026-12-03)",
    "admin_users": "Supabase에 생성됨. 비어 있음 (2026-12-03)",
    "admin_audit_log": "Supabase에 생성됨. 비어 있음 (2026-12-03)",
    "access_grants": "Supabase에 생성됨. 비어 있음 (2026-12-03)",
    "content_request_events": "Supabase에 생성됨. 비어 있음 (2026-12-03)",
}


def rows_label(n: str) -> str:
    return f"{ROWS.get(n, 0):,}" + ("" if n in ROWS else "")


def status_label(n: str) -> str:
    return STATUS_OVERRIDE.get(n, TODAY_STATUS)

# ─────────────────────────── 새로 쓰는 내용 ───────────────────────────
NEW_DECISIONS = [  # (상태, 결정, 이유, 근거)
    ("확정", "DB를 Supabase 한 곳으로 합친다. 웹사이트(FastAPI)의 테이블 구조를 기준으로 한다",
     "DB가 SQLite(웹사이트), 이 프로젝트 Supabase, 별도 Supabase로 흩어져 있었다. 웹사이트가 이미 동작하고 DB 주소 환경변수 하나로 Postgres를 쓸 수 있으며 로그인도 Supabase Auth를 쓴다", "사용자 결정(추천안 수락)"),
    ("확정", "웹사이트 테이블 18개를 `models.py` 그대로 만들고, 겹치거나 쓰이지 않던 옛 테이블 8개를 지운다. `shortform_videos`는 남긴다",
     "옛 테이블 9개가 모두 비어 있어 데이터를 잃지 않는다. 지우는 SQL은 행이 하나라도 있으면 멈추도록 만들었다. 사용자가 SQL Editor에서 실행하고 19개 테이블·컬럼 수 일치를 확인함", "사용자 실행, 2026-12-02 확인"),
    ("제안", "옛 설계의 `trend_formats`→`trend_videos`, `inquiries`→`leads`, `reel_projects`·`reel_cuts`·`reel_versions`→`content_requests`·`campaigns`로 대체한다",
     "웹사이트가 같은 역할을 이미 하고 있다. 콘티 컷·버전 이력은 웹사이트에 테이블이 없어 필요해지면 다시 설계한다. (`leads` 등은 2026-12-02 아래 결정으로 비어 있어 지움)", ""),
    ("제안", "상권분석 보고서는 웹사이트가 상가정보로 실시간 계산한다. 보고서를 저장하는 테이블은 지금 만들지 않는다 (`reports`, `trade_area_analysis` SQL은 보류)",
     "웹사이트에 동 단위 보고서(요약·상세, PDF)가 이미 있다. 저장된 보고서 이력이 필요해지면 그때 설계한다", ""),
    ("재검토", "유동인구는 소상공인365 API로 받아 보고서에 더하고, n8n으로 자동화한다 (API 명세 확인 후 테이블 설계)",
     "API 호출 방법을 확인하지 못했고 n8n은 보류했다. 아래 \"월 파일로 시작\" 결정으로 바뀜", "사용자 요청 → 아래 결정으로 대체"),
    ("제안", "테이블 사이의 외래키(FK) 제약은 지금 만들지 않는다 (웹사이트 구조 그대로)",
     "웹사이트가 적재 때 테이블을 통째로 지우고 다시 넣는 방식이라 FK가 있으면 순서 문제가 생긴다. 대신 앱 코드가 정합성을 지켜야 한다. 안정된 뒤 서비스 데이터(회원·신청·결제)에만 추가를 검토한다", ""),
    ("제안", "네이버 키워드 수집(8절의 옛 계획)은 접는다. 트렌드는 숏폼 파일과 웹사이트의 트렌드 영상 목록으로 간다",
     "사용자가 숏폼 순위 데이터 파일로 방향을 바꿈. 네이버 조사 내용은 `_이전버전/`에 보관", ""),
    ("확정", "행정동 연령별 인구는 `dong_population_age`로 따로 둔다 (행안부 15097972, 10세 단위)",
     "웹사이트 loader가 `dong_population`을 통째로 교체하므로 지워지지 않는 별도 표가 필요하고, API에 세대수가 없다. 연령대 합이 총인구와 같도록 검사 제약을 걸었다", "사용자 실행, 2026-12-02 확인"),
    ("확정", "발표·보고서에 쓰는 6개 표를 먼저 적재한다: `stores`, `store_road`, `dong_population`, `data_meta`, `dong_population_age`, `trend_videos`",
     "상권분석 보고서가 읽는 표 위주. `metric_*` 6개는 웹사이트의 분석 코드(pandas)로 계산해야 해서 제외. 적재 후 점포 수·입지계수가 랜딩 시안의 숫자와 일치함을 확인", "사용자 승인(6개 모두 적재), 2026-12-02 적재"),
    ("확정", "`metric_*` 6개는 웹사이트 `analysis.py`와 같은 규칙으로 `stores`에서 직접 계산해 적재한다 (`data/compute_metrics.py`)",
     "이 환경에서는 pandas·scipy를 쓸 수 없어 웹사이트 loader를 돌릴 수 없다. 규칙(반경 300m 이웃 수, 250m 격자, 자연로그 엔트로피, 입지계수)을 표준 라이브러리로 옮기고, numpy로 따로 구현한 값과 비교해 이웃 수 24,639건 불일치 0·요약 차이 3e-14임을 확인했다. 팀 결과(`광주_상권지표.json`)와는 점포 수·다양성이 모두 맞고 경쟁 강도 일부(평균·비중 0.3%p 안팎)와 격자 수(2,620 대 팀 2,629)가 조금 다르다. 팀 스크립트가 없어 원인은 확인하지 못했다", "사용자 승인(2번 진행), 2026-12-02 적재"),
    ("제안", "유동인구는 API 대신 소상공인365 화면의 월 자료 파일로 시작하고 `dong_floating_population`에 저장한다",
     "API 호출 방법을 확인하지 못했다. 파일은 광주 96개 동 2026-09 한 달뿐이라 추이는 볼 수 없다. 이용 조건(저장·재가공·공개)은 서비스 공개 전에 확인해야 한다", "사용자가 파일 제공"),
    ("제안", "회원에 요금제(`plan`)·만료일·내 가게 칸을 더하고, `leads`·`content_requests`·`content_payments`에 `member_id`를 더한다",
     "랜딩 시안의 무료/유료와 내 가게 화면을 담고, 로그인한 회원의 신청·결제 내역을 조회하기 위해서다. 새 칸은 모두 비어도 되거나 기본값이 있어 웹사이트 코드를 고치지 않아도 돈다. 외래키는 만들지 않는다(위 결정과 같음). 이후 빈 표 6개를 지워서 `member_id`는 지워진 표의 칸과 함께 사라졌고, `members`의 새 칸만 남아 있다", "사용자 실행, 2026-12-02 확인"),
    ("확정", "n8n 자동화는 보류한다. 데이터는 스크립트(`data/load_to_supabase.py`)로 적재한다",
     "사용자가 n8n까지는 어렵다고 판단. 워크플로 초안은 `n8n/`에 있고 n8n에서 실행해 보지 않았다", "사용자 결정"),
    ("확정", "행정동 사업체·종사자(2020~2024)와 구별 폐업자(2023~2025)를 새 표 `dong_business_stats`, `gu_closure_stats`로 둔다 (`data/load_business_stats.py`)",
     "종사자수는 직장인구의 대용이고(상가 점포·유동인구와 순위상관 0.85), 연도별 값으로 추세를 볼 수 있다. 폐업 현황 공백도 구 단위로 메운다. 적재 전 검증: 동 합산 = 파일 합계 행, 폐업자 총계 = 법인 + 개인. 폐업자는 연 단위·구 단위·전 업종이라 폐업률이 아니다. 행정동 개편(진월동·중흥동 등)으로 동별 증감이 왜곡될 수 있어 `note`에 표시했다", "사용자 승인, 2026-12-02 적재"),
    ("확정", "비어 있는 표 6개(`shortform_videos`, `leads`, `content_requests`, `content_payments`, `campaigns`, `campaign_files`)를 DB에서 지운다. 회원(`members`, `member_sessions`)은 남긴다",
     "사용자 결정: 데이터를 넣을 수 있을 때 다시 추가한다. 지우는 SQL은 행이 하나라도 있으면 멈추도록 만들었다. 다시 만들 때는 4절의 안내대로 이전 SQL 파일을 실행한다. 웹사이트(FastAPI)를 이 DB에 연결하기 전에는 신청·결제·마케팅 표가 다시 필요하다", "사용자 실행, 2026-12-02 확인"),
    ("제안", "관리자 페이지용 표 4개(`admin_users`, `admin_audit_log`, `access_grants`, `content_request_events`)와 트렌드 영상 검수 칸 4개를 둔다",
     "기획서 F07(신청 목록, 열람 권한 부여, 콘텐츠 승인·게시 현황)과 위험 R7(결제 없이 관리자가 수동으로 권한 부여)을 담기 위해서다. 지금 웹사이트는 환경변수 토큰 하나로만 관리자를 구분해 누가 했는지 남지 않는다. 관리자는 회원 중 한 사람으로 보고 `admin_users.member_id`로 잇는다. 외래키는 만들지 않는다. 신청 표(`leads`, `content_requests`)는 지워 둔 상태라 관리자 페이지가 신청을 다루려면 먼저 다시 만들어야 한다", "사용자 실행, 2026-12-03 확인"),
    ("확정", "신청 표 2개(`leads`, `content_requests`)와 결제·마케팅 표 3개(`content_payments`, `campaigns`, `campaign_files`)를 다시 만든다(2026-12-03 실행함, 웹사이트 연결 준비). 숏폼 표는 지운 채로 둔다",
     "관리자 표(`access_grants`, `content_request_events`)가 이 두 표의 번호를 가리키므로 관리자 페이지를 쓰려면 필요하다. 구조는 `20261203_b`의 두 표와 같고 회원 연결 칸(`member_id`)을 처음부터 넣었다. 웹사이트(`models.py`)가 쓰는 칸은 그대로라서 코드를 고치지 않아도 된다. 비어 있다", "사용자 요청, 2026-12-03"),
]

QUESTIONS = [  # (분류, 제목, 설명)
    ("연결", "웹사이트를 Supabase에 연결하는 시점과 담당", "웹개발 담당이 `SSG_DATABASE_URL`을 바꾸고, DB 접속 주소(비밀번호 포함)를 안전하게 받아야 합니다. `python -m app.loader`는 분석 테이블 10개를 지우고 다시 넣으므로 공용 DB에서는 한 사람만 실행하는 규칙이 필요합니다."),
    ("회원", "무료/유료 정책과 회원 구조", "랜딩 시안은 무료/유료와 주간 사용 횟수로 나누고, 설계서 REQ-03은 \"요약은 누구나, 상세는 무료 신청자\"입니다. 어느 쪽이 서비스 정책인지 정해야 합니다. 요금제·내 가게 칸은 `members`에 SQL(`20261204_a`)로 더했고, 웹개발 담당이 `models.py`에 같은 칸을 더하고 값을 채워야 쓸 수 있습니다. 주간 사용 횟수는 신청 표(`content_requests`)를 세어서 계산할 수 있습니다."),
    ("회원", "로그인 없는 신청자와 회원을 잇는 방법", "신청자 표(`leads`)와 신청 표(`content_requests`)를 다시 만들어 `member_id` 칸이 있습니다. 로그인한 회원이 신청하면 이 칸을 채우고, 로그인 없이 신청하면 비워 둡니다. 결제 표(`content_payments`)는 지워 둔 상태라, 다시 만들 때 회원이 신청자 기록 없이 결제하는 경우를 어떻게 처리할지 정해야 합니다."),
    ("동의", "개인정보 수집·이용 동의 기록", "신청자 표(`leads`)에 연락처가 들어오지만 동의 시각을 남기는 칸이 없습니다. 웹개발 담당과 칸을 더할지 정해야 합니다."),
    ("유동인구", "유동인구 자료의 갱신 방법과 이용 조건", "지금 자료는 2026-09 한 달 파일입니다. 다음 달부터 어떻게 받을지(API 명세, 화면 내려받기), 월별 비교를 언제 시작할지, 소상공인365 자료의 저장·재가공·공개 허용 범위를 확인해야 합니다. 값이 통신사 추정치이고 업소수가 `stores`와 다르다는 점도 보고서에 밝혀야 합니다."),
    ("폐업", "폐업 자료의 단위와 랜딩 통계 출처", "구 단위 연간 폐업자 수(2023~2025)는 적재했습니다. 동·업종·월별 자료와 분모(영업 중 사업자 수)는 없어서 폐업률은 낼 수 없습니다. 랜딩의 폐업 통계(41,659곳, 27.2%)는 출처 원문을 확인하지 못했으니 공개 전에 확인하거나 이 자료로 바꿔야 합니다."),
    ("통계", "사업체·종사자·폐업자 자료의 보완과 이용 조건", "남구 2024년 사업체 자료가 없습니다(다시 받을 수 있으면 같은 스크립트로 반영). 행정동 개편(진월동 2021 신설, 중흥동 2024 통합, 건국동·양산동 경계 조정 의심)으로 동별 추세가 왜곡될 수 있어 개편이 없는 구간이나 구 단위로 써야 합니다. KOSIS 자료의 저장·재가공·공개 허용 범위는 확인하지 못했습니다."),
    ("인구", "행안부 연령별 인구와 `dong_population`의 역할", "총인구는 두 표에 모두 있습니다(`dong_population.population`, `dong_population_age.total`). 보고서가 어느 쪽을 쓸지 정하고, 갱신 시점이 어긋나지 않게 해야 합니다. 소상공인365 인구통계 API는 호출 정보를 받지 못해 비교하지 못했습니다."),
    ("트렌드", "숏폼 순위 점수 계산식과 틱톡 처리, 파일 이용 조건", "숏폼 원자료 표(`shortform_videos`)는 지워 둔 상태입니다. 다시 적재할 때 조회수 기준으로는 큰 채널이 독식하므로 구독자 대비 값을 같이 볼지, 틱톡 행의 로그인 계정 추천 경로에 대한 약관 확인, 원자료를 `trend_videos`로 올리는 방법을 정해야 합니다."),
    ("AI", "가게·신청 정보를 AI 서비스로 보낼 때의 범위와 동의", "보고서·글 생성에 어떤 정보를 어느 AI로 보낼지, 동의를 어떻게 받을지 정해야 합니다."),
    ("n8n", "n8n을 다시 할지, 한다면 어떤 방식으로", "지금은 보류입니다(워크플로 초안은 `n8n/`, 실행해 보지 않음). 하게 되면 클라우드(월 약 20~50유로, 실행 횟수 제한) 또는 직접 설치(서버 월 5~20달러, 관리 부담)를 고릅니다. 비용은 블로그 자료 기준이라 가격 페이지 확인이 필요합니다."),
    ("게시", "네이버 블로그 게시 방식의 약관·계정 위험", "공식 글쓰기 API가 종료되어(2020, 뉴스 보도) 웹사이트는 Chrome 로그인 자동화를 씁니다. 발행 직전에서 멈추는 반자동 방식을 유지할지 정해야 합니다."),
    ("결제", "실제 결제 방식", "결제 표(`content_payments`)는 테스트 결제 기록용으로 다시 만들었습니다(비어 있음). 실제 결제로 갈 때는 결제 대행사를 붙일지 먼저 정해야 구조가 정해집니다."),
    ("용량", "무료 요금제 DB 용량과 파일 저장 위치", "`stores`가 행이 많고, 사업체 표도 8,438행입니다. 업로드 파일 기능(마케팅 표 `campaigns`, `campaign_files`)은 파일을 서버 폴더에 두고 있어, 서버를 옮기거나 늘릴 때는 Storage로 할지 정해야 합니다. 용량 한도 확인이 필요합니다."),
    ("분기", "분기 비교를 언제 시작하는가", "상가정보는 2026-09 한 분기뿐이라 증감을 계산할 수 없습니다. 다음 갱신(2027-01 예정) 때 같은 구조로 쌓을지 정해야 합니다."),
    ("랜딩", "랜딩에 쓴 통계의 출처 원문 확인", "폐업 41,659곳, 27.2%, 21분. DB와 무관하지만 공개 전에 확인이 필요합니다."),
    ("관리자", "관리자 로그인 방식과 첫 관리자 등록", "관리자 표는 만들었지만 로그인 방식(환경변수 토큰 유지 / 회원 로그인으로 전환)은 웹개발 담당이 정해야 합니다. 신청 표(`leads`·`content_requests`)는 2026-12-03에 다시 만들었고, `members.plan`과 `access_grants`가 어긋나지 않게 앱이 함께 고쳐야 합니다. 첫 관리자(`admin_users`)는 직접 등록해야 합니다. 팀의 관리자 화면(`feature/admin-page` 브랜치, 아직 `main`에 합치지 않음)은 공유 비밀번호 쿠키 로그인이고 `leads`·`content_requests`만 쓰므로, 관리자 표 4개를 쓰려면 그 화면과 맞춰야 합니다."),
]

NEXT_TABLES = [  # (이름, 이유)
    ("shortform_videos", "숏폼 영상 원자료(541건 파일). 2026-12-02 비어 있어 지웠음. 이용 조건이 정해져 적재할 수 있을 때 `20261126_create_shortform_videos.sql`로 다시 만듦"),
    ("폐업 현황 (더 잘게 나눈 것)", "구 단위 연간 폐업자 수는 적재했음. 동·업종·월 단위 자료와 분모(영업 중 사업자 수)를 구하면 폐업률을 낼 수 있음(7절 \"폐업\")"),
    ("consents (가칭)", "개인정보 수집·이용 동의 기록. 연락처를 받는 신청자 표와 `members`에 필요(7절 \"동의\")"),
    ("music_tracks", "랜딩의 \"무료 음원만 사용\" 약속. 곡마다 라이선스와 출처를 기록. 편집 기능을 만들 때"),
    ("reports", "저장된 상권분석 보고서 이력과 n8n 생성 결과. 필요해지면 (보류한 SQL 참고)"),
    ("posts", "인스타그램·네이버 블로그 게시 이력. 신청 표(`content_requests`)에 `blog_post_url` 한 칸만 있음"),
    ("reel_cuts 등 콘티·버전 이력", "컷 단위 콘티와 수정본 이력. 웹사이트가 파일로만 관리 중이라 필요해지면 설계"),
    ("sns_posts, sns_comments", "SNS 게시글·댓글 원본. 제공 데이터가 확정되면"),
]

CHECK_SQL = f"""-- RLS가 켜져 있는지 ({N}개 모두 true여야 함)
select tablename, rowsecurity from pg_tables
where schemaname = 'public' order by 1;

-- 인덱스가 만들어졌는지
select tablename, indexname from pg_indexes
where schemaname = 'public' order by 1, 2;"""


# ─────────────────────────── 공통 도우미 ───────────────────────────
def specs():
    sp = S.parse_migrations()
    missing = [n for n in D.ORDER if n not in sp]
    if missing:
        raise SystemExit(f"SQL에서 못 찾은 테이블: {missing}")
    for t in D.TABLES:
        sc = [c.name for c in sp[t["name"]].columns]
        dc = [c[0] for c in t["cols"]]
        if sc != dc:
            raise SystemExit(f"{t['name']}: SQL 컬럼과 설명이 다릅니다.\n SQL {sc}\n 설명 {dc}")
    return sp


def old_md_section(num: int) -> str:
    text = OLD_MD.read_text(encoding="utf-8")
    m = re.search(rf"^## {num}\. .*?(?=^## \d+\. |\Z)", text, re.S | re.M)
    return m.group(0) if m else ""


def old_md_table_rows(num: int) -> list[str]:
    return [ln for ln in old_md_section(num).splitlines() if ln.startswith("| ") and not ln.startswith("| ---")
            and not ln.startswith("| 날짜") and not ln.startswith("| 버전")]


def tag_md(t: str) -> str:
    return f"[{t}]"


# ─────────────────────────── 마크다운 ───────────────────────────
def build_md(sp) -> str:
    total_cols = sum(len(sp[n].columns) for n in D.ORDER)
    L: list[str] = []
    a = L.append
    a("# DB 설계서 — 지역산업연계 데이터 분석 서비스\n")
    a(f"- 문서 버전: {VERSION}")
    a(f"- 마지막 갱신: {DATE}")
    a("- DB: Supabase (PostgreSQL) 한 곳. 웹사이트(FastAPI)와 같은 DB를 쓰도록 통합함")
    a("- 관리: `agent-db-manager` 에이전트가 테이블을 만들거나 바꿀 때마다 이 문서를 같이 고칩니다. 맨 아래 \"변경 이력\"에서 무엇이 바뀌었는지 볼 수 있습니다.")
    a("- 대응 파일: [../supabase/migrations/](../supabase/migrations/) (실제 SQL), [../data/check_connection.py](../data/check_connection.py) (연결 확인), [DB통합계획.md](DB통합계획.md) (합친 이유와 순서), 통합 전 문서는 `docs/_이전버전/`\n")
    a("> **읽는 법**")
    a("> - **[웹사이트]** = 웹사이트 코드(`웹사이트/app/models.py` 등)에 있는 구조. 팀이 이미 만든 것.")
    a("> - **[이미지]** = `프로젝트현황.png`에 적힌 내용. 팀이 이미 정한 것.")
    a("> - **[랜딩]** = `sosunggongin_landing.html`(랜딩페이지)에 나온 화면·문구.")
    a("> - **[제안]** = 이미지·웹사이트에 없어서 설계하며 가정한 것. 팀 확인 전이라 바뀔 수 있음.")
    a("> - **[확인 필요]** = 팀이 정해야 할 것.\n")
    a("---\n")
    a("## 1. 현재 상태 (한눈에 보기)\n")
    a("| 테이블 | 한 줄 설명 | 상태 | 컬럼 | 행 수 |")
    a("|---|---|---|---|---|")
    for t in D.TABLES:
        n = t["name"]
        a(f"| `{n}` | {t['kr']}: {t['card']} | {status_label(n)} | {len(sp[n].columns)} | {rows_label(n)} |")
    a("")
    a(f"**설계서의 표는 {N}개, 총 {total_cols}컬럼입니다.** 2026-12-03 읽기 전용 점검에서 Supabase의 표 {N}개와 컬럼 수가 설계와 같았습니다. 비어 있던 표 6개는 사용자 결정으로 지웠고, 그중 `leads`·`content_requests`와 결제·마케팅 표 3개(`content_payments`, `campaigns`, `campaign_files`)는 2026-12-03에 다시 만들었습니다. 지운 채인 표는 {REMOVED}이며 필요할 때 4절의 안내대로 다시 만듭니다. 옛 테이블 8개(`trend_analysis`, `trend_formats`, `inquiries`, `reel_projects`, `reel_cuts`, `reel_versions`와 옛 구조의 `members`, `stores`)도 지워졌습니다.")
    a("**관리자 표(2026-12-03)**: 관리자 페이지용 표 4개(`admin_users`, `admin_audit_log`, `access_grants`, `content_request_events`)를 만들었고 모두 비어 있습니다. 트렌드 영상에는 검수 칸 4개를 더했습니다(기존 10건은 대기). 신청 표(`leads`, `content_requests`)는 같은 날 다시 만들었습니다(비어 있음). 자동 수집·분석 표 5개(`analysis_reports`, `sns_keyword_stats`, `sns_trend_posts`, `content_references`, `video_trend_reports`)를 2026-12-03에 만들었고 `trend_videos`에 칸 7개를 더했습니다. n8n 자동화가 채울 표이며 AI가 쓰는 칸은 OpenAI 없이는 비어 있습니다.")
    a(f"**적재한 것**: `stores`·`store_road` {ROWS['stores']:,}행(광주 5개 구, 2026-09), `dong_population`·`dong_population_age` 96행(광주 96개 동, 2026-10), `dong_floating_population` 96행(2026-09), `dong_business_stats` {ROWS['dong_business_stats']:,}행(2020~2024), `gu_closure_stats` {ROWS['gu_closure_stats']}행(2023~2025), `trend_videos` 156행(팀 영상 10 + 인스타그램 영상 146), `data_meta` 5행, `metric_*` 6개(격자 76,445·2,620, 경쟁 24,639·1,350, 다양성 96, 입지계수 70), 자동화가 만든 `analysis_reports` 1,266행(AI 해설 1,209건)과 `video_trend_reports` 1행. `sns_*`·`content_references`는 수집기 호출이 막혀 아직 비어 있습니다. `members`·`member_sessions`는 비어 있지만 유지합니다.")
    a("**유동인구 검증**: 적재 후 합계 8,463,570, 구별 합계 5개, 업소수 합 84,414가 원본 파일과 모두 같았습니다.")
    a("**사업체·폐업자 검증**: 적재 전에 동 합산이 파일의 구별 합계 행과 모든 연도에서 같고, 폐업자 총계가 법인 + 개인과 같음을 확인했습니다. 적재 후 충장동 2023 사업체 5,927·종사자 21,830과 구별 폐업자 15행이 원본과 같았습니다.")
    a("**아직 직접 확인하지 못한 것**: RLS(행 단위 보안) 켜짐 여부, 인덱스. SQL에는 들어 있지만 DB에서 읽어 확인하지는 못했습니다. 5절의 점검 쿼리로 확인할 수 있습니다. 웹사이트가 이 DB에 연결되지는 않았습니다(7절 1번).\n")
    a("---\n")
    a("## 2. 서비스가 하려는 일과 DB (설계의 출발점) [이미지] [웹사이트]\n")
    a("`프로젝트현황.png`의 \"지역산업연계 데이터 분석과정\"과 웹사이트 코드에서 DB와 관련된 부분만 뽑았습니다.\n")
    a("| 이미지·웹사이트에 있는 것 | 담는 곳 |")
    a("|---|---|")
    for left, right in [
        ("대상: 오프라인 매장이 있는 사장님 / 타깃: 신규 창업 [이미지]", "회원 `members`(요금제·내 가게 칸은 `20261204_a` SQL). 신청자 `leads`(비어 있음). 회원 유형 칸은 웹사이트에 없음(7절 \"회원\")"),
        ("지역별·업종별 상권 분석 (분기 데이터) [이미지]", "`stores`(상가정보) + `metric_*`(계산 결과) + `dong_population`·`dong_population_age`(인구) + `dong_floating_population`(유동인구) + `dong_business_stats`(사업체·종사자 추세). 상가정보는 2026-09 한 분기"),
        ("트렌드 분석 → 컨텐츠 생성 요청 (홍보 게시글 / 트렌드 릴스) [이미지]", "`trend_videos`(랭킹). 신청은 `content_requests`(비어 있음)로 이어짐. 숏폼 원자료 표(`shortform_videos`)는 지워 둠(4절)"),
        ("인스타그램 / 네이버 블로그 자동 생성·게시 [이미지]", "마케팅 표(`campaigns`, `campaign_files`)는 2026-12-03에 다시 만듦(비어 있음), 게시 결과는 `content_requests.blog_post_url`. 게시 이력 테이블은 아직 없음(4절)"),
        ("랜딩 페이지: 무료 신청, 리드마그넷(상세 분석 일부) [이미지]", "`leads`(열람 키로 상세 보고서 열람, 비어 있음). 요약 보고서는 누구나 열람"),
        ("유저 페이지: 지역/업종 선택, 상세 분석 보고서, 컨텐츠 신청 [이미지]", "보고서(실시간 계산)는 `stores`·`metric_*`·인구 표로 가능. 신청 표(`content_requests`)는 있고(비어 있음), 결제·마케팅 표는 다시 만듦(비어 있음)"),
        ("관리자 페이지 [이미지]", "화면은 아직 없음. 표는 `admin_users`(누가 관리자인지), `admin_audit_log`(작업 기록), `access_grants`(수동 열람 권한), `content_request_events`(신청 상태 이력), `trend_videos`의 검수 칸. 신청 표(`leads`, `content_requests`)는 다시 만듦"),
        ("로그인 [웹사이트]", "`members`, `member_sessions`. 이메일 확인은 Supabase Auth"),
        ("유동인구·매출·개폐업 추이 [웹사이트: 미포함]", "유동인구는 `dong_floating_population`(2026-09 한 달), 사업체·종사자 추세는 `dong_business_stats`(2020~2024), 구별 폐업자는 `gu_closure_stats`(2023~2025). 매출은 없음(4절)"),
        ("역할: 데이터 수집(DB 적재까지)·분석 = 영남, 순관 / 웹 개발 = 우석 / 웹 디자인 = 윤혁 [이미지]", "적재는 서버가, 화면은 서버를 거쳐 읽게 나눔(5절)"),
    ]:
        a(f"| {left} | {right} |")
    a("\n---\n")
    a("## 3. 테이블별 설계 이유\n")
    a("웹사이트 코드(`models.py`)를 기준으로 합쳤습니다. 컬럼 이름·개수는 SQL과 하나씩 대조했습니다. **테이블 사이의 외래키(FK) 제약은 없고**, 웹사이트 코드가 연결을 지킵니다(6절 결정 기록).\n")
    n_ = 0
    for gname, gdesc in D.GROUPS:
        a(f"### {gname}\n")
        a(gdesc + "\n")
        for t in [x for x in D.TABLES if x["group"] == gname]:
            n_ += 1
            n = t["name"]
            a(f"### 3.{n_} `{n}` ({t['kr']})\n")
            a(f"**목적**: {t['purpose']}\n")
            a("**핵심 결정**")
            for d in t["decisions"]:
                a(f"- {d}")
            a("")
            a("| 컬럼 | 의미 | 왜 필요한가 | 근거 |")
            a("|---|---|---|---|")
            for cid, kr, mean, why, tag in t["cols"]:
                a(f"| `{cid}` | {mean} | {why} | {tag_md(tag)} |")
            a("")
    a("---\n")
    a("## 4. 아직 없는 테이블 (추천 순서) [제안]\n")
    a("| 테이블 | 이유 |")
    a("|---|---|")
    for n, why in NEXT_TABLES:
        a(f"| `{n}` | {why} |")
    a("\n---\n")
    a("## 5. 보안·운영 규칙\n")
    a(f"- **{N}개 테이블 모두 RLS를 켜고 공개 정책을 만들지 않았습니다.** 안전을 기본값으로 두고, 필요할 때 정책을 추가하는 방식입니다. 웹사이트 서버는 DB 계정으로 직접 접속하고(RLS의 영향을 받지 않음), n8n과 스크립트는 서버 키(`secret`/`service_role`)로 접속합니다. 브라우저에서 Supabase로 직접 읽게 만들 때만 정책이 필요합니다. 그래서 랜딩 화면이 Supabase를 직접 읽을 수 없고, 서버나 미리 뽑아 둔 파일을 거쳐야 합니다.")
    a("- **외래키(FK)가 없어서 정합성은 앱 코드가 지킵니다.** 예를 들어 `member_sessions.member_id`에 없는 번호가 들어가도 DB는 막지 못합니다.")
    a("- **회원 정보**: `members`는 비밀번호 해시만 저장합니다(Supabase Auth 회원은 빈 값). 신청자 표(`leads`)에는 이름·연락처가 들어오므로 서버만 읽어야 하고, 열람 키(`access_token`)는 쿠키·링크에 실리므로 추측할 수 없어야 합니다.")
    a("- **분석 데이터 재적재**: `python -m app.loader`는 분석 테이블 10개를 지우고 다시 넣습니다. 서비스 데이터(`members` 등)와 외부 통계 자료(`dong_population_age`, `dong_floating_population`, `dong_business_stats`, `gu_closure_stats`)는 건드리지 않습니다. 공용 DB에서는 실행 전에 알립니다. 지금 DB의 분석 표는 웹사이트 loader가 아니라 `data/load_to_supabase.py`로 넣었습니다.")
    a("- **유동인구 값의 성격**: 통신사 추정치이고 남녀·연령 합이 총합과 ±2명 다릅니다. `업소수`는 `stores` 점포 수와 다릅니다. 보고서에 이 점을 밝혀야 합니다.")
    a("- **사업체·폐업자 값의 성격**: 사업체는 연말 기준, 종사자는 낮에 일하는 사람(직장인구 대용)입니다. 폐업자는 연간·구 단위·전 업종 합계라 폐업률이 아닙니다. 행정동 개편(진월동 2021 신설, 중흥동 2024 통합 등)으로 동별 증감이 왜곡될 수 있어 `note`를 확인해야 합니다.")
    a("- **관리자 작업 기록**: 권한을 주거나 회수하고 신청 상태를 바꾸고 영상을 검수할 때마다 `admin_audit_log`에 한 줄씩 남겨야 합니다. 쌓기 전용은 앱의 규칙이며 DB가 지우는 것을 막지는 않습니다. 관리자 계정(`admin_users`)은 비어 있어 첫 관리자를 직접 등록해야 합니다.")
    a("- **결제**: 결제 표(`content_payments`)는 테스트 결제 기록용입니다. 카드 정보를 받지 않는 것을 원칙으로 합니다.")
    a("- **영상·음원 저작권**: 트렌드 영상은 파일을 저장하지 않고 주소와 통계만 둡니다(랜딩의 공개 약속). 숏폼 원자료를 다시 적재할 때도 유튜브 설명(이메일 포함)은 저장하지 않습니다.")
    a("- **서버 키는 브라우저·프런트엔드 코드에 넣지 않습니다.** `.env`는 Git에 올리지 않고, 채팅이나 문서에 붙여 넣지 않습니다. `SUPABASE_URL`은 `https://프로젝트참조.supabase.co`까지만 적습니다(뒤에 `/rest/v1/`을 붙이지 않음).\n")
    a("### 점검 쿼리 (SQL Editor에서 실행)\n")
    a("```sql")
    a(CHECK_SQL)
    a("```\n")
    a("---\n")
    # 6절: 옛 결정 기록 + 새 줄
    a("## 6. 결정 기록\n")
    a("2026-12-02 통합 이전의 결정은 옛 테이블(`trend_formats`, `reel_*` 등) 기준으로 적혀 있습니다. 옛 줄과 충돌하면 맨 아래 2026-12-02 줄을 따릅니다.\n")
    a("| 날짜 | 결정 | 이유 | 상태 |")
    a("|---|---|---|---|")
    for r in old_md_table_rows(6):
        a(r)
    for st, d, why, ev in D_NEW():
        a(f"| 2026-12-02 | {d} | {why} | {st}{(' (' + ev + ')') if ev else ''} |")
    a("\n---\n")
    a("## 7. 팀이 정해야 할 것 [확인 필요]\n")
    for i, (cat, title, desc) in enumerate(QUESTIONS, start=1):
        a(f"{i}. **{title}.** {desc}")
    a("\n---\n")
    a("## 8. 수집·적재 계획\n")
    a("옛 계획(네이버 검색어 트렌드·블로그 검색을 1차 수집원으로 함)은 접었습니다. 조사 내용은 `docs/_이전버전/DB설계서_v0.6_20261203.md` 8절에 있습니다.\n")
    a("| 자료 | 어디서 | 어떻게 | 상태 |")
    a("|---|---|---|---|")
    for r in [
        ("상가(상권)정보 → `stores`, `store_road`", "소상공인시장진흥공단(공공데이터포털 파일 15083033, 오픈API 15012005). 이용허락범위 제한 없음", "`data/load_to_supabase.py`가 전남광주 CSV(2026-09)에서 광주 5개 구만 골라 적재. 구별 점포 수를 수집 로그와 대조", "**적재됨 76,445행**"),
        ("상권 계산 결과 → `metric_*` 6개", "`stores`에서 계산", "`data/compute_metrics.py`가 웹사이트 `analysis.py`와 같은 규칙으로 계산(표준 라이브러리). numpy로 따로 구현한 값과 일치, 팀 결과와 대조", "**적재됨** 6개 표(경쟁 요약 1,350행 등)"),
        ("행정동 인구 → `dong_population`", "행정안전부 주민등록 인구 및 세대현황(2026-10)", "웹사이트 `data/dong_population.csv`를 스크립트가 적재", "**적재됨 96행**"),
        ("행정동 연령별 인구 → `dong_population_age`", "행정안전부 행정동 성별·연령별 인구(공공데이터포털 15097972, odcloud API)", "스크립트가 API의 최신 월을 받아 광주 96개 동을 10세 단위로 묶어 적재(합계 검증)", "**적재됨 96행**"),
        ("유동인구 → `dong_floating_population`", "소상공인365 빅데이터 지역별 유동인구현황(행정동 기준). 팀 파일 `data/광주_동별_유동인구.xlsx`", "스크립트가 파일을 읽어 (구, 동 이름)으로 행정동 코드를 붙여 적재", "**적재됨 96행**(합계 검증 완료). 2026-09 한 달뿐"),
        ("트렌드 영상 → `trend_videos`", "사람이 고른 영상 주소 + oEmbed", "웹사이트 저장소의 `data/trend_videos.json`을 스크립트가 적재", "**적재됨 10행**"),
        ("사업체·종사자 → `dong_business_stats`", "KOSIS 산업별 동별 사업체수 및 종사자수(구별 CSV 5개, 2020~2024). 이용 조건 확인 필요", "`data/load_business_stats.py`가 5개 파일을 정리해 적재(동 합산 = 합계 행 검증, 행정동 개편 메모)", "**적재됨 8,438행**. 남구 2024 없음"),
        ("폐업자 → `gu_closure_stats`", "KOSIS 폐업자 현황(시·군·구) CSV(2023~2025, 연 단위). 이용 조건 확인 필요", "같은 스크립트가 적재(총계 = 법인 + 개인 검증)", "**적재됨 15행**. 구 단위·연 단위만"),
        ("숏폼 원자료 (표를 지움)", "팀 파일 `data/숏폼_최근2주_원자료.xlsx`(541건), 저장소의 `숏폼분석/`", "이용 조건이 정해지면 표를 다시 만들고 적재", "보류. 이용 조건 확인 필요"),
        ("동·업종·월 단위 폐업", "아직 없음", "더 잘게 나눈 공식 통계를 찾아야 함(7절 \"폐업\")", "자료 없음"),
    ]:
        a("| " + " | ".join(r) + " |")
    a("\n**n8n 자동화는 보류했습니다.** 초안(`n8n/인구_월간_갱신.json`, 연령별 인구를 매달 갱신)은 n8n에서 실행해 보지 않았습니다. 다시 하게 되면 유동인구 월 자료를 받는 방법(API 또는 파일)부터 정해야 합니다.\n")
    a("웹사이트가 보고서를 계산하므로, 인구·유동인구를 보고서에 더하려면 웹사이트의 `report.py`가 새 표를 읽도록 웹개발 담당이 고쳐야 합니다. 랜딩 화면은 Supabase를 직접 읽을 수 없어서(RLS) 서버를 거치거나 미리 뽑은 파일을 읽어야 합니다.\n")
    a("---\n")
    a("## 9. 변경 이력\n")
    a("| 버전 | 날짜 | 변경 | 관련 파일 |")
    a("|---|---|---|---|")
    for r in old_md_table_rows(9):
        a(r)
    a("| v1.0 | 2026-12-02 | **DB 통합.** 웹사이트 구조 기준으로 다시 씀: 웹사이트 테이블 18개 생성, 옛 8개 삭제, `shortform_videos` 유지(총 19개). 3절 전체, 4~5절, 7절, 8절 새로 씀. 결정 기록 7건 추가. 산출문서(hwpx 3종) 새 구조로 재생성 | `supabase/migrations/20261203_a_retire_old_tables.sql`, `20261203_b_create_web_app_tables.sql`, `docs/DB통합계획.md`, `docs/_이전버전/` |")
    a(f"| v1.1 | 2026-12-02 | **표 21개, 적재 반영.** `dong_population_age`(연령별 인구, 이미 생성·적재됨)와 `dong_floating_population`(유동인구)을 설계서에 넣고 96행 적재. `members`에 요금제·내 가게 8칸, `leads`·`content_requests`·`content_payments`에 `member_id` 추가(SQL 실행·확인 완료). 적재 행 수·결정 기록 5건·질문(회원 정책, 폐업, 유동인구 갱신) 갱신. 산출문서(hwpx 3종) 재생성. 총 211컬럼 | `supabase/migrations/20261203_c_create_dong_population_age.sql`, `20261204_a_member_plan_and_links.sql`, `20261204_b_create_dong_floating_population.sql`, `data/load_to_supabase.py` |")
    a("| v1.2 | 2026-12-02 | **지표 6개 적재.** `metric_*` 6개를 `stores`에서 직접 계산해 적재(경쟁 요약 1,350행 등). 결정 기록 1건 추가, 8절 상태 갱신. 산출문서 재생성 | `data/compute_metrics.py` |")
    a(f"| v1.3 | 2026-12-02 | **통계 표 추가, 빈 표 정리.** `dong_business_stats`(8,438행)와 `gu_closure_stats`(15행)를 추가·적재하고, 비어 있던 표 6개를 지움(회원 2개 유지) → 표 17개, 총 145컬럼. 결정 기록 2건 추가, 4·5·7·8절 갱신. 산출문서 재생성 | `supabase/migrations/20261205_a_create_business_and_closure_stats.sql`, `20261206_a_remove_empty_tables.sql`, `data/load_business_stats.py` |")
    a(f"| v1.4 | 2026-12-03 | **관리자 표 추가.** `admin_users`, `admin_audit_log`, `access_grants`, `content_request_events` 4개를 만들고 `trend_videos`에 검수 칸 4개를 더함 → 표 21개, 총 188컬럼. 결정 기록 1건 추가, 질문·보안 규칙·서비스와 DB 표 갱신. 산출문서 재생성 | `supabase/migrations/20261207_a_create_admin_tables.sql` |")
    a(f"| v1.5 | 2026-12-03 | **신청 표 복구 SQL 작성.** `leads`, `content_requests`를 `member_id` 칸과 함께 다시 만드는 SQL을 씀(이때는 실행 전, v1.7에서 실행) | `supabase/migrations/20261208_a_restore_leads_and_content_requests.sql` |")
    a(f"| v1.6 | 2026-12-03 | **자동 수집·분석 표 5개 추가.** `analysis_reports`, `sns_keyword_stats`, `sns_trend_posts`, `content_references`, `video_trend_reports`를 만들고 `trend_videos`에 조회수·좋아요·댓글·길이·올린 일시·검색어·수집 기간 칸 7개를 더함 → 표 26개, 총 256컬럼. n8n 자동화 4종이 채움(AI 칸은 OpenAI 없이는 비어 있음). 산출문서 재생성 | `supabase/migrations/20261209_a_create_automation_tables.sql`, `n8n/README_자동화.md` |")
    a(f"| v1.7 | 2026-12-03 | **신청 표 2개 복구 실행.** `leads`, `content_requests`를 SQL Editor에서 실행해 만듦(비어 있음) → 표 {N}개, 총 {total_cols}컬럼. 서비스·관리자 표의 연결(신청자·신청 ↔ 회원·열람 권한·신청 상태 이력)이 모두 이어짐. 산출문서 재생성 | `supabase/migrations/20261208_a_restore_leads_and_content_requests.sql` |")
    a(f"| v1.8 | 2026-12-03 | **웹사이트 연결 준비: 결제·마케팅 표 3개 복구.** `content_payments`, `campaigns`, `campaign_files`를 RLS를 켠 채로 다시 만듦(비어 있음, 웹사이트가 스스로 만들면 RLS가 꺼지기 때문) → 표 {N}개, 총 {total_cols}컬럼. 산출문서·ERD 재생성 | `supabase/migrations/20261210_a_restore_payments_and_campaigns.sql`, `docs/웹사이트_DB연결_가이드.md` |")
    return "\n".join(L) + "\n"


def D_NEW():
    return NEW_DECISIONS


# ─────────────────────────── HTML ───────────────────────────
def esc(s: str) -> str:
    return html.escape(s, quote=False)


def inline(s: str) -> str:
    s = esc(s)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\[(웹사이트|이미지|랜딩|제안|확인 필요)\]", lambda m: badge(m.group(1)), s)
    return s


BADGE = {"웹사이트": "web", "이미지": "img", "랜딩": "land", "제안": "prop", "확인 필요": "need"}


def badge(t: str) -> str:
    return f'<span class="b b-{BADGE[t]}">{t}</span>'


def table_html(head: list[str], rows: list[list[str]], col0_code=False) -> str:
    out = ['<div class="scroll"><table>', "<thead><tr>" + "".join(f"<th>{h}</th>" for h in head) + "</tr></thead>", "<tbody>"]
    for r in rows:
        tds = []
        for i, c in enumerate(r):
            cls = ' class="col"' if (i == 0 and col0_code) else (' class="why"' if i == len(r) - 2 else "")
            tds.append(f"<td{cls}>{c}</td>")
        out.append("<tr>" + "".join(tds) + "</tr>")
    out += ["</tbody>", "</table></div>"]
    return "\n".join(out)


def build_html(sp) -> str:
    old = OLD_HTML.read_text(encoding="utf-8")
    head = old[: old.index('<div class="shell">')]
    if ".b-web" not in head:
        head = head.replace(".b-land { background: var(--land-soft); color: var(--land); }",
                            ".b-land { background: var(--land-soft); color: var(--land); }\n.b-web { background: var(--surface-2); color: var(--fg); border: 1px solid var(--line); }")
    tail = old[old.index("</main>"):]
    # 옛 결정 기록·변경 이력의 줄
    log_rows = re.findall(r'^\s*<tr data-s="[^"]*">.*?</tr>\s*$', old, re.S | re.M)
    hist_sec = old[old.index('<section id="history">'):]
    hist_rows = re.findall(r'^\s*<tr><td class="col">v0\.\d+</td>.*?</tr>\s*$', hist_sec, re.S | re.M)

    total_cols = sum(len(sp[n].columns) for n in D.ORDER)
    P = []
    a = P.append
    nav = [("summary", "한눈에 보기"), ("flow", "서비스와 DB")]
    for gname, _ in D.GROUPS:
        nav.append((f"g-{D.GROUPS.index((gname, _))}", gname))
    nav += [("next-tables", "앞으로 만들 테이블"), ("collect", "수집·적재 계획"), ("rules", "보안·운영 규칙"),
            ("decisions", "결정 기록"), ("questions", "팀이 정할 것"), ("history", "변경 이력")]
    a('<div class="shell">\n  <aside class="nav">')
    a(f'    <div class="brand">지역산업연계 DB 설계서<small>{VERSION} · {DATE}</small></div>\n    <nav aria-label="목차">')
    for i, t in nav:
        a(f'      <a href="#{i}">{t}</a>')
    a("    </nav>\n  </aside>\n\n  <main>")
    # summary
    a('    <section id="summary">\n      <header class="head">\n        <h1>DB 설계서</h1>')
    a('        <p class="tagline">지역산업연계 데이터 분석 서비스가 쓰는 데이터베이스를 왜 이렇게 만들었는지, 무엇이 정해졌고 무엇이 남았는지 정리한 문서입니다. 웹사이트와 DB를 Supabase 한 곳으로 합친 뒤의 구조입니다.</p>')
    a(f'        <div class="chips">\n          <span class="chip">{VERSION}</span>\n          <span class="chip">마지막 갱신 {DATE}</span>\n          <span class="chip">Supabase (PostgreSQL)</span>\n          <span class="chip">테이블 {N}개 · 컬럼 {total_cols}개</span>\n        </div>')
    a('        <div class="legend" aria-label="읽는 법">')
    for t, d in [("웹사이트", "웹사이트 코드(<code>models.py</code> 등)에 있는 구조. 팀이 이미 만든 것."),
                 ("이미지", "<code>프로젝트현황.png</code>에 적힌 내용. 팀이 이미 정한 것."),
                 ("랜딩", "<code>sosunggongin_landing.html</code>(랜딩페이지)에 나온 화면·문구."),
                 ("제안", "이미지·웹사이트에 없어서 설계하며 가정한 것. 팀 확인 전이라 바뀔 수 있음."),
                 ("확인 필요", "팀이 정해야 할 것.")]:
        a(f'          <div class="legend-row"><span>{badge(t)}</span><span class="t">{d}</span></div>')
    a("        </div>\n      </header>")
    a(f'      <div class="decide warn"><h4>통합 안내</h4><ul><li>웹사이트(SQLite)와 이 프로젝트 Supabase가 따로 있던 것을 <strong>Supabase 한 곳</strong>으로 합쳤습니다. 웹사이트 구조를 기준으로 했고, 옛 테이블 8개는 지웠습니다. 웹사이트가 이 DB를 쓰도록 주소를 바꾸는 일은 아직 안 했습니다.</li><li>v1.1에서 표 21개로 늘었고(연령별 인구, 유동인구), v1.2에서 <code>metric_*</code> 6개를 적재했습니다. v1.3에서 사업체·폐업자 표를 더하고 비어 있던 표 6개를 지워 표 17개가 되었습니다(다시 만드는 방법은 "앞으로 만들 테이블"). v1.4에서 관리자 표 4개를 더해 표 21개가 되었고, v1.6에서 자동 수집·분석 표 5개를 더해 표 26개가 되었고, v1.7에서 신청 표 2개를 다시 만들어 표 {N}개입니다.</li><li>자세한 이유와 순서는 <code>docs/DB통합계획.md</code>, 통합 전 문서는 <code>docs/_이전버전/</code>에 있습니다.</li></ul></div>')
    a("      <h3>현재 상태</h3>\n      <div class=\"cards\">")
    for t in D.TABLES:
        n = t["name"]
        a(f'        <div class="card">\n          <div class="name">{n}</div>\n          <p class="what">{esc(t["kr"])}: {esc(t["card"])}</p>\n          <dl><dt>상태</dt><dd>{inline(status_label(n))}</dd><dt>컬럼</dt><dd>{len(sp[n].columns)}개</dd><dt>행 수</dt><dd>{esc(rows_label(n))}</dd></dl>\n        </div>')
    a("      </div>")
    a('      <div class="check">')
    a(f'        <div class="check-row"><span><span class="b b-ok">확인함</span></span><span>설계서의 표는 {N}개입니다. 2026-12-03 읽기 전용 점검에서 Supabase의 표 {N}개와 컬럼 수가 설계와 같았습니다. 적재한 행은 <code>stores</code>·<code>store_road</code> {ROWS["stores"]:,}, <code>dong_population</code>·<code>dong_population_age</code>·<code>dong_floating_population</code> 96, <code>dong_business_stats</code> {ROWS["dong_business_stats"]:,}, <code>gu_closure_stats</code> {ROWS["gu_closure_stats"]}, <code>trend_videos</code> 156, <code>analysis_reports</code> 1,266, <code>video_trend_reports</code> 1, <code>data_meta</code> 5, <code>metric_*</code> 6개(76,445·2,620·24,639·1,350·96·70)입니다. <code>members</code>·<code>member_sessions</code>는 비어 있지만 유지합니다. 비어 있던 표 6개는 사용자 결정으로 지웠습니다.</span></div>')
    a('        <div class="check-row"><span><span class="b b-ok">확인함</span></span><span>사업체·폐업자는 적재 전에 동 합산이 파일 합계 행과 모든 연도에서 같고 폐업자 총계가 법인 + 개인과 같음을 확인했고, 적재 후 충장동 2023 사업체 5,927·종사자 21,830과 구별 폐업자 15행이 원본과 같았습니다.</span></div>')
    a('        <div class="check-row"><span><span class="b b-ok">확인함</span></span><span>관리자 표 4개를 만들었고(모두 비어 있음) 트렌드 영상에 검수 칸 4개를 더했습니다(2026-12-03). 신청 표(<code>leads</code>, <code>content_requests</code>)는 복구 SQL만 만들어 두었고 아직 실행하지 않았습니다.</span></div>')
    a('        <div class="check-row"><span><span class="b b-ok">확인함</span></span><span>자동 수집·분석 표 5개(<code>analysis_reports</code>, <code>sns_keyword_stats</code>, <code>sns_trend_posts</code>, <code>content_references</code>, <code>video_trend_reports</code>)를 만들었고 <code>trend_videos</code>에 칸 7개를 더했습니다(2026-12-03, 표·컬럼 일치 확인). n8n 자동화가 채울 표이며 AI가 쓰는 칸은 OpenAI 없이는 비어 있습니다.</span></div>')
    a('        <div class="check-row"><span><span class="b b-ok">확인함</span></span><span>유동인구 96행을 적재한 뒤 합계 8,463,570, 구별 합계 5개, 업소수 합 84,414가 원본 파일과 모두 같았습니다.</span></div>')
    a('        <div class="check-row"><span><span class="b b-need">미확인</span></span><span>RLS(행 단위 보안) 켜짐 여부, 인덱스. SQL에는 들어 있지만 DB에서 읽어 확인하지는 못했습니다. 아래 "점검 쿼리"로 확인할 수 있습니다.</span></div>')
    a("      </div>\n    </section>\n")
    # flow
    a('    <section id="flow">\n      <h2>서비스와 DB</h2>')
    a("      <p class=\"lead\"><code>프로젝트현황.png</code>와 웹사이트 코드에서 DB와 관련된 부분만 뽑아, 어느 테이블이 담는지 정리했습니다.</p>")
    flow_rows = [
        ["대상: 오프라인 매장이 있는 사장님 / 타깃: 신규 창업 " + badge("이미지"), "회원 <code>members</code>(요금제·내 가게 칸은 <code>20261204_a</code> SQL). 신청자 <code>leads</code>(복구 SQL만 있고 아직 DB에 없음). 회원 유형 칸은 웹사이트에 없음"],
        ["지역별·업종별 상권 분석 (분기 데이터) " + badge("이미지"), "<code>stores</code>(상가정보) + <code>metric_*</code>(계산 결과) + <code>dong_population</code>·<code>dong_population_age</code>(인구) + <code>dong_floating_population</code>(유동인구) + <code>dong_business_stats</code>(사업체·종사자 추세). 상가정보는 2026-09 한 분기"],
        ["트렌드 분석 → 컨텐츠 생성 요청 (홍보 게시글 / 트렌드 릴스) " + badge("이미지"), "<code>trend_videos</code>(랭킹). 신청은 <code>content_requests</code>(복구 SQL만 있고 아직 DB에 없음)로 이어짐. 숏폼 원자료 표(<code>shortform_videos</code>)는 지워 둠"],
        ["인스타그램 / 네이버 블로그 자동 생성·게시 " + badge("이미지"), "마케팅 표(<code>campaigns</code>, <code>campaign_files</code>)는 2026-12-03에 다시 만듦(비어 있음), 게시 결과는 <code>content_requests.blog_post_url</code>. 게시 이력 테이블은 아직 없음"],
        ["랜딩 페이지: 무료 신청, 리드마그넷 " + badge("이미지"), "<code>leads</code>(열람 키로 상세 보고서 열람. 복구 SQL만 있고 아직 DB에 없음). 요약 보고서는 누구나 열람"],
        ["유저 페이지: 지역/업종 선택, 상세 분석 보고서, 컨텐츠 신청 " + badge("이미지"), "보고서(실시간 계산)는 <code>stores</code>·<code>metric_*</code>·인구 표로 가능. 신청 표(<code>content_requests</code>)는 복구 SQL만 있고 아직 DB에 없고, 결제·마케팅 표는 지워 둠"],
        ["관리자 페이지 " + badge("이미지"), "화면은 아직 없음. 표는 <code>admin_users</code>(누가 관리자인지), <code>admin_audit_log</code>(작업 기록), <code>access_grants</code>(수동 열람 권한), <code>content_request_events</code>(신청 상태 이력), <code>trend_videos</code>의 검수 칸. 신청 표(<code>leads</code>, <code>content_requests</code>)는 복구 SQL만 준비(아직 실행 전)"],
        ["로그인 " + badge("웹사이트"), "<code>members</code>, <code>member_sessions</code>. 이메일 확인은 Supabase Auth"],
        ["유동인구·매출·개폐업 추이 " + badge("웹사이트") + " 미포함", "유동인구는 <code>dong_floating_population</code>(2026-09 한 달), 사업체·종사자 추세는 <code>dong_business_stats</code>(2020~2024), 구별 폐업자는 <code>gu_closure_stats</code>(2023~2025). 매출은 없음"],
    ]
    a(table_html(["이미지·웹사이트에 있는 것", "담는 곳"], flow_rows))
    a("    </section>\n")
    # groups
    n_ = 0
    for gi, (gname, gdesc) in enumerate(D.GROUPS):
        a(f'    <section id="g-{gi}">\n      <h2>{esc(gname)}</h2>\n      <p class="lead">{inline(gdesc)}</p>')
        if gi == 0:
            a('      <div class="decide warn"><h4>외래키(FK) 제약이 없습니다</h4><ul><li>웹사이트 구조 그대로라 테이블 사이의 연결은 DB가 아니라 웹사이트 코드가 지킵니다. 분석 테이블은 적재 때 통째로 교체되어서 FK가 있으면 순서 문제가 생깁니다. <span class="b b-prop">제안</span></li></ul></div>')
        for t in [x for x in D.TABLES if x["group"] == gname]:
            n_ += 1
            n = t["name"]
            a(f'      <h3><code>{n}</code> {esc(t["kr"])} · {len(sp[n].columns)}컬럼</h3>')
            a(f'      <p class="lead">{inline(t["purpose"])}</p>')
            a('      <div class="decide"><h4>핵심 결정</h4><ul>')
            for d in t["decisions"]:
                a(f"        <li>{inline(d)}</li>")
            a("      </ul></div>")
            rows = [[c[0], inline(c[2]), inline(c[3]), badge(c[4])] for c in t["cols"]]
            a(table_html(["컬럼", "의미", "왜 필요한가", "근거"], rows, col0_code=True))
        a("    </section>\n")
    # next tables
    a('    <section id="next-tables">\n      <h2>앞으로 만들 테이블 ' + badge("제안") + "</h2>")
    a('      <p class="lead">지금 구조에 없지만 이미지·랜딩·웹사이트 흐름을 모두 담으려면 필요해질 수 있는 것들입니다.</p>')
    a(table_html(["테이블", "이유"], [[f"<code>{esc(n)}</code>", inline(w)] for n, w in NEXT_TABLES], col0_code=False))
    a("    </section>\n")
    # collect
    a('    <section id="collect">\n      <h2>수집·적재 계획</h2>')
    a('      <p class="lead">옛 계획(네이버 검색어 트렌드·블로그 검색)은 접었습니다. 조사 내용은 <code>docs/_이전버전/</code>에 있습니다.</p>')
    crows = [
        ["상가(상권)정보 → <code>stores</code>, <code>store_road</code>", "소상공인시장진흥공단(공공데이터포털 15083033 파일, 15012005 오픈API). 이용허락범위 제한 없음", "<code>data/load_to_supabase.py</code>가 전남광주 CSV(2026-09)에서 광주 5개 구만 골라 적재. 구별 점포 수를 수집 로그와 대조", "<strong>적재됨 76,445행</strong>"],
        ["상권 계산 결과 → <code>metric_*</code> 6개", "<code>stores</code>에서 계산", "<code>data/compute_metrics.py</code>가 웹사이트 <code>analysis.py</code>와 같은 규칙으로 계산(표준 라이브러리). numpy로 따로 구현한 값과 일치, 팀 결과와 대조", "<strong>적재됨</strong> 6개 표(경쟁 요약 1,350행 등)"],
        ["행정동 인구 → <code>dong_population</code>", "행정안전부 주민등록 인구 및 세대현황(2026-10)", "웹사이트 <code>data/dong_population.csv</code>를 스크립트가 적재", "<strong>적재됨 96행</strong>"],
        ["행정동 연령별 인구 → <code>dong_population_age</code>", "행정안전부 행정동 성별·연령별 인구(공공데이터포털 15097972, odcloud API)", "스크립트가 API의 최신 월을 받아 광주 96개 동을 10세 단위로 묶어 적재(합계 검증)", "<strong>적재됨 96행</strong>"],
        ["유동인구 → <code>dong_floating_population</code>", "소상공인365 빅데이터 지역별 유동인구현황(행정동 기준). 팀 파일 <code>data/광주_동별_유동인구.xlsx</code>", "스크립트가 파일을 읽어 (구, 동 이름)으로 행정동 코드를 붙여 적재", "**적재됨 96행**(합계 검증 완료). 2026-09 한 달뿐"],
        ["트렌드 영상 → <code>trend_videos</code>", "사람이 고른 영상 주소 + oEmbed", "웹사이트 저장소의 <code>data/trend_videos.json</code>을 스크립트가 적재", "<strong>적재됨 10행</strong>"],
        ["사업체·종사자 → <code>dong_business_stats</code>", "KOSIS 산업별 동별 사업체수 및 종사자수(구별 CSV 5개, 2020~2024). 이용 조건 확인 필요", "<code>data/load_business_stats.py</code>가 5개 파일을 정리해 적재(동 합산 = 합계 행 검증, 행정동 개편 메모)", "<strong>적재됨 8,438행</strong>. 남구 2024 없음"],
        ["폐업자 → <code>gu_closure_stats</code>", "KOSIS 폐업자 현황(시·군·구) CSV(2023~2025, 연 단위). 이용 조건 확인 필요", "같은 스크립트가 적재(총계 = 법인 + 개인 검증)", "<strong>적재됨 15행</strong>. 구 단위·연 단위만"],
        ["숏폼 원자료 (표를 지움)", "팀 파일(541건), 저장소 <code>숏폼분석/</code>", "이용 조건이 정해지면 표를 다시 만들고 적재", "보류"],
        ["동·업종·월 단위 폐업", "아직 없음", "더 잘게 나눈 공식 통계를 찾아야 함", "자료 없음"],
    ]
    a(table_html(["자료", "어디서", "어떻게", "상태"], crows))
    a('      <h3>n8n 자동화 ' + badge("제안") + "</h3>")
    a('      <p class="sub" style="margin-top:8px"><strong>보류했습니다.</strong> 초안(<code>n8n/인구_월간_갱신.json</code>, 연령별 인구를 매달 갱신)은 n8n에서 실행해 보지 않았습니다. 다시 하게 되면 유동인구 월 자료를 받는 방법(API 또는 파일)부터 정해야 합니다.</p>')
    a('      <p class="sub" style="margin-top:8px">웹사이트가 보고서를 계산하므로, 인구·유동인구를 보고서에 더하려면 웹사이트의 <code>report.py</code>가 새 표를 읽도록 웹개발 담당이 고쳐야 합니다. 랜딩 화면은 Supabase를 직접 읽을 수 없어서(RLS) 서버를 거치거나 미리 뽑은 파일을 읽어야 합니다.</p>')
    a("    </section>\n")
    # rules
    a('    <section id="rules">\n      <h2>보안·운영 규칙</h2>\n      <ul class="plain" style="margin-top:12px">')
    for li in [
        f"**{N}개 테이블 모두 RLS를 켜고 공개 정책을 만들지 않았습니다.** 웹사이트 서버는 DB 계정으로 직접 접속하고(RLS의 영향을 받지 않음), n8n과 스크립트는 서버 키로 접속합니다. 브라우저에서 Supabase로 직접 읽게 만들 때만 정책이 필요합니다. 그래서 랜딩 화면은 서버나 미리 뽑은 파일을 거쳐야 합니다.",
        "**외래키(FK)가 없어서 정합성은 앱 코드가 지킵니다.** 예를 들어 `member_sessions.member_id`에 없는 번호가 들어가도 DB는 막지 못합니다.",
        "**회원 정보**: `members`는 비밀번호 해시만 저장합니다(Supabase Auth 회원은 빈 값). 신청자 표(`leads`)에는 이름·연락처가 들어오므로 서버만 읽어야 하고, 열람 키(`access_token`)는 추측할 수 없어야 합니다.",
        "**분석 데이터 재적재**: `python -m app.loader`는 분석 테이블 10개를 지우고 다시 넣습니다. 서비스 데이터와 외부 통계 자료(`dong_population_age`, `dong_floating_population`, `dong_business_stats`, `gu_closure_stats`)는 건드리지 않습니다. 공용 DB에서는 실행 전에 알립니다. 지금 DB의 분석 표는 `data/load_to_supabase.py`로 넣었습니다.",
        "**유동인구 값의 성격**: 통신사 추정치이고 남녀·연령 합이 총합과 ±2명 다릅니다. `업소수`는 `stores` 점포 수와 다릅니다. 보고서에 이 점을 밝혀야 합니다.",
        "**사업체·폐업자 값의 성격**: 사업체는 연말 기준, 종사자는 낮에 일하는 사람(직장인구 대용)입니다. 폐업자는 연간·구 단위·전 업종 합계라 폐업률이 아닙니다. 행정동 개편(진월동 2021 신설, 중흥동 2024 통합 등)으로 동별 증감이 왜곡될 수 있어 `note`를 확인해야 합니다.",
        "**관리자 작업 기록**: 권한을 주거나 회수하고 신청 상태를 바꾸고 영상을 검수할 때마다 `admin_audit_log`에 한 줄씩 남겨야 합니다. 쌓기 전용은 앱의 규칙이며 DB가 지우는 것을 막지는 않습니다. 관리자 계정(`admin_users`)은 비어 있어 첫 관리자를 직접 등록해야 합니다.",
        "**결제**: 결제 표(`content_payments`)는 테스트 결제 기록용입니다. 카드 정보를 받지 않는 것을 원칙으로 합니다.",
        "**영상·음원 저작권**: 트렌드 영상은 파일을 저장하지 않고 주소와 통계만 둡니다(랜딩의 공개 약속). 숏폼 원자료를 다시 적재할 때도 유튜브 설명(이메일 포함)은 저장하지 않습니다.",
        "**서버 키는 브라우저·프런트엔드 코드에 넣지 않습니다.** `.env`는 Git에 올리지 않고, 채팅이나 문서에 붙여 넣지 않습니다. `SUPABASE_URL`은 `https://프로젝트참조.supabase.co`까지만 적습니다(뒤에 `/rest/v1/`을 붙이지 않음).",
    ]:
        a(f"        <li>{inline(li)}</li>")
    a("      </ul>\n\n      <h3>점검 쿼리 (Supabase SQL Editor에서 실행)</h3>\n      <div class=\"code\">")
    a('        <div class="bar"><span>SQL</span><button type="button" id="copy-sql">복사</button></div>')
    a('<pre id="sql"><code style="background:none;padding:0;font-size:inherit">' + esc(CHECK_SQL) + "</code></pre>")
    a('        <div class="msg" id="copy-msg" role="status" hidden></div>\n      </div>\n    </section>\n')
    # decisions
    a('    <section id="decisions">\n      <h2>결정 기록</h2>')
    a('      <p class="lead">누가 무엇을 왜 정했는지, 아직 제안 단계인 것은 무엇인지 보여 줍니다. 2026-12-02 통합 이전의 줄은 옛 테이블 기준이라, 충돌하면 맨 아래 2026-12-02 줄을 따릅니다.</p>')
    a('      <div class="filters" role="group" aria-label="상태로 거르기">')
    for f, t in [("all", "전체"), ("확정", "확정"), ("제안", "제안"), ("재검토", "재검토")]:
        a(f'        <button type="button" data-f="{f}" aria-pressed="{"true" if f == "all" else "false"}">{t}</button>')
    a("      </div>")
    a('      <div class="scroll"><table id="log">\n        <thead><tr><th>날짜</th><th>결정</th><th>이유</th><th>상태</th></tr></thead>\n        <tbody>')
    for r in log_rows:
        a(r.rstrip("\n"))
    for st, d, why, ev in NEW_DECISIONS:
        cls = {"확정": "ok", "제안": "prop", "재검토": "need"}[st]
        evh = f'<span class="ev" style="display:block;color:var(--fg-3);font-size:12.5px;margin-top:4px">{esc(ev)}</span>' if ev else ""
        a(f'          <tr data-s="{st}"><td class="date">2026-12-02</td><td>{inline(d)}</td><td class="why">{inline(why)}</td><td><span class="b b-{cls}">{st}</span>{evh}</td></tr>')
    a("        </tbody>\n      </table></div>\n    </section>\n")
    # questions
    a('    <section id="questions">\n      <h2>팀이 정해야 할 것 ' + badge("확인 필요") + '</h2>\n      <p class="lead">회의에서 위에서부터 차례로 정하면 됩니다.</p>\n      <div class="q">')
    for cat, title, desc in QUESTIONS:
        a(f'        <div class="q-item"><span class="b b-need">{esc(cat)}</span><div><strong>{esc(title)}</strong><p>{inline(desc)}</p></div></div>')
    a("      </div>\n    </section>\n")
    # history
    a('    <section id="history">\n      <h2>변경 이력</h2>\n      <div class="scroll" style="margin-top:12px"><table>\n        <thead><tr><th>버전</th><th>날짜</th><th>변경</th><th>관련 파일</th></tr></thead>\n        <tbody>')
    for r in hist_rows:
        a(r.rstrip("\n"))
    a('          <tr><td class="col">v1.0</td><td class="date">2026-12-02</td><td class="why"><strong>DB 통합.</strong> 웹사이트 구조 기준으로 다시 씀: 웹사이트 테이블 18개 생성, 옛 8개 삭제, <code>shortform_videos</code> 유지(총 19개). 설계서 본문 새로 씀, 결정 기록 7건 추가. 산출문서(hwpx 3종) 재생성</td><td class="col" style="white-space:normal">supabase/migrations/20261203_a_retire_old_tables.sql, 20261203_b_create_web_app_tables.sql, docs/DB통합계획.md</td></tr>')
    a(f'          <tr><td class="col">v1.1</td><td class="date">2026-12-02</td><td class="why"><strong>표 21개, 적재 반영.</strong> <code>dong_population_age</code>(연령별 인구, 이미 생성·적재됨)와 <code>dong_floating_population</code>(유동인구)을 넣고 96행 적재. <code>members</code>에 요금제·내 가게 8칸, <code>leads</code>·<code>content_requests</code>·<code>content_payments</code>에 <code>member_id</code> 추가(SQL 실행·확인 완료). 적재 행 수·결정 기록 5건·질문 갱신. 산출문서(hwpx 3종) 재생성. 총 211컬럼</td><td class="col" style="white-space:normal">supabase/migrations/20261203_c_create_dong_population_age.sql, 20261204_a_member_plan_and_links.sql, 20261204_b_create_dong_floating_population.sql, data/load_to_supabase.py</td></tr>')
    a('          <tr><td class="col">v1.2</td><td class="date">2026-12-02</td><td class="why"><strong>지표 6개 적재.</strong> <code>metric_*</code> 6개를 <code>stores</code>에서 직접 계산해 적재(경쟁 요약 1,350행 등). 결정 기록 1건 추가, 수집·적재 계획 갱신. 산출문서 재생성</td><td class="col" style="white-space:normal">data/compute_metrics.py</td></tr>')
    a(f'          <tr><td class="col">v1.3</td><td class="date">2026-12-02</td><td class="why"><strong>통계 표 추가, 빈 표 정리.</strong> <code>dong_business_stats</code>(8,438행)와 <code>gu_closure_stats</code>(15행)를 추가·적재하고, 비어 있던 표 6개를 지움(회원 2개 유지) → 표 17개, 총 145컬럼. 결정 기록 2건 추가, 앞으로 만들 테이블·보안 규칙·수집 계획·질문 갱신. 산출문서 재생성</td><td class="col" style="white-space:normal">supabase/migrations/20261205_a_create_business_and_closure_stats.sql, 20261206_a_remove_empty_tables.sql, data/load_business_stats.py</td></tr>')
    a(f'          <tr><td class="col">v1.4</td><td class="date">2026-12-03</td><td class="why"><strong>관리자 표 추가.</strong> <code>admin_users</code>, <code>admin_audit_log</code>, <code>access_grants</code>, <code>content_request_events</code> 4개를 만들고 <code>trend_videos</code>에 검수 칸 4개를 더함 → 표 21개, 총 188컬럼. 결정 기록 1건 추가, 질문·보안 규칙·서비스와 DB 표 갱신. 산출문서 재생성</td><td class="col" style="white-space:normal">supabase/migrations/20261207_a_create_admin_tables.sql</td></tr>')
    a(f'          <tr><td class="col">v1.5</td><td class="date">2026-12-03</td><td class="why"><strong>신청 표 복구 SQL 작성.</strong> <code>leads</code>, <code>content_requests</code>를 다시 만드는 SQL을 씀(이때는 실행 전, v1.7에서 실행)</td><td class="col" style="white-space:normal">supabase/migrations/20261208_a_restore_leads_and_content_requests.sql</td></tr>')
    a(f'          <tr><td class="col">v1.6</td><td class="date">2026-12-03</td><td class="why"><strong>자동 수집·분석 표 5개 추가.</strong> <code>analysis_reports</code>, <code>sns_keyword_stats</code>, <code>sns_trend_posts</code>, <code>content_references</code>, <code>video_trend_reports</code>를 만들고 <code>trend_videos</code>에 칸 7개를 더함 → 표 26개, 총 256컬럼. n8n 자동화 4종이 채움(AI 칸은 OpenAI 없이는 비어 있음). 산출문서 재생성</td><td class="col" style="white-space:normal">supabase/migrations/20261209_a_create_automation_tables.sql, n8n/README_자동화.md</td></tr>')
    a(f'          <tr><td class="col">v1.7</td><td class="date">2026-12-03</td><td class="why"><strong>신청 표 2개 복구 실행.</strong> <code>leads</code>, <code>content_requests</code>를 SQL Editor에서 실행해 만듦(비어 있음) → 표 {N}개, 총 {total_cols}컬럼. 서비스·관리자 표의 연결이 모두 이어짐. 산출문서 재생성</td><td class="col" style="white-space:normal">supabase/migrations/20261208_a_restore_leads_and_content_requests.sql</td></tr>')
    a(f'          <tr><td class="col">v1.8</td><td class="date">2026-12-03</td><td class="why"><strong>웹사이트 연결 준비: 결제·마케팅 표 3개 복구.</strong> <code>content_payments</code>, <code>campaigns</code>, <code>campaign_files</code>를 RLS를 켠 채로 다시 만듦(비어 있음) → 표 {N}개, 총 {total_cols}컬럼. 산출문서·ERD 재생성</td><td class="col" style="white-space:normal">supabase/migrations/20261210_a_restore_payments_and_campaigns.sql, docs/웹사이트_DB연결_가이드.md</td></tr>')
    a("        </tbody>\n      </table></div>")
    a("      <footer>원본은 <code>docs/DB설계서.md</code>이고, 이 페이지는 그 내용을 보기 쉽게 옮긴 것입니다. 두 파일은 <code>tools/build_design_docs.py</code>로 함께 만듭니다.</footer>\n    </section>\n  ")
    return head + "\n".join(P) + tail


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    sp = specs()
    OUT_MD.write_text(build_md(sp), encoding="utf-8", newline="")
    OUT_HTML.write_text(build_html(sp), encoding="utf-8", newline="")
    print("만듦:", OUT_MD.relative_to(ROOT), "·", OUT_HTML.relative_to(ROOT))


if __name__ == "__main__":
    main()

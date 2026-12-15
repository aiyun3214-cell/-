"""설정과 상수. 비밀값은 코드에 두지 않고 환경변수 이름만 적는다."""
import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent          # 웹사이트\
PROJECT_DIR = BASE_DIR.parent                               # 소성공인\
V2_DIR = PROJECT_DIR / "HTML" / "랜딩_v2"                    # 메인 화면(랜딩·상권 보고서·게시글 만들기). 파일은 여기 한 벌만 둔다

# --- 환경변수 (모두 선택. 없으면 기본값) ---
# SSG_DATABASE_URL : DB 접속 문자열 (기본 SQLite, 웹사이트\data\sosung.db)
# SSG_STORE_CSV    : 상가(상권)정보 CSV 경로 (기본 데이터\광주\...)
# SSG_UNLOCK_ALL   : "1"이면 상세 분석 보고서를 해제 상태로 본다(점검용)
DATABASE_URL = os.environ.get("SSG_DATABASE_URL") or f"sqlite:///{(BASE_DIR / 'data' / 'sosung.db').as_posix()}"

DEFAULT_STORE_CSV = (
    PROJECT_DIR / "데이터" / "광주" / "소상공인시장진흥공단_상가(상권)정보_20260930"
    / "소상공인시장진흥공단_상가(상권)정보_전남광주_202609.csv"
)
STORE_CSV = Path(os.environ.get("SSG_STORE_CSV") or DEFAULT_STORE_CSV)
# 원본 CSV(105MB, 저장소에 없음)가 없으면 저장소에 들어 있는 광주 5개 구 시드를 쓴다.
# 같은 점포 76,445곳이고, 지점명이 없는 점포의 상호만 ***로 가렸다.
SEED_STORE_CSV = BASE_DIR / "data" / "seed" / "stores_gwangju.csv.gz"
if not STORE_CSV.exists() and SEED_STORE_CSV.exists():
    STORE_CSV = SEED_STORE_CSV

DATA_BASE_MONTH = "2026-09"   # 상가(상권)정보 기준 시점
POPULATION_CSV = Path(os.environ.get("SSG_POPULATION_CSV") or BASE_DIR / "data" / "dong_population.csv")

# --- 지역 구분: 시도명이 전 행 같으므로 시군구코드로 가른다 ---
GWANGJU_GU = {
    "12210": "동구",
    "12240": "서구",
    "12270": "남구",
    "12300": "북구",
    "12330": "광산구",
}
# 적재할 지역. 전남을 추가하려면 "전남"을 넣으면 된다(나머지 시군구가 전남).
LOAD_REGIONS = ("광주",)


def region_of(sigungu_code: str) -> str:
    return "광주" if sigungu_code in GWANGJU_GU else "전남"


# --- 분석 상수 (보고서 부록 A) ---
FOOD_LARGE_CODE = "I2"                 # 음식
COMP_SUB_CODES = (                     # 경쟁 강도·입지 계수 대상 소분류 14종
    "I21201", "I20101", "I20107", "I21006", "I21007", "I21001", "I21104",
    "S20701", "S20702", "S20703", "G20405", "P10603", "R10307", "P10501",
)
COMP_RADIUS_M = 300
GRID_SIZE_M = 250
LAT_REF = 35.15                        # 평면 근사 기준 위도
M_PER_DEG = 111194.9                   # 위도 1도당 미터
DIVERSITY_MIN_STORES = 300             # 업종 다양성 순위에 쓰는 최소 점포 수
GRADE_LOW_BELOW = 33                   # 백분위 33 미만 낮음
GRADE_HIGH_FROM = 67                   # 67 이상 높음 (보고서 9.1 임시 기준)


# --- 행정동 보고서 상수 (보고서 「산식과 기준」에 그대로 인쇄된다. 2026-11-27 초안, 미검증) ---
REPORT_LQ_HIGH = 1.5                   # 입지계수가 이 값 이상이면 밀집
REPORT_LQ_LOW = 0.8                    # 이 값 미만이면 희소
REPORT_INFLOW_RATIO = 1 / 3            # 업종 1곳당 주민이 광주 중앙값의 이 비율 미만이면 유입 의존형
REPORT_CELL_M = 150                    # 밀집 구역 격자 한 변(m)
REPORT_CELL_MIN = 3                    # 밀집 구역으로 보는 최소 점포 수
REPORT_NEAR_M = 100                    # 근접 경쟁 반경(m)
REPORT_SAMPLE = ("12210545", "I21201")   # 랜딩 미리보기에 쓰는 동·업종(동구 동명동, 카페)
REPORT_WALK_M_PER_MIN = 67             # 걸음 속도(분당 m, 시속 약 4km). 거리를 '걸어서 몇 분'으로 풀어 쓸 때 쓴다.
# 보고서 지도 바탕 타일. 보는 사람의 브라우저가 직접 받아 온다(서버는 주소만 적는다).
# 기본은 OpenStreetMap 표준 타일(키 없음, 출처 표기 필수, 많은 트래픽에는 쓰지 말라는 이용 정책).
# 실제 서비스에서는 브이월드(인증키 무료 발급)로 바꾸는 것을 권한다. 예:
#   SSG_MAP_TILE_URL=https://api.vworld.kr/req/wmts/1.0.0/<인증키>/white/{z}/{y}/{x}.png
#   SSG_MAP_TILE_ATTR=© 국토교통부 브이월드
# 비우면(SSG_MAP_TILE_URL=none) 바탕 지도 없이 점만 그린다.
REPORT_TILE_URL = os.environ.get("SSG_MAP_TILE_URL") or "https://tile.openstreetmap.org/{z}/{x}/{y}.png"
REPORT_TILE_ATTR = os.environ.get("SSG_MAP_TILE_ATTR") or "© OpenStreetMap contributors"
# 콘텐츠 신청 가격(원, 건당). 시험용 임시값이며 실제 가격은 정해지지 않았다.
# SSG_PRICE_POST(홍보 게시글), SSG_PRICE_REELS(트렌드 릴스)로 바꾼다.
CONTENT_PRICES = {
    "홍보 게시글": int(os.environ.get("SSG_PRICE_POST") or 9900),
    "트렌드 릴스": int(os.environ.get("SSG_PRICE_REELS") or 29000),
}
CONTENT_CHANNELS = {"홍보 게시글": ("인스타그램", "네이버 블로그"), "트렌드 릴스": ("인스타그램",)}
# SSG_CHROME : PDF 변환에 쓸 Chrome/Edge 실행 파일 경로(없으면 자동으로 찾는다)
# 회원이 올린 사진·동영상을 두는 곳(저장소에는 올라가지 않는다). SSG_UPLOAD_DIR로 바꾼다.
UPLOAD_DIR = Path(os.environ.get("SSG_UPLOAD_DIR") or BASE_DIR / "data" / "uploads")


def unlock_all() -> bool:
    return os.environ.get("SSG_UNLOCK_ALL") == "1"

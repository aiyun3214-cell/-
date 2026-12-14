"""카드뉴스 자동 제작 설정. 비밀값(API 키)은 여기에 쓰지 않고 환경변수 ANTHROPIC_API_KEY만 읽는다."""
import os
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE_DIR = HERE.parent.parent                        # 웹사이트 폴더
JOBS_DIR = BASE_DIR / "data" / "cardnews"            # 가게별 작업 폴더 c<캠페인 번호>/ (저장소에는 올라가지 않음)
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
STAFF_ENV = "SSG_STAFF_EMAILS"                       # 팀 담당자 이메일(쉼표로 구분). 이 사람들도 승인할 수 있다.

# ---- 모델: 기본은 claude-opus-5-5. 바꾸려면 환경변수 CARDNEWS_MODEL (예: claude-sonnet-5-5, claude-haiku-5-5)
MODEL = os.environ.get("CARDNEWS_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("CARDNEWS_EFFORT", "medium")          # low | medium | high

# ---- 규칙 4: 비용·속도 ----------------------------------------------------------------
MAX_PHOTOS = 12                    # 한 번에 보낼 사진 수 상한(넘으면 멈춤)
IMG_MAX_SIDE = 768                 # AI에 보내는 사진은 긴 변 768px로 줄여서 보냄(토큰 절약)
IMG_QUALITY = 80
MAX_OUTPUT_TOKENS = 4000           # 응답 길이 상한
MAX_COST_USD = float(os.environ.get("CARDNEWS_MAX_COST_USD", "0.50"))   # 호출 1회 최악 예상 비용이 이걸 넘으면 멈춤
# 입력 100만 토큰당 / 출력 100만 토큰당 달러. 2026-11-03에 확인한 표라서 바뀌었을 수 있음.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
}
PRICE_NOTE = "가격표는 2026-11-03에 확인한 값이라 바뀌었을 수 있습니다."

# ---- 글자 수 상한(1080x1350 카드에서 넘치지 않는 값, 시안 E 기준) ---------------------------
LIMITS = {"headline_line": 11, "name": 14, "line": 40, "chip": 28, "label": 18}

# ---- 규칙 1: 근거 없이 쓰면 안 되는 말. 인용한 사실에 같은 말이 있을 때만 허용 ------------------
CLAIM_WORDS = ["최고", "1위", "유일", "원조", "최초", "최저가", "가장", "제일", "국내 최", "전국",
               "인기", "유명", "맛집", "사랑받", "줄 서", "대기", "추천", "인증", "수상", "백년"]
MIN_OVERLAP = 0.30                 # 문구가 인용한 사실과 글자 조각(2글자)이 이만큼은 겹쳐야 함. 미만이면 경고

"""재고 사진 읽기 설정. 비밀값(API 키)은 여기에 쓰지 않고 환경변수 OPENAI_API_KEY만 읽는다."""
import os

API_URL = "https://api.openai.com/v1/responses"
KEY_ENV = "OPENAI_API_KEY"

MODEL = os.environ.get("STOCK_MODEL", "gpt-6-luna")
EFFORT = os.environ.get("STOCK_EFFORT", "low")          # none | low | medium | high

# ---- 비용·속도 -------------------------------------------------------------
MAX_PHOTOS = 3                     # 한 번에 보낼 사진 수
MAX_UPLOAD_BYTES = 10 * 1024 * 1024
MAX_PIXELS = 40_000_000            # 이보다 큰 사진은 받지 않는다
IMG_MAX_SIDE = 1536                # 글자를 읽어야 해서 카드뉴스(768)보다 크게 보낸다
IMG_QUALITY = 85
MAX_OUTPUT_TOKENS = 2000
MAX_COST_USD = float(os.environ.get("STOCK_MAX_COST_USD", "0.02"))   # 호출 1회 최악 예상 비용 상한
DAILY_PER_MEMBER = int(os.environ.get("STOCK_DAILY_LIMIT", "20"))    # 회원 1명이 하루에 읽을 수 있는 횟수
DAILY_TOTAL = int(os.environ.get("STOCK_DAILY_TOTAL", "200"))        # 사이트 전체 하루 횟수

# 100만 토큰당 달러 (입력, 출력). 2026-12-03에 OpenAI 모델 안내에서 확인.
PRICES = {"gpt-6-luna": (0.10, 0.50)}
# 사진 토큰 어림값: (가로/32 올림) x (세로/32 올림) x 배수. gpt-6-luna의 배수는 안내에 없어 앞 모델 값(1.2)을 가정한다.
PATCH_MULTIPLIER = 1.2

MAX_ITEMS = 50                     # 한 번에 받아들이는 품목 수

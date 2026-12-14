"""Supabase 연결 확인 (읽기 전용).

  1. .env에 SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY가 있는지 확인(값은 출력하지 않음)
  2. 테이블(TABLES 목록)의 건수만 조회(행 데이터는 가져오지 않음)

실행:  .venv\\Scripts\\python.exe data\\check_connection.py
종료 코드: 모두 정상이면 0, 아니면 1.
"""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from dotenv import load_dotenv

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(errors="replace")
    except Exception:
        pass

ROOT = Path(__file__).resolve().parents[1]
TABLES = [  # 31개(2026-12-03): 상가·상권 8, 인구·통계 5, 서비스·콘텐츠 9(신청·결제·마케팅 표 포함), 관리자 4, 자동 수집·분석 5
    "stores", "metric_store_grid", "metric_grid", "metric_competition", "metric_comp_summary",
    "metric_diversity", "metric_lq", "store_road", "dong_population", "data_meta",
    "dong_population_age", "dong_floating_population", "dong_business_stats", "gu_closure_stats",
    "members", "member_sessions", "trend_videos",
    "admin_users", "admin_audit_log", "access_grants", "content_request_events",
    "leads", "content_requests", "content_payments", "campaigns", "campaign_files",
    "analysis_reports", "sns_keyword_stats", "sns_trend_posts", "content_references", "video_trend_reports",
]
_secrets: list[str] = []
_patterns = [
    re.compile(r"eyJ[\w\-]+\.[\w\-]+\.[\w\-]+"),
    re.compile(r"sb_(?:secret|publishable)_[\w\-]+"),
    re.compile(r"[\w\-]+\.supabase\.(?:co|in|net)"),
    re.compile(r"https?://[^\s'\"<>]+"),
]


def scrub(text: object) -> str:
    s = " ".join(str(text).split())
    for sec in _secrets:
        if sec:
            s = s.replace(sec, "***")
    for p in _patterns:
        s = p.sub("***", s)
    return s[:200]


def main() -> int:
    load_dotenv(ROOT / ".env")
    url = os.getenv("SUPABASE_URL", "").strip()
    key = os.getenv("SUPABASE_SERVICE_ROLE_KEY", "").strip()
    _secrets.extend([url, key])

    print(f"SUPABASE_URL: {'있음' if url else '없음'}")
    print(f"SUPABASE_SERVICE_ROLE_KEY: {'있음' if key else '없음'}")
    if not (url and key):
        print(".env 파일을 만들고 두 값을 채워 주세요 (.env.example 참고).")
        return 1

    try:
        from supabase import create_client

        client = create_client(url, key)
    except Exception as e:  # noqa: BLE001
        print(f"클라이언트 생성 실패: {scrub(e)}")
        return 1

    ok = True
    for t in TABLES:
        try:
            res = client.table(t).select("*", count="exact").limit(0).execute()   # id가 없는 표(stores 등)도 세도록 *
            print(f"  {t}: 정상 (행 {res.count}개)")
        except Exception as e:  # noqa: BLE001
            ok = False
            print(f"  {t}: 실패 - {scrub(e)}")
            if "does not exist" in str(e) or "PGRST205" in str(e):
                print("    -> 테이블이 없습니다. supabase/migrations/*.sql 을 SQL Editor에서 먼저 실행하세요.")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())

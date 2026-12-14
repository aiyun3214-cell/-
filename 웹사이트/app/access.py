"""열람 권한.

- 상권 분석 요약(1쪽): 누구나 본다.
- 상세 분석 보고서(동 단위 5쪽, 구 단위 상세 영역): 로그인한 회원이 본다.
  회원가입 이전 방식인 무료 신청자(쿠키 ssg_lead나 주소의 key)도 그대로 본다.
  점검용으로 서버 설정(SSG_UNLOCK_ALL=1)을 주면 신청 없이도 열린다.
- 유저 페이지(/app 아래)와 콘텐츠 신청: 무료 신청을 마친 사람만 쓴다.
- 돈을 받는 것은 콘텐츠 신청뿐이다(routers/pay.py의 테스트 결제. 실제 결제는 일어나지 않는다).
"""
from fastapi import Request
from sqlalchemy.orm import Session

from .config import unlock_all
from .members import member_of
from .models import Lead

LEAD_COOKIE = "ssg_lead"
LEAD_COOKIE_DAYS = 30


def lead_of(request: Request, db: Session) -> Lead | None:
    """열람 키로 신청자를 찾는다. 없거나 틀리면 None."""
    token = request.query_params.get("key") or request.cookies.get(LEAD_COOKIE)
    if not token or len(token) > 64:
        return None
    return db.query(Lead).filter(Lead.access_token == token).first()


def detail_unlocked(request: Request, db: Session) -> bool:
    """상세 분석 보고서를 볼 수 있는가(신청자이거나 점검용 전체 해제)."""
    return unlock_all() or member_of(request, db) is not None or lead_of(request, db) is not None

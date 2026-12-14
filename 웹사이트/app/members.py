"""회원 가입·로그인. 비밀번호는 PBKDF2-SHA256 해시로만 저장하고, 로그인 상태는 DB의 세션 표와 쿠키로 확인한다."""
import hashlib
import hmac
import secrets

from fastapi import Request
from sqlalchemy.orm import Session

from .models import Member, MemberSession

MEMBER_COOKIE = "ssg_member"
MEMBER_COOKIE_DAYS = 30
_ITERATIONS = 240_000


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITERATIONS).hex()
    return f"pbkdf2_sha256${_ITERATIONS}${salt}${digest}"


def check_password(password: str, stored: str) -> bool:
    try:
        _, iterations, salt, digest = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations)).hex()
    except ValueError:
        return False
    return hmac.compare_digest(got, digest)


def member_of(request: Request, db: Session) -> Member | None:
    """쿠키로 로그인한 회원을 찾는다. 없으면 None."""
    token = request.cookies.get(MEMBER_COOKIE)
    if not token or len(token) > 64:
        return None
    row = db.get(MemberSession, token)
    return db.get(Member, row.member_id) if row else None


def start_session(db: Session, member: Member, response) -> None:
    token = secrets.token_urlsafe(32)
    db.add(MemberSession(token=token, member_id=member.id))
    db.commit()
    response.set_cookie(MEMBER_COOKIE, token, max_age=MEMBER_COOKIE_DAYS * 86400, httponly=True, samesite="lax")


def end_session(request: Request, db: Session, response) -> None:
    token = request.cookies.get(MEMBER_COOKIE)
    row = db.get(MemberSession, token) if token and len(token) <= 64 else None
    if row:
        db.delete(row)
        db.commit()
    response.delete_cookie(MEMBER_COOKIE)

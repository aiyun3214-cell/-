"""회원 가입(/signup), 로그인(/login), 로그아웃(POST /logout).

Supabase 설정(SSG_SUPABASE_URL, SSG_SUPABASE_KEY)이 있으면 가입·비밀번호 확인을 Supabase Auth에 맡기고
(확인 메일 발송 포함), 사이트 DB에는 이름·이메일·Supabase 사용자 ID만 둔다. 설정이 없으면 사이트 DB의 자체 계정을 쓴다.
로그인 상태는 어느 쪽이든 사이트의 세션 쿠키(ssg_member)로 확인한다.
"""
import os

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from .. import supa
from ..db import get_db
from ..members import check_password, end_session, hash_password, member_of, start_session
from ..models import Campaign, Member
from .pages import EMAIL_RE, _ctx, templates

router = APIRouter()


def _page(request, db, mode, form=None, errors=(), status_code=200, notice=""):
    return templates.TemplateResponse(request, "auth.html", _ctx(
        request, db, mode=mode, form=form or {}, errors=list(errors), notice=notice,
        email_check=supa.configured()), status_code=status_code)


def _confirm_url(request: Request) -> str:
    """확인 메일의 링크가 돌아올 주소. SSG_PUBLIC_URL이 없으면 지금 접속한 주소로 만든다.
    Supabase 프로젝트의 Redirect URLs에 이 주소가 등록되어 있어야 한다."""
    base = (os.environ.get("SSG_PUBLIC_URL") or "").rstrip("/")
    if not base:
        proto = request.headers.get("x-forwarded-proto") or request.url.scheme
        base = f"{proto}://{request.headers.get('host') or request.url.netloc}"
    return base + "/login?confirmed=1"


def _upsert(db: Session, email: str, name: str, supabase_id: str | None) -> Member:
    """Supabase가 확인한 사람을 사이트 DB의 회원으로 맞춘다."""
    member = (db.query(Member).filter(Member.supabase_id == supabase_id).first() if supabase_id else None) \
        or db.query(Member).filter(Member.email == email).first()
    if member is None:
        member = Member(email=email, name=name or email.split("@")[0], password_hash="")
        db.add(member)
    if supabase_id:
        member.supabase_id = supabase_id
    if name:
        member.name = name
    db.commit()
    return member


def _after_login(db: Session, member: Member) -> str:
    """처음이면 지역·업종 고르기로, 아니면 내 페이지로."""
    return "/app" if db.query(Campaign).filter(Campaign.member_id == member.id).first() else "/app/new"


@router.get("/signup")
def signup_page(request: Request, db: Session = Depends(get_db)):
    if member_of(request, db):
        return RedirectResponse("/app", status_code=303)
    return _page(request, db, "signup")


@router.post("/signup")
def signup(request: Request, name: str = Form(""), email: str = Form(""), password: str = Form(""),
           agree: str = Form(""), db: Session = Depends(get_db)):
    name, email = name.strip(), email.strip().lower()
    errors = []
    if not name or len(name) > 50:
        errors.append("이름을 입력해 주세요.")
    if len(email) > 120 or not EMAIL_RE.match(email):
        errors.append("이메일 형식을 확인해 주세요.")
    if not 8 <= len(password) <= 72:
        errors.append("비밀번호는 8자 이상 72자 이하로 정해 주세요.")
    if agree != "1":
        errors.append("개인정보 수집·이용에 동의해 주세요.")
    form = {"name": name, "email": email}
    if errors:
        return _page(request, db, "signup", form, errors, 400)

    if supa.configured():
        try:
            supabase_id, signed_in = supa.sign_up(email, password, name, _confirm_url(request))
        except supa.SupaError as e:
            return _page(request, db, "signup", form, [str(e)], 400)
        if not signed_in:      # 확인 메일을 보냈다. 링크를 누른 뒤 로그인하면 그때 회원으로 맞춘다.
            return templates.TemplateResponse(request, "auth_sent.html", _ctx(request, db, email=email))
        member = _upsert(db, email, name, supabase_id)
    else:
        if db.query(Member).filter(Member.email == email).first():
            return _page(request, db, "signup", form, ["이미 가입한 이메일입니다. 로그인해 주세요."], 400)
        member = Member(name=name, email=email, password_hash=hash_password(password))
        db.add(member)
        db.commit()
    resp = RedirectResponse("/app/new", status_code=303)     # 가입 직후 지역·업종 고르기로
    start_session(db, member, resp)
    return resp


@router.post("/signup/resend")
def signup_resend(request: Request, email: str = Form(""), db: Session = Depends(get_db)):
    email = email.strip().lower()
    note = "확인 메일을 다시 보냈습니다."
    if supa.configured() and len(email) <= 120 and EMAIL_RE.match(email):
        try:
            supa.resend(email, _confirm_url(request))
        except supa.SupaError as e:
            note = str(e)
    return templates.TemplateResponse(request, "auth_sent.html", _ctx(request, db, email=email, note=note))


@router.get("/login")
def login_page(request: Request, confirmed: str = "", db: Session = Depends(get_db)):
    if member_of(request, db):
        return RedirectResponse("/app", status_code=303)
    return _page(request, db, "login",
                 notice="이메일 확인이 끝났습니다. 가입한 이메일과 비밀번호로 로그인해 주세요." if confirmed else "")


@router.post("/login")
def login(request: Request, email: str = Form(""), password: str = Form(""), db: Session = Depends(get_db)):
    email = email.strip().lower()
    bad = "이메일 또는 비밀번호가 맞지 않습니다."
    if len(email) > 120 or not EMAIL_RE.match(email) or not password or len(password) > 100:
        return _page(request, db, "login", {"email": email}, [bad], 400)
    if supa.configured():
        try:
            user = supa.sign_in(email, password)
        except supa.SupaError as e:
            return _page(request, db, "login", {"email": email}, [str(e)], 400)
        member = _upsert(db, user["email"], user["name"], user["id"])
    else:
        member = db.query(Member).filter(Member.email == email).first()
        if not member or not member.password_hash or not check_password(password, member.password_hash):
            return _page(request, db, "login", {"email": email}, [bad], 400)
    resp = RedirectResponse(_after_login(db, member), status_code=303)
    start_session(db, member, resp)
    return resp


@router.post("/logout")
def logout(request: Request, db: Session = Depends(get_db)):
    resp = RedirectResponse("/", status_code=303)
    end_session(request, db, resp)
    return resp

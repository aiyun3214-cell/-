"""카드뉴스 확인·승인(회원 전용).

  /app/cards                     내가 볼 수 있는 카드뉴스 목록(가게 주인은 내 것, 팀 담당자는 전부)
  /app/c/<번호>/cards            카드 확인 + 승인 / 승인 취소
  /app/c/<번호>/cards/img/<n>.png  카드 이미지(권한 확인 후 제공)

승인할 수 있는 사람
  - 가게 주인(그 마케팅 설정을 만든 회원)
  - 팀 담당자: 환경변수 SSG_STAFF_MEMBER_IDS(회원 번호, 쉼표로 구분)에 있는 회원.
    Supabase 이메일 확인을 쓰는 경우에는 SSG_STAFF_EMAILS(이메일)에 있는 회원도 된다.
    (이메일 확인이 없는 자체 계정에서는 아무 이메일로나 가입할 수 있어서 이메일로는 담당자를 인정하지 않는다.)
승인한 사람은 로그인 정보로 자동 기록된다(이름을 따로 입력하지 않는다). 승인 상태는 카드 그림이 아니라 화면에서 보여 준다.
작업 폴더는 data/cardnews/c<번호>/ (python -m app.cardnews 로 만든다). 저장소에는 올라가지 않는다.
"""
import os
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import FileResponse, RedirectResponse
from sqlalchemy.orm import Session

from .. import supa
from ..cardnews import ai as card_ai
from ..cardnews import approval as A
from ..cardnews import config as CC
from ..cardnews import facts as F
from ..cardnews import render as RD
from ..cardnews.models import content_hash, load_json
from ..db import get_db
from ..members import member_of
from ..models import Campaign, Member
from .pages import _ctx, templates

router = APIRouter()


def _csv(name: str) -> set:
    return {x.strip().lower() for x in os.environ.get(name, "").split(",") if x.strip()}


def is_staff(member: Member) -> bool:
    if str(member.id) in _csv("SSG_STAFF_MEMBER_IDS"):
        return True
    return supa.configured() and member.email.lower() in _csv(CC.STAFF_ENV)


def role_of(member: Member, campaign: Campaign):
    """'owner'(가게 주인) / 'staff'(팀 담당자) / None(권한 없음)"""
    if campaign.member_id == member.id:
        return "owner"
    return "staff" if is_staff(member) else None


def _job(cid: int) -> Path:
    return CC.JOBS_DIR / f"c{cid}"


def _has_job(cid: int) -> bool:
    j = _job(cid)
    return (j / "input.json").exists() and (j / "copy.json").exists()


def _load(cid: int):
    job = _job(cid)
    inp, copy = load_json(job / "input.json"), load_json(job / "copy.json")
    return job, inp, copy


def ensure_rendered(cid: int):
    """카드 파일이 지금의 내용과 맞게 그려져 있도록 한다. 안 맞으면(내용이 바뀜) 다시 그린다."""
    job, inp, copy = _load(cid)
    meta = card_ai.prepare_photos(job, inp)
    st = A.state(job, copy, inp)
    want = {"hash": content_hash(copy, inp), "version": RD.STATE_VERSION}
    sp = job / "out" / "state.json"
    have = load_json(sp) if sp.exists() else None
    if have != want or not (job / "out" / "01.png").exists():
        if any(i[0] == "blocker" for i in F.validate(copy, inp, meta)):
            return job, inp, copy, meta, st, False        # 차단 문제가 있으면 그리지 않는다
        RD.render(job, copy, inp, meta)
    return job, inp, copy, meta, st, True


def _access(request: Request, db: Session, cid: int):
    """(회원, 설정, 역할) 또는 돌려보낼 응답."""
    member = member_of(request, db)
    if not member:
        return RedirectResponse("/login", status_code=303)
    row = db.get(Campaign, cid)
    role = role_of(member, row) if row else None
    if not row or not role:
        return RedirectResponse("/app", status_code=303)
    return member, row, role


@router.get("/app/cards")
def card_list(request: Request, db: Session = Depends(get_db)):
    member = member_of(request, db)
    if not member:
        return RedirectResponse("/login", status_code=303)
    staff = is_staff(member)
    rows = []
    if CC.JOBS_DIR.exists():
        for d in sorted(CC.JOBS_DIR.glob("c[0-9]*")):
            try:
                cid = int(d.name[1:])
            except ValueError:
                continue
            c = db.get(Campaign, cid)
            if not c or not _has_job(cid) or not (staff or c.member_id == member.id):
                continue
            job, inp, copy = _load(cid)
            st = A.state(job, copy, inp)
            rows.append({"cid": cid, "store": inp.get("store_name", ""), "slides": len(copy.get("slides", [])),
                         "status": st["status"], "record": st["record"], "roles": A.ROLES})
    return templates.TemplateResponse(request, "cards_list.html", _ctx(request, db, rows=rows, staff=staff, roles=A.ROLES))


@router.get("/app/c/{cid}/cards")
def card_page(cid: int, request: Request, db: Session = Depends(get_db)):
    got = _access(request, db, cid)
    if isinstance(got, RedirectResponse):
        return got
    member, row, role = got
    if not _has_job(cid):
        return templates.TemplateResponse(request, "cards.html", _ctx(
            request, db, cid=cid, ready=False, role=role, roles=A.ROLES))
    job, inp, copy, meta, st, rendered = ensure_rendered(cid)
    issues = F.validate(copy, inp, meta)
    blockers = [i for i in issues if i[0] == "blocker"]
    warns = [i for i in issues if i[0] == "warn"]
    return templates.TemplateResponse(request, "cards.html", _ctx(
        request, db, cid=cid, ready=True, role=role, roles=A.ROLES, store=inp.get("store_name", ""),
        n=len(copy["slides"]), status=st["status"], record=st["record"], blockers=blockers, warns=warns,
        rendered=rendered, can_approve=bool(blockers == [] and st["status"] != "approved"),
        can_revoke=st["status"] == "approved", stamp=int(os.path.getmtime(job / "out" / "01.png")) if rendered else 0))


@router.post("/app/c/{cid}/cards/approve")
def card_approve(cid: int, request: Request, db: Session = Depends(get_db)):
    got = _access(request, db, cid)
    if isinstance(got, RedirectResponse) or not _has_job(cid):
        return got if isinstance(got, RedirectResponse) else RedirectResponse("/app", status_code=303)
    member, row, role = got
    job, inp, copy = _load(cid)
    meta = card_ai.prepare_photos(job, inp)
    try:
        A.approve(job, copy, inp, meta, {"member_id": member.id, "name": member.name, "email": member.email, "role": role})
    except ValueError:
        pass                                         # 차단 문제가 있으면 승인되지 않고 같은 화면에서 이유가 보인다
    ensure_rendered(cid)
    return RedirectResponse(f"/app/c/{cid}/cards", status_code=303)


@router.post("/app/c/{cid}/cards/revoke")
def card_revoke(cid: int, request: Request, db: Session = Depends(get_db)):
    got = _access(request, db, cid)
    if isinstance(got, RedirectResponse) or not _has_job(cid):
        return got if isinstance(got, RedirectResponse) else RedirectResponse("/app", status_code=303)
    A.revoke(_job(cid))
    ensure_rendered(cid)
    return RedirectResponse(f"/app/c/{cid}/cards", status_code=303)


@router.get("/app/c/{cid}/cards/img/{n}.png")
def card_image(cid: int, n: int, request: Request, db: Session = Depends(get_db)):
    got = _access(request, db, cid)
    if isinstance(got, RedirectResponse):
        return got
    p = _job(cid) / "out" / f"{n:02d}.png"
    if not (0 < n < 100) or not p.exists():
        return RedirectResponse(f"/app/c/{cid}/cards", status_code=303)
    return FileResponse(p, media_type="image/png", headers={"Cache-Control": "no-store"})

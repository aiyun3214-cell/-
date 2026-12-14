"""유저 홈(/app, 합의서 US-01): 콘텐츠 신청 현황, 관심 동·업종 상권 요약, 각 화면으로 가는 바로가기.

무료 신청을 마친 사람만 본다(열람 키 쿠키). 신청 전이면 랜딩의 신청 폼으로 보낸다.
"""
import json

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from .. import queries as Q
from .. import report as R
from ..access import LEAD_COOKIE, LEAD_COOKIE_DAYS, lead_of
from ..members import member_of
from ..config import GWANGJU_GU
from ..db import get_db
from sqlalchemy import func

from ..models import Campaign, CampaignFile, ContentRequest, Payment
from .pages import _dongs, _industry_options, _form_industry, _ctx, templates

router = APIRouter()


@router.get("/app")
def user_home(request: Request, db: Session = Depends(get_db)):
    member = member_of(request, db)
    if member:
        return _member_home(request, db, member)
    lead = lead_of(request, db)
    if not lead:          # 회원도 아니고 예전 방식의 무료 신청자도 아니면 로그인으로
        return RedirectResponse("/login", status_code=303)
    dongs = _dongs(db)
    report = None
    if lead.adong_code:
        try:
            report = R.build(db, lead.adong_code, lead.industry_code)
        except R.ReportError:
            report = None        # 관심 업종이 그 동에 없거나 자료가 아직 없으면 요약 없이 보여 준다
    requests = (db.query(ContentRequest).filter(ContentRequest.lead_id == lead.id)
                .order_by(ContentRequest.id.desc()).all())
    payments = (db.query(Payment).filter(Payment.lead_id == lead.id).order_by(Payment.id.desc()).all())
    code = report["meta"]["industry"]["code"] if report else lead.industry_code
    resp = templates.TemplateResponse(request, "home.html", _ctx(
        request, db, lead=lead, gu_name=GWANGJU_GU.get(lead.sigungu_code, ""), report=report,
        report_query=f"dong={lead.adong_code}&industry={code}",
        requests=requests, payments=payments, gus=Q.gu_list(), ind=_industry_options(db),
        form={"gu": lead.sigungu_code, "dong": lead.adong_code or "",
              "industry": _form_industry(db, lead.industry_code)},
        analysis_query=f"gu={lead.sigungu_code}&{'sub' if lead.industry_level == 'sub' else 'large'}={lead.industry_code}",
        dong_json=json.dumps(dongs, ensure_ascii=False)))
    if request.query_params.get("key"):      # 메일·문자의 링크로 들어온 신청자는 쿠키를 심어 준다
        resp.set_cookie(LEAD_COOKIE, lead.access_token, max_age=LEAD_COOKIE_DAYS * 86400,
                        httponly=True, samesite="lax")
    return resp


def _member_home(request: Request, db: Session, member):
    """회원의 홈: 만든 마케팅 설정 목록과 이어서 할 단계."""
    from .campaign import PLATFORM_NAMES
    rows = db.query(Campaign).filter(Campaign.member_id == member.id).order_by(Campaign.id.desc()).all()
    counts = dict(db.query(CampaignFile.campaign_id, func.count(CampaignFile.id))
                  .filter(CampaignFile.campaign_id.in_([r.id for r in rows] or [0]))
                  .group_by(CampaignFile.campaign_id).all())

    def step(c):
        if c.status == "자료 접수":
            return "done"
        if not c.platforms:
            return "platforms"
        if not c.media_type:
            return "media"
        if c.media_type == "동영상" and not c.video_source:
            return "video"
        return "upload"
    return templates.TemplateResponse(request, "member_home.html", _ctx(
        request, db, member=member, campaigns=rows, counts=counts, gu_names=GWANGJU_GU,
        platform_names=PLATFORM_NAMES, next_step={r.id: step(r) for r in rows}))

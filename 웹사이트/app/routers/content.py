"""콘텐츠 신청(합의서 US-05, US-06): 신청 폼(/app/content/new)과 내 신청 현황(/app/content).

무료 신청을 마친 사람만 쓴다. 신청을 넣으면 '결제 대기'로 저장하고 테스트 결제 화면(routers/pay.py)으로 보낸다.
결제가 끝나면 '접수'가 되고, 그 뒤 제작·게시 상태는 관리자 쪽에서 바꾼다(관리자 화면은 아직 없다).
"""
from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..access import lead_of
from ..config import CONTENT_CHANNELS, CONTENT_PRICES
from ..db import get_db
from ..models import ContentRequest
from ..trends.models import TrendVideo
from .pages import _ctx, templates

router = APIRouter()
TO_APPLY = "/?need=app#apply"


def _trends(db: Session) -> list:
    return db.query(TrendVideo).filter(TrendVideo.rank.isnot(None)).order_by(TrendVideo.rank).all()


def _form_ctx(request: Request, db: Session, lead, form: dict, errors=()):
    return _ctx(request, db, lead=lead, form=form, errors=list(errors), prices=CONTENT_PRICES,
                channels=CONTENT_CHANNELS, trends=_trends(db))


@router.get("/app/content")
def content_list(request: Request, db: Session = Depends(get_db)):
    lead = lead_of(request, db)
    if not lead:
        return RedirectResponse(TO_APPLY, status_code=303)
    rows = (db.query(ContentRequest).filter(ContentRequest.lead_id == lead.id)
            .order_by(ContentRequest.id.desc()).all())
    return templates.TemplateResponse(request, "content_list.html", _ctx(request, db, lead=lead, rows=rows))


@router.get("/app/content/new")
def content_new(request: Request, kind: str = "", trend: int | None = None, db: Session = Depends(get_db)):
    lead = lead_of(request, db)
    if not lead:
        return RedirectResponse(TO_APPLY, status_code=303)
    if trend is not None:
        kind = "트렌드 릴스"
    form = {"kind": kind if kind in CONTENT_PRICES else "홍보 게시글", "trend": trend, "channel": "인스타그램"}
    return templates.TemplateResponse(request, "content_new.html", _form_ctx(request, db, lead, form))


@router.post("/app/content/new")
def content_create(request: Request, kind: str = Form(""), channel: str = Form(""),
                   store_name: str = Form(""), note: str = Form(""), trend: str = Form(""),
                   db: Session = Depends(get_db)):
    lead = lead_of(request, db)
    if not lead:
        return RedirectResponse(TO_APPLY, status_code=303)
    store_name, note = store_name.strip(), note.strip()
    trend_id = int(trend) if trend.isdigit() else None
    errors = []
    if kind not in CONTENT_PRICES:
        errors.append("만들 콘텐츠를 선택해 주세요.")
    elif channel not in CONTENT_CHANNELS[kind]:
        errors.append(f"{kind}은(는) {', '.join(CONTENT_CHANNELS[kind])}에만 올릴 수 있습니다.")
    if not store_name or len(store_name) > 60:
        errors.append("가게 이름을 입력해 주세요.")
    if not note or len(note) > 1000:
        errors.append("알리고 싶은 내용을 1,000자 안으로 적어 주세요.")
    if trend_id is not None and (kind != "트렌드 릴스" or not db.get(TrendVideo, trend_id)):
        trend_id = None            # 릴스가 아니거나 없는 영상이면 형식 선택을 버린다
    if errors:
        form = {"kind": kind, "channel": channel, "store_name": store_name, "note": note, "trend": trend_id}
        return templates.TemplateResponse(request, "content_new.html",
                                          _form_ctx(request, db, lead, form, errors), status_code=400)
    row = ContentRequest(lead_id=lead.id, requester_name=lead.name, contact=lead.phone or lead.email,
                         content_type=kind, sigungu_code=lead.sigungu_code, industry_name=lead.industry_name,
                         note=note, status="결제 대기", channel=channel, store_name=store_name,
                         trend_id=trend_id, amount=CONTENT_PRICES[kind])
    db.add(row)
    db.commit()
    return RedirectResponse(f"/app/pay?request={row.id}", status_code=303)

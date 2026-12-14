"""콘텐츠 신청 테스트 결제: 결제 화면(/app/pay), 결제 처리(POST /app/pay), 결제 완료(/app/pay/done).

졸업 프로젝트 시연용이다. 결제 대행사와 연결하지 않고 카드 번호도 받지 않는다.
'테스트 결제하기'를 누르면 content_payments에 기록만 남기고 신청 건을 '접수'로 바꾼다.
"""
import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..access import lead_of
from ..db import get_db
from ..models import ContentRequest, Payment
from .pages import _ctx, templates

router = APIRouter()
METHODS = ("신용·체크카드", "간편결제", "계좌이체")


def _mine(request: Request, db: Session, request_id):
    """(신청자, 그 사람의 신청 건). 남의 신청 건이면 건은 None."""
    lead = lead_of(request, db)
    row = db.get(ContentRequest, request_id) if lead and request_id else None
    return lead, row if row is not None and row.lead_id == lead.id else None


@router.get("/app/pay")
def pay_page(request: Request, request_id: int | None = None, db: Session = Depends(get_db)):
    request_id = request_id or (int(v) if (v := request.query_params.get("request", "")).isdigit() else None)
    lead, row = _mine(request, db, request_id)
    if not lead:
        return RedirectResponse("/?need=app#apply", status_code=303)
    if not row or row.status != "결제 대기":      # 없거나 이미 결제한 신청은 현황으로 보낸다
        return RedirectResponse("/app/content", status_code=303)
    return templates.TemplateResponse(request, "pay.html", _ctx(
        request, db, row=row, methods=METHODS, errors=[]))


@router.post("/app/pay")
def pay_submit(request: Request, request_id: int = Form(0), method: str = Form(""), agree: str = Form(""),
               db: Session = Depends(get_db)):
    lead, row = _mine(request, db, request_id)
    if not lead:
        return RedirectResponse("/?need=app#apply", status_code=303)
    if not row or row.status != "결제 대기":
        return RedirectResponse("/app/content", status_code=303)
    errors = []
    if method not in METHODS:
        errors.append("결제 수단을 선택해 주세요.")
    if agree != "1":
        errors.append("테스트 결제 안내에 동의해 주세요.")
    if errors:
        return templates.TemplateResponse(request, "pay.html", _ctx(
            request, db, row=row, methods=METHODS, errors=errors, method=method), status_code=400)
    order_no = f"T{datetime.now():%Y%m%d}-{secrets.randbelow(10**6):06d}"
    db.add(Payment(order_no=order_no, lead_id=lead.id, request_id=row.id, item=f"{row.content_type} 제작",
                   amount=row.amount, method=method))
    row.status = "접수"
    db.commit()
    return RedirectResponse(f"/app/pay/done?order={order_no}", status_code=303)


@router.get("/app/pay/done")
def pay_done(request: Request, order: str = "", db: Session = Depends(get_db)):
    lead = lead_of(request, db)
    pay = db.query(Payment).filter(Payment.order_no == order).first() if lead else None
    if not pay or pay.lead_id != lead.id:      # 남의 주문 번호로는 볼 수 없다
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "pay_done.html", _ctx(
        request, db, pay=pay, row=db.get(ContentRequest, pay.request_id)))

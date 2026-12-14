"""재고 입력(회원 전용): /app/stock

  직접 입력이 기본이다. 사진을 올리면 GPT가 읽어 확인 화면의 칸을 채우고,
  회원이 확인하고 고친 값만 저장한다. 사진은 저장하지 않는다.
"""
import math
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from ..db import get_db
from ..members import member_of
from ..models import StockItem, StockRead
from ..stock import config as C
from ..stock import reader
from .pages import _ctx, templates

router = APIRouter()
EXTRA_ROWS = 3          # 확인 화면에서 직접 더 적을 수 있는 빈 줄


def _render(request, db, name, member, status_code=200, **extra):
    return templates.TemplateResponse(request, name, _ctx(request, db, member=member, **extra), status_code=status_code)


def _latest(db: Session, member_id: int):
    last = (db.query(StockItem).filter(StockItem.member_id == member_id)
            .order_by(StockItem.id.desc()).first())
    if not last:
        return []
    return (db.query(StockItem).filter(StockItem.member_id == member_id, StockItem.batch == last.batch)
            .order_by(StockItem.id).all())


def _home(request, db, member, errors=(), status_code=200, saved=False):
    return _render(request, db, "stock.html", member, status_code=status_code, errors=list(errors), saved=saved,
                   items=_latest(db, member.id), ai_on=reader.enabled(), max_photos=C.MAX_PHOTOS)


def _review(request, db, member, rows, source, warnings=(), kind="", errors=(), status_code=200):
    rows = list(rows) + [{"name": "", "quantity": "", "unit": "", "expiry": "", "note": "", "unsure": False}
                         for _ in range(EXTRA_ROWS)]
    return _render(request, db, "stock_review.html", member, status_code=status_code, rows=rows, source=source,
                   warnings=list(warnings), kind_name=reader.KIND_NAMES.get(kind, ""), errors=list(errors))


@router.get("/app/stock")
def stock_page(request: Request, saved: int = 0, db: Session = Depends(get_db)):
    member = member_of(request, db)
    if not member:
        return RedirectResponse("/login", status_code=303)
    return _home(request, db, member, saved=bool(saved))


@router.get("/app/stock/new")
def stock_manual(request: Request, db: Session = Depends(get_db)):
    member = member_of(request, db)
    if not member:
        return RedirectResponse("/login", status_code=303)
    # 지난번 품목 이름을 미리 채워 두면 수량만 적으면 된다
    rows = [{"name": x.name, "quantity": "", "unit": x.unit or "", "expiry": "", "note": "", "unsure": False}
            for x in _latest(db, member.id)]
    return _review(request, db, member, rows, "manual")


@router.post("/app/stock/read")
def stock_read(request: Request, photos: list[UploadFile] = File(default=[]), db: Session = Depends(get_db)):
    member = member_of(request, db)
    if not member:
        return RedirectResponse("/login", status_code=303)
    files = [p for p in photos if p.filename]
    if not files:
        return _home(request, db, member, ["사진을 골라 주세요."], 400)
    if len(files) > C.MAX_PHOTOS:
        return _home(request, db, member, [f"사진은 한 번에 {C.MAX_PHOTOS}장까지입니다."], 400)
    if not reader.enabled():
        return _home(request, db, member, ["사진 읽기가 아직 켜지지 않았습니다. 직접 입력해 주세요."], 503)
    since = datetime.utcnow() - timedelta(days=1)
    mine = db.query(StockRead).filter(StockRead.member_id == member.id, StockRead.created_at >= since).count()
    total = db.query(StockRead).filter(StockRead.created_at >= since).count()
    if mine >= C.DAILY_PER_MEMBER or total >= C.DAILY_TOTAL:
        return _home(request, db, member, ["오늘 사진 읽기 횟수를 모두 썼습니다. 직접 입력해 주세요."], 429)
    # 호출 전에 횟수를 먼저 적어, 동시에 여러 번 눌러도 상한을 넘지 않게 한다
    log = StockRead(member_id=member.id, photos=len(files))
    db.add(log)
    db.commit()
    try:
        blobs = [p.file.read(C.MAX_UPLOAD_BYTES + 1) for p in files]
        result, usage = reader.read_photos(blobs)
    except reader.StockError as e:
        usage = getattr(e, "usage", None)
        if usage:
            log.input_tokens, log.output_tokens, log.cost_usd = usage["input_tokens"], usage["output_tokens"], usage["cost_usd"]
        else:
            db.delete(log)          # AI를 부르기 전에 걸린 경우는 횟수에서 뺀다
        db.commit()
        return _home(request, db, member, [str(e)], 400)
    log.input_tokens, log.output_tokens, log.cost_usd = usage["input_tokens"], usage["output_tokens"], usage["cost_usd"]
    db.commit()
    rows = [{**x, "quantity": "" if x["quantity"] is None else f"{x['quantity']:g}"} for x in result["items"]]
    return _review(request, db, member, rows, "photo", result["warnings"], result["kind"])


@router.post("/app/stock/save")
async def stock_save(request: Request, db: Session = Depends(get_db)):
    member = member_of(request, db)
    if not member:
        return RedirectResponse("/login", status_code=303)
    form = await request.form()
    source = "photo" if form.get("source") == "photo" else "manual"
    cols = {k: form.getlist(k) for k in ("name", "quantity", "unit", "expiry")}
    rows, good, errors = [], [], []
    for i in range(min(len(cols["name"]), C.MAX_ITEMS + EXTRA_ROWS)):
        get = lambda k: str(cols[k][i]).strip() if i < len(cols[k]) else ""
        name, qty, unit, expiry = get("name")[:40], get("quantity")[:12], get("unit")[:10], get("expiry")[:30]
        if not name:
            if qty:
                errors.append("수량만 있고 품목 이름이 없는 줄이 있습니다.")
                rows.append({"name": "", "quantity": qty, "unit": unit, "expiry": expiry, "note": "", "unsure": True})
            continue
        try:
            value = float(qty.replace(",", ""))
            if not (math.isfinite(value) and 0 <= value <= 100000):
                raise ValueError
        except ValueError:
            errors.append(f"‘{name}’의 남은 수량을 숫자로 적어 주세요.")
            rows.append({"name": name, "quantity": qty, "unit": unit, "expiry": expiry, "note": "", "unsure": True})
            continue
        rows.append({"name": name, "quantity": qty, "unit": unit, "expiry": expiry, "note": "", "unsure": False})
        good.append((name, value, unit, expiry))
    if not good and not errors:
        errors.append("품목을 한 줄 이상 적어 주세요.")
    if errors:
        return _review(request, db, member, rows, source, errors=errors, status_code=400)
    batch = secrets.token_hex(8)
    db.add_all([StockItem(member_id=member.id, batch=batch, source=source, name=n, quantity=q, unit=u or None,
                          expiry=x or None) for n, q, u, x in good])
    db.commit()
    return RedirectResponse("/app/stock?saved=1", status_code=303)

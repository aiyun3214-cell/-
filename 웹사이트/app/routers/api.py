"""JSON API. 무료 지표는 누구나, 상세 보고서는 해제된 경우만."""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from .. import queries as Q
from ..access import detail_unlocked
from ..config import GWANGJU_GU
from ..db import get_db

router = APIRouter(tags=["analysis"])


def _scope(db: Session, gu: str, large, mid, sub):
    if gu not in GWANGJU_GU:
        raise HTTPException(422, "구를 선택해 주세요.")
    return Q.resolve_selection(db, large, mid, sub)


@router.get("/meta")
def meta(db: Session = Depends(get_db)):
    cat = Q.categories(db)
    return {"gu": Q.gu_list(), "large": cat["large"], "mid": cat["mid"], "sub": cat["sub"],
            "data": Q.data_meta(db)}


@router.get("/analysis")
def analysis_free(request: Request, gu: str, large: str | None = None, mid: str | None = None,
                  sub: str | None = None, db: Session = Depends(get_db)):
    sel = _scope(db, gu, large, mid, sub)
    return {
        "selection": sel,
        "overview": Q.gu_overview(db, gu),
        "selected": Q.selection_summary(db, gu, sel),
        "large_composition": Q.large_composition(db, gu),
        "food_mid_composition": Q.food_mid_composition(db, gu),
        "competition": Q.competition_line(db, gu, sel["sub"]),
        "competition_available": bool(sel["sub"] and sel["sub"] in Q.COMP_SUB_CODES),
        "detail_unlocked": detail_unlocked(request, db),
    }


@router.get("/analysis/detail")
def analysis_detail(request: Request, gu: str, large: str | None = None, mid: str | None = None,
                    sub: str | None = None, db: Session = Depends(get_db)):
    sel = _scope(db, gu, large, mid, sub)
    if not detail_unlocked(request, db):
        raise HTTPException(403, "상세 분석 보고서는 무료 신청 후 볼 수 있습니다.")
    return Q.detail_report(db, gu, sel)

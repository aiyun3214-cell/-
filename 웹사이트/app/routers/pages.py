"""화면: 랜딩, 무료 신청, 신청 직후 요약, 상권분석."""
import json
import re
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from .. import queries as Q
from .. import report as R
from .. import supa
from ..access import LEAD_COOKIE, LEAD_COOKIE_DAYS, detail_unlocked
from ..config import COMP_SUB_CODES, GWANGJU_GU, V2_DIR
from ..db import get_db
from ..members import member_of
from ..models import Lead

router = APIRouter()
templates = Jinja2Templates(directory=str(Path(__file__).resolve().parent.parent / "templates"))
templates.env.filters["num"] = lambda v: "-" if v is None else f"{int(v):,}"
templates.env.filters["med"] = lambda v: "-" if v is None else (
    f"{int(v)}" if float(v) == int(v) else f"{float(v):.1f}")
templates.env.filters["dec"] = lambda v, d=1: "-" if v is None else f"{float(v):.{d}f}"

PHONE_RE = re.compile(r"^0\d{8,10}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
LIMITATIONS = [
    "점포가 많다고 장사가 잘 된다는 뜻은 아닙니다. 매출과 폐업 정보가 없어 어떤 가게가 오래 가는지는 알 수 없습니다.",
    "같은 업종이 적다고 기회라는 뜻도 아닙니다. 수요가 적어서일 수 있으니 인구·유동인구와 함께 보셔야 합니다.",
    "경쟁 강도 등급은 점포 수 기준 상대 위치입니다. 수요 대비 포화 정도를 뜻하지 않습니다.",
    "2026-09 한 시점의 자료라 새로 생기고 사라지는 흐름은 볼 수 없습니다.",
    "업종은 표준 분류 기준이라 '브런치 카페', '프랜차이즈 여부' 같은 구분이 없습니다.",
    "행정동 경계와 실제 상권 경계는 다릅니다. 250m 격자와 반경 300m는 계산을 위한 기준입니다.",
]


def _phone_display(digits: str) -> str:
    """숫자만 남긴 연락처를 010-1234-5678 모양으로 보여 준다. 저장 값은 숫자 그대로 둔다."""
    if not digits.isdigit() or not 9 <= len(digits) <= 11:
        return digits
    a = 2 if digits.startswith("02") else 3
    return f"{digits[:a]}-{digits[a:-4]}-{digits[-4:]}"


def _ctx(request: Request, db: Session, **extra):
    return {"request": request, "data": Q.data_meta(db), "limitations": LIMITATIONS,
            "me": member_of(request, db), **extra}       # me: 로그인한 회원(위쪽 메뉴의 로그아웃 표시에 쓴다)


def _dongs(db: Session) -> dict:
    """{구 코드: [{code, name}]}. 인구 자료가 아직 적재되지 않았으면 빈 목록."""
    try:
        return R.dong_options(db)
    except Exception:
        return {}


def _industry_options(db: Session) -> dict:
    cat = Q.categories(db)
    subs = [s for s in cat["sub"] if s["analyzable"]]
    order = {c: i for i, c in enumerate(COMP_SUB_CODES)}
    subs.sort(key=lambda s: order[s["code"]])
    return {"subs": subs, "larges": cat["large"]}


def _parse_industry(db: Session, value: str):
    """'sub:CODE' 또는 'large:CODE' -> (level, code, name) 또는 None."""
    cat = Q.categories(db)
    level, _, code = (value or "").partition(":")
    if level == "sub" and code in COMP_SUB_CODES and code in cat["_sub"]:
        return "sub", code, cat["_sub"][code]["name"]
    if level == "large" and code in cat["_large"]:
        return "large", code, cat["_large"][code]["name"]
    return None


def _form_industry(db: Session, code: str) -> str:
    """보고서 주소의 업종 코드를 신청 폼의 선택값('sub:…'/'large:…')으로 바꾼다. 폼에 없으면 ''."""
    code = (code or "").rpartition(":")[2]
    for value in (f"sub:{code}", f"large:{code}", f"large:{code[:2]}"):
        if _parse_industry(db, value):
            return value
    return ""


def _free_summary(db: Session, gu: str, industry: tuple):
    level, code, name = industry
    sel = Q.resolve_selection(db, code if level == "large" else None, None,
                              code if level == "sub" else None)
    return {
        "overview": Q.gu_overview(db, gu),
        "selected": Q.selection_summary(db, gu, sel),
        "large_composition": Q.large_composition(db, gu),
        "food_mid_composition": Q.food_mid_composition(db, gu),
        "competition": Q.competition_line(db, gu, sel["sub"]),
        "sel": sel,
        "comp_available": bool(sel["sub"] and sel["sub"] in COMP_SUB_CODES),
    }


# ---------------- 랜딩 / 신청 ----------------
def _landing(request: Request, db: Session, dongs: dict | None = None, form: dict | None = None,
             errors=(), need="", status_code: int = 200):
    """랜딩. 꼭 필요한 것만 둔다: 서비스 한 줄 소개, 쓰는 순서, 올릴 수 있는 곳, 회원가입(landing.html)."""
    from ..members import member_of
    from .campaign import PLATFORMS
    return templates.TemplateResponse(request, "landing.html", _ctx(
        request, db, member=member_of(request, db), platforms=PLATFORMS,
        need_report=need == "report", need_app=need == "app", email_check=supa.configured()),
        status_code=status_code)


@router.get("/")
def landing(request: Request, need: str = "", db: Session = Depends(get_db)):
    # 메인은 랜딩 v2(HTML/랜딩_v2/index.html). 그 폴더가 없는 사본에서만 예전 랜딩을 낸다.
    if (V2_DIR / "index.html").is_file():
        return FileResponse(V2_DIR / "index.html", media_type="text/html; charset=utf-8",
                            headers={"Cache-Control": "no-store"})
    return _landing(request, db, need=need)


@router.post("/apply")
def apply(request: Request, name: str = Form(""), phone: str = Form(""), email: str = Form(""),
          gu: str = Form(""), industry: str = Form(""), dong: str = Form(""),
          db: Session = Depends(get_db)):
    name, phone, email = name.strip(), re.sub(r"[\s-]", "", phone), email.strip()
    errors = []
    if not name or len(name) > 50:
        errors.append("이름을 입력해 주세요.")
    if not phone and not email:
        errors.append("연락처 또는 이메일 중 하나는 입력해 주세요.")
    if phone and not PHONE_RE.match(phone):
        errors.append("연락처는 숫자만 9~11자리로 입력해 주세요. 예: 010-1234-5678")
    if email and (len(email) > 120 or not EMAIL_RE.match(email)):
        errors.append("이메일 형식을 확인해 주세요.")
    if gu not in GWANGJU_GU:
        errors.append("관심 있는 구를 선택해 주세요.")
    ind = _parse_industry(db, industry)
    if not ind:
        errors.append("관심 업종을 선택해 주세요.")
    dongs = _dongs(db)
    if dong and dong not in {d["code"] for d in dongs.get(gu, [])}:
        dong = ""          # 구와 맞지 않는 동은 버린다(구 전체로 처리)
    if errors:
        return _landing(request, db, dongs, {"name": name, "phone": _phone_display(phone), "email": email, "gu": gu,
                                             "dong": dong, "industry": industry},
                        errors=errors, status_code=400)
    dong_name = next((d["name"] for d in dongs.get(gu, []) if d["code"] == dong), None)
    token = secrets.token_urlsafe(24)
    db.add(Lead(name=name, phone=phone or None, email=email or None, region="광주",
                sigungu_code=gu, industry_level=ind[0], industry_code=ind[1],
                industry_name=ind[2], adong_code=dong or None, adong_name=dong_name,
                access_token=token))
    db.commit()
    # 주소에는 구·동·업종만 싣는다(이름·연락처는 싣지 않음). 보고서 열람 키는 쿠키로 준다.
    resp = RedirectResponse(f"/apply/done?gu={gu}&industry={ind[0]}:{ind[1]}"
                            + (f"&dong={dong}" if dong else ""), status_code=303)
    resp.set_cookie(LEAD_COOKIE, token, max_age=LEAD_COOKIE_DAYS * 86400, httponly=True,
                    samesite="lax")
    return resp


@router.get("/apply/done")
def apply_done(request: Request, gu: str = "", industry: str = "", dong: str = "",
               db: Session = Depends(get_db)):
    ind = _parse_industry(db, industry)
    if gu not in GWANGJU_GU or not ind:
        return RedirectResponse("/", status_code=303)
    return templates.TemplateResponse(request, "apply_done.html", _ctx(
        request, db, gu=gu, gu_name=GWANGJU_GU[gu], industry=ind, s=_free_summary(db, gu, ind),
        dong=next((d for d in _dongs(db).get(gu, []) if d["code"] == dong), None)))


# ---------------- 상권분석 ----------------
@router.get("/analysis")
def analysis(request: Request, gu: str = "", large: str = "", mid: str = "", sub: str = "",
             db: Session = Depends(get_db)):
    cat = Q.categories(db)
    ctx = {"gus": Q.gu_list(), "cat": cat, "gu": gu if gu in GWANGJU_GU else "",
           "result": None}
    sel = Q.resolve_selection(db, large, mid, sub)
    ctx["sel"] = sel
    ctx["cat_json"] = json.dumps({"large": cat["large"], "mid": cat["mid"], "sub": cat["sub"]},
                                 ensure_ascii=False)
    if ctx["gu"]:
        ctx["report_dongs"] = _dongs(db).get(gu, [])
        ctx["report_industry"] = sel["sub"] or sel["mid"] or sel["large"] or ""
        unlocked = detail_unlocked(request, db)
        ctx["result"] = {
            "overview": Q.gu_overview(db, gu),
            "selected": Q.selection_summary(db, gu, sel),
            "large_composition": Q.large_composition(db, gu),
            "food_mid_composition": Q.food_mid_composition(db, gu),
            "competition": Q.competition_line(db, gu, sel["sub"]),
            "comp_available": bool(sel["sub"] and sel["sub"] in COMP_SUB_CODES),
            "unlocked": unlocked,
            "detail": Q.detail_report(db, gu, sel) if unlocked else None,
        }
    elif gu:
        ctx["error"] = "구를 다시 선택해 주세요."
    return templates.TemplateResponse(request, "analysis.html", _ctx(request, db, **ctx))

"""마케팅 설정 만들기(회원 전용). 한 단계에 한 가지만 묻는다.

  /app/new                 ① 지역과 업종
  /app/c/<번호>/platforms   ② 마케팅할 플랫폼(여러 개)
  /app/c/<번호>/media       ③ 사진 서비스 / 동영상 서비스
  /app/c/<번호>/video       ③-1 동영상: 사진으로 만들기 / 직접 촬영
  /app/c/<번호>/guide       ④ 촬영 안내(직접 촬영)
  /app/c/<번호>/upload      ④ 사진 또는 동영상 올리기
  /app/c/<번호>/done        여기까지 완료

올린 파일은 data/uploads/_members/<번호>/ 에 서버가 붙인 이름으로 저장한다(저장소에는 올라가지 않는다).
"""
import json
import secrets
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from .. import queries as Q
from ..config import GWANGJU_GU, UPLOAD_DIR
from ..db import get_db
from ..members import member_of
from ..models import Campaign, CampaignFile
from .pages import _ctx, _dongs, _industry_options, _parse_industry, templates

router = APIRouter()

# (키, 이름, 지금 쓸 수 있는가). 쓸 수 없는 플랫폼은 화면에 '개발중'으로 표시하고 고를 수 없다.
PLATFORMS = (
    ("instagram", "인스타그램", True),
    ("naver_blog", "네이버 블로그", True),
    ("threads", "쓰레드", False),
    ("youtube_shorts", "유튜브 쇼츠", False),
    ("tiktok", "틱톡", False),
    ("facebook", "페이스북", False),
    ("kakao_channel", "카카오톡 채널", False),
)
PLATFORM_NAMES = {k: n for k, n, _ in PLATFORMS}
ACTIVE = {k for k, _, on in PLATFORMS if on}
MEDIA_TYPES = ("사진", "동영상")
VIDEO_SOURCES = ("사진으로 만들기", "직접 촬영")

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".webp", ".heic"}
VIDEO_EXT = {".mp4", ".mov", ".webm", ".m4v"}
PHOTO_MAX, PHOTO_MAX_COUNT = 15 * 1024 * 1024, 20        # 사진 1장 15MB, 한 설정에 20장
VIDEO_MAX, VIDEO_MAX_COUNT = 300 * 1024 * 1024, 3        # 동영상 1개 300MB, 한 설정에 3개


def _login(request: Request, db: Session):
    return member_of(request, db)


def _mine(request: Request, db: Session, cid: int):
    """(회원, 그 회원의 설정). 로그인하지 않았으면 (None, None), 남의 설정이면 설정은 None."""
    member = member_of(request, db)
    row = db.get(Campaign, cid) if member else None
    return member, row if row is not None and row.member_id == member.id else None


def _guard(member, row):
    """다음 화면으로 못 가는 경우 보낼 곳. 문제없으면 None."""
    if not member:
        return RedirectResponse("/login", status_code=303)
    if not row:
        return RedirectResponse("/app", status_code=303)
    return None


def _wants_video_file(row: Campaign) -> bool:
    return row.media_type == "동영상" and row.video_source == "직접 촬영"


def _files(db: Session, row: Campaign) -> list:
    return db.query(CampaignFile).filter(CampaignFile.campaign_id == row.id).order_by(CampaignFile.id).all()


def _render(request, db, name, member, row=None, status_code=200, **extra):
    return templates.TemplateResponse(request, name, _ctx(
        request, db, member=member, c=row, platform_names=PLATFORM_NAMES,
        gu_name=GWANGJU_GU.get(row.sigungu_code, "") if row else "", **extra), status_code=status_code)


# ---------------- ① 지역과 업종 ----------------
def _new_ctx(db, form, errors=()):
    return dict(gus=Q.gu_list(), ind=_industry_options(db), form=form, errors=list(errors),
                dong_json=json.dumps(_dongs(db), ensure_ascii=False))


@router.get("/app/new")
def new_page(request: Request, db: Session = Depends(get_db)):
    member = _login(request, db)
    if not member:
        return RedirectResponse("/login", status_code=303)
    return _render(request, db, "campaign_new.html", member, **_new_ctx(db, {}))


@router.post("/app/new")
def new_submit(request: Request, gu: str = Form(""), dong: str = Form(""), industry: str = Form(""),
               db: Session = Depends(get_db)):
    member = _login(request, db)
    if not member:
        return RedirectResponse("/login", status_code=303)
    errors = []
    if gu not in GWANGJU_GU:
        errors.append("가게가 있는 구를 선택해 주세요.")
    ind = _parse_industry(db, industry)
    if not ind:
        errors.append("업종을 선택해 주세요.")
    d = next((x for x in _dongs(db).get(gu, []) if x["code"] == dong), None)
    if errors:
        return _render(request, db, "campaign_new.html", member, status_code=400,
                       **_new_ctx(db, {"gu": gu, "dong": dong, "industry": industry}, errors))
    row = Campaign(member_id=member.id, sigungu_code=gu, adong_code=d["code"] if d else None,
                   adong_name=d["name"] if d else None, industry_code=ind[1], industry_name=ind[2])
    db.add(row)
    db.commit()
    return RedirectResponse(f"/app/c/{row.id}/platforms", status_code=303)


# ---------------- ② 플랫폼 ----------------
@router.get("/app/c/{cid}/platforms")
def platforms_page(cid: int, request: Request, db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    return _guard(member, row) or _render(request, db, "campaign_platforms.html", member, row, platforms=PLATFORMS,
                                          chosen=set((row.platforms or "").split(",")), errors=[])


@router.post("/app/c/{cid}/platforms")
def platforms_submit(cid: int, request: Request, platform: list[str] = Form(default=[]),
                     db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    chosen = [k for k, _, on in PLATFORMS if on and k in platform]     # 개발중인 플랫폼은 보내도 받지 않는다
    if not chosen:
        return _render(request, db, "campaign_platforms.html", member, row, 400, platforms=PLATFORMS,
                       chosen=set(), errors=["마케팅할 플랫폼을 하나 이상 선택해 주세요."])
    row.platforms = ",".join(chosen)
    db.commit()
    return RedirectResponse(f"/app/c/{cid}/media", status_code=303)


# ---------------- ③ 사진 / 동영상 ----------------
@router.get("/app/c/{cid}/media")
def media_page(cid: int, request: Request, db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    if not row.platforms:
        return RedirectResponse(f"/app/c/{cid}/platforms", status_code=303)
    return _render(request, db, "campaign_media.html", member, row, errors=[])


@router.post("/app/c/{cid}/media")
def media_submit(cid: int, request: Request, media_type: str = Form(""), db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    if media_type not in MEDIA_TYPES:
        return _render(request, db, "campaign_media.html", member, row, 400,
                       errors=["사진 서비스와 동영상 서비스 중 하나를 선택해 주세요."])
    row.media_type = media_type
    if media_type == "사진":
        row.video_source = None
    db.commit()
    return RedirectResponse(f"/app/c/{cid}/{'upload' if media_type == '사진' else 'video'}", status_code=303)


@router.get("/app/c/{cid}/video")
def video_page(cid: int, request: Request, db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    if row.media_type != "동영상":
        return RedirectResponse(f"/app/c/{cid}/media", status_code=303)
    return _render(request, db, "campaign_video.html", member, row, errors=[])


@router.post("/app/c/{cid}/video")
def video_submit(cid: int, request: Request, video_source: str = Form(""), db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    if row.media_type != "동영상":
        return RedirectResponse(f"/app/c/{cid}/media", status_code=303)
    if video_source not in VIDEO_SOURCES:
        return _render(request, db, "campaign_video.html", member, row, 400,
                       errors=["동영상을 어떻게 만들지 선택해 주세요."])
    row.video_source = video_source
    db.commit()
    return RedirectResponse(f"/app/c/{cid}/{'guide' if video_source == '직접 촬영' else 'upload'}", status_code=303)


# ---------------- ④ 촬영 안내, 올리기 ----------------
@router.get("/app/c/{cid}/guide")
def guide_page(cid: int, request: Request, db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    if not _wants_video_file(row):
        return RedirectResponse(f"/app/c/{cid}/media", status_code=303)
    return _render(request, db, "campaign_guide.html", member, row)


def _upload_ctx(db, row, errors=()):
    video = _wants_video_file(row)
    return dict(video=video, files=_files(db, row), errors=list(errors),
                max_mb=(VIDEO_MAX if video else PHOTO_MAX) // (1024 * 1024),
                max_count=VIDEO_MAX_COUNT if video else PHOTO_MAX_COUNT,
                accept=",".join(sorted(VIDEO_EXT if video else PHOTO_EXT)))


@router.get("/app/c/{cid}/upload")
def upload_page(cid: int, request: Request, db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    if not row.media_type or (row.media_type == "동영상" and not row.video_source):
        return RedirectResponse(f"/app/c/{cid}/media", status_code=303)
    return _render(request, db, "campaign_upload.html", member, row, **_upload_ctx(db, row))


@router.post("/app/c/{cid}/upload")
async def upload_submit(cid: int, request: Request, files: list[UploadFile] = File(default=[]),
                        db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    if not row.media_type or (row.media_type == "동영상" and not row.video_source):
        return RedirectResponse(f"/app/c/{cid}/media", status_code=303)
    video = _wants_video_file(row)
    kind, allowed = ("동영상", VIDEO_EXT) if video else ("사진", PHOTO_EXT)
    limit, max_count = (VIDEO_MAX, VIDEO_MAX_COUNT) if video else (PHOTO_MAX, PHOTO_MAX_COUNT)
    files = [f for f in files if f.filename]
    have = len(_files(db, row))
    errors = []
    if not files:
        errors.append(f"올릴 {kind}을 선택해 주세요.")
    elif have + len(files) > max_count:
        errors.append(f"{kind}은 한 번에 {max_count}개까지 올릴 수 있습니다. 지금 {have}개가 올라가 있습니다.")
    folder = UPLOAD_DIR / "_members" / str(row.id)
    saved = []
    if not errors:
        folder.mkdir(parents=True, exist_ok=True)
        for f in files:
            ext = Path(f.filename).suffix.lower()
            want = "video/" if video else "image/"
            if ext not in allowed or not (f.content_type or "").startswith(want):
                errors.append(f"{f.filename}: {kind} 파일만 올릴 수 있습니다({', '.join(sorted(allowed))}).")
                continue
            stored = secrets.token_hex(16) + ext          # 원래 이름은 경로에 쓰지 않는다
            size, too_big = 0, False
            with open(folder / stored, "wb") as out:
                while chunk := await f.read(1024 * 1024):
                    size += len(chunk)
                    if size > limit:
                        too_big = True
                        break
                    out.write(chunk)
            if too_big or size == 0:
                (folder / stored).unlink(missing_ok=True)
                errors.append(f"{f.filename}: " + (f"{limit // (1024 * 1024)}MB를 넘습니다." if too_big else "빈 파일입니다."))
                continue
            saved.append(CampaignFile(campaign_id=row.id, kind=kind, stored_name=stored,
                                      original_name=Path(f.filename).name[:200], size=size))
    if saved:
        db.add_all(saved)
        db.commit()
    if errors:
        return _render(request, db, "campaign_upload.html", member, row, 400, **_upload_ctx(db, row, errors))
    return RedirectResponse(f"/app/c/{cid}/upload", status_code=303)


@router.post("/app/c/{cid}/files/{fid}/delete")
def file_delete(cid: int, fid: int, request: Request, db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    f = db.get(CampaignFile, fid)
    if f and f.campaign_id == row.id:
        (UPLOAD_DIR / "_members" / str(row.id) / f.stored_name).unlink(missing_ok=True)
        db.delete(f)
        db.commit()
    return RedirectResponse(f"/app/c/{cid}/upload", status_code=303)


@router.post("/app/c/{cid}/finish")
def finish(cid: int, request: Request, db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    if not _files(db, row):
        return RedirectResponse(f"/app/c/{cid}/upload", status_code=303)
    row.status = "자료 접수"
    db.commit()
    return RedirectResponse(f"/app/c/{cid}/done", status_code=303)


@router.get("/app/c/{cid}/done")
def done_page(cid: int, request: Request, db: Session = Depends(get_db)):
    member, row = _mine(request, db, cid)
    if (stop := _guard(member, row)):
        return stop
    if row.status != "자료 접수":
        return RedirectResponse(f"/app/c/{cid}/upload", status_code=303)
    return _render(request, db, "campaign_done.html", member, row, files=_files(db, row))

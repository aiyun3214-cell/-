"""트렌드 랭킹 API와 연결본 화면.
분석을 실행하는 경로는 두지 않는다(분석 결과는 `python -m app.trends import-analysis`로만 들어간다)."""
import io
import os
import re
from pathlib import Path

import segno
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from .. import guides, phone_common, stores, takes
from ..config import BASE_DIR
from ..db import get_db
from ..landing_page import trends_html
from ..editing import auto
from ..trends import net, service
from ..trends.models import TrendVideo  # noqa: F401  (테이블 등록)

router = APIRouter()        # /api 아래에 붙는다
page_router = APIRouter()   # 화면

LINKED_PAGE = BASE_DIR / "templates" / "sosunggongin_landing.html"
GUIDE_PAGE = BASE_DIR / "templates" / "guide.html"
SHOOT_PAGE = BASE_DIR / "templates" / "shoot.html"
RESULTS_PAGE = BASE_DIR / "templates" / "results.html"
SESSION_RE = re.compile(r"^\d{14}-[a-z0-9]{1,6}$")


class TrendIn(BaseModel):
    url: str = Field(max_length=500)
    field: str | None = Field(default=None, max_length=20)
    rank: int | None = Field(default=None, ge=1, le=999)
    title: str | None = Field(default=None, max_length=300)           # 자동 수집 실패 시 수동 값
    thumbnail_url: str | None = Field(default=None, max_length=500)


def _require_admin(request: Request) -> None:
    """저장은 서버를 대신해 바깥 주소를 여는 요청이라 아무나 못 하게 한다.
    SSG_ADMIN_TOKEN이 있으면 X-Admin-Token 헤더가 같아야 하고, 없으면 같은 PC(127.0.0.1)에서만 받는다."""
    if getattr(request.state, "phone_authed", False):   # 폰 전용 서버(app.phone)에서 암호를 통과한 요청
        return
    token = os.environ.get("SSG_ADMIN_TOKEN")
    if token:
        if request.headers.get("x-admin-token") != token:
            raise HTTPException(403, "권한이 없습니다.")
    elif (request.client.host if request.client else "") not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(403, "이 PC에서만 저장할 수 있습니다.")


@router.post("/trends")
def create_trend(body: TrendIn, request: Request, db: Session = Depends(get_db)):
    _require_admin(request)
    service.ensure_table()
    try:
        row = service.upsert(db, body.url, body.field, body.rank, body.title, body.thumbnail_url)
    except service.NeedManual as e:
        raise HTTPException(422, {"message": str(e), "need_manual": e.missing, "notes": e.notes})
    except net.UrlNotAllowed as e:
        raise HTTPException(400, str(e))
    except net.FetchError as e:
        raise HTTPException(502, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    return service.to_item(row)


@router.get("/trends")
def list_trends(store: str = stores.DEFAULT, db: Session = Depends(get_db)):
    """store: 기준 가게. 가게마다 "우리 가게용으로 바꾸면" 문장과 촬영 가이드가 다르다."""
    service.ensure_table()
    shop = stores.get(store)
    versions = stores.shop_versions(shop["id"])
    items = service.list_items(db)
    for item in items:
        video_id = _video_id(db, item["id"])
        item["has_guide"] = guides.exists(video_id, shop["id"])
        if versions is not None and item.get("analysis"):
            item["analysis"]["shop_version"] = versions.get(video_id)
    return {"items": items, "shop_persona": shop["persona"], "store": shop["id"], "stores": stores.all_stores()}


def _video_id(db: Session, vid: int) -> str:
    row = db.get(TrendVideo, vid)
    return row.video_id if row else ""


def _has_guide(db: Session, vid: int) -> bool:
    return guides.exists(_video_id(db, vid))


@router.get("/trends/{vid}/guide")
def get_guide(vid: int, request: Request, store: str = stores.DEFAULT, db: Session = Depends(get_db)):
    """'이걸로 만들기'에서 보여 주는 촬영 가이드(촬영 지시 + 편집 구성)."""
    service.ensure_table()
    item = service.get_item(db, vid)
    store = stores.normalize(store)
    data = guides.load(_video_id(db, vid), store) if item else None
    if data is None:
        raise HTTPException(404, "이 영상의 촬영 가이드가 아직 없습니다.")
    data["store"] = store
    data["stores"] = stores.all_stores()
    if data["overlay"]:
        data["shoot_url"] = _phone_url(vid, store)
        # 접속 암호는 이 PC에서 보는 화면에만 보여 준다.
        local = ((request.client.host if request.client else "") in ("127.0.0.1", "::1")
                 and not request.headers.get("cf-connecting-ip")
                 and not getattr(request.state, "phone_authed", False))
        if local and phone_common.tunnel_url():
            data["shoot_password"] = phone_common.password()
    keys = ("id", "rank", "field", "title", "source_url", "thumbnail_url", "platform_label")
    return {"reference": {k: item[k] for k in keys}, **data}


@router.get("/trends/{vid}")
def get_trend(vid: int, db: Session = Depends(get_db)):
    service.ensure_table()
    item = service.get_item(db, vid)
    if item is None:
        raise HTTPException(404, "영상을 찾지 못했습니다.")
    item["has_guide"] = _has_guide(db, vid)
    return item


def _store_query(store: str) -> str:
    return "" if store == stores.DEFAULT else f"?store={store}"


def _phone_url(vid: int, store: str = stores.DEFAULT) -> str:
    """폰에서 여는 촬영 화면 주소. 카메라는 보안 연결에서만 열린다.
    폰 전용 서버(scripts/phone_server.py)가 켜져 있으면 그 HTTPS 주소, 아니면 USB 포트 전달을 거친 localhost."""
    base = (os.environ.get("SSG_PHONE_BASE_URL") or phone_common.tunnel_url() or "http://localhost:8000").rstrip("/")
    return f"{base}/shoot/{vid}{_store_query(stores.normalize(store))}"


@page_router.get("/shoot/{vid}/qr.svg")
def shoot_qr(vid: int, store: str = stores.DEFAULT):
    out = io.BytesIO()
    segno.make(_phone_url(vid, store), error="m").save(out, kind="svg", scale=6, border=3, dark="#000", light="#fff")
    return Response(out.getvalue(), media_type="image/svg+xml", headers={"Cache-Control": "no-store"})


@router.get("/trends/{vid}/preview/{shot}.mp4")
def preview_video(vid: int, shot: str, store: str = stores.DEFAULT, db: Session = Depends(get_db)):
    """찍기 전에 보는 컷별 가이드 영상(scripts/build_previews.py가 만든다)."""
    video_id = _video_id(db, vid)
    data = guides.load(video_id, store)
    if data is None or shot not in {s["id"] for s in data["guide"]["shots"]}:
        raise HTTPException(404, "가이드 영상이 없습니다.")
    path = stores.folder(store, "previews") / video_id / f"{shot}.mp4"
    if not path.is_file():
        raise HTTPException(404, "가이드 영상이 없습니다.")
    return FileResponse(path, media_type="video/mp4")


class ReviewIn(BaseModel):
    session: str = Field(max_length=30)
    shot: str = Field(max_length=10)
    take: int = Field(ge=1, le=99)
    passed: bool
    picked: bool


def _take_target(db: Session, vid: int, session: str, shot: str, store: str) -> tuple[str, dict]:
    """영상 ID, 목록 파일 머리말. 회차 이름과 컷 번호를 검사해 파일 경로에 안전한 값만 통과시킨다."""
    video_id = _video_id(db, vid)
    store = stores.normalize(store)
    data = guides.load(video_id, store)
    if data is None:
        raise HTTPException(404, "이 영상의 촬영 가이드가 없습니다.")
    if not SESSION_RE.match(session) or shot not in {s["id"] for s in data["guide"]["shots"]}:
        raise HTTPException(400, "촬영 회차나 컷 번호가 올바르지 않습니다.")
    return video_id, {"trend_id": vid, "store": store, "guide_title": data["guide"]["title"]}


@router.post("/trends/{vid}/takes")
async def upload_take(vid: int, request: Request, session: str, shot: str, take: int, ext: str, total: int,
                      offset: int = 0, width: int = 0, height: int = 0, fps: int = 0, facing: str = "",
                      duration: float = 0, brightness: int = 0, started_at: str = "", store: str = stores.DEFAULT,
                      db: Session = Depends(get_db)):
    """폰이 보낸 원본 영상(본문 그대로). 큰 파일은 offset부터 나눠 보내고, total만큼 모이면 저장한다."""
    _require_admin(request)
    video_id, header = _take_target(db, vid, session, shot, store)
    if ext not in ("mp4", "webm") or not 1 <= take <= 99:
        raise HTTPException(400, "파일 형식이나 테이크 번호가 올바르지 않습니다.")
    if not 0 < total <= takes.MAX_BYTES or not 0 <= offset < total:
        raise HTTPException(400, "파일 크기 값이 올바르지 않습니다.")
    target = takes.folder(video_id, session)
    target.mkdir(parents=True, exist_ok=True)
    name = f"{shot}_T{take:02d}.{ext}"
    part, size = target / (name + ".part"), offset
    if offset and (not part.exists() or part.stat().st_size < offset):
        raise HTTPException(409, "앞부분이 없습니다. 처음부터 다시 보내 주세요.")
    with part.open("r+b" if offset else "wb") as f:
        f.seek(offset)
        async for chunk in request.stream():
            size += len(chunk)
            if size > total:
                raise HTTPException(400, "알려 준 크기보다 많이 보냈습니다.")
            f.write(chunk)
        f.truncate()
    if size < total:
        return {"received": size}
    part.replace(target / name)
    probed = await run_in_threadpool(takes.probe, target / name)
    takes.update_manifest(video_id, session, header, shot, take, {
        "file": name, "bytes": size, "probe": probed,
        "phone": {"width": width, "height": height, "fps": fps, "facing": facing[:12], "duration": duration,
                  "brightness": brightness, "started_at": started_at[:30]}})
    return {"received": size, "file": name}


@router.post("/trends/{vid}/takes/review")
def review_take(vid: int, body: ReviewIn, request: Request, store: str = stores.DEFAULT, db: Session = Depends(get_db)):
    _require_admin(request)
    video_id, header = _take_target(db, vid, body.session, body.shot, store)
    if not (takes.folder(video_id, body.session) / "manifest.json").exists():
        raise HTTPException(404, "저장된 원본이 없습니다.")
    takes.update_manifest(video_id, body.session, header, body.shot, body.take,
                          {"passed": body.passed, "picked": body.picked})
    return {"ok": True}


# ---------------- 업로드 뒤 자동 초안 ----------------
class EditIn(BaseModel):
    session: str = Field(max_length=30)
    picks: dict[str, int] = Field(default_factory=dict)      # {컷 번호: 테이크 번호}. 비우면 목록에 표시된 것


def _require_viewer(request: Request) -> None:
    """촬영물에는 얼굴이 담기므로 이 PC이거나 폰 암호를 통과한 요청만 본다."""
    if getattr(request.state, "phone_authed", False):
        return
    if ((request.client.host if request.client else "") not in ("127.0.0.1", "::1", "localhost")
            or request.headers.get("cf-connecting-ip")):
        raise HTTPException(403, "이 PC에서만 볼 수 있습니다.")


def _manifest(video_id: str, session: str) -> dict:
    if not SESSION_RE.match(session):
        raise HTTPException(400, "촬영 회차가 올바르지 않습니다.")
    manifest = takes.read_manifest(video_id, session) if video_id else None
    if manifest is None:
        raise HTTPException(404, "저장된 원본이 없습니다.")
    return manifest


def _pick_files(video_id: str, manifest: dict, wanted: dict[str, int]) -> dict[str, str]:
    """가이드의 모든 컷에 원본이 있어야 한다. 빠진 컷을 다른 것으로 채우지 않는다."""
    data = guides.load(video_id, manifest.get("store"))
    if data is None:
        raise HTTPException(404, "이 영상의 촬영 가이드가 없습니다.")
    files, missing = {}, []
    for number, shot in enumerate(data["guide"]["shots"], 1):
        rows = [t for t in manifest["takes"] if t["shot"] == shot["id"] and t.get("file")
                and (takes.folder(video_id, manifest["session"]) / t["file"]).is_file()]
        if shot["id"] in wanted:
            rows = [t for t in rows if t["take"] == wanted[shot["id"]]]
        else:
            rows = sorted((t for t in rows if t["passed"]), key=lambda t: (t["picked"], t["take"]))
        if rows:
            files[shot["id"]] = rows[-1]["file"]
        else:
            missing.append(str(number))
    if missing:
        raise HTTPException(409, f"촬영 {', '.join(missing)}번 원본이 없습니다.")
    return files


@router.post("/trends/{vid}/edit")
def start_edit(vid: int, body: EditIn, request: Request, db: Session = Depends(get_db)):
    _require_admin(request)
    video_id = _video_id(db, vid)
    manifest = _manifest(video_id, body.session)
    return auto.start(video_id, body.session, _pick_files(video_id, manifest, body.picks))


@router.get("/trends/{vid}/edit")
def edit_status(vid: int, session: str, request: Request, db: Session = Depends(get_db)):
    _require_viewer(request)
    video_id = _video_id(db, vid)
    _manifest(video_id, session)
    return auto.status(video_id, session)


@router.get("/trends/{vid}/edit/video")
def edit_video(vid: int, session: str, request: Request, kind: str = "", download: bool = False,
               db: Session = Depends(get_db)):
    _require_viewer(request)
    video_id = _video_id(db, vid)
    _manifest(video_id, session)
    path = auto.video_path(video_id, session, kind)
    if path is None:
        raise HTTPException(404, "아직 만든 영상이 없습니다.")
    return FileResponse(path, media_type="video/mp4", headers={"Cache-Control": "no-store"},
                        filename=f"reels_{session}.mp4" if download else None)


@router.get("/edits")
def list_edits(request: Request, db: Session = Depends(get_db)):
    """촬영 회차 목록(최근 것부터). 이 PC의 '만든 영상' 화면이 쓴다."""
    _require_viewer(request)
    service.ensure_table()
    ids = {row.video_id: row.id for row in db.query(TrendVideo).all()}
    names = {s["id"]: s["name"] for s in stores.all_stores()}
    out = []
    for video_id, manifest in takes.sessions():
        if video_id not in ids:
            continue
        store = stores.normalize(manifest.get("store"))
        try:
            _pick_files(video_id, manifest, {})
            missing = ""
        except HTTPException as e:
            missing = e.detail
        out.append({"trend_id": ids[video_id], "session": manifest["session"], "created_at": manifest.get("created_at"),
                    "title": manifest.get("guide_title"), "store": store, "store_name": names.get(store, store),
                    "missing": missing, "has_agent": auto.video_path(video_id, manifest["session"], "agent") is not None,
                    "has_draft": auto.video_path(video_id, manifest["session"], "draft") is not None,
                    "edit": auto.status(video_id, manifest["session"])})
    return {"items": out}


@page_router.get("/results")
def results_page(request: Request):
    _require_viewer(request)
    return FileResponse(RESULTS_PAGE, media_type="text/html; charset=utf-8", headers={"Cache-Control": "no-store"})


@page_router.get("/shoot/{vid}")
def shoot_page(vid: int):
    return FileResponse(SHOOT_PAGE, media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


@page_router.get("/guide/{vid}")
def guide_page(vid: int):
    return FileResponse(GUIDE_PAGE, media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store"})


@page_router.get("/ranking")
def trends_page():
    """트렌드 랭킹 화면. 디자인 시안 연결본에서 소개 구역을 떼어 내고 랭킹 전체를 보여 준다.

    연결본이 없으면 만드는 방법을 알려 주고, 시안 구조가 바뀌어 떼어 낼 자리를 못 찾으면 연결본을 그대로 낸다.
    """
    if not LINKED_PAGE.exists():
        raise HTTPException(404, "연결본이 없습니다. `python scripts/apply_hooks.py`를 먼저 실행해 주세요.")
    page = trends_html()
    if page is None:
        return FileResponse(LINKED_PAGE, media_type="text/html; charset=utf-8",
                            headers={"Cache-Control": "no-store"})
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})

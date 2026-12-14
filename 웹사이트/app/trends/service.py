"""저장·조회·분석 결과 검사. 라우터와 명령줄이 같이 쓴다."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import BASE_DIR
from ..db import Base, engine
from . import fetch, net
from .models import TrendVideo
from .prompts import ANALYSIS_MODEL

ANALYSIS_DIR = BASE_DIR / "data" / "analysis"
ANALYSIS_INPUT_DIR = BASE_DIR / "data" / "analysis_input"
LIST_PATH = BASE_DIR / "data" / "trend_videos.json"     # DB는 저장소에 없으므로 영상 목록만 따로 둔다

FIELD_ALIAS = {"요리": "음식", "음식·맛집": "음식", "음식 · 맛집": "음식", "맛집": "음식",
               "챌린지·밈": None, "챌린지 · 밈": None}
SHORT_KEYS = ("hook", "cut_rhythm", "transition", "composition", "caption", "sound")
SHORT_MAX = 80
SHOP_MAX = 120


def ensure_table() -> None:
    Base.metadata.create_all(engine, tables=[TrendVideo.__table__])


def normalize_field(value: str | None) -> str | None:
    v = fetch.clean_text(value, 20)
    if not v:
        return None
    if v in FIELD_ALIAS:
        if FIELD_ALIAS[v] is None:
            raise ValueError("분야는 '챌린지' 또는 '밈' 중 하나로 적어 주세요.")
        return FIELD_ALIAS[v]
    return v


# ---------------- 저장 ----------------
class NeedManual(Exception):
    """제목 또는 썸네일을 자동으로 못 가져옴. 사용자가 값을 직접 알려 줘야 한다."""

    def __init__(self, url: str, missing: list, notes: list):
        self.url, self.missing, self.notes = url, missing, notes
        names = {"title": "제목", "thumbnail": "썸네일 주소"}
        super().__init__("이 URL은 " + "·".join(names[m] for m in missing)
                         + "을(를) 자동으로 못 가져왔습니다. 직접 넣을 값을 알려 주세요.")


def upsert(db: Session, url: str, field: str | None = None, rank: int | None = None,
           title: str | None = None, thumbnail_url: str | None = None,
           embeddable: bool | None = None) -> TrendVideo:
    """URL 하나를 저장한다. 같은 영상이면 갱신. 수동 값이 있으면 자동 수집 값보다 우선한다."""
    meta = fetch.collect(url)
    pr = meta.parsed
    manual_title = fetch.clean_text(title) or None
    manual_thumb = net.image_url_ok(thumbnail_url) if thumbnail_url else None
    if thumbnail_url and not manual_thumb:
        raise ValueError("썸네일 주소는 https이고 유튜브·틱톡·인스타 이미지 도메인이어야 합니다.")

    row = db.execute(select(TrendVideo).where(
        TrendVideo.platform == pr.platform, TrendVideo.video_id == pr.video_id)).scalar_one_or_none()
    final_title = manual_title or meta.title or (row.title if row else None)
    final_thumb = manual_thumb or meta.thumbnail_url or (row.thumbnail_url if row else None)
    missing = [m for m, v in (("title", final_title), ("thumbnail", final_thumb)) if not v]
    if missing:
        raise NeedManual(pr.url, missing, meta.notes)

    now = datetime.utcnow()
    if row is None:
        row = TrendVideo(platform=pr.platform, video_id=pr.video_id, created_at=now, embeddable=1)
        db.add(row)
    row.url, row.kind = pr.url, pr.kind
    row.title, row.thumbnail_url = final_title, final_thumb
    row.meta_source = "manual" if (manual_title or manual_thumb) else meta.meta_source
    row.embed_url = meta.embed_url
    if not meta.embeddable:
        row.embeddable = 0                     # 수집 단계에서 막힌 것으로 확인됨
    elif embeddable is not None:
        row.embeddable = 1 if embeddable else 0  # 사람이 직접 표시(재생해 보고 막힌 걸 확인한 경우 등)
    elif row.embeddable is None:
        row.embeddable = 1
    if field is not None:
        row.field = normalize_field(field)
    if rank is not None:
        row.rank = rank
    row.fetched_at = now
    db.commit()
    db.refresh(row)
    return row


# ---------------- 조회 ----------------
def _analysis(row: TrendVideo) -> dict | None:
    if not row.analysis_json:
        return None
    try:
        return json.loads(row.analysis_json)
    except ValueError:
        return None


def to_item(row: TrendVideo, full: bool = False) -> dict:
    a = _analysis(row)
    item = {
        "id": row.id, "rank": row.rank, "title": row.title, "field": row.field,
        "platform": row.platform, "kind": row.kind,
        "platform_label": fetch.platform_label(row.platform, row.kind),
        "source_url": row.url, "thumbnail_url": row.thumbnail_url,
        "embed_url": row.embed_url, "embeddable": bool(row.embeddable),
        "meta_source": row.meta_source,
        "fetched_at": row.fetched_at.isoformat() + "Z" if row.fetched_at else None,
        "analysis": None,
    }
    if a:
        summary = {"basis": a.get("basis", {}).get("text"), "frames": a.get("basis", {}).get("frames")}
        summary.update({k: a.get(k) for k in SHORT_KEYS})
        summary["shop_version"] = a.get("shop_version")
        item["analysis"] = summary
        item["analysis_model"] = row.analysis_model
        item["analysis_at"] = row.analysis_at.isoformat() + "Z" if row.analysis_at else None
        if full:
            item["analysis"]["scenes"] = a.get("scenes") or []
            item["analysis"]["why_popular"] = a.get("why_popular")
    return item


def list_items(db: Session) -> list[dict]:
    rows = db.execute(select(TrendVideo).order_by(
        TrendVideo.rank.is_(None), TrendVideo.rank, TrendVideo.id)).scalars().all()
    return [to_item(r) for r in rows]


def get_item(db: Session, vid: int) -> dict | None:
    row = db.get(TrendVideo, vid)
    return to_item(row, full=True) if row else None


# ---------------- 분석 결과 검사·저장 ----------------
def _txt(value, limit: int, name: str, required: bool = False) -> str | None:
    if value is None or (isinstance(value, str) and not value.strip()):
        if required:
            raise ValueError(f"{name} 값이 필요합니다.")
        return None
    if not isinstance(value, str):
        raise ValueError(f"{name}은(는) 글자여야 합니다.")
    cleaned = fetch.clean_text(value, 10_000)
    if len(cleaned) > limit:
        raise ValueError(f"{name}은(는) {limit}자 이내여야 합니다. (지금 {len(cleaned)}자)")
    return cleaned or None


def validate_analysis(data: dict) -> dict:
    """필드·길이를 검사하고 HTML을 제거한 사본을 돌려준다. 문제가 있으면 ValueError."""
    if not isinstance(data, dict):
        raise ValueError("분석 파일은 JSON 객체여야 합니다.")
    out: dict = {}
    basis = data.get("basis")
    if not isinstance(basis, dict):
        raise ValueError("basis(분석 근거)가 필요합니다. 예: {\"text\": \"대표 프레임 4장\", \"frames\": 4}")
    frames = basis.get("frames")
    if not isinstance(frames, int) or isinstance(frames, bool) or not (0 <= frames <= 60):
        raise ValueError("basis.frames는 0~60 사이 정수여야 합니다.")
    out["basis"] = {"text": _txt(basis.get("text"), 40, "basis.text", True), "frames": frames}

    for k in SHORT_KEYS:
        out[k] = _txt(data.get(k), SHORT_MAX, k)

    shop = _txt(data.get("shop_version"), SHOP_MAX, "shop_version")
    if shop and len(re.findall(r"[.!?。]+(?:\s|$)", shop)) > 2:
        raise ValueError("shop_version은 2문장 이내여야 합니다.")
    out["shop_version"] = shop

    why = _txt(data.get("why_popular"), 400, "why_popular")
    if why and len(re.findall(r"[.!?。]+(?:\s|$)", why)) > 3:
        raise ValueError("why_popular는 3문장 이내여야 합니다.")
    out["why_popular"] = why

    scenes = data.get("scenes")
    if scenes is None:
        scenes = []
    if not isinstance(scenes, list) or len(scenes) > 60:
        raise ValueError("scenes는 60개 이하의 목록이어야 합니다.")
    clean_scenes = []
    for i, s in enumerate(scenes, 1):
        if not isinstance(s, dict):
            raise ValueError(f"scenes[{i}]는 객체여야 합니다.")
        clean_scenes.append({
            "ref": _txt(s.get("ref"), 40, f"scenes[{i}].ref", True),
            "description": _txt(s.get("description"), 200, f"scenes[{i}].description", True),
            "caption_position": _txt(s.get("caption_position"), 20, f"scenes[{i}].caption_position"),
            "caption_style": _txt(s.get("caption_style"), 120, f"scenes[{i}].caption_style"),
            "sound": _txt(s.get("sound"), 120, f"scenes[{i}].sound"),
        })
    out["scenes"] = clean_scenes
    return out


def import_analysis(db: Session, vid: int, path: str | Path) -> TrendVideo:
    row = db.get(TrendVideo, vid)
    if row is None:
        raise ValueError(f"id {vid} 영상이 없습니다.")
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    clean = validate_analysis(data)
    row.analysis_json = json.dumps(clean, ensure_ascii=False)
    row.analysis_model = ANALYSIS_MODEL
    row.analysis_at = datetime.utcnow()
    db.commit()
    db.refresh(row)
    return row


# ---------------- 영상 목록 파일(DB 없이 받은 사람이 같은 랭킹을 만들 수 있게) ----------------
def export_list(db: Session, path: str | Path = LIST_PATH) -> int:
    """trend_videos 테이블만 파일로 쓴다. 신청자 정보 같은 다른 테이블은 넣지 않는다."""
    out = []
    for row in db.execute(select(TrendVideo).order_by(TrendVideo.id)).scalars():
        item = {c.name: getattr(row, c.name) for c in TrendVideo.__table__.columns}
        item["analysis_json"] = _analysis(row)
        out.append({k: v.isoformat() if isinstance(v, datetime) else v for k, v in item.items()})
    Path(path).write_text(json.dumps(out, ensure_ascii=False, indent=1) + chr(10), encoding="utf-8")
    return len(out)


def import_list(db: Session, path: str | Path = LIST_PATH) -> tuple[int, int]:
    """목록 파일의 영상 중 DB에 없는 것만 넣는다. 이미 있는 영상은 건드리지 않는다. (넣은 수, 건너뛴 수)"""
    added = skipped = 0
    for item in json.loads(Path(path).read_text(encoding="utf-8")):
        if db.execute(select(TrendVideo).where(
                TrendVideo.platform == item["platform"], TrendVideo.video_id == item["video_id"])).first():
            skipped += 1
            continue
        if not item["url"].startswith("https://") or (item["embed_url"] and not item["embed_url"].startswith("https://")):
            raise ValueError(f"https 주소가 아닙니다: {item['video_id']}")
        if item["thumbnail_url"] and not net.image_url_ok(item["thumbnail_url"]):
            raise ValueError(f"허용하지 않는 썸네일 주소입니다: {item['video_id']}")
        values = {c.name: item.get(c.name) for c in TrendVideo.__table__.columns}
        if db.get(TrendVideo, values["id"]):
            values["id"] = None                 # 번호가 겹치면 새 번호를 받는다
        if values["analysis_json"]:
            values["analysis_json"] = json.dumps(validate_analysis(values["analysis_json"]), ensure_ascii=False)
        for key in ("analysis_at", "created_at", "fetched_at"):
            values[key] = datetime.fromisoformat(values[key]) if values[key] else None
        db.add(TrendVideo(**values))
        db.flush()
        added += 1
    db.commit()
    return added, skipped


# ---------------- 분석용 근거 이미지(분석용 임시 파일, 웹으로 제공하지 않음) ----------------
def fetch_youtube_frames(row: TrendVideo) -> list[Path]:
    """유튜브가 공개하는 대표 이미지와 자동 프레임을 받는다(영상 파일 아님). 최대 4장."""
    if row.platform != "youtube":
        raise ValueError("틱톡·인스타는 썸네일 1장뿐이라 프레임을 받지 않습니다.")
    dest = ANALYSIS_INPUT_DIR / row.video_id
    dest.mkdir(parents=True, exist_ok=True)
    base = f"https://img.youtube.com/vi/{row.video_id}/"
    # 쇼츠는 maxresdefault가 가로 틀에 끼인 이미지라, 같은 대표 이미지의 세로 원본(oardefault)을 먼저 받는다.
    first = ["oardefault.jpg", "maxresdefault.jpg", "hqdefault.jpg"] if row.kind == "shorts" \
        else ["maxresdefault.jpg", "hqdefault.jpg"]
    plan = [("main", first)]
    plan += [(f"frame{n}", [f"hq{n}.jpg", f"{n}.jpg"]) for n in (1, 2, 3)]
    saved: list[Path] = []
    for label, names in plan:
        for name in names:
            try:
                _, status, body, ctype = net.safe_get(base + name, max_bytes=3_000_000)
            except (net.FetchError, net.UrlNotAllowed):
                continue
            if status == 200 and ctype.startswith("image/") and len(body) > 2000:
                p = dest / f"{label}_{name}"
                p.write_bytes(body)
                saved.append(p)
                break
    return saved

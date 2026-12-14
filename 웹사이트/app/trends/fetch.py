"""URL 판별과 제목·썸네일 수집. 영상 파일은 받지 않는다."""
from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field
from urllib.parse import parse_qs, quote, urlsplit

from . import net

TITLE_MAX = 200
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_TAG = re.compile(r"<[^>]*>")
_WS = re.compile(r"\s+")


def clean_text(value, limit: int = TITLE_MAX) -> str:
    """외부 문자열: 엔티티 해제 -> 태그 제거 -> 공백 정리 -> 길이 제한."""
    s = html.unescape(str(value or ""))
    s = _TAG.sub("", s).replace("<", "").replace(">", "")
    s = _WS.sub(" ", s).strip()
    return s[:limit]


@dataclass
class Parsed:
    platform: str          # youtube / tiktok / instagram
    kind: str              # shorts / video / reel / post
    video_id: str
    url: str               # 정리된 https 주소


@dataclass
class Meta:
    parsed: Parsed
    title: str | None = None
    thumbnail_url: str | None = None
    embed_url: str | None = None
    embeddable: bool = True
    meta_source: str = "oembed"
    missing: list = field(default_factory=list)   # 자동으로 못 얻은 항목(title, thumbnail)
    notes: list = field(default_factory=list)


def platform_label(platform: str, kind: str) -> str:
    if platform == "youtube":
        return "쇼츠" if kind == "shorts" else "유튜브"
    if platform == "tiktok":
        return "틱톡"
    if platform == "instagram":
        return "릴스" if kind == "reel" else "인스타"
    return platform


def parse_url(url: str) -> Parsed:
    """허용 도메인인지 검사하고 플랫폼·영상 ID를 뽑는다. (이름 해석은 하지 않음)"""
    clean = net.check_url(url, resolve=False)
    p = urlsplit(clean)
    host, parts = p.hostname or "", [x for x in p.path.split("/") if x]

    if net.host_allowed(host, ("youtu.be",)):
        vid = parts[0] if parts else ""
        if _YT_ID.match(vid):
            return Parsed("youtube", "video", vid, f"https://youtu.be/{vid}")
    elif net.host_allowed(host, ("youtube.com",)):
        if len(parts) >= 2 and parts[0] in ("shorts", "embed", "live", "v") and _YT_ID.match(parts[1]):
            kind = "shorts" if parts[0] == "shorts" else "video"
            return Parsed("youtube", kind, parts[1],
                          f"https://www.youtube.com/shorts/{parts[1]}" if kind == "shorts"
                          else f"https://www.youtube.com/watch?v={parts[1]}")
        if parts[:1] == ["watch"]:
            vid = (parse_qs(p.query).get("v") or [""])[0]
            if _YT_ID.match(vid):
                return Parsed("youtube", "video", vid, f"https://www.youtube.com/watch?v={vid}")
    elif net.host_allowed(host, ("tiktok.com",)):
        if "video" in parts:
            i = parts.index("video")
            if i + 1 < len(parts) and parts[i + 1].isdigit():
                return Parsed("tiktok", "video", parts[i + 1], f"https://www.tiktok.com/@_/video/{parts[i+1]}"
                              if not parts[0].startswith("@") else
                              f"https://www.tiktok.com/{parts[0]}/video/{parts[i+1]}")
        if host.split(".")[0] in ("vm", "vt") or parts[:1] == ["t"]:
            # 짧은 주소: 리다이렉트를 (검사하며) 따라가 실제 영상 주소를 얻는다.
            final, _, _, _ = net.safe_get(clean, max_bytes=50_000)
            if final != clean:
                return parse_url(final)
    elif net.host_allowed(host, ("instagram.com",)):
        for i, seg in enumerate(parts):
            if seg in ("reel", "reels", "p", "tv") and i + 1 < len(parts) and re.match(r"^[\w-]{5,30}$", parts[i + 1]):
                kind = "reel" if seg in ("reel", "reels", "tv") else "post"
                return Parsed("instagram", kind, parts[i + 1],
                              f"https://www.instagram.com/{'reel' if kind == 'reel' else 'p'}/{parts[i+1]}/")
    raise net.UrlNotAllowed("영상 주소를 인식하지 못했습니다. (유튜브·틱톡·인스타 릴스 영상 주소만 받습니다)")


def embed_url_for(pr: Parsed) -> str:
    if pr.platform == "youtube":
        return f"https://www.youtube-nocookie.com/embed/{pr.video_id}?autoplay=1"
    if pr.platform == "tiktok":
        return f"https://www.tiktok.com/embed/v2/{pr.video_id}"
    return f"https://www.instagram.com/{'reel' if pr.kind == 'reel' else 'p'}/{pr.video_id}/embed"


def _json(body: bytes):
    try:
        return json.loads(body.decode("utf-8", "replace"))
    except ValueError:
        return None


def collect(url: str) -> Meta:
    """제목·썸네일·재생 주소를 모은다. 못 얻은 항목은 missing에 적는다(빈 칸으로 두지 않고 사용자에게 묻기 위함)."""
    pr = parse_url(url)
    meta = Meta(parsed=pr, embed_url=embed_url_for(pr))
    try:
        if pr.platform == "youtube":
            _youtube(meta)
        elif pr.platform == "tiktok":
            _tiktok(meta)
        else:
            _instagram(meta)
    except net.FetchError as e:
        meta.notes.append(str(e))
    meta.title = clean_text(meta.title) or None
    meta.thumbnail_url = net.image_url_ok(meta.thumbnail_url)
    if not meta.title:
        meta.missing.append("title")
    if not meta.thumbnail_url:
        meta.missing.append("thumbnail")
    return meta


def _youtube(meta: Meta) -> None:
    pr = meta.parsed
    api = "https://www.youtube.com/oembed?format=json&url=" + quote(pr.url, safe="")
    _, status, body, _ = net.safe_get(api)
    data = _json(body) if status == 200 else None
    if data:
        meta.title = data.get("title")
        meta.thumbnail_url = data.get("thumbnail_url")
        if pr.kind == "shorts":
            # oEmbed 썸네일은 4:3 가운데에 세로 영상이 끼인 이미지라 좌우 검은 띠가 남는다.
            # 같은 공개 경로의 세로 대표 이미지(oardefault)가 있으면 그것을 쓴다(주소만 저장, 파일 복사 없음).
            vertical = f"https://i.ytimg.com/vi/{pr.video_id}/oardefault.jpg"
            try:
                _, st, _, ctype = net.safe_get(vertical.replace("i.ytimg.com", "img.youtube.com"),
                                               method="HEAD")
                if st == 200 and ctype.startswith("image/"):
                    meta.thumbnail_url = vertical
            except (net.FetchError, net.UrlNotAllowed):
                pass
        return
    if status in (401, 403):
        meta.embeddable = False
        meta.notes.append("유튜브가 임베드를 허용하지 않는 영상입니다.")
    elif status == 404:
        meta.notes.append("유튜브에서 영상을 찾지 못했습니다(삭제·비공개).")
    else:
        meta.notes.append(f"유튜브 oEmbed 응답 {status}")
    # 공개 대표 이미지 주소는 ID만으로 만들 수 있다.
    meta.thumbnail_url = f"https://img.youtube.com/vi/{pr.video_id}/hqdefault.jpg"


def _tiktok(meta: Meta) -> None:
    api = "https://www.tiktok.com/oembed?url=" + quote(meta.parsed.url, safe="")
    _, status, body, _ = net.safe_get(api)
    data = _json(body) if status == 200 else None
    if data:
        meta.title = data.get("title")
        meta.thumbnail_url = data.get("thumbnail_url")
    else:
        meta.notes.append(f"틱톡 oEmbed 응답 {status}")


_OG = re.compile(r'<meta[^>]+?(?:property|name)=["\']og:(title|image)["\'][^>]*?content=["\']([^"\']*)["\']', re.I)
_OG2 = re.compile(r'<meta[^>]+?content=["\']([^"\']*)["\'][^>]*?(?:property|name)=["\']og:(title|image)["\']', re.I)


def _instagram(meta: Meta) -> None:
    """공개 페이지의 Open Graph 메타만 읽는다. 로그인 벽이 있으면 얻지 못하고 수동 입력으로 넘어간다.
    (메타 oEmbed는 앱 토큰이 필요해 쓰지 않는다.)"""
    _, status, body, _ = net.safe_get(meta.parsed.url, max_bytes=600_000)
    if status != 200:
        meta.notes.append(f"인스타 공개 페이지 응답 {status}")
        return
    text = body.decode("utf-8", "replace")
    found = {k.lower(): v for k, v in _OG.findall(text)}
    found.update({k.lower(): v for v, k in _OG2.findall(text)})
    title, image = found.get("title"), found.get("image")
    # 로그인 안내 페이지의 제목은 영상 제목이 아니므로 버린다.
    if title and re.search(r"(log ?in|로그인|instagram$)", title, re.I) and len(title) < 30:
        title = None
    meta.title, meta.thumbnail_url, meta.meta_source = title, image, "og"
    if not title and not image:
        meta.notes.append("인스타 공개 페이지에서 제목·썸네일 메타를 얻지 못했습니다.")

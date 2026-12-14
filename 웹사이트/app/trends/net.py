"""바깥 주소로 나가는 요청의 안전 장치.

서버가 사용자 입력 주소를 대신 여는 기능이므로
(1) 허용 도메인만, (2) https만, (3) 사설·내부 IP는 거부, (4) 리다이렉트마다 같은 검사,
(5) 응답 크기·시간 제한을 둔다."""
from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urljoin, urlsplit

import httpx

# 영상 주소로 받는 도메인(하위 도메인 포함)
VIDEO_DOMAINS = ("youtube.com", "youtu.be", "tiktok.com", "instagram.com")
# 썸네일 이미지로 저장할 수 있는 도메인. 서버가 열지 않고 브라우저가 <img>로만 연다.
IMAGE_DOMAINS = VIDEO_DOMAINS + (
    "ytimg.com", "ggpht.com", "tiktokcdn.com", "tiktokcdn-us.com", "tiktokcdn-eu.com",
    "cdninstagram.com", "fbcdn.net",
)
# 임베드(iframe)로 허용하는 호스트
EMBED_HOSTS = ("www.youtube-nocookie.com", "www.tiktok.com", "www.instagram.com")

TIMEOUT = httpx.Timeout(8.0, connect=5.0)
USER_AGENT = "SosungLinkPreview/1.0"


class UrlNotAllowed(ValueError):
    pass


class FetchError(RuntimeError):
    pass


def host_allowed(host: str, domains: tuple[str, ...]) -> bool:
    host = (host or "").lower().rstrip(".")
    return any(host == d or host.endswith("." + d) for d in domains)


def check_url(url: str, domains: tuple[str, ...] = VIDEO_DOMAINS, resolve: bool = True) -> str:
    """통과하면 정리된 https 주소를 돌려주고, 아니면 UrlNotAllowed."""
    try:
        p = urlsplit((url or "").strip())
    except ValueError as e:
        raise UrlNotAllowed("주소 형식이 올바르지 않습니다.") from e
    if p.scheme not in ("http", "https"):
        raise UrlNotAllowed("http 또는 https 주소만 받습니다.")
    if p.username or p.password:
        raise UrlNotAllowed("계정 정보가 들어간 주소는 받지 않습니다.")
    try:
        port = p.port
    except ValueError as e:
        raise UrlNotAllowed("포트 형식이 올바르지 않습니다.") from e
    if port not in (None, 80, 443):
        raise UrlNotAllowed("허용하지 않는 포트입니다.")
    host = (p.hostname or "").lower()
    if not host_allowed(host, domains):
        raise UrlNotAllowed("허용하지 않는 도메인입니다. (youtube.com, youtu.be, tiktok.com, instagram.com)")
    if resolve:
        _assert_public(host)
    return p._replace(scheme="https", netloc=host).geturl()


def _assert_public(host: str) -> None:
    try:
        infos = socket.getaddrinfo(host, 443, proto=socket.IPPROTO_TCP)
    except socket.gaierror as e:
        raise FetchError(f"주소를 찾지 못했습니다: {host}") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if not ip.is_global:
            raise UrlNotAllowed("내부 주소로 향하는 요청은 보내지 않습니다.")


def image_url_ok(url: str | None) -> str | None:
    """썸네일 주소로 저장해도 되는지. 통과하면 https 주소, 아니면 None."""
    if not url:
        return None
    try:
        return check_url(url, IMAGE_DOMAINS, resolve=False)
    except UrlNotAllowed:
        return None


def safe_get(url: str, domains: tuple[str, ...] = VIDEO_DOMAINS, max_redirects: int = 4,
             max_bytes: int = 1_000_000, headers: dict | None = None,
             method: str = "GET") -> tuple[str, int, bytes, str]:
    """(최종 주소, 상태 코드, 본문, content-type). 리다이렉트는 직접 따라가며 매번 검사한다."""
    hdrs = {"User-Agent": USER_AGENT, "Accept-Language": "ko,en;q=0.8"}
    hdrs.update(headers or {})
    current = check_url(url, domains)
    with httpx.Client(timeout=TIMEOUT, follow_redirects=False, headers=hdrs) as client:
        for _ in range(max_redirects + 1):
            try:
                with client.stream(method, current) as r:
                    if r.status_code in (301, 302, 303, 307, 308) and r.headers.get("location"):
                        current = check_url(urljoin(current, r.headers["location"]), domains)
                        continue
                    chunks, size = [], 0
                    for chunk in r.iter_bytes():
                        size += len(chunk)
                        if size > max_bytes:
                            raise FetchError("응답이 너무 큽니다.")
                        chunks.append(chunk)
                    return current, r.status_code, b"".join(chunks), r.headers.get("content-type", "")
            except httpx.HTTPError as e:
                raise FetchError(f"요청에 실패했습니다: {type(e).__name__}") from e
    raise FetchError("리다이렉트가 너무 많습니다.")

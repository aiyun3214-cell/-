"""폰 접속(암호·바깥 주소)에서 두 서버가 함께 쓰는 값."""
import os
import secrets
import socket

from .config import BASE_DIR

PHONE_PORT = 8001
URL_FILE = BASE_DIR / "data" / "phone_url.txt"            # scripts/phone_server.py가 켜져 있는 동안만 있음
PASSWORD_FILE = BASE_DIR / "data" / "phone_password.txt"  # 웹으로 제공하지 않음
_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"             # 헷갈리는 글자(0 o 1 l i) 제외


def password() -> str:
    """SSG_PHONE_PASSWORD가 있으면 그 값, 없으면 처음 한 번 만들어 파일에 둔다."""
    env = os.environ.get("SSG_PHONE_PASSWORD")
    if env:
        return env
    if PASSWORD_FILE.is_file():
        value = PASSWORD_FILE.read_text(encoding="utf-8").strip()
        if value:
            return value
    value = "".join(secrets.choice(_ALPHABET) for _ in range(8))
    PASSWORD_FILE.parent.mkdir(parents=True, exist_ok=True)
    PASSWORD_FILE.write_text(value + "\n", encoding="utf-8")
    return value


def tunnel_url() -> str | None:
    """바깥 주소가 지금 살아 있을 때만 돌려준다(파일만 남고 서버가 꺼진 경우는 None)."""
    if not URL_FILE.is_file():
        return None
    with socket.socket() as s:
        s.settimeout(0.3)
        if s.connect_ex(("127.0.0.1", PHONE_PORT)) != 0:
            return None
    return URL_FILE.read_text(encoding="utf-8").strip() or None

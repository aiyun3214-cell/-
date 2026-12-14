"""폰에서 인터넷으로 접속하는 전용 서버. 촬영에 필요한 경로만 있고 모두 암호 뒤에 있다.
관리자 화면·신청 목록·랭킹 저장 API는 여기에 없다(본 서버는 이 PC에서만 열린다).

    python scripts/phone_server.py     # 이 앱 + Cloudflare 임시 주소
"""
import hashlib
import hmac
import html
import secrets
import time
from urllib.parse import parse_qs, quote

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse

from . import phone_common, stores
from .config import BASE_DIR
from .db import init_db
from .routers import trends

COOKIE = "ssg_phone"
LIFETIME = 12 * 3600
STATIC_FILES = {"shoot.js", "shoot_shapes.js", "shoot.webmanifest", "icon-192.png", "icon-512.png"}
PUBLIC = {"/login", "/static/icon-192.png", "/static/icon-512.png", "/static/shoot.webmanifest"}
_secret = secrets.token_bytes(32)            # 서버를 다시 켜면 다시 로그인
_fails: dict[str, list[float]] = {}

init_db()
app = FastAPI(title="소성공인 촬영", docs_url=None, redoc_url=None, openapi_url=None)


def _sign(expires: int) -> str:
    return f"{expires}." + hmac.new(_secret, str(expires).encode(), hashlib.sha256).hexdigest()


def _valid(token: str | None) -> bool:
    if not token or "." not in token:
        return False
    expires = token.split(".", 1)[0]
    if not expires.isdigit() or int(expires) < time.time():
        return False
    return hmac.compare_digest(token.encode(), _sign(int(expires)).encode())


def _safe_next(value: str) -> str:
    value, _, query = value.partition("?")
    store = parse_qs(query).get("store", [""])[0]
    suffix = f"?store={store}" if store and stores.normalize(store) == store else ""
    parts = value.split("/")
    ok = len(parts) == 3 and parts[0] == "" and parts[1] in ("shoot", "guide") and parts[2].isdigit()
    return value + suffix if ok else "/shoot/1"


def _locked(who: str) -> bool:
    """10분 안에 한 곳에서 5번, 전체에서 30번 틀리면 잠근다."""
    now = time.time()
    for key in list(_fails):
        _fails[key] = [t for t in _fails[key] if now - t < 600]
        if not _fails[key]:
            del _fails[key]
    return len(_fails.get(who, [])) >= 5 or sum(map(len, _fails.values())) >= 30


@app.middleware("http")
async def gate(request: Request, call_next):
    path = request.url.path
    if path not in PUBLIC:
        if not _valid(request.cookies.get(COOKIE)):
            if request.method == "GET" and not path.startswith("/api/"):
                return RedirectResponse("/login?next=" + quote(_safe_next(f"{path}?{request.url.query}")), status_code=303)
            return JSONResponse({"detail": "암호를 다시 입력해 주세요."}, status_code=401)
        request.state.phone_authed = True
    response = await call_next(request)
    response.headers["X-Robots-Tag"] = "noindex, nofollow"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


def _login_page(target: str, message: str = "") -> HTMLResponse:
    body = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>소성공인 촬영</title>
<style>body{{margin:0;min-height:100vh;display:flex;align-items:center;justify-content:center;background:#000;color:#fff;font-family:'Noto Sans KR',system-ui,sans-serif}}
form{{width:min(90vw,340px)}}h1{{font-size:20px}}p{{color:#ffc15e;font-size:14px}}
input,button{{box-sizing:border-box;width:100%;font-size:18px;padding:14px;border-radius:12px;border:1px solid #444;margin-top:10px}}
input{{background:#101217;color:#fff}}button{{background:#fff;color:#000;font-weight:700}}</style></head><body>
<form method="post" action="/login"><h1>소성공인 촬영</h1>
<input type="hidden" name="next" value="{html.escape(target)}">
<input type="password" name="password" placeholder="접속 암호" autocomplete="current-password" autocapitalize="none" required autofocus>
<button type="submit">들어가기</button><p>{html.escape(message)}</p></form></body></html>"""
    return HTMLResponse(body, headers={"Cache-Control": "no-store"})


@app.get("/login")
def login_form(next: str = "/shoot/1"):
    return _login_page(_safe_next(next))


@app.post("/login")
async def login(request: Request):
    raw = await request.body()
    if len(raw) > 2000:
        raise HTTPException(413)
    form = parse_qs(raw.decode("utf-8", "replace"))
    target = _safe_next(form.get("next", [""])[0])
    who = request.headers.get("cf-connecting-ip") or (request.client.host if request.client else "?")
    if _locked(who):
        return _login_page(target, "여러 번 틀렸습니다. 10분 뒤에 다시 해 주세요.")
    entered = form.get("password", [""])[0].strip()
    if not hmac.compare_digest(entered.encode(), phone_common.password().encode()):
        _fails.setdefault(who, []).append(time.time())
        return _login_page(target, "암호가 맞지 않습니다.")
    response = RedirectResponse(target, status_code=303)
    response.set_cookie(COOKIE, _sign(int(time.time()) + LIFETIME), max_age=LIFETIME,
                        httponly=True, secure=True, samesite="lax")
    return response


@app.get("/")
@app.get("/ranking")
def home():
    return RedirectResponse("/shoot/1", status_code=303)


@app.get("/static/{name}")
def static_file(name: str):
    if name not in STATIC_FILES:
        raise HTTPException(404)
    return FileResponse(BASE_DIR / "app" / "static" / name)


app.add_api_route("/api/trends/{vid}/guide", trends.get_guide, methods=["GET"])
app.add_api_route("/api/trends/{vid}/takes", trends.upload_take, methods=["POST"])
app.add_api_route("/api/trends/{vid}/preview/{shot}.mp4", trends.preview_video, methods=["GET"])
app.add_api_route("/api/trends/{vid}/takes/review", trends.review_take, methods=["POST"])
app.add_api_route("/api/trends/{vid}/edit", trends.start_edit, methods=["POST"])
app.add_api_route("/api/trends/{vid}/edit", trends.edit_status, methods=["GET"])
app.add_api_route("/api/trends/{vid}/edit/video", trends.edit_video, methods=["GET"])
app.add_api_route("/shoot/{vid}", trends.shoot_page, methods=["GET"])
app.add_api_route("/shoot/{vid}/qr.svg", trends.shoot_qr, methods=["GET"])
app.add_api_route("/guide/{vid}", trends.guide_page, methods=["GET"])

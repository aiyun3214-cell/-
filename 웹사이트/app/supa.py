"""Supabase Auth로 이메일 회원가입·로그인을 확인한다.

환경변수 SSG_SUPABASE_URL, SSG_SUPABASE_KEY가 있으면 켜진다. 없으면 사이트 DB의 자체 계정(members.py)을 쓴다.
비밀번호는 Supabase로만 보내고 사이트 DB에는 저장하지 않는다. 키는 코드와 저장소에 넣지 않는다.
가입하면 Supabase가 확인 메일을 보내고, 메일의 링크를 누른 뒤에야 로그인된다(프로젝트 설정이 그렇게 되어 있을 때).
"""
import os

import httpx

URL = (os.environ.get("SSG_SUPABASE_URL") or "").rstrip("/")
KEY = os.environ.get("SSG_SUPABASE_KEY") or ""
TIMEOUT = 15

# Supabase 오류 코드 -> 화면에 보여 줄 말
MESSAGES = {
    "invalid_credentials": "이메일 또는 비밀번호가 맞지 않습니다.",
    "email_not_confirmed": "이메일 확인이 아직 끝나지 않았습니다. 받은 메일의 확인 링크를 먼저 눌러 주세요.",
    "user_already_exists": "이미 가입한 이메일입니다. 로그인해 주세요.",
    "email_exists": "이미 가입한 이메일입니다. 로그인해 주세요.",
    "weak_password": "비밀번호가 너무 쉽습니다. 더 길고 복잡하게 정해 주세요.",
    "email_address_invalid": "사용할 수 없는 이메일 주소입니다.",
    "email_address_not_authorized": "이 이메일 주소로는 확인 메일을 보낼 수 없습니다. 관리자에게 문의해 주세요.",
    "over_email_send_rate_limit": "확인 메일을 너무 자주 요청했습니다. 잠시 뒤에 다시 해 주세요.",
    "over_request_rate_limit": "요청이 너무 많습니다. 잠시 뒤에 다시 해 주세요.",
    "signup_disabled": "지금은 회원가입을 받지 않습니다.",
}


class SupaError(Exception):
    """화면에 그대로 보여 줄 수 있는 한국어 안내를 담는다."""
    def __init__(self, message: str, code: str = ""):
        super().__init__(message)
        self.code = code


def configured() -> bool:
    return bool(URL and KEY)


def _post(path: str, body: dict, params: dict | None = None) -> dict:
    try:
        r = httpx.post(f"{URL}/auth/v1/{path}", json=body, params=params, timeout=TIMEOUT,
                       headers={"apikey": KEY, "Content-Type": "application/json"})
    except httpx.HTTPError:
        raise SupaError("인증 서버에 연결하지 못했습니다. 잠시 뒤에 다시 해 주세요.", "network")
    try:
        data = r.json()
    except ValueError:
        data = {}
    if r.status_code >= 400:
        code = str(data.get("error_code") or data.get("code") or "")
        raise SupaError(MESSAGES.get(code, "요청을 처리하지 못했습니다. 입력한 내용을 확인해 주세요."), code)
    return data


def sign_up(email: str, password: str, name: str, redirect_to: str) -> tuple[str | None, bool]:
    """가입을 요청한다. (Supabase 사용자 ID, 바로 로그인된 상태인가)를 돌려준다.

    확인 메일을 보내는 설정이면 두 번째 값이 False이고, 사용자는 메일의 링크를 눌러야 한다.
    이미 가입한 이메일이어도 Supabase는 같은 모양으로 답한다(가입 여부를 남이 알아내지 못하게).
    """
    data = _post("signup", {"email": email, "password": password, "data": {"name": name}},
                 {"redirect_to": redirect_to})
    user = data.get("user") or data
    return user.get("id"), bool(data.get("access_token"))


def sign_in(email: str, password: str) -> dict:
    """이메일·비밀번호를 확인한다. {id, email, name}을 돌려주고, 틀리면 SupaError."""
    data = _post("token", {"email": email, "password": password}, {"grant_type": "password"})
    user = data.get("user") or {}
    if not user.get("id"):
        raise SupaError(MESSAGES["invalid_credentials"], "invalid_credentials")
    return {"id": user["id"], "email": (user.get("email") or email).lower(),
            "name": ((user.get("user_metadata") or {}).get("name") or "").strip()}


def resend(email: str, redirect_to: str) -> None:
    """확인 메일을 다시 보낸다."""
    _post("resend", {"type": "signup", "email": email}, {"redirect_to": redirect_to})

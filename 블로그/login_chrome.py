# -*- coding: utf-8 -*-
"""로그인용 Chrome 창 띄우기.

자동화 도구 없이 평범한 Chrome을 연다(원격 디버깅 포트만 열림). 네이버 로그인은 사람이 이 창에서 직접 한다.
이 스크립트는 비밀번호를 다루지 않고 쿠키도 읽지 않는다. 로그인 후 publish.py(browser 경로)가 이 창에 붙는다.

실행: python 블로그\\login_chrome.py
프로필 폴더: 데이터\\.env 의 NAVER_BROWSER_PROFILE_DIR (없으면 블로그\\로그인창_프로필)
"""
import os
import re
import subprocess
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PORT = 9222
CHROME_CANDIDATES = [
    Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")) / "Google/Chrome/Application/chrome.exe",
    Path(os.environ.get("LOCALAPPDATA", "")) / "Google/Chrome/Application/chrome.exe",
]


def env_value(key: str) -> str:
    f = ROOT / "데이터" / ".env"
    if f.is_file():
        for line in f.read_text(encoding="utf-8", errors="ignore").splitlines():
            m = re.match(rf"^{key}=(.*)$", line)
            if m:
                return m.group(1).strip().strip("\"'")
    return ""


def already_open() -> bool:
    try:
        urllib.request.urlopen(f"http://127.0.0.1:{PORT}/json/version", timeout=2)
        return True
    except Exception:  # noqa: BLE001
        return False


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if already_open():
        print("로그인용 Chrome이 이미 열려 있습니다. 그 창에서 로그인 상태를 확인하세요.")
        return 0
    chrome = next((c for c in CHROME_CANDIDATES if c.is_file()), None)
    if not chrome:
        print("Chrome을 찾지 못했습니다.")
        return 1
    profile = Path(env_value("NAVER_BROWSER_PROFILE_DIR") or ROOT / "블로그" / "로그인창_프로필")
    profile.mkdir(parents=True, exist_ok=True)
    subprocess.Popen([str(chrome), f"--remote-debugging-port={PORT}", f"--user-data-dir={profile}",
                      "--no-first-run", "--no-default-browser-check", "https://nid.naver.com/nidlogin.login"])
    print("Chrome 창을 열었습니다. 그 창에서 네이버에 직접 로그인하세요(캡차·추가 인증 포함).")
    print("보호조치나 이상한 안내가 뜨면 멈추고 네이버 안내에 따르세요.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

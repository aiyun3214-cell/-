"""폰 전용 서버(app.phone)를 켜고 Cloudflare 임시 주소를 연다. Ctrl+C로 함께 끈다.

    python scripts/phone_server.py

주소는 켤 때마다 바뀐다. 가이드 화면(이 PC의 http://127.0.0.1:8000/guide/1)의 QR이 새 주소를 따라간다.
"""
import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import phone_common  # noqa: E402


def main() -> int:
    exe = shutil.which("cloudflared") or r"C:\Program Files (x86)\cloudflared\cloudflared.exe"
    if not Path(exe).exists():
        print("cloudflared가 없습니다. winget install --id Cloudflare.cloudflared")
        return 1
    phone_common.URL_FILE.unlink(missing_ok=True)
    password = phone_common.password()
    server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.phone:app",
                               "--host", "127.0.0.1", "--port", str(phone_common.PHONE_PORT)], cwd=ROOT)
    tunnel = subprocess.Popen([exe, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{phone_common.PHONE_PORT}"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    try:
        for line in tunnel.stderr:
            found = re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", line)
            if found and not phone_common.URL_FILE.exists():
                url = found.group(0)
                phone_common.URL_FILE.write_text(url + "\n", encoding="utf-8")
                print(f"\n폰 주소: {url}/shoot/1\n접속 암호: {password}\n", flush=True)
            elif " ERR " in line:
                print(line.rstrip(), flush=True)
    except KeyboardInterrupt:
        pass
    finally:
        phone_common.URL_FILE.unlink(missing_ok=True)
        for process in (tunnel, server):
            process.terminate()
    return 0


if __name__ == "__main__":
    sys.exit(main())

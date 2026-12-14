"""인스타그램 캐러셀 게시물을 장마다 고해상도(3배율)로 캡처한다. 로그인은 사람이 직접 한다(아이디·비밀번호는 이 도구가 보지 않는다).

  python capture_post.py login                                   # 로그인 창을 연다. 창에서 직접 로그인하고 끝나면 알려 준다
  python capture_post.py capture --url 게시물주소 --out 폴더 --prefix h1 [--max 20] [--scale 3]
                                                                  # 장마다 폴더/h1_01.png, h1_02.png ... 로 저장
  python capture_post.py close                                    # 브라우저를 닫고 로그인 정보가 든 임시 프로필 폴더를 지운다

준비: agent-browser (npm i -g agent-browser && agent-browser install)
지키는 것
  - 임시 프로필(기본 임시 폴더의 refcap_profile)에만 로그인한다. 끝나면 반드시 close 로 지운다. 평소 안 쓰는 계정을 권장.
  - 주어진 게시물 주소만 연다. 좋아요·팔로우·댓글·설정 변경은 하지 않는다(화면 읽기와 '다음' 버튼 클릭만).
  - 캡처는 제3자 게시물이다. 내부 비교용이며 저장소에 올리지 않는다(.gitignore에서 막혀 있음). 게시·배포 금지.
  - 자동화 접속은 인스타그램이 이상 접속으로 볼 수 있다. 많은 게시물을 한꺼번에 돌리지 않는다.
이미지 영역만 요소 캡처하므로 원본 크기(1080x1350)가 그대로 선명하게 저장된다. 여백은 common.Card가 자동으로 걷어 낸다.
"""
import argparse
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

TMP = Path(tempfile.gettempdir())
DEFAULT_PROFILE = TMP / "refcap_profile"

# 화면에서 가장 큰 이미지(게시물 이미지)와 같은 왼쪽 위치의 이미지 하나에 표식을 붙인다. 캐러셀을 넘기면 현재 장이 그 위치에 온다.
TAG_JS = ("(() => { const all=[...document.querySelectorAll('img')].filter(i=>i.naturalWidth>400); "
          "all.forEach(i=>i.removeAttribute('data-hires')); "
          "if(!window.__L0){const f=all.sort((a,b)=>b.getBoundingClientRect().width-a.getBoundingClientRect().width)[0]; "
          "if(!f) return 'none'; window.__L0=f.getBoundingClientRect().left;} "
          "const c=all.filter(i=>Math.abs(i.getBoundingClientRect().left-window.__L0)<8); "
          "if(!c.length) return 'none'; c[0].setAttribute('data-hires','1'); "
          "const r=c[0].getBoundingClientRect(); return Math.round(r.width)+'x'+Math.round(r.height)+' nat '+c[0].naturalWidth+'x'+c[0].naturalHeight })()")
NEXT_RE = re.compile(r'button "(?:다음|Next)"[^\n]*?ref=(e\d+)')


def ab(args, session, profile=None, headed=False, check=True):
    exe = shutil.which("agent-browser")
    if not exe:
        sys.exit("[중단] agent-browser가 없습니다. npm i -g agent-browser && agent-browser install")
    cmd = [exe, "--session", session]
    if profile:
        cmd += ["--profile", str(profile)]
    if headed:
        cmd += ["--headed"]
    r = subprocess.run(cmd + list(args), capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=180)
    if check and r.returncode != 0:
        sys.exit(f"[실패] agent-browser {' '.join(args)}\n{r.stdout}\n{r.stderr}")
    return r.stdout


def cmd_login(a):
    out = ab(["open", "https://www.instagram.com/accounts/login/"], a.session, a.profile, headed=True)
    print(out.strip().splitlines()[-1] if out.strip() else "")
    print("로그인 창이 열렸습니다. 창에서 직접 로그인하세요(추가 인증이 나오면 그것도 직접). 끝나면 capture 를 실행하세요.")


def cmd_capture(a):
    Path(a.out).mkdir(parents=True, exist_ok=True)
    ab(["set", "viewport", "1400", "1000", str(a.scale)], a.session)
    ab(["open", a.url], a.session)
    time.sleep(4)
    n = 0
    for i in range(1, a.max + 1):
        ab(["eval", TAG_JS], a.session)
        path = Path(a.out) / f"{a.prefix}_{i:02d}.png"
        ab(["screenshot", '[data-hires="1"]', str(path)], a.session)
        n += 1
        snap = ab(["snapshot", "-i"], a.session)
        m = NEXT_RE.search(snap)
        if not m:
            break
        ab(["click", "@" + m.group(1)], a.session)
        time.sleep(1.3)
    print(f"{n}장 캡처 -> {a.out}/{a.prefix}_NN.png")
    from PIL import Image
    sizes = {Image.open(p).size for p in sorted(Path(a.out).glob(f"{a.prefix}_*.png"))}
    print("캡처 크기:", sizes, "(1440x1800 안팎이면 3배율 성공)")


def cmd_close(a):
    ab(["close"], a.session, check=False)
    time.sleep(3)
    p = Path(a.profile)
    if p.exists():
        shutil.rmtree(p, ignore_errors=True)
    print("프로필 폴더 삭제됨" if not p.exists() else f"프로필 폴더가 아직 남아 있습니다(브라우저가 잠금 중일 수 있음): {p}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["login", "capture", "close"])
    ap.add_argument("--url")
    ap.add_argument("--out")
    ap.add_argument("--prefix", default="p")
    ap.add_argument("--max", type=int, default=20, help="한 게시물에서 최대 장 수")
    ap.add_argument("--scale", type=int, default=3, help="화면 배율(3이면 1440x1800)")
    ap.add_argument("--session", default="refcap")
    ap.add_argument("--profile", type=Path, default=DEFAULT_PROFILE)
    a = ap.parse_args()
    if a.cmd == "capture" and not (a.url and a.out):
        sys.exit("[중단] capture 에는 --url 과 --out 이 필요합니다.")
    {"login": cmd_login, "capture": cmd_capture, "close": cmd_close}[a.cmd](a)


if __name__ == "__main__":
    main()

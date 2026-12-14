# -*- coding: utf-8 -*-
"""게시 모듈. 지금은 반자동(클립보드 복사 + 글쓰기 화면 열기)만 구현한다.

경로:
  - 공식 글쓰기 API(XML-RPC/metaWeblog): 네이버가 2020년에 종료해 없음. 사용하지 않는다.
  - 반자동: 생성한 HTML을 클립보드에 복사하고 글쓰기 화면을 열면, 사람이 붙여넣어 발행한다.
  - 브라우저 자동화(browser): login_chrome.py로 띄운 Chrome 창에서 사람이 직접 로그인한 뒤, 이 모듈이 그 창에
    붙어(CDP) 글쓰기 화면에 제목·본문·이미지·스티커를 채운다. 기본은 발행 직전에서 멈춘다.
    Playwright로 로그인하거나 저장한 쿠키를 다시 넣는 방식은 쓰지 않는다(계정 보호조치를 부를 수 있음).

사용:
  python publish.py 출력\\sample1_post.html [--url 글쓰기주소] [--no-open] [--open-folder] [--post-url 발행된글주소]

글쓰기 화면 주소는 코드에 넣지 않는다. --url 인자 또는 환경변수 NAVER_BLOG_WRITE_URL
(없으면 데이터\\.env 의 같은 이름)에서 받는다. 비어 있으면 화면은 열지 않고 알린다.

웹사이트에서 부를 때:
  publish_post(html_path, route="semi", write_url=None, post_url=None) -> dict
반환 형식:
  {"route": "semi", "status": "...", "prepared": bool, "success": bool,
   "post_url": str|None, "timestamp": ISO8601, "message": str, "warnings": [str]}
  status: copied_waiting_manual_publish | filled_waiting_publish | published | failed | not_tested
  반자동은 사람이 발행하므로 prepared(복사·열기 완료)와 success(발행 주소까지 확인)를 나눈다.
"""
from __future__ import annotations

import argparse
import ctypes
import json
import os
import re
import sys
import webbrowser
from ctypes import wintypes
from datetime import datetime
from pathlib import Path

BASE = Path(__file__).resolve().parent
ENV_FILE = BASE.parent / "데이터" / ".env"

TOS_NOTICE = ("안내: 자동 게시 경로는 네이버 이용약관·블로그 운영 정책상 문제가 될 수 있습니다. "
              "반자동은 사람이 직접 붙여넣어 발행합니다.")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _env_value(key: str) -> str:
    """환경변수 우선, 없으면 데이터\\.env 에서 해당 키 한 줄만 읽는다. 값은 출력하지 않는다."""
    v = os.environ.get(key, "").strip()
    if v or not ENV_FILE.is_file():
        return v
    for line in ENV_FILE.read_text(encoding="utf-8", errors="ignore").splitlines():
        m = re.match(rf"\s*{re.escape(key)}\s*=\s*(.*)$", line)
        if m:
            return m.group(1).strip().strip("\"'")
    return ""


def result(route: str, status: str, message: str, *, prepared=False, success=False,
           post_url=None, warnings=None) -> dict:
    return {"route": route, "status": status, "prepared": prepared, "success": success,
            "post_url": post_url, "timestamp": _now(), "message": message,
            "warnings": list(warnings or [])}


# ---------------------------------------------------------------- 클립보드(Windows)
def _extract_fragment(html_text: str, mark_images: bool = True) -> str:
    m = re.search(r"<!--BLOG_START-->(.*)<!--BLOG_END-->", html_text, re.S)
    frag = (m.group(1) if m else html_text).strip()
    if mark_images:
        # 에디터에는 로컬 이미지가 붙지 않으므로 이미지 자리를 눈에 보이는 표시로 바꾼다.
        def repl(mm):
            src = re.search(r'src="([^"]*)"', mm.group(0))
            return f"<p>[이미지 자리: {src.group(1) if src else ''} — 출력 폴더의 파일을 올린 뒤 이 줄은 지우세요]</p>"
        frag = re.sub(r"<img\b[^>]*>", repl, frag)
        frag = re.sub(r'<p style="text-align:center;">(<p>.*?</p>)</p>', r"\1", frag)
    return frag


def _cf_html(fragment: str) -> bytes:
    head = ("Version:0.9\r\nStartHTML:{:010d}\r\nEndHTML:{:010d}\r\n"
            "StartFragment:{:010d}\r\nEndFragment:{:010d}\r\n")
    pre = "<html><body>\r\n<!--StartFragment-->"
    post = "<!--EndFragment-->\r\n</body></html>"
    hlen = len(head.format(0, 0, 0, 0))
    b_pre, b_frag, b_post = pre.encode("utf-8"), fragment.encode("utf-8"), post.encode("utf-8")
    sh = hlen
    sf = sh + len(b_pre)
    ef = sf + len(b_frag)
    eh = ef + len(b_post)
    return head.format(sh, eh, sf, ef).encode("ascii") + b_pre + b_frag + b_post + b"\0"


def _plain_text(fragment: str) -> str:
    t = re.sub(r"</(p|h1|h2|tr|table)>|<hr>", "\n", fragment)
    t = re.sub(r"</t[dh]>", "\t", t)
    t = re.sub(r"<[^>]+>", "", t)
    import html as _h
    return _h.unescape(t).strip()


def copy_html_to_clipboard(fragment: str) -> None:
    """HTML(CF_HTML)과 일반 텍스트(CF_UNICODETEXT)를 함께 클립보드에 넣는다."""
    if sys.platform != "win32":
        raise OSError("Windows 전용")
    u32, k32 = ctypes.windll.user32, ctypes.windll.kernel32
    u32.OpenClipboard.argtypes = [wintypes.HWND]
    u32.SetClipboardData.argtypes = [wintypes.UINT, wintypes.HANDLE]
    u32.SetClipboardData.restype = wintypes.HANDLE
    u32.RegisterClipboardFormatW.argtypes = [wintypes.LPCWSTR]
    k32.GlobalAlloc.argtypes = [wintypes.UINT, ctypes.c_size_t]
    k32.GlobalAlloc.restype = wintypes.HGLOBAL
    k32.GlobalLock.argtypes = [wintypes.HGLOBAL]
    k32.GlobalLock.restype = wintypes.LPVOID
    k32.GlobalUnlock.argtypes = [wintypes.HGLOBAL]
    GMEM_MOVEABLE, CF_UNICODETEXT = 0x0002, 13

    def put(fmt: int, data: bytes):
        h = k32.GlobalAlloc(GMEM_MOVEABLE, len(data))
        p = k32.GlobalLock(h)
        ctypes.memmove(p, data, len(data))
        k32.GlobalUnlock(h)
        if not u32.SetClipboardData(fmt, h):
            raise OSError("SetClipboardData 실패")

    if not u32.OpenClipboard(None):
        raise OSError("클립보드를 열 수 없음")
    try:
        u32.EmptyClipboard()
        put(u32.RegisterClipboardFormatW("HTML Format"), _cf_html(fragment))
        put(CF_UNICODETEXT, (_plain_text(fragment) + "\0").encode("utf-16-le"))
    finally:
        u32.CloseClipboard()


# ---------------------------------------------------------------- 경로별 함수
def publish_semi_auto(html_path, write_url: str | None = None, open_browser: bool = True,
                      open_folder: bool = False, mark_images: bool = True,
                      post_url: str | None = None) -> dict:
    """반자동: 클립보드 복사 + 글쓰기 화면 열기. 발행은 사람이 한다."""
    route, warnings = "semi", []
    hp = Path(html_path)
    if not hp.is_file():
        return result(route, "failed", f"HTML 파일이 없음: {hp}")
    text = hp.read_text(encoding="utf-8")
    meta_p = hp.with_name(hp.name.replace("_post.html", "_post.meta.json"))
    if meta_p.is_file():
        meta = json.loads(meta_p.read_text(encoding="utf-8"))
        if meta.get("sample"):
            warnings.append("시연용 샘플 데이터로 만든 글입니다. 실제 블로그에 발행하지 마세요.")
        if meta.get("unfilled_image_slots"):
            warnings.append("점주 사진 자리가 비어 있습니다: " + ", ".join(meta["unfilled_image_slots"]))
        if not meta.get("lint", {}).get("ok", True):
            warnings.append("글 점검에 문제가 있습니다: " + "; ".join(meta["lint"]["issues"]))
    try:
        copy_html_to_clipboard(_extract_fragment(text, mark_images))
    except Exception as e:  # noqa: BLE001
        return result(route, "failed", f"클립보드 복사 실패: {e}", warnings=warnings)

    msg = "HTML을 클립보드에 복사했습니다."
    url = (write_url or _env_value("NAVER_BLOG_WRITE_URL")).strip()
    if open_browser:
        if url:
            webbrowser.open(url)
            msg += " 글쓰기 화면을 열었습니다. 에디터 본문에 붙여넣고(Ctrl+V) 이미지를 올린 뒤 발행하세요."
        else:
            warnings.append("글쓰기 화면 주소(NAVER_BLOG_WRITE_URL 또는 --url)가 비어 있어 화면을 열지 않았습니다.")
    if open_folder and hasattr(os, "startfile"):
        os.startfile(hp.parent)  # 이미지 파일을 끌어다 놓을 수 있게 출력 폴더를 연다
    if post_url:
        return result(route, "published", msg + " 발행 주소가 입력되었습니다.", prepared=True,
                      success=True, post_url=post_url, warnings=warnings)
    return result(route, "copied_waiting_manual_publish", msg, prepared=True, warnings=warnings)


CDP_URL = "http://127.0.0.1:9222"
POST_URL_RE = re.compile(r"blog\.naver\.com/[^/?#]+/\d+")


def _editor_frame(pg, timeout: int = 40):
    """편집기 요소(발행 버튼)를 가진 프레임을 찾는다. 최상위 페이지일 때도 mainFrame일 때도 있다."""
    for _ in range(timeout):
        for f in pg.frames:
            try:
                if f.query_selector("button[class*=publish_btn]"):
                    return f
            except Exception:  # noqa: BLE001  (이동 중인 프레임)
                pass
        if "nid.naver.com" in pg.url:
            return None
        pg.wait_for_timeout(1000)
    return None


def publish_via_browser(html_path, write_url: str | None = None, cdp_url: str = CDP_URL,
                        stickers: list[int] | None = None, auto_publish: bool = False,
                        allow_sample: bool = False, close_tab_on_fail: bool = True, **kw) -> dict:
    """로그인된 Chrome(login_chrome.py로 띄운 창)에 붙어 글쓰기 화면에 글을 채운다.

    로그인은 사람이 그 창에서 직접 한다. 이 함수는 비밀번호·쿠키를 읽거나 저장하지 않는다.
    기본은 채우기까지만 하고 발행 버튼은 누르지 않는다(status=filled_waiting_publish).
    auto_publish=True 일 때만 발행 설정 창의 '발행'까지 누른다. 시연용 샘플 글은 allow_sample=True 일 때만 발행한다.
    stickers: 네이버 스티커 패널(기본 탭) 안 순번 목록. 마지막 소제목 아래에 넣는다.
    """
    route, warnings = "browser", []
    hp = Path(html_path)
    if not hp.is_file():
        return result(route, "failed", f"HTML 파일이 없음: {hp}")
    text = hp.read_text(encoding="utf-8")
    sample = False
    meta_p = hp.with_name(hp.name.replace("_post.html", "_post.meta.json"))
    if meta_p.is_file():
        sample = bool(json.loads(meta_p.read_text(encoding="utf-8")).get("sample"))
    if sample:
        warnings.append("시연용 샘플 데이터로 만든 글입니다.")
    if auto_publish and sample and not allow_sample:
        return result(route, "failed", "샘플 글은 allow_sample=True 없이는 발행하지 않습니다.", warnings=warnings)

    url = (write_url or _env_value("NAVER_BLOG_WRITE_URL")).strip()
    if not url:
        return result(route, "failed", "글쓰기 화면 주소(NAVER_BLOG_WRITE_URL)가 비어 있음", warnings=warnings)

    # 글 쪼개기: 제목 / 본문 / 이미지 자리 / 스티커 위치
    raw = re.search(r"<!--BLOG_START-->(.*)<!--BLOG_END-->", text, re.S)
    raw = (raw.group(1) if raw else text).strip()
    tm = re.search(r"<h1[^>]*>(.*?)</h1>", raw, re.S)
    if not tm:
        return result(route, "failed", "본문에 <h1> 제목이 없음", warnings=warnings)
    import html as _h
    title = _h.unescape(re.sub(r"<[^>]+>", "", tm.group(1))).strip()
    images = []  # (src, unfilled)
    for tag in re.findall(r"<img\b[^>]*>", raw):
        s = re.search(r'src="([^"]*)"', tag)
        if s:
            images.append((s.group(1), 'data-slot="unfilled"' in tag))
    frag = _extract_fragment(text, True)
    body = frag.replace(re.search(r"<h1[^>]*>.*?</h1>", frag, re.S).group(0), "", 1)
    h2s = [_h.unescape(re.sub(r"<[^>]+>", "", x)).strip() for x in re.findall(r"<h2[^>]*>(.*?)</h2>", raw, re.S)]
    n_tables = raw.count("<table")
    last_line = _plain_text(raw).splitlines()[-1].strip() if raw else ""

    try:
        from playwright.sync_api import sync_playwright
    except ImportError:
        return result(route, "failed", "playwright가 설치되어 있지 않음(pip install playwright)", warnings=warnings)

    try:
        copy_html_to_clipboard(body)
    except Exception as e:  # noqa: BLE001
        return result(route, "failed", f"클립보드 복사 실패: {e}", warnings=warnings)

    with sync_playwright() as p:
        try:
            br = p.chromium.connect_over_cdp(cdp_url)
        except Exception:  # noqa: BLE001
            return result(route, "failed",
                          "로그인용 Chrome이 없습니다. `python 블로그\\login_chrome.py`로 창을 띄우고 직접 로그인한 뒤 다시 실행하세요.",
                          warnings=warnings)
        ctx = br.contexts[0]
        names = {c["name"] for c in ctx.cookies("https://www.naver.com")}
        if not ({"NID_AUT", "NID_SES"} <= names):
            br.close()
            return result(route, "failed", "그 Chrome 창에서 네이버 로그인이 되어 있지 않습니다. 직접 로그인한 뒤 다시 실행하세요.",
                          warnings=warnings)
        pg = ctx.new_page()
        ok_tab = False
        try:
            pg.goto(url, wait_until="domcontentloaded")
            fr = _editor_frame(pg)
            if fr is None:
                where = "로그인 화면으로 이동했습니다" if "nid.naver.com" in pg.url else "편집기를 찾지 못했습니다"
                return result(route, "failed", f"{where}. 로그인 상태나 블로그 아이디를 확인하세요.", warnings=warnings)
            pg.wait_for_timeout(2500)
            el = fr.query_selector(".se-help-panel-close-button")
            if el and el.is_visible():
                el.click()
            # 이어쓰기 안내 팝업이 있으면 새 글로 시작
            cancel = fr.query_selector(".se-popup-button-cancel")
            if cancel and cancel.is_visible():
                cancel.click(); pg.wait_for_timeout(500)

            # 제목
            fr.query_selector(".se-documentTitle .se-text-paragraph").click()
            pg.keyboard.type(title, delay=12)
            # 본문(클립보드 붙여넣기)
            fr.query_selector(".se-component.se-text .se-text-paragraph").click()
            pg.wait_for_timeout(400)
            pg.keyboard.press("Control+V")
            pg.wait_for_timeout(3000)
            got_tables = fr.evaluate("() => document.querySelectorAll('.se-component.se-table').length")
            tail = fr.evaluate("""() => { const p = document.querySelectorAll('.se-component.se-text .se-text-paragraph');
                                          return p.length ? p[p.length-1].innerText : ''; }""")
            if got_tables != n_tables:
                warnings.append(f"표 개수가 다릅니다(원본 {n_tables}, 편집기 {got_tables}).")
            if last_line and last_line not in tail:
                warnings.append("본문 마지막 줄이 편집기에 보이지 않습니다. 붙여넣기가 잘렸는지 확인하세요.")

            # 이미지
            def slot_para(src):
                for q in fr.query_selector_all(".se-component.se-text .se-text-paragraph"):
                    if src in (q.inner_text() or "") and "이미지 자리" in (q.inner_text() or ""):
                        return q
                return None
            uploaded = 0
            for src, unfilled in images:
                q = slot_para(src)
                if q is None:
                    warnings.append(f"이미지 자리를 찾지 못함: {src}")
                    continue
                q.click(click_count=3)
                pg.keyboard.press("Delete")
                pg.wait_for_timeout(400)
                f = (hp.parent / src)
                if unfilled:
                    warnings.append(f"점주 사진 자리가 비어 있어 줄만 지웠습니다: {src}")
                    continue
                if not f.is_file():
                    warnings.append(f"이미지 파일이 없어 줄만 지웠습니다: {src}")
                    continue
                with pg.expect_file_chooser(timeout=10000) as fc:
                    fr.query_selector("button.se-image-toolbar-button").click()
                fc.value.set_files(str(f))
                pg.wait_for_timeout(5000)
                uploaded += 1

            # 스티커(선택)
            put = 0
            if stickers:
                anchor = h2s[-1] if h2s else None
                target = None
                for q in fr.query_selector_all(".se-component.se-text .se-text-paragraph"):
                    if anchor and anchor in (q.inner_text() or ""):
                        target = q
                if target is not None:
                    target.click()
                    pg.keyboard.press("End")
                    pg.keyboard.press("Enter")
                for idx in stickers:
                    fr.query_selector("button.se-sticker-toolbar-button").click()
                    pg.wait_for_timeout(1500)
                    items = fr.query_selector_all(".se-panel-content-sticker button.se-sidebar-element-sticker")
                    if idx < len(items):
                        items[idx].click(); pg.wait_for_timeout(1500); put += 1
                    else:
                        warnings.append(f"스티커 순번 {idx}이(가) 패널에 없음(패널 {len(items)}개)")
                btn = fr.query_selector("button.se-sticker-toolbar-button")
                if btn:
                    btn.click()  # 패널 닫기

            msg = f"제목·본문 입력, 이미지 {uploaded}장, 스티커 {put}개를 넣었습니다."
            if not auto_publish:
                ok_tab = True  # 사람이 확인하도록 탭을 남긴다
                return result(route, "filled_waiting_publish", msg + " 발행 버튼은 누르지 않았습니다.",
                              prepared=True, warnings=warnings)

            fr.query_selector("button[class*=publish_btn]").click()
            pg.wait_for_timeout(1500)
            confirm = fr.query_selector("button[class*=confirm_btn]")
            if not confirm:
                return result(route, "failed", msg + " 발행 설정 창의 '발행' 버튼을 찾지 못했습니다.",
                              prepared=True, warnings=warnings)
            confirm.click()
            try:
                pg.wait_for_url(POST_URL_RE, timeout=45000)
            except Exception:  # noqa: BLE001
                ok_tab = True
                return result(route, "failed", msg + " 발행 후 글 주소로 넘어가지 않았습니다. 화면의 안내를 확인하세요.",
                              prepared=True, warnings=warnings)
            return result(route, "published", msg + " 발행했습니다.", prepared=True, success=True,
                          post_url=pg.url.split("?")[0], warnings=warnings)
        finally:
            if not ok_tab and close_tab_on_fail and not pg.is_closed():
                try:
                    pg.close(run_before_unload=False)
                except Exception:  # noqa: BLE001
                    pass
            br.close()  # CDP 연결만 끊는다. Chrome 창은 그대로 둔다.


def publish_post(html_path, route: str = "semi", **kw) -> dict:
    if route == "semi":
        return publish_semi_auto(html_path, **kw)
    if route == "browser":
        return publish_via_browser(html_path, **kw)
    return result(route, "failed", "알 수 없는 경로. 공식 글쓰기 API는 없음(2020년 종료). 'semi' 또는 'browser'를 쓰세요.")


def main(argv=None):
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="생성된 글을 반자동으로 게시 준비")
    ap.add_argument("html")
    ap.add_argument("--route", default="semi", choices=["semi", "browser"])
    ap.add_argument("--url", help="글쓰기 화면 주소")
    ap.add_argument("--no-open", action="store_true", help="화면을 열지 않고 복사만")
    ap.add_argument("--open-folder", action="store_true", help="출력 폴더도 열기")
    ap.add_argument("--no-marks", action="store_true", help="이미지 자리 표시 문구 없이 복사")
    ap.add_argument("--post-url", help="사람이 발행한 뒤 얻은 글 주소(결과에 기록)")
    ap.add_argument("--sticker", type=int, action="append", help="browser 경로: 넣을 스티커 순번(0부터). 여러 번 지정 가능")
    ap.add_argument("--auto-publish", action="store_true", help="browser 경로: 발행 설정 창의 '발행'까지 누름")
    ap.add_argument("--allow-sample", action="store_true", help="시연용 샘플 글의 자동 발행 허용(테스트 블로그에서만)")
    a = ap.parse_args(argv)
    print(TOS_NOTICE)
    if a.route == "browser":
        r = publish_via_browser(a.html, write_url=a.url, stickers=a.sticker,
                                auto_publish=a.auto_publish, allow_sample=a.allow_sample)
    else:
        r = publish_semi_auto(a.html, a.url, not a.no_open, a.open_folder, not a.no_marks, a.post_url)
    print(json.dumps(r, ensure_ascii=False, indent=2))
    return 0 if r["status"] != "failed" else 1


if __name__ == "__main__":
    sys.exit(main())

"""사실 검사를 통과한 copy.json으로 카드(1080x1350 PNG)를 그린다. 디자인은 시안 E(style_e.py의 CSS)를 따른다.

- 카드에는 승인 상태를 적지 않는다. 승인 여부는 사이트의 승인 화면과 승인 기록(approval.json)으로 확인한다.

- 사진 배치는 코드가 정한다: 해상도가 충분하면 꽉 채우기, 부족하면 위쪽 띠 + 아래 어둡게(레퍼런스는 꽉 채우기).
- 자르기 중심은 AI가 준 focus_x/y를 쓴다.
- 주소·전화·영업시간·시작 연도는 입력값(fixed) 그대로 코드가 채운다.
- 글은 전부 HTML 이스케이프한다. 글자 수 상한은 facts.validate가 미리 막는다.
"""
import html
import subprocess
import tempfile
import time
from pathlib import Path

from PIL import Image

from . import config as C

from .style_e import CSS as BASE_CSS     # 시안 E의 CSS
from .models import content_hash, save_json

E = html.escape
TMP = Path(tempfile.gettempdir())
W, H = 1080, 1350


def _pos(meta_photo: dict) -> str:
    return f"{round(meta_photo.get('focus_x', 0.5) * 100)}% {round(meta_photo.get('focus_y', 0.5) * 100)}%"


class Ctx:
    def __init__(self, copy, job_input, meta):
        self.copy, self.inp, self.meta = copy, job_input, meta
        self.photos = {p["id"]: p for p in copy["photos"]}
        self.n = len(copy["slides"])
        self.num = 0
        self.name = E(job_input["store_name"])

    def photo(self, pid):
        m = dict(self.meta[pid])
        m.update({k: self.photos.get(pid, {}).get(k) for k in ("focus_x", "focus_y", "white_background") if self.photos.get(pid, {}).get(k) is not None})
        return m

    def url(self, pid):
        return f"url('{self.meta[pid]['file']}')"

    def dots(self, i, dark=False):
        return (f'<div class="dots{" dark" if dark else ""}">'
                + "".join(f'<span class="{"on" if k == i else ""}"></span>' for k in range(self.n)) + "</div>")

    def next_no(self):
        self.num += 1
        return f"{self.num:02d}"


def _lines(s, cls="ds", style=""):
    ls = "<br>".join(E(l["text"]) for l in s.get("lines", []) if l["text"].strip())
    return f'<div class="{cls}" style="{style}">{ls}</div>' if ls else ""


def _bg(ctx, pid, mode_hint=None):
    """사진 배치: 꽉 채우기 또는 위쪽 띠. 돌려주는 값은 (사진 HTML, 어두운 오버레이 HTML, 모드)."""
    m = ctx.photo(pid)
    pos = _pos(m)
    if m["up_full"] <= 1.4:
        return (f'<div class="full" style="background-image:{ctx.url(pid)};background-position:{pos}"></div><div class="shade"></div>', "full")
    return (f'<div class="full" style="bottom:auto;height:900px;background-image:{ctx.url(pid)};background-position:{pos}"></div>'
            '<div class="abs" style="left:0;right:0;top:500px;height:420px;background:linear-gradient(180deg,rgba(16,16,16,0),#101010)"></div>'
            '<div class="abs" style="left:0;right:0;top:0;height:230px;background:linear-gradient(180deg,rgba(0,0,0,.5),rgba(0,0,0,0))"></div>', "band")


def slide_cover(ctx, s, i):
    bg, _ = _bg(ctx, s["photo_id"])
    fx = ctx.inp.get("fixed", {})
    badge = f'<div class="badge"><i>SINCE</i><b>{E(str(fx["since"]))}</b></div>' if fx.get("since") else ""
    t = "<br>".join(f'<span class="y">{E(h["text"])}</span>' if h.get("highlight") else E(h["text"]) for h in s.get("headline", []))
    return f'<div class="page">{bg}<div class="brand">{ctx.name}</div>{badge}<div class="title">{t}</div>{ctx.dots(i)}</div>'


def slide_card(ctx, s, i):
    """place / menu: R1 틀(번호·이름·설명·칸). 흰 배경 상품 사진은 베이지 바탕에 얹는다."""
    pid = s["photo_id"]
    m = ctx.photo(pid)
    no = ctx.next_no()
    chip = s.get("chip_text", "")
    if s["kind"] == "place" and ctx.inp.get("fixed", {}).get("address"):
        chip = f'위치 &nbsp;|&nbsp; {E(ctx.inp["fixed"]["address"])}'
    else:
        chip = E(chip).replace("|", "&nbsp;|&nbsp;")
    chip_html = f'<div class="pill">{chip}</div>' if chip else ""
    text = f'<div class="no">{no}</div><div class="nm">{E(s["name"])}</div>{_lines(s)}{chip_html}'
    if m.get("white_background"):
        return (f'<div class="page cream dark"><div class="full mult" style="bottom:auto;height:900px;background-size:contain;background-repeat:no-repeat;'
                f'background-position:center 55%;background-image:{ctx.url(pid)}"></div><div class="brand">{ctx.name}</div>{text}{ctx.dots(i, True)}</div>')
    bg, _ = _bg(ctx, pid)
    return f'<div class="page">{bg}<div class="brand">{ctx.name}</div>{text}{ctx.dots(i)}</div>'


def slide_process(ctx, s, i):
    """만드는 과정: R3·R4 틀(가는 손글씨 + 큰 원형 확대 사진)."""
    pid = s["photo_id"]
    no = ctx.next_no()
    m = ctx.photo(pid)
    main = (f'<div class="full" style="bottom:auto;height:860px;background-image:{ctx.url(pid)};background-position:{_pos(m)}"></div>'
            '<div class="abs" style="left:0;right:0;top:560px;height:330px;background:linear-gradient(180deg,rgba(16,16,16,0),#101010)"></div>'
            '<div class="abs" style="left:0;right:0;top:0;height:230px;background:linear-gradient(180deg,rgba(0,0,0,.5),rgba(0,0,0,0))"></div>')
    circ = ""
    if s.get("detail_photo_id"):
        d = ctx.photo(s["detail_photo_id"])
        circ = (f'<div class="abs" style="left:540px;top:470px;width:500px;height:500px;border-radius:50%;background-size:cover;background-position:{_pos(d)};'
                f'background-image:{ctx.url(s["detail_photo_id"])};border:3px solid rgba(255,255,255,.55);box-shadow:0 8px 40px rgba(0,0,0,.5)"></div>')
    ls = "".join(f'<span class="strip">{E(l["text"])}</span><br>' for l in s.get("lines", []) if l["text"].strip())
    chip = f'<div class="pill">{E(s["chip_text"])}</div>' if s.get("chip_text") else ""
    return (f'<div class="page">{main}<div class="brand">{ctx.name}</div>{circ}<div class="no">{no}</div><div class="nm">{E(s["name"])}</div>'
            f'<div class="ds hand" style="font-size:37px;line-height:64px;top:1070px">{ls}</div>{chip}{ctx.dots(i)}</div>')


def slide_menu_list(ctx, s, i):
    """메뉴 묶음: R2 스타일(둥근 외곽선 키워드 + 흰 설명 상자 + 원형 사진)."""
    items = s.get("items", [])[:3]
    k = len(items)
    gap = 30
    size = 300
    start = (W - (k * size + (k - 1) * gap)) // 2
    circs = ""
    for n, it in enumerate(items):
        x = start + n * (size + gap)
        circs += (f'<div class="r2circ" style="left:{x}px;top:430px;background-image:{ctx.url(it["photo_id"])}"></div>'
                  f'<div class="r2nm" style="left:{x}px;top:752px">{E(it["name"])}</div>')
    top = f'<div class="abs r2" style="right:68px;top:150px;text-align:right;font-size:50px;line-height:70px">{E(s["label"])}</div>' if s.get("label") else ""
    ls = "<br>".join(E(l["text"]) for l in s.get("lines", []) if l["text"].strip())
    ctx.next_no()
    return (f'<div class="page cream dark"><div class="brand">{ctx.name}</div>{top}{circs}'
            f'<div class="abs r2" style="left:92px;top:1038px;font-size:77px;line-height:90px"><span class="h">#</span> {E(s["name"])}</div>'
            f'<div class="r2box">{ls}</div>{ctx.dots(i, True)}</div>')


def slide_info(ctx, s, i):
    fx = ctx.inp.get("fixed", {})
    rows = []
    for key, label in (("address", "위치"), ("hours", "영업시간"), ("phone", "전화")):
        if fx.get(key):
            rows.append((label, E(str(fx[key])), ""))
    if fx.get("since"):
        rows.append(("시작", E(f"{fx['since']}년"), ""))
    for ex in fx.get("extra", []):
        rows.append((E(ex["label"]), E(ex["value"]), E(ex.get("note", ""))))
    rows = rows[:6]
    rh = "".join(f'<div class="irow"><span class="k">{l}</span><div class="v">{v}{f"<small>{n}</small>" if n else ""}</div></div>' for l, v, n in rows)
    t = "<br>".join(f'<span class="y">{E(h["text"])}</span>' if h.get("highlight") else E(h["text"]) for h in s.get("headline", []))
    credits = f'<div class="tiny">{E(ctx.inp["credits"])}</div>' if ctx.inp.get("credits") else ""
    handle = (f'<div style="position:absolute;left:68px;right:68px;bottom:150px;display:flex;align-items:center;gap:24px">'
              f'<div style="width:88px;height:88px;border-radius:50%;background:#fdff3c;color:#101010;display:grid;place-items:center;font-size:40px;font-weight:800">{E(ctx.inp["store_name"][:1])}</div>'
              f'<div><div style="font-size:36px;font-weight:700">{ctx.name}</div><div style="font-size:28px;color:rgba(255,255,255,.7);margin-top:2px">{E(ctx.inp["handle"])}</div></div></div>'
              ) if ctx.inp.get("handle") else ""
    bgp = s.get("photo_id") or ""
    bg = (f'<div class="full" style="background-image:{ctx.url(bgp)};filter:blur(16px) brightness(.45);transform:scale(1.15)"></div>' if bgp else "")
    return (f'<div class="page">{bg}<div class="brand">{ctx.name}</div><div class="title" style="top:190px">{t}</div>'
            f'<div class="glass" style="top:520px">{rh}</div>{handle}{credits}{ctx.dots(i)}</div>')


BUILDERS = {"cover": slide_cover, "place": slide_card, "menu": slide_card, "process": slide_process,
            "menu_list": slide_menu_list, "info": slide_info}


STATE_VERSION = 2          # 그리는 방식이 바뀌면 올린다. 예전 방식으로 그려 둔 카드를 사이트가 다시 그린다


def render(job: Path, copy: dict, job_input: dict, meta: dict) -> Path:
    ctx = Ctx(copy, job_input, meta)
    pages = []
    for i, s in enumerate(copy["slides"]):
        if s["kind"] == "info" and not s.get("photo_id"):          # info 장 배경은 마지막 사진을 흐리게 깐다(없으면 검정)
            used = [x.get("photo_id") for x in copy["slides"] if x.get("photo_id")]
            s = dict(s, photo_id=used[0] if used else "")
        pages.append(BUILDERS[s["kind"]](ctx, s, i))
    doc = f"<!doctype html><html lang='ko'><head><meta charset='utf-8'><style>{BASE_CSS}</style></head><body>{''.join(pages)}</body></html>"
    src = job / "render.html"
    src.write_text(doc, encoding="utf-8")
    shot = TMP / f"cardnews_{abs(hash(str(job)))}.png"
    shot.unlink(missing_ok=True)
    subprocess.run([C.EDGE, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={TMP / 'cardnews_edge_profile'}",
                    f"--window-size={W},{H * len(pages)}", "--virtual-time-budget=9000", f"--screenshot={shot}", src.as_uri()],
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
    for _ in range(90):                                              # Edge는 명령이 먼저 끝나고 파일이 몇 초 뒤에 생긴다
        if shot.exists():
            time.sleep(1.5)
            break
        time.sleep(1)
    if not shot.exists():
        raise SystemExit("[실패] 화면을 저장하지 못했습니다(Edge 실행 확인).")
    img = Image.open(shot).convert("RGB")
    out = job / "out"
    out.mkdir(exist_ok=True)
    for old in out.glob("*.png"):
        old.unlink()
    for n in range(len(pages)):
        img.crop((0, n * H, W, (n + 1) * H)).save(out / f"{n + 1:02d}.png")
    shot.unlink()
    # 어떤 내용으로 그렸는지 기록한다(사이트가 '내용이 바뀌었는지' 판단하는 데 쓴다)
    save_json(out / "state.json", {"hash": content_hash(copy, job_input), "version": STATE_VERSION})
    return out

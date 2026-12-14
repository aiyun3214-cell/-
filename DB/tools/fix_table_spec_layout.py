r"""테이블명세서 hwpx 의 줄바꿈과 쪽 배치를 정리한다(표 내용은 그대로).

- 목록·정의 표의 '글자처럼 취급'을 끈다: 표가 제목 바로 아래에서 시작하고, 쪽을 넘기면 이어진다.
  (글자처럼 취급 표는 한 덩어리라 남은 자리에 안 들어가면 제목만 앞 쪽에 남고, 쪽보다 크면 잘린다.)
- 칸 너비를 표마다 후보 몇 가지 중 가장 낮게 나오는 것으로 정한다(비고 칸을 넓힘, 작성일자 칸은 한 줄에 들어가게).
- 칸마다 어절 단위 줄 배치(linesegarray)를 직접 써 넣고 행 높이를 맞춘다
  (공공 한글은 저장된 줄 배치가 없으면 글자 단위로 끊는다).
- 표 높이를 어림해서, 한 쪽에 안 들어가는 표 앞에서만 쪽을 나눈다. 쪽보다 큰 표는 새 쪽 맨 위에서 시작한다.
  '2. 테이블 정의서' 제목이 첫 표와 떨어지지 않게, 제목 앞의 쪽 나눔도 같은 기준으로 정한다.
- 한글 줄 나눔 설정(breakNonLatinWord)은 손대지 않는다(BREAK_WORD = 어절 단위, KEEP_WORD = 글자 단위).

사용:  .venv\Scripts\python.exe -I -X utf8 tools\fix_table_spec_layout.py 산출문서\테이블명세서_개취네쒜.hwpx
(입력 파일을 그대로 덮어쓴다. 여러 번 실행해도 같은 결과.)
"""
import html
import re
import shutil
import sys
import zipfile
from pathlib import Path
from xml.dom import minidom

BODY_LINE_PCT = 115     # 표 안 글 줄 간격(%)
SCRIPT_LINE_PCT = 105   # 생성 스크립트 줄 간격(%)
PAGE_CAP = 60000        # 한 쪽에 놓을 표 높이의 상한(어림값; 본문 높이는 약 67,000)
PAGE_FULL = 66000       # 이 높이까지는 한 쪽에 들어간다고 보고, 다음 표는 새 쪽에서 시작한다
SPILL_PAD = 7000        # 쪽을 넘긴 표의 마지막 쪽 높이 어림 오차(다음 표가 걸치지 않게 여유)
HEAD_COST = 3200        # 쪽 맨 위 제목 + 빈 문단
GAP = 1700              # 표 사이 빈 문단
FONT = 1000
CHAR_SIZES = {"21": 900, "23": 900, "24": 1000, "25": 1000}   # 표 안 글자 크기(표 밖에서는 쓰지 않는 글자 모양)
SCRIPT_CHAR = 800       # 생성 스크립트 글자 크기
LIST_CHAR = 850         # 목록 표 본문 글자 크기(한 쪽에 들어가게)
IN_MARGIN = (350, 350, 90, 90)   # 칸 안쪽 여백 좌우상하
LIST_WIDTHS = [[6500, 8500, 32622], [6000, 8000, 33622], [7200, 8800, 31622]]
# 열: 컬럼명, 컬럼 ID, 타입, 길이, NN, PK, FK, UK, CK, 비고 (합 47622)
# 4~5열(NN·PK)은 작성일자 값이 한 줄에 들어가게 3100 이상, 6~7열은 '테이블 ID' 칸이라 2800
DEF_WIDTHS = [
    [5400, 7600, 5200, 2800, 3100, 3100, 2800, 2800, 2200, 12622],
    [4800, 6800, 4600, 2800, 3100, 3100, 2800, 2800, 2200, 14622],
    [6200, 8200, 5000, 2800, 3100, 3100, 2800, 2800, 2200, 11422],
    [4400, 6200, 4300, 2800, 3100, 3100, 2800, 2800, 2200, 15922],
]


def char_w(ch: str) -> float:
    """글자 폭 추정(실제보다 조금 넓게: 넘치지 않게)."""
    if ch == " ":
        return 0.5 * FONT
    if ord(ch) < 0x2000:
        return 0.6 * FONT
    return 1.0 * FONT


def line_starts(text: str, width: float, scale: float) -> list[int]:
    starts, cur, pos = [0], 0.0, 0
    for word in re.split(r"(\s+)", text):
        if not word:
            continue
        w = sum(char_w(c) for c in word) * scale
        if word.isspace():
            cur += w
        elif cur + w <= width:
            cur += w
        elif w <= width:
            starts.append(pos)
            cur = w
        else:
            for i, c in enumerate(word):
                cw = char_w(c) * scale
                if cur + cw > width and cur > 0:
                    starts.append(pos + i)
                    cur = 0.0
                cur += cw
        pos += len(word)
    return starts


def run(src: Path) -> dict:
    zin = zipfile.ZipFile(src)
    header = zin.read("Contents/header.xml").decode("utf-8")

    # ---- 글자 모양: 표 안 글자 크기를 줄이고, 스크립트·목록용 글자 모양을 21에서 복사해 둔다
    cps = {m.group(1): m.group(0) for m in re.finditer(r'<hh:charPr id="(\d+)".*?</hh:charPr>', header, re.S)}
    for cid, size in CHAR_SIZES.items():
        header = header.replace(cps[cid], re.sub(r'(<hh:charPr id="\d+" height=")\d+', rf"\g<1>{size}", cps[cid], count=1), 1)

    def ensure_charpr(size: int) -> str:
        nonlocal header
        cur = {m.group(1): int(m.group(2)) for m in re.finditer(r'<hh:charPr id="(\d+)" height="(\d+)"', header)}
        for k, v in cur.items():
            if v == size and k not in CHAR_SIZES:
                return k
        new = str(max(map(int, cur)) + 1)
        blk = re.sub(r'(<hh:charPr id=")\d+(" height=")\d+', rf"\g<1>{new}\g<2>{size}", cps["21"], count=1)
        header = header.replace("</hh:charProperties>", blk + "</hh:charProperties>", 1)
        header = re.sub(r'(<hh:charProperties itemCnt=")(\d+)"', lambda m: f'{m.group(1)}{int(m.group(2)) + 1}"', header, count=1)
        return new

    script_cp, list_cp = ensure_charpr(SCRIPT_CHAR), ensure_charpr(LIST_CHAR)
    char_h = {m.group(1): int(m.group(2)) for m in re.finditer(r'<hh:charPr id="(\d+)" height="(\d+)"', header)}

    # ---- 문단 모양: 표 본문(30, 21)의 줄 간격을 올리고, 스크립트용 문단 모양을 21에서 복사해 새로 둔다
    pp = {m.group(1): m.group(0) for m in re.finditer(r'<hh:paraPr id="(\d+)".*?</hh:paraPr>', header, re.S)}
    line_sp = {k: int(re.search(r'<hh:lineSpacing type="PERCENT" value="(\d+)"', v).group(1)) for k, v in pp.items()}
    for pid in ("30", "21"):
        header = header.replace(pp[pid], re.sub(r'(<hh:lineSpacing type="PERCENT" value=")\d+', rf"\g<1>{BODY_LINE_PCT}", pp[pid], count=1), 1)
        line_sp[pid] = BODY_LINE_PCT
    have = [k for k in pp if k not in ("30", "21") and line_sp[k] == SCRIPT_LINE_PCT]   # 이미 한 번 돌렸으면 새로 만들지 않는다
    if have:
        script_pp = have[0]
    else:
        script_pp = str(max(int(k) for k in pp) + 1)
        blk = re.sub(r'(<hh:lineSpacing type="PERCENT" value=")\d+', rf"\g<1>{SCRIPT_LINE_PCT}", pp["21"], count=1)
        blk = blk.replace('<hh:paraPr id="21"', f'<hh:paraPr id="{script_pp}"', 1)
        header = header.replace("</hh:paraProperties>", blk + "</hh:paraProperties>", 1)
        header = re.sub(r'(<hh:paraProperties itemCnt=")(\d+)"', lambda m: f'{m.group(1)}{int(m.group(2)) + 1}"', header, count=1)
    line_sp[script_pp] = SCRIPT_LINE_PCT

    sec = zin.read("Contents/section0.xml").decode("utf-8")
    ml, mr, mt, mb = IN_MARGIN

    def lay_cell(tc: str, width: int, mode: str) -> tuple[str, int]:
        """mode: 'plain' | 'script'(생성 스크립트 칸) | 'list'(목록 표 본문)."""
        avail = width - ml - mr
        vert = 0

        def one(m):
            nonlocal vert
            p = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", m.group(0), flags=re.S)
            if mode == "script":
                p = re.sub(r'paraPrIDRef="\d+"', f'paraPrIDRef="{script_pp}"', p, count=1)
                p = re.sub(r'charPrIDRef="\d+"', f'charPrIDRef="{script_cp}"', p)
            elif mode == "list":
                p = re.sub(r'charPrIDRef="\d+"', f'charPrIDRef="{list_cp}"', p)
            pid = re.search(r'paraPrIDRef="(\d+)"', p).group(1)
            cp = re.search(r'charPrIDRef="(\d+)"', p)
            size = char_h.get(cp.group(1), FONT) if cp else FONT
            gap = int(size * (line_sp.get(pid, 100) - 100) / 100)
            text = html.unescape("".join(re.findall(r"<hp:t>([^<]*)</hp:t>", p)))
            segs = []
            for st in line_starts(text, avail, size / FONT):
                segs.append(f'<hp:lineseg textpos="{st}" vertpos="{vert}" vertsize="{size}" textheight="{size}" '
                            f'baseline="{int(size * 0.85)}" spacing="{gap}" horzpos="0" horzsize="{avail}" flags="393216"/>')
                vert += size + gap
            return p[: -len("</hp:p>")] + "<hp:linesegarray>" + "".join(segs) + "</hp:linesegarray></hp:p>"

        out = re.sub(r"<hp:p\b.*?</hp:p>", one, tc, flags=re.S)
        return out, vert + mt + mb

    def layout(tbl: str, widths: list[int]) -> tuple[str, int, int]:
        """표 하나를 주어진 열 너비로 배치한다. (새 표, 전체 높이, 스크립트 제목행 시작 높이)"""
        ncol = int(re.search(r'colCnt="(\d+)"', tbl).group(1))
        is_list = ncol == 3
        assert sum(widths) == int(re.search(r'<hp:sz width="(\d+)"', tbl).group(1)), ncol
        tbl = tbl.replace('<hp:pos treatAsChar="1"', '<hp:pos treatAsChar="0"', 1)
        tbl = re.sub(r'<hp:inMargin left="\d+" right="\d+" top="\d+" bottom="\d+"', f'<hp:inMargin left="{ml}" right="{mr}" top="{mt}" bottom="{mb}"', tbl, count=1)
        tbl = re.sub(r'<hp:cellMargin left="\d+" right="\d+" top="\d+" bottom="\d+"', f'<hp:cellMargin left="{ml}" right="{mr}" top="{mt}" bottom="{mb}"', tbl)
        rows = re.findall(r"<hp:tr>.*?</hp:tr>", tbl, re.S)
        total_h, script_start = 0, 0
        for ri, row in enumerate(rows):
            cells = re.findall(r"<hp:tc\b.*?</hp:tc>", row, re.S)
            col, laid, need = 0, [], 0
            mode = "plain"
            if is_list and ri > 0:
                mode = "list"
            if not is_list and ri == len(rows) - 1:
                mode = "script"
            if not is_list and ri == len(rows) - 2:
                script_start = total_h
            for tc in cells:
                span = int(re.search(r'colSpan="(\d+)"', tc).group(1))
                w = sum(widths[col:col + span])
                col += span
                nt, hgt = lay_cell(tc, w, mode)
                laid.append(re.sub(r'<hp:cellSz width="\d+" height="\d+"/>', f'<hp:cellSz width="{w}" height="@@H@@"/>', nt, count=1))
                need = max(need, hgt)
            assert col == ncol, (col, ncol)
            h = max(need, 1000)
            new_row = row
            for tc, nt in zip(cells, laid):
                new_row = new_row.replace(tc, nt.replace("@@H@@", str(h)), 1)
            tbl = tbl.replace(row, new_row, 1)
            total_h += h
        tbl = re.sub(r'(<hp:sz width="\d+" widthRelTo="ABSOLUTE" height=")\d+', rf"\g<1>{total_h}", tbl, count=1)
        return tbl, total_h, script_start

    def fix_table(tbl: str) -> str:
        is_list = int(re.search(r'colCnt="(\d+)"', tbl).group(1)) == 3
        best = None
        for widths in (LIST_WIDTHS if is_list else DEF_WIDTHS):
            new, h, ss = layout(tbl, widths)
            # 쪽보다 큰 표는 '스크립트 제목'이 쪽 맨 아래에 홀로 남지 않는 쪽을 먼저 고른다(본문 약 67,000, 어림 오차 반영)
            danger = (not is_list) and h > PAGE_CAP and 52000 < (script_start_mod(ss)) < 68500
            key = (danger, h)
            if best is None or key < best[0]:
                best = (key, new, h)
        tid = re.search(r'<hp:tbl id="(\d+)"', best[1]).group(1)
        heights[tid] = best[2]
        return best[1]

    def script_start_mod(ss: int) -> int:
        return ss % 67000

    heights: dict[str, int] = {}
    multi = lambda t: int(re.search(r'rowCnt="(\d+)"', t).group(1)) > 1   # 표지의 1행짜리 표는 그대로 둔다
    sec = re.sub(r"<hp:tbl .*?</hp:tbl>", lambda m: fix_table(m.group(0)) if multi(m.group(0)) else m.group(0), sec, flags=re.S)

    # ---- 표를 담은 문단 자신의 줄 배치(표 높이로 잡혀 있음)를 비우고, 쪽 나눔을 다시 정한다
    def anchor_span(s: str, tid: str) -> tuple[int, int]:
        i = s.find(f'<hp:tbl id="{tid}"')
        a = s.rfind("<hp:p ", 0, i)
        j = s.find("</hp:tbl>", i) + len("</hp:tbl>")
        b = s.find("</hp:p>", j) + len("</hp:p>")
        return a, b

    def set_break(para: str, flag: int) -> str:
        return re.sub(r'pageBreak="\d"', f'pageBreak="{flag}"', para, count=1)

    def after(start: int, h: int) -> int:
        """표를 놓은 뒤 그 쪽에 쌓인 높이(다음 표를 이어 놓을 수 있는지 판단하는 값)."""
        total = start + h
        if total <= PAGE_CAP:
            return total + GAP
        if total <= PAGE_FULL:
            return PAGE_FULL                 # 한 쪽을 거의 채움: 다음 표는 새 쪽
        return total % PAGE_FULL + SPILL_PAD + GAP

    order = [t for t in re.findall(r'<hp:tbl id="(\d+)"', sec) if t in heights]
    breaks = 0
    cur = 0
    for k, tid in enumerate(order):
        a, b = anchor_span(sec, tid)
        para = sec[a:b]
        j = para.rfind("</hp:tbl>") + len("</hp:tbl>")
        para = para[:j] + re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", para[j:], flags=re.S)
        h = heights[tid]
        if k == 0:                                       # 목록 표: '1. 테이블 목록' 제목 아래에서 시작
            para = set_break(para, 0)
            cur = after(HEAD_COST, h)
            sec = sec[:a] + para + sec[b:]
            continue
        if k == 1:                                       # '2. 테이블 정의서' 제목은 첫 표와 같은 쪽에 둔다
            hi = sec.find("2. 테이블 정의서")
            ha = sec.rfind("<hp:p ", 0, hi)
            hb = sec.find("</hp:p>", hi) + len("</hp:p>")
            if cur + 2400 + h <= PAGE_CAP:               # 목록 끝 쪽에 제목과 첫 표가 모두 들어가면 쪽을 나누지 않는다
                sec = sec[:ha] + set_break(sec[ha:hb], 0) + sec[hb:]
                cur += 2400
            else:
                sec = sec[:ha] + set_break(sec[ha:hb], 1) + sec[hb:]
                cur = HEAD_COST
            a, b = anchor_span(sec, tid)
            para = sec[a:b]
            j = para.rfind("</hp:tbl>") + len("</hp:tbl>")
            para = para[:j] + re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", para[j:], flags=re.S)
            first_on_page = True
        else:
            first_on_page = cur <= 0
        if cur + h > PAGE_CAP and not first_on_page and k != 1:
            para = set_break(para, 1)
            breaks += 1
            cur = 0
        else:
            para = set_break(para, 0)
        cur = after(cur, h)
        sec = sec[:a] + para + sec[b:]

    tmp = src.with_name(src.stem + ".tmp.hwpx")
    with zipfile.ZipFile(tmp, "w") as zout:
        for info in zin.infolist():
            data = zin.read(info.filename)
            if info.filename == "Contents/header.xml":
                data = header.encode("utf-8")
            elif info.filename == "Contents/section0.xml":
                data = sec.encode("utf-8")
            zout.writestr(zipfile.ZipInfo(info.filename, info.date_time), data,
                          compress_type=zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED)
    zin.close()
    z = zipfile.ZipFile(tmp)
    assert z.testzip() is None and z.namelist()[0] == "mimetype"
    for f in ("Contents/header.xml", "Contents/section0.xml"):
        minidom.parseString(z.read(f))
    z.close()
    shutil.move(tmp, src)
    return {"tables": len(order), "page_breaks": breaks, "heights": heights, "order": order}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    r = run(Path(sys.argv[1]))
    hs = [r["heights"][t] for t in r["order"]]
    print(f"ok 표 {r['tables']}개, 새로 나눈 쪽 {r['page_breaks']}곳, 목록 표 높이 {hs[0]}, 정의 표 높이 최대 {max(hs[1:])} 최소 {min(hs[1:])}, 쪽 상한 {PAGE_CAP}")
    print("쪽보다 큰 표:", sum(1 for h in hs[1:] if h > PAGE_CAP), "개")

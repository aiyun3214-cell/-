"""요구사항분석서 hwpx 표 줄바꿈·배치 정리.
- 표 본문(문단 모양 21, 22) 줄 간격 100% -> LINE_PCT
- 한글 줄 나눔 설정은 손대지 않음(hwpx에서 BREAK_WORD = 어절 단위, KEEP_WORD = 글자 단위)
- 세 표의 칸 너비 재배분
- 바꾼 표의 칸마다 어절 단위 줄 배치(linesegarray)를 직접 써 넣고, 행 높이를 그 줄 수에 맞춤
  (공공 한글은 저장된 줄 배치가 있으면 그대로 쓰고, 없으면 글자 단위로 끊는다)
- 세 표의 '글자처럼 취급'을 끔: 소제목 바로 아래에서 시작해 쪽을 넘기며 이어지게
사용: python -I fix_layout.py 입력.hwpx 출력.hwpx
"""
import html
import re
import sys
import zipfile
from xml.dom import minidom

SRC, DST = sys.argv[1], sys.argv[2]
LINE_PCT = 135
FONT = 1100
NEW_WIDTHS = {
    ("요구사항 ID", "구분", "요구사항명", "상세 내용", "출처", "관련 테이블"): [5300, 3400, 6600, 18465, 5600, 8500],
    ("부모 객체", "자식 객체", "관계", "연결 컬럼", "비고"): [10200, 11800, 4200, 13700, 7965],
    ("객체 명", "속성 명"): [16000, 31865],
}

zin = zipfile.ZipFile(SRC)
_h = zin.read("Contents/header.xml").decode("utf-8")
CHAR_H = {m.group(1): int(m.group(2)) for m in re.finditer(r'<hh:charPr id="(\d+)" height="(\d+)"', _h)}
LINE_SP = {}
for m in re.finditer(r'<hh:paraPr id="(\d+)".*?</hh:paraPr>', _h, re.S):
    v = re.search(r'<hh:lineSpacing type="PERCENT" value="(\d+)"', m.group(0))
    LINE_SP[m.group(1)] = int(v.group(1)) if v else 160
LINE_SP.update({"21": LINE_PCT, "22": LINE_PCT})
FIXED_IDS = []


def char_w(ch: str) -> float:
    """글자 폭 추정(실제보다 조금 넓게: 넘치지 않게)."""
    if ch == " ":
        return 0.5 * FONT
    if ord(ch) < 0x2000:
        return 0.6 * FONT
    return 1.0 * FONT


def line_starts(text: str, width: float, scale: float) -> list[int]:
    """어절 단위로 나눈 줄의 시작 위치. 칸보다 긴 낱말만 글자 단위로 자른다."""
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


def layout_cell(tc: str, avail: int) -> tuple[str, int]:
    vert = 0

    def one(m):
        nonlocal vert
        p = m.group(0)
        pp = re.search(r'paraPrIDRef="(\d+)"', p).group(1)
        cp = re.search(r'charPrIDRef="(\d+)"', p)
        size = CHAR_H.get(cp.group(1), FONT) if cp else FONT
        gap = int(size * (LINE_SP.get(pp, 100) - 100) / 100)
        text = html.unescape("".join(re.findall(r"<hp:t>([^<]*)</hp:t>", p)))
        segs = []
        for st in line_starts(text, avail, size / FONT):
            segs.append(f'<hp:lineseg textpos="{st}" vertpos="{vert}" vertsize="{size}" textheight="{size}" '
                        f'baseline="{int(size * 0.85)}" spacing="{gap}" horzpos="0" horzsize="{avail}" flags="393216"/>')
            vert += size + gap
        return p[: -len("</hp:p>")] + "<hp:linesegarray>" + "".join(segs) + "</hp:linesegarray></hp:p>"

    out = re.sub(r"<hp:p\b.*?</hp:p>", one, tc, flags=re.S)
    return out, vert


def fix_table(tbl: str) -> str:
    rows = re.findall(r"<hp:tr>.*?</hp:tr>", tbl, re.S)
    hdr = tuple("".join(re.findall(r"<hp:t>([^<]*)</hp:t>", c)) for c in re.findall(r"<hp:tc\b.*?</hp:tc>", rows[0], re.S))
    widths = NEW_WIDTHS.get(hdr)
    if widths is None:
        return tbl
    FIXED_IDS.append(re.search(r'<hp:tbl id="(\d+)"', tbl).group(1))
    tbl = re.sub(r"<hp:linesegarray>.*?</hp:linesegarray>", "", tbl, flags=re.S)
    tbl = tbl.replace('<hp:pos treatAsChar="1"', '<hp:pos treatAsChar="0"', 1)
    rows = re.findall(r"<hp:tr>.*?</hp:tr>", tbl, re.S)
    total = int(re.search(r'<hp:sz width="(\d+)"', tbl).group(1))
    assert sum(widths) == total, (hdr, sum(widths), total)
    ml, mr, mt, mb = map(int, re.search(r'<hp:inMargin left="(\d+)" right="(\d+)" top="(\d+)" bottom="(\d+)"', tbl).groups())
    total_h = 0
    for row in rows:
        cells = re.findall(r"<hp:tc\b.*?</hp:tc>", row, re.S)
        assert len(cells) == len(widths)
        laid, need = [], 0
        for ci, tc in enumerate(cells):
            nt, hgt = layout_cell(tc, widths[ci] - ml - mr)
            laid.append(nt)
            need = max(need, hgt)
        old_h = int(re.search(r'<hp:cellSz width="\d+" height="(\d+)"', cells[0]).group(1))
        h = max(old_h, need + mt + mb + 200)
        new_row = row
        for ci, tc in enumerate(cells):
            nt = re.sub(r'<hp:cellSz width="\d+" height="\d+"/>', f'<hp:cellSz width="{widths[ci]}" height="{h}"/>', laid[ci], count=1)
            new_row = new_row.replace(tc, nt, 1)
        tbl = tbl.replace(row, new_row, 1)
        total_h += h
    return re.sub(r'(<hp:sz width="\d+" widthRelTo="ABSOLUTE" height=")\d+', rf"\g<1>{total_h}", tbl, count=1)


def drop_anchor_lineseg(s: str, tbl_id: str) -> str:
    """표를 담은 문단 자신의 줄 배치(표 높이로 잡혀 있음)를 비운다."""
    i = s.find(f'<hp:tbl id="{tbl_id}"')
    j = s.find("</hp:tbl>", i) + len("</hp:tbl>")
    while s.find("<hp:tbl ", i + 1, j) != -1:          # 표 안의 표가 있으면 바깥 닫는 태그까지
        i = s.find("<hp:tbl ", i + 1, j)
        j = s.find("</hp:tbl>", j) + len("</hp:tbl>")
    end_p = s.find("</hp:p>", j)
    seg = re.search(r"<hp:linesegarray>.*?</hp:linesegarray>", s[j:end_p], re.S)
    if seg:
        s = s[:j] + s[j:end_p].replace(seg.group(0), "", 1) + s[end_p:]
    return s


zout = zipfile.ZipFile(DST, "w")
for info in zin.infolist():
    data = zin.read(info.filename)
    if info.filename == "Contents/header.xml":
        h = data.decode("utf-8")  # 줄 나눔 설정은 그대로 둔다(BREAK_WORD가 어절 단위)
        for pid in ("21", "22"):
            blk = re.search(r'<hh:paraPr id="%s".*?</hh:paraPr>' % pid, h, re.S).group(0)
            h = h.replace(blk, blk.replace('<hh:lineSpacing type="PERCENT" value="100"', f'<hh:lineSpacing type="PERCENT" value="{LINE_PCT}"'), 1)
        data = h.encode("utf-8")
    elif info.filename == "Contents/section0.xml":
        s = data.decode("utf-8")
        s = re.sub(r"<hp:tbl .*?</hp:tbl>", lambda m: fix_table(m.group(0)), s, flags=re.S)
        for tid in FIXED_IDS:
            s = drop_anchor_lineseg(s, tid)
        data = s.encode("utf-8")
    zout.writestr(zipfile.ZipInfo(info.filename, info.date_time), data,
                  compress_type=zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED)
zout.close()

z = zipfile.ZipFile(DST)
for f in ("Contents/header.xml", "Contents/section0.xml"):
    minidom.parseString(z.read(f))
print("ok", DST, "fixed tables:", len(FIXED_IDS))

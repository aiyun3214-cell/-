"""한글(hwpx) 양식 채우기 도구 (표준 라이브러리만 사용).

hwpx는 zip 안의 XML 문서다. 이 모듈은 양식 hwpx를 읽어 표의 칸에 글을 넣고, 행을 늘리고,
표를 통째로 복사해서 새 hwpx로 저장한다. 원본 양식 파일은 절대 덮어쓰지 않는다.

한계(정직하게): 한글 프로그램으로 열어 본 것이 아니라, 구조(XML 문법, 행·열 번호, 표 크기)만 검사한다.
글자 모양은 양식 칸의 것을 그대로 쓰고, 새로 만든 문단은 줄 배치 정보(linesegarray)를 비워 둔다.
한글이 열 때 다시 계산하지만, 최종 모양은 한글에서 한 번 확인해야 한다.
"""
from __future__ import annotations

import re
import zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

_TOK = re.compile(r"<hp:p\b[^>]*?/>|<hp:p\b[^>]*>|</hp:p>")
_ROW = re.compile(r"<hp:tr>.*?</hp:tr>", re.S)
_CELL = re.compile(r"<hp:tc\b.*?</hp:tc>", re.S)
_LINESEG = re.compile(r"<hp:linesegarray>.*?</hp:linesegarray>", re.S)


def esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _split_top_paragraphs(sec: str) -> tuple[str, list[str], str]:
    """section0.xml을 (머리, 최상위 문단 목록, 꼬리)로 나눈다. 표 안의 문단은 문단 안에 그대로 남는다."""
    spans, depth, start = [], 0, 0
    for m in _TOK.finditer(sec):
        tok = m.group(0)
        if tok.endswith("/>"):
            if depth == 0:
                spans.append((m.start(), m.end()))
            continue
        if tok.startswith("</"):
            depth -= 1
            if depth == 0:
                spans.append((start, m.end()))
        else:
            if depth == 0:
                start = m.start()
            depth += 1
    head = sec[: spans[0][0]]
    tail = sec[spans[-1][1]:]
    return head, [sec[a:b] for a, b in spans], tail


class Table:
    """문단 하나에 들어 있는 표 하나. 행·칸 단위로 고친 뒤 to_para()로 다시 문단으로 만든다."""

    def __init__(self, para: str):
        s = para.index("<hp:tbl")
        e = para.index("</hp:tbl>") + len("</hp:tbl>")
        self.pre, body, self.post = para[:s], para[s:e], para[e:]
        first = body.index("<hp:tr>")
        last = body.rindex("</hp:tr>") + len("</hp:tr>")
        self.head, self.tailx = body[:first], body[last:]
        self.rows: list[list[str]] = [_CELL.findall(r) for r in _ROW.findall(body[first:last])]
        if "rowSpan=\"" in body and re.search(r'rowSpan="(?!1")\d+"', body):
            raise ValueError("rowSpan이 2 이상인 표는 지원하지 않습니다.")

    # ── 읽기 ──
    @staticmethod
    def cell_text(cell: str) -> str:
        return "".join(re.findall(r"<hp:t>([^<]*)</hp:t>", cell))

    def text(self, r: int, c: int) -> str:
        return self.cell_text(self.rows[r][c])

    # ── 쓰기 ──
    @staticmethod
    def _with_text(cell: str, text: str, char_id: str | None, para_pr: str | None = None) -> str:
        m = re.search(r"(<hp:subList\b[^>]*>)(.*?)(</hp:subList>)", cell, re.S)
        inner = m.group(2)
        pa = re.search(r"<hp:p\b([^>]*)>", inner).group(1)
        if para_pr:  # 문단 모양(정렬 등)을 바꾼다. 예: 가운데 정렬 칸에 왼쪽 정렬 글을 넣을 때
            pa = re.sub(r'paraPrIDRef="\d+"', f'paraPrIDRef="{para_pr}"', pa, count=1)
        cid = char_id or re.search(r'charPrIDRef="(\d+)"', inner).group(1)
        paras = []
        for line in str(text).split("\n"):
            if line == "":
                paras.append(f'<hp:p{pa}><hp:run charPrIDRef="{cid}"/></hp:p>')
            else:
                paras.append(f'<hp:p{pa}><hp:run charPrIDRef="{cid}"><hp:t>{esc(line)}</hp:t></hp:run></hp:p>')
        return cell[: m.start(2)] + "".join(paras) + cell[m.end(2):]

    def set(self, r: int, c: int, text: str, char_id: str | None = None, para_pr: str | None = None) -> None:
        self.rows[r][c] = self._with_text(self.rows[r][c], text, char_id, para_pr)

    def set_row(self, r: int, values: list[str], char_id: str | None = None,
                col_pr: list[str | None] | None = None) -> None:
        for c, v in enumerate(values):
            self.set(r, c, v, char_id, (col_pr or [None] * len(values))[c])

    def clone_row(self, src: int, after: int | None = None, blank: bool = True) -> int:
        row = list(self.rows[src])
        if blank:
            row = [self._with_text(x, "", None) for x in row]
        at = (src if after is None else after) + 1
        self.rows.insert(at, row)
        return at

    def resize_body(self, first: int, last: int, count: int) -> None:
        """본문 행(first~last, 양쪽 포함)이 count개가 되도록 마지막 행을 복사해 늘리거나 남는 행을 지운다."""
        have = last - first + 1
        for _ in range(max(0, count - have)):
            self.clone_row(last)  # 항상 last 바로 뒤에 같은 모양의 빈 행이 들어간다
        if count < have:
            del self.rows[first + count: last + 1]

    # ── 저장 ──
    def _renumber(self) -> None:
        for r, row in enumerate(self.rows):
            for i, c in enumerate(row):
                row[i] = re.sub(r'(<hp:cellAddr colAddr="\d+" rowAddr=")\d+(")', rf"\g<1>{r}\g<2>", c)

    def _heights(self) -> int:
        total = 0
        for row in self.rows:
            hs = [int(h) for c in row for h in re.findall(r'<hp:cellSz width="\d+" height="(\d+)"', c)]
            total += max(hs) if hs else 0
        return total

    def set_id(self, new_id: int, z_order: int | None = None) -> None:
        self.head = re.sub(r'(<hp:tbl id=")\d+(")', rf"\g<1>{new_id}\g<2>", self.head, count=1)
        if z_order is not None:
            self.head = re.sub(r'(zOrder=")\d+(")', rf"\g<1>{z_order}\g<2>", self.head, count=1)

    def to_para(self) -> str:
        self._renumber()
        head = re.sub(r'rowCnt="\d+"', f'rowCnt="{len(self.rows)}"', self.head, count=1)
        head = re.sub(r'(<hp:sz width="\d+" widthRelTo="ABSOLUTE" height=")\d+(")', rf"\g<1>{self._heights()}\g<2>", head, count=1)
        body = head + "".join("<hp:tr>" + "".join(r) + "</hp:tr>" for r in self.rows) + self.tailx
        return self.pre + body + _LINESEG.sub("", self.post)

    # ── 새 모양의 표 만들기 ──
    def reshape(self, widths: list[int], header: list[str], body: list[list[str]],
                header_cell=(0, 0), body_cell=(1, 0), char_id: str | None = None,
                col_pr: list[str | None] | None = None) -> None:
        """이 표를 len(widths)열 표로 다시 만든다. 머리칸·본문칸의 서식은 양식의 칸을 복사한다."""
        hc, bc = self.rows[header_cell[0]][header_cell[1]], self.rows[body_cell[0]][body_cell[1]]
        h = int(re.search(r'<hp:cellSz width="\d+" height="(\d+)"', bc).group(1))

        def make(tpl: str, col: int, w: int, text: str, pr: str | None = None) -> str:
            x = re.sub(r'<hp:cellAddr colAddr="\d+" rowAddr="\d+"/>', f'<hp:cellAddr colAddr="{col}" rowAddr="0"/>', tpl)
            x = re.sub(r'<hp:cellSpan colSpan="\d+" rowSpan="\d+"/>', '<hp:cellSpan colSpan="1" rowSpan="1"/>', x)
            x = re.sub(r'<hp:cellSz width="\d+" height="(\d+)"/>', rf'<hp:cellSz width="{w}" height="\g<1>"/>', x)
            return self._with_text(x, text, char_id, pr)

        pr = col_pr or [None] * len(widths)
        self.rows = [[make(hc, i, w, header[i]) for i, w in enumerate(widths)]]
        for vals in body:
            self.rows.append([make(bc, i, w, vals[i], pr[i]) for i, w in enumerate(widths)])
        total = sum(widths)
        self.head = re.sub(r'colCnt="\d+"', f'colCnt="{len(widths)}"', self.head, count=1)
        self.head = re.sub(r'(<hp:sz width=")\d+(")', rf"\g<1>{total}\g<2>", self.head, count=1)


class Form:
    """hwpx 양식 하나."""

    def __init__(self, path: str | Path):
        self.src = Path(path)
        with zipfile.ZipFile(self.src) as z:
            self.infos = z.infolist()
            self.files = {i.filename: z.read(i.filename) for i in self.infos}
        sec = self.files["Contents/section0.xml"].decode("utf-8")
        self.head, self.paras, self.tail = _split_top_paragraphs(sec)
        self._next_id = 1_500_000_000
        self._z = max([int(x) for p in self.paras for x in re.findall(r'zOrder="(\d+)"', p)] + [0])

    # ── 찾기 ──
    def find(self, text: str, tables_only: bool = False) -> int:
        for i, p in enumerate(self.paras):
            if text in "".join(re.findall(r"<hp:t>([^<]*)</hp:t>", p)) and (not tables_only or "<hp:tbl" in p):
                return i
        raise KeyError(f"'{text}'가 들어 있는 문단을 찾지 못했습니다.")

    def table_paras(self) -> list[int]:
        return [i for i, p in enumerate(self.paras) if "<hp:tbl" in p]

    def table(self, para_index: int) -> Table:
        return Table(self.paras[para_index])

    def put(self, para_index: int, t: Table) -> None:
        self.paras[para_index] = t.to_para()

    def clone_table(self, para_index: int) -> Table:
        """표 문단을 복사해서 새 표(고유 번호 부여)를 돌려준다. 문서에 넣는 것은 insert()로 따로 한다."""
        t = Table(self.paras[para_index])
        self._next_id += 1
        self._z += 1
        t.set_id(self._next_id, self._z)
        return t

    def insert(self, at: int, *paras: str) -> None:
        self.paras[at:at] = list(paras)

    def delete(self, start: int, stop: int) -> None:
        del self.paras[start:stop]

    @staticmethod
    def with_page_break(para: str) -> str:
        return re.sub(r'pageBreak="0"', 'pageBreak="1"', para, count=1)

    def set_text_para(self, para_index: int, text: str) -> None:
        """글자만 있는 문단의 글을 바꾼다(서식은 첫 글자 모양 유지)."""
        p = self.paras[para_index]
        m = re.search(r'<hp:run charPrIDRef="(\d+)"', p)
        o = re.match(r"<hp:p\b[^>]*>", p).group(0)
        self.paras[para_index] = f'{o}<hp:run charPrIDRef="{m.group(1)}"><hp:t>{esc(text)}</hp:t></hp:run></hp:p>'

    # ── 저장 ──
    def xml(self) -> str:
        return self.head + "".join(self.paras) + self.tail

    def save(self, out: str | Path) -> Path:
        out = Path(out)
        if out.resolve() == self.src.resolve():
            raise ValueError("원본 양식을 덮어쓸 수 없습니다. 다른 경로에 저장하세요.")
        sec = self.xml()
        ET.fromstring(sec)  # 문법 검사. 틀리면 여기서 예외
        out.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out, "w") as z:
            for info in self.infos:
                data = sec.encode("utf-8") if info.filename == "Contents/section0.xml" else self.files[info.filename]
                comp = zipfile.ZIP_STORED if info.filename == "mimetype" else zipfile.ZIP_DEFLATED
                z.writestr(zipfile.ZipInfo(info.filename, date_time=info.date_time), data, compress_type=comp)
        return out


def dump_text(path: str | Path) -> str:
    """검증용: hwpx의 본문 글자를 표 구조와 함께 간단히 뽑는다."""
    with zipfile.ZipFile(path) as z:
        sec = z.read("Contents/section0.xml").decode("utf-8")
    ET.fromstring(sec)
    _, paras, _ = _split_top_paragraphs(sec)
    out = []
    for p in paras:
        if "<hp:tbl" in p:
            t = Table(p)
            out.append(f"[표 {len(t.rows)}행 x {len(t.rows[0])}칸]")
            for r in t.rows:
                out.append("  | " + " | ".join(Table.cell_text(c).replace("\n", " ") for c in r))
        else:
            txt = "".join(re.findall(r"<hp:t>([^<]*)</hp:t>", p))
            if txt.strip():
                out.append(txt)
    return "\n".join(out)

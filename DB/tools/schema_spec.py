"""마이그레이션 SQL과 docs/DB설계서.md에서 테이블·컬럼 명세를 뽑는다 (표준 라이브러리만 사용).

산출문서(테이블 명세서 등)를 손으로 옮겨 적다가 틀리지 않도록, 실제 SQL을 읽어서 만든다.
설명(비고)은 우선순위 순으로 OVERRIDES → 설계서의 "의미" 열 → SQL 주석을 쓴다.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 한 줄에 컬럼이 여러 개 묶여 설계서에 적힌 것들은 컬럼별로 따로 적어 준다.
OVERRIDES: dict[tuple[str, str], str] = {
    ("members", "name"): "이름",
    ("members", "phone"): "연락처(선택)",
    ("members", "interest_region_code"): "관심 지역 코드",
    ("members", "interest_industry_code"): "관심 업종 코드",
    ("members", "plan"): "요금제",
    ("members", "plan_expires_at"): "요금제 만료 시각",
    ("members", "terms_agreed_at"): "약관 동의 시각",
    ("members", "privacy_agreed_at"): "개인정보 수집·이용 동의 시각",
    ("members", "marketing_agreed"): "마케팅 수신 동의 여부",
    ("members", "marketing_agreed_at"): "마케팅 수신 동의 시각",
    ("trend_analysis", "week_start"): "주 시작일(월요일)",
    ("trend_analysis", "week_end"): "주 종료일(일요일)",
    ("trend_analysis", "region_code"): "시군구 코드. 전체는 ALL",
    ("trend_analysis", "region_name"): "지역 이름",
    ("trend_analysis", "industry_code"): "업종 코드. 전체는 ALL",
    ("trend_analysis", "industry_name"): "업종 이름",
    ("members", "role"): "권한 구분",
    ("members", "status"): "회원 상태",
    ("members", "email"): "이메일(소문자, 중복 불가)",
    ("trend_analysis", "category"): "트렌드 분류",
    ("trend_analysis", "trend_label"): "트렌드 상태 라벨",
    ("stores", "region_code"): "지역 코드(회원의 관심 지역 코드와 같은 체계)",
    ("stores", "address"): "주소",
    ("trend_formats", "view_count"): "조회 수",
    ("trend_formats", "like_count"): "좋아요 수",
    ("trend_formats", "comment_count"): "댓글 수",
}
GENERIC = {"created_at": "생성 시각", "updated_at": "수정 시각"}

# 2026-12-02 DB 통합으로 대체되었거나 보류된 마이그레이션. 산출문서에는 지금 있는 테이블만 넣으려고 읽지 않는다.
SUPERSEDED = {
    "20261125_create_members_and_trend_analysis.sql",   # members, trend_analysis 삭제됨 (members는 웹사이트 구조로 재생성)
    "20261125_create_landing_tables.sql",               # stores, trend_formats, inquiries, reel_* 삭제됨
    "20261202_create_trade_area_and_reports.sql",       # 보류, 실행하지 않음
}


@dataclass
class Column:
    name: str
    type: str
    length: str = ""
    nn: bool = False
    pk: bool = False
    fk: str = ""          # 예: members(id)
    fk_on_delete: str = ""  # cascade / set null
    uk: bool = False
    ck: bool = False
    default: str = ""
    enum: list[str] = field(default_factory=list)
    sql_comment: str = ""
    note: str = ""


@dataclass
class TableSpec:
    name: str
    columns: list[Column]
    create_sql: str
    extra_sql: str  # 인덱스, RLS


def _strip_comment(line: str) -> tuple[str, str]:
    code, _, cm = line.partition("--")
    return code.rstrip(), cm.strip()


def _items(body: str) -> list[tuple[str, str]]:
    """create table 괄호 안을 (정의, 주석) 목록으로 나눈다."""
    items, buf, cms, depth = [], [], [], 0
    lines = body.splitlines()
    for ln in lines:
        code, cm = _strip_comment(ln)
        if not code.strip():
            continue
        buf.append(code.strip())
        if cm:
            cms.append(cm)
        depth += code.count("(") - code.count(")")
        if depth == 0 and code.rstrip().endswith(","):
            items.append((" ".join(buf).rstrip(","), " ".join(cms)))
            buf, cms = [], []
    if buf:
        items.append((" ".join(buf).rstrip(","), " ".join(cms)))
    return items


def _parse_column(text: str, cm: str) -> Column:
    """컬럼 정의 한 줄(예: `plan varchar(10) not null default 'free'`)을 Column으로 바꾼다."""
    text = re.sub(r"^(\w+)\s+double precision\b", r"\1 double_precision", text)
    cm_ = re.match(r"(\w+)\s+(\S+)\s*(.*)", text)
    col, typ, rest = cm_.group(1), cm_.group(2), cm_.group(3)
    if typ == "double_precision":
        typ = "double precision"
    length = ""
    lm = re.match(r"(\w+)\(([\d, ]+)\)", typ)
    if lm:
        typ, length = lm.group(1), lm.group(2).replace(" ", "")
    c = Column(name=col, type=typ, length=length, sql_comment=cm)
    c.pk = "primary key" in rest
    c.nn = c.pk or "not null" in rest
    c.uk = bool(re.search(r"\bunique\b", rest))
    c.ck = "check (" in rest
    fm = re.search(r"references\s+(?:public\.)?([\w.]+)\((\w+)\)(?:\s+on delete (cascade|set null))?", rest)
    if fm:
        c.fk, c.fk_on_delete = f"{fm.group(1)}({fm.group(2)})", fm.group(3) or ""
    dm = re.search(r"(?<!by )default\s+('[^']*'(?:::\w+)?|[\w.]+\(\)|\w+)", rest)
    if dm:
        c.default = dm.group(1)
    em = re.search(r"\bin\s*\(([^)]*)\)", rest)
    if em:
        c.enum = re.findall(r"'([^']*)'", em.group(1))
    return c


def _apply_alter_add_column(sql: str, specs: dict[str, TableSpec]) -> None:
    """`alter table public.X add column if not exists ...;` 로 더한 컬럼을 표 정의에 이어 붙인다.
    새 컬럼의 주석에는 세미콜론(;)을 쓰지 않는다(문장 끝을 찾는 데 쓰기 때문)."""
    for m in re.finditer(r"alter table public\.(\w+)\s+(add column\b[^;]*);", sql, re.I):
        name, body = m.group(1), m.group(2)
        if name not in specs:
            continue
        spec = specs[name]
        have = {c.name for c in spec.columns}
        for text, cm in _items(body):
            text = re.sub(r"^add column\s+(if not exists\s+)?", "", text, flags=re.I)
            if not text:
                continue
            c = _parse_column(text, cm)
            if c.name not in have:
                spec.columns.append(c)
                have.add(c.name)
        # 주석을 뺀 한 줄짜리 문장으로 적어 둔다
        clean = " ".join(_strip_comment(ln)[0].strip() for ln in m.group(0).splitlines() if _strip_comment(ln)[0].strip())
        clean = re.sub(r"\s+", " ", clean)
        spec.extra_sql = (spec.extra_sql + "\n" if spec.extra_sql else "") + clean
    for m in re.finditer(r"create\s+(?:unique\s+)?index\s+if\s+not\s+exists\s+\w+\s+on\s+public\.(\w+)\b.*?;", sql, re.S):
        name = m.group(1)
        stmt = re.sub(r"\s+", " ", m.group(0))
        if name in specs and stmt not in specs[name].extra_sql:
            specs[name].extra_sql += ("\n" if specs[name].extra_sql else "") + stmt


def _apply_drops(sql: str, specs: dict[str, TableSpec]) -> None:
    """`drop table if exists public.X, public.Y;` 로 지운 표를 명세에서 뺀다. 주석(--)은 무시한다."""
    code = "\n".join(_strip_comment(ln)[0] for ln in sql.splitlines())
    for m in re.finditer(r"drop\s+table\s+if\s+exists\s+([^;]+);", code, re.I):
        for name in re.findall(r"public\.(\w+)", m.group(1)):
            specs.pop(name, None)


def parse_migrations(mig_dir: Path | None = None) -> dict[str, TableSpec]:
    mig_dir = mig_dir or ROOT / "supabase" / "migrations"
    specs: dict[str, TableSpec] = {}
    for f in sorted(mig_dir.glob("*.sql")):
        if f.name in SUPERSEDED:
            continue
        sql = f.read_text(encoding="utf-8")
        for m in re.finditer(r"create table if not exists public\.(\w+)\s*\(", sql):
            name = m.group(1)
            end = sql.index("\n);", m.end())
            body = sql[m.end(): end]
            create_sql = sql[m.start(): end + 3].rstrip()
            if not create_sql.endswith(";"):
                create_sql += ";"
            cols: dict[str, Column] = {}
            constraints: list[str] = []
            for text, cm in _items(body):
                if re.match(r"(constraint\s+\w+\s+)?(unique|check|primary\s+key|foreign\s+key)\b", text, re.I):
                    constraints.append(text)
                    continue
                c = _parse_column(text, cm)
                cols[c.name] = c
            for text in constraints:  # 표 단위 제약: 기본키, 유니크, 체크
                pm = re.match(r"(?:constraint\s+\w+\s+)?primary\s+key\s*\(([^)]*)\)", text, re.I)
                if pm:
                    for n in re.findall(r"\w+", pm.group(1)):
                        if n in cols:
                            cols[n].pk = True
                            cols[n].nn = True
                if re.search(r"\bunique\s*\(([^)]*)\)", text):
                    for n in re.findall(r"\w+", re.search(r"\bunique\s*\(([^)]*)\)", text).group(1)):
                        if n in cols:
                            cols[n].uk = True
                if re.search(r"\bcheck\s*\(", text):
                    for n in cols:
                        if re.search(rf"\b{n}\b", text.split("check", 1)[1]):
                            cols[n].ck = True
            extra = []
            for im in re.finditer(rf"create\s+(?:unique\s+)?index\s+if\s+not\s+exists\s+\w+\s+on\s+public\.{name}\b.*?;", sql, re.S):
                extra.append(re.sub(r"\s+", " ", im.group(0)))
                if re.match(r"create\s+unique", im.group(0)):  # 유니크 인덱스도 UK로 표시(한 컬럼짜리만)
                    um = re.search(r"\(([^)]*)\)", im.group(0))
                    idx_cols = [n.strip() for n in um.group(1).split(",")] if um else []
                    if len(idx_cols) == 1 and idx_cols[0] in cols:
                        cols[idx_cols[0]].uk = True
            rls = f"alter table public.{name} enable row level security;"
            if rls in sql:
                extra.append(rls)
            specs[name] = TableSpec(name, list(cols.values()), create_sql, "\n".join(extra))
        _apply_alter_add_column(sql, specs)   # 이 파일이 기존 표에 더한 컬럼·인덱스
        _apply_drops(sql, specs)              # 이 파일이 지운 표(주석 처리된 되돌리기 SQL은 제외)
    return specs


def design_notes(md_path: Path | None = None) -> dict[str, dict[str, tuple[str, str]]]:
    """설계서의 컬럼 표에서 {테이블: {컬럼: (의미, 왜 필요한가)}}를 뽑는다."""
    md_path = md_path or ROOT / "docs" / "DB설계서.md"
    notes: dict[str, dict[str, tuple[str, str]]] = {}
    cur = None
    for line in md_path.read_text(encoding="utf-8").splitlines():
        h = re.match(r"###\s+3\.\d+\s+`(\w+)`", line)
        if h:
            cur = h.group(1)
            notes[cur] = {}
            continue
        if line.startswith("##") and not h:
            cur = None
        if cur and line.startswith("| `"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if len(cells) < 3:
                continue
            names = re.findall(r"`(\w+)`", cells[0])
            mean = re.sub(r"\s+", " ", cells[1].replace("`", ""))
            why = re.sub(r"\s+", " ", cells[2].replace("`", ""))
            for n in names:
                notes[cur][n] = (mean, why)
    return notes


def fill_notes(specs: dict[str, TableSpec], notes=None) -> None:
    """각 컬럼의 비고(note)를 채운다."""
    notes = notes if notes is not None else design_notes()
    for t in specs.values():
        for c in t.columns:
            text = OVERRIDES.get((t.name, c.name)) or GENERIC.get(c.name)
            if not text:
                mean, why = notes.get(t.name, {}).get(c.name, ("", ""))
                text = mean
                left = mean
                for v in c.enum:
                    left = left.replace(v, "")
                if c.enum and not re.sub(r"[\s/,()]+", "", left):
                    text = why  # 의미 칸에 허용값만 적혀 있으면 이유 칸을 쓴다
                text = text or c.sql_comment
            c.note = text.strip()


def remark(c: Column) -> str:
    """테이블 정의서 '비고' 칸에 넣을 글."""
    parts = [c.note] if c.note else []
    if c.enum and not all(v in c.note for v in c.enum):
        parts.append("허용값: " + ", ".join(c.enum))
    if c.default and c.default not in ("now()", "gen_random_uuid()"):
        parts.append("기본값: " + c.default.replace("::jsonb", "").strip("'"))
    if c.fk:
        d = {"cascade": "삭제 시 함께 삭제", "set null": "삭제 시 비움"}.get(c.fk_on_delete, "")
        parts.append(f"참조: {c.fk}" + (f", {d}" if d else ""))
    return ". ".join(parts)


def yn(v: bool) -> str:
    return "Y" if v else ""

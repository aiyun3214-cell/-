"""현재 Supabase DB로 ERD(그림)를 만든다. 읽기 전용(DB에 쓰지 않는다).

표·컬럼·타입·기본키는 DB에서 읽고(PostgREST 스키마), 표 이름(한글)·표 사이 연결은 tools/design_content.py 에서 가져온다.
DB에 없는 표(예: 지운 표)는 그리지 않는다. 표 사이 연결은 DB의 외래키가 아니라 같은 코드를 쓰는 논리적 연결이다(점선).

만드는 것(제출자료/ERD/):  ERD_0_전체.svg · ERD_1_상가상권.svg · ERD_2_인구통계.svg · ERD_3_서비스콘텐츠.svg · ERD_4_관리자.svg
                          그리고 Edge(헤드리스)로 같은 이름의 .png(2배 해상도)
실행:  .venv\\Scripts\\python.exe -I -X utf8 tools\\build_erd.py
"""
from __future__ import annotations

import html
import math
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_tables as C  # noqa: E402  (DB 읽기 도구)
import design_content as D  # noqa: E402

OUT = ROOT / "제출자료" / "ERD"
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
FONT = "'Malgun Gothic','맑은 고딕','Apple SD Gothic Neo',sans-serif"
MONO = "Consolas,'Malgun Gothic','맑은 고딕',monospace"

# 그림 묶음: (번호, 이름, 색, 표 목록)
GROUPS = [
    ("1", "상가·상권", "#2563eb", ["stores", "store_road", "metric_store_grid", "metric_grid", "metric_competition",
                                  "metric_comp_summary", "metric_diversity", "metric_lq"]),
    ("2", "인구·통계", "#0f9d58", ["dong_population", "dong_population_age", "dong_floating_population",
                                  "dong_business_stats", "gu_closure_stats"]),
    ("3", "서비스·콘텐츠", "#d97706", ["members", "member_sessions", "leads", "content_requests", "content_payments", "campaigns", "campaign_files", "trend_videos", "data_meta"]),
    ("4", "관리자", "#7c3aed", ["admin_users", "admin_audit_log", "access_grants", "content_request_events"]),
    ("5", "자동 수집·분석", "#db2777", ["analysis_reports", "sns_keyword_stats", "sns_trend_posts", "content_references", "video_trend_reports"]),
]
LAYOUT = {
    "2": [["dong_population_age", "dong_floating_population"], ["dong_population"], ["dong_business_stats", "gu_closure_stats"]],
    "4": [["admin_users"], ["admin_audit_log", "content_request_events", "access_grants"]],
    "3": [["members", "member_sessions", "campaigns", "campaign_files"], ["leads", "content_requests", "content_payments"], ["trend_videos", "data_meta"]],
    "5": [["analysis_reports", "video_trend_reports"], ["content_references", "sns_keyword_stats", "sns_trend_posts"]],
    "1": [["metric_diversity", "stores", "store_road"], ["metric_competition", "metric_store_grid", "metric_comp_summary"], ["metric_grid", "metric_lq"]],
}
COLOR = {t: g[2] for g in GROUPS for t in g[3]}
GROUP_OF = {t: g[1] for g in GROUPS for t in g[3]}

# 전체 그림에서 표 상자의 왼쪽 위 좌표(상자 210×64)
POS = {
    "store_road": (330, 110), "metric_store_grid": (60, 210), "metric_grid": (60, 310), "metric_competition": (60, 430),
    "stores": (330, 270), "metric_diversity": (570, 110), "metric_comp_summary": (330, 470), "metric_lq": (570, 470),
    "dong_population": (870, 270), "dong_population_age": (1250, 110), "dong_floating_population": (1250, 210),
    "dong_business_stats": (1250, 310), "gu_closure_stats": (1250, 430),
    "data_meta": (60, 680), "leads": (310, 800), "campaigns": (60, 800), "campaign_files": (60, 920), "content_payments": (310, 680),
    "content_requests": (310, 920), "trend_videos": (560, 680), "members": (560, 800), "member_sessions": (560, 920),
    "admin_users": (870, 680), "admin_audit_log": (1250, 680), "access_grants": (1250, 800), "content_request_events": (1250, 920),
    "analysis_reports": (1590, 270), "sns_keyword_stats": (1590, 430), "sns_trend_posts": (1590, 570),
    "content_references": (1870, 430), "video_trend_reports": (1870, 570),
}
CLUSTERS = [("1", 30, 70, 780, 520), ("2", 830, 70, 690, 520), ("3", 30, 620, 780, 410), ("4", 830, 620, 690, 410), ("5", 1560, 70, 580, 560)]


def esc(s) -> str:
    return html.escape(str(s), quote=True)


def fmt_type(p: dict) -> str:
    f = p.get("format", p.get("type", ""))
    if f == "character varying":
        return f"varchar({p['maxLength']})" if p.get("maxLength") else "varchar"
    return {"int32": "integer", "int64": "bigint", "timestamp without time zone": "timestamp", "double precision": "double"}.get(f, f)


def parse_rel(rel):
    """RELATIONS 한 줄 → (부모 표, 부모 칸, 자식 표, 자식 칸, 부모쪽 표기, 자식쪽 표기). 해석할 수 없으면 None."""
    parent, child, card, link, _ = rel
    m = re.match(r"(\w+)\.(\w+) → (\w+)\.(\w+)$", link.strip())
    if not m:
        return None
    ct, cc, pt, pc = m.groups()
    if ct != child or pt != parent:   # 연결 설명의 방향이 (부모, 자식) 순서와 맞는 것만 쓴다
        return None
    left = "1"
    right = "0..N" if "선택" in card and "1 : N" in card else ("0..1" if "선택" in card else ("1" if card.strip().startswith("1 : 1") else "N"))
    return pt, pc, ct, cc, left, right


def clip(box, tx, ty):
    """상자 중심에서 (tx,ty)로 나가는 선이 상자 테두리와 만나는 점."""
    x, y, w, h = box
    cx, cy = x + w / 2, y + h / 2
    dx, dy = tx - cx, ty - cy
    if dx == 0 and dy == 0:
        return cx, cy
    s = min((w / 2) / abs(dx) if dx else 1e9, (h / 2) / abs(dy) if dy else 1e9)
    return cx + dx * s, cy + dy * s


def crosses(b1, b2, others, margin=4):
    """b1과 b2를 잇는 선이 다른 상자를 지나가면 True(그림에서 선이 표를 가로지르면 어느 표와 이어졌는지 헷갈린다)."""
    c1 = (b1[0] + b1[2] / 2, b1[1] + b1[3] / 2)
    c2 = (b2[0] + b2[2] / 2, b2[1] + b2[3] / 2)
    p1, p2 = clip(b1, *c2), clip(b2, *c1)
    for i in range(1, 80):
        x = p1[0] + (p2[0] - p1[0]) * i / 80
        y = p1[1] + (p2[1] - p1[1]) * i / 80
        for bx, by, bw, bh in others:
            if bx - margin <= x <= bx + bw + margin and by - margin <= y <= by + bh + margin:
                return True
    return False


def edge_svg(b1, b2, lab1, lab2, color="#8a94a6", side=False):
    c1 = (b1[0] + b1[2] / 2, b1[1] + b1[3] / 2)
    c2 = (b2[0] + b2[2] / 2, b2[1] + b2[3] / 2)
    p1, p2 = clip(b1, *c2), clip(b2, *c1)
    if side and (b1[0] + b1[2] < b2[0] or b2[0] + b2[2] < b1[0]):   # 열이 다르면 마주 보는 옆면의 가운데끼리 잇는다
        if b1[0] < b2[0]:
            p1, p2 = (b1[0] + b1[2], min(c1[1], b1[1] + 120)), (b2[0], min(c2[1], b2[1] + 120))
        else:
            p1, p2 = (b1[0], min(c1[1], b1[1] + 120)), (b2[0] + b2[2], min(c2[1], b2[1] + 120))
    L = math.hypot(p2[0] - p1[0], p2[1] - p1[1]) or 1
    ux, uy = (p2[0] - p1[0]) / L, (p2[1] - p1[1]) / L
    nx, ny = -uy, ux

    def lab(p, sign, text):
        x, y = p[0] + sign * ux * 16 + nx * 10, p[1] + sign * uy * 16 + ny * 10
        return (f'<text x="{x:.1f}" y="{y + 4:.1f}" text-anchor="middle" font-size="11.5" font-weight="700" fill="#374151" '
                f'stroke="#fff" stroke-width="3" paint-order="stroke">{esc(text)}</text>')
    return (f'<line x1="{p1[0]:.1f}" y1="{p1[1]:.1f}" x2="{p2[0]:.1f}" y2="{p2[1]:.1f}" stroke="{color}" stroke-width="1.4" stroke-dasharray="5 4"/>'
            + lab(p1, 1, lab1) + lab(p2, -1, lab2))


def svg_open(w, h, title):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" font-family="{FONT}" role="img" aria-label="{esc(title)}">'
            f'<rect width="{w}" height="{h}" fill="#ffffff"/>')


def legend(y, W, counts):
    return (f'<g font-size="12.5" fill="#374151"><line x1="30" y1="{y}" x2="80" y2="{y}" stroke="#8a94a6" stroke-width="1.4" stroke-dasharray="5 4"/>'
            f'<text x="90" y="{y + 4}">점선 = DB 외래키가 아니라 같은 코드를 쓰는 논리적 연결 (1 = 하나, N = 여러 개, 0..N = 없을 수도 있음)</text>'
            f'<text x="30" y="{y + 26}" fill="#6b7280">{esc(counts)}</text></g>')


# ───────────────── 전체 그림 ─────────────────
# 문서에 넣기 좋은 A4 세로 한 쪽 크기(가로 : 세로 = 약 0.87) 배치. 4열 × 표 상자 235×64.
PAGE = dict(W=1040, H=1440, BW=235, BH=64, legend_y=1312, tx=20, title_y=32,
            POS={
                "metric_store_grid": (20, 100), "store_road": (275, 100), "metric_diversity": (530, 100), "metric_lq": (785, 100),
                "metric_grid": (20, 200), "stores": (275, 200), "metric_comp_summary": (530, 200),
                "metric_competition": (20, 300),
                "dong_population_age": (20, 440), "dong_floating_population": (530, 440), "gu_closure_stats": (785, 440),
                "dong_population": (275, 540), "dong_business_stats": (530, 540),
                "members": (20, 675), "leads": (275, 675), "member_sessions": (20, 775), "content_requests": (275, 775),
                "campaigns": (20, 875), "trend_videos": (275, 875), "campaign_files": (20, 975), "data_meta": (275, 975),
                "admin_users": (530, 675), "admin_audit_log": (785, 675), "content_request_events": (530, 775), "access_grants": (785, 775),
                "content_payments": (530, 875),
                "analysis_reports": (20, 1120), "sns_keyword_stats": (275, 1120), "content_references": (530, 1120), "video_trend_reports": (785, 1120),
                "sns_trend_posts": (275, 1220),
            },
            CLUSTERS=[("1", 10, 66, 1020, 312), ("2", 10, 398, 1020, 215), ("3", 10, 633, 510, 430), ("4", 520, 633, 510, 430), ("5", 10, 1080, 1020, 210)],
            title="Supabase 데이터베이스 ERD (표 {n}개)")


def overview(tables, rel_ok, kr, nrows, pk, lay=None):
    lay = lay or {}
    W, H, BW, BH = lay.get("W", 2170), lay.get("H", 1170), lay.get("BW", 230), lay.get("BH", 64)
    pos, clusters = lay.get("POS", POS), lay.get("CLUSTERS", CLUSTERS)
    page = bool(lay)
    out = [svg_open(W, H, "Supabase 표 연결 전체 그림"),
           f'<text x="{lay.get("tx", 30)}" y="{lay.get("title_y", 38)}" font-size="{19 if page else 20}" font-weight="700" fill="#111827">'
           + esc(lay["title"].format(n=len(tables)) if page else f"Supabase 데이터베이스 ERD — 표 {len(tables)}개 전체 개요") + '</text>']
    for gid, x, y, w, h in clusters:
        g = next(g for g in GROUPS if g[0] == gid)
        out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{g[2]}" fill-opacity="0.045" stroke="{g[2]}" stroke-opacity="0.45"/>'
                   f'<text x="{x + 16}" y="{y + 26}" font-size="14.5" font-weight="700" fill="{g[2]}">{esc(g[1])}</text>')
    boxes = {t: (pos[t][0], pos[t][1], BW, BH) for t in tables if t in pos}
    skipped = []
    for pt, pc, ct, cc, l, r in rel_ok:
        if pt in boxes and ct in boxes:
            if crosses(boxes[pt], boxes[ct], [b for t, b in boxes.items() if t not in (pt, ct)]):
                skipped.append(f"{ct}.{cc} → {pt}.{pc}")
                continue
            out.append(edge_svg(boxes[pt], boxes[ct], l, r))
    for t, (x, y, w, h) in boxes.items():
        c = COLOR[t]
        out.append(f'<g><rect x="{x}" y="{y}" width="{w}" height="{h}" rx="9" fill="#fff" stroke="{c}" stroke-width="1.8"/>'
                   f'<rect x="{x}" y="{y}" width="{w}" height="26" rx="9" fill="{c}" fill-opacity="0.13"/>'
                   f'<text x="{x + 10}" y="{y + 18}" font-family="{MONO}" font-size="12.5" font-weight="700" fill="#111827">{esc(t)}</text>'
                   f'<text x="{x + w - 10}" y="{y + 18}" text-anchor="end" font-size="11" fill="#6b7280">{nrows[t]:,}행</text>'
                   f'<text x="{x + 10}" y="{y + 42}" font-size="12" fill="#111827">{esc(kr.get(t, ""))}</text>'
                   f'<text x="{x + 10}" y="{y + 57}" font-family="{MONO}" font-size="10.5" fill="#6b7280">PK {esc(pk[t] if len(pk[t]) <= 34 else pk[t][:33] + "…")}</text></g>')
    total_cols = sum(len(DBCOLS[t]) for t in tables)
    ly = lay.get("legend_y", 1085)
    out.append(legend(ly, W, f"표 {len(tables)}개 · 컬럼 {total_cols}개 · 적재된 행 {sum(nrows.values()):,}개 · 기준 {RUN_DATE} · 상자: 표 이름, 한글 이름, 행 수, 기본키(PK)"))
    if skipped:
        head = "선이 다른 표를 가로질러 이 그림에서 뺀 연결: "
        text = head + " / ".join(skipped) + ' (묶음별 ERD 1~5의 "다른 그룹과의 연결"에 있음)'
        width = 120 if page else 400
        lines, cur = [], ""
        for w_ in text.split(" "):
            if len(cur) + len(w_) + 1 > width:
                lines.append(cur); cur = w_
            else:
                cur = (cur + " " + w_).strip()
        lines.append(cur)
        for i, ln in enumerate(lines):
            out.append(f'<text x="{lay.get("tx", 30)}" y="{(ly + 52 if page else H - 28) + 15 * i}" font-size="11" fill="#6b7280">{esc(ln)}</text>')
    out.append("</svg>")
    return W, H, "".join(out)


# ───────────────── 영역별 상세 ─────────────────
def detail(gid, gname, color, names, rel_ok, kr, nrows, pk):
    BW, RH, HH, GAP, MX, TOP = 400, 20, 46, 36, 30, 84
    tbls = [t for t in names if t in DBCOLS]
    fk_cols = {(ct, cc): (pt, pc) for pt, pc, ct, cc, _, _ in rel_ok}
    heights = {t: HH + RH * len(DBCOLS[t]) + 8 for t in tbls}
    ncol = 3 if len(tbls) > 5 else 2 if len(tbls) > 2 else len(tbls)
    cols = [[] for _ in range(ncol)]
    colh = [0] * ncol
    if gid in LAYOUT:                                        # 연결선이 다른 표를 가로지르지 않도록 손으로 정한 배치
        cols = [[t for t in c if t in DBCOLS] for c in LAYOUT[gid]]
        ncol = len(cols)
        colh = [sum(heights[t] + GAP for t in c) for c in cols]
    else:
      for t in sorted(tbls, key=lambda t: -heights[t]):       # 큰 표부터 가장 낮은 열에 쌓는다
        i = colh.index(min(colh))
        cols[i].append(t)
        colh[i] += heights[t] + GAP
    # 표 안에서 연결이 있는 표끼리 가까이 보이도록 열 안의 순서는 위의 정렬을 따른다
    pos = {}
    for i, col in enumerate(cols):
        y = TOP
        for t in col:
            pos[t] = (MX + i * (BW + GAP * 2), y, BW, heights[t])
            y += heights[t] + GAP
    W = MX * 2 + ncol * BW + (ncol - 1) * GAP * 2
    inner_rel = [r for r in rel_ok if r[0] in pos and r[2] in pos]
    cross = [r for r in rel_ok if (r[0] in pos) != (r[2] in pos)]
    foot_h = 30 + 18 * max(1, len(cross)) + 40
    H = max(y + 0 for y in colh) + TOP + foot_h - GAP
    out = [svg_open(W, H, f"{gname} ERD"),
           f'<text x="{MX}" y="38" font-size="20" font-weight="700" fill="#111827">ERD {gid}. {esc(gname)} — 표 {len(tbls)}개 (전체 컬럼)</text>',
           f'<text x="{MX}" y="60" font-size="12.5" fill="#6b7280">PK = 기본키, FK = 다른 표를 가리키는 칸(논리적 연결, DB 제약 없음). 칸 오른쪽은 타입입니다.</text>']
    for pt, pc, ct, cc, l, r in inner_rel:
        out.append(edge_svg(pos[pt], pos[ct], l, r, color, side=True))
    for t in tbls:
        x, y, w, h = pos[t]
        out.append(f'<g><rect x="{x}" y="{y}" width="{w}" height="{h - 8}" rx="9" fill="#fff" stroke="{color}" stroke-width="1.8"/>'
                   f'<rect x="{x}" y="{y}" width="{w}" height="{HH}" rx="9" fill="{color}" fill-opacity="0.13"/>'
                   f'<text x="{x + 12}" y="{y + 20}" font-family="{MONO}" font-size="14" font-weight="700" fill="#111827">{esc(t)}</text>'
                   f'<text x="{x + w - 12}" y="{y + 20}" text-anchor="end" font-size="11.5" fill="#6b7280">{nrows[t]:,}행</text>'
                   f'<text x="{x + 12}" y="{y + 38}" font-size="12" fill="#374151">{esc(kr.get(t, ""))}</text>')
        cy = y + HH
        for i, (c, p) in enumerate(DBCOLS[t].items()):
            ry = cy + i * RH
            if i:
                out.append(f'<line x1="{x + 8}" y1="{ry}" x2="{x + w - 8}" y2="{ry}" stroke="#eef0f3"/>')
            is_pk, is_fk = c in PKS[t], (t, c) in fk_cols
            bx = x + 10
            if is_pk:
                out.append(f'<rect x="{bx}" y="{ry + 4}" width="24" height="13" rx="3" fill="#f59e0b"/><text x="{bx + 12}" y="{ry + 14}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">PK</text>')
                bx += 28
            if is_fk:
                out.append(f'<rect x="{bx}" y="{ry + 4}" width="24" height="13" rx="3" fill="{color}"/><text x="{bx + 12}" y="{ry + 14}" text-anchor="middle" font-size="9.5" font-weight="700" fill="#fff">FK</text>')
                bx += 28
            if not is_pk and not is_fk:
                bx += 4
            out.append(f'<text x="{bx}" y="{ry + 15}" font-family="{MONO}" font-size="12.5" font-weight="{700 if is_pk else 400}" fill="#111827">{esc(c)}</text>'
                       f'<text x="{x + w - 12}" y="{ry + 15}" text-anchor="end" font-family="{MONO}" font-size="11" fill="#6b7280">{esc(fmt_type(p))}</text>')
        out.append("</g>")
    fy = H - foot_h + 20
    out.append(f'<text x="{MX}" y="{fy}" font-size="12.5" font-weight="700" fill="#374151">다른 그룹과의 연결</text>')
    if cross:
        for i, (pt, pc, ct, cc, l, r) in enumerate(cross):
            out.append(f'<text x="{MX}" y="{fy + 20 + 18 * i}" font-family="{MONO}" font-size="11.5" fill="#374151">{esc(ct)}.{esc(cc)} → {esc(pt)}.{esc(pc)}  ({esc(GROUP_OF.get(pt, ""))} ↔ {esc(GROUP_OF.get(ct, ""))}, {l}:{r})</text>')
    else:
        out.append(f'<text x="{MX}" y="{fy + 20}" font-size="11.5" fill="#6b7280">없음</text>')
    out.append("</svg>")
    return W, H, "".join(out)


def to_png(svg: Path, w: int, h: int):
    png = svg.with_suffix(".png")
    subprocess.run([EDGE, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--window-size={w},{h}",
                    "--force-device-scale-factor=2", f"--screenshot={png}", svg.resolve().as_uri()],
                   capture_output=True, timeout=90)
    return png


DBCOLS: dict[str, dict] = {}
PKS: dict[str, set] = {}
RUN_DATE = "2026-12-03"


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    global DBCOLS, PKS
    api = C.Api(C.load_env())
    defs = api.schema()["definitions"]
    for t, d in defs.items():
        DBCOLS[t] = d.get("properties", {})
        PKS[t] = {c for c, p in DBCOLS[t].items() if "<pk/>" in p.get("description", "")}
    tables = [t for g in GROUPS for t in g[3] if t in DBCOLS]
    extra = sorted(set(DBCOLS) - set(tables))
    if extra:
        raise SystemExit(f"그림 묶음에 없는 표가 DB에 있습니다: {extra}. tools/build_erd.py 의 GROUPS 와 POS 에 더하세요.")
    kr = {t["name"]: t["kr"] for t in D.TABLES}
    nrows = {t: api.count(t) for t in tables}
    pk = {t: ", ".join(c for c in DBCOLS[t] if c in PKS[t]) for t in tables}
    rel_ok = []
    for rel in D.RELATIONS:
        r = parse_rel(rel)
        if r and r[0] in DBCOLS and r[2] in DBCOLS and r[1] in DBCOLS[r[0]] and r[3] in DBCOLS[r[2]]:
            rel_ok.append(r)
    OUT.mkdir(parents=True, exist_ok=True)
    made = []
    w, h, svg = overview(tables, rel_ok, kr, nrows, pk)
    f = OUT / "ERD_0_전체.svg"
    f.write_text(svg, encoding="utf-8")
    made.append((f, w, h))
    w, h, svg = overview(tables, rel_ok, kr, nrows, pk, PAGE)
    f = OUT / "ERD_문서용_A4세로.svg"
    f.write_text(svg, encoding="utf-8")
    made.append((f, w, h))
    names = {"1": "상가상권", "2": "인구통계", "3": "서비스콘텐츠", "4": "관리자", "5": "자동수집분석"}
    for gid, gname, color, tl in GROUPS:
        w, h, svg = detail(gid, gname, color, tl, rel_ok, kr, nrows, pk)
        f = OUT / f"ERD_{gid}_{names[gid]}.svg"
        f.write_text(svg, encoding="utf-8")
        made.append((f, w, h))
    for f, w, h in made:
        png = to_png(f, w, h)
        print(f"{f.name}  {w}×{h}  PNG {'있음' if png.exists() else '실패'}")
    print(f"표 {len(tables)}개, 연결 {len(rel_ok)}개 → {OUT}")


if __name__ == "__main__":
    main()

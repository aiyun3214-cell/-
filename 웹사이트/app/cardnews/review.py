"""확인용 화면(review.html)과 제작 가능 여부 검사.

사실 검사(facts.py)에서 '차단' 문제가 0건이면 카드를 만들 수 있다(게시 전 승인은 사이트에서 한다).
승인은 사이트에 로그인한 사장님 또는 팀 담당자가 한다(approval.py, routers/cards.py).
"""
import html
from pathlib import Path

from . import approval as A
from . import facts as F

E = html.escape
SRC = {'api': 'AI API(Claude)', 'agent': '코딩 에이전트(바이브 코딩, API 호출 없음)', 'mock': '시험용 녹화 응답'}


def gate(copy: dict, job_input: dict, photos_meta: dict, job: Path | None = None):
    """제작 가능 여부와 이유를 돌려준다. 막는 것은 사실 검사의 '차단' 문제뿐이다."""
    issues = F.validate(copy, job_input, photos_meta)
    blockers = [i for i in issues if i[0] == "blocker"]
    if blockers:
        return False, f"해결되지 않은 문제 {len(blockers)}건이 있습니다. review.html을 보고 copy.json을 고친 뒤 다시 확인하세요."
    warns = [i for i in issues if i[0] == "warn"]
    st = A.state(job, copy, job_input) if job is not None else {"status": "none", "record": None}
    if st["status"] == "approved":
        r = st["record"]
        ap = f"{r['name']}({A.ROLES.get(r['role'], '')})님이 {r['at']}에 승인"
    elif st["status"] == "changed":
        ap = "승인 뒤에 내용이 바뀜(다시 승인 필요)"
    else:
        ap = "아직 승인 전"
    return True, f"차단 문제 없음(확인 필요 경고 {len(warns)}건) · {ap}"


def build_review(job: Path, copy: dict, job_input: dict, photos_meta: dict, usage: str = "") -> Path:
    facts = {f["id"]: f for f in job_input.get("facts", [])}
    issues = F.validate(copy, job_input, photos_meta)
    by_where = {}
    for lv, w, m in issues:
        by_where.setdefault(w.split(" ")[0], []).append((lv, w, m))
    nb = sum(1 for i in issues if i[0] == "blocker")
    nw = sum(1 for i in issues if i[0] == "warn")

    def facts_html(ids):
        out = []
        for i in ids or []:
            if i == F.OWNER:
                out.append('<span class="f own">사장님 직접 입력</span>')
            elif i in facts:
                out.append(f'<span class="f" title="{E(facts[i].get("source", ""))}">{E(i)}: {E(facts[i]["text"])}</span>')
            else:
                out.append(f'<span class="f bad">없는 번호 {E(i)}</span>')
        return "".join(out) or '<span class="f bad">근거 없음</span>'

    def row(label, text, ids):
        if not (text or "").strip():
            return ""
        return f'<div class="r"><b>{E(label)}</b><div class="t">{E(text)}</div><div class="fs">{facts_html(ids)}</div></div>'

    cards = ""
    for i, s in enumerate(copy["slides"], 1):
        key = f"{i}장({s['kind']})"
        pid = s.get("photo_id") or ""
        img = f'<img src="photos/{E(pid)}.jpg">' if pid else '<div class="noimg">사진 없음</div>'
        body = row("라벨", s.get("label"), s.get("fact_ids")) + row("이름", s.get("name"), s.get("fact_ids"))
        for j, h in enumerate(s.get("headline", []), 1):
            body += row(f"제목{j}" + (" (강조)" if h.get("highlight") else ""), h["text"], s.get("fact_ids"))
        for j, ln in enumerate(s.get("lines", []), 1):
            body += row(f"설명{j}", ln["text"], ln.get("fact_ids"))
        body += row("칸", s.get("chip_text"), s.get("chip_fact_ids"))
        for it in s.get("items", []):
            body += row("항목", it["name"], it.get("fact_ids"))
        if s["kind"] == "info":
            fx = job_input.get("fixed", {})
            vals = [f"{k}: {fx[k]}" for k in ("address", "phone", "hours", "since") if fx.get(k)]
            body += f'<div class="r"><b>고정 정보</b><div class="t">{E(" / ".join(vals)) or "(없음)"}</div><div class="fs"><span class="f own">입력값 그대로(AI가 쓰지 않음)</span></div></div>'
        msgs = "".join(f'<div class="m {lv}">{"차단" if lv == "blocker" else "확인"}: {E(m)}</div>' for lv, w, m in by_where.get(key, []))
        cards += f'<section class="c"><div class="ph">{img}<div class="no">{i}장 · {E(s["kind"])}</div></div><div class="bd">{body}{msgs}</div></section>'

    others = [i for i in issues if not i[1].split(" ")[0].endswith(")") or i[1].startswith("사진") or i[1] == "전체"]
    other_html = "".join(f'<div class="m {lv}">{"차단" if lv == "blocker" else "확인"} · {E(w)}: {E(m)}</div>' for lv, w, m in others)
    skipped = "".join(f"<li>{E(s['what'])} — {E(s['reason'])}</li>" for s in copy.get("skipped", []))
    page = f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>카드뉴스 문구와 근거 - {E(job_input['store_name'])}</title><style>
body{{font-family:'Noto Sans KR','Malgun Gothic',sans-serif;background:#f3f3f5;margin:0;padding:24px;color:#1b1b1f}}
h1{{font-size:24px;margin:0 0 6px}}.sub{{color:#666;font-size:14px;margin-bottom:14px}}
.sum{{background:#fff;border-radius:12px;padding:16px 20px;margin-bottom:18px;line-height:1.7;font-size:15px}}
.c{{display:flex;gap:18px;background:#fff;border-radius:12px;padding:16px;margin-bottom:14px}}
.ph{{width:200px;flex:none;position:relative}}.ph img{{width:200px;height:250px;object-fit:cover;border-radius:8px;display:block}}
.noimg{{width:200px;height:250px;background:#e5e5e8;border-radius:8px;display:grid;place-items:center;color:#888}}
.no{{position:absolute;left:8px;top:8px;background:#111;color:#fff;font-size:12px;padding:3px 8px;border-radius:6px}}
.bd{{flex:1;min-width:0}}.r{{margin-bottom:10px}}.r b{{display:inline-block;font-size:12px;color:#d4145a;margin-bottom:2px}}
.t{{font-size:18px;font-weight:600}}.fs{{margin-top:4px}}.f{{display:inline-block;font-size:12px;background:#eef2ff;color:#3446a0;border-radius:6px;padding:2px 8px;margin:2px 6px 2px 0}}
.f.own{{background:#fff4e0;color:#9a5b00}}.f.bad{{background:#ffe3e3;color:#b00020}}
.m{{font-size:13px;padding:6px 10px;border-radius:6px;margin-top:6px}}.m.blocker{{background:#ffe3e3;color:#b00020}}.m.warn{{background:#fff4e0;color:#9a5b00}}
code{{background:#eee;padding:1px 6px;border-radius:4px}}
</style></head><body>
<h1>카드뉴스 문구와 근거 · {E(job_input['store_name'])}</h1><div class="sub">장마다 쓰인 문구와 그 근거 사실입니다.</div>
<div class="sum">초안 작성: {E(SRC.get(copy.get('source'), '알 수 없음'))}<br>차단 {nb}건 · 확인 필요 {nw}건 · 장 수 {len(copy['slides'])}{('<br>' + E(usage)) if usage else ''}
<br>차단 문제가 0건이어야 카드를 만들 수 있습니다. 문구를 고치려면 <code>copy.json</code>을 수정한 뒤 <code>check</code>로 다시 검사하세요.
<br><b>카드는 사이트 로그인 후 승인 화면(/app/c/번호/cards)에서 사장님 또는 팀 담당자가 확인·승인합니다. 승인 전 카드는 올리지 않습니다.</b></div>
{other_html and f'<div class="sum">{other_html}</div>'}
{cards}
{('<div class="sum"><b>AI가 만들지 않은 장</b><ul>' + skipped + '</ul></div>') if skipped else ''}
</body></html>"""
    p = job / "review.html"
    p.write_text(page, encoding="utf-8")
    return p

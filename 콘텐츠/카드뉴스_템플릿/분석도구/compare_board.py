"""만든 카드 위에 '레퍼런스에서 가져온 요소'를 번호 상자로 표시하고, 옆에 그 레퍼런스 장면과 번호별 설명을 붙인 비교판을 만든다.
시안이 레퍼런스를 얼마나 따랐는지(가져온 것 / 직접 구성한 것)를 눈으로 확인하고 설명하는 용도. 명세(JSON)로 돌아간다.

  python compare_board.py 명세.json --out 비교판/

명세 예시는 examples/compare_board.example.json. 구조:
  references   {"R1": "계정·게시물 설명", ...}  (하단 범례)
  title        비교판 제목(기본 "시안")
  slides[]     image: 만든 카드 이미지(1080x1350), refs: [{image, caption}], marks: [{box, kind, text, source}]
  marks.box    [x, y, 가로, 세로] 카드 좌표.  kind: "가져옴"(분홍 실선) 또는 "직접"(회색 점선, 레퍼런스에 없는 직접 구성)
  marks.text   설명(HTML 가능). 레퍼런스 값과 적용 값을 같이 적는다(예: "레퍼런스 Bold 약 88px → 적용 92px").
  marks.source 출처 표기(예: "R1 2/7"). 직접 구성이면 비운다.
레퍼런스가 없는 장은 refs를 비우면 '대응하는 장면 없음(직접 구성)'으로 표시된다. 레퍼런스 캡처는 내부 비교용이며 게시하지 않는다.
"""
import argparse
import html
import json
from pathlib import Path

from PIL import Image

from common import TMP, Card, edge_screenshot

BW, BH = 2300, 1240
CSS = f"""
*{{box-sizing:border-box;margin:0;padding:0}}
body{{width:{BW}px;font-family:'Noto Sans KR','Malgun Gothic',sans-serif;word-break:keep-all;background:#f4f4f6;color:#1b1b1f}}
.board{{width:{BW}px;height:{BH}px;position:relative;overflow:hidden;background:#f4f4f6}}
.h{{position:absolute;left:40px;top:22px;font-size:30px;font-weight:800}}
.h small{{font-size:22px;font-weight:500;color:#666;margin-left:14px}}
.ours{{position:absolute;left:40px;top:104px;width:864px;height:1080px}}
.ours img{{width:864px;height:1080px;display:block;border-radius:6px;box-shadow:0 6px 24px rgba(0,0,0,.25)}}
.mk{{position:absolute;border:4px solid #ff2d78;box-shadow:0 0 0 2px rgba(255,255,255,.7)}}
.mk.m{{border:4px dashed #8a8a93}}
.mk .n{{position:absolute;left:-4px;top:-40px;min-width:34px;height:34px;padding:0 8px;display:grid;place-items:center;font-size:22px;font-weight:800;color:#fff;background:#ff2d78;border-radius:8px 8px 0 0}}
.mk.m .n{{background:#8a8a93}}
.refs{{position:absolute;left:950px;top:104px;width:440px}}
.ref{{margin-bottom:18px}}
.ref img{{width:400px;height:490px;display:block;border-radius:6px;box-shadow:0 6px 24px rgba(0,0,0,.25);object-fit:cover}}
.ref .c{{font-size:22px;font-weight:700;margin-top:8px;color:#333}}
.none{{width:400px;height:300px;border:3px dashed #aaa;border-radius:10px;display:grid;place-items:center;font-size:28px;font-weight:700;color:#777;text-align:center;line-height:1.5}}
.leg{{position:absolute;left:1420px;top:104px;width:840px}}
.leg h3{{font-size:26px;margin-bottom:14px}}
.it{{display:flex;gap:14px;margin-bottom:16px;font-size:22px;line-height:1.45}}
.it b{{font-weight:800}}
.it .n{{flex:none;width:42px;height:42px;display:grid;place-items:center;font-weight:800;color:#fff;background:#ff2d78;border-radius:10px;font-size:24px}}
.it.m .n{{background:#8a8a93}}
.it .s{{display:block;font-size:20px;color:#777;margin-top:4px}}
.key{{position:absolute;left:1420px;bottom:28px;width:840px;font-size:20px;color:#666;line-height:1.6;border-top:2px solid #ddd;padding-top:12px}}
"""


def make_board(i: int, n: int, slide: dict, spec: dict, spec_dir: Path, work: Path) -> str:
    sc = 864 / 1080
    marks = ""
    items = ""
    for k, m in enumerate(slide.get("marks", []), 1):
        x, y, w, h = m["box"]
        cls = "mk" + (" m" if m["kind"] == "직접" else "")
        marks += f'<div class="{cls}" style="left:{x * sc:.0f}px;top:{y * sc:.0f}px;width:{w * sc:.0f}px;height:{h * sc:.0f}px"><span class="n">{k}</span></div>'
        src = f"출처: {html.escape(m['source'])}" if m.get("source") else "직접 구성"
        items += f'<div class="it {"m" if m["kind"] == "직접" else ""}"><span class="n">{k}</span><div>{m["text"]}<span class="s">{src}</span></div></div>'
    refs = ""
    for j, r in enumerate(slide.get("refs", [])):
        p = work / f"ref_{i}_{j}.png"
        Card(spec_dir / r["image"]).card().save(p)                 # 캡처 여백을 걷어 낸 1080x1350
        refs += f'<div class="ref"><img src="{p.resolve().as_uri()}"><div class="c">{html.escape(r["caption"])}</div></div>'
    refs = refs or '<div class="ref"><div class="none">이 장은 레퍼런스에<br>대응하는 장면이 없어요<br>(직접 구성)</div></div>'
    legend = " · ".join(f"{html.escape(k)} {html.escape(v)}" for k, v in spec.get("references", {}).items())
    ours = (spec_dir / slide["image"]).resolve().as_uri()
    return (f'<div class="board"><div class="h">{html.escape(spec.get("title", "시안"))} · {i}/{n}장'
            f'<small>분홍 실선 = 레퍼런스에서 가져옴 · 회색 점선 = 직접 구성</small></div>'
            f'<div class="ours"><img src="{ours}">{marks}</div><div class="refs">{refs}</div>'
            f'<div class="leg"><h3>번호별 설명</h3>{items}</div>'
            f'<div class="key">레퍼런스: {legend}<br>레퍼런스 캡처는 내부 비교용이며 게시하지 않습니다.</div></div>')


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("spec")
    ap.add_argument("--out", required=True)
    a = ap.parse_args()
    spec_path = Path(a.spec).resolve()
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    work = TMP / "compare_board_work"
    work.mkdir(exist_ok=True)
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    n = len(spec["slides"])
    boards = "".join(make_board(i, n, s, spec, spec_path.parent, work) for i, s in enumerate(spec["slides"], 1))
    src = TMP / "compare_board.html"
    src.write_text(f"<!doctype html><html lang='ko'><head><meta charset='utf-8'><style>{CSS}</style></head><body>{boards}</body></html>", encoding="utf-8")
    sheet = edge_screenshot(src, BW, BH * n, TMP / "compare_board_all.png")
    img = Image.open(sheet)
    for k in range(n):
        img.crop((0, k * BH, BW, (k + 1) * BH)).save(out / f"{k + 1:02d}_비교판.png")
    print(f"비교판 {n}장 -> {out}")


if __name__ == "__main__":
    main()

"""지금 화면을 서버 없이 더블클릭으로 열리는 HTML 묶음으로 저장한다.

    python scripts/export_html.py [저장할 폴더]      # 웹 서버(127.0.0.1:8000)가 켜져 있어야 한다

기본 폴더: HTML\\저장본_<오늘 날짜>. 원본 HTML과 템플릿은 읽기만 한다.
접속 암호·폰 접속 주소·촬영 원본은 넣지 않는다. 신청·조회·촬영·편집처럼 서버가 필요한 동작은 빠진다.
"""
import base64
import datetime
import html
import json
import re
import shutil
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from app import stores  # noqa: E402

BASE = "http://127.0.0.1:8000"
client = httpx.Client(base_url=BASE, timeout=60, follow_redirects=True)


def get(path: str) -> httpx.Response:
    r = client.get(path)
    r.raise_for_status()
    return r


def swap(text: str, old: str, new: str) -> str:
    """화면 코드가 바뀌어 자리를 못 찾으면 조용히 넘어가지 않고 멈춘다."""
    if old not in text:
        sys.exit(f"[저장 실패] 화면 코드에서 자리를 찾지 못했습니다: {old[:70]}")
    return text.replace(old, new)


def js(value) -> str:
    return json.dumps(value, ensure_ascii=False).replace("</", "<\\/")


def clean_title(title: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"#(?!\d+(?:\s|$))[^\s#]+", "", title or "")).strip() or title


def data_uri(url: str) -> str:
    """썸네일은 주소가 만료될 수 있어 파일 안에 넣는다. 못 받으면 원래 주소를 둔다."""
    try:
        r = httpx.get(url, timeout=30, follow_redirects=True)
        kind = r.headers.get("content-type", "").split(";")[0]
        if r.status_code == 200 and kind.startswith("image/"):
            return f"data:{kind};base64,{base64.b64encode(r.content).decode()}"
    except httpx.HTTPError:
        pass
    print("  썸네일을 받지 못해 주소로 둡니다:", url[:80])
    return url


def export_ranking(out: Path, shops: list[dict]) -> tuple[list[dict], dict]:
    lists = {s["id"]: get(f"/api/trends?store={s['id']}").json() for s in shops}
    items = lists[shops[0]["id"]]["items"]
    details = {str(i["id"]): get(f"/api/trends/{i['id']}").json() for i in items}
    thumbs = {i["id"]: data_uri(i["thumbnail_url"]) for i in items if i.get("thumbnail_url")}
    for data in lists.values():
        for item in data["items"]:
            item["thumbnail_url"] = thumbs.get(item["id"], item.get("thumbnail_url"))

    page = get("/ranking").text
    page = swap(page, "if (!httpsUrl(url)) return;", r"if (!/^(https:|data:image\/)/.test(url || '')) return;")
    page = swap(page, "return '/guide/' + encodeURIComponent(it.id) + '?store=' + encodeURIComponent(store);",
                "return 'guide_' + store + '_' + it.id + '.html';")
    # 파일로 연 화면에서는 영상 삽입이 되지 않아 원본 링크만 보여 준다.
    page = swap(page, "if (it.embeddable && emb && EMBED_HOSTS[emb.hostname]) {", "if (false) {")
    page = swap(page, "note.textContent = BLOCKED;\n    }",
                "note.textContent = '저장본에서는 영상이 재생되지 않아요. 원본에서 보기를 눌러 주세요.';\n    }")
    page = swap(page, 'href="/#apply"', 'href="home.html#apply"')
    shim = ("<script>(function(){var L=" + js(lists) + ",D=" + js(details) + ";"
            "window.fetch=function(u){var m=/\\/api\\/trends\\?store=([\\w-]+)/.exec(u),d;"
            "if(m)d=L[m[1]];else{m=/\\/api\\/trends\\/(\\d+)$/.exec(u);d=m&&D[m[1]];}"
            "return Promise.resolve({ok:!!d,json:function(){return Promise.resolve(JSON.parse(JSON.stringify(d)));}});};})();</script>\n")
    page = swap(page, '<div class="ssg-modal"', shim + '<div class="ssg-modal"')
    (out / "ranking.html").write_text(page, encoding="utf-8")
    return items, lists


def export_guides(out: Path, shops: list[dict], items: list[dict]) -> dict:
    template = get(f"/guide/{items[0]['id']}").text
    made: dict = {}
    for shop in shops:
        for item in items:
            vid, sid = item["id"], shop["id"]
            r = client.get(f"/api/trends/{vid}/guide?store={sid}")
            if r.status_code == 404:
                continue
            r.raise_for_status()
            data = r.json()
            data.pop("shoot_url", None)
            data.pop("shoot_password", None)
            if data["overlay"]:
                for shot in data["guide"]["shots"]:
                    video = client.get(f"/api/trends/{vid}/preview/{shot['id']}.mp4?store={sid}")
                    if video.status_code == 200:
                        (out / "media").mkdir(exist_ok=True)
                        (out / "media" / f"{sid}_{vid}_{shot['id']}.mp4").write_bytes(video.content)
                data["overlay"] = True      # 실루엣 좌표는 촬영 화면에서만 쓴다
            page = swap(template, "var id = location.pathname.split('/').filter(Boolean).pop();", f"var id = '{vid}';")
            page = swap(page, "store = store || 'gukbap';", f"store = {js(sid)};")
            page = swap(page, "href: '/guide/' + id + '?store=' + encodeURIComponent(s.id)",
                        "href: 'guide_' + s.id + '_' + id + '.html'")
            page = swap(page, "if (d.overlay) add(root, el('div', { 'class': 'card qr' },",
                        "if (false) add(root, el('div', { 'class': 'card qr' },")
            page = swap(page, "src: '/api/trends/' + d.reference.id + '/preview/' + s.id + '.mp4?store=' + encodeURIComponent(d.store)",
                        "src: 'media/' + d.store + '_' + d.reference.id + '_' + s.id + '.mp4'")
            page = swap(page, "/ranking#ranking", "ranking.html#ranking")
            shim = ("<script>window.fetch=function(){return Promise.resolve({ok:true,json:function(){return Promise.resolve("
                    + js(data) + ");}});};</script>\n<script>")
            page = swap(page, "<script>", shim)
            (out / f"guide_{sid}_{vid}.html").write_text(page, encoding="utf-8")
            made.setdefault(sid, []).append((item, data["guide"]["title"]))
    return made


def static_page(path: str) -> str:
    """서버가 만들어 주는 화면(첫 화면·상권분석). 스타일과 스크립트를 파일 안에 넣는다."""
    page = get(path).text
    css = get("/static/style.css").text
    app_js = get("/static/app.js").text
    page = swap(page, '<link rel="stylesheet" href="/static/style.css">', f"<style>\n{css}\n</style>")
    page = swap(page, '<script src="/static/app.js"></script>',
                f"<script>\n{app_js}\n</script>\n<script>document.addEventListener('submit',function(e){{e.preventDefault();"
                "alert('저장본에서는 신청과 조회가 동작하지 않습니다.');});</script>")
    page = page.replace('href="/#apply"', 'href="home.html#apply"').replace('href="/"', 'href="home.html"')
    page = re.sub(r'href="/analysis\?[^"]*"', 'href="analysis_example.html"', page)
    return page.replace('href="/analysis"', 'href="analysis.html"')


def export_static(out: Path) -> None:
    form = get("/analysis").text
    gu = re.search(r'<option value="(\d+)"[^>]*>\s*동구', form)
    gu_code = gu.group(1) if gu else re.search(r'<option value="(\d+)"', form).group(1)
    meta = get("/api/meta").text
    sub = re.search(r'"code":\s*"(I201)"', meta)        # 한식(대분류 음식 아래)
    query = f"gu={gu_code}" + (f"&mid={sub.group(1)}" if sub else "")
    (out / "home.html").write_text(static_page("/"), encoding="utf-8")
    (out / "analysis.html").write_text(static_page("/analysis"), encoding="utf-8")
    (out / "analysis_example.html").write_text(static_page(f"/analysis?{query}"), encoding="utf-8")


def export_index(out: Path, shops: list[dict], made: dict) -> None:
    e = html.escape
    parts = ['<!doctype html><html lang="ko"><head><meta charset="utf-8">'
             '<meta name="viewport" content="width=device-width,initial-scale=1"><title>소성공인 · 화면 모음</title><style>'
             "body{margin:0;background:#07080a;color:#fff;font-family:'Noto Sans KR',system-ui,sans-serif;line-height:1.7;word-break:keep-all}"
             'main{max-width:760px;margin:0 auto;padding:28px 16px 60px}a{color:#A4F4FD}h2{font-size:17px;margin:28px 0 8px}'
             f'li{{margin:3px 0}}</style></head><body><main><h1>소성공인 화면 모음</h1><p>{datetime.date.today():%Y-%m-%d} 저장</p>'
             '<h2>처음 볼 화면</h2><ul><li><a href="ranking.html">랜딩 페이지 (트렌드 랭킹·형식 분석 포함)</a></li>'
             '<li><a href="home.html">무료 신청 첫 화면</a></li><li><a href="analysis.html">상권분석</a> · '
             '<a href="analysis_example.html">조회 결과 예시</a></li></ul>']
    for shop in shops:
        parts.append(f"<h2>촬영 가이드 · {e(shop['name'])}</h2><ul>")
        for item, title in made.get(shop["id"], []):
            parts.append(f"<li><a href=\"guide_{shop['id']}_{item['id']}.html\">전체 {item['rank']}위 · {e(clean_title(title))}</a></li>")
        parts.append("</ul>")
    parts.append("</main></body></html>")
    (out / "index.html").write_text("".join(parts), encoding="utf-8")


def main() -> None:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "HTML" / f"저장본_{datetime.date.today():%Y%m%d}"
    if out.exists():
        if not (out / "index.html").is_file() or not (out / "ranking.html").is_file():
            sys.exit(f"저장본이 아닌 폴더가 이미 있습니다: {out}")
        shutil.rmtree(out)
    out.mkdir(parents=True)
    shops = stores.all_stores()
    items, _ = export_ranking(out, shops)
    made = export_guides(out, shops, items)
    export_static(out)
    export_index(out, shops, made)
    size = sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) / 1024 / 1024
    print(f"저장: {out}  (HTML {len(list(out.glob('*.html')))}개, 가이드 영상 {len(list(out.glob('media/*.mp4')))}개, {size:.1f}MB)")


if __name__ == "__main__":
    main()

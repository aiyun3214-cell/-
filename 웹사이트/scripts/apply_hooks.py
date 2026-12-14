"""HTML 원본에서 연결본을 만든다.

    python scripts/apply_hooks.py [원본 HTML 경로] [연결본 경로]

기본값: HTML\\sosunggongin_landing.html  ->  웹사이트\\templates\\sosunggongin_landing.html
원본은 읽기만 한다. 윤혁이 HTML을 고쳐도 이 스크립트를 다시 실행하면 같은 연결이 입혀진다.

하는 일은 두 가지뿐이다.
 (a) 랭킹 행·형식 분석 패널·분야 항목에 data-slot / data-filter 속성을 붙인다.
     (스크롤 되는 행 묶음 div 1개와 '소리' 줄 1개, 'AI 분석' 배지 자리 1개는 새로 넣는다.)
 (b) 페이지 끝에 style·재생 모달 마크업·script 한 덩어리를 넣는다.
기존 인라인 스타일과 문구는 바꾸지 않는다. 구조가 달라져 자리를 못 찾으면 멈추고 알려 준다.
"""
from __future__ import annotations

import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent            # 웹사이트\
DEFAULT_SRC = ROOT.parent / "HTML" / "sosunggongin_landing.html"
DEFAULT_OUT = ROOT / "templates" / "sosunggongin_landing.html"

ROW_RE = re.compile(
    r'<div style="(?P<row>display:flex;gap:12px;align-items:center;padding:12px 16px[^"]*)">'
    r'<b style="(?P<b>[^"]*)">(?P<n>\d+)</b>'
    r'<div aria-hidden="true" style="(?P<thumb>width:36px;height:56px[^"]*)"></div>'
    r'<div style="flex:1;min-width:0">'
    r'<div style="(?P<t>[^"]*)">(?P<title>[^<]*)</div>'
    r'<div style="(?P<m>[^"]*)">(?P<meta>[^<]*)</div></div>'
    r'<span style="(?P<s>[^"]*)">(?P<score>[^<]*)</span></div>'
)
PANEL_RE = re.compile(
    r'<div style="(padding:20px;display:flex;flex-direction:column;gap:14px;min-width:0;font-size:13px;line-height:1\.6)">\s*'
    r'(?P<head><div style="display:flex;justify-content:space-between;align-items:center">'
    r'<b style="font-size:16px">형식 분석</b>)'
    r'<span style="(?P<badge>[^"]*)">(?P<btext>[^<]*)</span></div>'
)
PAIRS = [("훅", "hook"), ("컷 리듬", "rhythm"), ("전환", "transition"),
         ("구도", "composition"), ("자막", "caption")]
SHOP_RE = re.compile(
    r'<div class="glass" style="(?P<box>border-radius:12px;padding:14px;background:rgba\(0,210,255,\.05\))">\s*'
    r'<div style="(?P<ts>[^"]*)">우리 가게용으로 바꾸면</div>\s*'
    r'<div style="(?P<vs>[^"]*)">(?P<v>[^<]*)</div>')
FILTER_RE = re.compile(
    r'<div style="(display:flex;align-items:center;gap:8px;padding:6px 10px;color:rgba\(255,255,255,\.75\))">'
    r'(<span style="width:8px;height:8px;border-radius:50%;background:#[0-9a-fA-F]+"></span>)(?P<label>[^<]+)</div>'
)
FILTERS = {"전체": "all", "패션": "패션", "여행": "여행", "챌린지 · 밈": "챌린지,밈", "음식 · 맛집": "음식"}


class _Text(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in ("style", "script"):
            self._skip += 1

    def handle_endtag(self, tag):
        if tag in ("style", "script") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if not self._skip and data.strip():
            self.parts.append(data.strip())


def visible_text(html: str) -> list[str]:
    p = _Text()
    p.feed(html)
    return p.parts


def need(cond, msg):
    if not cond:
        sys.exit(f"[연결 실패] {msg}\n  원본 HTML 구조가 바뀌었을 수 있습니다. scripts/apply_hooks.py의 패턴을 맞춰 주세요.")


def add_slots(html: str) -> tuple[str, dict]:
    need('data-slot=' not in html, "원본에 이미 data-slot이 있습니다. 연결본이 아니라 원본 HTML을 넣어 주세요.")
    info = {}

    # (a-1) 랭킹 행
    matches = list(ROW_RE.finditer(html))
    need(matches, "#ranking의 랭킹 행(순위·썸네일·제목·분야·점수)을 찾지 못했습니다.")
    info["rows"] = len(matches)

    def row_sub(m):
        return (f'<div data-slot="row" style="{m["row"]}"><b data-slot="rank" style="{m["b"]}">{m["n"]}</b>'
                f'<div data-slot="thumb" aria-hidden="true" style="{m["thumb"]}"></div>'
                f'<div style="flex:1;min-width:0"><div data-slot="title" style="{m["t"]}">{m["title"]}</div>'
                f'<div data-slot="meta" style="{m["m"]}">{m["meta"]}</div></div>'
                f'<span data-slot="score" style="{m["s"]}">{m["score"]}</span></div>')

    first, last = matches[0].start(), matches[-1].end()
    need(all(html[a.end():b.start()].strip() == "" for a, b in zip(matches, matches[1:])),
         "랭킹 행 사이에 다른 요소가 있습니다.")
    rows_html = ROW_RE.sub(row_sub, html[first:last])
    # 행을 한곳에 늘릴 수 있도록 행 묶음 div만 새로 둔다(기존 행의 스타일은 그대로).
    wrapped = f'<div data-slot="rows" style="flex:1;min-height:0;overflow-y:auto">{rows_html}</div>'
    html = html[:first] + wrapped + html[last:]

    # (a-2) 형식 분석 패널
    pm = PANEL_RE.search(html)
    need(pm, "오른쪽 '형식 분석' 패널을 찾지 못했습니다.")
    badge_style = pm["badge"]
    panel_new = (f'<div data-slot="panel" style="{pm.group(1)}">{pm["head"]}'
                 f'<span data-slot="badge" style="{badge_style}">{pm["btext"]}</span></div>'
                 # 'AI 분석 · {근거}' 배지 자리. 분석이 있을 때만 보인다.
                 f'<div data-slot="basis-wrap" hidden><span data-slot="basis" style="{badge_style}"></span></div>')
    html = html[:pm.start()] + panel_new + html[pm.end():]

    label_style = None
    for label, slot in PAIRS:
        pat = re.compile(r'<span style="(?P<ls>color:rgba\(255,255,255,\.45\))">' + re.escape(label) +
                         r'</span><span>(?P<v>[^<]*)</span>')
        m = pat.search(html)
        need(m, f"패널의 '{label}' 줄을 찾지 못했습니다.")
        label_style = m["ls"]
        html = (html[:m.start()] + f'<span data-slot="{slot}-label" style="{m["ls"]}">{label}</span>'
                f'<span data-slot="{slot}">{m["v"]}</span>' + html[m.end():])
        if slot == "caption":
            # 소리 줄: 기존 줄과 같은 스타일. 내용이 있을 때만 보인다.
            html = (html[:m.start()] + html[m.start():].replace(
                f'<span data-slot="caption">{m["v"]}</span>',
                f'<span data-slot="caption">{m["v"]}</span>'
                f'<span data-slot="sound-label" hidden style="{label_style}">소리</span>'
                f'<span data-slot="sound" hidden></span>', 1))
    info["pairs"] = len(PAIRS) + 1

    sm = SHOP_RE.search(html)
    need(sm, "'우리 가게용으로 바꾸면' 박스를 찾지 못했습니다.")
    # 박스 제목 아래에 기준 가게(페르소나) 한 줄을 새로 넣는다. 글씨는 HTML에 이미 있는 12px·반투명 흰색 보조 글씨 스타일.
    html = (html[:sm.start()] +
            f'<div class="glass" data-slot="shop-box" style="{sm["box"]}">'
            f'<div style="{sm["ts"]}">우리 가게용으로 바꾸면</div>'
            f'<div data-slot="stores" role="group" aria-label="가게 선택" style="display:flex;gap:6px;flex-wrap:wrap;margin:6px 0 8px"></div>'
            f'<div data-slot="shop-persona" hidden style="font-size:12px;color:rgba(255,255,255,.5);margin-bottom:6px"></div>'
            f'<div data-slot="shop-text" style="{sm["vs"]}">{sm["v"]}</div>' + html[sm.end():])

    # (a-2') 패널의 '이걸로 만들기' 버튼: 선택한 영상의 촬영 가이드로 연결한다.
    make_re = re.compile(r'<a href="#rebuild" (?P<style>style="[^"]*")>이걸로 만들기 →</a>')
    need(len(make_re.findall(html)) == 1, "'이걸로 만들기' 버튼을 찾지 못했습니다.")
    html = make_re.sub(lambda m: f'<a data-slot="make" href="#rebuild" {m["style"]}>이걸로 만들기 →</a>', html)

    # (a-2'') '무료로 시작' 버튼(상단·하단): 무료 신청 양식으로 보낸다. 원본의 #start는 같은 화면 안의 자리다.
    html, n = re.subn(r'<a href="#start"', '<a data-slot="apply" href="/#apply"', html)
    need(n >= 1, "'무료로 시작' 버튼을 찾지 못했습니다.")
    info["apply"] = n

    # (a-3) 사이드바 분야 항목
    def filt_sub(m):
        label = m["label"].strip()
        if label not in FILTERS:
            return m.group(0)
        return (f'<div data-slot="filter" data-filter="{FILTERS[label]}" tabindex="0" role="button" '
                f'style="{m.group(1)}">{m.group(2)}{m["label"]}</div>')

    html, n = FILTER_RE.subn(filt_sub, html)
    need(html.count('data-slot="filter"') == len(FILTERS), "사이드바 분야 항목(전체·패션·여행·챌린지 · 밈·음식 · 맛집)을 찾지 못했습니다.")
    info["filters"] = len(FILTERS)
    return html, info


CSS = r"""
[data-slot="row"][data-has-video="1"],[data-slot="filter"]{cursor:pointer}
[data-slot="title"]{overflow-wrap:anywhere}
/* 랭킹은 제목을 자르지 않고 10위까지 한 번에 보인다: 원본의 창 높이 고정(560px)을 풀고, 형식 분석 칸은 스크롤을 따라온다.
   overflow:clip은 둥근 모서리를 지키면서 sticky를 막지 않는다. */
#ranking .app-body{height:auto !important}
div:has(>#ranking),#ranking>div{overflow:clip !important}
#ranking [data-slot="panel"]{align-self:start;position:sticky;top:16px;max-height:calc(100vh - 32px);overflow-y:auto}
@media (max-width:760px){#ranking [data-slot="panel"]{position:static;max-height:none}}
[data-slot="row"]:focus-visible,[data-slot="filter"]:focus-visible,.ssg-modal button:focus-visible,.ssg-modal a:focus-visible{outline:2px solid #A4F4FD;outline-offset:-2px}
.ssg-modal{position:fixed;inset:0;z-index:1000;align-items:center;justify-content:center;padding:16px;background:rgba(0,0,0,.72);font-family:Inter,'Noto Sans KR',system-ui,sans-serif;-webkit-font-smoothing:antialiased;word-break:keep-all}
.ssg-modal:not([hidden]){display:flex}
.ssg-dialog{width:min(100%,520px);max-height:94vh;overflow:auto;border-radius:18px;border:1px solid rgba(255,255,255,.1);background:rgba(14,16,20,.98);color:#fff;padding:18px 18px 20px;font-size:13px;line-height:1.6}
.ssg-head{display:flex;gap:12px;align-items:flex-start;justify-content:space-between}
.ssg-title{margin:0;font-size:15px;font-weight:600;line-height:1.4;min-width:0;overflow-wrap:anywhere}
.ssg-close{flex:none;width:32px;height:32px;border-radius:999px;border:1px solid rgba(255,255,255,.15);background:rgba(255,255,255,.05);color:#fff;font-size:18px;line-height:1;cursor:pointer;font-family:inherit}
.ssg-player{margin:14px auto 0;background:#000;border-radius:12px;overflow:hidden;aspect-ratio:9/16;height:min(60vh,540px);max-width:100%}
.ssg-player.ssg-wide{aspect-ratio:16/9;height:auto;width:100%}
.ssg-player iframe{display:block;width:100%;height:100%;border:0}
.ssg-note{margin:14px 0 0;padding:14px;border-radius:12px;border:1px solid rgba(255,255,255,.1);background:rgba(255,255,255,.03);color:rgba(255,255,255,.7)}
.ssg-make{display:block;margin-top:14px;text-align:center;background:#fff;color:#000;border-radius:999px;padding:11px 20px;font-size:13px;font-weight:600;text-decoration:none}
.ssg-make[hidden],.ssg-link[hidden]{display:none}
.ssg-link{display:inline-block;margin-top:12px;font-size:13px;font-weight:600;color:#A4F4FD}
.ssg-sec{margin-top:16px;padding-top:14px;border-top:1px solid rgba(255,255,255,.08)}
.ssg-sec h3{margin:0 0 6px;font-size:12px;font-weight:600;color:#A4F4FD}
.ssg-sec p{margin:0;color:rgba(255,255,255,.88)}
.ssg-tbl{width:100%;border-collapse:collapse;font-size:12px}
.ssg-tbl th,.ssg-tbl td{padding:6px 8px;text-align:left;vertical-align:top;border-bottom:1px solid rgba(255,255,255,.06)}
.ssg-tbl th{color:rgba(255,255,255,.45);font-weight:500;white-space:nowrap}
"""

MODAL = r"""
<div class="ssg-modal" data-slot="modal" hidden role="dialog" aria-modal="true" aria-labelledby="ssg-modal-title">
<div class="ssg-dialog">
<div class="ssg-head"><h2 class="ssg-title" id="ssg-modal-title" data-slot="modal-title"></h2><button type="button" class="ssg-close" data-slot="modal-close" aria-label="닫기">&times;</button></div>
<div class="ssg-player" data-slot="modal-player"></div>
<div class="ssg-note" data-slot="modal-note" hidden></div>
<a class="ssg-make" data-slot="modal-make" hidden>이걸로 만들기 →</a>
<a class="ssg-link" data-slot="modal-link" target="_blank" rel="noopener noreferrer">원본에서 보기</a>
<div class="ssg-sec" data-slot="modal-why-wrap" hidden><h3>인기 이유</h3><p data-slot="modal-why"></p></div>
<div class="ssg-sec" data-slot="modal-scenes-wrap" hidden><h3>장면별 분석</h3><div style="overflow-x:auto" data-slot="modal-scenes"></div></div>
</div>
</div>
"""

SCRIPT = r"""
(function () {
  'use strict';
  var EMBED_HOSTS = { 'www.youtube-nocookie.com': 1, 'www.tiktok.com': 1, 'www.instagram.com': 1 };
  var LINK_DOMAINS = ['youtube.com', 'youtu.be', 'tiktok.com', 'instagram.com'];
  var SEL_BG = 'rgba(255,255,255,.05)', ROW_BORDER = '1px solid rgba(255,255,255,.06)', FILTER_ON = 'rgba(255,255,255,.1)';
  var root = document.getElementById('ranking');
  if (!root) return;
  var box = root.querySelector('[data-slot="rows"]');
  if (!box) return;
  function q(sel, ctx) { return (ctx || root).querySelector(sel); }
  function qa(sel, ctx) { return [].slice.call((ctx || root).querySelectorAll(sel)); }
  function slot(row, name) { return row.querySelector('[data-slot="' + name + '"]'); }

  var baseRows = qa('[data-slot="row"]', box), n = baseRows.length;
  baseRows.forEach(function (r) {
    r._orig = { rank: slot(r, 'rank').textContent, title: slot(r, 'title').textContent, meta: slot(r, 'meta').textContent };
  });
  var pool = baseRows.slice(), items = [], persona = '', filter = 'all', selectedId = null, lastFocus = null, openId = null;
  var store = new URLSearchParams(location.search).get('store');
  if (!store) { try { store = localStorage.getItem('ssg-store'); } catch (e) {} }
  store = store || 'gukbap';
  function guideHref(it) { return '/guide/' + encodeURIComponent(it.id) + '?store=' + encodeURIComponent(store); }

  function httpsUrl(u) { try { var p = new URL(u); return p.protocol === 'https:' ? p : null; } catch (e) { return null; } }
  function domainOk(host, list) { return list.some(function (d) { return host === d || host.slice(-d.length - 1) === '.' + d; }); }

  /* ---------- 목록 ---------- */
  function visible() {
    if (filter === 'all') return items;
    var set = filter.split(',');
    return items.filter(function (it) { return set.indexOf(it.field) >= 0; });
  }
  function clearThumb(th) { qa('img', th).forEach(function (im) { im.parentNode.removeChild(im); }); }
  function setThumb(th, url) {
    if (!httpsUrl(url)) return;               // 주소가 없거나 https가 아니면 그라데이션 칸 그대로
    var im = new Image();
    im.alt = ''; im.decoding = 'async'; im.loading = 'lazy'; im.referrerPolicy = 'no-referrer';
    im.style.cssText = 'display:block;width:100%;height:100%;object-fit:cover;border-radius:inherit';
    im.onerror = function () { if (im.parentNode) im.parentNode.removeChild(im); };   // 만료·깨짐 -> 그라데이션 칸
    th.appendChild(im);
    im.src = url;
  }
  function metaText(it) { return (it.field ? it.field + ' · ' : '') + it.platform_label; }
  /* 화면에서만 해시태그를 뺀다(#1처럼 숫자뿐인 것은 둔다). 태그만 있는 제목은 그대로. */
  function cleanTitle(t) { return String(t || '').replace(/#(?!\d+(?:\s|$))[^\s#]+/g, '').replace(/\s+/g, ' ').trim() || t; }
  /* 전체에서는 전체 순위, 분야를 고르면 그 분야 안에서 1위부터 */
  function shownRank(it) {
    if (filter === 'all') return it.rank;
    var i = visible().indexOf(it);
    return i >= 0 ? i + 1 : it.rank;
  }

  function render() {
    var vis = visible();
    var count = filter === 'all' ? Math.max(vis.length, n) : vis.length;
    while (pool.length < count) {
      var src = baseRows[pool.length % n], c = src.cloneNode(true);
      box.appendChild(c); pool.push(c);
    }
    pool.forEach(function (row, j) {
      if (j >= count) { row.style.display = 'none'; row._item = null; return; }
      var it = vis[j], o = baseRows[j % n]._orig, th = slot(row, 'thumb');
      row.style.display = 'flex';
      row.style.borderBottom = j < count - 1 ? ROW_BORDER : 'none';
      clearThumb(th);
      row._item = it || null;
      if (it) {
        var rank = shownRank(it);
        slot(row, 'rank').textContent = rank != null ? String(rank) : '';
        slot(row, 'title').textContent = cleanTitle(it.title);
        slot(row, 'meta').textContent = metaText(it);
        setThumb(th, it.thumbnail_url);
        row.setAttribute('data-has-video', '1');
        row.setAttribute('tabindex', '0');
        row.setAttribute('role', 'button');
        row.setAttribute('aria-label', cleanTitle(it.title));
        row.setAttribute('title', cleanTitle(it.title));
      } else {
        slot(row, 'rank').textContent = o.rank;
        slot(row, 'title').textContent = o.title;
        slot(row, 'meta').textContent = o.meta;
        ['data-has-video', 'tabindex', 'role', 'aria-label', 'title'].forEach(function (a) { row.removeAttribute(a); });
      }
      row.style.background = it && it.id === selectedId ? SEL_BG : 'none';
    });
  }

  /* ---------- 형식 분석 패널 ---------- */
  var LINES = [['hook', 'hook'], ['rhythm', 'cut_rhythm'], ['transition', 'transition'],
               ['composition', 'composition'], ['caption', 'caption'], ['sound', 'sound']];
  function showPanel(it) {
    var a = it.analysis;
    q('[data-slot="make"]').setAttribute('href', it.has_guide ? guideHref(it) : '#rebuild');
    var rank = shownRank(it);
    q('[data-slot="badge"]').textContent = (rank != null ? rank + '위' : '') + (it.field ? (rank != null ? ' · ' : '') + it.field : '');
    LINES.forEach(function (p) {
      var v = a && a[p[1]], val = q('[data-slot="' + p[0] + '"]'), lab = q('[data-slot="' + p[0] + '-label"]');
      if (v) { val.textContent = v; val.hidden = false; lab.hidden = false; }
      else { val.textContent = ''; val.hidden = true; lab.hidden = true; }   // 근거 없는 줄은 숨긴다
    });
    var bw = q('[data-slot="basis-wrap"]');
    if (a && a.basis) { q('[data-slot="basis"]').textContent = 'AI 분석 · ' + a.basis; bw.hidden = false; }
    else bw.hidden = true;
    // '우리 가게용으로 바꾸면': shop_version이 있는 영상에서만 보이고, 값으로 문장을 바꾼다(없으면 샘플 문구라 숨김).
    var sv = a && a.shop_version, sbox = q('[data-slot="shop-box"]'), sp = q('[data-slot="shop-persona"]');
    if (sv) {
      q('[data-slot="shop-text"]').textContent = sv;
      if (persona) { sp.textContent = persona + ' 기준'; sp.hidden = false; } else { sp.hidden = true; }
      sbox.hidden = false;
    } else {
      sbox.hidden = true;
    }
  }
  function select(it) {
    selectedId = it.id;
    pool.forEach(function (r) { r.style.background = r._item && r._item.id === selectedId ? SEL_BG : 'none'; });
    showPanel(it);
  }

  /* ---------- 분야 걸러 보기 ---------- */
  function markFilters() {
    qa('[data-slot="filter"]').forEach(function (f) {
      var on = f.getAttribute('data-filter') === filter;
      f.style.background = on ? FILTER_ON : '';
      f.style.borderRadius = on ? '8px' : '';
      f.setAttribute('aria-pressed', on ? 'true' : 'false');
    });
  }
  function setFilter(v) {
    filter = v; markFilters(); render();
    var vis = visible();
    /* 고른 영상이 남아 있어도 순위 표시가 바뀌므로 패널을 다시 그린다 */
    if (vis.length) select(vis.filter(function (it) { return it.id === selectedId; })[0] || vis[0]);
  }
  qa('[data-slot="filter"]').forEach(function (f) {
    f.addEventListener('click', function () { setFilter(f.getAttribute('data-filter')); });
    f.addEventListener('keydown', function (e) { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); setFilter(f.getAttribute('data-filter')); } });
  });

  /* ---------- 재생 모달 ---------- */
  var modal = document.querySelector('[data-slot="modal"]');
  function m(name) { return modal.querySelector('[data-slot="' + name + '"]'); }
  var currentFrame = null;
  var BLOCKED = '이 영상은 임베드가 막혀 있어 여기서 재생할 수 없어요. 원본에서 보기를 눌러 주세요.';
  function showBlocked() {
    stopPlayer();
    m('modal-player').hidden = true;
    var note = m('modal-note'); note.textContent = BLOCKED; note.hidden = false;
  }
  window.addEventListener('message', function (e) {
    if (e.origin !== 'https://www.youtube-nocookie.com' || !currentFrame || e.source !== currentFrame.contentWindow) return;
    var d; try { d = JSON.parse(e.data); } catch (x) { return; }
    if (d && d.event === 'onError') showBlocked();      // 100·101·150 등: 재생할 수 없는 영상
  });
  function stopPlayer() {
    currentFrame = null;
    var player = m('modal-player');
    qa('iframe', player).forEach(function (f) { f.src = 'about:blank'; f.parentNode.removeChild(f); });   // 재생 중지
  }
  function openModal(it) {
    lastFocus = document.activeElement; openId = it.id;
    m('modal-title').textContent = cleanTitle(it.title);
    var make = m('modal-make');
    if (it.has_guide) { make.href = guideHref(it); make.hidden = false; }
    else { make.removeAttribute('href'); make.hidden = true; }
    var player = m('modal-player'), note = m('modal-note'), link = m('modal-link');
    stopPlayer();
    player.className = 'ssg-player' + (it.kind === 'video' && it.platform === 'youtube' ? ' ssg-wide' : '');
    var emb = httpsUrl(it.embed_url), src = httpsUrl(it.source_url);
    if (src && domainOk(src.hostname, LINK_DOMAINS)) { link.href = src.href; link.hidden = false; } else { link.removeAttribute('href'); link.hidden = true; }
    if (it.embeddable && emb && EMBED_HOSTS[emb.hostname]) {
      var f = document.createElement('iframe');
      f.title = cleanTitle(it.title);
      f.setAttribute('allow', 'autoplay; encrypted-media; fullscreen');
      f.setAttribute('allowfullscreen', '');
      f.referrerPolicy = 'strict-origin-when-cross-origin';
      player.hidden = false; note.hidden = true;
      player.appendChild(f);
      currentFrame = f;
      var u = new URL(emb.href);
      if (u.hostname === 'www.youtube-nocookie.com') {      // 임베드가 막힌 영상을 알아내기 위한 메시지 연결
        u.searchParams.set('enablejsapi', '1'); u.searchParams.set('origin', location.origin);
        f.addEventListener('load', function () {
          try { f.contentWindow.postMessage(JSON.stringify({ event: 'listening', id: 1, channel: 'widget' }), 'https://www.youtube-nocookie.com'); } catch (e) {}
        });
      }
      f.src = u.href;
    } else {
      player.hidden = true; note.hidden = false;
      note.textContent = BLOCKED;
    }
    m('modal-why-wrap').hidden = true; m('modal-scenes-wrap').hidden = true;
    modal.hidden = false;
    document.body.style.overflow = 'hidden';
    m('modal-close').focus();
    fetch('/api/trends/' + encodeURIComponent(it.id), { headers: { Accept: 'application/json' } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) { if (d && openId === it.id) fillDetail(d); })
      .catch(function () {});
  }
  function fillDetail(d) {
    var a = d.analysis;
    if (!a) return;
    if (a.why_popular) { m('modal-why').textContent = a.why_popular; m('modal-why-wrap').hidden = false; }
    var sc = a.scenes || [];
    if (!sc.length) return;
    var hasSound = sc.some(function (s) { return s.sound; });
    var cols = [['화면', 'ref'], ['장면 설명', 'description'], ['자막', 'caption']];
    if (hasSound) cols.push(['소리', 'sound']);
    var tbl = document.createElement('table'); tbl.className = 'ssg-tbl';
    var tr = document.createElement('tr');
    cols.forEach(function (c) { var th = document.createElement('th'); th.textContent = c[0]; tr.appendChild(th); });
    var thead = document.createElement('thead'); thead.appendChild(tr); tbl.appendChild(thead);
    var tb = document.createElement('tbody');
    sc.forEach(function (s) {
      var row = document.createElement('tr');
      cols.forEach(function (c) {
        var td = document.createElement('td'), v;
        if (c[1] === 'caption') v = [s.caption_position, s.caption_style].filter(Boolean).join(' / ');
        else v = s[c[1]];
        td.textContent = v || '';
        row.appendChild(td);
      });
      tb.appendChild(row);
    });
    tbl.appendChild(tb);
    var wrap = m('modal-scenes');
    while (wrap.firstChild) wrap.removeChild(wrap.firstChild);
    wrap.appendChild(tbl);
    m('modal-scenes-wrap').hidden = false;
  }
  function closeModal() {
    if (modal.hidden) return;
    stopPlayer(); modal.hidden = true; openId = null;
    document.body.style.overflow = '';
    if (lastFocus && lastFocus.focus) lastFocus.focus();
  }
  m('modal-close').addEventListener('click', closeModal);
  modal.addEventListener('click', function (e) { if (e.target === modal) closeModal(); });
  document.addEventListener('keydown', function (e) {
    if (modal.hidden) return;
    if (e.key === 'Escape') { closeModal(); return; }
    if (e.key === 'Tab') {
      var f = [m('modal-close'), m('modal-make'), m('modal-link')].filter(function (x) { return x && !x.hidden; });
      var i = f.indexOf(document.activeElement);
      if (e.shiftKey && i <= 0) { e.preventDefault(); f[f.length - 1].focus(); }
      else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); }
    }
  });

  /* ---------- 행 클릭: 선택 + 재생 ---------- */
  function rowItem(e) { var r = e.target.closest ? e.target.closest('[data-slot="row"]') : null; return r && r._item; }
  box.addEventListener('click', function (e) { var it = rowItem(e); if (it) { select(it); openModal(it); } });
  box.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' && e.key !== ' ') return;
    var it = rowItem(e); if (it) { e.preventDefault(); select(it); openModal(it); }
  });

  /* ---------- 불러오기와 가게 선택 ---------- */
  function drawStores(list) {
    var box = q('[data-slot="stores"]');
    if (!box) return;
    while (box.firstChild) box.removeChild(box.firstChild);
    list.forEach(function (s) {
      var b = document.createElement('button'), on = s.id === store;
      b.type = 'button'; b.textContent = s.name; b.setAttribute('aria-pressed', on ? 'true' : 'false');
      b.style.cssText = 'font:600 12px inherit;font-family:inherit;border-radius:999px;padding:5px 12px;cursor:pointer;border:1px solid ' +
        (on ? '#fff;background:#fff;color:#000' : 'rgba(255,255,255,.25);background:transparent;color:#fff');
      b.addEventListener('click', function () {
        if (s.id === store) return;
        store = s.id;
        try { localStorage.setItem('ssg-store', store); } catch (e) {}
        load();
      });
      box.appendChild(b);
    });
  }
  function load() {
    fetch('/api/trends?store=' + encodeURIComponent(store), { headers: { Accept: 'application/json' } })
      .then(function (r) { return r.ok ? r.json() : null; })
      .then(function (d) {
        if (!d || !d.items || !d.items.length) return;   // 영상이 없으면 자리 표시 그대로
        items = d.items; persona = typeof d.shop_persona === 'string' ? d.shop_persona : '';
        store = d.store || store;
        drawStores(d.stores || []);
        markFilters(); render();
        var keep = visible().filter(function (it) { return it.id === selectedId; })[0];
        select(keep || visible()[0]);
      })
      .catch(function () {});
  }
  load();
})();
"""


def build(src_path: Path, out_path: Path) -> None:
    src = src_path.read_text(encoding="utf-8")
    need("</body>" in src, "</body>를 찾지 못했습니다.")
    hooked, info = add_slots(src)

    # 문구가 그대로인지 확인: 새로 넣은 '소리' 줄 말고는 보이는 글자가 같아야 한다.
    before, after = visible_text(src), [t for t in visible_text(hooked) if t != "소리"]
    need(before == after, "연결 과정에서 보이는 문구가 달라졌습니다.")

    note = "<!-- 연결본: scripts/apply_hooks.py가 HTML 원본에서 만든 파일입니다. 직접 고치지 말고 원본을 고친 뒤 다시 실행하세요. -->\n"
    hooked = hooked.replace("<head>", note + "<head>", 1)
    tail = f"<style>{CSS}</style>\n{MODAL}\n<script>{SCRIPT}</script>\n"
    hooked = hooked.replace("</body>", tail + "</body>", 1)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(hooked, encoding="utf-8", newline="\n")
    print(f"연결본 생성: {out_path}")
    print(f"  랭킹 행 {info['rows']}개, 분석 패널 줄 {info['pairs']}개(소리 줄 1개 추가), 분야 항목 {info['filters']}개")


if __name__ == "__main__":
    s = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_SRC
    o = Path(sys.argv[2]) if len(sys.argv) > 2 else DEFAULT_OUT
    if s.resolve() == o.resolve():
        sys.exit("원본과 연결본 경로가 같습니다. 원본은 수정하지 않습니다.")
    build(s, o)

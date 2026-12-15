"""트렌드 랭킹 화면(/ranking)을 디자인 시안 연결본(templates/sosunggongin_landing.html)에서 만든다.

시안의 첫 화면·서비스 카드와 뒤쪽 소개 구역을 떼어 내고 랭킹 전체, 이용 방법, 만드는 과정만 남긴다.
시안 원본은 조윤혁이 관리하므로 파일을 고치지 않고, 화면을 내보낼 때 구역 주석(<!-- 2 HERO --> 등)을
기준으로 떼어 낸다. 시안 구조가 바뀌어 자리를 못 찾으면 None을 돌려주고, 부르는 쪽이 대신할 화면을 낸다.
(랜딩 /은 2026-11-27부터 시안을 쓰지 않고 templates/landing.html로 따로 만든다.)
"""
from .config import BASE_DIR

DESIGN_PAGE = BASE_DIR / "templates" / "sosunggongin_landing.html"
PICKER_PAGE = BASE_DIR / "templates" / "ranking_picker.html"   # 형식 고르기(썸네일 카드 → 누르면 촬영 가이드 요약)

M_NAV = "<!-- 1 NAV -->"
M_HERO = "<!-- 2 HERO -->"
M_RANKING = "<!-- 3 PRODUCT MOCKUP"
M_STORY = "<!-- 6 사장님 고민 -->"
M_HOOKS = '<style>\n[data-slot="row"][data-has-video'    # apply_hooks.py가 붙인 덩어리의 시작

TRENDS_HEAD = """<!-- 트렌드 랭킹 화면 머리 -->
<section style="position:relative;max-width:1152px;margin:0 auto;padding:clamp(28px,5vw,56px) 24px 0">
<div style="font-size:13px;color:rgba(255,255,255,.45)">매주 갱신</div>
<h1 style="margin:10px 0 0;font-size:clamp(30px,4.4vw,52px);font-weight:700;letter-spacing:-0.035em;line-height:1.12">이번 주 <span class="shiny">트렌드 랭킹</span></h1>
<p style="margin:16px 0 0;max-width:520px;color:rgba(255,255,255,.62);font-size:16px;line-height:1.6">요즘 뜨는 릴스 형식을 점수순으로 모았어요. 마음에 드는 형식을 고르면 우리 가게용으로 바꿔 드려요.</p>
</section>

"""

TRENDS_FOOT = """<footer style="position:relative;max-width:1152px;margin:0 auto;padding:32px 24px 48px;display:flex;flex-wrap:wrap;justify-content:space-between;gap:12px;font-size:12px;color:rgba(255,255,255,.4)"><span>© 소성공인 · 팀 개치네쒜 × 오셜</span><span>원본 영상은 링크·썸네일·통계로만 보여드려요</span></footer>
"""


# 위쪽 메뉴는 메인 화면(랜딩 v2)과 같은 것을 쓴다. 메뉴는 assets/app.js가 <header id="top">에 그린다.
SITE_HEAD = '<link rel="stylesheet" href="/assets/site-header.css">\n'
SITE_HEADER = '<header id="top"></header>\n'
SITE_SCRIPT = '<script src="/assets/app.js"></script>\n<script>SSG.ready();</script>\n'


def _picker(block: str) -> str:
    """시안의 랭킹 묶음(3단 화면 모형)을 썸네일 카드 형식 고르기로 바꾼다. 파일이 없거나 자리를 못 찾으면 시안 그대로 둔다."""
    if not PICKER_PAGE.exists():
        return block
    start = block.find('<section id="ranking"')
    end = block.find("</section>", start) + len("</section>") if start >= 0 else -1
    if start < 0 or end < start:
        return block
    return block[:start] + PICKER_PAGE.read_text(encoding="utf-8") + block[end:]


def _design() -> str:
    return DESIGN_PAGE.read_text(encoding="utf-8") if DESIGN_PAGE.exists() else ""


def trends_html() -> str | None:
    """트렌드 랭킹: 첫 화면·서비스 카드와 뒤쪽 소개 구역(사장님 고민 ~ 마지막 안내)을 떼어 낸다."""
    page = _design()
    try:
        nav, hero, ranking, story, hooks = (page.index(m) for m in (M_NAV, M_HERO, M_RANKING, M_STORY, M_HOOKS))
        end = page.rindex("</section>", story, hooks) + len("</section>\n")
        body, head_end, body_end = page.index("<body>") + len("<body>"), page.index("</head>"), page.rindex("</body>")
    except ValueError:
        return None
    if not nav < hero < ranking < story < end <= hooks < body_end or not head_end < body:
        return None
    # 시안의 자체 메뉴(NAV~HERO)는 떼고, 메인 화면과 같은 메뉴를 맨 위(시안 바탕 상자 밖)에 둔다.
    # 바탕 상자가 overflow:hidden이라 안에 두면 스크롤할 때 메뉴가 따라오지 않는다.
    page = (page[:head_end] + SITE_HEAD + page[head_end:nav].replace("<body>", '<body data-page="reels">\n' + SITE_HEADER, 1)
            + TRENDS_HEAD + _picker(page[ranking:story]) + TRENDS_FOOT + page[end:body_end] + SITE_SCRIPT + page[body_end:])
    # 떼어 낸 구역을 가리키던 메뉴는 랜딩의 같은 자리로 보낸다
    for name in ("top", "report", "contact"):
        page = page.replace(f'href="#{name}"', f'href="/#{name}"' if name != "top" else 'href="/"')
    a, b = page.find("<title>"), page.find("</title>")
    if 0 <= a < b:
        page = page[:a] + "<title>소성공인 · 트렌드 랭킹" + page[b:]
    return page

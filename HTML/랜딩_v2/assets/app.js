/* 소성공인 서비스 페이지 공통 스크립트 (정적 시안용)
 * - 회원·플랜·토큰 상태를 브라우저 저장소(localStorage)에 흉내 낸다. 서버와 연결되지 않는다.
 * - 저장소가 막혀 있어도(사생활 보호 창 등) 메모리 상태로 화면이 동작한다.
 * - 실제 구현 때는 서버 세션·DB로 바꾼다. 연락처·나이는 여기에 저장하지 않는다.
 */
(function () {
  var KEY = 'ssg_demo_v1';
  /* 요금제 (상권분석_발표_데이터/구독료_책정안.md, 2026-12-03)
   * 무료: 상권 보고서 열람만(요약 + 아래쪽 모자이크)
   * 라이트 월 4,900원: 게시글 주 20개 · 릴스 주 2개 · 챗봇 하루 5회
   * 기본   월 9,900원: 게시글 주 50개 · 릴스 하루 1개 · 챗봇 하루 20회 */
  var PLANS = {
    free:  { key: 'free',  name: '무료',   price: 0,    posts: 0,  reels: 0, reelsPer: 'week', chat: 0 },
    lite:  { key: 'lite',  name: '라이트', price: 4900, posts: 20, reels: 2, reelsPer: 'week', chat: 5 },
    basic: { key: 'basic', name: '기본',   price: 9900, posts: 50, reels: 1, reelsPer: 'day',  chat: 20 }
  };
  var QUOTA = { free: 0, lite: 20, basic: 50 };
  var mem = null;

  function load() {
    if (mem) return mem;
    try { mem = JSON.parse(localStorage.getItem(KEY)) || {}; } catch (e) { mem = {}; }
    if (mem.plan === 'paid') mem.plan = 'basic';      // 예전 시안(무료/유료 두 플랜) 상태
    return mem;
  }
  function save(s) {
    mem = s;
    try { localStorage.setItem(KEY, JSON.stringify(s)); } catch (e) { /* 메모리로만 유지 */ }
  }
  function ymd(d) { return d.getFullYear() + '-' + (d.getMonth() + 1) + '-' + d.getDate(); }
  function weekKey(d) {               // 이번 주 월요일 날짜
    d = d || new Date();
    var m = new Date(d.getFullYear(), d.getMonth(), d.getDate());
    m.setDate(m.getDate() - ((m.getDay() + 6) % 7));
    return ymd(m);
  }
  function nextMonday() {
    var d = new Date(); d.setDate(d.getDate() + (8 - (d.getDay() || 7)));
    return (d.getMonth() + 1) + '월 ' + d.getDate() + '일(월)';
  }
  function reelKey() { return S.info().reelsPer === 'day' ? 'd' + ymd(new Date()) : 'w' + weekKey(); }

  var S = {
    PLANS: PLANS,
    QUOTA: QUOTA,
    state: load,
    member: function () { return load().member || null; },
    plan: function () { var p = load().plan; return PLANS[p] ? p : 'free'; },
    info: function (p) { return PLANS[p || S.plan()]; },
    isPaid: function () { return S.plan() !== 'free'; },
    won: function (n) { return n ? n.toLocaleString('ko-KR') + '원' : '0원'; },
    planTag: function () { return S.isPaid() ? '<span class="tag paid">' + S.info().name + ' 플랜</span>' : '<span class="tag free">무료 플랜</span>'; },
    quota: function () { return QUOTA[S.plan()]; },
    used: function () {
      var s = load();
      if (s.week !== weekKey()) { s.week = weekKey(); s.used = 0; save(s); }
      return s.used || 0;
    },
    left: function () { return Math.max(0, S.quota() - S.used()); },
    useToken: function () {
      if (S.left() <= 0) return false;
      var s = load(); s.used = S.used() + 1; save(s); return true;
    },
    /* 릴스: 라이트는 주 단위, 기본은 하루 단위로 센다 */
    reelsQuota: function () { return S.info().reels; },
    reelsUnit: function (p) { var i = S.info(p); return i.reelsPer === 'day' ? '하루' : '주'; },
    reelsUsed: function () {
      var s = load(), k = reelKey();
      if (s.reelKey !== k) { s.reelKey = k; s.reelUsed = 0; save(s); }
      return s.reelUsed || 0;
    },
    reelsLeft: function () { return Math.max(0, S.reelsQuota() - S.reelsUsed()); },
    useReel: function () {
      if (S.reelsLeft() <= 0) return false;
      var s = load(); s.reelUsed = S.reelsUsed() + 1; save(s); return true;
    },
    reelsRefill: function () { return S.info().reelsPer === 'day' ? '내일' : nextMonday(); },
    /* 상권 조언 챗봇: 하루 단위(라이트 5회 · 기본 20회) */
    chatQuota: function () { return S.info().chat; },
    chatUsed: function () {
      var s = load(), k = ymd(new Date());
      if (s.chatDay !== k) { s.chatDay = k; s.chatUsed = 0; save(s); }
      return s.chatUsed || 0;
    },
    chatLeft: function () { return Math.max(0, S.chatQuota() - S.chatUsed()); },
    useChat: function () {
      if (S.chatLeft() <= 0) return false;
      var s = load(); s.chatUsed = S.chatUsed() + 1; save(s); return true;
    },
    nextRefill: nextMonday,
    signup: function (m) { var s = load(); s.member = m; s.plan = 'free'; s.week = weekKey(); s.used = 0; s.posts = []; save(s); },
    login: function () {
      var s = load();
      if (!s.member) s.member = { name: '사장님', store: '청년국밥', gu: '동구', dong: '충장동', industry: '백반/한정식' };
      if (!s.plan) s.plan = 'free';
      save(s);
    },
    logout: function () { var s = load(); delete s.member; save(s); },
    setPlan: function (p) { var s = load(); s.plan = PLANS[p] ? p : 'free'; save(s); },
    reset: function () { mem = {}; try { localStorage.removeItem(KEY); } catch (e) {} },
    addPost: function (p) { var s = load(); s.posts = (s.posts || []); s.posts.unshift(p); s.posts = s.posts.slice(0, 20); save(s); },
    posts: function () { return load().posts || []; },
    get: function (k) { return load()[k]; },
    set: function (k, v) { var s = load(); s[k] = v; save(s); },
    esc: function (t) { return String(t == null ? '' : t).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  };
  window.SSG = S;

  var SYM = '<svg width="28" height="28" viewBox="11 11.5 42 42" aria-hidden="true"><circle cx="32" cy="20.5" r="6.2" fill="#00d2ff"/><path d="M18 47.5 32 33.5l14 14" fill="none" stroke="#fff" stroke-width="6.6" stroke-linecap="round" stroke-linejoin="round"/></svg>';
  S.SYM = SYM;

  function header() {
    var el = document.getElementById('top');
    if (!el) return;
    var page = document.body.getAttribute('data-page') || '';
    var m = S.member();
    var lock = m && !S.isPaid() ? ' <span class="tag lock">유료</span>' : (m ? '' : ' <span class="tag paid">유료</span>');   // 게시글·릴스는 라이트부터
    var links = [
      m ? ['app', '/app.html', '내 가게'] : null,
      ['report', '/report.html', '상권 보고서'],
      ['posts', '/posts.html', '게시글 만들기' + lock],
      ['reels', '/ranking', '릴스 제작기' + lock],       // 릴스 제작기는 서버 화면(트렌드 랭킹 → 촬영 가이드 → 촬영 → 만든 영상)
      ['weekly', '/weekly.html', '이번 주 서비스' + lock],
      ['plans', '/plans.html', '요금제']
    ].filter(Boolean).map(function (l) {
      return '<a href="' + l[1] + '"' + (page === l[0] ? ' aria-current="page"' : '') + '>' + l[2] + '</a>';
    }).join('');
    var right = m
      ? (S.isPaid() ? '<a class="tok-pill" href="/posts.html" title="이번 주 남은 게시글 토큰"><i></i>토큰 ' + S.left() + ' / ' + S.quota() + '</a>' : '') +
        S.planTag() +
        '<span class="who faint">' + S.esc(m.name) + ' 님</span>' +
        '<button type="button" class="btn ghost sm" data-logout>로그아웃</button>'
      : '<a class="btn sm" href="/login.html">로그인</a>';
    el.className = 'top';
    el.innerHTML = '<div class="wrap"><a class="brand" href="/">' + SYM + '소성공인</a><nav aria-label="서비스 메뉴">' + links +
      '</nav><div class="me">' + right + '<button type="button" class="burger" aria-label="메뉴 열기" aria-expanded="false"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button></div></div>' +
      '<div class="mnav">' + links + (m ? '<a href="#" data-logout>로그아웃</a>' : '<a href="/login.html">로그인</a>') + '</div>';
    var b = el.querySelector('.burger'), mn = el.querySelector('.mnav');
    b.addEventListener('click', function () { var o = mn.classList.toggle('open'); b.setAttribute('aria-expanded', o); });
    el.querySelectorAll('[data-logout]').forEach(function (lo) {
      lo.addEventListener('click', function (ev) { ev.preventDefault(); S.logout(); location.href = '/'; });
    });
  }

  function demoBar() {
    if (!S.member()) return;
    var d = document.createElement('div');
    d.className = 'demo-bar';
    d.setAttribute('role', 'group');
    d.setAttribute('aria-label', '시연용 플랜 전환');
    d.innerHTML = '<span>시연</span>' + ['free', 'lite', 'basic'].map(function (p) {
      return '<button type="button" data-p="' + p + '" class="' + (S.plan() === p ? 'on' : '') + '">' + PLANS[p].name + '</button>';
    }).join('') + '<button type="button" data-reset>처음부터</button>';
    d.addEventListener('click', function (e) {
      var t = e.target.closest('button'); if (!t) return;
      if (t.hasAttribute('data-reset')) { S.reset(); location.href = '/'; return; }
      S.setPlan(t.getAttribute('data-p')); location.reload();
    });
    document.body.appendChild(d);
  }

  /* 회원 전용 페이지: 로그인 전이면 본문 대신 가입 안내 */
  function guard() {
    if (document.body.getAttribute('data-need') !== 'member' || S.member()) return true;
    var main = document.getElementById('main');
    var name = document.body.getAttribute('data-title') || '이 기능';
    main.innerHTML = '<div class="wrap narrow"><div class="gate glass"><svg class="sym" viewBox="11 11.5 42 42" aria-hidden="true"><circle cx="32" cy="20.5" r="6.2" fill="#00d2ff"/><path d="M18 47.5 32 33.5l14 14" fill="none" stroke="#fff" stroke-width="6.6" stroke-linecap="round" stroke-linejoin="round"/></svg>' +
      '<div class="eyebrow" style="margin-top:16px">' + S.esc(name) + '</div><h2 style="margin-top:6px">가입하면 바로 쓸 수 있어요</h2><p>가입은 무료예요. 내 가게를 한 번 등록하면 모든 기능이 우리 가게 기준으로 열려요.</p>' +
      '<div class="row"><a class="btn" href="/signup.html">무료로 가입</a><a class="btn ghost" href="/login.html">로그인</a></div></div></div>';
    return false;
  }

  S.ready = function (fn) {
    function go() { header(); var ok = guard(); demoBar(); if (ok && fn) fn(); }
    if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', go); else go();
  };
})();

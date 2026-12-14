/* 소성공인 「이번 주 서비스」 엔진 (정적 시안용)
 * 사장님이 매주 넣는 지난주 매출과 주요 재료 재고로
 *   1) 이번 주 예상 매출 범위와 예상 순이익
 *   2) 손님 서비스 시안 여러 개 (남는 재료로 주는 것 / 넉넉한 재료 / 돈이 조금 드는 손님 유치)
 *      시안마다 「손님이 안 늘면 손해 얼마」「손님 몇 명 오면 본전」「그 두 배면 이익 얼마」
 *   3) 사장님이 고른 시안을 알리는 글(인스타·블로그·배달앱 공지·매장 안내문)과 릴스
 * 를 정한다.
 * 원칙
 *  - 예상 매출은 사장님 가게의 최근 기록만으로 낸다(평소 4주, 단체·행사 주는 뺌).
 *  - 버려질 재료를 먼저 쓴다. 이미 산 재료라 추가로 드는 돈이 없다.
 *  - 돈이 드는 시안은 「이번 주 예상 순이익이 흑자」일 때만 권한다. 손해 한도 = 예상 순이익의 10%(가정값).
 *  - 시안의 비용은 「원래 왔을 손님에게 나가는 몫까지 포함한 최대치」로 잡는다(손님이 하나도 안 늘 때의 손해).
 *  - 효과(손님이 몇 명 는다)는 약속하지 않는다. 본전 손님 수와, 그만큼 왔을 때의 계산만 보여 준다.
 *  - 배달앱에서 리뷰를 조건으로 서비스를 주는 방식은 쓰지 않는다(대가성 리뷰 문제).
 */
(function () {
  var W = {};

  /* 동네 데이터: 상권분석_발표_데이터/광주_동별_유동인구_결합.csv 와 같은 값 */
  var SRC_AREA = '소진공 상가정보 2026-09 · 소상공인365 유동인구 2026-09 (팀 계산)';
  W.AREA = {
    '충장동': { young: 28.2, stores: 3388, storesRank: 2, sameName: '백반/한정식', same: 204, src: SRC_AREA },
    '동명동': { young: 28.2, stores: 681, storesRank: 43, sameName: '카페', same: 78, src: SRC_AREA },
    '첨단2동': { young: 23.4, stores: 2422, storesRank: 5, src: SRC_AREA },
    '치평동': { young: 24.9, stores: 3494, storesRank: 1, src: SRC_AREA }
  };
  W.YOUNG_GJ = 23.2;

  /* 외식업 평균: 농식품부 2025년 외식업체 경영실태조사(2024년 실적) */
  W.REF = { weekSales: Math.round(255260000 / 52), aov: 14310, foodRatio: 0.407, opRate: 0.087 };
  W.LOSS_RATE = 0.10;     // 손해 한도 = 이번 주 예상 순이익의 10% (가정, 사장님이 바꿀 수 있음)
  W.USUAL_DAYS = 6;
  W.TABLE = 2.2;          // 홀 테이블당 손님 (가정)
  W.PAIR = 0.4;           // 2인 이상 테이블 비율 (가정)

  /* 업종별 설정: 농식품부 2025년 외식업체 경영실태조사(2024년 실적), KOSIS
   *  annual = 업종별 연매출, aov = 객단가(DT_114054_022), foodRatio·opRate = 매출 대비 식재료비·영업이익(사업실적 DT_114054_028).
   *  식재료비·영업이익은 업종 중분류까지만 나와서 제과점은 「기타 음식점업」 값을 쓴다. 한산한 시간·덤 원가는 가정값 */
  W.IND = {
    '백반/한정식': { kw: '국밥', hero: '돼지국밥', menu: '돼지국밥 · 순대국밥 · 머리국밥 · 따로국밥', open: '점심 11시부터',
      main: { name: '국밥', price: 9000 }, aov: 15439, slow: { label: '오후 3~5시', share: 0.12 }, foodRatio: 0.409, opRate: 0.088, foodSrc: '일반음식점업', aovSrc: '한식',
      annual: 291060000, annualName: '한식 음식점업', photo: '국밥 옆에',
      special: { title: '공깃밥·계란후라이 무료 추가', who: '점심 손님 중 원하는 분', unit: 300, share: 0.3,
        why: '국밥집에서 가장 싸게 「인심」을 보여 주는 방법이에요. 계란후라이 1개 원가 약 300원, 점심 손님 30%가 받는다고 잡았어요(가정).' } },
    '카페': { kw: '카페', hero: '아메리카노', menu: '아메리카노 · 라테 · 수제 청 음료 · 구움과자', open: '오전 10시부터',
      main: { name: '음료', price: 5000 }, aov: 5856, slow: { label: '오후 4~6시', share: 0.15 }, foodRatio: 0.389, opRate: 0.091, foodSrc: '비알코올 음료점업', aovSrc: '비알코올 음료점업',
      annual: 190330000, annualName: '비알코올 음료점업', photo: '음료 옆에',
      special: { title: '오후 사이즈업 무료', who: '오후 4~6시 음료 주문 모두', unit: 400, share: 1, slow: true,
        why: '사이즈업은 우유·원두 조금이라 1잔에 약 400원이에요. 손님이 적은 시간에만 겁니다.' } },
    '빵/도넛': { kw: '빵집', hero: '소금빵', menu: '소금빵 · 식빵 · 크루아상 · 단팥빵', open: '아침 8시부터',
      main: { name: '빵', price: 3500 }, aov: 8185, slow: { label: '오후 2~4시', share: 0.12 }, foodRatio: 0.418, opRate: 0.089, foodSrc: '기타 음식점업(제과점 포함)', aovSrc: '제과점',
      annual: 258430000, annualName: '제과점업', photo: '빵 바구니 옆에',
      special: { title: '1만 5천 원 이상 사면 우유 1팩', who: '1만 5천 원 이상 결제', unit: 500, share: 0.25,
        why: '한 번에 더 담게 만드는 조건이에요. 우유 200ml 원가 약 500원, 손님 25%가 조건을 넘는다고 잡았어요(가정).' } },
    '요리 주점': { kw: '포차', hero: '모둠 전', menu: '모둠 전 · 닭볶음탕 · 어묵탕 · 계란말이', open: '저녁 5시부터',
      main: { name: '안주', price: 18000 }, aov: 23307, slow: { label: '저녁 5~7시', share: 0.2 }, foodRatio: 0.389, opRate: 0.077, foodSrc: '주점업', aovSrc: '주점업',
      annual: 201990000, annualName: '주점업', photo: '안주 옆에',
      special: { title: '7시 전 입장하면 생맥주 첫 잔', who: '저녁 5~7시에 들어온 테이블', unit: 900, share: 1, slow: true, perTable: true,
        why: '이른 시간 빈자리를 채우는 시안이에요. 생맥주 500cc 원가 약 900원, 테이블당 1잔.' } }
  };
  W.ind = function (name) { return W.IND[name] || W.IND['백반/한정식']; };

  W.eul = function (w) { var c = w.charCodeAt(w.length - 1) - 0xAC00; return w + (c >= 0 && c < 11172 && c % 28 ? '을' : '를'); };
  W.eun = function (w) { var c = w.charCodeAt(w.length - 1) - 0xAC00; return w + (c >= 0 && c < 11172 && c % 28 ? '은' : '는'); };
  W.ro = function (w) { var c = w.charCodeAt(w.length - 1) - 0xAC00, j = c % 28; return c >= 0 && c < 11172 && j && j !== 8 ? '으로' : '로'; };
  function mean(a) { return a.reduce(function (s, v) { return s + v; }, 0) / a.length; }
  W.perDay = function (w) { return w.sales / Math.max(1, w.days); };
  W.isNormal = function (w) { return !(w.flags && (w.flags.group || w.flags.event)); };
  W.won = function (v) { return (v < 0 ? '−' : '') + Math.round(Math.abs(v) / 10000).toLocaleString('ko-KR') + '만 원'; };
  W.wonFull = function (v) { return Math.round(v).toLocaleString('ko-KR') + '원'; };
  W.signed = function (v) { v = Math.round(v / 100) * 100; return (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toLocaleString('ko-KR') + '원'; };
  W.pct = function (v) { return (v > 0 ? '+' : '') + v.toFixed(1) + '%'; };

  /* ---------- 예상 매출 ---------- */
  W.forecast = function (hist, days) {
    var base = hist.filter(W.isNormal).slice(-4);
    if (base.length < 2) return null;
    var pd = base.map(W.perDay), wc = base.filter(function (w) { return w.customers > 0; });
    return {
      n: base.length, days: days,
      avg: mean(pd) * days, lo: Math.min.apply(null, pd) * days, hi: Math.max.apply(null, pd) * days,
      custPerDay: wc.length ? mean(wc.map(function (w) { return w.customers / w.days; })) : null,
      delivPerDay: wc.length ? mean(wc.map(function (w) { return (w.delivery || 0) / w.days; })) : null,
      aov: wc.length ? mean(wc.map(function (w) { return w.sales / w.customers; })) : null
    };
  };
  W.judge = function (f, w) {
    if (!f) return null;
    var v = w.sales, lo = f.lo / f.days * w.days, hi = f.hi / f.days * w.days;
    return v < lo ? 'below' : v > hi ? 'above' : 'in';
  };
  W.JUDGE = { below: '예상보다 낮음', in: '예상 범위 안', above: '예상보다 높음' };

  W.compare = function (hist) {
    var nw = hist.filter(W.isNormal);
    var yes = nw.filter(function (w) { return (w.served || 0) > 0; }), no = nw.filter(function (w) { return !(w.served > 0); });
    if (yes.length < 2 || no.length < 2) return { ready: false, yes: yes.length, no: no.length };
    var a = mean(yes.map(W.perDay)), b = mean(no.map(W.perDay));
    return { ready: true, yes: yes.length, no: no.length, yesPd: a, noPd: b, diff: (a - b) / b * 100 };
  };

  /* 순이익 = 매출 × (1 − 재료비 비율) − 한 주 고정비. 고정비를 모르면 업종 평균 영업이익률(경영실태조사)로 어림 */
  W.net = function (sales, prof, fixedWeek) {
    if (fixedWeek > 0) return { v: sales * (1 - prof.foodRatio) - fixedWeek, how: 'fixed' };
    return { v: sales * (prof.opRate || W.REF.opRate), how: 'avg' };
  };

  /* ---------- 재고 판단 ---------- */
  W.stock = function (items, inv, openDays) {
    return items.map(function (it) {
      var s = inv[it.id] || {}, left = +s.left || 0, dl = +s.days || 99;
      var win = Math.min(dl, openDays), use = it.weekUse / W.USUAL_DAYS * win;
      var surplus = left - use, expire = dl <= openDays;
      var status = surplus < -0.5 ? 'short' : (surplus >= 5 && expire ? 'waste' : (surplus >= 5 ? 'extra' : 'ok'));
      return { it: it, left: left, daysLeft: dl, win: win, use: use, surplus: surplus, expire: expire, status: status };
    });
  };
  W.STATUS = { short: '모자람', waste: '버려질 수 있음', extra: '넉넉함', ok: '알맞음' };

  /* ---------- 서비스 시안 ----------
   * 시안: { id, group('남는 재료'|'넉넉한 재료'|'손님 유치'), title, hall, deliv, n, perDay, win, item?,
   *        cost(손님이 안 늘면 손해), saved(버릴 뻔한 재료 원가), be(본전 손님), gain2(본전 2배 손님일 때 이익), ok(한도 안), nogo(적자 주라 권하지 않음), why } */
  W.options = function (st, ctx, f, sig, last, prof) {
    /* 기록이 없을 때: 업종 연매출 ÷ 52 와 업종 객단가(모두 경영실태조사) */
    var indWeek = prof.annual / 52 * ctx.days / W.USUAL_DAYS;
    var custPD = (f && f.custPerDay) || (last && last.customers ? last.customers / last.days : indWeek / ctx.days / prof.aov);
    var delPD = (f && f.delivPerDay != null) ? f.delivPerDay : (last && last.delivery ? last.delivery / last.days : 0);
    var aov = (f && f.aov) || (last && last.customers ? last.sales / last.customers : prof.aov);
    var margin = aov * (1 - prof.foodRatio);
    var sales = f ? f.avg : (last ? W.perDay(last) * ctx.days : indWeek);
    var net = W.net(sales, prof, ctx.fixedWeek);
    var allow = Math.max(0, net.v) * W.LOSS_RATE;
    var days = ctx.days, tablesPD = custPD / W.TABLE, slowPD = custPD * prof.slow.share;
    var out = [], used = {};
    var bad = sig.judge === 'below' || (sig.custChg != null && sig.custChg < -3) || (sig.aovChg != null && sig.aovChg < -3);

    function fin(o) {
      o.cost = Math.round(o.cost || 0); o.saved = Math.round(o.saved || 0);
      o.be = o.cost > 0 ? Math.ceil(o.cost / margin) : 0;
      o.gain2 = o.be ? o.be * 2 * margin - o.cost : 0;
      o.ok = o.cost === 0 || o.cost <= allow;
      o.nogo = o.cost > 0 && net.v <= 0;
      o.perDay = Math.max(1, Math.floor(o.n / Math.max(1, o.win)));
      out.push(o);
    }

    /* 1) 버려질 재료: 원가가 큰 순서로 2개까지. 1순위는 「한산한 시간에만」 갈래도 */
    st.filter(function (x) { return x.status === 'waste'; })
      .sort(function (a, b) { return b.surplus * b.it.cost - a.surplus * a.it.cost; })
      .slice(0, 2).forEach(function (x, i) {
        var n = Math.floor(x.surplus), reach = (tablesPD + delPD) * x.win, r = n / Math.max(1, reach);
        var c = r >= 0.8 ? { hall: '모든 손님', deliv: '배달 주문 모두' }
          : r >= 0.35 ? { hall: '2인 이상 테이블', deliv: '배달 2만 원 이상 주문' }
          : { hall: '하루 선착순', deliv: '배달도 하루 선착순', first: true };
        used[x.it.id] = 1;
        fin({ id: 'waste:' + x.it.id, group: '남는 재료', item: x.it, n: n, win: x.win, hall: c.hall, deliv: c.deliv, first: !!c.first,
          title: x.it.name + ' — ' + c.hall, cost: 0, saved: n * x.it.cost,
          why: x.it.name + ' ' + Math.round(x.left) + '개 중 ' + x.daysLeft + '일 안에 쓸 양은 약 ' + Math.round(x.use) + '개. 남는 ' + n + '개는 버려질 수 있어요. 이미 산 재료라 추가 비용이 없고, 버리면 원가 ' + W.eul(W.wonFull(n * x.it.cost)) + ' 그냥 잃습니다.' });
        var sn = Math.floor(Math.min(n, slowPD * x.win));
        if (i === 0 && sn >= x.win) fin({ id: 'wasteslow:' + x.it.id, group: '남는 재료', item: x.it, n: sn, win: x.win, hall: prof.slow.label + ' 손님', deliv: prof.slow.label + ' 배달 주문',
          title: x.it.name + ' — ' + prof.slow.label + '에만', cost: 0, saved: sn * x.it.cost,
          why: '같은 남는 재료를 손님이 적은 ' + prof.slow.label + '에만 줍니다. 바쁜 시간 손님을 빈 시간으로 옮기는 쪽이에요. 남는 ' + n + '개 중 ' + sn + '개만 쓰고 나머지는 버려질 수 있어요.' });
      });

    /* 2) 넉넉한(아직 안 상하는) 재료: 다음에 다시 사야 하므로 쓴 만큼 원가 */
    var ex = st.filter(function (x) { return x.status === 'extra' && !used[x.it.id]; })
      .sort(function (a, b) { return a.it.cost - b.it.cost; })[0];
    if (ex) {
      var en = Math.floor(Math.min(ex.surplus, (tablesPD * W.PAIR + delPD * 0.5) * days));
      if (en >= days) { used[ex.it.id] = 1; fin({ id: 'extra:' + ex.it.id, group: '넉넉한 재료', item: ex.it, n: en, win: days, hall: '2인 이상 테이블', deliv: '배달 2만 원 이상 주문',
        title: ex.it.name + ' — 2인 이상 테이블', cost: en * ex.it.cost,
        why: W.eun(ex.it.name) + ' 상하진 않지만 평소보다 ' + Math.floor(ex.surplus) + '개 넉넉해요. 나중에 다시 사야 하니 쓴 만큼 원가가 듭니다. 여럿이 오게 만드는 조건이라 1명이 쓰는 돈을 올리는 쪽이에요.' }); }
    }

    /* 손님 유치에 쓸 「가장 싼 덤」 (버려질 재료로 이미 쓰는 것은 빼고) */
    var cheap = st.filter(function (x) { return x.it.cost > 0 && x.it.gift !== false && !used[x.it.id] && x.status !== 'short'; }).sort(function (a, b) { return a.it.cost - b.it.cost; })[0];
    var gift = cheap ? cheap.it : { id: 'gift', name: '음료', cost: 700 };

    /* 3) 손님 유치: 돈이 조금 드는 시안들 */
    var sn2 = Math.round(slowPD * days), disc = Math.round(prof.main.price * 0.1 / 100) * 100;
    fin({ id: 'slow', group: '손님 유치', n: sn2, win: days, hall: prof.slow.label + ' ' + prof.main.name + ' 주문', deliv: '해당 없음(홀·포장만)', unit: disc,
      title: prof.slow.label + ' ' + prof.main.name + ' ' + disc.toLocaleString('ko-KR') + '원 할인', cost: sn2 * disc,
      why: '손님이 적은 시간에만 대표 메뉴를 10% 깎아 줍니다. 원래 그 시간에 오던 손님(하루 약 ' + Math.round(slowPD) + '명)도 깎아 주게 되니, 그 몫이 최대 손해예요.' });
    var pn = Math.round(tablesPD * W.PAIR * days);
    fin({ id: 'pair', group: '손님 유치', item: gift, n: pn, win: days, hall: '2인 이상 테이블', deliv: '배달 2만 원 이상 주문',
      title: '둘이 오면 ' + gift.name + ' 하나', cost: pn * gift.cost,
      why: '혼자 오던 손님이 한 명을 더 데려오게 만드는 시안이에요. 테이블당 1개라 원가가 낮습니다(테이블당 2.2명, 2인 이상 테이블 40%는 가정값).' });
    var rn = 8 * days;
    fin({ id: 'revisit', group: '손님 유치', item: gift, n: rn, win: days, hall: '이번 주 손님 하루 8명에게 쿠폰', deliv: '배달 주문에 쿠폰 같이 넣기', coupon: true,
      title: '다음 주 다시 오면 ' + gift.name + ' (쿠폰)', cost: rn * gift.cost,
      why: '이번 주에 쿠폰을 하루 8장 나눠 주고, 다음 주 안에 다시 오면 ' + W.eul(gift.name) + ' 줍니다. 비용은 쿠폰이 전부 돌아왔을 때의 최대치예요. 비용은 다음 주에 나갑니다.' });
    var nn = 5 * days;
    fin({ id: 'newbie', group: '손님 유치', item: gift, n: nn, win: days, hall: '「인스타 보고 왔어요」 말한 손님 하루 5명', deliv: '요청사항에 「인스타」 적은 배달 하루 5건',
      title: '인스타 보고 왔다고 하면 ' + gift.name, cost: nn * gift.cost,
      why: '알리는 글이 실제로 손님을 데려오는지 셀 수 있는 시안이에요. 하루 5명까지만 정해 손해가 커지지 않게 합니다.' });
    if (delPD >= 2) { var dn = Math.round(delPD * 0.5 * days);
      fin({ id: 'deliv', group: '손님 유치', item: gift, n: dn, win: days, hall: '해당 없음(배달만)', deliv: '배달 2만 원 이상 주문', delivOnly: true,
        title: '배달 2만 원 이상이면 ' + gift.name, cost: dn * gift.cost,
        why: '배달 주문 금액을 올리는 시안이에요. 배달앱 수수료는 주문마다 나가니, 한 번에 더 시켜야 남습니다(배달 주문 절반이 대상이라는 가정).' }); }
    var sp = prof.special, base = sp.slow ? slowPD : custPD;
    var spn = Math.round(base * (sp.perTable ? 1 / W.TABLE : 1) * sp.share * days);
    fin({ id: 'special', group: '손님 유치', n: spn, win: days, hall: sp.who, deliv: sp.slow ? '해당 없음(홀만)' : '같은 조건 배달 주문', unit: sp.unit,
      title: sp.title, cost: spn * sp.unit, why: sp.why });

    /* 처음 골라 둘 것: 남는 재료 1순위 + (지난주가 나빴고 흑자 예상이면) 한도 안에서 가장 싼 유치 시안 */
    var pick = [], w0 = out.filter(function (o) { return o.group === '남는 재료'; })[0];
    if (w0) pick.push(w0.id);
    if (bad && net.v > 0) {
      var c0 = out.filter(function (o) { return o.cost > 0 && o.ok; }).sort(function (a, b) { return a.cost - b.cost; })[0];
      if (c0) pick.push(c0.id);
    }
    return { list: out, pick: pick, short: st.filter(function (x) { return x.status === 'short'; }),
      aov: aov, margin: margin, net: net, allow: allow, sales: sales, bad: bad };
  };

  /* 고른 시안 합계 */
  W.sum = function (sv, ids) {
    var sel = sv.list.filter(function (o) { return ids.indexOf(o.id) >= 0; });
    var cost = sel.reduce(function (t, o) { return t + o.cost; }, 0), saved = sel.reduce(function (t, o) { return t + o.saved; }, 0);
    return { sel: sel, cost: cost, saved: saved, be: cost > 0 ? Math.ceil(cost / sv.margin) : 0, over: cost > sv.allow, netAfter: sv.net.v - cost };
  };

  function svcNote(sel, m, prof) {
    var t = '이번 주 ' + m.store + ' 서비스!\n';
    sel.forEach(function (o) {
      if (o.coupon) t += '· 이번 주 오신 분께 쿠폰을 드려요. 다음 주 안에 다시 오시면 ' + W.eul(o.item.name) + ' 드립니다.\n';
      else if (!o.item || o.id === 'special' || o.id === 'slow') t += '· ' + o.title + ' (' + o.hall + ')\n';
      else t += '· ' + (o.first ? '하루 ' + o.perDay + '분께 선착순으로' : o.hall + '께') + ' ' + W.eul(o.item.name) + ' 드려요' + (o.first ? '' : ' (하루 ' + o.perDay + '개까지)') + '\n';
    });
    return t + '준비한 양이 떨어지면 끝나요.\n' + m.dong + ' ' + m.store + ', ' + prof.open + '.';
  }

  /* ---------- 이번 주 계획 ----------
   * ctx: { member, paid, days, holiday, fixedWeek, pick?(고른 시안 id 목록) } */
  W.plan = function (hist, items, inv, ctx) {
    var m = ctx.member, prof = W.ind(m.industry), area = W.AREA[m.dong] || null, last = hist[hist.length - 1] || null;
    var f = W.forecast(hist, ctx.days);
    var prevF = last ? W.forecast(hist.slice(0, -1), last.days) : null;
    var sig = { judge: last ? W.judge(prevF, last) : null };
    if (last && prevF) {
      sig.salesChg = (W.perDay(last) - prevF.avg / prevF.days) / (prevF.avg / prevF.days) * 100;
      if (last.customers && prevF.custPerDay) sig.custChg = (last.customers / last.days - prevF.custPerDay) / prevF.custPerDay * 100;
      if (last.customers && prevF.aov) sig.aovChg = (last.sales / last.customers - prevF.aov) / prevF.aov * 100;
    }
    var st = W.stock(items, inv || {}, ctx.days);
    var sv = W.options(st, ctx, f, sig, last, prof);
    var ids = (ctx.pick || sv.pick).filter(function (id) { return sv.list.some(function (o) { return o.id === id; }); });
    var sum = W.sum(sv, ids);
    return { f: f, prevF: prevF, last: last, sig: sig, st: st, sv: sv, ids: ids, sum: sum, prof: prof, area: area,
      acts: W.acts(sum.sel, ctx, m, prof, area), cmp: W.compare(hist) };
  };

  /* 고른 시안으로 할 일 만들기 */
  W.acts = function (sel, ctx, m, prof, area) {
    var acts = [], dong = m.dong, store = m.store;
    function add(a) { if (acts.length < 5) acts.push(a); }
    if (ctx.holiday) add({ id: 'holiday', kind: '게시글', ch: '인스타그램', title: '쉬는 날 미리 알리기', when: '월요일 오전',
      why: '이번 주 영업일이 ' + ctx.days + '일입니다. 헛걸음한 손님은 다음에 안 올 수 있어요.', note: '이번 주 하루 쉬어 갑니다. 쉬는 날 빼고는 평소처럼 문 엽니다.' });
    var s1 = sel[0];
    if (s1) {
      add({ id: 'svc-post', kind: '게시글', ch: '인스타그램', title: '이번 주 서비스 알리기' + (sel.length > 1 ? ' (' + sel.length + '가지 한 번에)' : ''), when: '월요일 오전 (장사 시작 전)',
        why: '서비스는 손님이 알아야 발걸음이 됩니다. 사진은 ' + prof.photo + ' ' + (s1.item ? s1.item.name : '서비스') + ' 하나 놓고 찍으면 충분해요.', note: svcNote(sel, m, prof) });
      var dl = sel.filter(function (o) { return !/해당 없음/.test(o.deliv); });
      if (dl.length) add({ id: 'svc-deliv', kind: '배달앱 공지', ch: '배달앱 가게 공지', title: '배달앱 가게 공지 바꾸기', when: '월요일 (1분)',
        why: '배달 손님은 가게 공지를 보고 주문해요. 서비스가 끝나면 공지도 내려 주세요.',
        copy: '[이번 주 서비스] ' + dl.map(function (o) { return o.coupon ? '배달 주문에 재방문 쿠폰 동봉' : o.deliv + (o.item ? '에 ' + o.item.name : ': ' + o.title); }).join(' / ') + '. 준비한 양이 떨어지면 끝나요.' });
      var hall = sel.filter(function (o) { return !o.delivOnly; });
      if (hall.length) add({ id: 'svc-sign', kind: '매장 안내문', ch: '계산대·벽', title: '매장 안내문 한 장 붙이기', when: '월요일 개점 전',
        why: '홀 손님이 주문할 때 보게 합니다. 아래 문구를 크게 출력해 붙이세요.' + (sel.some(function (o) { return o.coupon; }) ? ' 쿠폰은 명함 크기로 뽑아 계산할 때 드리세요.' : ''),
        copy: hall.map(function (o) { return '이번 주 ' + o.title.replace(' — ', ' · ') + (o.first ? ' (하루 ' + o.perDay + '분)' : ''); }).join('\n') + '\n(준비한 양 소진 시 끝)' });
    } else {
      add({ id: 'menu', kind: '게시글', ch: '인스타그램', title: '이번 주 대표 메뉴 한 장', when: '화요일 오전 (장사 시작 전)',
        why: '고른 서비스가 없어요. 서비스 없이 가는 주에도 꾸준히 보이는 것은 챙깁니다.', note: '오늘도 ' + prof.hero + ' 준비했습니다.\n' + dong + ' ' + store + ', ' + prof.open + '.' });
    }
    add({ id: 'blog', kind: '게시글', ch: '네이버 블로그', title: '「' + dong + ' ' + prof.kw + '」' + W.ro(prof.kw) + ' 찾는 손님용 블로그 글' + (s1 ? ' (서비스 소식 포함)' : ''), when: '수요일',
      why: area ? (area.same ? dong + '에는 ' + area.sameName + ' 가게가 ' + area.same + '곳 있어요. ' : dong + '은 점포가 ' + area.stores.toLocaleString('ko-KR') + '곳으로 광주 ' + area.storesRank + '위예요. ') + '검색했을 때 우리 가게가 보여야 합니다.' : '동네 이름으로 검색하는 손님에게 보이게 합니다.',
      note: dong + ' ' + store + ' 메뉴와 영업시간을 정리했습니다.\n' + prof.menu + '.' + (s1 ? '\n이번 주 서비스: ' + sel.map(function (o) { return o.title; }).join(', ') + '.' : '') });
    if (area && area.young > W.YOUNG_GJ) add({ id: 'reels', kind: '릴스', ch: '인스타그램 릴스', title: s1 && s1.item ? '릴스 1개: ' + prof.hero + ' 옆에 「서비스 ' + s1.item.name + '」 놓는 장면' : '릴스 1개: 「오늘은 ' + prof.hero + '」 형식',
      when: '목요일 찍고 금요일 오전 올리기', locked: !ctx.paid,
      why: dong + '을 지나가는 사람은 20~30대가 ' + area.young + '%로 광주(' + W.YOUNG_GJ + '%)보다 많아요. 릴스는 10~30대 이용이 많습니다(컨슈머인사이트).' });
    return acts;
  };

  window.WEEKLY = W;
})();

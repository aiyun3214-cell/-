/* 「이번 주 서비스」 시뮬레이션용 가상 가게 4곳 (업종별)
 * 매출·손님·배달 주문·재고·재료 원가·고정비·메모는 모두 지어낸 값이다.
 * 매출 크기만 농식품부 2025년 외식업체 경영실태조사(2024년 실적)의 업종별 연매출 ÷ 52 근처로 잡았다.
 *   한식 음식점 2억 9,106만 원(주 약 560만) · 비알코올 음료점 1억 9,033만 원(주 약 366만)
 *   제과점 2억 5,843만 원(주 약 497만) · 주점 2억 199만 원(주 약 388만)
 * 손님 수는 업종별 객단가(같은 조사, KOSIS DT_114054_022) 근처가 되게, 고정비(임대료·인건비 등)는 평소 주 순이익이
 * 업종별 영업이익률(KOSIS DT_114054_028: 일반음식점 8.8 · 음료점 9.1 · 기타 음식점 8.9 · 주점 7.7%)이 되게 잡은 가정값이다.
 * pick = 그 주에 사장님이 고른 시안 id, served = 일요일에 적은 나간 서비스 개수. */
(function () {
  function mk(items) {
    return function (base, over) {
      var o = {}; items.forEach(function (it, i) { var v = (over && over[it.id]) || base[i]; o[it.id] = { left: v[0], days: v[1] }; }); return o;
    };
  }

  /* ---------- 1. 청년국밥: 백반/한정식 ---------- */
  var I1 = [
    { id: 'sundae', name: '순대', cost: 1200, weekUse: 70 },
    { id: 'meori', name: '머리고기', cost: 1500, weekUse: 55 },
    { id: 'suyuk', name: '수육 맛보기', cost: 2000, weekUse: 40 },
    { id: 'egg', name: '계란후라이', cost: 300, weekUse: 60 },
    { id: 'drink', name: '캔음료', cost: 700, weekUse: 25 },
    { id: 'rice', name: '공깃밥', cost: 350, weekUse: 120, gift: false }
  ];
  var v1 = mk(I1), B1 = [[70, 6], [55, 6], [27, 4], [60, 10], [25, 180], [120, 30]];
  var P1 = {
    id: 'gukbap', label: '국밥집', persona: { name: '사장님', store: '청년국밥', gu: '동구', dong: '충장동', industry: '백반/한정식' },
    chips: ['50대 · 국밥·백반 20년차', '광주 동구 충장동', '홀 + 배달앱', '주 6일 영업'], fixedWeek: 2400000, ITEMS: I1,
    WEEKS: [
      { start: '2026-10-05', sales: 4780000, customers: 312, delivery: 41, days: 6, posts: 0, reels: 0, flags: {}, inv: v1(B1, { sundae: [40, 5], meori: [44, 3], suyuk: [20, 3] }), pick: [], served: 0, wasted: '머리고기 10개쯤', memo: '가입한 주. 머리고기 선착순 시안이 나왔지만 반신반의해서 아무것도 안 골랐다. 주말에 머리고기 10개쯤 버림.' },
      { start: '2026-10-12', sales: 4650000, customers: 303, delivery: 44, days: 6, posts: 2, reels: 0, flags: {}, inv: v1(B1, { meori: [60, 3], suyuk: [20, 3] }), pick: ['waste:meori'], served: 30, wasted: '거의 없음', memo: '버려질 머리고기만 2인 이상 테이블에. 계산대에 안내문 붙이고 인스타에 올렸다. 「서비스 있어요?」 묻는 손님이 생김(측정 아님).' },
      { start: '2026-10-19', sales: 4310000, customers: 279, delivery: 47, days: 6, posts: 1, reels: 0, flags: { rain: true }, inv: v1(B1, { sundae: [78, 3], meori: [30, 4], suyuk: [20, 3] }), pick: ['waste:sundae', 'deliv'], served: 58, wasted: '순대 5개', memo: '비 온 날이 사흘. 남는 순대는 2인 이상 테이블에, 배달 2만 원 이상에는 계란후라이(추가 6,300원)를 같이 골랐다.' },
      { start: '2026-10-26', sales: 5020000, customers: 317, delivery: 52, days: 6, posts: 2, reels: 1, flags: {}, inv: v1(B1, { drink: [90, 180] }), pick: ['newbie', 'revisit'], served: 24, wasted: '없음', memo: '지난주가 예상보다 낮아 돈 드는 시안 두 개를 골랐다. 「인스타 보고 왔어요」 계란후라이 + 다음 주 재방문 쿠폰, 합계 23,400원으로 손해 한도 안. 인스타 보고 왔다는 손님 24명.' },
      { start: '2026-11-02', sales: 4170000, customers: 264, delivery: 40, days: 5, posts: 2, reels: 0, flags: { holiday: true }, inv: v1(B1, { sundae: [58, 5], meori: [70, 2], suyuk: [33, 5], egg: [50, 10], drink: [40, 180], rice: [100, 30] }), pick: ['waste:meori'], served: 46, wasted: '없음', memo: '김장 때문에 목요일 휴무. 쉬는 날이 있어 이번 주 예상 순이익이 적자로 나와, 돈 드는 시안은 「권하지 않음」. 버려질 머리고기는 모든 손님께 한 점씩. 지난주 쿠폰 들고 온 손님 9명.' },
      { start: '2026-11-09', sales: 5640000, customers: 346, delivery: 49, days: 6, posts: 2, reels: 1, flags: { group: true }, inv: v1(B1, { sundae: [120, 4] }), pick: ['waste:sundae', 'special'], served: 120, wasted: '없음', memo: '토요일 계모임 단체 예약(약 60만 원). 남는 순대는 2인 이상 테이블에, 점심엔 계란후라이 무료 추가(최대 27,300원)도 같이.' },
      { start: '2026-11-16', sales: 4610000, customers: 313, delivery: 45, days: 6, posts: 0, reels: 0, flags: {}, inv: v1(B1), pick: [], served: 0, wasted: '없음', memo: '버려질 재고가 없어 서비스 없이 감. 김치 담그느라 홍보도 못 했다. 손님은 비슷한데 한 명이 쓰는 돈이 줄었다.' },
      { start: '2026-11-23', sales: 5060000, customers: 325, delivery: 50, days: 6, posts: 2, reels: 1, flags: {}, inv: v1(B1, { sundae: [95, 4] }), pick: ['waste:sundae', 'pair'], served: 95, wasted: '없음', memo: '1명이 쓰는 돈이 줄어서 남는 순대(2인 이상 테이블)에 「둘이 오면 계란후라이」(최대 16,800원)를 더했다. 「둘이 왔어요」 하는 손님이 몇 있었다(측정 아님).' }
    ],
    THIS_WEEK: { start: '2026-11-30', days: 6, holiday: false, inv: v1(B1, { sundae: [50, 5], meori: [62, 3], suyuk: [20, 2], egg: [80, 6], drink: [28, 180] }) }
  };

  /* ---------- 2. 볕드는 커피: 카페 ---------- */
  var I2 = [
    { id: 'madel', name: '마들렌', cost: 800, weekUse: 90 },
    { id: 'cookie', name: '쿠키', cost: 700, weekUse: 70 },
    { id: 'cheong', name: '수제 청 샷', cost: 900, weekUse: 60 },
    { id: 'milk', name: '라테 한 잔', cost: 450, weekUse: 250, gift: false },
    { id: 'cake', name: '조각 케이크', cost: 2500, weekUse: 30 },
    { id: 'bean', name: '원두(1샷)', cost: 250, weekUse: 600, gift: false }
  ];
  var v2 = mk(I2), B2 = [[45, 3], [58, 5], [60, 10], [170, 4], [10, 2], [600, 60]];
  var P2 = {
    id: 'cafe', label: '카페', persona: { name: '사장님', store: '볕드는 커피', gu: '동구', dong: '동명동', industry: '카페' },
    chips: ['30대 · 카페 4년차', '광주 동구 동명동', '홀·포장 + 배달 조금', '주 6일 영업'], fixedWeek: 1840000, ITEMS: I2,
    WEEKS: [
      { start: '2026-10-05', sales: 3700000, customers: 631, delivery: 24, days: 6, posts: 1, reels: 0, flags: {}, inv: v2(B2, { madel: [80, 3] }), pick: ['waste:madel'], served: 32, wasted: '마들렌 3개', memo: '가입한 주. 사흘 안에 못 팔 마들렌을 하루 선착순으로. 「오늘 서비스 끝났어요?」 묻는 손님이 있었다.' },
      { start: '2026-10-12', sales: 3520000, customers: 601, delivery: 26, days: 6, posts: 2, reels: 0, flags: {}, inv: v2(B2, { cake: [22, 2] }), pick: ['wasteslow:cake'], served: 12, wasted: '없음', memo: '조각 케이크가 남아 손님 적은 오후 4~6시에만 줬다. 그 시간에 자리 잡는 손님이 조금 는 느낌(측정 아님).' },
      { start: '2026-10-19', sales: 3150000, customers: 544, delivery: 34, days: 6, posts: 1, reels: 0, flags: { rain: true }, inv: v2(B2), pick: [], served: 0, wasted: '없음', memo: '비 오고 쌀쌀해서 손님이 줄었다. 버릴 재료가 없어 서비스 없이 감.' },
      { start: '2026-10-26', sales: 3580000, customers: 605, delivery: 28, days: 6, posts: 2, reels: 1, flags: {}, inv: v2(B2, { cheong: [120, 10] }), pick: ['deliv'], served: 14, wasted: '없음', memo: '지난주가 예상보다 낮았다. 카페는 1명이 남기는 돈이 작아서 손해 한도가 2만 7천 원 정도. 가장 싼 「배달 2만 원 이상이면 쿠키」(최대 9,800원)만 골랐다.' },
      { start: '2026-11-02', sales: 3820000, customers: 651, delivery: 27, days: 6, posts: 2, reels: 0, flags: {}, inv: v2(B2, { milk: [230, 4] }), pick: ['wasteslow:milk'], served: 50, wasted: '우유 1팩', memo: '우유가 넉넉히 들어와 오후 4~6시 손님께 라테 한 잔. 라테 대신 아메리카노 시키던 손님이 「라테도 되네요」.' },
      { start: '2026-11-09', sales: 4350000, customers: 696, delivery: 25, days: 6, posts: 2, reels: 1, flags: { event: true }, inv: v2(B2), pick: [], served: 0, wasted: '없음', memo: '동명동 행사가 있어 주말 손님이 많았다. 서비스 없이 감(행사 주는 예상 계산에서 뺌).' },
      { start: '2026-11-16', sales: 3380000, customers: 588, delivery: 31, days: 6, posts: 1, reels: 0, flags: {}, inv: v2(B2), pick: ['revisit'], served: 48, wasted: '없음', memo: '「한도 넘음」 표시가 떴지만 단골을 만들고 싶어 재방문 쿠폰을 골랐다. 최대 33,600원은 쿠폰이 다 돌아왔을 때 값.' },
      { start: '2026-11-23', sales: 3640000, customers: 615, delivery: 29, days: 6, posts: 2, reels: 1, flags: {}, inv: v2(B2, { cookie: [110, 5] }), pick: ['waste:cookie'], served: 48, wasted: '쿠키 3개', memo: '지난주 쿠폰 들고 온 손님 11명. 이번 주는 쿠폰 비용이 나가는 주라 남는 쿠키만 하루 선착순으로 줬다.' }
    ],
    THIS_WEEK: { start: '2026-11-30', days: 6, holiday: false, inv: v2(B2, { madel: [85, 3], cheong: [110, 10] }) }
  };

  /* ---------- 3. 첨단 아침빵: 빵집 ---------- */
  var I3 = [
    { id: 'rusk', name: '러스크(남은 빵)', cost: 400, weekUse: 20 },
    { id: 'milk', name: '우유 200ml', cost: 500, weekUse: 60 },
    { id: 'cream', name: '생크림(빵 1개분)', cost: 300, weekUse: 100, gift: false },
    { id: 'cookie', name: '쿠키 봉지', cost: 700, weekUse: 50 },
    { id: 'jam', name: '수제 잼 작은 병', cost: 1500, weekUse: 10 },
    { id: 'half', name: '식빵 반 덩이', cost: 1100, weekUse: 80 }
  ];
  var v3 = mk(I3), B3 = [[17, 5], [60, 7], [67, 4], [50, 14], [10, 20], [40, 3]];
  var P3 = {
    id: 'bakery', label: '빵집', persona: { name: '사장님', store: '첨단 아침빵', gu: '광산구', dong: '첨단2동', industry: '빵/도넛' },
    chips: ['40대 부부 · 빵집 7년차', '광주 광산구 첨단2동', '매장 + 배달 조금', '주 6일 영업'], fixedWeek: 2400000, ITEMS: I3,
    WEEKS: [
      { start: '2026-10-05', sales: 4950000, customers: 603, delivery: 18, days: 6, posts: 1, reels: 0, flags: {}, inv: v3(B3, { half: [70, 3] }), pick: ['waste:half'], served: 30, wasted: '없음', memo: '가입한 주. 사흘 안에 못 팔 식빵 반 덩이를 하루 선착순으로. 아침 일찍 동났다.' },
      { start: '2026-10-12', sales: 5080000, customers: 614, delivery: 20, days: 6, posts: 2, reels: 0, flags: {}, inv: v3(B3), pick: [], served: 0, wasted: '식빵 몇 개', memo: '버려질 재료가 없어 서비스 없이 감.' },
      { start: '2026-10-19', sales: 4620000, customers: 574, delivery: 16, days: 6, posts: 1, reels: 0, flags: {}, inv: v3(B3, { rusk: [45, 5] }), pick: ['waste:rusk'], served: 28, wasted: '없음', memo: '남은 빵으로 만든 러스크를 하루 선착순으로. 원래 버리던 빵이었다.' },
      { start: '2026-10-26', sales: 4980000, customers: 607, delivery: 19, days: 6, posts: 2, reels: 0, flags: {}, inv: v3(B3, { cream: [110, 4] }), pick: ['waste:cream', 'slow'], served: 96, wasted: '없음', memo: '지난주가 예상보다 낮았다. 남는 생크림은 선착순으로, 오후 2~4시 빵 400원 할인(최대 28,800원)도 같이. 오후 손님이 눈에 띄게 늘지는 않았다.' },
      { start: '2026-11-02', sales: 4500000, customers: 558, delivery: 22, days: 6, posts: 1, reels: 0, flags: { rain: true }, inv: v3(B3), pick: [], served: 0, wasted: '없음', memo: '비 온 날이 많아 손님이 줄었다. 버릴 재료가 없어 서비스 없이 감.' },
      { start: '2026-11-09', sales: 5150000, customers: 625, delivery: 20, days: 6, posts: 2, reels: 1, flags: {}, inv: v3(B3, { cookie: [90, 14] }), pick: ['extra:cookie'], served: 40, wasted: '없음', memo: '지난주가 예상보다 낮아서 넉넉히 사 둔 쿠키 봉지를 2인 이상 손님께(최대 28,000원, 한도 안).' },
      { start: '2026-11-16', sales: 5620000, customers: 627, delivery: 21, days: 6, posts: 1, reels: 0, flags: { group: true }, inv: v3(B3), pick: [], served: 0, wasted: '없음', memo: '근처 학교 행사로 단체 주문이 들어온 주(예상 계산에서 뺌). 서비스 없이 감.' },
      { start: '2026-11-23', sales: 4860000, customers: 589, delivery: 19, days: 6, posts: 2, reels: 0, flags: {}, inv: v3(B3, { half: [75, 3] }), pick: ['waste:half', 'newbie'], served: 56, wasted: '없음', memo: '남는 식빵은 선착순으로, 「인스타 보고 왔어요」 손님께는 러스크. 인스타 보고 왔다는 손님 21명.' }
    ],
    THIS_WEEK: { start: '2026-11-30', days: 6, holiday: false, inv: v3(B3, { rusk: [50, 5], milk: [85, 7] }) }
  };

  /* ---------- 4. 상무 골목포차: 요리 주점 ---------- */
  var I4 = [
    { id: 'eggroll', name: '계란말이', cost: 1500, weekUse: 40 },
    { id: 'fishcake', name: '어묵탕 1인분', cost: 1200, weekUse: 50 },
    { id: 'squid', name: '오징어 튀김', cost: 1800, weekUse: 30 },
    { id: 'corn', name: '콘치즈', cost: 900, weekUse: 25 },
    { id: 'beer', name: '생맥주 500cc', cost: 900, weekUse: 150 },
    { id: 'fruit', name: '과일 한 접시', cost: 2500, weekUse: 20 }
  ];
  var v4 = mk(I4), B4 = [[20, 3], [42, 5], [15, 3], [25, 10], [150, 10], [14, 4]];
  var P4 = {
    id: 'pub', label: '포차', persona: { name: '사장님', store: '상무 골목포차', gu: '서구', dong: '치평동', industry: '요리 주점' },
    chips: ['40대 · 포차 10년차', '광주 서구 치평동', '홀 위주 + 배달 조금', '주 6일 저녁 영업'], fixedWeek: 1970000, ITEMS: I4,
    WEEKS: [
      { start: '2026-10-05', sales: 3900000, customers: 167, delivery: 14, days: 6, posts: 1, reels: 0, flags: {}, inv: v4(B4, { fruit: [30, 4] }), pick: ['waste:fruit'], served: 16, wasted: '없음', memo: '가입한 주. 나흘 안에 못 쓸 과일을 하루 선착순 서비스로. 과일 접시 받은 테이블이 한 병 더 시키는 일이 있었다(측정 아님).' },
      { start: '2026-10-12', sales: 3620000, customers: 156, delivery: 16, days: 6, posts: 1, reels: 0, flags: {}, inv: v4(B4), pick: ['special'], served: 15, wasted: '없음', memo: '7시 전에 들어오면 생맥주 첫 잔(최대 13,500원). 원래 7시 넘어 차던 자리가 6시쯤부터 찼다.' },
      { start: '2026-10-19', sales: 4480000, customers: 184, delivery: 12, days: 6, posts: 1, reels: 0, flags: { group: true }, inv: v4(B4), pick: [], served: 0, wasted: '없음', memo: '회식 단체 예약이 두 건(예상 계산에서 뺌). 서비스 없이 감.' },
      { start: '2026-10-26', sales: 3350000, customers: 145, delivery: 17, days: 6, posts: 2, reels: 0, flags: {}, inv: v4(B4, { squid: [32, 3] }), pick: ['wasteslow:squid'], served: 17, wasted: '오징어 3개', memo: '남는 오징어 튀김을 저녁 5~7시 손님께만. 바쁜 시간에 주면 주방이 밀려서 이른 시간으로 골랐다.' },
      { start: '2026-11-02', sales: 3700000, customers: 159, delivery: 15, days: 6, posts: 2, reels: 1, flags: {}, inv: v4(B4), pick: ['special', 'deliv'], served: 20, wasted: '없음', memo: '지난주가 예상보다 낮았다. 생맥주 첫 잔(최대 12,600원)과 배달 2만 원 이상 콘치즈(최대 7,200원)를 같이 골라 합계 19,800원, 한도 안.' },
      { start: '2026-11-09', sales: 3950000, customers: 169, delivery: 14, days: 6, posts: 2, reels: 0, flags: {}, inv: v4(B4, { eggroll: [40, 3] }), pick: ['waste:eggroll'], served: 20, wasted: '없음', memo: '계란이 많이 남아 계란말이를 2인 이상 테이블 서비스로.' },
      { start: '2026-11-16', sales: 3480000, customers: 150, delivery: 18, days: 6, posts: 1, reels: 0, flags: { rain: true }, inv: v4(B4), pick: [], served: 0, wasted: '없음', memo: '비 온 날이 많아 손님이 줄었다. 버릴 재료가 없어 서비스 없이 감.' },
      { start: '2026-11-23', sales: 3860000, customers: 164, delivery: 16, days: 6, posts: 2, reels: 1, flags: {}, inv: v4(B4, { corn: [60, 10] }), pick: ['deliv'], served: 7, wasted: '없음', memo: '지난주가 예상보다 낮았다. 「둘이 오면 생맥주」는 한도를 넘어서, 배달 덤만 다시 골랐다.' }
    ],
    THIS_WEEK: { start: '2026-11-30', days: 6, holiday: false, inv: v4(B4, { fishcake: [80, 5], beer: [220, 10] }) }
  };

  var PERSONAS = [P1, P2, P3, P4];
  /* 예전 이름(내 가게 탭의 「예시 기록 넣기」)은 국밥집을 가리킨다 */
  window.WEEKLY_SIM = { PERSONAS: PERSONAS, ITEMS: P1.ITEMS, WEEKS: P1.WEEKS, THIS_WEEK: P1.THIS_WEEK, PERSONA: P1.persona };
})();

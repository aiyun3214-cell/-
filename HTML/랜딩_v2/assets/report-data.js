/* 상권 보고서 데이터 읽기
 * Supabase 함수 landing_report(구 코드)를 REST로 부릅니다(라이브러리 없이 fetch).
 * 설정이 비었거나 실패하면 DEMO(동구 예시, 상가(상권)정보 2026-09)를 돌려줍니다.
 * 돌려주는 모양은 함수 결과(JSON)와 같습니다.
 */
(function () {
  var GU = [['12210', '동구'], ['12240', '서구'], ['12270', '남구'], ['12300', '북구'], ['12330', '광산구']];

  function comp(name, city, gus, n, p90, lq) {
    var g = {}; GU.forEach(function (x, i) { g[x[0]] = gus[i]; });
    return { name: name, city: { median: city, n_stores: n, p90: p90 }, gus: g, lq: lq };
  }
  function lqOnly(name, lq) { return { name: name, city: null, gus: null, lq: lq }; }

  var DEMO = {
    source: 'demo', gu_code: '12210', gu_name: '동구', base_month: '2026-09', city_total: 76445,
    total: 9490, n_dong: 13,
    large: [['소매', 2880], ['음식', 2671], ['과학·기술', 1305], ['수리·개인', 884], ['교육', 424], ['부동산', 375], ['시설관리·임대', 360], ['예술·스포츠', 310], ['숙박', 173], ['보건의료', 108]]
      .map(function (r) { return { name: r[0], n: r[1] }; }),
    food_mid: [['한식', 1033], ['비알코올', 572], ['기타 간이', 445], ['주점', 303], ['서양식', 119], ['일식', 96], ['중식', 71], ['동남아시아', 16], ['구내식당·뷔페', 16]]
      .map(function (r) { return { name: r[0], n: r[1] }; }),
    comp: [
      comp('카페', 12, [28, 12, 11, 11, 11], 3442, 33, 1.34),
      comp('백반/한정식', 22, [37, 20, 21, 19, 20], 4561, 48, 1.14),
      lqOnly('김밥/만두/분식', 0.95),
      comp('빵/도넛', 4, [5, 3, 4, 3, 4], 819, 10, 0.95),
      comp('요리 주점', 12, [15, 11, 10, 14, 12], 1646, 37, 0.87),
      lqOnly('편의점', 0.83), lqOnly('돼지고기 구이/찜', 0.77), lqOnly('미용실', 0.72), lqOnly('요가/필라테스 학원', 0.71),
      lqOnly('헬스장', 0.68), lqOnly('피부 관리실', 0.64), lqOnly('치킨', 0.59), lqOnly('입시·교과학원', 0.56), lqOnly('네일숍', 0.53)
    ],
    top_dong: { name: '충장동', n: 3388, food: 826, cafe: 160, entropy: 3.29 },
    hotspots: [
      { kind: 'all', lat: 35.1466, lon: 126.9173, n: 322, food: 89, top_subs: [{ name: '여성 의류', n: 25 }, { name: '기타 의류', n: 24 }, { name: '카페', n: 20 }] },
      { kind: 'all', lat: 35.1489, lon: 126.9200, n: 316, food: 37, top_subs: [{ name: '기타 의류', n: 69 }, { name: '여성 의류', n: 29 }, { name: '신발', n: 16 }] },
      { kind: 'all', lat: 35.1489, lon: 126.9145, n: 306, food: 49, top_subs: [{ name: '기타 의류', n: 47 }, { name: '시계/귀금속', n: 43 }, { name: '여성 의류', n: 28 }] },
      { kind: 'all', lat: 35.1466, lon: 126.9145, n: 302, food: 50, top_subs: [{ name: '여성 의류', n: 51 }, { name: '기타 의류', n: 49 }, { name: '남성 의류', n: 22 }] },
      { kind: 'food', lat: 35.1489, lon: 126.9228, n: 192, food: 115, dong: '충장동', top_subs: [{ name: '백반/한정식', n: 29 }, { name: '카페', n: 14 }, { name: '사진촬영업', n: 13 }] }
    ]
  };
  DEMO.hotspots.forEach(function (h) { h.dong = h.dong || '충장동'; });

  function configured() {
    var c = window.SSG_SUPABASE || {};
    return !!(c.url && c.anonKey);
  }

  function headers(key) {   // 새 publishable 키(sb_publishable_)는 apikey만, 예전 anon 키(JWT)는 Authorization도 함께 보낸다
    var h = { apikey: key, 'Content-Type': 'application/json' };
    if (key.split('.').length === 3) h.Authorization = 'Bearer ' + key;
    return h;
  }

  function load(gu) {
    if (!configured()) return Promise.resolve(DEMO);
    var c = window.SSG_SUPABASE;
    return fetch(c.url.replace(/\/+$/, '') + '/rest/v1/rpc/landing_report', {
      method: 'POST',
      headers: headers(c.anonKey),
      body: JSON.stringify({ p_gu: gu || '12210' })
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).then(function (d) {
      if (!d || !d.total) throw new Error('빈 결과');
      d.source = 'db';
      return d;
    }).catch(function (err) {
      console.warn('[상권 보고서] Supabase에서 읽지 못해 예시 숫자를 보여 줍니다:', err);
      var x = JSON.parse(JSON.stringify(DEMO)); x.source = 'demo-fallback'; return x;
    });
  }

  window.SSG_REPORT = { GU: GU, DEMO: DEMO, configured: configured, load: load };
})();

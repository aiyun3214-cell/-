/* n8n 자동화 결과 읽기
 * n8n 워크플로가 Supabase 표에 저장한 결과를, 공개용 함수(RPC)로 읽어 옵니다(라이브러리 없이 fetch).
 *   - landing_dong_reports(p_gu, p_sub): '상권분석보고서 자동 생성'이 만든 동별 보고서 + AI 해설
 *   - landing_video_trends():            '쇼츠·릴스 트렌드 수집'이 만든 트렌드 분석 + 영상 목록
 * 함수 SQL: DB/supabase/migrations/20261214_b_landing_n8n_rpc.sql
 * 키 설정은 supabase-config.js 를 같이 씁니다. 설정이 없거나 실패하면 null 을 돌려주고, 화면은 그 칸을 숨기거나 안내만 보여 줍니다.
 */
(function () {
  function configured() {
    var c = window.SSG_SUPABASE || {};
    return !!(c.url && c.anonKey);
  }

  function rpc(name, body) {
    if (!configured()) return Promise.resolve(null);
    var c = window.SSG_SUPABASE, h = { apikey: c.anonKey, 'Content-Type': 'application/json' };
    if (c.anonKey.split('.').length === 3) h.Authorization = 'Bearer ' + c.anonKey;   // 예전 anon 키(JWT)
    return fetch(c.url.replace(/\/+$/, '') + '/rest/v1/rpc/' + name, {
      method: 'POST', headers: h, body: JSON.stringify(body || {})
    }).then(function (r) {
      if (!r.ok) throw new Error('HTTP ' + r.status);
      return r.json();
    }).catch(function (err) {
      console.warn('[n8n 결과] ' + name + ' 을(를) 읽지 못했습니다:', err);
      return null;
    });
  }

  function esc(s) {
    return String(s == null ? '' : s).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  }

  /* 보고서용 작은 마크다운 → HTML (제목·목록·표·인용·굵게만). 먼저 모두 이스케이프하므로 글 안의 태그는 그대로 글자로 보입니다. */
  function md(text) {
    var lines = String(text || '').replace(/\r/g, '').split('\n'), out = [], list = false, table = null;
    function inline(s) { return esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>'); }
    function closeList() { if (list) { out.push('</ul>'); list = false; } }
    function closeTable() {
      if (!table) return;
      var head = table[0], body = table.slice(1).filter(function (r) { return !r.every(function (c) { return /^:?-{3,}:?$/.test(c); }); });
      out.push('<table><thead><tr>' + head.map(function (c) { return '<th>' + inline(c) + '</th>'; }).join('') + '</tr></thead><tbody>' +
        body.map(function (r) { return '<tr>' + r.map(function (c) { return '<td>' + inline(c) + '</td>'; }).join('') + '</tr>'; }).join('') + '</tbody></table>');
      table = null;
    }
    lines.forEach(function (ln) {
      var t = ln.trim(), m;
      if (/^\|.*\|$/.test(t)) { closeList(); (table = table || []).push(t.slice(1, -1).split('|').map(function (c) { return c.trim(); })); return; }
      closeTable();
      if (!t) { closeList(); return; }
      if ((m = t.match(/^(#{1,4})\s+(.*)$/))) { closeList(); var lv = Math.min(m[1].length + 2, 6); out.push('<h' + lv + '>' + inline(m[2]) + '</h' + lv + '>'); return; }
      if ((m = t.match(/^[-*]\s+(.*)$/))) { if (!list) { out.push('<ul>'); list = true; } out.push('<li>' + inline(m[1]) + '</li>'); return; }
      closeList();
      if ((m = t.match(/^>\s?(.*)$/))) { out.push('<blockquote>' + inline(m[1]) + '</blockquote>'); return; }
      out.push('<p>' + inline(t) + '</p>');
    });
    closeList(); closeTable();
    return out.join('');
  }

  window.SSG_N8N = {
    configured: configured,
    dongReports: function (gu, sub) { return rpc('landing_dong_reports', { p_gu: gu, p_sub: sub }); },
    videoTrends: function () { return rpc('landing_video_trends', {}); },
    md: md
  };
})();

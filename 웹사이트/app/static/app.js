// 업종 대분류 -> 중분류 -> 소분류 선택 연동
(function () {
  var dataEl = document.getElementById('cat-data');
  if (!dataEl) return;
  var cat = JSON.parse(dataEl.textContent);
  var large = document.getElementById('sel-large');
  var mid = document.getElementById('sel-mid');
  var sub = document.getElementById('sel-sub');

  function fill(select, items) {
    select.innerHTML = '';
    var first = document.createElement('option');
    first.value = '';
    first.textContent = '전체';
    select.appendChild(first);
    items.forEach(function (it) {
      var o = document.createElement('option');
      o.value = it.code;
      o.textContent = it.name + (it.analyzable ? ' *' : '');
      select.appendChild(o);
    });
  }
  large.addEventListener('change', function () {
    fill(mid, cat.mid.filter(function (x) { return x.large === large.value; }));
    fill(sub, []);
  });
  mid.addEventListener('change', function () {
    fill(sub, cat.sub.filter(function (x) { return x.mid === mid.value; }));
  });
})();

// 구 -> 행정동 선택 연동 (data-dong-for="구 select의 name")
(function () {
  var dataEl = document.getElementById('dong-data');
  if (!dataEl) return;
  var dongs = JSON.parse(dataEl.textContent);
  document.querySelectorAll('select[data-dong-for]').forEach(function (dong) {
    var gu = dong.form.elements[dong.getAttribute('data-dong-for')];
    function fill() {
      var keep = dong.value || dong.getAttribute('data-selected');
      dong.innerHTML = '';
      var first = document.createElement('option');
      first.value = '';
      first.textContent = dong.required ? '동을 골라 주세요' : '구 전체';
      dong.appendChild(first);
      (dongs[gu.value] || []).forEach(function (it) {
        var o = document.createElement('option');
        o.value = it.code;
        o.textContent = it.name;
        if (it.code === keep) o.selected = true;
        dong.appendChild(o);
      });
    }
    gu.addEventListener('change', function () { dong.removeAttribute('data-selected'); dong.value = ''; fill(); });
    fill();
  });
})();

// 연락처 입력칸: 숫자만 쳐도 010-1234-5678 모양으로 하이픈을 넣어 보여 준다(서버에는 숫자만 저장된다)
(function () {
  function format(v) {
    var d = String(v).replace(/\D/g, '').slice(0, 11);
    var a = d.indexOf('02') === 0 ? 2 : 3;            // 서울(02)만 지역번호가 두 자리
    if (d.length <= a) return d;
    var head = d.slice(0, a), rest = d.slice(a);
    if (rest.length <= 3) return head + '-' + rest;
    var mid = rest.length === 8 ? 4 : 3;              // 가운데 자리는 3자리로 치다가 8자리가 되면 4자리
    if (rest.length <= mid) return head + '-' + rest;
    return head + '-' + rest.slice(0, mid) + '-' + rest.slice(mid, mid + 4);
  }
  document.querySelectorAll('input[type="tel"][name="phone"]').forEach(function (el) {
    function apply() { var f = format(el.value); if (f !== el.value) el.value = f; }
    el.addEventListener('input', apply);
    apply();
  });
})();

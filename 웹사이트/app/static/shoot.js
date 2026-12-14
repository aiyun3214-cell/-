/* 폰 촬영 화면: 실루엣을 겹쳐 보여 주고, 원본(선 그림 없음)을 녹화해 PC로 올린다.
   흐름: 준비 목록 -> (컷마다) 가이드 영상 -> 촬영(직접 멈춤) -> 확인 -> 다음 컷 -> 마무리
   녹화 중에는 글이 바뀌지 않는다. 동작 순서는 찍기 전 가이드 영상에서 익힌다. */
(function () {
  'use strict';
  var SVGNS = 'http://www.w3.org/2000/svg';
  var COLORS = { person: '#7CF3FF', food: '#FFD400', hand: '#FF9F6B', prop: 'rgba(255,255,255,.75)' };
  var MIN_SEC = 3;   /* 이보다 짧으면 잘못 누른 것으로 본다 */
  var $ = function (id) { return document.getElementById(id); };
  var trendId = location.pathname.split('/').filter(Boolean).pop();
  var store = new URLSearchParams(location.search).get('store') || 'gukbap';
  var Q = 'store=' + encodeURIComponent(store);
  var session = new Date().toISOString().replace(/[-:T]/g, '').slice(0, 14) + '-' + Math.random().toString(36).slice(2, 6);

  var guide, common, overlay;
  var shotIndex = 0, takes = {}, reviewIndex = 0;
  var stream = null, facing = 'environment', countdownSec = 5;
  var recorder = null, state = 'idle', startedAt = 0, raf = 0, countTimer = 0, wakeLock = null;
  var brightness = [], lastSample = 0;

  /* ---------- 도우미 (글자는 textContent로만 넣는다) ---------- */
  function el(tag, attrs) {
    var e = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === 'text') e.textContent = attrs[k];
      else if (k === 'onclick') e.addEventListener('click', attrs[k]);
      else e.setAttribute(k, attrs[k]);
    });
    for (var i = 2; i < arguments.length; i++) add(e, arguments[i]);
    return e;
  }
  function add(p, c) {
    if (c == null) return;
    if (Array.isArray(c)) { c.forEach(function (x) { add(p, x); }); return; }
    p.appendChild(typeof c === 'string' ? document.createTextNode(c) : c);
  }
  function clear(n) { while (n.firstChild) n.removeChild(n.firstChild); }
  function show(name) {
    ['intro', 'preview', 'cam', 'review', 'done'].forEach(function (n) { $(n).hidden = n !== name; });
    if (name !== 'preview') clear($('preview'));   /* 가이드 영상 소리를 끊는다 */
  }
  function shot() { return guide.shots[shotIndex]; }
  function ov() { return overlay.shots[shot().id]; }
  function takesOf(id) { return takes[id] || (takes[id] = []); }
  function moves(s) { return s.steps.filter(function (t) { return t.action.indexOf('기다리기') < 0; }); }

  /* ---------- 준비 화면 ---------- */
  function renderIntro() {
    var root = $('intro'); clear(root); show('intro');
    var boxes = [];
    function checks(items) {
      return items.map(function (t) {
        var c = el('input', { type: 'checkbox' }); boxes.push(c);
        return el('label', { 'class': 'chk' }, c, el('span', { text: t }));
      });
    }
    add(root, el('p', { 'class': 'dim' }, el('a', { href: '/guide/' + trendId + '?' + Q, text: '← 전체 가이드' })));
    add(root, el('h1', { text: guide.title }));
    add(root, el('p', { 'class': 'dim', text: common.store.name + ' · 촬영 ' + guide.shots.length + '가지 · 컷마다 가이드 영상을 먼저 봅니다' }));
    var past = null;
    try { past = localStorage.getItem(LAST); } catch (e) {}
    if (past) add(root, el('p', {}, el('button', { type: 'button', id: 'past', text: '지난 촬영 영상 보기', onclick: function () { renderPast(past); } })));
    add(root, el('div', { 'class': 'card' }, el('h2', { text: '먼저 지킬 세 가지' }), el('ul', {}, common.principles.map(function (p) { return el('li', { text: p.title }); }))));
    add(root, el('div', { 'class': 'card' }, el('h2', { text: '준비' }), checks(guide.prepare.concat(['소품: ' + guide.props.join(', '), '복장: ' + guide.wardrobe]))));
    add(root, el('div', { 'class': 'card' }, el('h2', { text: '휴대폰' }), checks(['방해 금지 모드 켜기', '렌즈를 마른 천으로 닦기', 'TV와 매장 음악 끄기', '녹화 중에는 안내를 소리 내어 읽거나 말하지 않기', '화면의 안내판·QR코드·다른 상표 치우기', '저장 공간과 배터리 확인', '삼각대 준비'])));
    var go = el('button', { 'class': 'primary', type: 'button', style: 'width:100%', onclick: function () { askSensors(); openShot(nextShot()); } });
    function sync() {
      var left = boxes.filter(function (b) { return !b.checked; }).length;
      go.disabled = left > 0;
      go.textContent = left ? '준비 항목 ' + left + '개 남음' : '촬영 시작';
    }
    boxes.forEach(function (b) { b.addEventListener('change', sync); });
    sync();
    add(root, go);
    add(root, el('div', { 'class': 'card', style: 'margin-top:12px' }, el('h2', { text: '촬영 순서' }),
      el('ul', {}, guide.shots.map(function (s, i) {
        return el('li', {}, '촬영 ' + (i + 1) + '. ' + s.title + (shotDone(s.id) ? ' ✓' : ''));
      }))));
  }
  function shotDone(id) { return takesOf(id).some(function (t) { return t.passed; }); }
  function nextShot() {
    for (var i = 0; i < guide.shots.length; i++) if (!shotDone(guide.shots[i].id)) return i;
    return 0;
  }

  /* ---------- 가이드 영상 (찍기 전에) ---------- */
  function openShot(i) { shotIndex = i; renderPreview(); }
  function renderPreview() {
    var root = $('preview'); clear(root); show('preview');
    var video = el('video', { src: '/api/trends/' + trendId + '/preview/' + shot().id + '.mp4?' + Q, controls: '', playsinline: '', preload: 'auto' });
    add(root, el('h1', { text: '촬영 ' + (shotIndex + 1) + '/' + guide.shots.length + ' 가이드 영상' }));
    add(root, el('p', { 'class': 'dim', text: shot().title + ' · 소리를 켜고 끝까지 보세요' }));
    add(root, video);
    video.addEventListener('error', function () {
      add(root, el('p', { 'class': 'warn', text: '가이드 영상을 불러오지 못했습니다. 아래 순서를 읽고 촬영하세요.' }));
    });
    add(root, el('div', { 'class': 'row', style: 'margin:12px 0' },
      el('button', { type: 'button', text: '처음부터 다시 보기', onclick: function () { video.currentTime = 0; video.play(); } }),
      el('button', { type: 'button', 'class': 'primary', text: '촬영하러 가기 →', onclick: function () { video.pause(); openCamera(); } })));
    add(root, el('div', { 'class': 'card' }, el('h2', { text: '동작 순서' }), el('ol', {}, moves(shot()).map(function (s) { return el('li', { text: s.action }); })),
      el('p', { 'class': 'dim', text: '소리: ' + shot().sound }), shot().caution ? el('p', { 'class': 'warn', text: '주의: ' + shot().caution }) : null));
    var p = video.play(); if (p) p.catch(function () {});
  }

  /* ---------- 카메라 ---------- */
  function openCamera() {
    state = 'idle'; show('cam');
    $('sheet').hidden = true; $('msg').hidden = true; $('count').hidden = true;
    $('rec').classList.remove('on');
    drawOverlay(); showIdleText();
    if (stream) { attach(); } else startCamera();
  }
  function heading() { return '촬영 ' + (shotIndex + 1) + '/' + guide.shots.length + ' · ' + shot().title; }
  function showIdleText() {
    $('title').textContent = heading();
    $('now').textContent = '선에 맞춰 자리를 잡으세요';
    $('next').textContent = ov().setup;
  }

  function startCamera() {
    stopCamera();
    if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia) {
      return message('이 주소에서는 카메라를 열 수 없습니다. PC 가이드 화면의 QR로 다시 접속해 주세요.');
    }
    var video = { facingMode: facing, width: { ideal: 3840 }, height: { ideal: 2160 }, frameRate: { ideal: 60 } };
    navigator.mediaDevices.getUserMedia({ video: video, audio: { echoCancellation: false, noiseSuppression: false, autoGainControl: true } })
      .then(function (s) { stream = s; attach(); keepAwake(); })
      .catch(function (e) { message('카메라를 열지 못했습니다. 브라우저의 카메라·마이크 허용을 확인해 주세요. (' + e.name + ')'); });
  }
  function attach() {
    var v = $('video');
    if (v.srcObject !== stream) v.srcObject = stream;
    v.play().catch(function () {});
    v.classList.toggle('mirror', facing === 'user');
    $('overlay').classList.toggle('mirror', facing === 'user');
    $('flip').textContent = facing === 'user' ? '후면' : '전면';
    layout();
  }
  function stopCamera() { if (stream) stream.getTracks().forEach(function (t) { t.stop(); }); stream = null; }
  function keepAwake() {
    if (navigator.wakeLock) navigator.wakeLock.request('screen').then(function (l) { wakeLock = l; }).catch(function () {});
  }
  function message(text) { var m = $('msg'); m.textContent = text; m.hidden = false; }

  /* 녹화되는 화면 안의 9:16 영역(편집에서 남는 부분)에 선 그림을 맞춘다 */
  function layout() {
    var v = $('video'), svg = $('overlay'), W = $('stage').clientWidth, H = $('stage').clientHeight;
    var vw = v.videoWidth || 1080, vh = v.videoHeight || 1920;
    var scale = Math.min(W / vw, H / vh), cw = vw * scale, ch = vh * scale;
    var w = Math.min(cw, ch * 9 / 16), h = w * 16 / 9;
    svg.style.left = (W - w) / 2 + 'px'; svg.style.top = (H - h) / 2 + 'px';
    svg.style.width = w + 'px'; svg.style.height = h + 'px';
    var landscape = window.innerWidth > window.innerHeight;
    if (landscape) message('휴대폰을 세로로 돌려 주세요.');
    else if (stream && v.videoWidth && v.videoWidth > v.videoHeight) message('카메라가 가로 영상으로 열렸습니다. 자동 회전을 켜고 휴대폰을 세워 다시 열어 주세요.');
    else $('msg').hidden = true;
  }

  function node(tag, attrs) {
    var e = document.createElementNS(SVGNS, tag);
    Object.keys(attrs).forEach(function (k) { e.setAttribute(k, attrs[k]); });
    return e;
  }
  /* 선 그림은 움직이지 않는다. 시점이 정해진 그림은 흐리게, 마지막 위치는 또렷하게 한꺼번에 보여 준다 */
  function drawOverlay() {
    var svg = $('overlay'); clear(svg);
    [250, 1500].forEach(function (y) {   /* 자막이 들어갈 위·아래 경계 */
      svg.appendChild(node('line', { x1: 0, y1: y, x2: 1080, y2: y, stroke: 'rgba(255,255,255,.28)', 'stroke-width': 2, 'stroke-dasharray': '18 18' }));
    });
    var shapes = ov().shapes;
    shapes.forEach(function (s, index) {
      var def = window.SSG_SHAPES[s.shape]; if (!def) return;
      var timed = s.from != null;
      var sameLater = shapes.slice(index + 1).some(function (x) { return x.shape === s.shape && x.from != null; });
      var sameEarlier = shapes.slice(0, index).some(function (x) { return x.shape === s.shape && x.from != null; });
      var opacity = !timed ? 1 : sameLater ? 0.4 : sameEarlier ? 1 : 0.6;
      var inner = node('svg', { x: s.x * 10.8, y: s.y * 19.2, width: s.w * 10.8, height: s.h * 19.2, viewBox: '0 0 ' + def.box[0] + ' ' + def.box[1], overflow: 'visible', opacity: opacity });
      def.d.forEach(function (d) {
        inner.appendChild(node('path', { d: d, stroke: 'rgba(0,0,0,.55)', 'stroke-width': 6, 'vector-effect': 'non-scaling-stroke' }));
        inner.appendChild(node('path', { d: d, stroke: COLORS[s.color] || '#fff', 'stroke-width': 3, 'vector-effect': 'non-scaling-stroke' }));
      });
      svg.appendChild(inner);
      if (s.label && !sameLater) {
        var cx = (s.x + s.w / 2) * 10.8, cy = s.labelAt === 'top' ? s.y * 19.2 + 30 : (s.y + s.h) * 19.2 - 6;
        var text = node('text', { x: cx, y: Math.min(cy, 1880), 'text-anchor': 'middle', 'font-size': 38, 'font-weight': 700, fill: COLORS[s.color] || '#fff', stroke: '#000', 'stroke-width': 6, 'paint-order': 'stroke' });
        text.textContent = s.label;
        if (facing === 'user') text.setAttribute('transform', 'translate(' + 2 * cx + ' 0) scale(-1 1)');   /* 거울 화면에서도 글자는 바로 */
        svg.appendChild(text);
      }
    });
  }

  /* ---------- 기울기 ---------- */
  function askSensors() {
    if (window.DeviceMotionEvent && typeof DeviceMotionEvent.requestPermission === 'function') DeviceMotionEvent.requestPermission().catch(function () {});
    window.addEventListener('devicemotion', onMotion);
    var d = document.documentElement;
    if (d.requestFullscreen) d.requestFullscreen().catch(function () {});
  }
  var lastTilt = 0;
  function onMotion(e) {
    var g = e.accelerationIncludingGravity;
    if (!g || g.x == null || Date.now() - lastTilt < 300 || $('cam').hidden) return;
    lastTilt = Date.now();
    var box = $('tilt'), want = ov().tilt;
    if (state === 'recording' || facing === 'user' || !want) { box.textContent = ''; box.className = ''; return; }
    var down = Math.atan2(g.z, g.y) * 180 / Math.PI;        /* 세우면 0, 바닥을 보면 90 */
    var roll = Math.atan2(g.x, g.y) * 180 / Math.PI;
    var flat = want.down > 60, near = Math.abs(down - want.down) <= want.tol;
    var ok = near && (flat ? Math.abs(g.x) < 1.2 : Math.abs(roll) <= 3);
    box.textContent = (near ? (ok ? '각도 좋음' : '좌우 수평 맞추기') : (down < want.down ? '더 숙이기' : '더 세우기')) + ' ' + Math.round(down) + '°/' + want.down + '°';
    box.className = ok ? 'ok' : 'no';
  }

  /* ---------- 녹화 ---------- */
  function pickMime() {
    var list = ['video/mp4;codecs=avc1.640033,mp4a.40.2', 'video/mp4;codecs=avc1,mp4a', 'video/mp4', 'video/webm;codecs=h264,opus', 'video/webm;codecs=vp9,opus', 'video/webm;codecs=vp8,opus', 'video/webm'];
    for (var i = 0; i < list.length; i++) if (window.MediaRecorder && MediaRecorder.isTypeSupported(list[i])) return list[i];
    return '';
  }
  function pressRec() {
    if (state === 'recording') return finish();
    if (state === 'counting') { clearInterval(countTimer); state = 'idle'; $('count').hidden = true; return; }
    if (!stream) return startCamera();
    state = 'counting'; $('sheet').hidden = true;
    var left = countdownSec, c = $('count'); c.hidden = false; c.textContent = left;
    countTimer = setInterval(function () {
      left -= 1;
      if (left > 0) { c.textContent = left; return; }
      clearInterval(countTimer); c.hidden = true; record();
    }, 1000);
  }
  function lockButtons(on) { ['back', 'flip', 'timer', 'help'].forEach(function (i) { $(i).disabled = on; }); }
  function record() {
    var mime = pickMime(), v = $('video'), set = stream.getVideoTracks()[0].getSettings();
    var big = Math.max(v.videoWidth, v.videoHeight) >= 3000, chunks = [];
    try {
      recorder = new MediaRecorder(stream, { mimeType: mime, videoBitsPerSecond: big ? 40e6 : 16e6, audioBitsPerSecond: 128000 });
    } catch (e) { state = 'idle'; return message('녹화를 시작하지 못했습니다. (' + e.name + ')'); }
    var info = { shot: shot().id, width: v.videoWidth, height: v.videoHeight, fps: set.frameRate ? Math.round(set.frameRate) : null, mime: recorder.mimeType || mime, facing: facing, started_at: new Date().toISOString() };
    recorder._info = info;
    recorder.ondataavailable = function (e) { if (e.data && e.data.size) chunks.push(e.data); };
    recorder.onstop = function () { saveTake(new Blob(chunks, { type: info.mime }), info); };
    brightness = []; lastSample = 0; state = 'recording';
    $('rec').classList.add('on'); lockButtons(true);
    $('tilt').textContent = ''; $('tilt').className = '';
    $('now').textContent = '녹화 중 · 다 끝나면 ■';
    $('next').textContent = moves(shot()).map(function (s, i) { return (i + 1) + '. ' + s.action; }).join('\n');
    recorder.start(1000);
    startedAt = performance.now();
    var limit = Math.max(60, shot().length_sec * 3), second = -1;   /* 잊고 둔 녹화만 자동으로 끝낸다 */
    (function tick() {
      if (state !== 'recording') return;
      var t = (performance.now() - startedAt) / 1000;
      if (t >= limit) return finish();
      if (Math.floor(t) !== second) { second = Math.floor(t); $('title').textContent = '● ' + second + '초'; }
      if (t - lastSample >= 1) { lastSample = t; sampleBrightness(); }
      raf = requestAnimationFrame(tick);
    })();
  }
  function finish() {
    if (state !== 'recording') return;
    state = 'saving'; cancelAnimationFrame(raf);
    recorder._info.duration = (performance.now() - startedAt) / 1000;
    $('rec').classList.remove('on'); lockButtons(false);
    recorder.stop();
  }
  function sampleBrightness() {
    var c = document.createElement('canvas'); c.width = 36; c.height = 64;
    var g = c.getContext('2d', { willReadFrequently: true });
    g.drawImage($('video'), 0, 0, 36, 64);
    var d = g.getImageData(0, 0, 36, 64).data, sum = 0;
    for (var i = 0; i < d.length; i += 4) sum += 0.299 * d[i] + 0.587 * d[i + 1] + 0.114 * d[i + 2];
    brightness.push(sum / (d.length / 4));
  }

  /* ---------- 저장·업로드 ---------- */
  function saveTake(blob, info) {
    var list = takesOf(info.shot);
    info.brightness = brightness.length ? Math.round(brightness.reduce(function (a, b) { return a + b; }, 0) / brightness.length) : null;
    var ok = info.duration >= MIN_SEC;
    var take = { n: list.length + 1, blob: blob, url: URL.createObjectURL(blob), info: info, upload: 'sending', downloaded: false, passed: ok, picked: false };
    list.push(take);
    if (ok) pick(list, take);
    reviewIndex = list.length - 1;
    state = 'idle';
    upload(take);
    renderReview();
  }
  function pick(list, take) {
    list.forEach(function (t) { var was = t.picked; t.picked = t === take; if (was !== t.picked) sendReview(t); });
  }
  function ext(take) { return take.info.mime.indexOf('mp4') >= 0 ? 'mp4' : 'webm'; }
  var CHUNK = 8 * 1024 * 1024;   /* 바깥 주소는 한 번에 받는 크기에 제한이 있어 나눠 보낸다 */
  function upload(take) {
    take.upload = 'sending'; take.percent = 0; take.needLogin = false;
    var i = take.info, total = take.blob.size;
    function send(offset, tries) {
      var q = new URLSearchParams({ session: session, shot: i.shot, take: take.n, ext: ext(take), total: total, offset: offset,
        width: i.width, height: i.height, fps: i.fps || 0, facing: i.facing, duration: i.duration.toFixed(2), brightness: i.brightness || 0, started_at: i.started_at, store: store });
      return fetch('/api/trends/' + trendId + '/takes?' + q, { method: 'POST', headers: { 'Content-Type': 'application/octet-stream' }, body: take.blob.slice(offset, offset + CHUNK) })
        .then(function (r) {
          if (r.status === 401) { take.needLogin = true; tries = 0; }
          if (!r.ok) throw new Error(r.status);
          return r.json();
        })
        .then(function (d) {
          take.percent = Math.round(d.received / total * 100);
          refreshStatus();
          if (d.file) { take.file = d.file; return; }
          return send(d.received, 3);
        })
        .catch(function (e) {
          if (tries > 1) return new Promise(function (res) { setTimeout(res, 1500); }).then(function () { return send(offset, tries - 1); });
          throw e;
        });
    }
    send(0, 3)
      .then(function () { take.upload = 'ok'; sendReview(take); })
      .catch(function () { take.upload = 'fail'; })
      .then(refreshStatus);
  }
  function sendReview(take) {
    if (take.upload !== 'ok') return;   /* 업로드가 끝나면 다시 보낸다 */
    fetch('/api/trends/' + trendId + '/takes/review?' + Q, { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ session: session, shot: take.info.shot, take: take.n, passed: take.passed, picked: take.picked }) }).catch(function () {});
  }

  /* ---------- 확인 화면 ---------- */
  function notes(take) {
    var i = take.info, out = [];
    if (i.duration < MIN_SEC) out.push(['bad', '너무 짧습니다. 다시 찍어 주세요']);
    else if (i.duration < shot().length_sec * 0.6) out.push(['warn', '녹화가 짧습니다 (' + i.duration.toFixed(0) + '초). 동작이 다 담겼는지 보세요']);
    if (i.height <= i.width) out.push(['bad', '가로로 찍혔습니다. 휴대폰을 세워 다시 찍는 것이 좋습니다']);
    if (Math.min(i.width, i.height) < 1080) out.push(['warn', '화질이 낮습니다 (' + i.width + '×' + i.height + ')']);
    if (i.brightness != null && i.brightness < 60) out.push(['warn', '어둡게 찍혔습니다']);
    if (i.brightness != null && i.brightness > 205) out.push(['warn', '너무 밝게 찍혔습니다']);
    return out;
  }
  function saved(t) { return t.upload === 'ok' || t.downloaded; }
  function status(take) {
    if (take.upload === 'ok') return [el('span', { 'class': 'good', text: 'PC에 저장됨' })];
    if (take.upload === 'sending') return [el('span', { 'class': 'warn', text: 'PC로 보내는 중… ' + (take.percent || 0) + '%' })];
    return [el('span', { 'class': 'bad', text: 'PC로 보내지 못했습니다. ' }),
      take.needLogin ? el('a', { href: '/login?next=' + encodeURIComponent('/shoot/' + trendId + '?' + Q), target: '_blank', text: '암호 다시 입력(새 창) ' }) : null,
      el('button', { type: 'button', text: '다시 보내기', onclick: function () { upload(take); refreshStatus(); } }), ' ',
      el('a', { href: take.url, download: 'CGB_' + take.info.shot + '_T' + take.n + '.' + ext(take), text: '폰에 저장', onclick: function () { take.downloaded = true; setTimeout(refreshStatus, 0); } })];
  }

  function renderReview() {
    var root = $('review'); clear(root); show('review');
    var list = takesOf(shot().id), take = list[reviewIndex];
    var last = shotIndex === guide.shots.length - 1;
    add(root, el('h1', { text: '촬영 ' + (shotIndex + 1) + ' 확인' }));
    if (list.length > 1) add(root, el('div', { 'class': 'row', style: 'margin:8px 0' }, list.map(function (t, i) {
      return el('button', { type: 'button', 'class': 'take' + (i === reviewIndex ? ' sel' : ''), text: t.n + '번째', onclick: function () { reviewIndex = i; renderReview(); } });
    })));
    add(root, el('video', { src: take.url, controls: '', playsinline: '' }));
    add(root, el('p', { id: 'upstat' }));
    add(root, notes(take).map(function (n) { return el('p', { 'class': n[0], text: n[1] }); }));
    add(root, el('div', { 'class': 'row' },
      el('button', { type: 'button', id: 'again', text: '다시 찍기', onclick: openCamera }),
      el('button', { type: 'button', id: 'nextshot', 'class': 'primary', text: last ? '마무리' : '다음 촬영 →', onclick: function () {
        if (take.passed) pick(list, take);
        if (last) renderDone(); else openShot(shotIndex + 1);
      } })));
    $('nextshot').disabled = !take.passed;
    refreshStatus();
  }
  function refreshStatus() {
    if (!$('review').hidden && $('upstat')) {
      var take = takesOf(shot().id)[reviewIndex];
      clear($('upstat')); add($('upstat'), status(take));
    }
    if (!$('done').hidden) fillDone();
  }

  /* ---------- 마무리 ---------- */
  function renderDone() {
    stopCamera();
    if (wakeLock) wakeLock.release().catch(function () {});
    var root = $('done'); clear(root); show('done');
    add(root, el('h1', { text: '촬영이 끝났습니다' }));
    add(root, el('div', { 'class': 'card' }, el('h2', { text: '저장 상태' }), el('div', { id: 'donelist' })));
    add(root, el('p', { 'class': 'dim', text: '모두 "PC에 저장됨"이 될 때까지 이 화면을 닫지 마세요.' }));
    add(root, el('div', { 'class': 'card' }, el('h2', { text: '완성 영상' }), el('div', { id: 'editbox' }, el('p', { 'class': 'dim', text: '원본을 다 보내면 PC가 자동으로 편집합니다.' }))));
    add(root, el('div', { 'class': 'card' }, el('h2', { text: '치우기 전에' }), el('ul', {}, common.before_cleanup.map(function (t) { return el('li', { text: t }); }))));
    edit.shown = '';
    if (edit.session === session && edit.data) showEdit();
    fillDone();
  }
  function fillDone() {
    var box = $('donelist'); if (!box) return;
    clear(box);
    var picks = {}, ready = true;
    guide.shots.forEach(function (s, i) {
      var chosen = takesOf(s.id).filter(function (t) { return t.picked; })[0];
      add(box, el('p', {}, '촬영 ' + (i + 1) + ': ', chosen ? status(chosen) : el('span', { 'class': 'warn', text: '아직 안 찍음' })));
      if (chosen && chosen.upload === 'ok') picks[s.id] = chosen.n; else ready = false;
    });
    var key = session + JSON.stringify(picks);
    if (ready && edit.requested !== key) { edit.requested = key; startEdit(session, picks); }
  }

  /* ---------- 자동 편집 ---------- */
  var LAST = 'ssg-last-' + trendId + '-' + store;
  var edit = { session: '', picks: null, requested: '', data: null, shown: '', timer: 0, error: '', login: false };
  function editUrl(path, sess) { return '/api/trends/' + trendId + '/edit' + path + '?session=' + encodeURIComponent(sess); }
  function editCall(sess, request) {
    clearTimeout(edit.timer);
    if (edit.session !== sess) { edit.session = sess; edit.data = null; edit.picks = null; edit.shown = ''; }
    return request
      .then(function (r) {
        edit.login = r.status === 401;
        if (!r.ok) return r.json().then(function (d) { throw new Error(d.detail || r.status); });
        return r.json();
      })
      .then(function (d) {
        if (edit.session !== sess) return;
        edit.data = d; edit.error = '';
        showEdit();
        if (d.state === 'queued' || d.state === 'rendering') edit.timer = setTimeout(function () { pollEdit(sess); }, 3000);
      })
      .catch(function (e) {
        if (edit.session !== sess) return;
        edit.error = edit.login ? '접속 암호를 다시 입력해 주세요.' : '편집 상태를 확인하지 못했습니다.';
        showEdit();
      });
  }
  function pollEdit(sess) { return editCall(sess, fetch(editUrl('', sess))); }
  function startEdit(sess, picks) {
    try { localStorage.setItem(LAST, sess); } catch (e) {}
    var p = editCall(sess, fetch('/api/trends/' + trendId + '/edit', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ session: sess, picks: picks || {} }) }));
    edit.picks = picks;
    return p;
  }
  /* 상태가 바뀔 때만 다시 그린다(재생 중인 영상을 건드리지 않는다) */
  function showEdit() {
    var box = $('editbox'); if (!box) return;
    var d = edit.data || {}, key = [edit.session, d.state, d.done, d.updated_at && d.state === 'done' ? d.updated_at : '', edit.error].join('|');
    if (key === edit.shown) return;
    edit.shown = key; clear(box);
    function again(text) {
      return el('button', { type: 'button', 'class': 'primary', text: text, onclick: function () { edit.error = ''; startEdit(edit.session, edit.picks); } });
    }
    if (edit.error) {
      add(box, el('p', { 'class': 'bad', text: edit.error }));
      if (edit.login) add(box, el('p', {}, el('a', { href: '/login?next=' + encodeURIComponent('/shoot/' + trendId + '?' + Q), target: '_blank', text: '암호 다시 입력(새 창)' })));
      add(box, el('button', { type: 'button', text: '다시 확인', onclick: function () { edit.error = ''; pollEdit(edit.session); } }));
    } else if (d.state === 'queued') {
      add(box, el('p', { 'class': 'warn', text: '편집 차례를 기다리는 중입니다.' }));
    } else if (d.state === 'rendering') {
      add(box, el('p', { 'class': 'warn', text: 'PC에서 편집 중입니다' + (d.total ? ' (' + d.done + '/' + d.total + ')' : '') + '…' }));
      add(box, el('p', { 'class': 'dim', text: '몇 분 걸립니다. 원본을 다 보냈으니 화면을 닫아도 PC에서 계속 만듭니다.' }));
    } else if (d.state === 'failed') {
      add(box, [el('p', { 'class': 'bad', text: d.message || '영상을 만들지 못했습니다.' }), again('다시 만들기')]);
    } else if (d.state === 'done' || d.agent) {
      var src = editUrl('/video', edit.session) + '&v=' + Math.round(d.updated_at || 0);
      add(box, el('video', { src: src, controls: '', playsinline: '', preload: 'metadata' }));
      add(box, el('p', { 'class': 'dim', text: d.agent ? '다듬은 편집본입니다.' : '자동 초안입니다. 가이드 순서대로 자르고 자막을 넣었습니다.' }));
      add(box, el('p', {}, el('a', { href: src + '&download=1', text: '폰에 저장' })));
      add(box, el('p', { text: '올리기 전에 확인하세요' }));
      var list = ['자막 내용이 화면과 맞는지', '자막이 얼굴이나 상품을 가리지 않는지', '다른 상표, 개인정보, 허락받지 않은 사람 얼굴이 없는지'];
      if (d.sound) list.push('다른 사람 말소리가 섞이지 않았는지');
      add(box, el('ul', {}, list.concat(d.notes || []).map(function (t) { return el('li', { text: t }); })));
    }
  }
  function renderPast(sess) {
    var root = $('done'); clear(root); show('done');
    add(root, el('h1', { text: '지난 촬영 영상' }));
    add(root, el('div', { 'class': 'card' }, el('div', { id: 'editbox' }, el('p', { 'class': 'dim', text: '확인하는 중입니다.' }))));
    add(root, el('button', { type: 'button', text: '← 촬영 화면으로', onclick: function () { clearTimeout(edit.timer); renderIntro(); } }));
    edit.shown = ''; edit.picks = null;
    pollEdit(sess);
  }

  /* ---------- 버튼 ---------- */
  $('rec').addEventListener('click', pressRec);
  $('flip').addEventListener('click', function () { if (state !== 'idle') return; facing = facing === 'user' ? 'environment' : 'user'; $('tilt').textContent = ''; $('tilt').className = ''; startCamera(); drawOverlay(); });
  $('timer').addEventListener('click', function () { countdownSec = countdownSec === 3 ? 5 : countdownSec === 5 ? 10 : 3; $('timer').textContent = '타이머 ' + countdownSec + '초'; });
  $('back').addEventListener('click', function () { if (state === 'counting') pressRec(); stopCamera(); renderIntro(); });
  $('help').addEventListener('click', function () { if (state === 'counting') pressRec(); renderPreview(); });
  $('video').addEventListener('loadedmetadata', layout);
  $('video').addEventListener('resize', layout);
  window.addEventListener('resize', function () { if (!$('cam').hidden) layout(); });
  document.addEventListener('visibilitychange', function () {
    if (document.hidden && state === 'recording') finish();
    else if (!document.hidden && stream) keepAwake();
  });
  window.addEventListener('beforeunload', function (e) {
    var unsaved = Object.keys(takes).some(function (k) { return takes[k].some(function (t) { return !saved(t); }); });
    if (unsaved || state === 'recording') { e.preventDefault(); e.returnValue = ''; }
  });

  /* ---------- 불러오기 ---------- */
  fetch('/api/trends/' + encodeURIComponent(trendId) + '/guide?' + Q)
    .then(function (r) { if (!r.ok) throw new Error(); return r.json(); })
    .then(function (d) {
      guide = d.guide; common = d.common; overlay = d.overlay;
      if (!overlay) { clear($('intro')); add($('intro'), el('p', { text: '이 영상은 아직 촬영 화면이 없습니다.' })); add($('intro'), el('a', { href: '/guide/' + trendId + '?' + Q, text: '가이드 보기' })); return; }
      renderIntro();
    })
    .catch(function () { clear($('intro')); add($('intro'), el('p', { text: '가이드를 불러오지 못했습니다. PC의 서버와 접속을 확인해 주세요.' })); });
})();

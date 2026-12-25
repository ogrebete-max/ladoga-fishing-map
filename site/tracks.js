'use strict';

/* Ладога · рыболовная карта — tracks and marks (design/UX_SPEC.md §9–10).
   A track is written while the app is open and the screen is on (browsers give no location in the
   background); it lives in IndexedDB, is listed in «Моё › Треки» and goes out as GPX. Marks and my points
   are one list (state.mine, localStorage) with tags: поклёвка, улов, зацеп, мель, лунка, другое. */

// IndexedDB «ladoga» v1, store «tracks»; localStorage if the browser refuses IndexedDB (some private modes).
const trackStore = {
  p: null, fb: false,
  open() {
    if (!this.p) this.p = new Promise((res, rej) => {
      if (!('indexedDB' in window)) { rej(new Error('no indexedDB')); return; }
      const r = indexedDB.open('ladoga', 1);
      r.onupgradeneeded = () => { if (!r.result.objectStoreNames.contains('tracks')) r.result.createObjectStore('tracks', { keyPath: 'id' }); };
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
      r.onblocked = () => rej(new Error('blocked'));
    });
    return this.p;
  },
  async run(mode, fn) {
    const db = await this.open();
    return new Promise((res, rej) => {
      const tx = db.transaction('tracks', mode);
      const q = fn(tx.objectStore('tracks'));
      tx.oncomplete = () => res(q?.result);
      tx.onerror = () => rej(tx.error);
      tx.onabort = () => rej(tx.error);
    });
  },
  // The database once more on a fresh connection: iPhone drops it when the app comes back from the background.
  async tryRun(mode, fn) {
    try { return await this.run(mode, fn); } catch { this.p = null; }
    return this.run(mode, fn);
  },
  spare() { const l = store.get('ladoga-tracks-fb', []); return Array.isArray(l) ? l : []; },
  // The tracks of the database and of the spare place together. One failure used to send every later track to the spare
  // place, and it was never read again: the tracks were gone after the next start (24.12.2026).
  async all() {
    const spare = this.spare();
    let list;
    try { list = (await this.tryRun('readonly', (s) => s.getAll())) || []; this.fb = false; } catch { this.fb = true; return spare; }
    const size = (t) => (t.segs || []).reduce((n, sg) => n + sg.length, 0);
    for (const t of spare) {
      const k = list.findIndex((x) => x.id === t.id);
      if (k >= 0 && size(list[k]) >= size(t)) { this.unspare(t.id); continue; }
      if (k >= 0) list[k] = t; else list.push(t);
      try { await this.run('readwrite', (s) => s.put(t)); this.unspare(t.id); } catch { /* stays in the spare place */ }
    }
    return list;
  },
  unspare(id) { const l = this.spare(); if (l.some((x) => x.id === id)) store.set('ladoga-tracks-fb', l.filter((x) => x.id !== id)); },
  // Two windows of the program: the other one may have gone further with the same track, or have finished it — 12 points
  // were written over 26 (25.12.2026). The longer one stays, and this window takes it over.
  async put(t) {
    const size = (x) => (x.segs || []).reduce((n, sg) => n + sg.length, 0);
    try {
      await this.tryRun('readwrite', (s) => {
        const q = s.get(t.id);
        q.onsuccess = () => {
          const was = q.result;
          if (was && size(was) > size(t)) { const m = { ...was, name: was.name || t.name }; s.put(m); Object.assign(t, m); } else s.put(t);
        };
        return q;
      }); this.fb = false; this.unspare(t.id); return true; } catch { this.fb = true; }
    return store.set('ladoga-tracks-fb', [...this.spare().filter((x) => x.id !== t.id), t]);
  },
  async del(id) {
    this.unspare(id);
    try { await this.tryRun('readwrite', (s) => s.delete(id)); } catch { this.fb = true; }
  },
};

const trk = { list: [], cur: null, lastFixT: 0, activeSince: 0, durBefore: 0, dirty: 0, lastSave: 0, line: null };
const TRACK_COLOR = '#e8590c';

/* ---------- numbers ---------- */
function trackDur(t) {
  if (t === trk.cur && t.state === 'rec' && trk.activeSince) return trk.durBefore + (Date.now() - trk.activeSince);
  if (t === trk.cur) return trk.durBefore;
  return t.dur || 0;
}
const trackMarks = (t) => state.mine.filter((p) => p.trackId === t.id);
function trackStats(t) {
  const dur = trackDur(t);
  const avg = t.moving > 60000 ? t.dist / (t.moving / 1000) : dur > 60000 ? t.dist / (dur / 1000) : null;
  return { dur, avg, marks: trackMarks(t).length };
}
function trackMeta(t) {
  const st = trackStats(t);
  return `${fmtDay(t.start)} · ${fmtTime(t.start)}–${fmtTime(t.end || t.start)} · ${fmtDist(t.dist)} · ${fmtDur(st.dur)}${st.marks ? ` · ${st.marks} ${plural(st.marks, 'метка', 'метки', 'меток')}` : ''}`;
}
function statsHtml(t) {
  const st = trackStats(t);
  return `<div class="stat-row">
    <span><b>${fmtDist(t.dist)}</b></span><span><b>${fmtClock(st.dur)}</b></span>
    ${t.moving ? `<span>в движении ${fmtDur(t.moving)}</span>` : ''}
    ${st.avg ? `<span>ср. ${speedValue(st.avg)} ${speedUnit()}</span>` : ''}
    ${t.vmax ? `<span>макс. ${speedValue(t.vmax)} ${speedUnit()}</span>` : ''}
    <span>${st.marks} ${plural(st.marks, 'метка', 'метки', 'меток')}</span>
  </div>`;
}
const trackLatLngs = (t) => t.segs.filter((s) => s.length > 1).map((s) => s.map((p) => [p[0], p[1]]));
function trackBounds(t) {
  const pts = t.segs.flat();
  if (!pts.length) return null;
  return L.latLngBounds(pts.map((p) => [p[0], p[1]]));
}

/* ---------- recording ---------- */
async function saveCurTrack(force = false) {
  const t = trk.cur;
  if (!t) return;
  // A point a second now: the whole track goes to the phone's storage every 60 points or 30 s, not every 20 points.
  if (!force && trk.dirty < 60 && Date.now() - trk.lastSave < 30000) return;
  t.dur = trackDur(t);
  trk.dirty = 0; trk.lastSave = Date.now();
  try { await trackStore.put(t); } catch { /* storage full or blocked */ }
}
// The page is going: the database may not finish in time (15 points lost at a reload), the spare place is written at once.
window.addEventListener('pagehide', () => {
  const t = trk.cur;
  if (t && trk.dirty) { t.dur = trackDur(t); store.set('ladoga-tracks-fb', [...trackStore.spare().filter((x) => x.id !== t.id), t]); }
  saveCurTrack(true);
});
function startRec({ auto = false } = {}) {
  if (trk.cur) { if (!auto) openRecSheet(); return; }
  // On the ice the guard comes on by itself with a track, and tells a walk from a floe by the steps: an iPhone gives them
  // only when asked in a tap.
  if (!auto && isIceMonth(new Date().getMonth() + 1)) askMotion();
  const now = Date.now();
  trk.cur = { id: `t${now}`, name: '', state: 'rec', start: now, end: now, dist: 0, dur: 0, moving: 0, vmax: 0, segs: [[]], color: TRACK_COLOR, auto };
  trk.durBefore = 0; trk.activeSince = now; trk.lastFixT = 0;
  trk.list.unshift(trk.cur);
  saveCurTrack(true);
  geoStart({});
  wakeUpdate();
  // Started by «Вести»: said once, short — the navigator speaks already.
  toast(auto ? 'Пишу трек — по нему можно вернуться назад («Ещё» → «Назад по треку»). Не блокируйте телефон кнопкой' : 'Пишу трек. Держите приложение открытым — в фоне браузер трек не пишет', 6000);
  logEvent('rec_start', { auto });
  // The car is offered by the «Отметить машину» chip over the map while GPS is on; a big card here as well was a
  // third message at once over the buttons (26.09.2026).
  try { navigator.storage?.persist?.(); } catch { /* not supported */ }
  if (geo.me) trackOnFix(geo.me);
  drawCurTrack(); updateTrackUi(); refreshPage('me');
}
// No permission for the place: a track without one point would «wait for GPS» for ever (25.12.2026).
function trackDenied() {
  const t = trk.cur;
  if (!t || t.state !== 'rec') return;
  if (t.segs.some((s) => s.length)) { pauseRec(); return; }
  const i = trk.list.indexOf(t);
  if (i >= 0) trk.list.splice(i, 1);
  trk.cur = null; trk.durBefore = 0; trk.activeSince = 0;
  trackStore.del(t.id);
  $('#toast').classList.remove('show');
  drawCurTrack(); updateTrackUi(); wakeUpdate(); refreshPage('me');
}
function newSegment() {
  const t = trk.cur;
  if (t && t.segs[t.segs.length - 1].length) t.segs.push([]);
}
// Every fix while recording: a point when accuracy ≤ 50 m and it is ≥ 1 s and ≥ 4 m from the last one (half the
// GPS error at worst) — every 5–11 m at 18–40 km/h, so the bends of a channel in the reeds are in the track and the
// way back can follow them (the first version wrote a point every 5 s: 56 m apart at 40 km/h cut the bends).
// Slow or standing (fishing, drifting): ≥ 10 m and the GPS error, so a still boat does not scribble.
function trackOnFix(me) {
  // Asked at the car, found on the ice: twelve minutes later the mark stood 800 m from the car (25.12.2026).
  if (geo.carPending && me.acc <= 60 && !me.est && Date.now() - me.t < 15000) {
    const min = Math.round((Date.now() - geo.carPending) / 60000), soon = Date.now() - geo.carPending < 90000;
    geo.carPending = 0;
    if (soon && state.car && distM(me, state.car) > 100) askCarMove();
    else if (soon) { setCar(me); toast('Машина отмечена — «К машине» над картой', 4000); }
    else openModal({
      key: 'car-late', title: 'Машина здесь?',
      body: () => `<p style="margin-top:0">Вы просили отметить машину ${min} мин назад, а GPS нашёл место только сейчас.</p>`,
      foot: () => '<button type="button" class="btn" data-act="car-here" data-sure="1">Да, машина здесь</button><button type="button" class="btn ghost" data-act="close-top">Нет, не отмечать</button>',
    });
  }
  const t = trk.cur;
  if (!t || t.state !== 'rec' || me.est || (typeof DEMO !== 'undefined' && DEMO.on)) return;
  const now = me.t;
  if (trk.lastFixT && now - trk.lastFixT > 6 * 60000) newSegment(); // a long silence starts a new segment
  trk.lastFixT = now;
  if (me.acc > 50) return;
  if (t.segs[t.segs.length - 1].slice(-1)[0]?.[2] > now) newSegment(); // the clock was put back: twenty minutes of the way were lost
  const seg = t.segs[t.segs.length - 1];
  const last = seg[seg.length - 1];
  if (last) {
    const dt = now - last[2];
    const d = distM({ lat: last[0], lon: last[1] }, me);
    const slow = geo.sog != null && geo.sog < 1;
    if (dt < 1000 || d < Math.max(slow ? 10 : 4, me.acc * (slow ? 1 : 0.5))) return;
    t.dist += d;
    if (d / (dt / 1000) >= 0.5) t.moving += dt;
  }
  seg.push([+me.lat.toFixed(6), +me.lon.toFixed(6), now, Math.round(me.acc), geo.sog != null ? +geo.sog.toFixed(2) : null]);
  if (geo.sog != null && geo.sog < 45) t.vmax = Math.max(t.vmax, geo.sog);
  t.end = now;
  trk.dirty += 1;
  saveCurTrack();
  drawCurTrack();
}
// Back from the background: the gap is not counted and the line breaks there.
function trackOnResume(gap) {
  const t = trk.cur;
  if (!t || t.state !== 'rec') return;
  if (trk.activeSince) {
    // the time the page slept is left out of the duration
    const sleptFrom = Date.now() - gap;
    trk.durBefore += Math.max(0, sleptFrom - trk.activeSince);
    trk.activeSince = Date.now();
  }
  newSegment();
  saveCurTrack(true);
}
function pauseRec() {
  const t = trk.cur;
  if (!t || t.state !== 'rec') return;
  t.state = 'paused';
  trk.durBefore += Date.now() - trk.activeSince; trk.activeSince = 0;
  saveCurTrack(true); updateTrackUi(); wakeUpdate(); refreshPage('me');
}
// Moving with the recording on a pause: every 100 m, but not more often than in 3 minutes, it is said.
function pausedWatch(me) {
  const t = trk.cur;
  if (t?.state !== 'paused' || me.acc > 35 || topLayer()?.key === 'track-save') { trk.pausedAt = null; return; }
  const p = trk.pausedAt || (trk.pausedAt = { lat: me.lat, lon: me.lon, t: 0 });
  if (distM(p, me) < 100 || Date.now() - p.t < 180000) return;
  trk.pausedAt = { lat: me.lat, lon: me.lon, t: Date.now() };
  say('След не пишется: запись на паузе', { force: true });
  navigator.vibrate?.([150, 100, 150]);
  toast('След не пишется — запись на паузе', { ms: 15000, action: 'Продолжить', onAction: resumeRec });
  logEvent('rec_paused_moving');
}
function resumeRec() {
  const t = trk.cur;
  if (!t || t.state === 'rec') return;
  t.state = 'rec'; trk.activeSince = Date.now(); trk.lastFixT = 0;
  newSegment();
  geoStart({});
  saveCurTrack(true); updateTrackUi(); wakeUpdate(); refreshPage('me');
}
function defaultTrackName(t) {
  const first = t.segs.flat()[0];
  const where = first ? placeName({ lat: first[0], lon: first[1] }) : 'Ладога';
  return `${where} · ${fmtDay(t.start)}, ${fmtTime(t.start)}`;
}
function finishRec(name) {
  const t = trk.cur;
  if (!t) return;
  t.state = 'done'; t.name = (name || '').trim() || defaultTrackName(t);
  t.dur = trackDur(t);
  trk.cur = null; trk.durBefore = 0; trk.activeSince = 0;
  trackStore.put(t);
  drawCurTrack(); drawSavedTracks(); updateTrackUi(); wakeUpdate(); refreshPage('me');
  toast('Трек сохранён — он в «Моё › Треки»', { action: 'Все треки', onAction: () => showPage('me', 'tracks') });
}
function deleteTrack(id) {
  const i = trk.list.findIndex((x) => x.id === id);
  if (i < 0) return;
  const [t] = trk.list.splice(i, 1);
  if (trk.cur === t) { trk.cur = null; trk.durBefore = 0; trk.activeSince = 0; wakeUpdate(); }
  trackStore.del(id);
  drawCurTrack(); drawSavedTracks(); updateTrackUi(); refreshPage('me');
  toast('Трек удалён', {
    action: 'Отменить', ms: 10000,
    onAction: () => { if (t.state !== 'done') t.state = 'done'; trk.list.splice(i, 0, t); trackStore.put(t); drawSavedTracks(); refreshPage('me'); },
  });
}

/* ---------- on the map ---------- */
// A point a second makes ~10 000 points in three hours: the whole line is redrawn on every fix only while it is short,
// a long one every 3 s (a weak phone must not spend each second on the line behind the boat).
function drawCurTrack(force = false) {
  const t = trk.cur;
  if (!t) { layers.trackCur.clearLayers(); trk.line = null; return; }
  if (!trk.line) { layers.trackCur.clearLayers(); trk.line = L.polyline(trackLatLngs(t), { color: TRACK_COLOR, weight: 4, opacity: 0.95, interactive: false }).addTo(layers.trackCur); trk.drawT = Date.now(); }
  else if (force || Date.now() - (trk.drawT || 0) >= 3000 || t.segs.reduce((a, s) => a + s.length, 0) < 2500) { trk.line.setLatLngs(trackLatLngs(t)); trk.drawT = Date.now(); }
  // Marks of this track stay visible even in navigation, when my other points are put away.
  const n = trackMarks(t).length;
  if (trk.marksDrawn !== n) {
    trk.marksDrawn = n;
    layers.trackCur.eachLayer((l) => { if (l !== trk.line) layers.trackCur.removeLayer(l); });
    for (const p of trackMarks(t)) {
      const tg = TAGS[p.tag] || TAGS.other;
      L.marker([p.lat, p.lon], { interactive: false, keyboard: false, icon: L.divIcon({ className: '', html: `<div class="mark-dot" style="background:${tg.color}">${esc(tg.glyph)}</div>`, iconSize: [22, 22], iconAnchor: [11, 11] }) }).addTo(layers.trackCur);
    }
  }
}
function drawSavedTracks() {
  layers.tracks.clearLayers();
  if (!state.overlays.tracks) return;
  for (const t of trk.list) {
    if (t === trk.cur || t.state !== 'done') continue;
    const ll = trackLatLngs(t);
    if (!ll.length) continue;
    L.polyline(ll, { color: TRACK_COLOR, weight: 3, opacity: 0.7 }).on('click', () => openTrackCard(t.id)).addTo(layers.tracks);
  }
}
// What the recording is doing right now: GPS quality, how many points, a warning when nothing comes.
function recGpsHtml() {
  const t = trk.cur;
  if (!t) return '';
  if (typeof DEMO !== 'undefined' && DEMO.on) return '<span class="gps-dot y"></span> Демо: в трек не пишется';
  if (t.state === 'paused') return '<span class="gps-dot"></span> Пауза: точки не пишутся';
  const me = geo.me;
  const n = t.segs.reduce((a, sg) => a + sg.length, 0);
  if (!me) return '<span class="gps-dot r"></span> Жду GPS — трек начнёт писаться, как только телефон найдёт спутники';
  const age = Date.now() - me.t;
  const cls = age > 10000 ? 'r' : me.acc <= 10 ? 'g' : me.acc <= 30 ? 'y' : 'r';
  const gps = age > 10000 ? `нет сигнала ${fmtClock(age)}` : `GPS ±${Math.round(me.acc)} м`;
  return `<span class="gps-dot ${cls}"></span> ${gps} · ${n} ${plural(n, 'точка', 'точки', 'точек')} в треке${me.acc > 50 ? ' · точность слабая, точки ждут' : ''}`;
}
// The pill on the map, the button in navigation, the open recording sheet — once a second.
function updateTrackUi() {
  const t = trk.cur;
  const rec = t?.state === 'rec', paused = t?.state === 'paused';
  document.body.classList.toggle('rec-on', !!t);
  const pill = $('#btnTrack');
  if (pill) {
    pill.classList.toggle('rec', rec); pill.classList.toggle('paused', paused);
    const txt = rec ? (geo.me ? `Запись ${fmtClock(trackDur(t))} · ${fmtDist(t.dist)}` : `Запись ${fmtClock(trackDur(t))} · жду GPS`) : paused ? `Пауза ${fmtClock(trackDur(t))}` : 'Трек';
    const el = $('#trackPillText');
    if (el.textContent !== txt) el.textContent = txt;
    pill.setAttribute('aria-label', rec ? 'Идёт запись трека — управление' : paused ? 'Запись на паузе — управление' : 'Записать трек');
  }
  const nb = $('#navTrack');
  if (nb) {
    nb.classList.toggle('rec', rec); nb.classList.toggle('paused', paused);
    const txt = rec ? `Запись ${fmtClock(trackDur(t))}` : paused ? `Пауза ${fmtClock(trackDur(t))}` : 'Трек';
    nb.setAttribute('aria-label', rec ? 'Идёт запись трека — управление' : paused ? 'Запись на паузе — управление' : 'Записать трек');
    const icon = paused ? 'pause' : 'fiber-manual-record';
    if (nb.dataset.icon !== icon) { nb.dataset.icon = icon; nb.querySelector('use').setAttribute('href', `#i-${icon}`); }
    if ($('#navTrackText').textContent !== txt) $('#navTrackText').textContent = txt;
  }
  if (t) {
    const html = statsHtml(t);
    $$('.rec-stats').forEach((el) => { if (el.innerHTML !== html) el.innerHTML = html; });
    const g = recGpsHtml();
    $$('.rec-gps').forEach((el) => { if (el.innerHTML !== g) el.innerHTML = g; });
  }
}
// «Метка» on the map: where I am, in one tap — before it a point without a track needed a long press nobody knew of.
function onMarkButton() {
  if (geo.me && (geo.me.est ? geo.me.acc <= 500 : Date.now() - geo.me.t < 60000 && geo.me.acc <= NOGPS.TOWER)) { quickMark(); return; }
  const c = map.getCenter();
  openNewPoint(c.lat, c.lng);
  toast('GPS сейчас не даёт места: точка — в середине карты', 5000);
}
function onTrackButton() {
  if (!trk.cur) startRec(); else openRecSheet();
}

/* ---------- sheets ---------- */
function openRecSheet(opts = {}) {
  const t = trk.cur;
  if (!t) return;
  openModal({
    key: 'rec',
    title: () => (trk.cur?.state === 'rec' ? 'Идёт запись трека' : 'Запись на паузе'),
    body: () => `<div class="rec-stats">${statsHtml(t)}</div>
      <div class="rec-gps">${recGpsHtml()}</div>
      <div class="tag-grid" style="grid-template-columns:repeat(3,1fr)">
        ${t.state === 'rec' ? `<button type="button" data-act="rec-pause">${ic('pause')}Пауза</button>` : `<button type="button" data-act="rec-resume">${ic('play-arrow')}Продолжить</button>`}
        <button type="button" data-act="rec-mark">${ic('flag')}Метка</button>
        <button type="button" data-act="rec-stop" style="color:var(--danger)">${ic('stop')}Закончить</button>
      </div>
      <div class="btns">${t.segs.flat().length > 1 ? `<button type="button" class="btn" data-act="retrace">${ic('restart-alt')}Назад по треку</button>` : ''}
        ${state.car ? `<button type="button" class="btn ghost" data-act="car-go">${ic('directions-car')}К машине${geo.me ? ` · ${fmtDist(distM(geo.me, state.car))}` : ''}</button>` : '<button type="button" class="btn ghost" data-act="car-here">Отметить машину здесь</button>'}</div>
      <button type="button" class="btn ghost" data-act="saver" style="width:100%">${ic('dark-mode')}Тёмный экран — запись продолжится</button>
      <details class="small"><summary>Чтобы трек не прерывался</summary><p class="small muted" style="margin:0">Сайт пишет трек, только пока открыт: не блокируйте телефон кнопкой и не сворачивайте приложение. Чтобы беречь заряд — «Тёмный экран» (кнопка с луной): чёрный экран почти не тратит батарею; вернуть карту — нажмите и держите секунду. Все треки — в «Моё › Треки».</p></details>`,
  }, opts);
}
function openSaveSheet(opts = {}) {
  const t = trk.cur;
  if (!t) return;
  const was = t.state === 'rec';
  pauseRec();
  openModal({
    // ✕ is «not now»: the recording goes on (it stayed on a pause, and 135 m of the way back were lost — 24.12.2026).
    onClose: () => { if (was) setTimeout(() => { if (trk.cur === t && t.state === 'paused') { resumeRec(); toast('Запись продолжается'); } }, 0); },
    key: 'track-save', title: 'Сохранить трек',
    body: () => `<label class="small muted" for="tsName">Название</label>
      <input type="text" id="tsName" value="${esc(defaultTrackName(t))}" autocomplete="off">
      <div style="margin-top:10px">${statsHtml(t)}</div>
      <div class="btns"><button type="button" class="btn ghost" data-act="track-continue">${ic('play-arrow')}Продолжить запись</button><button type="button" class="btn textdanger" data-act="track-discard">${ic('delete')}Удалить трек</button></div>`,
    foot: () => `<button type="button" class="btn" data-act="track-save">${ic('check-circle')}Сохранить</button>`,
  }, opts);
}
function openTrackCard(id, opts = {}) {
  const t = trk.list.find((x) => x.id === id);
  if (!t) return;
  const b = trackBounds(t);
  openCard({
    key: `track:${id}`, title: t.name || (t === trk.cur ? 'Идущая запись' : 'Трек'), sub: trackMeta(t),
    focus: b ? { bounds: b } : null,
    body: () => `${statsHtml(t)}
      <div class="card-actions">
        <button type="button" class="btn main" data-act="track-share" data-id="${esc(id)}">${ic('share')}GPX</button>
        <button type="button" class="tile-btn" data-act="track-go" data-id="${esc(id)}">${ic('route')}<span>По треку</span></button>
        <button type="button" class="tile-btn" data-act="track-menu" data-id="${esc(id)}">${ic('more-horiz')}<span>Ещё</span></button>
      </div>
      ${trackMarks(t).length ? `<h3>Метки</h3>${trackMarks(t).map((p) => listRow({ icon: '', title: `<span class="tag-dot" style="background:${(TAGS[p.tag] || TAGS.other).color}"></span> ${esc(p.name)}`, sub: `${(TAGS[p.tag] || TAGS.other).label} · ${fmtTime(p.t)}`, attrs: `data-act="mine-open" data-id="${esc(p.id)}"` })).join('')}` : ''}`,
    onShow: () => {
      layers.select.clearLayers();
      const ll = trackLatLngs(t);
      if (ll.length) L.polyline(ll, { color: TRACK_COLOR, weight: 5, opacity: 1, interactive: false }).addTo(layers.select);
      const s = t.segs.flat()[0];
      if (s) L.circleMarker([s[0], s[1]], { radius: 6, color: '#fff', weight: 2, fillColor: '#2b8a3e', fillOpacity: 1, interactive: false }).addTo(layers.select);
    },
    onClose: () => layers.select.clearLayers(),
  }, opts);
}
function openTrackMenu(id) {
  const t = trk.list.find((x) => x.id === id);
  if (!t) return;
  openModal({
    item: `track:${id}`, title: t.name || 'Трек',
    body: () => `
      ${listRow({ icon: 'route', title: 'По треку к концу', sub: 'той же дорогой ещё раз: по протокам к месту', attrs: `data-act="track-go-end" data-id="${esc(id)}"` })}
      ${listRow({ icon: 'restart-alt', title: 'Назад по треку', sub: 'та же дорога обратно', attrs: `data-act="track-go-start" data-id="${esc(id)}"` })}
      ${listRow({ icon: 'navigation', title: 'К началу по прямой', sub: 'только по открытой воде: через тростник прямой дороги нет', attrs: `data-act="track-nav-start" data-id="${esc(id)}"` })}
      ${listRow({ icon: 'map', title: 'Показать на карте', attrs: `data-act="track-show" data-id="${esc(id)}"` })}
      ${listRow({ icon: 'share', title: 'Поделиться GPX', sub: 'в Navionics, OsmAnd, мессенджер', attrs: `data-act="track-share" data-id="${esc(id)}"` })}
      ${t === trk.cur ? '' : listRow({ icon: 'edit', title: 'Переименовать', attrs: `data-act="track-rename" data-id="${esc(id)}"` })}
      ${listRow({ icon: 'delete', title: '<span style="color:var(--danger)">Удалить</span>', attrs: `data-act="track-del" data-id="${esc(id)}"` })}`,
  });
}
function trackGpx(t) {
  const marks = trackMarks(t);
  return `<?xml version="1.0" encoding="UTF-8"?>
<gpx version="1.1" creator="ladoga-fishing-map" xmlns="http://www.topografix.com/GPX/1/1">
${marks.map((p) => `<wpt lat="${p.lat}" lon="${p.lon}"><time>${new Date(p.t).toISOString()}</time><name>${xmlEsc(p.name)}</name><type>${xmlEsc((TAGS[p.tag] || TAGS.other).label)}</type></wpt>`).join('\n')}
<trk><name>${xmlEsc(t.name || defaultTrackName(t))}</name>
${t.segs.filter((s) => s.length).map((s) => `<trkseg>\n${s.map((p) => `<trkpt lat="${p[0]}" lon="${p[1]}"><time>${new Date(p[2]).toISOString()}</time></trkpt>`).join('\n')}\n</trkseg>`).join('\n')}
</trk>
</gpx>
`;
}
// Thumbnail: the track squeezed into 56×56.
function trackThumb(t) {
  const pts = t.segs.flat();
  if (pts.length < 2) return '<svg class="track-thumb" viewBox="0 0 56 56"></svg>';
  let s = 90, n = -90, w = 180, e = -180;
  for (const p of pts) { s = Math.min(s, p[0]); n = Math.max(n, p[0]); w = Math.min(w, p[1]); e = Math.max(e, p[1]); }
  const k = Math.cos(toRad((s + n) / 2));
  const span = Math.max((n - s), (e - w) * k, 1e-6);
  const step = Math.max(1, Math.floor(pts.length / 80));
  const xy = (p) => `${(4 + ((p[1] - w) * k / span) * 48).toFixed(1)},${(52 - ((p[0] - s) / span) * 48).toFixed(1)}`;
  const d = t.segs.filter((sg) => sg.length > 1).map((sg) => `M${sg.filter((_, i) => i % step === 0 || i === sg.length - 1).map(xy).join('L')}`).join('');
  return `<svg class="track-thumb" viewBox="0 0 56 56"><path d="${d}"/></svg>`;
}
// Safari without the installation: an iPhone wipes a site that has not been opened for a week.
function safariKeepHtml() {
  const p = platformInfo();
  return p.iOS && !p.installed ? `<div class="card small warn-card">В Safari метки и треки хранятся недолго: iPhone может стереть их, если неделю не открывать карту. Установите программу на экран «Домой» и ведите записи в ней.
    <div class="btns" style="margin-bottom:0"><button type="button" class="btn small" data-act="install">Установить</button></div></div>` : '';
}
function tracksPageHtml() {
  const t = trk.cur;
  const done = trk.list.filter((x) => x !== t);
  return `${safariKeepHtml()}
    ${t ? `<div class="card ${t.state === 'rec' ? 'danger-card' : 'warn-card'}">
      <b>${t.state === 'rec' ? '● Идёт запись' : 'Запись на паузе'}</b>
      <div class="rec-stats">${statsHtml(t)}</div>
      <div class="rec-gps">${recGpsHtml()}</div>
      <div class="btns" style="margin-bottom:0">
        ${t.state === 'rec' ? `<button type="button" class="btn ghost" data-act="rec-pause">${ic('pause')}Пауза</button>` : `<button type="button" class="btn ghost" data-act="rec-resume">${ic('play-arrow')}Продолжить</button>`}
        <button type="button" class="btn ghost" data-act="rec-mark">${ic('flag')}Метка</button>
        <button type="button" class="btn danger" data-act="rec-stop">${ic('stop')}Закончить</button>
      </div>
    </div>` : `<button type="button" class="btn" data-act="rec-start" style="width:100%;min-height:56px">${ic('fiber-manual-record')}Начать запись трека</button>`}
    <details class="card"><summary><b>Как вернуться по треку</b></summary>
      <ol class="small" style="padding-left:18px;margin:8px 0 0">
        <li>Нажали «Вести» — трек пишется сам. Можно и кнопкой «Трек» на карте.</li>
        <li>Назад: в навигации «Ещё» → «Назад по треку». Сохранённый трек — «По треку» в его карточке: от начала ведёт к концу, от конца — обратно.</li>
        <li>Лиловая линия — дорога. Стрелка показывает поворот протоки, а не прямую через тростник; повороты подсказываются заранее, голосом тоже.</li>
        <li>Сошли с линии дальше 10 м — «Вы правее трека… возьмите левее». Пунктир — кусок, который не записался.</li>
        <li>Не блокируйте телефон кнопкой: трек перестанет писаться. Заряд берегите «Тёмным экраном» (кнопка с луной).</li>
        <li>GPS телефона ошибается на 3–5 м: в узкой протоке смотрите и на воду.</li>
      </ol>
    </details>
    ${done.length ? done.map((x) => `<div class="track-row">
        <button type="button" class="list-row" data-act="track-open" data-id="${esc(x.id)}">${trackThumb(x)}<span class="lr-main"><span class="lr-title">${esc(x.name || defaultTrackName(x))}</span><span class="lr-sub">${esc(trackMeta(x))}</span></span></button>
        <button type="button" class="icon-btn" data-act="track-menu" data-id="${esc(x.id)}" aria-label="Действия с треком">${ic('more-vert')}</button>
      </div>`).join('') : '<p class="muted">Сохранённых треков пока нет. Нажмите «Трек» на карте — запись начнётся сразу.</p>'}
    <label class="check switch"><span>Показывать все треки на карте</span><input type="checkbox" data-overlay="tracks" ${state.overlays.tracks ? 'checked' : ''}></label>
    <div class="btns"><button type="button" class="btn small ghost" data-act="gpx-import">${ic('add')}Загрузить GPX</button>${trk.list.length || state.mine.length ? `<button type="button" class="btn small ghost" data-act="gpx-backup">${ic('download')}Всё моё в GPX</button>` : ''}</div>
    <p class="small muted">Трек пишется, пока приложение открыто и экран включён: браузеры не дают геопозицию в фоне. Поэтому при записи экран не гаснет. Треки хранятся только в этом телефоне — сохраняйте важные в GPX.</p>`;
}

/* ---------- marks and my points ---------- */
// «⚑ Метка»: saved at once where the boat is; a sheet with tags stays 8 s for a tap.
function quickMark() {
  const me = geo.me;
  if (typeof DEMO !== 'undefined' && DEMO.on) { toast('В демо метки не сохраняются'); return; }
  if (!me) { toast('Ещё нет GPS — метку поставить некуда'); return; }
  // The place was found a while ago, is reckoned or poor: the mark says by how much — «Метка сохранена» stood 1,7 km off
  // the hole (26.12.2026).
  const age = (Date.now() - me.t) / 1000, off = Math.round(me.est ? me.acc : me.acc + (age > 10 ? age * Math.max(1, lost.kmh / 3.6) : 0));
  const rough = me.est || age > 10 || me.acc > 30, spread = `±${off < 1000 ? `${Math.ceil(off / 10) * 10} м` : fmtDist(off)}`;
  const p = addMine({ lat: me.lat, lon: me.lon, name: `Метка ${fmtTime(Date.now())}${rough ? ` (${spread})` : ''}`, tag: 'other', trackId: trk.cur?.id || null, ...(rough ? { note: `Место примерное, ${spread}` } : {}) });
  drawCurTrack();
  const top = topLayer();
  openModal({
    key: 'mark', title: `Метка ${fmtTime(p.t)} сохранена`, markId: p.id,
    body: () => `${rough ? `<p class="small wx-danger" style="margin-top:0"><b>Место примерное, ${spread}</b>: ${me.est || age > 10 ? 'сейчас нет спутников' : 'спутников мало'}. Появятся — поставьте ещё раз.</p>` : ''}<div class="tag-grid">${Object.entries(TAGS).map(([k, t]) => `<button type="button" data-tag="${k}"><span class="tag-dot" style="background:${t.color}"></span>${t.label}</button>`).join('')}</div>
      <input type="text" id="markDepth" inputmode="decimal" placeholder="Глубина по эхолоту, м" autocomplete="off">
      <div class="btns"><button type="button" class="btn ghost" data-act="mark-name">${ic('edit')}Добавить название</button><button type="button" class="btn textdanger" data-act="mark-del">${ic('delete')}Удалить метку</button></div>`,
    onShow: (layer) => {
      layer.timer = setTimeout(() => { if (topLayer() === layer && !layer.touched) closeTop(); }, 8000);
      $('#modal').addEventListener('pointerdown', () => { layer.touched = true; }, { once: true });
    },
    onClose: (layer) => clearTimeout(layer.timer),
  }, { replace: top?.kind === 'modal' });
}
function onTagPick(tag, el) {
  const layer = topLayer();
  if (!layer) return;
  if (layer.markId) {
    const p = state.mine.find((x) => x.id === layer.markId);
    if (p) { p.tag = tag; p.name = `${TAGS[tag].label} ${fmtTime(p.t)}${p.name.match(/ \(±.*\)$/)?.[0] || ''}`; saveMine(); drawMine(); trk.marksDrawn = -1; drawCurTrack(); }
    if (tag === 'ice' && p) { openIceSheet(p, { replace: true }); return; }
    closeTop();
    toast(`Метка: ${TAGS[tag].label}`);
    return;
  }
  if (layer.key === 'new-point') {
    layer.tag = tag;
    $$('#modalBody [data-tag]').forEach((b) => b.classList.toggle('on', b === el));
  }
}
// «Замер льда»: thickness, what ice, water on it — kept with the date, shown with its age.
function openIceSheet(p, opts = {}) {
  const ice = p.ice || {};
  openModal({
    key: 'ice', title: 'Замер льда', markId: p.id, iceKind: ice.kind || '',
    body: () => `<input type="text" id="iceCm" inputmode="numeric" placeholder="Толщина, см" value="${ice.cm ?? ''}" autocomplete="off">
      <div class="small muted" style="margin-top:10px">Лёд</div>
      <div class="seg" style="margin-top:4px">${['прозрачный', 'белый', 'слоёный'].map((k) => `<button type="button" data-ice-kind="${k}" class="${ice.kind === k ? 'on' : ''}">${k}</button>`).join('')}</div>
      <label class="check switch" style="margin-top:6px"><span>Вода на льду</span><input type="checkbox" id="iceWater" ${ice.water ? 'checked' : ''}></label>
      <p class="small muted">Сохраняется только в телефоне и попадает в GPX. Прозрачный лёд прочнее белого примерно вдвое.</p>`,
    foot: () => '<button type="button" class="btn ghost" data-act="close-top">Пропустить</button><button type="button" class="btn" data-act="ice-save">Сохранить</button>',
  }, opts);
}
// «Новая точка здесь»: long press on the map, right click, or «Ещё» of a point.
function openNewPoint(lat, lon, opts = {}) {
  openModal({
    key: 'new-point', title: 'Новая точка', tag: 'other', lat, lon,
    body: () => `<p class="coord" style="margin-top:0">${fmtDM(lat, lon)}<br><span class="small muted">${fmtDec(lat, lon)}${geo.me ? ` · ${fmtDist(distM(geo.me, { lat, lon }))} от вас` : ''}${depthAt({ lat, lon }) ? ` · глубина по карте ${esc(depthAt({ lat, lon }).text)}` : ''}</span></p>
      ${areaBanCard({ lat, lon })}
      <div class="tag-grid">${Object.entries(TAGS).map(([k, t]) => `<button type="button" data-tag="${k}" class="${k === 'other' ? 'on' : ''}"><span class="tag-dot" style="background:${t.color}"></span>${t.label}</button>`).join('')}</div>
      <input type="text" id="npName" placeholder="Название (можно не писать)" autocomplete="off">
      <input type="text" id="npDepth" inputmode="decimal" placeholder="Глубина по эхолоту, м (можно не писать)" autocomplete="off" style="margin-top:8px">
      <div class="btns"><button type="button" class="btn ghost" data-act="np-nav">${ic('navigation')}Вести сюда</button><button type="button" class="btn ghost" data-act="copy-text" data-text="${esc(`${fmtDM(lat, lon)} (${fmtDec(lat, lon)})`)}">${ic('content-copy')}Координаты</button></div>`,
    foot: () => `<button type="button" class="btn ghost" data-act="close-top">Отмена</button><button type="button" class="btn" data-act="np-save">Сохранить</button>`,
    onConfirm: (layer) => {
      const p = addMine({ lat, lon, name: layer.value || `${TAGS[layer.tag]?.label || 'Точка'} ${fmtDay(Date.now())}`, tag: layer.tag, depth: layer.depth });
      refreshPage('me');
      if (layer.tag === 'ice') { setTimeout(() => openIceSheet(p), 0); return; }
      toast('Точка сохранена — Моё › Точки', { action: 'Показать', onAction: () => openMineCard(p) });
    },
  }, opts);
}
function openRename(current, onSave, opts = {}) {
  openModal({
    key: 'rename', title: 'Название',
    body: () => `<input type="text" id="renameInput" value="${esc(current)}" autocomplete="off">`,
    foot: () => `<button type="button" class="btn ghost" data-act="close-top">Отмена</button><button type="button" class="btn" data-act="rename-save">Сохранить</button>`,
    onShow: () => { const i = $('#renameInput'); i?.focus(); i?.select(); },
    onConfirm: (layer) => { if (layer.value && layer.value.trim()) onSave(layer.value.trim()); },
  }, opts);
}
function handleTrackAction(act, el) {
  const d = el.dataset;
  const t = d.id ? trk.list.find((x) => x.id === d.id) : null;
  const confirmWith = (value) => { const l = topLayer(); if (l) { l.value = value; l.confirmed = true; } closeTop(); };
  switch (act) {
    case 'rec-start': startRec(); break;
    case 'rec-sheet': openRecSheet(); break;
    case 'rec-pause': pauseRec(); if (topLayer()?.key === 'rec') renderModalBody(topLayer()); break;
    case 'rec-resume': resumeRec(); if (topLayer()?.key === 'rec') renderModalBody(topLayer()); break;
    case 'rec-mark': quickMark(); break;
    case 'rec-stop': openSaveSheet({ replace: topLayer()?.kind === 'modal' }); break;
    case 'track-save': {
      const name = $('#tsName')?.value || '';
      const id = trk.cur?.id;
      finishRec(name);
      if (id) openTrackCard(id, { replace: true });
      break;
    }
    case 'saver': showSaver(); break;
    case 'ice-save': {
      const l = topLayer(), pm = l && state.mine.find((x) => x.id === l.markId);
      if (pm) {
        const cm = parseInt(String($('#iceCm')?.value || '').replace(/[^0-9]/g, ''), 10);
        pm.ice = { cm: Number.isFinite(cm) && cm > 0 && cm < 300 ? cm : null, kind: l.iceKind || '', water: !!$('#iceWater')?.checked };
        pm.name = `Лёд${pm.ice.cm != null ? ` ${pm.ice.cm} см` : ''}, ${fmtDay(pm.t)}`;
        saveMine(); drawMine(); refreshPage('me');
      }
      closeTop();
      toast('Замер льда сохранён');
      break;
    }
    case 'car-here':
      if (state.car && geo.me && !el.dataset.sure && distM(geo.me, state.car) > 100) { askCarMove(); break; }
      if (el.dataset.sure) closeTop();
      markCarHere(!!el.dataset.sure); if (topLayer()?.key === 'rec') renderModalBody(topLayer()); else refreshCard(); break;
    case 'car-go': goToCar(); break;
    case 'car-del': { const was = state.car; setCar(null); closeAll(); toast('Отметка машины убрана', { ms: 12000, action: 'Вернуть', onAction: () => restoreCar(was) }); break; }
    case 'retrace': { const tr = d.id ? trk.list.find((x) => x.id === d.id) : retraceTrack(); if (tr) startRetrace(tr); else toast('Нет трека, по которому вернуться: запишите путь кнопкой «Трек»'); break; }
    case 'track-go': if (t) goByTrack(t); break;
    case 'track-go-end': if (t) startRetrace(t, { forward: true }); break;
    case 'track-go-start': if (t) startRetrace(t); break;
    case 'track-continue': closeTop(); resumeRec(); break;
    case 'track-discard': { const id = trk.cur?.id; closeTop(); if (id) deleteTrack(id); break; }
    case 'track-open': if (t) openTrackCard(t.id); break;
    case 'track-show':
      if (!t) break;
      // From the menu of the card itself: the card is there under it, a second one meant a second «Назад» (25.12.2026).
      if (ui.stack[ui.stack.length - 2]?.key === `track:${t.id}`) { closeTop(); const b = trackBounds(t); if (b) setTimeout(() => map.fitBounds(b, fitPadding()), 60); } else openTrackCard(t.id, { replace: true });
      break;
    case 'track-menu': if (t) openTrackMenu(t.id); break;
    case 'track-share': if (t) shareFile(`ladoga_${fileStamp(t.start)}.gpx`, trackGpx(t)); break;
    case 'track-rename': if (t) openRename(t.name || defaultTrackName(t), (name) => { t.name = name; retitle(`track:${t.id}`, name); trackStore.put(t); refreshPage('me'); refreshCard(); }, { replace: true }); break;
    case 'track-del': if (t) { closeOverPage(); deleteTrack(t.id); } break;
    case 'track-nav-start': if (t) { const s = t.segs.flat()[0]; if (s) startNav({ lat: s[0], lon: s[1], title: `Начало: ${t.name || 'трек'}` }); } break;
    case 'mark-name': {
      const p = state.mine.find((x) => x.id === topLayer()?.markId);
      if (p) openRename(p.name, (name) => { p.name = name; saveMine(); drawMine(); refreshPage('me'); }, { replace: true });
      break;
    }
    case 'mark-del': {
      const id = topLayer()?.markId;
      const i = state.mine.findIndex((x) => x.id === id);
      if (i < 0) break;
      const [p] = state.mine.splice(i, 1);
      saveMine(); drawMine(); trk.marksDrawn = -1; drawCurTrack();
      closeTop();
      toast('Метка удалена', { action: 'Отменить', ms: 10000, onAction: () => { state.mine.splice(i, 0, p); saveMine(); drawMine(); trk.marksDrawn = -1; drawCurTrack(); } });
      break;
    }
    case 'np-save': { const l = topLayer(); if (l) l.depth = parseDepth($('#npDepth')?.value); confirmWith($('#npName')?.value.trim() || ''); break; }
    case 'depthset-show': { const s = depthSets.list.find((x) => x.id === d.id); if (s) { state.overlays.myDepth = true; applyOverlays(); closeAll(); setFollowFree(); setTimeout(() => map.fitBounds(depthSetBounds(s), fitPadding(16)), 60); } break; }
    case 'depthset-del': {
      const i = depthSets.list.findIndex((x) => x.id === d.id);
      if (i < 0) break;
      const [s] = depthSets.list.splice(i, 1);
      depthSets.del(s.id); applyOverlays(); refreshPage('me');
      toast('Замеры удалены', { action: 'Отменить', ms: 10000, onAction: () => { depthSets.list.splice(i, 0, s); depthSets.put(s); applyOverlays(); refreshPage('me'); } });
      break;
    }
    case 'np-nav': { const l = topLayer(); if (l) startNav({ lat: l.lat, lon: l.lon, title: 'Точка на карте' }); break; }
    case 'rename-save': confirmWith($('#renameInput')?.value || ''); break;
    case 'gpx-import': pickGpx(); break;
    case 'coord-point': openSearch('60.105, 32.316 — в любом виде'); break;
    case 'gpx-backup': backupGpx(); break;
    default: return false;
  }
  return true;
}

/* ---------- the car: one mark, and «К машине» from anywhere — in fog or a blizzard on the ice ---------- */
function setCar(p) {
  state.car = p ? { lat: +(+p.lat).toFixed(6), lon: +(+p.lon).toFixed(6), t: Date.now() } : null;
  store.set('ladoga-car', state.car);
  drawMine(); renderChips(); refreshPage('me');
}
// One touch of «Сюда» 472 m from the car lost it (24.12.2026): farther than 100 m it is asked, and the old mark comes back.
function restoreCar(was) { state.car = was; store.set('ladoga-car', was); drawMine(); renderChips(); refreshPage('me'); }
function askCarMove() {
  openModal({
    key: 'car-move', title: 'Машина сейчас здесь?',
    body: () => `<p style="margin-top:0">Отметка стоит в <b>${fmtDist(distM(geo.me, state.car))}</b> отсюда. Переставить её туда, где вы стоите?</p>`,
    foot: () => '<button type="button" class="btn" data-act="close-top">Нет, оставить</button><button type="button" class="btn ghost" data-act="car-here" data-sure="1">Да, переставить</button>',
  });
}
// sure: asked already. The chip «Отметить машину» over yesterday's mark took one touch to lose it on the ice (26.12.2026).
function markCarHere(sure = false) {
  if (typeof DEMO !== 'undefined' && DEMO.on) { toast('В демо машина не отмечается'); return; }
  if (geo.me && !geo.me.est && Date.now() - geo.me.t < 30000 && geo.me.acc <= 60) {
    const was = state.car;
    if (was && !sure && distM(was, geo.me) > 100) { askCarMove(); return; }
    setCar(geo.me);
    if (was && distM(was, geo.me) > 100) toast('Отметка машины переставлена', { ms: 12000, action: 'Вернуть прежнюю', onAction: () => restoreCar(was) });
    else toast('Машина отмечена — «К машине» над картой', 4000);
    return;
  }
  geo.carPending = Date.now();
  geoStart({});
  toast('Отмечу машину, как только GPS найдёт место', 4000);
}
// To the car: along the track when it began at the car and the boat is not next to it — through the reeds there is
// no straight way (owner, 26.09.2026) — and the last metres straight; otherwise straight.
function goToCar() {
  const c = state.car;
  if (!c) return;
  const car = { lat: c.lat, lon: c.lon, title: 'Машина' };
  const t = carTrack();
  if (t && !(geo.me && distM(geo.me, c) < 300)) startRetrace(t, { title: 'К машине по треку', then: car });
  else startNav(car);
}
function openCarCard(opts = {}) {
  const c = state.car;
  if (!c) return;
  openCard({
    key: 'car', title: 'Машина', sub: `отмечена ${fmtDay(c.t)} в ${fmtTime(c.t)}`,
    focus: { lat: c.lat, lon: c.lon },
    body: () => `${fromMeLine(c)}
      <div class="card-actions">
        <button type="button" class="btn main" data-act="car-go">${ic('navigation')}К машине</button>
      </div>
      <div class="card"><div class="coord">${fmtDec(c.lat, c.lon)}</div><div class="coord">${fmtDM(c.lat, c.lon)}</div></div>
      <div class="btns"><button type="button" class="btn small ghost" data-act="car-here">${ic('my-location')}Переставить сюда</button><button type="button" class="btn small textdanger" data-act="car-del">${ic('delete')}Убрать отметку</button></div>
      <p class="small muted">Отметка хранится только в этом телефоне.</p>`,
    onShow: () => selectRing(c.lat, c.lon),
    onClose: () => layers.select.clearLayers(),
  }, opts);
}

/* ---------- my depths: echo-sounder readings in marks, and imported soundings (CSV / GPX) ---------- */
// A separate small database, so the tracks database never needs an upgrade.
const depthSets = {
  p: null, list: [],
  open() {
    if (!this.p) this.p = new Promise((res, rej) => {
      if (!('indexedDB' in window)) { rej(new Error('no indexedDB')); return; }
      const r = indexedDB.open('ladoga-depths', 1);
      r.onupgradeneeded = () => { if (!r.result.objectStoreNames.contains('sets')) r.result.createObjectStore('sets', { keyPath: 'id' }); };
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    });
    return this.p;
  },
  async run(mode, fn) {
    const db = await this.open();
    return new Promise((res, rej) => {
      const tx = db.transaction('sets', mode);
      const q = fn(tx.objectStore('sets'));
      tx.oncomplete = () => res(q?.result);
      tx.onerror = () => rej(tx.error);
      tx.onabort = () => rej(tx.error);
    });
  },
  async load() { try { this.list = (await this.run('readonly', (s) => s.getAll())) || []; } catch { this.list = []; } this.list.sort((a, b) => b.t - a.t); },
  put(x) { return this.run('readwrite', (s) => s.put(x)).catch(() => toast('Не удалось сохранить замеры в телефоне')); },
  del(id) { return this.run('readwrite', (s) => s.delete(id)).catch(() => {}); },
};
// All my depth readings as label points: imported soundings and marks with a depth.
function myDepthPoints() {
  const out = [];
  for (const s of depthSets.list) for (const [lat, lon, m] of s.pts) out.push({ lat, lon, m });
  for (const p of state.mine) if (p.depth != null && Number.isFinite(+p.depth)) out.push({ lat: p.lat, lon: p.lon, m: +p.depth });
  return out;
}
const parseDepth = (v) => { const x = parseFloat(String(v ?? '').replace(',', '.')); return Number.isFinite(x) && x >= 0 && x < 250 ? Math.round(x * 10) / 10 : null; };
// CSV from a sonar app (Deeper and others): columns latitude / longitude / depth in any order and language,
// or just three numbers per line. Feet are converted; readings closer than ~10 m are averaged.
function parseDepthCsv(text) {
  const lines = String(text).split(/\r?\n/).filter((l) => l.trim());
  if (!lines.length) return [];
  const delim = [';', '\t', ','].find((d) => lines[0].includes(d)) || ',';
  const split = (l) => l.split(delim).map((x) => x.trim().replace(/^"|"$/g, ''));
  let head = split(lines[0]).map((h) => h.toLowerCase());
  const col = (...names) => head.findIndex((h) => names.some((n) => h === n || h.startsWith(n)));
  let iLat = col('latitude', 'lat', 'широта'), iLon = col('longitude', 'lon', 'lng', 'долгота'), iDep = col('depth', 'глубина', 'water depth', 'z');
  let start = 1;
  if (iLat < 0 || iLon < 0 || iDep < 0) {
    const first = split(lines[0]).map((x) => parseFloat(x.replace(',', '.')));
    if (first.length >= 3 && first.slice(0, 3).every(Number.isFinite)) { iLat = 0; iLon = 1; iDep = 2; start = 0; head = []; } else return [];
  }
  const feet = /ft|feet|фут/.test(head[iDep] || '');
  const cells = new Map();
  for (let i = start; i < lines.length; i++) {
    const c = split(lines[i]);
    const lat = parseFloat(String(c[iLat]).replace(',', '.')), lon = parseFloat(String(c[iLon]).replace(',', '.'));
    let dep = parseFloat(String(c[iDep]).replace(',', '.'));
    if (!Number.isFinite(lat) || !Number.isFinite(lon) || !Number.isFinite(dep)) continue;
    if (feet) dep *= 0.3048;
    dep = Math.abs(dep);
    if (dep > 250 || !MAX_BOUNDS.contains([lat, lon])) continue;
    const key = `${Math.round(lat / 0.00009)}:${Math.round(lon / 0.00018)}`;
    const cell = cells.get(key) || { lat: 0, lon: 0, d: 0, n: 0 };
    cell.lat += lat; cell.lon += lon; cell.d += dep; cell.n += 1;
    cells.set(key, cell);
  }
  return [...cells.values()].map((c) => [+(c.lat / c.n).toFixed(6), +(c.lon / c.n).toFixed(6), Math.round((c.d / c.n) * 10) / 10]);
}
async function addDepthSet(name, pts) {
  if (!pts.length) return null;
  const set = { id: `d${Date.now()}`, name, t: Date.now(), n: pts.length, pts };
  depthSets.list.unshift(set);
  await depthSets.put(set);
  state.overlays.myDepth = true; applyOverlays();
  return set;
}
function depthSetBounds(set) { return L.latLngBounds(set.pts.map((p) => [p[0], p[1]])); }

/* ---------- GPX in and out: points and tracks from a Garmin, Navionics, OsmAnd…; one backup file ---------- */
function pickGpx() {
  const inp = Object.assign(document.createElement('input'), { type: 'file' });
  // iPhone greys out .gpx when a type filter is set: no filter there.
  if (!platformInfo().iOS) inp.accept = '.gpx,.csv,.txt,application/gpx+xml,application/xml,text/xml,text/csv,text/plain';
  inp.onchange = () => { if (inp.files?.[0]) importFile(inp.files[0]); };
  inp.click();
}
// GPX (points, tracks, depths inside) or CSV (sonar soundings).
function importFile(file) {
  const reader = new FileReader();
  reader.onload = async () => {
    const text = String(reader.result || '');
    if (/^\s*</.test(text)) { importGpxText(text, file.name); return; }
    const pts = parseDepthCsv(text);
    if (!pts.length) { toast('В файле нет глубин этого района. Нужны столбцы: широта, долгота, глубина', 7000); return; }
    const set = await addDepthSet(file.name.replace(/\.(csv|txt)$/i, ''), pts);
    refreshPage('me');
    toast(`Загружено ${set.n} ${plural(set.n, 'замер', 'замера', 'замеров')} глубины — слой «Мои замеры глубин»`, { action: 'Показать', onAction: () => { setFollowFree(); map.fitBounds(depthSetBounds(set), fitPadding(16)); } });
  };
  reader.readAsText(file);
}
const OWN_DEPTH = /(?:^|; )глубина ([\d.,]+) м$/;
const TAG_BY_TYPE = Object.fromEntries(Object.entries(TAGS).map(([k, t]) => [t.label.toLowerCase(), k]));
function importGpxText(text, fileName) {
  const file = { name: fileName };
  {
    try {
      const doc = new DOMParser().parseFromString(text, 'application/xml');
      if (doc.getElementsByTagName('parsererror').length) throw new Error('bad xml');
      const txt = (el, tag) => el.getElementsByTagName(tag)[0]?.textContent?.trim() || '';
      const inArea = (lat, lon) => Number.isFinite(lat) && Number.isFinite(lon) && MAX_BOUNDS.contains([lat, lon]);
      let nPts = 0, nTrk = 0, outside = 0, had = 0;
      const soundings = [];
      // Depth in a waypoint or track point: <depth>, Garmin <gpxx:Depth>, OsmAnd/Locus extensions.
      const gpxDepth = (el) => {
        const hit = [...el.getElementsByTagName('*')].find((x) => /^(depth|gpxx:depth|gpxtpx:depth)$/i.test(x.localName || x.nodeName) || /depth$/i.test(x.localName || ''));
        return hit ? parseDepth(hit.textContent) : null;
      };
      const seen = new Set(state.mine.map((p) => `${p.lat.toFixed(5)},${p.lon.toFixed(5)}`));
      for (const w of doc.getElementsByTagName('wpt')) {
        const lat = +w.getAttribute('lat'), lon = +w.getAttribute('lon');
        if (!inArea(lat, lon)) { outside += 1; continue; }
        const key = `${lat.toFixed(5)},${lon.toFixed(5)}`;
        if (seen.has(key)) { had += 1; continue; }
        seen.add(key);
        const about = txt(w, 'desc') || txt(w, 'cmt');
        state.mine.push({ id: `m${Date.now()}${nPts}${Math.random().toString(36).slice(2, 5)}`, lat: +lat.toFixed(6), lon: +lon.toFixed(6), name: txt(w, 'name') || 'Точка из GPX', t: Date.parse(txt(w, 'time')) || Date.now(), tag: TAG_BY_TYPE[txt(w, 'type').toLowerCase()] || 'other', trackId: null, note: about.replace(OWN_DEPTH, ''), depth: gpxDepth(w) ?? (OWN_DEPTH.test(about) ? parseDepth(about.match(OWN_DEPTH)[1]) : null) });
        nPts += 1;
      }
      for (const el of [...doc.getElementsByTagName('trk'), ...doc.getElementsByTagName('rte')]) {
        const lists = el.tagName === 'rte' ? [el.getElementsByTagName('rtept')] : [...el.getElementsByTagName('trkseg')].map((sg) => sg.getElementsByTagName('trkpt'));
        const segs = [];
        for (const pts of lists) {
          const seg = [];
          for (const p of pts) {
            const lat = +p.getAttribute('lat'), lon = +p.getAttribute('lon');
            if (!inArea(lat, lon)) continue;
            seg.push([+lat.toFixed(6), +lon.toFixed(6), Date.parse(txt(p, 'time')) || 0, null, null]);
            const dp = gpxDepth(p);
            if (dp != null) soundings.push([+lat.toFixed(6), +lon.toFixed(6), dp]);
          }
          if (seg.length > 1) segs.push(seg);
        }
        if (!segs.length) continue;
        let dist = 0;
        for (const sg of segs) for (let i = 1; i < sg.length; i++) dist += distM({ lat: sg[i - 1][0], lon: sg[i - 1][1] }, { lat: sg[i][0], lon: sg[i][1] });
        const times = segs.flat().map((p) => p[2]).filter(Boolean);
        const start = times.length ? Math.min(...times) : Date.now(), end = times.length ? Math.max(...times) : start;
        // The same file once more, or a copy taken on this very phone: the track is here already.
        const mark = (sgs) => { const f = sgs.filter((sg) => sg.length > 1).flat(), a = f[0], z = f[f.length - 1]; return f.length ? [f.length, a[0].toFixed(5), a[1].toFixed(5), z[0].toFixed(5), z[1].toFixed(5)].join() : ''; };
        const same = mark(segs);
        if (trk.list.some((x) => x.segs && mark(x.segs) === same)) { had += 1; continue; }
        const t = { id: `t${Date.now()}${nTrk}`, name: txt(el, 'name') || file.name.replace(/\.gpx$/i, ''), state: 'done', start, end, dist, dur: end - start, moving: 0, vmax: 0, segs, color: TRACK_COLOR, imported: true };
        trk.list.push(t); trackStore.put(t);
        nTrk += 1;
      }
      trk.list.sort((a, b) => b.start - a.start);
      saveMine(); drawMine();
      if (nTrk && !state.overlays.tracks) { state.overlays.tracks = true; applyOverlays(); }
      drawSavedTracks();
      if (soundings.length) addDepthSet(`Глубины из ${file.name.replace(/\.gpx$/i, '')}`, soundings).then(() => refreshPage('me'));
      refreshPage('me');
      toast(nPts || nTrk ? `Загружено: ${nPts} ${plural(nPts, 'точка', 'точки', 'точек')}, ${nTrk} ${plural(nTrk, 'трек', 'трека', 'треков')}${soundings.length ? `, ${soundings.length} ${plural(soundings.length, 'замер', 'замера', 'замеров')} глубины` : ''}${had ? `; уже были здесь: ${had}` : ''}${outside ? `; вне района пропущено ${outside}` : ''}` : had ? 'Всё из этого файла уже есть в программе' : 'В файле нет точек и треков этого района', 6000);
    } catch { toast('Не удалось прочитать файл — нужен GPX или CSV', 5000); }
  }
}
// What else is known of my point goes into its description: any sonar shows it, and this program reads the depth back.
function mineDesc(p) {
  return [p.note, p.ice ? `лёд ${p.ice.cm ?? '?'} см${p.ice.kind ? `, ${p.ice.kind}` : ''}${p.ice.water ? ', вода на льду' : ''}` : '', p.depth != null ? `глубина ${p.depth} м` : ''].filter(Boolean).join('; ');
}
// Everything of mine in one GPX: a backup, or to carry over to a sonar / another phone.
function backupGpx() {
  const done = trk.list.filter((t) => t !== trk.cur);
  const desc = mineDesc;
  const wpts = state.mine.map((p) => `<wpt lat="${p.lat}" lon="${p.lon}">${p.t ? `<time>${new Date(p.t).toISOString()}</time>` : ''}<name>${xmlEsc(p.name)}</name>${desc(p) ? `<desc>${xmlEsc(desc(p))}</desc>` : ''}<type>${xmlEsc((TAGS[p.tag] || TAGS.other).label)}</type></wpt>`).join('\n');
  const trks = done.map((t) => `<trk><name>${xmlEsc(t.name || defaultTrackName(t))}</name>\n${t.segs.filter((sg) => sg.length).map((sg) => `<trkseg>\n${sg.map((p) => `<trkpt lat="${p[0]}" lon="${p[1]}">${p[2] ? `<time>${new Date(p[2]).toISOString()}</time>` : ''}</trkpt>`).join('\n')}\n</trkseg>`).join('\n')}\n</trk>`).join('\n');
  shareFile(`ladoga_moe_${fileStamp()}.gpx`, `<?xml version="1.0" encoding="UTF-8"?>\n<gpx version="1.1" creator="ladoga-fishing-map" xmlns="http://www.topografix.com/GPX/1/1">\n${wpts}\n${trks}\n</gpx>\n`);
}

/* ---------- start-up: load, migrate the old single track, offer to continue a broken recording ---------- */
async function loadTracks() {
  let list = [];
  try { list = await trackStore.all(); } catch { list = []; }
  const old = store.get('ladoga-track-v1', null);
  if (old && Array.isArray(old.pts) && old.pts.length > 1) {
    const pts = old.pts;
    const t = { id: `t${pts[0][2] || Date.now()}`, name: `Трек из прошлой версии, ${fmtDay(pts[0][2] || Date.now())}`, state: 'done', start: pts[0][2] || Date.now(), end: pts[pts.length - 1][2] || Date.now(), dist: 0, dur: 0, moving: 0, vmax: 0, segs: [pts.map((p) => [p[0], p[1], p[2], null, null])], color: TRACK_COLOR };
    for (let i = 1; i < pts.length; i++) t.dist += distM({ lat: pts[i - 1][0], lon: pts[i - 1][1] }, { lat: pts[i][0], lon: pts[i][1] });
    t.dur = t.end - t.start;
    list.push(t);
    try { await trackStore.put(t); } catch { /* ignore */ }
  }
  if (old) { try { localStorage.removeItem('ladoga-track-v1'); } catch { /* ignore */ } }
  list.sort((a, b) => b.start - a.start);
  trk.list = list;
  const open = list.find((x) => x.state === 'rec' || x.state === 'paused');
  if (open) {
    trk.cur = open; trk.durBefore = open.dur || 0; trk.activeSince = 0;
    const was = open.state;
    open.state = 'paused';
    showNotice({
      cut: was === 'rec',
      text: was === 'rec' ? `Запись трека прервалась в ${fmtTime(open.end)} — приложение закрылось.` : `Трек на паузе с ${fmtTime(open.end)}.`,
      actions: [['Продолжить запись', () => resumeRec(), true], ['Сохранить трек', () => openSaveSheet()]],
    });
  }
  drawCurTrack(); drawSavedTracks(); updateTrackUi();
  await depthSets.load();
  if (depthSets.list.length) applyOverlays();
}

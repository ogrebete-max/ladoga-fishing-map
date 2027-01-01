'use strict';

/* Ладога · рыболовная карта — location, follow, compass, map rotation and navigation to a point
   (design/UX_SPEC.md §7–8). The map holds on to the boat the way a car navigator or a Garmin plotter does:
   ◎ cycles free → north up → course up; a drag frees the map, and in navigation it comes back by itself. */

// Magnetic declination in the south of Ladoga (WMM2025, 60.2° N 32.2° E, 2026): about 12° east.
// The compass points to magnetic north; the map and GPS course to true north.
const DECLINATION = 12;

const geo = {
  watchId: null, me: null, hist: [], sog: null, cog: null, cogT: 0, cogVec: null,
  heading: null, headingT: 0, headVec: null, hasCompass: false, compassOn: false, compassAcc: null,
  follow: 'free', wantFollow: null, searching: false, error: null, iconKey: '',
  rotT: 0, progZoom: false, fastSince: 0, hiddenAt: 0, pressed: false, restartT: 0,
};
const nav = {
  on: false, target: null, start: null, d: null, brg: null, arrived: false, arriveT: 0, hold: false,
  zSpeed: 17, zoomCand: null, zoomCandT: 0, autoZoomPaused: false, firstPlace: true, lastTouch: 0, followBefore: null,
  offSince: 0, offCourse: null, hazard: null, hazardSeen: {}, banner: '', depth: null, depthT: 0, left: null, leftT: 0,
  audio: null, lastFields: 0, trail: [], said: {},
};

/* ---------- demo: a boat going to the Varetsky banks, to try the navigator at home ---------- */
// The route runs over 3–5 m of water north of Птинов: a shallow bank ahead, a leg off course, then arrival.
const DEMO = { on: false, timer: null, speed: 10, route: [[60.2835, 32.0845], [60.2870, 32.0835], [60.2905, 32.0955], [60.2907, 32.0985], [60.298, 32.107]], seg: 0, pos: null, t: 0 };
function destPoint(p, brg, d) {
  const lat = p.lat + (d * Math.cos(toRad(brg))) / 111320;
  return { lat, lon: p.lon + (d * Math.sin(toRad(brg))) / (111320 * Math.cos(toRad(lat))) };
}
function startDemo() {
  if (nav.on) { toast('Сначала завершите навигацию'); return; }
  if (geo.watchId != null && geo.watchId !== 'demo') gps.clear(geo.watchId);
  Object.assign(geo, { watchId: 'demo', me: null, hist: [], sog: null, cog: null, cogVec: null, fastSince: 0, courseRot: false });
  layers.me.clearLayers();
  Object.assign(DEMO, { on: true, seg: 0, t: 0, pos: { lat: DEMO.route[0][0], lon: DEMO.route[0][1] } });
  $('#demoTag').hidden = false;
  startNav({ lat: 60.298, lon: 32.107, title: 'Варецкие банки · демо' });
  clearInterval(DEMO.timer);
  DEMO.timer = setInterval(demoTick, 1000);
  demoTick();
}
function demoTick() {
  if (!DEMO.on) return;
  let step = DEMO.speed, hdg = 0, speed = DEMO.speed;
  if (DEMO.seg < DEMO.route.length - 1) {
    while (step > 0 && DEMO.seg < DEMO.route.length - 1) {
      const to = { lat: DEMO.route[DEMO.seg + 1][0], lon: DEMO.route[DEMO.seg + 1][1] };
      const d = distM(DEMO.pos, to);
      hdg = bearing(DEMO.pos, to);
      if (d <= step) { DEMO.pos = to; step -= d; DEMO.seg += 1; } else { DEMO.pos = destPoint(DEMO.pos, hdg, step); step = 0; }
    }
  } else {
    // At the point: a slow drift in a circle, to show «держу точку» and the drift.
    DEMO.t += 1; hdg = (DEMO.t * 8) % 360; speed = 0.4;
    DEMO.pos = destPoint(DEMO.pos, hdg, 0.4);
  }
  onFix({ coords: { latitude: DEMO.pos.lat, longitude: DEMO.pos.lon, accuracy: 4, speed, heading: hdg }, timestamp: Date.now() });
}
function stopDemo() {
  if (!DEMO.on) return;
  clearInterval(DEMO.timer);
  DEMO.on = false;
  $('#demoTag').hidden = true;
  if (geo.watchId === 'demo') { geo.watchId = null; geo.me = null; geo.sog = null; geo.cog = null; layers.me.clearLayers(); }
  if (geo.follow !== 'free') setFollow('free');
  updateLocateBtn();
  toast('Демо закончено');
}

/* ---------- the dark screen: recording and navigation go on, the OLED screen spends almost nothing ---------- */
const saver = { on: false, tapT: 0, pendingT: 0 };
function showSaver() {
  if (saver.on) return;
  const top = topLayer();
  if (top?.kind === 'modal') {
    // Called from a sheet: the sheet closes through Back first, and the screen goes dark once it has
    // (the popstate of that Back must not wake it at once — ui.js asks saverAfterBack()).
    if (top.attached) { saver.pendingT = Date.now(); closeTop(); return; }
    closeTop();
  }
  saver.on = true;
  const el = document.createElement('div');
  el.className = 'saver'; el.id = 'saver';
  el.innerHTML = '<b id="saverMain"></b><span id="saverSub"></span><small>Экран почти не тратит заряд, GPS и голос работают. Вернуть карту — нажмите и держите секунду.<br>Не блокируйте телефон кнопкой: тогда телефон останавливает приложение.</small>';
  logEvent('saver_on');
  // A long press, not a double tap: a phone in a pocket or a glove taps twice by itself.
  el.addEventListener('pointerdown', () => { clearTimeout(saver.holdT); saver.holdT = setTimeout(hideSaver, 900); });
  for (const ev of ['pointerup', 'pointercancel', 'pointerleave']) el.addEventListener(ev, () => clearTimeout(saver.holdT));
  document.body.appendChild(el);
  map.getContainer().style.visibility = 'hidden';
  updateSaver();
}
// The Back that closed the sheet under «Погасить экран»: true once, within 2 s of the tap.
function saverAfterBack() {
  const t = saver.pendingT;
  saver.pendingT = 0;
  return !!t && Date.now() - t < 2000;
}
function hideSaver() {
  if (!saver.on) return;
  saver.on = false;
  $('#saver')?.remove();
  map.getContainer().style.visibility = '';
  map.invalidateSize();
  if (geo.follow !== 'free' && geo.me) placeBoat(null, false);
}
function updateSaver() {
  if (!saver.on) return;
  const me = geo.me, t = trk.cur;
  let main = '', sub = '';
  if (nav.on) {
    main = me ? (nav.hold ? `Снос ${Math.round(nav.d || 0)} м` : fmtDist(nav.retrace ? nav.retrace.left : nav.d ?? distM(me, nav.target))) : '—';
    sub = me ? `на ${deg0(nav.brg ?? bearing(me, nav.target))}° ${rumb(nav.brg ?? 0)} · ${speedValue(geo.sog)} ${speedUnit()}` : 'Жду GPS';
    if (me && Date.now() - me.t > 15000) sub = `Нет GPS ${fmtClock(Date.now() - me.t)} — место старое`;
  } else if (t) {
    main = fmtClock(trackDur(t));
    sub = `Запись · ${fmtDist(t.dist)} · ${me ? `GPS ±${Math.round(me.acc)} м` : 'жду GPS'}`;
  } else if (guard.on) {
    main = guard.blind ? 'нет GPS' : guard.w.anchor ? `${Math.round(guard.w.d)} м` : '…';
    sub = guard.blind ? 'Сторож не видит спутников — следите сами' : guard.w.anchor ? `Сторож: от места · тревога после ${guard.r} м` : 'Сторож запоминает место';
  } else { hideSaver(); return; }
  $('#saverMain').textContent = main;
  $('#saverSub').textContent = sub;
}

/* ---------- position ---------- */
// Every GPS request goes through here. In a browser it is navigator.geolocation; an app build for iPhone/Android
// (a Capacitor shell with background location — the only way to keep a track with the phone locked) puts its own
// object with the same three calls into window.LadogaNative.gps, and nothing else in the app changes.
const gps = {
  src: () => window.LadogaNative?.gps || navigator.geolocation,
  watch: (ok, err, opts) => gps.src().watchPosition(ok, err, opts),
  once: (ok, err, opts) => gps.src().getCurrentPosition(ok, err, opts),
  clear: (id) => gps.src().clearWatch(id),
};
function geoStart({ follow = null } = {}) {
  if (!navigator.geolocation) { showLocationHelp('unsupported'); return false; }
  if (follow) geo.wantFollow = follow;
  if (geo.watchId != null) { if (geo.me && geo.wantFollow) applyWantFollow(); return true; } // also the demo
  if (platformInfo().inApp && !store.get('ladoga-inapp-warned', false)) { store.set('ladoga-inapp-warned', true); showLocationHelp('inapp'); }
  geo.searching = true; geo.error = null;
  // A quick coarse fix first (Safari answers it in a second or two from Wi‑Fi), then a high-accuracy watch
  // without a timeout: on the water GPS may need a minute.
  gps.once(onFix, onGeoError, { enableHighAccuracy: false, maximumAge: 120000, timeout: 15000 });
  geo.watchId = gps.watch(onFix, onGeoError, { enableHighAccuracy: true, maximumAge: 1000 });
  store.set('ladoga-geo-on', true);
  if (!geo.me) toast(isIOS() ? 'Определяю, где вы… iPhone спросит — выберите «При использовании приложения», тогда он не будет спрашивать каждый раз' : 'Определяю, где вы… Если телефон спросит — разрешите геопозицию', 5000);
  updateLocateBtn();
  logEvent('geo_start');
  return true;
}
function restartWatch() {
  if (geo.watchId == null || geo.watchId === 'demo') return;
  gps.clear(geo.watchId);
  geo.watchId = gps.watch(onFix, onGeoError, { enableHighAccuracy: true, maximumAge: 1000 });
  geo.restartT = Date.now();
}
const isIOS = () => /iP(hone|ad|od)/.test(navigator.userAgent) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
// At launch: GPS comes on by itself only if the phone already allows it for good (no question on the screen), and
// only for someone who used it last time. Nothing is shown by itself when it does not: an iPhone answers «prompt» here
// even after «При использовании приложения», and the sheet about it came up again and again (the owner, 24.12.2026:
// «постоянно вылезает»). It is in the settings, «Геопозиция», for whoever wants it.
async function geoAutoStart() {
  let st = '';
  try { st = (await navigator.permissions?.query({ name: 'geolocation' }))?.state || ''; } catch { /* old Safari */ }
  logEvent('geo_permission', { state: st || 'unknown' });
  if (st === 'granted' && store.get('ladoga-geo-on', false) && geo.watchId == null) geoStart({});
}
function geoRestart() {
  if (DEMO.on) stopDemo();
  if (geo.watchId != null && geo.watchId !== 'demo') gps.clear(geo.watchId);
  geo.watchId = null;
  geoStart({ follow: geo.follow !== 'free' ? geo.follow : 'north' });
}
function geoStop() {
  if (DEMO.on) stopDemo();
  if (geo.watchId != null && geo.watchId !== 'demo') gps.clear(geo.watchId);
  geo.watchId = null; geo.me = null; geo.searching = false; geo.sog = null; geo.cog = null; geo.hist = [];
  layers.me.clearLayers();
  setFollow('free');
  updateLocateBtn(); renderChips();
}
/* When this place was found. A saved one (the quick answer of a phone may be two minutes old, the first after unlocking
   much older) was stamped «now»: the car was marked by it, and «±5 м» stood by a place left long ago (26.12.2026).
   A phone whose clock differs from the satellites' gives the same difference with every fix: that is no age. */
const stamp = { ts: 0, lag: null, n: 0, off: 0 };
function fixAge(ts, now) {
  if (!ts || DEMO.on) return 0;
  const lag = now - ts;
  if (ts !== stamp.ts) {
    stamp.n = stamp.lag != null && Math.abs(lag - stamp.lag) < 3000 ? stamp.n + 1 : 0;
    if (stamp.n >= 2) stamp.off = lag;
    stamp.ts = ts; stamp.lag = lag;
  }
  const age = lag - stamp.off;
  return age > 10000 ? Math.min(age, 86400000) : 0;
}
function onFix(pos) {
  const c = pos.coords;
  const now = Date.now(), t = now - fixAge(pos.timestamp, now);
  const acc = c.accuracy || 9999;
  if (oldFix(pos)) { fixNo('old', { acc }, 0); return; }
  // The same fix once more (a saved copy handed out again): nothing new, and no zero speed out of it.
  if (geo.me && c.latitude === geo.me.lat && c.longitude === geo.me.lon && pos.timestamp && pos.timestamp === geo.me.ts) return;
  // A coarse Wi‑Fi fix must not overwrite a good GPS one that arrived a moment earlier.
  if (geo.me && acc > Math.max(50, geo.me.acc * 2) && t - geo.me.t < 10000) return;
  if (geo.me && !geo.me.est && t < geo.me.t - 10000) return; // older than what is on the map
  const p = { lat: c.latitude, lon: c.longitude, acc, t, ts: pos.timestamp || 0 };
  if (!fixGate(p)) return; // the phone towers, a jump of a jammed GPS: nogps.js
  const first = !geo.me;
  geo.searching = false; geo.error = null;
  if (acc <= 100) motion(p, c);
  geo.me = { ...p, sog: geo.sog, cog: geo.cog };
  afterFix();
  if (!towerPlace(p)) geo.hist.push(p); // from a mast 1,4 km off to the true place in a second was «458 км/ч, на восток»
  while (geo.hist.length > 2 && t - geo.hist[0].t > 30000) geo.hist.shift();
  logFix(p, c);
  // Turn the picture first, then move the boat: its glide to the new fix then runs in the new picture.
  if (geo.follow !== 'free' && !geo.pressed && !saver.on) applyRotation();
  drawMe();
  if (geo.wantFollow) applyWantFollow();
  else if (first && !nav.on && geo.follow === 'free') updateLocateBtn();
  if (nav.on) navOnFix(); else followMe();
  if (typeof trackOnFix === 'function') trackOnFix(geo.me);
  guardOnFix(geo.me);
  if (iceFall.wait) iceFallMark();
  if (geo.mobWait && now - t < 10000) mobFix(acc <= 50);
  updateCardLive();
  if (typeof sosRefresh === 'function') sosRefresh();
  updateLocateBtn();
  renderChips();
}
// Speed over ground and course over ground (§8.4). The speed is the phone's own (GPS Doppler), as it is: it is
// right at 5 and at 150 km/h. An iPhone says −1 when it does not know — that is «no value», not a speed (mixed into
// an average it pulled the figure down, worst at high speed). Without it: the way made over the last 4 s.
function motion(p, c) {
  let v = null;
  if (Number.isFinite(c.speed) && c.speed >= 0) v = c.speed;
  else {
    const ref = findHist(p.t, 4000, 12000);
    if (ref) v = distM(ref, p) < Math.max(ref.acc, p.acc) / 2 ? 0 : distM(ref, p) / ((p.t - ref.t) / 1000);
  }
  if (v != null) geo.sog = v;
  // Standing still: the wander of the fix is not speed.
  const ref5 = findHist(p.t, 5000, 15000);
  if (geo.sog != null && geo.sog * 3.6 < 1 && ref5 && distM(ref5, p) < p.acc) geo.sog = 0;
  // Course up starts after 3 s at 5 km/h or more and stops below 3 km/h: the picture does not swing at a drift.
  const kmh = (geo.sog || 0) * 3.6;
  if (kmh >= 5) { if (!geo.fastSince) geo.fastSince = p.t; if (p.t - geo.fastSince >= 3000) geo.courseRot = true; } else geo.fastSince = 0;
  if (kmh < 3) geo.courseRot = false;
  let h = null;
  // The phone's course is −1 or NaN when unknown (iPhone), the same as no value.
  if (geo.sog != null && geo.sog * 3.6 >= 3 && Number.isFinite(c.heading) && c.heading >= 0) h = c.heading;
  else {
    // From the nearest of the last places that is far enough for a direction: over ten seconds the arrow was late by five,
    // and a boat steered by it swung from side to side (26.12.2026). Never across a break: it showed the way made while
    // the phone was locked as the course.
    const far = Math.max(12, 2 * p.acc);
    let ref = null;
    for (let i = geo.hist.length - 1; i >= 0 && !ref && p.t - geo.hist[i].t <= 25000; i--) {
      if (i < geo.hist.length - 1 && geo.hist[i + 1].t - geo.hist[i].t > 12000) break;
      if (p.t - geo.hist[i].t >= 3000 && distM(geo.hist[i], p) > far) ref = geo.hist[i];
    }
    if (ref && p.t - geo.hist[geo.hist.length - 1].t <= 12000 && geo.sog != null && geo.sog * 3.6 >= 1) h = bearing(ref, p);
  }
  if (h != null) {
    const x = Math.sin(toRad(h)), y = Math.cos(toRad(h));
    if (!geo.cogVec || p.t - geo.cogT > 20000) geo.cogVec = { x, y };
    else { geo.cogVec.x += 0.3 * (x - geo.cogVec.x); geo.cogVec.y += 0.3 * (y - geo.cogVec.y); }
    geo.cog = (Math.atan2(geo.cogVec.x, geo.cogVec.y) * 180 / Math.PI + 360) % 360;
    geo.cogT = p.t;
  }
}
// The last place at least `age` old, but not older than `max`: after a lock the one before it says nothing of now.
function findHist(t, age, max) {
  for (let i = geo.hist.length - 1; i >= 0; i--) if (t - geo.hist[i].t >= age) return t - geo.hist[i].t <= max ? geo.hist[i] : null;
  return null;
}
const courseValid = () => geo.cog != null && geo.sog != null && geo.sog * 3.6 >= 3 && Date.now() - geo.cogT < 15000;
const compassFresh = () => geo.compassOn && geo.heading != null && Date.now() - geo.headingT < 3000 && !(geo.compassAcc < 0); // −1: an iPhone does not know
// What the boat is pointing at: the GPS course when moving, the compass when standing (if allowed).
function headingNow() {
  if (courseValid()) return { h: geo.cog, src: 'gps' };
  if (compassFresh()) return { h: geo.heading, src: 'compass' };
  return null;
}
function onGeoError(err) {
  geo.error = err.code;
  if (err.code === 1) {
    const wasOn = geo.watchId != null;
    geoStop();
    if (typeof trackDenied === 'function') trackDenied();
    if (wasOn || nav.on) showLocationHelp(platformInfo().inApp ? 'inapp' : 'denied');
  } else if (!geo.me) {
    // POSITION_UNAVAILABLE or TIMEOUT: the watch keeps running and answers once the phone finds itself.
    toast(err.code === 3 ? 'GPS пока ищет спутники. На открытом месте это до минуты' : 'Телефон пока не знает, где он: проверьте, что геолокация включена', 5000);
  }
  updateLocateBtn();
}

/* ---------- compass ---------- */
function compassNeedsPermission() { return typeof DeviceOrientationEvent !== 'undefined' && typeof DeviceOrientationEvent.requestPermission === 'function'; }
const canCompass = () => geo.hasCompass || compassNeedsPermission();
// Call from a tap: iOS asks the user only inside a gesture.
function enableCompass() {
  if (geo.compassOn) return Promise.resolve(true);
  const done = (ok) => {
    if (ok) {
      geo.compassOn = true;
      if (!store.get('ladoga-compass-warned', false)) { store.set('ladoga-compass-warned', true); toast('Компас сбивают мотор, стальной корпус и магнитный держатель', 5000); }
    }
    return ok;
  };
  if (!compassNeedsPermission()) return Promise.resolve(done(true));
  try {
    return DeviceOrientationEvent.requestPermission().then((r) => done(r === 'granted'), () => done(false));
  } catch { return Promise.resolve(false); }
}
let orientFrame = 0;
// Where the person looks, degrees from the magnetic north: the way the top of the screen points and the way through the
// screen, added up. By alpha alone a phone held nearly upright and a little aslant was 45° out (26.12.2026).
function facing(alpha, beta, gamma, angle) {
  const [a, b, g, s] = [alpha, beta, gamma, angle].map(toRad);
  const yx = -Math.cos(b) * Math.sin(a), yy = Math.cos(b) * Math.cos(a);
  const xx = Math.cos(a) * Math.cos(g) - Math.sin(a) * Math.sin(b) * Math.sin(g), xy = Math.sin(a) * Math.cos(g) + Math.cos(a) * Math.sin(b) * Math.sin(g);
  const zx = Math.cos(a) * Math.sin(g) + Math.sin(a) * Math.sin(b) * Math.cos(g), zy = Math.sin(a) * Math.sin(g) - Math.cos(a) * Math.sin(b) * Math.cos(g);
  const e = yx * Math.cos(s) + xx * Math.sin(s) - zx, n = yy * Math.cos(s) + xy * Math.sin(s) - zy;
  return Math.hypot(e, n) < 0.2 ? null : (Math.atan2(e, n) * 180 / Math.PI + 360) % 360;
}
function onOrientation(e) {
  let h = null;
  const screenAngle = (screen.orientation && screen.orientation.angle) || window.orientation || 0;
  if (typeof e.webkitCompassHeading === 'number' && e.webkitCompassHeading >= 0) { h = e.webkitCompassHeading + screenAngle; geo.compassAcc = e.webkitCompassAccuracy; }
  else if ((e.absolute || e.type === 'deviceorientationabsolute') && typeof e.alpha === 'number') h = facing(e.alpha, e.beta || 0, e.gamma || 0, screenAngle);
  if (h == null) return;
  geo.hasCompass = true;
  const hdg = (h + DECLINATION + 360) % 360;
  const x = Math.sin(toRad(hdg)), y = Math.cos(toRad(hdg));
  if (!geo.headVec || Date.now() - geo.headingT > 2000) geo.headVec = { x, y };
  else { geo.headVec.x += 0.25 * (x - geo.headVec.x); geo.headVec.y += 0.25 * (y - geo.headVec.y); }
  geo.heading = (Math.atan2(geo.headVec.x, geo.headVec.y) * 180 / Math.PI + 360) % 360;
  geo.headingT = Date.now();
  if (!geo.compassOn || orientFrame) return;
  orientFrame = requestAnimationFrame(() => {
    orientFrame = 0;
    refreshMeIcon();
    if (!geo.pressed && (geo.follow === 'compass' || (geo.follow === 'course' && !geo.courseRot))) { applyRotation(); placeBoat(null, false); }
    if (nav.on) updateNavArrow();
  });
}
window.addEventListener('deviceorientationabsolute', onOrientation);
window.addEventListener('deviceorientation', onOrientation);

/* ---------- the «me» marker: a dot with a direction cone; in navigation a boat arrow ---------- */
// Made with its own icon: the default one would first ask for vendor/images/marker-icon.png (there is none).
const meMarker = L.marker([0, 0], { icon: meIcon('dot'), interactive: false, keyboard: false, rotateWithView: true, rotation: 0, zIndexOffset: 1000 });
const meCircle = L.circle([0, 0], { radius: 1, color: '#1c7ed6', weight: 1, fillOpacity: 0.14, interactive: false });
// `glide`: the icon moves to a new fix in 0.9 s (CSS), in step with the map that glides under it (placeBoat).
function meIcon(kind, stale, cone) {
  if (kind === 'boat') return L.divIcon({ className: `boat glide${stale ? ' stale' : ''}`, html: '<svg viewBox="0 0 100 100"><path d="M50 6 82 90 50 71 18 90Z"/></svg>', iconSize: [32, 32], iconAnchor: [16, 16] });
  return L.divIcon({ className: 'glide', html: `<div class="me-wrap${stale ? ' stale' : ''}">${cone ? '<div class="me-cone"></div>' : ''}<div class="me-dot"></div></div>`, iconSize: [60, 60], iconAnchor: [30, 30] });
}
function drawMe() {
  const me = geo.me;
  if (!me) return;
  if (!layers.me.hasLayer(meMarker)) { geo.iconKey = ''; meCircle.addTo(layers.me); meMarker.addTo(layers.me); }
  meMarker.setLatLng([me.lat, me.lon]);
  // The error circle cannot glide with the boat; while the map follows and the fix is good it is not needed.
  const hideCircle = geo.follow !== 'free' && me.acc <= 25 && !me.est;
  meCircle.setLatLng([me.lat, me.lon]).setRadius(me.acc || 1).setStyle({ opacity: hideCircle ? 0 : 1, fillOpacity: hideCircle ? 0 : 0.14, dashArray: me.est ? '6 8' : null });
  refreshMeIcon();
}
function refreshMeIcon() {
  if (!geo.me || !layers.me.hasLayer(meMarker)) return;
  const stale = Date.now() - geo.me.t > 10000;
  const hd = headingNow();
  const kind = nav.on ? 'boat' : 'dot';
  const key = `${kind}|${stale}|${hd ? 1 : 0}`;
  if (key !== geo.iconKey) { geo.iconKey = key; meMarker.setIcon(meIcon(kind, stale, !!hd)); }
  const rot = hd ? hd.h : (geo.cog ?? 0);
  if (Math.abs(angleDiff((meMarker.options.rotation || 0) * 180 / Math.PI, rot)) > 1) meMarker.setRotation(toRad(rot));
}

/* ---------- follow: ◎ free → north up → course up ---------- */
function setFollow(mode) {
  geo.follow = mode;
  const f = mode !== 'free';
  if (mode === 'north' && map.getBearing() !== 0) map.setBearing(0);
  if (f && geo.me) { applyRotation(true); placeBoat(null, true); }
  updateLocateBtn(); updateCompassBtn(); refreshMeIcon(); drawMe();
  if (nav.on) updateRecenter();
}
function setFollowFree() { if (!nav.on && geo.follow !== 'free') setFollow('free'); }
function applyWantFollow() {
  const want = geo.wantFollow;
  geo.wantFollow = null;
  if (!geo.me) return;
  if (!nav.on && map.getZoom() < 13) map.setView([geo.me.lat, geo.me.lon], 15, { animate: false });
  setFollow(want);
}
function followMe() {
  if (!geo.me || geo.follow === 'free' || saver.on) return;
  applyRotation();
  placeBoat(null);
}
function onLocateClick() {
  if (geo.watchId == null) { geoStart({ follow: 'north' }); return; }
  if (!geo.me) { geo.wantFollow = 'north'; toast('Ищу спутники… На открытом месте это до минуты'); return; }
  if (geo.follow === 'free') { setFollow('north'); return; }
  if (geo.follow === 'north') {
    if (geo.sog != null && geo.sog * 3.6 >= 5) setFollow('course');
    else if (canCompass()) enableCompass().then((ok) => { if (ok) setFollow('compass'); else toast('Компас не разрешён'); });
    else toast('Поворот карты по курсу — когда поедете');
    return;
  }
  setFollow('north');
}
function updateLocateBtn() {
  const b = $('#btnLocate');
  if (!b) return;
  const st = geo.watchId == null ? 'nofix' : !geo.me ? 'searching' : geo.follow;
  if (b.dataset.state === st) return;
  b.dataset.state = st;
  const icon = { nofix: 'my-location', searching: 'location-searching', free: 'my-location', north: 'my-location', course: 'navigation', compass: 'explore' }[st];
  const label = { nofix: 'Где я', searching: 'Ищу спутники', free: 'Вернуться ко мне', north: 'Слежение, север вверх — нажмите: по курсу', course: 'По курсу — нажмите: север вверх', compass: 'По компасу — нажмите: север вверх' }[st];
  b.innerHTML = ic(icon);
  b.setAttribute('aria-label', label); b.title = `${label} (L)`;
}
// The compass button: an arrow that always points north on screen; a tap sets north up.
function updateCompassBtn() {
  const b = $('#btnCompass');
  if (!b) return;
  const bear = map.getBearing();
  const show = nav.on || Math.abs(angleDiff(0, bear)) > 0.5;
  b.hidden = !show;
  if (!show) return;
  b.querySelector('svg').style.transform = `rotate(${bear}deg)`;
  const label = nav.on ? ({ north: 'Север', course: 'Курс', compass: 'Компас' }[geo.follow === 'free' ? (nav.followBefore || 'north') : geo.follow] || 'Север') : 'Север';
  $('#compassLabel').textContent = label;
  const turning = nav.on && label !== 'Север';
  b.classList.toggle('on', turning); b.setAttribute('aria-pressed', String(turning));
  b.setAttribute('aria-label', nav.on ? `Ориентация карты: ${label.toLowerCase()}` : 'Север вверх');
}
map.on('rotate', () => updateCompassBtn());
function onCompassClick() {
  if (!nav.on) { if (geo.follow === 'course' || geo.follow === 'compass') setFollow('north'); else map.setBearing(0); updateCompassBtn(); return; }
  // In navigation: Север → По курсу → По компасу → Север.
  const cur = geo.follow === 'free' ? (nav.followBefore || 'north') : geo.follow;
  const next = cur === 'north' ? 'course' : cur === 'course' && canCompass() ? 'compass' : 'north';
  const go = () => { nav.followBefore = next; setFollow(next); toast({ north: 'Север вверх', course: 'Карта по курсу', compass: 'Карта по компасу' }[next]); };
  if (next === 'compass') enableCompass().then((ok) => { if (ok) go(); else { nav.followBefore = 'north'; setFollow('north'); } });
  else go();
}

/* ---------- rotation (leaflet-rotate) ---------- */
function desiredTop() {
  if (geo.follow === 'north') return 0;
  if (geo.follow === 'course') {
    if (geo.courseRot && courseValid()) return geo.cog;
    if (!geo.courseRot && compassFresh()) return geo.heading; // standing: the compass, if allowed
    return null; // otherwise the picture freezes on the last course
  }
  if (geo.follow === 'compass') return compassFresh() ? geo.heading : null;
  return null;
}
function applyRotation(force = false) {
  const H = desiredTop();
  if (H == null) return;
  const now = performance.now();
  if (!force && now - geo.rotT < 250) return;
  const cur = map.getBearing();
  const target = (360 - H) % 360;
  let diff = angleDiff(cur, target);
  const dead = geo.follow === 'compass' ? 3 : 5;
  if (!force && Math.abs(diff) < dead) return;
  if (!force) {
    const dt = geo.rotT ? Math.min(1, (now - geo.rotT) / 1000) : 0.25;
    const maxStep = Math.max(22.5, 90 * dt);
    if (Math.abs(diff) > maxStep) diff = Math.sign(diff) * maxStep;
  }
  geo.rotT = now;
  // leaflet-rotate puts every marker in its new place on a turn: the boat must jump with the picture, not glide
  // after it (the glide is for a new fix only).
  const box = map.getContainer();
  box.classList.add('no-glide');
  // The map turns round the boat, not round the middle of the screen: the boat stands low (72 % of the height), and a
  // turn about the middle swung it up to 90 px sideways on every step, gliding back a second later (26.09.2026).
  // (Not while the map glides or zooms: that animation would overwrite the shift — placeBoat sets it right then.)
  const me = geo.me, hold = me && geo.follow !== 'free' && !geo.pressed && !map._animatingZoom && !map._panAnim?._inProgress;
  const before = hold ? map.latLngToContainerPoint([me.lat, me.lon]) : null;
  map.setBearing((cur + diff + 360) % 360);
  if (before) {
    const moved = map.latLngToContainerPoint([me.lat, me.lon]).subtract(before);
    if (Math.abs(moved.x) >= 1 || Math.abs(moved.y) >= 1) map.panBy(moved, { animate: false, noMoveStart: true });
  }
  void box.offsetWidth;
  box.classList.remove('no-glide');
}

/* ---------- keep the boat where it belongs on screen ---------- */
// Boat in the middle of the free area (north up) or at 72 % of its height (course up); z = zoom to step to.
// On a new fix the map glides there in 0.9 s, straight and even, and the boat icon glides with it (.glide in CSS):
// the boat stays put on the screen and the water moves under it — the way the «СПб Топливо» navigator does it.
function placeBoat(z, glide = true) {
  const me = geo.me;
  if (!me || geo.follow === 'free' || geo.pressed) return;
  const fr = mapFreeRect();
  // Course (or compass) up: low on the screen whatever the bearing. It was decided by the bearing: a map not turned yet
  // (the start, before the first course) or left exactly on north put the boat in the middle, and the next turn threw
  // it 140 px down, gliding (26.09.2026).
  const rotated = geo.follow === 'course' || geo.follow === 'compass';
  const yShare = rotated ? 0.72 : 0.5;
  const want = L.point((fr.left + fr.right) / 2, fr.top + yShare * (fr.bottom - fr.top));
  const boat = map.latLngToContainerPoint([me.lat, me.lon]);
  if (boat.distanceTo(want) >= 1 && (z == null || z === map.getZoom())) {
    const shift = boat.subtract(want).round();
    const far = Math.abs(shift.x) > map.getSize().x || Math.abs(shift.y) > map.getSize().y;
    if (Math.abs(shift.x) >= 1 || Math.abs(shift.y) >= 1) {
      map.panBy(shift, glide && !far ? { animate: true, duration: 0.9, easeLinearity: 1, noMoveStart: true } : { animate: false });
    }
  }
  if (!geo.outsideSaid && !MAX_BOUNDS.contains([me.lat, me.lon])) {
    geo.outsideSaid = true;
    toast('Вы за пределами района Ладоги — глубин и точек здесь нет', 5000);
  }
  if (z != null && z !== map.getZoom()) {
    geo.progZoom = true;
    // Leaflet starts a zoom animation only on the next frame: until then getZoom() still says the old zoom.
    geo.zoomTarget = z; geo.zoomTargetT = Date.now();
    map.setZoomAround([me.lat, me.lon], z, { animate: true });
  }
}
map.on('zoomend', () => { geo.progZoom = false; geo.zoomTarget = null; updateZoomAuto(); if (geo.follow !== 'free' && !geo.pressed) placeBoat(null, false); });
// A finger on the map lets go of the boat at once — a drag, a pinch, a double tap or the wheel — and the map stays
// where the hand put it: no fix moves it. It comes back to the boat by the «К лодке» button, or by itself
// (Настройки → «Возвращать к лодке»), counted from the moment the finger is lifted and never under a finger
// or with a card open.
function letGo() {
  geo.userTouchT = Date.now();
  if (nav.wholeView) { nav.wholeView = false; setTimeout(updateZoomAuto, 0); }
  if (nav.on) nav.lastTouch = Date.now();
  if (geo.follow === 'free') return;
  if (nav.on) nav.followBefore = geo.follow;
  map.stop?.();
  setFollow('free');
  logEvent('map_free');
}
geo.userTouchT = 0;
{
  const box = map.getContainer();
  // The glide to the boat stops under the finger at once: it went on for up to 0,9 s, and at the first move of the finger
  // the map jumped back by as much (25.12.2026).
  box.addEventListener('pointerdown', () => { geo.pressed = true; geo.userTouchT = Date.now(); if (nav.on) nav.lastTouch = Date.now(); if (map._panAnim?._inProgress) map._panAnim.stop(); }, { capture: true, passive: true });
  const up = () => { if (!geo.pressed) return; geo.pressed = false; geo.userTouchT = Date.now(); if (nav.on) { nav.lastTouch = Date.now(); updateRecenter(); } };
  window.addEventListener('pointerup', up, { passive: true });
  window.addEventListener('pointercancel', up, { passive: true });
  box.addEventListener('touchstart', (e) => { if (e.touches.length > 1) letGo(); }, { capture: true, passive: true });
  box.addEventListener('wheel', letGo, { capture: true, passive: true });
  box.addEventListener('dblclick', letGo, { capture: true, passive: true });
}
map.on('dragstart', letGo);
// A zoom by the user's own fingers or wheel: the zoom stays theirs until «Авто» is pressed again.
map.on('zoomstart', () => {
  if (geo.progZoom || !nav.on || Date.now() - geo.userTouchT > 1500) return;
  nav.autoZoomPaused = true; nav.lastTouch = Date.now();
  updateRecenter(); updateZoomAuto();
});
// +/− on screen and on the keyboard. Leaflet silently drops a zoom asked for during a zoom animation (250 ms):
// a press then counts from where the animation is going and waits for its end, so every press is a step.
geo.zoomWant = null;
function userZoom(dir) {
  if (nav.on) { nav.autoZoomPaused = true; nav.lastTouch = Date.now(); updateRecenter(); updateZoomAuto(); }
  const pending = geo.zoomTarget != null && Date.now() - geo.zoomTargetT < 1000 ? geo.zoomTarget : null;
  const from = geo.zoomWant ?? pending ?? (map._animatingZoom ? map._animateToZoom : map.getZoom());
  const z = Math.max(map.getMinZoom(), Math.min(map.getMaxZoom(), from + dir));
  if (z === from) return;
  geo.zoomWant = z;
  applyUserZoom();
  updateZoomAuto();
}
function applyUserZoom() {
  const z = geo.zoomWant;
  if (z == null) return;
  const pending = geo.zoomTarget != null && Date.now() - geo.zoomTargetT < 1000;
  if (map._animatingZoom || pending) { map.once('zoomend', () => setTimeout(applyUserZoom, 0)); return; }
  geo.zoomWant = null;
  if (z === map.getZoom()) return;
  if (geo.follow !== 'free' && geo.me) { geo.progZoom = true; map.setZoomAround([geo.me.lat, geo.me.lon], z); }
  else map.setZoom(z);
}
function updateZoomAuto() {
  const el = $('#zoomAuto');
  if (!el) return;
  el.hidden = !nav.on;
  const route = $('#zoomRoute');
  if (route) {
    route.hidden = !nav.on;
    const on = !!(nav.on && nav.wholeView && geo.follow === 'free');
    route.classList.toggle('on', on); route.setAttribute('aria-pressed', String(on));
  }
  el.classList.toggle('on', !!(state.settings.autoZoom && !nav.autoZoomPaused));
}

/* ---------- navigation to a point ---------- */
function startNav(target, { quiet = false, mob = null, ask = true } = {}) {
  unlockAudio();
  if (ask && !quiet && !mob && wayFarFromLake(target)) { askFarWay(target); return; }
  if (compassNeedsPermission() && !geo.compassOn) { enableCompass(); askMotion(); } // iOS asks here, inside the tap on «Вести»
  else if (!compassNeedsPermission()) geo.compassOn = true;
  const top = topLayer();
  const replace = !!top && ['card', 'modal'].includes(top.kind);
  const again = nav.on; // a new target while navigating: same screen, new point
  if (again) { stopNavState(); if (replace) closeTop(); }
  Object.assign(nav, {
    on: true, t0: Date.now(), target: { lat: +target.lat, lon: +target.lon, title: target.title || 'Точка' }, start: null, d: null, arrived: false, hold: false,
    zSpeed: 17, zoomCand: null, autoZoomPaused: false, firstPlace: true, lastTouch: 0, followBefore: null,
    offSince: 0, offCourse: null, hazard: null, banner: '', depth: null, depthT: 0, left: null, retrace: null, inReeds: false, reedsIn: 0, reedsOut: 0, blind: false, blindSince: 0, gpsLost: false,
    trail: [], said: {}, arriveR: 0, holdAsk: false, holdStep: 0, drift: false, mob, block: null, blockT: 0, blockSeen: 0, fair: null,
  });
  loadReeds();
  loadDepthGrid(); // not read at the start (a weak signal): once more, or there is no «мель впереди»
  if (levelByHand()) toast(`Уровень воды задан вручную: ${levelPill(levelNow())}. По нему считаются глубины и мели`, 7000);
  if (!again) openLayer({ kind: 'nav', guard: navGuard, onClose: stopNav }, { replace });
  state.navHide = true; applyOverlays();
  drawNavTarget();
  $('#ntTarget').textContent = `→ ${nav.target.title}`;
  geoStart({});
  setFollow(state.settings.orient === 'course' ? 'course' : 'north');
  if (!geo.me) map.setView([nav.target.lat, nav.target.lon], Math.max(map.getZoom(), 13), { animate: false });
  wakeUpdate();
  // «Ведём к точке…» says how far it is: the marks above it are not said just before.
  // Only by a place of now: three hours and 9 km later «120 метров» was said, and not a word on the whole way (26.12.2026).
  const here = geo.me && !geo.me.est && Date.now() - geo.me.t < 30000 && !towerPlace() ? geo.me : null;
  if (here && !quiet) { const d0 = distM(geo.me, nav.target); SAY_MARKS.forEach((m) => { if (d0 <= m) nav.said[`d${m}`] = true; }); }
  navOnFix();
  updateNavFields(true);
  updateZoomAuto(); updateCompassBtn(); refreshMeIcon(); updateVoiceBtn();
  // The way there is recorded by itself, so there is always a way back (owner, 26.09.2026: «вернуться по маршруту —
  // наиважнейшая функция»; a forgotten «Трек» must not cost it). Settings → «Писать трек при навигации».
  if (state.settings.autoTrack !== false && !trk.cur && !DEMO.on) startRec({ auto: true });
  else if (!store.get('ladoga-nav-hint', false)) { store.set('ladoga-nav-hint', true); toast('Экран не будет гаснуть — навигатор расходует заряд, возьмите пауэрбанк', 6000); }
  if (!quiet) {
    const car = nav.target.title === 'Машина', left = here ? `. ${sayDist(distM(geo.me, nav.target))}` : '', own = `${car ? 'Ведём к машине' : 'Ведём к точке'}${left}`;
    say(car ? own : `Ведём к точке ${nav.target.title}${left}`, { force: true, own });
  }
  nav.said.led = true;
  navSave();
  // On the way over the water by a map without depths: one tap to the chart (until v52 it lay over every map).
  if (!mob && !DEMO.on && !isIceMonth(new Date().getMonth() + 1)) setTimeout(() => {
    const o = state.overlays;
    if (nav.on && !o.charts && !o.shade && !o.gridIso && !mapLost.on) toast(`«${mapName(mapNow())}»: мелей и глубин на этой карте нет`, { ms: 9000, action: 'Карта глубин', onAction: () => setMap('charts') });
  }, 4000);
  logEvent('nav_start', { d: geo.me ? Math.round(distM(geo.me, nav.target)) : null, rec: !!trk.cur });
}
// What is needed to go on after the phone has closed the app (an iPhone does it by itself in the background): the
// target, the way along the track, the man overboard, whether the track was being written. Renewed every minute.
function navSave() {
  if (!nav.on || DEMO.on) return;
  const r = nav.retrace, m = nav.mob;
  nav.savedT = Date.now();
  store.set('ladoga-nav', { ...nav.target, t: nav.savedT, rec: trk.cur?.state === 'rec',
    retrace: r ? { id: r.trackId, forward: !!r.forward, then: r.then, any: r.any, whole: r.whole } : undefined, mob: m ? { t: m.t, rough: m.rough, prev: m.prev } : undefined });
}
function navResume(s, rec) {
  if (rec && trk.cur?.state === 'paused') resumeRec();
  if (s.mob) { startNav(s, { quiet: true, mob: { ...s.mob, sayT: s.mob.t } }); return; }
  goOn(s);
}
// A way kept from before: by its track, or — no track any more — straight to the place.
function goOn(s) {
  const id = s.retrace?.id, t = id && (trk.cur?.id === id ? trk.cur : trk.list.find((x) => x.id === id));
  if (t) startRetrace(t === trk.cur || s.retrace.whole ? wholeTrip(t) : t, { title: s.title, then: s.retrace.then || undefined, forward: s.retrace.forward, any: s.retrace.any || false });
  if (!t || !nav.retrace) startNav(s, { ask: false });
}
function stopNavState() {
  layers.nav.clearLayers(); layers.navHazards.clearLayers();
  setBanner(null);
  $('#recenter').hidden = true;
}
function stopNav() {
  if (!nav.on) return;
  nav.on = false; nav.mob = null;
  hideSaver();
  if (DEMO.on) stopDemo();
  stopNavState();
  nav.target = null;
  store.set('ladoga-nav', null);
  state.navHide = false; applyOverlays();
  geo.iconKey = '';
  if (geo.me) setFollow('north'); else { setFollow('free'); map.setBearing(0); }
  wakeUpdate(); refreshMeIcon(); updateZoomAuto(); updateCompassBtn();
}
// Back / Esc in navigation asks first: a stray swipe must not drop the route.
function navGuard() {
  if (ui.endingNav) return true;
  // Back into the history at once: the second «Назад» closes the question. It left the program instead (25.12.2026).
  setTimeout(() => {
    const navL = ui.stack.find((l) => l.kind === 'nav');
    if (navL && !navL.attached) { navL.attached = true; history.pushState({ l: attachedCount() }, '', baseUrl()); }
    confirmEndNav(false);
  }, 0);
  return false;
}
function confirmEndNav(detached = false) {
  if (!nav.on) return;
  openModal({
    key: 'nav-end', title: `Завершить навигацию к «${nav.target.title}»?`,
    body: () => (trk.cur?.state === 'rec' ? '<p>Запись трека продолжится.</p>' : '<p class="muted small">Карта останется на месте.</p>'),
    foot: () => `<button type="button" class="btn ghost" data-act="nav-continue">Продолжить</button><button type="button" class="btn danger" data-act="nav-end">Завершить</button>`,
    // Closed any other way than «Завершить»: navigation goes on, and Back must ask again next time.
    onClose: () => {
      if (ui.endingNav) return;
      const navL = ui.stack.find((l) => l.kind === 'nav');
      if (navL && !navL.attached) { navL.attached = true; history.pushState({ l: attachedCount() }, '', baseUrl()); }
    },
  }, { detached });
}
const navTargetIcon = L.divIcon({ className: '', html: '<div class="target-ring"></div>', iconSize: [34, 34], iconAnchor: [17, 17] });
// Under the line — a wider one of the paper's colour («Лоция», «Рубка»): seen over any map, and without a CSS filter,
// which is slow on an iPhone.
const navCase = L.polyline([], { color: '#fff', weight: 9, className: 'nav-case', interactive: false });
const navLine = L.polyline([], { color: '#b00020', weight: 3, dashArray: '9 7', className: 'nav-line', interactive: false });
const navTrail = L.polyline([], { color: '#1c7ed6', weight: 3, opacity: 0.85, interactive: false });
const navArrive = L.circle([0, 0], { radius: 30, color: '#2b8a3e', weight: 2, dashArray: '4 6', fill: false, interactive: false });
function drawNavTarget() {
  layers.nav.clearLayers();
  navTrail.setLatLngs([]).addTo(layers.nav);
  navCase.setLatLngs([]).addTo(layers.nav);
  navLine.setLatLngs([]).addTo(layers.nav);
  L.marker([nav.target.lat, nav.target.lon], { interactive: false, keyboard: false, icon: navTargetIcon }).addTo(layers.nav);
  L.marker([nav.target.lat, nav.target.lon], { interactive: false, keyboard: false, icon: L.divIcon({ className: '', html: `<svg class="i nav-flag" style="width:28px;height:28px"><use href="#i-flag"/></svg>`, iconSize: [28, 28], iconAnchor: [4, 26] }) }).addTo(layers.nav);
}
// Shoals and hazards from the sailing directions, with their depths — the only points left on the map in navigation.
let HAZARDS = null;
function hazards() {
  const rocks = dangers.rocks || [];
  if (HAZARDS && HAZARDS.n === state.M.length + rocks.length) return HAZARDS;
  HAZARDS = [];
  HAZARDS.n = state.M.length + rocks.length;
  state.M.forEach((m) => {
    if (m.kind !== 'hazard' && m.kind !== 'structure') return;
    const r = state.R[m.r[0]];
    // A bank is a danger to a boat only when it is shallow: the least depth from the sailing directions, ≤ 3 m.
    const least = parseFloat(String(r.depth || '').replace(',', '.'));
    if (r.kind === 'structure' && (!/банк|мел|риф|кос[аы]|камн|луд|отмел|гряд/i.test(`${r.title} ${r.comment}`) || !(least <= 3))) return;
    if (r.kind === 'hazard' && least > 3) return;
    if (r.until && r.until < todayYmd()) return; // logs that floated there one summer years ago
    HAZARDS.push({ lat: m.lat, lon: m.lon, name: poiLabel(r) || r.title || 'опасность', title: r.title || 'Опасность', depth: r.depth || '', season: r.season, months: r.months });
  });
  // Rocks the charts mark without a depth: told as rocks, no figure made up (26.12.2026; all of the charts — 27.12.2026).
  for (const p of rocks) HAZARDS.push({ ...p, name: 'подводный камень', title: 'подводный камень', depth: '', rock: true });
  return HAZARDS;
}
// In their season only: in June the voice warned of a hole in the ice of February 2016, and of the nets of the spring
// (24.12.2026) — after that nobody believes a real shoal. On foot over the ice — only what is about the ice.
function hazardNow(h) {
  if (h.months && !h.months.includes(new Date().getMonth() + 1)) return false;
  if (h.season === 'ice') return iceMonthNow();
  return !onFootNow();
}
function drawNavHazards() {
  layers.navHazards.clearLayers();
  const me = geo.me;
  if (!nav.on) return;
  if (me) {
    const lv = levelNow();
    for (const z of dangersNear(me, 1200)) {
      const now = Math.max(0, z.depth + lv);
      if (now > (+state.settings.shallow || 1.5) + 1) continue;
      L.marker([z.lat, z.lon], { interactive: false, keyboard: false, icon: L.divIcon({ className: 'danger-pt', html: `<span>+${fmtM(now)}</span>`, iconSize: [0, 0] }) }).addTo(layers.navHazards);
    }
  }
  const t = nav.target;
  const from = me || nav.start || t;
  for (const h of hazards()) {
    if (!hazardNow(h)) continue;
    const nearBoat = me && distM(me, h) < 1000;
    const nearLine = distToSegmentM(h, [from.lat, from.lon], [t.lat, t.lon]) < 300;
    if (!nearBoat && !nearLine) continue;
    L.marker([h.lat, h.lon], { interactive: false, keyboard: false, icon: L.divIcon({ className: 'poi', html: `<div class="shape hazard"></div>${h.rock ? '' : `<span class="poi-label" style="display:block">${esc(h.name)}</span>`}`, iconSize: [20, 18], iconAnchor: [10, 9] }) }).addTo(layers.navHazards);
  }
}
// The next rock of the same group within a minute is the same warning.
const rockTold = (h) => h.rock && nav.said.rock && Date.now() - nav.said.rock.t < 60000 && distM(nav.said.rock, h) < 300;
function hazardAhead(me) {
  const moving = courseValid();
  const range = Math.max(400, (geo.sog || 0) * 120);
  let best = null;
  for (const h of hazards()) {
    const d = distM(me, h);
    if (d > (moving ? range : 150) || !hazardNow(h)) continue;
    const a = moving ? Math.abs(angleDiff(geo.cog, bearing(me, h))) : 0;
    if (a > 45) continue;
    // A rock is a spot: ahead is within 60 m of the course, a minute of the way — they stand by the dozen. Standing or
    // drifting near one, as anglers do, it is on the map and nothing is said.
    if (h.rock && (!moving || d * Math.sin(a * Math.PI / 180) > 60 || d > Math.min(600, Math.max(200, geo.sog * 60)))) continue;
    if (!best || d < best.d) best = { ...h, d };
  }
  return best;
}
/* ---------- shallow water ahead: the depth model along the course, like a plotter's «safety depth» alarm ----------
   Every 3 s while moving: points along the course up to about 2 minutes of travel (300 m – 1,5 km), straight and
   10° to each side (the boat drifts and turns); the nearest place shallower than «Предупреждать о глубине меньше»
   with today's level is the shoal ahead. Where the water under the boat is already that shallow, only a clearly
   shallower place ahead counts (no nagging in a shallow bay). On the ice depth warnings are off. */
const onIceNow = () => {
  const m = new Date().getMonth() + 1;
  if (!(m >= 11 || m <= 4)) return false;
  // Ice in one bay must not silence the depth for a boat in another, nor a report of last month (24.12.2026).
  const s = state.live?.ice_season, age = Date.now() - Date.parse(s?.date || '');
  const all = Object.values(s?.sectors || {}).filter((x) => x?.state);
  return age < 4 * 86400000 && all.length > 0 && all.every((x) => x.state === 'ice');
};
// The corridor is a strip of fixed width along the course (±CORRIDOR_M), not a fan: a shoal 100 m off the side of
// a dredged channel is not «ahead» of a boat going along the channel (no warnings every minute there).
const CORRIDOR_M = 30;
function shoalAhead(me) {
  if (!courseValid() || geo.sog * 3.6 < 3 || onIceNow() || onFootNow()) return null;
  const lv = levelNow(), lim = +state.settings.shallow || 1.5;
  const hereDepth = depthAt(me);
  const hereNow = hereDepth?.value != null ? hereDepth.value + lv : null;
  // On a dredged fairway the channel turns before the shoal that lies straight on: 20 s ahead is enough to be told in
  // time when the boat does leave it, and no «Мель!» at every bend.
  const range = onFairway(me) ? Math.max(150, geo.sog * 20) : Math.min(1500, Math.max(300, geo.sog * 120));
  // Worth a word: going from deeper water into shallow, or — where it is already shallow — a place clearly shallower
  // than here (0,7 m) or under 0,8 m of water. Not every dip of a shallow bay.
  const counts = (now) => now <= lim && (hereNow == null || hereNow > lim + 0.3 || now <= hereNow - 0.7 || now < 0.8);
  let best = null;
  // The model along the course line and two lines CORRIDOR_M to the sides.
  for (const side of [0, -CORRIDOR_M, CORRIDOR_M]) {
    const start = side ? destPoint(me, (geo.cog + (side > 0 ? 90 : 270)) % 360, Math.abs(side)) : me;
    // Every 30 m: the far steps of 60 and 120 m went over narrow shoals, and at 45 km/h they were told 10 s before (26.12.2026).
    for (let d = 30; d <= range; d += 30) {
      const p = destPoint(start, geo.cog, d);
      const g = gridDepth(p);
      if (g == null || g < 0) continue;
      if (counts(g + lv)) { if (!best || d < best.d) best = { d, depth: Math.max(0, g + lv), lat: p.lat, lon: p.lon }; break; }
    }
  }
  // The danger points the model smooths: along-track distance and how far off the course line.
  const mid = destPoint(me, geo.cog, range / 2);
  for (const z of dangersNear(mid, range / 2 + CORRIDOR_M + 50)) {
    const dist = distM(me, z), a = toRad(angleDiff(geo.cog, bearing(me, z)));
    const along = dist * Math.cos(a), cross = Math.abs(dist * Math.sin(a));
    if (along < 20 || along > range || cross > CORRIDOR_M + Math.min(20, (geo.me?.acc || 0) / 2)) continue;
    if (counts(z.depth + lv) && (!best || along < best.d)) best = { d: Math.round(along), depth: Math.max(0, z.depth + lv), lat: z.lat, lon: z.lon, point: true };
  }
  return best;
}
// «Где вы»: a ban area of the fishing rules; in the ice months a place in «Опасный лёд». Said once per place and trip.
function pointInPoly(p, poly) {
  let inside = false;
  for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
    const [ya, xa] = poly[i], [yb, xb] = poly[j];
    if ((ya > p.lat) !== (yb > p.lat) && p.lon < ((xb - xa) * (p.lat - ya)) / (yb - ya) + xa) inside = !inside;
  }
  return inside;
}
function placeNotes(me) {
  const out = [];
  for (const a of areaBans(me)) {
    if (a.limited) out.push({ key: `ban:${a.name}`, text: a.short, say: a.short, own: 'Здесь лов ограничен. Подробности на экране' });
    else out.push({ key: `ban:${a.name}`, text: `Ловить здесь нельзя. ${a.short || a.name}`, say: `Здесь ловить нельзя. ${(a.short || a.name).replace(/\s*\([^)]*\)/g, '')}`, own: 'Здесь ловить нельзя. Подробности на экране' });
  }
  const m = new Date().getMonth() + 1;
  if (m >= 11 || m <= 4) {
    for (const z of state.ctx.ice_zones || []) {
      if (distM(me, z) > z.r) continue;
      const what = Object.keys(z.causes || {}).map((k) => ICE_CAUSE[k]).filter(Boolean).join(', ');
      out.push({ key: `icez:${z.id}`, text: `Опасный лёд: ${z.name} — ${what}`, say: `Осторожно, опасный лёд. ${z.name}: ${what}`, own: 'Осторожно, опасный лёд. Подробности на экране' });
    }
  }
  return out;
}
let hazardsDrawnAt = 0;
function navOnFix() {
  if (!nav.on) return;
  const me = geo.me, t = nav.target;
  if (Date.now() - (nav.savedT || 0) > 60000) navSave();
  if (me) {
    if (!nav.start) nav.start = { lat: me.lat, lon: me.lon };
    nav.d = distM(me, t);
    retraceStep(me);
    const aim = navAim();
    nav.brg = bearing(me, aim);
    // A thin line from the boat to what the arrow shows: the point itself, or on the way back the spot along the track.
    navLine.setLatLngs([[me.lat, me.lon], [aim.lat, aim.lon]]);
    navCase.setLatLngs(navLine.getLatLngs());
    const fresh = Date.now() - me.t < 10000;
    // Arrival: the radius never smaller than the GPS error allows.
    // (At ±60 m «Вы на месте» was said 84 m short; by the phone towers — anywhere: 26.12.2026.)
    const R = Math.max(+state.settings.arrivalR || 30, Math.min(60, me.acc));
    if (nav.d < 500) { navArrive.setLatLng([t.lat, t.lon]).setRadius(R); if (!layers.nav.hasLayer(navArrive)) navArrive.addTo(layers.nav); }
    else if (layers.nav.hasLayer(navArrive)) layers.nav.removeLayer(navArrive);
    // By the track the end is where the track ends, not where it passes near its end behind the reeds (24.12.2026).
    const near = nav.d <= R && (!nav.retrace || nav.retrace.left <= 1.5 * R);
    if (fresh && !nav.arrived && near && !nav.mob && me.acc <= 100) {
      nav.arrived = true; nav.arriveR = R; nav.arriveT = Date.now(); nav.hold = false; nav.left = null;
      logEvent('nav_arrived', { acc: Math.round(me.acc), retrace: !!nav.retrace });
      navigator.vibrate?.([200, 100, 200]);
      beep('arrive');
      // «К машине» by the track: the track is done, the last metres to the car go straight.
      const next = nav.retrace?.then;
      if (next && distM(me, next) > R) {
        setTimeout(() => {
          if (!nav.on || nav.retrace?.then !== next) return;
          startNav(next, { quiet: true });
          const car = next.title === 'Машина', left = `${sayDist(distM(geo.me || next, next))} по прямой`, own = `Трек пройден. Дальше ${car ? 'к машине' : 'к точке'} ${left}`;
          say(car ? own : `Трек пройден. Дальше к точке ${next.title} ${left}`, { force: true, own });
        }, 2500);
      }
    } else if (nav.arrived && nav.holdAsk && nav.d > 2 * R && nav.d < 600) {
      // «Держать точку» was asked for: told every 50 m, and the banner stays (one phrase at 68 m, silence at 127).
      const step = Math.floor(nav.d / 50);
      nav.drift = true;
      if (fresh && step > (nav.holdStep || 0)) { nav.holdStep = step; navigator.vibrate?.([200, 100, 200]); say(`Сносит с точки: ${sayDist(nav.d)}`, { force: true }); }
    } else if (nav.arrived && nav.d > 2 * Math.max(R, nav.arriveR || 0)) {
      nav.arrived = false; nav.hold = false; nav.left = nav.d; nav.leftT = Date.now();
      if (fresh) say(`Ушли с точки на ${sayDist(nav.d)}`, { force: true });
    }
    if (nav.d <= 2 * R) { nav.drift = false; nav.holdStep = 0; }
    if (nav.arrived && !nav.hold && Date.now() - nav.arriveT > 20000) nav.hold = true;
    // Off course: moving, far from the point, heading more than 30° away for 10 s. On the way back by the track the
    // measure is the distance off the line instead (retraceStep).
    updateReeds(me);
    if (fresh) wayStep(me);
    // On the fairway the straight line to the target may cross a shoal: «Поверните левее» led onto it (Волхов, 25.12.2026).
    if (!nav.retrace && !nav.inReeds && courseValid() && nav.d > 200 && !onFairway(me)) {
      const diff = angleDiff(geo.cog, nav.brg);
      if (Math.abs(diff) > 30) { if (!nav.offSince) nav.offSince = Date.now(); if (Date.now() - nav.offSince > 10000) nav.offCourse = diff; }
      else if (Math.abs(diff) < 15) { nav.offSince = 0; nav.offCourse = null; }
      else if (nav.offCourse != null) nav.offCourse = diff;
    } else { nav.offSince = 0; nav.offCourse = null; }
    // A shoal ahead — one at a time, the nearest; the sound no more than once in 5 minutes for the same one. On the
    // way back along the track the boat has passed there already: quiet while on the line (the shallow channels of
    // the reeds would warn at every bend), told again as soon as it leaves the line.
    const onTrack = !!nav.retrace && !nav.retrace.offTrack && !nav.retrace.offSince && !nav.retrace.inGap; // over a stretch not recorded nobody has passed by this line
    const hz = fresh && !onTrack ? hazardAhead(me) : null;
    if (hz) {
      const k = `${hz.lat},${hz.lon}`;
      if ((!nav.hazardSeen[k] || Date.now() - nav.hazardSeen[k] > 300000) && !rockTold(hz)) { nav.hazardSeen[k] = Date.now(); beep('hazard'); navigator.vibrate?.([100, 60, 100, 60, 100]); }
    }
    nav.hazard = hz;
    if (Date.now() - hazardsDrawnAt > 5000) { hazardsDrawnAt = Date.now(); drawNavHazards(); }
    if (Date.now() - (nav.shoalT || 0) > 3000) {
      nav.shoalT = Date.now();
      nav.shoal = fresh && !onTrack && !nav.inReeds ? shoalAhead(me) : null;
      if (nav.shoal && !nav.said[`shl${Math.round(nav.shoal.lat * 500)},${Math.round(nav.shoal.lon * 500)}`]) logEvent('shoal_ahead', { d: nav.shoal.d, depth: Math.round(nav.shoal.depth * 10) / 10 });
      const notes = fresh ? placeNotes(me) : [];
      nav.place = notes.find((n) => !nav.said[n.key]) || (nav.place && notes.some((n) => n.key === nav.place.key) ? nav.place : null);
    }
    // The way already made, drawn behind the boat (a recorded track draws itself).
    const last = nav.trail[nav.trail.length - 1];
    if (fresh && me.acc <= 50 && (!last || distM({ lat: last[0], lon: last[1] }, me) >= 10)) {
      nav.trail.push([me.lat, me.lon]);
      if (nav.trail.length > 4000) nav.trail.splice(0, nav.trail.length - 4000);
      navTrail.setLatLngs(trk.cur?.state === 'rec' ? [] : nav.trail);
    }
    navVoice();
  }
  if (saver.on && (dangerClose() || (nav.arrived && Date.now() - nav.arriveT < 3000))) hideSaver();
  if (geo.follow !== 'free' && me && !saver.on) {
    applyRotation();
    placeBoat(autoZoom());
  }
  updateNavFields();
  refreshMeIcon();
}
// Two minutes of travel ahead on screen, and the point in view on approach (§7.3).
function autoZoom() {
  if (!state.settings.autoZoom || nav.autoZoomPaused || !geo.me) return null;
  if (geo.me.est && !nav.firstPlace) return null; // reckoned: the speed is not known, the zoom stays as it was
  const me = geo.me, fr = mapFreeRect();
  const freeH = fr.bottom - fr.top, freeW = fr.right - fr.left;
  const rotated = geo.follow === 'course' || geo.follow === 'compass';
  const aheadPx = rotated ? 0.72 * freeH : 0.45 * Math.min(freeW, freeH);
  const k = 156543.03 * Math.cos(toRad(me.lat));
  const sog = geo.sog || 0;
  const d = nav.d ?? Infinity;
  const zd = d < 2000 ? Math.floor(Math.log2(k * 0.8 * aheadPx / Math.max(d, 15))) : -Infinity;
  // Standing (or drifting): the boat and the point together, so the way is seen — not 100 m of water around the boat
  // (owner, 26.09.2026: «увеличил и не могу вернуться к виду маршрута»).
  const moving = sog * 3.6 >= 3 && !nav.mob; // a man overboard: the boat and the place always together
  // Two minutes of the way ahead; on the way back along the track one minute — the bends of a channel must be seen.
  if (moving) nav.zSpeed = Math.floor(Math.log2(k * aheadPx / (nav.retrace || nav.inReeds ? Math.max(100, sog * 60) : Math.max(150, sog * 120))));
  else if (Number.isFinite(d) && nav.target) nav.zSpeed = Math.floor(Math.log2(k * roomToward(nav.target, fr) / Math.max(d, 60)));
  let z = nav.hold ? 18 : moving ? Math.max(nav.zSpeed, zd) : nav.zSpeed;
  z = Math.max(9, Math.min(18, z));
  const cur = map.getZoom();
  if (nav.firstPlace) { nav.firstPlace = false; nav.zoomCand = null; return z; }
  if (z === cur) { nav.zoomCand = null; return null; }
  if (nav.zoomCand !== z) { nav.zoomCand = z; nav.zoomCandT = Date.now(); return null; }
  if (Date.now() - nav.zoomCandT < (nav.mob ? 1000 : z > cur ? 4000 : 8000)) return null;
  nav.zoomCandT = Date.now();
  return cur + Math.sign(z - cur);
}
// Pixels from the boat's place on the screen (as placeBoat keeps it) to the edge of the free area, the way the point
// lies on the screen now — less room for the point's own mark.
function roomToward(p, fr) {
  const rotated = geo.follow === 'course' || geo.follow === 'compass'; // as placeBoat keeps it
  const bx = (fr.left + fr.right) / 2, by = fr.top + (rotated ? 0.72 : 0.5) * (fr.bottom - fr.top);
  const a = toRad(bearing(geo.me, p) + map.getBearing());
  const dx = Math.sin(a), dy = -Math.cos(a);
  const tx = dx > 1e-6 ? (fr.right - bx) / dx : dx < -1e-6 ? (fr.left - bx) / dx : Infinity;
  const ty = dy > 1e-6 ? (fr.bottom - by) / dy : dy < -1e-6 ? (fr.top - by) / dy : Infinity;
  return Math.max(40, Math.min(tx, ty) - 28);
}
// Back to the boat. By the button — the navigator's own view again (its zoom too: «Ко мне» should give back the way);
// by itself after the finger was lifted — the zoom the user chose stays.
function recenter(auto) {
  nav.wholeView = false;
  if (auto !== true && state.settings.autoZoom) nav.autoZoomPaused = false;
  nav.firstPlace = !nav.autoZoomPaused;
  setFollow(nav.followBefore || (state.settings.orient === 'course' ? 'course' : 'north'));
  nav.followBefore = null;
  updateRecenter(); updateZoomAuto();
  navOnFix();
  logEvent('recenter', { auto: auto === true });
}
// The map may go back by itself only when nobody touches it and nothing is open over it (a card, a sheet).
const navCalm = () => !geo.pressed && topLayer()?.kind === 'nav';
function updateRecenter() {
  const el = $('#recenter');
  const show = nav.on && geo.follow === 'free';
  el.hidden = !show;
  if (!show) return;
  const ar = +state.settings.autoReturn;
  const left = ar && navCalm() ? ar * 1000 - (Date.now() - nav.lastTouch) : Infinity;
  $('#recenterText').textContent = left <= 5000 ? `Ко мне · ${Math.max(1, Math.ceil(left / 1000))}` : 'Ко мне';
}
function toggleAutoZoom() {
  if (!state.settings.autoZoom) { setSetting('autoZoom', true); nav.autoZoomPaused = false; }
  else nav.autoZoomPaused = !nav.autoZoomPaused;
  // On again after fingers had moved the map: the navigator takes the whole view back — the boat too, not only the
  // zoom (26.09.2026: «Авто» did nothing while the map was let go).
  if (!nav.autoZoomPaused) { nav.firstPlace = true; if (nav.on && geo.follow === 'free') recenter(); else navOnFix(); }
  updateZoomAuto();
  toast(nav.autoZoomPaused ? 'Масштаб ваш — навигатор его не меняет' : 'Автомасштаб: по скорости и расстоянию до точки');
}
function wholeRoute() {
  if (!nav.on) return;
  if (nav.wholeView) { recenter(false); return; }
  nav.wholeView = true;
  nav.followBefore = geo.follow === 'free' ? nav.followBefore : geo.follow;
  setFollow('free');
  map.setBearing(0);
  const pts = [[nav.target.lat, nav.target.lon]];
  if (geo.me) pts.push([geo.me.lat, geo.me.lon]);
  map.fitBounds(L.latLngBounds(pts), fitPadding());
  nav.lastTouch = Date.now();
  updateRecenter(); updateZoomAuto();
}

/* ---------- «Назад по треку»: the way home is the way you came ----------
   The owner (26.09.2026): the way back along the channels in the reeds is the most important thing — miss the channel
   and you are lost. The geometry is site/retrace.js: the line is the track reversed with the fishing loops cut out;
   the arrow shows the farthest spot along it that a straight run reaches without leaving the channel (at a bend —
   the bend); a step off the line, a turn ahead, a stretch not recorded are told on the screen and by voice. The way
   already passed is passable: on the line, the shoal warnings keep quiet. */
function startRetrace(t, { title, then, forward = false, any = null } = {}) {
  // The way home begun before leads on along the way out, not back to the farthest place (rtHomePiece in retrace.js).
  const homes = trackHomes(t), path = rtBuild(t.segs, { forward, homes: any ? 'any' : homes });
  if (!path || path.len < 20) { toast('В треке пока нет пройденного пути'); return; }
  if (!forward && any == null) {
    // Gone back beside the own track without the program: between the two may be open water or a crack — the person knows.
    const short = rtBuild(t.segs, { homes: 'any' });
    if (short && short.len < path.len - 300) { askHomeWay(t, { title, then }, short.len, path.len); return; }
  }
  const end = path.pts[path.pts.length - 1], name = t.name || fmtTime(t.start);
  startNav({ lat: end.lat, lon: end.lon, title: title || (forward ? `Конец трека: ${name}` : `Начало трека: ${name}`) }, { quiet: true });
  if (!forward && geo.me && !DEMO.on) homeBegun(t);
  nav.retrace = { path, trackId: t.id, any, whole: !!t.parts, loc: null, aim: null, via: null, turn: null, gap: null, left: path.len, off: 0, offTrack: null, wrong: false, drawnFrom: -1, then: then || null, forward };
  navSave();
  drawRetrace();
  // From where the person stands: in the middle of a track the message and the voice told the length of the whole of it
  // («2,74 км») beside the true «633 м» of the panel.
  const at = geo.me && Date.now() - geo.me.t < 120000 ? rtLocate(path, geo.me, null) : null, from = at ? at.along : 0;
  const left = path.len - from + (at ? at.d : 0);
  let gapLeft = 0;
  for (let i = 0; i < path.gap.length; i += 1) if (path.gap[i] && path.cum[i + 1] > from) gapLeft += path.cum[i + 1] - Math.max(path.cum[i], from);
  const gapNote = gapLeft > 30 ? `. ${fmtDist(gapLeft)} не записано — там смотрите по карте` : '';
  toast(`${forward ? 'По треку до конца' : 'Назад по треку до начала'}: ${fmtDist(left)}${gapNote}`, 6000);
  say(`${forward ? 'Ведём по треку. До конца' : 'Ведём назад по треку. До начала'} ${sayDist(left)}${gapLeft > 30 ? '. Часть пути не записана' : ''}`, { force: true });
  logEvent('retrace_start', { len: Math.round(path.len), gap: Math.round(path.gapLen), n: path.pts.length, then: !!then, forward });
  navOnFix();
}
// When «Назад по треку» was started on this track: kept with it, for the next start after a break.
const trackHomes = (t) => t.homes || [];
function homeBegun(t) {
  const own = [t, ...(t.parts || [])].filter((x) => trk.list.includes(x) || x === trk.cur);
  for (const x of own) {
    const last = (x.homes || [])[x.homes?.length - 1] || 0;
    if (Date.now() - last < 60000) continue;
    x.homes = [...(x.homes || []), Date.now()].slice(-20);
    if (x === trk.cur) saveCurTrack(true); else trackStore.put(x);
  }
}
function askHomeWay(t, opt, short, whole) {
  openModal({
    key: 'home-way', title: 'Как вести назад?',
    body: () => `<p style="margin-top:0">Ваш след на одном участке идёт туда и обратно рядом, до ${RT.homeM} м одна линия от другой.</p>
      <p>Если между ними нет тростника, трещин и берега — короткий путь: лишний круг вырезан. Если есть — точно по следу, со всем кругом.</p>`,
    foot: () => `<button type="button" class="btn" data-act="home-short">Короткий · ${fmtDist(short)}</button><button type="button" class="btn ghost" data-act="home-whole">Точно по следу · ${fmtDist(whole)}</button>`,
    homeWay: (any) => startRetrace(t, { ...opt, any }),
  });
}
// A saved track from its card: along it towards the end that is farther from the boat — from the launch to
// yesterday's spot by the same channels, or from the spot back to the launch.
function goByTrack(t) {
  const flat = t.segs.flat();
  if (flat.length < 2) { toast('В треке пока нет пройденного пути'); return; }
  const a = { lat: flat[0][0], lon: flat[0][1] }, b = { lat: flat[flat.length - 1][0], lon: flat[flat.length - 1][1] };
  const me = geo.me && Date.now() - geo.me.t < 120000 ? geo.me : null;
  startRetrace(t, { forward: !!me && distM(me, a) < distM(me, b) });
}
// Where the arrow points: the spot along the track, or the target itself.
const navAim = () => (nav.retrace?.via || nav.target);
function retraceStep(me) {
  const r = nav.retrace;
  if (!r) return;
  let loc = r.loc = rtLocate(r.path, me, r.loc);
  if (!loc) return;
  const acc = me.acc || 5, sog = geo.sog || 0;
  r.aim = r.via = rtAim(r.path, loc, me, { sog, corridor: Math.max(4, Math.min(8, acc)) });
  r.left = r.path.len - loc.along + loc.d;
  r.off = loc.d;
  r.turn = rtTurn(r.path, loc.along, Math.max(150, sog * 25));
  r.gap = rtGapAhead(r.path, loc.along, 200);
  // Off the line by more than the GPS error explains, for 4 s; back on it below 60 % of that — by metres, not by a GPS
  // grown worse: at ±60 m «Снова на треке» was said 50 m off it (26.12.2026).
  const lim = Math.max(10, 1.5 * acc), inGap = r.inGap = !!r.path.gap[loc.seg]; // the straight line of a gap is not the way
  if (loc.d > lim && !inGap) { if (!r.offSince) r.offSince = Date.now(); } else if (inGap || loc.d < Math.min(lim * 0.6, 15)) r.offSince = 0;
  r.onLine = !inGap && loc.d < 15;
  r.offTrack = r.offSince && Date.now() - r.offSince > 4000 ? { d: loc.d, side: loc.off > 0 ? 'right' : 'left' } : null;
  // The wrong way: going along the line away from its end for 6 s.
  let against = false;
  const other = courseValid() && loc.d < 40 && !inGap && Math.abs(angleDiff(rtHeading(r.path, Math.max(0, loc.along - 10), Math.min(r.path.len, loc.along + 10)), geo.cog)) > 120
    ? rtSameWay(r.path, me, geo.cog, Math.max(12, loc.d + 4)) : null;
  if (other) loc = r.loc = other;
  if (courseValid() && loc.d < 40 && !inGap) against = Math.abs(angleDiff(rtHeading(r.path, Math.max(0, loc.along - 10), Math.min(r.path.len, loc.along + 10)), geo.cog)) > 120;
  if (against) { if (!r.wrongSince) r.wrongSince = Date.now(); } else r.wrongSince = 0;
  r.wrong = !!r.wrongSince && Date.now() - r.wrongSince > 6000;
  if (Math.abs(loc.seg - r.drawnFrom) >= 3) drawRetraceRest();
}
// The line home on the map: bright, with a white edge, over any base map; the stretches not recorded dashed; only
// what is still ahead (the rest redrawn every few points).
const rtCasing = L.polyline([], { color: '#fff', weight: 11, opacity: 0.85, interactive: false, lineCap: 'round', lineJoin: 'round' });
const rtLine = L.polyline([], { color: '#c2255c', weight: 5, opacity: 1, interactive: false, lineCap: 'round', lineJoin: 'round' });
const rtGaps = L.polyline([], { color: '#c2255c', weight: 4, opacity: 0.9, dashArray: '2 10', interactive: false, lineCap: 'round' });
function drawRetrace() {
  const r = nav.retrace;
  if (!r) return;
  for (const l of [rtCasing, rtLine, rtGaps]) if (!layers.nav.hasLayer(l)) l.addTo(layers.nav);
  r.drawnFrom = -1;
  drawRetraceRest();
}
function drawRetraceRest() {
  const r = nav.retrace;
  if (!r) return;
  const from = Math.max(0, r.loc ? r.loc.seg : 0);
  r.drawnFrom = from;
  const pts = r.path.pts, gap = r.path.gap;
  const solid = [], gaps = [];
  let run = [];
  for (let i = from; i < pts.length; i += 1) {
    run.push([pts[i].lat, pts[i].lon]);
    if (i < pts.length - 1 && gap[i]) { if (run.length > 1) solid.push(run); gaps.push([[pts[i].lat, pts[i].lon], [pts[i + 1].lat, pts[i + 1].lon]]); run = []; }
  }
  if (run.length > 1) solid.push(run);
  rtCasing.setLatLngs(solid); rtLine.setLatLngs(solid); rtGaps.setLatLngs(gaps);
}
/* In the reeds: a channel the charts do not know. The charts show land or under half a metre where the boat goes at
   speed, and the straight line to the point crosses the reeds — so «Мелко впереди» and «Поверните левее на 145°» went
   on all the way along a channel (the angler's day test, 26.09.2026: 199 shoal banners in one channel). In the reeds
   the navigator keeps quiet about the depth and the course until open water; the named dangers stay. «In the reeds»:
   inside a reed bed of OpenStreetMap for 3 s, or going at speed where the charts say under half a metre for 10 s;
   out: 1 m of water and more for 10 s. */
function reedsAt(p) {
  for (const q of REEDS.polys) {
    if (p.lat < q.s || p.lat > q.n || p.lon < q.w || p.lon > q.e) continue;
    let inside = false;
    const r = q.ring;
    for (let i = 0, j = r.length - 1; i < r.length; j = i++) {
      const [xa, ya] = r[i], [xb, yb] = r[j];
      if ((ya > p.lat) !== (yb > p.lat) && p.lon < ((xb - xa) * (p.lat - ya)) / (yb - ya) + xa) inside = !inside;
    }
    if (inside) return true;
  }
  return false;
}
function updateReeds(me) {
  const now = Date.now(), sog = geo.sog || 0, lv = levelNow();
  if (!nav.depth || now - nav.depthT > 3000) { nav.depth = depthAt(me); nav.depthT = now; }
  const inPoly = reedsAt(me);
  // A narrow channel: by the charts shallow (or land) 15 m to both sides of the course while the boat goes at speed —
  // the shoal look-ahead's side lines lie in the reeds there, and warned at every bend (the angler's day test).
  // Where no depth grid is loaded (no signal, or none made for the place) no depth is not shallow water: open water was
  // taken for reeds, and the navigator went quiet about shoals and the course (24.12.2026).
  // By the model, not by a rock 40 m off: six seconds beside it were «reeds», and the next shoals went unsaid (26.12.2026).
  const known = gridKnown(me), g0 = known ? gridDepth(me) : null, dep = nav.depth;
  const d = known ? (g0 == null ? null : g0 + lv) : dep ? (dep.value ?? dep.max) + lv : null;
  let narrow = false;
  if (known && courseValid() && sog >= 1.5) {
    const side = (b) => { const g = gridDepth(destPoint(me, (geo.cog + b) % 360, 15)); return g == null || g + lv < 0.5; };
    narrow = side(90) && side(270);
  }
  const inside = inPoly || narrow || (sog >= 1.5 && (d == null ? known : d < 0.5));
  // A metre of water is out of the reeds in ten seconds; over a flat of 0,6–1 m it never came back: there in forty-five.
  const open = !inPoly && !narrow && d != null && d >= 0.6;
  if (inside) { if (!nav.reedsIn) nav.reedsIn = now; } else nav.reedsIn = 0;
  if (open || (!known && !inPoly)) { if (!nav.reedsOut) nav.reedsOut = now; } else nav.reedsOut = 0;
  if (open && d >= 1) { if (!nav.reedsDeep) nav.reedsDeep = now; } else nav.reedsDeep = 0;
  if (!known && !inPoly && sog >= 1.5 && !onIceNow()) { if (!nav.blindSince) nav.blindSince = now; } else nav.blindSince = 0;
  nav.blind = !!nav.blindSince && now - nav.blindSince > 10000;
  if (nav.blind && !nav.said.blind) { nav.said.blind = true; say('Глубин для этого места нет. О мелях не предупреждаю', { force: true }); logEvent('no_grid'); }
  if (!nav.inReeds && nav.reedsIn && now - nav.reedsIn > (inPoly ? 3000 : 6000)) {
    nav.inReeds = true; nav.shoal = null; nav.offSince = 0; nav.offCourse = null;
    if (!nav.said.reedsTold) { nav.said.reedsTold = true; toast('Протока или тростник: карты глубин их не знают — о мели и курсе не подсказываю до открытой воды', 6000); }
    // Aloud too: whoever goes by ear took the silence for clear water (27.12.2026). Again after ten minutes.
    if (!onIceNow() && !onFootNow() && !(now - nav.said.reedsSaidT < 600000)) { nav.said.reedsSaidT = now; say('О мелях не предупреждаю. Смотрите по карте', { force: true }); }
    logEvent('reeds_in', { poly: inPoly, narrow, d: d == null ? null : Math.round(d * 10) / 10 });
  }
  if (nav.inReeds && nav.reedsOut && ((nav.reedsDeep || !known) ? now - (nav.reedsDeep || nav.reedsOut) > 10000 : now - nav.reedsOut > 45000)) { nav.inReeds = false; logEvent('reeds_out'); }
}
// The track to go back by: the one being recorded, or the last one finished within 12 h.
function retraceTrack() {
  const t = trk.cur;
  if (t && t.segs.flat().length > 1) return wholeTrip(t);
  const last = trk.list.find((x) => x.state === 'done' && !x.imported && x.segs?.flat().length > 1);
  return last && Date.now() - (last.end || last.start) < 12 * 3600000 ? wholeTrip(last) : null;
}
// One trip in several tracks: saved at the fishing place, and the next one begun there by itself with «Вести» — «Назад по
// треку» then led to the place where it began, on the lake, not home (26.12.2026). A track that ends where and not long
// before this one begins goes before it.
function wholeTrip(t) {
  const parts = [];
  let first = t;
  for (;;) {
    const a = first.segs.flat()[0];
    const was = a && trk.list.filter((x) => x !== first && x.state === 'done' && !x.imported && !parts.includes(x) && x.segs?.flat().length > 1 && x.end <= a[2] + 60000 && a[2] - x.end < 12 * 3600000)
      .sort((x, y) => y.end - x.end)[0];
    const z = was && was.segs.flat().slice(-1)[0];
    if (!z || distM({ lat: z[0], lon: z[1] }, { lat: a[0], lon: a[1] }) > 300) break;
    parts.unshift(was); first = was;
  }
  if (!parts.length) return t;
  return { ...t, name: parts[0].name, start: parts[0].start, segs: [...parts, t].flatMap((x) => x.segs), homes: [...parts, t].flatMap((x) => x.homes || []), parts: [...parts, t] };
}
// «К машине»: along the track when the track began at the car (a boat in the reeds cannot go «по прямой»), the
// last metres straight.
function carTrack() {
  const c = state.car, t = retraceTrack();
  if (!c || !t) return null;
  const first = t.segs.flat()[0];
  return first && distM({ lat: first[0], lon: first[1] }, c) <= 400 ? t : null;
}

/* ---------- the navigation screen ---------- */
function updateNavArrow() {
  if (!nav.on) return;
  const me = geo.me;
  const box = $('#ntArrowBox'), arrow = $('#ntArrow');
  if (!me) { box.classList.add('north'); arrow.style.transform = 'rotate(0deg)'; return; }
  const brg = bearing(me, navAim());
  const hd = headingNow();
  // Standing without a compass: the map keeps the last course up, and the arrow agrees with the map (it turned to «north
  // up» by itself, 90° off the picture beside it: 26.12.2026).
  const up = (360 - map.getBearing()) % 360, turned = !hd && Math.abs(angleDiff(0, up)) > 1;
  box.classList.toggle('north', !hd && !turned);
  arrow.style.transform = `rotate(${Math.round(hd ? angleDiff(hd.h, brg) : turned ? angleDiff(up, brg) : brg)}deg)`;
}
function cutOff(el) {
  const r = document.createRange(); r.selectNodeContents(el);
  return r.getBoundingClientRect().width > el.getBoundingClientRect().width + 0.05;
}
function updateNavFields(force = false) {
  if (!nav.on) return;
  const now = Date.now();
  if (!force && Math.abs(now - nav.lastFields) < 900) return;
  nav.lastFields = now;
  const me = geo.me, t = nav.target;
  const setText = (sel, v) => { const el = $(sel); if (el && el.textContent !== v) el.textContent = v; };
  const gpsDot = $('#ntGps .gps-dot');
  if (!me) {
    setText('#ntDist', '—');
    setText('#ntLine2', geo.error === 1 ? 'Геопозиция запрещена' : 'Ищу спутники… На открытом месте это до минуты.');
    setText('#nfSpeed', '—'); setText('#nfCourse', '—'); setText('#nfCourseSrc', 'нет GPS');
    gpsDot.className = 'gps-dot'; setText('#ntGpsText', 'GPS');
    updateNavArrow(); navBanner(); updateRecenter();
    return;
  }
  const age = now - me.t;
  const stale = age > 10000;
  const d = nav.retrace ? nav.retrace.left : distM(me, t), brg = bearing(me, navAim());
  if (nav.hold) {
    // The big figure stays a distance (to the point = the drift); the words say what it is.
    const from = bearing(t, me);
    setText('#ntDist', `${Math.round(d)} м`);
    setText('#ntLine2', `Снос: ${rumb(from)} от точки`);
  } else {
    setText('#ntDist', `${me.est || towerPlace(me) ? '≈ ' : ''}${fmtDist(d)}`);
    let eta = '';
    if (courseValid()) {
      const vmg = geo.sog * Math.cos(toRad(brg - geo.cog));
      if (vmg * 3.6 >= 1) { const ms = (d / vmg) * 1000; eta = `в ${fmtTime(now + ms)} (${fmtDur(ms)})`; }
      else if (vmg < -0.3) eta = 'удаляетесь';
    }
    // On the way back: the next turn of the channel instead of the bearing (the bearing of a spot 20 m ahead says little).
    const tr = nav.retrace?.offTrack ? null : nav.retrace?.turn;
    const where = tr && tr.d <= 300 && nav.retrace.off < 30 ? `${turnWords(tr.angle)} через ${fmtDist(tr.d)}` : `на ${deg0(brg)}° ${rumb(brg)}`;
    setText('#ntLine2', `${stale ? (me.est ? 'примерно · ' : 'с последнего места · ') : nav.retrace ? 'по треку · ' : ''}${where}${eta ? ` · ${eta}` : ''}`);
  }
  // GPS quality: colour and words, not colour alone.
  gpsDot.className = `gps-dot ${stale ? 'r' : me.acc <= 10 ? 'g' : me.acc <= 30 ? 'y' : 'r'}`;
  setText('#ntGpsText', DEMO.on ? 'ДЕМО' : me.est ? 'примерно' : stale ? `${fmtClock(age)} назад` : `±${Math.round(me.acc)} м`);
  // Speed, course, depth.
  $('#navBottom').classList.toggle('stale', stale);
  setText('#nfSpeed', speedValue(geo.sog));
  const unit = $('#nfSpeed')?.nextElementSibling; if (unit && unit.textContent !== speedUnit()) unit.textContent = speedUnit();
  $('#nfSpeed').parentElement.classList.toggle('stale', stale);
  const hd = headingNow();
  setText('#nfCourse', hd ? `${deg0(hd.h)}°` : '—');
  // «ВСВ · GPS»: short enough for the low row of the navigator (28.09.2026: «ВСВ · по…»)
  setText('#nfCourseSrc', hd ? `${rumb(hd.h)} · ${hd.src === 'gps' ? 'GPS' : 'компас'}` : (geo.sog != null && geo.sog * 3.6 < 3 ? 'стоим' : 'нет курса'));
  if (now - nav.depthT > 3000 || force) {
    nav.depthT = now;
    nav.depth = depthAt(me);
  }
  // The big figure is the water there is NOW (the chart depth plus today's level against the charts' zero) —
  // the same figure the shoal warning counts; the chart's own is under it.
  const dep = nav.depth, lv = levelNow();
  const depText = !dep ? '—' : dep.value != null ? fmtM(Math.max(0, dep.value + lv)) : `${fmtM(Math.max(0, dep.min + lv), 0)}–${fmtM(Math.max(0, dep.max + lv), 0)}`;
  setText('#nfDepth', depText);
  const depUnit = $('#nfDepth')?.nextElementSibling;
  const du = !dep ? 'нет карты' : `м ${levelByHand() ? '· вручную' : 'сейчас'}`;
  if (depUnit && depUnit.textContent !== du) depUnit.textContent = du;
  // A narrow phone: the short word instead of one cut off («м сей…», «ЮЮЗ · G…»). Measured to parts of a dot: scrollWidth
  // is a whole number, and half a dot too many already takes three letters away.
  for (const [el, brief] of [[$('#nfCourseSrc'), hd && rumb(hd.h)], [depUnit, dep && 'м']]) if (brief && el && cutOff(el)) el.textContent = brief;
  $('#nfDepthBox').classList.toggle('shallow', !!dep && !onFootNow() && (dep.value ?? dep.max) + lv <= (+state.settings.shallow || 1.5));
  updateNavArrow();
  navBanner();
  updateRecenter();
  updateTrackUi();
}
// «налево», «резко направо», «разворот налево» — the size of a turn of the track in words.
function turnWords(angle) {
  const a = Math.abs(angle), side = angle > 0 ? 'направо' : 'налево';
  return a >= 150 ? `разворот ${side}` : a >= 100 ? `резко ${side}` : side;
}
// One banner at a time: GPS lost > the way back (wrong way, off the track) > shoal ahead > a gap in the track > arrival > off course.
// A danger or a shoal this close goes before «левее трека», on the screen and by voice.
const dangerClose = () => (nav.hazard && nav.hazard.d < 300) || (nav.shoal && nav.shoal.d < 200);
// Off the own track by a shoal: the track is the water already checked — said together with the shoal (24.12.2026:
// for 40 s only «Мель! 30 метров» was heard, and not where the way was).
// «Возьмите левее» is told by the boat's own course: by the direction of the track a boat turned the other way was sent
// off it (26.12.2026). Going along the line (give or take 60°) — also on which side of it one is.
function trackBack() {
  const r = nav.retrace, o = r?.offTrack, me = geo.me;
  if (!o || !me || !r.loc) return null;
  if (!courseValid()) return { d: o.d, along: '', turn: '', back: false, on: false };
  const line = rtHeading(r.path, Math.max(0, r.loc.along - 10), Math.min(r.path.len, r.loc.along + 10));
  const along = Math.abs(angleDiff(line, geo.cog)) < 60 ? (o.side === 'right' ? 'правее' : 'левее') : '';
  const diff = angleDiff(geo.cog, bearing(me, navAim())), on = Math.abs(diff) < 15;
  return { d: o.d, along, turn: on ? '' : diff > 0 ? 'правее' : 'левее', back: Math.abs(diff) > 135, on };
}
const trackSide = () => trackBack()?.turn || '';
const trackSay = () => (trackSide() ? `. След ${trackSide()}, ${sayDist(nav.retrace.offTrack.d)}` : '');
function navBanner() {
  const me = geo.me;
  let b = null;
  const r = nav.retrace, gone = nav.mob ? null : lostBanner();
  if (nav.mob) { setBanner({ cls: 'danger', key: 'mob', html: mobBannerHtml() }); mobBannerTick(); return; }
  // The red strip closed by hand: what was said by the last place says nothing of now («Поверните левее» stood on).
  if (!nav.arrived && me && Date.now() - me.t > 15000) {
    nav.offCourse = null; nav.offSince = 0; nav.shoal = null; nav.hazard = null; nav.place = null;
    if (r) { r.wrong = false; r.wrongSince = 0; r.offTrack = null; r.offSince = 0; }
  }
  if (gone) b = gone;
  else if (guard.on && guard.w.alarmed) b = guardBanner();
  else if (r?.wrong && !nav.arrived) b = { cls: 'danger', key: 'rtwrong', html: `${ic('restart-alt')} Не туда: трек ведёт в другую сторону — разворачивайтесь` };
  else if (r?.offTrack && !nav.arrived && !dangerClose()) {
    const o = trackBack();
    b = { cls: o.d > 25 ? 'danger' : 'warn', key: `rtoff${o.along}${o.turn}${o.back}${Math.round(o.d / 5)}`,
      html: `${ic(o.back ? 'restart-alt' : o.turn === 'левее' ? 'chevron-left' : o.turn ? 'chevron-right' : 'warning')} ${o.along ? `Вы ${o.along} трека на ${Math.round(o.d)} м` : `Трек в ${Math.round(o.d)} м от вас`}${o.back ? ' — сзади, развернитесь' : o.turn ? ` — возьмите ${o.turn}` : ''}` };
  } else if (nav.hazard && !(nav.shoal && nav.shoal.d < nav.hazard.d)) {
    const h = nav.hazard;
    const where = courseValid() ? 'впереди' : 'рядом';
    b = { cls: h.d < 150 ? 'danger' : '', key: `hz${h.lat}${Math.round(h.d / 10)}`, html: `${ic('warning')} ${esc(h.name)} — ${fmtDist(h.d)} ${where}` };
  } else if (nav.shoal) {
    const s = nav.shoal;
    b = { cls: s.d < 150 || s.depth < 1 ? 'danger' : '', key: `sh${Math.round(s.d / 30)}${Math.round(s.depth * 10)}`, html: `${ic('warning')} Мелко впереди: ${s.depth < 0.5 ? 'меньше 0,5' : fmtM(s.depth)} м через ${fmtDist(s.d)}${trackSide() ? ` · след ${trackSide()}, ${fmtDist(r.offTrack.d)}` : ''}` };
  } else if (r?.gap && r.gap.d < 150 && !nav.arrived) {
    const g = r.gap;
    b = { cls: 'warn', key: `rtgap${g.seg}`, html: `${ic('warning')} ${g.d < 15 ? 'Здесь' : `Через ${fmtDist(g.d)}`} трек не записан: ${fmtDist(g.len)} по прямой — смотрите по карте` };
  } else if (nav.place && !nav.arrived) {
    b = { cls: '', key: `pl${nav.place.key}`, html: `${ic('warning')} ${esc(nav.place.text)}` };
  } else if (nav.arrived && nav.drift) {
    b = { cls: 'warn', key: `drift${Math.round(nav.d / 10)}`, html: `${ic('warning')} Сносит с точки: ${fmtDist(nav.d)}` };
  } else if (nav.arrived) {
    b = { cls: 'ok', key: `arr${nav.hold}${guard.on ? guardText() : ''}`, html: `<span>${ic('check-circle')} ${nav.hold ? 'Слежу за точкой' : 'Вы на месте'} · ${esc(nav.target.title)}${guard.on ? ` · сторож: ${guardText()}` : ''}</span><span class="nbb"><button type="button" data-act="nav-end-ask">Завершить</button><button type="button" data-act="nav-mark">Метка</button>${nav.hold ? '' : '<button type="button" data-act="nav-hold">Держать точку</button>'}</span>` };
  } else if (nav.left != null && Date.now() - nav.leftT < 10000) {
    b = { cls: '', key: `left${Math.round(nav.left)}`, html: `Ушли с точки на ${fmtDist(nav.left)}` };
  } else if (wayNear()) {
    b = wayBanner(); // «Поверните» would lead onto the shoal
  } else if (nav.offCourse != null) {
    const a = Math.round(Math.abs(nav.offCourse) / 5) * 5;
    b = { cls: '', key: `off${a}${nav.offCourse > 0}`, html: `${ic(nav.offCourse > 0 ? 'chevron-right' : 'chevron-left')} Поверните ${nav.offCourse > 0 ? 'правее' : 'левее'} на ${a}°` };
  } else if ((nav.blind || nav.inReeds) && !onFootNow()) {
    b = { cls: '', key: nav.blind ? 'blind' : 'reeds', html: `${ic('warning')} ${nav.blind ? 'Глубин здесь нет — о мелях не предупреждаю' : 'Протока или нет глубин на карте — о мелях не предупреждаю'}` };
  } else if (guard.on) {
    // «Сторож места» on in navigation: its chip is put away with the others — say here that it watches.
    b = guardBanner();
  }
  setBanner(b);
  if (gone) lostBannerTick();
}
function guardBanner() {
  return guard.blind ? { cls: 'danger', key: 'guardblind', html: `${ic('warning')} Сторож не видит спутников — следите сами` } : guard.w.alarmed ? { cls: 'danger', key: `guarda${guardText()}`, html: `${ic('warning')} Место сдвинулось на ${Math.round(guard.w.d)} м${guard.w.doubt ? ' — GPS неточный, сверьтесь с берегом' : ''}` }
    : { cls: '', key: `guard${guardText()}`, html: `${ic('warning')} Сторож места: ${guardText()}${guard.w.anchor ? `, тревога дальше ${guard.r} м` : ''}` };
}
function setBanner(b) {
  const el = $('#navBanner');
  const on = !!b;
  let changed = document.body.classList.contains('nav-banner-on') !== on;
  if (!b) { if (!el.hidden) { el.hidden = true; nav.banner = ''; } }
  else {
    if (nav.banner !== b.key) { nav.banner = b.key; el.className = `nav-banner ${b.cls}`; el.innerHTML = b.html; changed = true; }
    el.hidden = false;
  }
  if (!changed) return;
  document.body.classList.toggle('nav-banner-on', on);
  // The buttons under the banner take their places in this same frame: its height as it is now, then the fit. Left
  // to the size observer, that came two frames later, and on a phone on its side SOS stood on «Авто» meanwhile
  // (26.09.2026).
  if (on && el.offsetHeight) document.body.style.setProperty('--nb-h', `${el.offsetHeight}px`);
  navFit();
}
// The real heights of the navigation panels and the banner go to CSS (--nt-h, --nb-h, --nbot-h): the banner, the
// compass and SOS stand below them however the text wraps (a two-row arrival banner used to cover SOS); «+ −», «Авто»,
// «Ко мне» and the scale stand above the bottom panel whatever its height (28.09.2026: the panels got lower).
function navMeasure() {
  for (const [id, prop] of [['navTop', '--nt-h'], ['navBanner', '--nb-h'], ['navBottom', '--nbot-h']]) {
    const el = document.getElementById(id);
    if (!el.hidden && el.offsetHeight) document.body.style.setProperty(prop, `${el.offsetHeight}px`);
  }
}
const navSizes = new ResizeObserver(() => {
  navMeasure();
  requestAnimationFrame(navFit); // the next frame: a change of the layout inside the observer would call it again at once
});
// The column grows when «Тёмный экран» shows up, «Авто» appears with the navigator: both count for navFit.
for (const id of ['navTop', 'navBanner', 'zoomAuto']) navSizes.observe(document.getElementById(id));
// The bottom panel through its rows: on its side the panel itself stretches with --nt-h, set right here.
for (const el of document.querySelectorAll('#navBottom .nb-fields, #navBottom .nb-buttons')) navSizes.observe(el);
navSizes.observe($('.mu-right'));
// The right column (Слои, Тёмный экран, SOS) must not touch «+ − Авто»: where the height is short — iPhone SE in
// Safari, or any phone once a banner pushes the column down — it becomes a row along the top (26.09.2026: «+» covered
// SOS). Measured with the column in place, each time the sizes change.
function navFit() {
  const body = document.body;
  body.classList.remove('nav-row');
  if (body.dataset.mode !== 'nav') return;
  const rects = (sel) => [...document.querySelectorAll(sel)].filter((el) => !el.hidden && el.offsetParent).map((el) => el.getBoundingClientRect());
  const col = rects('.mu-right > .fab'), zoom = rects('#zoomGroup, #zoomAuto');
  const near = (a, b) => a.left < b.right + 8 && b.left < a.right + 8 && a.top < b.bottom + 8 && b.top < a.bottom + 8;
  if (col.some((a) => zoom.some((b) => near(a, b)))) body.classList.add('nav-row');
}
addEventListener('resize', () => requestAnimationFrame(() => { navMeasure(); navFit(); }));
// «Завершить»: the confirmation and the navigation leave together.
function endNav() {
  const i = ui.stack.findIndex((l) => l.kind === 'nav');
  if (i < 0) { closeTop(); return; }
  ui.endingNav = true;
  closeLayers(ui.stack.length - i);
}
function handleNavAction(act, el) {
  switch (act) {
    case 'nav-continue': closeTop(); break;
    case 'far-straight': { const t = topLayer()?.target; if (t) startNav(t, { ask: false }); break; }
    case 'home-short': case 'home-whole': { const go = topLayer()?.homeWay; if (go) go(act === 'home-short'); break; }
    case 'nav-end': endNav(); break;
    case 'nav-end-ask': confirmEndNav(false); break;
    case 'nav-hold': nav.hold = true; nav.holdAsk = true; navBanner(); navOnFix(); break;
    case 'nav-mark': quickMark(); break;
    case 'nav-whole': closeTop(); wholeRoute(); break;
    case 'saver': showSaver(); break;
    case 'nav-layers': closeTop(); openLayersSheet('layers'); break;
    case 'nogps': openNoGps(); break;
    case 'gps-hide': lost.hush = true; logEvent('gps_hide'); navBanner(); break;
    case 'nogps-sos': closeTop(); setTimeout(openSos, 60); break;
    case 'nogps-shore': startNav({ lat: +el.dataset.lat, lon: +el.dataset.lon, title: el.dataset.name }); break;
    case 'reckon': boatSpeed(+el.dataset.kmh); break;
    case 'reckon-ask': if (lost.dr) lost.dr.ask = true; navBanner(); break;
    case 'gps-jump-ok': jumpAccept(); break;
    case 'guard-on': closeTop(); guardStart(); break;
    case 'mob': manOverboard(); break; // never the event as «more»
    case 'mob-done': mobDone(); break;
    case 'ice-fall': openIceFall(); break;
    case 'guard-sheet': closeTop(); openGuardSheet(); break;
    case 'guard-off': guardClose(); guardStop(); break;
    case 'guard-reset': guardClose(); guard.was = null; guard.w = new DriftWatch(guard.r); guardSave(); renderChips(); toast('Сторож: запоминаю новое место'); break;
    case 'guard-ice': closeTop(); setTimeout(guardAlarm, 60); break;
    case 'demo': startDemo(); break;
    case 'nav-orient': {
      const v = el.dataset.val;
      closeTop();
      const go = () => { nav.followBefore = v; setFollow(v); };
      if (v === 'compass') enableCompass().then((ok) => { if (ok) go(); }); else go();
      break;
    }
    default: return false;
  }
  return true;
}
function openNavMore() {
  const cur = geo.follow === 'free' ? (nav.followBefore || 'north') : geo.follow;
  openModal({
    key: 'nav-more', title: 'Ещё',
    body: () => `
      ${retraceTrack() && !nav.retrace ? listRow({ icon: 'restart-alt', title: 'Назад по треку', sub: 'той же дорогой, что пришли: по протокам, в туман и в пургу', attrs: 'data-act="retrace"' }) : ''}
      ${state.car && nav.target?.title !== 'Машина' ? listRow({ icon: 'directions-car', title: 'К машине', sub: carTrack() ? 'по треку, последние метры по прямой' : geo.me ? `${fmtDist(distM(geo.me, state.car))} по прямой` : 'отмеченная машина', attrs: 'data-act="car-go"' }) : ''}
      ${iceRescueTime() ? listRow({ icon: 'warning', title: '<span style="color:var(--danger)">Провалился под лёд</span>', sub: 'позвонить 112, координаты, что делать', attrs: 'data-act="ice-fall"' }) : ''}
      ${listRow({ icon: 'warning', title: '<span style="color:var(--danger)">Человек за бортом</span>', sub: 'отметить место и сразу вести к нему', attrs: 'data-act="mob"' })}
      ${guard.on ? listRow({ icon: 'anchor', title: 'Сторож места включён', sub: 'настроить или выключить', attrs: 'data-act="guard-sheet"' }) : listRow({ icon: 'anchor', title: 'Сторож места', sub: 'скажу, если место относит: льдина, якорь', attrs: 'data-act="guard-on"' })}
      ${listRow({ icon: 'edit', title: 'Сообщить о проблеме', sub: 'что работает не так — с журналом за 40 минут', attrs: 'data-act="report-problem"' })}
      <details style="margin-top:8px"><summary><b>Настройки навигатора</b></summary>
      <h3>Карта</h3>
      <div class="seg">${[['north', 'Север'], ['course', 'По курсу'], ['compass', 'По компасу']].map(([k, t]) => `<button type="button" data-act="nav-orient" data-val="${k}" class="${cur === k ? 'on' : ''}">${t}</button>`).join('')}</div>
      <label class="check switch"><span>Автомасштаб<br><span class="small muted">по скорости и расстоянию до точки — то же, что «Авто» у «+ −»</span></span><input type="checkbox" data-setting="autoZoom" ${state.settings.autoZoom && !nav.autoZoomPaused ? 'checked' : ''}></label>
      ${sw('navShowPoints', 'Показать точки рыбаков')}
      <label class="check switch"><span>Тёмная тема</span><input type="checkbox" data-night ${document.documentElement.dataset.theme === 'night' ? 'checked' : ''}></label>
      ${sw('sound', 'Звук прибытия и опасности')}
      ${sw('voice', 'Голосовые подсказки', 'до точки, правее/левее, мель, прибытие')}
      ${sw('keepAwake', 'Не гасить экран и после навигации')}
      <div class="small muted" style="margin-top:8px">Радиус прибытия</div>
      ${seg('arrivalR', [[15, '15 м'], [30, '30 м'], [50, '50 м'], [100, '100 м']], state.settings.arrivalR)}
      <div class="small muted" style="margin-top:8px">Скорость</div>
      ${seg('units', [['kmh', 'км/ч'], ['kn', 'узлы']], state.settings.units)}
      </details>
      <p class="small muted">Цель: ${esc(nav.target.title)} · ${fmtDM(nav.target.lat, nav.target.lon)}</p>`,
  });
}
// «Глубина» on the navigation screen → where the figure comes from and how far to trust it (owner, 25.09.2026:
// the years and the accuracy are wanted, but not on the screen itself).
function openDepthInfo() {
  const me = geo.me, dep = me ? depthAt(me) : null, lv = levelNow(), src = me ? depthSource(me) : null;
  const near = me ? dangersNear(me, 300) : [];
  openModal({
    key: 'depth-info', title: 'Глубина под лодкой',
    body: () => `${dep ? `<p><b>${fmtM(Math.max(0, (dep.value ?? dep.min) + lv))} м сейчас</b> — по карте ${dep.value != null ? fmtM(dep.value) : `${dep.min}–${dep.max}`} м, уровень озера ${lv < 0 ? 'ниже' : 'выше'} среднего на ${fmtM(Math.abs(lv))} м (${esc(levelSourceText())}).</p>` : '<p>Здесь глубин на картах нет.</p>'}
      ${src ? `<p class="small">Откуда: навигационная ${esc(src.survey || 'карта')} — «${esc(src.title || src.id)}». Между отметками карты глубина рассчитана.</p>` : ''}
      ${dep?.danger ? '<p class="small"><b>Здесь рядом мель или камень</b> — глубина взята по ней, а не по расчёту.</p>' : ''}
      <p class="small">Насколько верить: обычно расчёт отличается от карты на 0,3 м, в одном месте из десяти — больше чем на метр. Отдельный камень расчёт сглаживает, поэтому ~900 известных мелей и камней (отметки карт над опасностями и мели, найденные сверкой с картами Garmin) навигатор учитывает отдельно: глубина — меньшая из двух.</p>
      <p class="small">Карты сняты в 1930–1990-х: устья заносит, фарватеры углубляют. На мелководье и у камней смотрите эхолот.${near.length ? ` Мелей и камней в 300 м от вас: ${near.length}.` : ''}</p>`,
  });
}
function onSettingChange(key) {
  if (key === 'view' && typeof applyView === 'function') changeView();
  if (key === 'simpleCatch') render();
  if (key === 'voice') { updateVoiceBtn(); if (state.settings.voice) loadVoice({ net: true }); else hush(); }
  if (key === 'voiceBy') { hush(); refreshPage('me'); }
  if (key === 'voiceBy' || key === 'voiceRate') voiceTest();
  if (key === 'boat') {
    refreshPage('today');
    renderChips();
    if (topLayer()?.key === 'day') renderModalBody(topLayer(), true);
  }
  if (key === 'units') updateNavFields(true);
  if (key === 'autoZoom') { if (state.settings.autoZoom) nav.autoZoomPaused = false; updateZoomAuto(); if (nav.on) { nav.firstPlace = true; navOnFix(); } }
  if (key === 'orient' && nav.on && geo.follow !== 'free') setFollow(state.settings.orient === 'course' ? 'course' : 'north');
  if (key === 'guardR') { guard.r = +state.settings.guardR || 50; guard.w.r = guard.r; renderChips(); }
}

/* ---------- sound, wake lock, the page going to the background ---------- */
function unlockAudio() {
  try {
    if (!nav.audio) nav.audio = new (window.AudioContext || window.webkitAudioContext)();
    if (nav.audio.state === 'suspended') nav.audio.resume();
    // iPhone: play even with the ring/silent switch on silent.
    if (navigator.audioSession && state.settings.sound) navigator.audioSession.type = 'playback';
  } catch { nav.audio = null; }
  if (!state.settings.voice || !hasOwn()) return;
  OwnVoice.unlock(true);
  // The phone's own voice is the fallback, and an iPhone lets it speak later only if a tap has woken it (as «Ау» does).
  if (voiceState.primed || !('speechSynthesis' in window)) return;
  voiceState.primed = true;
  try { const u = new SpeechSynthesisUtterance(' '); u.volume = 0; speechSynthesis.speak(u); } catch { /* no speech */ }
}
function beep(kind) {
  if (!state.settings.sound || !nav.audio) return;
  try {
    const ctx = nav.audio, t0 = ctx.currentTime + 0.02;
    nav.beepEnd = Math.max(nav.beepEnd || 0, Date.now() + 650); // the words come after it: say()
    const tones = kind === 'arrive' ? [[880, 0, 0.18], [1175, 0.22, 0.32]] : [[660, 0, 0.14], [660, 0.22, 0.14], [660, 0.44, 0.14]];
    for (const [f, s, dur] of tones) {
      const o = ctx.createOscillator(), g = ctx.createGain();
      o.type = 'sine'; o.frequency.value = f;
      g.gain.setValueAtTime(0.0001, t0 + s);
      g.gain.exponentialRampToValueAtTime(0.5, t0 + s + 0.02);
      g.gain.exponentialRampToValueAtTime(0.0001, t0 + s + dur);
      o.connect(g); g.connect(ctx.destination);
      o.start(t0 + s); o.stop(t0 + s + dur + 0.05);
    }
  } catch { /* no sound */ }
}
/* ---------- voice: short Russian phrases, so the phone can stay in the holder or under the dark screen ----------
   The recorded voice first (voice.js; chosen by the owner 26.12.2026): it needs no network and is the same on every phone.
   What it cannot say, or while its file is not here yet — the voice of the phone, never silence. The first phrase is said
   inside the tap on «Вести» — iPhone lets a page sound only after that. A phrase is not repeated within a minute. */
const voiceState = { last: '', lastT: 0, asked: 0, by: '' };
const VOICE_PACK = 'voice/ladoga-2.bin'; // recorded anew after a release — a new name, or people keep the old one
const hasOwn = () => typeof OwnVoice !== 'undefined' && state.settings.voiceBy !== 'phone';
const hush = () => { try { speechSynthesis.cancel(); } catch { /* no speech */ } if (typeof OwnVoice !== 'undefined') OwnVoice.stop(); };
// Some seventeen megabytes, apart from the program: an update never waits for them. From the phone at once; from the network some
// seconds after the start, when the map and the forecast have come, and again when the signal is back.
async function loadVoice({ net = false, now = false } = {}) {
  if (!hasOwn() || OwnVoice.fresh(VOICE_PACK) || (!state.settings.voice && !now)) return hasOwn() && OwnVoice.fresh(VOICE_PACK);
  // Not over a weak signal and not on the way: there the map and the forecast need it more, and a torn file starts anew.
  if (net && !now) { if (nav.on || navigator.onLine === false || /2g|3g/.test(navigator.connection?.effectiveType || '') || navigator.connection?.saveData || Date.now() - voiceState.asked < 600000) return false; voiceState.asked = Date.now(); }
  const ok = await OwnVoice.load(VOICE_PACK, net || now);
  if (!ok && net && Date.now() - voiceState.asked < 5000) voiceState.asked = 0; // no network at all: the next «online» asks again
  if (net || now) logEvent('voice_pack', { ok });
  if (ok && $('#voiceSet')) refreshPage('me');
  return ok;
}
if (typeof OwnVoice !== 'undefined') {
  OwnVoice.note = (x) => { if (x !== voiceState.by) { voiceState.by = x; logEvent('voice_by', { s: x }); } };
  setTimeout(() => loadVoice().then((ok) => { if (!ok) setTimeout(() => loadVoice({ net: true }), 8000); }), 1500);
  window.addEventListener('online', () => setTimeout(() => loadVoice({ net: true }), 5000));
  // The navigator came back by itself after the page was read again: the first touch of anything gives the sound.
  document.addEventListener('click', () => { if (state.settings.voice && hasOwn() && (nav.on || guard.on || trk.cur)) OwnVoice.unlock(true); }, true);
}
/* The voice of the phone, the spare one. The first Russian voice in the list was often a compressed or a male one (owner,
   26.09.2026: «хороший, приятный женский»): the best female voice the phone has — an improved/premium one first (iPhone:
   «Милена (улучшенный)» once downloaded), one that needs the internet only while online. */
const VOICE_FEMALE = /milena|милена|irina|ирина|svetlana|светлана|dariya|darya|дарья|дария|katya|катя|alena|alyona|алёна|алена|anna\b|анна|ekaterina|екатерина|tatyana|татьяна|google русский|female|женск/i;
const VOICE_MALE = /yuri|юрий|pavel|павел|dmitr|дмитрий|maxim|максим|aleksandr|александр|\bmale\b|мужск/i;
function ruVoices() {
  try { return speechSynthesis.getVoices().filter((v) => /^ru/i.test(v.lang)); } catch { return []; }
}
ruVoices(); // Chrome and Android give the list a moment after it is asked for the first time
function voiceScore(v) {
  const n = `${v.name} ${v.voiceURI || ''}`;
  let s = 0;
  if (VOICE_FEMALE.test(n)) s += 30;
  if (VOICE_MALE.test(n)) s -= 30;
  if (/premium|премиум/i.test(n)) s += 25; else if (/enhanced|natural|neural|улучш/i.test(n)) s += 20;
  if (v.localService === false) s += navigator.onLine ? 5 : -100;
  if (v.default) s += 1;
  return s;
}
const pickVoice = () => ruVoices().sort((a, b) => voiceScore(b) - voiceScore(a))[0] || null;
function phoneSay(text) {
  if (!('speechSynthesis' in window)) return;
  try {
    const u = new SpeechSynthesisUtterance(text);
    u.lang = 'ru-RU'; u.rate = Math.max(0.7, Math.min(1.4, +state.settings.voiceRate || 1)); u.pitch = 1;
    const v = pickVoice();
    if (v) u.voice = v;
    speechSynthesis.cancel();
    speechSynthesis.speak(u);
  } catch { /* no speech on this phone */ }
}
// own — the words for the recorded voice, the best first: without the names the person has given, and in common words for a
// name the data have brought since the recording. The voice of the phone says the text itself. A new phrase cuts the old one.
function say(text, { force = false, test = false, own = text } = {}) {
  if ((!state.settings.voice && !test) || !text) return;
  const now = Date.now();
  if (!force && text === voiceState.last && now - voiceState.lastT < 60000) return;
  if (!test) { voiceState.last = text; voiceState.lastT = now; }
  let mine = false;
  if (hasOwn() && OwnVoice.ready()) {
    const words = [].concat(own).find((t) => OwnVoice.has(t));
    if (words) {
      try { speechSynthesis.cancel(); } catch { /* no speech */ }
      // After the signal of a danger, not over it.
      mine = OwnVoice.say(words, { how: true, wait: Math.max(0, (nav.beepEnd || 0) - now) / 1000, fallback: () => phoneSay(text) });
    }
  }
  if (!mine) { if (typeof OwnVoice !== 'undefined') OwnVoice.stop(); phoneSay(text); }
  // The name of a point is the person's own words: not into the log, which goes to the server.
  if (!test) logEvent('voice', { text: nav.target?.title ? text.split(nav.target.title).join('…') : text, by: mine ? 'own' : 'phone' });
}
// The voice on the navigation screen: one tap, and it is seen at once whether it speaks (owner, 26.09.2026: «не нашёл
// кнопки голосовых команд, включить-выключить»; the switch lived only in the settings).
async function voiceTest() {
  unlockAudio();
  const words = 'Через 60 метров налево. Впереди мелко: полтора метра. Вы на месте';
  if (hasOwn() && !OwnVoice.ready()) toast('Скачиваю голос «Ладоги»…', 4000);
  if (hasOwn() && !(await loadVoice({ now: true })) && !OwnVoice.ready()) toast('Голос «Ладоги» ещё не скачан: нет сети. Пока говорит голос телефона', 6000);
  say(words, { force: true, test: true });
}
function toggleVoice() {
  unlockAudio();
  setSetting('voice', !state.settings.voice);
  if (state.settings.voice) say('Голос включён', { force: true });
  else hush();
  toast(state.settings.voice ? 'Голос включён' : 'Голос выключен — подсказки только на экране');
}
function updateVoiceBtn() {
  const b = $('#ntVoice');
  if (!b) return;
  const on = !!state.settings.voice;
  b.classList.toggle('on', on);
  b.setAttribute('aria-pressed', String(on));
  b.setAttribute('aria-label', on ? 'Голосовые подсказки включены — выключить' : 'Голосовые подсказки выключены — включить');
  const use = b.querySelector('use'), icon = on ? '#i-volume-up' : '#i-volume-off';
  if (use.getAttribute('href') !== icon) use.setAttribute('href', icon);
  const cap = b.querySelector('span');
  if (cap) cap.textContent = on ? 'Голос' : 'Тихо';
}
// «1 километр 200 метров» reads better than «1,2 км»; metres rounded the way a person would say them.
function sayDist(m) {
  if (m >= 975 && m < 1000) m = 1000;
  if (m >= 10000) return `${Math.round(m / 1000)} километр${plural(Math.round(m / 1000), '', 'а', 'ов')}`;
  if (m >= 1000) { const all = Math.round(m / 100) * 100, km = Math.floor(all / 1000), r = all % 1000; return `${km} километр${plural(km, '', 'а', 'ов')}${r ? ` ${r} метров` : ''}`; }
  const r = m >= 200 ? Math.round(m / 50) * 50 : Math.round(m / 10) * 10;
  return `${r} метров`;
}
function sayDepth(d) {
  if (d < 0.4) return 'меньше полуметра';
  const h = Math.round(d * 2) / 2;
  if (h === 0.5) return 'полметра';
  if (h === 1.5) return 'полтора метра';
  return Number.isInteger(h) ? `${h} метр${plural(h, '', 'а', 'ов')}` : `${Math.floor(h)} с половиной метра`;
}
// Where the point is from the bow: «прямо», «правее», «левее», «сзади».
function sayWhere(diff) {
  const a = Math.abs(diff);
  if (a < 20) return 'прямо по курсу';
  if (a < 60) return diff > 0 ? 'чуть правее' : 'чуть левее';
  if (a < 135) return diff > 0 ? 'правее' : 'левее';
  return 'сзади, разворачивайтесь';
}
// No fixes on the way: gpsWatch() — nogps.js.
const SAY_MARKS = [5000, 2000, 1000, 500, 200, 100];
/* One shoal ahead is one warning (and one more close to it, where there is under a metre), however the found spot shifts
   as the boat moves. The banner shows a shoal up to two minutes ahead; the voice speaks a minute before it. ANOTHER
   shoal is another warning: one episode covered them all, and at 45 km/h the rock behind the first bank got not a word
   for 100 s (26.12.2026). Another is one over 150 m from the last told, when the boat itself is in deeper water or it is
   clearly shallower; not oftener than every 10 s (30 s where there is a metre and more), so that no edge of a bank talks
   without a break. Returns 1 — tell it, 2 — «Мель!», 0 — nothing new. */
// The words about a shoal take five seconds: what comes after them must not cut them off.
const dangerSaid = () => Date.now() - Math.max(nav.said?.shoalT || 0, nav.said?.hzT || 0) < 6000;
function shoalNew(said) {
  const s = nav.shoal, now = Date.now(), q = said.shoal;
  if (!s) return 0;
  const lim = +state.settings.shallow || 1.5, here = nav.depth ? (nav.depth.value ?? nav.depth.max) + levelNow() : null;
  const other = q?.n && distM(q, s) > 150 && now - q.t > (s.depth < 1 ? 10000 : 30000) && (here == null || here > lim + 0.3 || s.depth < q.depth - 0.3 || s.depth <= here - 0.7); // half a metre ahead of a boat in 1,4 m was «the same shoal» (27.12.2026)
  if (!q || now - q.seen > 15000 || other) said.shoal = { n: 0, seen: now, t: 0, lat: s.lat, lon: s.lon, depth: s.depth };
  const c = said.shoal;
  c.seen = now;
  if (distM(c, s) <= 150) { c.lat = s.lat; c.lon = s.lon; c.depth = Math.min(c.depth, s.depth); }
  if (c.n === 0 && s.d <= Math.max(200, (geo.sog || 0) * 60)) { Object.assign(c, { n: 1, t: now, lat: s.lat, lon: s.lon, depth: s.depth }); return 1; }
  if (c.n === 1 && s.d <= Math.max(120, (geo.sog || 0) * 12) && s.depth < 1 && now - c.t > 6000) { Object.assign(c, { n: 2, t: now }); return 2; }
  return 0;
}
function shoalSay(said) {
  const what = shoalNew(said), s = nav.shoal;
  if (!what) return false;
  said.shoalT = Date.now();
  if (what === 1) { beep('hazard'); navigator.vibrate?.([100, 60, 100]); say(`Внимание! Впереди мелко: ${sayDepth(s.depth)}, через ${sayDist(s.d)}${trackSay()}`, { force: true }); }
  else say(`Мель! ${sayDist(s.d)}${trackSay()}`, { force: true });
  return true;
}
function navVoice() {
  if (nav.on && nav.mob) { mobVoice(); return; }
  if (!nav.on || !geo.me || geo.me.est || towerPlace()) return; // by the steps: its own words (nogps.js)
  if (Date.now() - geo.me.t > 15000) return; // an old place says nothing of now
  const said = nav.said;
  if (!state.settings.voice) { // «Тихо»: no words, the signal of a shoal stays
    if (nav.arrived && !((geo.sog || 0) > 1.5)) return;
    if (shoalNew(said) === 1) { beep('hazard'); navigator.vibrate?.([100, 60, 100]); }
    return;
  }
  const d = nav.retrace ? nav.retrace.left : nav.d;
  if (d == null) return;
  const moving = courseValid();
  const diff = moving ? angleDiff(geo.cog, nav.brg) : null;
  if (nav.arrived) { if (!said.arrived) { said.arrived = true; say(`Вы на месте. ${nav.target.title}`, { force: true, own: 'Вы на месте' }); } else if ((geo.sog || 0) > 1.5) shoalSay(said); return; } // carried off the point, or gone from it: the shoals are told
  said.arrived = false;
  // The way back along the track: the wrong way, off the line, a stretch not recorded, the turns of the channel.
  const r = nav.retrace;
  if (r) {
    const now = Date.now();
    if (r.wrong) { if (now - (said.rtWrongT || 0) > 20000) { said.rtWrongT = now; beep('hazard'); say('Не туда! Трек в другую сторону, разворачивайтесь', { force: true }); } return; }
    if (r.offTrack) {
      if (!dangerClose() && now - (said.rtOffT || 0) > 15000) {
        said.rtOffT = now; said.rtOff = true;
        const o = trackBack();
        say(`${o.along ? `Вы ${o.along} трека на ${sayDist(o.d)}` : `Вы в стороне от трека: ${sayDist(o.d)}`}${o.back ? '. Трек сзади, разворачивайтесь' : o.turn ? `. Возьмите ${o.turn}` : ''}`, { force: true });
      }
      if (!dangerClose()) return;
    } else if (said.rtOff && r.onLine) { said.rtOff = false; say('Снова на треке', { force: true }); return; }
    if (!r.offTrack && r.gap && r.gap.d < 120 && said.rtGap !== r.gap.seg) {
      said.rtGap = r.gap.seg;
      say(`Внимание: дальше ${sayDist(r.gap.len)} трек не записан. Смотрите по карте`, { force: true });
      return;
    }
    // A turn once, a minute ahead at most (12 s of the speed, at least 60 m); a sharp one again close to it. Not more
    // often than every 8 s — a winding channel must not talk without a break.
    const tr = r.offTrack ? null : r.turn;
    if (tr && moving && now - (said.rtTurnT || 0) > 8000) {
      const sog = geo.sog || 0;
      const key = said.rtTurnAt != null && Math.abs(tr.at - said.rtTurnAt) < 35 ? said.rtTurnKey : Math.round(tr.at);
      if (key !== said.rtTurnKey) { said.rtTurnKey = key; said.rtTurnAt = tr.at; }
      const far = Math.max(60, sog * 12), near = Math.max(20, sog * 4), sharp = Math.abs(tr.angle) >= 100;
      if (tr.d <= far && tr.d > near && said.rtTurnFar !== key) { said.rtTurnFar = key; said.rtTurnT = now; say(`Через ${sayDist(tr.d)} ${turnWords(tr.angle)}`, { force: true }); return; }
      if (tr.d <= near && said.rtTurnNear !== key && (sharp || said.rtTurnFar !== key)) { said.rtTurnNear = key; said.rtTurnFar = key; said.rtTurnT = now; const w = turnWords(tr.angle); say(w[0].toUpperCase() + w.slice(1), { force: true }); return; }
    }
  }
  // Distance marks: once each, on the way in — and not over the words about a shoal: they were cut off in the middle.
  const danger = dangerSaid();
  for (const mark of SAY_MARKS) {
    if (!danger && d <= mark && d > mark * 0.6 && !said[`d${mark}`]) {
      SAY_MARKS.forEach((m2) => { if (m2 >= mark) said[`d${m2}`] = true; });
      say(`До точки ${sayDist(d)}${diff != null ? `, ${sayWhere(diff)}` : ''}`);
      return;
    }
  }
  // By the place, not by the name: of the four «Остаток пирса» by Кобона only the first one was told.
  const hzKey = nav.hazard && `hz${nav.hazard.lat},${nav.hazard.lon}`;
  if (hzKey && nav.hazard.d < 500 && !(Date.now() - said[hzKey] < 300000) && !rockTold(nav.hazard)) {
    said[hzKey] = said.hzT = Date.now();
    if (nav.hazard.rock) said.rock = { ...nav.hazard, t: Date.now() };
    const h = nav.hazard;
    const least = parseFloat(String(h.depth || '').replace(',', '.'));
    const what = String(h.title || h.name).replace(/\s*\(.*?\)\s*/g, ' ').trim();
    const far = `${Number.isFinite(least) ? `, глубина ${sayDepth(Math.max(0, least + levelNow()))}` : ''}, ${sayDist(h.d)}`, text = `Внимание! Впереди ${what}${far}`;
    say(text, { force: true, own: [text, `Внимание! Впереди опасное место${far}`] });
    return;
  }
  if (shoalSay(said)) return;
  if (danger) return;
  if (nav.place && !said[nav.place.key]) { said[nav.place.key] = true; say(nav.place.say, { force: true, own: [nav.place.say, nav.place.own] }); logEvent('place_note', { key: nav.place.key }); return; }
  // The water under the boat: said once when the boat comes into shallow water, again only if it gets half a metre
  // shallower still; out of it (0,5 m deeper than the limit) the next shallow stretch is a new one.
  const dep = nav.depth, lv = levelNow(), lim = +state.settings.shallow || 1.5;
  const now = dep ? (dep.value ?? dep.max) + lv : null;
  if (now != null && now > lim + 0.5) said.shallowAt = null;
  if (now != null && now >= 0.2 && !onIceNow() && !onFootNow() && moving && now <= lim && !(r && !r.offTrack) && !nav.inReeds && (said.shallowAt == null || now <= said.shallowAt - 0.7)
      && Date.now() - (said.shallowSaidT || 0) > 30000) {
    said.shallowAt = now; said.shallowSaidT = Date.now();
    // Just announced as the shoal ahead: coming onto it needs no second word.
    if (Date.now() - (said.shoalT || 0) < 90000) return;
    say(`Под лодкой мелко: ${sayDepth(now)}`, { force: true });
    return;
  }
  if (waySay()) return;
  // The same turn twice; after that the boat goes round something on purpose, and it is said every 5 minutes.
  if (nav.offCourse == null) { if (Date.now() - (said.offT || 0) > 60000) said.offN = 0; }
  else if (!wayNear() && Date.now() - (said.offT || 0) > ((said.offN || 0) < 2 ? 30000 : 300000)) {
    said.offT = Date.now(); said.offN = (said.offN || 0) + 1;
    const a = Math.round(Math.abs(nav.offCourse) / 10) * 10;
    say(`Поверните ${nav.offCourse > 0 ? 'правее' : 'левее'} на ${a} градусов`);
    return;
  }
  // Nothing said for 3 minutes (a long way, or on foot over the ice): how far, and where.
  if (said.led && Date.now() - voiceState.lastT > 180000) say(`До точки ${sayDist(d)}${diff != null ? `, ${sayWhere(diff)}` : ''}`, { force: true });
}

/* ---------- «Человек за бортом»: one tap marks the place and turns the boat back to it (as on every plotter) ----------
   The place is the last fix (a few seconds old at most); without GPS it is taken from the first fix that comes. */
function manOverboard(more = false) {
  unlockAudio();
  // Pressed again on the way back to the person («вести назад к месту» in the SOS sheet): the mark moved to the boat, 150 m
  // from where the person fell (26.12.2026). A second person is a second mark.
  if (nav.mob && !more) {
    if (topLayer()?.kind === 'modal') closeTop();
    toast(`Уже ведём к месту падения (${fmtTime(nav.mob.t)})`, { ms: 9000, action: 'Упал ещё один', onAction: () => manOverboard(true) });
    return;
  }
  // Pressed again while the place is awaited: the first tap is where the person fell.
  if (geo.mobWait && Date.now() - geo.mobWait < 180000) { toast('Уже жду место от GPS. Смотрите на человека, не теряйте его из виду', 6000); return; }
  const at0 = mobPlaceNow();
  if (at0) { mobMark(at0.p, at0.rough); return; }
  geo.mobWait = Date.now(); geo.mobCog = lost.cog;
  geoStart({});
  toast('Человек за бортом: жду точное место от GPS. Смотрите на человека, не теряйте его из виду', 6000);
  // No good fix in 20 s: the best there is, and it is said that it is rough.
  // (a place of a minute before the tap at most: an older one would send the boat to where it was long ago).
  const at = geo.mobWait, was = geo.me; // the place at the tap, not where the boat has got to in these 20 s
  setTimeout(() => { if (geo.mobWait === at && was && at - was.t < 60000) { geo.mobWait = 0; mobMark(was, true); } }, 20000);
  // Three minutes without GPS: the place is not known, and it is said — nothing silent, nothing invented.
  setTimeout(() => {
    if (geo.mobWait !== at) return;
    geo.mobWait = 0;
    toast('GPS так и не дал места: точка падения не отмечена. Ищите по ходу назад, звоните 112', 12000);
    say('Место не отмечено: нет сигнала GPS. Ищите по ходу назад, звоните 112', { force: true });
  }, 180000);
}
// The first place after the tap. The boat has gone on meanwhile: the mark is put back along the course to where it was at
// the tap, and called rough (69 m off and «Место отмечено» — found 25.12.2026). An hour later nobody is called overboard.
// Where the boat is at the tap: the last place, carried on by the speed and the course for the seconds since; without the
// satellites — the reckoned place (nogps.js), which moves with the boat.
function mobPlaceNow() {
  const me = geo.me;
  if (!me) return null;
  const age = Date.now() - me.t;
  if (me.est) return age < 60000 || me.acc <= 400 ? { p: me, rough: true } : null; // reckoned: rough, but a place
  if (me.acc > 50 || age >= 15000) return null;
  const on = age > 1500 && courseValid() && geo.sog > 0.8 ? geo.sog * age / 1000 : 0;
  return { p: on > 5 ? { ...me, ...destPoint(me, geo.cog, on) } : me, rough: age > 5000 };
}
function mobFix(good) {
  const wait = Date.now() - geo.mobWait;
  if (wait > 180000) return; // the timer above says it
  if (!good && wait <= 20000) return;
  geo.mobWait = 0;
  // The helmsman may have turned at the shout: then back along the new course is away from the person — the place as it is.
  const straight = geo.mobCog != null && courseValid() && Math.abs(angleDiff(geo.cog, geo.mobCog)) < 30;
  const gone = straight && geo.sog > 0.8 ? Math.min(400, geo.sog * wait / 1000) : 0;
  const at = gone > 5 ? destPoint(geo.me, (geo.cog + 180) % 360, gone) : geo.me;
  mobMark({ ...geo.me, lat: at.lat, lon: at.lon }, !good || wait > 3000);
}
function mobMark(p, rough) {
  const t = Date.now();
  if (typeof addMine === 'function') addMine({ lat: p.lat, lon: p.lon, name: `Человек за бортом ${fmtTime(t)}`, tag: 'other' });
  // startNav() takes the place of the SOS sheet or the menu it was called from (no loop over closing layers: they close asynchronously).
  $('#toast').classList.remove('show');
  // The way back by the track too: after the rescue it led straight over the shoals instead (found 25.12.2026).
  const r = nav.on && !nav.mob ? nav.retrace : null;
  const prev = nav.on && !nav.mob ? { ...nav.target, retrace: r ? { id: r.trackId, forward: !!r.forward, then: r.then, any: r.any, whole: r.whole } : undefined } : nav.mob?.prev || null;
  startNav({ lat: p.lat, lon: p.lon, title: `Человек за бортом ${fmtTime(t)}` }, { quiet: true, mob: { t, rough, prev, sayT: t } });
  navigator.vibrate?.([300, 100, 300]);
  say(rough ? 'Человек за бортом! Место примерное, ищите вокруг' : 'Человек за бортом! Место отмечено. Ведём назад', { force: true });
  logEvent('mob', { acc: Math.round(p.acc || 0), rough: !!rough });
}
// This target is never «Вы на месте» and never green: the distance and the side from the first second, by voice every
// 12 s, 112 at hand, and nothing over it (24.12.2026: it looked like any arrival, and the voice was silent for 70 m).
function mobWhere() {
  const me = geo.me;
  if (!me || !nav.target) return null;
  return { d: distM(me, nav.target), diff: courseValid() ? angleDiff(geo.cog, bearing(me, nav.target)) : null, brg: bearing(me, nav.target), old: Date.now() - me.t > 10000 };
}
function mobBannerHtml() {
  return `${ic('warning')} <b>Человек за бортом</b> <span id="mobWhere"></span><span class="nbb"><a class="nbb-a" href="tel:112">Позвонить 112</a><button type="button" data-act="mob-done">Поднят на борт</button></span>`;
}
// Only the words change: a banner written again under the finger loses the press.
function mobBannerTick() {
  const el = $('#mobWhere'), w = mobWhere();
  if (!el) return;
  const text = !w ? 'ищу спутники' : `${w.old || nav.mob.rough ? '≈ ' : ''}${fmtDist(w.d)} ${w.old || w.diff == null ? `на ${deg0(w.brg)}° ${rumb(w.brg)}` : sayWhere(w.diff)}${w.old ? ' · нет GPS' : ''}`;
  if (el.textContent !== text) el.textContent = text;
}
function mobVoice() {
  const now = Date.now(), w = mobWhere(), m = nav.mob;
  if (!w || now - m.sayT < 12000) return;
  m.sayT = now;
  if (!state.settings.voice) { beep('hazard'); return; }
  const shoal = nav.shoal && nav.shoal.d < 150 ? `Осторожно, мель ${sayDist(nav.shoal.d)}. ` : '';
  say(`${shoal}${w.d < 15 ? 'Человек рядом. Сбавьте ход, винт на нейтраль' : `До человека ${sayDist(w.d)}${w.diff != null && !w.old ? `, ${sayWhere(w.diff)}` : ''}`}`, { force: true });
}
function mobDone() {
  const prev = nav.mob?.prev;
  logEvent('mob_done', { s: Math.round((Date.now() - (nav.mob?.t || Date.now())) / 1000) });
  nav.mob = null;
  if (prev) goOn(prev); else endNav();
}
// «Сторож места» — guard.js; here only its state, for the screen drawn before that file is read.
const guard = { on: false, r: 50, t0: 0, seenT: 0, blind: false, blindT: 0 };

let wakeLock = null;
async function wakeUpdate() {
  const want = nav.on || trk.cur?.state === 'rec' || guard.on || state.settings.keepAwake;
  if (want && !wakeLock && document.visibilityState === 'visible' && navigator.wakeLock) {
    try {
      wakeLock = await navigator.wakeLock.request('screen');
      wakeLock.addEventListener('release', () => { wakeLock = null; });
    } catch {
      // After the toast that started this (e.g. «Пишу трек…»), not over it.
      if (!store.get('ladoga-wake-warned', false)) { store.set('ladoga-wake-warned', true); setTimeout(() => toast('Экран может погаснуть — отключите автоблокировку на время рыбалки', 6000), 5500); }
    }
  } else if (!want && wakeLock) {
    try { await wakeLock.release(); } catch { /* ignore */ }
    wakeLock = null;
  }
}
document.addEventListener('visibilitychange', () => {
  const busy = nav.on || trk.cur?.state === 'rec' || guard.on;
  if (document.visibilityState === 'hidden') {
    geo.hiddenAt = Date.now();
    if (typeof saveCurTrack === 'function') saveCurTrack(true);
    // Not navigating, not recording: GPS off while the app is away (battery; and an iPhone asks again for every
    // new watch). ◎ turns it back on.
    if (!busy && geo.watchId != null && geo.watchId !== 'demo') { gps.clear(geo.watchId); geo.watchId = null; geo.searching = false; updateLocateBtn(); }
    return;
  }
  const gap = geo.hiddenAt ? Date.now() - geo.hiddenAt : 0;
  geo.hiddenAt = 0;
  wakeUpdate();
  // Fixes sometimes freeze after the page comes back: start the watch again — only for navigation or a recording.
  if (busy && geo.watchId != null) restartWatch();
  if (!busy && geo.follow !== 'free') setFollow('free');
  if (gap > 60000 && guard.on) {
    const t = `Телефон был заблокирован ${fmtDur(gap)}: сторож в это время не следил. Сверьтесь с берегом`;
    say(t, { force: true }); toast(t, 9000);
  } else if (gap > 30000 && (nav.on || trk.cur?.state === 'rec')) {
    toast(`${fmtDur(gap)} телефон был заблокирован или приложение свёрнуто — трек в это время не писался. Чтобы писать с погашенным экраном, включайте «Тёмный экран» (кнопка с луной), а не блокировку.`, 9000);
    logEvent('gap', { ms: gap, nav: nav.on, rec: trk.cur?.state === 'rec' });
    if (typeof trackOnResume === 'function') trackOnResume(gap);
  }
});
// Once a second: stale fixes turn grey, timers run, the recenter countdown ticks.
setInterval(() => {
  if (document.hidden) return;
  const dark = $('#btnDark'), wantDark = nav.on || trk.cur?.state === 'rec' || guard.on;
  document.body.classList.toggle('dark-btn', wantDark);
  if (dark && dark.hidden === wantDark) dark.hidden = !wantDark;
  if (geo.me) refreshMeIcon();
  sosRefresh();
  if (typeof gpsWatch === 'function') gpsWatch(); // nogps.js comes after this file: on a slow start the clock ticks before it
  if (nav.on) {
    updateNavFields();
    const ar = +state.settings.autoReturn;
    // A sheet read for longer than the countdown: the map ran away the second it was closed (25.12.2026).
    if (!navCalm()) nav.lastTouch = Date.now();
    if (ar && geo.follow === 'free' && navCalm() && Date.now() - nav.lastTouch > ar * 1000) recenter(true);
  }
  if (typeof updateTrackUi === 'function') updateTrackUi();
  updateSaver();
}, 1000);

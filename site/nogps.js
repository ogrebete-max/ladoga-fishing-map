/* «Без спутников» (the owner, 24.12.2026: «если плохая навигация… не потеряться: GPS, плохой интернет»). What was wrong:
   a place from the phone towers (±2 km) took the boat's place 10 s after the satellites were gone, and with a fresh
   time on it nobody was told; a jammed or faked GPS (common in our region) moved the boat 40 km at once; a walker on
   the ice heard nothing at all; «Сторож места» without fixes simply stopped watching.
   Now: 1) only a fix that can be true moves the boat (fixGate); 2) the loss is told to everyone, on foot too, and the
   watch says that it does not see; 3) the place goes on, shown as «≈»: on foot by the steps and the compass, a boat by its last speed
   and the course (счисление, as on a chart), and the person says if the speed has changed; 4) a tap on
   the message gives the bearings from the last sure place for an ordinary compass. The step counter comes from «Ау»
   (C:\STT\au-les, core.js), the research behind it is there too (docs/research/G_bez_gps.md). */
const NOGPS = { TOWER: 150, HOLD: 5 * 60000, HOLD_BUSY: 30 * 60000, VMAX: 60, NEAR: 3000 };
const lost = {
  sure: null, kmh: 0, // the last place the satellites are believed about, and the speed there
  jump: null, told: false, calm: false, hush: false, coarseT: 0, movedT: 0, shakeT: 0, restT: 0, noT: 0, toldT: 0, fuzzyT: 0, voiceT: 0,
  prev: null, dr: null, stepLen: 0.7, steps: 0, cal: null, cmpX: 0, cmpY: 0, cmpN: 0, motionT: 0, fastT: 0, goT: 0, cog: null, boat: { x: 0, y: 0, n: 0 }, held: false, heldT: 0, stepT: 0, motionOn: false,
};
const gpsBusy = () => nav.on || guard.on || trk.cur?.state === 'rec';
const inLakeArea = (p) => p.lat > 59.6 && p.lat < 61.9 && p.lon > 30.8 && p.lon < 33.6;
const jumpOn = () => !!lost.jump && lost.jump.n >= 3 && Date.now() - lost.jump.t < 30000;
// The place is by the phone towers only: better than nothing, but no satellites and no figures to steer by.
const towerPlace = (p = geo.me) => !!p && !p.est && p.acc > NOGPS.TOWER;

/* ---------- which fixes are believed ---------- */
// A saved place handed out as a new one after the watch was started again (found 25.12.2026): the boat jumped back and
// «GPS снова есть» was said with no satellites. A phone whose clock was put back sends older times for ever — three in a
// row with other co-ordinates are no copies, and the rule is off till the next start.
function oldFix(pos) {
  const s = lost.sure, ts = pos.timestamp, c = pos.coords;
  if (DEMO.on || !s || !s.ts || !ts) return false;
  if (ts === s.ts && c.latitude === s.lat && c.longitude === s.lon) return true; // the same once more: always
  if (lost.tsBad) return false;
  if (ts > s.ts) { lost.oldN = 0; lost.oldTs = 0; return false; }
  if (ts > (lost.oldTs || 0)) lost.oldN = (lost.oldN || 0) + 1; // the time runs: a clock put back, not one copy again and again
  lost.oldTs = ts;
  if ((lost.oldN || 0) < 4) return true;
  lost.tsBad = true;
  return false;
}
// What was refused and why, once in half a minute: without it the log could not say why the red message stayed.
function fixNo(why, p, d) {
  if (Date.now() - lost.noT < 30000) return;
  lost.noT = Date.now();
  logEvent('fix_no', { why, acc: Math.round(p.acc || 0), d: Math.round(d || 0), quiet: lost.sure ? Math.round((Date.now() - lost.sure.t) / 1000) : 0 });
}
// Not going anywhere since the last sure place: no speed then and not a step after it. An iPhone lying still sends a
// place once in half a minute, sometimes in two or three: at home, with everything in order, «Нет сигнала GPS» was cried
// with a siren and the red message could not be taken away (the owner, 25.12.2026).
// It is believed for three minutes only: a snowmobile and a boat give no steps, and the motion sensor may be refused. Longer —
// while something confirms it: a rough place near the old one, or, away from the lake, a phone that lies without a tremor.
const stillHere = () => {
  const s = lost.sure;
  if (!s || lost.kmh >= 3 || lost.stepT > s.t || lost.movedT > s.t || lost.dr?.known) return false;
  const wet = !!depthAt(s);
  // Just unlocked — the satellites are given their time; but a place of three hours ago is not «the same place».
  return Date.now() - Math.max(s.t, lost.coarseT, lost.awakeT - s.t < 600000 ? lost.awakeT : 0, wet ? 0 : lost.restT) < (wet && nav.on && !nav.arrived ? 90000 : 180000);
};
// What a rough place (Wi‑Fi, the towers) says about standing. It never moves the point: a hundred metres of its error
// would be a false alarm of «Сторож места» and a spike in the track.
function roughSays(p, d, t) {
  if (d > 2 * p.acc + lost.sure.acc) lost.movedT = t;
  // On the water ±500 m proves nothing: a boat went off by a kilometre and heard that it stood (26.12.2026).
  else if (p.acc <= (depthAt(lost.sure) ? 100 : 500)) lost.coarseT = t;
}
function roughFix(pos) {
  const c = pos.coords, t = Date.now();
  if (!lost.sure || !(c.accuracy > 0) || t - pos.timestamp > 30000 || t - lost.sure.t < 10000) return;
  const p = { lat: c.latitude, lon: c.longitude, acc: c.accuracy }, d = distM(lost.sure, p);
  roughSays(p, d, t);
  fixNo('ask', p, d);
}
/* How far from the place s one can have got by the time t. While the program was awake and saw no satellites — at twice
   the last speed (72 km/h at least): with 60 m/s a walker's five minutes of silence let in a false place 15 km off, and
   then the true ones were refused (26.12.2026). A phone that slept may have been in a car. */
function reachOf(s, acc, t) {
  const slept = Date.now() - (lost.tickT || 0) > 5000 || (lost.awakeT || 0) > s.t;
  return 200 + 3 * Math.max(acc, s.acc, 10) + (gpsBusy() && !slept ? Math.max(20, lost.kmh / 1.8) : NOGPS.VMAX) * Math.max(1, (t - s.t) / 1000);
}
/* A jump is held back, and the person is told. It must not be held for ever: a boat whose receiver hung for half a minute
   was refused its true place to the end of the trip, and drawn 4 km aside (26.12.2026). So a place is believed
   – that could be reached from the last sure one (a far jump that goes on is measured by the time of its start);
   – by the place believed before a doubtful one: a false place let in earlier does not keep the true one out;
   – not far off (3 km), good and steady for 20 s and a second more for every 40 m. Farther — only by «Я там». */
function fixGate(p) {
  if (DEMO.on) { lost.sure = null; lost.jump = null; lost.dr = null; return true; }
  const s = geo.me && lost.sure ? { ...lost.sure, t: Math.min(lost.sure.t, geo.me.t) } : null;
  // Nothing before it, or only the phone towers (they err by more than they say): the first good fix is the place.
  if (!s || (s.acc > NOGPS.TOWER && p.acc < s.acc / 2)) { fixBelieved(p); return true; }
  const t = p.t, d = distM(s, p);
  // The phone towers: kilometres off. The last place of the satellites is better, and its age says that they are gone.
  if (p.acc > NOGPS.TOWER && s.acc <= NOGPS.TOWER && (t - s.t < (gpsBusy() ? NOGPS.HOLD_BUSY : NOGPS.HOLD) || (geo.me.est && geo.me.acc < p.acc))) {
    roughSays(p, d, t);
    fixNo('tower', p, d);
    return false;
  }
  const j = lost.jump && t - lost.jump.t < 60000 ? lost.jump : null;
  const goesOn = !!j && distM(j.p, p) < 100 + 3 * Math.max(p.acc, 10) + NOGPS.VMAX * Math.max(1, (t - j.t) / 1000);
  // A false place far off wanders by hundreds of metres: still the same jump.
  const could = j?.far && d > NOGPS.NEAR && (goesOn || distM(j.p, p) < 1000) ? j.could : reachOf(s, p.acc, t);
  if (d <= could || (!inLakeArea(s) && inLakeArea(p))) {
    if (j && j.n >= 3) logEvent('gps_jump_over', { d: Math.round(d) });
    // Farther than the last speed explains: let in, but the place before it is kept, and the person is told.
    if (d > 1000 && d > 200 + 3 * Math.max(p.acc, s.acc, 10) + (lost.kmh / 2.4 + 3) * Math.max(1, (t - s.t) / 1000) && inLakeArea(s)) {
      if (gpsBusy() && !DEMO.on) doubtSay(d);
      moveOn(s, p, d);
    } else fixBelieved(p);
    return true;
  }
  if (goesOn) Object.assign(j, { p, t, d, n: j.n + 1, run: j.run + 1 });
  else lost.jump = { p, t, t0: j ? j.t0 : t, runT: t, run: 1, d, n: j ? j.n + 1 : 1, could, far: d > NOGPS.NEAR };
  const q = lost.jump, b = lost.prev && t - lost.prev.t < 3600000 ? lost.prev : null, back = b ? distM(b, p) : Infinity;
  if (q.run >= 3 && back < d / 2 && back <= reachOf({ ...b, acc: Math.min(b.acc, 50) }, p.acc, t)) {
    logEvent('gps_jump_back', { d: Math.round(d) });
    lost.prev = null;
    moveOn(null, p, d);
    return true;
  }
  if (!q.far && q.run >= 8 && p.acc <= 50 && t - q.runT > 20000 + 25 * d) {
    logEvent('gps_jump_steady', { d: Math.round(d), s: Math.round((t - q.runT) / 1000) });
    moveOn(s, p, d);
    return true;
  }
  // Just looking at the map: a new place is taken in a quarter of a minute. Under way the person decides («Я там»).
  if (!gpsBusy() && q.run >= 5 && t - q.runT > 15000) {
    doubtSay(d);
    moveOn(s, p, d);
    return true;
  }
  return false;
}
const doubtSay = (d) => toast(`Место изменилось на ${fmtDist(d)}. Если вы не там — GPS глушат, не верьте точке на карте`, 9000);
// Believed after a leap: no line of the track across it, and the place before is remembered.
function moveOn(from, p, d) {
  if (from) lost.prev = { lat: from.lat, lon: from.lon, acc: from.acc, t: from.t };
  if (trk.cur?.state === 'rec' && d > 250) newSegment();
  geo.hist = []; geo.cogVec = null; geo.cog = null; // the leap is no course
  fixBelieved(p);
}
function fixBelieved(p) {
  const seen = lost.steps, c = lost.cal;
  lost.jump = null; lost.dr = null;
  lost.sure = { ...p };
  // The length of a step from 40 m walked with good satellites.
  if (p.acc > 15) return;
  if (!c || seen - c.n > 400) { lost.cal = { lat: p.lat, lon: p.lon, n: seen }; return; }
  const way = distM(c, p), n = seen - c.n;
  if (way < 40) return;
  const L = n >= 30 ? way / n : 0;
  if (L > 0.75 * lost.stepLen && L < 1.05) lost.stepLen += 0.5 * (Math.max(0.4, L) - lost.stepLen);
  lost.cal = { lat: p.lat, lon: p.lon, n: seen };
}
// After motion(): the speed of this place, and how the way of walking agrees with the compass.
function afterFix() {
  lost.kmh = (geo.sog || 0) * 3.6;
  // Nobody walks 7 km/h. From January to March these are skis; in the months when a boat may already (or still) go the
  // shoals must not fall silent for a slow one (found 25.12.2026).
  if (lost.kmh > ([1, 2, 3].includes(new Date().getMonth() + 1) ? 10 : 7)) lost.fastT = Date.now();
  if (lost.kmh < 2) lost.goT = 0; else if (!lost.goT) lost.goT = Date.now();
  if (typeof pausedWatch === 'function') pausedWatch(geo.me);
  lost.cog = courseValid() ? geo.cog : null;
  // How the compass in its holder agrees with the course of the boat: the motor and the hull turn it by a steady angle.
  if (lost.kmh > 8 && lost.cog != null && geo.cogT === geo.me.t && compassFair()) {
    const a = toRad(angleDiff(geo.heading, geo.cog)), b = lost.boat;
    b.x += 0.05 * (Math.sin(a) - b.x); b.y += 0.05 * (Math.cos(a) - b.y); b.n += 1;
  }
  if (!compassKnown() || !courseValid() || lost.kmh > 8 || geo.cogT !== geo.me.t) return;
  const a = toRad(angleDiff(geo.heading, geo.cog));
  lost.cmpX += 0.1 * (Math.sin(a) - lost.cmpX); lost.cmpY += 0.1 * (Math.cos(a) - lost.cmpY); lost.cmpN += 1;
}
// «Я там» on the message about a jump: the person says that the new place is right.
function jumpAccept() {
  lost.sure = null; lost.jump = null; lost.told = false; nav.gpsLost = false;
  if (trk.cur?.state === 'rec') newSegment();
  toast('Хорошо, верю новому месту');
  logEvent('gps_jump_ok');
}

/* ---------- on foot: the steps and the compass ---------- */
class StepDetector { // from «Ау» core.js: peaks of the smoothed acceleration, counted from the fourth regular one
  constructor() { this.f = null; this.m = null; this.up = false; this.peak = 0; this.amp = 1.2; this.lastT = -Infinity; this.run = 0; this.armed = false; }
  push(t, a) {
    if (!a || !isFinite(a.x) || !isFinite(a.y) || !isFinite(a.z) || a.x == null) return 0;
    const g = Math.hypot(a.x, a.y, a.z);
    this.f = this.f == null ? g : this.f + 0.3 * (g - this.f);
    this.m = this.m == null ? g : this.m + 0.02 * (g - this.m);
    const v = this.f - this.m, hi = Math.max(0.6, 0.4 * this.amp);
    if (t - this.lastT > 2000) { this.run = 0; this.armed = false; }
    if (!this.up) { if (v > hi) { this.up = true; this.peak = v; } return 0; }
    if (v > this.peak) { this.peak = v; return 0; }
    if (v > -0.25 * hi) return 0;
    this.up = false;
    const dt = t - this.lastT;
    if (dt < 280) return 0;
    this.amp += 0.2 * (this.peak - this.amp);
    this.lastT = t;
    this.run = dt <= 1200 ? this.run + 1 : 1; // slower than that are the waves, not a walk
    if (dt > 1200) this.armed = false;
    if (this.armed) return 1;
    if (this.run >= 4) { this.armed = true; return 4; }
    return 0;
  }
}
const stepper = new StepDetector();
const onMotion = (e) => { if (e.accelerationIncludingGravity?.x != null) lost.motionT = Date.now(); const n = stepper.push(e.timeStamp || performance.now(), e.accelerationIncludingGravity); for (let i = 0; i < n; i++) onStep(); restWatch(e.accelerationIncludingGravity); };
function restWatch(a) {
  if (a?.x == null || stepper.m == null) return;
  const now = Date.now();
  if (Math.abs(Math.hypot(a.x, a.y, a.z) - stepper.m) > 0.5) lost.shakeT = now; else if (now - lost.shakeT > 10000) lost.restT = now;
}
// iPhone asks once for the compass and the motion together; called inside the same tap («Вести»).
function askMotion() {
  try { if (typeof DeviceMotionEvent !== 'undefined' && typeof DeviceMotionEvent.requestPermission === 'function') DeviceMotionEvent.requestPermission().catch(() => {}); } catch { /* not a tap: without the steps */ }
}
function motionWatch() {
  const want = !DEMO.on && (nav.on || guard.on || trk.cur?.state === 'rec');
  if (want === lost.motionOn) return;
  lost.motionOn = want;
  if (want) window.addEventListener('devicemotion', onMotion); else window.removeEventListener('devicemotion', onMotion);
}
// Held in front, the screen up: only then the top of the phone looks where the person goes.
window.addEventListener('deviceorientation', (e) => {
  if (e.beta == null) return;
  lost.held = Math.abs(e.beta) < 70 && Math.abs(e.gamma || 0) < 45; lost.heldT = Date.now();
});
const compassFair = () => geo.heading != null && Date.now() - geo.headingT < 3000 && !(geo.compassAcc < 0 || geo.compassAcc > 40);
const compassKnown = () => compassFair() && lost.held && Date.now() - lost.heldT < 3000;
// The waves rock a phone like steps: counted only where one walks — in the months of the ice, or off the water.
const onFootPlace = () => lost.kmh < 8 && (isIceMonth(new Date().getMonth() + 1) || !depthAt(lost.sure));
const walksNow = () => Date.now() - lost.stepT < 10000 && !!lost.dr?.foot;
function onStep() {
  const now = Date.now(), s = lost.sure;
  lost.steps += 1; lost.stepT = now;
  if (!s || DEMO.on || !geo.me) return;
  const d = reckonStart();
  if (!d.foot) return;
  const L = lost.stepLen, R = Math.hypot(lost.cmpX, lost.cmpY), turn = Math.atan2(lost.cmpX, lost.cmpY) * 180 / Math.PI;
  const checked = lost.cmpN >= 10 && R > 0.6;
  if (compassKnown() && !(checked && Math.abs(turn) > 45)) {
    const a = toRad(geo.heading + (checked ? turn : 0));
    d.lat += L * Math.cos(a) / 111320; d.lon += L * Math.sin(a) / (111320 * Math.cos(toRad(d.lat))); d.known += L;
  } else d.unknown += L;
  d.n += 1;
  if (now - s.t > 10000 && now - d.shown > 1000) { d.shown = now; showReckoned(); }
}
function reckonStart() {
  const s = lost.sure;
  return lost.dr || (lost.dr = { lat: s.lat, lon: s.lon, known: 0, unknown: 0, n: 0, r0: Math.min(60, Math.max(8, s.acc)), foot: onFootPlace(), shown: 0, t: s.t, v: null });
}
// A boat on the open water: on along the course with the speed it had, till the person says otherwise («Стоим», «Малый ход»).
// Turns are known by the compass once it has been checked against the course; without that the last course is kept and
// the spread grows faster. In the channels of the reeds this is worse than the last place — not there, nor on the land.
const boatCompass = () => lost.boat.n >= 20 && Math.hypot(lost.boat.x, lost.boat.y) > 0.85 && compassFair();
const boatHeading = () => (boatCompass() ? (geo.heading + Math.atan2(lost.boat.x, lost.boat.y) * 180 / Math.PI + 360) % 360 : lost.cog);
const SLOW_BOAT = 7; // km/h, «Малый ход»
function boatStep(now) {
  if (!lost.dr && (lost.cog == null || lost.kmh < 4 || lost.kmh > 90 || nav.inReeds || !depthAt(lost.sure))) return;
  const d = reckonStart();
  if (d.foot || lost.cog == null) return;
  const dt = (now - d.t) / 1000;
  d.t = now;
  if (now - lost.sure.t > 20 * 60000) return;
  const h = boatHeading(), v = (d.v ?? lost.kmh) / 3.6, w = v * dt;
  if (dt > 30) { d.unknown += w; return; } // the phone slept: the way is not known
  d.lat += w * Math.cos(toRad(h)) / 111320; d.lon += w * Math.sin(toRad(h)) / (111320 * Math.cos(toRad(d.lat)));
  d.known += w;
  // Nobody has said how the boat goes now: it may well have slowed down.
  d.unknown += w * ((boatCompass() ? 0 : 0.2) + (d.v == null && now - lost.sure.t > 25000 ? 0.4 : 0)) + 0.3 * dt; // and the wind
  if (now - lost.sure.t > 10000) showReckoned();
}
function boatSpeed(kmh) {
  const d = lost.dr;
  if (!d) return;
  d.v = kmh; d.ask = false; showReckoned(); navBanner();
  logEvent('reckon_speed', { kmh: Math.round(kmh) });
}
const spreadOf = (d) => Math.round(d.r0 + 0.25 * d.known + d.unknown);
// The reckoned place stands in for the last fix, with the time of that fix: everything that asks for a fresh place
// (the shoals, the arrival, the track, the marks) goes on refusing it.
function showReckoned() {
  const d = lost.dr;
  geo.me = { ...lost.sure, lat: d.lat, lon: d.lon, acc: spreadOf(d), est: d.foot ? 'foot' : 'boat' };
  drawMe(); // in navigation too: the boat stood where the satellites were lost while its line went on
  if (nav.on) navOnFix();
  if (typeof sosRefresh === 'function') sosRefresh();
}

/* ---------- once a second: the loss, the watch, the words ---------- */
function gpsWatch() {
  motionWatch();
  if (DEMO.on) return;
  const now = Date.now();
  clockBack(now);
  // The phone was locked, or the app put away: nothing was lost, it just was not asked. The seconds of silence are
  // counted from the return — «Нет сигнала GPS» was said at every unlocking (found 25.12.2026).
  if (now - (lost.tickT || 0) > 5000) lost.awakeT = now;
  lost.tickT = now;
  // Before anything else: with no first place, or the permission taken back, the watch said nothing for an hour (26.12.2026).
  if (guard.on) guardBlind(now);
  if (!geo.me || !lost.sure || geo.watchId == null) { noFirstFix(now); return; }
  const age = now - lost.sure.t, jump = jumpOn();
  if (age < 10000 && !jump && towerPlace(lost.sure)) {
    // The towers after the satellites are no «GPS снова есть».
    if (nav.on && !nav.arrived && now - (nav.t0 || 0) > 30000 && now - lost.fuzzyT > 180000) { lost.fuzzyT = now; say('Место уже слишком примерное. Остановитесь на открытом месте и подождите спутники', { force: true }); }
    return;
  }
  if (age < 10000 && !jump) {
    if (age > 2000) boatStep(now);
    lost.hush = false;
    if (lost.told) {
      if (!lost.calm) say('GPS снова есть', { force: true });
      lost.told = false; lost.calm = false; nav.gpsLost = false;
      if (topLayer()?.key === 'nogps') { closeTop(); toast('GPS снова есть'); }
    }
    return;
  }
  boatStep(now);
  if (age > 20000) geo.sog = null; // the last speed is no speed any more
  const still = !jump && stillHere();
  if (age > 20000 && !jump && gpsBusy() && now - geo.restartT > 30000) {
    restartWatch();
    // Under a roof the exact place may not come for minutes, the rough one (Wi‑Fi) comes at once: for one who stands it will do.
    if (still) gps.once(roughFix, () => {}, { enableHighAccuracy: false, maximumAge: 10000, timeout: 15000 });
  }
  const active = nav.on ? !nav.arrived || lost.kmh >= 3 || lost.stepT > lost.sure.t + 5000 : trk.cur?.state === 'rec';
  if (!active) {
    // At the point, standing: once, without the siren — leaving it unseen, one would go on by an old arrow.
    if (nav.on && age > 180000 && !nav.said.lostThere && depthAt(lost.sure)) { nav.said.lostThere = true; say('Нет сигнала GPS. На карте последнее точное место', { force: true }); }
    return;
  }
  // Under way 15 s without a fix is 100 m blind; standing or on foot a phone may be silent longer — it is asked again first.
  const wait = lost.kmh > 5 && !lost.dr?.foot ? 15000 : 40000, quiet = Math.min(age, now - lost.awakeT);
  // Standing: a yellow line after a minute and a half (on the water, led somewhere, — after a minute: the alarm comes at
  // ninety seconds), no siren and no voice. Starts to walk — the alarm below, at once.
  if (still) {
    if (!lost.told && quiet > (nav.on && !nav.arrived && depthAt(lost.sure) ? 55000 : 90000) && now - lost.coarseT > 60000) { lost.told = true; lost.calm = true; lost.toldT = now; logEvent('gps_quiet', { s: Math.round(age / 1000) }); }
    return;
  }
  if ((jump || quiet > wait) && (!lost.told || lost.calm || now - lost.toldT > 300000)) {
    const again = lost.told && !lost.calm;
    lost.calm = false; lost.hush = false;
    lost.told = true; lost.toldT = now; lost.voiceT = now; nav.gpsLost = nav.on;
    beep('hazard'); navigator.vibrate?.([200, 100, 200]);
    say(jump ? `Внимание! GPS показывает другое место, ${sayDist(lost.jump.d)} отсюда. Похоже на помехи. Держусь прежнего места` : lostWords(), { force: true });
    hideSaver();
    if (!nav.on) toast(jump ? 'GPS прыгает: похоже на помехи. Держусь прежнего места' : 'Нет сигнала GPS — трек не пишется', 7000);
    logEvent(jump ? 'gps_jump' : 'gps_lost', { again, foot: !!lost.dr?.foot, kmh: Math.round(lost.kmh) });
    return;
  }
  if (geo.me.est && nav.on) voiceReckoned(now);
}
// Led from the start without a single place: fifteen minutes of silence looked like «всё в порядке» (26.12.2026).
function noFirstFix(now) {
  if (!nav.on || geo.me || now - (nav.t0 || now) < 60000 || now - (nav.said.noFixT || 0) < 180000) return;
  nav.said.noFixT = now;
  beep('hazard');
  say('Спутники пока не найдены, вести не могу. Выйдите на открытое место', { force: true });
  logEvent('no_first_fix', { s: Math.round((now - nav.t0) / 1000), err: geo.error || 0 });
}
// The phone's clock was put back (a change of the zone by hand, the network time): every «not more often than» waited for
// the old hour to come, the figures stood still with a green dot, the track was not written (26.12.2026).
function clockBack(now) {
  if (now > (lost.tickT || 0) - 2000) return;
  for (const o of [nav, nav.said, nav.retrace, nav.mob, nav.hazardSeen, lost, lost.sure, lost.dr, lost.jump, geo, geo.me, guard, trk, voiceState]) {
    if (o) for (const k of Object.keys(o)) if (typeof o[k] === 'number' && o[k] > 1.6e12 && o[k] > now) o[k] = now;
  }
  geo.hist = []; lost.awakeT = now;
  if (trk.cur?.state === 'rec') newSegment();
  logEvent('clock_back');
}
function lostWords() {
  if (walksNow()) return 'Пропал сигнал GPS. Держите телефон перед собой: веду примерно, по шагам и компасу';
  if (geo.me.est === 'boat') return 'Нет сигнала GPS. Сбавьте ход и нажмите на экране «Малый ход». Веду примерно, о мелях не предупреждаю';
  if (lost.kmh > 5) return 'Нет сигнала GPS. Сбавьте ход';
  return 'Нет сигнала GPS. На карте последнее точное место';
}
function voiceReckoned(now) {
  const me = geo.me, d = nav.retrace ? nav.retrace.left : distM(me, nav.target);
  if (me.acc > Math.max(80, 0.6 * d) || (me.est === 'foot' && lost.dr?.unknown > 80)) {
    if (now - lost.fuzzyT > 180000) { lost.fuzzyT = now; say('Место уже слишком примерное. Остановитесь на открытом месте и подождите спутники', { force: true }); }
    return;
  }
  const boat = me.est === 'boat';
  if (boat ? !boatCompass() || lost.dr?.v === 0 : !walksNow() || !compassKnown()) return;
  const diff = angleDiff(boat ? boatHeading() : geo.heading, bearing(me, navAim())), off = Math.abs(diff) > (boat ? 25 : 35);
  if (now - lost.voiceT < (off ? 25000 : 75000)) return;
  lost.voiceT = now;
  say(off ? (Math.abs(diff) > 135 ? 'Развернитесь: по компасу точка сзади' : `Возьмите ${diff > 0 ? 'правее' : 'левее'}, по компасу`) : `${boat ? 'Курс верный' : 'Идёте верно'}. Примерно ${sayDist(d)}`, { force: true });
}
// «Сторож места» lives by the fixes: when they are gone it says so instead of keeping quiet.
function guardBlind(now) {
  const quiet = now - Math.max(guard.seenT || 0, guard.t0, lost.awakeT || 0);
  if (quiet < 75000) {
    if (guard.blind) { guard.blind = false; say('Сторож снова видит место', { force: true }); renderChips(); }
    return;
  }
  if (guard.blind && now - guard.blindT < 300000) return;
  guard.blind = true; guard.blindT = now;
  hideSaver();
  beep('hazard'); navigator.vibrate?.([300, 150, 300]);
  say('Внимание! Сторож не видит спутников. Следите сами, не движется ли место', { force: true });
  toast('Сторож не видит спутников и предупредить не сможет. Следите сами', 9000);
  renderChips();
  logEvent('guard_blind');
}

/* ---------- what the screen says ---------- */
// The message on the navigator; its key does not change every second, or the buttons under the finger would.
function lostBanner() {
  if (DEMO.on || !geo.me) return null;
  const age = Date.now() - geo.me.t, clock = `<b id="nbAge">${fmtClock(age)}</b>`;
  // One line: it used to take a third of the screen, and the map is what one looks at (the owner, 25.12.2026).
  const more = '<button type="button" data-act="nogps">Что делать</button>', x = `<button type="button" class="nb-x" data-act="gps-hide" aria-label="Скрыть">${ic('close')}</button>`;
  if (towerPlace() && age < 60000) return { cls: 'danger slim', key: `gpsrough${Math.round(geo.me.acc / 100)}`, html: `<button type="button" class="nb-t" data-act="nogps">${ic('warning')} Место примерное, ±${fmtDist(geo.me.acc)}: по вышкам связи. Жду спутники</button>` };
  if (jumpOn()) return { cls: 'danger slim two', key: 'gpsjump', html: `<span>${ic('warning')} GPS прыгнул на ${fmtDist(lost.jump.d)} — похоже на помехи. Держусь прежнего места</span><span class="nbb">${more}<button type="button" data-act="gps-jump-ok">Я там</button></span>` };
  if (lost.hush) return null;
  if (stillHere()) return lost.told ? { cls: 'warn slim', key: 'gpsq', html: `<button type="button" class="nb-t" data-act="nogps">${ic('info')} GPS молчит ${clock} · место прежнее</button>${x}` } : null;
  if (age <= (lost.told ? 10000 : 60000) || (!lost.told && Date.now() - lost.awakeT < 8000)) return null;
  const est = geo.me.est, d = lost.dr;
  if (est === 'boat' && d) {
    const now = d.v ?? lost.kmh, one = (v, t) => `<button type="button" data-act="reckon" data-kmh="${v}" class="${now === v ? 'on' : ''}">${t}</button>`;
    // Answered once — the choice folds away.
    if (d.v != null && !d.ask) return { cls: 'danger slim', key: `gpsv${d.v}`, html: `<button type="button" class="nb-t" data-act="nogps">${ic('warning')} Нет GPS ${clock} · мели не вижу</button><button type="button" data-act="reckon-ask">${d.v === 0 ? 'Стоим' : d.v === SLOW_BOAT ? 'Малый ход' : 'Как шли'}</button>${x}` };
    return { cls: 'danger slim two', key: `gpsb${now}`, html: `<span>${ic('warning')} Нет GPS ${clock} · мели не вижу. Как идёте?</span>${x}<span class="nbb">${one(0, 'Стоим')}${lost.kmh > SLOW_BOAT + 2 ? one(SLOW_BOAT, 'Малый ход') : ''}${one(lost.kmh, 'Как шли')}${more}</span>` };
  }
  return { cls: 'danger slim', key: `gps${est ? 'e' : ''}`, html: `<span>${ic('warning')} Нет GPS ${clock}</span>${more}${x}` };
}
function lostBannerTick() {
  const el = document.getElementById('nbAge');
  if (el && geo.me) el.textContent = fmtClock(Date.now() - geo.me.t);
}
// Directions from the last place for an ordinary compass: its needle shows the magnetic north.
function openNoGps() {
  const words = ['север', 'северо-восток', 'восток', 'юго-восток', 'юг', 'юго-запад', 'запад', 'северо-запад'];
  const boat = !!lost.sure && !lost.dr?.foot && !!depthAt(lost.sure) && !(isIceMonth(new Date().getMonth() + 1) && lost.kmh < 8);
  openModal({
    key: 'nogps', title: 'Нет спутников',
    body: () => {
      const s = lost.sure || geo.me, me = geo.me || s;
      if (!s) return '<p>Место ещё не определилось. Выйдите на открытое место и подождите минуту.</p>';
      const first = retraceTrack()?.segs.flat()[0];
      const near = state.M.filter((m) => m.kind === 'launch').map((m) => ({ m, d: distM(me, m) })).sort((a, b) => a.d - b.d)[0];
      const to = [
        state.car && ['directions-car', 'К машине', state.car, 'car-go'],
        nav.on && nav.target.title !== 'Машина' && ['flag', `К точке «${esc(nav.target.title)}»`, nav.target, 'close-top'], // led to already
        first && ['route', 'К началу своего пути', { lat: first[0], lon: first[1] }, 'retrace'],
        near && near.d < 30000 && ['anchor', `К берегу: ${esc(pointTitle(near.m))}`, near.m, 'nogps-shore'],
      ].filter(Boolean);
      return `<p style="margin-top:0">Последнее точное место — <b>${fmtDur(Date.now() - s.t)} назад</b>:<br><span class="coord">${fmtDM(s.lat, s.lon)}</span></p>
        ${me.est ? `<p class="small">С тех пор ${me.est === 'boat' ? 'по ходу и курсу' : 'по шагам'} вы прошли примерно ${fmtDist(lost.dr ? (lost.dr.known + lost.dr.unknown) : distM(s, me))}. Ошибка — до ${fmtDist(me.acc)}.</p>` : ''}
        <h3>Куда идти по обычному компасу</h3>
        ${to.length ? '<p class="small muted" style="margin:0">Нажмите на строку — программа поведёт туда.</p>' : ''}
        ${to.map(([icon, t, p, act]) => { const b = bearing(me, p); return listRow({ icon, title: t, attrs: `data-act="${act}" data-lat="${p.lat}" data-lon="${p.lon}" data-name="${t.replace('К берегу: ', '')}"`, sub: `<b>${words[Math.round(b / 45) % 8]}, ${Math.round((b - DECLINATION + 360) % 360)}°</b> · ${me.est ? '≈ ' : ''}${fmtDist(distM(me, p))} по прямой` }); }).join('')}
        <h3>Что делать</h3>
        <ul class="about-list">${(boat ? ['Сбавьте ход. Рядом мель или камыш — встаньте на якорь.', 'Скажите программе, как идёте: «Стоим», «Малый ход» или «Как шли» — по этому она считает, где вы.', 'Держите направление по компасу. Железо и мотор его сбивают: отойдите от них на метр.', 'Ветер и волна дают направление: заметьте, с какого борта они были.']
    : ['Остановитесь и подождите минуту на открытом месте.', 'Есть свои следы — возвращайтесь по ним.', 'Идёте — держите телефон перед собой экраном вверх. Направление и шаги считаются, пока экран не заблокирован.', 'Ничего не видно и не уверены — стойте и звоните 112.']).map((x) => `<li>${x}</li>`).join('')}
        <li>Карта и точки работают и без интернета. Телефонная связь для 112 нужна любая.</li></ul>`;
    },
    foot: () => '<button type="button" class="btn ghost" data-act="close-top">Закрыть</button><button type="button" class="btn danger" data-act="nogps-sos">SOS</button>',
  });
}

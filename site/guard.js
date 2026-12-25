/* «Сторож места»: tells when the place one stands on moves — a floe breaking off, an anchor dragging. None of the
   navigators anglers use does this from GPS (research/marine_nav_ru_cn.md), and floes with anglers on them break off at
   Ладога every spring. The owner, 24.12.2026: the main thing of the winter is that people understand that the ice has
   moved — and that there are no false alarms from a bad GPS.
   How it tells them apart (DriftWatch, no screen in it — scripts/qa/guard_sim.js runs hundreds of hours through it):
   – ten seconds of fixes make one place, so the wander of single fixes does not count;
   – a floe or an anchor goes slower than 2,5 m/s: a place that leaps faster is GPS, and the leap is taken out;
   – what the person walked (steps by the motion sensor, on the ice only) is taken out too — to the next hole is not an alarm;
   – over the limit it checks first: a straight steady way with a good GPS is an alarm in 20 s, a doubtful one waits, and where slow steps could have made it the app asks instead of sounding;
   – no satellites — it says that it does not see (guardBlind in nogps.js). */
class DriftWatch {
  constructor(r = 50) { this.r = r; this.reset(); }
  reset() {
    Object.assign(this, { anchor: null, bin: null, bins: [], first: [], d: 0, checkT: 0, checkD: 0, alarmT: 0, alarmD: 0, alarmed: false, moveT: 0, fast: 0, leaps: [], walk: null, tail: false, home: null, steps: 0, asked: false, wasShaky: false, mean: null, v: 0, dir: null, slow: [], gap: null, gapD: null, slept: null, stroll: null });
  }
  // f: { lat, lon, acc, kmh, t }; steps — a running count; sensor — the motion sensor is there and may be believed;
  // water — a boat at anchor: it swings, so its place is the middle of the first quarter of an hour (on the ice — of three minutes).
  // Returns null or 'anchor' | 'check' | 'ask' | 'alarm' | 'moved' | 'back' | 'settled' | 'shaky' | 'left' | 'gap'.
  fix(f, steps = 0, sensor = false, water = false) {
    // Going somewhere: a snowmobile, a boat under way — or on foot, when there is no sensor to tell by.
    // At anchor 3–6 km/h is a boat torn off by the wind, not one under way: the guard kept silent there (25.12.2026).
    const going = f.kmh != null && (f.kmh > 6 || (!sensor && !water && f.kmh > 3));
    this.fast = going ? this.fast + 1 : 0;
    // On foot, and no sensor to count the steps (an iPhone that was not asked): a way of up to two minutes is taken out
    // whole and the old place stays. It was forgotten at every eighth metre walked, and the floe went off unnoticed (25.12.2026).
    if (this.fast >= 3 && !sensor && !water && f.kmh <= 6 && this.anchor && this.prev) {
      if (!this.stroll) this.stroll = { from: this.prev, t: f.t };
      this.bin = null; this.moveT = f.t;
      if (f.t - this.stroll.t < 120000) return null;
    }
    if (this.fast >= 3) {
      const a = this.alarmed, from = this.anchor || this.from;
      this.reset(); this.alarmed = a; this.fast = 3; this.moveT = f.t;
      // Away from the watched place at speed: told once, so that nobody thinks the old place is still watched.
      const far = from && metres(from, f).d > 2 * this.r + f.acc;
      this.from = far ? null : from;
      if (far) return 'left';
      return null;
    }
    if (going || (this.moveT && f.t - this.moveT < 10000)) return null;
    const b = this.bin;
    if (!b) { this.bin = { t0: f.t, t: f.t, la: f.lat, lo: f.lon, acc: f.acc, n: 1, s0: this.lastSteps ?? steps }; this.lastSteps = steps; return null; }
    if (f.t - b.t0 < 10000) { b.la += f.lat; b.lo += f.lon; b.acc += f.acc; b.n += 1; b.t = f.t; this.lastSteps = steps; return null; }
    const p = { t: (b.t0 + b.t) / 2, lat: b.la / b.n, lon: b.lo / b.n, acc: b.acc / b.n, steps: this.lastSteps - b.s0 };
    this.bin = { t0: f.t, t: f.t, la: f.lat, lo: f.lon, acc: f.acc, n: 1, s0: this.lastSteps }; this.lastSteps = steps;
    return this.place(p, sensor, water);
  }
  place(p, sensor, water) {
    if (!this.anchor) {
      const q = this.first[this.first.length - 1];
      if (q && metres(q, p).d > Math.max(10, p.acc)) this.first = [];
      this.first.push(p);
      if (this.first.length < 2) return null;
      this.anchor = { lat: (this.first[0].lat + p.lat) / 2, lon: (this.first[0].lon + p.lon) / 2, t: p.t };
      this.prev = p; this.bins = [{ t: p.t, x: 0, y: 0, acc: p.acc }]; this.first = []; this.from = null;
      this.mean = { ...this.anchor, n: 1, t0: p.t };
      return 'anchor';
    }
    if (this.stroll) {
      const s = this.stroll.from, h = this.home, la = p.lat - s.lat, lo = p.lon - s.lon;
      this.stroll = null;
      // A new hole: the place is there, if nothing was suspected before. (Each walk leaves some metres; ten of them made an alarm.)
      if (metres(s, p).d > 40 && this.d < this.r / 2) { this.anew(p); this.prev2 = null; this.prev = p; return 'moved'; }
      this.shift(la, lo);
      if (h) this.home = { ...h, lat: h.lat + la, lon: h.lon + lo };
      this.prev2 = null; this.prev = { ...p, t: this.prev.t };
    }
    const dt = Math.max(1, (p.t - this.prev.t) / 1000), m = metres(this.prev, p), rough = Math.max(8, p.acc / 2);
    const pace = p.steps / Math.min(dt, 12);
    // A leap of GPS — nobody walks or floats like that (over a gap in the fixes too: a floe goes on moving after it and is
    // found then). It is taken out; when the place comes back, the old anchor is right again. Ten seconds may hold a part
    // of the leap: the pieces before and after belong to it too.
    // The phone was locked, or no satellites, for more than a minute: at the pace of a floe this is a question to the person,
    // not a leap to be taken out without a word — half a kilometre was (25.12.2026).
    // (A leap before the silence does not excuse it, if the place is not back: 300 m of drift were «0 м» (26.12.2026).)
    const jumpy = this.leaps.length && (this.shaky || !this.home || metres(this.home, p).d < Math.max(150, 2 * this.r));
    if (dt > 60 && m.d > Math.max(25, this.r / 2) && m.d / dt < 2.5 && !jumpy && !this.walk) {
      if (!this.home) this.home = { lat: this.anchor.lat, lon: this.anchor.lon, t: p.t };
      this.gap = { min: Math.max(1, Math.round(dt / 60)), n: 0 };
      this.bins = []; this.mean = null; this.tail = false;
    } else if (dt <= 25 ? m.d / dt > 1.8 && m.d > 1.5 * rough : m.d > Math.max(25, this.r / 2)) {
      if (!this.home || p.t - this.home.t > 600000) this.home = { lat: this.anchor.lat, lon: this.anchor.lon, t: p.t };
      const a = !this.tail && !this.walk && this.prev2 && metres(this.prev2, this.prev).d > rough ? this.prev2 : this.prev;
      this.shift(p.lat - a.lat, p.lon - a.lon);
      if (this.walk) this.walk.from = { ...this.walk.from, lat: this.walk.from.lat + p.lat - a.lat, lon: this.walk.from.lon + p.lon - a.lon };
      this.leaps.push(p.t); this.tail = true;
    } else {
      if (this.tail && m.d > rough) this.shift(p.lat - this.prev.lat, p.lon - this.prev.lon);
      this.tail = false;
    }
    // Walking: what was walked is taken out when one stands again — a real way only, not a shuffle round the hole, and
    // no more of it than the steps could make (on a moving floe the rest is the floe).
    if (sensor && (pace >= 1 || (this.walk && pace >= 0.6))) {
      // The first steps fell into the place before.
      if (!this.walk) this.walk = { from: this.tail ? p : this.prev.steps > 1 && this.prev2 ? this.prev2 : this.prev, steps: this.prev.steps || 0, t: p.t, d: this.d };
      this.walk.steps += p.steps; this.prev2 = this.prev; this.prev = p;
      if (p.t - this.walk.t < 300000) return null;
    }
    if (this.walk) {
      const w = metres(this.walk.from, p), k = w.d > 15 ? Math.min(1, (0.8 * this.walk.steps) / w.d) : 0;
      const la = (p.lat - this.walk.from.lat) * k, lo = (p.lon - this.walk.from.lon) * k, h = this.home;
      if (k === 1 && this.walk.d < this.r / 2) this.anew(p); // nothing was suspected before: the new hole is the new place
      else if (k) this.shift(la, lo);
      if (h) this.home = { ...h, lat: h.lat + la, lon: h.lon + lo }; // a leap may be on while one walks
      this.walk = null;
      if (k) this.checkT = 0;
    }
    if (this.home && metres(this.home, p).d < this.r) { this.anchor.lat = this.home.lat; this.anchor.lon = this.home.lon; }
    this.leaps = this.leaps.filter((t) => p.t - t < 900000);
    this.prev2 = this.prev; this.prev = p;
    const c = this.mean;
    if (c && !this.checkT && !this.leaps.length && p.t - c.t0 < (water ? 900000 : 180000)) {
      c.n += 1; c.lat += (p.lat - c.lat) / c.n; c.lon += (p.lon - c.lon) / c.n;
      this.anchor.lat = c.lat; this.anchor.lon = c.lon;
    }
    const e = metres(this.anchor, p);
    this.d = e.d;
    this.steps = this.d < this.r / 3 ? 0 : this.steps + p.steps; // the steps made since the place began to move
    this.bins.push({ t: p.t, x: e.x, y: e.y, acc: p.acc, steps: p.steps });
    while (this.bins.length > 2 && p.t - this.bins[0].t > 200000) this.bins.shift();
    if (this.shaky !== this.wasShaky) { this.wasShaky = this.shaky; if (this.shaky) return 'shaky'; }
    const lim = this.r + p.acc / 2 + Math.max(0, p.acc - 10); // a poor sky wanders wider
    if (this.gap) {
      if (++this.gap.n < 3) return null; // the first places after a sleep are poor
      this.slept = this.gap; this.gap = null; this.gapD = this.d;
      if (this.d > lim) { this.checkT = p.t; this.checkD = this.d; this.asked = true; return 'gap'; }
    }
    const w = this.way(p.t);
    // After an alarm the place stands for ten minutes: the floe has stopped, or it was GPS after all. From here anew.
    // (Three minutes were not enough: a floe at 0,2 km/h goes 10 m in them, and it was called «больше не движется».)
    if (this.alarmed) {
      const q = this.slow;
      if (!q.length || p.t - q[q.length - 1].t >= 60000) q.push({ t: p.t, x: e.x, y: e.y });
      while (q.length > 1 && p.t - q[1].t >= 660000) q.shift();
      // The middle of three places then against three now: single ones wander by ten metres under a poor sky.
      const mid = (l) => [l.reduce((n, b) => n + b.x, 0) / l.length, l.reduce((n, b) => n + b.y, 0) / l.length];
      if (p.t - q[0].t >= 600000 && q.length >= 6 && w.acc <= 25) {
        const a = mid(q.slice(0, 3)), z = mid(q.slice(-3));
        if (this.d > 0.7 * lim && Math.hypot(z[0] - a[0], z[1] - a[1]) < 10 + w.acc / 3) { this.reset(); return 'settled'; }
      }
    } else this.slow = [];
    if (this.d <= lim) {
      if (this.d < 0.7 * lim) this.gapD = null;
      if (this.d < 0.7 * lim && this.checkT) { this.checkT = 0; this.asked = false; if (this.alarmed) { this.alarmed = false; return 'back'; } }
      return null;
    }
    this.v = w.v; this.dir = w.dir;
    if (!this.checkT) { this.checkT = p.t; this.checkD = this.d; return 'check'; }
    const over = p.t - this.checkT, leapt = this.leaps.some((t) => p.t - t < (this.shaky ? 180000 : 60000));
    // Slow steps that could have made this way. One stands now and so does the place — it was a walk, the new place is
    // kept without a word. The place goes on without a step — it is the ice. Neither yet: wait, then ask.
    if (sensor && !this.alarmed && 0.75 * this.steps >= 0.7 * this.d) {
      const near = this.bins.filter((b) => p.t - b.t <= 45000), a = near[0];
      const quiet = near.length >= 4 && near.reduce((n, b) => n + b.steps, 0) <= 4, went = Math.hypot(e.x - a.x, e.y - a.y);
      if (quiet && went < rough) { this.anew(p); return 'moved'; }
      if (!quiet && this.d < 2 * this.r + 30) {
        if (over < 150000 || this.asked) return null;
        this.asked = true;
        return 'ask';
      }
    }
    // Asked already (a gap), and it goes no farther: ten minutes for an answer, or for the GPS to come back.
    const waits = this.gapD != null && this.d < this.gapD + this.r / 3;
    const sure = waits ? over >= 600000 && !leapt
      : (over >= 20000 && !leapt && !this.shaky && w.acc <= 15 && w.straight >= 0.7 && w.net >= 25)
        || (over >= 90000 && !leapt && !this.shaky && w.acc <= 20 && w.straight >= 0.5 && w.net >= 12) || (over >= (this.d >= this.checkD + 8 ? 240000 : 900000) && !leapt); // about the limit, and no farther: it may be the wander of GPS
    if (!sure) return null;
    // Once more in a minute while it goes on, in ten when it stands.
    if (this.alarmed && p.t - this.alarmT < (this.d - this.alarmD > this.r / 3 ? 60000 : 600000)) return null;
    if (!this.alarmed) this.alarmT0 = p.t;
    this.alarmed = true; this.alarmT = p.t; this.alarmD = this.d;
    return 'alarm';
  }
  anew(p) { this.anchor = { lat: p.lat, lon: p.lon, t: p.t }; this.mean = null; this.home = null; this.bins = []; this.checkT = 0; this.steps = 0; this.asked = false; this.d = 0; this.slow = []; this.gap = null; this.gapD = null; }
  shift(la, lo) {
    this.anchor.lat += la; this.anchor.lon += lo; this.mean = null;
  }
  // The way of the last three minutes in half-minute steps: how far, how straight, how fast and where to.
  way(t) {
    const g = [];
    for (const b of this.bins) {
      const k = Math.floor((t - b.t) / 30000);
      let c = g[g.length - 1];
      if (!c || c.k !== k) g.push(c = { k, x: 0, y: 0, t: 0, n: 0 });
      c.x += b.x; c.y += b.y; c.t += b.t; c.n += 1;
    }
    const q = g.map((c) => ({ x: c.x / c.n, y: c.y / c.n, t: c.t / c.n }));
    let path = 0;
    for (let i = 1; i < q.length; i++) path += Math.hypot(q[i].x - q[i - 1].x, q[i].y - q[i - 1].y);
    const a = q[0], z = q[q.length - 1], net = Math.hypot(z.x - a.x, z.y - a.y);
    return { net, straight: path ? net / path : 0, v: q.length > 1 ? net / ((z.t - a.t) / 1000) : 0, dir: (Math.atan2(z.x - a.x, z.y - a.y) * 180 / Math.PI + 360) % 360,
      acc: this.bins.slice(-6).reduce((s, b) => s + b.acc, 0) / Math.min(6, this.bins.length) };
  }
  // Leaps again and again: not to be believed for now.
  get shaky() { return this.leaps.length >= 3; }
  // The sky of the last minute is poor: an alarm says so (the owner, 24.12.2026: a warning where GPS may be wrong).
  get doubt() { return this.leaps.length > 0 || (this.bins.length > 0 && this.way(this.bins[this.bins.length - 1].t).acc > 15); }
}
function metres(a, b) {
  const y = (b.lat - a.lat) * 111320, x = (b.lon - a.lon) * 111320 * Math.cos(a.lat * Math.PI / 180);
  return { x, y, d: Math.hypot(x, y) };
}
if (typeof module !== 'undefined') module.exports = { DriftWatch, metres };
else {
  /* ---------- in the app ---------- */
  Object.assign(guard, { w: new DriftWatch(), still: null, autoOff: false });
}

function guardStart({ auto = false } = {}) {
  if (!auto) { unlockAudio(); askMotion(); }
  if (!geoStart({})) return;
  Object.assign(guard, { on: true, t0: Date.now(), seenT: 0, blind: false, r: +state.settings.guardR || 50 });
  guard.w = new DriftWatch(guard.r);
  if (auto) {
    say('Вы стоите на месте. Сторож включён: скажу, если лёд понесёт', { force: true });
    toast('Стоите на льду — включил «Сторож места»: скажу, если лёд понесёт', { ms: 9000, action: 'Выключить', onAction: guardStop });
  } else {
    say('Сторож включён. Если место начнёт относить, я предупрежу', { force: true });
    toast(`Сторож: запоминаю место. Тревога — если оно сдвинется больше чем на ${guard.r} м. Экран можно погасить кнопкой с луной`, 7000);
  }
  wakeUpdate(); renderChips();
  logEvent('guard_on', { r: guard.r, auto });
}
// The phone may close the app in the background. The place is kept, and the watch goes on from it: a floe that broke off
// meanwhile is found by the first good fixes, not taken for the new place (25.12.2026).
function guardSave() {
  guard.savedT = Date.now();
  const a = guard.w.anchor;
  store.set('ladoga-guard', guard.on ? { t: guard.savedT, r: guard.r, a: a ? { lat: a.lat, lon: a.lon } : guard.was?.a || null } : null);
}
function guardResume() {
  const s = store.get('ladoga-guard', null);
  if (!s) return;
  if (Date.now() - (s.t || 0) > 3 * 3600000 || !store.get('ladoga-geo-on', false)) { store.set('ladoga-guard', null); return; }
  if (!geoStart({})) return;
  Object.assign(guard, { on: true, t0: Date.now(), seenT: 0, blind: false, r: +s.r || 50, was: s.a ? s : null });
  guard.w = new DriftWatch(guard.r);
  toast('Программа закрывалась. «Сторож места» снова включён', { ms: 9000, action: 'Выключить', onAction: guardStop });
  wakeUpdate(); renderChips();
  logEvent('guard_resume', { min: Math.round((Date.now() - s.t) / 60000) });
}
// The first place after a restart, against the one kept.
function guardWas(me) {
  const a = guard.was.a, d = metres(a, guard.w.anchor).d, min = Math.max(1, Math.round((Date.now() - guard.was.t) / 60000));
  guard.was = null;
  if (d <= guard.r + me.acc) { Object.assign(guard.w.anchor, a); guard.w.mean = null; return; }
  // Faster than any floe: they drove. This is the new place, or the shore — then there is nothing to watch.
  if (d > min * 90 + 100) { if (byLake(me)) toast('Сторож: запоминаю новое место'); else guardStop(); return; }
  Object.assign(guard.w.anchor, a); guard.w.mean = null; guard.w.d = d; guard.w.asked = true; guard.w.gapD = d;
  guardAsk(`Программа была закрыта ${min} мин. За это время место сдвинулось на`);
  logEvent('guard_was', { d: Math.round(d), min });
}
// The sheet of the guard and any of its own under it.
function guardClose() {
  let n = 0;
  for (let i = ui.stack.length - 1; i >= 0 && /^guard/.test(ui.stack[i].key || ''); i -= 1) n += 1;
  if (n > 1) closeLayers(n); else closeTop();
}
function guardStop() {
  guard.on = false; guard.blind = false; guard.autoOff = true; guard.was = null;
  guardSave();
  wakeUpdate(); renderChips();
  logEvent('guard_off');
  toast('Сторож выключен', { ms: 8000, action: 'Включить снова', onAction: () => guardStart() });
}
// The steps are believed on the ice only: on the water the waves shake a phone the same way, and an anchor would drag unseen.
const guardSensor = () => isIceMonth(new Date().getMonth() + 1) && Date.now() - lost.motionT < 5000;
function guardOnFix(me) {
  guardAuto(me);
  if (!guard.on || me.acc > 35 || me.est || Date.now() - me.t > 15000) return;
  guard.seenT = Date.now();
  const ev = guard.w.fix({ lat: me.lat, lon: me.lon, acc: me.acc, kmh: geo.sog == null ? null : geo.sog * 3.6, t: me.t }, lost.steps, guardSensor(), !isIceMonth(new Date().getMonth() + 1));
  if (ev === 'anchor' && guard.was) guardWas(me);
  if (ev === 'anchor' || ev === 'moved' || ev === 'settled' || ev === 'gap' || Date.now() - (guard.savedT || 0) > 60000) guardSave();
  if (ev === 'alarm') guardAlarm();
  else if (ev === 'ask') guardAsk();
  else if (ev === 'gap') guardAsk(`Сторож не видел места ${guard.w.slept.min} мин. За это время оно сдвинулось на`);
  else if (ev === 'shaky') { say('GPS скачет, возможно помехи. Сторож может ошибиться: поглядывайте на берег', { force: true }); toast('GPS скачет — «Сторож» может ошибиться, поглядывайте на берег', 9000); }
  else if (ev === 'back') { say('Место вернулось: похоже, ошибался GPS. Сторож следит дальше', { force: true }); const t = topLayer(); if (t?.key === 'guard-alarm') closeTop(); }
  else if (ev === 'left') guardLeft();
  else if (ev === 'settled') { say('Место не движется уже десять минут. Сторож запомнил новое', { force: true }); if (topLayer()?.key === 'guard-alarm') closeTop(); toast('Место не движется уже 10 минут. Сторож запомнил новое', 9000); }
  if (ev) { logEvent(`guard_${ev}`, { d: Math.round(guard.w.d), acc: Math.round(me.acc), v: Math.round(guard.w.v * 100) / 100, leaps: guard.w.leaps.length }); renderChips(); }
}
// Standing on the ice over the water for three minutes with the navigator or the track on: it comes on by itself
// (people do not think of it). Switched off by hand — it stays off till the next start of the app.
function guardAuto(me) {
  if (guard.on || guard.autoOff || state.settings.guardAuto === false || !isIceMonth(new Date().getMonth() + 1) || !(nav.on || trk.cur?.state === 'rec') || DEMO.on || me.acc > 25) { guard.still = null; return; }
  const s = guard.still;
  if (!s || distM(s, me) > 20 || (geo.sog || 0) * 3.6 > 2.5) { guard.still = { lat: me.lat, lon: me.lon, t: Date.now() }; return; }
  if (Date.now() - s.t < 180000) return;
  guard.still = null;
  if (byLake(me)) guardStart({ auto: true });
}
const guardText = () => {
  const w = guard.w;
  return guard.blind ? 'нет GPS!' : !w.anchor ? 'запоминаю место' : w.shaky ? 'GPS скачет' : w.checkT && !w.alarmed ? 'проверяю' : `${Math.round(w.d)} м${w.doubt ? ' · GPS неточный' : ''}`;
};
// One sheet of the guard at a time: seven minutes on a floe piled up five, and «Выключить» showed the one below.
const guardOver = () => ({ replace: /^guard-(ask|alarm)$/.test(topLayer()?.key || '') });
function guardAlarm() {
  const me = geo.me, w = guard.w, d = w.d;
  // In April with the navigation open, and in May and November, both walk and go by boat here: the words are for both.
  const mo = new Date().getMonth() + 1, ice = isIceMonth(mo) || iceRescueTime(), boats = ice && (!isIceMonth(mo) || !navigationState().closed), doubt = w.doubt;
  const to = ['северу', 'северо-востоку', 'востоку', 'юго-востоку', 'югу', 'юго-западу', 'западу', 'северо-западу'][Math.round((bearing(w.anchor, me)) / 45) % 8];
  hideSaver();
  navigator.vibrate?.([500, 200, 500, 200, 500]);
  beep('hazard'); setTimeout(() => beep('hazard'), 900);
  if (nav.beepEnd > Date.now()) nav.beepEnd = Date.now() + 1550; // the words after both signals
  say(doubt ? `Внимание! Место сдвинулось на ${sayDist(d)} к ${to}, но GPS сейчас неточный. Сверьтесь с берегом: ${ice ? 'движется ли лёд' : 'держит ли якорь'}`
    : ice ? `Внимание! Похоже, лёд движется. Место сдвинулось на ${sayDist(d)} к ${to}. Если вы на льду, звоните 112${boats ? '. Если на якоре, он не держит' : ''}` : `Внимание! Вас сносит: ${sayDist(d)} к ${to}. Проверьте якорь`, { force: true });
  logEvent('guard_alarm', { d: Math.round(d), acc: Math.round(me.acc), v: Math.round(w.v * 100) / 100 });
  openModal({
    key: 'guard-alarm', title: doubt ? 'Место сдвинулось — проверьте' : ice ? 'Похоже, лёд движется' : 'Вас сносит',
    body: () => `<p style="margin-top:0"><b>Место сдвинулось на ${fmtDist(d)} к ${to}</b>${w.v > 0.05 ? `, скорость около ${fmtM(w.v * 3.6)} км/ч` : ''}. Точность GPS ±${Math.round(me.acc)} м.</p>
      ${doubt ? '<div class="card small warn-card"><b>GPS сейчас неточный</b> — это может быть ошибка. Выберите на берегу две приметы, одну за другой: разъезжаются — вы движетесь.</div>' : ''}
      ${ice ? '<p>Посмотрите на берег и на трещины вокруг. Если льдину оторвало — не прыгайте через воду, отойдите от края к середине, звоните 112 и ждите спасателей.</p>' + (boats ? '<p>Вы на лодке — проверьте якорь.</p>' : '') : '<p>Проверьте якорь. На берег или мель несёт — заводите мотор.</p>'}
      <p>Координаты для 112:<br><b class="coord">${dmHtml(me.lat, me.lon)}</b><br><span class="coord small">${fmtDec(me.lat, me.lon)}</span></p>
      <button type="button" class="btn small ghost" data-act="guard-off">Выключить сторож</button>`,
    cls: 'guard-alarm',
    foot: () => `${ice ? '<a class="btn danger" href="tel:112">Позвонить 112</a>' : ''}<button type="button" class="btn ghost" data-act="guard-reset">${ice ? 'Это я сам перешёл' : 'Это я сам отошёл'}</button>`,
  }, guardOver());
}
// Slow steps could have made this way: a question, no siren.
// Under way faster than any floe or dragging anchor. On the water it may still be a gale: said loud enough to wake.
function guardLeft() {
  const ice = isIceMonth(new Date().getMonth() + 1);
  // No sensor, and slowly: a floe at 4 km/h and a person at 4 km/h look the same.
  if (ice && !guardSensor() && (geo.sog || 0) * 3.6 <= 6) {
    const t = 'Вы идёте? Сторож запомнит новое место, когда остановитесь. Если вы стоите — лёд движется, звоните 112';
    beep('arrive'); say(t, { force: true }); toast(t, 12000);
    return;
  }
  if (!ice) { hideSaver(); beep('arrive'); navigator.vibrate?.([300, 150, 300]); }
  if (!ice || !guard.leftSaid) say(ice ? 'Вы поехали. Сторож запомнит новое место, когда остановитесь' : 'Лодка быстро идёт от места стоянки. Если это не вы, вас несёт', { force: true });
  toast(ice ? 'Вы поехали. Сторож запомнит новое место, когда остановитесь' : 'Лодка ушла от места стоянки. Сторож запомнит новое, когда встанете', { ms: 9000, action: 'Выключить', onAction: guardStop });
  guard.leftSaid = true;
}
function guardAsk(since = '') {
  const d = guard.w.d;
  hideSaver(); beep('arrive'); navigator.vibrate?.([150, 100, 150]);
  say(`${since || 'Место сдвинулось на'} ${sayDist(d)}. Это вы перешли? Если вы стояли, лёд движется`, { force: true });
  openModal({
    key: 'guard-ask', title: 'Это вы перешли?',
    body: () => `<p style="margin-top:0">${since || 'Место сдвинулось на'} <b>${fmtDist(d)}</b>. ${since ? '' : 'По шагам похоже, что вы перешли сами, но точно сказать нельзя.'}</p><p>Если вы всё время были у лунки — движется лёд.</p>`,
    foot: () => '<button type="button" class="btn" data-act="guard-reset">Да, я перешёл</button><button type="button" class="btn danger" data-act="guard-ice">Нет, я стоял</button>',
  }, guardOver());
}
function openGuardSheet() {
  const w = guard.w;
  openModal({
    key: 'guard', title: 'Сторож места',
    body: () => `${guard.blind ? '<div class="card warn-card"><b>Спутников нет.</b> Сторож сейчас не предупредит — следите сами, не движется ли место.</div>' : ''}<p>${w.anchor ? `От места <b>${Math.round(w.d)} м</b>, тревога — после ${guard.r} м.${w.checkT && !w.alarmed ? ' <b>Проверяю: место сдвинулось или ошибся GPS.</b>' : ''}` : 'Запоминаю место: постойте полминуты.'}</p>
      ${!guard.blind && w.anchor && w.doubt ? '<div class="card small warn-card"><b>GPS сейчас неточный.</b> Сторож может ошибиться или опоздать — поглядывайте на берег.</div>' : ''}
      ${!guard.blind && isIceMonth(new Date().getMonth() + 1) && !guardSensor() ? '<div class="card small warn-card"><b>Датчик шагов телефона не отвечает.</b> Ваши переходы сторож видит только по GPS и может опоздать с тревогой.</div>' : ''}
      <p class="small">Предупредит, если лёд понесло или якорь ползёт. Скачок GPS и переход к другой лунке за тревогу не считает. Если вы всё время ходите, тревога может запоздать. Работает, пока приложение открыто: экран можно погасить кнопкой с луной, но не блокируйте телефон кнопкой.</p>
      <div class="small muted">Тревога, если место сдвинулось больше чем на</div>
      ${seg('guardR', [[30, '30 м'], [50, '50 м'], [100, '100 м']], state.settings.guardR || 50)}
      ${sw('guardAuto', 'Включать самому на льду', 'Стоите на льду три минуты с навигатором или записью трека — «Сторож» включится сам')}`,
    foot: () => `<button type="button" class="btn ghost" data-act="guard-reset">Запомнить место заново</button><button type="button" class="btn danger" data-act="guard-off">Выключить</button>`,
  });
}

// «Сторож места» on hundreds of simulated hours: false alarms of one who stands or changes holes, and how soon a moving
// floe is told. node scripts/qa/guard_sim.js [hours] [seed]   The noise is invented (a slow wander, leaps, gaps) — it checks the
// logic, not the real sky over Ладога. «before» — the rule of the release v46 (over the limit for 20 s).
const { DriftWatch, metres } = require('../../site/guard.js');
const HOURS = +process.argv[2] || 100;
let seed = +process.argv[3] || 11;
// mulberry32: a plain LCG in doubles loses its low digits and falls into a short circle — no leaps, no walks, all «right».
const rnd = () => { seed = (seed + 0x6D2B79F5) | 0; let t = Math.imul(seed ^ (seed >>> 15), 1 | seed); t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t; return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
{ const n = 1e5; let m = 0, k = 0; for (let i = 0; i < n; i++) { const x = rnd(); m += x / n; if (x < 0.001) k++; } if (Math.abs(m - 0.5) > 0.01 || k < 60 || k > 140) throw new Error('the generator is bad'); }
const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-12)) * Math.cos(2 * Math.PI * rnd());
const counts = { walks: 0, leaps: 0 };
const O = { lat: 60.1, lon: 31.6 };
const at = (x, y) => ({ lat: O.lat + y / 111320, lon: O.lon + x / (111320 * Math.cos(O.lat * Math.PI / 180)) });
class Old { // v46
  constructor(r) { this.r = r; this.a = null; this.p = []; this.o = 0; this.al = -1e9; this.m = 0; }
  fix(f) {
    if (f.kmh > 3) { this.m = f.t; this.a = null; this.p = []; this.o = 0; return null; }
    if (!this.a) { if (this.m && f.t - this.m < 10000) return null; this.p.push(f); if (this.p.length >= 8) this.a = { lat: this.p.reduce((s, q) => s + q.lat, 0) / this.p.length, lon: this.p.reduce((s, q) => s + q.lon, 0) / this.p.length }; return null; }
    if (metres(this.a, f).d > this.r + f.acc / 2) { if (!this.o) this.o = f.t; if (f.t - this.o > 20000 && f.t - this.al > 60000) { this.al = f.t; return 'alarm'; } } else this.o = 0;
    return null;
  }
}
// sky: how the satellites are; holes: changes of hole an hour; floe: m/s, from the 10th minute; swing: a boat round its anchor
function run(hours, { sky = 'good', holes = 0, pace = 0.75, floe = 0, sensor = true, potter = 0, r = 50, swing = 0, nap = null, hop = null }) {
  const S = { good: { s: 3, tau: 120, w: 1, acc: [4, 9], leap: 0 }, poor: { s: 9, tau: 240, w: 3, acc: [10, 25], leap: 1.5 }, jam: { s: 12, tau: 200, w: 6, acc: [8, 35], leap: 12 } }[sky];
  const now = new DriftWatch(r), old = new Old(r), res = { old: 0, asks: 0, times: 0, settled: 0, gaps: 0, gone: 0, oldTimes: 0, tNow: null, tOld: null };
  let ex = 0, ey = 0, px = 0, py = 0, steps = 0, walk = null, lx = 0, ly = 0, leapEnd = 0, fx = 0, fy = 0, gapEnd = 0;
  const dir = rnd() * 6.28, T = hours * 3600;
  for (let t = 1; t <= T; t++) {
    const k = Math.exp(-1 / S.tau), q = Math.sqrt(1 - k * k) * S.s;
    ex = ex * k + q * gauss(); ey = ey * k + q * gauss();
    if (t > leapEnd && rnd() < S.leap / 3600) { const a = rnd() * 6.28, L = 40 + rnd() * 200; lx = L * Math.cos(a); ly = L * Math.sin(a); leapEnd = t + 10 + rnd() * 200; counts.leaps++; }
    if (t > leapEnd) lx = ly = 0;
    if (sky !== 'good' && t > gapEnd + 60 && rnd() < 2 / 3600) gapEnd = t + 10 + rnd() * 60;
    if (hop && !walk && t > 900 && t % hop.every === 0) walk = { a: rnd() * 6.28, left: hop.m };
    if (!walk && rnd() < holes / 3600) { const a = rnd() * 6.28; walk = { a, left: 30 + rnd() * 90 }; counts.walks++; }
    let v = 0;
    if (walk) { v = pace + 0.4 * rnd(); px += v * Math.cos(walk.a); py += v * Math.sin(walk.a); walk.left -= v; steps += v / (0.3 + 0.4 * v); if (walk.left <= 0) walk = null; }
    else if (rnd() < potter / 60) steps += 5;                       // a few steps round the hole
    if (floe && t > 600) { fx += floe * Math.cos(dir); fy += floe * Math.sin(dir); }
    const sw = swing ? [swing * Math.cos(t / 90), swing * 0.5 * Math.sin(t / 47)] : [0, 0];
    if (t < gapEnd || (nap && t > nap.at && t < nap.at + nap.len)) continue;
    const p = at(px + fx + sw[0] + ex + lx + S.w * gauss(), py + fy + sw[1] + ey + ly + S.w * gauss());
    const f = { ...p, acc: S.acc[0] + rnd() * (S.acc[1] - S.acc[0]), kmh: Math.max(0, Math.hypot(v, floe && t > 600 ? floe : 0) + 0.12 * gauss()) * 3.6, t: t * 1000 };
    const ev = now.fix(f, Math.floor(steps), sensor, !!swing);
    if (ev === 'alarm') res.times += 1; else if (ev === 'ask' || ev === 'gap') res.asks += 1;
    if (ev === 'settled') res.settled += 1;
    if (ev === 'gap') res.gaps += 1;
    if ((ev === 'alarm' || ev === 'ask' || ev === 'gap' || (ev === 'left' && !sensor)) && res.tNow == null) res.tNow = t - 600;
    if (old.fix(f) === 'alarm') { res.oldTimes += 1; if (t - (res.lastO || -1e9) > 600) res.old += 1; res.lastO = t; if (res.tOld == null) res.tOld = t - 600; }
  }
  return res;
}
let fails = 0;
const check = (ok, msg) => { console.log(`${ok ? 'ok   ' : 'WRONG'} ${msg}`); if (!ok) fails += 1; };
console.log(`Alarms for nothing in ${HOURS} hours, each word counted (before → now)`);
for (const [name, o, max] of [
  ['stands at a hole, good satellites', { potter: 3 }, 0],
  ['changes holes 3 times an hour, 30–120 m', { holes: 3, potter: 3 }, 0.01],
  ['the same, trudging in the snow at 2 km/h', { holes: 3, pace: 0.35, potter: 3 }, 0.01],
  ['the same, no motion sensor', { holes: 3, sensor: false }, null],
  ['poor satellites, leaps', { sky: 'poor', potter: 3 }, 0.02],
  ['jamming: a leap every 5 minutes', { sky: 'jam', potter: 3 }, 0.05],
  ['limit 30 m, poor satellites', { sky: 'poor', r: 30 }, 0.3],
  ['a boat swinging at anchor, 25 m', { swing: 25, sensor: false }, 0],
]) {
  const x = run(HOURS, o);
  const line = `${name}: ${x.oldTimes} → ${x.times}${x.asks ? ` (and ${x.asks} questions)` : ''}`;
  if (max == null) console.log(`      ${line}  (nothing to tell a walk by)`); else check(x.times <= Math.max(max * HOURS, 0), line);
}
console.log(`      (${counts.walks} walks to another hole, ${counts.leaps} leaps of GPS were in it)`);
console.log('A floe breaks off: told after, seconds (before → now), and how far it went');
for (const [name, o, slack] of [
  ['0,15 m/s', { floe: 0.15 }, 90], ['0,3 m/s', { floe: 0.3 }, 60], ['0,6 m/s', { floe: 0.6 }, 60], ['1 m/s (3,6 km/h)', { floe: 1 }, 60],
  ['0,3 m/s, a person pottering about', { floe: 0.3, potter: 2 }, 120], ['0,3 m/s, never standing still', { floe: 0.3, potter: 6 }, 300], ['0,3 m/s, changing holes', { floe: 0.3, holes: 6, potter: 2 }, 330],
  ['0,3 m/s, poor satellites', { floe: 0.3, sky: 'poor', potter: 3 }, 500], ['0,4 m/s, jamming (it has said that GPS leaps)', { floe: 0.4, sky: 'jam' }, 1500],
  ['0,3 m/s, no motion sensor', { floe: 0.3, sensor: false }, 60], ['an anchor dragging, 0,4 m/s', { floe: 0.4, sensor: false, swing: 12 }, 90],
  ['an anchor lost in the wind, 1 m/s', { floe: 1, sensor: false, swing: 12 }, 60], ['the same, 1,4 m/s (5 km/h)', { floe: 1.4, sensor: false, swing: 12 }, 60],
]) {
  const N = 40, a = [], b = []; let miss = 0;
  for (let i = 0; i < N; i++) { const x = run(0.75, o); if (x.tNow == null || x.tNow < 0) miss += x.tNow == null ? 1 : 0; else a.push(x.tNow); if (x.tOld != null && x.tOld >= 0) b.push(x.tOld); }
  a.sort((p, q) => p - q); b.sort((p, q) => p - q);
  const med = (z) => z[Math.floor(z.length / 2)], worst = a[a.length - 1], p95 = a[Math.floor(a.length * 0.95) - 1];
  check(miss === 0 && p95 <= 65 / o.floe + slack, `${name}: ${b.length ? `${med(b)} (${N - b.length} of ${N} never)` : 'never'} → ${med(a)}, 19 of 20 by ${p95}, the latest ${worst}${miss ? `, MISSED ${miss} of ${N}` : ''} — ${Math.round(med(a) * o.floe)} m`);
}
console.log('What the anglers on the ice met on 25.12.2026');
const many = (n, h, o) => Array.from({ length: n }, () => run(h, o));
for (const [kmh, h] of [[0.2, 2], [0.3, 2]]) {
  const x = many(12, h, { floe: kmh / 3.6 });
  check(x.every((r) => r.times > 0 && !r.settled), `${kmh} km/h: told, and never «больше не движется» while it goes: ${x.reduce((s, r) => s + r.settled, 0)} times in 12 runs`);
}
{ const x = many(12, 1.5, { floe: 0.3, nap: { at: 900, len: 300 } }); check(x.every((r) => r.tNow != null && r.tNow < 1300), `0,3 m/s and the phone locked for 5 minutes: told in all 12, the latest ${Math.max(...x.map((r) => r.tNow ?? 1e9))} s after the break`); }
{ const x = many(12, 1.5, { floe: 0.28, nap: { at: 900, len: 1800 } }); check(x.every((r) => r.gaps === 1), `the phone locked for 30 minutes, the floe half a kilometre off: asked in ${x.filter((r) => r.gaps).length} of 12`); }
{ const x = many(12, 1.5, { nap: { at: 900, len: 1800 } }); check(x.every((r) => !r.gaps && !r.times), `the same, the ice stands: nothing said in ${x.filter((r) => !r.gaps && !r.times).length} of 12`); }
for (const [every, m] of [[180, 8], [180, 20], [300, 40]]) {
  const x = many(12, 1, { floe: 0.28, sensor: false, hop: { every, m }, pace: 0.9 }), told = x.filter((r) => r.tNow != null && r.tNow < 1500).length;
  check(told === 12, `no motion sensor, 1 km/h, the person goes ${m} m every ${every / 60} minutes: told within 25 minutes in ${told} of 12`);
}
{ const x = many(12, 1, { floe: 1, sensor: false, hop: { every: 180, m: 8 } }); check(x.every((r) => r.tNow != null && r.tNow < 400), `no motion sensor, 3,6 km/h: told in ${x.filter((r) => r.tNow != null && r.tNow < 400).length} of 12`); }
console.log(fails ? `\nWRONG: ${fails}` : '\nALL RIGHT');
process.exit(fails ? 1 : 0);

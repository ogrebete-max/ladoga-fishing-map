#!/usr/bin/env node
/* The navigator against a truth of its own: hundreds of random trips all over the south of Ladoga, by the program's functions
   (taken out of site/*.js by shoal_sim.js), with a GPS that errs. The distances and bearings are compared with the exact
   formula of Vincenty on the ellipsoid, the depths with every sounding of the charts and with the anglers' Garmin map.
   (The owner, 27.12.2026: «навигация — это основное, это безопасность на воде».)

   node scripts/qa/many_ways.js [SEED] [TRIPS] [LEVEL]      (exit code 1 on a failure; about a minute for 300 trips)
*/
'use strict';
const fs0 = require('fs'), path0 = require('path');
const text = fs0.readFileSync(path0.join(__dirname, 'shoal_sim.js'), 'utf8').replace(/\r\n/g, '\n').replace(/^#!.*\n/, '');
const A = new Function('require', '__dirname', 'process', `${text.slice(0, text.indexOf('/* ---------- the runs ---------- */'))}\nreturn A;`)(require, __dirname, process);
let seed = +(process.argv[2] || 1); const TRIPS = +(process.argv[3] || 300), LV = +(process.argv[4] || -1.1);
const rnd = () => { seed = (seed * 1103515245 + 12345) % 2147483648; return seed / 2147483648; };
const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-12)) * Math.cos(2 * Math.PI * rnd());
let bad = 0; const check = (ok, what) => { console.log(`${ok ? 'ok   ' : 'WRONG'} ${what}`); if (!ok) bad += 1; };
const at = (a, q) => (a.length ? [...a].sort((x, y) => x - y)[Math.min(a.length - 1, Math.floor(a.length * q))] : NaN);
const turn = (a, b) => ((a - b + 540) % 360) - 180;

// Vincenty, the inverse problem, WGS-84: metres and the first azimuth
function exact(p, q) {
  const R = Math.PI / 180, a = 6378137, f = 1 / 298.257223563, b = a * (1 - f), L = (q.lon - p.lon) * R;
  const U1 = Math.atan((1 - f) * Math.tan(p.lat * R)), U2 = Math.atan((1 - f) * Math.tan(q.lat * R)), s1 = Math.sin(U1), c1 = Math.cos(U1), s2 = Math.sin(U2), c2 = Math.cos(U2);
  let l = L, was, ss, cs, si, sa, ca, cm, n = 0;
  do {
    const sl = Math.sin(l), cl = Math.cos(l); ss = Math.hypot(c2 * sl, c1 * s2 - s1 * c2 * cl); if (!ss) return { d: 0, b: 0 };
    cs = s1 * s2 + c1 * c2 * cl; si = Math.atan2(ss, cs); sa = c1 * c2 * sl / ss; ca = 1 - sa * sa; cm = ca ? cs - 2 * s1 * s2 / ca : 0;
    const C = f / 16 * ca * (4 + f * (4 - 3 * ca)); was = l; l = L + (1 - C) * f * sa * (si + C * ss * (cm + C * cs * (2 * cm * cm - 1)));
  } while (Math.abs(l - was) > 1e-12 && ++n < 100);
  const u = ca * (a * a - b * b) / (b * b), K = 1 + u / 16384 * (4096 + u * (-768 + u * (320 - 175 * u))), B = u / 1024 * (256 + u * (-128 + u * (74 - 47 * u)));
  const ds = B * ss * (cm + B / 4 * (cs * (2 * cm * cm - 1) - B / 6 * cm * (4 * ss * ss - 3) * (4 * cm * cm - 3)));
  return { d: b * K * (si - ds), b: (Math.atan2(c2 * Math.sin(l), c1 * s2 - s1 * c2 * Math.cos(l)) / R + 360) % 360 };
}
const place = () => ({ lat: 59.85 + rnd() * 0.95, lon: 30.95 + rnd() * 2.05 });

/* 1. distances and bearings */
{
  let d = 0, b = 0, back = 0;
  for (let i = 0; i < 50000; i++) {
    const p = place(), q = i % 2 ? place() : A.destPoint(p, rnd() * 360, 30 + rnd() * 5000), e = exact(p, q);
    if (e.d < 20) continue;
    d = Math.max(d, Math.abs(A.distM(p, q) / e.d - 1)); if (e.d < 60000) b = Math.max(b, Math.abs(turn(A.bearing(p, q), e.b)));
    const r = A.destPoint(p, e.b, e.d); if (e.d < 5000) back = Math.max(back, exact(r, q).d / e.d);
  }
  check(d < 0.005, `50 000 pairs of places: the distance is out by ${(d * 100).toFixed(2)} % at the worst`);
  check(b < 0.3, `…the bearing by ${b.toFixed(2)}° at the worst`);
  check(back < 0.006, `…a point put by bearing and distance by ${(back * 100).toFixed(2)} % of the way`);
}

/* 2. depths: every sounding of the charts; the Garmin map (another source, its own survey) */
const read = (f) => JSON.parse(fs0.readFileSync(path0.join(__dirname, '../..', f), 'utf8'));
const marks = new Map(read('research/rock_marks.json').marks.map((m) => [`${m.lat},${m.lon}`, m]));
const charts = read('research/soundings.geojson').features.filter((f) => f.properties.used_in_model).map((f) => {
  const [lon, lat] = f.geometry.coordinates, m = marks.get(`${lat},${lon}`), r = m?.rocks?.[0];
  return { lat: r ? r[0] : lat, lon: r ? r[1] : lon, d: m ? m.depth_m : f.properties.depth_m };
}).filter((t) => t.d != null && !(t.lat === 60.077604 && t.lon === 31.171484)); // a letter «П» (sand) read as 11 → 1,1 m, looked at on the chart 27.12.2026
const garmin = read('site/data/depth_community.geojson').features.filter((f) => f.geometry.type === 'MultiPoint' && f.properties.depth_m != null).flatMap((f) => f.geometry.coordinates.map(([lon, lat]) => ({ lat, lon, d: f.properties.depth_m })));
for (const [name, list, lim] of [['the soundings of the charts', charts, 0.02], ['the Garmin map, not used for the charts', garmin, 0.12]]) {
  const off = [], shallow = []; let none = 0, deep = 0;
  for (const t of list) {
    const v = A.depthAt(t)?.value; if (v == null) { none += 1; continue; }
    off.push(Math.abs(v - t.d)); if (t.d <= 3) { shallow.push(v - t.d); if (v - t.d > 1) deep += 1; }
  }
  check(at(off, 0.5) <= 0.3 && deep / shallow.length <= lim, `${name}: ${off.length} depths (${none} with no answer), half within ${at(off, 0.5).toFixed(2)} m, 90 % within ${at(off, 0.9).toFixed(2)} m; at places up to 3 m shown more than a metre too deep: ${deep} of ${shallow.length}`);
}

// Every sounding of 2 m and less: is there one with under half a metre of water that the program shows as 1,5 m and more, and so passes in silence?
{
  const near = (z) => { let v = Infinity; for (let r = 0; r <= 45; r += 15) for (let a = 0; a < 360; a += r ? 30 : 360) v = Math.min(v, A.gridDepth(r ? A.destPoint(z, a, r) : z) ?? Infinity); for (const [la, lo, d] of listed) if (Math.abs(la - z.lat) < 0.0006 && d < v && A.distM({ lat: la, lon: lo }, z) <= 45) v = d; return v; };
  const listed = read('site/data/depth_dangers.json').points, low = [...charts.map((z) => [z, 'chart']), ...garmin.map((z) => [z, 'garmin'])].filter(([z]) => z.d <= 1.65).map(([z, src]) => [z, src, near(z)]);
  for (const lv of [-1.12, -0.4, 0.2]) {
    const under = low.filter(([z]) => z.d + lv < 0.5), silent = under.filter(([z, src, v]) => v !== Infinity && v + lv >= 1.5 && !(src === 'garmin' && v >= 8)); // «0» and «1» of the Garmin map in 9–30 m of water: isobath labels read as soundings
    check(!silent.length, `…with the level at ${lv} m: ${under.length} soundings under half a metre of water, shown as 1,5 m and more ${silent.length} ${JSON.stringify(silent.slice(0, 5).map(([z, src, v]) => [z.lat, z.lon, z.d, src, v]))}`);
  }
}

/* 3. the trips: the boat goes only where the arrow says, by a GPS that errs; everything said is compared with the truth */
const cells = new Map(); // the shoals under half a metre
for (const t of charts) if (t.d + LV < 0.5) { const k = `${Math.round(t.lat / 0.001)},${Math.round(t.lon / 0.002)}`; if (!cells.has(k)) cells.set(k, []); cells.get(k).push(t); }
const low = [...cells.values()].flat();
const shoalsAt = (p, r) => { const o = [], i = Math.round(p.lat / 0.001), j = Math.round(p.lon / 0.002); for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const t of cells.get(`${i + a},${j + b}`) || []) if (exact(p, t).d <= r) o.push(t); return o; };
A.setLevel(LV);
const end = [], ratio = [], wrongSide = [], wrongDist = [], lost = [], blind = [], mute = []; let phrases = 0, met = 0, reeds = 0, warned = 0, km = 0, trips = 0, tries = 0;
while (trips < TRIPS && tries++ < TRIPS * 60) {
  // Two trips of three anywhere; the third right over a shoal, from deep water, whatever else lies on the way.
  const over = trips % 3 === 2 ? low[Math.floor(rnd() * low.length)] : null, brg = rnd() * 360, L = over ? 1500 + rnd() * 2500 : 1000 + rnd() * 6000;
  const a = over ? A.destPoint(over, (brg + 180) % 360, L - 400) : place(), b = A.destPoint(a, brg, L);
  let water = true; for (let d = 0; d <= L && water; d += 100) { const g = A.gridDepth(A.destPoint(a, brg, d)); if (g == null || ((d < 100 || (d > L - 100 && !over)) && g + LV < 1.2)) water = false; } // straight on, shoals or not: people do
  if (!water) continue;
  trips += 1; const kmh = [8, 15, 25, 40][trips % 4], acc = [5, 5, 15, 35][(trips >> 2) % 4], v = kmh / 3.6;
  A.resetNav(b); let p = a, cog = rnd() * 360, way = 0, ex = 0, ey = 0, heard = 0; const seen = [], hit = new Set(), t0 = A.clock.t, told0 = A.SAID.length; heard = told0;
  for (let s = 0; s < 3 * L / v + 120; s++) {
    A.clock.t += 1000; p = A.destPoint(p, cog, v); way += v;
    ex = ex * 0.95 + gauss() * acc * 0.5 * 0.31; ey = ey * 0.95 + gauss() * acc * 0.5 * 0.31; // the error wanders, as it does
    const fix = { lat: p.lat + ey / 111400, lon: p.lon + ex / (111400 * Math.cos(p.lat * Math.PI / 180)) }, course = cog;
    A.fix(fix, course, kmh, acc);
    const e = exact(p, b);
    for (; heard < A.SAID.length; heard++) {
      const w = A.SAID[heard][1]; phrases += 1;
      const m = /До точки (?:(\d+) километр\S*)? ?(?:(\d+) метр)?/.exec(w); if (m && (m[1] || m[2])) { const said = (+m[1] || 0) * 1000 + (+m[2] || 0); if (Math.abs(said - e.d) > Math.max(60 + 2 * acc, e.d * 0.12)) wrongDist.push([w, Math.round(e.d)]); }
      const x = turn(e.b, course), side = /До точки|^Через|^Поверните/.test(w) && (/(прав(ее|о))/.test(w) ? 1 : /(лев(ее|о))/.test(w) ? -1 : 0); // of the point, not of a trace round a shoal
      if (side && !/След/.test(w) && Math.abs(x) > 12 + 60 * acc / Math.max(e.d, 60) && Math.abs(x) < 165 && Math.sign(x) !== side) wrongSide.push([w, Math.round(x)]);
    }
    if (A.nav.shoal || A.nav.hazard || A.dangersNear(fix, 40).length) seen.push(s);
    for (const z of shoalsAt(p, 20)) if (!hit.has(z) && way > 60 && s > 20) {
      hit.add(z);
      // In the reeds or on a flat with no water at all the shoals are not told one by one; that it is so must have been said.
      if (A.nav.inReeds) { reeds += 1; if (!A.SAID.slice(told0).some((w) => /О мелях не предупреждаю/.test(w[1]))) mute.push([z.lat.toFixed(5), z.lon.toFixed(5)]); continue; }
      met += 1; if (!seen.some((q) => s - q <= 60 && s - q >= 5)) blind.push([z.lat.toFixed(5), z.lon.toFixed(5), z.d, kmh, acc]); }
    if (A.nav.d <= 30 + acc / 2) { end.push(e.d - acc); break; }
    cog = (cog + Math.max(-15, Math.min(15, turn(A.nav.brg, cog))) + 360) % 360;
    if (s + 1 >= 3 * L / v + 120) lost.push([a, b]);
  }
  warned += A.SAID.slice(told0).filter((w) => /Мель|мелко|Внимание! Впереди/.test(w[1])).length; ratio.push(way / L); km += way / 1000;
}
check(trips === TRIPS && !lost.length, `${trips} trips, ${Math.round(km)} km: everyone came to the point, lost ${lost.length}`);
check(at(end, 0.95) <= 40 && at(end, 1) <= 90, `…the end: beyond the error of the GPS itself half within ${Math.max(0, at(end, 0.5)).toFixed(0)} m, the worst ${at(end, 1).toFixed(0)} m`);
check(at(ratio, 0.95) < 1.12, `…the way is ${at(ratio, 0.5).toFixed(3)} of the straight one, 95 % under ${at(ratio, 0.95).toFixed(2)}, the worst ${at(ratio, 1).toFixed(2)}`);
check(!wrongSide.length, `…${phrases} phrases: the wrong side in ${wrongSide.length} ${JSON.stringify(wrongSide.slice(0, 3))}`);
check(!wrongDist.length, `…the wrong distance in ${wrongDist.length} ${JSON.stringify(wrongDist.slice(0, 3))}`);
check(met >= TRIPS / 12 && !blind.length, `…passed over ${met} soundings under half a metre of water, not shown at least 5 s before: ${blind.length} ${JSON.stringify(blind.slice(0, 4))}`);
check(!mute.length, `…and over ${reeds} in the reeds and on dry flats; not said that shoals are not told there: ${mute.length} ${JSON.stringify(mute.slice(0, 4))}`);
/* 4. every rock of the charts: straight over it from a random side; something of it must be said in time */
{
  const eye = read('research/rock_marks.json'), near = (p, l, r) => l.some((q) => A.distM(p, q) <= r), pts = A.dangerPts.map(([lat, lon, depth]) => ({ lat, lon, depth }));
  const all = [...eye.bare.map(([lat, lon]) => [lat, lon, null]), ...eye.found, ...eye.marks.filter((m) => m.depth_m != null && m.depth_m <= 5).flatMap((m) => (m.rocks || []).map(([lat, lon]) => [lat, lon, m.depth_m]))].map(([lat, lon, d]) => ({ lat, lon, d }));
  const gone = all.filter((z) => !near(z, pts.filter((q) => q.depth <= Math.max(1.2, (z.d ?? 0) + 0.05)), 45) && !near(z, A.dangers.rocks, 5));
  check(!gone.length, `${all.length} rocks looked at by eye: missing from the list ${gone.length} ${JSON.stringify(gone.slice(0, 3))}`);
  const WARN = /Мель|[Мм]елко|Внимание! Впереди|О мелях не предупреждаю/, mute4 = [], ahead = [], late = [], up = []; let i = 0, flat = 0, few = 0;
  for (const z of all) {
    if (z.d != null && z.d + LV > 1.2) continue; // water enough over it
    const kmh = [10, 25, 45][i++ % 3], v = kmh / 3.6, brg = rnd() * 360, L = Math.max(500, v * 90), from = A.destPoint(z, (brg + 180) % 360, L);
    A.resetNav(A.destPoint(z, brg, 3000)); let p = from, first = null, spoke = null, shown = false, said = A.SAID.length; const n0 = said;
    for (let s = 0; s < L / v; s++) {
      A.clock.t += 1000; p = A.destPoint(p, brg, v); A.fix(p, brg, kmh, 5);
      const at4 = [A.nav.hazard, A.nav.shoal].filter(Boolean);
      // Spoken of: words about a place within 300 m of the rock (they stand by the dozen, one word is for the group).
      for (; said < A.SAID.length; said++) if (WARN.test(A.SAID[said][1]) && (A.nav.inReeds || [...at4, p].some((h) => A.distM(h, z) <= 300))) spoke = L / v - s;
      if (at4.some((h) => A.distM(h, z) <= 100) && A.SAID.slice(n0).some((w) => /Мель/.test(w[1]) && A.clock.t - w[0] < 60000)) spoke ??= L / v - s; // «Мель!» is about all the shallow water the boat goes over
      if (L / v - s >= 5 && at4.some((h) => A.distM(h, z) <= 100)) shown = true;
      if (first == null && spoke != null && (at4.some((h) => A.distM(h, z) <= 100) || A.nav.inReeds)) first = L / v - s;
    }
    if (first != null && first >= 5) { ahead.push(first); if (first < 12) late.push([z.lat, z.lon, z.d, kmh, Math.round(first)]); if (first < 20) few += 1; continue; }
    // Not told one by one, as the program is meant to do: 0,8 m and more over the rock and no more than 0,7 m less than all
    // round; or the boat is already in under 1,1 m of water, «мелко» or «Мель!» was said, and the rock is on the screen.
    const round = Math.max(...[150, 100, 50].map((d) => (A.gridDepth(A.destPoint(z, (brg + 180) % 360, d)) ?? 9) + LV)), warned4 = A.SAID.slice(n0).some((w) => /[Мм]елко|Мель/.test(w[1]));
    if ((z.d != null && z.d + LV >= 0.8 && z.d + LV >= round - 0.75) || (round <= 1.15 && warned4 && (shown || z.d == null))) {
      flat += 1; const last = A.SAID.slice(n0).filter((w) => /[Мм]елко|Мель/.test(w[1])).pop(), ago = last ? Math.round((A.clock.t - last[0]) / 1000) : null;
      if (z.d != null && (z.d + LV < 0.5 || round - z.d - LV >= 0.5) && z.d + LV < 0.8 && !(ago < 30)) up.push([z.lat, z.lon, +(z.d + LV).toFixed(1), +round.toFixed(1), kmh, ago]);
    } else mute4.push([z.lat, z.lon, z.d, kmh]);
  }
  check(!mute4.length, `…straight over ${ahead.length + flat + mute4.length} of them at 10, 25 and 45 km/h: this very place is shown, and spoken of, ${at(ahead, 0).toFixed(0)} s before at the latest, half of them ${at(ahead, 0.5).toFixed(0)} s; ${flat} have 0,8 m and more over them, or the boat is in shallow water already and that was said; not said in time ${mute4.length} ${JSON.stringify(mute4.slice(0, 6))}`);
  console.log(`     of these ${flat} the rock stands up out of the shallow water (under 0,5 m over it, or 0,5 m and more less than round it) and the last word was over 30 s before: ${up.length} ${JSON.stringify(up)}  [lat, lon, over it, round it, km/h, s]`);
  check(late.length <= all.length * 0.02, `…under 20 s ${few}, under 12 s ${late.length} ${JSON.stringify(late.slice(0, 6))}`);

  // 5. where the rocks stand by the dozen the voice must not wear one out: past them at 60–150 m, and along the stony western shore
  const bare = [...eye.bare, ...eye.found.filter((f) => f[2] == null)].map(([lat, lon, , sheet]) => ({ lat, lon, sheet })), runs = [];
  for (let k = 0; k < 60; k++) { const z = bare[Math.floor(rnd() * bare.length)], brg = rnd() * 360, c = A.destPoint(z, (brg + 90) % 360, 60 + rnd() * 90); runs.push(['past', A.destPoint(c, (brg + 180) % 360, 1500), brg, 3000]); }
  const shore = bare.filter((z) => z.sheet === '15').sort((x, y) => x.lat - y.lat);
  for (let k = 0; k + 6 < shore.length; k += 6) { const x = shore[k], y = shore[k + 6], brg = A.bearing(x, y), len = A.distM(x, y); if (len > 300 && len < 9000) for (const off of [80, 150]) runs.push(['shore', A.destPoint(x, 90, off), brg, len]); }
  const sum = { past: [0, 0, 0], shore: [0, 0, 0] }; let wrong = 0, worst = [0, ''];
  for (const [kind, from, brg, len] of runs) {
    const kmh = kind === 'shore' ? 12 : 20, v = kmh / 3.6; A.resetNav(A.destPoint(from, brg, len + 2000)); let p = from, n = A.SAID.length; const when = [];
    for (let s = 0; s < len / v; s++) {
      A.clock.t += 1000; p = A.destPoint(p, brg, v); A.fix(p, brg, kmh, 5);
      for (; n < A.SAID.length; n++) if (WARN.test(A.SAID[n][1])) {
        when.push(s); if (/подводный камень/.test(A.SAID[n][1]) && A.nav.hazard?.rock) { sum[kind][2] += 1; const h = A.nav.hazard, a = h && turn(A.bearing(p, h), brg) * Math.PI / 180; if (!h || A.distM(p, h) * Math.abs(Math.sin(a)) > 62) wrong += 1; }
      }
    }
    sum[kind][0] += when.length; sum[kind][1] += len / v / 60;
    for (const s of when) { const c = when.filter((q) => q >= s && q < s + 300).length; if (c > worst[0]) worst = [c, `${kind} ${from.lat.toFixed(4)} ${from.lon.toFixed(4)}`]; }
  }
  for (const k of ['past', 'shore']) console.log(`     ${k === 'past' ? 'past rocks' : 'along the stony shore'}: ${(sum[k][1] / Math.max(1, sum[k][0])).toFixed(1)} min between warnings, of rocks ${(sum[k][1] / Math.max(1, sum[k][2])).toFixed(1)} min (${Math.round(sum[k][1])} min on the way)`);
  check(!wrong, `…a rock is named only when it lies within 60 m of the course: otherwise ${wrong}`);
  check(sum.past[1] / sum.past[0] >= 1.5 && worst[0] <= 15, `…the most warnings in five minutes ${worst[0]} (${worst[1]})`);
}
console.log(`     warnings on the trips: ${(warned / km * 10).toFixed(1)} for 10 km`);
console.log(bad ? `FAILED: ${bad}` : 'ALL RIGHT'); process.exit(bad ? 1 : 0);

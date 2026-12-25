'use strict';
/* Search: places, launches, fish, own points and tracks — and coordinates in any usual writing. Words are looked for
   one by one («слип новая ладога»), a letter may be wrong («кабона»), «слип» and «спуск» are the same thing, and the
   nearest comes first (testers, 24.12.2026: a launch 963 m away was the twentieth in the list, 70 km ones above it). */

/* ---------- coordinates ---------- */
// «60.105, 32.316», «60,105 32,316», «N 60°06.300′ E 32°18.960′», «60°06'18" с.ш. 32°18'57" в.д.», «N60 06.870 E032 18.335»,
// a link of Yandex or Google maps, «geo:60.1,32.3». → { lat, lon } or null.
function parseCoords(text) {
  let s = String(text || '').trim();
  if (/^(https?:|geo:|yandexnavi:)/i.test(s) || /@-?\d+\.\d+,/.test(s)) {
    try { s = decodeURIComponent(s); } catch { /* as it is */ }
    // The pin first, the middle of the map («ll=», «@») only without one: it was up to 15 km off (26.12.2026).
    const pin = s.match(/!3d(-?\d+\.\d+)!4d(-?\d+\.\d+)/); // Google, a place
    if (pin) return coordPair(+pin[1], +pin[2], true);
    const apple = s.match(/apple\.com.*?[?&](?:coordinate|ll|q|daddr)=(-?\d+\.\d+),(-?\d+\.\d+)/i) || s.match(/[?&]mlat=(-?\d+\.\d+)&mlon=(-?\d+\.\d+)/i); // latitude first
    if (apple) return coordPair(+apple[1], +apple[2], true);
    const gis = s.match(/2gis\.[a-z]+\/.*?\/(-?\d+\.\d+),(-?\d+\.\d+)/i); // longitude first
    if (gis) return coordPair(+gis[2], +gis[1], true);
    const ll = s.match(/[?&](?:whatshere\[point\]|pt)=(-?\d+\.\d+),(-?\d+\.\d+)/) || (!/[?&](?:text|q|query|destination)=\s*-?\d+\.\d+/.test(s) && s.match(/[?&]ll=(-?\d+\.\d+),(-?\d+\.\d+)/)); // Yandex: longitude first
    if (ll) return coordPair(+ll[2], +ll[1], true);
    const typed = /yandex/i.test(s) && s.match(/[?&]text=\s*(-?\d+\.\d+)[,\s+]+(-?\d+\.\d+)/); // …but in its search the latitude is
    if (typed) return coordPair(+typed[1], +typed[2], false);
    const g = s.match(/(?:@|geo:|[?&](?:q|query|destination|pin)=|#(?:pt=)?(?:[\d.]+\/)?)(-?\d+\.\d+)[,/](-?\d+\.\d+)/);
    return g ? coordPair(+g[1], +g[2], true) : null;
  }
  // Our own «Скопировать»: «N 60°07.446′ E 32°14.254′ (60.12410, 32.23756), примерно, ±40 м».
  const own = s.match(/^N\s*\d+°[^(]*\((-?\d+\.\d+),\s*(-?\d+\.\d+)\)/i) || s.match(/N\s*\d+°[\d.]+′\s*E\s*\d+°[\d.]+′\s*\((-?\d+\.\d+),\s*(-?\d+\.\d+)\)/i);
  if (own) return coordPair(+own[1], +own[2], true);
  s = s.toLowerCase().replace(/[−–—]/g, ' ').replace(/ё/g, 'е')
    .replace(/(широта|шир\.?|lat(itude)?)\s*[:=]?/g, ' n ').replace(/(долгота|долг\.?|lon(gitude|g)?)\s*[:=]?/g, ' e ')
    .replace(/с\.?\s*ш\.?/g, ' n ').replace(/в\.?\s*д\.?/g, ' e ')
    .replace(/(^|[^а-я])с(?=[\s\d])/g, '$1 n ').replace(/(^|[^а-я])в(?=[\s\d])/g, '$1 e ');
  // Nothing but figures, signs of degrees and the letters of the sides of the world.
  if (/[^\d\s.,;:°º˚'"`´′″’‘“”ne()/+]/.test(s)) return null;
  const sides = (s.match(/[ne]/g) || []).join('');
  if (!['', 'ne', 'en'].includes(sides)) return null;
  s = s.replace(/[ne()/+]/g, ' ').trim();
  // The comma is a decimal one if there is no point: «60,105 32,316», «60°06,3′ 32°18,9′».
  if (!s.includes('.')) s = s.replace(/(\d),(?=\d)/g, '$1.');
  const nums = (s.match(/\d+(?:\.\d+)?/g) || []);
  const v = nums.map(Number), whole = (i) => !nums[i].includes('.');
  let a, b;
  if (nums.length === 2 && !whole(0) && !whole(1)) [a, b] = v;
  else if (nums.length === 4 && whole(0) && whole(2) && v[1] < 60 && v[3] < 60) { a = v[0] + v[1] / 60; b = v[2] + v[3] / 60; }
  else if (nums.length === 6 && [0, 1, 3, 4].every(whole) && [1, 2, 4, 5].every((i) => v[i] < 60)) { a = v[0] + v[1] / 60 + v[2] / 3600; b = v[3] + v[4] / 60 + v[5] / 3600; }
  else return null;
  return sides === 'en' ? coordPair(b, a, true) : coordPair(a, b, sides === 'ne');
}
// The order is not given: the lake is at 60° N, 32° E, so the figures say it themselves.
function coordPair(lat, lon, sure) {
  const here = (la, lo) => la > 57 && la < 64 && lo > 26 && lo < 38;
  if (!sure && !here(lat, lon) && here(lon, lat)) [lat, lon] = [lon, lat];
  return Math.abs(lat) <= 85 && Math.abs(lon) <= 180 ? { lat, lon } : null;
}

/* ---------- words ---------- */
const plain = (s) => String(s || '').toLowerCase().replace(/ё/g, 'е').replace(/[«»"'’.,;:()[\]/\\–—·-]+/g, ' ').replace(/\s+/g, ' ').trim();
const LAUNCH_WORD = /^(слип|спуск)/;
// One letter wrong, missing or extra — in words of five letters and more.
function near1(a, b) {
  if (Math.abs(a.length - b.length) > 1) return false;
  let i = 0, j = 0, bad = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) { i += 1; j += 1; continue; }
    bad += 1;
    if (bad > 1) return false;
    if (a.length > b.length) i += 1; else if (a.length < b.length) j += 1; else { i += 1; j += 1; }
  }
  return bad + (a.length - i) + (b.length - j) <= 1;
}
// 0 — a word begins with it, 1 — it is inside a word, 2 — with one letter wrong, null — not there.
function wordHit(t, text) {
  if (` ${text}`.includes(` ${t}`)) return 0;
  if (t.length > 2 && text.includes(t)) return 1;
  if (t.length < 5) return null;
  return text.split(' ').some((w) => near1(t, w) || (w.length > t.length && near1(t, w.slice(0, t.length)))) ? 2 : null;
}
// The worst of the words; one found only in the small text counts as 3 and more.
function textHit(words, name, more) {
  let worst = 0;
  for (const t of words) {
    const n = wordHit(t, name), m = n === 0 || !more ? null : wordHit(t, more);
    const s = Math.min(n ?? 9, m == null ? 9 : m + 3);
    if (s === 9) return null;
    worst = Math.max(worst, s);
  }
  return worst;
}
// «Слип (спуск лодок)», «Причал»: which one — by the place it is at.
const BARE_LAUNCH = /^(причал|пристань|пирс|слип|слипы|спуск|лодочная станция|лодочная переправа|лодочный гараж)\b/i;
function launchName(m) {
  const t = state.R[m.r[0]].title || 'Спуск на воду';
  const at = placeName(m);
  return BARE_LAUNCH.test(t) && !plain(t).includes(plain(at)) ? `${t.replace(/\s*\(спуск лодок\)/i, '')} · ${at}` : t;
}

function searchPlaces(q) {
  const c = parseCoords(q);
  if (c) {
    const far = distM(c, { lat: 60.3, lon: 32.1 }) > 150000;
    return [{ type: 'coord', i: `${c.lat.toFixed(6)},${c.lon.toFixed(6)}`, name: fmtDM(c.lat, c.lon), icon: 'location-on',
      note: far ? 'далеко от Ладоги — проверьте числа' : `показать, сохранить или вести · ${fmtDec(c.lat, c.lon)}` }];
  }
  let words = plain(q).split(' ').filter(Boolean).map((w) => (/^(бензин|азс|топливо|горючее)/.test(w) ? 'заправка' : w));
  if (words.join('').length < 2) return [];
  const me = geo.me, mid = map.getCenter(), from = me || { lat: mid.lat, lon: mid.lng };
  const out = [];
  const add = (hit, row, p) => {
    if (hit == null) return;
    const d = p ? distM(from, p) : 0;
    out.push({ ...row, hit, d, note: `${row.note}${p && me ? ` · ${fmtDist(d)} от вас` : ''}` });
  };
  const slip = words.some((w) => LAUNCH_WORD.test(w));
  if (slip) { // «слип», «спуск», «спуск на воду кобона»
    words = words.filter((w) => !LAUNCH_WORD.test(w) && !['на', 'воду', 'лодки', 'лодок', 'для', 'в', 'у'].includes(w));
    state.M.forEach((m, idx) => {
      if (m.kind !== 'launch') return;
      const r = state.R[m.r[0]], name = launchName(m);
      const hit = textHit(words, plain(`${name} ${placeName(m)}`), plain(r.comment));
      const pier = /^(причал|пристань|пирс|лодочная переправа)/i.test(r.title || '') && !/слип|спуск/i.test(r.comment || '');
      add(hit == null ? null : (hit > 2 ? 3 : 0) + (pier ? 1 : 0), { type: 'marker', i: idx, name, note: 'спуск на воду', icon: 'anchor' }, m);
    });
  }
  const all = plain(q).split(' ').filter(Boolean).map((w) => (/^(бензин|азс|топливо|горючее)/.test(w) ? 'заправка' : w));
  // The names of fish are short: «щюка», «лещь», «судка» are a letter off too.
  const fishTypo = (name) => all.length === 1 && [4, 5].includes(all[0].length) && plain(name).split(' ').some((w) => w.length >= 4 && (near1(all[0], w) || (w.length === all[0].length && [...w].sort().join('') === [...all[0]].sort().join('')))) ? 2 : null;
  (typeof speciesList === 'function' ? speciesList() : []).forEach((s) => {
    const hit = textHit(all, plain(s.name_ru)) ?? fishTypo(s.name_ru);
    if (hit != null) out.push({ type: 'fish', i: s.name_ru, name: s.name_ru, note: 'когда, где и на что ловить', icon: 'set-meal', hit: hit - 1, d: 0 });
  });
  // A fish that is caught here but has no page of its own (карась, линь, краснопёрка): its catches on the map.
  const inGuide = new Set((typeof speciesList === 'function' ? speciesList() : []).map((s) => plain(s.name_ru).split(' ')[0]));
  const caught = {};
  state.R.forEach((r) => (r.fish || []).forEach((f) => { caught[f] = (caught[f] || 0) + 1; }));
  Object.keys(caught).forEach((f) => {
    if (inGuide.has(plain(f).split(' ')[0])) return;
    const hit = textHit(all, plain(f)) ?? fishTypo(f);
    if (hit != null) out.push({ type: 'catch', i: f, name: f, note: `${caught[f]} ${plural(caught[f], 'улов', 'улова', 'уловов')} — показать на карте`, icon: 'set-meal', hit: hit - 1, d: 0 });
  });
  if (textHit(all, 'что умеет программа справка помощь инструкция') != null && all.join('').length > 4) out.push({ type: 'about', i: 0, name: 'Что умеет программа', note: 'все возможности', icon: 'star', hit: -1, d: 0 });
  (state.ctx.season_zones || []).forEach((z, i) => add(textHit(all, plain(z.name)), { type: 'zone', i, name: z.name, note: 'район', icon: 'location-on' }, zoneCenter(z)));
  PLACES.forEach((p, i) => add(textHit(all, plain(p[0])), { type: 'place', i, name: p[0], note: 'место', icon: 'map' }, { lat: p[1], lon: p[2] }));
  EXTRA_PLACES.forEach((p, i) => add(textHit(all, plain(p[0])), { type: 'place', i: PLACES.length + i, name: p[0], note: 'место', icon: 'map' }, { lat: p[1], lon: p[2] }));
  state.mine.forEach((p) => add(textHit(all, plain(p.name), plain(p.note)), { type: 'mine', i: p.id, name: p.name, note: 'моя точка', icon: 'bookmark' }, p));
  trk.list.forEach((tr) => add(textHit(all, plain(tr.name)), { type: 'track', i: tr.id, name: tr.name, note: `трек · ${fmtDay(tr.start)}`, icon: 'route' }));
  const seen = new Set(out.filter((x) => x.type === 'marker').map((x) => x.i));
  state.M.forEach((m, idx) => {
    if (CATCH_KINDS.has(m.kind) || seen.has(idx)) return;
    const r = state.R[m.r[0]], name = m.kind === 'launch' ? launchName(m) : r.title || KINDS[m.kind].short;
    add(textHit(all, plain(`${name} ${m.kind === 'launch' ? placeName(m) : ''}`), plain(r.comment)),
      { type: 'marker', i: idx, name, note: KINDS[m.kind].short.toLowerCase(), icon: m.kind === 'launch' ? 'anchor' : m.kind === 'hazard' ? 'warning' : 'location-on' }, m);
  });
  // Named places with the word at the beginning first, then by distance.
  const order = { about: 0, fish: 0, catch: 0, zone: 1, place: 1, mine: 1, track: 1, marker: 2 };
  const rank = (x) => (slip && x.type === 'marker' ? x.hit : x.hit * 3 + order[x.type] + (plain(x.name).length > 24 ? 0.5 : 0)); // «птинов»: the island before the shoal named after it
  return out.sort((a, b) => rank(a) - rank(b) || a.d - b.d).slice(0, 40);
}
// A fish: its card in «Клёв → Рыба».
function openFishPage(name) {
  closeTop();
  setTimeout(() => {
    showPage('guide', 'fish');
    setTimeout(() => {
      const el = [...document.querySelectorAll('#pageBody [data-species]')].find((x) => x.dataset.species === name);
      if (el) { const d = el.matches('details') ? el : el.querySelector('details'); if (d) d.open = true; el.scrollIntoView({ block: 'start' }); }
    }, 60);
  }, 60);
}

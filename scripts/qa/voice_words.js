// Everything «Ладога» says is put together of the recorded pieces: node scripts/qa/voice_words.js [folder with what was heard in the
// checks (LADOGA_SAID, quiet.py)] [--file the pack]
//   1 the file is whole, and every piece taken from the code and the data is in it (a phrase was mended, the voice was not — seen here);
//   2 every phrase with every distance, depth, side, angle, minute and name; 3 a word nobody recorded is refused, not swallowed.
const fs = require('fs'), path = require('path'), R = path.join(__dirname, '../..'), V = require('../../site/voice.js'), { list, F, src, ctx, hazards } = require('../voice/phrases.js');
const args = process.argv.slice(2), at = args.indexOf('--file'), file = at >= 0 ? args.splice(at, 2)[1] : path.join(R, 'site', /VOICE_PACK = '([^']+)'/.exec(src.geo)[1]);
let bad = 0; const ok = (c, m) => { console.log((c ? '  ok    ' : '  WRONG ') + m); if (!c) bad += 1; };
const b = fs.readFileSync(file), n = b.readUInt32LE(0), head = JSON.parse(b.subarray(4, 4 + n)), idx = head.idx;
ok(head.clips.every(([a, l]) => l > 200 && 4 + n + a + l <= b.length) && 4 + n + head.clips.reduce((s, c) => s + c[1], 0) === b.length, `the file is whole: ${head.clips.length} pieces, ${(b.length / 1e6).toFixed(1)} MB`);
const lost = list.filter((p) => !idx[p.k] || idx[p.k][p.v] == null);
ok(!lost.length, `all ${list.length} pieces of the code are recorded${lost.length ? `: no «${lost.slice(0, 6).map((p) => p.t).join('», «')}»` : ''}`);
const seen = new Set(), miss = new Set(); let words = 0, pieces = 0, most = [0, ''];
const say = (t) => { if (!t || seen.has(t)) return; seen.add(t); const p = V.plan(t, idx); if (!p) { miss.add(t); return; } pieces += p.length; if (p.length > most[0]) most = [p.length, t]; words += V.sentences(t).reduce((s, x) => s + x.w.length, 0); };
const { sayDist, sayDepth, sayWhere, turnWords, fmtDur } = F, both = ['правее', 'левее'], rumbs = ['северу', 'северо-востоку', 'востоку', 'юго-востоку', 'югу', 'юго-западу', 'западу', 'северо-западу'];
const wheres = [0, 40, -40, 90, -90, 170].map(sayWhere), depths = Array.from({ length: 60 }, (_, i) => sayDepth(i / 6));
for (let m = 0; m < 260000; m += m < 1200 ? 5 : m < 12000 ? 50 : 700) {
  const d = sayDist(m);
  for (const t of [`Ведём к точке. ${d}`, `Ведём к машине. ${d}`, `Трек пройден. Дальше к машине ${d} по прямой`, `Трек пройден. Дальше к точке ${d} по прямой`, `Сносит с точки: ${d}`, `Ушли с точки на ${d}`,
    `Ведём по треку. До конца ${d}`, `Ведём назад по треку. До начала ${d}. Часть пути не записана`, `Внимание: дальше ${d} трек не записан. Смотрите по карте`, `До точки ${d}`, `До человека ${d}`,
    `Мель! ${d}`, `Осторожно, мель ${d}. До человека ${d}, прямо по курсу`, `Осторожно, мель ${d}. Человек рядом. Сбавьте ход, винт на нейтраль`, `Внимание! Впереди опасное место, глубина ${depths[m % 60]}, ${d}`,
    `Внимание! GPS показывает другое место, ${d} отсюда. Похоже на помехи. Держусь прежнего места`, `Курс верный. Примерно ${d}`, `Идёте верно. Примерно ${d}`, `Возьмите правее, по компасу. Примерно ${d}`, `Развернитесь: по компасу точка сзади. Примерно ${d}`,
    `По прямой через ${d} мель или берег. Держитесь фарватера: жёлтая линия на карте`, `По прямой через ${d} мель или берег. Обходите по карте`, `Место сдвинулось на ${d}. Это вы перешли? Если вы стояли, лёд движется`,
    `Сторож не видел места ${1 + (m % 900)} мин. За это время оно сдвинулось на ${d}. Это вы перешли? Если вы стояли, лёд движется`, `Программа была закрыта ${1 + (m % 900)} мин. За это время место сдвинулось на ${d}. Это вы перешли? Если вы стояли, лёд движется`]) say(t);
  for (const w of wheres) { say(`До точки ${d}, ${w}`); say(`До человека ${d}, ${w}`); }
  for (const s of both) { say(`Вы ${s} трека на ${d}. Возьмите ${both[1 - both.indexOf(s)]}`); say(`Мель! ${d}. След ${s}, ${d}`); say(`Внимание! Впереди мелко: ${depths[m % 60]}, через ${d}. След ${s}, ${d}`); }
  for (const a of [90, -90, 120, -120, 170, -170]) say(`Через ${d} ${turnWords(a)}`);
  for (const x of rumbs) for (const t of [`Внимание! Место сдвинулось на ${d} к ${x}, но GPS сейчас неточный. Сверьтесь с берегом: движется ли лёд`, `Внимание! Место сдвинулось на ${d} к ${x}, но GPS сейчас неточный. Сверьтесь с берегом: держит ли якорь`,
    `Внимание! Похоже, лёд движется. Место сдвинулось на ${d} к ${x}. Если вы на льду, звоните 112`, `Внимание! Похоже, лёд движется. Место сдвинулось на ${d} к ${x}. Если вы на льду, звоните 112. Если на якоре, он не держит`, `Внимание! Вас сносит: ${d} к ${x}. Проверьте якорь`]) say(t);
}
for (const x of depths) { say(`Под лодкой мелко: ${x}`); for (let d = 30; d <= 1500; d += 10) say(`Внимание! Впереди мелко: ${x}, через ${sayDist(d)}`); }
for (const h of hazards) for (const d of [30, 150, 400, 900, 1700]) { say(`Внимание! Впереди ${h}, ${sayDist(d)}`); say(`Внимание! Впереди ${h}, глубина ${depths[d % 60]}, ${sayDist(d)}`); }
for (const a of [90, -90, 120, -120, 170, -170]) { const w = turnWords(a); say(w[0].toUpperCase() + w.slice(1)); }
for (let a = 0; a <= 180; a += 10) for (const s of both) say(`Поверните ${s} на ${a} градусов`);
for (let m = 1; m < 1500; m += 1) say(`Телефон был заблокирован ${fmtDur(m * 60000)}: сторож в это время не следил. Сверьтесь с берегом`);
for (const z of ctx.ice_zones) say(`Осторожно, опасный лёд. ${z.name}: ${Object.keys(z.causes || {}).map((k) => F.ICE_CAUSE[k]).filter(Boolean).join(', ')}`);
for (const a of ctx.regulations.prohibited_areas) { if (/^\[Промысел\]|справочно/i.test(`${a.name} ${a.applies_to}`)) continue; say(a.limited ? a.short : `Здесь ловить нельзя. ${(a.short || a.name).replace(/\s*\([^)]*\)/g, '')}`); }
// The phrases without anything put in: as they stand in say('…').
for (const s of Object.values(src)) for (const m of s.matchAll(/(?<!function )\bsay\('((?:[^'\\]|\\.)+)'/g)) say(m[1]);
for (const m of /function lostWords\(\) \{[\s\S]*?\n\}/.exec(src.nogps)[0].matchAll(/return '([^']+)'/g)) say(m[1]);
for (const m of Object.values(src).join('\n').matchAll(/\bown(?: =|:) '([^']+)'/g)) say(m[1]);
const list6 = (s) => [...s].slice(0, 6).join(' | ');
ok(seen.size > 20000 && !miss.size, `${seen.size} different phrases, not put together: ${miss.size}${miss.size ? `: ${list6(miss)}` : ''}`);
if (args[0]) {
  miss.clear(); const all = new Set();
  for (const f of fs.readdirSync(args[0])) for (const l of fs.readFileSync(path.join(args[0], f), 'utf8').split('\n')) if (l.trim()) all.add(l.trim());
  let phone = 0; for (const l of all) { const own = JSON.parse(l); if (!own.some((t) => V.plan(t, idx))) miss.add(own[0]); else if (!V.plan(own[0], idx)) phone += 1; }
  ok(all.size > 0 && !miss.size, `heard in the checks: ${all.size}, not put together: ${miss.size}${miss.size ? `: ${list6(miss)}` : ''}; said in common words: ${phone}`);
}
ok(V.plan('Внимание! Впереди Баобаб, 200 метров', idx) === null, 'a word nobody recorded: refused, not swallowed');
console.log(`${(words / pieces).toFixed(1)} words in a piece on the average; the most pieces — ${most[0]}: ${most[1]}`); console.log(bad ? `${bad} WRONG` : 'ALL RIGHT'); process.exit(bad ? 1 : 0);

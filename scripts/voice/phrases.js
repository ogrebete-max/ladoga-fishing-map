// Everything «Ладога» says aloud, straight from its code and data: node scripts/voice/phrases.js → JSON [{k, t, v}]
// (k — the words, t — what to read, v — e: the end of a sentence, m: its beginning or middle). The method is of «Ау» (scripts/golos).
// The words written in say(…) are taken by themselves; what is put into them (distances, depths, turns, minutes) — by the
// program's own functions; the names of dangers, bans and ice places — from site/data. --stat prints the counts only.
const fs = require('fs'), path = require('path'), R = path.join(__dirname, '../..'), V = require('../../site/voice.js');
const src = Object.fromEntries(['app', 'content', 'geo', 'guard', 'ice', 'nogps', 'tracks', 'way', 'ui', 'simple', 'retrace', 'search'].map((f) => [f, fs.readFileSync(path.join(R, 'site', `${f}.js`), 'utf8').replace(/\r\n/g, '\n')]));
const ctx = JSON.parse(fs.readFileSync(path.join(R, 'site/data/context.json'), 'utf8')), pts = JSON.parse(fs.readFileSync(path.join(R, 'site/data/points.json'), 'utf8'));
// The functions of the program that put a number into words: taken from its text, so that the two never differ.
const body = (f, name) => { const m = new RegExp(`(?:^|\\n)(function ${name}\\([\\s\\S]*?\\n\\}|const ${name} = [^\\n]*\\{\\n[\\s\\S]*?\\n\\};|const ${name} = [^\\n]*;)`).exec(src[f]); if (!m) throw new Error(`no ${name} in ${f}.js`); return m[1]; };
const F = new Function(`${body('app', 'plural')}\n${body('app', 'fmtDur')}\n${['sayDist', 'sayDepth', 'sayWhere', 'turnWords'].map((n) => body('geo', n)).join('\n')}\n${body('app', 'ICE_CAUSE')}\nreturn { plural, fmtDur, sayDist, sayDepth, sayWhere, turnWords, ICE_CAUSE };`)();

/* ---------- the words written in the code ---------- */
// From the place i: strings, the pieces of templates between ${}, and the names of variables — up to the end of the call.
function literals(s, i, stop) {
  const out = [], ids = []; let depth = 0;
  for (; i < s.length; i += 1) {
    const c = s[i];
    if (c === "'" || c === '"') { let j = i + 1, t = ''; while (s[j] !== c) { if (s[j] === '\\') j += 1; t += s[j]; j += 1; } out.push([t]); i = j; } else if (c === '`') {
      const parts = ['']; let j = i + 1;
      while (s[j] !== '`') { if (s[j] === '\\') { parts[parts.length - 1] += s[j + 1]; j += 2; continue; } if (s[j] === '$' && s[j + 1] === '{') { const r = literals(s, j + 2, '}'); out.push(...r.out); ids.push(...r.ids); j = r.i + 1; parts.push(''); continue; } parts[parts.length - 1] += s[j]; j += 1; }
      out.push(parts); i = j;
    } else if (/[A-Za-z_]/.test(c) && !/[\w.$]/.test(s[i - 1] || '')) { const w = /^\w+/.exec(s.slice(i))[0]; ids.push(w); i += w.length - 1; } else if ('([{'.includes(c)) depth += 1; else if (')]}'.includes(c)) { if (!depth) break; depth -= 1; } else if (c === ';' && !depth && !stop) break;
  }
  return { out, ids, i };
}
const segs = []; // [the text, what follows: '' — the end, '$' — something put in]
const take = (parts) => parts.forEach((t, i) => { if (/[А-Яа-яЁё]/.test(t)) segs.push([t, i < parts.length - 1 ? '$' : '']); });
// the words of the call and, two steps deep, the values of the variables it is made of (the nearest ones above)
const SKIP = new Set(['me', 'd', 'w', 's', 'o', 'p', 'r', 'm', 'h', 'nav', 'geo', 'state', 'lost', 'true', 'false', 'force', 'test', 'own', 'Math', 'plural', 'now', 'dist', 'title', 'name', 'words']);
function spoken(s, i, deep = 0) {
  const r = literals(s, i, deep ? '' : ')'); r.out.forEach(take);
  if (deep > 2) return;
  for (const w of new Set(r.ids)) {
    if (SKIP.has(w)) continue;
    const from = Math.max(0, i - 1500), all = [...s.slice(from, i).matchAll(new RegExp(`\\bconst ${w} = |, ${w} = (?!=)`, 'g'))];
    if (all.length) { const a = all.pop(); spoken(s, from + a.index + a[0].length, deep + 1); }
  }
}
for (const s of Object.values(src)) for (const m of s.matchAll(/(?<!function )\b(?:say|guardAsk)\(/g)) spoken(s, m.index + m[0].length);
for (const m of body('nogps', 'lostWords').matchAll(/return /g)) spoken(body('nogps', 'lostWords'), m.index + m[0].length, 1);
for (const s of Object.values(src)) for (const m of s.matchAll(/(?<![\w.])(?:say|own): (?=['`])/g)) spoken(s, m.index + m[0].length); // places(): the words are kept for later
{ const f = body('geo', 'trackSay'); spoken(f, f.indexOf('=>') + 2, 1); }

/* ---------- what is put into them ---------- */
const uniq = (a) => [...new Set(a)], range = (a, b, step = 1) => { const o = []; for (let x = a; x <= b; x += step) o.push(x); return o; };
const D = (a, b) => uniq(range(a, b, b > 1000 ? 100 : 10).map(F.sayDist)); // distances from a to b metres
const both = (t) => { segs.push([t, ''], [t, '$']); }, end = (t) => segs.push([t, '']), mid = (t) => segs.push([t, '$']);
const near = D(10, 1000), kms = D(1000, 9900), far = range(10, 60).map((k) => F.sayDist(k * 1000));
const depths = uniq([0.1, ...range(1, 20).map((x) => x / 2)].map(F.sayDepth)), sides = ['правее', 'левее'];
const turns = uniq([90, -90, 120, -120, 170, -170].map(F.turnWords)), rumbs = ['северу', 'северо-востоку', 'востоку', 'юго-востоку', 'югу', 'юго-западу', 'западу', 'северо-западу'];
[...near, ...kms, ...far, ...depths].forEach(both);
for (const x of uniq([0, 40, -40, 90, -90, 170].map(F.sayWhere))) end(x);
for (const x of [...near, ...kms, ...far.slice(0, 31)]) mid(`До точки ${x}`);
near.forEach((x) => { end(`До точки ${x}`); both(`До человека ${x}`); end(`Ушли с точки на ${x}`); end(`Примерно ${x}`); });
D(1000, 3000).forEach((x) => mid(`До человека ${x}`));
D(10, 1500).forEach((x) => end(`через ${x}`));
D(20, 3000).forEach((x) => mid(`По прямой через ${x}`));
D(20, 1000).forEach((x) => { for (const z of sides) end(`Вы ${z} трека на ${x}`); both(`Место сдвинулось на ${x}`); end(`дальше ${x} трек не записан`); });
D(20, 500).forEach((x) => { for (const z of sides) end(`След ${z}, ${x}`); });
D(20, 600).forEach((x) => { for (const z of turns) end(`Через ${x} ${z}`); });
D(20, 150).forEach((x) => end(`Осторожно, мель ${x}`));
for (const z of turns) { end(z[0].toUpperCase() + z.slice(1)); end(z); }
for (const a of range(10, 180, 10)) for (const z of sides) end(`Поверните ${z} на ${a} градусов`);
for (const x of rumbs) both(`к ${x}`);
for (const z of sides) { end(`Возьмите ${z}`); end(`Возьмите ${z}, по компасу`); }
for (const x of depths.slice(0, 11)) mid(`глубина ${x}`);
for (const n of range(1, 59)) both(F.fmtDur(n * 60000));
for (const n of range(1, 24)) mid(`${n} ч`);
['отсюда', 'по прямой', 'к машине', 'к точке', 'Ведём к точке', 'Дальше к машине', 'Дальше к точке'].forEach(both);

/* ---------- the names from the data ---------- */
// as in hazards() and navVoice() of geo.js; what is not here is said in common words (say(…, { own }) there)
const rep = (m) => pts.reports[Array.isArray(m.r) ? m.r[0] : m.r];
const hazards = []; // the names the program can say: its own check of a new voice takes them from here too
hazards.push('подводный камень'); mid('Впереди подводный камень'); // marked on the chart without a depth (rocks of depth_dangers.json)
for (const m of pts.markers) {
  if (m.kind !== 'hazard' && m.kind !== 'structure') continue;
  const r = rep(m), least = parseFloat(String(r.depth || '').replace(',', '.'));
  if (r.kind === 'structure' && (!/банк|мел|риф|кос[аы]|камн|луд|отмел|гряд/i.test(`${r.title} ${r.comment}`) || !(least <= 3))) continue;
  if (r.kind === 'hazard' && least > 3) continue;
  hazards.push(String(r.title || '').replace(/\s*\(.*?\)\s*/g, ' ').trim()); mid(`Впереди ${hazards[hazards.length - 1]}`);
}
const TRADE = new Function(`${body('app', 'TRADE_AREA')} return TRADE_AREA;`)(); // the bans of the net fishermen are not told
for (const a of ctx.regulations.prohibited_areas) if (!TRADE.test(`${a.name} ${a.applies_to}`)) end((a.short || a.name).replace(/\s*\([^)]*\)/g, ''));
for (const z of ctx.ice_zones) end(`${z.name}: ${Object.keys(z.causes || {}).map((k) => F.ICE_CAUSE[k]).filter(Boolean).join(', ')}`);

/* ---------- single words, for what nobody foresaw ---------- */
[...range(0, 19), ...range(20, 90, 10), ...range(100, 900, 100)].forEach((n) => mid(V.numWords(n)[0]));
for (const n of range(21, 99)) if (n % 10) mid(V.numWords(n).join(' '));
['одна', 'две', 'тысяча', 'тысячи', 'тысяч'].forEach(mid);
for (const x of ['метр', 'метра', 'метров', 'километр', 'километра', 'километров', 'минуту', 'минуты', 'минут', 'час', 'часа', 'часов', 'градусов', 'градуса', 'градус']) both(x);

/* ---------- how it is read ---------- */
// «у Осиновца»: the two vowels run together, «у» is not heard (the owner, 27.12.2026), with a pause and a stress too.
const GEN = ['', 'одного', 'двух', 'трёх', 'четырёх', 'пяти', 'шести', 'семи', 'восьми', 'девяти', 'десяти'];
const ORD = ['', 'перв', 'втор', 'треть', 'четвёрт', 'пят', 'шест', 'седьм', 'восьм', 'девят', 'десят', 'одиннадцат', 'двенадцат', 'тринадцат', 'четырнадцат', 'пятнадцат', 'шестнадцат', 'семнадцат', 'восемнадцат', 'девятнадцат'];
const ord = (n, e) => (n === 20 ? `двадцат${e}` : n === 30 ? `тридцат${e}` : n > 30 ? `тридцать ${ORD[n - 30]}${e}` : n > 20 ? `двадцать ${ORD[n - 20]}${e}` : `${ORD[n]}${e}`);
const MON = '(?=\\s(?:января|февраля|марта|апреля|мая|июня|июля|августа|сентября|октября|ноября|декабря))';
const aloud = (s) => s.replace(/джи-пи-эс/g, 'джипиэс').replace(/Леднево/g, 'Леднёво').replace(/мереж(?![а-яё])/g, 'мерёж').replace(/ближе 1 километр(?!а)/g, 'ближе одного километра').replace(/(^|\s)(от|до) (\d+)(?=\s)/g, (all, a, b, n) => (GEN[+n] ? `${a}${b} ${GEN[+n]}` : all))
  .replace(/^Вы (правее|левее) трека/, 'Вы — $1 трека').replace(/^Осторожно, мель /, 'Осторожно: мель, ').replace(/трек не записан/, 'трек — не записан').replace(/провалы под лёд/, 'провалы — под лёд').replace(/ у Осиновца/, ' возле Осиновца').replace(/^Под лодкой мелко/, 'Под лодкой — мелко').replace(/^Впереди Мель /, 'Впереди — мель, ')
  .replace(new RegExp(`(^|\\s)с (\\d+)${MON}`, 'g'), (_, a, n) => `${a}с ${ord(+n, 'ого')}`).replace(new RegExp(`(^|\\s)по (\\d+)${MON}`, 'g'), (_, a, n) => `${a}по ${ord(+n, 'ое')}`);
// read otherwise than written, where the signs make a question or a patter of it (found by ear and by --check)
const READ = { 'трещины под снегом, лёд от 1 до полтора сантиметров': 'трещины под снегом, лёд от одного до полутора сантиметров' };
const CALM = new Set(['Мель']); // no «!»: with it «мель» is heard as «миль»
const FLAT = new Set(['Вас сносит']); // no comma at the end: with it the piece sounds like a question
const seen = new Map();
for (const [t, after] of segs) {
  const text = V.plain(t), all = [...text.matchAll(/([^.!?;:]+)([.!?;:]*)/g)];
  all.forEach((m, i) => {
    const s = V.sentences(m[1])[0]; if (!s) return;
    const cut = i === all.length - 1 && !m[2] && after === '$', k = s.w.join(' '), v = cut || m[2][0] === ':' ? 'm' : 'e';
    const say = m[1].replace(/[«»"„“]/g, '').replace(/\s+[—–/]\s+|,\s+[—–]\s+/g, ', ').replace(/^[\s,—–-]+|[\s,—–-]+$/g, '');
    if (!k || k === 'мин') return; // « мин.» after a number: the number brings its word itself
    if (/[A-Za-z]/.test(k)) throw new Error(`Latin letters, nobody can read them: ${say}`);
    const words = aloud(READ[say] || say).replace(/\d+/g, (n, at, all2) => V.numWords(+n, all2.slice(at + n.length).trim().toLowerCase()).join(' ')).replace(/одна минуту/g, 'одну минуту').replace(/\s+/g, ' ');
    if (!seen.has(`${k}|${v}`)) seen.set(`${k}|${v}`, { k, t: words + (v === 'm' ? (FLAT.has(say) ? '' : ',') : m[2][0] === '?' ? '?' : m[2][0] === '!' && !CALM.has(say) ? '!' : '.'), v });
  });
}
const out = [...seen.values()];
module.exports = { list: out, F, src, ctx, hazards };
if (require.main === module) { if (process.argv.includes('--stat')) console.log(out.length, 'pieces,', out.reduce((a, p) => a + p.t.length, 0), 'letters'); else console.log(JSON.stringify(out)); }

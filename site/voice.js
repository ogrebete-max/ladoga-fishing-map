// The recorded voice of «Ладога» (the owner, 26.12.2026: the voice of «Ау», «эти же голоса добавим и Ладогу»). Taken from
// «Ау» (voice.js) and kept close to it, so that what is mended there is easy to bring here. Phrases recorded beforehand
// (scripts/voice) lie in one file, kept in the phone (the cache ladoga-speech), and play without a network. A phrase is put
// together of the longest pieces known. What cannot be put together, or a phone that gives no sound — the voice of the phone,
// never silence. The names of the person's own points are not read by this voice: say() in geo.js gives the words without them.
/* global self, module */
(function (root) {
  const ONES = ['ноль', 'один', 'два', 'три', 'четыре', 'пять', 'шесть', 'семь', 'восемь', 'девять', 'десять', 'одиннадцать', 'двенадцать', 'тринадцать', 'четырнадцать', 'пятнадцать', 'шестнадцать', 'семнадцать', 'восемнадцать', 'девятнадцать'];
  const TENS = ['', '', 'двадцать', 'тридцать', 'сорок', 'пятьдесят', 'шестьдесят', 'семьдесят', 'восемьдесят', 'девяносто'];
  const HUND = ['', 'сто', 'двести', 'триста', 'четыреста', 'пятьсот', 'шестьсот', 'семьсот', 'восемьсот', 'девятьсот'];
  const FEM = /^(минут|секунд|точк|тысяч|отметк)/;
  function numWords(n, next) {
    n = Math.round(n); if (n === 0) return ['ноль'];
    const out = [];
    if (n >= 1000) { const k = Math.floor(n / 1000); if (k < 1000) { out.push(...numWords(k, 'тысяч'), k % 10 === 1 && k % 100 !== 11 ? 'тысяча' : k % 10 >= 2 && k % 10 <= 4 && (k % 100 < 12 || k % 100 > 14) ? 'тысячи' : 'тысяч'); } n %= 1000; }
    if (n >= 100) { out.push(HUND[Math.floor(n / 100)]); n %= 100; }
    if (n >= 20) { out.push(TENS[Math.floor(n / 10)]); n %= 10; }
    if (n) out.push(FEM.test(next || '') && n < 3 ? ['', 'одна', 'две'][n] : ONES[n]);
    return out;
  }
  const plural = (n, a, b, c) => (n % 10 === 1 && n % 100 !== 11 ? a : n % 10 >= 2 && n % 10 <= 4 && (n % 100 < 12 || n % 100 > 14) ? b : c);
  const meters = (n) => `${n} ${plural(n, 'метр', 'метра', 'метров')}`, kms = (n) => `${n} ${plural(n, 'километр', 'километра', 'километров')}`;
  // the written forms → words: «1 ч 05 мин», «6–10 м», «№ 2», «о. Кареджи», «GPS»
  function plain(text) {
    return String(text).replace(/GPS/g, 'джи-пи-эс').replace(/№\s*/g, 'номер ').replace(/ к N от /g, ' к северу от ')
      .replace(/(^|[.!?:]\s*)о\.\s*(?=[А-ЯЁ])/g, '$1остров ').replace(/(^|[^А-Яа-яЁё])о\.\s*(?=[А-ЯЁ])/g, '$1острова ').replace(/о-ва(?![а-яё])/g, 'острова').replace(/о-вами/g, 'островами').replace(/(^|\s)д\.\s*(?=[А-ЯЁ])/g, '$1деревня ')
      .replace(/(\d+(?:,\d)?)\s*[–-]\s*(\d+)/g, 'от $1 до $2').replace(/(^|[^\d])1,5(?!\d)/g, '$1полтора').replace(/(\d+),5(?!\d)/g, '$1 с половиной').replace(/(\d+),(\d)/g, '$1 и $2').replace(/(^|[\d\s])см(?![а-яё])/g, '$1сантиметров')
      .replace(/(\d+)\s*км(?![а-яё/])/gi, (_, a) => kms(+a)).replace(/(\d+)\s*м(?![а-яё])/gi, (_, a) => meters(+a)).replace(/(\d+)\s*мин(?![а-яё])/gi, (_, a) => `${+a} ${plural(+a, 'минуту', 'минуты', 'минут')}`)
      .replace(/(\d+)\s*ч(?![а-яё])/gi, (_, a) => `${+a} ${plural(+a, 'час', 'часа', 'часов')}`).replace(/(\d+)\s*с(?![а-яё])(?=\s*([.,:;]|$))/gi, (_, a) => `${+a} ${plural(+a, 'секунду', 'секунды', 'секунд')}`);
  }
  // → sentences of {w: a word, cut: a comma or a dash after it}, and how each ends
  function sentences(text) {
    const out = [];
    for (const m of plain(text).matchAll(/([^.!?;:]+)([.!?;:]*)/g)) {
      const raw = m[1].match(/[A-Za-zА-Яа-яЁё]+(?:-[A-Za-zА-Яа-яЁё]+)*|\d+/g); if (!raw) continue;
      const w = []; raw.forEach((x, i) => { if (/^\d+$/.test(x)) w.push(...numWords(+x, (raw[i + 1] || '').toLowerCase())); else w.push(x.toLowerCase().replace(/ё/g, 'е')); });
      out.push({ w, end: m[2][0] || '' });
    }
    return out;
  }
  // idx: a key («до машины») → {e: the clip as the end of a sentence, m: as its beginning or middle}
  function plan(text, idx, maxLen = 32) {
    const out = [];
    for (const s of sentences(text)) {
      // the fewest pieces that cover the sentence whole (the longest first is not enough: «веду до» leaves «точки» alone)
      const w = s.w, n = w.length, best = Array(n + 1).fill(Infinity), to = Array(n).fill(0); best[n] = 0;
      for (let i = n - 1; i >= 0; i -= 1) for (let j = Math.min(n, i + maxLen); j > i; j -= 1) if (best[j] + 1 < best[i] && idx[w.slice(i, j).join(' ')]) { best[i] = best[j] + 1; to[i] = j; }
      if (best[0] === Infinity) return null;
      let last = null;
      for (let i = 0; i < n; i = to[i]) { const c = idx[w.slice(i, to[i]).join(' ')], end = to[i] === n; out.push(last = { c: end ? (c.e != null ? c.e : c.m) : (c.m != null ? c.m : c.e), gap: 0 }); }
      if (last) last.gap = s.end === ':' ? 0.15 : 0.32;
    }
    return out.length ? out : null;
  }
  const api = { numWords, plural, plain, sentences, plan };
  if (typeof module !== 'undefined' && module.exports) { module.exports = api; return; }

  const STORE = 'ladoga-speech'; // not «ladoga-v…»: that is the program itself (sw.js)
  let pack = null, ctx = null, live = [], endT = 0, idleT = 0, run = 0, keep = false, waiting = 0, taking = false, mine = ''; const bufs = new Map();
  const parse = (buf) => { const n = new DataView(buf).getUint32(0, true), head = JSON.parse(new TextDecoder().decode(new Uint8Array(buf, 4, n))); return { idx: head.idx, clips: head.clips, at: 4 + n, buf }; };
  // net: false — only what lies in the phone already: this file or, until it is here, the one of the release before (what it
  // has no words for, the voice of the phone says). A file that cannot be read is thrown away and taken anew.
  const take = (url, buf) => { const p = parse(buf); pack = p; mine = url; bufs.clear(); };
  // Read from the phone. A phone short of memory may fail to read a file that is whole: it is asked again a little later and
  // never thrown away for that — on the lake there is nowhere to take another.
  const kept = async (store, url) => {
    for (const ms of [0, 2000, 6000]) {
      if (ms) await new Promise((ok) => { setTimeout(ok, ms); });
      let buf; try { const r = await store.match(url); if (!r) return false; buf = await r.arrayBuffer(); } catch { continue; }
      try { take(url, buf); return true; } catch { await store.delete(url); return false; }
    }
    return false;
  };
  api.load = async (url, net = true) => {
    if (taking || mine === url) return mine === url;
    taking = true;
    try {
      let store = null; try { store = await caches.open(STORE); } catch { /* a private window: only for this visit */ }
      if (store && await kept(store, url)) return true;
      if (!net) { for (const k of store && !pack ? await store.keys() : []) if (!k.url.endsWith(url) && await kept(store, k.url)) break; return false; }
      const f = await fetch(url); if (!f.ok) return false;
      const copy = f.clone(); take(url, await f.arrayBuffer());
      if (store) { try { await store.put(url, copy); for (const k of await store.keys()) if (!k.url.endsWith(url)) await store.delete(k); } catch { /* no room: it speaks until the page is closed */ } }
      return true;
    } catch { return false; } finally { taking = false; }
  };
  api.fresh = (url) => mine === url;
  api.ready = () => !!pack;
  api.has = (text) => !!(pack && plan(text, pack.idx));
  const letGo = (ms) => { clearTimeout(idleT); if (!keep) idleT = setTimeout(() => { if (ctx && !api.busy() && !keep) ctx.suspend().catch(() => {}); }, ms); };
  // tap: called inside a tap — an iPhone gives sound to a page only from there; the first one opens it for the whole visit.
  api.unlock = (tap) => {
    if (tap && ctx && !keep) return;
    try {
      if (!ctx) {
        // the same as the voice of the phone: over the music, silent with «Бесшумно» (the whistle sets its own 'playback')
        try { if (navigator.audioSession && navigator.audioSession.type === 'auto') navigator.audioSession.type = 'transient'; } catch { /* older iOS */ }
        ctx = new (root.AudioContext || root.webkitAudioContext)();
        if (tap) { const s = ctx.createBufferSource(); s.buffer = ctx.createBuffer(1, 1, 22050); s.connect(ctx.destination); s.start(0); letGo(20000); }
      }
      if (ctx.state !== 'running') ctx.resume().catch(() => {});
    } catch { ctx = null; }
  };
  const clip = async (i) => {
    if (bufs.has(i)) return bufs.get(i);
    const [a, len] = pack.clips[i], b = await new Promise((ok, no) => { const p = ctx.decodeAudioData(pack.buf.slice(pack.at + a, pack.at + a + len), ok, no); if (p && p.catch) p.catch(no); });
    if (bufs.size > 120) bufs.delete(bufs.keys().next().value);
    bufs.set(i, b); return b;
  };
  api.stop = () => { run += 1; endT = 0; waiting = 0; for (const s of live) { try { s.stop(); } catch { /* ended */ } } live = []; if (ctx) letGo(20000); };
  api.busy = () => waiting > 0 || !!(ctx && endT > ctx.currentTime + 0.05);
  api.state = () => (!pack ? 'no pack' : !ctx ? 'no sound' : ctx.state);
  // o.how: 'queue' — after what is being said, dropped if something waits already; true/'ask' — instead of it; else after it.
  // o.wait — seconds to stay silent first: the signal of a danger sounds, the words come after it.
  // o.fallback(why) — the voice of the phone, when this one cannot. Returns whether it took the phrase.
  api.say = (text, o = {}) => {
    const p = pack && plan(text, pack.idx);
    if (!p) return false;
    api.unlock(); if (!ctx) return false;
    if (o.how === true || o.how === 'ask') api.stop();
    else if (ctx.state !== 'running' && !waiting && endT) api.stop(); // cut off by a call or the lock: what waited is old
    if (o.how !== true && o.how !== 'ask' && (waiting || endT - ctx.currentTime > (o.how === 'queue' ? 6 : 9))) return true; // enough is waiting: the screen has the words
    const my = run, asked = Date.now(); clearTimeout(idleT); waiting += 1;
    const done = () => { if (my === run) waiting = Math.max(0, waiting - 1); };
    (async () => {
      try {
        if (ctx.state !== 'running') await Promise.race([ctx.resume(), new Promise((_, no) => { setTimeout(() => no(new Error(`sound ${ctx.state}`)), 1200); })]);
        const bs = await Promise.all(p.map((x) => clip(x.c)));
        if (my !== run) return;
        let t = Math.max(ctx.currentTime + 0.05, endT, ctx.currentTime + (o.wait || 0) - (Date.now() - asked) / 1000);
        bs.forEach((b, i) => { const s = ctx.createBufferSource(); s.buffer = b; s.connect(ctx.destination); s.start(t); s.onended = () => { live = live.filter((x) => x !== s); }; live.push(s); t += b.duration + p[i].gap; });
        endT = t; done(); if (api.note) api.note('ok');
        // Idle — the sound of the phone is let go (someone's music stays lowered while it is held; the battery). A phone that did
        // not give it back without a tap is not let go any more.
        letGo((t - ctx.currentTime) * 1000 + 20000);
        // «running», yet its clock stands (an iPhone after a call, a headset taken off): nothing sounds, and every next phrase
        // would wait for this one for ever. Such a sound is thrown away and the phone's own voice says it.
        const c = ctx, at = c.currentTime; await new Promise((ok) => { setTimeout(ok, 1000); });
        if (my === run && c === ctx && c.currentTime - at < 0.05) { api.stop(); clearTimeout(idleT); ctx = null; bufs.clear(); c.close().catch(() => {}); if (api.note) api.note('phone voice: the sound stands'); if (o.fallback) o.fallback(); }
      } catch (e) { if (my !== run) return; keep = true; done(); if (api.note) api.note(`phone voice: ${e && e.message}`); if (o.fallback) o.fallback(); }
    })();
    return true;
  };
  root.OwnVoice = api;
})(typeof self !== 'undefined' ? self : this);

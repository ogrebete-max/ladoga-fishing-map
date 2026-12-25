/* What is known about the ice today, from the sources and with their dates — never from the month alone (24.12.2026: a
   tester on 24 December read «❄ лёд», «Запреты: нет» and «Клюёт окунь» while the lake had not frozen and the way out
   at Кобона was forbidden). None of this ever says that one may go: a satellite cell is 4 km, a ban not found is not
   a permission. Boat or on foot is another question, answered by the movement: onFootNow(). */
const iceMonthNow = () => isIceMonth(new Date().getMonth() + 1);

/* ---------- the lake from the satellite ---------- */
function lakeIce() {
  const s = state.live?.ice_season, t = Date.parse(`${s?.date || ''}T00:00`);
  if (!Number.isFinite(t) || Date.now() - t > 4 * 86400000) return null;
  const all = Object.values(s.sectors || {}).filter((x) => x?.state && x.state !== 'unknown');
  if (!all.length) return null;
  const water = all.filter((x) => x.state === 'water');
  return { date: s.date, water, kind: water.length === all.length ? 'water' : water.length ? 'mix' : 'ice' };
}
function lakeIceText() {
  const k = lakeIce();
  if (!k) return 'Свежих данных о льде нет — смотрите сами и спросите местных.';
  const d = esc(fmtDate(k.date));
  if (k.kind === 'water') return `<b class="v-bad">Озеро не замёрзло.</b> По спутнику ${d} на юге Ладоги вода. Узкий лёд у берега он не видит.`;
  if (k.kind === 'mix') return `<b class="v-bad">Не всё замёрзло.</b> По спутнику ${d} вода: ${esc(k.water.map((x) => x.name).join(', '))}. Узкий лёд и трещины он не видит.`;
  return `По спутнику ${d} юг Ладоги подо льдом. Толщину и трещины он не видит.`;
}

/* ---------- the bans on going out onto the ice ---------- */
// The notices name the villages; those with a known place on the map are measured, the others are only listed.
const icePlaceKey = (s) => s.toLowerCase().replace(/ё/g, 'е').trim();
function iceBanPlaces(n) {
  const known = new Map([...PLACES, ...EXTRA_PLACES].map(([name, lat, lon]) => [icePlaceKey(name), { name, lat, lon }]));
  known.set('низ волхова', known.get('нижний волхов'));
  return String(n.place).split(',').map((x) => known.get(icePlaceKey(x))).filter(Boolean);
}
// The nearest forbidden place within 8 km: the bounds are in the document itself, so it is said as «рядом», not «здесь».
function iceBanNear(p) {
  if (!iceMonthNow() || !p) return null;
  let best = null;
  for (const n of iceBans()) for (const q of iceBanPlaces(n)) { const d = distM(p, q); if (d < 8000 && (!best || d < best.d)) best = { d, name: q.name, date: n.date, url: n.url }; }
  return best;
}
const iceBanLine = (b) => `${esc(b.name)}: выход на лёд запрещён <span class="muted">(распоряжение от ${esc(fmtDate(b.date))})</span>`;
// Over «Вести» of a place: what stands against going there on the ice.
function iceBanCard(p) {
  const b = iceBanNear(p);
  if (!b) return '';
  return `<div class="card small danger-card">${ic('warning')} <b>${iceBanLine(b)}.</b> Границы — в ${safeUrl(b.url) ? `<a href="${esc(b.url)}" target="_blank" rel="noopener">документе</a>` : 'документе'}.</div>`;
}
// «Кобона, Шлиссельбург и ещё 5» — the nearest first, then those by the lake.
function iceBanNames() {
  const list = iceBans(), near = iceBanNear(geo.me);
  const names = list.map((n) => { const q = iceBanPlaces(n); return { name: String(n.place).split(',')[0].trim(), at: q.length ? (q.some((x) => x.name === near?.name) ? 0 : 1) : 2 }; }).sort((a, b) => a.at - b.at);
  return names.slice(0, 2).map((x) => x.name).join(', ') + (names.length > 2 ? ` и ещё ${names.length - 2}` : '');
}
// The first lines of «Сегодня» in the ice months.
function iceLeadHtml() {
  if (!iceMonthNow()) return '';
  return `${iceBans().length ? `<div class="v-bad"><b>Выход на лёд запрещён:</b> ${esc(iceBanNames())}</div>` : ''}<div>${lakeIceText()}</div>`;
}

/* ---------- МЧС about the ice: it comes in its own field and was not shown anywhere ---------- */
function iceNotice() {
  if (!iceMonthNow()) return null;
  const now = Date.now();
  const w = (state.live?.mchs?.warnings || []).filter((x) => x.ice && Date.parse(x.valid_to || '') > now).sort((a, b) => (a.published < b.published ? 1 : -1))[0];
  // Of several sentences only the ones about the water bodies («…с кровель сооружений снегом и льдом» is about roofs).
  const text = String(w?.ice || '').split(/;\s*/).filter((s) => /л[её]д|льд/i.test(s) && !/кров[ел]|крыш/i.test(s)).map((s) => s.replace(/\s*\(Источник[^)]*\)/g, '').trim()).join('. ');
  if (!text) return null;
  const days = (text.match(/^(\d{1,2}(?:\s*[-–]\s*\d{1,2})?\s+[а-я]+)/i) || [])[1];
  return { title: /провал/i.test(text) ? `${days ? `${days.replace(/\s*-\s*/, '–')} — ` : ''}опасность провалиться под лёд` : 'предупреждение о льде', text: `${text}.`, url: w.url, emergency: false, ice: true };
}

/* ---------- a boat or on foot ---------- */
// Shoals are no danger to a person walking on the ice, and «Мель! 30 метров» covered the words about the way back. The
// ice data cannot tell (the lake is «вода» while people walk on the shore ice), so: the navigation is closed, nothing
// faster than 10 km/h lately, and — where the phone has the sensor — steps.
function onFootNow() {
  // In April boats go again: «closed» is believed only by the news of these days. By a copy a month old a boat at 6 km/h,
  // the sensor not allowed, was a walker — not a word about the shoals (26.12.2026).
  const m = new Date().getMonth() + 1, fresh = Date.now() - Date.parse(state.fresh?.generated || '') < 4 * 86400000;
  if (![11, 12, 1, 2, 3].includes(m) && !(m === 4 && fresh)) return false;
  if (!iceMonthNow() || !navigationState().closed) return false;
  const now = Date.now(), steps = now - lost.stepT < 180000;
  if (now - lost.fastT < (steps ? 120000 : 600000)) return false;
  if (now - lost.motionT > 5000) return true; // no sensor
  return steps || !lost.goT || now - lost.goT < 20000; // moving for 20 s without a step — carried by a boat
}

/* ---------- «Провалился под лёд» ----------
   On the ice «Человек за бортом» led straight back to the hole, with a green «Вы на месте» (a tester, 24.12.2026). Here
   nothing leads anywhere: the place is marked, 112 and the co-ordinates stay on the screen, and what to do. */
// From November to May whatever the navigation: on 22 April and 2 May people still stand on the ice, and the only button
// left was «Человек за бортом», which led back to the hole (25.12.2026). Which of the two is first — by the navigation.
const iceRescueTime = () => [11, 12, 1, 2, 3, 4, 5].includes(new Date().getMonth() + 1);
const iceFall = { t: 0, wait: 0 };
// The place is marked by the first good fix, also when the satellites come a minute later; opened again within the hour,
// the sheet does not make a second mark where one stands by then.
function iceFallMark() {
  const me = geo.me, now = Date.now();
  if (!iceFall.wait || !me || me.est || me.acc > 50 || now - me.t > 10000) return;
  const late = now - iceFall.wait > 60000;
  iceFall.wait = 0; iceFall.t = now;
  addMine({ lat: me.lat, lon: me.lon, name: `Провал под лёд ${fmtTime(now)}${late ? ' (примерно)' : ''}`, tag: 'other' });
  if (topLayer()?.key === 'ice-fall') renderModalBody(topLayer(), true);
}
function openIceFall() {
  const top = topLayer(), me = geo.me && Date.now() - geo.me.t < 60000 ? geo.me : null;
  if (Date.now() - iceFall.t > 3600000) iceFall.wait = Date.now();
  unlockAudio();
  geoStart({});
  iceFallMark();
  say('Звоните 112. Не подходите к краю', { force: true });
  logEvent('ice_fall', { gps: !!me });
  $('#toast').classList.remove('show');
  openModal({
    key: 'ice-fall', title: 'Провалился под лёд', cls: 'full sos',
    body: () => `
      <a class="btn sos-call" href="tel:112">${ic('phone-in-talk')}Позвонить 112</a>
      <div class="card danger-card"><b>Провалился другой</b><ol class="fall-steps">
        <li><b>Не подходите к краю</b> — провалитесь тоже.</li>
        <li>Лягте и ползите. Подайте верёвку, бур, шарф или одежду издалека.</li>
        <li>Вытащили — отползайте оба назад по своему следу, потом вставайте.</li>
        <li>Снимите мокрое, утепляйте всем, что есть. Алкоголь не давать.</li></ol></div>
      <div class="card"><b>Провалились вы</b><ol class="fall-steps">
        <li>Раскиньте руки, не уходите под воду с головой.</li>
        <li>Повернитесь туда, откуда пришли: там лёд держал. Обопритесь на край и выбирайтесь на него лёжа.</li>
        <li>Не вставайте — отползайте от полыньи.</li></ol></div>
      <div class="card" id="sosWhere">${sosWhereHtml()}</div>
      <p class="small muted">${iceFall.t && !iceFall.wait ? `Место отмечено на карте в ${fmtTime(iceFall.t)}.` : 'Место отмечу, как только GPS вас найдёт: держите экран включённым.'} Программа к полынье не ведёт.</p>`,
  }, { replace: top?.kind === 'modal' });
}

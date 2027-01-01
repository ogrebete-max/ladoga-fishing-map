/* «Простой вид» (26.09.2026, offered to everyone at the start since 01.01.2027). The owner: «человек приехал на рыбалку… не хочет тыкать по всем кнопкам, а
   просто приехать, поставить машину, спустить лодку, выбрать маршрут; может быть, посмотреть погоду и запреты».
   On the map: one line of the day (can one go out, the bans; on the ice — how dangerous), the car, and one big button
   for the next step of the day: «Куда плыть?» («Куда идти?» on the ice), then «Назад по треку» / «К машине по треку»
   once away from where the track began. «Карты» has four maps and five switches, the points of others' catches are off
   until asked for, «Клёв» is put away; «Сегодня», «Правила» and the settings show what matters first. SOS, «Человек за
   бортом», «Назад по треку», «К машине», «Сторож места», «Опасный лёд» are never put away, and the navigator is the
   same in both. The owner, 01.01.2027: «нужен простой режим, где лишнее всё выключено… у пользователя должен быть
   выбор». The choice: a card at the first start, the switch on top of «Моё», the links ?view=simple and ?view=full.
   research/simple_mode.md */

const isSimple = () => state.settings.view === 'simple';
const viewTrial = () => store.get('ladoga-view-trial', false);
const iceNow = () => isIceMonth(new Date().getMonth() + 1);
const whereWord = () => (iceNow() ? 'Куда идти?' : 'Куда плыть?');

function applyView() {
  document.body.dataset.view = isSimple() ? 'simple' : 'full';
  renderChips();
  updateGoBtn();
  const top = topLayer();
  if (top?.kind === 'page') renderPage(top, true);
  else if (top?.kind === 'modal' && top.key === 'layers') renderModalBody(top, true);
}

function changeView() {
  const v = state.settings.view;
  store.set('ladoga-view-asked', true);
  if (v !== document.body.dataset.view) {
    swapView(v);
    setBase(state.base); applyOverlays(); drawSeasonZones(); drawRules(); render();
    toast(v === 'simple' ? 'Простой вид: только главное. Вернуть всё — «Моё», сверху' : 'Полный вид: все карты, слои и справочники', 5000);
  }
  applyView();
  syncChrome();
  logEvent('view', { v });
}

/* ---------- the day in one line ---------- */
// level: 0 можно, 1 осторожно, 2 нельзя / опасно, null — not known (no forecast, or no boat chosen and no warning).
function dayVerdict() {
  const now = Date.now(), ice = iceNow();
  const warns = state.wx?.fc ? wxWarnings(state.wx) : [];
  const danger = warns.find((w) => w.level === 'danger'), warn = warns.find((w) => w.level === 'warn');
  const mchs = typeof officialWarnings === 'function' ? officialWarnings() : [];
  const bans = bansToday();
  const fish = banNames(bans);
  const motor = motorBanParts(bans.filter(isMotorBan)).seasonal.size > 0;
  const o = state.wx?.fc ? wxOver(now, now + 3 * 3600000) : null;
  const d = { ice, warns, danger, warn, mchs, fish, motor, o, wave: null, level: null, word: '', short: '' };
  if (ice) {
    // On the ice the app never says «можно»: nobody sees the ice from a phone.
    const risks = typeof iceRisks === 'function' ? iceRisks() : [];
    d.risks = risks;
    const near = iceBanNear(geo.me), water = lakeIce()?.kind === 'water';
    const bad = !!near || water || !!danger || risks.some((r) => r.level === 'danger') || mchs.some((w) => w.emergency || w.ice);
    d.level = bad ? 2 : state.wx?.fc ? 1 : null;
    d.word = near ? 'Выход на лёд запрещён' : bad ? 'Лёд: опасно' : state.wx?.fc ? 'Лёд: осторожно' : 'Лёд: прогноза нет';
    d.iceBans = iceBans();
    d.near = near;
    d.short = near ? near.name : water ? 'озеро не замёрзло' : danger?.short || (d.iceBans.length ? 'есть запреты выхода' : risks.length ? `${risks.length} ${plural(risks.length, 'признак', 'признака', 'признаков')} опасности` : 'смотрите лёд сами');
    return d;
  }
  const nav = navigationState(new Date(now));
  if (nav.closed) { // whatever the wind is
    Object.assign(d, { level: 2, word: 'Навигация закрыта', short: `с ${fmtDate(nav.since)}`, wind: o ? `${rumb(o.dir)} ${o.wind} м/с` : '' });
    return d;
  }
  if (!o) { d.word = navigator.onLine ? 'Прогноз загружается' : 'Нет прогноза'; return d; }
  const boat = state.settings.boat, place = wxPlace();
  d.wave = typeof shoreWave === 'function' ? shoreWave(place.lat, place.lon, o.dir, o.wind, o.k) : null;
  const v = boat ? boatVerdict(boat, o.wind, o.gust, d.wave?.hs) : null;
  let level = v ? v.level : null;
  if (danger) level = 2;
  else if (warn) level = Math.max(level ?? 1, 1);
  if (level === 0 && now - (state.wx.at || 0) > 12 * 3600000) { // an old forecast never says «можно»
    d.level = null; d.word = 'Прогноз старый'; d.short = `${fmtDur(now - state.wx.at).replace(/ \d+ мин$/, '')} назад`;
    return d;
  }
  d.level = level;
  d.wind = `${rumb(o.dir)} ${o.wind} м/с${o.gust >= o.wind + 3 ? `, порывы ${o.gust}` : ''}`;
  d.word = level == null ? 'Можно ли выходить?' : ['Можно выходить', 'Осторожно', 'Лучше не выходить'][level];
  d.short = d.wind;
  return d;
}
function dayChipHtml() {
  const d = dayVerdict();
  const cls = d.level == null ? '' : ['ok', 'warn', 'danger'][d.level];
  const icon = d.ice ? ic('ac-unit') : d.level === 0 ? ic('check-circle') : d.level ? ic('warning') : '';
  const ban = d.fish.length ? ' · запрет' : '';
  return `<button type="button" class="schip day ${cls}" data-chip="day" aria-label="Сегодня: ${esc(d.word)}">${icon}${esc(d.word)}${d.short ? ` · ${esc(d.short)}` : ''}${ban}</button>`;
}
function openDaySheet() {
  openModal({
    key: 'day', title: iceNow() ? 'Сегодня на льду' : 'Сегодня на воде', cls: 'day-sheet',
    body: () => daySheetHtml(),
    foot: () => `<button type="button" class="btn ghost" data-act="close-top">Закрыть</button><button type="button" class="btn" data-act="where-open">${ic('near-me')}${whereWord()}</button>`,
  });
}
function daySheetHtml() {
  const d = dayVerdict();
  const cls = d.level == null ? '' : ['v-ok', 'v-warn', 'v-bad'][d.level];
  const rows = [`<div class="day-big ${cls}">${esc(d.word)}</div>`];
  if (!d.ice && d.o) {
    rows.push(`<div class="day-row"><b>Ветер</b><span>${esc(d.wind || '')}${d.wave ? `; волна у берега ≈ ${fmtM(d.wave.hs)} м` : ''} <span class="muted small">— ближайшие 3 часа</span></span></div>`);
    const boat = state.settings.boat;
    rows.push(`<div class="day-row"><b>Лодка</b><span>${boat ? '' : '<span class="small">На чём вы выходите? Скажу, можно ли:</span>'}<div class="seg boat-seg">${Object.entries(BOATS).map(([k, b]) => `<button type="button" data-set="boat" data-val="${k}" class="${boat === k ? 'on' : ''}">${b.name}</button>`).join('')}</div></span></div>`);
  }
  // (On the ice the offshore wind is one of the ice risks below too: once.)
  for (const w of [d.danger, d.warn].filter((w) => w && !(d.risks || []).some((r) => r.text === w.text))) rows.push(`<div class="card small wx-${w.level}">${ic('warning')} ${esc(w.text)}</div>`);
  if (d.ice) {
    rows.push(`<p style="margin:0 0 8px">${lakeIceText()}</p>`);
    if (d.near) rows.push(iceBanCard(geo.me));
    if (d.iceBans?.length) rows.push(iceBansHtml());
    if (!state.wx?.fc) rows.push(`<p class="small">${NO_FC_ICE}</p>`);
    rows.push(!state.wx?.fc && !d.risks.length ? '' : d.risks.length ? d.risks.map((r) => `<div class="card small wx-${r.level === 'danger' ? 'danger' : 'warn'}">${esc(r.text)}</div>`).join('')
      : '<p class="small">По прогнозу явных признаков опасности нет. Это не гарантия: смотрите лёд сами, пешнёй — перед каждым шагом на незнакомом месте.</p>');
  }
  for (const w of d.mchs) rows.push(`<div class="card small wx-${w.emergency ? 'danger' : 'warn'}">${ic('warning')} <b>МЧС: ${esc(w.title)}</b></div>`);
  rows.push(`<div class="day-row"><b>Запреты</b><span>${d.fish.length ? `<span class="v-bad">ловить нельзя: ${esc(d.fish.join(', '))}</span>` : 'на любительский лов сегодня нет'}${d.motor ? '<br><span class="v-bad">с моторной лодки ловить нельзя в части районов</span>' : ''}</span></div>`);
  const bite = condSpecies(new Date().getMonth() + 1).filter((c) => c.act >= 2 && !offNow(c.s, new Date().getMonth() + 1)).sort((x, y) => y.act - x.act).slice(0, 4).map((c) => c.key.toLowerCase());
  if (bite.length) rows.push(`<div class="day-row"><b>Клюёт</b><span>${esc(bite.join(', '))}</span></div>`);
  rows.push(`<div class="btns"><button type="button" class="btn small ghost" data-act="day-weather">${ic('sunny')}Погода по часам</button><button type="button" class="btn small ghost" data-page-link="rules">${ic('gavel')}Правила: размеры и нормы</button></div>`);
  return rows.join('');
}

/* ---------- «Куда плыть?» ---------- */
function whereFrom() {
  const me = geo.me && Date.now() - geo.me.t < 300000 ? geo.me : null;
  if (me) return { p: me, gps: true };
  const c = map.getCenter();
  return { p: { lat: c.lat, lon: c.lng }, gps: false };
}
function whereRow({ title, sub, act, attrs = '', mapAct = '', mapAttrs = '' }) {
  return `<div class="where-row"><div class="wr-text"><b>${title}</b>${sub ? `<span>${sub}</span>` : ''}</div>
    ${mapAct ? `<button type="button" class="icon-btn" data-act="${mapAct}" ${mapAttrs} aria-label="Показать на карте">${ic('map')}</button>` : ''}
    <button type="button" class="btn small" data-act="${act}" ${attrs}>${ic('navigation')}Вести</button></div>`;
}
function whereHtml() {
  const { p, gps } = whereFrom();
  const mo = new Date().getMonth() + 1, ice = iceNow();
  const zones = (state.ctx.season_zones || []).map((z, i) => {
    const [la, lo] = zoneAnchor(z);
    return { z, i, open: zoneSpecies(z, mo).open, d: distM(p, { lat: la, lon: lo }) };
  }).filter((x) => x.open.length && !areaBans({ lat: zoneAnchor(x.z)[0], lon: zoneAnchor(x.z)[1] }).some((a) => !a.limited)).sort((a, b) => a.d - b.d).slice(0, 5);
  const mine = state.mine.filter((m) => m.lat != null).map((m) => ({ m, d: distM(p, m) })).sort((a, b) => a.d - b.d).slice(0, 5);
  const launches = ice ? [] : state.M.map((m, idx) => ({ m, idx })).filter((x) => x.m.kind === 'launch')
    .map((x) => ({ ...x, d: distM(p, x.m) })).sort((a, b) => a.d - b.d).slice(0, 3);
  const banAt = (z) => { const [lat, lon] = zoneAnchor(z); return iceBanNear({ lat, lon }); };
  const iceBad = (z) => {
    if (!ice) return '';
    const [lat, lon] = zoneAnchor(z), hit = (state.ctx.ice_zones || []).find((q) => distM({ lat, lon }, q) <= q.r);
    return hit ? Object.keys(hit.causes || {}).map((k) => ICE_CAUSE[k]).filter(Boolean).join(', ') : '';
  };
  return `
    ${ice ? `<div class="card small warn-card">${ic('warning')} ${lakeIceText()}<br><b>Лёд здесь никто не проверял.</b> Это места, где рыба бывает в этом месяце, а не разрешение идти. Смотрите лёд сами, пешнёй.</div>` : ''}
    ${gps ? '' : `<div class="card small warn-card">GPS не включён — расстояния от середины карты. <button type="button" class="btn small ghost" data-act="where-gps">${ic('my-location')}Где я</button></div>`}
    <h3 style="margin-top:4px">Где клюёт в ${MONTHS_IN[mo - 1]} — ближе всего</h3>
    ${zones.length ? zones.map((x) => whereRow({
    title: esc(x.z.name || 'Район'),
    sub: `${fmtDist(x.d)} · ловят: ${x.open.slice(0, 3).map((s) => esc(shortName(s).toLowerCase())).join(', ')}${x.z.depth_m ? ` · глубины ${esc(x.z.depth_m)} м` : ''}${iceBad(x.z) ? `<b class="v-bad" style="display:block">Опасный лёд: ${esc(iceBad(x.z))}</b>` : ''}${banAt(x.z) ? `<b class="v-bad" style="display:block">Выход на лёд запрещён</b>` : ''}`,
    act: 'place-nav', attrs: `data-zone="${x.i}"`, mapAct: 'where-place-show', mapAttrs: `data-zone="${x.i}"`,
  })).join('') : '<p class="small muted">В этом месяце в районах из справочника рыбу не ловят (нерест, запреты).</p>'}
    ${mine.length ? `<h3>Мои места</h3>${mine.map((x) => whereRow({ title: esc(x.m.name || 'Моя точка'), sub: fmtDist(x.d), act: 'mine-nav', attrs: `data-id="${esc(x.m.id)}"` })).join('')}` : ''}
    ${launches.length ? `<h3>Спуск на воду рядом</h3>${launches.map((x) => whereRow({ title: esc(pointTitle(x.m)), sub: fmtDist(x.d), act: 'where-point-nav', attrs: `data-idx="${x.idx}"` })).join('')}` : ''}
    <p class="small muted">Или нажмите на любую точку на карте — в её карточке тоже есть «Вести». Путь записывается сам, по нему вернётесь тем же путём.</p>`;
}
function openWhereSheet(opts = {}) {
  openModal({ key: 'where', title: whereWord(), cls: 'where-sheet', body: () => whereHtml() }, opts);
}

/* ---------- the big button: the next step of the day ---------- */
function goState() {
  if (!isSimple() || nav.on || document.body.dataset.mode !== 'browse') return null;
  const me = geo.me && Date.now() - geo.me.t < 120000 ? geo.me : null;
  const t = trk.cur;
  if (t && ['rec', 'paused'].includes(t.state) && me) {
    const first = t.segs.flat()[0];
    if (first && distM(me, { lat: first[0], lon: first[1] }) > 300) {
      const car = typeof carTrack === 'function' && carTrack();
      return { act: car ? 'car' : 'back', label: car ? 'К машине по треку' : 'Назад по треку', icon: 'restart-alt' };
    }
  }
  if (me && state.car && distM(me, state.car) > 300 && distM(me, state.car) < 20000) return { act: 'car', label: 'К машине', icon: 'restart-alt' };
  return { act: 'where', label: whereWord(), icon: 'near-me' };
}
function updateGoBtn() {
  const b = $('#btnGo');
  if (!b) return;
  const s = goState();
  b.hidden = !s;
  if (!s) return;
  const html = `${ic(s.icon)}<span>${s.label}</span>`;
  if (b.dataset.html !== html) { b.dataset.html = html; b.innerHTML = html; }
  b.dataset.go = s.act;
}
$('#btnGo')?.addEventListener('click', () => {
  const a = $('#btnGo').dataset.go;
  if (typeof logEvent === 'function') logEvent('tap', { id: `go-${a}` });
  if (a === 'where') openWhereSheet();
  else if (a === 'car') goToCar();
  else if (a === 'back') { const tr = retraceTrack(); if (tr) startRetrace(tr); }
});
setInterval(() => { if (!document.hidden) updateGoBtn(); }, 2000);

/* ---------- the sheet of maps: the four main ones and a few switches ---------- */
function simpleLayersHtml() {
  const o = state.overlays, now = mapNow();
  const keys = mapKeys().filter((k) => MAIN_MAPS.includes(k) || k === now);
  const row = (k, name, sub = '') => `<label class="check switch"><span><b>${name}</b>${sub ? `<br><span class="small muted">${sub}</span>` : ''}</span><input type="checkbox" data-overlay="${k}" ${o[k] ? 'checked' : ''}></label>`;
  return `
    <div class="map-tiles">${keys.map(mapTile).join('')}</div>
    <h3>На карте</h3>
    ${now !== 'charts' && state.ctx.depth?.isolines ? row('gridIso', 'Линии глубин поверх карты', 'видны при приближении') : ''}
    <label class="check switch"><span><b>Где ловили рыбу</b><br><span class="small muted">отчёты рыбаков — кружки с числами</span></span><input type="checkbox" data-setting="simpleCatch" ${state.settings.simpleCatch ? 'checked' : ''}></label>
    ${(state.ctx.ice_zones || []).length ? row('iceZones', 'Опасный лёд', 'где проваливались и отрывало льдины') : ''}
    ${row('rules', 'Запретные районы')}
    ${row('reeds', 'Протоки и тростник')}
    ${row('mine', `Мои точки (${state.mine.length})`)}
    <div class="view-row">${ic('layers')}<span>Нужно больше: старые карты, фильтр по рыбе, снимки из космоса?</span><button type="button" class="btn small ghost" data-act="view-set" data-val="full">Полный вид</button></div>`;
}

/* ---------- the two views ---------- */
// In the simple view: the launches, the shoals, the fresh accidents on the ice, one's own marks. Where others caught — one switch away.
const SIMPLE_KINDS = new Set(['launch', 'hazard', 'ice_incident']);
// Asked for by its own button («Окунь на карте», «Отчёты за январь на карте», a fish in the search) they are shown here
// too: the map said «На карте: Окунь» and had not one catch on it (01.01.2027). The chip with ✕ puts them away again.
const catchAsked = () => !!(state.settings.simpleCatch || state.f.fish.size || state.f.months.size || state.season);
const simpleHides = (kind) => isSimple() && !SIMPLE_KINDS.has(kind) && !(CATCH_KINDS.has(kind) && catchAsked());
// The layers of the full view are put aside and come back with it: what was turned on there has no switch here, and it
// would lie on the map for ever.
function swapView(v) {
  const o = state.overlays;
  if (v === 'simple') {
    store.set('ladoga-full-view', { o: { ...o } });
    const now = mapNow(), keep = { iceZones: o.iceZones, rules: o.rules, reeds: o.reeds, mine: o.mine };
    for (const k of mapCovers()) o[k] = false;
    Object.assign(o, overlayDefaults(), keep);
    swapView.f = state.f; state.f = defaultFilters(); // a filter has no buttons here
    if (now !== 'charts') { o.charts = false; if (now === 'shade') o.shade = true; o.gridIso = isoWanted(now); }
  } else {
    const was = store.get('ladoga-full-view', null), now = mapNow(), base = state.base;
    if (swapView.f) { state.f = swapView.f; swapView.f = null; }
    if (was?.o) {
      Object.assign(o, was.o);
      // The map chosen last stays, whichever view it was chosen in.
      for (const k of mapCovers()) o[k] = false;
      if (now === 'charts' || now === 'shade') o[now] = true;
      o.gridIso = isoWanted(now);
      state.base = base;
    }
  }
  store.set('ladoga-overlays', o);
}
const VIEWS = [['simple', 'Простой'], ['full', 'Полный']];
// On top of «Моё», whatever page of it is open: it stood deep in the settings, and the owner himself could not find it.
function viewSwitchHtml() {
  const v = isSimple() ? 'simple' : 'full';
  return `<div class="view-switch"><b>Вид программы</b><div class="seg">${VIEWS.map(([k, t]) => `<button type="button" data-set="view" data-val="${k}" class="${v === k ? 'on' : ''}" aria-pressed="${v === k}">${t}</button>`).join('')}</div>
    <p class="small muted">${v === 'simple' ? 'Только главное: карта глубин, спуски, «' + whereWord() + '», погода, запреты, обратный путь.' : 'Всё сразу: все карты и слои, отчёты рыбаков, клёв, справочники.'}</p></div>`;
}
// Asked once, at a quiet moment over the bare map; no answer — asked at the next start, three times at most.
function offerView() {
  const n = store.get('ladoga-view-asked', 0);
  if (state.settings.view || n === true || n >= 3) return;
  const quiet = () => !nav.on && !trk.cur && !guard.on && !DEMO.on && !ui.stack.length && !ui.notices.length;
  setTimeout(() => {
    if (!quiet()) return; // next time
    store.set('ladoga-view-asked', n + 1);
    const pick = (v) => { store.set('ladoga-view-asked', true); setSetting('view', v); };
    showNotice({ cls: 'ask', text: 'Какой вид вам удобнее? Простой — только главное. Полный — все карты и слои. Поменять можно всегда: «Моё», сверху.',
      actions: [['Простой', () => pick('simple'), true], ['Полный', () => pick('full')]] });
  }, 2500);
}

/* ---------- actions ---------- */
function simpleAction(act, el) {
  const d = el.dataset;
  switch (act) {
    case 'where-open': openWhereSheet({ replace: topLayer()?.kind === 'modal' }); return true;
    case 'where-gps': closeTop(); locate(); return true;
    case 'where-point-nav': { const m = state.M[+d.idx]; if (m) startNav({ lat: m.lat, lon: m.lon, title: pointTitle(m) }); return true; }
    case 'where-place-show': showPlace(+d.zone, { replace: true }); return true; // in the place of the sheet: closing it takes a moment and took the card too
    case 'day-weather': showPage('today'); setTimeout(() => document.getElementById('wx')?.scrollIntoView({ block: 'start' }), 80); return true;
    default: return false;
  }
}

// The link turns the trial on or off; the parameter is taken out of the address so a shared link does not carry it.
(function viewFromLink() {
  const q = new URLSearchParams(location.search).get('view');
  if (q !== 'simple' && q !== 'full') return;
  store.set('ladoga-view-trial', true);
  if ((state.settings.view || 'full') !== q) swapView(q);
  state.settings.view = q;
  saveSettings();
  const u = new URL(location.href);
  u.searchParams.delete('view');
  history.replaceState(history.state, '', u.pathname + u.search + u.hash);
  if (typeof logEvent === 'function') logEvent('view', { v: q, from: 'link' });
})();

applyView();

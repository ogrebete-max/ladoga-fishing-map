'use strict';
/* «Вести» is a straight line to the point. On the way out of the Volkhov it led from 3 m of water to a shoal and the
   shore, and the voice kept saying «Поверните правее» (testers, 24.12.2026). Here: where the straight line meets a
   shoal or the shore, said in words — the navigator does not lay a route itself — and the axis of the dredged
   fairways, narrower than a cell of the depth model. */

/* ---------- the dredged fairways ---------- */
// Along the axis the model smooths the banks into the channel and showed under a metre where the pilot book gives 4:
// «Мель!» on the fairway itself. Within the channel the depth is not less than the pilot book's least depth.
let channelList = null;
function channels() {
  if (!channelList && state.ctx?.lines) {
    channelList = state.ctx.lines.filter((l) => l.channel && l.coords?.length > 1).map((l) => {
      const las = l.coords.map((c) => c[0]), los = l.coords.map((c) => c[1]), pad = 0.02;
      return { name: l.name.replace(/\s*\(.*$/, ''), depth: +l.channel.depth_m, half: +l.channel.half_width_m, pts: l.coords,
        s: Math.min(...las) - pad, n: Math.max(...las) + pad, w: Math.min(...los) - pad * 2, e: Math.max(...los) + pad * 2 };
    });
  }
  return channelList || [];
}
function channelNear(p, r) {
  let best = null;
  for (const c of channels()) {
    if (p.lat < c.s || p.lat > c.n || p.lon < c.w || p.lon > c.e) continue;
    for (let i = 0; i < c.pts.length - 1; i += 1) {
      const d = distToSegmentM(p, c.pts[i], c.pts[i + 1]);
      if (d <= (r ?? c.half) && (!best || d < best.d)) best = { d, depth: c.depth, name: c.name, i, pts: c.pts };
    }
  }
  return best;
}

// Keeping to the fairway: the boat is in the channel and goes along it (either way), give or take 20°.
function onFairway(me) {
  const c = courseValid() ? channelNear(me) : null;
  if (!c) return false;
  const [a, b] = [c.pts[c.i], c.pts[c.i + 1]];
  const off = Math.abs(angleDiff(geo.cog, bearing({ lat: a[0], lon: a[1] }, { lat: b[0], lon: b[1] })));
  return off < 20 || off > 160;
}

/* ---------- the straight line against the shoals and the shore ---------- */
const WAY_DRY = 0.5;    // m of water now: no boat passes there
const WAY_STEP = 40;    // m between the places looked at
// The first stretch of the line where a boat cannot go: { d: metres to it, len } or null. No depth on a chart sheet is
// the shore only when a shallow lies at its edge: past the sheets it means «not known», and nothing is said.
function wayBlock(from, to, max = 40000) {
  const total = distM(from, to), brg = bearing(from, to), lv = levelNow();
  const end = Math.min(total, max), step = Math.max(WAY_STEP, end / 700);
  const at = [];
  for (let d = step; d < end; d += step) {
    const p = destPoint(from, brg, d), g = gridDepth(p);
    at.push({ d, g, dry: g != null ? g + lv < WAY_DRY : gridKnown(p) });
  }
  for (let i = 0; i < at.length; i += 1) {
    if (!at[i].dry) continue;
    let k = i;
    while (k + 1 < at.length && at[k + 1].dry) k += 1;
    const len = (k - i + 1) * step, run = at.slice(i, k + 1);
    const edge = [at[i - 1], at[k + 1]].filter(Boolean).some((x) => x.g != null && x.g < 3);
    const sure = run.some((x) => x.g != null) || edge;
    const atStart = i === 0 && len <= 300, atEnd = k === at.length - 1 && end === total && len <= 600;
    if (sure && len >= 75 && !atStart && !atEnd) return { d: at[i].d, len };
    i = k;
  }
  return null;
}
// Kept fresh by the navigator, every 5 s; not on the way back by the track, not for a man overboard, not on foot.
function wayStep(me) {
  const now = Date.now();
  if (nav.retrace || nav.mob || nav.arrived || onFootNow() || onIceNow()) { nav.block = null; return; }
  if (now - (nav.blockT || 0) < 5000) return;
  nav.blockT = now;
  const b = wayBlock(me, nav.target);
  if (b) { nav.block = b; nav.blockSeen = now; nav.fair = channelNear(me, 1000); }
  else if (now - (nav.blockSeen || 0) > 20000) nav.block = null;
}
// Close enough for «Поверните» to lead onto it.
const wayNear = () => !!nav.block && nav.block.d < Math.max(2000, (geo.sog || 0) * 240);
const wayBanner = () => ({ cls: 'warn', key: `way${Math.round(nav.block.d / 100)}${!!nav.fair}`,
  html: `${ic('warning')} По прямой через ${fmtDist(nav.block.d)} мель или берег. ${nav.fair ? 'Держитесь фарватера' : 'Обходите по карте'}` });
// Said when first seen, and once more a kilometre before it.
function waySay() {
  const b = nav.block, said = nav.said, now = Date.now();
  if (!b || !said.led || dangerSaid()) return false; // «Ведём к точке …» comes first
  const near = b.d < 1000;
  if (said.wayN >= 2 || (said.wayN === 1 && (!near || now - said.wayT < 120000))) return false;
  said.wayN = near ? 2 : 1; said.wayT = now;
  say(`По прямой через ${sayDist(b.d)} мель или берег. ${nav.fair ? 'Держитесь фарватера: жёлтая линия на карте' : 'Обходите по карте'}`, { force: true });
  logEvent('way_block', { d: Math.round(b.d), len: Math.round(b.len) });
  return true;
}

/* ---------- «Вести» pressed at home ---------- */
// 63 km straight across the city was all the first-time angler got: ask how to go when the lake is not near.
function wayFarFromLake(target) {
  const me = geo.me;
  if (!me || me.est || DEMO.on || nav.on || depthAt(me)) return false;
  return distM(me, target) > 10000 && !state.M.some((x) => x.kind === 'launch' && distM(me, x) < 5000);
}
function askFarWay(target) {
  const to = driveTo(target);
  openModal({
    key: 'far-way', title: `До места ${fmtDist(distM(geo.me, target))}`,
    body: () => `<p>Вы не на озере. По дороге приведёт Яндекс, а «Вести» — по прямой, уже с воды или со льда.</p>${to.title ? `<p class="small muted">Дорога до спуска: ${esc(to.title)}.</p>` : ''}`,
    foot: () => `<a class="btn" href="${esc(yandexRoute(to))}" target="_blank" rel="noopener">${ic('directions-car')}Доехать на машине</a><button type="button" class="btn ghost" data-act="far-straight">Вести по прямой</button>`,
    target,
  }, { replace: ['card', 'modal'].includes(topLayer()?.kind) });
}

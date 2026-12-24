'use strict';
/* The look of the app: «Лоция» (a sheet of the sea chart, the default), «Рубка» (the instruments of a boat) or the
   former one. Runs in the head, before anything is drawn. Built by scripts/build_looks.py from design/looks/. */
const LOOKS = { lociya: ['Лоция', '#123a5e', '#05080b'], rubka: ['Рубка', '#16232b', '#070b0d'], plain: ['Прежний', '#0050b3', '#000000'] };
const LOOK_ICONS = /*ICONS*/{};
let oldUser = false; // the app was opened here before (read before app.js writes its first marks)
try { oldUser = localStorage.getItem('ladoga-nav-v2') != null; } catch { /* no storage */ }
const lookIcons0 = {}; // the icons of the former look, as they are in the page
function lookName() {
  let v = null;
  try { v = JSON.parse(localStorage.getItem('ladoga-settings') || '{}').look; } catch { /* the first run, or no storage */ }
  return LOOKS[v] ? v : 'lociya';
}
function lookColor(look, night) { return LOOKS[look][night ? 2 : 1]; }
function applyLook(look) {
  const el = document.documentElement;
  if (look === 'plain') delete el.dataset.look; else el.dataset.look = look;
  const mine = LOOK_ICONS[look] || {};
  for (const id of new Set(Object.values(LOOK_ICONS).flatMap((x) => Object.keys(x)))) {
    const s = document.getElementById(`i-${id}`);
    if (!s) continue; // the sprite is not in the page yet: called again right after it
    lookIcons0[id] = lookIcons0[id] || [s.getAttribute('viewBox'), s.innerHTML];
    s.setAttribute('viewBox', mine[id] ? '0 0 24 24' : lookIcons0[id][0]);
    s.innerHTML = mine[id] || lookIcons0[id][1];
  }
}
applyLook(lookName());

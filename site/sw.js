// Offline support. The program itself (SHELL) is always served from the copy of its own release, whole: a release is
// put into the phone in one piece, and only then takes the place of the one before. Until v48 every file was asked from
// the network with its own 3,5 s: the signal woke up in between, an old page got new scripts, and the map was dead with
// an empty SOS sheet (found 25.12.2026). The fresh data come from the network, no longer than NET_WAIT when a copy is
// saved; map tiles that were viewed once are kept for later (up to TILE_MAX).
// VERSION must be raised with every release (scripts/qa/release_version.py checks it before the deployment): without
// that nobody gets the changed files. APP — the page of this release, written by scripts/build_index.py.
const VERSION = 'ladoga-v53';
const APP = '91';
const SHELL = ['./', 'index.html', 'log.js', 'look.js', 'app.js', 'wave.js', 'content.js', 'search.js', 'tracks.js', 'retrace.js', 'voice.js', 'geo.js', 'way.js', 'nogps.js', 'guard.js', 'ice.js', 'ui.js', 'simple.js', 'styles.css', 'looks.css', 'fonts/ptsanscaption-700-cyr.woff2', 'fonts/ptsanscaption-700-lat.woff2', 'fonts/ptserif-700i-cyr.woff2', 'fonts/ptserif-700i-lat.woff2', 'fonts/robotocondensed-700-cyr.woff2', 'fonts/robotocondensed-700-lat.woff2', 'manifest.webmanifest', 'icons/icon.svg', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/icon-maskable-512.png',
  'thumbs/charts.jpg', 'thumbs/sat.jpg', 'thumbs/shade.jpg', 'thumbs/osm.jpg', 'thumbs/ggc250.jpg', 'thumbs/ggc500.jpg', 'thumbs/topomapper.jpg', 'thumbs/ggc2000.jpg', 'thumbs/topo.jpg', 'thumbs/arch.jpg',
  'vendor/leaflet.js', 'vendor/leaflet.css', 'vendor/leaflet-rotate.js', 'vendor/leaflet.markercluster.js', 'vendor/MarkerCluster.css', 'vendor/leaflet-heat.js',
  'data/points.json', 'data/context.json', 'data/reeds.json', 'tiles/depth_cover.json', 'tiles/charts_cover.json', 'data/depth_dangers.json'];
const TILE_CACHE = 'ladoga-tiles-v1';
const VOICE_CACHE = 'ladoga-speech'; // the recorded voice: voice.js keeps it itself (megabytes in SHELL would hold back every update)
const TILE_MAX = 9000;
const NET_WAIT = 3500;
const TILE_HOSTS = /arcgisonline\.com|tile\.openstreetmap\.org|tile\.opentopomap\.org|tiles\.openseamap\.org|nakarte|marshruty|tiles?\./i;

// Other programs live on this address too («Ау» at /les/, «СПб Топливо» at /), and they share one Cache Storage with
// us. Every cache of ours is named ladoga-…; nothing else is ever read or deleted (CLAUDE.md).
const isOwn = (name) => name.startsWith('ladoga-');
// Our caches only: caches.match() without a cache name would also answer from the other programs' caches.
async function ownMatch(request, options) {
  const names = (await caches.keys()).filter(isOwn).sort((a, b) => (b === VERSION) - (a === VERSION));
  for (const cacheName of names) {
    const hit = await caches.match(request, { ...options, cacheName });
    if (hit) return hit;
  }
  return undefined;
}

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    // Left by an install that failed: in the engine of Safari such a copy takes nothing any more, and every next try
    // failed too (25.12.2026). The copy in use is whole and stays.
    if (!(await caches.match('index.html', { cacheName: VERSION }))) await caches.delete(VERSION);
    const c = await caches.open(VERSION);
    await c.addAll(SHELL.map((u) => new Request(u, { cache: 'no-cache' }))); // all or nothing
    const page = await (await c.match('index.html')).text();
    if (!page.includes(`APP_VERSION = '${APP}'`)) throw new Error('the page of another release'); // published halfway: next time
    await self.skipWaiting();
  })());
});
// What is not in SHELL comes over from the release before: the depth grids (without them the shoal warnings stopped
// after every update until the next signal), the reports with the bans on going out onto the ice, the waves by the shore,
// the depth lines. Updated at home, opened on the lake: all of it must be there. The network replaces it when it can.
async function keepData() {
  const to = await caches.open(VERSION);
  const old = (await caches.keys()).filter((k) => /^ladoga-v\d+$/.test(k) && k !== VERSION).sort((a, b) => b.slice(8) - a.slice(8));
  for (const name of old) {
    const from = await caches.open(name);
    for (const req of await from.keys()) {
      const path = new URL(req.url).pathname;
      if (/\.json$/.test(path) && !isShell(path) && !(await to.match(req))) await to.put(req, await from.match(req));
    }
  }
}
self.addEventListener('activate', (event) => {
  // The region packs (ladoga-pack-*) and the saved satellite picture (ladoga-sat-*) are the user's downloads:
  // never delete them on an update. Only ladoga-… caches are deleted: without that the offline maps of «Ау»,
  // on the same address, were erased on every install and update.
  event.waitUntil(keepData().catch(() => {}).then(() => caches.keys()).then((keys) => Promise.all(keys.filter((k) => isOwn(k)
    && k !== VERSION && k !== TILE_CACHE && k !== VOICE_CACHE && !k.startsWith('ladoga-pack-') && !k.startsWith('ladoga-sat')).map((k) => caches.delete(k))))
    .then(() => self.clients.claim())
    // The pages open now are of the release before: they offer to be read again (ui.js).
    .then(() => self.clients.matchAll({ type: 'window' })).then((pages) => pages.forEach((p) => p.postMessage({ ladoga: APP }))));
});

const HERE = new URL('./', self.location).pathname;
const SHELL_PATHS = new Set(SHELL.map((u) => new URL(u, self.location).pathname));
const isShell = (path) => SHELL_PATHS.has(path);
// The program: from the copy of this release, whatever the «?v=» in the address. No copy (the phone has cleaned its
// storage) — as everything else.
async function shell(event) {
  const hit = await (await caches.open(VERSION)).match(event.request, { ignoreSearch: true });
  return hit || networkFirst(event);
}

// The network first — but no longer than NET_WAIT when a copy is saved. The time runs to the end of the file, not to its
// first byte: on a crawling signal the file began in time and never came.
function networkFirst(event) {
  const { request } = event;
  const net = fetch(request).then(async (response) => {
    if (response.ok) { const copy = response.clone(); try { await (await caches.open(VERSION)).put(request, copy); } catch { /* the phone is full */ } }
    return response;
  });
  event.waitUntil(net.catch(() => {}));
  const saved = () => ownMatch(request).then((hit) => hit || ownMatch(request, { ignoreSearch: true }));
  const late = new Promise((resolve) => { setTimeout(() => resolve(null), NET_WAIT); });
  return Promise.race([net, late]).then(
    (first) => first || saved().then((hit) => hit || net),
    () => saved().then((hit) => hit || Response.error()),
  );
}
let trimming = false;
async function trimTiles(cache) {
  if (trimming) return;
  trimming = true;
  try {
    const keys = await cache.keys();
    for (let i = 0; i < keys.length - TILE_MAX; i += 1) await cache.delete(keys[i]);
  } finally { trimming = false; }
}
async function tile(request) {
  // A tile from a downloaded region pack or from earlier browsing — whichever cache has it.
  const hit = await ownMatch(request);
  if (hit) return hit;
  const cache = await caches.open(TILE_CACHE);
  const response = await fetch(request);
  // Opaque responses are padded to megabytes in the quota; keep only CORS ones.
  if (response.ok && response.type !== 'opaque') {
    cache.put(request, response.clone());
    if (Math.random() < 0.02) trimTiles(cache);
  }
  return response;
}

// Our own chart tiles: a downloaded pack first; then what has been looked at before, at once, and a newer one is asked
// for behind it — the charts seen yesterday were missing on the lake today (25.12.2026).
async function ownTile(request) {
  const packs = (await caches.keys()).filter((k) => isOwn(k) && k !== TILE_CACHE);
  for (const cacheName of packs) {
    const hit = await caches.match(request, { cacheName });
    if (hit) return { hit };
  }
  const cache = await caches.open(TILE_CACHE), seen = await cache.match(request);
  const net = fetch(request).then((response) => {
    if (response.ok) { const copy = response.clone(); cache.put(request, copy).catch(() => {}); if (Math.random() < 0.02) trimTiles(cache); }
    return response;
  });
  return seen ? { hit: seen, later: net.catch(() => {}) } : { hit: await net };
}

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin === self.location.origin) {
    // Tile lists (only read when a region is downloaded) go straight to the network, uncached.
    if (/\.txt$/.test(url.pathname)) return;
    // The file of the voice: voice.js puts it into its own cache; from here it would lie in the phone twice.
    if (/\/voice\/[^/]+$/.test(url.pathname)) return;
    // The log receiver (the owner's statistics page with its key in the address): never into a cache.
    if (url.pathname.startsWith('/ladoga/api/')) return;
    // Chart tiles and map sheets: the saved copy first — unless the page asks for a fresh one (a region pack
    // being updated after the charts were rebuilt).
    if (/\/(tiles|overlays)\//.test(url.pathname) && !/\.json$/.test(url.pathname)) {
      if (request.cache === 'no-cache' || request.cache === 'reload') event.respondWith(fetch(request));
      else {
        const got = ownTile(request);
        event.respondWith(got.then((x) => x.hit, () => Response.error()));
        event.waitUntil(got.then((x) => x.later, () => {}));
      }
    } else if (request.destination === '' && (url.pathname === HERE || url.pathname === `${HERE}index.html`)) {
      event.respondWith(fetch(request)); // log.js looks whether a newer page is out: never from, never into the cache
    } else event.respondWith(isShell(url.pathname) ? shell(event) : networkFirst(event));
  } else if (TILE_HOSTS.test(url.hostname) || /\/\d+\/\d+\/\d+(\.png|\.jpg|\.jpeg)?$/i.test(url.pathname)) {
    event.respondWith(tile(request).catch(() => Response.error()));
  }
});

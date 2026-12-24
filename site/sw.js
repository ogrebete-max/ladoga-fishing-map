// Offline support: the app shell and data come from the cache when the lake has no signal; map tiles that
// were viewed once are kept for later (up to TILE_MAX). On a weak signal — a request that hangs rather than
// fails — the saved copy answers after NET_WAIT and the network one still refreshes the cache behind it.
const VERSION = 'ladoga-v47';
const SHELL = ['./', 'index.html', 'log.js', 'look.js', 'app.js', 'wave.js', 'content.js', 'search.js', 'tracks.js', 'retrace.js', 'geo.js', 'way.js', 'nogps.js', 'guard.js', 'ice.js', 'ui.js', 'simple.js', 'styles.css', 'looks.css', 'fonts/ptsanscaption-700-cyr.woff2', 'fonts/ptsanscaption-700-lat.woff2', 'fonts/ptserif-700i-cyr.woff2', 'fonts/ptserif-700i-lat.woff2', 'fonts/robotocondensed-700-cyr.woff2', 'fonts/robotocondensed-700-lat.woff2', 'manifest.webmanifest', 'icons/icon.svg', 'icons/icon-192.png', 'icons/icon-512.png', 'icons/icon-maskable-512.png',
  'vendor/leaflet.js', 'vendor/leaflet.css', 'vendor/leaflet-rotate.js', 'vendor/leaflet.markercluster.js', 'vendor/MarkerCluster.css', 'vendor/leaflet-heat.js',
  'data/points.json', 'data/context.json', 'data/reeds.json', 'tiles/depth_cover.json', 'tiles/charts_cover.json', 'data/depth_dangers.json'];
const TILE_CACHE = 'ladoga-tiles-v1';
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
  event.waitUntil(caches.open(VERSION).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting()));
});
// The depth grids (7 MB, not in SHELL) come over from the release before: without them the shoal warnings stopped after
// every update until the next signal. The network copy replaces them as soon as there is one.
async function keepDepth() {
  const to = await caches.open(VERSION);
  for (const name of (await caches.keys()).filter((k) => /^ladoga-v\d+$/.test(k) && k !== VERSION)) {
    const from = await caches.open(name);
    for (const req of await from.keys()) {
      if (/\/data\/(depth\/|depth_grid\.json)/.test(req.url) && !(await to.match(req))) await to.put(req, await from.match(req));
    }
  }
}
self.addEventListener('activate', (event) => {
  // The region packs (ladoga-pack-*) and the saved satellite picture (ladoga-sat-*) are the user's downloads:
  // never delete them on an update. Only ladoga-… caches are deleted: without that the offline maps of «Ау»,
  // on the same address, were erased on every install and update.
  event.waitUntil(keepDepth().catch(() => {}).then(() => caches.keys()).then((keys) => Promise.all(keys.filter((k) => isOwn(k)
    && k !== VERSION && k !== TILE_CACHE && !k.startsWith('ladoga-pack-') && !k.startsWith('ladoga-sat')).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});

// The network first, so a new release shows at once — but no longer than NET_WAIT when a copy is saved.
function networkFirst(event) {
  const { request } = event;
  let stored = Promise.resolve();
  const net = fetch(request).then((response) => {
    if (response.ok) { const copy = response.clone(); stored = caches.open(VERSION).then((c) => c.put(request, copy)); }
    return response;
  });
  event.waitUntil(net.then(() => stored, () => {}).catch(() => {}));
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

self.addEventListener('fetch', (event) => {
  const { request } = event;
  if (request.method !== 'GET') return;
  const url = new URL(request.url);
  if (url.origin === self.location.origin) {
    // Tile lists (only read when a region is downloaded) go straight to the network, uncached.
    if (/\.txt$/.test(url.pathname)) return;
    // The log receiver (the owner's statistics page with its key in the address): never into a cache.
    if (url.pathname.startsWith('/ladoga/api/')) return;
    // Chart tiles and map sheets: the saved copy first — unless the page asks for a fresh one (a region pack
    // being updated after the charts were rebuilt).
    if (/\/(tiles|overlays)\//.test(url.pathname) && !/\.json$/.test(url.pathname)) {
      if (request.cache === 'no-cache' || request.cache === 'reload') event.respondWith(fetch(request));
      else event.respondWith(ownMatch(request).then((hit) => hit || fetch(request)));
    } else event.respondWith(networkFirst(event));
  } else if (TILE_HOSTS.test(url.hostname) || /\/\d+\/\d+\/\d+(\.png|\.jpg|\.jpeg)?$/i.test(url.pathname)) {
    event.respondWith(tile(request).catch(() => Response.error()));
  }
});

#!/usr/bin/env python3
"""Shared address: «Ладога» must not delete or read another program's caches. deploy_vps.sh runs this before it
publishes.

On the live server «Ау» (/les/) and «Ладога» (/ladoga/) come from one origin, so they share one Cache Storage. The
script serves site/ at /ladoga/ from its own little server (nothing is copied, nothing leaves this PC) and walks the
two ways a phone gets the worker: an update over the old v44 (fixtures/sw-v44.js, which erased every cache but its
own) and a fresh install on a phone that already has «Ау». Then the server goes away: the app must still open, a tile
of a downloaded area must come, and nothing may be answered from «Ау»'s caches.

  python scripts/qa/storage_isolation.py              # checks site/sw.js
  python scripts/qa/storage_isolation.py --sw FILE    # another worker; fixtures/sw-v44.js must FAIL
Exit code 1 if anything is wrong.
"""
import argparse
import re
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlsplit

from playwright.sync_api import sync_playwright
import quiet  # noqa: F401 — no sound from tests

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / 'site'
OLD = Path(__file__).resolve().parent / 'fixtures' / 'sw-v44.js'
TYPES = {'.js': 'text/javascript', '.html': 'text/html; charset=utf-8', '.css': 'text/css', '.json': 'application/json',
         '.webmanifest': 'application/manifest+json', '.svg': 'image/svg+xml', '.png': 'image/png'}
WORKER = {'file': None}  # which sw.js the server hands out now

# What «Ау» keeps, and what «Ладога» had before the update. LEAK entries sit in «Ау»'s caches under addresses that
# «Ладога» asks for: it must never answer with them.
AU = [('au-v43', '/les/index.html', 'au-app'), ('au-pack', '/les/tiles/1/1/1.png', 'au-map'), ('au-seen', '/les/seen.json', 'au-seen')]
LEAK = [('au-pack', '/ladoga/tiles/charts/99/2/2.png', 'AU-LEAK'), ('au-v43', '/ladoga/data/leak.json', 'AU-LEAK'),
        ('au-pack', 'https://tiles.invalid/5/1/1.png', 'AU-LEAK')]
OURS = [('ladoga-v43', '/ladoga/app.js', 'old-app'), ('ladoga-pack-v1', '/ladoga/tiles/charts/99/1/1.png', 'PACK-TILE'),
        ('ladoga-sat-snap', '/ladoga/snapshot.jpg', 'SNAP')]

SEED = """async (entries) => { for (const [name, url, body] of entries) await (await caches.open(name)).put(url, new Response(body)); }"""
READ = """async (entries) => { const out = []; const names = await caches.keys();
  for (const [name, url] of entries) { const hit = names.includes(name) && await (await caches.open(name)).match(url); out.push(hit ? await hit.text() : null); }
  return { names, out }; }"""
REGISTER = """async () => { const reg = await navigator.serviceWorker.register('sw.js'); await navigator.serviceWorker.ready;
  for (let i = 0; i < 300 && !(reg.active && reg.active.state === 'activated' && navigator.serviceWorker.controller); i++) await new Promise((r) => setTimeout(r, 100));
  return !!navigator.serviceWorker.controller; }"""
UPDATE = """async (version) => { const reg = await navigator.serviceWorker.getRegistration(); await reg.update();
  for (let i = 0; i < 600; i++) {
    if ((await caches.keys()).includes(version) && !reg.installing && !reg.waiting && reg.active.state === 'activated') return true;
    await new Promise((r) => setTimeout(r, 100));
  }
  return false; }"""
FETCH = """async (url) => { try { const r = await fetch(url); return await r.text(); } catch (e) { return 'NETWORK-ERROR'; } }"""


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, body, ctype, code=200):
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-cache')
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = unquote(urlsplit(self.path).path)
        if path == '/les/':
            return self.reply('<!doctype html><title>Ау</title>au'.encode(), TYPES['.html'])
        if not path.startswith('/ladoga/'):
            return self.reply(b'not found', 'text/plain', 404)
        rel = path[len('/ladoga/'):] or 'index.html'
        file = WORKER['file'] if rel == 'sw.js' else (SITE / rel).resolve()
        if not file.is_file() or (rel != 'sw.js' and SITE.resolve() not in file.parents):
            return self.reply(b'not found', 'text/plain', 404)
        return self.reply(file.read_bytes(), TYPES.get(file.suffix, 'application/octet-stream'))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--sw', default=str(SITE / 'sw.js'), help='the service worker under test')
    new = Path(ap.parse_args().sw).resolve()
    version = re.search(r"const VERSION = '([^']+)'", new.read_text(encoding='utf-8')).group(1)
    wrong = []

    def check(ok, text):
        print(('  ok    ' if ok else '  WRONG ') + text)
        if not ok:
            wrong.append(text)

    def check_caches(page, gone):
        got = page.evaluate(READ, [[n, u] for n, u, _ in AU + OURS[1:]])
        for (name, url, body), text in zip(AU + OURS[1:], got['out']):
            check(text == body, f'{name} keeps {url}')
        check(version in got['names'], f'{version} is there')
        for name in gone:
            check(name not in got['names'], f'{name} is deleted')

    server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f'http://127.0.0.1:{server.server_address[1]}'

    with sync_playwright() as pw:
        # No other host resolves: nothing leaves this PC, the worker's own requests included.
        browser = pw.chromium.launch(args=['--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE 127.0.0.1'])

        def phone():
            context = browser.new_context()
            page = context.new_page()
            page.goto(f'{base}/les/')
            return context, page

        print('1. Update over the old «Ладога» (v44), «Ау» installed after it')
        context, page = phone()
        WORKER['file'] = OLD
        page.goto(f'{base}/ladoga/')
        check(page.evaluate(REGISTER), 'the old worker is in charge')
        page.evaluate(SEED, AU + OURS)
        WORKER['file'] = new
        if version != 'ladoga-v44':  # the old worker against itself: the same bytes, no update to wait for
            check(page.evaluate(UPDATE, version), 'the new worker took over')
        check_caches(page, ['ladoga-v43'] + (['ladoga-v44'] if version != 'ladoga-v44' else []))
        context.close()

        print('2. Fresh install of «Ладога» on a phone that has «Ау»')
        context, page = phone()
        page.evaluate(SEED, AU + OURS)
        page.goto(f'{base}/ladoga/')
        check(page.evaluate(REGISTER), 'the worker is in charge')
        check_caches(page, ['ladoga-v43'])

        print('3. No network')
        page.evaluate(SEED, AU + LEAK)
        server.shutdown()
        server.server_close()
        page.goto(f'{base}/ladoga/')
        check('Ладога' in page.title(), 'the app opens without the network')
        check(page.evaluate(FETCH, 'tiles/charts/99/1/1.png') == 'PACK-TILE', 'a tile of the downloaded area comes')
        for url in ('tiles/charts/99/2/2.png', 'data/leak.json', 'https://tiles.invalid/5/1/1.png'):
            check(page.evaluate(FETCH, url) != 'AU-LEAK', f'{url} is not answered from a cache of «Ау»')
        context.close()
        browser.close()

    print(f'\n{"FAILED: " + str(len(wrong)) + " wrong" if wrong else "all right"} ({new.name}, {version})')
    sys.exit(1 if wrong else 0)


if __name__ == '__main__':
    try:
        sys.stdout.reconfigure(encoding='utf-8', errors='replace')
    except Exception:  # noqa: BLE001
        pass
    main()

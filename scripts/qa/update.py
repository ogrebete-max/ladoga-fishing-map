"""Updating: a release reaches the phone whole, on any signal, and nothing of the person's or of the ice bans is lost.

  python scripts/qa/update.py --part 1..7 [--engine webkit] [--shots DIR]

A server of its own on 127.0.0.1 with the real service worker: the releases before (from git), this one (site/) and a
made-up next one. Nothing goes outside. (Found 25.12.2026: with the signal waking up 4–6 s after the start the old page
got new scripts — a dead map and an empty SOS sheet.)
"""
import argparse
import contextlib
import http.server
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import unquote, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import quiet  # noqa: E402,F401
from playwright.sync_api import sync_playwright  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("--part", type=int, default=0)
ap.add_argument("--shots", default="")
ap.add_argument("--engine", default="chromium", choices=["chromium", "webkit"])  # webkit — the engine of Safari
args = ap.parse_args()
sys.stdout.reconfigure(encoding="utf-8")
ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
NOW = int(re.search(r"VERSION = 'ladoga-v(\d+)'", (SITE / "sw.js").read_text(encoding="utf-8")).group(1))
PAGE = int(re.search(r"APP = '(\d+)'", (SITE / "sw.js").read_text(encoding="utf-8")).group(1))
TYPES = {".js": "text/javascript", ".html": "text/html", ".css": "text/css", ".json": "application/json", ".geojson": "application/json", ".svg": "image/svg+xml",
         ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg", ".woff2": "font/woff2", ".txt": "text/plain", ".webmanifest": "application/manifest+json"}
bad = []


def git(*a):
    return subprocess.run(["git", "-C", str(ROOT), *a], capture_output=True, check=False).stdout


def rev_of(version):
    for rev in git("log", "--format=%h", "-40", "HEAD", "--", "site/sw.js").decode().split():
        if f"VERSION = 'ladoga-v{version}'".encode() in git("show", f"{rev}:site/sw.js"):
            return rev
    sys.exit(f"no release v{version} in git")


def check(ok, what, got=""):
    print(f"  {'ok   ' if ok else 'WRONG'} {what}" + ("" if ok else f"\n        {str(got)[:600]}"))
    if not ok:
        bad.append(what)


class Server:
    def __init__(self, version):
        self.version, self.gate, self.lat, self.down, self.over, self.revs, self.kept = version, 0, 0, False, {}, {}, {}
        me = self

        class H(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *a):
                pass

            def handle(self):
                with contextlib.suppress(OSError):
                    super().handle()

            def do_GET(self):
                path = unquote(urlsplit(self.path).path)
                while time.time() < me.gate:
                    time.sleep(0.05)
                time.sleep(me.lat)
                body = None if me.down or not path.startswith("/ladoga/") else me.file(path[8:] or "index.html")
                if me.down:
                    self.close_connection = True
                    self.connection.close()
                    return
                self.send_response(200 if body is not None else 404)
                self.send_header("Content-Type", TYPES.get(Path(path).suffix or ".html", "application/octet-stream"))
                self.send_header("Cache-Control", "no-cache")
                self.send_header("Content-Length", str(len(body or b"")))
                self.end_headers()
                self.wfile.write(body or b"")

        self.http = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.http.daemon_threads = True
        self.port = self.http.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}/ladoga/"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def file(self, rel):
        v = self.version
        if rel in self.over:
            return self.over[rel]
        if (v, rel) in self.kept:
            return self.kept[v, rel]
        if v < NOW and not rel.startswith(("tiles/", "overlays/")):
            body = git("show", f"{self.revs.setdefault(v, rev_of(v))}:site/{rel}") or None
        else:
            f = SITE / rel
            body = f.read_bytes() if f.is_file() else None
        if body and v > NOW and rel in ("sw.js", "index.html", "log.js"):
            body = (body.replace(f"'ladoga-v{NOW}'".encode(), f"'ladoga-v{v}'".encode()).replace(f"APP = '{PAGE}'".encode(), f"APP = '{PAGE + 1}'".encode())
                    .replace(f"APP_VERSION = '{PAGE}'".encode(), f"APP_VERSION = '{PAGE + 1}'".encode()).replace(f"?v={PAGE}".encode(), f"?v={PAGE + 1}".encode())
                    .replace(f"CODE_VERSION = '{PAGE}'".encode(), f"CODE_VERSION = '{PAGE + 1}'".encode()))
        if body and rel == "ui.js":
            # The program looks for its updates on https only. Here it does so at the very same moment as in the phone: started
            # on «load» by the test it began to listen too late, and now and then the word of the new release was missed.
            body = body.replace(b"&& location.protocol === 'https:') programUpdates();", b") programUpdates();")
        if body and rel.endswith(".js") and "/" not in rel and rel != "sw.js":
            body += f"\n;(window.__ver = window.__ver || {{}})['{rel}'] = {v};\n".encode()
        if body and rel == "index.html":
            body = body.replace(b"<body", f'<body data-ver="{v}"'.encode(), 1)
        self.kept[v, rel] = body
        return body


REPORTS = {"generated": "2026-12-25T00:00:00Z", "reports": [{"lat": 60.21, "lon": 32.05, "kind": "fishing", "date": "2026-12-20", "title": "Свежий улов", "fish": ["окунь"], "url": "https://example.org/1", "src": "t", "sid": "1"}]}
LIVE = {"generated": "2026-12-25T00:00:00Z", "level": {"depth_correction": {"m": -0.7}}}
FRESH = {"checked": "2026-12-25", "notices": [{"topic": "ice", "place": "Кобона", "date": "2026-12-10", "title": "О запрете выхода на лёд", "url": "https://example.org/2"}]}


def start(pw, version):
    s = Server(version)
    for name, body in (("data/reports.json", {**REPORTS, "fresh": FRESH}), ("data/live.json", LIVE)):
        s.over[name] = json.dumps(body, ensure_ascii=False).encode()
    b = pw.webkit.launch() if args.engine == "webkit" else pw.chromium.launch(args=[f"--host-resolver-rules=MAP * 127.0.0.1:{s.port}, EXCLUDE 127.0.0.1"])
    ctx = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, locale="ru-RU", timezone_id="Europe/Moscow",
                        geolocation={"latitude": 60.105, "longitude": 32.316, "accuracy": 6}, permissions=["geolocation"])
    ctx.add_init_script("addEventListener('load', () => { if (typeof programUpdates !== 'function') navigator.serviceWorker.register('sw.js'); })")  # the releases before programUpdates
    return s, b, ctx


def page_on(s, ctx, wait="commit"):
    page = ctx.new_page()
    page.errs = []
    page.on("pageerror", lambda e: page.errs.append(str(e)[:160]))
    with contextlib.suppress(Exception):
        page.goto(s.base, wait_until=wait, timeout=30000)
    return page


READY = "typeof trk !== 'undefined' && typeof state !== 'undefined' && state.M && state.M.length > 0 && typeof openSos === 'function'"


def ready(page, sec=20):
    try:
        page.wait_for_function(READY, timeout=sec * 1000)
        return True
    except Exception:  # noqa: BLE001
        return False


def whole(page):
    """The number of the page and of all its scripts."""
    return page.evaluate("() => [+document.body.dataset.ver, ...new Set(Object.values(window.__ver || {}))]")


def worker(page, version, sec=25):
    end = time.time() + sec
    while time.time() < end:
        with contextlib.suppress(Exception):
            if page.evaluate("async (n) => { const r = await navigator.serviceWorker.getRegistration(); return (await caches.keys()).filter((k) => /^ladoga-v/.test(k)).join() === n && r.active?.state === 'activated' && !r.installing && !r.waiting; }", f"ladoga-v{version}"):
                return True
        time.sleep(0.2)
    return False


def shot(page, name):
    if args.shots:
        page.screenshot(path=f"{args.shots}/update_{name}.png")


def part1(pw):
    late_signal(pw, 1, NOW - 1, (4, 6.5))


def part6(pw):
    late_signal(pw, 6, NOW - 2, (2.5, 5))


def late_signal(pw, n, old, waits):
    print(f"{n}. From v{old}, the signal wakes up some seconds after the start")
    for wait in waits:
        s, b, ctx = start(pw, old)
        page = page_on(s, ctx, "load")
        ready(page)
        worker(page, old)
        page.reload()
        ready(page)
        page.close()
        s.version, s.lat, s.gate = NOW, 0.1, time.time() + wait
        page = page_on(s, ctx)
        time.sleep(wait + 3)
        ok = ready(page)
        got = whole(page) if ok else page.errs[:3]
        check(ok and got[0] == got[1], f"v{old}, {wait} s: opens whole, the old one or the new one", got)
        # On a slow computer the release is put into the phone longer than that: it comes by itself, by «Обновить» — or with
        # the next opening. (01.01.2027: now and then Chromium leaves the new worker, all of it saved, waiting beside the old
        # one, which holds no request any more; the page goes on whole on the old release, the next opening is the new one.)
        t0 = time.time()
        while ok and got != [NOW, NOW] and time.time() - t0 < 30:
            page.wait_for_timeout(500)
            try:
                page.evaluate("[...document.querySelectorAll('button')].find((b) => b.innerText.trim() === 'Обновить' && b.getClientRects().length)?.click()")
                ready(page)
                got = whole(page)
            except Exception:  # the page is being read again just now
                pass
        how = "while it is open"
        if ok and got != [NOW, NOW]:
            check(got == [old, old], f"v{old}, {wait} s: waiting, the old one is whole", got)
            page.close()
            time.sleep(1)
            page = page_on(s, ctx)
            ok, how = ready(page), "with the next opening"
            got = whole(page) if ok else page.errs[:3]
        check(ok and got == [NOW, NOW], f"v{old}, {wait} s: v{NOW} and all of it, {how}", [got, round(time.time() - t0, 1)])
        if ok:
            check(page.evaluate("() => { closeAll(); openSos(); return document.querySelectorAll('#modal a[href^=\"tel:\"]').length; }") > 3, "SOS has its telephones")
        b.close()


def part2(pw):
    print(f"2. The next release (v{NOW + 1}) while this one is in the phone")
    s, b, ctx = start(pw, NOW)
    page = page_on(s, ctx, "load")
    ready(page)
    check(worker(page, NOW), f"v{NOW} is in the phone")
    page.close()
    s.version = NOW + 1
    page = page_on(s, ctx)
    check(ready(page), "opens at once")
    ok = worker(page, NOW + 1)
    page.wait_for_timeout(2500)
    ready(page)
    check(ok and whole(page) == [NOW + 1, NOW + 1], "nothing touched yet: the page is read again by itself, whole", whole(page))
    b.close()
    s, b, ctx = start(pw, NOW)
    page = page_on(s, ctx, "load")
    ready(page)
    worker(page, NOW)
    page.evaluate("showPage('today')")
    s.version = NOW + 1
    page.evaluate("async () => { const r = await navigator.serviceWorker.getRegistration(); await r.update(); }")
    worker(page, NOW + 1)
    page.wait_for_timeout(800)
    check(whole(page) == [NOW, NOW] and page.evaluate("topLayer()?.kind") == "page", "someone is reading: nothing is taken from under their eyes", whole(page))
    page.evaluate("closeAll()")
    page.wait_for_timeout(500)
    check("Вышло обновление" in page.evaluate("document.querySelector('#hint').innerText"), "it is offered on the map", page.evaluate("document.querySelector('#hint').innerText"))
    shot(page, "offer")
    page.evaluate("[...document.querySelectorAll('#hint button')].find((x) => /Обновить/.test(x.innerText)).click()")
    page.wait_for_timeout(1500)
    ready(page)
    check(whole(page) == [NOW + 1, NOW + 1], "«Обновить»: the new one, whole", whole(page))
    b.close()


def part3(pw):
    print("3. Updated at home, opened once; on the lake without a signal: the bans, the reports, the charts looked at")
    s, b, ctx = start(pw, NOW - 1)
    page = page_on(s, ctx, "load")
    ready(page)
    worker(page, NOW - 1)
    page.reload()
    ready(page)
    page.evaluate("() => { depthAt({ lat: 60.167, lon: 32.325 }); }")  # a depth asked for there: its file is in the phone
    # Its file comes in a second or two; on a busy computer later (v50 says nothing before it, v49 guessed by the lines).
    with contextlib.suppress(Exception):
        page.wait_for_function("depthAt({ lat: 60.167, lon: 32.325 })", timeout=20000)
    page.wait_for_timeout(1000)
    check(bool(page.evaluate("depthAt({ lat: 60.167, lon: 32.325 })")), "the release before: a depth was looked at")
    page.close()
    s.version = NOW
    page = page_on(s, ctx, "load")
    ready(page)
    check(worker(page, NOW), "the update is in the phone")
    page.evaluate("performance.clearResourceTimings()")
    page.evaluate("map.setView([60.13, 32.33], 13, { animate: false })")
    page.wait_for_timeout(3000)
    seen = page.evaluate("performance.getEntriesByType('resource').filter((e) => /\\/ladoga\\/tiles\\/.*\\.(webp|png|jpg)/.test(e.name)).map((e) => e.name)")
    page.close()
    s.down = True
    t0 = time.time()
    page = page_on(s, ctx)
    ok = ready(page)
    took = time.time() - t0
    page.wait_for_timeout(1500)
    check(ok and whole(page) == [NOW, NOW] and took < 6, f"opens without a signal ({took:.1f} s)", [whole(page), took])
    check(page.evaluate("state.R.some((r) => r.title === 'Свежий улов')"), "the reports of the collector are there")
    n = page.evaluate("async (urls) => { let n = 0; for (const u of urls) { const r = await fetch(u).catch(() => null); if (r?.ok) n += 1; } return n; }", seen[:12])
    page.evaluate("() => { depthAt({ lat: 60.167, lon: 32.325 }); }")
    page.wait_for_timeout(2500)
    d = page.evaluate("depthAt({ lat: 60.167, lon: 32.325 })")
    check(bool(d) and (d.get("value") or d.get("max") or 0) > 0, "the depths are there: the shoal warnings work", d)
    check(len(seen) > 0 and n == len(seen[:12]), f"the charts looked at before are there ({n} of {len(seen[:12])})")
    b.close()


def part7(pw):
    print("7. Installed at home, not one depth looked at; on the lake without a signal: the depths of every sheet")
    from depth_check import Grid
    grid = Grid()
    s, b, ctx = start(pw, NOW)
    page = page_on(s, ctx, "load")
    ready(page)
    worker(page, NOW)
    held = "async () => { let n = 0; for (const k of (await caches.keys()).filter((x) => /^ladoga-v/.test(x))) n += (await (await caches.open(k)).keys()).filter((r) => /data\\/depth(\\/depth_\\d+|_grid)\\.json/.test(r.url)).length; return n; }"
    want = 1 + len(json.loads((SITE / "data/depth_grid.json").read_text(encoding="utf-8"))["files"])
    n = 0
    for _ in range(40):
        n = page.evaluate(held)
        if n >= want:
            break
        page.wait_for_timeout(1000)
    check(n == want, f"the sheets of depths came by themselves ({n} of {want})", n)
    page.close()
    s.down = True
    page = page_on(s, ctx)
    ready(page)
    page.wait_for_timeout(1500)
    for name, lat, lon in (("the open water", 60.167, 32.325), ("the bay of Volkhov", 60.20, 32.45), ("the bay of Svir", 60.55, 32.75), ("Petrokrepost", 59.99, 31.20), ("Kobona", 60.08, 31.45), ("the west", 60.10, 31.30)):
        real = grid.depth(lat, lon)
        with contextlib.suppress(Exception):
            page.wait_for_function(f"depthAt({{ lat: {lat}, lon: {lon} }})", timeout=6000)
        d = page.evaluate(f"depthAt({{ lat: {lat}, lon: {lon} }})")
        got = d and d.get("value")
        check(real is not None and got is not None and (got <= real + 0.3 if d.get("danger") else abs(got - real) <= 0.3), f"{name}: {got} m, by the chart {None if real is None else round(real, 1)}", d)
    b.close()


def part4(pw):
    print("4. A crawling signal: every answer takes 3 s")
    s, b, ctx = start(pw, NOW)
    page = page_on(s, ctx, "load")
    ready(page)
    worker(page, NOW)
    page.reload()
    ready(page)
    page.wait_for_timeout(1500)
    page.close()
    s.lat = 3
    t0 = time.time()
    page = page_on(s, ctx)
    ok = ready(page)
    took = time.time() - t0
    check(ok and took < 4, f"the points are on the map in {took:.1f} s", took)
    b.close()
    print("   Published halfway: the new worker, the page of the old release")
    s, b, ctx = start(pw, NOW)
    page = page_on(s, ctx, "load")
    ready(page)
    worker(page, NOW)
    old_page = s.file("index.html")
    s.version = NOW + 1
    s.over["index.html"] = old_page
    page.evaluate("async () => { const r = await navigator.serviceWorker.getRegistration(); await r.update().catch(() => {}); }")
    page.wait_for_timeout(4000)
    page.reload()
    check(ready(page) and whole(page) == [NOW, NOW], f"stays with v{NOW}, whole", whole(page))
    del s.over["index.html"]
    page.reload()
    ready(page)
    ok = worker(page, NOW + 1)
    page.wait_for_timeout(2500)
    page.reload()
    ready(page)
    check(ok and whole(page) == [NOW + 1, NOW + 1], "published to the end: updated", whole(page))
    b.close()


def part5(pw):
    print("5. Two windows with one track; the server falls silent in the middle of a download")
    s, b, ctx = start(pw, NOW)
    one = page_on(s, ctx, "load")
    ready(one)
    add = "(n) => { for (let i = 0; i < n; i++) { const g = trk.cur.segs[trk.cur.segs.length - 1]; g.push([60.1 + g.length * 1e-4, 32.3, Date.now(), 5, 2]); trk.dirty += 1; } }"
    one.evaluate("startRec()")
    one.evaluate(add, 12)
    one.evaluate("saveCurTrack(true)")
    one.wait_for_timeout(500)
    two = page_on(s, ctx, "load")
    ready(two)
    one.evaluate(add, 14)
    one.evaluate("(async () => { const t = trk.cur; t.state = 'done'; t.name = 'День на Волхове'; trk.cur = null; await trackStore.put(t); })()")
    one.wait_for_timeout(500)
    two.evaluate("(async () => { const t = trk.cur; t.state = 'done'; t.name = 'Другое имя'; trk.cur = null; await trackStore.put(t); })()")
    two.wait_for_timeout(500)
    got = one.evaluate("(async () => { const l = await trackStore.all(); return l.map((t) => [t.name, t.segs.flat().length, t.state]); })()")
    check(len(got) == 1 and got[0][0] == "День на Волхове" and got[0][1] >= 26, "the finished track is not cut by the other window", got)
    two.close()
    one.evaluate("window.__done = false; runPacks(PACKS.slice(0, 2).map((p) => p.id)).then(() => { window.__done = true; }); 0")  # the satellite's server is out of reach here: our charts must come all the same
    one.wait_for_function("offline.progress && offline.progress.done > 60", timeout=20000, polling=20)
    s.gate = time.time() + 60
    one.wait_for_timeout(1500)
    before = one.evaluate("!!offline.running")
    one.evaluate("offline.cancel = true; offline.stops?.forEach((x) => x.abort())")
    one.wait_for_timeout(1500)
    check(before is True and one.evaluate("window.__done && !offline.running"), "«Пауза» stops a download that hangs", [before, one.evaluate("[window.__done, offline.running]")])
    s.gate = 0
    b.close()


with sync_playwright() as pw:
    for n, f in ((1, part1), (2, part2), (3, part3), (4, part4), (5, part5), (6, part6), (7, part7)):
        if args.part in (0, n):
            f(pw)
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG")
sys.exit(1 if bad else 0)

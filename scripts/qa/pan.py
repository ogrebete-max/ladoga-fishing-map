"""The finger moves the map and the map stays where the finger left it: every zoom, turned or not, phone and PC,
after «Где я» and the compass, in the navigator. (24.12.2026, iPhone: at a small zoom the map jumped back.)

  python scripts/qa/pan.py --part 1..6 [--engine webkit] [--code DIR]
"""
import argparse
import functools
import http.server
import pathlib
import sys
import threading

from playwright.sync_api import sync_playwright
import quiet  # noqa: F401 — no sound from tests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ap = argparse.ArgumentParser()
ap.add_argument("--site", default=str(pathlib.Path(__file__).resolve().parents[2] / "site"))
ap.add_argument("--part", type=int, default=0)
ap.add_argument("--code", default="")  # a folder with other index.html, *.js, *.css over the same data: an earlier version
ap.add_argument("--engine", default="chromium", choices=["chromium", "webkit"])  # webkit — the engine of Safari
args = ap.parse_args()


class H(http.server.SimpleHTTPRequestHandler):
    def translate_path(self, path):
        own = pathlib.Path(args.code or args.site) / (path.split("?")[0].lstrip("/") or "index.html")
        return str(own) if own.is_file() else super().translate_path(path)

    def log_message(self, *a):
        pass

    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=args.site))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}/"
bad = []


def check(ok, what, got=""):
    print(f"  {'ok   ' if ok else 'WRONG'} {what}" + (f"  → {got}" if got != "" and not ok else ""))
    if not ok:
        bad.append(what)


# A finger as the page sees it: Safari has no way to send a real one from outside.
FINGER = """async ([x0, y0, dx, dy, n]) => {
  const el = document.elementFromPoint(x0, y0), wait = (t) => new Promise((r) => setTimeout(r, t));
  const touch = (type, x, y) => { const e = new Event(type, { bubbles: true, cancelable: true }), t = { identifier: 1, target: el, clientX: x, clientY: y, pageX: x, pageY: y, screenX: x, screenY: y };
    e.touches = e.targetTouches = type === 'touchend' ? [] : [t]; e.changedTouches = [t]; el.dispatchEvent(e); };
  const ptr = (type, x, y) => el.dispatchEvent(new PointerEvent(type, { bubbles: true, cancelable: true, pointerId: 5, pointerType: 'touch', isPrimary: true, clientX: x, clientY: y, buttons: type === 'pointerup' ? 0 : 1 }));
  const at = () => { const q = map.latLngToContainerPoint(window.__ref); return [q.x, q.y]; };
  window.__ref = map.containerPointToLatLng([x0, y0]); const a = at();
  ptr('pointerdown', x0, y0); touch('touchstart', x0, y0);
  for (let i = 1; i <= n; i++) { const x = x0 + dx * i / n, y = y0 + dy * i / n; ptr('pointermove', x, y); touch('touchmove', x, y); await wait(16); }
  await wait(120); const h = at(); ptr('pointerup', x0 + dx, y0 + dy); touch('touchend', x0 + dx, y0 + dy);
  await wait(500); const e = at(); return [h[0] - a[0], h[1] - a[1], e[0] - a[0], e[1] - a[1]].map(Math.round); }"""


def page_on(b, pw, device="iPhone 13", size=None, scheme="light"):
    conf = {k: v for k, v in pw.devices[device].items() if k != "default_browser_type"} if device else {}
    if size:
        conf["viewport"] = size
    conf["device_scale_factor"] = 1
    ctx = b.new_context(**conf, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block", color_scheme=scheme)
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.add_init_script("localStorage.getItem('ladoga-settings') || localStorage.setItem('ladoga-settings', '{\"voice\":false}')")
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0", timeout=60000)
    page.evaluate("""() => { gps.src = () => ({ watchPosition: () => 7, getCurrentPosition() {}, clearWatch() {} }); geo.watchId = 7;
      window.__fix = (la, lo, acc = 30, v = 0, h = null) => onFix({ coords: { latitude: la, longitude: lo, accuracy: acc, speed: v, heading: h }, timestamp: Date.now() }); }""")
    page.wait_for_timeout(400)
    page.evaluate("closeAll(); document.querySelector('#toast').hidden = true")
    return ctx, page


def pull(page, what, moves=((90, 0), (-90, 0), (0, 120), (0, -120), (70, -90)), real=None, still=False):
    """Pulls the map several ways; it must go with the finger and stay there."""
    w, h = page.evaluate("[innerWidth, innerHeight]")
    x, y = w // 2, h // 2
    got = []
    for dx, dy in moves:
        if real:
            page.evaluate("([x, y]) => { window.__ref = map.containerPointToLatLng([x, y]); }", [x, y])
            at = "(() => { const q = map.latLngToContainerPoint(window.__ref); return [q.x, q.y]; })()"
            real("down", x, y)
            a = page.evaluate(at)  # from the touch on: a second before it the map may still be following the man
            if still and not got:
                page.wait_for_timeout(300)
                b = page.evaluate(at)
                if max(abs(b[0] - a[0]), abs(b[1] - a[1])) > 1:
                    got.append(f"under a finger that lies still it moved by {b[0] - a[0]:.0f},{b[1] - a[1]:.0f}")
                a = b
            for i in range(1, 7):
                real("move", x + dx * i / 6, y + dy * i / 6)
                page.wait_for_timeout(16)
            page.wait_for_timeout(120)
            hh = page.evaluate(at)
            real("up", x + dx, y + dy)
            page.wait_for_timeout(500)
            e = page.evaluate(at)
            r = [round(hh[0] - a[0]), round(hh[1] - a[1]), round(e[0] - a[0]), round(e[1] - a[1])]
        else:
            r = page.evaluate(FINGER, [x, y, dx, dy, 6])
        if max(abs(r[0] - dx), abs(r[1] - dy), abs(r[2] - dx), abs(r[3] - dy)) > 6:
            got.append(f"finger {dx},{dy}: held {r[0]},{r[1]}, left {r[2]},{r[3]}")
    check(not got, f"{what}: the map goes with the finger and stays", got)


def touch_of(ctx, page):
    cdp = ctx.new_cdp_session(page)
    kind = {"down": "touchStart", "move": "touchMove", "up": "touchEnd"}
    return lambda t, x, y: cdp.send("Input.dispatchTouchEvent", {"type": kind[t], "touchPoints": [] if t == "up" else [{"x": x, "y": y}]})


def mouse_of(page):
    def do(t, x, y):
        page.mouse.move(x, y)
        if t != "move":
            getattr(page.mouse, t)()
    return do


def zooms(page, real, zs, turns):
    for z in zs:
        for t in turns:
            page.evaluate("([z, t]) => { map.stop(); map.setBearing(t); map.setView([60.2, 32.0], z, { animate: false }); }", [z, t])
            page.wait_for_timeout(60)
            pull(page, f"zoom {z}, turned {t}°", ((90, 0), (0, 120), (-70, -90)), real)


def part1(b, pw):
    print("1. A phone: as opened, «Мой район», every small zoom, turned and not")
    ctx, page = page_on(b, pw)
    real = touch_of(ctx, page) if args.engine == "chromium" else None
    pull(page, "as opened", real=real)
    page.evaluate("document.getElementById('btnHome').click()")
    page.wait_for_timeout(500)
    pull(page, "«Мой район»", real=real)
    zooms(page, real, (8, 9), (0, 45, 90, 180, 323))
    ctx.close()


def part2(b, pw):
    print("2. A phone: larger zooms, turned and not")
    ctx, page = page_on(b, pw)
    zooms(page, touch_of(ctx, page) if args.engine == "chromium" else None, (10, 12, 15), (0, 45, 180, 323))
    ctx.close()


def part3(b, pw):
    print("3. As the owner did: at home near the edge, «Где я» twice (the compass turns the map), then the finger")
    ctx, page = page_on(b, pw, scheme="dark")
    real = touch_of(ctx, page) if args.engine == "chromium" else None
    page.evaluate("__fix(60.12, 30.42); setFollow('north')")
    page.wait_for_timeout(700)
    for z in (15, 11, 8):
        page.evaluate("(z) => { if (geo.follow === 'free') setFollow('north'); map.setZoom(z, { animate: false }); }", z)
        page.wait_for_timeout(300)
        page.evaluate("setFollow('compass'); map.setBearing(230); placeBoat(null, false)")
        page.wait_for_timeout(200)
        box = page.evaluate("(() => { const q = map.latLngToContainerPoint([60.12, 30.42]), s = map.getSize(); return [q.x > 0 && q.x < s.x && q.y > 0 && q.y < s.y, geo.follow]; })()")
        check(box == [True, "compass"], f"zoom {z}: the map stands on the man", box)
        pull(page, f"zoom {z}, after the compass", real=real, still=True)
        page.evaluate("window.__ref = map.getCenter()")
        for _ in range(4):
            page.evaluate("__fix(60.12 + Math.random() * 1e-4, 30.42)")
            page.wait_for_timeout(350)
        far = page.evaluate("map.latLngToContainerPoint(window.__ref).distanceTo(map.getSize().divideBy(2))")
        check(page.evaluate("geo.follow") == "free" and far < 3, f"zoom {z}: new fixes do not pull it back", far)
    ctx.close()


def part4(b, pw):
    print("4. Wide screens and a phone on its side: the whole area is narrower than the screen")
    for name, size in (("PC", {"width": 1366, "height": 800}), ("a big screen", {"width": 1920, "height": 1000})):
        ctx, page = page_on(b, pw, None, size)
        pull(page, f"{name}, as opened", real=mouse_of(page))
        zooms(page, mouse_of(page), (8, 9), (0, 45))
        ctx.close()
    ctx, page = page_on(b, pw, "iPhone 13", {"width": 812, "height": 375})
    real = touch_of(ctx, page) if args.engine == "chromium" else None
    for z in (8, 10):
        page.evaluate("(z) => map.setView([60.2, 32.0], z, { animate: false })", z)
        pull(page, f"a phone on its side, zoom {z}", ((90, 0), (0, 70), (-70, -60)), real)
    ctx.close()


def part5(b, pw):
    print("5. The navigator, course up; and the far side of the lake comes back by «Мой район»")
    ctx, page = page_on(b, pw)
    real = touch_of(ctx, page) if args.engine == "chromium" else None
    page.evaluate("__fix(60.12, 32.3, 6, 6, 40); setFollow('north')")
    page.evaluate("startNav({ lat: 60.2, lon: 32.4, title: 'Банка' }, { quiet: true, ask: false })")
    for i in range(1, 7):
        page.evaluate("(i) => { const p = destPoint({ lat: 60.12, lon: 32.3 }, 40, 6 * i); __fix(p.lat, p.lon, 6, 6, 40); }", i)
        page.wait_for_timeout(1000)
    check(page.evaluate("geo.follow") == "course" and abs(page.evaluate("map.getBearing()")) > 1, "course up, the map is turned", page.evaluate("[geo.follow, map.getBearing()]"))
    pull(page, "in the navigator", ((80, 0), (0, 100), (-60, -80)), real, still=True)
    page.evaluate("document.getElementById('recenter').click()")
    page.wait_for_timeout(1200)
    check(page.evaluate("geo.follow") == "course", "«К лодке» takes the map back to the boat")
    page.evaluate("stopNav?.({ quiet: true }); closeAll()")
    page.evaluate("setFollow('free'); map.setBearing(0); map.setView([63, 40], 9, { animate: false })")
    page.wait_for_timeout(300)
    page.evaluate("document.getElementById('btnHome').click()")
    page.wait_for_timeout(900)
    check(page.evaluate("homeBounds().contains(map.getCenter())"), "from far away «Мой район» brings the lake back", page.evaluate("map.getCenter().toString()"))
    ctx.close()


def part6(b, pw):
    print("6. A far way back to the boat on a turned map: straight to it, whatever the course (25.12.2026: it missed by more at every fix)")
    ctx, page = page_on(b, pw)
    where = "(() => { const q = map.latLngToContainerPoint([geo.me.lat, geo.me.lon]), s = map.getSize(); return [Math.round(q.x), Math.round(q.y), q.x > 0 && q.x < s.x && q.y > 0 && q.y < s.y]; })()"
    for course in (0, 75, 180, 260, 323):
        page.evaluate("closeAll(); setFollow('free'); map.setBearing(0); geo.me = null")
        page.evaluate("__fix(60.12, 32.3, 6, 6, %d)" % course)
        page.evaluate("startNav({ lat: 60.2, lon: 32.4, title: 'Банка' }, { quiet: true, ask: false })")
        at = [60.12, 32.3]
        for _ in range(4):
            at = page.evaluate("([a, c]) => { const p = destPoint({ lat: a[0], lon: a[1] }, c, 6); __fix(p.lat, p.lon, 6, 6, c); return [p.lat, p.lon]; }", [at, course])
            page.wait_for_timeout(1000)
        page.evaluate("setFollow('free'); map.setView([60.35, 31.9], map.getZoom(), { animate: false })")  # the map was taken far away
        page.wait_for_timeout(150)
        page.evaluate("recenter()")
        got = []
        for _ in range(3):
            at = page.evaluate("([a, c]) => { const p = destPoint({ lat: a[0], lon: a[1] }, c, 6); __fix(p.lat, p.lon, 6, 6, c); return [p.lat, p.lon]; }", [at, course])
            page.wait_for_timeout(1000)
            got.append(page.evaluate(where))
        check(all(g[2] for g in got), f"course {course}°: the boat is on the screen at once and stays", got)
        page.evaluate("ui.endingNav = true; stopNav(); ui.endingNav = false; closeAll()")
        page.wait_for_timeout(200)
    page.evaluate("setFollow('free')")
    for t in (0, 45, 200):  # any call that moves the map far
        page.evaluate("(t) => { map.setBearing(t); map.setView([60.2, 32.0], 13, { animate: false }); map.panBy([900, -1500], { animate: false }); map.panBy([-900, 1500], { animate: false }); }", t)
        c = page.evaluate("[map.getCenter().lat, map.getCenter().lng]")
        check(abs(c[0] - 60.2) < 2e-4 and abs(c[1] - 32.0) < 4e-4, f"turned {t}°: there and back is the same place", c)
        f = page.evaluate("""() => { const B = L.latLngBounds([60.20, 32.20], [60.25, 32.30]); map.fitBounds(B, { paddingTopLeft: [20, 120], paddingBottomRight: [20, 300], animate: false });
          const s = map.getSize(), c = [B.getNorthWest(), B.getNorthEast(), B.getSouthEast(), B.getSouthWest()].map((l) => map.latLngToContainerPoint(l));
          return [Math.min(...c.map((p) => p.x)), s.x - Math.max(...c.map((p) => p.x)), Math.min(...c.map((p) => p.y)), s.y - Math.max(...c.map((p) => p.y))].map(Math.round); }""")
        check(f[0] >= 19 and f[1] >= 19 and f[2] >= 119 and f[3] >= 299, f"turned {t}°: a whole area fits above the card", f)
    ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch()
    for n, f in ((1, part1), (2, part2), (3, part3), (4, part4), (5, part5), (6, part6)):
        if args.part in (0, n):
            f(b, pw)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG")
sys.exit(1 if bad else 0)

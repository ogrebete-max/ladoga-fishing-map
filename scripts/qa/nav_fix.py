#!/usr/bin/env python3
"""What the navigation audit of 26.12.2026 found and mended, each as it happened: a stale or false place taken for the true
one, the way home begun a second time, left and right off the track, a mark away from where it was made, shoals not told,
a depth where the chart has none, the water level. The clock and the sensors are moved by hand. No sound, no network but
this PC. Run on the release before (--site) nearly every line is WRONG.

  python scripts/qa/nav_fix.py [--part 1..6] [--site DIR]
"""
import argparse
import json
import math
import datetime as dt
import functools
import http.server
import pathlib
import sys
import threading

from playwright.sync_api import sync_playwright
import quiet  # noqa: F401 — no sound from tests

sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)
ap = argparse.ArgumentParser()
ap.add_argument("--site", default=str(pathlib.Path(__file__).resolve().parents[2] / "site"))
ap.add_argument("--part", type=int, default=0)
ap.add_argument("--shots", default="")
args = ap.parse_args()


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def handle(self):
        try:
            super().handle()
        except ConnectionError:  # the page was closed in the middle of a file
            pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=args.site))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}/"
bad = []


def check(ok, what, got=""):
    print(f"  {'ok   ' if ok else 'WRONG'} {what}" + (f"  → {got}" if got != "" and not ok else ""))
    if not ok:
        bad.append(what)


SETUP = """() => { window.__said = []; const s0 = say; say = function (t) { window.__said.push(t); return s0.apply(this, arguments); };
  window.__restarts = 0; gps.src = () => ({ watchPosition: () => { window.__restarts++; return 7; }, getCurrentPosition() {}, clearWatch() {} }); geo.watchId = 7;
  window.__fix = (la, lo, acc, v, h) => onFix({ coords: { latitude: la, longitude: lo, accuracy: acc, speed: v, heading: h }, timestamp: Date.now() });
  // a second of a walk: the bounce of 1.8 steps a second and a compass that looks along the way (h — the true heading)
  let ph = 0;
  window.__walk = (h, o = {}) => { for (let i = 0; i < 50; i++) { ph += 1.8 / 50; const e = new Event('devicemotion'); Object.defineProperty(e, 'timeStamp', { value: (window.__mt = (window.__mt || 0) + 20) });
      e.accelerationIncludingGravity = { x: 0, y: 0, z: 9.81 + 1.5 * Math.sin(2 * Math.PI * ph) }; window.dispatchEvent(e); }
    const beta = o.pocket ? 85 : 30; let e = new Event('deviceorientation'); Object.assign(e, { beta, gamma: 5, alpha: 0 }); window.dispatchEvent(e);
    e = new Event('deviceorientationabsolute'); Object.assign(e, { absolute: true, alpha: (360 - (h - DECLINATION) + 720) % 360, beta, gamma: 5 }); window.dispatchEvent(e); }; }"""
SAID = "window.__said.splice(0)"
TOP = "document.getElementById('navBanner').hidden ? '' : document.getElementById('navBanner').innerText"


def page_on(b, pw, day, nav=None):
    ctx = b.new_context(**pw.devices["Pixel 7"], locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.clock.install(time=dt.datetime.fromisoformat(f"{day}T10:00:00+03:00"))
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && !!chartState.gridIndex && !!dangers.cells", timeout=60000)
    page.clock.run_for(3000)
    page.evaluate(SETUP)
    return ctx, page


def go(page, start, heading, v, secs, acc=6, fixes=True, walk=False, pocket=False):
    """`secs` seconds from `start` at `v` m/s; returns where one really is."""
    lat, lon = start
    for _ in range(secs):
        lat, lon = page.evaluate("([a, h, d]) => { const p = destPoint({ lat: a[0], lon: a[1] }, h, d); return [p.lat, p.lon]; }", [[lat, lon], heading, v])
        if walk:
            page.evaluate("([h, p]) => window.__walk(h, { pocket: p })", [heading, pocket])
        if fixes:
            page.evaluate("(a) => window.__fix(...a)", [lat, lon, acc, v, heading if v > 0.8 else None])
        page.clock.run_for(1000)
    return lat, lon


def nav(page, p, title="Банка"):
    page.evaluate("([p, t]) => startNav({ lat: p[0], lon: p[1], title: t })", [list(p), title])
    page.clock.run_for(500)


def shot(page, name):
    if args.shots:
        page.screenshot(path=f"{args.shots}/{name}.png")


# east/north metres from a place
XY = """window.__xy = (a, x, y) => { const p = destPoint(destPoint({ lat: a[0], lon: a[1] }, 90, x), 0, y); return [p.lat, p.lon]; }"""


def at(page, a, x, y):
    return tuple(page.evaluate("([a, x, y]) => window.__xy(a, x, y)", [list(a), x, y]))


def go_xy(page, a, pts, v, acc=5, step=1.0):
    """Along the points (metres from `a`), a fix a second, the course as the phone gives it."""
    x, y = pts[0]
    for nx, ny in pts[1:]:
        L = math.hypot(nx - x, ny - y)
        h = math.degrees(math.atan2(nx - x, ny - y)) % 360
        n = max(1, round(L / v))
        for i in range(0, n, 20):  # twenty seconds a call: a call a second made the long ways last for minutes
            page.evaluate("""async ([a, x, y, nx, ny, n, v, h, acc, i, k]) => { for (; i < k; i++) { const f = (i + 1) / n, p = window.__xy(a, x + (nx - x) * f, y + (ny - y) * f);
              window.__fix(p[0], p[1], acc, v, v > 0.8 ? h : null); await window.__pwClock.controller.runFor(1000); } }""", [list(a), x, y, nx, ny, n, v, h, acc, i, min(n, i + 20)])
        x, y = nx, ny


def go(page, start, heading, v, secs, acc=6, fixes=True, walk=False, pocket=False):
    lat, lon = start
    for i in range(0, secs, 20):
        lat, lon = page.evaluate("""async ([p, h, v, k, acc, fixes, walk, pocket]) => { p = { lat: p[0], lon: p[1] }; for (; k > 0; k--) { p = destPoint(p, h, v); if (walk) window.__walk(h, { pocket });
          if (fixes) window.__fix(p.lat, p.lon, acc, v, v > 0.8 ? h : null); await window.__pwClock.controller.runFor(1000); } return [p.lat, p.lon]; }""", [[lat, lon], heading, v, min(20, secs - i), acc, fixes, walk, pocket])
    return lat, lon


def off(page, p):
    return page.evaluate("(a) => geo.me ? distM(geo.me, { lat: a[0], lon: a[1] }) : null", list(p))


def said(page):
    return page.evaluate(SAID)


def any_(rows, word):
    return any(word in s for s in rows)


OPEN = (60.36, 32.05)  # deep open water

with sync_playwright() as pw:
    b = pw.chromium.launch()

    def new(day="2027-06-20"):
        ctx, page = page_on(b, pw, day)
        page.evaluate("() => { " + XY + " }")
        return ctx, page

    if args.part in (0, 1):
        print("1. The place: old, rough, false")
        ctx, page = new()
        nav(page, (60.45, 32.05))
        said(page)
        page.clock.run_for(66000)
        check(any_(said(page), "Спутники пока не найдены"), "a minute without a first fix: it says that it cannot lead")
        # a place by the phone towers, then the satellites, the phone standing and giving no speed
        t = at(page, OPEN, -1400, 0)
        page.evaluate("(a) => window.__fix(a[0], a[1], 2000, null, null)", list(t))
        page.clock.run_for(1500)
        top = page.evaluate(TOP)
        check("по вышкам" in top, "a place by the towers is called rough", top)
        page.clock.run_for(11000)
        said(page)
        worst = 0
        for i in range(6):
            page.evaluate("(a) => window.__fix(a[0], a[1], 12, null, null)", list(OPEN))
            worst = max(worst, page.evaluate("geo.sog || 0"))
            page.clock.run_for(1000)
        check(worst < 1 and page.evaluate("geo.cog") is None, "from the tower to the true place: no speed of 458 km/h and no course", [worst, page.evaluate("geo.cog")])
        # an old place handed out by the phone
        go(page, OPEN, 0, 0, 3)
        o = at(page, OPEN, 0, 300)
        page.evaluate("(a) => onFix({ coords: { latitude: a[0], longitude: a[1], accuracy: 5, speed: 0, heading: null }, timestamp: Date.now() - 300000 })", list(o))
        check(off(page, OPEN) < 5, "a place taken five minutes ago does not replace the present one", off(page, OPEN))
        ctx.close()

        ctx, page = new()
        o = at(page, OPEN, 0, 0)
        page.evaluate("(a) => onFix({ coords: { latitude: a[0], longitude: a[1], accuracy: 5, speed: 0, heading: null }, timestamp: Date.now() - 3 * 3600000 })", list(o))
        nav(page, (60.37, 32.05), "Машина")
        page.clock.run_for(12000)
        s, top = said(page), page.evaluate(TOP)
        check(not any_(s, "метров") and "Нет GPS" in top, "the first place is three hours old: it is shown as old, and no distance is told by it", [s, top])
        go(page, (60.44, 32.05), 0, 0, 4)
        check(page.evaluate("nav.d") > 7000, "…and the true one takes its place at once", page.evaluate("nav.d"))
        ctx.close()

        ctx, page = new("2027-01-20")
        A = (60.13, 31.50)
        go(page, A, 0, 0, 3)
        nav(page, (60.16, 31.50), "Машина")
        p = go(page, A, 0, 1.2, 30)
        p = go(page, p, 0, 1.2, 180, fixes=False, walk=True)
        f = at(page, p, -5000, -6000)
        go(page, f, 0, 0, 20)
        check(off(page, p) < 600 and "помехи" in page.evaluate(TOP), "three minutes lost, then a place 8 km away: not believed", [off(page, p), page.evaluate(TOP)])
        p = go(page, p, 0, 1.2, 20)
        check(off(page, p) < 5, "the true places are taken within twenty seconds", off(page, p))
        ctx.close()

        ctx, page = new()
        go(page, OPEN, 0, 11, 5)
        nav(page, (60.65, 32.05))
        p = go(page, OPEN, 0, 11, 20)
        go(page, p, 0, 0, 30)            # the receiver repeats one place with new times
        q = at(page, p, 0, 330)
        q = go(page, q, 0, 11, 40)
        check(off(page, q) < 15, "a receiver frozen for half a minute: the true places after it are believed", off(page, q))
        page.evaluate("() => { const d0 = Date.now; const T = d0(); window.__back = 20 * 60000; }")
        n0 = page.evaluate("trk.cur ? trk.cur.segs.flat().length : 0")
        now = page.evaluate("Date.now()")
        page.clock.set_system_time(dt.datetime.fromtimestamp((now - 20 * 60000) / 1000, dt.timezone.utc))
        q = go(page, q, 0, 11, 30)
        check(off(page, q) < 15 and page.evaluate("trk.cur ? trk.cur.segs.flat().length : 0") > n0 + 20, "the clock put 20 minutes back: the place and the track go on", [off(page, q), n0, page.evaluate("trk.cur?.segs.flat().length")])
        ctx.close()

    if args.part in (0, 2):
        print("2. The way home by the track")
        ctx, page = new()
        page.evaluate("state.settings.autoTrack = true")
        page.evaluate("(a) => window.__fix(a[0], a[1], 5, 0, null)", list(OPEN))
        page.evaluate("startRec({ auto: true })")
        go_xy(page, OPEN, [(0, 0), (0, 1500)], 10)
        page.evaluate("startRetrace(retraceTrack())")
        page.clock.run_for(500)
        go_xy(page, OPEN, [(12, 1500), (12, 600)], 10)
        page.evaluate("stopNavState()")
        page.clock.run_for(1000)
        said(page)
        page.evaluate("startRetrace(retraceTrack())")
        page.clock.run_for(500)
        key = page.evaluate("topLayer()?.key || ''")
        r = page.evaluate("nav.retrace && { len: nav.retrace.path.len, brg: bearing(geo.me, navAim()) }")
        check(r and r["len"] < 660 and 170 < r["brg"] < 230, "begun again half way: on home, 600 m, not back to the far end", [key, r])
        s = said(page)
        check(not any_(s, "алево") and not any_(s, "евее"), "…nothing said to turn left: the track is to the right", s)
        go_xy(page, OPEN, [(12, 600), (0, 520), (0, 0)], 10)
        check(page.evaluate("nav.arrived"), "…and it brings to the beginning")
        ctx.close()

        ctx, page = new()
        # a track recorded southwards 2 km: the way back runs north; the boat is 40 m east of it
        TR = """([a, two]) => { const seg = [], t0 = Date.now() - 7200000; for (let s = 0; s <= 2000; s += 5) { const p = window.__xy(a, 0, 2000 - s); seg.push([p[0], p[1], t0 + s * 300, 4, 3]); }
          startRetrace({ id: 'q', name: 'проба', start: t0, segs: [seg] }, {}); }"""
        go_xy(page, OPEN, [(40, 290), (40, 300)], 3)
        page.evaluate(TR, [list(OPEN), 0])
        said(page)
        go_xy(page, OPEN, [(40, 300), (40, 340)], 3)
        s, top = said(page), page.evaluate(TOP)
        check("правее трека" in top and "возьмите левее" in top and any_(s, "Возьмите левее"), "north along the track, 40 m east of it: «правее трека, возьмите левее»", [top, s])
        ctx.close()
        ctx, page = new()
        go_xy(page, OPEN, [(80, 960), (80, 940)], 3)
        page.evaluate(TR, [list(OPEN), 0])
        said(page)
        go_xy(page, OPEN, [(80, 940), (80, 900)], 3)
        s, top = said(page), page.evaluate(TOP)
        check("возьмите правее" in top or "Не туда" in top, "going south, 80 m east of it: to the right, where the track is", [top, s])
        check(not any_(s, "Снова на треке"), "not «Снова на треке» 80 m from it", s)
        ctx.close()

        ctx, page = new()
        # a stretch of 2 km not recorded, with a shoal across it
        page.evaluate("""(a) => { const y = (p) => (p.lat - a[0]) * 111195; gridDepth = (p) => (y(p) > 900 && y(p) < 1000 ? 0.4 : 5); dangersNear = () => [];
          const s1 = [], s2 = [], t0 = Date.now() - 7200000; for (let d = 0; d <= 400; d += 5) { const p = window.__xy(a, 0, d); s1.push([p[0], p[1], t0 + d * 200, 4, 5]); }
          for (let d = 2400; d <= 3000; d += 5) { const p = window.__xy(a, 0, d); s2.push([p[0], p[1], t0 + d * 200, 4, 5]); }
          window.__fix(...window.__xy(a, 0, 1700), 5, 5, 180); startRetrace({ id: 'q', name: 'проба', start: t0, segs: [s1, s2] }, {}); }""", list(OPEN))
        said(page)
        go_xy(page, OPEN, [(0, 1700), (0, 1010)], 5)
        s = said(page)
        check(any_(s, "Впереди мелко") and any_(s, "Мель!"), "on a stretch the track has not: the shoals are told", s)
        ctx.close()

        ctx, page = new()
        # an imported track, a point every 55 m; 100 m aside
        page.evaluate("""(a) => { const s = [], t0 = Date.now() - 7200000; for (let d = 0; d <= 5000; d += 55) { const p = window.__xy(a, 0, 5000 - d); s.push([p[0], p[1], t0 + d * 180, 0, 0]); }
          window.__fix(...window.__xy(a, 100, 500), 5, 4, 0); startRetrace({ id: 'q', name: 'проба', start: t0, imported: true, segs: [s] }, {}); }""", list(OPEN))
        check(page.evaluate("nav.retrace.path.gapLen") == 0, "a track with a point every 55 m has no gaps", page.evaluate("nav.retrace.path.gapLen"))
        said(page)
        go_xy(page, OPEN, [(100, 500), (100, 560)], 4)
        check(any_(said(page), "правее трека на 100 метров"), "…and off it is told")
        ctx.close()

        ctx, page = new()
        # one trip in two tracks: home is where the first began
        n = page.evaluate("""(a) => { const mk = (id, x0, y0, x1, y1, t0) => { const s = []; const L = Math.hypot(x1 - x0, y1 - y0); for (let d = 0; d <= L; d += 5) { const p = window.__xy(a, x0 + (x1 - x0) * d / L, y0 + (y1 - y0) * d / L); s.push([p[0], p[1], t0 + d * 200, 4, 5]); }
            return { id, name: id, state: 'done', start: t0, end: s[s.length - 1][2], segs: [s], dist: L }; };
          const now = Date.now(), A = mk('a', 0, 0, 0, 3000, now - 5 * 3600000), B = mk('b', 20, 3000, 800, 3000, now - 3600000);
          trk.list = [B, A]; const t = retraceTrack(), f = t.segs.flat()[0]; return distM({ lat: f[0], lon: f[1] }, { lat: a[0], lon: a[1] }); }""", list(OPEN))
        check(n < 5, "one trip saved in two tracks: the way back leads to where the first began", n)
        ctx.close()

    if args.part in (0, 3):
        print("3. Marks, a man overboard, the car, SOS, places from other programs")
        ctx, page = new()
        page.evaluate("state.mine = []")
        p = go(page, OPEN, 0, 8, 5)
        nav(page, (60.45, 32.05))
        p = go(page, p, 0, 8, 10)
        page.evaluate("manOverboard()")
        fell = p
        page.clock.run_for(400)
        p = go(page, p, 0, 8, 25)
        page.evaluate("manOverboard()")
        page.clock.run_for(400)
        d = page.evaluate("(a) => distM(nav.target, { lat: a[0], lon: a[1] })", list(fell))
        n = page.evaluate("state.mine.length")
        check(d < 12 and n == 1, "pressed again on the way back: the mark stays where the person fell", [d, n])
        ctx.close()

        ctx, page = new()
        p = go(page, OPEN, 0, 8, 5)
        nav(page, (60.45, 32.05))
        p = go(page, p, 0, 8, 10)
        go(page, p, 0, 8, 90, fixes=False)
        page.evaluate("quickMark()")
        page.clock.run_for(300)
        m = page.evaluate("state.mine.at(-1)")
        check("±" in m["name"] and "примерное" in m["note"], "«Метка» without satellites says by how much it may be off", m)
        ctx.close()

        ctx, page = new()
        go(page, OPEN, 0, 0, 3)
        page.evaluate("setCar(geo.me)")
        far = at(page, OPEN, 470, 0)
        page.evaluate("closeAll()")
        page.clock.run_for(12000)
        go(page, far, 0, 0, 8)
        page.evaluate("markCarHere()")
        page.clock.run_for(300)
        d = page.evaluate("(a) => distM(state.car, { lat: a[0], lon: a[1] })", list(OPEN))
        check(d < 2 and page.evaluate("topLayer()?.key") == "car-move", "«Отметить машину» 470 m from the old mark: asked, not lost", [d, page.evaluate("topLayer()?.key")])
        ctx.close()

        ctx, page = new()
        page.evaluate("(a) => { window.__fix(a[0], a[1], 1800, null, null); window.__copied = ''; copy = (t) => { window.__copied = t; }; openSos(); }", list(OPEN))
        page.clock.run_for(500)
        w = page.evaluate("document.getElementById('sosWhere').innerText")
        page.evaluate("document.querySelector('[data-act=sos-copy]').click()")
        c = page.evaluate("window.__copied")
        check("вышкам" in w and "1,80 км" in c, "SOS with a place by the towers: on the screen and in the text it is called rough", [w[:160], c])
        rows = page.evaluate("""(list) => list.map((s) => { const p = parseCoords(s); return [s, p ? Math.round(distM(p, { lat: 60.105, lon: 32.316 })) : null]; }).filter((r) => r[1] === null || r[1] > 10)""", [
            "https://yandex.ru/maps/?ll=32.500000%2C60.200000&mode=whatshere&whatshere%5Bpoint%5D=32.316000%2C60.105000&whatshere%5Bzoom%5D=12&z=12",
            "https://yandex.ru/maps/?ll=32.5,60.2&pt=32.316,60.105&z=12", "https://yandex.ru/maps/?ll=32.316,60.105&z=14",
            "https://www.google.com/maps/place/60%C2%B006'18.0%22N+32%C2%B018'57.6%22E/@60.105,32.2336024,12z/data=!3m1!4b1!4m4!3m3!8m2!3d60.105!4d32.316",
            "https://www.google.com/maps?q=60.105,32.316&ll=60.2,32.5&z=12", "https://maps.apple.com/?ll=60.105,32.316&q=X", "https://maps.apple.com/?coordinate=60.105,32.316",
            "https://2gis.ru/geo/32.316,60.105", "https://www.openstreetmap.org/?mlat=60.105&mlon=32.316#map=12/60.2/32.5", "geo:0,0?q=60.105,32.316", "geo:60.105,32.316",
            "60.105 32.316", "60,105, 32,316", "32.316 60.105", "60°06.300 32°18.960", "N60°06.300′ E032°18.960′", "60 06 18.0 32 18 57.6", "60°06,300′ с.ш. 32°18,960′ в.д.", "60.105N 32.316E"])
        check(not rows, "links and coordinates of every kind are read to within 10 m", rows)
        back = page.evaluate("(() => { let w = 0; for (let i = 0; i < 400; i++) { const p = { lat: 59.8 + i * 0.0027131, lon: 31 + i * 0.0051137 }; for (const s of [fmtDM(p.lat, p.lon), fmtDec(p.lat, p.lon), `${fmtDM(p.lat, p.lon)} (${fmtDec(p.lat, p.lon)})`]) { const q = parseCoords(s); w = Math.max(w, q ? distM(p, q) : 1e9); } } return w; })()")
        check(back < 2, "what the program copies it reads back to within 2 m", back)
        ctx.close()

        # a shared point 40 m from a place of the catalogue
        ctx = b.new_context(**pw.devices["Pixel 7"], locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
        page = ctx.new_page()
        page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
        pts = json.loads((pathlib.Path(args.site) / "data" / "points.json").read_text(encoding="utf-8"))["markers"][10]
        la, lo = pts["lat"] + 0.00036, pts["lon"]
        page.goto(f"{BASE}#pt={la:.5f},{lo:.5f}", wait_until="domcontentloaded")
        page.wait_for_function("typeof state !== 'undefined' && topLayer()?.kind === 'card'", timeout=60000)
        d = page.evaluate("(a) => { const p = state.linkPoint || topLayer().item || {}; return p.lat ? distM(p, { lat: a[0], lon: a[1] }) : -1; }", [la, lo])
        check(0 <= d < 2, "a shared point 40 m from a place of the catalogue opens as itself", d)
        ctx.close()

    if args.part in (0, 4):
        print("4. The compass")
        ctx, page = new()
        go(page, OPEN, 0, 0, 6)
        nav(page, (60.45, 32.05))
        page.evaluate("geo.compassOn = true")
        go(page, OPEN, 0, 0, 1)
        page.evaluate("() => { for (let i = 0; i < 40; i++) onOrientation({ webkitCompassHeading: 200, webkitCompassAccuracy: -1 }); }")
        check(page.evaluate("headingNow()") is None or page.evaluate("headingNow()?.src") != "compass", "an iPhone's compass that knows nothing (−1) is not used", page.evaluate("headingNow()"))
        worst = page.evaluate("""() => { // a phone looking to `h`, leaned back by `rec`, rolled by `roll`: its angles → the heading
          const r = Math.PI / 180, mul = (A, B) => A.map((x) => B[0].map((_, j) => x.reduce((s, v, k) => s + v * B[k][j], 0)));
          const Rx = (a) => [[1, 0, 0], [0, Math.cos(a), -Math.sin(a)], [0, Math.sin(a), Math.cos(a)]], Rz = (a) => [[Math.cos(a), -Math.sin(a), 0], [Math.sin(a), Math.cos(a), 0], [0, 0, 1]];
          let w = 0, at = null;
          for (const land of [0, 90]) for (let h = 0; h < 360; h += 30) for (const rec of [5, 20, 45, 70]) for (const roll of [-20, 0, 20]) {
            const R = mul(Rz(-h * r), mul(Rx((90 - rec) * r), Rz((roll + land) * r)));
            const beta = Math.asin(Math.max(-1, Math.min(1, R[2][1])));
            let alpha = Math.atan2(-R[0][1], R[1][1]), gamma = Math.atan2(-R[2][0], R[2][2]), be = beta;
            if (R[2][2] < 0) { be = Math.PI - beta; alpha = Math.atan2(R[0][1], -R[1][1]); gamma = Math.atan2(R[2][0], -R[2][2]); } // as the browsers give them: gamma within ±90°
            const f = facing(alpha / r, be / r, gamma / r, land);
            const e = f == null ? 999 : Math.abs(((f - h + 540) % 360) - 180);
            if (e > w) { w = e; at = [land, h, rec, roll, f]; } }
          return [w, at]; }""")
        check(worst[0] < 25, "Android in a holder, leaned and rolled, upright and on its side: the heading is within its roll", worst)
        ctx.close()

        ctx, page = new()
        go(page, OPEN, 90, 4, 5)
        nav(page, at(page, OPEN, 3000, 0))
        p = go(page, at(page, OPEN, 20, 0), 90, 4, 30)
        go(page, p, 0, 0, 20)
        r = page.evaluate("""() => { updateNavArrow(); const a = +document.getElementById('ntArrow').style.transform.match(/-?[\\d.]+/)[0]; return [a, bearing(geo.me, navAim()), map.getBearing()]; }""")
        diff = abs(((r[1] + r[2] - r[0]) + 540) % 360 - 180)
        check(diff < 3, "stopped without a compass: the arrow points where the map does", r)
        ctx.close()

    if args.part in (0, 5):
        print("5. Shoals and depths")
        ctx, page = new()
        page.evaluate("state.live = null")
        # 60.56473, 32.57399 on 45° at 45 km/h: behind the first bank stands a rock (1,2 m by the chart) at 60.58061, 32.60631
        a, h, v = (60.56473, 32.57399), 45, 12.5
        go(page, a, h, v, 2)
        nav(page, page.evaluate("([a, h]) => { const p = destPoint({ lat: a[0], lon: a[1] }, h, 9000); return [p.lat, p.lon]; }", [list(a), h]))
        said(page)
        L = page.evaluate("(a) => distM({ lat: a[0], lon: a[1] }, { lat: 60.58061, lon: 32.60631 })", list(a))
        go(page, a, h, v, int(L / v) - 8)
        s = said(page)
        check(any_(s[-6:], "Впереди мелко") or any_(s[-6:], "Мель!"), "a rock behind the first bank is told too", s)
        ctx.close()

        ctx, page = new()
        page.evaluate("state.live = null")
        r = page.evaluate("""() => { const p = { lat: 60.52552, lon: 32.52070 }, d = depthAt(p); return [d?.text, d?.value, gridDepth(p)]; }""")
        check(r[1] and r[1] > 15, "19,8 m by the chart is not «1 м»", r)
        go(page, at(page, (60.52552, 32.52070), 0, -300), 0, 7, 3)
        nav(page, at(page, (60.52552, 32.52070), 0, 5000))
        said(page)
        seen = 0
        p = at(page, (60.52552, 32.52070), 0, -280)
        for _ in range(12):
            p = go(page, p, 0, 7, 6)
            seen += bool(page.evaluate("nav.inReeds"))
        s = said(page)
        check(not seen and not any_(s, "Мель!") and not any_(s, "мелко"), "…no «Мель!» there, and deep water is not «reeds»", [seen, s])
        r = page.evaluate("[[60.52290, 32.84776], [60.506498, 32.766864], [60.160534, 32.503219]].map((q) => depthAt({ lat: q[0], lon: q[1] })?.text || null)")
        check(r == [None, None, None], "no depth where the chart has none (it was «2–5 м» over 0,6 m)", r)
        ctx.close()

        ctx, page = new()
        page.evaluate("state.live = null; state.settings.arrivalR = 30")
        a = (60.14598, 32.33788)
        s0 = at(page, a, 0, -550)
        go(page, s0, 0, 0, 3)
        nav(page, s0)
        go(page, s0, 0, 0, 40)
        page.evaluate("() => { nav.hold = true; nav.holdAsk = true; }")
        said(page)
        go(page, s0, 0, 7, 70)
        s = said(page)
        check(any_(s, "Впереди мелко"), "«Держать точку», then away from it towards a shoal: told", s)
        ctx.close()

        ctx, page = new("2027-04-25")
        page.evaluate("state.live = null; state.fresh = null")
        s0 = at(page, a, 0, -550)
        go(page, s0, 0, 1.7, 3)
        nav(page, at(page, a, 0, 3000))
        said(page)
        go(page, s0, 0, 1.7, 260)
        s = said(page)
        check(any_(s, "Впереди мелко"), "25 April at 6 km/h, the opening of the navigation not heard of: a boat, not a walker", s)
        ctx.close()

        # a rock the chart marks without a depth, in 8 m of water: told as a rock, once, no figure made up
        ctx, page = new()
        ROCK = (60.549253, 32.581872)
        page.evaluate("Promise.resolve(loadDepthDangers())"); page.clock.run_for(500)
        nav(page, at(page, ROCK, 0, 3000)); said(page)
        go(page, at(page, ROCK, 0, -700), 0, 8, 80)
        s = [x for x in said(page) if "камень" in x]
        check(len(s) == 1 and "глубина" not in s[0], "a rock without a depth on the chart: «Впереди подводный камень», once", s)
        page.evaluate("nav.said = {}; nav.hazardSeen = {}")
        go(page, at(page, ROCK, 120, -700), 0, 8, 80)
        s = [x for x in said(page) if "камень" in x]
        check(not s, "…and 120 m to the side of it nothing", s)
        page.evaluate("nav.said = {}; nav.hazardSeen = {}")
        go(page, at(page, ROCK, 0, -90), 0, 0, 60)
        s = [x for x in said(page) if "камень" in x]
        check(not s, "…standing 90 m from it: nothing", s)
        ctx.close()

        ctx, page = new("2026-11-25")
        r = page.evaluate("""() => { const n = [-0.64, -0.68, -0.6, -0.42, -0.28, -0.27, -0.32, -0.41, -0.54, -0.65, -0.69, -0.69]; state.settings.levelHand = null;
          state.live = { level: { depth_correction: { m: -0.8, date: '2026-06-11', valid_to: '2026-06-20' }, grealm: { month_norms_m: n } } }; const old = levelNow();
          state.live.level.depth_correction = { m: -0.8, date: '2026-11-11', valid_to: '2026-11-20' }; return [old, levelNow()]; }""")
        check(abs(r[0] + 1.22) < 0.02 and r[1] == -0.8, "the level of June kept in the phone till November: lowered by the usual fall of the lake", r)
        ctx.close()
        # the danger points against the charts themselves
        root = pathlib.Path(__file__).resolve().parents[2]
        pts = json.loads((pathlib.Path(args.site) / "data" / "depth_dangers.json").read_text(encoding="utf-8"))["points"]
        real = {(round(f["geometry"]["coordinates"][1], 6), round(f["geometry"]["coordinates"][0], 6)): f["properties"]["depth_m"]
                for f in json.loads((root / "research" / "soundings.geojson").read_text(encoding="utf-8"))["features"]}
        marks = json.loads((root / "research" / "rock_marks.json").read_text(encoding="utf-8"))["marks"]
        real.update({(round(m["lat"], 6), round(m["lon"], 6)): m["depth_m"] for m in marks if m["depth_m"] is not None})
        wrong = [p for p in pts if p[3] == "c" and (p[0], p[1]) in real and abs(real[(p[0], p[1])] - p[2]) > 0.06]
        check(len(pts) > 600 and not wrong, "every danger point has the depth printed on the chart", [len(pts), len(wrong), wrong[:3]])
        # a depth in brackets stands beside its rock, 70–150 m off: the point must be on the rock
        rocks = [(q[0], q[1], m["depth_m"]) for m in marks if m.get("rocks") and m["depth_m"] <= 5 for q in m["rocks"]]
        off_ = [r for r in rocks if not any(abs(p[0] - r[0]) < 0.0003 and abs(p[1] - r[1]) < 0.0006 and p[2] <= r[2] + 0.05 for p in pts)]
        check(len(rocks) > 400 and not off_, "…and stands on the rock itself, not at the figure beside it", [len(rocks), len(off_), off_[:3]])

    if args.part in (0, 6):
        print("6. «Сторож», the windows")
        ctx, page = new("2027-01-20")
        page.evaluate("guardStart()")
        said(page)
        page.clock.run_for(100000)
        check(any_(said(page), "Сторож не видит спутников"), "the watch switched on without a single fix says that it sees nothing")
        ctx.close()
        ctx, page = new("2027-01-20")
        land = (60.10, 31.60)  # 1,2 km inland
        go(page, land, 0, 0, 3)
        nav(page, (60.13, 31.50))
        go(page, land, 0, 0, 200)
        check(not page.evaluate("guard.on"), "standing in a village is not standing on the ice")
        ctx.close()
        ctx, page = new()
        go(page, OPEN, 0, 5, 3)
        nav(page, (60.45, 32.05))
        page.evaluate("openSos()")
        page.clock.run_for(700)
        page.evaluate("() => { closeAll(); closeAll(); }")
        page.wait_for_timeout(300)
        page.clock.run_for(1500)
        check(page.evaluate("nav.on && topLayer()?.kind") == "nav" and page.url.startswith(BASE), "closed twice in one tick: the navigation stays", [page.url, page.evaluate("topLayer()?.kind")])
        ctx.close()

    b.close()
print("\n" + (f"WRONG: {len(bad)} — " + "; ".join(bad) if bad else "ALL RIGHT"))
sys.exit(1 if bad else 0)

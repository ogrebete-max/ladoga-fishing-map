#!/usr/bin/env python3
"""Without satellites (site/nogps.js, 24.12.2026): the loss, the phone towers, a jammed GPS, a walk by the steps, a blind
«Сторож». The clock and the sensors are moved by hand. No sound, no network but this PC.

  python scripts/qa/nogps.py [--part 1..6] [--site DIR]
"""
import argparse
import datetime as dt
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


with sync_playwright() as pw:
    b = pw.chromium.launch()
    A = (60.22, 32.10)

    if args.part in (0, 1):
        print("1. A boat under way: the satellites are gone, the phone gives the place by the towers")
        ctx, page = page_on(b, pw, "2027-06-20")
        A = (60.36, 32.05)  # open water: in the channels of the reeds a boat is not reckoned on
        go(page, A, 0, 7, 3)
        nav(page, (60.45, 32.05))
        at = go(page, A, 0, 7, 20)
        page.evaluate(SAID)
        real = go(page, at, 0, 7, 11, fixes=False)
        page.evaluate("window.__fix(60.20, 32.30, 2500, null, null)")
        real = go(page, real, 0, 7, 9, fixes=False)
        said = page.evaluate(SAID)
        me = page.evaluate("[geo.me.lat, geo.me.lon, geo.me.acc, distM(lost.sure, geo.me)]")
        off = page.evaluate("(a) => distM(geo.me, { lat: a[0], lon: a[1] })", list(real))
        check(any("Нет сигнала GPS. Сбавьте ход" in s for s in said), "the loss is told, though the towers gave a place", said)
        check(off < 25 and me[2] < 200, "20 s and 140 m on: the reckoned place is with the boat, not at the tower", [off, me])
        check(page.evaluate("geo.me.est") == "boat" and "мели не вижу" in page.evaluate(TOP) and "примерно" in page.evaluate("document.getElementById('ntGpsText').textContent"), "it says that this is reckoned", page.evaluate(TOP))
        check("Нет GPS" in page.evaluate(TOP), "the message is on the screen", page.evaluate(TOP))
        page.evaluate("document.querySelector('[data-act=reckon][data-kmh=\"0\"]').click()")
        was = page.evaluate("[geo.me.lat, geo.me.lon]")
        for _ in range(20):
            page.evaluate("window.__walk(0)")  # the waves rock the phone like steps
            page.clock.run_for(1000)
        now = page.evaluate("[geo.me.lat, geo.me.lon, geo.me.est]")
        check(abs(now[0] - was[0]) < 1e-6 and now[2] == "boat", "«Стоим»: the place stands, and the waves are not steps", [was, now])
        page.evaluate("document.querySelector('[data-act=reckon-ask]').click(); document.querySelector('[data-act=reckon][data-kmh=\"7\"]').click()")
        page.clock.run_for(20000)
        way = page.evaluate("(a) => distM(geo.me, { lat: a[0], lon: a[1] })", was)
        check(30 < way < 48, "«Малый ход»: 20 s at 7 km/h", way)
        check("примерно" in page.evaluate("document.getElementById('ntLine2').innerText") and page.evaluate("document.getElementById('ntDist').innerText").startswith("≈"), "the figures say that they are rough")
        shot(page, "boat_lost")
        page.evaluate("document.querySelector('[data-act=nogps]').click()")
        page.clock.run_for(500)
        t = page.evaluate("document.querySelector('#modal, .modal, [role=dialog]')?.innerText || document.body.innerText")
        check("Последнее точное место" in t and "К точке «Банка»" in t and "север, 348°" in t, "«Что делать»: the directions for an ordinary compass", t[:400])
        shot(page, "boat_sheet")
        page.evaluate("closeTop()")
        page.clock.run_for(300)
        page.evaluate("(a) => window.__fix(...a)", [at[0] + 0.001, at[1], 6, 5, 0])
        page.clock.run_for(1500)
        check(any("GPS снова есть" in s for s in page.evaluate(SAID)) and "Нет GPS" not in page.evaluate(TOP), "the satellites are back: told, the message is gone")
        ctx.close()

    A = (60.22, 32.10)
    if args.part in (0, 2):
        print("2. A jammed GPS: the place jumps to an airport")
        ctx, page = page_on(b, pw, "2027-06-20")
        go(page, A, 0, 7, 3)
        nav(page, (60.30, 32.10))
        at = go(page, A, 0, 7, 20)
        page.evaluate(SAID)
        go(page, (59.80, 30.26), 90, 3, 12)
        me = page.evaluate("[geo.me.lat, geo.me.lon]")
        said = page.evaluate(SAID)
        check(abs(me[0] - at[0]) < 1.5e-3, "the boat does not fly to Pulkovo", me)
        check(any("Похоже на помехи" in s for s in said) and "похоже на помехи" in page.evaluate(TOP), "told, and on the screen", said)
        check(page.evaluate("trk.cur.dist") < 400, "the track has no line to the airport", page.evaluate("trk.cur.dist"))
        shot(page, "jump")
        at = go(page, (at[0] + 0.0012, at[1]), 0, 7, 3)
        me = page.evaluate("[geo.me.lat, geo.me.lon]")
        check(abs(me[0] - at[0]) < 1e-4 and "похоже на помехи" not in page.evaluate(TOP), "the true place 130 m on is taken again", me)
        page.evaluate(SAID)
        far = go(page, (59.80, 30.26), 90, 3, 5)
        page.evaluate("document.querySelector('[data-act=gps-jump-ok]').click()")
        far = go(page, far, 90, 3, 2)
        check(abs(page.evaluate("geo.me.lat") - far[0]) < 1e-4, "«Я там»: the person knows better")
        check(page.evaluate("trk.cur.segs.length") >= 2 and page.evaluate("trk.cur.dist") < 1500, "…and the track breaks there", page.evaluate("[trk.cur.segs.length, trk.cur.dist]"))
        ctx.close()
        ctx, page = page_on(b, pw, "2027-06-20")
        go(page, (59.80, 30.26), 0, 0, 3)
        go(page, A, 0, 0, 2)
        check(abs(page.evaluate("geo.me.lat") - A[0]) < 1e-3, "from a false place to the lake: at once")
        go(page, (59.95, 30.30), 0, 0, 20)
        check(abs(page.evaluate("geo.me.lat") - 59.95) < 1e-3, "only looking at the map: a new place is taken in a quarter of a minute")
        ctx.close()

    if args.part in (0, 3):
        print("3. On foot over the ice: 300 m without satellites, a turn on the way")
        ctx, page = page_on(b, pw, "2027-01-20")
        S = (60.10, 31.60)
        page.evaluate("(a) => window.__fix(...a)", [*S, 6, 0, None])
        nav(page, page.evaluate("(a) => { const p = destPoint({ lat: a[0], lon: a[1] }, 60, 900); return [p.lat, p.lon]; }", list(S)))
        at = go(page, S, 60, 1.35, 90, walk=True)
        page.evaluate(SAID)
        n0 = page.evaluate("trk.cur.segs.flat().length")
        at = go(page, at, 60, 1.35, 120, fixes=False, walk=True)
        at = go(page, at, 110, 1.35, 100, fixes=False, walk=True)
        said = page.evaluate(SAID)
        r = page.evaluate("([a, o]) => ({ est: geo.me.est, off: distM(geo.me, { lat: a[0], lon: a[1] }), acc: geo.me.acc, L: lost.stepLen, arrived: nav.arrived })", [list(at), None])
        print("       place by the steps:", {k: round(v, 2) if isinstance(v, float) else v for k, v in r.items()})
        check(r["est"] and r["off"] < 40 and r["off"] < r["acc"], "the place by the steps is near the true one, within its spread", r)
        check(any("по шагам и компасу" in s for s in said), "told how it guides", said)
        check(any("Возьмите левее" in s for s in said), "going wrong by 50°: «Возьмите левее»", said)
        check(any("Идёте верно" in s for s in said), "going right: «Идёте верно»", said)
        check(not any("Под лодкой" in s or "Вы на месте" in s for s in said), "nothing of a boat, no arrival by a guess", said)
        check(page.evaluate("trk.cur.segs.flat().length") == n0, "the track keeps only true places")
        check(page.evaluate("document.getElementById('ntDist').innerText").startswith("≈"), "the distance is «≈»")
        shot(page, "ice_steps")
        page.evaluate("openSos()")
        page.clock.run_for(2500)
        t = page.evaluate("document.getElementById('sosWhere').innerText")
        check("по вашим шагам" in t, "SOS says that the place is rough", t)
        page.evaluate("closeTop()")
        page.clock.run_for(300)
        go(page, at, 110, 1.35, 2, walk=True)
        check(not page.evaluate("!!geo.me.est") and page.evaluate("geo.me.acc") == 6, "the satellites are back: the true place")
        ctx.close()

    if args.part in (0, 6):
        print("6. The same from a pocket")
        ctx, page = page_on(b, pw, "2027-01-20")
        S = (60.10, 31.60)
        page.evaluate("(a) => window.__fix(...a)", [*S, 6, 0, None])
        nav(page, page.evaluate("(a) => { const p = destPoint({ lat: a[0], lon: a[1] }, 60, 900); return [p.lat, p.lon]; }", list(S)))
        at = go(page, S, 60, 1.35, 60, walk=True)
        page.evaluate(SAID)
        at = go(page, at, 60, 1.35, 200, fixes=False, walk=True, pocket=True)
        check(any("слишком примерное" in s for s in page.evaluate(SAID)), "from a pocket the way is unknown: it says so and stops guiding")
        ctx.close()

    if args.part in (0, 4):
        print("4. «Сторож места» without satellites")
        ctx, page = page_on(b, pw, "2027-01-20")
        # On the water: the place used before was 1,2 km inland, and the watch came on there by a depth line of another chart.
        S = (60.13, 31.50)
        go(page, S, 0, 0, 2)
        page.evaluate("guardStart()")
        go(page, S, 0, 0, 15)
        page.evaluate(SAID)
        go(page, S, 0, 0, 60, fixes=False)
        check(not any("Сторож не видит" in s for s in page.evaluate(SAID)) and page.evaluate("window.__restarts") >= 1, "a minute of silence: GPS is asked again, no alarm yet")
        go(page, S, 0, 0, 25, fixes=False)
        said = page.evaluate(SAID)
        check(any("Сторож не видит спутников" in s for s in said), "then it says that it does not see", said)
        check("нет GPS" in page.evaluate("document.getElementById('statusChips').innerText"), "the chip says so too")
        shot(page, "guard_blind")
        go(page, S, 0, 0, 3)
        check(any("снова видит" in s for s in page.evaluate(SAID)), "back: it watches again")
        go(page, (59.80, 30.26), 0, 0, 40)
        said = page.evaluate(SAID)
        check(not any("лёд движется" in s for s in said), "a jammed GPS is not a floe breaking off", said)
        page.evaluate("() => { lost.jump = null; guardStop(); guard.autoOff = false; }")
        go(page, S, 0, 0, 5)
        nav(page, (60.16, 31.50))
        page.evaluate(SAID)
        go(page, S, 0, 0, 200)
        check(page.evaluate("guard.on") and any("Сторож включён" in s for s in page.evaluate(SAID)), "three minutes on the ice: the watch comes on by itself")
        at = go(page, S, 0, 0, 30)
        go(page, at, 45, 0.4, 230)
        said = page.evaluate(SAID)
        check(any("лёд движется" in s and "северо-востоку" in s for s in said), "the floe goes 0,4 m/s: told, and where to", said)
        shot(page, "guard_alarm")
        ctx.close()

    if args.part in (0, 5):
        print("5. No false alarms")
        ctx, page = page_on(b, pw, "2027-06-20")
        go(page, A, 0, 0, 3)
        nav(page, (60.30, 32.10))
        page.evaluate(SAID)
        for _ in range(4):
            go(page, A, 0, 0, 30, fixes=False)
            go(page, A, 0, 0, 1)
        said = page.evaluate(SAID)
        check(not any("GPS" in s for s in said), "standing, a fix every half a minute: quiet", said)
        at = go(page, A, 0, 40, 60)
        check(abs(page.evaluate("geo.me.lat") - at[0]) < 1e-3, "150 km/h by car: every place is believed")
        go(page, at, 0, 0, 5, fixes=False)
        page.clock.run_for(0)
        page.evaluate("() => { lost.sure.t -= 20 * 60000; geo.me.t -= 20 * 60000; }")  # the phone slept 20 minutes in a car
        at = go(page, (at[0] + 0.2, at[1]), 0, 0, 2)
        check(abs(page.evaluate("geo.me.lat") - at[0]) < 1e-3, "20 minutes in the pocket, 22 km on: believed")
        ctx.close()
    b.close()

print("\nALL RIGHT" if not bad else f"\nWRONG: {len(bad)} — " + "; ".join(bad))
sys.exit(1 if bad else 0)

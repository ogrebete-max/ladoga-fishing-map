"""«Вести» straight across a shoal or the shore, the fairways, «Вести» pressed at home (site/way.js, testers of
24.12.2026). No sound, no network but this PC.

  python scripts/qa/way.py [--part 1..3] [--shots DIR]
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


SETUP = """() => { window.__said = []; const s0 = say; say = function (t) { window.__said.push(t); return s0.apply(this, arguments); };
  gps.src = () => ({ watchPosition: () => 7, getCurrentPosition() {}, clearWatch() {} }); geo.watchId = 7;
  window.__fix = (la, lo, acc, v, h) => onFix({ coords: { latitude: la, longitude: lo, accuracy: acc, speed: v, heading: h }, timestamp: Date.now() }); }"""
SAID = "window.__said.splice(0)"
TOP = "document.getElementById('navBanner').hidden ? '' : document.getElementById('navBanner').innerText"


def page_on(b, pw, day):
    ctx = b.new_context(**pw.devices["Pixel 7"], locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.clock.install(time=dt.datetime.fromisoformat(f"{day}T10:00:00+03:00"))
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && !!chartState.gridIndex && !!dangers.cells", timeout=60000)
    page.clock.run_for(3000)
    page.evaluate(SETUP)
    # every sheet of the depth model read
    page.evaluate("() => { for (const f of chartState.gridIndex.files) gridFile(f); }")
    page.wait_for_function("chartState.gridIndex.files.every((f) => !!gridFile(f))", timeout=60000)
    return ctx, page


STEP = """([lat, lon, pts, v, acc]) => { // one second of the way: the next fix, what was heard and shown since the last one
  let p = { lat, lon }; while (pts.length && distM(p, { lat: pts[0][0], lon: pts[0][1] }) < v) pts.shift();
  const said = window.__said.splice(0), el = document.getElementById('navBanner'), top = el.hidden ? '' : el.innerText;
  if (!pts.length) return { said, top, end: true };
  const h = bearing(p, { lat: pts[0][0], lon: pts[0][1] }); p = destPoint(p, h, v); window.__fix(p.lat, p.lon, acc, v, h);
  return { lat: p.lat, lon: p.lon, pts, said, top }; }"""


def drive(page, pts, v, acc=6):
    """Along the points at v m/s, a fix a second; what was heard, with the seconds, and the banners."""
    said, banners, t = [], [], 0
    (lat, lon), rest = pts[0], [list(p) for p in pts[1:]]
    while True:
        r = page.evaluate(STEP, [lat, lon, rest, v, acc])
        said += [(t, x) for x in r["said"]]
        if r["top"] and (not banners or banners[-1] != r["top"]):
            banners.append(r["top"])
        if r.get("end"):
            return said, banners
        lat, lon, rest = r["lat"], r["lon"], r["pts"]
        page.clock.fast_forward(1000)  # run_for() would draw 60 frames a second
        t += 1


def nav(page, p, title="Банка"):
    page.evaluate("([p, t]) => startNav({ lat: p[0], lon: p[1], title: t })", [list(p), title])
    page.clock.run_for(500)


def shot(page, name):
    if args.shots:
        page.screenshot(path=f"{args.shots}/{name}.png")


BLOCK = "([a, b]) => { const r = wayBlock({ lat: a[0], lon: a[1] }, { lat: b[0], lon: b[1] }); return r && [Math.round(r.d), Math.round(r.len)]; }"
RIVER = (60.1135, 32.3285)       # the Volkhov at Новая Ладога
with sync_playwright() as pw:
    b = pw.chromium.launch()
    if args.part in (0, 1):
        print("1. The lines: fairways over water, the straight line against the shore")
        ctx, page = page_on(b, pw, "2026-07-10")
        rows = page.evaluate("""() => state.ctx.lines.filter((l) => l.channel).map((l) => { let min = 99, at = null, n = 0, dry = 0;
          for (let i = 0; i < l.coords.length - 1; i++) { const a = { lat: l.coords[i][0], lon: l.coords[i][1] }, z = { lat: l.coords[i + 1][0], lon: l.coords[i + 1][1] }, len = distM(a, z), h = bearing(a, z);
            for (let d = 0; d < len; d += 25) { const p = destPoint(a, h, d), g = depthAt(p), v = g ? (g.value ?? g.min) : null; n++; if (v != null && v < 2.4) dry++; if (v != null && v < min) { min = v; at = [p.lat.toFixed(5), p.lon.toFixed(5), g.danger]; } } }
          return [l.name, n, min, at, dry]; })""")
        for name, n, low, at, dry in rows:
            print("   ", name[:40], "| places", n, "| least depth", low, at, "| under 2,4 m:", dry)
            check(low >= 2 and dry <= 4, f"{name[:22]}…: no shoal on the axis", (low, at, dry))
        vvp = page.evaluate("""async () => { const gj = await (await fetch(state.ctx.depth.vvp)).json(); const l = channels().find((c) => /Волхов/.test(c.name));
          return Math.max(...gj.features.filter((f) => f.properties.k === 'fairway').map((f) => { let d = 1e9; for (let i = 0; i < l.pts.length - 1; i++) d = Math.min(d, distToSegmentM({ lat: f.geometry.coordinates[1], lon: f.geometry.coordinates[0] }, l.pts[i], l.pts[i + 1])); return d; })); }""")
        check(vvp < 40, "the Volkhov axis agrees with the 2023 river chart", vvp)
        for a, z, want, what in (
            (RIVER, (60.1700, 32.4300), True, "from the river across Гладково"),
            (RIVER, (60.2000, 32.1500), True, "from the river across the western shore"),
            ((60.1600, 32.3000), (60.3000, 32.1000), False, "open water"),
            ((60.1550, 32.3435), (60.4000, 32.0950), False, "from the buoy to о. Сухо"),
            ((60.0300, 31.2500), (60.2300, 31.2700), False, "Петрокрепость, open water"),
            ((60.3800, 32.3000), (60.7600, 32.3000), False, "past the northern edge of the sheets"),
        ):
            r = page.evaluate(BLOCK, [list(a), list(z)])
            check(bool(r) == want, f"{what}: {'the shore is seen' if want else 'nothing in the way'}", r)
        ctx.close()
    if args.part in (0, 2):
        print("2. Out of the Volkhov by the fairway, the point to the west behind the shore")
        ctx, page = page_on(b, pw, "2026-07-10")
        line = page.evaluate("state.ctx.lines.find((l) => /Волхов \\(/.test(l.name) && l.channel).coords.slice().reverse()")
        page.evaluate("(a) => window.__fix(...a)", [*line[1], 6, 0, None])
        nav(page, (60.2000, 32.1500))
        said, banners = drive(page, line[1:], 35 / 3.6)  # from the harbour out to the buoy
        text = " | ".join(f"{t}: {s}" for t, s in said)
        print("    said:", text[:1500])
        print("    on the screen:", banners[:14])
        shot(page, "way_volkhov")
        turns = [s for t, s in said if s.startswith("Поверните")]
        check(any("мель или берег" in s for _, s in said), "the shore on the straight line is told", text)
        check(any("фарватера" in s for _, s in said), "…with the fairway named", text)
        check(len(turns) <= 2, "no «Поверните» onto the shore", turns)
        check(not any("Мель!" in s or "Впереди мелко" in s for _, s in said), "no «Мель!» on the fairway itself", text)
        ctx.close()
    if args.part in (0, 3):
        print("3. Open water, going round on purpose; «Вести» at home; a man overboard is not touched")
        ctx, page = page_on(b, pw, "2026-07-10")
        page.evaluate("(a) => window.__fix(...a)", [60.2200, 32.2000, 6, 7, 0])
        nav(page, (60.4000, 32.0950))
        said, banners = drive(page, [(60.2200, 32.2000), (60.2200, 32.1300)], 12)
        turns = [t for t, s in said if s.startswith("Поверните")]
        check(1 <= len(turns) <= 4, "the wrong way in open water is told, but not every 30 seconds", turns)
        check(not any("берег" in s for _, s in said), "nothing about the shore", said)
        page.evaluate("manOverboard()")
        page.clock.run_for(1500)
        check(page.evaluate("!!nav.mob && nav.block === null"), "man overboard: only the way back")
        ctx.close()
        ctx, page = page_on(b, pw, "2026-07-10")
        page.evaluate("(a) => window.__fix(...a)", [59.9300, 30.3300, 20, 0, None])
        page.evaluate("() => { const i = state.M.findIndex((m) => m.kind === 'fishing' && distM(m, { lat: 60.2, lon: 32.3 }) < 20000); openPoint(i); }")
        page.clock.run_for(800); page.wait_for_timeout(300)
        page.evaluate("document.querySelector('[data-act=nav]').click()")
        page.clock.run_for(800); page.wait_for_timeout(300); page.clock.run_for(500)
        t = page.evaluate("topLayer()?.kind === 'modal' ? document.getElementById('modal').innerText : ''")
        shot(page, "way_home")
        check("Вы не на озере" in t and "Доехать на машине" in t and not page.evaluate("nav.on"), "at home: how to go is asked", t)
        page.evaluate("document.querySelector('[data-act=far-straight]').click()")
        page.clock.run_for(800); page.wait_for_timeout(300)
        check(page.evaluate("nav.on"), "«Вести по прямой» leads all the same")
        ctx.close()
    b.close()
print("ALL RIGHT" if not bad else f"WRONG: {len(bad)} — " + "; ".join(bad))
sys.exit(1 if bad else 0)

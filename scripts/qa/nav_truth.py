"""The navigator against the truth worked out elsewhere (the owner, 26.12.2026: «человек не должен заблудиться… координаты
должны быть точно, глубины должны соответствовать»). The places go in through the phone's own door (navigator.geolocation),
what comes out is read off the screen, heard and taken from the storage; the truth is pyproj (WGS84) and this file's own reading
of the depth files — not the program's functions.

  python scripts/qa/nav_truth.py --part 1..5 [--engine webkit] [--site DIR]
  1 co-ordinates: shown, saved, shared, typed in; the point on the map against the tiles under it
  2 a boat led by the arrow alone, a phone that tells speed and course   3 the same with a phone that does not, and a poor GPS
  4 depths at every sounding of the charts   5 a run straight onto known shoals: is it told, and how long before

No sound, no network but this PC.
"""
import argparse
import base64
import functools
import http.server
import json
import math
import pathlib
import random
import re
import sys
import threading
import zlib

import numpy as np
from playwright.sync_api import sync_playwright
from pyproj import Geod
import quiet  # noqa: F401 — no sound from tests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ROOT = pathlib.Path(__file__).resolve().parents[2]
ap = argparse.ArgumentParser()
ap.add_argument("--site", default=str(ROOT / "site"))  # another copy: the release people have
ap.add_argument("--part", type=int, default=0)
ap.add_argument("--case", type=int, default=-1)  # one of the ways of parts 2, 3, 5: several may go at the same time
ap.add_argument("--seed", type=int, default=3)  # another row of errors of the GPS in parts 2 and 3
ap.add_argument("--engine", default="chromium", choices=["chromium", "webkit"])
args = ap.parse_args()
SITE = pathlib.Path(args.site)
G = Geod(ellps="WGS84")
bad = []


def check(ok, what, got=""):
    print(f"  {'ok   ' if ok else 'WRONG'} {what}" + (f"  → {str(got)[:600]}" if got != "" and not ok else ""), flush=True)
    if not ok:
        bad.append(what)


def inv(a, b):
    """bearing and metres from a to b on the ellipsoid; points are (lat, lon)"""
    az, _, d = G.inv(a[1], a[0], b[1], b[0])
    return az % 360, d


def go_to(p, az, d):
    lon, lat, _ = G.fwd(p[1], p[0], az, d)
    return lat, lon


def turn(a, b):
    return (b - a + 540) % 360 - 180


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=str(SITE)))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}/"

GPS = """(() => { let n = 0; const W = new Map(), once = [];
  const g = { watchPosition(ok) { n += 1; W.set(n, ok); return n; }, clearWatch(id) { W.delete(id); }, getCurrentPosition(ok) { once.push(ok); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g, configurable: true });
  window.__watches = () => W.size;
  window.__fix = (lat, lon, acc, speed, heading) => { const p = { coords: { latitude: lat, longitude: lon, accuracy: acc, altitude: null, altitudeAccuracy: null, speed, heading }, timestamp: Date.now() };
    for (const f of [...once.splice(0), ...W.values()]) f(p); };
})();"""


def phone(b, pw, when, clock=True):
    conf = {k: v for k, v in pw.devices["iPhone 13"].items() if k != "default_browser_type"}
    ctx = b.new_context(**conf, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    # The Safari engine of Playwright has no speech at all: say() left at once, and the same words were asked for every second.
    ctx.add_init_script("""if (!('speechSynthesis' in window)) { window.speechSynthesis = { speak() {}, cancel() {}, getVoices: () => [], addEventListener() {} };
      window.SpeechSynthesisUtterance = function (t) { this.text = t; }; }""")
    ctx.add_init_script(GPS + "localStorage.getItem('ladoga-settings') || localStorage.setItem('ladoga-settings', '{\"voice\":true,\"sendLog\":false}'); localStorage.setItem('ladoga-hint-v2', 'true'); localStorage.setItem('ladoga-nav-hint', 'true');")
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    if clock:
        page.clock.install(time=when)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0", timeout=60000)
    if clock:
        # From here on the time of the page goes only when the test winds it. An installed clock goes on by itself as well: on a
        # busy computer 11 s passed between a fix and the look at the screen, and the boat was rightly drawn «≈» 67 m ahead.
        page.clock.pause_at(page.evaluate("Date.now()") / 1000 + 1)
    page.evaluate("""() => { closeAll(); window.__said = []; const s0 = say; window.say = (t, o) => { __said.push([Date.now(), t]); return s0(t, o); }; }""")
    return ctx, page


def dm(text):
    """N 60°06.300′ E 32°18.900′ → degrees, read here, not by the program"""
    m = re.search(r"N\s*(\d+)\s*°\s*(\d+[.,]\d+)\s*[′']?\s*E\s*(\d+)\s*°\s*(\d+[.,]\d+)", text)
    f = lambda x: float(x.replace(",", "."))  # noqa: E731
    return (int(m[1]) + f(m[2]) / 60, int(m[3]) + f(m[4]) / 60) if m and f(m[2]) < 60 and f(m[4]) < 60 else None


# where the boat's icon stands on the screen against the tile under it: the tile's address says what it shows
ON_TILE = """() => { const me = document.querySelector('.me-dot, .boat'), r = me.getBoundingClientRect(), x = r.left + r.width / 2, y = r.top + r.height / 2;
  const t = [...document.querySelectorAll('#map img.leaflet-tile, .leaflet-tile-pane img, .leaflet-pane img.leaflet-tile')].map((i) => ({ i, m: /\\/(\\d+)\\/(\\d+)\\/(\\d+)(?:\\.|\\?|$)/.exec(i.src) })).filter((o) => o.m && o.i.offsetWidth);
  if (!t.length) return null;
  const out = t.map(({ i, m }) => { const b = i.getBoundingClientRect(); return { z: +m[1], a: +m[2], b: +m[3], src: i.src, cx: b.left + b.width / 2, cy: b.top + b.height / 2, w: i.offsetWidth }; });
  return { x, y, tiles: out, bearing: map.getBearing(), zoom: map.getZoom() }; }"""


def merc(lat, lon, z):
    n = 256 * 2 ** z
    s = math.sin(math.radians(lat))
    return (lon + 180) / 360 * n, (0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)) * n


def part1(b, pw):
    print("1. co-ordinates: shown, saved, shared, typed in")
    ctx, page = phone(b, pw, "2026-07-10T09:00:00")
    rnd = random.Random(7)
    pts = [(rnd.uniform(59.9, 60.9), rnd.uniform(31.0, 33.0)) for _ in range(400)]
    pairs = []
    for p in pts:
        pairs.append((p, go_to(p, rnd.uniform(0, 360), 10 ** rnd.uniform(1, 4.8))))
    got = page.evaluate("(ps) => ps.map(([a, b]) => { const A = { lat: a[0], lon: a[1] }, B = { lat: b[0], lon: b[1] }, d = distM(A, B), br = bearing(A, B), e = destPoint(A, br, d); return [d, br, e.lat, e.lon]; })", pairs)
    ed = max(abs(g[0] - inv(*p)[1]) / inv(*p)[1] for p, g in zip(pairs, got))
    eb = max(abs(turn(g[1], inv(*p)[0])) for p, g in zip(pairs, got))
    near = [(p, g) for p, g in zip(pairs, got) if inv(*p)[1] < 2000]
    ep = max(inv(p[1], (g[2], g[3]))[1] / inv(*p)[1] for p, g in near)
    print(f"        distance: the worst error {100 * ed:.2f} % ({1000 * ed:.0f} m in 100 km is {1000 * ed:.0f} m), direction {eb:.2f}°, a point laid off up to 2 km away {100 * ep:.2f} %")
    check(ed < 0.005 and eb < 0.3 and ep < 0.01, "distances and directions against WGS84", [ed, eb, ep])
    # written and read back
    edge = [(59 + 59.9996 / 60, 31 + 59.99951 / 60), (60.0, 32.0), (60 + 0.0004 / 60, 32 + 59.9999 / 60), (60.0999999, 31.9999999)]
    worst = 0
    for p, t in zip(pts + edge, page.evaluate("(ps) => ps.map((p) => fmtDM(p[0], p[1]))", pts + edge)):
        r = dm(t)
        if not r:
            check(False, "co-ordinates written so that they can be read", [p, t])
            break
        worst = max(worst, inv(p, r)[1])
    check(worst < 1.5, f"degrees and minutes on the screen: the worst error {worst:.1f} m", worst)
    forms = {
        "dm": lambda a, o: f"{int(a)}°{(a % 1) * 60:.3f}′ {int(o)}°{(o % 1) * 60:.3f}′", "dm words": lambda a, o: f"{int(a)} {(a % 1) * 60:.3f} с.ш. {int(o)} {(o % 1) * 60:.3f} в.д.",
        "dec": lambda a, o: f"{a:.6f}, {o:.6f}", "dec comma": lambda a, o: f"{a:.6f} {o:.6f}".replace(".", ","), "letters": lambda a, o: f"N{a:.6f} E{o:.6f}", "yandex": lambda a, o: f"https://yandex.ru/maps/?ll={o:.6f},{a:.6f}&z=15",
        "google": lambda a, o: f"https://www.google.com/maps?q={a:.6f},{o:.6f}", "geo": lambda a, o: f"geo:{a:.6f},{o:.6f}?z=12", "swapped": lambda a, o: f"{o:.6f} {a:.6f}",
        "dms": lambda a, o: "{}°{}'{:.2f}\" {}°{}'{:.2f}\"".format(*[x for v in (a, o) for x in (int(v), int(v % 1 * 60), (v % 1 * 60 % 1) * 60)])}
    for name, f in forms.items():
        rs = page.evaluate("(ts) => ts.map((t) => parseCoords(t))", [f(*p) for p in pts[:120]])
        w = max((inv(p, (r["lat"], r["lon"]))[1] if r else 1e9) for p, r in zip(pts, rs))
        check(w < 1.5, f"typed in as «{f(60.105, 32.3155)}»: the worst error {w:.1f} m", [w])
    # through the phone: a fix, and everything made of it
    P = (60.123456, 32.234567)
    page.evaluate("geoStart({ follow: 'north' })")
    for _ in range(4):
        page.evaluate("(p) => __fix(p[0], p[1], 5, 0, null)", P)
        page.clock.run_for(1000)
    page.wait_for_timeout(1500)
    page.clock.run_for(1500)
    t = page.evaluate(ON_TILE)
    ds = []
    for q in (t or {}).get("tiles", []):
        if "/{z}" in q["src"]:
            continue
        if "MapServer" in q["src"]:  # Esri writes the row first
            q["a"], q["b"] = q["b"], q["a"]
        mx, my = merc(*P, q["z"])
        k = q["w"] / 256 * 2 ** (0)
        ex, ey = q["cx"] + (mx - (q["a"] + .5) * 256) * k, q["cy"] + (my - (q["b"] + .5) * 256) * k
        if abs(q["cx"] - t["x"]) < 400 and abs(q["cy"] - t["y"]) < 400:
            ds.append((math.hypot(ex - t["x"], ey - t["y"]), q["src"][-40:]))
    m_px = 156543.03 * math.cos(math.radians(P[0])) / 2 ** t["zoom"] if t else 0
    check(bool(ds) and max(d for d, _ in ds) < 3, f"the point stands on the map where it is: {max([d for d, _ in ds] or [0]):.1f} px off the tiles under it ({max([d for d, _ in ds] or [0]) * m_px:.1f} m)", ds[:4] or t)
    page.evaluate("openSos()")
    page.clock.run_for(2500)
    r = dm(page.evaluate("document.querySelector('#sosWhere').innerText"))
    check(r and inv(P, r)[1] < 1.5, "SOS: the co-ordinates to dictate", r)
    page.evaluate("closeAll()")
    page.evaluate("() => { markCarHere(); onMarkButton(); }")
    page.clock.run_for(300)
    s = page.evaluate("() => ({ car: store.get('ladoga-car'), mine: state.mine[state.mine.length - 1] })")
    check(inv(P, (s["car"]["lat"], s["car"]["lon"]))[1] < 1 and inv(P, (s["mine"]["lat"], s["mine"]["lon"]))[1] < 1, "«Машина» and «Метка»: saved where the phone is", s)
    page.evaluate("closeAll()")
    s = page.evaluate("""async (p) => { let url = '', file = ''; const c0 = window.copy, f0 = window.shareFile; Object.defineProperty(navigator, 'share', { value: undefined, configurable: true });
      window.copy = (u) => { url = u; }; window.shareFile = (n, t) => { file = t; }; await sharePoint(p[0], p[1], 'x'); backupGpx(); window.copy = c0; window.shareFile = f0;
      const was = state.mine.length; state.mine = []; importGpxText(file, 'a.gpx'); const q = state.mine[0]; return { url, n: was, q, back: parseCoords(url) }; }""", P)
    check(s["back"] and inv(P, (s["back"]["lat"], s["back"]["lon"]))[1] < 1.5 and s["q"] and inv(P, (s["q"]["lat"], s["q"]["lon"]))[1] < 1, "the link to a friend and the GPX file, out and in: the same place", s)
    # a man overboard from a boat at 30 km/h: the mark is where the boat was at the tap
    here, out = P, []
    for i in range(12):
        here = go_to(here, 70, 8.33)
        page.evaluate("(p) => __fix(p[0], p[1], 4, 8.33, 70)", here)
        page.clock.run_for(1000)
    page.evaluate("manOverboard()")
    at = page.evaluate("({ lat: nav.target.lat, lon: nav.target.lon, title: nav.target.title })")
    true_at = go_to(here, 70, 8.33)
    d = inv(true_at, (at["lat"], at["lon"]))[1]
    check(d < 15, f"«Человек за бортом» at 30 km/h: the mark is {d:.0f} m from the true place", at)
    # a mark by an old or a rough place must not be passed off as a good one
    page.evaluate("mobDone()")
    page.clock.run_for(800)
    page.evaluate("closeAll()")
    page.clock.run_for(800)
    for i in range(5):
        here = go_to(here, 70, 11)
        page.evaluate("(p) => __fix(p[0], p[1], 4, 11, 70)", here)
        page.clock.run_for(1000)
    page.clock.run_for(40000)  # no satellites for 40 s, the boat goes on at 40 km/h: 440 m
    n = page.evaluate("state.mine.length")
    page.evaluate("onMarkButton()")
    page.clock.run_for(300)
    s = page.evaluate("(n) => ({ saved: state.mine.length > n, text: document.querySelector('#modal')?.innerText?.slice(0, 200) + ' | ' + (document.querySelector('#toast, .toast')?.innerText || '') })", n)
    print(f"        a mark 40 s after the last place at 40 km/h: {s}")
    check(not s["saved"] or bool(re.search(r"назад|неточн|примерн", s["text"])), "a mark by a place 40 s old says so", s)
    ctx.close()


def grids():
    ctx = json.loads((SITE / "data/context.json").read_text(encoding="utf-8"))["depth"]
    idx = json.loads((SITE / ctx["grid"]).read_text(encoding="utf-8"))
    out = []
    for f in sorted(idx["files"], key=lambda x: x.get("priority", 9)):
        j = json.loads((SITE / f["file"]).read_text(encoding="utf-8"))
        a = np.frombuffer(base64.b64decode(j["data"]), dtype="<u2").reshape(j["ny"], j["nx"]).astype(float)
        a[a == j.get("nodata", 65535)] = np.nan
        out.append((f["bounds"], a / j.get("scale", 10), j))
    return out, json.loads((SITE / ctx["dangers"]).read_text(encoding="utf-8"))["points"]


def model(gs, lat, lon):
    """the depth of the files at a place, bilinear between the centres of the cells"""
    for ((s, w), (n, e)), a, j in gs:
        if not (s <= lat <= n and w <= lon <= e):
            continue
        ny, nx = a.shape
        fy, fx = (n - lat) / ((n - s) / ny) - .5, (lon - w) / ((e - w) / nx) - .5
        y0, x0 = math.floor(fy), math.floor(fx)
        v = k = 0.0
        for y, wy in ((y0, 1 - (fy - y0)), (y0 + 1, fy - y0)):
            for x, wx in ((x0, 1 - (fx - x0)), (x0 + 1, fx - x0)):
                if 0 <= y < ny and 0 <= x < nx and not math.isnan(a[y, x]):
                    v += a[y, x] * wy * wx
                    k += wy * wx
        if k > .05:
            return v / k
    return None


# The page's clock is wound on by the test, but the boat's icon glides to a new fix by the real one (CSS, 0,9 s): it was read half
# way there, up to a second behind the boat. So the glide is brought to its end first; `moving` is where it was read before.
SCREEN = """() => { const q = (s) => document.querySelector(s), c = (e) => { const r = e.getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; };
  const moving = q('.boat') && c(q('.boat'));
  for (const e of document.querySelectorAll('.leaflet-marker-icon')) for (const k of e.getAnimations()) k.finish();
  const a = /rotate\\((-?[\\d.]+)deg\\)/.exec(q('#ntArrow').style.transform), boat = q('.boat'), ring = q('.target-ring');
  return { dist: q('#ntDist').textContent, line: q('#ntLine2').textContent, arrow: a ? +a[1] : null, north: q('#ntArrowBox').classList.contains('north'), course: q('#nfCourse').textContent, speed: q('#nfSpeed').textContent, depth: q('#nfDepth').textContent,
    moving, boat: boat && c(boat), ring: ring && c(ring), banner: q('#navBanner').hidden ? '' : q('#navBanner').innerText, bearing: map.getBearing(), gliding: !!map._panAnim?._inProgress || !!map._animatingZoom, arrived: nav.arrived, on: nav.on }; }"""
KM = {"километр": 1000, "метр": 1}


def metres(t):
    """«1 километр 200 метров», «1,2 км», «350 м» → metres"""
    s = 0
    for v, u in re.findall(r"(\d+(?:[.,]\d+)?)\s*(километр|км|метр|м)", t):
        s += float(v.replace(",", ".")) * (1000 if u.startswith("к") else 1)
    return s


def lead(b, pw, name, start_d, start_az, v, sensor, noise, acc, current=0.0, months="2026-07-10T09:00:00"):
    """A boat that sees nothing but the arrow. Returns what went wrong."""
    rnd = random.Random(zlib.crc32(name.encode()) % 1000 + args.seed)  # not hash(): that one is new in every run, and a failure could not be had again
    ctx, page = phone(b, pw, months)
    gs, _ = grids()
    T = (60.262, 32.05)  # open water of the Волхов bay
    at = go_to(T, start_az, start_d)
    head = rnd.uniform(0, 360)
    ex = ey = 0.0
    page.evaluate("geoStart({})")
    page.evaluate("(p) => __fix(p[0], p[1], 5, 0, null)", at)
    page.clock.run_for(1000)
    page.evaluate("(t) => startNav({ lat: t[0], lon: t[1], title: 'Цель' }, { ask: false })", T)
    page.clock.run_for(500)
    wrong, seen, told, made, arrived = [], 0, 0, 0.0, None
    worst = {"dist": 0, "brg": 0, "arrow": 0, "screen": 0, "gliding": 0, "depth": 0}
    last_say = page.evaluate("__said.length")
    limit = int(3 * start_d / v) + 60
    for i in range(limit):
        t = math.radians(head)
        step = go_to(at, head, v)
        if current:
            step = go_to(step, 90, current)
        made += inv(at, step)[1]
        course = inv(at, step)[0]
        at = step
        ex, ey = .9 * ex + rnd.gauss(0, noise * .44), .9 * ey + rnd.gauss(0, noise * .44)  # wanders, as a real one does
        f = go_to(go_to(at, 0, ey), 90, ex)
        sp, hd = {"full": (v + rnd.gauss(0, .2), (course + rnd.gauss(0, 2)) % 360), "null": (None, None), "minus": (-1, -1)}[sensor]
        page.evaluate("(a) => __fix(...a)", [f[0], f[1], acc, sp, hd])
        page.clock.run_for(1000)
        s = page.evaluate(SCREEN)
        brg, d = inv(f, T)
        if s["arrived"]:
            arrived = inv(at, T)[1]
            break
        seen += 1
        e = abs(metres(s["dist"]) - d)
        worst["dist"] = max(worst["dist"], e / max(d, 50))
        if e > max(6, .006 * d, 55 if "км" in s["dist"] and d < 10000 else 0):
            wrong.append(("distance", i, s["dist"], round(d)))
        m = re.search(r"на (\d+)°", s["line"])
        if m:
            eb = abs(turn(float(m[1]), brg))
            worst["brg"] = max(worst["brg"], eb)
            if eb > 1.2 and d > 60:
                wrong.append(("bearing", i, s["line"], round(brg, 1)))
        c = re.search(r"\d+", s["course"])
        if c and not s["north"] and s["arrow"] is not None and d > 60:
            ea = abs(turn(s["arrow"], turn(float(c[0]), brg)))
            worst["arrow"] = max(worst["arrow"], ea)
            if ea > 3:
                wrong.append(("arrow", i, s["arrow"], round(turn(float(c[0]), brg))))
            if i > 12 and sensor == "full" and abs(turn(float(c[0]), course)) > 25 and abs(turn(head, prev)) < 3:
                wrong.append(("course shown", i, c[0], round(course)))
        # the picture: from the boat to the flag it is the same way as the arrow, whatever way the map is turned
        if s["boat"] and s["ring"] and not s["gliding"] and d > 60:
            dx, dy = s["ring"][0] - s["boat"][0], s["ring"][1] - s["boat"][1]
            if math.hypot(dx, dy) > 40:
                es = abs(turn((math.degrees(math.atan2(dx, -dy)) - s["bearing"]) % 360, brg))
                worst["screen"] = max(worst["screen"], es)
                gx, gy = s["ring"][0] - s["moving"][0], s["ring"][1] - s["moving"][1]
                worst["gliding"] = max(worst["gliding"], abs(turn((math.degrees(math.atan2(gx, -gy)) - s["bearing"]) % 360, brg)))
                if es > 3:
                    wrong.append(("on the map", i, round(es), s["bearing"]))
        # the figure of the depth: today's water is 0,9 m lower than on the charts
        g = model(gs, *f)
        dep = re.match(r"\d+(?:,\d+)?$", s["depth"])
        if g is not None and dep and i % 3 == 0:
            seen_d = float(s["depth"].replace(",", "."))
            if seen_d > max(0, g - .9) + 1.0:
                wrong.append(("depth deeper than the files", i, s["depth"], round(float(g) - .9, 1), f))
            worst["depth"] = max(worst["depth"], abs(seen_d - max(0, g - .9)))
        for _, w in page.evaluate("(n) => __said.slice(n)", last_say):
            last_say += 1
            told += 1
            side = re.search(r"(правее|левее|прямо по курсу|сзади)", w)
            diff = turn(course, brg)
            if side and "трека" not in w and abs(diff) > 25 and i > 8:
                right = {"правее": diff > 0, "левее": diff < 0, "прямо по курсу": abs(diff) < 45, "сзади": abs(diff) > 100}[side[1]]
                if not right:
                    wrong.append(("said the wrong side", i, w, round(diff)))
            if w.startswith("До точки") and abs(metres(w) - d) > max(30, .06 * d):
                wrong.append(("said the wrong distance", i, w, round(d)))
            if w.startswith("Вы на месте"):
                wrong.append(("arrival said before it is shown", i, w, round(d)))
        # the man at the wheel turns by the arrow, not faster than 15° in a second; with the arrow still pointing from the
        # north (no course yet) he goes by the figure of the bearing
        prev = head
        want = s["arrow"] if not s["north"] else turn(head, brg)
        head = (head + max(-15, min(15, want or 0))) % 360
    r = max(30, min(100, 1.5 * acc))
    check(not wrong, f"{name}: everything shown and said is true ({seen} s of the way, {told} phrases)", wrong[:6])
    check(arrived is not None and arrived <= r + 3 * noise + v, f"{name}: led to {'—' if arrived is None else round(arrived)} m from the place, the way {made / start_d:.2f} of the straight one", [arrived, made])
    check(made < 1.5 * start_d + 150, f"{name}: no circles on the way", made / start_d)
    print("        the worst errors: " + ", ".join(f"{k} {v:.2f}" for k, v in worst.items()))
    ctx.close()


# The Windows build of WebKit loses about 40 MB a minute in each of its processes even with an empty page (27.12.2026): on a
# computer short of memory a long way there got slower and slower and never came to its end. So a shorter one for it.
ACROSS = 350 if args.engine == "webkit" else 600
WAYS = {2: [("25 km/h, 1,3 km", 1300, 220, 7, "full", 3, 5), ("a current across, 12 km/h", ACROSS, 20, 3.4, "full", 3, 6, .8)],
        3: [("no speed and no course (null)", 700, 120, 6, "null", 3, 6), ("−1 for both, as an iPhone", 700, 300, 6, "minus", 3, 6), ("a poor GPS, ±35 m", 700, 75, 6, "full", 11, 35)]}


def ways(b, pw, part):
    for i, w in enumerate(WAYS[part]):
        if args.case in (-1, i):
            lead(b, pw, *w)


def part2(b, pw):
    print("2. led by the arrow alone: a phone that tells the speed and the course")
    ways(b, pw, 2)


def part3(b, pw):
    print("3. led by the arrow alone: a phone that does not tell them, a poor GPS")
    ways(b, pw, 3)


def part4(b, pw):
    print("4. depths at the soundings of the charts")
    src = ROOT / "research/soundings.geojson"
    pts = [(f["geometry"]["coordinates"][1], f["geometry"]["coordinates"][0], f["properties"]["depth_m"]) for f in json.loads(src.read_text(encoding="utf-8"))["features"] if f["properties"].get("used_in_model")]
    ctx, page = phone(b, pw, "2026-07-10T09:00:00", clock=False)
    page.evaluate("async () => { await loadDepthGrid(); for (const f of chartState.gridIndex.files) gridFile(f); }")
    page.wait_for_function("[...chartState.gridFiles.values()].length >= 6 && [...chartState.gridFiles.values()].every((g) => g.u)", timeout=60000)
    page.wait_for_timeout(1500)
    got = page.evaluate("(ps) => ps.map((p) => { const q = { lat: p[0], lon: p[1] }, d = depthAt(q); return [gridDepth(q), d ? (d.value ?? d.max) : null, typeof channelNear === 'function' ? (channelNear(q)?.depth ?? null) : null]; })", pts)
    gs, dangers = grids()
    err = [(abs(g[0] - m), p) for p, g in zip(pts, got) for m in [model(gs, p[0], p[1])] if g[0] is not None and m is not None and g[2] is None]
    check(len(err) > 15000 and max(err)[0] < .06, f"the program reads the depth files right: {len(err)} places, the worst difference {max(err)[0]:.2f} m", max(err))
    diff = [(g[1] - p[2], p) for p, g in zip(pts, got) if g[1] is not None]
    a = np.array([d for d, _ in diff])
    print(f"        against {len(a)} soundings: half within {np.median(abs(a)):.2f} m, 90 % within {np.quantile(abs(a), .9):.2f} m; deeper than the chart by over 1 m: {(a > 1).mean() * 100:.1f} %")
    sh = [(d, p) for d, p in diff if p[2] <= 3]
    worse = sorted([x for x in sh if x[0] > 1 and x[1][2] + x[0] > 2.4], reverse=True)
    print(f"        shoals of 3 m and less: {len(sh)}; shown deeper by over 1 m and as safe water: {len(worse)}" + "".join(f"\n          {p[0]:.5f}, {p[1]:.5f}: chart {p[2]} m, shown {p[2] + d:.1f} m" for d, p in worse[:12]))
    check(np.median(abs(a)) < .3 and len(worse) < .005 * len(sh), "no shoal of the charts is shown as deep water", len(worse))
    none = sum(1 for g in got if g[1] is None)
    check(none < .01 * len(pts), f"a depth is known everywhere the charts have one (missing {none} of {len(pts)})", none)
    lv = page.evaluate("[levelNow(), depthNowText({ value: 3, min: 3, max: 3 })]")
    check(-2 < lv[0] < 0 and "2,1" in lv[1], "the lake is lower than on the charts: the figure is taken off, not added", lv)
    ctx.close()


def part5(b, pw):
    print("5. straight onto known shoals")
    gs, dangers = grids()
    rnd = random.Random(5)
    runs = []
    for lat, lon, dep, _ in rnd.sample(dangers, len(dangers)):
        if dep - .9 > 1.0 or len(runs) >= 8:
            continue
        for az in rnd.sample(range(0, 360, 30), 12):
            line = [model(gs, *go_to((lat, lon), az, d)) for d in range(150, 1300, 50)]
            if all(x is not None and x - .9 > 2.2 for x in line):  # deep all the way in
                runs.append(((lat, lon), az, dep))
                break
    print(f"        {len(runs)} runs")
    for k, ((lat, lon), az, dep) in enumerate(runs):
        if args.case not in (-1, k):
            continue
        v = (3.5, 7, 12.5)[k % 3]
        ctx, page = phone(b, pw, "2026-07-10T09:00:00")
        page.evaluate("async () => { await loadDepthGrid(); for (const f of chartState.gridIndex.files) gridFile(f); }")
        page.wait_for_function("[...chartState.gridFiles.values()].length >= 6 && [...chartState.gridFiles.values()].every((g) => g.u)", timeout=60000)
        d0 = min(1200, v * 150)
        at = go_to((lat, lon), az, d0)
        goal = go_to((lat, lon), (az + 180) % 360, 600)
        page.evaluate("geoStart({})")
        said = shown = None
        for i in range(int(d0 / v) + 5):
            head, left = inv(at, (lat, lon))
            if left < v:
                break
            page.evaluate("(a) => __fix(...a)", [at[0], at[1], 5, v, head])
            if i == 2:
                page.evaluate("(t) => startNav({ lat: t[0], lon: t[1], title: 'Цель' }, { ask: false })", goal)
            page.clock.run_for(1000)
            s = page.evaluate("({ said: __said.map((x) => x[1]), banner: document.querySelector('#navBanner').hidden ? '' : document.querySelector('#navBanner').innerText })")
            if shown is None and re.search(r"[Мм]елко|камень|банка|риф|мель", s["banner"], re.I):
                shown = left / v
            if said is None and any(re.search(r"мелко|Мель|Внимание! Впереди", x) for x in s["said"]):
                said = left / v
            at = go_to(at, head, v)
        check(said is not None and said >= 15, f"{lat:.4f}, {lon:.4f}, {dep} m on the chart, {v * 3.6:.0f} km/h: told {'never' if said is None else f'{said:.0f} s'} before, shown {'never' if shown is None else f'{shown:.0f} s'}", s["said"])
        ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch(headless=True)
    for i, f in enumerate((part1, part2, part3, part4, part5), 1):
        if args.part in (0, i):
            f(b, pw)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG: " + "; ".join(bad)[:600])
sys.exit(1 if bad else 0)

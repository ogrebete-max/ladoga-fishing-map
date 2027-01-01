"""The navigator judged by the screen alone: a boat goes to a point, the maps are changed under way with the button a
person has, and each time the boat, the point and the line must stand where the tiles under them say they are. The
tiles' addresses tell what ground they show, so no function of the program is asked for a place.

    python scripts/qa/nav_seen.py OUT [full|simple] [course|north] [phone|land|pc]
GPS goes in through navigator.geolocation. Needs the internet for the maps of other servers; through gentle.py.
"""
import io
import json
import math
import pathlib
import re
import sys

import maps_menu as mm
import numpy as np
import served
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright
from pyproj import Geod

OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True); mm.OUT = OUT
VIEW = (sys.argv[2:] or ["full"])[0]; ORIENT = (sys.argv[3:] or ["course"])[0]; FORM = (sys.argv[4:] or ["phone"])[0]
TAG = f"{VIEW}_{ORIENT}_{FORM}"
MAPS = ["charts", "sat", "shade", "osm"] + ([] if VIEW == "simple" else ["ggc250", "topomapper"])
G = Geod(ellps="WGS84"); check = mm.check
START, AZ, V = (60.1520, 32.3050), 318.0, 6.0          # off the Volkhov bay, over soundings, 21 km/h
ahead = lambda p, az, d: (lambda r: (r[1], r[0]))(G.fwd(p[1], p[0], az, d))  # noqa: E731

GPS = """(() => { let n = 0; const W = new Map(), once = [];
  const g = { watchPosition(ok) { n += 1; W.set(n, ok); return n; }, clearWatch(id) { W.delete(id); }, getCurrentPosition(ok) { once.push(ok); } };
  Object.defineProperty(Navigator.prototype, 'geolocation', { get: () => g, configurable: true });
  window.__fix = (lat, lon, speed, heading) => { const p = { coords: { latitude: lat, longitude: lon, accuracy: 4, altitude: null, altitudeAccuracy: null, speed, heading }, timestamp: Date.now() };
    for (const f of [...once.splice(0), ...W.values()]) f(p); }; })();"""

# what stands where on the glass: the tiles with their addresses, the boat, the flag of the point
SEE = """() => { const mid = (e) => { if (!e) return null; const b = e.getBoundingClientRect(); return [b.left + b.width / 2, b.top + b.height / 2]; };
  const tiles = [...document.querySelectorAll('img.leaflet-tile.leaflet-tile-loaded')].map((i) => { const m = /\\/(\\d+)\\/(\\d+)\\/(\\d+)(?:\\.|\\?|$)/.exec(i.src) || (/[?&]z=(\\d+).*?x=(\\d+).*?y=(\\d+)/i.exec(i.src)); if (!m) return null;
    const esri = /MapServer|wayback/i.test(i.src); return { z: +m[1], x: +m[esri ? 3 : 2], y: /ggc\\d+\\//.test(i.src) ? 2 ** +m[1] - 1 - m[3] : +m[esri ? 2 : 3], at: mid(i), src: i.src.slice(0, 70) }; }).filter(Boolean);
  return { tiles, boat: mid(document.querySelector('.boat svg')), ring: mid(document.querySelector('.target-ring')), w: innerWidth, h: innerHeight }; }"""


def merc(lat, lon):
    s = math.sin(math.radians(lat))
    return (lon + 180) / 360, 0.5 - math.log((1 + s) / (1 - s)) / (4 * math.pi)


def on_glass(see, p):
    """where the tiles say the place is: their middles against their addresses, a turn and a scale by least squares"""
    by = {}
    for t in see["tiles"]:
        by.setdefault((t["src"].split("//")[-1].split("/")[0] + str(len(t["src"].split("/"))), t["z"]), []).append(t)
    out = []
    for ts in by.values():
        if len(ts) < 3:
            continue
        o, n = merc(*p), 2 ** ts[0]["z"]
        A = np.array([[t["x"] + .5 - o[0] * n, t["y"] + .5 - o[1] * n, 1] for t in ts]); B = np.array([t["at"] for t in ts])
        if np.linalg.matrix_rank(A) < 3:
            continue                                     # all in one row: no turn to be had from them
        X, *_ = np.linalg.lstsq(A, B, rcond=None)
        if np.abs(A @ X - B).max() > 1.5:
            continue                                     # tiles of a zoom on its way out
        scale = math.hypot(X[0][0], X[0][1]); m_px = 40075017 * math.cos(math.radians(p[0])) / n / scale
        out.append((float(X[2][0]), float(X[2][1]), m_px, ts[0]["src"]))
    return out


class Boat:
    def __init__(self, ph):
        self.ph, self.p, self.at, self.trail = ph, ph.p, START, []

    def run(self, secs, v=V):
        for _ in range(secs):
            self.at = ahead(self.at, AZ, v)
            self.p.evaluate("([p, v, h]) => __fix(p[0], p[1], v, h)", [list(self.at), v, AZ if v else None]); self.p.wait_for_timeout(1000)


def shown(ph, css, box):
    """is it really painted there: the glass with it and without it (box in px round it)"""
    a = ph.p.screenshot(); ph.p.evaluate("(c) => { const s = document.createElement('style'); s.id = 'qa-hide'; s.textContent = c + '{visibility:hidden !important}'; document.head.append(s); }", css); ph.p.wait_for_timeout(120)
    b = ph.p.screenshot(); ph.p.evaluate("document.getElementById('qa-hide').remove()")
    A, B = (Image.open(io.BytesIO(x)).convert("RGB").crop(box) for x in (a, b))
    d = ImageChops.difference(A, B).convert("L").point(lambda v: 255 if v > 24 else 0); return d.histogram()[255]


with sync_playwright() as pw:
    size = {"phone": (390, 844), "land": (844, 390), "pc": (1366, 800)}[FORM]
    store = {"ladoga-settings": {"voice": False, "sound": False, "sendLog": False, "view": VIEW, "orient": ORIENT, "autoTrack": False}, "ladoga-hint-v2": True, "ladoga-nav-hint": True, "ladoga-view-asked": True}
    url = served.serve()

    class P(mm.Phone):
        def open(self):
            self.ctx.add_init_script(GPS); super().open()
    ph = P(pw, url, store=store, size=size); boat = Boat(ph)
    goal = ahead(START, AZ + 4, 1500)
    ph.p.evaluate("geoStart({ follow: 'north' })"); boat.run(3)
    ph.p.evaluate("(g) => startNav({ lat: g[0], lon: g[1], title: 'Банка' })", list(goal)); boat.run(4)
    worst = {"boat": 0, "ring": 0}
    for k in MAPS:
        ph.sheet()
        if not ph.p.locator(f'.map-tile[data-base="{k}"]').is_visible(): ph.tap(".more-maps > summary")
        ph.tap(f'.map-tile[data-base="{k}"]')
        check(not ph.title(), f"{k}: the sheet steps aside, the water is seen")
        boat.run(5); ph.settle(8); boat.run(1)
        see = ph.p.evaluate(SEE); ph.p.screenshot(path=str(OUT / f"{TAG}_{k}.png"))
        for what, place, name in (("boat", boat.at, "the boat"), ("ring", goal, "the point")):
            if not see[what]: check(False, f"{k}: {name} is on the map"); continue
            # between two fixes the boat is drawn where it goes: up to a second and a half of the way ahead
            spots = [[math.dist(see[what], (x, y)) * m for x, y, m, _ in on_glass(see, ahead(place, AZ, s * V) if what == "boat" else place)] for s in ((0, .5, 1, 1.5) if what == "boat" else (0,))]
            m_px = (on_glass(see, place) or [(0, 0, 0, "")])[0][2]
            if not spots[0]: check(False, f"{k}: tiles under {name}", len(see["tiles"])); continue
            off = max(min(s[i] for s in spots) for i in range(len(spots[0]))); worst[what] = max(worst[what], off)
            check(off < 3 * m_px + 4, f"{k}: {name} stands where the tiles say", f"{off:.1f} m off, one dot of the screen is {m_px:.1f} m, {len(spots[0])} sets of tiles")
        x, y = see["boat"]; check(shown(ph, ".boat", (int(x - 20), int(y - 20), int(x + 20), int(y + 20))) > 150, f"{k}: the boat is painted, nothing lies over it")
        x2, y2 = see["ring"]; mx, my = x + (x2 - x) * .25, y + (y2 - y) * .25
        n = shown(ph, ".nav-line,.nav-case", (max(0, int(min(x, mx) - 15)), max(0, int(min(y, my) - 15)), int(max(x, mx) + 15), int(max(y, my) + 15))); check(n > 60, f"{k}: the line to the point is seen", f"{n} dots")
        check(ph.p.evaluate("nav.on && nav.target.title === 'Банка'"), f"{k}: the navigator goes on")
        cut = ph.p.evaluate("""() => [...document.querySelectorAll('#navTop *, #navBottom *, #navTop, #navBottom')].filter((e) => e.childNodes.length === 1 && e.firstChild.nodeType === 3 && e.offsetWidth && getComputedStyle(e).textOverflow === 'ellipsis')
          .filter((e) => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().width > e.getBoundingClientRect().width + .05; }).map((e) => e.id + ':' + e.textContent)""")
        check(not cut, f"{k}: no word of the navigator is cut off", cut)
        check("загружается" not in ph.said() or len(see["tiles"]) < 6, f"{k}: no word about loading over a map that is there", ph.said())
    # standing still, the same place on every map: they must be different pictures
    pics = {}
    for _ in range(3): ph.p.evaluate("(p) => __fix(p[0], p[1], 0, null)", list(boat.at)); ph.p.wait_for_timeout(1000)
    for k in MAPS[:4]:
        ph.p.evaluate("(k) => setMap(k)", k); ph.p.evaluate("(p) => __fix(p[0], p[1], 0, null)", list(boat.at)); ph.p.wait_for_timeout(900); ph.settle(8); pics[k] = ph.lake()
    mm.apart(pics, "under way", .12)
    # one thing, one figure: what the message and the voice say at the start against the panel and the truth
    def num(t):
        """«2,74 км», «2 километра 100 метров», «633 м» → metres"""
        n = lambda x: float(x.replace(",", "."))  # noqa: E731
        km, m = re.search(r"(\d+(?:,\d+)?)\s*к(?:м|илом)", t or ""), re.search(r"(\d+(?:,\d+)?)\s*м", t or "")
        return (n(km[1]) * 1000 if km else 0) + (n(m[1]) if m else 0) if km or m else None
    ph.p.evaluate("""() => { window.__said = []; const s0 = window.say; window.say = (t, o) => { __said.push(t); return s0(t, o); }; }""")
    here = boat.at
    for back in (True, False):
        # a track of 3 km, the person stands in the middle of it, 900 m from its beginning
        line = [ahead(ahead(here, 200, 900), 20, 75 * i) for i in range(41)]
        ph.p.evaluate("""([pts, back]) => { stopNav(); closeAll(); const t0 = Date.now() - 7200000; const t = { id: 'qa' + back, name: 'Проба', state: 'done', start: t0, end: t0 + 1200000, dist: 3000, dur: 1200000, moving: 1200000, vmax: 3,
          segs: [pts.map((p, i) => [p[0], p[1], t0 + i * 30000, 5, 2])], color: TRACK_COLOR }; trk.list.unshift(t); __said.length = 0; startRetrace(t, { forward: !back }); }""", [[list(p) for p in line], back])
        told, spoken = ph.said(), ph.p.evaluate("__said.find((t) => /треку/.test(t)) || ''")
        ph.p.evaluate("(p) => __fix(p[0], p[1], 0, null)", list(here)); ph.p.wait_for_timeout(1300)
        panel = ph.p.evaluate("document.getElementById('ntDist').textContent"); true = 900 if back else 2100
        check(all(v and abs(v - true) < true * .06 + 30 for v in (num(told), num(panel), num(spoken))), f"{'back' if back else 'on'} along a track from its middle: {true} m — the message, the voice and the panel agree", [told, spoken, panel])
    print(f"the worst: the boat {worst['boat']:.1f} m, the point {worst['ring']:.1f} m from the ground the tiles show")
    ph.b.close()
print("BAD:" if mm.bad else "ALL RIGHT", len(mm.bad) or "", flush=True)
sys.exit(1 if mm.bad else 0)

#!/usr/bin/env python3
"""The stains of the heat map under a real hand: does the red one stay on its place on the ground, frame by frame.

  python scripts/qa/heat_hand.py OUT [hold|far|finger|mouse|jerk|mix ...]      (QA_ENGINE=webkit: the engine of the iPhone; the two
                                                                       fingers are then led through the map itself)

hold   — two fingers take the map, change the scale a little and lead it up and down for five seconds without lifting: the
         very way of the fingers in the owner's video of 01.01.2027 (the stain stood still on the glass, the map went 240 px);
far    — the same two fingers go further than the margin the stains are drawn with;
finger — one finger, quick swings and throws; mouse — the computer, quick swings of a grabbed map and throws;
jerk   — the computer, short throws one after another, the map caught again while it rolls;
mix    — the wheel and the hand at once.
The phone is slowed down four times: an old one. (The scale by «+», the wheel and a flight: drag_seen.py zoom.)
A violet mark is put on the ground under the middle of the reddest stain. In every frame the browser has painted, the stain
is looked for in the picture and measured against the mark. Every frame counts, not the end: at the end all was always right.
LIVE_URL=https://…/ladoga/: the published site instead of the folder (nothing is sent to its log).
HEAT_SHOW=1: the map as the person sees it — a film to show, the figures are then not to be trusted.
"""
import base64, io, math, os, pathlib, sys, time

import quiet  # noqa: F401
import served
import cv2
import numpy as np
from PIL import Image
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
CASES = sys.argv[2:] or ["hold", "far", "finger", "mouse", "jerk", "mix"]
WEBKIT = os.environ.get("QA_ENGINE") == "webkit"
# the way of the mark «28» in the owner's video, every 4th frame of 30 a second: x, y in the points of the phone
WAY = [(219, 540), (225, 520), (234, 502), (245, 488), (248, 478), (248, 481), (241, 492), (232, 494), (232, 494), (238, 510), (236, 498), (233, 490), (226, 549), (230, 617), (226, 673), (222, 735),
       (222, 741), (230, 635), (243, 504), (245, 404), (253, 340), (254, 337), (243, 432), (242, 526), (241, 598), (240, 631), (237, 633), (235, 573), (235, 528), (234, 492), (234, 500), (233, 599), (230, 655)]
bad = 0


def find(im, scale, rest=(0, 0)):
    """the red stain nearest to the violet mark (no mark yet: the biggest), and the mark: middle, edges, size in points"""
    a = np.asarray(im.convert("RGB")).astype(int); r, g, b = a[..., 0], a[..., 1], a[..., 2]
    mark = (r > 200) & (g < 90) & (b > 200)
    red = (r > 190) & (g < 110) & (b < 100)
    def spots(m, least):
        # the marks with a number lie over the stain and cut it: what is nearer than 16 points is one stain
        k = max(1, int(8 * scale)); thick = cv2.dilate(m.astype("uint8"), np.ones((2 * k + 1, 2 * k + 1), "uint8"))
        n, lab = cv2.connectedComponents(thick)
        for i in range(1, n):
            ys, xs = np.nonzero((lab == i) & m)
            if len(xs) >= least * scale * scale: yield xs.mean() / scale, ys.mean() / scale, xs.min() / scale, ys.min() / scale, xs.max() / scale, ys.max() / scale, len(xs) / scale / scale
    at = max(spots(mark, 20), key=lambda s: s[6], default=None)
    return min(spots(red, 40), key=lambda s: math.hypot(s[0] - at[0] - rest[0], s[1] - at[1] - rest[1]) if at else -s[6], default=None), at


# The film of a quick mouse misses single frames, the eye does not: after every throw the old picture was put to the new
# place first and drawn anew one frame later — the stains leapt by the way of the map and came back. So in every frame of the
# browser too: where the corner of the picture is on the screen, and where the place is which it was drawn for.
SPY = """() => { const h = layers.heat, d = h._heat, draw = d.draw; let at = null; window.__off = []; window.__gap = [];
  const now = () => h._at ? h._at.corner : map.containerPointToLatLng([0, 0]);
  d.draw = function (...a) { at = now(); return draw.apply(this, a); }; h._reset();
  const box = map.getContainer(), ch = new MessageChannel();
  ch.port1.onmessage = () => { if (!at || map._animatingZoom) return; const c = h._canvas.getBoundingClientRect(), m = box.getBoundingClientRect(), p = map.latLngToContainerPoint(at);
    __off.push(Math.round(Math.hypot(c.left - m.left - p.x, c.top - m.top - p.y)));
    __gap.push(Math.round(Math.max(0, c.left - m.left, c.top - m.top, m.right - c.right, m.bottom - c.bottom))); };
  const go = () => { ch.port2.postMessage(0); requestAnimationFrame(go); }; requestAnimationFrame(go); }"""


def page_of(pw, wide):
    b = (pw.webkit if WEBKIT else pw.chromium).launch()
    size = {"width": 1366, "height": 800} if wide else {"width": 390, "height": 844}
    ctx = b.new_context(viewport=size, device_scale_factor=1, has_touch=not wide, is_mobile=not wide and not WEBKIT, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    ctx.add_init_script("localStorage.setItem('ladoga-hint-v2', 'true'); localStorage.setItem('ladoga-look-told', 'true'); localStorage.setItem('ladoga-settings', JSON.stringify({ view: 'full', boat: 'motor', sendLog: false }));")
    p = ctx.new_page(); url = os.environ.get("LIVE_URL") or served.serve()
    p.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
    p.goto(url, wait_until="domcontentloaded")
    p.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0", timeout=60000)
    p.wait_for_timeout(1500)
    p.evaluate("""() => { closeAll?.(); state.overlays.heat = true; applyOverlays(); render(); map.setView([60.35, 32.45], %s, { animate: false }); }""" % (9 if wide else 8.4))
    # nothing red or violet but the stain and the mark, and no round marks with numbers over the stain: they do not grow
    # with the map, and what they cover of it changed its middle by 17 points
    p.add_style_tag(content="i {}" if os.environ.get("HEAT_SHOW") else "#statusChips, #toast, .sos-btn, #btnSos, [data-act=sos], .leaflet-control-container { visibility: hidden !important } .leaflet-marker-icon:not(.heat-mark), .leaflet-marker-shadow { visibility: hidden !important } .leaflet-tile-pane, .leaflet-overlay-pane svg, .leaflet-overlay-pane > canvas:not(.leaflet-heatmap-layer) { opacity: .0 !important } #map { background: #dfe9ee !important }")
    p.wait_for_timeout(1500)
    im = Image.open(io.BytesIO(p.screenshot())); red, _ = find(im, 1)
    if not red: im.save(OUT / "nothing.png"); sys.exit("no red stain on the screen")
    p.evaluate("""([x, y]) => { const box = map.getContainer().getBoundingClientRect(), ll = map.containerPointToLatLng([x - box.left, y - box.top]); window.__mark = L.marker(ll, { interactive: false, zIndexOffset: 9999, icon: L.divIcon({ className: 'heat-mark', iconSize: [9, 9], iconAnchor: [4.5, 4.5], html: '<div style="width:9px;height:9px;background:#ff00ff"></div>' }) }).addTo(map); }""", list(red[:2]))
    p.evaluate(SPY); p.wait_for_timeout(400)
    return b, ctx, p


class Film:
    """every painted frame"""
    def __init__(self, ctx, p):
        self.p, self.frames = p, []
        if WEBKIT: return
        self.c = ctx.new_cdp_session(p)
        self.c.on("Page.screencastFrame", self.got)
        self.c.send("Page.startScreencast", {"format": "jpeg", "quality": 92, "everyNthFrame": 1})

    def got(self, e):
        self.frames.append((e["metadata"].get("timestamp", 0), base64.b64decode(e["data"])))
        self.c.send("Page.screencastFrameAck", {"sessionId": e["sessionId"]})

    def snap(self):
        if WEBKIT: self.frames.append((time.time(), self.p.screenshot(animations="allow")))

    def end(self):
        self.p.wait_for_timeout(900)
        if not WEBKIT: self.c.send("Page.stopScreencast")


def judge(name, film, size):
    """the stain against the mark, and is the stain there at all when its place is well inside the screen"""
    global bad
    inside = film.p.evaluate("window.__off"); far = [x for x in inside if x > 6]
    # how wide a strip at the edge of the screen has no stains at all, cut off by a straight line
    gaps = film.p.evaluate("window.__gap"); bare = [x for x in gaps if x > 20]
    off, lost, seen, worst, rest, line = [], 0, 0, None, None, []
    w, h = size["width"], size["height"]
    for k, (t, raw) in enumerate(film.frames):
        im = Image.open(io.BytesIO(raw))
        if w > 1000: im = im.resize((im.width // 2, im.height // 2), Image.BILINEAR)   # half the size is enough, and quick
        s = im.width / w
        red, mark = find(im, s, rest or (0, 0))
        cut = red and (red[2] < 3 or red[3] < 3 or red[4] > w - 3 or red[5] > h - 3)      # by the edge: it has another middle
        if rest is None and red and mark and not cut: rest = (red[0] - mark[0], red[1] - mark[1])   # as they lay before the hand came
        if not mark or not (60 < mark[0] < w - 60 and 100 < mark[1] < h - 130): continue
        seen += 1
        if not red: lost += 1; d = None
        else:
            if cut or rest is None: continue
            d = math.hypot(red[0] - mark[0] - rest[0], red[1] - mark[1] - rest[1]); off.append(d)
        v = 1e9 if d is None else d
        line.append("-" if d is None else str(round(d)))
        if worst is None or v > worst[0]: worst = (v, k, raw)
    off.sort()
    top = off[-1] if off else None
    # the scale makes the stain a little other in shape: its middle moves by some points, not by tens
    ok = seen >= 8 and not lost and top is not None and top <= 14 and len(inside) > 20 and not far and len(bare) <= 2
    bad += not ok
    print(f"{'ok   ' if ok else 'WRONG'} {name}: frames {len(film.frames)}, with the place in view {seen}; from its place at most {top and round(top)} px, in the middle of all {off and round(off[len(off) // 2])} px; no stain in {lost}; in the browser: {len(far)} frames of {len(inside)} out of place, at most {max(inside, default=0)} px; a bare strip at the edge in {len(bare)}, at most {max(gaps, default=0)} px", flush=True)
    print("      " + " ".join(line))
    if worst: (OUT / f"{name}_worst.jpg").write_bytes(worst[2])
    for i, (t, raw) in enumerate(film.frames):
        if i % 3 == 0: (OUT / name).mkdir(exist_ok=True); (OUT / name / f"{i:04d}.jpg").write_bytes(raw)


def steps(way, n):
    """the way in n small steps between its points"""
    for (x0, y0), (x1, y1) in zip(way, way[1:]):
        for k in range(1, n + 1): yield x0 + (x1 - x0) * k / n, y0 + (y1 - y0) * k / n


FAR = [(219, 540), (219, 820), (225, 830), (219, 540), (210, 250), (219, 540)]


def led(p, film, way):
    """what the two fingers make of the map, frame by frame — for the engine that takes no touches from outside"""
    p.evaluate("""(way) => { const c0 = map.project(map.getCenter(), map.getZoom()), z0 = map.getZoom(); let k = 0; map._stop?.(); map._moveStart(true, false); window.__led = true;
      const go = () => { if (k >= way.length) { map._moveEnd(true); window.__led = false; return; }
        const [x, y] = way[k], z = z0 + .15 * Math.sin(k / 9), q = 2 ** (z - z0), c = L.point(c0.x - (x - way[0][0]), c0.y - (y - way[0][1]));
        map._move(map.unproject(c.multiplyBy(q), z), z, { pinch: true, round: false }); k += 1; requestAnimationFrame(go); }; go(); }""", [list(q) for q in way])
    while p.evaluate("window.__led"): film.snap()


def hold(p, ctx, film, WAY=WAY):
    if WEBKIT: led(p, film, list(steps(WAY, 8 if WAY is not FAR else 30))); return
    c = ctx.new_cdp_session(p)
    def send(kind, pts): c.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y, "id": i} for i, (x, y) in enumerate(pts)]})
    x0, y0 = WAY[0]; cx, cy, gap = 195, 430, 60
    send("touchStart", [(cx - gap, cy)]); send("touchStart", [(cx - gap, cy), (cx + gap, cy)])
    for k, (x, y) in enumerate(steps(WAY, 6 if WAY is not FAR else 24)):          # 4 frames of 30 a second = 133 ms: 6 steps of 22 ms
        g = gap + 8 * math.sin(k / 9)                    # the fingers never keep quite the same distance
        px, py = cx + x - x0, cy + (y - y0) * .9
        send("touchMove", [(px - g, py), (px + g, py)]); p.wait_for_timeout(14)
    send("touchEnd", [])


def finger(p, ctx, film):
    c = ctx.new_cdp_session(p)
    def send(kind, pts): c.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [{"x": x, "y": y, "id": 0} for x, y in pts]})
    for way in ([(195, 430), (195, 250), (210, 600), (190, 300), (195, 430)], [(195, 420), (190, 620)], [(195, 620), (195, 420)], [(195, 430), (290, 560), (110, 300), (195, 430)]):
        send("touchStart", [way[0]])
        for x, y in steps(way, 9): send("touchMove", [(x, y)]); p.wait_for_timeout(9)
        send("touchEnd", []); p.wait_for_timeout(700)


FLICKS = [((0, 0), (60, -170)), ((40, -60), (-30, 150)), ((-20, 90), (70, -140)), ((60, -40), (-120, 60)), ((-90, 30), (80, 40)), ((0, 60), (-10, -150)), ((0, -60), (20, 160)), ((20, 60), (-60, -130)), ((-30, -50), (40, 120)), ((30, 50), (-10, -60))]


def jerk(p, ctx, film):
    """quick throws one after another: the map is caught again while it still rolls or has just stopped (so it is moved on a
    computer: the owner, 01.01.2027) — whatever is drawn anew after the last throw comes in the middle of the next drag"""
    for n, ((x0, y0), (x1, y1)) in enumerate(FLICKS):
        p.mouse.move(700 + x0, 400 + y0); p.mouse.down()
        for x, y in steps([(700 + x0, 400 + y0), (700 + x1, 400 + y1)], 9):
            p.mouse.move(x, y); film.snap()
            if not WEBKIT: p.wait_for_timeout(8)
        if n % 3 == 2: p.wait_for_timeout(260); film.snap()     # held still for a moment: no throw
        p.mouse.up(); p.wait_for_timeout((30, 140, 260, 420)[n % 4]); film.snap()
        if n % 5 == 4:                                            # a long swing that goes on while the map is drawn anew
            p.mouse.move(700, 400); p.mouse.down()
            for x, y in steps([(700, 400), (760, 300), (640, 500), (700, 400)], 10):
                p.mouse.move(x, y); film.snap()
                if not WEBKIT: p.wait_for_timeout(8)
            p.mouse.up(); p.wait_for_timeout(120)


def mix(p, ctx, film):
    """the wheel and the hand at once: the map is taken while its scale is still changing"""
    for n, ((x0, y0), (x1, y1)) in enumerate(FLICKS):
        p.mouse.move(700 + x0, 400 + y0); p.mouse.wheel(0, (-120, 120)[n % 2]); p.wait_for_timeout((40, 90, 160, 320)[n % 4])
        p.mouse.down()
        for x, y in steps([(700 + x0, 400 + y0), (700 + x1, 400 + y1)], 9):
            p.mouse.move(x, y); film.snap()
            if not WEBKIT: p.wait_for_timeout(8)
        p.mouse.up(); p.wait_for_timeout(150); film.snap()


def mouse(p, ctx, film):
    for way in ([(700, 400), (700, 180), (900, 640), (420, 220), (980, 560), (700, 400)], [(700, 400), (450, 560)], [(500, 500), (750, 340)], [(700, 400), (1000, 250), (400, 560), (1000, 250), (700, 400)]):
        p.mouse.move(*way[0]); p.mouse.down()
        for x, y in steps(way, 9):
            p.mouse.move(x, y); film.snap()
            if not WEBKIT: p.wait_for_timeout(7)
        p.mouse.up()
        for _ in range(6): p.wait_for_timeout(110); film.snap()


with sync_playwright() as pw:
    for case in CASES:
        wide = case in ("mouse", "jerk", "mix")
        b, ctx, p = page_of(pw, wide)
        film = Film(ctx, p); p.wait_for_timeout(200)
        if not WEBKIT: film.c.send("Emulation.setCPUThrottlingRate", {"rate": 4})
        {"hold": hold, "far": lambda *a: hold(*a, WAY=FAR), "finger": finger, "mouse": mouse, "jerk": jerk, "mix": mix}[case](p, ctx, film)
        film.end(); judge(case, film, p.viewport_size)
        b.close()
print("ALL RIGHT" if not bad else f"{bad} WRONG")
sys.exit(1 if bad else 0)

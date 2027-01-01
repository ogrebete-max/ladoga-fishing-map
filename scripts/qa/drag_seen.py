"""Everything on the map must stay on its place while the map is dragged: judged by the picture in the middle of the drag,
the finger still on the glass. The owner saw it on 01.01.2027: the stains of the heat went aside and came back.

    python scripts/qa/drag_seen.py OUT [layer,…] [phone|pc]
For each layer alone: the picture before, the picture under way (the finger down), the picture after it.
  slides  — before, moved by the way of the finger, against under way: what does not go with the map shows here;
  returns — under way against after: what jumps back or appears only when the finger is lifted.
Once quietly, once with a GPS fix and a redraw of the points in the middle of the drag (they come every second on the water),
once thrown. Through gentle.py on the owner's computer.
"""
import io
import pathlib
import sys

import maps_menu as mm
import numpy as np
import served
from PIL import Image
from playwright.sync_api import sync_playwright

OUT = pathlib.Path(sys.argv[1]); OUT.mkdir(parents=True, exist_ok=True)
ALL = ["heat", "cluster", "plain", "seasonZones", "rules", "reeds", "lines", "iceZones", "mine", "tracks", "gridIso", "radius", "heat+course", "zoom"]
LAYERS = (sys.argv[2].split(",") if len(sys.argv) > 2 and sys.argv[2] != "all" else ALL)
PC = "pc" in sys.argv[3:]
check = mm.check
AREA = AT = ([60.12, 32.25], 11)
PLACES = {"reeds": ([60.12, 32.15], 13), "rules": ([60.12, 32.33], 11), "mine": ([60.14, 32.24], 12), "tracks": ([60.12, 32.24], 11), "gridIso": ([60.15, 32.25], 12)}


def shot(ph):
    """the glass over the map: without the bar under it"""
    x, y, w, h = ph.p.evaluate("(() => { const b = document.getElementById('map').getBoundingClientRect(); return [b.left, b.top, b.width, b.height].map(Math.round); })()")
    return np.asarray(Image.open(io.BytesIO(ph.p.screenshot(animations="allow"))).convert("L")).astype(np.int16)[y:y + h, x:x + w]


def off(a, b, d):
    """the share of the picture that differs when a is moved by d; only where both are the map, away from the buttons"""
    h, w = a.shape[:2]; dx, dy = d
    x0, x1, y0, y1 = max(0, dx) + 6, w + min(0, dx) - 6, max(0, dy) + 6, h + min(0, dy) - 6
    A, B = a[y0 - dy:y1 - dy, x0 - dx:x1 - dx], b[y0:y1, x0:x1]
    return float((np.abs(A - B) > 24).mean())


def shift(a, b):
    """by how much b is moved against a (phase correlation) and how sure that is"""
    A, B = (np.fft.rfft2(np.abs(i - np.median(i)).clip(0, 60) * np.outer(np.hanning(i.shape[0]), np.hanning(i.shape[1]))) for i in (a, b))
    c = A * np.conj(B); c = np.fft.irfft2(c / (np.abs(c) + 1e-3 * np.abs(c).max() + 1e-9), a.shape); y, x = np.unravel_index(c.argmax(), c.shape)
    return -(x - a.shape[1] if x > a.shape[1] // 2 else x), -(y - a.shape[0] if y > a.shape[0] // 2 else y), float(c.max())


class Finger:
    def __init__(self, ph):
        self.p, self.cdp = ph.p, None if PC else ph.ctx.new_cdp_session(ph.p)   # a mouse needs no CDP: WebKit has none

    def send(self, kind, x=0, y=0):
        if PC:
            {"touchStart": lambda: (self.p.mouse.move(x, y), self.p.mouse.down()), "touchMove": lambda: self.p.mouse.move(x, y), "touchEnd": self.p.mouse.up}[kind]()
        else: self.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": x, "y": y}]})

    def drag(self, x, y, dx, dy, steps=12, ms=16):
        self.send("touchStart", x, y)
        for i in range(1, steps + 1):
            self.send("touchMove", x + dx * i / steps, y + dy * i / steps); self.p.wait_for_timeout(ms)


# The bare map: one layer on a plain ground, no buttons, no tiles — whatever moves, it is the layer.
ALONE = """(k) => { const [name, turn] = k.split('+'); for (const n in layers) if (n !== name && map.hasLayer(layers[n])) map.removeLayer(layers[n]);
  const o = state.overlays; for (const n in o) o[n] = false; o.cluster = name !== 'plain'; if (name in o) o[name] = true; applyOverlays(); render();
  for (const f of ['drawSeasonZones', 'drawRules', 'drawTracks', 'drawSavedTracks', 'drawIceZones', 'drawMine']) { try { (0, eval)(`typeof ${f} === 'function' && ${f}()`); } catch (e) { console.warn(f, e); } }
  if (turn) map.setBearing(40); }"""
# the points come back by themselves at the end of every move: for the other layers they are put out of sight, not taken off
HIDE = "(k) => { document.body.classList.toggle('qa-no-points', !['cluster', 'plain', 'mine'].includes(k.split('+')[0])); }"
# render() waits for the finger to be lifted; what draws the heat by itself does not
AGAIN = "() => { if (map.hasLayer(layers.heat)) layers.heat.setLatLngs(layers.heat._latlngs); }"
PANE = "() => { const r = new DOMMatrix(getComputedStyle(map.getPane('mapPane')).transform); return [r.e, r.f]; }"
CSS = "body > *:not(#map):not(:has(#map)) { visibility: hidden !important } .leaflet-control-container, #toast, #hint, .leaflet-tile-pane, .leaflet-charts-pane { visibility: hidden !important } .leaflet-tile, .qa-no-points .hit, .qa-no-points .marker-cluster { display: none !important }"


with sync_playwright() as pw:
    ph = mm.Phone(pw, served.serve(), {"ladoga-hint-v2": True, "ladoga-view-asked": True}, (1200, 800) if PC else (390, 844))
    f = Finger(ph); w, h = (1200, 800) if PC else (390, 844)
    ph.p.add_style_tag(content=CSS)
    ph.p.evaluate("""() => { window.__up = (sel) => { for (let e = document.querySelector(sel); e && e !== document.body; e = e.parentElement) for (const s of e.parentElement.children) if (s !== e && !s.contains(e)) s.style.visibility = 'hidden'; }; __up('#map');
      const t0 = Date.now() - 3600000; state.trkAll = 1; state.mine.push({ id: 'qa1', lat: 60.14, lon: 32.24, type: 'fish', name: 'Проба', t: Date.now() }, { id: 'qa2', lat: 60.15, lon: 32.27, type: 'fish', name: 'Ещё', t: Date.now() }); drawMine(); trk.list.unshift({ id: 'qa', name: 'Проба', state: 'done', start: t0, end: t0 + 1200000, dist: 3000, dur: 1200000, moving: 1200000, vmax: 3, color: TRACK_COLOR, segs: [Array.from({ length: 40 }, (_, i) => [60.10 + i * .0012, 32.20 + i * .002, t0 + i * 30000, 8, 2])] }); }""")
    # --- the two fingers and the buttons of the zoom: one stain of the heat against a dot that Leaflet itself keeps there
    if "zoom" in LAYERS:
        for turn in (0, 40):
            ph.view(AT); ph.p.evaluate(ALONE, "heat" + ("+t" if turn else "")); ph.p.evaluate(HIDE, "heat")
            ph.p.evaluate("""() => { window.__heatWas = layers.heat._latlngs; layers.heat.setLatLngs([[60.14, 32.31, 1]]); window.__dot = L.circleMarker([60.14, 32.31], { radius: 3, color: '#00f', fillColor: '#00f', fillOpacity: 1, weight: 0 }).addTo(map); map.fire('moveend'); }""")
            ph.p.wait_for_timeout(500)
            where = lambda: ph.p.evaluate("""() => { const c = layers.heat._canvas, x = c.getContext('2d').getImageData(0, 0, c.width, c.height), b = c.getBoundingClientRect(); let n = 0, sx = 0, sy = 0;  // noqa: E731
              for (let i = 3; i < x.data.length; i += 4) if (x.data[i] > 60) { const j = (i - 3) / 4; n += x.data[i]; sx += (j % c.width) * x.data[i]; sy += Math.floor(j / c.width) * x.data[i]; }
              if (!n) return null; const m = new DOMMatrix(); let M = m; for (let e = c; e && e.id !== 'map'; e = e.parentElement) { const s = getComputedStyle(e); if (s.transform !== 'none') { const [ox, oy] = s.transformOrigin.split(' ').map(parseFloat); M = new DOMMatrix().translate(ox, oy).multiply(new DOMMatrix(s.transform)).translate(-ox, -oy).multiply(M); } }
              const p = M.transformPoint(new DOMPoint(sx / n, sy / n)), o = document.getElementById('map').getBoundingClientRect(), d = __dot.getElement().getBoundingClientRect();
              return [p.x + o.left - d.left - d.width / 2, p.y + o.top - d.top - d.height / 2]; }""")
            far = lambda v: (v[0] ** 2 + v[1] ** 2) ** .5 if v else None  # noqa: E731
            t = ", the map turned" if turn else ""
            v = where(); check(v and far(v) < 4, f"at rest{t}: the stain is on its place", v and f"{far(v):.0f} px")
            if not PC:
                cx, cy = 195, 400; two = lambda g, kind: f.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": cx - g, "y": cy, "id": 1}, {"x": cx + g, "y": cy, "id": 2}]})  # noqa: E731
                for a0, a1, word in ((60, 120, "apart"), (130, 60, "together")):
                    two(a0, "touchStart"); worst = 0
                    for i in range(1, 11):
                        two(a0 + (a1 - a0) * i / 10, "touchMove"); ph.p.wait_for_timeout(40); v = where(); worst = max(worst, far(v) if v else 999)
                    check(worst < 6, f"two fingers {word}{t}: the stain keeps its place", f"{worst:.0f} px aside"); ph.p.screenshot(path=str(OUT / f"pinch_{word}_{turn}.png"))
                    two(0, "touchEnd"); ph.p.wait_for_timeout(700); v = where(); check(v and far(v) < 4, f"…and after them{t}", v and f"{far(v):.0f} px"); ph.view(AT); ph.p.wait_for_timeout(400)
            for call, word in (("map.zoomIn()", "the button +"), ("map.zoomOut()", "the button −"), ("map.flyTo([60.16, 32.33], 12, { duration: .8 })", "a flight to a place")):
                ph.p.evaluate(call + "; true"); worst = 0
                for _ in range(8): ph.p.wait_for_timeout(25); v = where(); worst = max(worst, far(v) if v else 0)
                check(worst < 6, f"{word}{t}: the stain keeps its place", f"{worst:.0f} px aside"); ph.p.wait_for_timeout(900)
                v = where(); check(v is None or far(v) < 4, f"…and after it{t}", v and f"{far(v):.0f} px")
            ph.p.evaluate("() => { map.removeLayer(__dot); layers.heat.setLatLngs(__heatWas); map.setBearing(0); }")
    for k in [x for x in LAYERS if x != "zoom"]:
        AT = PLACES.get(k, AREA); ph.p.evaluate(ALONE, k); ph.p.wait_for_timeout(700)
        if k not in ("heat", "heat+course", "cluster", "plain"):
            at = ph.p.evaluate("""(k) => { const b = []; const go = (l) => l.eachLayer ? l.eachLayer(go) : b.push(l.getBounds ? l.getBounds().getCenter() : l.getLatLng ? l.getLatLng() : null); if (layers[k]) go(layers[k]);
              const p = b.filter(Boolean).sort((x, y) => map.distance(x, [60.12, 32.25]) - map.distance(y, [60.12, 32.25]))[0]; return p ? [p.lat, p.lng] : null; }""", k)
            if at: AT = (at, AT[1])
        ph.view(AT); ph.p.evaluate("map.setBearing(0)"); ph.p.evaluate(ALONE, k); ph.p.evaluate(HIDE, k); ph.view(AT); ph.p.wait_for_timeout(900)
        s0 = shot(ph); empty = float((np.abs(s0 - np.median(s0)) > 12).mean())
        if empty < .0005:
            print(f"--    {k}: nothing of it here to look at", flush=True); continue
        for how, d in (("quietly", (110, -140)), ("with a fix and a redraw", (-120, 130)), ("back and forth", (90, 90)), ("a long way", (-60, -330))):
            ph.view(AT); ph.p.wait_for_timeout(350); a = shot(ph); start = ph.p.evaluate(PANE)
            x, y = w // 2, h // 2 + (160 if how == "a long way" else 0)
            f.drag(x, y, *d)
            if how == "with a fix and a redraw":
                ph.p.evaluate("render(); true"); ph.p.evaluate(AGAIN); ph.p.evaluate(HIDE, k); ph.p.wait_for_timeout(120)
                f.send("touchMove", x + d[0], y + d[1])
            if how == "back and forth":
                ph.p.evaluate("render(); true"); ph.p.evaluate(AGAIN); ph.p.evaluate(HIDE, k); d = (-60, 40); f.send("touchMove", x + d[0], y + d[1])
            ph.p.wait_for_timeout(250); m = shot(ph)
            went = ph.p.evaluate(PANE)
            f.send("touchEnd"); ph.p.wait_for_timeout(900); z = shot(ph)
            end = ph.p.evaluate(PANE); way = (round(went[0] - start[0]), round(went[1] - start[1]))
            check(abs(way[0] - d[0]) < 9 and abs(way[1] - d[1]) < 9, f"{k}, {how}: the map follows the finger", f"{way} for {d}") if abs(way[0] - d[0]) >= 9 or abs(way[1] - d[1]) >= 9 else None
            slid = off(a, m, way)
            rest = [round(end[0] - went[0]), round(end[1] - went[1])]
            back = off(m, z, rest)
            whole = float((np.abs(m - z) > 24).mean()) if rest == [0, 0] else None
            Image.fromarray(np.concatenate([a, m, z], axis=1).astype("uint8")).resize((w * 3 // 2, a.shape[0] // 2)).save(OUT / f"{k.replace('+', '_')}_{how.split()[0]}{'_pc' if PC else ''}.png")
            check(slid < .004, f"{k}, {how}: goes with the map", f"{slid:.2%} of the picture is elsewhere")
            # The lines and areas of Leaflet are drawn a tenth of the screen beyond its edge: on a long drag the strip that comes in is empty until the finger is
            # lifted. That is not a jump: what was on the screen from the beginning is judged. The heat has a margin of its own and is judged whole.
            x0, x1, y0, y1 = max(0, way[0]) + 6, a.shape[1] + min(0, way[0]) - 6, max(0, way[1]) + 6, a.shape[0] + min(0, way[1]) - 6
            seen = float((np.abs(m - z)[y0:y1, x0:x1] > 24).mean()) if rest == [0, 0] else back
            check(seen < .004 and (not k.startswith("heat") or back < .004 and (whole is None or whole < .006)), f"{k}, {how}: nothing jumps when the finger is lifted", f"{seen:.2%}" + (f", with the strip that has come in {back:.2%}" if back > .004 else ""))
        # thrown: the map still rolls, the finger is gone. It is held still in the middle of the way for the picture, no event is told
        ph.view(AT); ph.p.wait_for_timeout(350); a = shot(ph); start = ph.p.evaluate(PANE)
        ph.p.evaluate("map.panBy([170, 130], { animate: true, duration: .8 }); true"); ph.p.wait_for_timeout(180)
        ph.p.evaluate("() => { L.Util.cancelAnimFrame(map._panAnim._animId); L.DomUtil.setPosition(map._mapPane, map._getMapPanePos().round()); }"); ph.p.evaluate("render(); true"); ph.p.evaluate(AGAIN); ph.p.wait_for_timeout(200)
        m = shot(ph); went = ph.p.evaluate(PANE); ph.p.evaluate("map._panAnim._animate(); true"); ph.p.wait_for_timeout(1300)
        way = tuple(round(went[i] - start[i]) for i in (0, 1)); slid = off(a, m, way)
        check(20 < -way[0] < 171, f"{k}, thrown: caught on the way", way) if not 20 < -way[0] < 171 else None
        check(slid < .004, f"{k}, thrown, redrawn while it rolls: goes with the map", f"{slid:.2%} of the picture is elsewhere")
        Image.fromarray(np.concatenate([a, m], axis=1).astype("uint8")).save(OUT / f"{k.replace('+', '_')}_thrown{'_pc' if PC else ''}.png")
        # two fingers, exactly twice as wide: the zoom is whole already, so lifting them must not move a thing
        if not PC:
            ph.view(AT); ph.p.wait_for_timeout(350)
            two = lambda g, kind: f.cdp.send("Input.dispatchTouchEvent", {"type": kind, "touchPoints": [] if kind == "touchEnd" else [{"x": w // 2 - g, "y": h // 2, "id": 1}, {"x": w // 2 + g, "y": h // 2, "id": 2}]})  # noqa: E731
            two(60, "touchStart")
            for i in range(1, 11): two(60 + 6 * i, "touchMove"); ph.p.wait_for_timeout(16)
            ph.p.wait_for_timeout(200); zoom = ph.p.evaluate("map.getZoom()"); m = shot(ph); two(0, "touchEnd"); ph.p.wait_for_timeout(900); z = shot(ph)
            dx, dy, sure = shift(m, z)
            Image.fromarray(np.concatenate([m, z], axis=1).astype("uint8")).save(OUT / f"{k.replace('+', '_')}_pinch.png")
            check(abs(zoom - AT[1] - 1) < .02 and (max(abs(dx), abs(dy)) <= 4 or sure < .03), f"{k}, two fingers: on its place before they are lifted", f"{dx}, {dy} px aside, sure {sure:.2f}")
    print("BAD: %d" % len(mm.bad) if mm.bad else "ALL RIGHT", flush=True)
sys.exit(bool(mm.bad))

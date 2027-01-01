"""Every switch of the map, put on and off by a finger, and looked at on the lake itself: does it draw something, and does
the map come back as it was. (every_button.py sees the switch move; whether the lake has changed is asked here.)

    python scripts/qa/switches_seen.py [OUT] [1|7] [switch,switch…]
The switches of other servers (buoys, the picture from space) need the internet.
"""
import datetime as dt
import io
import pathlib
import sys

import quiet  # noqa: F401
import served
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
OUT = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "switches"); OUT.mkdir(parents=True, exist_ok=True)
MONTH = int(sys.argv[2]) if len(sys.argv) > 2 else 1
ONLY = sys.argv[3].split(",") if len(sys.argv) > 3 else []   # some of the switches
VOLKHOV, BAY = ([60.125, 32.30], 13), ([59.98, 31.45], 12)
# the switch → where its drawing must be seen
WHERE = {"iceZones": VOLKHOV, "rules": ([60.155, 32.50], 12), "reeds": ([60.128, 32.235], 13), "lines": ([60.15, 32.33], 13), "mine": ([60.14, 32.27], 14), "tracks": ([60.14, 32.268], 14), "seasonZones": ([60.15, 32.2], 10),
         "myDepth": ([60.15, 32.24], 15), "vvp": ([60.135, 32.318], 15), "community": BAY, "chartIso": VOLKHOV, "gridIso": VOLKHOV, "satDay": ([60.3, 32.0], 9), "seamarks": ([59.955, 31.03], 13),
         "cluster": ([60.1, 32.0], 9), "heat": ([60.1, 32.0], 9), "radius": ([60.2, 32.0], 8), "genshtab": VOLKHOV}
AWAY = {"rules": ([60.13, 32.30], 13), "tracks": ([60.0, 31.5], 12), "vvp": ([60.0, 31.5], 12), "myDepth": ([60.0, 31.5], 11)}
bad = []


def check(ok, what, more=""):
    print(("ok    " if ok else "WRONG ") + what + (f" — {more}" if more != "" else ""), flush=True)
    if not ok: bad.append(what)


with sync_playwright() as pw:
    b = pw.chromium.launch(); ctx = b.new_context(viewport={"width": 390, "height": 844}, has_touch=True, is_mobile=True, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    now = int(dt.datetime(2027, MONTH, 15).timestamp() * 1000)
    ctx.add_init_script("if (!localStorage.getItem('ladoga-mine')) { localStorage.setItem('ladoga-hint-v2', 'true'); localStorage.setItem('ladoga-look-told', 'true'); const t = %d;"
                        "localStorage.setItem('ladoga-mine', JSON.stringify([{ id: 'm1', lat: 60.14, lon: 32.27, name: 'Окунь', tag: 'catch', t }, { id: 'm2', lat: 60.15, lon: 32.24, name: 'Глубина', tag: 'depth', depth: 2.3, t }])); }" % now)
    p = ctx.new_page(); p.on("pageerror", lambda e: check(False, "error in the program", str(e)[:200]))
    p.goto(served.serve(), wait_until="domcontentloaded")
    p.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && chartState.tiles.length > 0", timeout=60000); p.wait_for_timeout(1500)
    p.evaluate("""() => { const t0 = Date.now() - 3600000, seg = Array.from({ length: 40 }, (_, i) => [60.135 + i * 0.0003, 32.262 + i * 0.0003, t0 + i * 30000, 8, 2]);
      const t = { id: 't1', name: 'Проба', state: 'done', start: t0, end: t0 + 1200000, dist: 3000, dur: 1200000, moving: 1200000, vmax: 3, segs: [seg], color: TRACK_COLOR }; trk.list.push(t); trackStore.put(t); (typeof drawTracks === 'function') && drawTracks(); }""")

    def lake(name=""):
        p.wait_for_timeout(700)
        a = None
        for _ in range(24):   # until every tile on the screen is there and two pictures running are the same
            ready = p.evaluate("() => [...document.querySelectorAll('.leaflet-tile')].filter((x) => { const k = x.getBoundingClientRect(); return k.right > 0 && k.bottom > 0 && k.left < innerWidth && k.top < innerHeight; }).every((x) => x.classList.contains('leaflet-tile-loaded'))")
            png = p.screenshot(animations="disabled")
            if ready and png == a: break
            a = png; p.wait_for_timeout(400)
        im = Image.open(io.BytesIO(png)).convert("RGB")
        if name: im.save(OUT / f"{name}.png")
        return im.crop((10, 190, 310, 600))

    def share(x, y):
        d = ImageChops.difference(x, y).convert("L").point(lambda v: 255 if v > 20 else 0); return d.histogram()[255] / (x.size[0] * x.size[1])

    def flip(k, hush=True):
        p.locator("#btnLayers").tap(); p.wait_for_timeout(350)
        if k != "gridIso": p.locator('[data-sheet-tab="show"]').tap(); p.wait_for_timeout(250)
        box = p.locator(f'#modalBody input[data-overlay="{k}"]')
        box.evaluate("(e) => { for (let d = e.closest('details'); d; d = d.parentElement?.closest('details')) d.open = true; }")
        p.locator(f'#modalBody label:has(input[data-overlay="{k}"])').tap(); p.wait_for_timeout(300)
        on = p.locator(f'#modalBody input[data-overlay="{k}"]').is_checked()
        if hush: p.evaluate("document.getElementById('toast').classList.remove('show')")
        p.locator('#modalFoot [data-act="close-top"]').tap(); p.wait_for_timeout(350)
        return on

    p.locator("#btnLayers").tap(); p.wait_for_timeout(350); p.locator('[data-sheet-tab="show"]').tap(); p.wait_for_timeout(250)
    there = p.evaluate("[...document.querySelectorAll('#modalBody input[data-overlay]')].map((e) => e.dataset.overlay)"); p.evaluate("closeAll()")
    for k in there:
        if k not in WHERE: check(False, f"{k}: a switch this check does not know — add where it is seen")
    for k in [*there, "gridIso"]:
        if k not in WHERE or (ONLY and k not in ONLY): continue
        if k == "gridIso": p.evaluate("setMap('sat')")
        c, z = WHERE[k]
        p.evaluate("([c, z]) => map.setView(c, z, { animate: false })", [c, z]); first = lake()
        was = p.evaluate("(k) => !!state.overlays[k]", k)
        on = flip(k); second = lake(f"{k}_{'on' if on else 'off'}")
        check(on != was, f"{k}: the switch moves")
        d = share(first, second)
        if d <= .0008: p.wait_for_timeout(16000 if k == "satDay" else 5000); second = lake(f"{k}_{'on' if on else 'off'}"); d = share(first, second)   # its data come from afar
        check(d > (.0002 if k == "seamarks" else .0008), f"{k}: seen on the lake", f"{d:.2%}")
        if on and k in AWAY:   # the same switch put on far from what it draws: a word and the way there
            flip(k); p.evaluate("([c, z]) => map.setView(c, z, { animate: false })", AWAY[k]); flip(k, hush=False)
            said = p.evaluate("document.getElementById('toast').classList.contains('show') ? document.getElementById('toastText').textContent : ''")
            a = lake(); p.locator("#toastAction").tap(); e = lake(f"{k}_shown"); check(bool(said) and share(a, e) > .05, f"{k}: nothing here — says so and leads there", said)
            p.evaluate("([c, z]) => map.setView(c, z, { animate: false })", [c, z])
        flip(k); d = share(first, lake()); check(d < .004, f"{k}: and back as it was", f"{d:.2%} differs")
        if k == "gridIso": p.evaluate("setMap('charts')")
    b.close()
print("BAD" if bad else "ALL RIGHT", len(bad), flush=True)
sys.exit(1 if bad else 0)

"""The maps are changed as a person does it — the button, the picture, the lake — and judged by the picture on the
screen, never by what the program says about itself. (Until v52 the sea chart lay over every chosen map: `state.base`
was right, the check was green, and the lake did not change for three months. The owner found it on 31.12.2026.)

    python scripts/qa/maps_menu.py PART [OUT] [URL]
      full    every map of the full view: each differs from every other, near and from afar; kept after a restart; «Сбросить»
      owner   the phone of 31.12.2026: the settings of v52 with ggc500 under the chart, the same taps in the same order
      simple  the question of the first start, the simple view, its maps, there and back to the full one
      forms   the phone on its side, a tablet, a computer
      offline the maps without the internet: what is in the phone is shown, about the others the person is told
Needs the internet (the maps are of other servers). One light browser; through gentle.py on the owner's computer.
"""
import io
import itertools
import os
import pathlib
import sys
import time

import quiet  # noqa: F401
import served
from PIL import Image, ImageChops
from playwright.sync_api import sync_playwright

part = sys.argv[1] if __name__ == "__main__" else "nav"   # nav_seen.py takes the phone and the eye from here
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "maps_menu")
ENGINE = os.environ.get("QA_ENGINE", "chromium")   # webkit — the engine of the iPhone
SEEN = 0.20      # a map that changed less than a fifth of the picture is the same map for the eye
NEAR, FAR = ([60.112, 32.262], 13), ([60.16, 32.25], 10)   # the shore in the middle: open water is light blue on every paper map
bad = []


def check(ok, what, more=""):
    print(("ok    " if ok else "WRONG ") + what + (f" — {more}" if more != "" else ""), flush=True)
    if not ok:
        bad.append(what)


def serve():
    if len(sys.argv) > 3:
        return sys.argv[3]
    return served.serve()


class Phone:
    def __init__(self, pw, url, store=None, size=(390, 844)):
        self.b = getattr(pw, ENGINE).launch()
        self.ctx = self.b.new_context(viewport={"width": size[0], "height": size[1]}, device_scale_factor=1, has_touch=True, is_mobile=True,
                                      locale="ru-RU", service_workers="block", ignore_https_errors=True)
        if store:
            import json
            self.ctx.add_init_script("if (!localStorage.getItem('qa-put')) { const s = %s; for (const k in s) localStorage.setItem(k, JSON.stringify(s[k])); localStorage.setItem('qa-put', '1'); }" % json.dumps(store))
        self.p = self.ctx.new_page()
        self.p.on("pageerror", lambda e: check(False, "error in the program", str(e)[:300]))
        self.url = url
        self.open()

    def open(self):
        self.p.goto(self.url, wait_until="domcontentloaded")
        self.p.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && chartState.tiles.length > 0", timeout=60000)
        self.p.wait_for_timeout(700)

    def view(self, at): self.p.evaluate("([c, z]) => map.setView(c, z, { animate: false })", list(at))

    def settle(self, most=14):
        """until every tile on the screen is there: a slow server must not pass for a map that does not change"""
        t = time.time()
        while time.time() - t < most:
            self.p.wait_for_timeout(450)
            if self.p.evaluate("() => { const r = innerWidth, b = innerHeight; const t = [...document.querySelectorAll('.leaflet-tile')].filter((x) => { const k = x.getBoundingClientRect(); return k.right > 0 && k.bottom > 0 && k.left < r && k.top < b; }); return t.length > 3 && t.every((x) => x.classList.contains('leaflet-tile-loaded')); }"):
                break
        self.p.wait_for_timeout(350)

    def lake(self, name=None):
        """the middle of the map, without the buttons round it"""
        png = self.p.screenshot()
        im = Image.open(io.BytesIO(png)).convert("RGB")
        if name:
            im.save(OUT / f"{part}_{name}.png")
        w, h = im.size
        return im.crop((int(w * .05), int(h * .26), int(w * .78), int(h * .62)))

    def tap(self, sel):
        """a finger: what lies under it gets the tap"""
        e = self.p.locator(sel).first
        e.scroll_into_view_if_needed(timeout=4000)
        b = e.bounding_box()
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        under = self.p.evaluate("([s, x, y]) => { const t = document.querySelector(s), u = document.elementFromPoint(x, y); return !!u && (t === u || t.contains(u)); }", [sel, x, y])
        if not under:
            check(False, f"nothing lies over the button {sel}", self.p.evaluate("([x, y]) => { const u = document.elementFromPoint(x, y); return u ? u.outerHTML.slice(0, 120) : 'none'; }", [x, y]))
        self.p.touchscreen.tap(x, y)
        self.p.wait_for_timeout(450)

    def said(self): return self.p.evaluate("document.getElementById('toast').classList.contains('show') ? document.getElementById('toastText').textContent : ''")
    def title(self): return self.p.evaluate("document.getElementById('modal').hidden ? '' : document.getElementById('modalTitle').textContent")

    def sheet(self):
        if not self.title():
            self.tap("#btnLayers")
        check(self.title() == "Карты", "the button «Карты» opens «Карты»", self.title())

    def choose(self, k):
        self.sheet()
        if not self.p.locator(f'.map-tile[data-base="{k}"]').is_visible():
            self.tap(".more-maps > summary")
        name = self.p.locator(f'.map-tile[data-base="{k}"] b').inner_text()
        self.tap(f'.map-tile[data-base="{k}"]')
        check(name in self.said(), f"«{name}»: the program names the map", self.said())
        check(not self.title(), f"«{name}»: the sheet steps aside, the lake is seen")
        return name


def differ(a, b):
    d = ImageChops.difference(a, b).convert("L").point(lambda v: 255 if v > 24 else 0)
    return d.histogram()[255] / (a.size[0] * a.size[1])


def apart(pics, where, least=SEEN):
    for (a, x), (b, y) in itertools.combinations(pics.items(), 2):
        d = differ(x, y)
        # alike by nature: two scales of one survey; the same land under the coloured depths; the same place another summer
        kin = {a, b} in ({"Подробная 1:25 000", "Местность 1:50 000"}, {"Спутник", "Глубины цветом"}, {"Спутник", "Снимки прошлых лет"})
        check(d >= (.05 if kin else least), f"{where}: «{a}» and «{b}» look different", f"{d:.0%}")


def full(pw, url):
    ph = Phone(pw, url)
    ph.view(NEAR); ph.settle(); first = ph.lake("start")
    ph.sheet()
    keys = ph.p.evaluate("[...document.querySelectorAll('.map-tile')].map((b) => b.dataset.base)")
    check(len(keys) >= 9, "the maps in the sheet", ", ".join(keys))
    ph.p.screenshot(path=str(OUT / "full_sheet.png"))
    near, names = {}, {}
    for k in [x for x in keys if x != "topo"]:   # OpenTopoMap draws a sheet for 10–20 s: watched by itself below
        names[k] = ph.choose(k); ph.settle(); near[names[k]] = ph.lake(f"near_{k}")
    apart(near, "near")
    check(differ(first, near[names["charts"]]) < 0.05, "at the first start it is «Карта глубин»", f"{differ(first, near[names['charts']]):.0%}")
    ph.view(FAR); far = {}
    for k in ["charts", "sat", "shade", "osm", "ggc500", "topomapper"]:
        ph.choose(k); ph.settle(); far[names[k]] = ph.lake(f"far_{k}")
    apart(far, "from afar", 0.12)
    # a restart: the same map
    ph.view(NEAR); ph.choose("ggc500"); ph.settle(); ph.p.wait_for_timeout(1300); ph.open(); ph.settle()
    d = differ(near[names["ggc500"]], ph.lake("restart"))
    check(d < 0.12, "after a restart the chosen map is still there", f"{d:.0%} differs")
    ph.sheet(); ph.tap('[data-act="layers-reset"]')
    check("как в самом начале" in ph.said(), "«Сбросить» answers", ph.said())
    ph.tap('[data-act="close-top"]'); ph.settle()
    d = differ(near[names["charts"]], ph.lake("reset"))
    check(d < 0.05, "«Сбросить» brings back «Карта глубин»", f"{d:.0%} differs")
    ph.choose("topo"); ph.p.wait_for_timeout(5200)
    shown, said = differ(near[names["ggc500"]], ph.lake("topo")), ph.said()
    check("медленный" in said or ph.p.evaluate("[...document.querySelectorAll('.leaflet-tile-loaded')].length") > 2, "the slow map: a picture or a word about it", f"{said!r} {shown:.0%}")
    ph.b.close()


OWNER = {"ladoga-overlays": {"reeds": True, "charts": True, "cluster": True, "lines": True, "mine": True, "iceZones": True, "myDepth": True, "shade": False, "gridIso": False, "genshtab": False, "satDay": False},
         "ladoga-base": "ggc500", "ladoga-depth-default-v1": True, "ladoga-depth-default-v2": True, "ladoga-shallow-v2": True, "ladoga-hint-v2": True, "ladoga-view-asked": True}


def owner(pw, url):
    ph = Phone(pw, url, OWNER)
    ph.view(NEAR); ph.settle(); before = ph.lake("before")
    ph.choose("ggc500"); ph.settle(); a = ph.lake("ggc500")
    check(differ(before, a) >= SEEN, "31.12.2026: «Местность 1:50 000» is on the screen at the first tap", f"{differ(before, a):.0%}")
    ph.choose("ggc250"); ph.settle(); b = ph.lake("ggc250")
    check(differ(a, b) >= .05, "…and «Подробная 1:25 000» is another picture", f"{differ(a, b):.0%}")
    ph.tap("#filterBtn")
    check(ph.title() == "Рыба и точки", "the button in the search line opens «Рыба и точки»", ph.title())
    ph.p.screenshot(path=str(OUT / "owner_filter.png"))
    bubbles = lambda: ph.p.evaluate("[...document.querySelectorAll('.leaflet-marker-pane .leaflet-marker-icon')].map((e) => e.className + e.textContent).sort().join('|')")
    n0 = ph.p.evaluate("state.shown.reports")
    ph.tap('[data-act="this-month"]')
    check("Отчёты за январь" in ph.said() or "Отчёты за" in ph.said(), "«Этот месяц» answers", ph.said())
    check(ph.p.locator('[data-act="this-month"]').get_attribute("aria-pressed") == "true", "…and stays pressed")
    n1 = ph.p.evaluate("state.shown.reports"); check(n1 < n0, "…and there are fewer points", f"{n0} → {n1}")
    ph.tap('[data-act="this-month"]')
    check(ph.p.evaluate("state.shown.reports") == n0 and "за все месяцы" in ph.said(), "the second tap takes it off", ph.said())
    ph.tap('[data-act="this-month"]'); ph.tap('[data-act="filters-reset"]')
    check(ph.p.evaluate("state.shown.reports") == n0 and "Отбор снят" in ph.said(), "«Показать все точки» shows all and says so", ph.said())
    ph.tap('[data-act="filters-reset"]'); check("Отбора нет" in ph.said(), "pressed again with nothing to take off — says so", ph.said())
    ph.tap('[data-sheet-tab="show"]'); check(ph.title() == "На карте", "the tab «На карте»", ph.title())
    ph.p.screenshot(path=str(OUT / "owner_show.png"))
    ph.tap('[data-act="layers-reset"]'); ph.tap('[data-act="close-top"]'); ph.settle()
    check(differ(before, ph.lake("reset")) < 0.08, "«Сбросить» brings the sea chart back", f"{differ(before, ph.lake()):.0%}")
    assert bubbles is not None
    ph.b.close()


def simple(pw, url):
    ph = Phone(pw, url, {"ladoga-hint-v2": True, "ladoga-view-asked": 0})  # 0: not asked yet (quiet.py says «asked» for all the other checks)
    ph.p.wait_for_selector("#hint:not([hidden])", timeout=9000)
    ph.p.screenshot(path=str(OUT / "simple_question.png"))
    ph.p.get_by_role("button", name="Простой", exact=True).first.click(); ph.p.wait_for_timeout(700)
    check("Простой вид" in ph.said(), "the choice is confirmed", ph.said())
    ph.view(NEAR); ph.settle(); home = ph.lake("home")
    seen = ph.p.evaluate("[...document.querySelectorAll('button, a')].filter((e) => { const r = e.getBoundingClientRect(); return r.width > 8 && r.height > 8 && r.top >= 0 && r.bottom <= innerHeight && getComputedStyle(e).visibility !== 'hidden' && !e.closest('.leaflet-pane'); }).map((e) => (e.getAttribute('aria-label') || e.innerText).replace(/\\s+/g, ' ').trim())")
    check(len(seen) <= 16, "few buttons on the map", f"{len(seen)}: {seen}")
    check("Клёв" not in seen, "«Клёв» is put away")
    kinds = ph.p.evaluate("[...new Set(state.R.filter((r, i) => state.pass[i]).map((r) => r.kind))]")
    check(set(kinds) <= {"launch", "hazard", "ice_incident"}, "on the map: launches, shoals, accidents", kinds)
    pics = {}
    for k in ["sat", "shade", "osm", "charts"]:
        n = ph.choose(k); ph.settle(); pics[n] = ph.lake(k)
    apart(pics, "simple view")
    ph.sheet(); ph.p.screenshot(path=str(OUT / "simple_sheet.png"))
    ph.p.locator('[data-setting="simpleCatch"]').check(force=True); ph.p.wait_for_timeout(500)
    check("fishing" in ph.p.evaluate("[...new Set(state.R.filter((r, i) => state.pass[i]).map((r) => r.kind))]"), "«Где ловили рыбу» shows the catches")
    ph.p.locator('[data-setting="simpleCatch"]').uncheck(force=True); ph.p.wait_for_timeout(300)
    ph.tap('[data-act="close-top"]')
    # a button that promises catches on the map shows them here too, and the chip with ✕ puts them away again
    catches = "state.R.filter((r, i) => state.pass[i] && CATCH_KINDS.has(r.kind)).length"
    check(ph.p.evaluate(catches) == 0, "no catches on the bare map", ph.p.evaluate(catches))
    for how, call in (("a fish", "showFishOnMap('Окунь')"), ("the month", "enterSeasonMode(false)")):
        ph.p.evaluate(f"{call}; true"); ph.p.wait_for_timeout(900)
        n = ph.p.evaluate(catches); check(n > 0, f"{how} asked for: its catches are on the map", n)
        ph.p.screenshot(path=str(OUT / f"simple_{'fish' if how == 'a fish' else 'month'}.png"))
        if how == "a fish": ph.tap('[data-chip="filter-clear"]')
        else: ph.p.evaluate("closeAll(); true")
        ph.p.wait_for_timeout(700); n = ph.p.evaluate(catches); check(n == 0, f"{how}: put away again", n)
    ph.settle()
    # the whole of «Моё» has the switch on top; there and back
    ph.tap('.nav-bar [data-page="me"]'); ph.p.screenshot(path=str(OUT / "simple_me.png"))
    ph.tap('.view-switch [data-val="full"]'); check("Полный вид" in ph.said(), "the switch on top of «Моё»", ph.said())
    ph.p.screenshot(path=str(OUT / "simple_me_full.png"))
    ph.tap('.nav-bar [data-page="map"]'); ph.settle()
    check(ph.p.locator('.nav-bar [data-page="guide"]').is_visible(), "the full view has «Клёв» again")
    n_full = ph.p.evaluate("state.shown.reports"); check(n_full > 900, "…and all the points", n_full)
    ph.tap('.nav-bar [data-page="me"]'); ph.tap('.view-switch [data-val="simple"]'); ph.tap('.nav-bar [data-page="map"]'); ph.settle()
    d = differ(home, ph.lake("home_again")); check(d < 0.08, "simple again: the same picture as at first", f"{d:.0%} differs")
    ph.p.wait_for_timeout(1200); ph.open(); ph.p.wait_for_timeout(3200)
    check(ph.p.evaluate("document.body.dataset.view") == "simple", "after a restart it is still simple")
    check("Как показывать программу" not in ph.p.evaluate("document.body.innerText"), "…and the question is not asked again")
    ph.b.close()


NO_NET = "Object.defineProperty(navigator, 'onLine', { configurable: true, get: () => %s }); dispatchEvent(new Event('%s'));"


def forms(pw, url):
    """the phone on its side, a tablet, a computer: the chosen map is seen at once there, too, not hidden by the sheet"""
    for name, size in (("land", (844, 390)), ("tablet", (820, 1180)), ("pc", (1366, 800))):
        ph = Phone(pw, url, size=size); ph.view(([60.130, 32.262], 13)); ph.settle()   # the shore in the middle of a low screen, too
        pics = {"charts": ph.lake(f"{name}_charts")}
        for k in ("sat", "shade", "osm", "topomapper"):
            ph.choose(k); ph.settle(); pics[k] = ph.lake(f"{name}_{k}")
        apart(pics, name, .1)   # a low screen is half light water on two of the maps
        ph.b.close()


def offline(pw, url):
    """the phone has the program and the sea chart; the other servers are gone"""
    ph = Phone(pw, url); gone, hang = [False], [False]
    ph.p.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) or not (gone[0] or hang[0]) else None if hang[0] else r.abort())
    ph.view(NEAR); ph.settle(); chart = ph.lake("chart")
    ph.choose("osm"); ph.settle(); osm = ph.lake("osm"); check(differ(chart, osm) >= SEEN, "with the internet «Схема» is seen", f"{differ(chart, osm):.0%}")
    # at home with «Схема», then out on the water, and the signal is gone
    gone[0] = True; ph.p.evaluate(NO_NET % ("false", "offline"))
    ph.view(([60.20, 32.45], 13)); ph.p.wait_for_timeout(2600); ph.settle(); a = ph.lake("lost")
    check("карта глубин" in ph.said(), "the signal is gone: the person is told what is shown", ph.said())
    ph.sheet(); ph.p.screenshot(path=str(OUT / "offline_sheet.png")); check("не загружается без связи" in ph.p.evaluate("document.getElementById('modalBody').innerText"), "…and the sheet says the same")
    ph.tap('.map-tile[data-base="charts"]'); ph.settle(); d = differ(a, ph.lake("lost_chart"))
    check(d < .03, "…and it is the sea chart that was shown", f"{d:.0%} differs")
    # the coloured depths are our own tiles, in the phone as well: nothing may take their place
    ph.sheet(); ph.tap('.map-tile[data-base="shade"]'); ph.p.wait_for_timeout(3000); ph.settle(); c = ph.lake("lost_shade")
    check(ph.p.evaluate("!mapLost.on && map.hasLayer(depthModel.shade)") and differ(a, c) >= SEEN, "«Глубины цветом» without the signal are on the screen, not the sea chart", f"{differ(a, c):.0%} differs")
    # the area downloaded or not — the word is honest
    ph.p.evaluate("store.set('ladoga-pack-charts', { done: 1, total: 1, complete: true, at: Date.now() })")
    check(ph.p.evaluate("standInWord()").endswith("из телефона"), "the area is in the phone: the word says so", ph.p.evaluate("standInWord()"))
    ph.p.evaluate("store.set('ladoga-pack-charts', null)")
    check("не скачана" in ph.p.evaluate("standInWord()"), "the area is not downloaded: the word says so", ph.p.evaluate("standInWord()"))
    for k in ("ggc250", "topomapper"):
        ph.sheet()
        if not ph.p.locator(f'.map-tile[data-base="{k}"]').is_visible(): ph.tap(".more-maps > summary")
        ph.tap(f'.map-tile[data-base="{k}"]'); said = ph.said()
        check("без интернета" in said, f"{k}: the person is told it needs the internet", said)
        ph.settle(); d = differ(a, ph.lake()); check(d < .03, f"{k}: the depths are on the screen, not an empty sheet", f"{d:.0%} differs")
    # the program started anew on the water
    ph.sheet(); ph.tap('.map-tile[data-base="osm"]'); ph.p.wait_for_timeout(1300); ph.ctx.add_init_script("Object.defineProperty(navigator, 'onLine', { configurable: true, get: () => false });")
    ph.open(); ph.p.wait_for_timeout(2500); ph.settle(); d = differ(a, ph.lake("restart")); check(d < .03, "started without the signal: the depths too", f"{d:.0%} differs")
    gone[0] = False; ph.p.evaluate(NO_NET % ("true", "online")); ph.p.wait_for_timeout(4000); ph.settle(); d = differ(a, ph.lake("back"))
    check(d >= .1, "the signal is back: «Схема» is back by itself", f"{d:.0%}")
    # one bar of signal: nothing fails, nothing comes
    hang[0] = True; ph.view(([60.16, 31.75], 13)); ph.p.wait_for_timeout(14500); b = ph.lake("one_bar")
    ph.p.evaluate("setMap('charts')"); ph.p.wait_for_timeout(1500); d = differ(b, ph.lake()); check(d < .03, "one bar of signal: in 12 seconds the depths are there", f"{d:.0%} differs")
    ph.p.unroute_all(behavior="ignoreErrors")   # the requests left hanging
    ph.b.close()


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as pw:
        {"full": full, "owner": owner, "simple": simple, "offline": offline, "forms": forms}[part](pw, serve())
    print("BAD:" if bad else "ALL RIGHT", len(bad) or "", flush=True)
    sys.exit(1 if bad else 0)

"""Small things found by the people who went over the whole program on 25.12.2026.

  python scripts/qa/small.py --part 1..3 [--engine webkit] [--shots DIR]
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
ap.add_argument("--engine", default="chromium", choices=["chromium", "webkit"])  # webkit — the engine of Safari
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


def settle(page, ms=700):
    page.clock.run_for(ms)
    page.wait_for_timeout(150)
    page.clock.run_for(200)


def page_on(b, pw, day, land=False, allowed=True):
    conf = {k: v for k, v in pw.devices["iPhone 13 landscape" if land else "iPhone 13"].items() if k != "default_browser_type"}
    ctx = b.new_context(**conf, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    ctx.add_init_script("localStorage.getItem('ladoga-settings') || localStorage.setItem('ladoga-settings', '{\"look\":\"lociya\"}'); localStorage.setItem('ladoga-geo-on', 'true'); localStorage.setItem('ladoga-hint-v2', 'true'); localStorage.setItem('ladoga-inapp-warned', 'true')")
    # The satellites are ours from the first moment: the page finds them there after a restart too.
    ctx.add_init_script("Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { watchPosition: () => 7, getCurrentPosition() {}, clearWatch() {} } })")
    if not allowed:
        ctx.add_init_script("Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { watchPosition(ok, no) { setTimeout(() => no({ code: 1 }), 400); return 7; }, getCurrentPosition(ok, no) { setTimeout(() => no({ code: 1 }), 400); }, clearWatch() {} } })")
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.clock.install(time=dt.datetime.fromisoformat(f"{day}T10:00:00+03:00"))
    page.goto(BASE, wait_until="domcontentloaded")
    ready(page)
    return ctx, page


def ready(page):
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && !!dangers.cells", timeout=60000)
    page.clock.run_for(3000)
    page.evaluate("""() => { window.__said = []; const s0 = say; say = (t, ...a) => { window.__said.push(t); return s0(t, ...a); };
      window.__fix = (la, lo, acc = 6, v = 0, h = null) => onFix({ coords: { latitude: la, longitude: lo, accuracy: acc, speed: v, heading: h }, timestamp: Date.now() }); }""")


def go(page, at, heading, v, n, back=False):
    lat, lon = at
    for _ in range(n):
        lat, lon = page.evaluate("([a, h, d]) => { const p = destPoint({ lat: a[0], lon: a[1] }, h, d); return [p.lat, p.lon]; }", [[lat, lon], heading, v])
        page.evaluate("([a, o, v, h]) => window.__fix(a, o, 6, v, v > 0.8 ? h : null)", [lat, lon, v, heading])
        page.clock.run_for(1000)
    settle(page)
    return lat, lon


def shot(page, name):
    if args.shots:
        page.screenshot(path=f"{args.shots}/small_{name}_{args.engine}.png")


def part1(b, pw):
    print("1. The map of the bans is about a person with a rod; the menu at the side is whole")
    ctx, page = page_on(b, pw, "2027-07-10")
    page.evaluate("closeAll(); state.overlays.rules = true; drawRules(); layers.rules.addTo(map); map.setView([60.35, 32.5], 9, { animate: false })")
    settle(page)
    tags = page.evaluate("[...document.querySelectorAll('.zone-tag')].map((x) => x.textContent)")
    check(len(tags) >= 4 and not any("Промысел" in t for t in tags), "no plates of the net fishermen", tags)
    check(all(any(w in t for t in tags) for w in ("устье р. Сясь", "устье р. Свирь", "Нижне-Свирский заповедник", "Не всё можно: Исток Невы")), "each mouth, the reserve and the Neva by name", tags)
    shot(page, "bans")
    page.evaluate("[...document.querySelectorAll('.zone-tag')].find((x) => /Сясь/.test(x.textContent)).click()")
    settle(page)
    got = page.evaluate("document.querySelector('#card')?.innerText.slice(0, 200) || ''")
    check("28.1" in got or "Предустьев" in got, "a plate opens the rule", got)
    ctx.close()
    for look in ("lociya", "rubka", "plain"):
        ctx, page = page_on(b, pw, "2027-07-10", land=True)
        page.evaluate("(l) => { applyLook(l); if (typeof applyTheme === 'function') applyTheme(); }", look)
        settle(page)
        cut = page.evaluate("""() => { const nav = document.querySelector('.nav-bar'), r = nav.getBoundingClientRect(), pad = parseFloat(getComputedStyle(nav).paddingRight);
          return [...nav.querySelectorAll('.lbl')].filter((x) => x.offsetParent).map((x) => { const range = document.createRange(); range.selectNodeContents(x); const a = range.getBoundingClientRect(); return [x.textContent, Math.round(a.left - r.left), Math.round(r.right - pad - a.right)]; }).filter((x) => x[1] < 0 || x[2] < 0); }""")
        check(not cut, f"{look}: the words of the side menu are whole", cut)
        shot(page, f"side_{look}")
        ctx.close()


def part2(b, pw):
    print("2. «Трек» without the permission for the place: no recording that waits for ever")
    ctx, page = page_on(b, pw, "2027-07-10", allowed=False)
    page.evaluate("closeAll(); startRec()")
    page.clock.run_for(1500)
    settle(page)
    got = page.evaluate("[!!trk.cur, trk.list.length, document.querySelector('#toast').classList.contains('show') ? document.querySelector('#toast').innerText : '', topLayer()?.kind || '']")
    check(got[0] is False and got[1] == 0, "no empty track is left", got)
    check("Пишу трек" not in got[2] and got[3] != "", "the sheet about the permission, not «Пишу трек»", got)
    shot(page, "denied")
    ctx.close()


def part3(b, pw):
    print("3. A sheet read for a minute in navigation: the map does not run away the second it is closed")
    ctx, page = page_on(b, pw, "2027-07-10")
    page.evaluate("startNav({ lat: 60.35, lon: 32.2, title: 'Банка' }, { ask: false })")
    at = go(page, (60.250, 32.200), 0, 5, 8)
    page.evaluate("map.panBy([260, 0], { animate: false }); setFollow('free'); nav.lastTouch = Date.now()")
    page.evaluate("openNewPoint(60.26, 32.21)")
    settle(page)
    for _ in range(40):
        page.evaluate("([a, o]) => window.__fix(a, o, 6, 0, null)", list(at))
        page.clock.run_for(1000)
    page.evaluate("closeTop()")
    page.wait_for_timeout(300)
    page.clock.run_for(3000)
    page.wait_for_timeout(200)
    got = page.evaluate("[topLayer()?.kind, geo.follow, +state.settings.autoReturn, ui.stack.map((x) => `${x.kind}:${x.title || x.key || (document.querySelector('#modal h2, #modal h3') || {}).textContent || ''}`).join(' > ')]")
    check(got[0] == "nav" and got[1] == "free", "three seconds after closing the map is where the person left it", got)
    page.clock.run_for(got[2] * 1000 + 4000)
    page.wait_for_timeout(200)
    check(page.evaluate("geo.follow") != "free", "and after the countdown it goes back to the boat")
    ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch()
    for n, f in ((1, part1), (2, part2), (3, part3)):
        if args.part in (0, n):
            f(b, pw)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG")
sys.exit(1 if bad else 0)

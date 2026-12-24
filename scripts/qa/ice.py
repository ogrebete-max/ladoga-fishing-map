"""On the ice: what a person who went over the program as a winter angler ran into on 25.12.2026.

  python scripts/qa/ice.py --part 1..5 [--engine webkit] [--shots DIR]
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
        page.screenshot(path=f"{args.shots}/ice_{name}_{args.engine}.png")


def text(page, sel="#modal"):
    return page.evaluate("(s) => { const e = document.querySelector(s); return e && !e.hidden ? e.innerText.replace(/\\s+/g, ' ') : ''; }", sel)


def part1(b, pw):
    print("1. SOS: the way out from under the ice from November to May; the co-ordinates; no satellites yet")
    for day, opened, first, both in (("2027-01-20", "", "Провалился", True), ("2027-04-22", "2027-04-18", "Человек", True), ("2027-05-02", "2027-04-18", "Человек", True), ("2027-07-10", "2027-04-18", "Человек", False)):
        ctx, page = page_on(b, pw, day)
        if opened:
            page.evaluate("(d) => { state.fresh = { ...(state.fresh || {}), navigation: { open: { since: d } } }; }", opened)
        page.evaluate("closeAll(); openSos()")
        settle(page)
        got = page.evaluate("[...document.querySelectorAll('#modal .sos-two button')].map((x) => [x.innerText.trim(), Math.round(x.getBoundingClientRect().top), Math.round(x.getBoundingClientRect().bottom)])")
        check(bool(got) and got[0][0].startswith(first) and (len(got) == 2) == both, f"{day}: «{first}…» first{', the other one under it' if both else ', alone'}", got)
        if both:
            check(got[1][1] - got[0][2] >= 12, f"{day}: a gap between them for a glove", got)
        if day == "2027-01-20":
            check("Ищу спутники" in text(page), "no satellites yet: it says that it searches", text(page)[:300])
            shot(page, "sos_search")
            page.evaluate("window.__fix(60.0602, 31.4802, 8, 0, null)")
            settle(page, 2500)
            wrap = page.evaluate("(() => { const e = document.querySelector('#sosWhere .coord.big'); return e.textContent; })()")
            check("E\u00a031" in wrap and "N\u00a060" in wrap, "the letter is kept with its figures", wrap)
            shot(page, "sos")
        ctx.close()


def part2(b, pw):
    print("2. «Провалился под лёд»: one mark, made as soon as the place is known")
    ctx, page = page_on(b, pw, "2027-01-20")
    count = "state.mine.filter((x) => /Провал под лёд/.test(x.name)).length"
    page.evaluate("closeAll(); openIceFall()")
    settle(page)
    check(page.evaluate(count) == 0 and "Место отмечу" in text(page), "no GPS: it says that the place will be marked", text(page)[-200:])
    page.clock.run_for(40000)
    page.evaluate("window.__fix(60.0602, 31.4802, 8, 0, null)")
    settle(page)
    check(page.evaluate(count) == 1 and "Место отмечено на карте в" in text(page), "the satellites came: marked, and it is said", text(page)[-200:])
    page.evaluate("closeTop()")
    page.wait_for_timeout(300)
    page.clock.run_for(600000)
    page.evaluate("window.__fix(60.0608, 31.4802, 8, 0, null)")
    page.evaluate("openIceFall()")
    settle(page)
    check(page.evaluate(count) == 1, "opened again ten minutes later 60 m away: no second mark", page.evaluate(count))
    ctx.close()


def part3(b, pw):
    print("3. «Отметить машину» without GPS")
    for wait, asks in ((30, False), (720, True)):
        ctx, page = page_on(b, pw, "2027-01-20")
        page.evaluate("closeAll(); markCarHere()")
        page.clock.run_for(wait * 1000)
        page.evaluate("window.__fix(60.0602, 31.4802, 8, 0, null)")
        settle(page)
        got = page.evaluate("[!!state.car, topLayer()?.key || '']")
        check(got == ([False, "car-late"] if asks else [True, ""]), f"GPS {wait} s later: {'asked' if asks else 'marked'}", got)
        if asks:
            shot(page, "car")
            page.evaluate("document.querySelector('#modalFoot [data-act=car-here]').click()")
            settle(page)
            check(page.evaluate("!!state.car && !ui.stack.length"), "«Да» marks it and the sheet closes", page.evaluate("[!!state.car, ui.stack.length]"))
        ctx.close()


def stand(page, at, n, v=(0.0, 0.0)):
    la, lo = at
    for _ in range(n):
        la += v[0] / 111320
        lo += v[1] / 55500
        page.evaluate("([a, o, s]) => window.__fix(a, o, 6, s, null)", [la, lo, (v[0] ** 2 + v[1] ** 2) ** 0.5])
        page.clock.run_for(1000)
    page.wait_for_timeout(100)
    return la, lo


def part4(b, pw):
    print("4. The guard: one sheet whatever the number of alarms; the phone locked for half an hour while the floe went")
    ctx, page = page_on(b, pw, "2027-01-20")
    page.evaluate("closeAll(); guardStart()")
    at = stand(page, (60.0602, 31.4802), 60)
    at = stand(page, at, 420, (0.5, 0.0))
    n = page.evaluate("ui.stack.filter((l) => /^guard/.test(l.key || '')).length")
    alarms = page.evaluate("window.__said.filter((t) => /лёд движется/.test(t)).length")
    check(n == 1 and alarms >= 2, f"{alarms} alarms — one sheet", [n, alarms])
    shot(page, "alarm")
    page.evaluate("document.querySelector('#modal [data-act=guard-off]').click()")
    settle(page)
    page.wait_for_timeout(300)
    check(page.evaluate("[guard.on, ui.stack.length]") == [False, 0], "«Выключить»: off, and no sheet is left", page.evaluate("[guard.on, ui.stack.map((l) => l.key)]"))
    ctx.close()
    ctx, page = page_on(b, pw, "2027-01-20")
    page.evaluate("closeAll(); guardStart()")
    at = stand(page, (60.0602, 31.4802), 60)
    page.evaluate("window.__said = []; Object.defineProperty(document, 'hidden', { configurable: true, get: () => !!window.__hid }); Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => window.__hid ? 'hidden' : 'visible' }); window.__hid = true; document.dispatchEvent(new Event('visibilitychange'))")
    page.clock.fast_forward(1800000)
    page.evaluate("window.__hid = false; document.dispatchEvent(new Event('visibilitychange'))")
    page.clock.run_for(1000)
    said = page.evaluate("window.__said.join(' | ')")
    check("сторож в это время не следил" in said, "unlocked: it says that it was not watching", said)
    stand(page, (at[0] + 500 / 111320, at[1]), 60)
    settle(page)
    got = page.evaluate("[topLayer()?.key || '', document.querySelector('#modal').innerText.replace(/\\s+/g, ' ').slice(0, 260)]")
    check(got[0] == "guard-ask" and "500 м" in got[1], "half a kilometre off: asked at once", got)
    shot(page, "ask")
    ctx.close()


def part5(b, pw):
    print("5. The full view says the ban of the ice on the map; «Назад» twice in the navigator does not leave the program")
    ctx, page = page_on(b, pw, "2026-12-25")
    page.evaluate("""() => { closeAll(); state.fresh = { ...(state.fresh || {}), notices: [{ topic: 'ice', place: 'Кобона', date: '2026-12-10', title: 'О запрете выхода на лёд', url: 'https://example.org/' }, { topic: 'ice', place: 'Шлиссельбург', date: '2026-12-10', title: 'О запрете выхода на лёд', url: 'https://example.org/' }] };
      state.wx = { at: Date.now(), fc: { current: { wind_direction_10m: 200, wind_speed_10m: 3, temperature_2m: 1 }, hourly: { time: [] }, daily: { time: [] } } }; try { renderChips(); } catch (e) { window.__e = String(e); } }""")
    settle(page, 2000)
    got = page.evaluate("[iceBans().length, document.querySelector('#statusChips').innerText.replace(/\\s+/g, ' ')]")
    if got[0]:
        check("Выход на лёд запрещён" in got[1], "the chip over the map", got)
    else:
        print("        (no bans in the local data)")
    shot(page, "chip")
    ctx.close()
    ctx, page = page_on(b, pw, "2027-07-10")
    page.evaluate("closeAll(); startNav({ lat: 60.35, lon: 32.2, title: 'Банка' }, { ask: false })")
    settle(page)
    for i, want in enumerate((["modal", True], ["nav", True], ["modal", True], ["nav", True])):
        page.evaluate("history.back()")
        page.wait_for_timeout(300)
        settle(page)
        got = page.evaluate("[topLayer()?.kind, nav.on]")
        check(got == want, f"«Назад» {i + 1}: {'the question' if want[0] == 'modal' else 'the question closed, the navigation goes on'}", got)
    page.evaluate("confirmEndNav(false)")
    settle(page)
    page.evaluate("document.querySelector('#modal [data-act=nav-end], #modalFoot [data-act=nav-end]').click()")
    page.wait_for_timeout(300)
    settle(page)
    got = page.evaluate("[nav.on, ui.stack.length]")
    check(got == [False, 0], "«Завершить» ends it", got)
    ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch()
    for n, f in ((1, part1), (2, part2), (3, part3), (4, part4), (5, part5)):
        if args.part in (0, n):
            f(b, pw)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG")
sys.exit(1 if bad else 0)

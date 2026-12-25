"""The owner's iPhone at home, 25.12.2026: a white strip under the bottom bar; «Нет GPS» that could not be put away.

  python scripts/qa/iphone_home.py --part 1..3 [--engine webkit] [--shots DIR]     1 the strip, 2 the silent GPS, 3 the same afloat
"""
import argparse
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
ap.add_argument("--engine", default="chromium", choices=["chromium", "webkit"])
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


def page_on(b, pw, height=812, when="2026-12-25T10:00:00", clock=False, screen=812):
    conf = {k: v for k, v in pw.devices["iPhone 13"].items() if k != "default_browser_type"}
    conf["viewport"] = {"width": 375, "height": height}
    ctx = b.new_context(**conf, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    if clock:
        page.clock.install(time=when)
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    # From the icon on the home screen: under the status bar (50 pt), the home line below (34 pt).
    page.add_init_script(f"""localStorage.getItem('ladoga-settings') || localStorage.setItem('ladoga-settings', '{{"voice":true,"sendLog":false}}');
      Object.defineProperty(navigator, 'standalone', {{ get: () => true }});
      Object.defineProperty(screen, 'width', {{ get: () => 375 }}); Object.defineProperty(screen, 'height', {{ get: () => {screen} }});
      document.addEventListener('DOMContentLoaded', () => {{ const s = document.createElement('style'); s.textContent = ':root {{ --safe-t: 50px; --safe-b: 34px; --nav-pad: 14px; }}'; document.head.prepend(s); document.head.append(s); }});""")
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0", timeout=60000)
    return ctx, page


def shot(page, name):
    if args.shots:
        pathlib.Path(args.shots).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(pathlib.Path(args.shots) / f"home_{name}_{args.engine}.png"))


UNDER = """() => { const h = getComputedStyle(document.documentElement).backgroundColor, bar = document.querySelector(document.body.dataset.mode === 'nav' ? '#navBottom' : '#navBar'), n = getComputedStyle(bar);
  return [document.documentElement.classList.contains('low'), h, n.backgroundColor, bar.id === 'navBar' ? n.paddingBottom : '']; }"""


def part1(b, pw):
    print("1. iOS gives a window 53 pt shorter than the screen: no white strip under the bar")
    ctx, page = page_on(b, pw, 759)
    page.wait_for_timeout(3500)
    page.evaluate("closeAll()")
    for look in ("lociya", "rubka", "plain"):
        for theme in ("day", "night"):
            page.evaluate("([l, t]) => { setSetting('look', l); setSetting('theme', t); }", [look, theme])
            page.wait_for_timeout(250)
            low, under, bar, pad = page.evaluate(UNDER)
            check(low and under == bar and pad == "0px", f"{look}, {theme}: what is under the bar has the bar's colour, no second margin", [low, under, bar, pad])
    check(page.evaluate("low.tries") <= 4 and not page.evaluate("[...document.documentElement.children].some((e) => e.tagName === 'DIV')"), "the whole height was asked for a few times, nothing is left behind", page.evaluate("low.tries"))
    page.evaluate("showPage('rules')")
    page.wait_for_timeout(400)
    page.evaluate("document.querySelector('#pageBody').scrollTop = 600; low.since = 0; fixLow()")
    page.wait_for_timeout(2600)
    check(abs(page.evaluate("document.querySelector('#pageBody').scrollTop") - 600) < 3, "a page being read stays where it was read")
    page.evaluate("closeAll(); openSearch()")
    page.wait_for_timeout(500)
    page.locator("#searchInput").fill("вол")
    page.evaluate("low.since = 0; fixLow()")
    page.wait_for_timeout(1500)
    check(page.evaluate("document.activeElement.id") == "searchInput", "the field being typed in keeps the keyboard")
    page.evaluate("closeAll()")
    page.set_viewport_size({"width": 375, "height": 812})
    page.wait_for_timeout(900)
    check(not page.evaluate("document.documentElement.classList.contains('low')") and page.evaluate("getComputedStyle(document.querySelector('#navBar')).paddingBottom") == "14px",
          "the whole height is back: the bar has its margin for the home line again", page.evaluate(UNDER))
    ctx.close()
    ctx, page = page_on(b, pw, 759, screen=759)
    page.wait_for_timeout(1200)
    check(not page.evaluate("document.documentElement.classList.contains('low')"), "a window of the whole screen is left alone")
    ctx.close()


TOP = "(() => { const e = document.querySelector('#navBanner'); return e.hidden ? '' : e.innerText.replace(/\\s+/g, ' ').trim(); })()"
SAID = "window.__said.join(' | ')"


def silent(b, pw, when):
    ctx, page = page_on(b, pw, clock=True, when=when)
    page.evaluate("""() => { window.__said = []; const s0 = say; say = function (t) { window.__said.push(t); return s0.apply(this, arguments); }; window.__asked = 0; gps.src = () => ({ watchPosition: () => 7, getCurrentPosition: (ok, er, o) => { window.__asked += 1; const r = window.__rough; if (r && !o.enableHighAccuracy) setTimeout(() => ok({ coords: { latitude: r[0], longitude: r[1], accuracy: r[2], speed: null, heading: null }, timestamp: Date.now() }), 1500); }, clearWatch() {} }); geo.watchId = 7;
      window.__fix = (la, lo, acc = 60, v = 0, h = null) => onFix({ coords: { latitude: la, longitude: lo, accuracy: acc, speed: v, heading: h }, timestamp: Date.now() }); }""")
    page.clock.run_for(3000)

    def tick(sec):
        for _ in range(sec):
            page.clock.run_for(1000)
    return ctx, page, tick


def part2(b, pw):
    print("2. Indoors, the phone lies still and sends nothing for minutes")
    ctx, page, tick = silent(b, pw, "2026-12-25T10:00:00")
    page.evaluate("closeAll(); __fix(60.12, 30.42); startNav({ lat: 60.16, lon: 30.55, title: 'Банка' }, { quiet: true, ask: false })")
    tick(60)
    check("GPS" not in page.evaluate(TOP) and "сигнала" not in page.evaluate(SAID), "a minute of silence, nobody moves: no message, no voice", [page.evaluate(TOP), page.evaluate(SAID)])
    check(page.evaluate("__asked") >= 1, "the phone is asked for the rough place meanwhile", page.evaluate("__asked"))
    tick(45)
    top = page.evaluate(TOP)
    h = page.evaluate("document.querySelector('#navBanner').offsetHeight")
    check("GPS молчит" in top and page.evaluate("document.querySelector('#navBanner').classList.contains('warn')") and h <= 50, "then one yellow line", [top, h])
    check("сигнала" not in page.evaluate(SAID), "without a voice")
    shot(page, "quiet")
    page.locator("#navBanner [data-act=gps-hide]").click()
    tick(3)
    check(page.evaluate(TOP) == "" or "GPS" not in page.evaluate(TOP), "the cross puts it away", page.evaluate(TOP))
    tick(60)
    check("GPS" not in page.evaluate(TOP), "and it stays away", page.evaluate(TOP))
    page.evaluate("__fix(60.12001, 30.42001)")
    tick(3)
    check(not page.evaluate("lost.told") and "GPS" not in page.evaluate(TOP), "a place came: all is as before")
    # He walks out: the steps go, no fixes — this is a loss.
    page.evaluate("for (let i = 0; i < 6; i++) onStep()")
    tick(50)
    page.evaluate("onStep()")
    tick(3)
    top = page.evaluate(TOP)
    h = page.evaluate("document.querySelector('#navBanner').offsetHeight")
    check("Нет GPS" in top and page.evaluate("document.querySelector('#navBanner').classList.contains('danger')") and h <= 50, "walking without satellites: red, one line high", [top, h])
    check("сигнал" in page.evaluate(SAID).lower(), "and said aloud", page.evaluate(SAID))
    shot(page, "lost")
    page.locator("#navBanner [data-act=nogps]").click()
    page.clock.run_for(700)
    check(page.evaluate("topLayer()?.key") == "nogps", "«Что делать» opens the advice")
    page.evaluate("__fix(60.1201, 30.4201)")
    tick(3)
    check(page.evaluate("topLayer()?.key") != "nogps" and "GPS" not in page.evaluate(TOP), "the signal is back: the advice and the message close by themselves", [page.evaluate("topLayer()?.key"), page.evaluate(TOP)])
    # A place from the Wi‑Fi, rough but the same: no alarm either.
    for i in range(5):
        tick(30)
        page.evaluate("__fix(60.1203, 30.4203, 400)")
    check("Нет GPS" not in page.evaluate(TOP) and "GPS молчит" not in page.evaluate(TOP), "rough places that agree: quiet", page.evaluate(TOP))
    page.evaluate("__fix(60.1203, 30.4203); window.__said = []; window.__rough = [60.1211, 30.4214, 90]")  # 110 m off
    tick(260)
    check("Нет GPS" not in page.evaluate(TOP) and "сигнала" not in page.evaluate(SAID), "four minutes at home, Wi‑Fi answers: no alarm", [page.evaluate(TOP), page.evaluate(SAID)])
    check(page.evaluate("distM(geo.me, { lat: 60.1203, lon: 30.4203 })") < 1 and page.evaluate("trk.cur.segs.flat().every((q) => distM({ lat: q[0], lon: q[1] }, { lat: 60.1201, lon: 30.4201 }) < 60)"),
          "the rough place moves neither the point nor the track")
    page.evaluate("window.__rough = null; __fix(60.1203, 30.4203); window.__said = []")
    for _ in range(260):  # nobody answers, but the phone lies on the table
        page.evaluate("onMotion({ timeStamp: Date.now(), accelerationIncludingGravity: { x: 0.02, y: 0.1, z: 9.8 + Math.random() * 0.05 } })")
        page.clock.run_for(1000)
    check("Нет GPS" not in page.evaluate(TOP) and "сигнала" not in page.evaluate(SAID), "nobody answers, the phone lies without a tremor: no alarm", [page.evaluate(TOP), page.evaluate(SAID)])
    page.evaluate("__fix(60.1203, 30.4203); lost.restT = 0; window.__said = []")
    tick(190)
    check("Нет GPS" in page.evaluate(TOP) and "сигнала" in page.evaluate(SAID), "nothing confirms it for three minutes: the alarm", [page.evaluate(TOP), page.evaluate(SAID)])
    page.locator("#navBanner [data-act=gps-hide]").click()
    tick(2)
    hid = page.evaluate(TOP)
    page.locator("#ntGps").click()
    page.clock.run_for(600)
    check("GPS" not in hid and "Нет GPS" in page.evaluate(TOP) and page.evaluate("topLayer()?.key") == "nogps", "put away, it comes back by a tap on «GPS»", [hid, page.evaluate(TOP)])
    ctx.close()


def part3(b, pw):
    print("3. A boat stood on the open water, the satellites are gone: it may start any moment")
    for name in ("silence", "tower"):
        ctx, page, tick = silent(b, pw, "2027-07-10T10:00:00")
        page.evaluate("closeAll(); __fix(60.36, 32.05, 8); startNav({ lat: 60.45, lon: 32.2, title: 'Банка' }, { quiet: true, ask: false })")
        tick(75)
        check("GPS молчит" in page.evaluate(TOP) and "сигнала" not in page.evaluate(SAID), f"{name}: 75 s, the yellow line without a voice", [page.evaluate(TOP), page.evaluate(SAID)])
        if name == "silence":
            tick(25)  # a minute and a half on the water, not three: at 29 km/h it was 1,4 km without a word (26.12.2026)
        else:
            page.evaluate("__fix(60.375, 32.06, 300)")  # 1.7 km off by the towers: it goes
            tick(3)
        check("Нет GPS" in page.evaluate(TOP) and "сигнала" in page.evaluate(SAID), f"{name}: the real alarm, aloud", [page.evaluate(TOP), page.evaluate(SAID)])
        ctx.close()
    # On the ice, no steps (a snowmobile, or the sensor is refused), nobody answers.
    ctx, page, tick = silent(b, pw, "2027-01-20T10:00:00")
    page.evaluate("closeAll(); __fix(60.36, 32.05, 8); startNav({ lat: 60.45, lon: 32.2, title: 'Банка' }, { quiet: true, ask: false })")
    tick(190)
    check("Нет GPS" in page.evaluate(TOP) and "сигнала" in page.evaluate(SAID), "on the ice without steps: the real alarm in three minutes", [page.evaluate(TOP), page.evaluate(SAID)])
    ctx.close()
    # «Сторож места» is on, the phone lies still, the Wi‑Fi gives a place 120 m away.
    ctx, page, tick = silent(b, pw, "2027-01-20T10:00:00")
    page.evaluate("closeAll(); __fix(60.36, 32.05, 8)")
    tick(2)
    page.evaluate("guardStart()")
    for _ in range(30):
        page.evaluate("__fix(60.36, 32.05, 8)")
        tick(1)
    page.evaluate("window.__said = []; window.__rough = [60.3611, 32.05, 90]")
    tick(170)
    said = page.evaluate(SAID)
    check("относит" not in said and "движ" not in said.replace("не движется ли место", "") and page.evaluate("distM(geo.me, { lat: 60.36, lon: 32.05 })") < 1, "the guard raises no false alarm from the Wi‑Fi", said)
    check("не видит спутников" in said, "and says that it is blind", said)
    ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch()
    for n, f in ((1, part1), (2, part2), (3, part3)):
        if args.part in (0, n):
            f(b, pw)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG")
sys.exit(1 if bad else 0)

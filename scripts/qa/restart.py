"""The phone closed the app in the middle of the trip (an iPhone does it by itself): the way back along the track, the
recording, the man overboard and the drift guard go on from where they were, after one question.

  python scripts/qa/restart.py --part 1..7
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


def page_on(b, pw, day):
    conf = {k: v for k, v in pw.devices["iPhone 13"].items() if k != "default_browser_type"}
    ctx = b.new_context(**conf, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    ctx.add_init_script("localStorage.getItem('ladoga-settings') || localStorage.setItem('ladoga-settings', '{\"look\":\"lociya\"}'); localStorage.setItem('ladoga-geo-on', 'true'); localStorage.setItem('ladoga-hint-v2', 'true')")
    # The satellites are ours from the first moment: the page finds them there after a restart too.
    ctx.add_init_script("Object.defineProperty(navigator, 'geolocation', { configurable: true, value: { watchPosition: () => 7, getCurrentPosition() {}, clearWatch() {} } })")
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


def reopen(page, minutes=2):
    page.wait_for_timeout(300)
    page.clock.run_for(1000)
    page.reload(wait_until="domcontentloaded")
    ready(page)
    page.clock.run_for(minutes * 60000)
    settle(page)
    return page.evaluate("document.getElementById('hint').hidden ? '' : document.getElementById('hint').innerText.replace(/\\s+/g, ' ')")


def tap(page, text):
    page.locator(f"#hint button:has-text('{text}')").click(timeout=5000)
    settle(page)


def part1(b, pw):
    print("1. Back along the track, the app is closed half way")
    ctx, page = page_on(b, pw, "2027-07-10")
    at = go(page, (60.105, 32.316), 0, 5, 3)
    page.evaluate("startNav({ lat: 60.125, lon: 32.33, title: 'Банка' }, { ask: false })")
    at = go(page, at, 0, 5, 60)
    at = go(page, at, 60, 5, 50)
    page.evaluate("closeAll?.()")
    page.evaluate("startRetrace(retraceTrack())")
    at = go(page, at, 240, 5, 70)
    was = page.evaluate("[nav.on, !!nav.retrace, nav.target.title, trk.cur?.state, trk.cur?.id]")
    hint = reopen(page)
    print("       ", hint)
    check("по треку" in hint and "запись трека" in hint, "one question: the way along the track and the recording", hint)
    tap(page, "Продолжить")
    go(page, at, 240, 5, 4)
    now = page.evaluate("[nav.on, !!nav.retrace, nav.target?.title, trk.cur?.state, trk.cur?.id]")
    check(now == was, "the same way back, the same track goes on", [was, now])
    check(not page.evaluate("ui.notices.length"), "no second question")
    ctx.close()


def part2(b, pw):
    print("2. A man overboard, the app is closed; and a simple way, answered «Нет»")
    ctx, page = page_on(b, pw, "2027-07-10")
    at = go(page, (60.105, 32.316), 0, 6, 5)
    page.evaluate("mobMark(geo.me, false)")
    at = go(page, at, 0, 6, 12)
    hint = reopen(page, 1)
    print("       ", hint)
    check("Человек за бортом" in hint, "it asks about the man first", hint)
    tap(page, "Продолжить")
    go(page, at, 180, 3, 3)
    check(page.evaluate("nav.on && !!nav.mob && document.getElementById('navBanner').innerText.includes('Поднят на борт')"), "led to the man again, with 112 and «Поднят на борт»")
    page.evaluate("document.querySelector('[data-act=mob-done]').click()")
    settle(page)
    page.evaluate("ui.endingNav = true; stopNav(); ui.endingNav = false; closeAll()")
    page.evaluate("startNav({ lat: 60.125, lon: 32.33, title: 'Банка' }, { ask: false })")
    go(page, at, 0, 5, 5)
    hint = reopen(page, 1)
    print("       ", hint)
    check("Банка" in hint, "a simple way is offered too", hint)
    tap(page, "Нет")
    check(not page.evaluate("nav.on") and page.evaluate("store.get('ladoga-nav', null)") is None, "«Нет» — forgotten")
    ctx.close()


def part3(b, pw):
    print("3. «Сторож места»: the floe went while the app was closed; it did not; one drove away")
    for name, moved, want in (("the same place", 5, "quiet"), ("180 m in ten minutes", 180, "ask"), ("20 km", 20000, "new")):
        ctx, page = page_on(b, pw, "2027-01-20")
        ice = (60.10, 31.60)
        page.evaluate("guardStart()")
        go(page, ice, 0, 0, 40)
        check(page.evaluate("!!guard.w.anchor"), f"{name}: the place is kept", page.evaluate("[guard.on, geo.watchId]"))
        reopen(page, 10)
        check(page.evaluate("guard.on"), f"{name}: the guard is on again by itself")
        p = page.evaluate("([a, d]) => { const p = destPoint({ lat: a[0], lon: a[1] }, 45, d); return [p.lat, p.lon]; }", [ice, moved])
        go(page, p, 0, 0, 40)
        key, d = page.evaluate("[topLayer()?.key || '', guard.w.d]")
        body = page.evaluate("document.getElementById('modalBody').innerText.replace(/\\s+/g, ' ')") if key else ""
        if want == "ask":
            print("       ", body[:120])
            check(key == "guard-ask" and "закрыта" in body, f"{name}: it asks at once", [key, d, body[:80]])
        else:
            check(key != "guard-ask" and key != "guard-alarm", f"{name}: no question, no alarm", [key, d])
        ctx.close()


def part4(b, pw):
    print("4. A man overboard on the way back by the track: after the rescue the track again; and the phone unlocked: no false «Нет сигнала»")
    ctx, page = page_on(b, pw, "2027-07-10")
    page.evaluate("startNav({ lat: 60.125, lon: 32.33, title: 'Банка' }, { ask: false })")
    at = go(page, (60.105, 32.316), 0, 5, 45)
    at = go(page, at, 60, 5, 40)
    page.evaluate("closeAll?.()")
    page.evaluate("startRetrace(retraceTrack())")
    at = go(page, at, 240, 5, 15)
    was = page.evaluate("nav.target.title")
    page.evaluate("mobMark(geo.me, false)")
    at = go(page, at, 240, 3, 10)
    page.evaluate("document.querySelector('[data-act=mob-done]').click()")
    settle(page)
    got = page.evaluate("[!!nav.retrace, nav.target?.title, !!nav.mob]")
    check(got == [True, was, False], "back along the track, not straight over the shoals", [was, got])
    go(page, at, 240, 5, 5)
    page.evaluate("window.__said = []; Object.defineProperty(document, 'hidden', { configurable: true, get: () => !!window.__hid }); Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => window.__hid ? 'hidden' : 'visible' }); window.__hid = true; document.dispatchEvent(new Event('visibilitychange'))")
    page.clock.fast_forward(240000)
    page.evaluate("window.__hid = false; document.dispatchEvent(new Event('visibilitychange'))")
    page.clock.run_for(4000)
    page.wait_for_timeout(100)
    said = page.evaluate("window.__said.join(' | ')")
    check("Нет сигнала" not in said and "Пропал" not in said, "unlocked after four minutes: no «Нет сигнала GPS»", said)
    page.clock.run_for(45000)
    page.wait_for_timeout(100)
    said = page.evaluate("window.__said.join(' | ')")
    check("сигнал" in said, "but if none come after that, it is said", said)
    ctx.close()


def part5(b, pw, half=0):
    print(f"{7 if half else 5}. «Человек за бортом» while the GPS is late: the mark is where the boat was at the tap, and it is called rough")
    dist = "(a) => nav.target ? Math.round(distM(nav.target, { lat: a[0], lon: a[1] })) : null"
    fwd = "([a, d]) => { const p = destPoint({ lat: a[0], lon: a[1] }, 0, d); return [p.lat, p.lon]; }"
    # (silence before the tap, is the place reckoned, does the helmsman turn, seconds from the tap to the first place, allowed error)
    cases = ((0, True, False, 0, 15), (4, True, False, 0, 15), (8, True, False, 0, 15), (20, True, False, 0, 25),
             (20, False, False, 10, 25), (20, False, True, 12, 45))
    for silent, reckon, turn, wait, most in cases[3:] if half else cases[:3]:
        ctx, page = page_on(b, pw, "2027-07-10")
        page.evaluate("startNav({ lat: 60.35, lon: 32.2, title: 'Банка' }, { ask: false })")
        at = go(page, (60.250, 32.200), 0, 7, 20)
        if not reckon:
            page.evaluate("boatStep = () => {}")
        page.evaluate("window.__t0 = lost.sure.t")
        page.clock.run_for(silent * 1000)
        gone = page.evaluate("(Date.now() - window.__t0) / 1000") * 7
        tap_at = page.evaluate(fwd, [at, gone])
        page.evaluate("window.__said = []; manOverboard()")
        name = f"{silent} s of silence, {'reckoned' if reckon else 'not reckoned'}, {'turned back' if turn else 'straight on'}, GPS {wait} s after the tap"
        if wait:
            page.clock.run_for(wait * 1000)
            # turned: 3 s on, then back
            p = page.evaluate(fwd, [tap_at, 7 * wait if not turn else 7 * 3 - 7 * (wait - 3)])
            page.evaluate("([a, o, h]) => window.__fix(a, o, 6, 7, h)", [*p, 180 if turn else 0])
        settle(page)
        d = page.evaluate(dist, tap_at)
        said = page.evaluate("window.__said.join(' | ')")
        check(d is not None and d <= most, f"{name}: the mark is near the person", d)
        check(("примерное" in said) == (gone > 35 or wait > 3), f"{name}: rough is called rough", said)
        ctx.close()


def part7(b, pw):
    part5(b, pw, 1)


def part6(b, pw):
    print("6. Places that are not new: a saved one handed out again, a clock put back, no GPS at all after «Человек за бортом»")
    fwd = "([a, d]) => { const p = destPoint({ lat: a[0], lon: a[1] }, 0, d); return [p.lat, p.lon]; }"
    ctx, page = page_on(b, pw, "2027-07-10")
    page.evaluate("startNav({ lat: 60.35, lon: 32.2, title: 'Банка' }, { ask: false })")
    at = go(page, (60.250, 32.200), 0, 7, 12)
    old = page.evaluate("[lost.sure.lat, lost.sure.lon, lost.sure.ts]")
    page.clock.run_for(18000)
    page.evaluate("window.__said = []")
    page.evaluate("([a, o, t]) => { for (const [d, dt] of [[0, 0], [0.0001, 1000], [0, 0]]) onFix({ coords: { latitude: a - d, longitude: o, accuracy: 6, speed: 7, heading: 0 }, timestamp: t - dt }); }", old)
    page.clock.run_for(2000)
    got = page.evaluate("[geo.me.est || 'gps', window.__said.join(' | ')]")
    check(got[0] == "boat" and "снова" not in got[1], "a saved place handed out again is not the GPS back", got)
    page.evaluate("([a]) => window.__fix(a[0], a[1], 6, 7, 0)", [page.evaluate(fwd, [at, 140])])
    page.clock.run_for(1500)
    check(page.evaluate("geo.me.est || 'gps'") == "gps", "a new place is")
    took = page.evaluate("""() => { let n = 0; for (let i = 1; i < 9; i++) { const la = geo.me.lat + 0.00006; onFix({ coords: { latitude: la, longitude: 32.2, accuracy: 6, speed: 7, heading: 0 }, timestamp: Date.now() - 3600000 + i * 1000 }); if (geo.me.lat === la) n++; } return n; }""")
    check(took >= 5, "a phone whose clock was put back an hour: the GPS is not refused for an hour", took)
    ctx.close()
    ctx, page = page_on(b, pw, "2027-07-10")
    page.evaluate("window.__said = []; manOverboard()")
    page.clock.run_for(185000)
    page.wait_for_timeout(100)
    said = page.evaluate("window.__said.join(' | ')")
    check("не отмечено" in said, "no GPS for three minutes: it is said", said)
    page.evaluate("window.__said = []; window.__fix(60.15, 32.316, 6, 0, null)")
    settle(page)
    got = page.evaluate("[!!nav.mob, window.__said.join(' | ')]")
    check(not got[0] and "за бортом" not in got[1], "and the first place later calls nobody overboard", got)
    ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch()
    for n, f in ((1, part1), (2, part2), (3, part3), (4, part4), (5, part5), (6, part6), (7, part7)):
        if args.part in (0, n):
            f(b, pw)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG")
sys.exit(1 if bad else 0)

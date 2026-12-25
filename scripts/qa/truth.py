"""What the testers of 24.12.2026 found (site/ice.js and round it): the truth about the ice, a man overboard, a walker
who is not a boat, one touch that loses nothing, honest figures. No sound, no network but this PC.

  python scripts/qa/truth.py [--part 1..4] [--shots DIR]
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
args = ap.parse_args()


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def handle(self):
        try:
            super().handle()
        except ConnectionError:  # the page was closed in the middle of a file
            pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=args.site))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}/"
bad = []


def check(ok, what, got=""):
    print(f"  {'ok   ' if ok else 'WRONG'} {what}" + (f"  → {got}" if got != "" and not ok else ""))
    if not ok:
        bad.append(what)


SETUP = """() => { window.__said = []; const s0 = say; say = function (t) { window.__said.push(t); return s0.apply(this, arguments); };
  window.__restarts = 0; gps.src = () => ({ watchPosition: () => { window.__restarts++; return 7; }, getCurrentPosition() {}, clearWatch() {} }); geo.watchId = 7;
  window.__fix = (la, lo, acc, v, h) => onFix({ coords: { latitude: la, longitude: lo, accuracy: acc, speed: v, heading: h }, timestamp: Date.now() });
  // a second of a walk: the bounce of 1.8 steps a second and a compass that looks along the way (h — the true heading)
  let ph = 0;
  window.__walk = (h, o = {}) => { for (let i = 0; i < 50; i++) { ph += 1.8 / 50; const e = new Event('devicemotion'); Object.defineProperty(e, 'timeStamp', { value: (window.__mt = (window.__mt || 0) + 20) });
      e.accelerationIncludingGravity = { x: 0, y: 0, z: 9.81 + 1.5 * Math.sin(2 * Math.PI * ph) }; window.dispatchEvent(e); }
    const beta = o.pocket ? 85 : 30; let e = new Event('deviceorientation'); Object.assign(e, { beta, gamma: 5, alpha: 0 }); window.dispatchEvent(e);
    e = new Event('deviceorientationabsolute'); Object.assign(e, { absolute: true, alpha: (360 - (h - DECLINATION) + 720) % 360, beta, gamma: 5 }); window.dispatchEvent(e); }; }"""
SAID = "window.__said.splice(0)"
TOP = "document.getElementById('navBanner').hidden ? '' : document.getElementById('navBanner').innerText"


def page_on(b, pw, day, nav=None):
    ctx = b.new_context(**pw.devices["Pixel 7"], locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.clock.install(time=dt.datetime.fromisoformat(f"{day}T10:00:00+03:00"))
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && !!chartState.gridIndex && !!dangers.cells", timeout=60000)
    page.clock.run_for(3000)
    page.evaluate(SETUP)
    return ctx, page


def go(page, start, heading, v, secs, acc=6, fixes=True, walk=False, pocket=False):
    """`secs` seconds from `start` at `v` m/s; returns where one really is."""
    lat, lon = start
    for _ in range(secs):
        lat, lon = page.evaluate("([a, h, d]) => { const p = destPoint({ lat: a[0], lon: a[1] }, h, d); return [p.lat, p.lon]; }", [[lat, lon], heading, v])
        if walk:
            page.evaluate("([h, p]) => window.__walk(h, { pocket: p })", [heading, pocket])
        if fixes:
            page.evaluate("(a) => window.__fix(...a)", [lat, lon, acc, v, heading if v > 0.8 else None])
        page.clock.run_for(1000)
    return lat, lon


def nav(page, p, title="Банка"):
    page.evaluate("([p, t]) => startNav({ lat: p[0], lon: p[1], title: t })", [list(p), title])
    page.clock.run_for(500)


def shot(page, name):
    if args.shots:
        page.screenshot(path=f"{args.shots}/{name}.png")



LIVE = """(o) => { state.live = { ...(state.live || {}), ice_season: { date: o.day, sectors: Object.fromEntries(['volkhov', 'svir', 'petrokrepost', 'south_open', 'center'].map((k, i) => [k, { name: ['Волховская губа', 'Свирская губа', 'бухта Петрокрепость', 'юг открытого озера', 'центр озера'][i], state: o.states[i] || o.states[0] }])) },
    mchs: { warnings: [{ id: 1, level: 'warning', title: 'ПРЕДУПРЕЖДЕНИЕ О МЕТЕОРОЛОГИЧЕСКИХ ЯВЛЕНИЯХ', published: o.day + 'T13:00:00+03:00', valid_to: o.till + 'T00:00:00+03:00', text: 'На дорогах местами гололедица.', url: 'https://47.mchs.gov.ru/x',
      ice: '25-27 декабря повышается вероятность провалов людей и техники под неокрепший лед водоемов Ленинградской области (Источник — процессы ледообразования); 25-27 декабря повышается вероятность травматизма людей падающим с кровель сооружений снегом и льдом' }] } };
  const y = o.day.slice(0, 4) - (o.day.slice(5, 7) < '08' ? 1 : 0);
  state.fresh = { ...(state.fresh || {}), navigation: { closed: { since: y + '-11-12' } }, notices: [['Волхов (город)', '-12-03'], ['Шлиссельбург', '-12-03'], ['Кобона, Леднёво, Лаврово, Чёрное', '-11-24'], ['Паша', '-11-24']].map(([place, d], i) => ({ id: 'n' + i, topic: 'ice', place, date: y + d, title: 'О запрете выхода граждан на лёд', url: 'https://example.org/' + i })) }; }"""
KOBONA = (60.035, 31.545)
OPEN = (60.36, 32.05)
MODAL = "topLayer()?.kind === 'modal' ? document.getElementById('modalTitle').innerText + ' | ' + document.getElementById('modalBody').innerText : ''"


def press(page, act, more=""):
    page.evaluate("(q) => document.querySelector(q).click()", f"[data-act={act}]{more}")
    for _ in range(3):
        page.wait_for_timeout(120)
        page.clock.run_for(300)


with sync_playwright() as pw:
    b = pw.chromium.launch()
    if args.part in (0, 1):
        print("1. The truth about the ice: 24 December, the lake is open, seven bans")
        ctx, page = page_on(b, pw, "2026-12-24")
        page.evaluate(LIVE, {"day": "2026-12-23", "till": "2026-12-28", "states": ["water"]})
        page.evaluate("() => { state.wx = null; showPage('today'); }")
        page.clock.run_for(500)
        t = page.evaluate("document.getElementById('pageBody').innerText")
        top = t[:420]  # the first screen
        shot(page, "ice_today")
        check("Выход на лёд запрещён: Кобона, Шлиссельбург и ещё 2" in top, "the bans are in the first lines", top)
        check("Озеро не замёрзло" in top and "23 дек" in top, "the lake has not frozen — with the date", top)
        check("опасность провалиться под лёд" in top and "кровель" not in t, "МЧС about the ice is told, the roofs are not", top)
        check("❄ лёд" not in top and "Запреты: на любительский" not in top, "no «❄ лёд» by the month alone", top)
        check("явных признаков опасности нет" not in t and "Прогноза нет" in t, "no forecast is not «no danger»")
        # a calm wind and a boat chosen: still no «можно» while the navigation is closed
        page.evaluate("""() => { const o = wxOver; wxOver = () => ({ wind: 2, gust: 3, dir: 180, k: 0 }); state.settings.boat = 'motor'; const html = todaySummaryHtml(bansToday()); wxOver = o; window.__sum = html.replace(/<[^>]+>/g, ' '); }""")
        s = page.evaluate("window.__sum")
        check("навигация закрыта, на лодке нельзя" in s and "можно" not in s, "a calm day does not allow a boat while the navigation is closed", s)
        page.evaluate("closeAll()"); page.wait_for_timeout(200)
        page.evaluate("() => { state.settings.view = 'simple'; applyView(); }")
        go(page, KOBONA, 0, 0, 3)
        chip = page.evaluate("document.querySelector('[data-chip=day]').innerText")
        check("Выход на лёд запрещён" in chip and "Кобона" in chip, "the ban of the place where one stands is on the map", chip)
        page.evaluate("openDaySheet()"); page.clock.run_for(300)
        day = page.evaluate(MODAL)
        check("Озеро не замёрзло" in day and "Кобона: выход на лёд запрещён" in day and "Прогноза нет" in day, "«Сегодня на льду» says it all", day[:500])
        shot(page, "ice_day")
        page.evaluate("closeTop()"); page.wait_for_timeout(200)
        page.evaluate("openWhereSheet()"); page.clock.run_for(300)
        w = page.evaluate(MODAL)
        check("Озеро не замёрзло" in w and "Выход на лёд запрещён" in w, "«Куда идти?» too", w[:600])
        shot(page, "ice_where")
        press(page, "where-place-show")
        page.wait_for_timeout(400)
        check(page.evaluate("topLayer()?.kind") == "card", "«Показать на карте» opens the card of the place", page.evaluate("topLayer()?.kind"))
        ctx.close()

    if args.part in (0, 2):
        print("2. A man overboard from a boat, in June; the hazards of other seasons are silent")
        ctx, page = page_on(b, pw, "2027-06-20")
        go(page, OPEN, 0, 7, 3)
        nav(page, (60.45, 32.05))
        at = go(page, OPEN, 0, 7, 8)
        page.evaluate(SAID)
        page.evaluate("manOverboard()")
        page.clock.run_for(300)
        top = page.evaluate(TOP)
        check("Человек за бортом" in top and "112" in top and page.evaluate("document.getElementById('navBanner').className").endswith("danger"), "red from the first second, with 112", top)
        at = go(page, at, 0, 7, 14)
        said, top = page.evaluate(SAID), page.evaluate(TOP)
        check("Вы на месте" not in top and "сзади, разворачивайтесь" in top, "never «Вы на месте»: how far and where", top)
        check(any("До человека" in s and "сзади" in s for s in said), "the voice tells the distance within 14 s", said)
        page.evaluate("toast('что-то')")
        check(not page.evaluate("document.getElementById('toast').classList.contains('show') && document.getElementById('toastText').textContent === 'что-то'"), "nothing is shown over it")
        shot(page, "mob")
        inview = page.evaluate("map.getBounds().contains([nav.target.lat, nav.target.lon])")
        check(inview, "the place is on the screen")
        press(page, "mob-done")
        check(page.evaluate("nav.on && nav.target.title === 'Банка' && !nav.mob"), "«Поднят на борт»: back to the way that was", page.evaluate("nav.target?.title"))
        names = page.evaluate("hazards().filter(hazardNow).map((h) => h.title).join('; ')")
        check("Промоина" not in names and "корюшк" not in names and len(names) > 100, "June: no holes in the ice, no nets of the spring", names[:200])
        check(page.evaluate("""() => { // the boat goes north, the track is 120 m to the west of it
            const me = geo.me, w = destPoint(me, 270, 120), pts = [-600, 600].map((d) => destPoint(w, 0, d)), was = [geo.cog, geo.sog, geo.courseT];
            const line = []; for (let d = -600; d <= 600; d += 10) { const p = destPoint(w, 0, d); line.push([p.lat, p.lon, 1000 + d, 5, 5]); }
            const path = rtBuild([line], { forward: true }), loc = rtLocate(path, me, null);
            nav.retrace = { path, loc, via: rtPointAt(path, loc.along + 30), offTrack: { side: 'right', d: 120 } };
            const s = trackSay(); nav.retrace = null; return s; }""") == ". След левее, 120 метров", "by a shoal: where the track is")
        ctx.close()

    if args.part in (0, 3):
        print("3. On foot over the ice is not a boat; a boat is still a boat")
        ctx, page = page_on(b, pw, "2027-01-20")
        page.evaluate(LIVE, {"day": "2027-01-19", "till": "2027-01-22", "states": ["ice", "ice", "ice", "ice", "water"]})
        find = """() => { for (let la = 60.05; la < 60.45; la += 0.004) for (let lo = 31.5; lo < 32.6; lo += 0.008) { const g = gridDepth({ lat: la, lon: lo }); if (!(g > 2.5) || reedsAt({ lat: la, lon: lo })) continue;
          for (const k of [0.002, 0.004]) for (const s of [1, -1]) { const h = gridDepth({ lat: la + s * k, lon: lo }); if (h != null && h >= 0 && h < 1.2) return [la, lo, s]; } } return null; }"""
        shallow = page.evaluate(find)
        for _ in range(20):  # the files of the depth grid are read when first asked for
            if shallow:
                break
            page.wait_for_timeout(500)
            shallow = page.evaluate(find)
        side = shallow[2]
        nav(page, (shallow[0] + 0.05 * side, shallow[1]))
        page.evaluate(SAID)
        go(page, shallow[:2], 0 if side > 0 else 180, 1.3, 60, walk=True)
        said = page.evaluate(SAID)
        check(not any("мел" in s.lower() for s in said), "a walker hears nothing of shoals", said)
        check(page.evaluate("!document.getElementById('nfDepthBox').classList.contains('shallow')"), "and the depth is not orange")
        page.evaluate("() => { lost.motionT = 0; lost.stepT = 0; nav.said = {}; }")
        go(page, (shallow[0] - 0.003 * side, shallow[1]), 0 if side > 0 else 180, 7, 40)
        said = page.evaluate(SAID)
        check(any("мел" in s.lower() for s in said), "a boat at 25 km/h in the same month does", said)
        page.evaluate("openNavMore()"); page.clock.run_for(300)
        check("Провалился под лёд" in page.evaluate(MODAL), "the rescue on the ice is in «Ещё»")
        page.evaluate("closeTop()"); page.wait_for_timeout(300); page.clock.run_for(700)
        page.locator("#btnLayers").click()  # the row in «Ещё» is gone since 24.12.2026: the button is on the screen
        page.wait_for_timeout(200); page.clock.run_for(600)
        check(page.evaluate("topLayer()?.key") == "layers", "the layers open from the navigator by their button", page.evaluate("topLayer()?.key"))
        page.evaluate("closeTop()"); page.wait_for_timeout(300)
        page.evaluate("guardStart()")
        page.evaluate("openNavMore()"); page.clock.run_for(300)
        press(page, "guard-sheet")
        check(page.evaluate("topLayer()?.key") == "guard", "«Сторож места» of the navigator opens", page.evaluate("topLayer()?.key"))
        page.evaluate("closeTop()"); page.wait_for_timeout(300)
        n = page.evaluate("state.mine.length")
        page.evaluate("openSos()"); page.clock.run_for(300)
        press(page, "ice-fall")
        t = page.evaluate(MODAL)
        check(t.startswith("Провалился под лёд") and "Не подходите к краю" in t and "N\u00a060°" in t and page.evaluate("nav.target.title") == "Банка", "«Провалился под лёд»: 112, the place, what to do — and it leads nowhere", t[:200])
        check(page.evaluate("state.mine.length") == n + 1, "the place is marked")
        shot(page, "ice_fall")
        ctx.close()

    if args.part in (0, 4):
        print("4. One touch loses nothing; honest figures")
        ctx, page = page_on(b, pw, "2027-06-20")
        go(page, OPEN, 0, 0, 3)
        page.evaluate("markCarHere()")
        car = page.evaluate("state.car")
        at = go(page, OPEN, 0, 7, 70)
        page.evaluate("openCarCard()"); page.clock.run_for(300)
        press(page, "car-here")
        check("Машина сейчас здесь?" in page.evaluate(MODAL) and page.evaluate("state.car") == car, "far from the car it asks first", page.evaluate(MODAL))
        press(page, "car-here", "[data-sure]")
        check(page.evaluate("state.car.lat") > car["lat"], "«Да, переставить» moves it")
        page.evaluate("document.getElementById('toastAction').click()")
        check(page.evaluate("state.car.lat") == car["lat"], "«Вернуть прежнюю» gives it back")
        page.evaluate("startRec()"); go(page, at, 0, 2, 10)
        page.evaluate("openSaveSheet()"); page.clock.run_for(300)
        page.evaluate("closeTop()"); page.wait_for_timeout(300); page.clock.run_for(300)
        check(page.evaluate("trk.cur?.state") == "rec", "✕ in «Сохранить трек»: the recording goes on", page.evaluate("trk.cur?.state"))
        page.evaluate("pauseRec()"); page.evaluate(SAID)
        go(page, at, 90, 3, 60)
        check(any("След не пишется" in s for s in page.evaluate(SAID)), "moving on a pause: it is said")
        wrong = page.evaluate("""() => state.M.filter((m) => m.kind === 'launch' || (m.kind === 'service' && state.R[m.r[0]].sub === 'parking')).filter((m) => distM(driveTo(m), m) > 60).length""")
        check(wrong == 0, "by car to a launch or a car park — to itself", wrong)
        acc = page.evaluate("""() => { const f = (p) => pointAccuracyHtml([{ r: { cls: 'C', prec: p } }]).replace(/<[^>]+>/g, ''); return [f(3700), f(15), f(null)]; }""")
        check("±3,7 км" in acc[0] and acc[1] == "" and "±1 км" in acc[2], "the accuracy is the one of the record", acc)
        cnt = page.evaluate("""() => { state.f.fish = new Set(['Судак']); state.f.months = new Set([6]); render(); const w = filteredWaypoints().length; const n = state.shown.catches; const t = state.shown.markers; return [w, n, t]; }""")
        check(cnt[0] == cnt[1] and 0 < cnt[1] < cnt[2] / 3, "«Судак, июнь»: only the places of the catches are counted and exported", cnt)
        ctx.close()
    b.close()

print("\n" + (f"WRONG: {len(bad)} — " + "; ".join(bad) if bad else "ALL RIGHT"))
sys.exit(1 if bad else 0)

#!/usr/bin/env python3
"""The things a person on the water or on the ice must be able to trust (review of 24.12.2026): each check failed
before the fix. The phone's clock is moved by hand, so it takes under a minute. No sound, no network but this PC.

  python scripts/qa/safety.py [--part 1|2|3|4] [--rev COMMIT] [--site DIR]     # without --part they run one after another;
                                                             # DIR: another copy of site/, e.g. the release before
"""
import argparse
import datetime as dt
import functools
import http.server
import pathlib
import subprocess
import sys
import threading

from playwright.sync_api import sync_playwright
import quiet  # noqa: F401 — no sound from tests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ap = argparse.ArgumentParser()
ap.add_argument("--site", default=str(pathlib.Path(__file__).resolve().parents[2] / "site"))
ap.add_argument("--rev", default="")  # the scripts of this commit instead: --rev 76af2dd17 must fail
ap.add_argument("--part", type=int, default=0)
args = ap.parse_args()


class H(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def handle(self):
        try:
            super().handle()
        except ConnectionError:  # the page was closed in the middle of a file
            pass

    def do_GET(self):
        name = self.path.split("?")[0].lstrip("/")
        if args.rev and name.endswith(".js") and "/" not in name:
            body = subprocess.run(["git", "show", f"{args.rev}:site/{name}"], cwd=args.site, capture_output=True, check=True).stdout
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        else:
            super().do_GET()


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(H, directory=args.site))
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}/"
bad = []


def check(ok, what, got=""):
    print(f"  {'ok   ' if ok else 'WRONG'} {what}" + (f"  → {got}" if got != "" and not ok else ""))
    if not ok:
        bad.append(what)


FC = """(o) => { const p = (n) => String(n).padStart(2, '0'), n = 144, now = Date.now(), t0 = now - (o.old || 0) * 3600000 - 24 * 3600000, time = [];
  for (let k = 0; k < n; k++) { const d = new Date(t0 + k * 3600000); time.push(`${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:00`); }
  const f = (v) => new Array(n).fill(v), w = o.wind, dir = o.dir;
  state.wx = { at: now - (o.old || 0) * 3600000, place: wxPlace().id, sea: null, fc: { current: { time: time[24], temperature_2m: 0, wind_speed_10m: w, wind_direction_10m: dir, wind_gusts_10m: w + 2, weather_code: 3 },
    hourly: { time, wind_speed_10m: f(w), wind_direction_10m: f(dir), wind_gusts_10m: f(w + 2), temperature_2m: f(0), weather_code: f(3), snowfall: f(0), precipitation: f(0), visibility: f(20000), pressure_msl: f(1013), surface_pressure: f(1013) },
    daily: { time: [], sunrise: [], sunset: [] } } };
  state.settings.boat = 'motor'; const d = dayVerdict(); return { word: d.word, short: d.short, warns: d.warns.map((x) => x.short), where: whereWord() }; }"""
HOOK = """() => { window.__said = []; window.__beeps = [];
  const s0 = say; say = function (t, o) { if (state.settings.voice) window.__said.push(t); return s0.apply(this, arguments); };
  const b0 = beep; beep = function (k) { window.__beeps.push(k); return b0.apply(this, arguments); };
  geo.watchId = 'demo'; state.settings.autoTrack = false; }"""
FIX = """([lat, lon, acc, v, h]) => { onFix({ coords: { latitude: lat, longitude: lon, accuracy: acc, speed: v, heading: h }, timestamp: Date.now() });
  const b = document.getElementById('navBanner'); return { banner: b.hidden ? '' : b.innerText, arrived: nav.arrived, reeds: nav.inReeds, left: nav.retrace?.left }; }"""


def page_on(browser, pw, day, block=None):
    ctx = browser.new_context(**pw.devices["Pixel 7"], locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    page = ctx.new_page()
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) and not (block and block in r.request.url) else r.abort())
    page.clock.install(time=dt.datetime.fromisoformat(f"{day}T10:00:00+03:00"))
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && !!chartState.gridIndex && !!dangers.cells", timeout=60000)
    page.clock.run_for(3000)
    return ctx, page


def drive(page, pts, speed=6, acc=5):
    """Along pts (lat, lon) at `speed` m/s, one fix a second."""
    rows = []
    way = page.evaluate("""([pts, v]) => { const out = []; for (let i = 1; i < pts.length; i++) { const a = { lat: pts[i - 1][0], lon: pts[i - 1][1] }, b = { lat: pts[i][0], lon: pts[i][1] };
      const L = distM(a, b), h = bearing(a, b); for (let d = 0; d < L; d += v) { const p = destPoint(a, h, d); out.push([p.lat, p.lon, h]); } } return out; }""", [pts, speed])
    for la, lo, h in way:
        rows.append(page.evaluate(FIX, [la, lo, acc, speed, h]))
        page.clock.run_for(1000)
    return rows


with sync_playwright() as pw:
    b = pw.chromium.launch()

    if args.part in (0, 1):
        print("1. Ice by the month, the day's word")
        ctx, page = page_on(b, pw, "2027-02-10")
        got = page.evaluate("[1,2,3,4,5,6,7,8,9,10,11,12].filter((m) => isIceMonth(m))")
        check(got == [1, 2, 3, 4, 12], "December – April are ice months, February too", got)
        r = page.evaluate(FC, {"wind": 7, "dir": 180})
        check(r["word"].startswith("Лёд") and any("Отжимной" in w for w in r["warns"]), "10 February, south wind 7 m/s: «Лёд: опасно», not «Можно выходить»", r)
        check(r["where"] == "Куда идти?", "10 February: «Куда идти?»", r["where"])
        ctx.close()
        ctx, page = page_on(b, pw, "2026-11-20")
        r = page.evaluate(FC, {"wind": 14, "dir": 0})
        check(any("северн" in w or "Ветер" in w for w in r["warns"]), "20 November, north wind 14 m/s: a boat is warned", r)
        ctx.close()
        ctx, page = page_on(b, pw, "2027-06-20")
        r = page.evaluate(FC, {"wind": 2, "dir": 0})
        check(r["word"] == "Можно выходить", "June, calm, a fresh forecast: «Можно выходить»", r)
        r = page.evaluate(FC, {"wind": 2, "dir": 0, "old": 48})
        check(r["word"] != "Можно выходить", "June, calm, a forecast two days old: not «Можно выходить»", r)

        print("2. The lake level set by hand")
        page.evaluate("() => { state.settings.levelHand = 1.6; state.settings.levelHandT = Date.now(); renderChips(); }")
        check(page.evaluate("levelNow()") == 1.6, "holds after it is set")
        check("вручную" in page.evaluate("document.getElementById('statusChips').innerText"), "is seen on the map")
        page.clock.run_for(100)
        page.evaluate("() => { state.settings.levelHandT = Date.now() - 25 * 3600000; }")
        check(page.evaluate("levelNow()") != 1.6, "a day later the report's figure is back")
        page.evaluate("() => { state.settings.levelHand = 1.6; state.settings.levelHandT = Date.now(); renderChips(); }")
        page.evaluate("document.querySelector('[data-chip=\"level\"]')?.click()")
        check(page.evaluate("levelNow()") != 1.6, "one tap on the chip puts it back", page.evaluate("levelNow()"))

        print("3. SOS")
        page.evaluate("() => { geo.watchId = 'demo'; onFix({ coords: { latitude: 60.25, longitude: 32.2, accuracy: 8, speed: 0, heading: null }, timestamp: Date.now() }); }")
        page.clock.run_for(100)
        page.evaluate("() => { geo.me.t -= 40 * 60000; openSos(); }")
        page.clock.run_for(500)
        t = page.evaluate("document.getElementById('sosWhere')?.innerText || ''")
        check("назад." in t, "an old place is marked as old")
        tel = page.evaluate("[...document.querySelectorAll('.phone-row')].map((a) => a.getAttribute('href'))")
        check(tel and all(len(x) <= 17 for x in tel), "every phone is one number", [x for x in tel if len(x) > 17])
        page.clock.run_for(3000)
        page.evaluate(FIX, [60.27, 32.2, 6, 0, None])
        page.clock.run_for(500)
        t = page.evaluate("document.getElementById('sosWhere')?.innerText || ''")
        check("16.200" in t, "the new place is shown as soon as it comes", t[:260])
        ctx.close()

    if args.part in (0, 2):
        print("4. Back by the track that passes near its own beginning")
        ctx, page = page_on(b, pw, "2027-06-20")
        page.evaluate(HOOK)
        # From the slip 500 m east, across 25 m to the next channel, back west past the slip and 300 m further.
        pts = page.evaluate("""() => { const s = { lat: 60.3, lon: 32.2 }, e = destPoint(s, 90, 500), f = destPoint(e, 0, 25), w = destPoint(f, 270, 800); return [s, e, f, w].map((p) => [p.lat, p.lon]); }""")
        page.evaluate("""(pts) => { const out = []; let t = Date.now() - 3600000; for (let i = 1; i < pts.length; i++) { const a = { lat: pts[i - 1][0], lon: pts[i - 1][1] }, b = { lat: pts[i][0], lon: pts[i][1] }; const L = distM(a, b), h = bearing(a, b);
          for (let d = 0; d < L; d += 6) { const p = destPoint(a, h, d); out.push([p.lat, p.lon, t, 5, 6]); t += 1000; } }
          startRetrace({ id: 'q', name: 'проба', start: Date.now() - 3600000, segs: [out] }, {}); }""", pts)
        # Two lines 25 m apart: open water between them or a crack, reeds — the person is asked (26.12.2026).
        check(page.evaluate("topLayer()?.key") == "home-way", "the way there and back side by side: it asks which one to lead by", page.evaluate("topLayer()?.key"))
        page.evaluate("document.querySelector('[data-act=home-whole]').click()")
        page.clock.run_for(500)
        rows = drive(page, pts[::-1], speed=12)
        early = [r for r in rows if r["arrived"] and (r["left"] or 0) > 100]
        check(not early, "no «Вы на месте» with the way still ahead", early[:1])
        check(rows[-1]["arrived"], "«Вы на месте» at the end of the track", rows[-1])
        ctx.close()

    if args.part in (0, 3):
        print("5. No depth files: open water is not reeds")
        ctx, page = page_on(b, pw, "2027-06-20", block="/data/depth/")
        page.evaluate(HOOK)
        page.evaluate("startNav({ lat: 60.34, lon: 32.2, title: 'Проба' })")
        rows = drive(page, [[60.30, 32.2], [60.306, 32.2]], speed=10)
        check(not any(r["reeds"] for r in rows), "not taken for reeds", sum(r["reeds"] for r in rows))
        check(any("о мелях не предупреждаю" in r["banner"] for r in rows), "it is said that there are no shoal warnings", rows[-1])

        print("6. GPS lost on the way")
        page.evaluate("window.__said.length = 0")
        page.clock.run_for(18000)
        got = page.evaluate("[window.__said, document.getElementById('navBanner').innerText]")
        check(any("GPS" in x for x in got[0]) and "GPS" in got[1], "told by voice and on the screen within 18 s", got)

        print("7. Man overboard")
        page.evaluate("() => { stopNav(); geo.me = null; geo.hist = []; window.__said.length = 0; manOverboard(); }")
        page.evaluate(FIX, [60.40, 32.3, 1800, 0, None])
        n = page.evaluate("state.mine.filter((m) => /за бортом/.test(m.name)).length")
        check(n == 0, "not marked by a fix of ±1800 m", n)
        page.clock.run_for(2000)
        page.evaluate(FIX, [60.306, 32.2, 6, 3, 0])
        m = page.evaluate("state.mine.filter((m) => /за бортом/.test(m.name)).map((m) => m.lat)")
        check(len(m) == 1 and 0 <= 60.306 - m[0] < 0.0001, "marked by the first good fix, put back by the two seconds of the way", m)
        ctx.close()
    if args.part in (0, 4):
        print("8. Tracks and marks are not lost")
        ctx, page = page_on(b, pw, "2027-06-20")
        T = "{ id: '%s', name: '%s', state: 'done', start: Date.now(), end: Date.now(), dist: 100, dur: 1000, segs: [[[60.3, 32.2, 1, 5, 1], [60.301, 32.2, 2, 5, 1]]] }"
        page.evaluate("async () => { const run = trackStore.run; let n = 0; trackStore.run = function (m, f) { if (m === 'readwrite' && n++ < 2) return Promise.reject(new Error('lost')); return run.call(this, m, f); };"
                      f" await trackStore.put({T % ('ta', 'A')}); await trackStore.put({T % ('tb', 'B')}); }}")
        page.reload(wait_until="domcontentloaded")
        page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0", timeout=60000)
        page.clock.run_for(3000)
        got = page.evaluate("trk.list.map((t) => t.id).sort()")
        check(got == ["ta", "tb"], "both tracks are there after the database failed once", got)
        got = page.evaluate("""() => { localStorage.setItem('ladoga-live', JSON.stringify('x'.repeat(400000))); let n = 0;
          try { for (;; n++) localStorage.setItem('ladoga-test-fill' + n, 'y'.repeat(100000)); } catch { /* full */ }
          try { for (let k = 0; ; k++) localStorage.setItem('ladoga-test-small' + k, 'y'.repeat(200)); } catch { /* full */ }
          state.mine = Array.from({ length: 200 }, (_, i) => ({ id: 'm' + i, lat: 60.3, lon: 32.2, name: 'Метка ' + i, t: 1 })); saveMine();
          return (JSON.parse(localStorage.getItem('ladoga-mine') || '[]')).length; }""")
        check(got == 200, "marks are kept when the storage is full of saved reports", got)
        ctx.close()
    if args.part in (0, 4):
        print("9. Navigation of small boats")
        ctx, page = page_on(b, pw, "2026-11-20")
        nav = "([day, fresh]) => { state.fresh = { navigation: fresh }; const n = navigationState(new Date(day + 'T12:00')); return n.closed ? 'closed' : n.doubt ? 'ask' : 'open'; }"
        opened = {"open": {"since": "2027-04-20", "url": "https://t.me/acclenobl/1"}}
        for day, fresh, want in (("2026-11-15", {}, "open"), ("2026-11-16", {}, "closed"), ("2027-04-10", {}, "closed"),
                                 ("2027-05-02", {}, "ask"), ("2027-04-20", opened, "open"), ("2027-07-01", opened, "open"),
                                 ("2027-12-02", opened, "ask")):
            got = page.evaluate(nav, [day, fresh])
            check(got == want, f"{day}{' (opening heard of)' if fresh else ''}: {want}", got)
        page.evaluate("state.fresh = {}")
        got = page.evaluate(FC, {"wind": 2, "dir": 180})
        check(got["word"] == "Навигация закрыта", "a calm day of November is not «Можно выходить»", got["word"])
        print("10. Bans on going out onto the ice")
        ban = lambda place, date, title: {"topic": "ice", "place": place, "date": date, "title": title, "url": "https://a.example/1"}
        some = [ban("Паша", "2026-11-24", "О временном запрете выхода граждан на ледовое покрытие"),
                ban("Кобона", "2026-11-24", "О запрете выхода граждан на лёд и отмене постановления прошлого года"),
                ban("Иссад", "2026-11-24", "О запрете выхода на лёд"),
                ban("Иссад", "2027-03-01", "О признании утратившим силу постановления «О запрете выхода на лёд»"),
                ban("Волхов", "2026-03-20", "О запрете выхода на лёд"), ban("Свирица", "2026-12-01", "О проверке льда на катке"),
                ban("Сясь", "2026-12-01", "О запрете нахождения граждан на льду")]
        q = "([list, day]) => { state.fresh = { notices: list }; return iceBans(new Date(day + 'T12:00')).map((n) => n.place); }"
        for day, want in (("2027-03-05", ["Кобона", "Паша", "Сясь"]), ("2027-07-01", []), ("2027-11-10", [])):
            got = page.evaluate(q, [some, day])
            check(got == want, f"{day}: in force {want}", got)
        ctx.close()
    b.close()

print(f"\nFAILED: {len(bad)} wrong" if bad else "\nall right")
sys.exit(1 if bad else 0)

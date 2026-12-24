"""The bans on fishing are said where one chooses a place or a fish (review of 25.12.2026: «Клюёт судак» in the days of the
ban, silence in the reserve and at the mouths of the salmon rivers, the autumn ban of spinning on the Svir unseen).
No sound, no network but this PC.

  python scripts/qa/bans.py [--part 1..2] [--engine webkit]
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


def page_on(b, pw, day):
    conf = {k: v for k, v in pw.devices["iPhone 13"].items() if k != "default_browser_type"}
    ctx = b.new_context(**conf, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.clock.install(time=dt.datetime.fromisoformat(f"{day}T10:00:00+03:00"))
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && typeof whereHtml === 'function'", timeout=60000)
    page.clock.run_for(2500)
    page.evaluate("closeAll()")
    page.clock.run_for(600)
    return ctx, page


TEXT = "(h) => { const d = document.createElement('div'); d.innerHTML = h; return d.innerText.replace(/\\s+/g, ' ').toLowerCase(); }"


def part1(b, pw):
    print("1. A fish closed today is not «клюёт» and nobody is led to it")
    # day, closed fish, open again, what the short list must say
    for day, shut, free, word in (("2027-06-10", ["судак", "лещ"], ["окунь"], "спиннинг на свири"), ("2027-06-17", [], ["судак"], ""), ("2027-04-20", ["щука"], [], ""),
                                  ("2027-10-15", [], ["судак"], "спиннинг на свири"), ("2027-01-20", [], [], "")):
        ctx, page = page_on(b, pw, day)
        summary = page.evaluate(f"({TEXT})(todaySummaryHtml(bansToday()))")
        bite = summary.split("клюёт")[-1] if "клюёт" in summary else ""
        where = page.evaluate(f"({TEXT})(whereHtml())")
        led = " ".join(x.split("·")[0].split("вести")[0] for x in where.split("ловят:")[1:])
        season = page.evaluate("showSeasonMonth(new Date().getMonth() + 1), document.getElementById('mbFish').textContent.split('.')[0].toLowerCase()")
        for f in shut:
            check(f not in bite and f not in led and f not in season, f"{day}: {f} is closed — not in «Клюёт», «Куда плыть?» and the month", [bite, led[:160], season])
            check(f in summary.split("клюёт")[0], f"{day}: {f} is among the bans", summary[:300])
        for f in free:
            check(page.evaluate("(f) => !fishBan(speciesList().find((s) => speciesKey(s).toLowerCase() === f))", f), f"{day}: {f} is open")
        check((word in summary) if word else ("спиннинг" not in summary), f"{day}: spinning on the Svir {'is' if word else 'is not'} among the bans", summary[:300])
        zone = page.evaluate(f"({TEXT})((() => {{ openZoneCard(state.ctx.season_zones.find((z) => /Устье Свири/.test(z.name))); return document.getElementById('cardBody').innerHTML; }})())")
        for f in shut:
            head = zone.split("ловить нельзя:")[0]
            check(f not in head.split("ловят:")[-1] if "ловят:" in head else True, f"{day}: the card of the Svir mouth does not offer {f}", zone[:300])
        ctx.close()


def part2(b, pw):
    print("2. A place where nobody may fish says so over «Вести», and under way by voice")
    ctx, page = page_on(b, pw, "2027-07-10")
    for name, p, want in (("the reserve", (60.6146, 32.9545), "ловить здесь нельзя"), ("the mouth of the Syas, 600 m out", (60.1590, 32.4800), "ловить здесь нельзя"),
                          ("the source of the Neva", (59.9529, 31.0315), "здесь можно не всё"), ("off Novaya Ladoga", (60.16, 32.30), ""),
                          ("the Syas at Syasstroy", (60.13723, 32.52932), "здесь можно не всё"), ("a kilometre and a half from the Syas", (60.1330, 32.4980), ""),
                          ("the Svir above the reserve", (60.4809, 32.83994), "здесь можно не всё"), ("the bay of the Svir", (60.51888, 32.76), "")):
        page.evaluate("([a, o]) => openNewPoint(a, o)", list(p))
        page.clock.run_for(700)
        page.wait_for_timeout(100)
        got = page.evaluate("document.querySelector('#card .area-ban, #modal .area-ban')?.innerText.replace(/\\s+/g, ' ').trim().toLowerCase() || ''")
        check(got.startswith(want) if want else got == "", f"{name}: {want or 'nothing'}", got)
        page.evaluate("closeAll()")
        page.clock.run_for(700)
    n = page.evaluate("state.M.filter((m) => ['fishing', 'observation'].includes(m.kind) && areaBans(m).some((a) => !a.limited)).length")
    i = page.evaluate("state.M.findIndex((m) => ['fishing', 'observation'].includes(m.kind) && areaBans(m).some((a) => !a.limited))")
    page.evaluate("(i) => openPoint(i)", i)
    page.clock.run_for(700)
    page.wait_for_timeout(200)
    check(page.evaluate("!!document.querySelector('#card .area-ban')"), f"the reports from there ({n} places) carry it too")
    if args.shots:
        pathlib.Path(args.shots).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(pathlib.Path(args.shots) / f"ban_{args.engine}.png"))
    page.locator("#card .area-ban [data-act=area-rule]").click()
    page.clock.run_for(700)
    page.wait_for_timeout(100)
    check("п. 2" in page.evaluate("document.getElementById('cardBody').innerText"), "«Правило» opens the article")
    said = page.evaluate("placeNotes({ lat: 60.6146, lon: 32.9545 }).map((x) => x.say).join(' ')")
    check("ловить нельзя" in said.lower() and "заповедник" in said.lower(), "in the navigator it is said by voice", said)
    lead = page.evaluate("(() => { const c = map.getCenter; map.getCenter = () => L.latLng(60.55, 32.85); const h = whereHtml(); map.getCenter = c; return [...h.matchAll(/data-zone=\"(\\d+)\"/g)].map((m) => zoneAnchor(state.ctx.season_zones[+m[1]])).filter((a) => areaBans({ lat: a[0], lon: a[1] }).some((x) => !x.limited)).length; })()")
    check(lead == 0, "«Куда плыть?» does not lead into a closed place", lead)
    page.evaluate("() => { closeAll(); state.overlays.rules = true; applyOverlays(); drawRules(); map.setView([60.12, 32.56], 11, { animate: false }); }")
    page.clock.run_for(900)
    page.wait_for_timeout(200)
    got = page.evaluate("[...document.querySelectorAll('.zone-tag')].map((x) => x.innerText.replace(/\\s+/g, ' '))")
    check(any("Сясь" in t and "Не всё" in t for t in got) and any("Свирь" in t for t in got), "both rivers are on the map of the bans", got)
    if args.shots:
        page.screenshot(path=str(pathlib.Path(args.shots) / f"ban_river_{args.engine}.png"))
    ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch()
    for n, f in ((1, part1), (2, part2)):
        if args.part in (0, n):
            f(b, pw)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG")
sys.exit(1 if bad else 0)

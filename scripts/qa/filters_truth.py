"""Fish, month, season: what the filter shows on the map is counted anew from the data, apart from the program.

    python scripts/qa/filters_truth.py [1|7]        (the month it «is»)
For each choice a finger taps the chip; then the numbers of the bubbles on the screen are added up and compared with
data/points.json counted here; the number written on the chip must be the number of reports it shows; a tapped pin must
open a card that names this fish. No internet.
"""
import collections
import datetime as dt
import json
import pathlib
import sys

import quiet  # noqa: F401
import served
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
SITE = served.SITE
MONTH = int(sys.argv[1]) if len(sys.argv) > 1 else 1
TODAY = f"2027-{MONTH:02d}-15"
D = json.loads((SITE / "data/points.json").read_text(encoding="utf-8"))
bad = []


def check(ok, what, more=""):
    if not ok: bad.append(what)
    print(("ok    " if ok else "WRONG ") + what + (f" — {more}" if more != "" else ""), flush=True)


def places(fish=None, month=None, season=None, kinds=("fishing",)):
    """→ places and reports with a catch that must be on the map"""
    n_places = n_reports = 0
    for m in D["markers"]:
        if m["kind"] not in kinds: continue
        k = 0
        for i in m["r"]:
            r = D["reports"][i]
            if r.get("until") and r["until"] < TODAY: continue
            if r.get("months") and MONTH not in r["months"]: continue
            if r["kind"] not in kinds: continue
            if fish and fish not in (r.get("fish") or []): continue
            if month and not ((r.get("date") or "")[5:7].isdigit() and int(r["date"][5:7]) == month): continue
            if season and r.get("season") != season: continue
            k += 1
        n_places += k > 0; n_reports += k
    return n_places, n_reports


BUBBLES = """() => { let n = 0; for (const e of document.querySelectorAll('.leaflet-marker-pane .leaflet-marker-icon')) {
  if (e.matches('.marker-cluster, [class*=cluster]')) n += +e.textContent.trim(); else if (e.querySelector('.pin:not(.obs)')) n += 1; } return n; }"""

with sync_playwright() as pw:
    url = served.serve()
    b = pw.chromium.launch(); ctx = b.new_context(viewport={"width": 1900, "height": 1300}, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    p = ctx.new_page(); p.on("pageerror", lambda e: check(False, "error in the program", str(e)[:200]))
    p.route("**/*", lambda r: r.continue_() if r.request.url.startswith(url) else r.abort())
    p.clock.install(time=dt.datetime.fromisoformat(f"{TODAY}T10:00:00+03:00"))
    p.goto(url, wait_until="domcontentloaded")
    p.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0", timeout=60000); p.clock.run_for(3000)
    p.evaluate("state.overlays.mine = false; applyOverlays(); map.setMaxBounds(null); map.setMinZoom(5); map.setView([60.4, 32.0], 8, { animate: false })")

    def wait(ms=700): p.clock.run_for(ms); p.wait_for_timeout(80); p.clock.run_for(200)

    def sheet():
        p.evaluate("closeAll()"); wait(300); p.locator("#filterBtn").click(); wait()
        for d in p.locator("#modalBody details:not([open]) > summary").all()[:2]: d.click()
        wait(200)

    def shown(what, want):
        wait(900); got = p.evaluate(BUBBLES); check(got == want, f"{what}: places on the map", f"{got}, by the data {want}")

    def number(sel): return int("".join(c for c in p.locator(sel).first.locator(".n, .muted").first.inner_text() if c.isdigit()) or -1)

    shown("all", places()[0])
    fish = [f for f, _ in collections.Counter(x for r in D["reports"] if r["kind"] == "fishing" for x in r.get("fish") or []).most_common()]
    some = fish[:9] + fish[12:20:3]
    for f in some:
        sheet(); c = p.locator(f'#modalBody [data-fish="{f}"]').first; n = number(f'#modalBody [data-fish="{f}"]'); c.click()
        pl, rep = places(f); shown(f, pl); check(n == rep, f"{f}: the number on the chip", f"{n}, shown {rep}")
        if f in fish[:4]:
            p.evaluate("closeAll()"); wait(300)
            at = next(m for m in D["markers"] if m["kind"] == "fishing" and len(m["r"]) == 1 and f in (D["reports"][m["r"][0]].get("fish") or []) and not D["reports"][m["r"][0]].get("until"))
            p.evaluate("([a, o]) => map.setView([a, o], 17, { animate: false })", [at["lat"], at["lon"]]); wait()
            box = p.evaluate("([a, o]) => { const q = map.latLngToContainerPoint([a, o]), r = map.getContainer().getBoundingClientRect(); return [q.x + r.left, q.y + r.top]; }", [at["lat"], at["lon"]])
            p.mouse.click(*box); wait()
            t = p.evaluate("(document.querySelector('#card:not([hidden])') || document.body).innerText")
            check(f.lower() in t.lower(), f"{f}: the tapped pin opens a card that names the fish", "" if f.lower() in t.lower() else t[:120])
            p.evaluate("closeAll(); map.setView([60.4, 32.0], 8, { animate: false })"); wait()
        sheet(); p.locator('[data-act="filters-reset"]').click()
    shown("after «Снять отбор»", places()[0])
    for m in range(1, 13):
        sheet(); n = number(f'#modalBody [data-month="{m}"]'); p.locator(f'#modalBody [data-month="{m}"]').click()
        pl, rep = places(month=m); shown(f"month {m}", pl); check(n == rep, f"month {m}: the number on the chip", f"{n}, shown {rep}")
        p.locator('[data-act="filters-reset"]').click()
    for k in ("ice", "open_water"):
        sheet(); p.locator(f'#seasonSeg [data-season="{k}"]').click(); shown(f"season {k}", places(season=k)[0]); p.locator('[data-act="filters-reset"]').click()
    for f, m in (("Окунь", 1), ("Судак", 7), ("Лещ", 6), ("Щука", 5), ("Налим", 1)):
        sheet(); p.locator(f'#modalBody [data-fish="{f}"]').first.click(); wait(200); p.locator(f'#modalBody [data-month="{m}"]').click(); shown(f"{f} in month {m}", places(f, m)[0]); p.locator('[data-act="filters-reset"]').click()
    sheet(); p.locator('#modalBody [data-kind="observation"]').check(force=True); wait(300); p.locator('#modalBody [data-fish="Окунь"]').first.click()
    wait(900); pl = places("Окунь")[0] + places("Окунь", kinds=("observation",))[0]; got = p.evaluate(BUBBLES.replace(":not(.obs)", "")); check(got == pl, "Окунь with the observations", f"{got}, by the data {pl}")
    b.close()
print("BAD" if bad else "ALL RIGHT", len(bad), flush=True)
sys.exit(1 if bad else 0)

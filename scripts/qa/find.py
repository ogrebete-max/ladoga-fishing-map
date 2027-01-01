"""Search and coordinates, the names of the menu, folded pages, the «Метка» button (testers of 24.12.2026).
No sound, no network but this PC.

  python scripts/qa/find.py [--part 1..9] [--shots DIR]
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


def page_on(b, pw, day, device="Pixel 7", view="full"):
    ctx = b.new_context(**(pw.devices[device] if device else {"viewport": {"width": 1366, "height": 800}}),
                        locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.clock.install(time=dt.datetime.fromisoformat(f"{day}T10:00:00+03:00"))
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && typeof searchPlaces === 'function'", timeout=60000)
    page.clock.run_for(3000)
    page.evaluate("""() => { gps.src = () => ({ watchPosition: () => 7, getCurrentPosition() {}, clearWatch() {} }); geo.watchId = 7;
      window.__fix = (la, lo, acc = 8) => onFix({ coords: { latitude: la, longitude: lo, accuracy: acc, speed: 0, heading: null }, timestamp: Date.now() }); }""")
    if view != "full":
        page.evaluate("(v) => { state.settings.view = v; saveSettings?.(); document.body.dataset.view = v; }", view)
    return ctx, page


def shot(page, name):
    if args.shots:
        pathlib.Path(args.shots).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(pathlib.Path(args.shots) / f"{name}.png"))


def settle(page, ms=700):
    page.clock.run_for(ms)
    page.wait_for_timeout(120)
    page.clock.run_for(200)


LAT, LON = 60.105, 32.316
WRITINGS = [
    "60.105, 32.316", "60.105 32.316", "60,105 32,316", "60,105, 32,316", "32.316, 60.105",
    "60°06.300′ N 32°18.960′ E", "N60 06.300 E032 18.960", "N 60°06,300' E 32°18,960'", "60°06'18\" с.ш. 32°18'57.6\" в.д.",
    "с.ш. 60°06'18\" в.д. 32°18'57.6\"", "60 06 18 32 18 57.6", "Широта: 60.105 Долгота: 32.316", "geo:60.105,32.316",
    "https://yandex.ru/maps/?ll=32.316%2C60.105&z=14", "https://www.google.com/maps/@60.105,32.316,14z",
    "https://maps.google.com/?q=60.105,32.316", "60.105000° 32.316000°",
]
NOT_COORDS = ["кобона", "60", "слип 5", "новая ладога", "60.1", "2.5 3.5 1", "+7 921 123-45-67"]


def part1(b, pw):
    print("1. coordinates and words")
    ctx, page = page_on(b, pw, "2027-07-10")
    for w in WRITINGS:
        c = page.evaluate("(t) => parseCoords(t)", w)
        ok = bool(c) and abs(c["lat"] - LAT) < 0.00002 and abs(c["lon"] - LON) < 0.00002
        check(ok, f"coordinates «{w}»", c)
    for w in NOT_COORDS:
        check(page.evaluate("(t) => parseCoords(t)", w) is None, f"not coordinates: «{w}»")
    for f in ("fmtDM", "fmtDec"):
        c = page.evaluate(f"() => parseCoords({f}(60.10512, 32.31634))")
        check(bool(c) and abs(c["lat"] - 60.10512) < 0.00003 and abs(c["lon"] - 32.31634) < 0.00003, f"what the app itself writes is read back ({f})", c)

    find = "(q) => searchPlaces(q).map((x) => ({ type: x.type, name: x.name, note: x.note, d: x.d }))"
    r = page.evaluate(find, "кабона")
    check(r and "обон" in r[0]["name"], "«кабона» finds Кобона", r[:2])
    page.evaluate("window.__fix(60.1205, 32.3080)")
    for q in ("слип", "спуск", "спуск на воду"):
        r = page.evaluate(find, q)
        near = page.evaluate("""() => { let d = 1e9; for (const m of state.M) if (m.kind === 'launch') d = Math.min(d, distM(geo.me, m)); return d; }""")
        check(len(r) > 5 and r[0]["d"] < near + 5000, f"«{q}»: a near launch is first", (round(near), r[:3]))
    r = page.evaluate(find, "слип новая ладога")
    check(bool(r) and all(x["d"] < 60000 for x in r[:3]), "«слип новая ладога» finds launches there", r[:3])
    r = page.evaluate(find, "щука")
    check(r and r[0]["type"] == "fish", "«щука» → the page of the fish first", r[:2])
    check(not page.evaluate(find, "ъъъъъ"), "nonsense finds nothing")

    # by hand: the bar → typing → Enter → a new point there
    page.locator("#searchBtn").click()
    settle(page)
    inp = page.locator("#searchInput")
    check(inp.is_visible(), "the search opens")
    shot(page, "search_empty")
    inp.fill("60°06.300′ N 32°18.960′ E")
    settle(page)
    shot(page, "search_coord")
    page.evaluate("document.getElementById('searchInput').dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', code: '', bubbles: true, cancelable: true }))")  # a phone keyboard gives no code
    settle(page)
    check("Новая точка" in page.locator("#modalTitle").inner_text(), "Enter on coordinates → «Новая точка»", page.locator("#modalTitle").inner_text())
    check("60°06.300" in page.locator("#modalBody").inner_text().replace(",", "."), "with those very coordinates", page.locator("#modalBody").inner_text()[:80])
    page.locator("#npName").fill("Проверка")
    page.locator("#npName").press("Enter")
    settle(page)
    m = page.evaluate("state.mine.map((p) => [p.name, p.lat, p.lon])")
    check(len(m) == 1 and m[0][0] == "Проверка" and abs(m[0][1] - LAT) < 1e-4, "Enter in the name saves the point", m)
    shot(page, "point_saved")

    page.evaluate("openSearch()")
    settle(page)
    page.locator("#searchInput").fill("щука")
    settle(page)
    page.locator("#searchInput").press("Enter")
    settle(page, 1500)
    settle(page)
    check(page.locator("#pageBody [data-species]").count() > 5, "a fish opens the page of fish")
    shot(page, "fish_page")
    ctx.close()


# «изобата» inside a quotation of the Rules or of the pilot book stays as it is there.
OLD = ["Избранн", "избранн", "по своему треку", "Подложка", "Простой режим", "Изобат", "Сторож льдины", "Спуск / гавань", "Весь путь", "Слои и фильтр"]


def part2(b, pw, day="2027-07-10"):
    print(f"names and pages, {day}")
    if True:
        ctx, page = page_on(b, pw, day)
        page.evaluate("window.__fix(60.1205, 32.3080)")
        for pg, sub in (("today", ""), ("guide", "places"), ("guide", "season"), ("guide", "fish"), ("guide", "tackle"), ("rules", ""), ("me", "points"), ("me", "tracks"), ("me", "offline"), ("me", "more")):
            page.evaluate("([p, s]) => showPage(p, s || undefined)", [pg, sub])
            settle(page)
            t = page.locator("#pageBody").evaluate("(e) => e.textContent")
            hit = [w for w in OLD if w in t]
            check(not hit and len(t) > 100, f"{day} {pg}/{sub}: no old names", hit or len(t))
            h = page.locator("#pageBody").evaluate("(e) => Math.round(e.scrollHeight / e.clientHeight * 10) / 10")
            print(f"        {h} screens")
            shot(page, f"{day[5:7]}_{pg}_{sub}")
            if sub == "fish":  # the last «Подробнее» unfolded, the page redrawn by the weather: that one only
                n = page.evaluate("[...document.querySelectorAll('#pageBody details')].filter((d) => d.open).length")
                page.evaluate("(() => { const q = [...document.querySelectorAll('#pageBody .card:not(details) > details')]; q[q.length - 1].open = true; refreshPage('guide'); })()")
                op = page.evaluate("[...document.querySelectorAll('#pageBody details')].filter((d) => d.open).length")
                check(op == n + 1, "one unfolded «Подробнее» stays the only one", [n, op])
            if sub == "places":
                page.locator('#pageBody [data-act="where-open"]').click()
                settle(page)
                check(page.evaluate("topLayer()?.key") == "where" and page.locator("#modalBody .where-row").count() > 3, "«Куда плыть?» in «Районы» opens the near places", page.locator("#modalBody .where-row").count())
                page.evaluate("closeTop()")
                settle(page)
                page.evaluate("openSearch()")
                settle(page)
                page.locator('#searchResults [data-act="where-open"]').click()
                settle(page)
                check(page.evaluate("topLayer()?.key") == "where" and page.locator("#modalBody .where-row").count() > 3, "and in the search too", page.evaluate("topLayer()?.key"))
                shot(page, f"{day[5:7]}_where")
                page.evaluate("closeTop()")
                settle(page)
            if pg == "rules":
                page.locator('[data-anchor="r-boat"]').click()
                settle(page)
                check(page.evaluate("document.getElementById('r-boat').open"), "«Лодка» unfolds by its button")
            if sub == "more":
                check(page.locator("#pageBody details.fold").count() == 4, "settings in four groups")
                page.locator("#pageBody details.fold > summary").nth(1).click()
                page.evaluate("refreshPage('me')")
                check(page.locator("#pageBody details.fold").nth(1).evaluate("(e) => e.open"), "what was unfolded stays so when redrawn")
                shot(page, f"{day[5:7]}_more_open")
        page.evaluate("openLayersSheet()")
        settle(page)
        t = page.locator("#modal").evaluate("(e) => e.textContent")
        check(not [w for w in OLD if w in t] and page.locator("#modalTitle").inner_text() == "Карты", "maps: «Карты», no old names", [w for w in OLD if w in t])
        page.locator('[data-sheet-tab="filter"]').click()
        settle(page)
        check(page.locator("#modalTitle").inner_text() == "Рыба и точки", "its last tab: «Рыба и точки»", page.locator("#modalTitle").inner_text())
        ctx.close()


def part4(b, pw):
    part2(b, pw, "2027-02-10")


def part5(b, pw):
    part3(b, pw, "simple")


def part3(b, pw, view="full"):
    print(f"the map: «Метка», the record, «Ещё» — {view}")
    if True:
        for device in ("Pixel 7", "Pixel 7 landscape", "iPad Mini", None):
            ctx, page = page_on(b, pw, "2027-07-10", device, view)
            tag = f"{view}/{device or 'PC'}"
            page.locator("#btnMark").click()
            settle(page)
            check("Новая точка" in page.locator("#modalTitle").inner_text(), f"{tag}: «Метка» without GPS → a point in the middle")
            page.evaluate("closeTop()")
            settle(page)
            page.evaluate("window.__fix(60.1205, 32.3080)")
            page.locator("#btnMark").click()
            settle(page)
            check(page.locator("#modalTitle").inner_text().startswith("Метка"), f"{tag}: «Метка» with GPS → saved where I am", page.locator("#modalTitle").inner_text())
            page.evaluate("closeTop()")
            settle(page)
            page.evaluate("startRec()")
            settle(page)
            for i in range(12):
                page.evaluate("(i) => window.__fix(60.1205 + i * 0.0004, 32.3080)", i)
                page.clock.fast_forward(4000)
            settle(page)
            shot(page, f"map_{view}_{(device or 'pc').replace(' ', '_')}")
            over = page.evaluate("""() => { const r = (e) => e.getBoundingClientRect(); const q = [...document.querySelectorAll('.map-ui button')].filter((e) => e.offsetParent && r(e).width);
              const bad = []; for (let i = 0; i < q.length; i++) for (let j = i + 1; j < q.length; j++) { const a = r(q[i]), b = r(q[j]); if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 2) bad.push([q[i].id || q[i].className, q[j].id || q[j].className]); } return bad; }""")
            check(not over, f"{tag}: no button lies on another", over)
            page.locator("#btnTrack").click()
            settle(page)
            shot(page, f"rec_{view}_{(device or 'pc').replace(' ', '_')}")
            t = page.locator("#modalBody").inner_text()
            check("Назад по треку" in t and t.index("Назад по треку") < t.index("Тёмный экран"), f"{tag}: the way back is right under the three buttons")
            page.evaluate("closeTop()")
            settle(page)
            page.evaluate("startNav({ lat: 60.16, lon: 32.30, title: 'Проверка' }, { quiet: true, ask: false })")
            settle(page)
            page.locator("#navMore").click()
            settle(page)
            t = page.locator("#modal").inner_text()
            check(page.locator("#modalTitle").inner_text() == "Ещё" and "Весь путь" not in t and "Слои карты" not in t, f"{tag}: «Ещё» without repeats")
            shot(page, f"more_{view}_{(device or 'pc').replace(' ', '_')}")
            page.evaluate("closeTop()")
            settle(page)
            for i in ("btnDark", "btnLayers", "zoomRoute"):
                check(page.locator(f"#{i}").is_visible(), f"{tag}: the button #{i} is on the screen instead")
            ctx.close()


OVER = """() => { const r = (e) => e.getBoundingClientRect(); const q = [...document.querySelectorAll('.map-ui button')].filter((e) => e.offsetParent && r(e).width);
  const bad = []; for (let i = 0; i < q.length; i++) { const a = r(q[i]); if (a.left < -1 || a.top < -1 || a.right > innerWidth + 1 || a.bottom > innerHeight + 1) { if (!q[i].closest('.chips-row')) bad.push(['off', q[i].id]); }
    for (let j = i + 1; j < q.length; j++) { const b = r(q[j]); if (q[i].contains(q[j]) || q[j].contains(q[i])) continue; if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 1 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 1) bad.push([q[i].id || q[i].className, q[j].id || q[j].className]); } } return bad; }"""


def part6(b, pw):
    print("the map on small screens, SOS above all: idle, recording, the guard on")
    for view in ("full", "simple"):
        ctx, page = page_on(b, pw, "2027-07-10", "Pixel 7", view)
        page.evaluate("window.__fix(60.1205, 32.3080)")
        settle(page)
        for state in ("idle", "recording", "guard"):
            if state == "recording":
                page.evaluate("startRec(); trk.cur.start -= 0")
                for i in range(8):
                    page.evaluate("(i) => window.__fix(60.1205 + i * 0.02, 32.3080)", i)
                    page.clock.fast_forward(60000)
            if state == "guard":
                page.evaluate("guardStart()")
            for w, h, name in ((375, 548, "iPhone SE Safari"), (375, 667, "iPhone SE"), (360, 560, "Android 360 Chrome"), (320, 568, "320"), (390, 664, "iPhone 13 Safari"),
                               (667, 331, "SE on its side"), (740, 360, "Android on its side"), (844, 340, "iPhone 13 on its side"), (768, 1024, "tablet"), (1024, 700, "tablet on its side")):
                page.set_viewport_size({"width": w, "height": h})
                for look in ("lociya", "rubka", "plain"):
                    page.evaluate("(v) => setSetting('look', v)", look)
                    page.clock.run_for(400)
                    page.wait_for_timeout(60)
                    got = page.evaluate(OVER)
                    if got:
                        shot(page, f"small_{view}_{state}_{w}x{h}_{look}")
                    check(not got, f"{view}, {state}, {name}, {look}", got[:5])
        ctx.close()


def part7(b, pw):
    print("«Скопировать ссылку» on an iPhone: the bare address; where copying is forbidden — a field with the text chosen")
    ctx, page = page_on(b, pw, "2027-07-10", "iPhone 13")
    page.evaluate("""() => { window.__clip = null; Object.defineProperty(navigator, 'clipboard', { configurable: true, value: { writeText: async (t) => { window.__clip = t; } } }); }""")
    page.evaluate("showPage('me', 'more')")
    settle(page)
    page.evaluate("[...document.querySelectorAll('#pageBody details.fold')].forEach((d) => { d.open = true; })")
    page.locator('#pageBody [data-act="copy-link"]').first.click()
    settle(page)
    check(page.evaluate("window.__clip") == BASE, "only the address goes to the clipboard", page.evaluate("window.__clip"))
    page.evaluate("""() => { navigator.clipboard.writeText = async () => { throw new Error('no'); }; document.execCommand = () => false; }""")
    page.locator('#pageBody [data-act="copy-link"]').first.click()
    settle(page)
    page.clock.run_for(500)
    got = page.evaluate("(() => { const e = document.getElementById('copyField'); return e && [e.value, e.selectionEnd - e.selectionStart === e.value.length]; })()")
    check(got == [BASE, True], "forbidden: the address in a field, already chosen", got)
    shot(page, "copy_by_hand")
    ctx.close()


def part8(b, pw):
    print("What the reviewers of 25.12.2026 met: one letter and Enter, карась, «Недавние», a name, a deletion, the handle")
    ctx, page = page_on(b, pw, "2027-07-10", "iPhone 13")
    view = "[map.getZoom(), map.getCenter().lat.toFixed(4), map.getCenter().lng.toFixed(4)].join()"
    page.evaluate("map.setView([60.105, 32.318], 14, { animate: false })")
    settle(page)
    was = page.evaluate(view)
    page.evaluate("openSearch()"); settle(page)
    page.fill("#searchInput", "к"); page.locator("#searchInput").press("Enter"); settle(page)
    check(page.evaluate(view) == was and page.evaluate("topLayer()?.kind") == "modal", "one letter and Enter: nothing happens", page.evaluate(view))
    page.fill("#searchInput", "карась"); settle(page)
    row = page.locator('#searchResults [data-search^="catch:"]').first
    check(row.count() == 1, "«карась» is found by its catches")
    if row.count():
        row.click(); settle(page, 1500)
        n = page.evaluate("[topLayer()?.kind || 'map', state.M.filter((m) => m.r.some((i) => state.pass[i]) && ['fishing', 'observation'].includes(m.kind)).length, [...state.f.fish].join()]")
        check(n[0] == "map" and n[1] > 0 and n[2] == "Карась", "…and shown on the map", n)
    page.evaluate("resetFilters(); closeAll()"); settle(page)
    # a launch from the search: seen on the map, not under the circle of a cluster
    page.evaluate("map.setView([60.3, 32.1], 8, { animate: false }); openSearch()"); settle(page)
    page.fill("#searchInput", "Веселый Роджер"); settle(page)
    page.locator('#searchResults [data-search^="marker:"]').first.click(); settle(page, 1500)
    got = page.evaluate("(() => { const m = state.M[state.selected], q = map.latLngToContainerPoint([m.lat, m.lon]), c = document.getElementById('card').getBoundingClientRect(); return [map.getZoom(), Math.round(q.x), Math.round(q.y), Math.round(c.top)]; })()")
    check(got[0] >= 15 and 0 < got[1] < 390 and 0 < got[2] < got[3], "a place from the search is on the screen over its card", got)
    shot(page, "launch_card")
    body = page.evaluate("(() => { const c = document.getElementById('card').getBoundingClientRect(), r = document.querySelector('#cardBody .essence').getBoundingClientRect(); return [Math.round(r.bottom), Math.round(c.bottom) + 40]; })()")
    check(body[0] < body[1] - 40, "what is there is seen without opening the card", body)
    # the handle: opens, folds, and does not throw the card away
    box = page.evaluate("(() => { const r = document.querySelector('#cardHead .grip').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    sizes = []
    for _ in range(4):
        page.touchscreen.tap(box[0], box[1]); settle(page)
        sizes.append(page.evaluate("document.getElementById('card').hidden ? 'gone' : document.getElementById('card').dataset.size"))
        if sizes[-1] == "gone": break
        box = page.evaluate("(() => { const r = document.querySelector('#cardHead .grip').getBoundingClientRect(); return [r.left + r.width / 2, r.top + r.height / 2]; })()")
    check(sizes == ["full", "short", "full", "short"], "a tap on the handle: open, short, open, short", sizes)
    # «Недавние» after an update of the data that moved the numbers
    name = page.evaluate("document.getElementById('cardTitle').textContent")
    page.evaluate("closeAll()"); settle(page)
    page.evaluate("state.M.unshift({ ...state.M[5] }, { ...state.M[6] }, { ...state.M[7] })")
    page.evaluate("openSearch()"); settle(page)
    page.locator('#searchResults [data-search^="marker:"]').first.click(); settle(page, 1500)
    check(page.evaluate("document.getElementById('cardTitle').textContent") == name, "«Недавние» opens the same place after an update", page.evaluate("document.getElementById('cardTitle').textContent"))
    page.evaluate("state.M.splice(0, 3); closeAll()"); settle(page)
    # my point: a new name at once everywhere; deleted from the list — the list stays
    page.evaluate("window.__p = addMine({ lat: 60.11, lon: 32.3, name: 'Старое', depth: 6.2 }); addMine({ lat: 60.12, lon: 32.31, name: 'Вторая' }); showPage('me', 'points')"); settle(page)
    page.evaluate("openMineCard(findMine(__p.id))"); settle(page)
    page.evaluate("openMineMenu(findMine(__p.id))"); settle(page)
    page.locator('#modal [data-act="mine-rename"]').click(); settle(page)
    page.fill("#renameInput", "Новое имя"); page.locator('#modal [data-act="rename-save"]').click(); settle(page, 1200)
    got = page.evaluate("[document.getElementById('cardTitle').textContent, topLayer()?.kind === 'modal' ? document.getElementById('modalTitle').textContent : 'Новое имя']")
    check(got == ["Новое имя", "Новое имя"], "the new name in the card and in the menu", got)
    if page.evaluate("topLayer()?.kind") != "modal":
        page.evaluate("openMineMenu(findMine(__p.id))"); settle(page)
    page.locator('#modal [data-act="mine-del"]').click(); settle(page, 1200)
    got = page.evaluate("[topLayer()?.kind, state.mine.length, document.getElementById('toast').className]")
    check(got[0] == "page" and got[1] == 1, "deleted: the list of points stays", got)
    w = page.evaluate("document.getElementById('toast').getBoundingClientRect().width")
    page.evaluate("toast('Файл сохранён: Моё, потом Точки, там же и карта, и всё остальное')"); settle(page)
    w = page.evaluate("document.getElementById('toast').getBoundingClientRect().width")
    check(w > 300, "a long message takes the width of the screen", w)
    shot(page, "toast")
    # the depth goes into the file and comes back
    page.evaluate("state.mine.length = 0; addMine({ lat: 60.13, lon: 32.33, name: 'Свал', depth: 6.2, note: 'у буя' })")
    got = page.evaluate("(() => { let f = ''; const d = shareFile; shareFile = (n, x) => { f = x; }; backupGpx(); shareFile = d; state.mine.length = 0; importGpxText(f, 'a.gpx'); const p = state.mine[0]; return p && [p.name, p.depth, p.note]; })()")
    check(got == ["Свал", 6.2, "у буя"], "depth and note of my point survive the file", got)
    ctx.close()


def part9(b, pw):
    print("Android «Назад» on the bare map asks once more; the map download stops when the phone is full or the network is gone")
    ctx, page = page_on(b, pw, "2027-07-10", "Pixel 7")
    page.touchscreen.tap(180, 350); settle(page); page.evaluate("closeAll()"); settle(page)
    page.evaluate("history.back()"); settle(page)
    got = page.evaluate("[history.state?.l, document.getElementById('toastText').textContent]")
    check(got[0] == -1 and "Ещё раз" in got[1], "the first «Назад» only asks", got)
    page.touchscreen.tap(180, 350); settle(page); page.evaluate("closeAll(); showPage('me')"); settle(page)
    page.evaluate("history.back()"); settle(page)
    check(page.evaluate("[history.state?.l, ui.stack.length]") == [0, 0], "touched again: the step is back, a page closes as before", page.evaluate("[history.state?.l, ui.stack.length]"))
    ctx.close()
    ctx, page = page_on(b, pw, "2027-07-10", "iPhone 13")
    page.touchscreen.tap(180, 350); settle(page); page.evaluate("closeAll()"); settle(page)
    check(page.evaluate("ui.rootArmed") is False, "an iPhone has no such step")
    for why, word in (("full", "не хватило места"), ("net", "Связь пропала")):
        page.evaluate("""(why) => { window.__said = ''; toast = (m) => { window.__said = m; }; let n = 0;
          window.__put ??= Cache.prototype.put; window.__f0 ??= window.fetch; Cache.prototype.put = window.__put; window.fetch = window.__f0;
          if (why === 'net') window.fetch = (u, ...a) => (++n > 30 ? Promise.reject(new TypeError('net')) : window.__f0(u, ...a));
          else Cache.prototype.put = function (...a) { return ++n > 25 ? Promise.reject(new DOMException('full', 'QuotaExceededError')) : window.__put.apply(this, a); };
          window.__end = 0; runPacks([why === 'net' ? 'charts' : 'core']).then(() => { window.__end = 1; }); }""", why)
        for _ in range(60):
            if page.evaluate("window.__end"): break
            page.wait_for_timeout(200)
        got = page.evaluate("[window.__end, window.__said, offline.running]")
        check(got[0] == 1 and word in got[1] and got[2] is None, f"{why}: stopped and said so", got)
    ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch()
    for n, f in ((1, part1), (2, part2), (3, part3), (4, part4), (5, part5), (6, part6), (7, part7), (8, part8), (9, part9)):
        if args.part in (0, n):
            f(b, pw)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG")
sys.exit(1 if bad else 0)

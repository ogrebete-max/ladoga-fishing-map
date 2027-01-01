"""Every button of every screen, pressed as a person presses it, and judged by what is seen.

    python scripts/qa/every_button.py SCREEN[,SCREEN…] [--view full|simple] [--month 1|7] [--phone|--wide] [--out DIR] [--n 2]
    python scripts/qa/every_button.py --list

For each control of the screen (two of a kind are enough): the screen is opened anew, a picture is taken, the finger
comes down on the middle of the control, another picture is taken. It is wrong when
  · something else lies under the finger, or the control is smaller than 24 px or off the screen;
  · nothing is seen after it: no change of the picture, no message, no new window, no copy, no file  (SILENT);
  · the program made an error;
  · the words of a button are cut.
The internet is closed: only what the program itself does is judged here. Calls, messages and links outside are looked
at, never followed. The old checks asked the program «is it on?» and believed it (31.12.2026).
"""
import argparse
import datetime as dt
import io
import json
import pathlib
import sys

import quiet  # noqa: F401
import served
from PIL import Image, ImageChops
from playwright.sync_api import Error as PWError
from playwright.sync_api import sync_playwright

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
POINT = "state.M.findIndex((m) => m.kind === '%s')"
SCREENS = {  # name → how to get there from the bare map
    "map": "", "today": "showPage('today')", "rules": "showPage('rules')",
    "places": "showPage('guide', 'places')", "season": "showPage('guide', 'season')", "fish": "showPage('guide', 'fish')", "tackle": "showPage('guide', 'tackle')",
    "tracks": "showPage('me', 'tracks')", "points": "showPage('me', 'points')", "offline": "showPage('me', 'offline')", "more": "showPage('me', 'more')",
    "maps": "openLayersSheet('layers')", "show": "openLayersSheet('show')", "filter": "openLayersSheet('filter')",
    "sos": "openSos()", "about": "openAbout()", "depthhelp": "openDepthHelp()", "depthinfo": "openDepthInfo()", "keys": "openKeysHelp()", "search": "openSearch()", "problem": "openProblemReport()",
    "day": "openDaySheet()", "where": "openWhereSheet()", "guard": "openGuardSheet()", "icefall": "openIceFall()", "nogps": "openNoGps()", "car": "openCarCard()", 
    "nav": "startNav({ lat: 60.16, lon: 32.25, title: 'Мель' })", "navmore": "startNav({ lat: 60.16, lon: 32.25, title: 'Мель' }); openNavMore()", "retrace": "startRetrace(trk.list.find((t) => t.id === 't1'), {})",
    "recmap": "startRec()",
    "newpoint": "openNewPoint(60.13, 32.25)", "pointmenu": "openPointMenu({ lat: 60.13, lon: 32.25 }, 'Место')", "rec": "startRec(); openRecSheet()",
    "mine": "openMineCard(state.mine[0])", "track": "openTrackCard(trk.list.find((t) => t.id === 't1').id)", "fishpage": "openFishPage('Судак')", "icezone": "openIceZone(state.ctx.ice_zones[0])",
    "zone": "openZoneCard(state.ctx.season_zones[0])",
    **{f"card_{k}": f"openPoint({POINT % k})" for k in ("fishing", "observation", "structure", "hazard", "landmark", "launch", "ice_incident", "service")},
}
BOAT = {"lat": 60.135, "lon": 32.262}
# what the program is now, without what changes by itself: a changed one is loaded anew before the next button
# (mobWait: «Человек за бортом» waits up to 20 s for a good place and then leads there — over the next screen of this check)
PRINT = """() => { const o = {}; for (const k of Object.keys(localStorage).sort()) if (!/-(view|log|live|home-seen|last|wx.*)$|ladoga-wx|ladoga-log|ladoga-live/.test(k)) o[k] = localStorage.getItem(k);
  const S = (x) => [...(x || [])].sort().join(); const f = state.f;
  return JSON.stringify([o, S(f.fish), S(f.months), f.season, S(f.cls), S(f.kinds), S(f.sources), f.core, f.yearMin, f.fav, f.depthOnly, f.archive, state.base, nav.on, !!geo.mobWait, !!trk.cur, guard.on, DEMO.on, ui.notices.length, document.documentElement.dataset.theme, !!state.navHide, state.seasonMonth]); }"""
# What the map shows. Only the sheet of the filter, the places, the season and the search may change it: «Снять все отметки»
# of the tackle page silently left only the winter places on the map, for three months, and no check said a word.
SHOWS = """() => { const S = (x) => [...(x || [])].sort().join(), f = state.f; return JSON.stringify([S(f.fish), S(f.months), f.season, S(f.cls), S(f.kinds), S(f.sources), f.core, f.yearMin, f.fav, f.depthOnly, f.archive, state.base]); }"""
MAY = {"filter", "maps", "show", "season", "fish", "fishpage", "search", "places", "map"}
CONTROLS = """() => {
  const top = [...document.querySelectorAll('#modal:not([hidden]), #card:not([hidden]), #page:not([hidden])')];
  const sel = 'button, a[href], summary, input, select, textarea, [role=button], label.check';
  const seen = {}, out = [];
  let i = 0;
  for (const e of document.querySelectorAll(sel)) {
    e.removeAttribute('data-qa');
    if (e.closest('.leaflet-pane') || e.disabled || (e.closest('label.check') && !e.matches('label.check'))) continue;
    const s = getComputedStyle(e); if (s.visibility === 'hidden' || s.display === 'none') continue;
    const r = e.getBoundingClientRect(); if (r.width < 2 || r.height < 2) continue;
    // behind a sheet: not of this screen
    const modal = document.querySelector('#modal:not([hidden])'); if (modal && !modal.contains(e)) continue;
    const text = (e.innerText || e.value || e.getAttribute('aria-label') || e.title || e.textContent || '').replace(/\\s+/g, ' ').trim().slice(0, 60);
    const d = e.dataset, inp = e.matches('label.check') ? e.querySelector('input') : e;
    const id = e.id || inp?.id || '';
    const kind = [e.tagName, id, d.act, d.set, d.sub, d.sheetTab, d.page, d.act === 'base-set' ? d.base : '', d.act === 'about-go' ? d.go : '', inp?.dataset?.overlay, inp?.dataset?.setting, e.tagName === 'SUMMARY' ? text.slice(0, 24) : '',
      Object.keys(d).filter((k) => !['qa', 'val', 'base'].includes(k)).sort().join(',')].join('|');
    seen[kind] = (seen[kind] || 0) + 1;
    if (seen[kind] > N) continue;
    e.setAttribute('data-qa', i);
    const cut = e.matches('button, summary') && !e.matches('.ellipsis') && [e, ...e.querySelectorAll('span, b')].some((x) => x.scrollWidth > x.clientWidth + 2 && x.clientWidth > 0 && getComputedStyle(x).overflow !== 'visible');
    out.push({ i: i++, kind, text, tag: e.tagName, type: e.type || '', href: e.getAttribute('href') || '', w: Math.round(r.width), h: Math.round(r.height), cut,
      on: e.matches('.on, [aria-pressed=true], [aria-selected=true], [aria-current=page]') });
  }
  return out;
}"""


class Runner:
    def __init__(self, pw, a):
        self.a, self.url = a, served.serve()
        size = {"width": 1366, "height": 800} if a.wide else {"width": 390, "height": 844}
        self.ctx = pw.chromium.launch().new_context(viewport=size, device_scale_factor=1, has_touch=not a.wide, is_mobile=not a.wide, locale="ru-RU", timezone_id="Europe/Moscow",
                                                    service_workers="block", permissions=["clipboard-read", "clipboard-write"], accept_downloads=True)
        self.ctx.add_init_script("if (!localStorage.getItem('ladoga-settings')) { const now = Date.now(); localStorage.setItem('ladoga-hint-v2', 'true'); localStorage.setItem('ladoga-look-told', 'true');"
                                 f"localStorage.setItem('ladoga-settings', JSON.stringify({{ view: '{a.view}', boat: 'motor' }}));"
                                 "localStorage.setItem('ladoga-mine', JSON.stringify([{ id: 'm1', lat: 60.14, lon: 32.27, name: 'Окунь у камыша', tag: 'catch', t: now }, { id: 'm2', lat: 60.16, lon: 32.2, name: 'Мель', tag: 'hazard', t: now }])); }"
                                 "window.__asked = []; window.open = (u) => { __asked.push('open ' + u); return null; }; navigator.share = async (x) => { __asked.push('share ' + (x?.title || '')); };"
                                 "for (const n of ['alert', 'confirm', 'prompt']) window[n] = (t) => { __asked.push(n + ' ' + t); return null; };"
                                 "const put = navigator.clipboard?.writeText; if (put) navigator.clipboard.writeText = async (t) => { __asked.push('copy ' + String(t).slice(0, 40)); };")
        self.p = self.ctx.new_page()
        self.errors, self.files, self.sent = [], [], []
        self.p.on("pageerror", lambda e: self.errors.append(str(e)[:300]))
        self.p.on("download", lambda d: self.files.append(d.suggested_filename))
        self.p.on("filechooser", lambda d: self.files.append("a choice of a file"))
        self.p.route("**/*", self.only_here)
        self.p.clock.install(time=dt.datetime.fromisoformat(f"2027-{a.month:02d}-15T10:00:00+03:00"))
        self.load()
        self.base = self.p.evaluate("JSON.stringify(localStorage)"); self.print = self.p.evaluate(PRINT)

    def only_here(self, r):
        if r.request.url.startswith(self.url): return r.continue_()
        if r.request.method != "GET": self.sent.append(r.request.url[:80])
        return r.abort()

    def load(self):
        self.p.goto(self.url, wait_until="domcontentloaded")
        self.p.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && chartState.tiles.length > 0", timeout=60000)
        self.p.clock.run_for(4000)
        self.p.evaluate("""([la, lo]) => { map.setView([la, lo], 13, { animate: false });
          gps.src = () => ({ watchPosition: () => 7, getCurrentPosition() {}, clearWatch() {} }); geo.watchId = 7;
          onFix({ coords: { latitude: la, longitude: lo, accuracy: 8, speed: 0, heading: null }, timestamp: Date.now() }); }""", [BOAT["lat"], BOAT["lon"]])
        self.p.evaluate("""() => { if (trk.list.length) return; const t0 = Date.now() - 3600000, seg = Array.from({ length: 40 }, (_, i) => [60.13 + i * 0.0006, 32.26 + i * 0.0004, t0 + i * 30000, 8, 2]);
          const t = { id: 't1', name: 'Проба', state: 'done', start: t0, end: t0 + 1200000, dist: 3000, dur: 1200000, moving: 1200000, vmax: 3, segs: [seg], color: TRACK_COLOR }; trk.list.push(t); trackStore.put(t); }""")
        self.wait()

    def wait(self, ms=700):
        self.p.clock.run_for(ms); self.p.wait_for_timeout(60); self.p.clock.run_for(120)

    def still(self):
        """the picture once it stands still"""
        a = self.p.screenshot(animations="disabled")
        self.first = a                                    # a short message may be gone by the time all stands still
        for _ in range(4):
            self.wait(250); b = self.p.screenshot(animations="disabled")
            if a == b: break
            a = b
        return Image.open(io.BytesIO(a)).convert("RGB")

    def fresh(self):
        """as at the beginning: what the last tap has saved is put back"""
        if self.p.evaluate(PRINT) != self.print or "#" in self.p.url or not self.p.url.startswith(self.url):
            # the tracks live in a base of their own: a record begun by one tap went on at the next opening
            self.p.goto(self.url + "thumbs/sat.jpg"); self.p.evaluate("""async (s) => { const o = JSON.parse(s); localStorage.clear(); for (const k in o) localStorage.setItem(k, o[k]);
              for (const d of await indexedDB.databases()) await new Promise((r) => { const q = indexedDB.deleteDatabase(d.name); q.onsuccess = q.onerror = q.onblocked = () => r(); }); }""", self.base)
            self.load()
        else:
            self.p.evaluate("([la, lo]) => { closeAll(); document.getElementById('toast').classList.remove('show'); map.setView([la, lo], 13, { animate: false }); }", [BOAT["lat"], BOAT["lon"]]); self.wait(500)

    def screen(self, name):
        if SCREENS[name]:
            self.p.evaluate("(c) => { (0, eval)(c); }", SCREENS[name]); self.wait(900)
            if name in ("sos", "icefall"): self.wait(3000)   # «Где я» is written anew once after the opening
        self.p.evaluate("document.querySelectorAll('#modal:not([hidden]) details, #page:not([hidden]) details, #card:not([hidden]) details').forEach((d) => { d.open = true; })" if self.a.unfold else "0")
        self.wait(200)
        return self.p.evaluate("() => { const N = %d; return (%s)(); }" % (self.a.n, CONTROLS))

    def press(self, name, c):
        p, where = self.p, f"{name} · «{c['text'] or c['kind']}»"
        loc = p.locator(f"[data-qa='{c['i']}']").first
        if c["href"] and not c["href"].startswith("#"):
            return None if c["href"].split(":")[0] in ("https", "http", "tel", "sms", "mailto", "geo") or ":" not in c["href"] else f"WRONG {where}: a strange link {c['href'][:60]}"
        # what is folded is unfolded first, as a person does
        loc.evaluate("(e) => { for (let d = (e.matches('summary') ? e.parentElement : e).parentElement?.closest('details'); d; d = d.parentElement?.closest('details')) d.open = true; }"); self.wait(150)
        loc.scroll_into_view_if_needed(timeout=3000); self.wait(150)
        b = loc.bounding_box()
        if not b: return f"WRONG {where}: not on the screen"
        small = min(b["width"], b["height"]) < 24 and c["tag"] != "INPUT"
        x, y = b["x"] + b["width"] / 2, b["y"] + b["height"] / 2
        over = p.evaluate("([i, x, y]) => { const t = document.querySelector(`[data-qa='${i}']`), u = document.elementFromPoint(x, y); return !u ? 'outside the screen' : t === u || t.contains(u) || u.contains(t) && u.matches('label') ? '' : u.outerHTML.slice(0, 110); }", [c["i"], x, y])
        if over: return f"WRONG {where}: the finger gets {over}"
        before, e0, f0, a0 = self.still(), len(self.errors), len(self.files), p.evaluate("__asked.length")
        saved, shows = p.evaluate(PRINT), p.evaluate(SHOWS)
        if c["tag"] in ("TEXTAREA",) or (c["tag"] == "INPUT" and c["type"] in ("text", "search", "number", "tel")):
            loc.fill("3" if c["type"] == "number" else "60.1, 32.3"); self.wait()
        elif c["type"] == "range":
            p.mouse.click(b["x"] + b["width"] * .3, y); self.wait()
        elif c["tag"] == "SELECT":
            loc.select_option(index=1); self.wait()
        elif self.a.wide: p.mouse.click(x, y); self.wait()
        else: p.touchscreen.tap(x, y); self.wait()
        try: after = self.still()
        except PWError: self.wait(1500); after = self.still()
        if len(self.errors) > e0: return f"WRONG {where}: error {self.errors[-1]}"
        dots = lambda im: ImageChops.difference(before, im).convert("L").point(lambda v: 255 if v > 20 else 0).histogram()[255]  # noqa: E731
        d = max(dots(after), dots(Image.open(io.BytesIO(self.first)).convert("RGB")))
        said = p.evaluate("window.__asked ? __asked.slice(%d) : []" % a0) + self.files[f0:]
        if d < 40 and not said:
            kept = p.evaluate(PRINT) != saved
            return f"SILENT {where}{' (it is on already)' if c['on'] else ''}{' — though something was saved' if kept else ''}"
        if name not in MAY and "на карте" not in c["text"].lower() and p.evaluate(SHOWS) != shows: return f"WRONG {where}: the map quietly shows something else now {shows} → {p.evaluate(SHOWS)}"
        if small: return f"SMALL {where}: {c['w']}×{c['h']}"
        if c["cut"]: return f"CUT {where}"
        return ""

    def run(self, name):
        self.fresh(); e0 = len(self.errors)
        try: found = self.screen(name)
        except PWError as e: print(f"WRONG {name}: does not open: {str(e)[:200]}", flush=True); return 1
        if len(self.errors) > e0: print(f"WRONG {name}: error on opening {self.errors[-1]}", flush=True)
        if self.a.out: self.p.screenshot(path=str(pathlib.Path(self.a.out) / f"{self.a.view}{self.a.month}{'w' if self.a.wide else ''}_{name}.png"))
        wrong = done = links = 0
        for c in found:
            try:
                self.fresh(); now = self.screen(name)
                same = next((x for x in now if x["i"] == c["i"] and x["kind"] == c["kind"]), None) or next((x for x in now if x["kind"] == c["kind"] and x["text"] == c["text"]), None)
                if not same: print(f"WRONG {name} · «{c['text']}»: gone on opening the screen again; there is {[x['text'][:24] for x in now]}", flush=True); wrong += 1; continue
                r = self.press(name, same)
            except PWError as e:
                r = f"WRONG {name} · «{c['text']}»: {str(e).splitlines()[0][:160]}"
            if r is None: links += 1; continue
            done += 1
            if r: print(r, flush=True); wrong += r.startswith("WRONG") or (r.startswith("SILENT") and "already" not in r)
        print(f"{'ok   ' if not wrong else 'BAD  '} {name}: pressed {done}, links {links}, wrong {wrong}", flush=True)
        return wrong


ap = argparse.ArgumentParser()
ap.add_argument("screens", nargs="?", default="")
ap.add_argument("--view", default="full"); ap.add_argument("--month", type=int, default=1); ap.add_argument("--wide", action="store_true")
ap.add_argument("--out", default=""); ap.add_argument("--n", type=int, default=1); ap.add_argument("--unfold", action="store_true"); ap.add_argument("--list", action="store_true")
a = ap.parse_args()
if a.list: print(",".join(SCREENS)); sys.exit()
if a.out: pathlib.Path(a.out).mkdir(parents=True, exist_ok=True)
with sync_playwright() as pw:
    r = Runner(pw, a)
    n = sum(r.run(s) for s in a.screens.split(","))
    if r.sent: print(f"WRONG sent something out: {sorted(set(r.sent))[:5]}", flush=True)
    r.ctx.browser.close()
print("BAD" if n else "ALL RIGHT", n, flush=True)
sys.exit(1 if n else 0)

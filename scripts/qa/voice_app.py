"""The recorded voice in the program itself: which voice took a phrase, in what order, and what is said when there is none.

  python scripts/qa/voice_app.py --part 1..5 [--engine webkit] [--shots DIR]
  1 speaking, 2 the settings, 3 offline and a new release, 4 no file, no sound, a sound that stands,
  5 closed and opened again offline

Not a sound is made: the audio device is a made-up one here (a clock and a list of what was started), only the decoding is real.
"""
import argparse
import http.server
import json
import pathlib
import re
import sys
import tempfile
import threading

from playwright.sync_api import sync_playwright
import quiet  # noqa: F401 — no sound from tests

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
ap = argparse.ArgumentParser()
ap.add_argument("--part", type=int, default=0)
ap.add_argument("--shots", default="")
ap.add_argument("--engine", default="chromium", choices=["chromium", "webkit"])
args = ap.parse_args()
SITE = pathlib.Path(__file__).resolve().parents[2] / "site"
bad, asked, site = [], [], {"down": False, "next": False, "voice": "ok", "pack": ""}
PACK = re.search(r"VOICE_PACK = '([^']+)'", (SITE / "geo.js").read_text(encoding="utf-8")).group(1)
NOW = int(re.search(r"VERSION = 'ladoga-v(\d+)'", (SITE / "sw.js").read_text(encoding="utf-8")).group(1))
APP = int(re.search(r"APP = '(\d+)'", (SITE / "sw.js").read_text(encoding="utf-8")).group(1))


def check(ok, what, got=""):
    print(f"  {'ok   ' if ok else 'WRONG'} {what}" + (f"  → {str(got)[:500]}" if got != "" and not ok else ""), flush=True)
    if not ok:
        bad.append(what)


class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a):
        super().__init__(*a, directory=str(SITE))

    def log_message(self, *a):
        pass

    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()

    def give(self, body, kind):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if site["down"]:  # no network: the connection breaks off (the WebKit of the tests falls over with set_offline)
            self.close_connection = True
            self.connection.close()
            return
        if "/voice/" in path:
            asked.append(path)
            if site["voice"] == "no":
                self.send_error(404)
            elif site["voice"] == "portal":  # a hotel's Wi-Fi answers every address with its own page
                self.give(b"<!doctype html><title>Wi-Fi</title>" + b" " * 5000, "text/html")
            else:
                self.give((SITE / PACK).read_bytes(), "application/octet-stream")
            return
        name = "index.html" if path == "/" else path[1:]
        if (site["next"] or site["pack"]) and name in ("index.html", "sw.js", "app.js", "log.js", "geo.js"):
            t = (SITE / name).read_text(encoding="utf-8")
            if site["pack"]:
                t = t.replace(PACK, site["pack"])
            if site["next"]:
                t = t.replace(f"'ladoga-v{NOW}'", f"'ladoga-v{NOW + 1}'").replace(f"v={APP}", f"v={APP + 1}").replace(f"'{APP}'", f"'{APP + 1}'")
            self.give(t.encode("utf-8"), "text/html" if name.endswith("html") else "text/javascript")
            return
        super().do_GET()


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = f"http://127.0.0.1:{srv.server_port}/"

# A made-up audio device: its own clock, sources that only note when they were started. It replaces the real one whatever
# quiet.py does (that one makes every context sleep), so nothing can reach the speakers.
FAKE = """(() => {
  window.__voiceFile = true; window.__own = []; window.__cut = 0; window.__phone = []; window.__beeps = []; window.__resume = 'ok'; window.__clock = 'ok';
  const node = () => new Proxy(function () {}, { get: (t, k) => (k === Symbol.toPrimitive ? () => 0 : k === 'then' ? undefined : node()), set: () => true, apply: () => node() });
  class Ctx {
    constructor() { this._s = 'suspended'; this._at = 0; this._t0 = 0; this.destination = {}; this.sampleRate = 48000; }
    get state() { return this._s; }
    get currentTime() { return this._at + (this._s === 'running' && window.__clock === 'ok' ? (performance.now() - this._t0) / 1000 : 0); }
    resume() { if (window.__resume !== 'ok') return new Promise(() => {}); if (this._s !== 'running') { this._t0 = performance.now(); this._s = 'running'; } return Promise.resolve(); }
    suspend() { this._at = this.currentTime; this._s = 'suspended'; return Promise.resolve(); }
    close() { this._s = 'closed'; return Promise.resolve(); }
    createBuffer(c, n, r) { return { length: n, duration: n / r }; }
    createBufferSource() { return { buffer: null, connect() {}, start(t) { if (this.buffer && this.buffer.length > 1) window.__own.push([t, this.buffer.duration, Date.now()]); }, stop() { window.__cut += 1; } }; }
    createOscillator() { window.__beeps.push(Date.now()); return node(); }
    createGain() { return node(); }
    decodeAudioData(b, ok, no) {
      if (!(b.byteLength > 200)) { if (no) no(new Error('empty')); return undefined; }
      const Off = window.OfflineAudioContext || window.webkitOfflineAudioContext;
      try { const p = new Off(1, 1, 32000).decodeAudioData(b.slice(0), (x) => { window.__decoded = (window.__decoded || 0) + 1; ok({ length: x.length, duration: x.duration }); }, () => ok({ length: b.byteLength, duration: b.byteLength / 6000 })); if (p && p.catch) p.catch(() => {}); } catch (e) { ok({ length: b.byteLength, duration: b.byteLength / 6000 }); }
      return undefined;
    }
  }
  Object.freeze(Ctx.prototype);
  for (const n of ['AudioContext', 'webkitAudioContext']) Object.defineProperty(window, n, { get: () => Ctx, set() {}, configurable: false });
  try { SpeechSynthesis.prototype.speak = function (u) { if (String(u.text).trim()) window.__phone.push(u.text); }; } catch (e) { /* no speech in this engine */ }
  if (!('speechSynthesis' in window) || !window.SpeechSynthesisUtterance) { window.SpeechSynthesisUtterance = function (t) { this.text = t; }; Object.defineProperty(window, 'speechSynthesis', { value: { speak: (u) => window.__phone.push(u.text), cancel() {}, getVoices: () => [] } }); }
  try { if (localStorage.getItem('__torn')) { const ab = Response.prototype.arrayBuffer; window.__torn = 0; Response.prototype.arrayBuffer = async function () { const b = await ab.call(this); if (b.byteLength > 1e7 && !window.__torn) { window.__torn = 1; throw new Error('short of memory'); } return b; }; } } catch (e) { /* about:blank */ }
  window.sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  window.zero = () => { OwnVoice.stop(); __phone.length = 0; __own.length = 0; __cut = 0; __beeps.length = 0; voiceState.last = ''; nav.beepEnd = 0; };
  window.cnt = () => ({ phone: [...__phone], own: __own.length, cut: __cut, state: OwnVoice.state(), busy: OwnVoice.busy() });
})();"""


def phone(b, pw, extra="", settings=None, sw="block"):
    conf = {k: v for k, v in pw.devices["iPhone 13"].items() if k != "default_browser_type"}
    ctx = b.new_context(**conf, locale="ru-RU", timezone_id="Europe/Moscow", service_workers=sw)
    ctx.add_init_script(FAKE + extra)
    ctx.add_init_script("localStorage.getItem('ladoga-settings') || localStorage.setItem('ladoga-settings', %s);" % json.dumps(json.dumps({"voice": True, "sendLog": False, **(settings or {})})))
    page = ctx.new_page()
    # …the last two: WebKit's own words for a file the worker has no copy of while the network is down.
    page.on("pageerror", lambda e: re.search("Access is denied for this document|operation is insecure" + ("|served by service worker is an error|Cannot load" if site["down"] else ""), str(e)) or check(False, f"page error {e}"))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    return ctx, page


def go(page, ready=True):
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0", timeout=60000)
    if ready:
        page.wait_for_function("OwnVoice.ready()", timeout=30000)
    page.evaluate("() => { store.set('ladoga-hint-v2', true); closeAll(); unlockAudio(); }")


def run(page, js, ms=500):
    return page.evaluate(f"async () => {{ zero(); {js}; await sleep({ms}); return cnt(); }}")


def shot(page, name):
    if args.shots:
        pathlib.Path(args.shots).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(pathlib.Path(args.shots) / f"voice_{name}_{args.engine}.png"))


NEAR = "geo.me = { lat: 60.1, lon: 32.3, acc: 5, t: Date.now() }; "


def part1(b, pw):
    print("1. speaking")
    ctx, page = phone(b, pw)
    go(page)
    r = run(page, "say('Через 60 метров налево. Впереди мелко: полтора метра. Вы на месте', { force: true })")
    check(r["own"] >= 3 and not r["phone"], "the recorded voice speaks, the phone's one is silent", r)
    print(f"        really decoded: {page.evaluate('window.__decoded || 0')} pieces")
    g = page.evaluate("__own")
    check(all(y[0] >= x[0] + x[1] - 0.001 for x, y in zip(g, g[1:])) and g[-1][0] + g[-1][1] - g[0][0] < 9, "the pieces go one after another, without overlapping or long gaps", g)
    r = run(page, "say('До точки 200 метров', { force: true }); await sleep(200); say('Вы на месте', { force: true }); await sleep(200); const w = __own.length")
    check(r["own"] == 2 and r["cut"] >= 1 and not r["phone"], "a new phrase cuts the old one: nothing piles up", r)
    r = run(page, "say('Мель! 20 метров'); say('Мель! 20 метров'); say('Мель! 20 метров')")
    check(r["own"] <= 2, "the same words are not repeated within a minute", r)
    r = run(page, "say('Дальше никем не записанный баобаб', { force: true })")
    check(r["own"] == 0 and len(r["phone"]) == 1, "words nobody recorded: the voice of the phone", r)
    r = run(page, "say('Вы на месте', { force: true }); await sleep(150); say('Дальше баобаб', { force: true })")
    check(r["cut"] >= 1 and not r["busy"] and len(r["phone"]) == 1, "the two voices never speak at once: the recorded one", r)
    r = run(page, "state.settings.voice = false; say('Вы на месте', { force: true }); say('Дальше баобаб', { force: true }); state.settings.voice = true")
    check(r["own"] == 0 and not r["phone"], "«Тихо»: not a word from either", r)
    r = run(page, "say('Внимание! Похоже, лёд движется. Место сдвинулось на 120 метров к северо-западу. Если вы на льду, звоните 112', { force: true }); await sleep(300); toggleVoice()")
    check(r["cut"] >= 1 and not r["busy"] and not r["phone"], "«Тихо» in the middle of a phrase: silent at once", r)
    r = run(page, "if (!state.settings.voice) toggleVoice()", 700)
    check(r["own"] >= 1 and not r["phone"], "switched on again: says so itself", r)
    # the names the person has given stay on the screen
    r = run(page, NEAR + "startNav({ lat: 60.11, lon: 32.31, title: 'Яма дяди Коли' })", 900)
    check(r["own"] >= 2 and not r["phone"], "to a point with a name of one's own: «к точке»", r)
    r = run(page, "say(`Внимание! Впереди Чёртов Баобаб, 200 метров`, { force: true, own: ['Внимание! Впереди Чёртов Баобаб, 200 метров', 'Внимание! Впереди опасное место, 200 метров'] })")
    check(r["own"] >= 2 and not r["phone"], "a danger whose name came after the recording: in common words", r)
    # the alarms: the words come after the signal
    r = run(page, NEAR + "manOverboard()", 1500)
    check(r["own"] >= 2 and not r["phone"], "«Человек за бортом»: the recorded words", r)
    first = page.evaluate("async () => { zero(); beep('hazard'); const t = Date.now(); say('Мель! 20 метров', { force: true }); await sleep(900); return [__own[0][2] - t, __own.length]; }")
    at = page.evaluate("async () => { zero(); const c0 = new AudioContext(); c0.resume(); say('Вы на месте', { force: true }); await sleep(400); const a = __own[0][0]; await sleep(300); zero(); beep('hazard'); say('Вы на месте', { force: true }); await sleep(900); return __own[0][0] - a; }")
    check(first[1] >= 1 and at > 1.2, "after the signal of a danger, not over it", [first, at])
    page.evaluate("() => { try { mobDone(); } catch (e) { /* asked first */ } stopNavState(); closeAll(); }")
    r = run(page, "", 100)
    page.evaluate("async () => { zero(); say('Вы на месте', { force: true }); }")
    page.wait_for_function("OwnVoice.state() === 'suspended'", timeout=45000)
    r = run(page, "say('Вы на месте', { force: true })", 800)
    check(r["own"] == 1 and not r["phone"] and r["state"] == "running", "after a long silence, without a touch", r)
    ctx.close()


def part2(b, pw):
    print("2. the settings")
    ctx, page = phone(b, pw)
    go(page)
    page.evaluate("showPage('me', 'more')")
    page.evaluate("() => { const d = document.querySelector('#voiceSet').closest('details'); if (d) d.open = true; document.querySelector('#voiceSet').scrollIntoView({ block: 'center' }); }")
    text = lambda: page.evaluate("document.querySelector('#voiceSet').parentElement.innerText")  # noqa: E731
    t = text()
    check("Голос «Ладоги»" in t and "Голос телефона" in t and page.locator("#voiceSel").count() == 0, "two voices to choose from, no long list", t)
    check("уже в телефоне" in t and "Скорость речи" not in t, "it says that the voice is here; the speed is for the phone's only", t)
    page.wait_for_timeout(400)
    shot(page, "own")
    page.evaluate("zero()")
    page.click('[data-act="voice-test"]')
    page.wait_for_timeout(700)
    r = page.evaluate("cnt()")
    check(r["own"] >= 3 and not r["phone"], "«Прослушать»: the recorded voice", r)
    page.evaluate("zero()")
    page.click('[data-set="voiceBy"][data-val="phone"]')
    page.wait_for_timeout(700)
    r = page.evaluate("cnt()")
    check(r["own"] == 0 and len(r["phone"]) == 1, "chosen the phone's: it speaks, and only it", r)
    t = text()
    check("Скорость речи" in t, "…and its speed can be chosen", t)
    shot(page, "phone")
    page.evaluate("zero()")
    page.click('[data-set="voiceRate"][data-val="0.9"]')
    page.wait_for_timeout(400)
    check(page.evaluate("[+state.settings.voiceRate, __phone.length]") == [0.9, 1], "the speed: chosen and heard at once", page.evaluate("[state.settings.voiceRate, __phone.length]"))
    page.evaluate("zero()")
    page.click('[data-set="voiceBy"][data-val="own"]')
    page.wait_for_timeout(700)
    r = page.evaluate("cnt()")
    check(r["own"] >= 3 and not r["phone"], "back to the recorded one", r)
    page.evaluate("zero()")
    page.evaluate("setSetting('voice', false)")
    page.click('[data-act="voice-test"]')
    page.wait_for_timeout(700)
    r = page.evaluate("cnt()")
    check(r["own"] >= 3, "«Прослушать» answers with the voice switched off too", r)
    ctx.close()
    # settings kept from the releases before: a voice chosen from the old list
    ctx, page = phone(b, pw, settings={"voiceName": "Microsoft Irina", "voiceRate": 1.15})
    go(page)
    r = run(page, "say('Вы на месте', { force: true })")
    check(r["own"] == 1 and not r["phone"], "the settings of the release before: the recorded voice all the same", r)
    ctx.close()


def part3(b, pw):
    print("3. offline and a new release")
    ctx, page = phone(b, pw, sw="allow", extra="addEventListener('load', () => { if (typeof programUpdates === 'function') programUpdates(); });")  # the program does it on https only
    go(page)
    page.evaluate("async () => { await caches.open('au-voice-1'); await navigator.serviceWorker.ready; }")
    if args.engine == "webkit":
        # The WebKit of the tests is a private window: a cache no page holds open is emptied as soon as the page is left, even
        # of ten bytes (27.12.2026; on the disk it keeps nothing at all on Windows). A second page holds ours, as the disk of a
        # phone does; closing and opening again is seen in Chromium — part 5.
        hold = ctx.new_page()
        hold.goto(BASE + "look.js")
        hold.evaluate("async () => { window.held = [await caches.open('ladoga-speech'), await caches.open('au-voice-1')]; }")
    page.wait_for_timeout(2500)
    where = page.evaluate("async () => { const o = {}; for (const n of await caches.keys()) for (const k of await (await caches.open(n)).keys()) if (/\\/voice\\//.test(k.url)) o[n] = (o[n] || 0) + 1; return o; }")
    check(where == {"ladoga-speech": 1}, "the file lies in the phone once, in its own place", where)
    n = len(asked)
    check(n == 1, "fetched once", n)
    site["down"] = True
    page.goto("about:blank")
    go(page)
    r = run(page, "say('Внимание! Впереди мелко: полтора метра, через 150 метров', { force: true })")
    check(r["own"] >= 3 and not r["phone"], "without the network: it speaks", r)
    # a phone short of memory cannot read the file at the first try: it is not thrown away, a little later it speaks
    page.evaluate("localStorage.setItem('__torn', '1')")
    page.goto("about:blank")
    go(page)
    r = run(page, "say('Вы на месте', { force: true })")
    left = page.evaluate("async () => (await (await caches.open('ladoga-speech')).keys()).length")
    check(page.evaluate("window.__torn") == 1 and left == 1 and r["own"] == 1 and not r["phone"], "the file could not be read once: kept, read again", [page.evaluate("window.__torn"), left, r])
    page.evaluate("localStorage.removeItem('__torn')")
    site["down"] = False
    site["next"] = True
    for _ in range(12):
        page.goto("about:blank")
        go(page)
        if page.evaluate("APP_VERSION") == str(APP + 1):
            break
        page.wait_for_timeout(2500)
    r = run(page, "say('Вы на месте', { force: true })")
    keys = page.evaluate("caches.keys()")
    check(page.evaluate("APP_VERSION") == str(APP + 1) and r["own"] == 1 and len(asked) == 1, "the next release: the voice stays, not fetched again", [page.evaluate("APP_VERSION"), r, len(asked)])
    check("au-voice-1" in keys and f"ladoga-v{NOW + 1}" in keys and f"ladoga-v{NOW}" not in keys, "the caches of «Ау» untouched, our old one gone", keys)
    # a voice recorded anew: until it is here, the one before speaks
    site["pack"], site["voice"] = "voice/ladoga-9.bin", "no"
    page.evaluate("async () => { for (const n of await caches.keys()) if (/^ladoga-v/.test(n)) await caches.delete(n); }")
    page.goto("about:blank")
    go(page)
    r = run(page, "say('Вы на месте', { force: true })")
    check(r["own"] == 1 and page.evaluate("OwnVoice.fresh(VOICE_PACK)") is False, "a new recording not here yet: the one before speaks", r)
    site["voice"] = "ok"
    check(page.evaluate("loadVoice({ now: true })") is True, "…then the new one comes")
    left = page.evaluate("async () => (await (await caches.open('ladoga-speech')).keys()).map((k) => k.url.split('/').pop())")
    check(left == ["ladoga-9.bin"], "…and the old one is put away", left)
    site["pack"], site["next"] = "", False
    ctx.close()


def part5(b, pw):
    print("5. the program closed and opened again without the network (a real profile on the disk)")
    if args.engine == "webkit":
        print("  --    not here: the WebKit of the tests keeps nothing on the disk")
        return
    with tempfile.TemporaryDirectory(prefix="ladoga_voice_", ignore_cleanup_errors=True) as d:
        for k in range(2):
            site["down"] = k > 0
            conf = {a: v for a, v in pw.devices["iPhone 13"].items() if a != "default_browser_type"}
            ctx = pw.chromium.launch_persistent_context(d, headless=True, **conf, locale="ru-RU", service_workers="allow")
            ctx.add_init_script(FAKE + "addEventListener('load', () => { if (typeof programUpdates === 'function') programUpdates(); });")
            ctx.add_init_script("try { localStorage.setItem('ladoga-settings', JSON.stringify({ voice: true, sendLog: false })); } catch (e) { /* about:blank */ }")
            page = ctx.pages[0]
            go(page)
            if not k:
                page.evaluate("async () => { await navigator.serviceWorker.ready; }")
                page.wait_for_timeout(2500)
                n = len(asked)
            else:
                r = run(page, "say('Внимание! Впереди мелко: полтора метра, через 150 метров', { force: true })")
                check(r["own"] >= 3 and not r["phone"] and len(asked) == n, "it speaks, and nothing was fetched", [r, len(asked) - n])
            ctx.close()
    site["down"] = False


def part4(b, pw):
    print("4. no file, no sound, a sound that stands")
    for how in ("no", "portal"):
        site["voice"] = how
        ctx, page = phone(b, pw)
        n = len(asked)
        go(page, ready=False)
        for _ in range(40):  # by the server: the mark in the page is put away at once when the file does not come
            if len(asked) > n:
                break
            page.wait_for_timeout(500)
        check(len(asked) > n, "the file was asked for")
        page.wait_for_timeout(1000)
        r = run(page, "say('Внимание! Впереди мелко: полтора метра', { force: true })")
        check(r["own"] == 0 and r["phone"] == ["Внимание! Впереди мелко: полтора метра"], f"the file did not come ({how}): the phone's voice", r)
        kept = page.evaluate("async () => (await (await caches.open('ladoga-speech')).keys()).length")
        check(kept == 0, "nothing broken is kept", kept)
        if how == "portal":
            site["voice"] = "ok"
            page.evaluate("async () => { voiceState.asked = 0; dispatchEvent(new Event('online')); }")
            page.wait_for_function("OwnVoice.ready()", timeout=20000)
            check(True, "the signal is back: fetched by itself")
        ctx.close()
    site["voice"] = "ok"
    ctx, page = phone(b, pw)
    go(page)
    page.evaluate("__resume = 'never'; zero()")
    page.wait_for_function("(() => { return true; })()")
    r = page.evaluate("async () => { OwnVoice.stop(); const c = OwnVoice.state(); return c; }")
    page.wait_for_function("OwnVoice.state() === 'suspended'", timeout=45000)
    r = run(page, "say('Человек за бортом! Место отмечено. Ведём назад', { force: true })", 1700)
    check(r["own"] == 0 and len(r["phone"]) == 1 and not r["busy"], "the phone gave no sound: its own voice says the alarm, once", r)
    r = run(page, "say('Вы на месте', { force: true }); await sleep(300); say('Мель! 20 метров', { force: true })", 1700)
    check(r["phone"] == ["Мель! 20 метров"], "…and does not say what is old already", r)
    page.evaluate("__resume = 'ok'")
    r = run(page, "say('Вы на месте', { force: true })", 600)
    check(r["own"] == 1 and not r["phone"], "the sound is back: the recorded voice", r)
    page.evaluate("__clock = 'stands'")
    r = run(page, "say('Мель! 20 метров', { force: true })", 1700)
    check(r["phone"] == ["Мель! 20 метров"] and not r["busy"], "«running», but its clock stands (after a call): the phone's voice", r)
    page.evaluate("__clock = 'ok'")
    r = run(page, "say('Вы на месте', { force: true })", 600)
    check(r["own"] == 1 and not r["phone"], "…and then the recorded one again", r)
    ctx.close()
    ctx, page = phone(b, pw, settings={"voice": False})
    n = len(asked)
    go(page, ready=False)
    page.wait_for_timeout(11000)
    check(len(asked) == n, "the voice is off: sixteen megabytes are not fetched for nothing", asked[n:])
    ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch(headless=True)
    for i, f in enumerate((part1, part2, part3, part4, part5), 1):
        if args.part in (0, i):
            f(b, pw)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG: " + "; ".join(bad))
sys.exit(1 if bad else 0)

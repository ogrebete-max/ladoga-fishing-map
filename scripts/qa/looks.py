"""«Лоция», «Рубка» and the former look, day and night: contrast of the text, buttons one over another, words cut off,
the rescue screens; pictures of every screen. No sound, no network but this PC.

  python scripts/qa/looks.py --part 1..6 [--device phone|land|tablet|pc|danger] [--engine webkit] [--shots DIR]     1–2 Лоция day/night, 3–4 Рубка, 5–6 the former one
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
ap.add_argument("--device", default="", choices=["", "phone", "land", "tablet", "pc", "danger"])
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


# The contrast of every text on the screen against the nearest opaque ground, the worst first.
CON = """() => { // контраст текста на экране: цвет против ближайшего непрозрачного фона
 const lum=(c)=>{const f=c.map(v=>{v/=255;return v<=.03928?v/12.92:Math.pow((v+.055)/1.055,2.4)});return .2126*f[0]+.7152*f[1]+.0722*f[2]};
 const parse=(s)=>{const cv=parse.c||(parse.c=document.createElement('canvas').getContext('2d',{willReadFrequently:true}));cv.clearRect(0,0,1,1);cv.fillStyle='#000';cv.fillStyle=s;cv.clearRect(0,0,1,1);cv.fillRect(0,0,1,1);const d=cv.getImageData(0,0,1,1).data;return [d[0],d[1],d[2],d[3]/255]};
 const bgOf=(e)=>{let st=[];for(let n=e;n;n=n.parentElement){if(n.id==='map')return null;const c=parse(getComputedStyle(n).backgroundColor);if(c[3]>0){st.push(c);if(c[3]>.85)break;}}if(!st.length)return null;let r=st[st.length-1].slice(0,3);for(let i=st.length-2;i>=0;i--){const a=st[i][3];r=r.map((v,k)=>v*(1-a)+st[i][k]*a)}return r};
 const w=document.createTreeWalker(document.body,NodeFilter.SHOW_TEXT),o={};while(w.nextNode()){const e=w.currentNode.parentElement,t=w.currentNode.data.trim();if(!t||!e.getClientRects().length||e.closest('#map,.attr-line,script,style'))continue;const r=e.getBoundingClientRect();if(r.bottom<0||r.top>innerHeight||r.width<2)continue;const cs=getComputedStyle(e);if(cs.visibility==='hidden')continue;const top=document.elementFromPoint(Math.min(innerWidth-2,Math.max(1,r.left+r.width/2)),Math.min(innerHeight-2,Math.max(1,r.top+r.height/2)));if(!top||!(e.contains(top)||top.contains(e)))continue;const b=bgOf(e);if(!b)continue;const c=parse(cs.color);const a=lum(c),d=lum(b);const k=+((Math.max(a,d)+.05)/(Math.min(a,d)+.05)).toFixed(1);const key=k+'|'+cs.fontSize;(o[key]=o[key]||[]).push(t.slice(0,26))}
 return Object.entries(o).map(([k,v])=>[+k.split('|')[0],k.split('|')[1],[...new Set(v)].slice(0,4)]).sort((a,b)=>a[0]-b[0]).slice(0,9)}"""
OVER = """() => { const r = (e) => e.getBoundingClientRect(); const q = [...document.querySelectorAll('.map-ui button, .nav-bottom button, .nav-top button')].filter((e) => e.offsetParent && r(e).width && getComputedStyle(e).visibility !== 'hidden');
  const bad = []; for (let i = 0; i < q.length; i++) for (let j = i + 1; j < q.length; j++) { if (q[i].contains(q[j]) || q[j].contains(q[i])) continue; const a = r(q[i]), b = r(q[j]);
    if (Math.min(a.right, b.right) - Math.max(a.left, b.left) > 2 && Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top) > 2) bad.push([q[i].id || q[i].className, q[j].id || q[j].className]); } return bad; }"""
CUT = """() => { const out = []; for (const e of document.querySelectorAll('button, .nb-field, .nb-cap, .nb-unit, .nt-dist, .lbl, h1, h2')) { if (!e.offsetParent) continue;
    const r = e.getBoundingClientRect(); if (!r.width || r.bottom < 0 || r.top > innerHeight) continue; const s = getComputedStyle(e);
    if (e.scrollWidth > e.clientWidth + 2 && s.overflowX !== 'visible' && s.display !== 'inline' && !e.closest('.anchors, .chips-row, #map')) out.push([(e.id || e.className || e.tagName) + ': ' + e.innerText.slice(0, 40), e.scrollWidth, e.clientWidth]);
    if ((r.right > innerWidth + 1 || r.left < -1) && !e.closest('.anchors, .chips-row, #map, .subtabs')) out.push(['off the screen: ' + (e.id || e.className) + ' ' + e.innerText.slice(0, 30), Math.round(r.left), Math.round(r.right)]); } return out; }"""


def page_on(b, pw, look, night, device, day="2027-07-10", view="full"):
    conf = pw.devices[device] if device else {"viewport": {"width": 1366, "height": 800}}
    ctx = b.new_context(**{k: v for k, v in conf.items() if k != "default_browser_type"}, locale="ru-RU", timezone_id="Europe/Moscow", service_workers="block")
    page = ctx.new_page()
    page.on("pageerror", lambda e: check(False, f"page error {e}"))
    page.route("**/*", lambda r: r.continue_() if r.request.url.startswith(BASE) else r.abort())
    page.add_init_script("localStorage.getItem('ladoga-settings') || localStorage.setItem('ladoga-settings', '%s'); localStorage.setItem('ladoga-nav-hint', 'true')"
                         % ('{"look":"%s","theme":"%s","view":"%s"}' % (look, "night" if night else "day", view)))
    page.clock.install(time=dt.datetime.fromisoformat(f"{day}T10:00:00+03:00"))
    page.goto(BASE, wait_until="domcontentloaded")
    page.wait_for_function("typeof state !== 'undefined' && state.M && state.M.length > 0 && !!dangers.cells", timeout=60000)
    page.clock.run_for(3000)
    page.evaluate("""() => { gps.src = () => ({ watchPosition: () => 7, getCurrentPosition() {}, clearWatch() {} }); geo.watchId = 7;
      const t0 = toast; toast = (m, ...a) => { window.__toast = m; };
      window.__fix = (la, lo, acc = 6, v = 0, h = null) => onFix({ coords: { latitude: la, longitude: lo, accuracy: acc, speed: v, heading: h }, timestamp: Date.now() }); }""")
    page.evaluate("document.querySelector('#toast').hidden = true")
    return ctx, page


def settle(page, ms=700):
    page.clock.run_for(ms)
    page.wait_for_timeout(150)
    page.clock.run_for(200)


def look_at(page, tag, name, contrast=4.5):
    page.wait_for_timeout(250)
    if args.shots:
        pathlib.Path(args.shots).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(pathlib.Path(args.shots) / f"{tag}_{name}.png"))
    low = [x for x in page.evaluate(CON) if x[0] < contrast]
    check(not low, f"{tag} {name}: text can be read (contrast from {contrast})", low[:4])
    over = page.evaluate(OVER)
    check(not over, f"{tag} {name}: no button on another", over[:4])
    cut = page.evaluate(CUT)
    check(not cut, f"{tag} {name}: nothing cut off", cut[:4])


def drive(page, n=14):
    for i in range(n):
        page.evaluate("(i) => window.__fix(60.166 + i * 0.00005, 32.325 + i * 0.00002, 6, 5.5, 11)", i)
        page.clock.fast_forward(1000)
    settle(page)


def fixes(page, start, heading, v, n, silent=False):
    lat, lon = start
    for _ in range(n):
        lat, lon = page.evaluate("([a, h, d]) => { const p = destPoint({ lat: a[0], lon: a[1] }, h, d); return [p.lat, p.lon]; }", [[lat, lon], heading, v])
        if not silent:
            page.evaluate("([a, o, v, h]) => window.__fix(a, o, 6, v, v > 0.8 ? h : null)", [lat, lon, v, heading])
        page.clock.run_for(1000)
    settle(page)
    return lat, lon


SHOAL = """() => { for (const f of chartState.gridIndex.files) gridFile(f);
  for (let la = 60.05; la < 60.45; la += 0.004) for (let lo = 31.5; lo < 32.6; lo += 0.008) { const g = gridDepth({ lat: la, lon: lo }); if (!(g > 2.5) || reedsAt({ lat: la, lon: lo })) continue;
    for (const k of [0.002, 0.004]) for (const s of [1, -1]) { const h = gridDepth({ lat: la + s * k, lon: lo }); if (h != null && h >= 0 && h < 1.2) return [la, lo, s, k]; } } return null; }"""


def danger(b, pw, look, night):
    """What must be read in trouble: a shoal under the boat, the straight line over a shoal, no satellites, the ice."""
    device = "iPhone 13"
    tag = f"{look}_{'night' if night else 'day'}_danger"
    ctx, page = page_on(b, pw, look, night, device)
    page.wait_for_function("!!chartState.gridIndex", timeout=60000)
    sh = None
    for _ in range(30):
        sh = page.evaluate(SHOAL)
        if sh:
            break
        page.wait_for_timeout(400)
    up = sh[2] > 0
    start = (sh[0] - 0.002 * sh[2], sh[1])
    fixes(page, start, 0 if up else 180, 0, 2)
    page.evaluate("([a, o]) => startNav({ lat: a, lon: o, title: 'За мелью' }, { quiet: true, ask: false })", [sh[0] + 0.05 * sh[2], sh[1]])
    fixes(page, start, 0 if up else 180, 0.3, 4)
    look_at(page, tag, "straight")
    top = page.evaluate("document.getElementById('navBanner').hidden ? '' : document.getElementById('navBanner').innerText")
    check("мель" in top.lower(), f"{tag}: the banner of the straight line or the shoal is up", top)
    at = fixes(page, start, 0 if up else 180, 7, 22)
    for _ in range(40):
        if page.evaluate("document.getElementById('nfDepthBox').classList.contains('shallow')"):
            break
        at = fixes(page, at, 0 if up else 180, 7, 2)
    check(page.evaluate("document.getElementById('nfDepthBox').classList.contains('shallow')"), f"{tag}: the depth is orange over a shoal")
    look_at(page, tag, "shoal")
    fixes(page, at, 0 if up else 180, 7, 25, silent=True)
    look_at(page, tag, "nogps")
    fixes(page, at, 0 if up else 180, 7, 60, silent=True)
    look_at(page, tag, "nogps_long")
    ctx.close()
    ctx, page = page_on(b, pw, look, night, device, day="2027-01-20")
    ice = (60.10, 31.60)
    fixes(page, ice, 0, 0, 3)
    page.evaluate("showPage('today')")
    settle(page)
    look_at(page, tag, "ice_today")
    page.evaluate("closeAll()")
    settle(page)
    page.evaluate("startNav({ lat: 60.13, lon: 31.60, title: 'Банка' }, { quiet: true, ask: false }); guardStart()")
    fixes(page, ice, 0, 0, 35)
    at = ice
    for _ in range(12):  # the alarm comes about 225 s after the drift begins
        at = fixes(page, at, 45, 0.4, 30)
        if page.evaluate("topLayer()?.key") == "guard-alarm":
            break
    check(page.evaluate("topLayer()?.key") == "guard-alarm", f"{tag}: the ice alarm is up", page.evaluate("topLayer()?.key"))
    look_at(page, tag, "ice_alarm")
    page.evaluate("closeTop()")
    settle(page)
    page.evaluate("openSos()")
    settle(page)
    look_at(page, tag, "ice_sos")
    page.evaluate("document.querySelector('[data-act=ice-fall]').click()")
    settle(page)
    settle(page)
    check("Провалился" in page.evaluate("document.getElementById('modalTitle').textContent"), f"{tag}: «Провалился под лёд» is up")
    look_at(page, tag, "ice_fall")
    ctx.close()


def run(b, pw, look, night):
    for key, device in (("phone", "iPhone 13"), ("land", "Pixel 7 landscape"), ("tablet", "iPad Mini"), ("pc", None)):
        if args.device not in ("", key):
            continue
        tag = f"{look}_{'night' if night else 'day'}_{(device or 'PC').replace(' ', '')}"
        ctx, page = page_on(b, pw, look, night, device)
        phone = device == "iPhone 13"
        page.evaluate("window.__fix(60.166, 32.325); map.setView([60.166, 32.325], 13, { animate: false })")
        settle(page)
        look_at(page, tag, "map")
        idx = page.evaluate("(() => { let b = -1, d = 1e9; state.M.forEach((m, i) => { if (!CATCH_KINDS.has(m.kind)) return; const x = distM({ lat: 60.19, lon: 32.35 }, m); if (x < d) { d = x; b = i; } }); return b; })()")
        page.evaluate("(i) => openPoint(i)", idx)
        settle(page, 1200)
        look_at(page, tag, "card")
        fonts = page.evaluate("document.fonts.ready.then(() => [...document.fonts].filter((f) => f.status === 'loaded').length)")
        check((fonts > 0) == (look != "plain"), f"{tag}: its own letters are here", fonts)
        page.evaluate("closeTop()")
        settle(page)
        page.evaluate("startNav({ lat: 60.19, lon: 32.35, title: 'Банка у бровки' }, { quiet: true, ask: false })")
        settle(page)
        drive(page)
        look_at(page, tag, "nav")
        page.evaluate("openNavMore()")
        settle(page)
        look_at(page, tag, "more")
        page.evaluate("closeTop()")
        settle(page)
        if phone:
            page.evaluate("document.querySelector('#btnLayers').click()")
            settle(page)
            look_at(page, tag, "layers")
            page.evaluate("closeTop()")
            settle(page)
            page.evaluate("openSos()")
            settle(page)
            look_at(page, tag, "sos")
            page.evaluate("closeTop()")
            settle(page)
            page.evaluate("startMob()" if page.evaluate("typeof startMob === 'function'") else "document.querySelector('#navMore').click()")
            settle(page)
            if page.evaluate("typeof startMob !== 'function'"):
                page.evaluate("document.querySelector('[data-act=mob]').click()")
                settle(page)
            drive(page, 5)
            look_at(page, tag, "mob")
        ctx.close()
        ctx, page = page_on(b, pw, look, night, device)
        page.evaluate("window.__fix(60.166, 32.325)")
        for p, s in (("today", ""), ("guide", "fish"), ("rules", ""), ("me", "points"), ("me", "more")) if phone else (("today", ""), ("me", "more")):
            page.evaluate("([p, s]) => showPage(p, s || undefined)", [p, s])
            settle(page)
            look_at(page, tag, f"{p}{s and '_' + s}")
        if phone:
            page.evaluate("closeAll()")
            settle(page)
            page.evaluate("startRec()")
            settle(page)
            drive(page, 10)
            look_at(page, tag, "rec_map")
            page.evaluate("onTrackButton()")
            settle(page)
            look_at(page, tag, "rec")
            page.evaluate("closeTop()")
            settle(page)
            page.evaluate("openSearch()")
            settle(page)
            look_at(page, tag, "search")
            page.evaluate("closeTop()")
            settle(page)
            # the alarm of the guard
            page.evaluate("guardStart()")
            settle(page)
            for i in range(400):  # half a minute still, then 0,4 m/s to the north (on the water the place is averaged longer)
                page.evaluate("(i) => window.__fix(60.166 + Math.max(0, i - 30) * 0.0000036, 32.325, 6, i > 30 ? 0.4 : 0, 0)", i)
                page.clock.fast_forward(1000)
            settle(page)
            check(page.evaluate("topLayer()?.key") == "guard-alarm", f"{tag}: the alarm of the guard is up", page.evaluate("topLayer()?.key"))
            look_at(page, tag, "guard")
        ctx.close()
    if not night and args.device in ("", "pc"):  # one tap in the settings changes everything at once, and it stays after a restart
        ctx, page = page_on(b, pw, "plain" if look != "plain" else "lociya", night, "Pixel 7")
        page.evaluate("showPage('me', 'more')")
        settle(page)
        page.locator(f'[data-set="look"][data-val="{look}"]').click()
        settle(page)
        want = None if look == "plain" else look
        check(page.evaluate("document.documentElement.dataset.look ?? null") == want, f"{look}: one tap switches it on")
        box = page.evaluate("document.getElementById('i-map').getAttribute('viewBox')")
        check((box == "0 0 24 24") == (look != "plain"), f"{look}: the icons change with it", box)
        page.reload(wait_until="domcontentloaded")
        check(page.evaluate("document.documentElement.dataset.look ?? null") == want, f"{look}: stays after a restart")
        ctx.close()


with sync_playwright() as pw:
    b = getattr(pw, args.engine).launch()
    for n, (look, night) in enumerate((x, y) for x in ("lociya", "rubka", "plain") for y in (False, True)):
        if args.part in (0, n + 1):
            print(look, "night" if night else "day")
            (danger if args.device == "danger" else run)(b, pw, look, night)
    b.close()
print("ALL RIGHT" if not bad else f"{len(bad)} WRONG")
sys.exit(1 if bad else 0)

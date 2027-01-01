"""Tests must never make a sound: the app speaks (speechSynthesis — real Windows voices even in a headless browser) and
beeps (Web Audio), and the owner's PC plays it aloud. Every script here imports this module; from then on every browser
it opens is mute. A script that records what is said (fisher_day.py) still gets the text.

    import quiet  # noqa: F401
"""
import contextlib
import os
import pathlib

from playwright.sync_api import Browser, BrowserType

SILENT = """(() => {
  try { if (window.SpeechSynthesis) SpeechSynthesis.prototype.speak = function () {}; } catch (e) {}
  // No audio device is opened at all: a mute browser still wakes the speakers, and they click or beep (24.12.2026).
  try { const quiet = () => Promise.resolve(); for (const n of ['AudioContext', 'webkitAudioContext']) if (window[n]) { window[n].prototype.resume = quiet; const Real = window[n]; window[n] = class extends Real { constructor(o) { super(o); super.suspend?.(); } }; } } catch (e) {}
  // The question of the first start (the simple view or the full one) has its own check, maps_menu.py; here it would lie over the map.
  try { if (!localStorage.getItem('ladoga-view-asked')) localStorage.setItem('ladoga-view-asked', 'true'); } catch (e) {}
  for (const name of ['AudioScheduledSourceNode', 'OscillatorNode', 'AudioBufferSourceNode']) {
    try { if (window[name]) window[name].prototype.start = function () {}; } catch (e) {}
  }
  // The recorded voice is not fetched (sixteen megabytes for every page) and its sound would never start here: the program
  // speaks by the phone's voice, which is dumb too. voice_app.py checks the recorded one, with a sound made of nothing.
  try { const f = window.fetch; window.fetch = function (u, ...a) { return !window.__voiceFile && /\\/voice\\/[^/]+$|^voice\\/[^/]+$/.test(String(u?.url || u)) ? Promise.reject(new TypeError('no voice file in tests')) : f.call(this, u, ...a); }; } catch (e) {}
  try { HTMLMediaElement.prototype.play = function () { return Promise.resolve(); }; } catch (e) {}
})();"""


def _launching(original):
    def launch(self, *args, **kwargs):
        if self.name == 'chromium':
            kwargs['args'] = [*(kwargs.get('args') or []), '--mute-audio', '--disable-audio-output']
        made = original(self, *args, **kwargs)
        if hasattr(made, 'add_init_script'):  # a persistent context comes ready, without new_context
            made.add_init_script(SILENT)
            _hear(made)
        return made
    return launch


# LADOGA_SAID=folder: every phrase the program says in the checks is written down with its spare words, for
# «node scripts/qa/voice_words.js folder» to see that the recorded voice can say it. The voice here answers «no» to every
# phrase, so the checks go on with the phone's (dumb) one.
SAID = os.environ.get('LADOGA_SAID')
HEAR = """(() => { let api = null, got = [];
  const put = () => { if (got.length && window.__ladogaSaid) window.__ladogaSaid(JSON.stringify(got)); got = []; };
  Object.defineProperty(window, 'OwnVoice', { configurable: true, get: () => api, set: (v) => { api = v; v.ready = () => true; v.load = async () => false; v.fresh = () => false;
    v.has = (t) => { got.push(t); return false; }; const stop = v.stop; v.stop = () => { put(); stop(); }; } });
})();"""


def _hear(made):
    if not SAID:
        return
    pathlib.Path(SAID).mkdir(parents=True, exist_ok=True)

    def put(_source, line):
        with contextlib.suppress(OSError), open(pathlib.Path(SAID) / f'{os.getpid()}.txt', 'a', encoding='utf-8') as f:
            f.write(line + '\n')
    made.expose_binding('__ladogaSaid', put)
    made.add_init_script(HEAR)


def _opening(original):
    def open_(self, *args, **kwargs):
        made = original(self, *args, **kwargs)
        made.add_init_script(SILENT)
        _hear(made)
        return made
    return open_


BrowserType.launch = _launching(BrowserType.launch)
BrowserType.launch_persistent_context = _launching(BrowserType.launch_persistent_context)
Browser.new_context = _opening(Browser.new_context)
Browser.new_page = _opening(Browser.new_page)

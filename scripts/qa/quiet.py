"""Tests must never make a sound: the app speaks (speechSynthesis — real Windows voices even in a headless browser) and
beeps (Web Audio), and the owner's PC plays it aloud. Every script here imports this module; from then on every browser
it opens is mute. A script that records what is said (fisher_day.py) still gets the text.

    import quiet  # noqa: F401
"""
from playwright.sync_api import Browser, BrowserType

SILENT = """(() => {
  try { if (window.SpeechSynthesis) SpeechSynthesis.prototype.speak = function () {}; } catch (e) {}
  for (const name of ['AudioScheduledSourceNode', 'OscillatorNode', 'AudioBufferSourceNode']) {
    try { if (window[name]) window[name].prototype.start = function () {}; } catch (e) {}
  }
  try { HTMLMediaElement.prototype.play = function () { return Promise.resolve(); }; } catch (e) {}
})();"""


def _launching(original):
    def launch(self, *args, **kwargs):
        if self.name == 'chromium':
            kwargs['args'] = [*(kwargs.get('args') or []), '--mute-audio']
        made = original(self, *args, **kwargs)
        if hasattr(made, 'add_init_script'):  # a persistent context comes ready, without new_context
            made.add_init_script(SILENT)
        return made
    return launch


def _opening(original):
    def open_(self, *args, **kwargs):
        made = original(self, *args, **kwargs)
        made.add_init_script(SILENT)
        return made
    return open_


BrowserType.launch = _launching(BrowserType.launch)
BrowserType.launch_persistent_context = _launching(BrowserType.launch_persistent_context)
Browser.new_context = _opening(Browser.new_context)
Browser.new_page = _opening(Browser.new_page)

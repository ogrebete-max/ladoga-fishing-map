"""Before a release: whoever has the program gets new files only when VERSION in site/sw.js is new.

  python scripts/qa/release_version.py [https://address/ladoga/]

The service worker serves the program from the copy of its release (25.12.2026): a changed file under an old VERSION
would reach nobody. Compares the published release with site/; also that the page, sw.js and log.js name one number.
"""
import re
import sys
import urllib.request
from pathlib import Path

SITE = Path(__file__).resolve().parents[2] / "site"
BASE = sys.argv[1] if len(sys.argv) > 1 else "https://195.133.61.136/ladoga/"


def get(name):
    req = urllib.request.Request(BASE + name, headers={"User-Agent": "ladoga-release-check/1.0", "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.read()


def one(rx, text, what):
    m = re.search(rx, text, re.M)
    if not m:
        sys.exit(f"WRONG {what}: not found")
    return m.group(1)


sw = (SITE / "sw.js").read_text(encoding="utf-8")
version = one(r"^const VERSION = 'ladoga-v(\d+)'", sw, "VERSION in sw.js")
numbers = {
    "index.html": one(r"APP_VERSION = '(\d+)'", (SITE / "index.html").read_text(encoding="utf-8"), "APP_VERSION"),
    "sw.js": one(r"^const APP = '(\d+)'", sw, "APP in sw.js"),
    "log.js": one(r"^const CODE_VERSION = '(\d+)'", (SITE / "log.js").read_text(encoding="utf-8"), "CODE_VERSION"),
}
if len(set(numbers.values())) != 1:
    sys.exit(f"WRONG different numbers {numbers}: run scripts/build_index.py")
shell = [u for u in re.findall(r"'([^']+)'", one(r"^const SHELL = \[([\s\S]*?)\];", sw, "SHELL")) if u != "./"]
missing = [u for u in shell if not (SITE / u).is_file()]
if missing:
    sys.exit(f"WRONG in SHELL but not in site/: {missing}")
live = one(r"^const VERSION = 'ladoga-v(\d+)'", get("sw.js").decode("utf-8"), "VERSION of the published release")
if int(version) < int(live):
    sys.exit(f"WRONG VERSION v{version} is older than the published v{live}")
if int(version) > int(live):  # the pages open now tell a new release by the page's number
    page = re.search(r"APP_VERSION = '(\d+)'", get("index.html").decode("utf-8"))
    if page and int(numbers["index.html"]) <= int(page.group(1)):
        sys.exit(f"WRONG v{version} is new but the page number {numbers['index.html']} is not (published {page.group(1)}): scripts/build_index.py <number>")
if version == live:
    changed = [u for u in ["sw.js", *shell] if get(u) != (SITE / u).read_bytes()]
    if changed:
        sys.exit(f"WRONG v{version} is published already and these files differ: {changed}. Raise VERSION in site/sw.js "
                 "and the number of scripts/build_index.py")
print(f"ok: release v{version}, page {numbers['index.html']}, published v{live}, {len(shell)} files in SHELL")

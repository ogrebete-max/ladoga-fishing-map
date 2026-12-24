#!/usr/bin/env python3
"""Does everything still update itself? Reads the published live.json and reports.json and the limits in
site/data/health.json; prints a line per source and ends with code 1 when one is too old. A GitHub Action runs it every
day (.github/workflows/watch-sources.yml): a failed run is mailed by GitHub to the owner of the repository.
In December 2026 three sources had been silent for three to eight weeks and nobody knew.

  python scripts/live/health.py --base https://195.133.61.136/ladoga/data/
"""
import argparse
import datetime as dt
import json
import pathlib
import sys
import urllib.request

LIMITS = pathlib.Path(__file__).resolve().parents[2] / "site" / "data" / "health.json"


def when(s):
    try:
        t = dt.datetime.fromisoformat(str(s))
    except ValueError:
        return None
    return t if t.tzinfo else t.replace(tzinfo=dt.timezone(dt.timedelta(hours=3)))


def check(live, reports, limits, now):
    """[(name, date or None, days old or None, ok)]"""
    out = []
    for part, data in (("live", live or {}), ("reports", reports or {})):
        for key, lim in limits[part].items():
            if lim.get("months") and now.month not in lim["months"]:
                continue
            if key == "generated":
                t = when(data.get("generated"))
            elif part == "live":
                t = when((((data.get("meta") or {}).get("blocks") or {}).get(key) or {}).get(lim.get("by") or "source_date"))
            else:
                t = when((data.get("checked") or {}).get(key))
            age = (now - t).total_seconds() / 86400 if t else None
            out.append((lim["name"], t, age, age is not None and age <= lim["days"]))
    lim = limits.get("ice_pages") or {}
    if now.month in lim.get("months", []):  # one settlement at a time: its silence would look like «no ban here»
        pages = (reports or {}).get("ice_pages") or {"страницы поселений": None}
        for place, s in sorted(pages.items()):
            t = when(s)
            age = (now - t).total_seconds() / 86400 if t else None
            out.append((f"{lim['name']}: {place}", t, age, age is not None and age <= lim["days"]))
    lim = limits.get("feed") or {}
    if now.month in lim.get("months", []):
        t = when(max((str(x.get("date")) for x in (reports or {}).get("feed") or []), default=""))
        age = (now - t).total_seconds() / 86400 if t else None
        out.append((lim["name"], t, age, age is not None and age <= lim["days"]))
    for key, msg in sorted(((reports or {}).get("errors") or {}).items()):
        if key.startswith("notices:"):
            out.append((f"{key}: {msg}", None, None, None))  # told, but one page out of eight is no alarm
    return out


def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ladoga-fishing-map/1.0"}), timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", required=True)
    a = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    docs = []
    for name in ("live.json", "reports.json"):
        try:
            docs.append(get(a.base + name))
        except (OSError, ValueError) as e:
            print(f"СТОИТ  {name} не открывается: {e}")
            docs.append(None)
    rows = check(docs[0], docs[1], json.loads(LIMITS.read_text(encoding="utf-8")), dt.datetime.now(dt.timezone.utc))
    for name, t, age, ok in rows:
        print(f"{'ок    ' if ok else 'СТОИТ ' if ok is False else 'к сведению'} {name}" + (f": {t:%d.%m.%Y}, {age:.1f} дн." if t else ("" if ok is None else ": данных нет")))
    return 1 if any(ok is False for *_, ok in rows) or None in docs else 0


if __name__ == "__main__":
    sys.exit(main())

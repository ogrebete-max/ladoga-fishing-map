#!/usr/bin/env python3
"""The pilot book («Лоция Ладожского озера») gives coordinates in the old system СК-42; they were taken for GPS ones, so
its buoys, capes and fairway lines lay about 125 m too far east. Along the Volkhov line the boat was led onto a shoal
(testers, 24.12.2026). Moves them, and draws the three dredged fairways along the leading lines of the ГУНиО charts
28081, 28070 (1:10 000) and the Свирская губа sheet. Check: the 14 soundings on the axis of the 2023 river chart
(data/depth_vvp.geojson) lie 8–31 m from the new Volkhov line; from the old one it was 97–146 m.

    python scripts/fix_lotsia.py        (does nothing the second time: «datum» marks what is already moved)

Changes research/nav_structures.json (the source for build_data.py), site/data/points.json and site/data/context.json."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DLON = -8.1 / 3600  # СК-42 → WGS84 here: 8,1″ of longitude, about 0 of latitude (research/alignment_report.md)
MARK = "WGS84; в лоции СК-42, сдвиг −8,1″ по долготе"
IN_MINUTES = re.compile(r"\d+°[\d,]+' N|\(лоция\)")
CHANNELS = {
    "Кошкинский фарватер": {
        "coords": [[60.01667, 31.24275], [59.982914, 31.104996], [59.977246, 31.08062], [59.976559, 31.078817], [59.975227, 31.076972],
                   [59.96698, 31.068389], [59.957765, 31.051437], [59.955922, 31.039972], [59.955148, 31.036324], [59.954375, 31.033663],
                   [59.952441, 31.030745], [59.944317, 31.02508], [59.942641, 31.023879], [59.941415, 31.022162], [59.939911, 31.019158],
                   [59.939309, 31.016583], [59.938148, 31.008]],
        "channel": {"depth_m": 4, "half_width_m": 40},
        "note": "Ось снята со створных линий карты ГУНиО 28070 (1:10 000); точность ~25 м. По лоции длина 9 миль, наименьшая глубина 4 м, ширина по дну 85 м. Буи переставляют."},
    "Фарватер в р. Волхов": {
        "coords": [[60.160078, 32.346071], [60.129231, 32.331178], [60.107657, 32.327359], [60.103508, 32.322166]],
        "channel": {"depth_m": 2.8, "half_width_m": 50},  # within 60 m of the axis the 2023 chart has no less than 3,4 m
        "note": "Ось снята со створных линий карты ГУНиО 28081 (1:10 000): озёрный створ 193,7°, речной 185,2°. Отметки оси на карте ВВП 2023 года лежат в 8–31 м от неё. По лоции ширина канала 40 м, наименьшая глубина 2,8 м. Буи переставляют."},
    "Чембовский фарватер": {
        "coords": [[60.535686, 32.7112], [60.50939, 32.79783], [60.508017, 32.800276], [60.505312, 32.802207]],
        "channel": {"depth_m": 4, "half_width_m": 40},
        "note": "Ось снята со створной линии карты ГУНиО (Новочембовский створ 121,3°); точность ~25 м. По лоции длина 3 мили, ширина 85 м, глубина 4 м. Буи переставляют."},
}


def moved(lon):
    return round(lon + DLON, 5)


def fix_lines(lines):
    n = 0
    for line in lines:
        if line.get("datum") or line.get("kind") != "fairway":
            continue
        new = next((v for k, v in CHANNELS.items() if line["name"].startswith(k)), None)
        if new:
            line.update(new)
        else:
            line["coords"] = [[a, moved(b)] for a, b in line["coords"]]
        line["datum"] = MARK
        n += 1
    return n


def main():
    src = ROOT / "research" / "nav_structures.json"
    nav = json.loads(src.read_text(encoding="utf-8"))
    old = {}  # title → (lat, old lon)
    for p in nav["points"]:
        if "rivermaps" in p.get("source_url", "") and IN_MINUTES.search(p.get("raw_coordinate_text", "")) and not p.get("datum"):
            old[p["title"]] = (p["latitude"], p["longitude"])
            p["longitude"], p["datum"] = moved(p["longitude"]), MARK
    n = fix_lines(nav["lines"])
    print("points", len(old), "lines", n)
    if not old and not n:
        return
    text = src.read_text(encoding="utf-8")
    indent = 1 if text.startswith("{\n \"") else 2 if text.startswith("{\n  \"") else None
    src.write_text(json.dumps(nav, ensure_ascii=False, indent=indent), encoding="utf-8")

    path = ROOT / "site" / "data" / "points.json"
    pts = json.loads(path.read_text(encoding="utf-8"))
    ids = set()
    for i, r in enumerate(pts["reports"]):
        was = old.get(r.get("title"))
        if was and "rivermaps" in str(r.get("url")) and abs(r["lat"] - was[0]) < 1e-4 and abs(r["lon"] - was[1]) < 1e-4:
            r["lon"] = moved(r["lon"])
            ids.add(i)
    m = 0
    for k in pts["markers"]:
        if set(k["r"]) & ids:
            assert set(k["r"]) <= ids, k  # a marker shared with another source must not move
            k["lon"] = moved(k["lon"])
            m += 1
    print("on the site", len(ids), "markers", m)
    path.write_text(json.dumps(pts, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    path = ROOT / "site" / "data" / "context.json"
    ctx = json.loads(path.read_text(encoding="utf-8"))
    print("site lines", fix_lines(ctx["lines"]))
    path.write_text(json.dumps(ctx, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Shallow places the depth model does not show — for the navigator's depth and shallow-water warnings.

The model (a 25–50 m grid through the chart soundings) smooths a single rock or a small shoal between its cells:
the owner's check of 25.09.2026 found e.g. the rock of 1.2 m on the Northern Torpakova bank shown as 6.7 m, and a
1.6 m patch at the Sodomskie islands as 5.6 m (scripts/qa/depth_check.py, research/depth_check.md). The navigator
therefore takes the SMALLER of the model and these points:
  chart  — soundings of the ГУНиО charts over a danger (in brackets / a dotted circle: danger_least_depth), and
           chart soundings the model shows ≥ 0.7 m deeper than printed (research/soundings.geojson, our OCR). A depth in
           brackets is printed beside its rock, 70–150 m from it on the ground: the point stands on the rock
           (research/rock_marks.json, every pair looked at; until 26.12.2026 the warning was at the figure);
  seen   — soundings the reading of the charts took for errors or missed, found real by eye (SEEN and «seen» of
           research/rock_marks.json: thirty rocks of the Volkhov mouth, «1₁ м» beside the mark);
  garmin — soundings of the free anglers' Garmin maps (site/data/depth_community.geojson, a hand digitisation of the
           same charts) ≥ 1.5 m shallower than the model, kept only when a chart sounding within 150 m confirms a
           shallow place there (≤ the Garmin depth + 1 m) or it is a danger the OCR missed next to charted rocks —
           not on a Garmin isobath line and not «0» (the Garmin errors found by eye: isobath labels read as soundings);
           where the model says under 8 m, a Garmin shoal is kept unless a chart sounding within 15 m says ≥ 1,5 m deeper.
Only places to 5 m: deeper ones are no danger to a boat (the warnings go to 5 m at most).

Writes site/data/depth_dangers.json: {"v":1, "points": [[lat, lon, depth_m, src], ...], "rocks": [[lat, lon], ...]} (src: c
chart, g garmin; rocks — marked on the charts without a depth: told as rocks, no depth made up).

    python scripts/build_depth_dangers.py
"""
import json
import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "qa"))
from depth_check import Grid  # noqa: E402  (the app's own lookup)

ROOT = Path(__file__).resolve().parents[1]
LETTERS = {(60.077604, 31.171484)}  # «П» (sand) grown together with an isobath, read as 11 → 1,1 m
LOW = 1.8  # over it now about 0,7 m (the level is 1,1 m under the zero of the charts)
MAX_DEPTH = 5.0
# Rejected by the automatic checks as unlike their neighbours — which is what a rock is; read by eye on 26.12.2026.
SEEN = [(60.68908, 32.86650, 1.8), (60.40760, 32.68240, 0.8), (60.23935, 32.62300, 0.5), (60.34005, 31.68734, 4.6), (60.31090, 31.73475, 1.0),
        (59.97386, 31.10560, 0.6), (59.96133, 31.10314, 1.2), (60.11240, 32.32815, 3.9), (60.16251, 32.45290, 3.6), (60.54470, 32.59203, 4.8),
        (60.44378, 32.12662, 4.8), (60.44346, 32.60031, 4.8)]


def dist_m(a_lat, a_lon, b_lat, b_lon):
    k = math.cos(math.radians(a_lat)) * 111320
    return math.hypot((b_lon - a_lon) * k, (b_lat - a_lat) * 110540)


class Cells:
    """A coarse spatial index: 0.002° cells (~220 × 110 m)."""

    def __init__(self, pts):
        self.cells = {}
        for p in pts:
            self.cells.setdefault((round(p[0] / 0.002), round(p[1] / 0.002)), []).append(p)

    def near(self, lat, lon, r):
        ci, cj = round(lat / 0.002), round(lon / 0.002)
        span = int(r / 110) + 1
        for di in range(-span, span + 1):
            for dj in range(-span, span + 1):
                for p in self.cells.get((ci + di, cj + dj), ()):
                    if dist_m(lat, lon, p[0], p[1]) <= r:
                        yield p


def main():
    grid = Grid()
    snd = json.loads((ROOT / "research" / "soundings.geojson").read_text(encoding="utf-8"))["features"]
    looked = json.loads((ROOT / "research" / "rock_marks.json").read_text(encoding="utf-8"))
    marks = {(round(m["lat"], 5), round(m["lon"], 5)): m for m in looked["marks"]}
    seen = SEEN + [tuple(p) for p in looked["seen"]]
    chart_pts, out, why = [], [], {"danger": 0, "smoothed": 0, "seen": len(seen), "garmin_confirmed": 0, "garmin_near_danger": 0}
    for lat, lon, d in seen:
        chart_pts.append((lat, lon, d, True)); out.append([lat, lon, d, "c"])
    for f in snd:
        lon, lat = f["geometry"]["coordinates"][:2]
        p = f["properties"]
        d = p.get("depth_m")  # danger_least_depth is only a mark «this one is over a danger» (true), not a figure:
        # read as one it made 635 rocks of 1,0 m, 373 of them in deep water — false «Мель!» (26.12.2026)
        if d is None:
            continue
        over = bool(p.get("danger_least_depth"))
        mark = marks.get((round(lat, 5), round(lon, 5))) if over else None
        if mark:
            d = mark["depth_m"]
            if d is None:
                continue  # «грПр(2)» is a light, not a depth
        chart_pts.append((lat, lon, float(d), over))
        if d > MAX_DEPTH or (not over and (not p.get("used_in_model") or "isobath" in (p.get("qc") or []) or (lat, lon) in LETTERS)):
            continue  # doubtful readings stay out unless they mark a danger; «18» read again as 1,8 m is none (27.12.2026)
        m = grid.depth(lat, lon)
        if over:
            for la, lo in (mark or {}).get("rocks") or [(lat, lon)]:
                out.append([round(la, 6), round(lo, 6), round(float(d), 1), "c"])
            why["danger"] += 1
        elif m is not None and m - d >= (0.4 if d <= LOW else 0.7):  # under 0,7 m of water at the winter level: half a metre matters
            out.append([round(lat, 6), round(lon, 6), round(float(d), 1), "c"]); why["smoothed"] += 1
    cells = Cells(chart_pts)

    gj = json.loads((ROOT / "site" / "data" / "depth_community.geojson").read_text(encoding="utf-8"))["features"]
    lines = []
    for f in gj:
        if f["geometry"]["type"] == "LineString":
            for lon, lat in f["geometry"]["coordinates"]:
                lines.append((lat, lon, 0, False))
    line_cells = Cells(lines)
    for f in gj:
        if f["geometry"]["type"] != "MultiPoint":
            continue
        d = f["properties"].get("depth_m")
        if d is None or d <= 0.05 or d > 3:
            continue
        for lon, lat in f["geometry"]["coordinates"]:
            m = grid.depth(lat, lon)
            # Water that hardly floats a boat by Garmin and none of a shoal by the model: told from a metre of difference on
            # (27.12.2026: 16 such places at the source of the Neva were passed over in silence).
            low = d <= LOW and m is not None and 1.3 < m < 8 and d != int(d)
            if m is None or m - d < (1.0 if low else 1.5):
                continue
            if not low and any(True for _ in line_cells.near(lat, lon, 20)):
                continue  # on an isobath: a label read as a sounding (they are whole metres)
            near = list(cells.near(lat, lon, 150))
            if any(q[2] <= d + 1 for q in near):
                out.append([round(lat, 6), round(lon, 6), round(float(d), 1), "g"]); why["garmin_confirmed"] += 1
            elif any(q[3] for q in cells.near(lat, lon, 400)):
                out.append([round(lat, 6), round(lon, 6), round(float(d), 1), "g"]); why["garmin_near_danger"] += 1
            elif m < 8 and not any(q[2] >= d + 1.5 for q in cells.near(lat, lon, 15)):
                # Checked by eye on the charts (25.09.2026): where the model says under 8 m, such a Garmin sounding was a
                # real small shoal every time (a closed 1.8 m contour at Железница, 1.6 m at the Содомские islands, a
                # 0.4 m band at Кобона); in deeper water it was a Garmin error (an isobath label read as «1»).
                out.append([round(lat, 6), round(lon, 6), round(float(d), 1), "g"]); why["garmin_shallow_area"] = why.get("garmin_shallow_area", 0) + 1
    # The rocks the first search passed over (27.12.2026: it knew two marks of three).
    bare = [list(p) for p in looked["bare"]]
    for lat, lon, d, _ in looked.get("found", []):
        if d is not None and d <= MAX_DEPTH:
            out.append([lat, lon, d, "c"]); why["found"] = why.get("found", 0) + 1
        elif d is None:  # all of them stand in 1,6 m by the model and over: in less the water itself is told as shallow
            bare.append([lat, lon])
    # One point per 30 m: the shallowest.
    out.sort(key=lambda p: p[2])
    kept, keep_cells = [], Cells([])
    for p in out:
        if any(True for _ in keep_cells.near(p[0], p[1], 30)):
            continue
        kept.append(p)
        keep_cells.cells.setdefault((round(p[0] / 0.002), round(p[1] / 0.002)), []).append((p[0], p[1]))
    kept.sort(key=lambda p: (p[0], p[1]))
    shoal = Cells([(p[0], p[1], p[2], True) for p in kept if p[2] <= 1.2])  # told at any level; a rock of (3,8) m beside it says nothing of this one
    rocks = [p for p in bare if not any(True for _ in shoal.near(p[0], p[1], 40))]
    doc = {"v": 1, "about": "Мелкие места, которые модель глубин сглаживает: отметки карт ГУНиО над опасностями, сглаженные "
                            "моделью отметки и подтверждённые картой отметки любительских карт Garmin. Глубина — от нуля карт.",
           "counts": why, "points": kept, "rocks": rocks}
    (ROOT / "site" / "data" / "depth_dangers.json").write_text(json.dumps(doc, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps({**why, "kept": len(kept), "rocks": len(rocks)}, ensure_ascii=False))


if __name__ == "__main__":
    main()

"""J-58: golmok/props_pure.py - where poles, street lights, drains and manholes stand (WP-25 pure rules).

Synthetic alleys (open, walled, a wall right at a pole spot, a crossing) and the real zone file
(unreal/Golmok/Config/Golmok/zone_alley_yeonnam.json, read only - its centrelines, crossing and the interior
candidate's footprint): gap bounds, alternating sides, crossing and wall clearance, headings toward the road,
determinism. Standard library + golmok._pure / street_pure only.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ZONE_JSON = ROOT / "unreal" / "Golmok" / "Config" / "Golmok" / "zone_alley_yeonnam.json"
sys.path.insert(0, str(ROOT / "unreal" / "Golmok" / "Content" / "Python"))
from golmok import _pure  # noqa: E402
from golmok import props_pure as pp  # noqa: E402
from golmok import street_pure as sp  # noqa: E402

LINE = [(0.0, 0.0), (140.0, 0.0)]


def _box(e0, n0, e1, n1):
    return [(e0, n0), (e1, n0), (e1, n1), (e0, n1)]


def _gaps(ps):
    return [round(b["s"] - a["s"], 3) for a, b in zip(ps, ps[1:], strict=False)]


def test_poles_alternate_at_even_gaps_and_face_the_road():
    ps = pp.poles(LINE, [])
    assert len(ps) == 4 and _gaps(ps) == [35.0, 35.0, 35.0]
    assert [p["side"] for p in ps] == ["left", "right", "left", "right"]
    assert [p["n"] for p in ps] == [3.25, -3.25, 3.25, -3.25]  # OPEN_HALF + POLE_SETBACK
    assert [p["heading"] for p in ps] == [180.0, 0.0, 180.0, 0.0]
    assert [p["lamp"] for p in ps] == [True, False, True, False]
    assert pp.lights(ps) == [
        {"kind": "light", "e": p["e"], "n": p["n"], "height_m": 5.0, "heading": 180.0} for p in ps[::2]
    ]
    assert ps == pp.poles(LINE, [])
    for length in (31.0, 69.0, 100.0, 169.2, 400.0):
        row = pp.poles([(0.0, 0.0), (length, 0.0)], [])
        assert all(pp.POLE_MIN - 0.01 <= g <= pp.POLE_MAX + 0.01 for g in _gaps(row)), (length, _gaps(row))


def test_walls_keep_their_clearance():
    assert pp.POLE_SETBACK + pp.WALL_CLEAR <= sp.WALL_BAND
    walls = [_box(-5, 2.6, 145, 10), _box(-5, -10, 145, -3.0)]
    ps = pp.poles(LINE, walls)
    assert [p["n"] for p in ps] == [2.35, -2.75, 2.35, -2.75]
    assert all(pp.wall_distance((p["e"], p["n"]), walls) >= pp.WALL_CLEAR - 1e-9 for p in ps)
    wide = pp.poles(LINE, [_box(-5, 6.0, 145, 10), _box(-5, -10, 145, -6.0)])  # sidewalks: beyond them
    assert [p["n"] for p in wide] == [5.75, -5.75, 5.75, -5.75]
    pier = walls + [_box(17.4, 1.9, 17.8, 2.6)]  # a gate pier right behind the first pole
    first = pp.poles(LINE, pier)[0]
    assert first["n"] == 1.65 and pp.wall_distance((first["e"], first["n"]), pier) >= pp.WALL_CLEAR - 1e-9


def test_a_crossing_slides_the_row_and_keeps_drains_off():
    crossing = [(52.5, 0.0)]  # right at the second pole of the plain row
    ps = pp.poles(LINE, [], crossing)
    assert _gaps(ps) == [35.0, 35.0, 35.0]
    assert all(math.dist((p["e"], p["n"]), crossing[0]) >= pp.CROSSING_CLEAR for p in ps)
    ds = pp.drains(LINE, [], crossing)
    assert [d["s"] for d in ds] == [15.0, 75.0, 105.0, 135.0] and [d["side"] for d in ds] == [
        "left",
        "left",
        "right",
        "left",
    ]
    assert all(abs(d["n"]) == 2.7 and d["heading"] == 90.0 for d in ds)
    ring = next(f for f in sp.street(LINE, []) if f["properties"]["role"] == "carriageway")["geometry"][
        "coordinates"
    ][0]
    assert all(sp.inside((d["e"], d["n"]), ring) for d in ds)
    ms = pp.manholes([LINE], crossing)
    assert [(m["e"], m["n"]) for m in ms] == [(52.5, 0.0), (120.0, 0.0)]  # 60 m is within 8 m of the crossing


def test_the_real_zone():
    zone = json.loads(ZONE_JSON.read_text(encoding="utf-8"))
    origin = zone["golmok"]["basemap"]["origin"]
    feat = next(f for f in zone["features"] if f["properties"]["role"] == "interior")
    interior = [_pure.latlon_to_enu_m(origin, lat, lon) for lon, lat in feat["geometry"]["coordinates"][0]]
    props = pp.zone_props(zone, [interior])
    assert props == pp.zone_props(zone, [interior])
    by = {k: [p for p in props["poles"] if p["line"] == k] for k in ("cross", "main")}
    assert len(by["main"]) == 5 and len(by["cross"]) == 3
    for row in by.values():
        assert all(pp.POLE_MIN - 1.0 <= g <= pp.POLE_MAX + 1.0 for g in _gaps(row)), _gaps(row)
        assert [p["side"] for p in row] == ["left", "right", "left", "right", "left"][: len(row)]
    crossing = tuple(zone["golmok"]["enu"]["crossing"])
    for p in props["poles"] + props["drains"]:
        assert math.dist((p["e"], p["n"]), crossing) >= pp.CROSSING_CLEAR, p
        assert pp.wall_distance((p["e"], p["n"]), [interior]) >= pp.WALL_CLEAR - 1e-9, p
    assert len(props["lights"]) == 5 and len(props["manholes"]) >= 2
    assert props["manholes"][0]["e"] == crossing[0] and props["manholes"][0]["n"] == crossing[1]

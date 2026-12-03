"""J-57: golmok/street_pure.py - the street ground of the WP-22 alley zone, first cut (WP-23 pure rules).

Synthetic alleys (walls on both sides, an open side, a narrow neck, a street wide enough for sidewalks) and
the real zone file (unreal/Golmok/Config/Golmok/zone_alley_yeonnam.json, read only - its centrelines and the
interior candidate's footprint): edges stay the wall band off every wall, the sidewalk rule, kerb mesh in
metres, and `validate`. Standard library + golmok._pure only.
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
from golmok import street_pure as sp  # noqa: E402


def _box(e0, n0, e1, n1):
    return [(e0, n0), (e1, n0), (e1, n1), (e0, n1)]


LINE = [(0.0, 0.0), (40.0, 0.0)]


def _carriageway(feats):
    return next(f for f in feats if f["properties"]["role"] == "carriageway")


def test_edges_keep_the_wall_band_and_an_open_side():
    walls = [_box(-5, 3.0, 45, 10), _box(-5, -10, 45, -4.0)]
    st = sp.stations(LINE, walls)
    assert len(st) == 41 and st[0]["s"] == 0.0 and st[-1]["s"] == 40.0
    for x in st:
        assert math.isclose(x["left"], 2.5) and math.isclose(x["right"], 3.5), x
        assert x["sidewalk_left"] == 0.0 and not x["narrow"]
    open_south = sp.stations(LINE, walls[:1])
    assert all(math.isclose(x["right"], sp.OPEN_HALF) and x["wall_right"] is None for x in open_south)
    far_north = sp.stations(LINE, [_box(-5, 10.0, 45, 20)])  # 12.5 m free, but one side open: no sidewalk
    assert all(x["sidewalk_left"] == 0.0 and math.isclose(x["left"], 9.5) for x in far_north)
    feats = sp.street(LINE, walls, "a")
    assert [f["properties"]["role"] for f in feats] == ["carriageway"]
    ring = _carriageway(feats)["geometry"]["coordinates"][0]
    assert max(p[1] for p in ring) == 2.5 and min(p[1] for p in ring) == -3.5 and ring[0] == ring[-1]
    assert sp.validate({"features": feats}, walls) == []


def test_a_corner_between_stations_does_not_pull_the_edge_into_a_wall():
    walls = [_box(10.4, 1.0, 10.8, 10)]  # a 0.4 m pier between the stations at 10 and 11 m
    st = sp.stations(LINE, walls)
    assert all(x["left"] <= 0.5 + 1e-9 for x in st if 9.0 <= x["s"] <= 12.0)
    assert sp.validate({"features": sp.street(LINE, walls)}, walls) == []


def test_the_sidewalk_rule_and_the_kerb_mesh():
    walls = [_box(-5, 6.0, 45, 10), _box(-5, -10, 45, -6.0)]
    st = sp.stations(LINE, walls)
    assert all(x["sidewalk_left"] == sp.SIDEWALK_WIDTH and math.isclose(x["left"], 4.0) for x in st)
    feats = sp.street(LINE, walls, "wide")
    roles = sorted(f["properties"]["role"] for f in feats)
    assert roles == ["carriageway", "kerb", "kerb", "sidewalk", "sidewalk"]
    kerb = next(f for f in feats if f["properties"]["role"] == "kerb" and f["properties"]["side"] == "left")
    m = kerb["properties"]["mesh"]
    assert len(m["positions"]) == 3 * 41 and len(m["triangles"]) == 4 * 40
    assert m["uvs"][3] == [1.0, 0.0] and m["uvs"][-1] == [40.0, sp.KERB_HEIGHT + sp.KERB_WIDTH]
    assert {p[2] for p in m["positions"]} == {0.0, sp.KERB_HEIGHT}
    top = m["positions"][2]
    assert math.isclose(top[1], 4.0 + sp.KERB_WIDTH)  # the top runs away from the road
    a, b, c = (m["positions"][i] for i in m["triangles"][2])
    assert (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0]) > 0  # the top faces up
    assert sp.validate({"features": feats}, walls) == []
    no_kerb = [f for f in feats if f["properties"]["role"] != "kerb"]
    assert sp.validate({"features": no_kerb}, walls) == ["kerbs 0 != sidewalks 2"]


def test_a_narrow_neck_is_flagged_and_bad_shapes_are_caught():
    walls = [_box(15, 1.5, 25, 10), _box(15, -10, 25, -1.5)]
    st = sp.stations(LINE, walls)
    assert {x["s"] for x in st if x["narrow"]} == set(float(k) for k in range(13, 28))
    feats = sp.street(LINE, walls, "neck")
    assert _carriageway(feats)["properties"]["narrow_stations"] == 15
    assert sp.validate({"features": feats}, walls) == []
    into = [
        {
            "type": "Feature",
            "properties": {"role": "carriageway"},
            "geometry": {"type": "Polygon", "coordinates": [[[0, -1], [40, -1], [40, 5], [0, 5], [0, -1]]]},
        }
    ]
    assert sp.validate({"features": into}, walls) == ["0 carriageway: an edge crosses a footprint"]
    bow = [
        {
            "type": "Feature",
            "properties": {"role": "carriageway"},
            "geometry": {"type": "Polygon", "coordinates": [[[0, -1], [4, 1], [4, -1], [0, 1], [0, -1]]]},
        }
    ]
    assert sp.validate({"features": bow}, []) == ["0 carriageway: ring crosses itself (segments 0, 2)"]


def test_the_real_zone():
    zone = json.loads(ZONE_JSON.read_text(encoding="utf-8"))
    origin = zone["golmok"]["basemap"]["origin"]
    lonlat = next(f for f in zone["features"] if f["properties"]["role"] == "interior")["geometry"][
        "coordinates"
    ][0]
    interior = [_pure.latlon_to_enu_m(origin, lat, lon) for lon, lat in lonlat]
    fc = sp.zone_streets(zone, [interior])
    names = [f["properties"]["name"] for f in fc["features"]]
    assert names == ["cross", "main"] and fc["golmok"]["rules"]["wall_band_m"] == sp.WALL_BAND
    assert sp.validate(fc, [interior]) == []
    main = next(f for f in fc["features"] if f["properties"]["name"] == "main")
    ring = main["geometry"]["coordinates"][0]
    assert sp.inside(zone["golmok"]["start"]["enu"], ring)  # the spawn point is on the paved ground
    assert not any(sp.inside(p, ring) for p in interior)
    boundary = zone["golmok"]["enu"]["boundary"]
    assert all(sp.inside(p, boundary) for f in fc["features"] for p in f["geometry"]["coordinates"][0][:-1])
    st = sp.stations(zone["golmok"]["enu"]["centreline_main"], [interior])
    wall = [x for x in st if x["wall_right"] is not None]
    assert 8 <= len(wall) <= 14 and all(x["right"] <= x["wall_right"] - sp.WALL_BAND + 1e-9 for x in wall)
    assert main["properties"]["stations"] == len(st)

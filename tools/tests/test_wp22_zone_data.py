"""WP-22 zone data stays self-consistent (docs/plan/WP-22-zone-selection.md).

Config/Golmok/zone_alley_yeonnam.json is a GeoJSON FeatureCollection (WGS84, lon/lat) with the same geometry
in basemap ENU metres under `golmok`; Config/Golmok/Viewpoints/L_Basemap_Yeonnam.json holds its ten
viewpoints in the `golmok.viewpoints` save format. Standard library + `golmok._pure` only.
"""

from __future__ import annotations

import importlib.util
import json
import math
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
CONFIG = REPO / "unreal" / "Golmok" / "Config" / "Golmok"
ZONE_JSON = CONFIG / "zone_alley_yeonnam.json"
VIEWPOINTS_JSON = CONFIG / "Viewpoints" / "L_Basemap_Yeonnam.json"
PURE = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok" / "_pure.py"


@pytest.fixture(scope="module")
def pure():
    spec = importlib.util.spec_from_file_location("golmok_pure_wp22", PURE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def zone():
    return json.loads(ZONE_JSON.read_text(encoding="utf-8"))


def _features(zone):
    return {f["id"]: f for f in zone["features"]}


def _inside(pt, ring):
    x, y = pt
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False):
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            inside = not inside
    return inside


def _length(line):
    return sum(math.dist(a, b) for a, b in zip(line, line[1:], strict=False))


def test_geojson_shape(zone):
    assert zone["type"] == "FeatureCollection"
    feats = _features(zone)
    assert set(feats) == {"boundary", "centreline_main", "centreline_cross", "crossing", "start", "interior"}
    assert feats["boundary"]["geometry"]["type"] == "Polygon"
    ring = feats["boundary"]["geometry"]["coordinates"][0]
    assert ring[0] == ring[-1]
    for f in feats.values():
        g = f["geometry"]
        pts = [g["coordinates"]] if g["type"] == "Point" else g["coordinates"]
        if g["type"] == "Polygon":
            pts = pts[0]
        for lon, lat in pts:  # RFC 7946 order: lon, lat — inside the Yeonnam basemap
            assert 126.91 < lon < 126.94 and 37.55 < lat < 37.57


def test_wgs84_matches_enu(zone, pure):
    g = zone["golmok"]
    origin = g["basemap"]["origin"]
    feats = _features(zone)
    pairs = [
        (feats["boundary"]["geometry"]["coordinates"][0], g["enu"]["boundary"]),
        (feats["centreline_main"]["geometry"]["coordinates"], g["enu"]["centreline_main"]),
        (feats["centreline_cross"]["geometry"]["coordinates"], g["enu"]["centreline_cross"]),
    ]
    for lonlat, enu in pairs:
        assert len(lonlat) == len(enu)
        for (lon, lat), (e, n) in zip(lonlat, enu, strict=True):
            ee, nn = pure.latlon_to_enu_m(origin, lat, lon)
            assert math.hypot(ee - e, nn - n) < 0.05


def test_zone_size_and_start(zone, pure):
    g = zone["golmok"]
    total = _length(g["enu"]["centreline_main"]) + _length(g["enu"]["centreline_cross"])
    assert 200.0 <= total <= 300.0  # D-031 ①: 200~300 m
    start = g["start"]
    assert start["clearance_m"] >= 4.0
    assert _inside(start["enu"], g["enu"]["boundary"])
    e, n = pure.latlon_to_enu_m(g["basemap"]["origin"], start["lat"], start["lon"])
    assert math.hypot(e - start["enu"][0], n - start["enu"][1]) < 0.05
    assert _features(zone)["start"]["geometry"]["coordinates"] == [start["lon"], start["lat"]]


def test_interior_is_a_fronting_shop(zone):
    g = zone["golmok"]
    ids = {b["id"] for b in g["fronting_buildings"]}
    assert len(ids) == len(g["fronting_buildings"])
    interior = g["interior"]
    assert interior["id"] in ids
    assert _features(zone)["interior"]["properties"]["building_id"] == interior["id"]
    assert "근린생활" in interior["usage"]
    assert interior["footprint_area_m2"] >= 40.0


def test_viewpoints_match_zone(zone, pure):
    vps = zone["golmok"]["viewpoints"]
    assert [v["kind"] for v in vps].count("far") == 3
    assert [v["kind"] for v in vps].count("mid") == 4
    assert [v["kind"] for v in vps].count("near") == 3
    stored = json.loads(VIEWPOINTS_JSON.read_text(encoding="utf-8"))
    assert set(stored) == {v["name"] for v in vps}
    for v in vps:
        assert stored[v["name"]] == {"location": v["location_cm"], "rotation": v["rotation"]}
        e, n = v["enu"]
        assert v["location_cm"][:2] == pytest.approx([100 * e, -100 * n], abs=1.0)  # enu is rounded to 1 cm
        assert v["rotation"][2] == pytest.approx((v["heading_deg"] - 90.0 + 180.0) % 360.0 - 180.0, abs=0.1)
        if v["kind"] == "near":
            assert v["height_above_ground_m"] <= 1.5
    far_start = next(v for v in vps if v["name"] == "wp22_far_start")
    s = zone["golmok"]["start"]
    x, y, yaw = pure.spawn_level_cm(
        zone["golmok"]["basemap"]["origin"],
        (s["lat"], s["lon"], s["heading_deg"]),
        [[[-1000.0, -1000.0, -100.0], [1000.0, 1000.0, 100.0]]],
    )
    assert far_start["location_cm"][:2] == pytest.approx([x, y], abs=1.0)
    assert far_start["rotation"][2] == pytest.approx(yaw, abs=0.1)

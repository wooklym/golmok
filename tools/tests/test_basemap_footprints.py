"""J-59: python -m golmok_tools.basemap.footprints - building footprints of a zone from the build output.

Buildings are written here with the tile builder's own buildings_mesh and write_glb (a box, an L, a courtyard
with a hole, one id split over two tiles, one id in two separate parts); their roofs must give back each
footprint (same area, exterior counter-clockwise, holes clockwise), the attributes and the tiles. The command
writes <zone>_footprints.json next to the zone file (rc 1 with missing ids, rc 2 with one line on a folder it
cannot read). The committed footprints of the WP-22 zone (zone_alley_yeonnam_footprints.json, made from the
Yeonnam build) must match the zone file's fronting buildings (ids, area, centroid) - standard library only.
J-59b (R327): the command's whole output is pinned on shapes with centimetre-and-finer coordinates (rings to
1 cm, areas to 0.01 m2, a building over two tiles, two parts, a hole, base_z/top_z, the origin), the three
inputs that ended in a traceback are one line with rc 2, and the tests that need the basemap extra skip
without it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ROOT / "unreal" / "Golmok" / "Config" / "Golmok"
ZONE = CONFIG / "zone_alley_yeonnam.json"
FOOTPRINTS = CONFIG / "zone_alley_yeonnam_footprints.json"


def _signed(ring):
    return sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False)) / 2


def _centroid(ring):
    a = _signed(ring)
    cx = sum((x1 + x2) * (x1 * y2 - x2 * y1) for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False))
    cy = sum((y1 + y2) * (x1 * y2 - x2 * y1) for (x1, y1), (x2, y2) in zip(ring, ring[1:], strict=False))
    return cx / (6 * a), cy / (6 * a)


def _build(tmp_path, tiles):
    """tiles: {(ix, iy): [(id, shapely polygon, usage, floors, height)]} -> a build folder."""
    from golmok_tools.basemap.buildings import Building, buildings_mesh, usage_category
    from golmok_tools.basemap.gltf import write_glb

    (tmp_path / "tiles").mkdir(parents=True)
    rows = []
    for (ix, iy), items in tiles.items():
        bs = [Building(id=i, footprint=p, height=h, floors=f, usage=u, category=usage_category(u), top_z=h)
              for i, p, u, f, h in items]  # fmt: skip
        write_glb(tmp_path / f"tiles/b_{ix}_{iy}.glb", [buildings_mesh(bs, name=f"buildings_{ix}_{iy}")])
        rows.append({"id": f"{ix}_{iy}", "buildings": f"tiles/b_{ix}_{iy}.glb"})
    origin = {"lat": 37.562, "lon": 126.925, "height_ellipsoidal": 12.5}
    (tmp_path / "manifest.json").write_text(json.dumps({"origin": origin, "tiles": rows}), encoding="utf-8")
    return tmp_path


def _shapes():
    pytest.importorskip("shapefile")
    pytest.importorskip("mapbox_earcut")
    shapely = pytest.importorskip("shapely.geometry")
    P = shapely.Polygon
    return {
        "box": P([(0, 0), (10, 0), (10, 8), (0, 8)]),
        "ell": P([(20, 0), (32, 0), (32, 4), (24, 4), (24, 12), (20, 12)]),
        "court": P([(40, 0), (60, 0), (60, 20), (40, 20)], [[(45, 5), (45, 15), (55, 15), (55, 5)]]),
        "west": P([(0, 30), (10, 30), (10, 40), (0, 40)]),
        "east": P([(10, 30), (20, 30), (20, 40), (10, 40)]),
        "far": P([(70, 30), (75, 30), (75, 35), (70, 35)]),
    }


def test_the_roofs_give_back_each_footprint(tmp_path):
    s = _shapes()  # J-59b: skip before the import when the basemap extra is missing
    from golmok_tools.basemap import footprints as fp

    folder = _build(tmp_path, {
        (0, 0): [("A", s["box"], "단독주택", 2, 6.4), ("B", s["ell"], "제2종근린생활시설", 3, 9.1),
                 ("C", s["court"], "공동주택", 5, 15.0), ("D", s["west"], "단독주택", 1, 3.2),
                 ("E", s["west"].buffer(0), "단독주택", 1, 3.2)],
        (1, 0): [("D", s["east"], "단독주택", 1, 3.2), ("E", s["far"], "단독주택", 1, 3.2)],
    })  # fmt: skip
    found = fp.footprints(folder, ["A", "B", "C", "D", "E", "nope"])
    assert sorted(found) == ["A", "B", "C", "D", "E"]
    for i, want in (("A", s["box"]), ("B", s["ell"]), ("C", s["court"]), ("D", s["west"].union(s["east"]))):
        (p,) = found[i]["polygons"]
        assert p.symmetric_difference(want).area < 1e-4 and abs(p.area - want.area) < 1e-4, i
        assert _signed(list(p.exterior.coords)) > 0 and all(
            _signed(list(h.coords)) < 0 for h in p.interiors
        ), i
    assert len(found["C"]["polygons"][0].interiors) == 1 and found["C"]["polygons"][0].area == pytest.approx(
        300.0
    )
    assert sorted(found["D"]["tiles"]) == ["0_0", "1_0"] and found["D"]["polygons"][0].area == pytest.approx(
        200.0
    )
    assert sorted(round(p.area, 6) for p in found["E"]["polygons"]) == [25.0, 100.0]  # two separate parts
    assert found["B"]["feature"]["usage"] == "제2종근린생활시설" and found["B"]["feature"]["floors"] == 3


def test_the_command_writes_the_json_next_to_the_zone(tmp_path, capsys):
    s = _shapes()
    from golmok_tools.basemap import footprints as fp

    folder = _build(
        tmp_path / "build",
        {
            (0, 0): [
                ("A", s["box"], "단독주택", 2, 6.4),
                ("B", s["ell"], "제2종근린생활시설", 3, 9.1),
                ("C", s["court"], "공동주택", 5, 15.0),
            ]
        },
    )
    zone = tmp_path / "zone_x.json"
    zone.write_text(json.dumps({"golmok": {"zone": "x", "attribution": ["a"], "fronting_buildings": [
        {"id": "B"}, {"id": "Q"}, {"id": "A"}, {"id": "C"}]}}), encoding="utf-8")  # fmt: skip
    assert fp.main([str(folder), str(zone)]) == 1
    out = tmp_path / "zone_x_footprints.json"
    assert capsys.readouterr().out == f"3 buildings, 1 missing -> {out}\nmissing Q\n"
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["format"] == "golmok-zone-footprints/1" and doc["zone"] == "x" and doc["missing"] == ["Q"]
    assert [b["id"] for b in doc["buildings"]] == ["B", "A", "C"] and doc["attribution"] == ["a"]
    court = doc["buildings"][2]
    assert court["area_m2"] == 300.0 and len(court["polygons"][0]["holes"]) == 1  # the courtyard stays a hole
    assert _signed(court["polygons"][0]["holes"][0]) == -100.0
    a = doc["buildings"][1]
    assert a["tiles"] == ["0_0"] and a["area_m2"] == 80.0 and a["floors"] == 2 and a["usage"] == "단독주택"
    ring = a["polygons"][0]["exterior"]
    assert (
        ring[0] == ring[-1] and len(ring) == 5 and _signed(ring) == 80.0 and a["polygons"][0]["holes"] == []
    )
    assert fp.main([str(folder), str(zone), "--out", str(tmp_path / "o.json")]) == 1
    assert (tmp_path / "o.json").exists()
    capsys.readouterr()
    (folder / "tiles" / "b_0_0.glb").write_bytes(b"glTF\x02\x00")
    assert fp.main([str(folder), str(zone)]) == 2
    assert capsys.readouterr().err.strip().endswith("b_0_0.glb: not a readable building GLB (error)")
    assert fp.main([str(tmp_path / "nowhere"), str(zone)]) == 2
    assert capsys.readouterr().err.strip().endswith("manifest.json: cannot read (FileNotFoundError)")


def test_the_zone_footprints_match_the_zone_file():
    zone = json.loads(ZONE.read_text(encoding="utf-8"))["golmok"]
    doc = json.loads(FOOTPRINTS.read_text(encoding="utf-8"))
    assert (
        doc["format"] == "golmok-zone-footprints/1" and doc["zone"] == zone["zone"] and doc["missing"] == []
    )
    fronting = {b["id"]: b for b in zone["fronting_buildings"]}
    assert [b["id"] for b in doc["buildings"]] == list(fronting) and len(fronting) == 39
    for b in doc["buildings"]:
        ref = fronting[b["id"]]
        ring = b["polygons"][0]["exterior"]
        assert ring[0] == ring[-1] and _signed(ring) > 0 and len(b["polygons"]) == 1, b["id"]
        assert abs(b["area_m2"] - ref["area_m2"]) <= 0.2 and abs(_signed(ring) - b["area_m2"]) <= 0.1, b[
            "id"
        ]  # rings rounded to 1 cm
        cx, cy = _centroid(ring)
        assert abs(cx - ref["centroid_enu"][0]) <= 0.15 and abs(cy - ref["centroid_enu"][1]) <= 0.15, b["id"]
        assert b["usage"] == ref["usage"] and b["floors"] == ref["floors"], b["id"]
        assert 0.3 <= b["top_z"] - b["base_z"] - b["height"] <= 1.5, b["id"]  # J-59b: wall base sunk 0.3 m
    assert doc["origin"] == {"lat": 37.562, "lon": 126.925, "height_ellipsoidal": 12.577021336660614}  # J-59b
    assert doc["frame"].startswith("ENU m (x east, y north, z up) about `origin`")
    interior = next(b for b in doc["buildings"] if b["id"] == zone["interior"]["id"])
    assert abs(interior["area_m2"] - zone["interior"]["footprint_area_m2"]) <= 0.1


def _canon(ring):
    """A closed ring from its smallest point, so the start GEOS picks does not matter."""
    body = [tuple(p) for p in ring[:-1]]
    k = body.index(min(body))
    body = body[k:] + body[:k]
    return [list(p) for p in body + body[:1]]


def test_the_whole_output_is_pinned(tmp_path, capsys):
    # J-59b (R327): coordinates off the metre grid, a building over two tiles (D), one in two parts (E) and a
    # courtyard (C); every ring to 1 cm, every area to 0.01 m2, base_z/top_z, the origin and the frame text
    s = _shapes()
    from shapely.geometry import Polygon as P

    from golmok_tools.basemap import footprints as fp

    a = P([(0.123, 0.456), (10.789, 0.456), (10.789, 8.321), (0.123, 8.321)])
    c = P(
        [(40.25, 0.75), (60.125, 0.75), (60.125, 20.5), (40.25, 20.5)],
        [[(45.5, 5.5), (45.5, 15.5), (55.5, 15.5), (55.5, 5.5)]],
    )
    west, east = (
        P([(0.5, 30.25), (10.25, 30.25), (10.25, 40.75), (0.5, 40.75)]),
        P([(10.25, 30.25), (20.875, 30.25), (20.875, 40.75), (10.25, 40.75)]),
    )
    part = P([(80.333, 30.333), (84.667, 30.333), (84.667, 34.667), (80.333, 34.667)])
    bent = P([(30.5, 50.5), (35.5, 50.8), (40.5, 50.5), (40.5, 55.5), (30.5, 55.5)])  # a 0.3 m kink kept
    # tile 1_0 first in the manifest: "tiles" are sorted, not in found order
    folder = _build(tmp_path / "build", {
        (1, 0): [("D", east, "단독주택", 1, 3.2),
                 ("E", part, "제1종근린생활시설", 1, 4.0)],
        (0, 0): [("A", a, "단독주택", 2, 6.4), ("C", c, "공동주택", 5, 15.0), ("D", west, "단독주택", 1, 3.2),
                 ("E", s["far"], "제1종근린생활시설", 1, 4.0), ("F", bent, "단독주택", 1, 3.0)],
    })  # fmt: skip
    zone = tmp_path / "zone_y.json"
    zone.write_text(
        json.dumps({"golmok": {"zone": "y", "fronting_buildings": [{"id": i} for i in "ACDEF"]}}),
        encoding="utf-8",
    )
    assert fp.main([str(folder), str(zone)]) == 0
    capsys.readouterr()
    text = (tmp_path / "zone_y_footprints.json").read_text(encoding="utf-8")
    assert "단독주택" in text and "\\u" not in text  # not ASCII-escaped
    doc = json.loads(text)
    assert doc["origin"] == {"lat": 37.562, "lon": 126.925, "height_ellipsoidal": 12.5}
    assert doc["frame"] == fp.FRAME and doc["missing"] == [] and doc["attribution"] == []
    got = {b["id"]: b for b in doc["buildings"]}
    assert [b["id"] for b in doc["buildings"]] == ["A", "C", "D", "E", "F"]
    assert [_canon(p["exterior"]) for p in got["F"]["polygons"]] == [
        [[30.5, 50.5], [35.5, 50.8], [40.5, 50.5], [40.5, 55.5], [30.5, 55.5], [30.5, 50.5]]]  # fmt: skip
    assert {k: v for k, v in got["A"].items() if k != "polygons"} == {
        "id": "A", "tiles": ["0_0"], "height": 6.4, "floors": 2, "usage": "단독주택", "category": 1,
        "estimated": False, "area_m2": 83.87, "base_z": 0.0, "top_z": 6.4}  # fmt: skip
    assert [_canon(p["exterior"]) for p in got["A"]["polygons"]] == [
        [[0.12, 0.46], [10.79, 0.46], [10.79, 8.32], [0.12, 8.32], [0.12, 0.46]]]  # fmt: skip
    (court,) = got["C"]["polygons"]
    assert got["C"]["area_m2"] == 292.43 and _canon(court["exterior"])[:2] == [[40.25, 0.75], [60.12, 0.75]]
    assert [_canon(h) for h in court["holes"]] == [
        [[45.5, 5.5], [45.5, 15.5], [55.5, 15.5], [55.5, 5.5], [45.5, 5.5]]
    ]
    assert (
        got["D"]["tiles"] == ["0_0", "1_0"]
        and got["D"]["area_m2"] == 213.99
        and len(got["D"]["polygons"]) == 1
    )
    assert (
        got["E"]["tiles"] == ["0_0", "1_0"]
        and len(got["E"]["polygons"]) == 2
        and got["E"]["area_m2"] == 43.84
    )
    assert (got["E"]["base_z"], got["E"]["top_z"], got["D"]["top_z"]) == (0.0, 4.0, 3.2)


def test_one_line_and_rc_2_for_the_inputs_that_were_tracebacks(tmp_path, capsys):
    # J-59b (R327): --out into a missing folder, an id that is not a string, `tiles` that is not a list
    s = _shapes()
    from golmok_tools.basemap import footprints as fp

    folder = _build(tmp_path / "build", {(0, 0): [("A", s["box"], "단독주택", 2, 6.4)]})
    zone = tmp_path / "zone_z.json"
    zone.write_text(json.dumps({"golmok": {"fronting_buildings": [{"id": "A"}]}}), encoding="utf-8")
    out = tmp_path / "no" / "such" / "f.json"
    assert fp.main([str(folder), str(zone), "--out", str(out)]) == 2
    assert capsys.readouterr().err == f"footprints: {out}: cannot write (FileNotFoundError)\n"
    zone.write_text(json.dumps({"golmok": {"fronting_buildings": [{"id": ["A"]}]}}), encoding="utf-8")
    assert fp.main([str(folder), str(zone)]) == 2
    assert capsys.readouterr().err == f"footprints: {zone}: cannot read the fronting buildings (TypeError)\n"
    zone.write_text(json.dumps({"golmok": {"fronting_buildings": [{"id": "A"}]}}), encoding="utf-8")
    m = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    (folder / "manifest.json").write_text(
        json.dumps({**m, "tiles": {"0_0": m["tiles"][0]}}), encoding="utf-8"
    )
    assert fp.main([str(folder), str(zone)]) == 2
    assert capsys.readouterr().err == f"footprints: {folder / 'manifest.json'}: cannot read (TypeError)\n"

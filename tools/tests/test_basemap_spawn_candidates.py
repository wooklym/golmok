"""golmok-basemap spawn-candidates (J-54, play plan P4): open ground spots for a PlayerStart.

A small area is built here with the tile builder's own GLB writer (gltf.write_glb): four 50 m
terrain tiles and box buildings. The candidates must stand off every footprint by the clearance,
lie on a terrain tile, come nearest the given point first and keep the spacing between them;
lat,lon go back to the same east,north through the tile builder's frame (pyproj); a missing tile is
no ground, and the clearance is in metres whatever the cell. J-55: each spot faces down its longest
clear sight line (a street between two blocks, closed at one end), and the printed --spawn line carries
that heading. J-54b (R321): `clear` is the exact top-view distance to the building triangles (an acute
corner, buildings past the terrain tiles), the round trip is checked with rtol=0, near points have
east != north, the spacing and clearance bounds are inclusive, a candidate can come from any tile, and a
broken build folder is one line with rc 2.
"""

from __future__ import annotations

import json
import math

import numpy as np
import pytest

pytest.importorskip("pyproj")
pytest.importorskip("scipy")

from golmok_tools.basemap import spawn  # noqa: E402
from golmok_tools.basemap.build import main  # noqa: E402
from golmok_tools.basemap.geo import EnuFrame  # noqa: E402
from golmok_tools.basemap.gltf import MeshData, write_glb  # noqa: E402

ORIGIN = {"lat": 37.562, "lon": 126.925, "height_ellipsoidal": 12.577}
BOX_FACES = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4)]
BOX_FACES += [(1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]


def box_mesh(e0, n0, e1, n1, h=10.0) -> MeshData:
    """A closed box building from (e0, n0) to (e1, n1), 0 to h m (12 triangles)."""
    corners = ((e0, n0), (e1, n0), (e1, n1), (e0, n1))
    v = np.array([[e, n, z] for z in (0.0, h) for e, n in corners])
    return MeshData(positions=v, indices=np.array(BOX_FACES, dtype=np.uint32).ravel())


def prism_mesh(points, h=10.0) -> MeshData:
    """A building whose top view is the convex polygon `points` (counter-clockwise), 0 to h m."""
    k = len(points)
    v = np.array([[e, n, z] for z in (0.0, h) for e, n in points])
    faces = [(0, i + 1, i) for i in range(1, k - 1)] + [(k, k + i, k + i + 1) for i in range(1, k - 1)]
    faces += [(i, (i + 1) % k, k + (i + 1) % k) for i in range(k)]
    faces += [(i, k + (i + 1) % k, k + i) for i in range(k)]
    return MeshData(positions=v, indices=np.array(faces, dtype=np.uint32).ravel())


def seg_dist(p, a, b):
    """Exact distance from p to the segment ab (the test's own geometry)."""
    d = (b[0] - a[0], b[1] - a[1])
    L2 = d[0] ** 2 + d[1] ** 2
    u = max(0.0, min(1.0, ((p[0] - a[0]) * d[0] + (p[1] - a[1]) * d[1]) / L2))
    return math.hypot(a[0] + u * d[0] - p[0], a[1] + u * d[1] - p[1])


def area(tmp_path, buildings, cells=((0, 0), (1, 0), (0, 1), (1, 1)), size=50.0, extra=()):
    """Terrain tiles of `size` m around the origin (four of 50 m: -50..50 m); buildings: (tile, (e0, n0, e1,
    n1)) boxes or (tile, MeshData); extra: (ix, iy, [MeshData]) building-only tiles with no terrain."""
    (tmp_path / "tiles").mkdir(parents=True)
    tiles = []
    for k, (ix, iy) in enumerate(cells):
        e0, n0 = -size + size * ix, -size + size * iy
        bbox = [[e0, n0, 0.0], [e0 + size, n0 + size, 1.0]]
        row = {"id": f"{ix}_{iy}", "terrain": f"tiles/t_{ix}_{iy}.glb", "terrain_bbox_enu": bbox}
        mine = [b if isinstance(b, MeshData) else box_mesh(*b) for t, b in buildings if t == k]
        if mine:
            write_glb(tmp_path / f"tiles/b_{ix}_{iy}.glb", mine)
            row["buildings"] = f"tiles/b_{ix}_{iy}.glb"
        tiles.append(row)
    for ix, iy, meshes in extra:
        write_glb(tmp_path / f"tiles/b_{ix}_{iy}.glb", meshes)
        tiles.append({"id": f"{ix}_{iy}", "buildings": f"tiles/b_{ix}_{iy}.glb"})
    manifest = {"origin": ORIGIN, "tiles": tiles}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    return tmp_path


def lat_lon(frame, east, north):
    from pyproj import CRS, Transformer

    geo = Transformer.from_crs(CRS.from_epsg(4979), CRS.from_epsg(4978), always_xy=True)
    lon, lat, _ = geo.transform(*frame.enu_to_ecef([east, north, 0.0]), direction="INVERSE")
    return lat, lon


def test_glb_triangles_are_the_written_enu_triangles(tmp_path):
    write_glb(tmp_path / "b.glb", [box_mesh(1.0, 2.0, 4.0, 6.0, 7.0)])
    tris = spawn.glb_triangles(tmp_path / "b.glb")
    assert tris.shape == (12, 3, 3)
    assert np.allclose(tris.reshape(-1, 3).min(axis=0), [1.0, 2.0, 0.0])
    assert np.allclose(tris.reshape(-1, 3).max(axis=0), [4.0, 6.0, 7.0])  # north again, not -north


def test_candidates_keep_off_buildings_and_rank_by_distance(tmp_path):
    boxes = [(-30.0, -30.0, -5.0, -5.0), (5.0, 5.0, 30.0, 30.0)]
    folder = area(tmp_path, [(0, boxes[0]), (3, boxes[1])])
    found = spawn.candidates(folder, near_en=(0.0, 0.0), count=4, clearance=4.0, cell=1.0, spacing=10.0)
    assert len(found) == 4
    for c in found:
        e, n = c["east"], c["north"]
        assert -50.0 <= e <= 50.0 and -50.0 <= n <= 50.0
        gap = min(np.hypot(max(b[0] - e, 0, e - b[2]), max(b[1] - n, 0, n - b[3])) for b in boxes)
        assert abs(c["clear"] - gap) < 1e-9 and c["clear"] >= 4.0, c  # J-54b: the true distance
    d = [np.hypot(c["east"], c["north"]) for c in found]
    assert d == sorted(d)
    for a in found:
        for b in found:
            assert a is b or np.hypot(a["east"] - b["east"], a["north"] - b["north"]) >= 10.0
    assert np.hypot(found[0]["east"], found[0]["north"]) < 1.0  # the origin itself is open


def test_candidates_stay_on_the_terrain_tiles_and_measure_in_metres(tmp_path):
    # three tiles (no north-east one): the grid spans the four, the missing quarter is no ground
    folder = area(tmp_path, [(0, (-30.0, -30.0, -5.0, -5.0))], cells=((0, 0), (1, 0), (0, 1)))
    c = spawn.candidates(folder, near_en=(25.0, 25.0), count=1, clearance=4.0)[0]
    assert not (c["east"] > 0.0 and c["north"] > 0.0), c
    for c in spawn.candidates(folder, near_en=(-17.5, -17.5), count=3, clearance=6.0, cell=2.0, spacing=5.0):
        e, n = c["east"], c["north"]
        gap = np.hypot(max(-30.0 - e, 0, e + 5.0), max(-30.0 - n, 0, n + 5.0))
        assert c["clear"] >= 6.0 and abs(c["clear"] - gap) < 1e-9, c  # metres, not cells (cell 2 m)


def test_the_near_point_and_lat_lon_round_trip(tmp_path):
    folder = area(tmp_path, [(0, (-30.0, -30.0, -5.0, -5.0))])
    frame = EnuFrame(lon=ORIGIN["lon"], lat=ORIGIN["lat"], height=ORIGIN["height_ellipsoidal"])
    lat, lon = lat_lon(frame, -27.5, -12.5)  # J-54b: east != north
    near = spawn.near_point(folder, f"{lat},{lon}")
    assert np.allclose(near, (-27.5, -12.5), rtol=0, atol=1e-6)  # inside the building, near its west side
    c = spawn.candidates(folder, near_en=near, count=1, clearance=3.0)[0]
    assert (c["east"], c["north"]) == (-33.5, -12.5) and c["clear"] == 3.5, c  # west of it, not south
    assert np.allclose(lat_lon(frame, c["east"], c["north"]), (c["lat"], c["lon"]), rtol=0, atol=1e-9)
    back = spawn.near_point(folder, f"{c['lat']},{c['lon']}")
    assert back == pytest.approx((-33.5, -12.5), rel=0, abs=1e-6)


def test_no_open_spot_and_bad_input(tmp_path):
    whole = [(k, (-50.0 + 50.0 * (k % 2), -50.0 + 50.0 * (k // 2))) for k in range(4)]
    folder = area(tmp_path, [(k, (e, n, e + 50.0, n + 50.0)) for k, (e, n) in whole])  # all built
    assert spawn.candidates(folder, count=3, clearance=0.0) == []
    with pytest.raises(ValueError, match=r"^count must be >= 1, clearance and spacing >= 0, cell > 0$"):
        spawn.candidates(folder, count=0)
    for text in ("37.5", "91,126", "37.5,nan"):
        with pytest.raises(ValueError, match=r"^--near must be LAT,LON in decimal degrees \(got '"):
            spawn.near_point(folder, text)
    # J-54b (R321): a broken build folder is one ValueError line, never a traceback
    (folder / "tiles" / "b_0_0.glb").write_bytes(b"glTF\x02\x00\x00\x00")
    with pytest.raises(ValueError, match=r"b_0_0\.glb: not a readable GLB \(error\)$"):
        spawn.candidates(folder)
    (folder / "tiles" / "b_0_0.glb").unlink()
    with pytest.raises(ValueError, match=r"b_0_0\.glb: not a readable GLB \(FileNotFoundError\)$"):
        spawn.candidates(folder)
    (folder / "manifest.json").write_text(json.dumps({"tiles": []}), encoding="utf-8")
    with pytest.raises(ValueError, match=r"manifest\.json: no origin lat, lon, height_ellipsoidal$"):
        spawn.near_point(folder, "37.5,126.9")
    with pytest.raises(ValueError, match=r"manifest\.json: cannot read \(FileNotFoundError\)$"):
        spawn.candidates(folder / "nowhere")


def test_the_command_line(tmp_path, capsys):
    folder = area(tmp_path / "my area", [(0, (-30.0, -30.0, -5.0, -5.0))])  # J-54b: a space in the path
    assert main(["spawn-candidates", str(folder), "--count", "2", "--clearance", "4"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3 and lines[0].startswith("1 37.56") and " clear " in lines[0]
    words = lines[0].split()
    assert words[-5] == "heading" and words[-3] == "view" and words[-1] == "m"  # J-55
    assert all(len(x.split(".")[1]) == 7 for x in words[1].split(","))  # J-54b: 7 decimals, about 1 cm
    first = f"{words[1]},{words[-4]}"
    assert lines[2] == f"next: ./tools/ue/import-basemap.sh '{folder}' --spawn {first}"  # J-54b: quoted
    assert main(["spawn-candidates", str(folder), "--near", "37.6,126.9", "--count", "1"]) == 0
    warn = capsys.readouterr().err.strip()
    assert warn.startswith("golmok-basemap spawn-candidates: warning: --near is off the terrain tiles (east ")
    (folder / "tiles" / "b_0_0.glb").write_bytes(b"x")
    assert main(["spawn-candidates", str(folder)]) == 2
    assert capsys.readouterr().err.strip().endswith("b_0_0.glb: not a readable GLB (error)")
    folder = area(tmp_path / "plain", [(0, (-30.0, -30.0, -5.0, -5.0))])
    assert main(["spawn-candidates", str(folder), "--near", "x"]) == 2
    err = "golmok-basemap spawn-candidates: --near must be LAT,LON in decimal degrees (got 'x')"
    assert capsys.readouterr().err.strip() == err
    assert main(["spawn-candidates", str(folder), "--clearance", "200"]) == 1
    assert capsys.readouterr().out == "no open spot with that clearance on the terrain tiles\n"


def test_a_spot_faces_down_the_open_street(tmp_path):
    # J-55: an east-west street 8 m wide between two blocks, closed 30 m east of the origin; the spot at the
    # origin faces west (heading 270), where the street runs open to the edge of the tiles (50 m)
    blocks = [(0, (-50.0, -40.0, 0.0, -4.0)), (1, (0.0, -40.0, 50.0, -4.0)), (2, (-50.0, 4.0, 0.0, 40.0))]
    blocks += [(3, (0.0, 4.0, 50.0, 40.0)), (1, (30.0, -4.0, 40.0, 0.0)), (3, (30.0, 0.0, 40.0, 4.0))]
    folder = area(tmp_path, blocks)
    c = spawn.candidates(folder, near_en=(0.0, 0.0), count=1, clearance=3.0)[0]
    assert abs(c["north"]) < 1.0 and abs(c["east"]) < 1.0, c
    assert c["heading"] == 270.0 and 48.0 <= c["view"] <= 50.5, c
    east = spawn.candidates(folder, near_en=(20.0, 0.0), count=1, clearance=3.0)[0]  # nearer the closed end
    assert east["heading"] == 270.0 and east["view"] > 60.0, east  # still west: 70 m open against 10 m east
    short = spawn.candidates(folder, near_en=(0.0, 0.0), count=1, clearance=3.0, reach=20.0)[0]
    # both ends past the reach: the east side (the smaller heading) first
    assert short["heading"] < 180.0 and short["view"] == 20.0, short


def test_the_true_clearance_by_an_acute_corner_and_past_the_tiles(tmp_path):
    # J-54b (R321): a wedge whose acute tip points at open ground - the raster distance (cell centres) is
    # larger than the true one there; and a building on a tile with no terrain, east of the area
    wedge = [(-20.0, 1.0), (-2.0, 9.0), (-20.0, 17.0)]
    tip_west = prism_mesh(wedge)
    past = box_mesh(51.0, -20.0, 60.0, 20.0)
    folder = area(tmp_path, [(2, tip_west)], extra=[(2, 1, [past])])
    found = spawn.candidates(folder, near_en=(2.5, 9.5), count=40, clearance=4.0, spacing=0.0)
    assert len(found) == 40
    for c in found:
        p = (c["east"], c["north"])
        true = min(seg_dist(p, wedge[i], wedge[(i + 1) % 3]) for i in range(3))
        true = min(true, seg_dist(p, (51.0, -20.0), (51.0, 20.0)), seg_dist(p, (51.0, -20.0), (60.0, -20.0)))
        assert abs(c["clear"] - true) < 1e-9 and c["clear"] >= 4.0, c
    assert min(c["clear"] for c in found) < 4.5  # the shortlist reaches the bound
    edge = spawn.candidates(folder, near_en=(49.5, 0.5), count=1, clearance=4.0)[0]
    assert edge["east"] <= 47.0 and abs(edge["clear"] - (51.0 - edge["east"])) < 1e-9, edge  # the past box


def test_bounds_are_inclusive_and_any_tile_counts(tmp_path):
    folder = area(tmp_path, [(0, (-30.0, -30.0, -5.0, -5.0))])
    # a cell centre exactly `clearance` from the box (-4.5 - -5.0 is not it; -1.5 is 3.5 m east of -5)
    c = spawn.candidates(folder, near_en=(-1.5, -20.5), count=1, clearance=3.5)[0]
    assert (c["east"], c["north"], c["clear"]) == (-1.5, -20.5, 3.5), c
    two = spawn.candidates(folder, near_en=(20.5, 30.5), count=2, clearance=1.0, spacing=10.0)
    assert (two[0]["east"], two[0]["north"]) == (20.5, 30.5), two
    assert math.hypot(two[1]["east"] - 20.5, two[1]["north"] - 30.5) == 10.0, two  # exactly the spacing
    # 100 m tiles, only the second one north-east of the first: the spot comes from the second
    folder2 = area(tmp_path / "big", [], cells=((0, 0), (1, 1)), size=100.0)
    c = spawn.candidates(folder2, near_en=(60.5, 70.5), count=1, clearance=0.0)[0]
    assert (c["east"], c["north"]) == (60.5, 70.5), c

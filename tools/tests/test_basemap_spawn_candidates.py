"""golmok-basemap spawn-candidates (J-54, play plan P4): open ground spots for a PlayerStart.

A small area is built here with the tile builder's own GLB writer (gltf.write_glb): four 50 m
terrain tiles and box buildings. The candidates must stand off every footprint by the clearance,
lie on a terrain tile, come nearest the given point first and keep the spacing between them;
lat,lon go back to the same east,north through the tile builder's frame (pyproj); a missing tile is
no ground, and the clearance is in metres whatever the cell. J-55: each spot faces down its longest
clear sight line (a street between two blocks, closed at one end), and the printed --spawn line carries
that heading.
"""

from __future__ import annotations

import json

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


def area(tmp_path, buildings, cells=((0, 0), (1, 0), (0, 1), (1, 1))):
    """Terrain tiles of 50 m around the origin (four: -50..50 m); buildings: (tile, (e0, n0, e1, n1))."""
    (tmp_path / "tiles").mkdir()
    tiles = []
    for k, (ix, iy) in enumerate(cells):
        e0, n0 = -50.0 + 50.0 * ix, -50.0 + 50.0 * iy
        bbox = [[e0, n0, 0.0], [e0 + 50.0, n0 + 50.0, 1.0]]
        row = {"id": f"{ix}_{iy}", "terrain": f"tiles/t_{ix}_{iy}.glb", "terrain_bbox_enu": bbox}
        mine = [box_mesh(*b) for t, b in buildings if t == k]
        if mine:
            write_glb(tmp_path / f"tiles/b_{ix}_{iy}.glb", mine)
            row["buildings"] = f"tiles/b_{ix}_{iy}.glb"
        tiles.append(row)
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
        assert gap >= 4.0 - 0.75 and c["clear"] >= 4.0, c  # cell centres: half a cell's diagonal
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
        assert c["clear"] >= 6.0 and abs(c["clear"] - gap) <= 2.0, c  # metres, not cells (cell 2 m)


def test_the_near_point_and_lat_lon_round_trip(tmp_path):
    folder = area(tmp_path, [(0, (-30.0, -30.0, -5.0, -5.0))])
    frame = EnuFrame(lon=ORIGIN["lon"], lat=ORIGIN["lat"], height=ORIGIN["height_ellipsoidal"])
    lat, lon = lat_lon(frame, -17.5, -17.5)
    near = spawn.near_point(folder, f"{lat},{lon}")
    assert np.allclose(near, (-17.5, -17.5), atol=1e-6)  # inside the building
    c = spawn.candidates(folder, near_en=near, count=1, clearance=3.0)[0]
    edges = (c["east"] + 30.0, c["east"] + 5.0, c["north"] + 30.0, c["north"] + 5.0)
    assert min(abs(x) for x in edges) >= 2.5
    assert np.hypot(c["east"] + 17.5, c["north"] + 17.5) < 17.0  # by the building, not at the origin
    assert np.allclose(lat_lon(frame, c["east"], c["north"]), (c["lat"], c["lon"]), atol=1e-9)


def test_no_open_spot_and_bad_input(tmp_path):
    whole = [(k, (-50.0 + 50.0 * (k % 2), -50.0 + 50.0 * (k // 2))) for k in range(4)]
    folder = area(tmp_path, [(k, (e, n, e + 50.0, n + 50.0)) for k, (e, n) in whole])  # all built
    assert spawn.candidates(folder, count=3, clearance=0.0) == []
    with pytest.raises(ValueError, match=r"^count must be >= 1, clearance and spacing >= 0, cell > 0$"):
        spawn.candidates(folder, count=0)
    for text in ("37.5", "91,126", "37.5,nan"):
        with pytest.raises(ValueError, match=r"^--near must be LAT,LON in decimal degrees \(got '"):
            spawn.near_point(folder, text)


def test_the_command_line(tmp_path, capsys):
    folder = area(tmp_path, [(0, (-30.0, -30.0, -5.0, -5.0))])
    assert main(["spawn-candidates", str(folder), "--count", "2", "--clearance", "4"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 3 and lines[0].startswith("1 37.56") and " clear " in lines[0]
    words = lines[0].split()
    assert words[-5] == "heading" and words[-3] == "view" and words[-1] == "m"  # J-55
    first = f"{words[1]},{words[-4]}"
    assert lines[2] == f"next: ./tools/ue/import-basemap.sh {folder} --spawn {first}"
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

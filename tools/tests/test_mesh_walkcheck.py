"""golmok-mesh walkcheck (J-41): synthetic streets and the player's limits (screening, not a verdict).

Streets are 10 x 4 m ribbons along +x (zone-local m, Z-up, outward winding) with the footprint equal to the
street, so the footprint edge is not a hole; the start is (1, 2, 0) unless a test says otherwise. The
synthetic scan zone (tools/scripts/make_synthetic_zone.py) is the end-to-end case: chunked glTF Y-up
collision, blockers.json, manifest v2 spawn.
"""

from __future__ import annotations

import json
import re
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("scipy")
pytest.importorskip("trimesh")
pytest.importorskip("fast_simplification")

from mesh_util import box  # noqa: E402

from golmok_tools.mesh import blockers as bl  # noqa: E402
from golmok_tools.mesh import walkcheck as wc  # noqa: E402
from golmok_tools.mesh.cli import main  # noqa: E402

REPO = Path(__file__).resolve().parents[2]
CHAR_CPP = REPO / "unreal" / "Golmok" / "Source" / "Golmok" / "Player" / "GolmokCharacter.cpp"
sys.path.insert(0, str(REPO / "tools" / "scripts"))
import make_synthetic_zone as msz  # noqa: E402

STREET = [np.array([[0, 0], [10, 0], [10, 4], [0, 4], [0, 0]], float)]
START = (1.0, 2.0, 0.0)
SYNTH_LINES = [
    "walkcheck: screening only, not a walkability verdict (G2 stays a PIE walk)",
    "limits: radius_m 0.42 half_height_m 0.92 step_m 0.25 walkable_deg 45",
    "input: chunks files 2 blocker_planes 1 triangles 144",
    "grid: spacing_m 0.10 cells 54891 inside 54400",
    "start: spawn -8.000 3.000 -0.159",
    "reachable_m2 425.64",
    "components 4 (>= 1.0 m2)",
    "  component 425.64 m2 bbox -15.00,0.00..15.00,15.00 spawn",
    "  component 6.00 m2 bbox 10.00,2.00..13.00,4.00",
    "  component 1.60 m2 bbox 1.00,7.00..9.00,7.20",
    "  component 1.20 m2 bbox -11.00,5.00..-5.00,5.20",
    "hole_cells 4568 clusters 1 inner 0",
    "  hole 4568 bbox -15.50,-0.50..15.50,15.50 edge",
    "snag_cells 0 clusters 0",
    "steep_cells 0 clusters 0",
    "low_clearance_cells 120 clusters 1",
    "  low_clearance 120 bbox -11.00,5.00..-5.00,5.20",
]


def ribbon(pts, y0=0.0, y1=4.0):
    """Polyline (x, z) extruded along y: up-facing where x grows, a vertical face where x repeats."""
    v, f = [], []
    for (xa, za), (xb, zb) in zip(pts[:-1], pts[1:], strict=True):
        k = len(v)
        v += [(xa, y0, za), (xb, y0, zb), (xb, y1, zb), (xa, y1, za)]
        f += [(k, k + 1, k + 2), (k, k + 2, k + 3)]
    return np.array(v, float), np.array(f)


def rect(x0, y0, x1, y1, z=0.0):
    return ribbon([(x0, z), (x1, z)], y0, y1)


def join(*parts):
    vs, fs, off = [], [], 0
    for v, f, *_ in parts:
        vs.append(v)
        fs.append(f + off)
        off += len(v)
    return np.vstack(vs), np.vstack(fs)


def run(parts, rings=STREET, start=START, source="spawn"):
    v, f = join(*parts)
    return wc.check(v, f, rings, start, source)


def summary(rep):
    d = rep["defects"]
    return (
        rep["reachable_m2"],
        len(rep["components"]),
        d["hole"]["cells"],
        d["hole"]["inner_cells"],
        d["snag"]["cells"],
        d["steep"]["cells"],
        d["low_clearance"]["cells"],
    )


def test_limits_match_golmok_character_cpp():
    text = CHAR_CPP.read_text(encoding="utf-8")
    radius, half = re.search(r"InitCapsuleSize\(([0-9.]+)f, ([0-9.]+)f\);", text).groups()
    step = re.search(r"MaxStepHeight = ([0-9.]+)f;", text).group(1)
    angle = re.search(r"SetWalkableFloorAngle\(([0-9.]+)f\);", text).group(1)
    got = (float(radius) / 100, float(half) / 100, float(step) / 100, float(angle))
    assert got == (wc.RADIUS_M, wc.HALF_HEIGHT_M, wc.STEP_M, wc.WALKABLE_DEG)


def test_flat_street_is_all_reachable():
    rep = run([rect(0, 0, 10, 4)])
    assert summary(rep) == (40.0, 1, 0, 0, 0, 0, 0)
    assert rep["grid"] == {"spacing_m": 0.1, "cells": 4000, "inside": 4000, "triangles": 2}


def test_half_metre_hole_is_one_inner_cluster():
    parts = [rect(0, 0, 4, 4), rect(4.5, 0, 10, 4), rect(4, 0, 4.5, 1.5), rect(4, 2, 4.5, 4)]
    rep = run(parts)
    assert summary(rep) == (39.75, 1, 25, 25, 0, 0, 0)
    assert rep["defects"]["hole"]["clusters"] == [{"cells": 25, "bbox": [4.0, 1.5, 4.5, 2.0], "edge": False}]


@pytest.mark.parametrize("height", [0.2, 0.25])
def test_kerb_up_to_25_cm_is_stepped(height):
    rep = run([ribbon([(0, 0), (5, 0), (5, height), (10, height)])])
    assert summary(rep) == (40.0, 1, 0, 0, 0, 0, 0)


def test_kerb_30_cm_is_a_snag():
    rep = run([ribbon([(0, 0), (5, 0), (5, 0.3), (10, 0.3)])])
    assert summary(rep) == (18.4, 2, 0, 0, 40, 0, 0)
    assert rep["defects"]["snag"]["clusters"] == [{"cells": 40, "bbox": [5.0, 0.0, 5.1, 4.0]}]
    assert [c["area_m2"] for c in rep["components"]] == [20.0, 18.4]


def test_ramp_30_deg_is_walkable():
    rise = 2 * np.tan(np.radians(30))
    rep = run([ribbon([(0, 0), (4, 0), (6, rise), (10, rise)])])
    assert summary(rep) == (40.0, 1, 0, 0, 0, 0, 0)


def test_ramp_50_deg_is_steep():
    rise = np.tan(np.radians(50))
    rep = run([ribbon([(0, 0), (4, 0), (5, rise), (10, rise)])])
    assert summary(rep) == (15.2, 2, 0, 0, 0, 120, 0)
    assert rep["defects"]["steep"]["clusters"] == [{"cells": 120, "bbox": [4.0, 0.0, 4.3, 4.0]}]


def test_low_ceiling_slab():
    rep = run([rect(0, 0, 10, 4), box((5, 3, 1.6), (2, 2, 0.2))])
    assert summary(rep) == (33.38, 2, 0, 0, 0, 0, 58)
    assert rep["defects"]["low_clearance"]["clusters"] == [{"cells": 58, "bbox": [4.0, 2.0, 6.0, 4.0]}]


def test_blocker_plane_splits_the_street():
    plane = {"center_enu": [5, 2, 1.5], "normal_enu": [1, 0, 0], "size_m": [4, 3], "kind": "glass"}
    rep = run([rect(0, 0, 10, 4), bl.blockers_mesh({"planes": [plane]})])
    assert summary(rep) == (18.4, 2, 0, 0, 0, 0, 0)
    assert [(c["area_m2"], c["spawn"]) for c in rep["components"]] == [(18.4, True), (18.4, False)]


def test_fill_uses_four_neighbours():
    square = [np.array([[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]], float)]
    rep = run([rect(0, 0, 2, 2), rect(2, 2, 4, 4)], rings=square, start=(1.0, 1.0, 0.0))
    assert rep["reachable_m2"] == 4.0
    assert len(rep["components"]) == 2


def test_start_probe_spawn_vs_origin():
    parts = [rect(0, 0, 10, 4), box((1, 2, 0.95), (2, 2, 2.1))]
    assert run(parts, source="origin")["reachable_m2"] == 4.0
    with pytest.raises(
        wc.WalkcheckError, match=re.escape("no floor under the start point (1.000, 2.000, 0.000)")
    ):
        run(parts, source="spawn")
    rep = run(parts, start=(8.0, 2.0, 0.0))
    assert rep["start"] == {"xyz": [8.0, 2.0, 0.0], "source": "spawn"}


HOLE = [rect(0, 0, 4, 4), rect(4.5, 0, 10, 4), rect(4, 0, 4.5, 1.5), rect(4, 2, 4.5, 4)]
PLANE = {"center_enu": [5, 2, 1.5], "normal_enu": [1, 0, 0], "size_m": [4, 3], "kind": "glass"}


@pytest.mark.parametrize(
    ("parts", "rings", "start", "message"),
    [
        ([], STREET, START, "collision mesh has no triangles"),
        (
            [rect(0, 0, 10, 4)],
            [STREET[0] + [100, 0]],
            (101.0, 2.0, 0.0),
            "no up-facing collision surface inside the footprint",
        ),
        (HOLE, STREET, (4.25, 1.75, 0.0), "no floor under the start point (4.250, 1.750, 0.000)"),
        (
            [rect(0, 0, 10, 4), bl.blockers_mesh({"planes": [PLANE]})],
            STREET,
            (5.2, 2.0, 0.0),
            "start floor at z 0.000 is not standable (steep, low or within 0.42 m of a wall)",
        ),
        (
            [rect(0, 0, 10, 4)],
            STREET,
            (12.0, 2.0, 0.0),
            "start point (12.000, 2.000) is outside the footprint",
        ),
    ],
    ids=["empty", "footprint-off-mesh", "no-floor", "not-standable", "start-outside"],
)
def test_refusals(parts, rings, start, message):
    v, f = join(*parts) if parts else (np.zeros((0, 3)), np.zeros((0, 3), np.int64))
    with pytest.raises(wc.WalkcheckError) as e:
        wc.check(v, f, rings, start)
    assert str(e.value) == message


def test_grid_and_sample_caps(monkeypatch):
    v, f = join(rect(0, 0, 10, 4))
    with pytest.raises(wc.WalkcheckError) as e:
        wc.check(v, f, STREET, START, spacing=0.001)
    assert str(e.value) == "grid has 40000000 cells, over the cap 4000000: use a larger --spacing"
    monkeypatch.setattr(wc, "MAX_SAMPLES", 10)
    v, f = join(rect(0, 0, 10, 4), box((5, 2, 1), (1, 1, 2)))
    with pytest.raises(wc.WalkcheckError) as e:
        wc.check(v, f, STREET, START)
    assert str(e.value) == "9578 wall samples, over the cap 10: use a larger --spacing"


@pytest.fixture(scope="module")
def synth(tmp_path_factory):
    out = tmp_path_factory.mktemp("walkcheck_synth")
    assert msz.main(["--out", str(out), "--quiet"]) == 0
    return out / "zones" / "z_synthetic_scan_001" / "v1"


def test_synthetic_scan_zone_stdout(synth, capsys):
    t0 = time.perf_counter()
    assert main(["walkcheck", str(synth / "manifest.json")]) == 0
    assert time.perf_counter() - t0 < 10.0
    assert capsys.readouterr().out.splitlines() == SYNTH_LINES


def test_json_report_and_fail_on(synth, tmp_path, capsys):
    out = tmp_path / "walk.json"
    assert main(["walkcheck", str(synth / "manifest.json"), "--json", str(out)]) == 0
    rep = json.loads(out.read_text(encoding="utf-8"))
    assert rep["schema"] == "golmok-walkcheck/1" and rep["note"] == wc.NOTE
    assert rep["input"] == {"collision_files": 2, "collision_mode": "chunks", "blocker_planes": 1}
    assert rep["limits"] == {"radius_m": 0.42, "half_height_m": 0.92, "step_m": 0.25, "walkable_deg": 45.0,
                             "snag_max_m": 0.6}  # fmt: skip
    capsys.readouterr()
    assert main(["walkcheck", str(synth / "manifest.json"), "--fail-on", "snag,steep,inner_hole"]) == 0
    assert main(["walkcheck", str(synth / "manifest.json"), "--fail-on", "hole,low_clearance"]) == 1
    assert capsys.readouterr().out.splitlines()[-1] == "fail-on: hole,low_clearance"
    with pytest.raises(SystemExit) as e:
        main(["walkcheck", str(synth / "manifest.json"), "--fail-on", "holes"])
    assert e.value.code == 2


def test_single_collision_file_matches_chunks(synth, tmp_path, capsys):
    zone = tmp_path / "v1"
    shutil.copytree(synth, zone)
    d = json.loads((zone / "manifest.json").read_text(encoding="utf-8"))
    del d["layers"]["collision"]["chunks"]
    (zone / "manifest.json").write_text(json.dumps(d), encoding="utf-8")
    assert main(["walkcheck", str(zone / "manifest.json")]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[2] == "input: single files 1 blocker_planes 1 triangles 144"
    assert lines[:2] + lines[3:] == SYNTH_LINES[:2] + SYNTH_LINES[3:]
    del d["layers"]["collision"]["uri"]
    (zone / "manifest.json").write_text(json.dumps(d), encoding="utf-8")
    assert main(["walkcheck", str(zone / "manifest.json")]) == 0
    assert capsys.readouterr().out.splitlines() == lines


def test_file_refusals(synth, tmp_path, capsys):
    zone = tmp_path / "v1"
    shutil.copytree(synth, zone)
    (zone / "blockers.json").unlink()
    assert main(["walkcheck", str(zone / "manifest.json")]) == 2
    assert capsys.readouterr().out == "ERROR blockers file missing: blockers.json\n"
    (zone / "collision" / "c_e000_n000.glb").unlink()
    assert main(["walkcheck", str(zone / "manifest.json")]) == 2
    assert capsys.readouterr().out == "ERROR collision file missing: collision/c_e000_n000.glb\n"
    d = json.loads((zone / "manifest.json").read_text(encoding="utf-8"))
    del d["layers"]["collision"]
    (zone / "manifest.json").write_text(json.dumps(d), encoding="utf-8")
    assert main(["walkcheck", str(zone / "manifest.json")]) == 2
    assert capsys.readouterr().out == "ERROR manifest.json: no layers.collision\n"


def test_help_says_screening(capsys):
    with pytest.raises(SystemExit) as e:
        main(["walkcheck", "--help"])
    assert e.value.code == 0
    text = " ".join(capsys.readouterr().out.split())
    assert (
        "Screening, not a verdict: 2.5D grid, no capsule sweep, no perching or jitter; G2 stays a PIE walk."
        in text
    )


def test_origin_probe_takes_the_highest_floor():
    parts = [rect(0, 0, 10, 4), box((2, 2, 2.05), (4, 4, 0.1))]
    assert run(parts, source="origin")["reachable_m2"] == 16.0
    assert run(parts)["reachable_m2"] == 40.0


def test_footprint_ring_hole_is_outside():
    ring = [STREET[0], np.array([[4, 1], [6, 1], [6, 3], [4, 3], [4, 1]], float)]
    rep = run([rect(0, 0, 10, 4)], rings=ring)
    assert summary(rep) == (36.0, 1, 0, 0, 0, 0, 0)
    assert rep["grid"]["inside"] == 3600


def test_class_height_bands():
    rep = run([rect(0, 0, 5, 4), rect(5.3, 0, 10, 4, z=0.1)])
    assert summary(rep) == (20.0, 2, 120, 0, 0, 0, 0)
    rise = np.tan(np.radians(50))
    rep = run([ribbon([(0, 0), (4, 0), (5, -rise), (10, -rise)])])
    assert rep["defects"]["steep"]["clusters"] == [{"cells": 80, "bbox": [4.0, 0.0, 4.2, 4.0]}]
    rep = run([ribbon([(0, 0), (5, 0), (5, 0.5), (10, 0.5)]), box((7.5, 2, 1.6), (5, 4, 0.2))])
    assert summary(rep) == (18.4, 2, 0, 0, 0, 0, 0)


def test_floor_under_a_low_slab_is_not_standable():
    rep = run([rect(0, 0, 10, 4), box((7, 2, 0.15), (2, 4, 0.1))])
    assert rep["reachable_m2"] == 40.0


def test_exact_45_deg_ramp_is_walkable():
    assert summary(run([ribbon([(0, 0), (4, 0), (5, 1), (10, 1)])])) == (40.0, 1, 0, 0, 0, 0, 0)


def test_steep_band_upper_bound():
    top = 0.7 + np.tan(np.radians(60))
    rep = run([ribbon([(0, 0), (5, 0), (5, 0.7), (6, top), (10, top)])])
    assert summary(rep) == (18.4, 2, 0, 0, 0, 0, 0)


def test_two_sided_sheet_is_not_solid():
    rep = run([rect(0, 0, 10, 4), box((7, 2, 1.0), (2, 4, 0.0005))])
    assert summary(rep) == (22.4, 3, 0, 0, 0, 0, 40)


def test_outside_footprint_is_never_a_hole():
    ell = [np.array([[0, 0], [10, 0], [10, 2], [5, 2], [5, 4], [0, 4], [0, 0]], float)]
    rep = run([rect(0, 0, 10, 2), rect(0, 2, 5, 4)], rings=ell)
    assert summary(rep) == (30.0, 1, 0, 0, 0, 0, 0)


def test_low_clearance_needs_a_walkable_floor():
    rise = np.tan(np.radians(50))
    rep = run([ribbon([(0, 0), (4, 0), (5, rise), (10, rise)]), box((4.5, 2, 2.1), (1, 4, 0.2))])
    assert summary(rep) == (15.2, 3, 0, 0, 0, 40, 0)


# -- J-41b: stairs, narrow passages, wall bands, --spacing and the unit warning (R190) -----------------------


def stairs(tread, riser):
    """Flat to x = 3, then steps of the given tread and riser up to x = 7, then flat at the top to x = 10."""
    pts, x, z = [(0, 0), (3, 0)], 3.0, 0.0
    while x + tread <= 7 + 1e-9:
        z += riser
        pts += [(x, z), (x + tread, z)]
        x += tread
    return ribbon([*pts, (10, z)])


@pytest.mark.parametrize(
    ("tread", "riser"), [(0.28, 0.17), (0.3, 0.15), (0.45, 0.17), (0.35, 0.12), (0.25, 0.2), (0.28, 0.25)]
)
def test_stairs_with_risers_up_to_25_cm_are_climbed(tread, riser):
    assert summary(run([stairs(tread, riser)])) == (40.0, 1, 0, 0, 0, 0, 0)


@pytest.mark.parametrize(("tread", "riser"), [(0.28, 0.26), (0.3, 0.3)])
def test_stairs_with_a_riser_over_25_cm_are_not(tread, riser):
    assert summary(run([stairs(tread, riser)])) == (10.4, 2, 0, 0, 0, 0, 0)


SQUARE = [np.array([[0, 0], [10, 0], [10, 10], [0, 10], [0, 0]], float)]


def passage(width, centre, axis):
    """A 3 m high, 0.3 m thick wall across a 10 x 10 m square at x = 5 (axis 0) or y = 5 (axis 1), opened."""
    a, b = centre - width / 2, centre + width / 2
    if axis == 0:
        walls = [box((5, a / 2, 1.5), (0.3, a, 3)), box((5, (b + 10) / 2, 1.5), (0.3, 10 - b, 3))]
    else:
        walls = [box((a / 2, 5, 1.5), (a, 0.3, 3)), box(((b + 10) / 2, 5, 1.5), (10 - b, 0.3, 3))]
    v, f = join(rect(0, 0, 10, 10), *walls)
    rep = wc.check(v, f, SQUARE, (1.0, 1.0, 0.0))
    (bx,) = [c["bbox"] for c in rep["components"] if c["spawn"]]
    return bx[2] > 9 and bx[3] > 9


@pytest.mark.parametrize(("width", "opens"), [(0.8, 0), (0.9, 20)])
def test_passage_width_at_any_grid_alignment(width, opens):
    got = [passage(width, 5.0013 + k * 0.01, axis) for axis in (0, 1) for k in range(10)]
    assert sum(got) == opens


KERB_WALL = (19.2, 2, 0, 0, 0, 0, 0)
BAND_IDS = "wall-1.5 wall-0.24 beam-1.70 beam-1.75 beam-1.90 ceiling-1.75 kerb-0.27 offset-0.26 offset-0.30"
BAND_IDS = (BAND_IDS + " ledge-0.55 ledge-0.65 kerb-0.2-wall").split()


@pytest.mark.parametrize(
    ("parts", "want"),
    [
        ([rect(0, 0, 10, 4), box((5, 2, 0.75), (0.2, 4, 1.5))], (18.0, 2, 0, 0, 0, 0, 0)),
        ([rect(0, 0, 10, 4), box((5, 2, 0.12), (0.2, 4, 0.24))], (40.0, 1, 0, 0, 0, 0, 0)),
        ([rect(0, 0, 10, 4), box((5, 2, 1.8), (0.2, 4, 0.2))], (18.0, 2, 0, 0, 0, 0, 40)),
        ([rect(0, 0, 10, 4), box((5, 2, 1.85), (0.2, 4, 0.2))], (18.0, 2, 0, 0, 0, 0, 40)),
        ([rect(0, 0, 10, 4), box((5, 2, 2.0), (0.2, 4, 0.2))], (40.0, 1, 0, 0, 0, 0, 0)),
        ([rect(0, 0, 10, 4), box((7, 2, 1.85), (2, 4, 0.2))], (22.4, 3, 0, 0, 0, 0, 40)),
        ([ribbon([(0, 0), (5, 0), (5, 0.27), (10, 0.27)])], (18.4, 2, 0, 0, 40, 0, 0)),
        ([rect(0, 0, 5, 4), rect(5, 0, 10, 4, z=0.26)], (20.0, 2, 0, 0, 200, 0, 0)),
        ([rect(0, 0, 5, 4), rect(5, 0, 10, 4, z=0.3)], (20.0, 2, 0, 0, 200, 0, 0)),
        ([ribbon([(0, 0), (5, 0), (5, 0.55), (10, 0.55)])], (18.4, 2, 0, 0, 40, 0, 0)),
        ([ribbon([(0, 0), (5, 0), (5, 0.65), (10, 0.65)])], (18.4, 2, 0, 0, 0, 0, 0)),
        ([ribbon([(0, 0), (5, 0), (5, 0.2), (10, 0.2)]), box((5.3, 2, 0.75), (0.2, 4, 1.5))], KERB_WALL),
    ],
    ids=BAND_IDS,
)
def test_walls_beams_kerbs_and_ledges(parts, want):
    assert summary(run(parts)) == want


@pytest.mark.parametrize("spacing", ["0", "-0.1", "nan", "inf", "x"])
def test_spacing_must_be_finite_and_positive(spacing, tmp_path, capsys):
    with pytest.raises(SystemExit) as e:
        main(["walkcheck", str(tmp_path / "manifest.json"), "--spacing", spacing])
    assert e.value.code == 2
    assert f"--spacing must be a finite number of metres above 0, not {spacing!r}" in capsys.readouterr().err


def test_centimetre_mesh_warning():
    v, f = join(rect(0, 0, 10, 4))
    assert wc.check(v, f, STREET, START)["warnings"] == []
    rep = wc.check(v * 100, f, STREET, START)
    msg = "collision mesh XY bbox diagonal 1077.0 m is over 10x the footprint's 10.8 m"
    assert rep["warnings"] == [msg + " (units? a centimetre mesh reads as all reachable)"]
    assert wc.format_report(rep)[3] == "warning: " + rep["warnings"][0]
    assert wc.check(v * 10, f, STREET, START)["warnings"] == []


def test_fail_on_a_single_cell(synth, monkeypatch, capsys):
    real = wc.check

    def one_steep(*a, **k):
        rep = real(*a, **k)
        rep["defects"]["steep"]["cells"] = 1
        return rep

    monkeypatch.setattr(wc, "check", one_steep)
    assert main(["walkcheck", str(synth / "manifest.json"), "--fail-on", "steep"]) == 1
    assert capsys.readouterr().out.splitlines()[-1] == "fail-on: steep"


# -- J-41c: thin low walls on a kerb edge, the feet search radius, passages at --spacing 0.05 (R205) --------


@pytest.mark.parametrize(("edge", "want"), [(4.975, [20.0, 19.6]), (5.0, [20.0, 19.6]), (5.03, [20.0, 20.0])])
def test_thin_wall_on_a_kerb_edge_splits_the_street(edge, want):
    """A 0.04 m wall on the edge of a 0.2 m kerb, 0.4 m high from the low side, so 0.4 m to climb from there.
    Its samples lie in the low cell, in both cells or in the kerb cell (edge 4.975, 5.0, 5.03); the cells that
    hold them join neither side, so the kerb side keeps 20 m2."""
    parts = [ribbon([(0, 0), (edge, 0), (edge, 0.2), (10, 0.2)]), box((edge, 2, 0.2), (0.04, 4, 0.4))]
    rep = run(parts)
    assert summary(rep) == (want[1], 2, 0, 0, 0, 0, 0)
    assert [c["area_m2"] for c in rep["components"]] == want


@pytest.mark.parametrize(
    ("height", "want"), [(0.44, (40.0, 1, 0, 0, 0, 0, 0)), (0.46, (19.6, 2, 0, 0, 0, 0, 0))]
)
def test_low_wall_on_the_kerb_top_counts_from_the_kerb(height, want):
    """The same thin wall 0.3 m past the kerb edge: 0.24 m (passable) or 0.26 m above the kerb top."""
    parts = [ribbon([(0, 0), (5, 0), (5, 0.2), (10, 0.2)]), box((5.3, 2, height / 2), (0.04, 4, height))]
    assert summary(run(parts)) == want


@pytest.mark.parametrize(
    ("kerb", "standable"),
    [((0.7, 4), True), ((0.6, 4), False), ((0.8, 1.8), False)],
    ids=["in", "out", "corner"],
)
def test_feet_search_radius(kerb, standable):
    """A start 0.2 m from a 0.3 m high sheet stands only when a 0.2 m kerb floor is within the radius: kerb
    cells 0.40 m away (in), 0.50 m away (out), only diagonally 0.42 m or more away (out of the disc)."""
    x1, y1 = kerb
    parts = [rect(0, 0, 10, 4), box((x1 / 2, y1 / 2, 0.1), (x1, y1, 0.2)), ribbon([(1.25, 0), (1.25, 0.3)])]
    if standable:
        assert run(parts, start=(1.05, 2.05, 0.0))["start"]["xyz"] == [1.05, 2.05, 0.0]
    else:
        with pytest.raises(wc.WalkcheckError, match="^start floor at z 0.000 is not standable"):
            run(parts, start=(1.05, 2.05, 0.0))


def small_passage(width, centre, axis, spacing):
    """passage() in a 4 x 4 m square (wall at 2 m), so that --spacing 0.05 stays quick."""
    a, b = centre - width / 2, centre + width / 2
    if axis == 0:
        walls = [box((2, a / 2, 1.5), (0.3, a, 3)), box((2, (b + 4) / 2, 1.5), (0.3, 4 - b, 3))]
    else:
        walls = [box((a / 2, 2, 1.5), (a, 0.3, 3)), box(((b + 4) / 2, 2, 1.5), (4 - b, 0.3, 3))]
    v, f = join(rect(0, 0, 4, 4), *walls)
    ring = [np.array([[0, 0], [4, 0], [4, 4], [0, 4], [0, 0]], float)]
    rep = wc.check(v, f, ring, (0.5, 0.5, 0.0), spacing=spacing)
    (bx,) = [c["bbox"] for c in rep["components"] if c["spawn"]]
    return bx[2] > 3.5 and bx[3] > 3.5


@pytest.mark.parametrize(("width", "opens"), [(0.85, 0), (0.87, 20)])
def test_passage_width_at_spacing_5_cm(width, opens):
    got = [small_passage(width, 2.0013 + k * 0.01, axis, 0.05) for axis in (0, 1) for k in range(10)]
    assert sum(got) == opens


# -- J-41d: the J-41c link rule mirrored and turned, tops just over a step, feet search on every side (R212)


def turned(how, parts, rings, start):
    """A 10 x 4 m street scene mirrored about x = 5 ("mirror"), then with x and y swapped ("swap" - a 4 x 10 m
    street along +y). Each is a reflection, so the faces are reversed once per reflection (floors stay up)."""
    mirror, swap = "mirror" in how, "swap" in how

    def xy(a):
        a = np.array(a, float)
        if mirror:
            a[..., 0] = 10.0 - a[..., 0]
        if swap:
            a[..., [0, 1]] = a[..., [1, 0]]
        return a

    out = [(xy(v), np.asarray(f)[:, ::-1] if mirror != swap else np.asarray(f)) for v, f, *_ in parts]
    return out, [xy(r) for r in rings], (*xy(start[:2]), start[2])


EDGES = [(4.975, [20.0, 19.6]), (5.0, [20.0, 19.6]), (5.025, [20.0, 20.0])]


@pytest.mark.parametrize(("edge", "want"), EDGES)
@pytest.mark.parametrize("how", ["mirror", "swap"])
def test_thin_wall_on_a_kerb_edge_turned(how, edge, want):
    """test_thin_wall_on_a_kerb_edge_splits_the_street with the low side at +x (mirror: the lower floor is the
    +x cell) and with the wall along x (swap: the links across it are y links). Edge 5.025 stands for 5.03:
    the wall's faces stay off the cell centres, so the mirrored scene sees the same samples."""
    parts = [ribbon([(0, 0), (edge, 0), (edge, 0.2), (10, 0.2)]), box((edge, 2, 0.2), (0.04, 4, 0.4))]
    parts, rings, start = turned(how, parts, STREET, START)
    rep = run(parts, rings=rings, start=start)
    assert summary(rep) == (want[1], 2, 0, 0, 0, 0, 0)
    assert [c["area_m2"] for c in rep["components"]] == want


@pytest.mark.parametrize(("kerb", "top"), [(0.1, 0.3), (0.25, 0.26)], ids=["kerb-0.10", "kerb-0.25"])
def test_thin_wall_just_over_a_step_above_the_low_side(kerb, top):
    """A 0.04 m wall on a kerb edge, its top 0.30 or 0.26 m above the low side (0.05 and 0.01 m over a step):
    the street is split, so the bound is one step above the lower floor and no more."""
    parts = [ribbon([(0, 0), (5, 0), (5, kerb), (10, kerb)]), box((5, 2, top / 2), (0.04, 4, top))]
    rep = run(parts)
    assert summary(rep) == (19.6, 2, 0, 0, 0, 0, 0)
    assert [c["area_m2"] for c in rep["components"]] == [20.0, 19.6]


@pytest.mark.parametrize(
    ("kerb", "standable"),
    [((0.7, 4), True), ((0.6, 4), False), ((0.8, 1.8), False)],
    ids=["in", "out", "corner"],
)
@pytest.mark.parametrize("how", ["mirror", "swap", "mirror swap"], ids=["kerb+x", "kerb-y", "kerb+y"])
def test_feet_search_radius_on_every_side(how, kerb, standable):
    """test_feet_search_radius with the kerb on the +x side (mirror), the -y side (swap) and the +y side."""
    x1, y1 = kerb
    parts = [rect(0, 0, 10, 4), box((x1 / 2, y1 / 2, 0.1), (x1, y1, 0.2)), ribbon([(1.25, 0), (1.25, 0.3)])]
    parts, rings, start = turned(how, parts, STREET, (1.05, 2.05, 0.0))
    if standable:
        want = [round(float(c), 4) for c in start[:2]] + [0.0]
        assert run(parts, rings=rings, start=start)["start"]["xyz"] == want
    else:
        with pytest.raises(wc.WalkcheckError, match="^start floor at z 0.000 is not standable"):
            run(parts, rings=rings, start=start)


# -- J-41f: walls behind a kerb edge (fixed grid, the edge moved in 1 cm steps), the feet search out to the
# disc rim on every side (R216) - replaces J-41e (#227), whose ranges moved the grid with the scene (R227)


def kerb_wall(kerb, face, top, shift=0.0):
    """A 0.04 m wall along a kerb edge at x = 5 + `shift` (the street ring, and so the grid, stays put):
    front face `face` m behind the edge, top `top` m above the kerb top."""
    wall = box((5 + shift + face + 0.02, 2, kerb + top / 2), (0.04, 4, top))
    return [ribbon([(0, 0), (5 + shift, 0), (5 + shift, kerb), (10, kerb)]), wall]


@pytest.mark.parametrize(
    ("kerb", "face"),
    [(0.1, 0.15), (0.2, 0.15), (0.2, 0.2), (0.25, 0.15)],
    ids=["k10-f15", "k20-f15", "k20-f20", "k25-f15"],
)
def test_wall_behind_a_kerb_edge_within_a_step_is_passable(kerb, face):
    """The front face 0.15 m or more behind the edge, the top 0.24 m above the kerb top: passable. UE's StepUp
    measures each step from the floor contact point (street to kerb corner, kerb corner to wall top), so the
    capsule's sag over the kerb corner does not count (R216 read it as a false pass by that sag)."""
    assert summary(run(kerb_wall(kerb, face, 0.24))) == (40.0, 1, 0, 0, 0, 0, 0)


@pytest.mark.parametrize(("face", "want"), [(0.03, [20.0, 18.4, 1.2]), (0.08, [20.0, 20.0]), (0.12, [40.0])])
def test_wall_near_a_kerb_edge_reads_by_face_distance(face, want):
    """Axis-aligned with the edge on a cell boundary (kerb 0.25 m, top 0.08 m above it, which StepUp climbs at
    all three distances): the face 0.03 and 0.08 m behind the edge reads blocked, 0.12 m passable. At other
    alignments 0.08 and 0.12 m read the other way (test_wall_near_a_kerb_edge_by_grid_alignment)."""
    rep = run(kerb_wall(0.25, face, 0.08))
    assert [c["area_m2"] for c in rep["components"]] == want


ALIGN = [
    (0.2, 0.1, 0.03, []),
    (0.2, 0.1, 0.08, [2, 3, 4]),
    (0.1, 0.24, 0.08, [2, 3, 4]),
    (0.25, 0.08, 0.08, [2, 3, 4]),
    (0.2, 0.1, 0.14, [0, 1, 2, 3, 4, 6, 7, 8, 9]),
    (0.2, 0.1, 0.15, [0, 1, 2, 3, 4, 5, 6, 7, 8, 9]),
]


@pytest.mark.parametrize(
    ("kerb", "top", "face", "want"), ALIGN, ids=[f"k{k}-t{t}-f{f}" for k, t, f, _ in ALIGN]
)
@pytest.mark.parametrize("how", ["", "swap"], ids=["x", "y"])
def test_wall_near_a_kerb_edge_by_grid_alignment(how, kerb, top, face, want):
    """The edge at x = 5.005 + 0.01 k for k = 0..9 on the fixed 0.10 m grid (half a centimetre off, so no face
    lies on a cell or sample boundary), along y as well (swap): the shifts k that read passable. 0.03 m is
    blocked and 0.15 m passable at all ten; 0.08 m (on three kerb heights and tops) and 0.14 m read by the
    alignment, so the docstring states 0.05 to 0.14 m as blocked or passable by alignment."""
    got = []
    for k in range(10):
        parts, rings, start = turned(how, kerb_wall(kerb, face, top, 0.005 + 0.01 * k), STREET, START)
        if len(run(parts, rings=rings, start=start)["components"]) == 1:
            got.append(k)
    assert got == want


def rim_scene(pad):
    """A 0.45 m post 0.3 m from the start cell's centre and a 0.2 m pad (one cell each) at `pad`."""
    return [
        rect(0, 0, 10, 4),
        box((pad[0], pad[1], 0.1), (0.08, 0.08, 0.2)),
        box((1.35, 2.05, 0.225), (0.08, 0.08, 0.45)),
    ]


@pytest.mark.parametrize(
    ("pad", "standable"),
    [((0.65, 1.95), True), ((0.65, 2.15), True), ((0.55, 1.95), False)],
    ids=["rim-a", "rim-b", "out"],
)
@pytest.mark.parametrize(
    "how", ["", "mirror", "swap", "mirror swap"], ids=["pad-x", "pad+x", "pad-y", "pad+y"]
)
def test_feet_search_reaches_the_disc_rim_on_every_side(how, pad, standable):
    """The start (1.05, 2.05) stands next to the post only when the feet search finds the pad 4 cells along
    and 1 across (0.41 m; rim-a is the disc's first point in the plain scene), not 5 along (0.51 m, out).
    The turned scenes put the pad at the other ends of the disc (+x, -y, +y): the eight rim points with a 4
    and a 1."""
    parts, rings, start = turned(how, rim_scene(pad), STREET, (1.05, 2.05, 0.0))
    if standable:
        want = [round(float(c), 4) for c in start[:2]] + [0.0]
        assert run(parts, rings=rings, start=start)["start"]["xyz"] == want
    else:
        with pytest.raises(wc.WalkcheckError, match="^start floor at z 0.000 is not standable"):
            run(parts, rings=rings, start=start)


# -- J-41g: wall samples over the lower floor by height (boards hanging over the street), the floor the feet
# search takes from a column with two floors - the grid fixed, the scene moved in 1 cm steps (R234)


def board(x, bottom, top):
    """A board hanging across the street at x: one vertical face from `bottom` to `top`, no thickness and no
    floor, so it is seen only as wall samples (in the cell holding x)."""
    return ribbon([(x, bottom), (x, top)])


BOARDS = [(0.0, 1.83, 2.5, 2), (0.0, 1.85, 2.5, 1), (0.25, 0.31, 0.49, 2)]


@pytest.mark.parametrize(
    ("kerb", "bottom", "top", "comps"), BOARDS, ids=["flat-1.83", "flat-1.85", "kerb-0.31-0.49"]
)
@pytest.mark.parametrize("how", ["", "swap"], ids=["x", "y"])
def test_board_over_the_lower_floor_by_height(how, kerb, bottom, top, comps):
    """A board 5 mm behind an edge at x = 5.005 + 0.01 k (k = 0..9, the grid fixed), along y as well. On a
    flat street a board from 1.83 m splits it and one from 1.85 m does not: samples count up to 1.84 m
    (HEIGHT_M) above the floor, and one above that neither blocks a floor nor cuts a link. On a 0.25 m kerb a
    board 0.31 to 0.49 m above the street (within a step of the kerb top, so every floor on both sides stands)
    splits the street: the J-41c cut counts samples from a step above the lower floor, not above the feet."""
    for k in range(10):
        e = 5.005 + 0.01 * k
        parts = [ribbon([(0, 0), (e, 0), (e, kerb), (10, kerb)]), board(e + 0.005, bottom, top)]
        parts, rings, start = turned(how, parts, STREET, START)
        assert len(run(parts, rings=rings, start=start)["components"]) == comps, k


def two_floors(shelf, shift):
    """The start (1.05 + `shift`, 2.05) 0.25 m in front of a 0.12 m thick, 0.44 m high wall (its top, over a
    step, starts the feet search), a 0.1 m strip 0.3 m behind the start (searched first) with or without a
    0.02 m shelf 0.08 m above it (a second floor at 0.2 m in the same column), and a 0.1 m strip 0.11 m ahead
    (searched last)."""
    x = 1.05 + shift
    parts = [
        rect(0, 0, 10, 4),
        box((x + 0.31, 2, 0.22), (0.12, 4, 0.44)),
        box((x - 0.3, 2, 0.05), (0.1, 4, 0.1)),
        box((x + 0.11, 2, 0.05), (0.1, 4, 0.1)),
    ]
    if shelf:
        parts.append(box((x - 0.3, 2, 0.19), (0.1, 4, 0.02)))
    return parts, (x, 2.05, 0.0)


@pytest.mark.parametrize(("shelf", "standable"), [(True, True), (False, False)], ids=["shelf", "no-shelf"])
@pytest.mark.parametrize("how", ["", "swap"], ids=["x", "y"])
def test_feet_search_takes_the_highest_floor_within_a_step(how, shelf, standable):
    """The start stands only with the shelf: the feet search takes the higher of the column's two floors
    within a step (0.2 m, so the wall's top is within a step of the feet) and the highest over the disc, not
    the floor it finds last (the 0.1 m strip ahead). Shifts 0.005 + 0.01 k (k = 0..9, the grid fixed), along
    y as well."""
    for k in range(10):
        parts, start = two_floors(shelf, 0.005 + 0.01 * k)
        parts, rings, start = turned(how, parts, STREET, start)
        if standable:
            want = [round(float(c), 4) for c in start[:2]] + [0.0]
            assert run(parts, rings=rings, start=start)["start"]["xyz"] == want, k
        else:
            with pytest.raises(wc.WalkcheckError, match="^start floor at z 0.000 is not standable"):
                run(parts, rings=rings, start=start)


# -- J-41h: the upper end of the J-41c cut on a coarse grid, wall samples in the square they lie in (R239)


CUT_END = [(0.7, 0.0, 1.837, 1.839, 2), (0.7, 0.0, 1.842, 2.5, 1), (0.1, 0.25, 0.49, 0.5, 2)]


@pytest.mark.parametrize(
    ("spacing", "kerb", "bottom", "top", "comps"), CUT_END, ids=["s70-1.837", "s70-1.842", "s10-kerb-0.49"]
)
@pytest.mark.parametrize("how", ["", "swap"], ids=["x", "y"])
def test_cut_upper_end(how, spacing, kerb, bottom, top, comps):
    """The board of test_board_over_the_lower_floor_by_height at 80 placements 1 cm apart (edge 5.0005 +
    0.01 k, the grid fixed), along y as well. At --spacing 0.70 a board from 1.837 m splits the street and one
    from 1.842 m does not: the cut's upper end lies between them (1.84 m). On the 0.10 m grid a sample more
    than 0.5 m above the lower floor in either cell also keeps that floor from standing, so only a coarse grid
    shows this end; on the 0.10 m grid a board 0.49 to 0.50 m above the street on a 0.25 m kerb splits it."""
    for k in range(80):
        e = 5.0005 + 0.01 * k
        parts = [ribbon([(0, 0), (e, 0), (e, kerb), (10, kerb)]), board(e + 0.005, bottom, top)]
        parts, rings, start = turned(how, parts, STREET, START)
        v, f = join(*parts)
        assert len(wc.check(v, f, rings, start, "spawn", spacing)["components"]) == comps, k


SQUARES = [(0.099, 0, 2), (0.101, 1, 0), (0.132, 1, 0), (0.135, 1, 1), (0.165, 1, 1), (0.168, 1, 2)]


@pytest.mark.parametrize(("at", "cell", "square"), SQUARES)
@pytest.mark.parametrize("axis", [0, 1], ids=["x", "y"])
def test_wall_samples_lie_in_their_own_square(axis, at, cell, square):
    """A vertical face 1 to 2 mm before or after a boundary of the 0.10 m cells' squares (a third of a cell
    apart): every sample of it goes to the cell and the square it lies in, not a tenth of a square (3.3 mm)
    further (R234 m15 and m26, which no scene test sees)."""
    p = [(at, 0.05, 0.0), (at, 0.95, 0.0), (at, 0.95, 1.0), (at, 0.05, 1.0)]
    v = np.array([(y, x, z) if axis else (x, y, z) for x, y, z in p], float)
    cells, _, parts = wc._wall_samples(v, np.array([(0, 1, 2), (0, 2, 3)]), (0.0, 0.0, 0.1, 10, 10))
    along = cells // 10 if axis else cells % 10
    third = parts // 3 if axis else parts % 3
    assert len(cells) > 0 and set(along.tolist()) == {cell} and set(third.tolist()) == {square}


# -- J-41i: the upper end of the standing test, a board hanging just under and just over it (R250 st-hi-0.01,
# stp-hi-0.01). Left as boundary choices, without a test: the J-41c cut's upper end made exclusive (a sample
# exactly 1.84 m above the lower floor is a floating-point tie of two sums, so a test would pin the order of
# the additions) and the capsule radius test made strict (at 0.10 m no two square centres are exactly 0.42 m
# apart; at the spacings where some are, it changed the result at none to 17 of 60 placements measured).


START_SQ = (1.0, 5.0, 0.0)


def hanging_board(centre, angle, bottom):
    """A 4 m board 4 mm high from `bottom` (one vertical face, no floor), centred at `centre` and turned
    `angle` degrees about it, over a flat 10 x 10 m square."""
    c, s = np.cos(np.radians(angle)), np.sin(np.radians(angle))
    (x, y), (ux, uy), top = centre, (-2 * s, 2 * c), bottom + 0.004
    p = [(x - ux, y - uy, bottom), (x + ux, y + uy, bottom), (x + ux, y + uy, top), (x - ux, y - uy, top)]
    return [rect(0, 0, 10, 10), (np.array(p, float), np.array([(0, 1, 2), (0, 2, 3)]))]


@pytest.mark.parametrize("angle", [0, 30, 45])
@pytest.mark.parametrize("axis", [0, 1], ids=["x", "y"])
def test_standing_test_upper_end(axis, angle):
    """A board from 1.835 m (samples up to 1.839 m) reads like the same board from 1.0 m, and one from 1.845 m
    like the bare floor (100 m2, one component, no defect cell), at ten placements 1 cm apart along x or y
    (centre 5.005 + 0.01 k, the grid fixed), straight and turned: the standing test counts samples up to the
    capsule height (1.84 m) above the feet, both in the search over the neighbouring cells and in the search
    over their squares (R250 st-hi-0.01 and stp-hi-0.01, that end 1 cm lower in one of them, fail here)."""
    for k in range(10):
        centre = [5.0, 5.0]
        centre[axis] += 0.005 + 0.01 * k
        got = [summary(run(hanging_board(centre, angle, b), SQUARE, START_SQ)) for b in (1.0, 1.835, 1.845)]
        assert got[1] == got[0] and got[2] == (100.0, 1, 0, 0, 0, 0, 0), k

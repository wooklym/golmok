"""golmok-zone frame-matrix: source ENU frame -> zone-local 4x4 (J-44).

The reference path is PROJ's own topocentric conversion (pyproj pipelines), not golmok's transform code:
source ENU -> ECEF -> zone ENU, then the zone yaw. The fixture zone has no yaw; yawed zones are written
with manifest.new_manifest.
"""

import json
import math

import numpy as np
import pytest
from pyproj import Transformer
from zone_util import FIXTURE_ZONES, rect_footprint

from golmok_tools.splat.cli import _floats
from golmok_tools.zone import frame
from golmok_tools.zone import manifest as zm
from golmok_tools.zone import transform as T
from golmok_tools.zone.cli import main

FIXTURE = FIXTURE_ZONES / "z_synthetic_001" / "v1" / "manifest.json"
ZONE = (37.5620, 126.9250, 50.0)  # the fixture z_synthetic_001 origin, yaw 0
SRC = (37.5633, 126.9271, 74.5)  # about 235 m away, 24.5 m higher
EXPECTED_TEXT = [
    "frame-matrix: source ENU at lat 37.563300000 lon 126.927100000 h 74.500 yaw 0.000"
    " -> zone-local of z_synthetic_001",
    "rotation_deg 0.002470",
    "translation_m 185.539 144.288 24.496",
]


def topo(lat, lon, h):
    """PROJ pipeline ECEF <-> topocentric ENU at (lat, lon, h)."""
    p = f"+proj=topocentric +ellps=WGS84 +lat_0={lat!r} +lon_0={lon!r} +h_0={h!r}"
    return Transformer.from_pipeline(p)


def reference(pts, src, src_yaw, zone, zone_yaw):
    """Points in the source frame -> zone-local by PROJ only (plus the two yaw turns)."""
    pts = np.asarray(pts, dtype=float)
    c, s = math.cos(math.radians(src_yaw)), math.sin(math.radians(src_yaw))
    e = c * pts[:, 0] - s * pts[:, 1]
    n = s * pts[:, 0] + c * pts[:, 1]
    x, y, z = topo(*src).transform(e, n, pts[:, 2], direction="INVERSE")
    e2, n2, u2 = topo(*zone).transform(x, y, z)
    c, s = math.cos(math.radians(zone_yaw)), math.sin(math.radians(zone_yaw))
    return np.column_stack([c * e2 + s * n2, -s * e2 + c * n2, u2])


def yawed_manifest(tmp_path, yaw):
    lat, lon, h = ZONE
    fp = rect_footprint(lat, lon, 40.0, 20.0)
    m = zm.new_manifest("z_test_frame_001", "exterior", lat, lon, h, fp, yaw_deg=yaw)
    out = tmp_path / "z_test_frame_001" / "v1" / "manifest.json"
    out.parent.mkdir(parents=True)
    zm.save(m, out)
    return out


def zone_t(path):
    return T.from_row_major(zm.load(path)["transform"])


def test_same_origin_is_identity():
    m = frame.frame_matrix(zone_t(FIXTURE), ZONE)
    assert np.allclose(m, np.eye(4), atol=1e-9)


def test_height_only_offset_is_pure_up_translation():
    m = frame.frame_matrix(zone_t(FIXTURE), (ZONE[0], ZONE[1], ZONE[2] + 10.0))
    assert np.allclose(m[:3, :3], np.eye(3), atol=1e-12)
    assert np.allclose(m[:3, 3], [0.0, 0.0, 10.0], atol=1e-6)


def test_zone_yaw_turns_the_source_axes_back(tmp_path):
    m = frame.frame_matrix(zone_t(yawed_manifest(tmp_path, 30.0)), ZONE)
    c, s = math.cos(math.radians(30.0)), math.sin(math.radians(30.0))
    assert np.allclose(m[:3, :3], [[c, s, 0], [-s, c, 0], [0, 0, 1]], atol=1e-9)
    assert np.allclose(m[:3, 3], 0.0, atol=1e-6)


@pytest.mark.parametrize("src_yaw,zone_yaw", [(0.0, 0.0), (0.0, 30.0), (-12.5, 0.0), (40.0, -75.0)])
def test_matches_proj_topocentric(tmp_path, src_yaw, zone_yaw):
    path = yawed_manifest(tmp_path, zone_yaw) if zone_yaw else FIXTURE
    m = frame.frame_matrix(zone_t(path), SRC, src_yaw)
    pts = np.random.default_rng(3).uniform([-150, -150, -20], [150, 150, 40], (50, 3))
    got = T.apply(m, pts)
    assert np.max(np.abs(got - reference(pts, SRC, src_yaw, ZONE, zone_yaw))) < 1e-6


def test_matrix_is_rigid_and_inverse_swaps_the_frames():
    m = frame.frame_matrix(zone_t(FIXTURE), SRC, 20.0)
    assert np.allclose(m[:3, :3] @ m[:3, :3].T, np.eye(3), atol=1e-12)
    assert np.linalg.det(m[:3, :3]) == pytest.approx(1.0, abs=1e-12)
    assert np.allclose(m[3], [0, 0, 0, 1])
    inv = frame.frame_matrix(T.zone_transform(*SRC, 20.0), ZONE)  # fixture frame -> the yawed SRC frame
    assert np.allclose(m @ inv, np.eye(4), atol=1e-7)


def test_rotation_deg_small_and_large():
    assert frame.rotation_deg(np.eye(4)) == 0.0
    m = np.eye(4)
    m[:3, :3] = T.rot_z(1e-4)
    assert frame.rotation_deg(m) == pytest.approx(1e-4, rel=1e-6)
    m[:3, :3] = T.rot_z(170.0)
    assert frame.rotation_deg(m) == pytest.approx(170.0, abs=1e-9)


def test_matrix_text_round_trips_through_golmok_splat_matrix_parser():
    m = frame.frame_matrix(zone_t(FIXTURE), SRC, 7.0)
    vals = _floats(frame.matrix_text(m), 16, "--matrix")
    assert np.array_equal(np.asarray(vals).reshape(4, 4), m)


def test_cli_text_lines(capsys):
    rc = main(["frame-matrix", str(FIXTURE), "--src-origin", ",".join(repr(v) for v in SRC)])
    lines = capsys.readouterr().out.splitlines()
    assert rc == 0
    assert len(lines) == 4
    assert [lines[0], lines[2], lines[3]] == EXPECTED_TEXT
    assert lines[1].startswith("matrix ") and len(lines[1][7:].split(",")) == 16


def test_cli_matrix_only_is_the_matrix_line(capsys):
    args = ["frame-matrix", str(FIXTURE), "--src-origin", "37.5633,126.9271,74.5"]
    main(args)
    text = capsys.readouterr().out.splitlines()[1][len("matrix ") :]
    assert main([*args, "--matrix-only"]) == 0
    assert capsys.readouterr().out == text + "\n"


def test_cli_json(capsys):
    args = ["frame-matrix", str(FIXTURE), "--src-origin", "37.5633,126.9271,74.5", "--src-yaw", "5"]
    assert main([*args, "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["schema"] == "golmok-frame-matrix/1"
    assert d["zone_id"] == "z_synthetic_001"
    assert d["src_origin"] == [37.5633, 126.9271, 74.5] and d["src_yaw_deg"] == 5.0
    m = frame.frame_matrix(zone_t(FIXTURE), SRC, 5.0)
    assert d["matrix_row_major"] == T.to_row_major(m)
    assert d["translation_m"] == [float(v) for v in m[:3, 3]]


@pytest.mark.parametrize(
    "zone_yaw,src_yaw",
    [(30.0, "0"), (0.0, "-12.5"), (30.0, "-12.5")],
    ids=["zone-yaw-30", "src-yaw-fraction", "both"],
)
def test_cli_json_for_a_yawed_zone_and_a_fractional_src_yaw(tmp_path, capsys, zone_yaw, src_yaw):
    """R187: the CLI tests had only the yaw 0 fixture zone and the whole number 5 as --src-yaw, so a report()
    that left out the zone rotation and an int --src-yaw both passed."""
    path = yawed_manifest(tmp_path, zone_yaw)
    args = ["frame-matrix", str(path), "--src-origin", "37.5633,126.9271,74.5", "--src-yaw", src_yaw]
    assert main([*args, "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    m = frame.frame_matrix(zone_t(path), SRC, float(src_yaw))
    assert d["src_yaw_deg"] == float(src_yaw)
    assert d["matrix_row_major"] == T.to_row_major(m)
    assert d["rotation_deg"] == frame.rotation_deg(m)
    assert d["translation_m"] == [float(v) for v in m[:3, 3]]


def test_refuses_far_origin_swapped_lat_lon(capsys):
    rc = main(["frame-matrix", str(FIXTURE), "--src-origin", "126.9271,37.5633,74.5"])
    assert rc == 2
    out = capsys.readouterr().out
    assert out == "ERROR source origin lat 126.9271 lon 37.5633 is out of range\n"


def test_refuses_origin_beyond_20_km(capsys):
    assert frame.frame_matrix(zone_t(FIXTURE), (ZONE[0] + 0.17, ZONE[1], ZONE[2])) is not None  # ~18.9 km
    rc = main(["frame-matrix", str(FIXTURE), "--src-origin", "37.7520,126.9250,50"])  # ~21.1 km
    assert rc == 2
    out = capsys.readouterr().out
    assert out == (
        "ERROR source origin is 21.089 km from the zone origin in 3D (limit 20 km);"
        " check the lat,lon order and the height\n"
    )


@pytest.mark.parametrize(
    "origin,km",
    [
        ("37.5633,126.9271,1e9", "999999.951"),
        ("37.5620,126.9250,20050", "20.001"),
        ("37.5620,126.9250,20050.4", "20.001"),
        ("37.5620,126.9250,20051", "20.001"),
        ("37.5620,126.9250,20099", "20.050"),
        ("37.5620,126.9250,20100", "20.051"),
        ("37.5620,126.9250,1e308", "inf"),
    ],
    ids=[
        "height-1e9",
        "height-only-20000-m",
        "height-only-20000.4-m",
        "height-only-20001-m",
        "height-only-20049-m",
        "height-only-20050-m",
        "height-1e308",
    ],
)
def test_far_origin_message_names_the_height(capsys, origin, km):
    """R187: the 20 km limit is the 3D distance, height included; the message named the lat,lon order only.
    R248, J-44d: the distance is rounded up to the metre, so a value just over the limit no longer prints as
    "20.0 km" (an exact height offset can print one metre more: 20049 m is 20049.00000000025 m in 3D)."""
    assert frame.frame_matrix(zone_t(FIXTURE), (ZONE[0], ZONE[1], ZONE[2] + 19_999.0)) is not None
    assert main(["frame-matrix", str(FIXTURE), "--src-origin", origin]) == 2
    assert capsys.readouterr().out == (
        f"ERROR source origin is {km} km from the zone origin in 3D (limit 20 km);"
        " check the lat,lon order and the height\n"
    )


def test_refuses_non_finite_origin(capsys):
    assert main(["frame-matrix", str(FIXTURE), "--src-origin", "nan,126.9,50"]) == 2
    assert capsys.readouterr().out == "ERROR source origin nan, 126.9, 50.0 or yaw 0.0 is not finite\n"


@pytest.mark.parametrize(
    "origin,yaw,shown",
    [
        ("37.5633,126.9271,nan", "0", "37.5633, 126.9271, nan or yaw 0.0"),
        ("37.5633,126.9271,inf", "0", "37.5633, 126.9271, inf or yaw 0.0"),
        ("37.5633,126.9271,74.5", "nan", "37.5633, 126.9271, 74.5 or yaw nan"),
        ("37.5633,126.9271,74.5", "inf", "37.5633, 126.9271, 74.5 or yaw inf"),
    ],
    ids=["height-nan", "height-inf", "yaw-nan", "yaw-inf"],
)
def test_refuses_non_finite_height_and_yaw(capsys, origin, yaw, shown):
    """R187: no test had a non-finite height, so leaving h out of the isfinite check (a NaN matrix, rc 0)
    passed; the NaN yaw of the J-44 design was not tested either."""
    rc = main(["frame-matrix", str(FIXTURE), "--src-origin", origin, "--src-yaw", yaw, "--json"])
    assert rc == 2
    assert capsys.readouterr().out == f"ERROR source origin {shown} is not finite\n"


@pytest.mark.parametrize(
    "value,message",
    [
        ("37.5,126.9", "--src-origin: needs lat,lon,h (3 values): '37.5,126.9'"),
        ("37.5,126.9,50,1", "--src-origin: needs lat,lon,h (3 values): '37.5,126.9,50,1'"),
        ("37.5,east,50", "--src-origin: not a list of numbers: '37.5,east,50'"),
    ],
)
def test_bad_origin_text_is_an_argparse_error(capsys, value, message):
    with pytest.raises(SystemExit) as e:
        main(["frame-matrix", str(FIXTURE), "--src-origin", value])
    assert e.value.code == 2
    assert message in capsys.readouterr().err


def test_missing_manifest(tmp_path, capsys):
    rc = main(["frame-matrix", str(tmp_path / "nope.json"), "--src-origin", "37.5,126.9,50"])
    assert rc == 2
    assert capsys.readouterr().out.startswith("ERROR [Errno 2] No such file or directory")


def test_matrix_only_and_json_are_exclusive(capsys):
    with pytest.raises(SystemExit) as e:
        main(["frame-matrix", str(FIXTURE), "--src-origin", "37.5,126.9,50", "--json", "--matrix-only"])
    assert e.value.code == 2
    assert "not allowed with argument" in capsys.readouterr().err


def test_equals_form_takes_values_that_start_with_a_minus(tmp_path, capsys):
    """R187, J-44d: the "=" form that the help names takes values that start with "-" (a negative latitude
    first, -1e-3, -inf); without "=", which of them argparse reads as an option depends on the Python
    version."""
    lat, lon, h = -33.9, 151.2, 10.0
    path = tmp_path / "z_test_frame_002" / "v1" / "manifest.json"
    path.parent.mkdir(parents=True)
    fp = rect_footprint(lat, lon, 40.0, 20.0)
    zm.save(zm.new_manifest("z_test_frame_002", "exterior", lat, lon, h, fp), path)
    assert main(["frame-matrix", str(path), "--src-origin=-33.9,151.2,10", "--src-yaw=-1e-3", "--json"]) == 0
    d = json.loads(capsys.readouterr().out)
    assert d["src_origin"] == [lat, lon, h] and d["src_yaw_deg"] == -0.001
    assert d["matrix_row_major"] == T.to_row_major(frame.frame_matrix(zone_t(path), (lat, lon, h), -0.001))
    assert main(["frame-matrix", str(path), "--src-origin=-33.9,151.2,10", "--src-yaw=-inf"]) == 2
    assert capsys.readouterr().out == "ERROR source origin -33.9, 151.2, 10.0 or yaw -inf is not finite\n"


def test_help_names_the_equals_form(monkeypatch, capsys):
    """R187: the help of the three options that can take such a value names the "=" form."""
    monkeypatch.setenv("COLUMNS", "1000")
    with pytest.raises(SystemExit) as e:
        main(["frame-matrix", "-h"])
    assert e.value.code == 0
    out = capsys.readouterr().out
    for text in ("--src-origin=-33.9,151.2,10", "--src-yaw=-1e-3", '--matrix="$(…)"'):
        assert text in out


@pytest.mark.parametrize("columns", ["80", "100", "120"])
def test_help_examples_are_not_split_by_wrapping(monkeypatch, capsys, columns):
    """R248: at 80 columns argparse wrapped the help after "--src-" (it breaks lines at hyphens), so the
    "=" example was cut in two; each example now opens its help text and stays on one line."""
    monkeypatch.setenv("COLUMNS", columns)
    with pytest.raises(SystemExit) as e:
        main(["frame-matrix", "-h"])
    assert e.value.code == 0
    lines = capsys.readouterr().out.splitlines()
    for text in (
        "예: --src-origin=-33.9,151.2,10",
        "예: --src-yaw=-1e-3",
        '예: golmok-splat transform --matrix="$(…)"',
    ):
        assert sum(text in line for line in lines) == 1, text

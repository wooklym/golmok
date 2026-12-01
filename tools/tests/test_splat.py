"""golmok-splat: PLY I/O, SH rotation, crop/clean/transform, 3D Tiles (KHR_gaussian_splatting)."""

import json
import os
import shutil
import struct
import subprocess
import sys

import numpy as np
import pytest

pytest.importorskip("scipy")

from zone_util import FIXTURE_ZONES, REPO  # noqa: E402

from golmok_tools.splat import ops, ply  # noqa: E402
from golmok_tools.splat.cli import footprint_local, main  # noqa: E402
from golmok_tools.splat.tiles import EXT, write_tileset  # noqa: E402

FIXTURE = FIXTURE_ZONES / "z_synthetic_001" / "v1" / "manifest.json"


def rot(axis, deg):
    c, s = np.cos(np.radians(deg)), np.sin(np.radians(deg))
    i, j = [(1, 2), (2, 0), (0, 1)][axis]
    r = np.eye(3)
    r[i, i], r[i, j], r[j, i], r[j, j] = c, -s, s, c
    return r


def color(d, dirs):
    y = ops.sh_basis(dirs, ply.sh_degree(d))
    return ply.sh_dc(d)[:, None, :] * ops.C0 + np.einsum("dk,nkc->ndc", y[:, 1:], ply.sh_rest(d))


def cov(d):
    r = ops.quat_to_matrix(ply.quats_wxyz(d))
    c = r * ply.scales(d)[:, None, :]
    return c @ c.transpose(0, 2, 1)


@pytest.mark.parametrize("degree", [0, 1, 2, 3])
def test_ply_roundtrip_and_sh_degree(tmp_path, degree):
    d = ply.random_splats(500, degree)
    p = ply.write_ply(d, tmp_path / "a.ply")
    back = ply.read_ply(p)
    assert np.array_equal(back, d)
    assert ply.sh_degree(back) == degree
    assert ply.sh_rest(back).shape == (500, ply.sh_rest_count(degree), 3)


def test_f_rest_layout_is_channel_major():
    d = ply.random_splats(3, 1)
    k = 3
    rest = ply.sh_rest(d)
    # f_rest_0..2 = red coefficients 1..3, f_rest_3..5 = green ...
    assert rest[0, 1, 0] == pytest.approx(d["f_rest_1"][0])
    assert rest[0, 0, 1] == pytest.approx(d[f"f_rest_{k}"][0])
    ply.set_sh_rest(d, rest * 2)
    assert np.allclose(ply.sh_rest(d), rest * 2)


def test_read_ply_rejects_ascii(tmp_path):
    p = tmp_path / "a.ply"
    p.write_bytes(b"ply\nformat ascii 1.0\nelement vertex 1\nproperty float x\nend_header\n0\n")
    with pytest.raises(ValueError, match="binary_little_endian"):
        ply.read_ply(p)


def test_transform_rotates_positions_covariance_and_sh():
    d = ply.random_splats(200, 3)
    r = rot(2, 70) @ rot(0, 20) @ rot(1, -35)
    m = np.eye(4)
    m[:3, :3] = 1.5 * r
    m[:3, 3] = [1, 2, 3]
    out = ops.transform(d, m)
    a = 1.5 * r
    assert np.abs(ply.positions(out) - (ply.positions(d) @ a.T + [1, 2, 3])).max() < 1e-5
    assert np.abs(cov(out) - a @ cov(d) @ a.T).max() < 1e-6
    dirs = ops._sample_dirs()[:32]
    # the rotated splat seen from the rotated direction has the same color
    assert np.abs(color(out, dirs @ r.T) - color(d, dirs)).max() < 1e-5


def test_transform_rejects_shear_and_mirror():
    d = ply.random_splats(5, 0)
    with pytest.raises(ValueError):
        ops.transform(d, np.diag([1.0, 2.0, 1.0, 1.0]))
    with pytest.raises(ValueError):
        ops.transform(d, np.diag([1.0, -1.0, 1.0, 1.0]))


def test_crop_and_clean():
    d = ply.random_splats(2000, 0, extent=(10, 10, 2))
    assert len(ops.crop_bbox(d, [0, 0, 0], [5, 10, 2])) == pytest.approx(1000, rel=0.1)
    tri = [(0, 0), (10, 0), (0, 10)]
    assert len(ops.crop_polygon(d, tri)) == pytest.approx(1000, rel=0.1)
    assert len(ops.crop_polygon(d, tri, margin_m=20)) == 2000
    # 20 far floaters
    far = ply.random_splats(20, 0, extent=(40, 40, 10), seed=3)  # sparse, far above
    far["z"] += 50
    both = np.concatenate([d, far])
    out, rep = ops.clean(both, knn=8, std=2.0)
    assert rep["floaters"] >= 20 and (ply.positions(out)[:, 2] < 10).all()
    assert len(out) == pytest.approx(2000, rel=0.05)  # the floaters go, the dense cloud stays
    out, rep = ops.clean(both, knn=0, std=0, min_opacity=0.5, max_scale_m=0.05)
    assert (ply.opacities(out) >= 0.5).all() and (ply.scales(out).max(axis=1) <= 0.05).all()
    faint = ply.opacities(both) < 0.5
    big = ply.scales(both).max(axis=1) > 0.05
    assert len(out) == int((~faint & ~big).sum()) > 0
    assert rep["removed"] == len(both) - len(out)


def test_crop_with_zone_footprint(tmp_path):
    d = ply.random_splats(4000, 0, extent=(60, 30, 5))
    d["x"] -= 30
    d["y"] -= 15
    poly = footprint_local(json.loads(FIXTURE.read_text(encoding="utf-8")))
    assert np.allclose(poly.min(axis=0), [-20, -10], atol=0.01) and np.allclose(
        poly.max(axis=0), [20, 10], atol=0.01
    )
    src = ply.write_ply(d, tmp_path / "a.ply")
    assert (
        main(
            [
                "crop",
                str(src),
                "--manifest",
                str(FIXTURE),
                "--margin-m",
                "0",
                "--out",
                str(tmp_path / "b.ply"),
            ]
        )
        == 0
    )
    p = ply.positions(ply.read_ply(tmp_path / "b.ply"))
    assert (np.abs(p[:, 0]) <= 20.01).all() and (np.abs(p[:, 1]) <= 10.01).all()
    assert len(p) == pytest.approx(4000 * 800 / 1800, rel=0.1)  # 40x20 m of a uniform 60x30 m cloud


def read_glb_json(path):
    raw = path.read_bytes()
    n = struct.unpack("<I", raw[12:16])[0]
    return json.loads(raw[20 : 20 + n])


def tile_iter(tile):
    yield tile
    for c in tile.get("children", []):
        yield from tile_iter(c)


def test_tiles_structure(tmp_path):
    d = ply.random_splats(6000, 2, extent=(20, 10, 4))
    t = np.eye(4)
    t[:3, 3] = [100, 200, 300]
    rep = write_tileset(d, tmp_path / "t", max_splats=1000, root_transform=t)
    ts = json.loads((tmp_path / "t" / "tileset.json").read_text(encoding="utf-8"))
    assert ts["asset"]["version"] == "1.1"
    root = ts["root"]
    assert root["transform"][12:15] == [100, 200, 300]  # column-major: translation last
    tiles = list(tile_iter(root))
    assert len(tiles) == rep["tiles"] > 1
    leaves = [x for x in tiles if not x.get("children")]
    total_leaf = 0
    for x in tiles:
        assert x["refine"] == "REPLACE"
        g = read_glb_json(tmp_path / "t" / x["content"]["uri"])
        prim = g["meshes"][0]["primitives"][0]
        assert prim["mode"] == 0 and prim["extensions"][EXT]["kernel"] == "ellipse"
        assert EXT in g["extensionsUsed"]
        attrs = prim["attributes"]
        names = {f"{EXT}:{a}" for a in ("ROTATION", "SCALE", "OPACITY", "SH_DEGREE_0_COEF_0")}
        names |= {f"{EXT}:SH_DEGREE_1_COEF_{n}" for n in range(3)} | {
            f"{EXT}:SH_DEGREE_2_COEF_{n}" for n in range(5)
        }
        assert names <= set(attrs) and f"{EXT}:SH_DEGREE_3_COEF_0" not in attrs
        count = g["accessors"][attrs["POSITION"]]["count"]
        assert count <= 1000
        if x in leaves:
            total_leaf += count
            assert x["geometricError"] == 0
        else:
            assert all(c["geometricError"] < x["geometricError"] for c in x["children"])
        # content (Y-up) must sit inside the Z-up bounding box
        acc = g["accessors"][attrs["POSITION"]]
        c, h = np.array(x["boundingVolume"]["box"][:3]), np.array(x["boundingVolume"]["box"][3::4])
        lo_enu = np.array([acc["min"][0], -acc["max"][2], acc["min"][1]])
        hi_enu = np.array([acc["max"][0], -acc["min"][2], acc["max"][1]])
        assert (lo_enu >= c - h - 1e-4).all() and (hi_enu <= c + h + 1e-4).all()
    assert total_leaf == len(d)
    assert ts["geometricError"] >= root["geometricError"] > 0


def test_tiles_attribute_values_follow_the_extension(tmp_path):
    """Values are activated (linear scale, sigmoid opacity, xyzw unit quaternion) and axis-converted."""
    d = ply.random_splats(50, 1)
    write_tileset(d, tmp_path / "t", max_splats=100)
    path = tmp_path / "t" / "tiles" / "r.glb"
    g = read_glb_json(path)
    raw = path.read_bytes()
    n = struct.unpack("<I", raw[12:16])[0]
    binary = raw[20 + n + 8 :]
    attrs = g["meshes"][0]["primitives"][0]["attributes"]

    def read(name, width):
        acc = g["accessors"][attrs[name]]
        view = g["bufferViews"][acc["bufferView"]]
        start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
        return np.frombuffer(binary, np.float32, acc["count"] * width, start).reshape(acc["count"], width)

    pos = read("POSITION", 3)
    assert np.allclose(pos, ply.positions(d)[:, [0, 2, 1]] * [1, 1, -1], atol=1e-5)
    assert np.allclose(read(f"{EXT}:OPACITY", 1)[:, 0], ply.opacities(d), atol=1e-6)
    assert np.allclose(np.sort(read(f"{EXT}:SCALE", 3), 1), np.sort(ply.scales(d), 1), atol=1e-6)
    q = read(f"{EXT}:ROTATION", 4)
    assert np.allclose(np.linalg.norm(q, axis=1), 1, atol=1e-6)
    # covariance in glTF space equals the ENU covariance rotated into Y-up
    r = np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]], float)
    qm = ops.quat_to_matrix(q[:, [3, 0, 1, 2]].astype(np.float64))
    c = qm * read(f"{EXT}:SCALE", 3)[:, None, :]
    assert np.abs(c @ c.transpose(0, 2, 1) - r @ cov(d) @ r.T).max() < 1e-6
    assert np.allclose(read(f"{EXT}:SH_DEGREE_0_COEF_0", 3), ply.sh_dc(d), atol=1e-6)


def test_cli_chain(tmp_path, capsys):
    src = ply.write_ply(ply.random_splats(3000, 3), tmp_path / "a.ply")
    assert main(["inspect", str(src), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["sh_degree"] == 3
    assert main(["clean", str(src), "--out", str(tmp_path / "b.ply"), "--min-opacity", "0.1"]) == 0
    eye = ",".join(str(v) for v in np.eye(4).reshape(16))
    assert (
        main(["transform", str(tmp_path / "b.ply"), "--matrix", eye, "--out", str(tmp_path / "c.ply")]) == 0
    )
    assert np.array_equal(ply.read_ply(tmp_path / "b.ply"), ply.read_ply(tmp_path / "c.ply"))
    assert main(["crop", str(src), "--bbox", "0,0,0,10,10,5", "--out", str(tmp_path / "d.ply")]) == 0
    assert (
        main(
            [
                "tiles",
                str(tmp_path / "b.ply"),
                "--out",
                str(tmp_path / "t"),
                "--max-splats",
                "800",
                "--manifest",
                str(FIXTURE),
            ]
        )
        == 0
    )
    root = json.loads((tmp_path / "t" / "tileset.json").read_text(encoding="utf-8"))["root"]
    fx = json.loads(FIXTURE.read_text(encoding="utf-8"))["transform"]
    assert np.allclose(np.array(root["transform"]).reshape(4, 4).T.reshape(16), fx)


ALLOWED_VALIDATOR_ERRORS = ("Invalid attribute name.",)  # validator 0.6.1 predates KHR_gaussian_splatting


@pytest.mark.skipif(
    not (shutil.which("npx") and os.environ.get("GOLMOK_TILES_VALIDATOR")),
    reason="set GOLMOK_TILES_VALIDATOR=1 with Node (npx) to run 3d-tiles-validator",
)
def test_3d_tiles_validator(tmp_path):
    write_tileset(ply.random_splats(3000, 3), tmp_path / "t", max_splats=1000)
    r = subprocess.run(
        ["npx", "--yes", "3d-tiles-validator@0.6.1", "--tilesetFile", str(tmp_path / "t" / "tileset.json")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        cwd=REPO,
        shell=os.name == "nt",
    )
    report = json.loads(r.stdout[r.stdout.index("{") : r.stdout.rindex("}") + 1])
    unexpected = []

    def walk(o):
        if isinstance(o, dict):
            leaf = "message" in o and not o.get("causes")
            if leaf and o.get("severity") == "ERROR" and o["message"] not in ALLOWED_VALIDATOR_ERRORS:
                unexpected.append(o)
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)

    walk(report)
    assert unexpected == [], unexpected


# -- review fixes (2026-09-24) ---------------------------------------------------------------------


def _glb_attr(path, name, width):
    g = read_glb_json(path)
    raw = path.read_bytes()
    n = struct.unpack("<I", raw[12:16])[0]
    binary = raw[20 + n + 8 :]
    acc = g["accessors"][g["meshes"][0]["primitives"][0]["attributes"][name]]
    view = g["bufferViews"][acc["bufferView"]]
    start = view.get("byteOffset", 0) + acc.get("byteOffset", 0)
    return np.frombuffer(binary, np.float32, acc["count"] * width, start).reshape(acc["count"], width)


def test_color0_is_cesium_display_color_by_default(tmp_path):
    d = ply.random_splats(4, 0)
    for i in range(3):
        d[f"f_dc_{i}"] = [0.0, 1.0, -1.0, 1.7]
    write_tileset(d, tmp_path / "a", max_splats=100)
    rgba = _glb_attr(tmp_path / "a" / "tiles" / "r.glb", "COLOR_0", 4)
    expect = np.clip(0.5 + ops.C0 * np.array([0.0, 1.0, -1.0, 1.7]), 0, 1)
    assert np.allclose(rgba[:, 0], expect, atol=1e-6)  # what cesium-native's SPZ decoder writes
    assert np.allclose(rgba[:, 3], ply.opacities(d), atol=1e-6)
    src = ply.write_ply(d, tmp_path / "a.ply")
    assert main(["tiles", str(src), "--out", str(tmp_path / "b"), "--color0", "linear"]) == 0
    lin = _glb_attr(tmp_path / "b" / "tiles" / "r.glb", "COLOR_0", 4)
    assert lin[0, 0] == pytest.approx(0.21404, abs=1e-4)  # sRGB-decoded 0.5 (Khronos README fallback)


def test_crop_accepts_footprint_positions_with_altitude(tmp_path):
    m = json.loads(FIXTURE.read_text(encoding="utf-8"))
    m["footprint_wgs84"]["coordinates"] = [
        [[*pos, 50.0] for pos in ring] for ring in m["footprint_wgs84"]["coordinates"]
    ]
    poly = footprint_local(m)
    assert poly.shape[1] == 2
    assert np.allclose(poly.min(axis=0), [-20, -10], atol=0.01)
    (tmp_path / "m3.json").write_text(json.dumps(m), encoding="utf-8")
    d = ply.random_splats(500, 0, extent=(60, 30, 5))
    d["x"] -= 30
    d["y"] -= 15
    src = ply.write_ply(d, tmp_path / "a.ply")
    args = ["crop", str(src), "--manifest", str(tmp_path / "m3.json"), "--out", str(tmp_path / "b.ply")]
    assert main(args) == 0


def test_tile_boxes_enclose_the_3_sigma_extent_of_their_content(tmp_path):
    d = ply.random_splats(6000, 0, extent=(20, 10, 4))
    for i in range(3):
        d[f"scale_{i}"] = np.log(np.random.default_rng(i).uniform(0.05, 0.6, len(d)))
    write_tileset(d, tmp_path / "t", max_splats=1000)
    root = json.loads((tmp_path / "t" / "tileset.json").read_text(encoding="utf-8"))["root"]

    def box(t):
        b = np.array(t["boundingVolume"]["box"])
        return b[:3] - b[3::4], b[:3] + b[3::4]

    def walk(t):
        lo, hi = box(t)
        path = tmp_path / "t" / t["content"]["uri"]
        pos = _glb_attr(path, "POSITION", 3).astype(np.float64)
        enu = np.column_stack([pos[:, 0], -pos[:, 2], pos[:, 1]])
        r = 3 * _glb_attr(path, f"{EXT}:SCALE", 3).max(axis=1)[:, None]
        assert (enu - r >= lo - 1e-3).all() and (enu + r <= hi + 1e-3).all(), t["content"]["uri"]
        for c in t.get("children", []):
            clo, chi = box(c)
            assert (clo >= lo - 1e-6).all() and (chi <= hi + 1e-6).all()  # children inside the parent
            walk(c)

    walk(root)


def test_read_ply_skips_elements_before_vertex(tmp_path):
    d = ply.random_splats(3, 0)
    body = ply.write_ply(d, tmp_path / "a.ply").read_bytes()
    head, data = body.split(b"end_header\n", 1)
    head = head.replace(b"element vertex", b"element camera 1\nproperty float fx\nelement vertex")
    (tmp_path / "b.ply").write_bytes(head + b"end_header\n" + struct.pack("<f", 1234.5) + data)
    assert np.array_equal(ply.read_ply(tmp_path / "b.ply"), d)
    head2 = head.replace(b"property float fx", b"property list uchar int ids")
    (tmp_path / "c.ply").write_bytes(head2 + b"end_header\n" + b"\x00" + data)
    with pytest.raises(ValueError, match="vertex"):
        ply.read_ply(tmp_path / "c.ply")


def test_transform_rejects_non_affine_last_row():
    d = ply.random_splats(5, 0)
    m = np.eye(4)
    m[3] = [0.1, 0.2, 0.3, 2.0]
    with pytest.raises(ValueError, match="last row"):
        ops.transform(d, m)
    rt = np.eye(4)
    rt[:3, :3] = rot(2, 90)
    rt[:3, 3] = [10, 20, 0]
    with pytest.raises(ValueError, match="last row"):
        ops.transform(d, rt.T)  # column-major paste


def test_transform_equals_form_takes_a_frame_matrix_with_a_negative_first_number(tmp_path, capsys):
    """J-44e: with a source yaw of 180 degrees golmok-zone frame-matrix --matrix-only prints a matrix whose
    first number is negative; the "=" form of the --matrix help example passes it to transform."""
    from golmok_tools.zone.cli import main as zone_main

    origin = ["--src-origin=37.5633,126.9271,74.5", "--src-yaw", "180", "--matrix-only"]
    assert zone_main(["frame-matrix", str(FIXTURE), *origin]) == 0
    text = capsys.readouterr().out.strip()
    assert text.startswith("-")
    src = ply.write_ply(ply.random_splats(50, 3), tmp_path / "a.ply")
    assert main(["transform", str(src), f"--matrix={text}", "--out", str(tmp_path / "b.ply")]) == 0
    m = np.array([float(v) for v in text.split(",")]).reshape(4, 4)
    assert np.array_equal(ply.read_ply(tmp_path / "b.ply"), ops.transform(ply.read_ply(src), m))


@pytest.mark.skipif(
    sys.version_info >= (3, 13), reason="argparse 3.13+ is not run here or in CI (R248: 3.14 takes the value)"
)
def test_transform_matrix_with_a_negative_first_number_without_equals_exits_2(tmp_path, capsys):
    """J-44e: without "=", argparse of the CI versions (3.11, 3.12) reads "-1,0,…" as an option: transform
    exits 2, names --matrix in the error and writes no output."""
    src = ply.write_ply(ply.random_splats(5, 0), tmp_path / "a.ply")
    out = tmp_path / "b.ply"
    with pytest.raises(SystemExit) as e:
        main(["transform", str(src), "--matrix", "-1,0,0,0,0,-1,0,0,0,0,1,0,0,0,0,1", "--out", str(out)])
    assert e.value.code == 2
    assert "argument --matrix: expected one argument" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize("columns", ["80", "100", "120"])
def test_transform_help_example_is_not_split_by_wrapping(monkeypatch, capsys, columns):
    """J-44e: argparse wraps help text at spaces and after hyphens; the "=" example of the --matrix help
    stays on one line at 80, 100 and 120 columns."""
    monkeypatch.setenv("COLUMNS", columns)
    with pytest.raises(SystemExit) as e:
        main(["transform", "-h"])
    assert e.value.code == 0
    lines = capsys.readouterr().out.splitlines()
    assert sum('예: --matrix="$(golmok-zone frame-matrix … --matrix-only)"' in line for line in lines) == 1

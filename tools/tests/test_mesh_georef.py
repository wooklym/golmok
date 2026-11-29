"""golmok-mesh georef: synthetic Object Capture scene with a known Sim3 (J-40)."""

import csv
import json
import math

import numpy as np
import pytest
from zone_util import make_zone

from golmok_tools.mesh import georef
from golmok_tools.mesh.cli import main as mesh_main
from golmok_tools.mesh.objio import texture_exists
from golmok_tools.zone import transform as zt

SCALE = 1.02
YAW = 35.0
SHIFT = np.array([1500.0, -900.0, 20.0])
GEOID = 25.0  # EXIF altitude above sea level = ellipsoidal height - GEOID in the offset tests

# A box in objcap's own frame (Y-up): 8 corners, 6 faces as quads, one UV per corner, one normal per face.
CORNERS = np.array([[x, y, z] for x in (-4.0, 4.0) for y in (0.0, 3.0) for z in (-2.5, 2.5)])
FACES = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
NORMALS = np.array([[-1, 0, 0], [1, 0, 0], [0, 0, -1], [0, 0, 1], [0, -1, 0], [0, 1, 0]], dtype=float)


def yaw_matrix(deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def truth(p, scale=SCALE, yaw=YAW, shift=SHIFT):
    """Objcap (x, y, z) Y-up -> zone-local through ENU (x, -z, y) and the known Sim3."""
    e = np.column_stack([p[:, 0], -p[:, 2], p[:, 1]])
    return scale * e @ yaw_matrix(yaw).T + shift


def camera_centres(n=24):
    a = np.linspace(0.0, 2 * math.pi, n, endpoint=False)
    return np.column_stack([30 * np.cos(a), 12 + 3 * np.sin(3 * a), 25 * np.sin(a)])


def write_box(folder):
    """Textured box OBJ + MTL + texture, with comments, a group, a vertex colour and CRLF on one line."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "tex").mkdir()
    (folder / "tex" / "box_tex0.png").write_bytes(b"\x89PNG fake")
    (folder / "box.mtl").write_bytes(b"#  Wavefront MTL\n\nnewmtl g0\nKd 1 1 1\nmap_Kd tex/box_tex0.png\n")
    lines = ["#  \n", "#  Wavefront OBJ\n", "mtllib box.mtl\n", "\n", "# 8 vertices\n"]
    for i, (x, y, z) in enumerate(CORNERS):
        tail = " 0.5 0.25 1" if i == 3 else ""
        end = "\r\n" if i == 5 else "\n"
        lines.append(f"v {x:.7g} {y:.7g} {z:.7g}{tail}{end}")
    lines.append("\n# 8 texcoords\n")
    lines += [f"vt {0.1 + 0.1 * i:.7g} {0.9 - 0.1 * i:.7g}\n" for i in range(8)]
    lines += [f"vn {a:g} {b:g} {c:g}\n" for a, b, c in NORMALS]
    lines += ["g g0\n", "usemtl g0\n"]
    lines += [f"f {' '.join(f'{k + 1}/{k + 1}/{j + 1}' for k in q)}\n" for j, q in enumerate(FACES)]
    (folder / "box.obj").write_bytes("".join(lines).encode())
    return folder / "box.obj"


def write_poses(path, centres, extra=None):
    samples = [
        {"sample_id": i, "image": f"IMG_{i:04d}.JPG", "translation": [float(v) for v in c]}
        for i, c in enumerate(centres)
    ]
    samples += extra or []
    path.write_text(json.dumps({"format": georef.FORMAT, "samples": samples}), encoding="utf-8")
    return path


def write_gps(path, zone_local, origin, alt_minus=0.0, names=None):
    lon, lat, h = zt.enu_to_lonlat(zone_local, origin)
    names = names or [f"IMG_{i:04d}.jpg" for i in range(len(zone_local))]
    with open(path, "w", newline="", encoding="utf-8") as fh:
        w = csv.writer(fh)
        w.writerow(["name", "lat", "lon", "alt"])
        for n, a, b, c in zip(names, lat, lon, h, strict=True):
            w.writerow([n, f"{a:.12f}", f"{b:.12f}", f"{c - alt_minus:.6f}"])
    return path


@pytest.fixture
def scene(tmp_path):
    manifest, d = make_zone(tmp_path / "zones", "z_synth_georef_001", size=(4000, 4000))
    o = d["origin"]
    origin = (o["lat"], o["lon"], o["height_ellipsoidal"])
    obj = write_box(tmp_path / "objcap" / "obj")
    centres = camera_centres()
    poses = write_poses(tmp_path / "objcap" / "poses.json", centres)
    gps = write_gps(tmp_path / "gps.csv", truth(centres), origin)
    return {
        "tmp": tmp_path,
        "manifest": manifest,
        "origin": origin,
        "obj": obj,
        "centres": centres,
        "poses": poses,
        "gps": gps,
    }


def run(sc, *extra, gps=None, poses=None, out="out/box.obj"):
    t = sc["tmp"]
    argv = ["georef", "--mesh", str(sc["obj"]), "--poses", str(poses or sc["poses"])]
    argv += ["--gps", str(gps or sc["gps"]), "--manifest", str(sc["manifest"])]
    argv += ["--out", str(t / out), "--report", str(t / "out" / "report.json"), *extra]
    rc = mesh_main(argv)
    rep = json.loads((t / "out" / "report.json").read_text(encoding="utf-8"))
    return rc, rep, t / out


def obj_rows(path, tag):
    rows = [ln.split() for ln in path.read_text(encoding="utf-8").splitlines()]
    return np.array([[float(x) for x in r[1:4]] for r in rows if r and r[0] == tag])


def test_reader_reads_centres_and_counts_samples_without_image(tmp_path):
    extra = [{"sample_id": 9, "translation": [1, 2, 3]}]
    p = write_poses(tmp_path / "poses.json", camera_centres(4), extra=extra)
    cams, no_image = georef.read_objcap_poses(p)
    assert [c.name for c in cams] == ["IMG_0000.JPG", "IMG_0001.JPG", "IMG_0002.JPG", "IMG_0003.JPG"]
    assert no_image == 1
    np.testing.assert_allclose(cams[1].position, camera_centres(4)[1], atol=0)


def test_reader_refuses_wrong_format(tmp_path):
    p = tmp_path / "poses.json"
    p.write_text(json.dumps({"samples": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="format이 'golmok-objcap poses v1'이 아니다: None"):
        georef.read_objcap_poses(p)


def test_reader_refuses_sample_without_translation(tmp_path):
    extra = [{"image": "X.JPG", "translation": [1, 2]}]
    p = write_poses(tmp_path / "poses.json", camera_centres(3), extra=extra)
    with pytest.raises(ValueError, match=r"samples\[3\]에 숫자 3개짜리 translation이 없다"):
        georef.read_objcap_poses(p)


def test_gps_goes_through_the_manifest_transform_with_the_offset(scene):
    from golmok_tools.align.poses import GpsFix
    from golmok_tools.zone import manifest as zm

    want = np.array([[120.0, -45.0, 7.5]])
    lon, lat, h = zt.enu_to_lonlat(want, scene["origin"])
    fix = GpsFix(name="a", lat=float(lat[0]), lon=float(lon[0]), alt=float(h[0]) - GEOID)
    got, used = georef.gps_zone_local([fix], zm.load(scene["manifest"]), GEOID)
    np.testing.assert_allclose(got, want, atol=1e-6)
    assert used[0] == pytest.approx(float(h[0]), abs=1e-9)
    fp = zm.load(scene["manifest"])["footprint_wgs84"]
    turned = zm.new_manifest("z_synth_yaw_001", "exterior", *scene["origin"], fp, yaw_deg=30.0)
    got, _ = georef.gps_zone_local([fix], turned.to_dict(), GEOID)
    np.testing.assert_allclose(got, want @ yaw_matrix(30.0), atol=1e-6)  # zone +x turned 30 deg toward north


def test_obj_lines_follow_the_up_axis_and_need_three_numbers():
    lines = ["v 1 2 3\n", "vn 0 0 1\n", "vt 0.5 0.5\n"]
    out, _, nv, nvn = georef.georef_obj_lines(lines, 2.0, np.eye(3), np.ones(3), "z", "a.obj")
    assert out == ["v 3.000000 5.000000 7.000000\n", "vn 0.000000 0.000000 1.000000\n", "vt 0.5 0.5\n"]
    out, _, _, _ = georef.georef_obj_lines(lines, 2.0, np.eye(3), np.ones(3), "y", "a.obj")
    assert out[:2] == ["v 3.000000 -5.000000 5.000000\n", "vn 0.000000 -1.000000 0.000000\n"]
    assert (nv, nvn) == (1, 1)
    with pytest.raises(ValueError, match="a.obj:2: v 줄에 숫자 3개가 필요하다"):
        georef.georef_obj_lines(["# x\n", "v 1 2\n"], 1.0, np.eye(3), np.zeros(3), "y", "a.obj")


def test_known_sim3_is_recovered_to_a_micrometre(scene):
    rc, rep, out = run(scene)
    assert rc == 0 and rep["status"] == "ok"
    np.testing.assert_allclose(obj_rows(out, "v"), truth(CORNERS), atol=1e-6)
    want_n = np.column_stack([NORMALS[:, 0], -NORMALS[:, 2], NORMALS[:, 1]]) @ yaw_matrix(YAW).T
    np.testing.assert_allclose(obj_rows(out, "vn"), want_n, atol=1e-6)


def test_report_records_the_fit(scene):
    rc, rep, _ = run(scene)
    assert rc == 0
    assert (rep["pairs"], rep["inliers"], rep["outliers"], rep["mode"]) == (24, 24, [], "level")
    assert rep["scale"] == pytest.approx(SCALE, abs=1e-9)
    assert rep["yaw_deg"] == pytest.approx(YAW, abs=1e-7)
    assert rep["tilt_deg"] == 0.0 and rep["reflection"] is False and rep["rotation_det"] == pytest.approx(1.0)
    np.testing.assert_allclose(rep["translation_m"], SHIFT, atol=1e-6)
    assert rep["rmse_m"] < 1e-6 and rep["residual_inliers_m"]["max"] < 1e-6
    m = np.array(rep["matrix_yup_to_zone_row_major"]).reshape(4, 4)
    p = np.array([[1.5, -2.0, 3.25], [-7.0, 4.0, 0.5]])
    np.testing.assert_allclose(p @ m[:3, :3].T + m[:3, 3], truth(p), atol=1e-6)
    assert (rep["vertices"], rep["normals"], rep["warnings"]) == (8, 6, [])
    f3 = rep["full3d_check"]
    assert f3["tilt_deg"] < 1e-6 and f3["scale"] == pytest.approx(SCALE, abs=1e-9)


def test_non_vertex_lines_are_byte_identical_and_textures_resolve(scene):
    rc, _, out = run(scene)
    assert rc == 0
    src = scene["obj"].read_bytes().splitlines(keepends=True)
    dst = out.read_bytes().splitlines(keepends=True)
    assert dst[0].startswith(b"# golmok-mesh georef: poses.json + gps.csv -> zone z_synth_georef_001 (scale")
    assert len(dst) == len(src) + 1
    for a, b in zip(src, dst[1:], strict=True):
        if a.split()[:1] in ([b"v"], [b"vn"]):
            assert a.endswith(b"\r\n") == b.endswith(b"\r\n")
            assert a.split()[4:] == b.split()[4:]
        else:
            assert a == b
    mtl = (out.parent / "box.mtl").read_text(encoding="utf-8").splitlines()
    assert mtl[:4] == ["#  Wavefront MTL", "", "newmtl g0", "Kd 1 1 1"]
    assert texture_exists(out.parent / mtl[4].split(maxsplit=1)[1])


def test_outlier_gps_fixes_are_rejected(scene):
    bad = truth(scene["centres"])
    bad[[2, 9, 17]] += [40.0, -35.0, 0.0]
    gps = write_gps(scene["tmp"] / "gps_bad.csv", bad, scene["origin"])
    rc, rep, out = run(scene, gps=gps)
    assert rc == 0 and (rep["pairs"], rep["inliers"]) == (24, 21)
    assert rep["outliers"] == ["IMG_0002.JPG", "IMG_0009.JPG", "IMG_0017.JPG"]
    assert rep["residual_all_m"]["max"] > 50.0 and rep["residual_inliers_m"]["max"] < 1e-6
    np.testing.assert_allclose(obj_rows(out, "v"), truth(CORNERS), atol=1e-6)
    rc, rep, _ = run(scene, "--inlier-m", "100", gps=gps)
    assert rc == 0 and (rep["inliers"], rep["outliers"], rep["inlier_m"]) == (24, [], 100.0)


def test_level_is_the_default_and_full_3d_follows_tilted_heights(scene):
    tilted = truth(scene["centres"])
    tilted[:, 2] += 0.02 * (tilted[:, 0] - SHIFT[0])
    gps = write_gps(scene["tmp"] / "gps_tilt.csv", tilted, scene["origin"])
    rc, rep, out = run(scene, gps=gps)
    assert rc == 0 and rep["mode"] == "level" and rep["tilt_deg"] == 0.0
    assert rep["full3d_check"]["tilt_deg"] > 1.0
    assert np.ptp(obj_rows(out, "v")[:, 2] - truth(CORNERS)[:, 2]) < 1e-6
    rc, rep3, _ = run(scene, "--full-3d", gps=gps)
    assert rc == 0 and rep3["mode"] == "full-3d" and rep3["tilt_deg"] > 1.0


def test_altitude_offset_moves_height_only(scene):
    low = write_gps(scene["tmp"] / "gps_msl.csv", truth(scene["centres"]), scene["origin"], alt_minus=GEOID)
    rc, rep, out = run(scene, gps=low)
    assert rc == 0 and rep["gps_alt_offset_m"] == 0.0
    d = obj_rows(out, "v") - truth(CORNERS)
    np.testing.assert_allclose(d[:, :2], 0.0, atol=0.01)  # 25 m along the local vertical 1.7 km away
    assert d[:, 2] == pytest.approx(np.full(8, -GEOID), abs=0.01)
    rc, rep, out = run(scene, "--gps-alt-offset", str(GEOID), gps=low)
    assert rc == 0 and rep["gps_alt_offset_m"] == GEOID
    np.testing.assert_allclose(obj_rows(out, "v"), truth(CORNERS), atol=1e-6)
    assert rep["gps_height_used_median_m"] == pytest.approx(float(np.median(zt.enu_to_lonlat(
        truth(scene["centres"]), scene["origin"])[2])), abs=1e-6)  # fmt: skip


def test_mirrored_scene_sets_the_reflection_flag_and_writes_no_obj(scene, capsys):
    mirrored = scene["centres"] * [-1.0, 1.0, 1.0]
    poses = write_poses(scene["tmp"] / "poses_mirror.json", mirrored)
    rc, rep, out = run(scene, poses=poses)
    assert rc == 2 and rep["status"] == "refused" and rep["reflection"] is True
    assert "반사가 필요한 짝이다" in capsys.readouterr().out
    assert not out.exists()


def test_scale_warns_outside_0_9_to_1_1_and_refuses_outside_0_5_to_2(scene, capsys):
    o = scene["origin"]
    gps = write_gps(scene["tmp"] / "gps_125.csv", truth(scene["centres"], scale=1.25), o)
    rc, rep, out = run(scene, gps=gps)
    assert rc == 0 and rep["scale"] == pytest.approx(1.25, abs=1e-9)
    assert "WARN  축척 1.2500이 0.9~1.1 밖이다" in capsys.readouterr().out
    gps = write_gps(scene["tmp"] / "gps_250.csv", truth(scene["centres"], scale=2.5), o)
    rc, rep, out = run(scene, gps=gps, out="out2/box.obj")
    assert rc == 2 and rep["status"] == "refused"
    assert "축척 2.5000이 0.5~2.0 밖이다" in capsys.readouterr().out
    assert not out.exists()


def test_far_mesh_warns_like_reproject(scene, capsys):
    far = truth(scene["centres"], shift=[2600.0, 0.0, 0.0])
    gps = write_gps(scene["tmp"] / "gps_far.csv", far, scene["origin"])
    rc, rep, _ = run(scene, gps=gps)
    assert rc == 0
    assert "WARN  zone 원점에서 2 km 넘게 떨어져 있다" in capsys.readouterr().out


def test_too_few_pairs_and_empty_gps_are_refused(scene, capsys):
    t = scene["tmp"]
    few = write_gps(t / "few.csv", truth(scene["centres"][:2]), scene["origin"])
    argv = ["georef", "--mesh", str(scene["obj"]), "--poses", str(scene["poses"]), "--manifest"]
    argv += [str(scene["manifest"]), "--out", str(t / "o.obj"), "--report", str(t / "r.json")]
    assert mesh_main([*argv, "--gps", str(few)]) == 2
    assert "카메라 ↔ GPS 짝이 2개다(3개 이상 필요)" in capsys.readouterr().out
    (t / "empty.csv").write_text("name,lat,lon,alt\n", encoding="utf-8")
    assert mesh_main([*argv, "--gps", str(t / "empty.csv")]) == 2
    assert "empty.csv: 위도·경도가 있는 GPS 행이 없다" in capsys.readouterr().out
    assert not (t / "o.obj").exists() and not (t / "r.json").exists()


def test_end_to_end_then_chunk_on_the_output(scene, capsys):
    pytest.importorskip("trimesh")
    rc, rep, out = run(scene)
    assert rc == 0
    vdir = scene["manifest"].parent
    assert mesh_main(["chunk", str(out), "--size", "15", "--out", str(vdir / "visual")]) == 0
    doc = json.loads((vdir / "visual" / "chunk_manifest.json").read_text(encoding="utf-8"))
    assert sum(e["tris"] for e in doc["chunks"]) == 12 and doc["missing"] == {"mtl": [], "textures": []}
    lo = np.min([e["bbox_enu"][0] for e in doc["chunks"]], axis=0)
    hi = np.max([e["bbox_enu"][1] for e in doc["chunks"]], axis=0)
    np.testing.assert_allclose([lo, hi], [truth(CORNERS).min(axis=0), truth(CORNERS).max(axis=0)], atol=1e-5)

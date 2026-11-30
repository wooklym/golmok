"""golmok-mesh georef: synthetic Object Capture scene with a known Sim3 (J-40)."""

import csv
import json
import math
import os
import sys
from pathlib import Path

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
# the two far warnings in full (J-40d): georef looks at every output vertex, reproject at Mesh.bounds
GEOREF_FAR = (
    "zone 원점에서 x나 y로 2 km 넘게 떨어진 정점이 있다(높이는 보지 않는다)"
    " — --manifest나 --gps가 맞는지 확인"
)
REPROJECT_FAR = (
    "zone 원점에서 x나 y로 2 km 넘게 떨어진 정점이 있다"
    "(면이 있으면 면이 쓰는 정점만 본다, 높이는 보지 않는다) — --src-crs나 manifest가 맞는지 확인"
)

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
    m = np.array(rep["matrix_input_to_zone_row_major"]).reshape(4, 4)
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
    assert rep["warnings"] == [GEOREF_FAR]
    assert f"WARN  {GEOREF_FAR}\n" in capsys.readouterr().out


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


# -- J-40b: the claimed refusals and warnings, each once (R184) ----------------------------------------


def argv_for(sc, mesh, out, *extra):
    argv = ["georef", "--mesh", str(mesh), "--poses", str(sc["poses"]), "--gps", str(sc["gps"])]
    argv += ["--manifest", str(sc["manifest"]), "--out", str(out), "--report", str(sc["tmp"] / "r.json")]
    return [*argv, *extra]


def test_reader_refuses_a_wrong_format_string_and_samples_that_are_not_a_list(tmp_path):
    p = tmp_path / "poses.json"
    p.write_text(json.dumps({"format": "golmok-objcap poses v2", "samples": []}), encoding="utf-8")
    with pytest.raises(ValueError, match="이 아니다: 'golmok-objcap poses v2'"):
        georef.read_objcap_poses(p)
    p.write_text(json.dumps({"format": georef.FORMAT, "samples": {"image": "a"}}), encoding="utf-8")
    with pytest.raises(ValueError, match="samples 목록이 없다"):
        georef.read_objcap_poses(p)


BAD_T = [[1, 2, 3, 4], [1, float("nan"), 3], [float("inf"), 2, 3], [True, 2, 3], ["1", 2, 3], [10**400, 0, 0]]


@pytest.mark.parametrize("t", BAD_T)
def test_reader_refuses_translations_that_are_not_three_finite_numbers(tmp_path, t):
    p = write_poses(tmp_path / "poses.json", camera_centres(3), extra=[{"image": "X.JPG", "translation": t}])
    with pytest.raises(ValueError, match=r"samples\[3\]에 숫자 3개짜리 translation이 없다"):
        georef.read_objcap_poses(p)


def test_reader_counts_an_empty_image_name_as_without_image(tmp_path):
    extra = [{"image": "", "translation": [1, 2, 3]}]
    p = write_poses(tmp_path / "poses.json", camera_centres(3), extra=extra)
    cams, no_image = georef.read_objcap_poses(p)
    assert (len(cams), no_image) == (3, 1)


def test_crlf_normal_line_keeps_its_ending():
    out, _, _, _ = georef.georef_obj_lines(["vn 0 0 1\r\n"], 1.0, np.eye(3), np.zeros(3), "z", "a.obj")
    assert out == ["vn 0.000000 0.000000 1.000000\r\n"]


def test_same_file_and_missing_altitude_are_refused(scene, capsys):
    before = scene["obj"].read_bytes()
    assert mesh_main(argv_for(scene, scene["obj"], scene["obj"])) == 2
    assert "--out이 입력 메시와 같은 파일이다" in capsys.readouterr().out
    assert scene["obj"].read_bytes() == before
    rows = scene["gps"].read_text(encoding="utf-8").splitlines()
    noalt = [rows[0]] + [r.rsplit(",", 1)[0] + "," for r in rows[1:]]
    (scene["tmp"] / "noalt.csv").write_text("\n".join(noalt) + "\n", encoding="utf-8")
    scene["gps"] = scene["tmp"] / "noalt.csv"
    assert mesh_main(argv_for(scene, scene["obj"], scene["tmp"] / "o.obj")) == 2
    assert "noalt.csv: 짝지은 사진 24장에 고도(alt)가 없다(예: IMG_0000.jpg)" in capsys.readouterr().out
    assert not (scene["tmp"] / "o.obj").exists() and not (scene["tmp"] / "r.json").exists()


def test_warnings_for_samples_without_image_and_missing_texture_and_mtl(scene, capsys):
    poses = write_poses(scene["tmp"] / "p.json", scene["centres"], extra=[{"translation": [0.0, 1.0, 2.0]}])
    (scene["obj"].parent / "tex" / "box_tex0.png").unlink()
    rc, rep, _ = run(scene, poses=poses)
    assert rc == 0 and rep["samples_without_image"] == 1
    assert rep["warnings"][0] == "image 이름이 없는 샘플 1개는 건너뛰었다"
    assert len(rep["warnings"]) == 2 and rep["warnings"][1].startswith("텍스처 없음: ")
    assert "WARN  텍스처 없음: " in capsys.readouterr().out
    (scene["obj"].parent / "box.mtl").unlink()
    rc, rep, _ = run(scene, out="out2/box.obj")
    assert rc == 0 and len(rep["warnings"]) == 1 and rep["warnings"][0].startswith("MTL 없음: ")


def test_outliers_do_not_decide_rmse_full3d_reflection_or_the_vertical_check(scene):
    c = scene["centres"].copy()
    c[[2, 9, 17], 1] += 30.0  # three cameras 30 units higher
    e = np.column_stack([c[:, 0], -c[:, 2], c[:, 1]])  # the camera centres in ENU, as georef sees them
    bad = truth(c)
    z_in = np.delete(bad[:, 2], [2, 9, 17]).mean()
    for i in (2, 9, 17):  # GPS mirrored in x 100 times larger and upside down: they rule any all-pairs sum
        bad[i] = [SHIFT[0] - 100.0 * e[i, 0], SHIFT[1] + 100.0 * e[i, 1], 2 * z_in - bad[i, 2]]
    poses = write_poses(scene["tmp"] / "p_high.json", c)
    rc, rep, out = run(scene, poses=poses, gps=write_gps(scene["tmp"] / "gps_bad.csv", bad, scene["origin"]))
    assert rc == 0 and (rep["inliers"], rep["reflection"], rep["warnings"]) == (21, False, [])
    assert rep["rmse_m"] < 1e-6 and rep["vertical_check"]["upside_down"] is False
    f3 = rep["full3d_check"]
    assert f3["scale"] == pytest.approx(SCALE, abs=1e-9) and f3["tilt_deg"] < 1e-6
    assert georef.needs_reflection(e, bad, True) is True  # the all-pairs checks would refuse
    assert georef.vertical_check(e[:, 2], bad[:, 2], SCALE)["upside_down"] is True
    np.testing.assert_allclose(obj_rows(out, "v"), truth(CORNERS), atol=1e-6)


def test_level_refuses_an_upside_down_input_and_full_3d_refuses_it_as_a_reflection(scene, capsys):
    poses = write_poses(scene["tmp"] / "p_down.json", scene["centres"] * [1.0, -1.0, 1.0])
    rc, rep, out = run(scene, poses=poses)
    assert rc == 2 and rep["status"] == "refused" and rep["reflection"] is False
    vc = rep["vertical_check"]
    assert vc["upside_down"] is True and vc["flipped_rmse_m"] < 1e-6 and vc["rmse_m"] > 4.0
    assert "위아래가 뒤집힌 짝이다(높이 잔차: 뒤집으면 0.000 m, 그대로 " in capsys.readouterr().out
    assert not out.exists()
    rc, rep, out = run(scene, "--full-3d", poses=poses)
    assert rc == 2 and rep["reflection"] is True and rep["vertical_check"] is None
    assert "반사가 필요한 짝이다" in capsys.readouterr().out and not out.exists()


def test_a_weak_negative_height_relation_is_not_refused(scene):
    a = np.linspace(0.0, 2 * math.pi, 24, endpoint=False)
    gps = truth(scene["centres"])
    d = gps[:, 2] - gps[:, 2].mean()
    gps[:, 2] += -1.3 * d + 2.0 * np.cos(5 * a)  # heights go -0.3 times the cameras' plus other noise
    rc, rep, _ = run(scene, gps=write_gps(scene["tmp"] / "gps_weak.csv", gps, scene["origin"]))
    vc = rep["vertical_check"]
    assert rc == 0 and rep["status"] == "ok" and rep["inliers"] == 24
    assert 0.5 * vc["rmse_m"] < vc["flipped_rmse_m"] < vc["rmse_m"] and vc["upside_down"] is False


def test_low_inlier_fraction_warns_below_70_percent(scene, capsys):
    rng = np.random.default_rng(40)
    for k, want in ((8, True), (7, False)):
        bad = truth(scene["centres"])
        bad[:k, :2] += rng.uniform(60.0, 200.0, (k, 2)) * rng.choice([-1.0, 1.0], (k, 2))
        rc, rep, _ = run(scene, gps=write_gps(scene["tmp"] / f"gps_{k}.csv", bad, scene["origin"]))
        assert rc == 0 and rep["inliers"] == 24 - k
        msg = f"inlier {24 - k}/24가 70% 아래다 — GPS·짝·--up·--inlier-m을 확인"
        assert (msg in rep["warnings"]) is want and (f"WARN  {msg}" in capsys.readouterr().out) is want


# J-40c: one zone-local vertex sets a corner; the other two vertices, (5, 5, 0) and (0, 0, 1), keep the
# rest of the box near the origin. Far minimum and maximum corners in x and y, the 1.9 / 2.1 km boundary,
# 2000.5 / 1999.5 m on either side of the 2 km threshold (J-40d),
# a corner 2687 m away whose x and y are both 1.9 km (no warning: x and y are looked at one by one) and a
# height of 2.5 km (no warning: the height is not looked at).
FAR_CASES = [
    ((-2500.0, 0.0, 0.0), True),
    ((2500.0, 0.0, 0.0), True),
    ((-2100.0, 0.0, 0.0), True),
    ((2100.0, 0.0, 0.0), True),
    ((0.0, -2100.0, 0.0), True),
    ((0.0, 2100.0, 0.0), True),
    ((-1900.0, 0.0, 0.0), False),
    ((1900.0, 0.0, 0.0), False),
    ((2000.5, 0.0, 0.0), True),
    ((1999.5, 0.0, 0.0), False),
    ((1900.0, -1900.0, 0.0), False),
    ((0.0, 0.0, 2500.0), False),
]


@pytest.mark.parametrize(("corner", "warns"), FAR_CASES)
def test_far_warning_looks_at_both_corners(scene, capsys, corner, warns):
    same = truth(scene["centres"], scale=1.0, yaw=0.0, shift=np.zeros(3))
    scene["gps"] = write_gps(scene["tmp"] / "gps_id.csv", same, scene["origin"])
    x, y, z = corner  # objcap is Y-up: zone-local (x, y, z) is written as (x, z, -y)
    mesh = scene["tmp"] / "long.obj"
    mesh.write_text(f"v 5 0 -5\nv {x:g} {z:g} {-y:g}\nv 0 1 0\nf 1 2 3\n", encoding="utf-8")
    assert mesh_main(argv_for(scene, mesh, scene["tmp"] / "o" / "long.obj")) == 0
    rep = json.loads((scene["tmp"] / "r.json").read_text(encoding="utf-8"))
    want = [np.minimum(corner, 0.0), np.maximum(corner, [5.0, 5.0, 1.0])]
    np.testing.assert_allclose(rep["bounds_zone_m"], want, atol=1e-5)
    assert rep["warnings"] == ([GEOREF_FAR] if warns else [])
    assert (f"WARN  {GEOREF_FAR}\n" in capsys.readouterr().out) is warns


REPROJECT_CASES = [
    ((-2100.0, 0.0, 0.0), True),
    ((2100.0, 0.0, 0.0), True),
    ((0.0, -2100.0, 0.0), True),
    ((0.0, 2100.0, 0.0), True),
    ((-1900.0, 0.0, 0.0), False),
    ((1900.0, 0.0, 0.0), False),
    ((2000.5, 0.0, 0.0), True),
    ((1999.5, 0.0, 0.0), False),
    ((1900.0, -1900.0, 0.0), False),
    ((0.0, 0.0, 2500.0), False),
]


def reproject_input(tmp_path, local, faces):
    """Write zone-local points as an EPSG:5186 OBJ in.obj (with the face lines); reproject argv, no --out."""
    pyproj = pytest.importorskip("pyproj")
    manifest, d = make_zone(tmp_path / "zones", "z_far_001")
    ecef = zt.enu_to_ecef(zt.from_row_major(d["transform"]), np.array(local))
    lon, lat, h = pyproj.Transformer.from_crs(4978, 4979, always_xy=True).transform(*ecef.T)
    e, n = pyproj.Transformer.from_crs(4326, 5186, always_xy=True).transform(lon, lat)
    rows = "".join(f"v {a:.6f} {b:.6f} {c:.6f}\n" for a, b, c in zip(e, n, h, strict=True))
    (tmp_path / "in.obj").write_text(rows + faces, encoding="utf-8")
    return ["reproject", str(tmp_path / "in.obj"), "--src-crs", "EPSG:5186", "--manifest", str(manifest)]


def reproject_local(tmp_path, local, faces):
    """Run reproject on reproject_input's in.obj with --out out.obj; the return code."""
    return mesh_main([*reproject_input(tmp_path, local, faces), "--out", str(tmp_path / "out.obj")])


@pytest.mark.parametrize(("corner", "warns"), REPROJECT_CASES)
def test_reproject_far_warning_looks_at_both_corners(tmp_path, capsys, corner, warns):
    assert reproject_local(tmp_path, [corner, [5.0, 5.0, 0.0], [0.0, 0.0, 1.0]], "f 1 2 3\n") == 0
    np.testing.assert_allclose(obj_rows(tmp_path / "out.obj", "v")[0], corner, atol=1e-3)
    assert (f"WARN  {REPROJECT_FAR}\n" in capsys.readouterr().out) is warns


def test_reproject_far_warning_looks_at_the_vertices_the_faces_use(tmp_path, capsys):
    far = [2100.0, 0.0, 0.0]  # vertex 1: no face uses it, so neither the range nor the warning sees it
    near = [[5.0, 5.0, 0.0], [0.0, 0.0, 1.0]]
    assert reproject_local(tmp_path, [far, *near, [1.0, 0.0, 0.0]], "f 2 3 4\n") == 0
    np.testing.assert_allclose(obj_rows(tmp_path / "out.obj", "v")[0], far, atol=1e-3)  # still written
    out = capsys.readouterr().out
    assert " ~ [5.0, 5.0, 1.0] → " in out and "WARN  zone" not in out  # the range line: max corner
    assert reproject_local(tmp_path, [far, *near], "") == 0  # no faces: Mesh.bounds takes every vertex
    assert f"WARN  {REPROJECT_FAR}\n" in capsys.readouterr().out


def test_report_matrix_maps_z_up_input_coordinates(scene):
    p = np.array([[1.5, -2.0, 3.25], [-7.0, 4.0, 0.5]])
    c = scene["centres"]
    poses = write_poses(scene["tmp"] / "p_zup.json", np.column_stack([c[:, 0], -c[:, 2], c[:, 1]]))
    rc, rep, _ = run(scene, "--up", "z", poses=poses, out="outz/box.obj")
    assert rc == 0 and rep["up"] == "z"
    m = np.array(rep["matrix_input_to_zone_row_major"]).reshape(4, 4)
    q = np.column_stack([p[:, 0], -p[:, 2], p[:, 1]])  # the same points given z-up
    np.testing.assert_allclose(q @ m[:3, :3].T + m[:3, 3], truth(p), atol=1e-6)


# -- J-40c: boundaries of the checks J-40b added (R192) -----------------------------------------------

# (camera heights, GPS heights, scale, kept, flipped, upside_down), chosen so that the two residuals are
# simple numbers (some inputs, such as 0.6, 0.3 and 1.02, are not exact in binary, hence abs=1e-12): a flat
# set (both residuals 0 — not refused), exactly half (the comparison is strict), 13/27 (just under half), a
# small flip (kept 0.6 m), a skewed set (centred on the mean, not the median) and the scale applied.
VERTICAL_CASES = [
    ([12.0, 12.0, 12.0], [3.0, 3.0, 3.0], 1.02, 0.0, 0.0, False),
    ([7.0, 13.0], [6.0, 4.0], 1.0, 4.0, 2.0, False),
    ([-20.0, 20.0], [7.0, -7.0], 1.0, 27.0, 13.0, True),
    ([0.0, 0.6], [0.3, -0.3], 1.0, 0.6, 0.0, True),
    ([0.0, 0.0, 0.0, 4.0], [0.0, 0.0, 0.0, 4.0], 1.0, 0.0, math.sqrt(12.0), False),
    ([0.0, 2.0], [0.0, 4.0], 2.0, 0.0, 4.0, False),
]


@pytest.mark.parametrize(("src", "dst", "scale", "kept", "flipped", "down"), VERTICAL_CASES)
def test_vertical_check_values_at_its_boundaries(src, dst, scale, kept, flipped, down):
    vc = georef.vertical_check(np.array(src), np.array(dst), scale)
    assert vc["rmse_m"] == pytest.approx(kept, abs=1e-12)
    assert vc["flipped_rmse_m"] == pytest.approx(flipped, abs=1e-12)
    assert vc["upside_down"] is down


def test_flat_camera_and_gps_heights_pass_level(scene):
    c = scene["centres"].copy()
    c[:, 1] = 12.0  # every camera at one objcap height, so both height residuals are the same
    poses = write_poses(scene["tmp"] / "p_flat.json", c)
    gps = write_gps(scene["tmp"] / "g_flat.csv", truth(c), scene["origin"])
    rc, rep, out = run(scene, poses=poses, gps=gps)
    vc = rep["vertical_check"]
    assert rc == 0 and rep["status"] == "ok" and vc["upside_down"] is False
    assert vc["rmse_m"] == vc["flipped_rmse_m"] and vc["rmse_m"] < 1e-5
    np.testing.assert_allclose(obj_rows(out, "v"), truth(CORNERS), atol=1e-5)


INLIER_CASES = [(10, 3, False), (10, 4, True), (100, 30, False), (100, 31, True)]


@pytest.mark.parametrize(("n", "bad", "warns"), INLIER_CASES)
def test_inlier_warning_is_below_70_percent_of_the_pairs(scene, capsys, n, bad, warns):
    rng = np.random.default_rng(n + bad)
    c = camera_centres(n)
    extra = [{"image": "IMG_9999.JPG", "translation": [0.0, 12.0, 0.0]}]  # a camera without a GPS row
    gps = truth(c)
    gps[:bad, :2] += rng.uniform(60.0, 200.0, (bad, 2)) * rng.choice([-1.0, 1.0], (bad, 2))
    poses = write_poses(scene["tmp"] / "p_n.json", c, extra=extra)
    rc, rep, _ = run(scene, poses=poses, gps=write_gps(scene["tmp"] / "g_n.csv", gps, scene["origin"]))
    assert rc == 0 and (rep["samples_used"], rep["pairs"], rep["inliers"]) == (n + 1, n, n - bad)
    msg = f"inlier {n - bad}/{n}가 70% 아래다 — GPS·짝·--up·--inlier-m을 확인"
    assert (msg in rep["warnings"]) is warns and (f"WARN  {msg}" in capsys.readouterr().out) is warns


def test_same_file_check_resolves_a_relative_out_path(scene, capsys, monkeypatch):
    before = scene["obj"].read_bytes()
    monkeypatch.chdir(scene["obj"].parent)
    for out in ("box.obj", "./box.obj", "../obj/box.obj"):
        assert mesh_main(argv_for(scene, scene["obj"], out)) == 2
        assert "--out이 입력 메시와 같은 파일이다" in capsys.readouterr().out
    assert scene["obj"].read_bytes() == before and not (scene["tmp"] / "r.json").exists()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows: os.symlink needs a privilege (J-40d)")
def test_same_file_check_follows_a_symlinked_out_path(scene, capsys):
    before = scene["obj"].read_bytes()
    link = scene["tmp"] / "link.obj"
    try:
        os.symlink(scene["obj"], link)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unavailable")
    assert mesh_main(argv_for(scene, scene["obj"], link)) == 2
    assert "--out이 입력 메시와 같은 파일이다" in capsys.readouterr().out
    assert scene["obj"].read_bytes() == before and link.is_symlink()
    assert not (scene["tmp"] / "r.json").exists()


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_bounds_do_not_include_the_origin(scene, sign):
    same = truth(scene["centres"], scale=1.0, yaw=0.0, shift=np.zeros(3))
    scene["gps"] = write_gps(scene["tmp"] / "gps_id.csv", same, scene["origin"])
    mesh = scene["tmp"] / "away.obj"  # zone-local x 10..12, y -25..-20, z 30..33 (sign -1: all flipped)
    rows = [[10, 30, 20], [12, 31, 21], [11, 33, 25]]  # so a clamp at 0 on any one axis side moves a bound
    mesh.write_text("".join(f"v {sign * a:g} {sign * b:g} {sign * c:g}\n" for a, b, c in rows) + "f 1 2 3\n")
    assert mesh_main(argv_for(scene, mesh, scene["tmp"] / "o" / "away.obj")) == 0
    rep = json.loads((scene["tmp"] / "r.json").read_text(encoding="utf-8"))
    lo, hi = np.array([10.0, -25.0, 30.0]), np.array([12.0, -20.0, 33.0])
    want = [lo, hi] if sign > 0 else [-hi, -lo]
    np.testing.assert_allclose(rep["bounds_zone_m"], want, atol=1e-5)


@pytest.mark.parametrize("how", ["hard link", "symlinked mesh"])
def test_same_file_check_finds_a_hard_link_and_a_symlinked_mesh(scene, capsys, how):
    before = scene["obj"].read_bytes()
    other = scene["tmp"] / "other.obj"
    if how == "symlinked mesh" and sys.platform == "win32":
        pytest.skip("Windows: os.symlink needs a privilege (J-40d)")
    try:  # hard link: --out names the input through a second directory entry; symlink: --mesh does
        if how == "hard link":
            os.link(scene["obj"], other)
        else:
            os.symlink(scene["obj"], other)
    except (OSError, NotImplementedError):
        pytest.skip(f"{how} creation unavailable")
    mesh, out = (scene["obj"], other) if how == "hard link" else (other, scene["obj"])
    assert mesh_main(argv_for(scene, mesh, out)) == 2
    assert f"ERROR --out이 입력 메시와 같은 파일이다: {out}\n" in capsys.readouterr().out
    assert scene["obj"].read_bytes() == before and not (scene["tmp"] / "r.json").exists()


REPROJECT_SAME = ["same path", "relative", "dot-dot", "symlink", "hard link", "symlinked input"]


@pytest.mark.parametrize("how", REPROJECT_SAME)
def test_reproject_refuses_an_out_that_is_the_input(tmp_path, capsys, monkeypatch, how):
    argv = reproject_input(tmp_path, [[1.0, 2.0, 3.0], [5.0, 5.0, 0.0], [0.0, 0.0, 1.0]], "f 1 2 3\n")
    src = tmp_path / "in.obj"
    before = src.read_bytes()
    other = tmp_path / "other.obj"
    if how in ("symlink", "symlinked input") and sys.platform == "win32":
        pytest.skip("Windows: os.symlink needs a privilege (J-40d)")
    try:
        if how == "hard link":
            os.link(src, other)
        elif how in ("symlink", "symlinked input"):
            os.symlink(src, other)
    except (OSError, NotImplementedError):
        pytest.skip(f"{how} creation unavailable")
    monkeypatch.chdir(tmp_path)
    paths = {"same path": src, "relative": Path("in.obj"), "dot-dot": Path("..", tmp_path.name, "in.obj")}
    out = paths.get(how, other)
    if how == "symlinked input":
        argv[1], out = str(other), src
    assert mesh_main([*argv, "--out", str(out)]) == 2
    assert f"ERROR --out이 입력 메시와 같은 파일이다: {out}\n" in capsys.readouterr().out
    assert src.read_bytes() == before and not src.is_symlink()
    assert other.is_symlink() is (how in ("symlink", "symlinked input"))


@pytest.mark.parametrize("sign", [1.0, -1.0])
def test_reproject_range_line_away_from_the_origin(tmp_path, capsys, sign):
    # two decimals on every axis, so a range line rounded to 1 or 0 decimals differs (R214 k18, k19)
    local = sign * np.array([[100.37, 200.84, 30.12], [110.26, 230.48, 35.0], [104.0, 215.0, 42.53]])
    assert reproject_local(tmp_path, local.tolist(), "f 1 2 3\n") == 0
    lo, hi = local.min(axis=0).tolist(), local.max(axis=0).tolist()  # every axis away from 0
    out = capsys.readouterr().out
    assert f"zone-local 범위(m) {lo} ~ {hi} → {tmp_path / 'out.obj'}\n" in out and "WARN" not in out


def test_reader_keeps_large_integers_as_the_nearest_float(tmp_path):
    extra = [{"image": "X.JPG", "translation": [2**53 + 1, 16777217, 10**300]}]
    p = write_poses(tmp_path / "poses.json", camera_centres(3), extra=extra)
    cams, _ = georef.read_objcap_poses(p)
    assert cams[3].position.tolist() == [2.0**53, 16777217.0, 1e300]


def test_a_mirrored_and_upside_down_input_is_refused_as_a_reflection_first(scene, capsys):
    poses = write_poses(scene["tmp"] / "p_both.json", scene["centres"] * [-1.0, -1.0, 1.0])
    rc, rep, out = run(scene, poses=poses)
    assert rc == 2 and rep["reflection"] is True and rep["vertical_check"]["upside_down"] is True
    assert rep["refusal"].startswith("반사가 필요한 짝이다") and not out.exists()
    assert "반사가 필요한 짝이다" in capsys.readouterr().out

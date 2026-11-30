"""golmok-mesh georef: Object Capture OBJ (its own Y-up frame) -> zone-local ENU through camera centres.

    golmok-mesh georef --mesh objcap/obj/baked_mesh_<hash>.obj --poses objcap/poses.json \\
        --gps photos_blurred/_golmok/gps_priors.csv --manifest zones/z_…/v1/manifest.json \\
        --out georef/alley.obj --report georef/report.json [--gps-alt-offset 23.5] [--full-3d]

poses.json is golmok-objcap's "golmok-objcap poses v1" (tools/mac/objcap/README.md §4: Pose.translation is
the camera centre; mesh, poses and points share one frame; +Y is up). Camera centres and the mesh go through
the glTF Y-up rule (x, y, z) -> (x, -z, y) (objio.gltf_to_enu, det +1). GPS fixes (lat, lon, altitude +
--gps-alt-offset = ellipsoidal height) go to zone-local through the manifest transform. align.prior.fit_prior
(RANSAC + Umeyama, seed 0; level = yaw/scale/translation by default) gives s, R, t. Vertices become
s * R * v + t and normals R * n; every other OBJ line is copied byte for byte. The MTL is copied with texture
paths rewritten for the output folder (objio.rewrite_mtl). The scale is baked into the vertices, so a later
golmok-align run (rigid, scale only with --apply-scale) is a rigid refinement.

Refused before any OBJ is written: a pair set that needs a reflection (level: in the horizontal plane,
--full-3d: in 3D); in level mode, inlier heights whose upside-down residual is below half the kept one
(vertical_check, a strict comparison, so a flat pair set with both residuals 0 passes: level keeps +z up, so
a flipped input cannot be fixed by the fit); a scale outside 0.5-2. A level-mode vertical flip is only seen
when the camera heights vary more than the GPS height noise (J-40b). The far warning looks at x and y of
every output vertex (|x| or |y| over 2 km from the zone origin), not at the distance or the height (J-40c).
An --out or --report that is a folder or names the mesh, poses, GPS CSV or manifest is refused before anything
is read or written: golmok-mesh's main calls cli.check_outputs (same_file below) first (J-40e, J-40f).
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path

import numpy as np

from golmok_tools.align import poses as align_poses
from golmok_tools.align import prior

from . import objio

FORMAT = "golmok-objcap poses v1"
SCALE_WARN = (0.9, 1.1)
SCALE_REFUSE = (0.5, 2.0)  # the sanity range fit_prior uses for its RANSAC samples
FAR_M = 2000.0
INLIER_WARN = 0.7  # warn when fewer than 70% of the pairs are RANSAC inliers
FLIP_RATIO = 0.5  # level: refuse when the upside-down height residual is below half the kept one
# objio.gltf_to_enu as a matrix: objcap (x, y, z) Y-up -> ENU (x, -z, y)
YUP_TO_ENU = np.array([[1.0, 0.0, 0.0], [0.0, 0.0, -1.0], [0.0, 1.0, 0.0]])


def _to_enu(a: np.ndarray, up: str) -> np.ndarray:
    if up == "y":
        return objio.gltf_to_enu(a)
    return np.asarray(a, dtype=np.float64)


def read_objcap_poses(path: str | Path) -> tuple[list[align_poses.CameraPose], int]:
    """Camera centres (Pose.translation) by image name, and the number of samples without an image name.

    A translation is three finite JSON numbers. An integer too large for a float is refused; any other
    integer becomes the nearest float64, which rounds above 2**53 as a long JSON float does (J-40c).
    """
    p = Path(path)
    d = json.loads(p.read_text(encoding="utf-8"))
    got = d.get("format") if isinstance(d, dict) else None
    if got != FORMAT:
        raise ValueError(f"{p.name}: format이 {FORMAT!r}이 아니다: {got!r}")
    samples = d.get("samples")
    if not isinstance(samples, list):
        raise ValueError(f"{p.name}: samples 목록이 없다")
    cams: list[align_poses.CameraPose] = []
    no_image = 0
    for i, s in enumerate(samples):
        t = s.get("translation") if isinstance(s, dict) else None
        ok = isinstance(t, list) and len(t) == 3
        ok = ok and all(isinstance(x, int | float) and not isinstance(x, bool) for x in t)
        try:
            ok = ok and all(math.isfinite(x) for x in t)
        except OverflowError:  # a JSON integer too large for a float
            ok = False
        if not ok:
            raise ValueError(f"{p.name}: samples[{i}]에 숫자 3개짜리 translation이 없다")
        name = s.get("image")
        if not isinstance(name, str) or not name:
            no_image += 1
            continue
        cams.append(align_poses.CameraPose(name=name, position=np.array(t, dtype=np.float64)))
    return cams, no_image


def gps_zone_local(
    fixes: list[align_poses.GpsFix], manifest: dict, alt_offset: float
) -> tuple[np.ndarray, np.ndarray]:
    """(N, 3) zone-local m and (N,) ellipsoidal heights used (altitude + alt_offset)."""
    from golmok_tools.zone import transform as zt

    h = np.array([f.alt + alt_offset for f in fixes], dtype=np.float64)
    ecef = np.array([zt.geodetic_to_ecef(f.lat, f.lon, hh) for f, hh in zip(fixes, h, strict=True)])
    return zt.ecef_to_enu(zt.from_row_major(manifest["transform"]), ecef), h


def needs_reflection(src: np.ndarray, dst: np.ndarray, level: bool) -> bool:
    """True if the best orthogonal map between the centred sets is a reflection (Umeyama's sign fix)."""
    k = 2 if level else 3
    xs = src[:, :k] - src[:, :k].mean(axis=0)
    xd = dst[:, :k] - dst[:, :k].mean(axis=0)
    u, _, vt = np.linalg.svd(xd.T @ xs / len(src))
    return bool(np.linalg.det(u) * np.linalg.det(vt) < 0)


def vertical_check(src_z: np.ndarray, dst_z: np.ndarray, scale: float) -> dict:
    """Level mode keeps +z up: RMS height residual as fitted and with the input turned upside down."""
    dzs = scale * (src_z - src_z.mean())
    dz = dst_z - dst_z.mean()
    kept = float(np.sqrt(np.mean((dz - dzs) ** 2)))
    flipped = float(np.sqrt(np.mean((dz + dzs) ** 2)))
    return {"rmse_m": kept, "flipped_rmse_m": flipped, "upside_down": flipped < FLIP_RATIO * kept}


def _stats(x: np.ndarray) -> dict:
    return {
        "median": float(np.median(x)),
        "p90": float(np.percentile(x, 90)),
        "max": float(np.max(x)),
    }


def fit(
    cams_enu: np.ndarray, gps_local: np.ndarray, level: bool, inlier_m: float, up: str
) -> tuple[prior.Similarity, dict]:
    """Similarity camera centres (ENU, objcap units) -> GPS (zone-local m) and the report numbers."""
    sim = prior.fit_prior(cams_enu, gps_local, with_scale=True, inlier_m=inlier_m, level=level)
    res = np.linalg.norm(sim.apply(cams_enu) - gps_local, axis=1)
    inl = sim.inliers
    r = sim.rotation
    m = sim.matrix()
    if up == "y":  # the matrix takes input coordinates (--up), so only a Y-up input goes through YUP_TO_ENU
        m[:3, :3] = m[:3, :3] @ YUP_TO_ENU
    try:
        s3, r3, _ = prior.umeyama(cams_enu[inl], gps_local[inl])
        full3d = {"scale": float(s3), "tilt_deg": float(np.degrees(np.arccos(np.clip(r3[2, 2], -1.0, 1.0))))}
    except (ValueError, np.linalg.LinAlgError):
        full3d = None
    rep = {
        "pairs": len(cams_enu),
        "inliers": int(inl.sum()),
        "scale": float(sim.scale),
        "rmse_m": float(sim.rmse),
        "residual_inliers_m": _stats(res[inl]),
        "residual_all_m": _stats(res),
        "yaw_deg": float(np.degrees(np.arctan2(r[1, 0], r[0, 0]))),
        "tilt_deg": float(np.degrees(np.arccos(np.clip(r[2, 2], -1.0, 1.0)))),
        "translation_m": [float(v) for v in sim.translation],
        "rotation_det": float(np.linalg.det(r)),
        "reflection": needs_reflection(cams_enu[inl], gps_local[inl], level),
        "vertical_check": vertical_check(cams_enu[inl, 2], gps_local[inl, 2], sim.scale) if level else None,
        "full3d_check": full3d,
        "matrix_input_to_zone_row_major": [float(v) for v in m.reshape(16)],
    }
    return sim, rep


def _split(line: str) -> tuple[str, str]:
    body = line.rstrip("\r\n")
    return body, line[len(body) :]


def georef_obj_lines(
    lines: list[str], scale: float, rot: np.ndarray, t: np.ndarray, up: str, name: str
) -> tuple[list[str], np.ndarray, int, int]:
    """New text lines: v -> s R v + t, vn -> R n (both after the up-axis rule), the rest unchanged."""
    out = list(lines)
    idx = {"v": [], "vn": []}
    vals = {"v": [], "vn": []}
    extra = []
    for i, line in enumerate(lines):
        body, _ = _split(line)
        tok = body.split()
        if not tok or tok[0] not in idx:
            continue
        try:
            xyz = [float(x) for x in tok[1:4]]
        except ValueError:
            xyz = []
        if len(xyz) != 3:
            raise ValueError(f"{name}:{i + 1}: {tok[0]} 줄에 숫자 3개가 필요하다")
        idx[tok[0]].append(i)
        vals[tok[0]].append(xyz)
        if tok[0] == "v":
            extra.append(tok[4:])
    v = np.asarray(vals["v"], dtype=np.float64).reshape(-1, 3)
    n = np.asarray(vals["vn"], dtype=np.float64).reshape(-1, 3)
    v_new = scale * (_to_enu(v, up) @ rot.T) + t
    n_new = _to_enu(n, up) @ rot.T
    for i, row, ext in zip(idx["v"], v_new, extra, strict=True):
        end = _split(lines[i])[1]
        out[i] = "v " + " ".join(f"{x:.6f}" for x in row) + "".join(" " + e for e in ext) + end
    for i, row in zip(idx["vn"], n_new, strict=True):
        end = _split(lines[i])[1]
        out[i] = "vn " + " ".join(f"{x:.6f}" for x in row) + end
    return out, v_new, len(idx["v"]), len(idx["vn"])


def _mtllibs(lines: list[str], folder: Path) -> list[Path]:
    libs: list[Path] = []
    for line in lines:
        parts = _split(line)[0].split(maxsplit=1)
        if parts and parts[0] == "mtllib":
            libs += objio._resolve_mtllibs(folder, parts[1] if len(parts) > 1 else "")
    return libs


def same_file(a: Path, b: Path) -> bool:
    """True when both paths exist and name one file: os.path.samefile compares the device and inode numbers
    (on Windows the volume and file index), so the same path, a relative path, a path with '..', a symlink at
    either end and a hard link all count (J-40e). False when either path cannot be stat-ed: it does not exist
    (yet), a part of it is not a folder, or it is not permitted (J-40f)."""
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _write_report(path: Path, rep: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps(rep, indent=2, ensure_ascii=False) + "\n")


def cmd_georef(args) -> int:
    mesh, out, report = Path(args.mesh), Path(args.out), Path(args.report)
    level = not args.full_3d
    cams, no_image = read_objcap_poses(args.poses)
    fixes = align_poses.read_gps_csv(args.gps)
    if not fixes:
        raise ValueError(f"{Path(args.gps).name}: 위도·경도가 있는 GPS 행이 없다")
    pairs = align_poses.join(cams, fixes)
    if len(pairs) < 3:
        raise ValueError(
            f"카메라 ↔ GPS 짝이 {len(pairs)}개다(3개 이상 필요) — poses {len(cams)}장, GPS {len(fixes)}행, "
            "이름(확장자 뺀 stem, 대소문자 무시)으로 짝짓는다"
        )
    no_alt = [f.name for _, f in pairs if f.alt is None]
    if no_alt:
        name = Path(args.gps).name
        raise ValueError(f"{name}: 짝지은 사진 {len(no_alt)}장에 고도(alt)가 없다(예: {no_alt[0]})")
    from golmok_tools.zone import manifest as zm

    manifest = zm.load(args.manifest)
    cams_enu = _to_enu(np.array([c.position for c, _ in pairs]), args.up)
    gps_local, h = gps_zone_local([f for _, f in pairs], manifest, args.gps_alt_offset)
    sim, fitrep = fit(cams_enu, gps_local, level, args.inlier_m, args.up)
    warnings: list[str] = []
    rep = {
        "tool": "golmok-mesh georef",
        "status": "ok",
        "refusal": None,
        "mesh": str(mesh),
        "poses": str(args.poses),
        "gps": str(args.gps),
        "manifest": str(args.manifest),
        "zone_id": manifest.get("zone_id"),
        "out": str(out),
        "up": args.up,
        "mode": "level" if level else "full-3d",
        "inlier_m": args.inlier_m,
        "gps_alt_offset_m": args.gps_alt_offset,
        "samples_used": len(cams),
        "samples_without_image": no_image,
        "gps_rows": len(fixes),
        "gps_height_used_median_m": float(np.median(h)),
        "gps_z_local_median_m": float(np.median(gps_local[:, 2])),
        **fitrep,
        "outliers": sorted(c.name for (c, _), ok in zip(pairs, sim.inliers, strict=True) if not ok),
        "warnings": warnings,
    }
    s = fitrep["scale"]
    vc = fitrep["vertical_check"]
    refusal = None
    if fitrep["reflection"]:
        refusal = "반사가 필요한 짝이다(손잡이 방향이 다르다) — 축(--up)이나 짝이 틀렸을 수 있다"
    elif vc and vc["upside_down"]:
        refusal = (
            f"위아래가 뒤집힌 짝이다(높이 잔차: 뒤집으면 {vc['flipped_rmse_m']:.3f} m,"
            f" 그대로 {vc['rmse_m']:.3f} m) — level은 위쪽을 고치지 않는다: --up이나 poses의 위쪽을 확인"
        )
    elif not SCALE_REFUSE[0] <= s <= SCALE_REFUSE[1]:
        refusal = f"축척 {s:.4f}이 {SCALE_REFUSE[0]}~{SCALE_REFUSE[1]} 밖이다 — 짝이나 단위가 틀렸을 수 있다"
    if refusal:
        rep["status"], rep["refusal"] = "refused", refusal
        _write_report(report, rep)
        raise ValueError(f"{refusal}. OBJ를 쓰지 않았다(리포트 {report})")
    if no_image:
        warnings.append(f"image 이름이 없는 샘플 {no_image}개는 건너뛰었다")
    if not SCALE_WARN[0] <= s <= SCALE_WARN[1]:
        warnings.append(f"축척 {s:.4f}이 {SCALE_WARN[0]}~{SCALE_WARN[1]} 밖이다 — 짝·GPS·--up을 확인")
    if fitrep["inliers"] < INLIER_WARN * fitrep["pairs"]:
        warnings.append(
            f"inlier {fitrep['inliers']}/{fitrep['pairs']}가 {INLIER_WARN:.0%} 아래다"
            " — GPS·짝·--up·--inlier-m을 확인"
        )

    with open(mesh, encoding="utf-8", errors="surrogateescape", newline="") as fh:
        lines = fh.readlines()
    new, v_new, nv, nvn = georef_obj_lines(lines, s, sim.rotation, sim.translation, args.up, mesh.name)
    for lib in _mtllibs(lines, mesh.parent):
        if not lib.is_file():
            warnings.append(f"MTL 없음: {lib} — 결과 OBJ에 머티리얼·텍스처가 없다")
            continue
        dst = out.parent / os.path.relpath(lib, mesh.parent.resolve())
        if lib.resolve() != dst.resolve():
            for tex in objio.rewrite_mtl(lib, dst):
                if not objio.texture_exists(tex):
                    warnings.append(f"텍스처 없음: {tex}")
    lo = v_new.min(axis=0) if nv else np.zeros(3)
    hi = v_new.max(axis=0) if nv else np.zeros(3)
    if np.abs(np.concatenate([lo[:2], hi[:2]])).max() > FAR_M:
        warnings.append(
            "zone 원점에서 x나 y로 2 km 넘게 떨어진 정점이 있다(높이는 보지 않는다)"
            " — --manifest나 --gps가 맞는지 확인"
        )
    head = (
        f"# golmok-mesh georef: {Path(args.poses).name} + {Path(args.gps).name} -> zone {rep['zone_id']}"
        f" (scale {s:.6f}, yaw {fitrep['yaw_deg']:.4f} deg, {rep['mode']})\n"
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", errors="surrogateescape", newline="") as fh:
        fh.write(head + "".join(new))
    rep["vertices"], rep["normals"] = nv, nvn
    rep["bounds_zone_m"] = [lo.tolist(), hi.tolist()]
    _write_report(report, rep)
    print(
        f"georef: 짝 {fitrep['pairs']} · inlier {fitrep['inliers']} · 축척 {s:.4f}"
        f" · RMSE {fitrep['rmse_m']:.3f} m · yaw {fitrep['yaw_deg']:.2f}° · {rep['mode']}"
    )
    r = fitrep["residual_inliers_m"]
    tilt3 = fitrep["full3d_check"]["tilt_deg"] if fitrep["full3d_check"] else float("nan")
    print(
        f"잔차(inlier) 중앙값 {r['median']:.3f} · p90 {r['p90']:.3f} · 최대 {r['max']:.3f} m"
        f" · 3D 맞춤 기울기 {tilt3:.3f}°"
    )
    print(
        f"GPS 타원체고 중앙값 {rep['gps_height_used_median_m']:.3f} m(고도 + {args.gps_alt_offset:g})"
        f" · zone-local z 중앙값 {rep['gps_z_local_median_m']:.3f} m"
    )
    for w in warnings:
        print(f"WARN  {w}")
    print(f"zone-local 범위(m) {np.round(lo, 2).tolist()} ~ {np.round(hi, 2).tolist()} → {out}")
    return 0


def add_georef_parser(sub) -> None:
    p = sub.add_parser(
        "georef", help="Object Capture OBJ(자체 Y-up 좌표) → zone-local: 카메라 중심 ↔ GPS 유사변환(UV 보존)"
    )
    p.add_argument("--mesh", required=True, type=Path, help="Object Capture OBJ(poses.json과 같은 실행)")
    p.add_argument("--poses", required=True, type=Path, help="golmok-objcap poses.json(poses v1)")
    p.add_argument("--gps", required=True, type=Path, help="gps_priors.csv (name, lat, lon, alt)")
    p.add_argument("--manifest", required=True, type=Path, help="zone manifest.json (transform)")
    p.add_argument("--out", required=True, type=Path, help="zone-local OBJ (MTL은 같은 폴더에)")
    p.add_argument("--report", required=True, type=Path, help="맞춤 결과 JSON")
    p.add_argument("--up", choices=["y", "z"], default="y", help="입력 축: y(Object Capture, 기본) 또는 z")
    p.add_argument(
        "--gps-alt-offset",
        type=float,
        default=0.0,
        help="GPS 고도 + 이 값 = 타원체고(m). EXIF GPSAltitude는 해발 기준이면 그곳의 지오이드고",
    )
    p.add_argument("--inlier-m", type=float, default=8.0, help="RANSAC inlier 거리(m)")
    p.add_argument("--full-3d", action="store_true", help="기울기도 맞춤(기본: 위쪽을 믿고 yaw·축척·이동만)")
    p.set_defaults(func=cmd_georef)

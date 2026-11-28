"""J-39: check a golmok-objcap ``colmap`` export against its poses.json (a CI script, not a pytest module).

usage: python -I objcap_colmap_check.py <poses.json> <colmap dir>

stdout: one fixed verdict line per check (``OK ...`` / ``FAIL ...``), then ``RESULT PASS`` (exit 0) or
``RESULT FAIL`` (exit 1). Exit 2: usage or read error. The measured differences go to stderr (log only).

The formula is the one Colmap.swift and tools/mac/objcap/README.md section 5 state:
R_w2c = (R_pose * diag(1, -1, -1))^T and t_w2c = -R_w2c * C with C = translation. This script reads the
COLMAP text model with its own reader (standard library only), rebuilds the camera centre -R(q)^T * t and
compares the rotation through the matrix R(q), so q and -q both pass. It checks the conversion formula only:
lens distortion, point tracks and splat-trainer acceptance are not checked here.
"""

from __future__ import annotations

import json
import math
import sys
from pathlib import Path

ROTATION_TOL = 1e-9
CENTER_TOL = 1e-6
INTRINSICS_TOL = 1e-9
FLIP = (1.0, -1.0, -1.0)


def valid_samples(poses: dict) -> list[dict]:
    """The samples Colmap.swift converts (the fields its guard needs), in file order."""
    out = []
    for s in poses.get("samples", []):
        t, m, k = s.get("translation"), s.get("transform_matrix_rows"), s.get("intrinsics_rows")
        info = s.get("image_file_info")
        if (
            isinstance(s.get("image"), str)
            and isinstance(t, list)
            and len(t) == 3
            and isinstance(m, list)
            and len(m) == 4
            and isinstance(k, list)
            and len(k) == 3
            and isinstance(info, dict)
            and isinstance(info.get("pixel_width"), int)
            and isinstance(info.get("pixel_height"), int)
        ):
            out.append(s)
    return out


def read_cameras(path: Path) -> dict[int, tuple[str, int, int, list[float]]]:
    cams = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        f = line.split()
        cams[int(f[0])] = (f[1], int(f[2]), int(f[3]), [float(x) for x in f[4:]])
    return cams


def read_images(path: Path) -> dict[int, tuple[list[float], list[float], int, str, str]]:
    """COLMAP images.txt: an image line, then its POINTS2D line (read as is, may be empty)."""
    images = {}
    lines = path.read_text(encoding="utf-8").splitlines()
    i = 0
    while i < len(lines):
        line = lines[i].strip()
        i += 1
        if not line or line.startswith("#"):
            continue
        f = line.split()
        points = lines[i].strip() if i < len(lines) else "(missing)"
        i += 1
        q = [float(x) for x in f[1:5]]
        t = [float(x) for x in f[5:8]]
        images[int(f[0])] = (q, t, int(f[8]), " ".join(f[9:]), points)
    return images


def count_points(path: Path) -> int:
    lines = path.read_text(encoding="utf-8").splitlines()
    return sum(1 for x in lines if x.strip() and not x.startswith("#"))


def quat_to_matrix(q: list[float]) -> list[list[float]]:
    w, x, y, z = q
    return [
        [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
        [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
        [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
    ]


def expected_w2c(rows: list[list[float]]) -> list[list[float]]:
    # (R_pose * F)^T: element [i][j] = R_pose[j][i] * F[i]
    return [[rows[j][i] * FLIP[i] for j in range(3)] for i in range(3)]


def check(poses_path: Path, model: Path) -> tuple[list[str], list[str]]:
    samples = valid_samples(json.loads(poses_path.read_text(encoding="utf-8")))
    cams = read_cameras(model / "cameras.txt")
    images = read_images(model / "images.txt")
    n_points = count_points(model / "points3D.txt")
    out: list[str] = []
    err: list[str] = []
    ids = list(range(1, len(samples) + 1))

    def verdict(ok: bool, label: str) -> None:
        out.append(("OK " if ok else "FAIL ") + label)

    verdict(sorted(images) == ids, "images")
    for i, s in zip(ids, samples, strict=True):
        img = images.get(i)
        if img is None:
            verdict(False, f"image {i} {s['image']}")
            verdict(False, f"rotation {i}")
            verdict(False, f"center {i}")
            continue
        q, t, cam_id, name, points = img
        verdict(name == s["image"] and cam_id == i and points == "", f"image {i} {s['image']}")
        norm = math.sqrt(sum(v * v for v in q))
        r = quat_to_matrix([v / norm for v in q])
        r_exp = expected_w2c(s["transform_matrix_rows"])
        d_rot = max(abs(r[a][b] - r_exp[a][b]) for a in range(3) for b in range(3))
        err.append(f"rotation {i} max_abs_diff {d_rot!r} quat_norm_minus_1 {norm - 1.0!r}")
        verdict(d_rot <= ROTATION_TOL and abs(norm - 1.0) <= ROTATION_TOL, f"rotation {i}")
        c = [-sum(r[b][a] * t[b] for b in range(3)) for a in range(3)]
        d_c = max(abs(c[a] - s["translation"][a]) for a in range(3))
        err.append(f"center {i} max_abs_diff {d_c!r}")
        verdict(d_c <= CENTER_TOL, f"center {i}")
    for i, s in zip(ids, samples, strict=True):
        cam = cams.get(i)
        k, info = s["intrinsics_rows"], s["image_file_info"]
        want = [k[0][0], k[1][1], k[0][2], k[1][2]]
        ok = (
            cam is not None
            and cam[:3] == ("PINHOLE", info["pixel_width"], info["pixel_height"])
            and len(cam[3]) == 4
            and all(abs(a - b) <= INTRINSICS_TOL for a, b in zip(cam[3], want, strict=True))
        )
        verdict(ok, f"camera {i}")
    verdict(sorted(cams) == ids, "cameras")
    verdict(n_points == 0, "points")
    out.append("RESULT " + ("PASS" if all(x.startswith("OK ") for x in out) else "FAIL"))
    return out, err


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: objcap_colmap_check.py <poses.json> <colmap dir>", file=sys.stderr)
        return 2
    try:
        out, err = check(Path(argv[0]), Path(argv[1]))
    except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
        print(f"objcap_colmap_check: cannot read input: {e!r}", file=sys.stderr)
        return 2
    for line in err:
        print(line, file=sys.stderr)
    print("\n".join(out))
    return 0 if out[-1] == "RESULT PASS" else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

"""golmok-zone frame-matrix: the 4x4 that moves a source ENU frame into a zone's zone-local frame (J-44).

A COLMAP model aligned with `colmap model_aligner --alignment_type enu` (Mac path D-023, mac-recon M3)
is in an ENU frame whose origin is one GPS location (J-30a: the first line of the reference file), as is
the splat trained on it. This prints the row-major matrix that `golmok-splat transform --matrix` takes:

    zone-local = inverse(zone transform) @ (source ENU -> ECEF)

    golmok-zone frame-matrix zones/z_.../v1/manifest.json --src-origin 37.5621,126.9251,73.2
    golmok-splat transform splat.ply --out splat_zone.ply \\
        --matrix="$(golmok-zone frame-matrix zones/z_.../v1/manifest.json --src-origin ... --matrix-only)"

Both frames are rigid, so the matrix is a rotation and a translation (no scale). --src-origin is
latitude, longitude and ellipsoidal height of the source origin; an EXIF GPS altitude is usually above
sea level, so the height passed here is that altitude plus the geoid offset (as golmok-mesh georef
--gps-alt-offset). --src-yaw turns the source x axis from east toward north, as a zone yaw does.

The 20 km limit is the straight-line (3D) distance between the two origins, height included. The refusal
prints that distance rounded up to the metre, so a refused distance never reads as the limit itself
(20000.4 m prints as 20.001 km; J-44d). Join a value that starts with "-" to its option with "=":
--src-origin=-33.9,151.2,10, --src-yaw=-1e-3, --matrix="$(...)". That form always works; without "=",
whether argparse reads such a value as an option depends on the value and on the Python version
(J-44c, J-44d).
"""

from __future__ import annotations

import argparse
import json
import math

import numpy as np

from . import manifest as zm
from . import transform

SCHEMA = "golmok-frame-matrix/1"
MAX_DIST_M = 20_000.0  # a source origin farther than this from the zone origin is refused


def parse_origin(text: str) -> tuple[float, float, float]:
    try:
        vals = [float(v) for v in text.split(",")]
    except ValueError:
        raise argparse.ArgumentTypeError(f"--src-origin: not a list of numbers: {text!r}") from None
    if len(vals) != 3:
        raise argparse.ArgumentTypeError(f"--src-origin: needs lat,lon,h (3 values): {text!r}")
    return vals[0], vals[1], vals[2]


def frame_matrix(zone_t: np.ndarray, src_origin, src_yaw_deg: float = 0.0) -> np.ndarray:
    """4x4 source ENU (origin src_origin = lat, lon, h; x turned by src_yaw_deg) -> zone-local."""
    lat, lon, h = (float(v) for v in src_origin)
    yaw = float(src_yaw_deg)
    if not all(math.isfinite(v) for v in (lat, lon, h, yaw)):
        raise ValueError(f"source origin {lat}, {lon}, {h} or yaw {yaw} is not finite")
    if not (-90.0 <= lat <= 90.0 and -180.0 <= lon <= 180.0):
        raise ValueError(f"source origin lat {lat} lon {lon} is out of range")
    src = transform.zone_transform(lat, lon, h, yaw)
    dist = float(np.linalg.norm(src[:3, 3] - zone_t[:3, 3]))
    if dist > MAX_DIST_M:
        raise ValueError(
            f"source origin is {(math.ceil(dist) if math.isfinite(dist) else dist) / 1000.0:.3f} km"
            " from the zone origin in 3D "
            f"(limit {MAX_DIST_M / 1000.0:.0f} km); check the lat,lon order and the height"
        )
    return transform.rigid_inverse(zone_t) @ src


def rotation_deg(m: np.ndarray) -> float:
    """Angle of the rotation part, from atan2(sin, cos) so that small angles keep their digits."""
    r = m[:3, :3]
    s = 0.5 * math.hypot(r[2, 1] - r[1, 2], r[0, 2] - r[2, 0], r[1, 0] - r[0, 1])
    c = 0.5 * (float(np.trace(r)) - 1.0)
    return math.degrees(math.atan2(s, c))


def matrix_text(m: np.ndarray) -> str:
    """16 numbers, row-major, comma-separated, each repr() so float() reads back the same double."""
    return ",".join(repr(v) for v in transform.to_row_major(m))


def report(d: dict, src_origin, src_yaw_deg: float = 0.0) -> dict:
    zone_t = transform.from_row_major(d["transform"])
    m = frame_matrix(zone_t, src_origin, src_yaw_deg)
    return {
        "schema": SCHEMA,
        "zone_id": d["zone_id"],
        "src_origin": [float(v) for v in src_origin],
        "src_yaw_deg": float(src_yaw_deg),
        "matrix_row_major": transform.to_row_major(m),
        "rotation_deg": rotation_deg(m),
        "translation_m": [float(v) for v in m[:3, 3]],
    }


def cmd_frame_matrix(args) -> int:
    d = zm.load(args.manifest)
    rep = report(d, args.src_origin, args.src_yaw)
    m = transform.from_row_major(rep["matrix_row_major"])
    if args.matrix_only:
        print(matrix_text(m))
        return 0
    if args.json:
        print(json.dumps(rep, indent=2))
        return 0
    lat, lon, h = rep["src_origin"]
    t = rep["translation_m"]
    print(
        f"frame-matrix: source ENU at lat {lat:.9f} lon {lon:.9f} h {h:.3f} yaw {rep['src_yaw_deg']:.3f}"
        f" -> zone-local of {rep['zone_id']}"
    )
    print(f"matrix {matrix_text(m)}")
    print(f"rotation_deg {rep['rotation_deg']:.6f}")
    print(f"translation_m {t[0]:.3f} {t[1]:.3f} {t[2]:.3f}")
    return 0


def add_subparser(sub) -> None:
    p = sub.add_parser(
        "frame-matrix",
        help="source ENU 프레임 → zone-local 4x4(행 우선, golmok-splat transform --matrix용)",
    )
    p.add_argument("manifest")
    p.add_argument(
        "--src-origin",
        required=True,
        type=parse_origin,
        help="예: --src-origin=-33.9,151.2,10 — lat,lon,h (타원체고 m); -로 시작하는 값은 이 = 꼴로(늘 된다)",
    )
    p.add_argument(
        "--src-yaw",
        type=float,
        default=0.0,
        help="예: --src-yaw=-1e-3 — source +x의 방향, 동쪽에서 반시계(도);"
        " -로 시작하는 값은 이 = 꼴로(늘 된다)",
    )
    g = p.add_mutually_exclusive_group()
    g.add_argument(
        "--matrix-only",
        action="store_true",
        help='예: golmok-splat transform --matrix="$(…)" — 16개 숫자 한 줄만(쉼표);'
        " 첫 수가 음수일 수 있으니 이 = 꼴로",
    )
    g.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_frame_matrix)

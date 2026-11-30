"""Camera poses (RealityScan CSV export) joined with per-photo GPS (golmok-blur gps_priors.csv).

RealityScan "Internal/External camera parameters" CSV header [2차: community importers]:
    #name,x,y,alt,yaw,pitch,roll,f,px,py,k1,k2,k3,k4,t1,t2
Only name and x, y, alt (position in the project's coordinate system) are used here; the rotation
columns are not needed for the position prior. Georeferenced projects export grid coordinates.

COLMAP text model images.txt (Mac path, D-023; https://colmap.github.io/format.html): camera centres
-R^T t from the world-to-camera pose, read by read_colmap_images_txt (golmok-align --poses-format colmap).
"""

from __future__ import annotations

import csv
import re
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

# COLMAP's own comment line, e.g. "# Number of images: 67, mean observations per image: 2516.1"
_IMAGE_COUNT = re.compile(r"#\s*Number of images:\s*([0-9]+)")


@dataclass
class CameraPose:
    name: str
    position: np.ndarray  # (3,) in the scan's coordinate system (zone-local when not georeferenced)


@dataclass
class GpsFix:
    name: str
    lat: float
    lon: float
    alt: float | None  # EXIF GPSAltitude (usually above sea level)


def _stem(name: str) -> str:
    return Path(name).stem.lower()


def _num(row: dict, *keys: str) -> float | None:
    for k in keys:
        for cand in (k, k.upper(), k.capitalize()):
            if cand in row and row[cand] not in (None, ""):
                try:
                    return float(row[cand])
                except ValueError:
                    return None
    return None


def read_realityscan_csv(path: str | Path) -> list[CameraPose]:
    """Parse the RealityScan camera CSV. The header may start with '#'; extra columns are ignored."""
    text = Path(path).read_text(encoding="utf-8-sig")
    lines = [ln for ln in text.splitlines() if ln.strip()]
    if not lines:
        return []
    header = lines[0].lstrip("#").strip()
    reader = csv.DictReader([header] + lines[1:])
    poses = []
    for row in reader:
        row = {k.strip(): (v.strip() if isinstance(v, str) else v) for k, v in row.items() if k}
        name = row.get("name") or row.get("Name") or row.get("#name")
        x, y = _num(row, "x"), _num(row, "y")
        z = _num(row, "alt", "z")
        if name is None or x is None or y is None or z is None:
            continue
        poses.append(CameraPose(name=name, position=np.array([x, y, z], dtype=np.float64)))
    return poses


def read_gps_csv(path: str | Path) -> list[GpsFix]:
    """golmok-blur gps_priors.csv (name, lat, lon, alt) or any CSV with those columns."""
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    fixes = []
    for row in rows:
        lat, lon = _num(row, "lat", "latitude"), _num(row, "lon", "longitude")
        if lat is None or lon is None:
            continue
        fixes.append(GpsFix(name=row.get("name", ""), lat=lat, lon=lon, alt=_num(row, "alt", "altitude")))
    return fixes


def join(poses: list[CameraPose], fixes: list[GpsFix]) -> list[tuple[CameraPose, GpsFix]]:
    """Match by file stem (case-insensitive; extension differences such as DNG vs TIF are ignored)."""
    by_stem = {_stem(f.name): f for f in fixes}
    return [(p, by_stem[_stem(p.name)]) for p in poses if _stem(p.name) in by_stem]


def _quat_wxyz_to_rot(qw: float, qx: float, qy: float, qz: float) -> np.ndarray:
    """Hamilton quaternion, scalar first (COLMAP/Eigen order) -> 3x3 rotation. q is normalised first."""
    q = np.array([qw, qx, qy, qz], dtype=np.float64)
    n = float(np.linalg.norm(q))
    if not np.isfinite(n) or n < 1e-12:
        raise ValueError(f"quaternion norm {n} is not usable")
    w, x, y, z = q / n
    return np.array(
        [
            [1 - 2 * (y * y + z * z), 2 * (x * y - w * z), 2 * (x * z + w * y)],
            [2 * (x * y + w * z), 1 - 2 * (x * x + z * z), 2 * (y * z - w * x)],
            [2 * (x * z - w * y), 2 * (y * z + w * x), 1 - 2 * (x * x + y * y)],
        ]
    )


def read_colmap_images_txt(path: str | Path) -> list[CameraPose]:
    """Camera centres from a COLMAP text model images.txt.

    Each image is a header line IMAGE_ID QW QX QY QZ TX TY TZ CAMERA_ID NAME followed by exactly one
    POINTS2D line, which is empty when the image has no keypoints, so the line after a header is always
    consumed whatever it holds. '#' lines and blank lines where a header is expected are skipped.
    (QW, QX, QY, QZ, TX, TY, TZ) is world-to-camera, so the centre is C = -R^T t. NAME is the fields
    from the tenth on, joined by one space (how COLMAP itself treats spaces in names is unverified).
    A broken file (a header without its POINTS2D line) would shift the pairs, so: IMAGE_ID and CAMERA_ID
    must be unsigned integers in ASCII digits (str.isdigit alone also takes non-ASCII digits such as
    U+00B2; COLMAP writes plain decimal), a POINTS2D line must hold a multiple of three values (only the
    count is checked, not the values; a header on the last line counts as having an empty POINTS2D
    line), and when the file has COLMAP's '# Number of images: N' comment (golmok-objcap does not write
    it) N must equal the images read, N = 0 included; only the first such comment counts, at any
    header position (COLMAP writes it before the first image), and N is read from ASCII digits only,
    like the IDs, up to Python's int string limit (sys.get_int_max_str_digits(): 4300 digits by default
    on Python 3.11 and 3.12, leading zeros included); a longer N is refused with its file and line
    instead of int()'s own error. The comment is matched case-sensitively and may be indented (an
    indented '# Number of images: 3' counts; '# number of images: 3' is an ordinary comment). Only the
    start is matched: '# Number of images: 3abc' counts as 3 (text right after the digits is not checked;
    COLMAP writes ', mean observations per image: ...' there), and the indent and the gaps after '#' and
    after the colon may be any whitespace, Unicode included (str.strip and the re whitespace class: a tab
    indent or a no-break space after '#' counts). The line right after an image header is that image's
    POINTS2D line, so a count comment there is not read as a count: it is taken as POINTS2D values
    (refused unless their number is a multiple of three). The IDs are checked after the seven pose values
    are parsed and before the camera centre. The file is read as utf-8-sig like read_realityscan_csv, so
    a UTF-8 byte order mark (neither COLMAP nor golmok-objcap writes one) is dropped instead of breaking
    the first line.
    """
    p = Path(path)
    lines = p.read_text(encoding="utf-8-sig").splitlines()
    out: list[CameraPose] = []
    expected: int | None = None
    i = 0
    while i < len(lines):
        s = lines[i].strip()
        if not s or s.startswith("#"):
            m = _IMAGE_COUNT.match(s)
            if m and expected is None:
                try:
                    expected = int(m.group(1))
                except ValueError as e:  # more digits than sys.get_int_max_str_digits() (Python 3.11+)
                    raise ValueError(
                        f"{p}:{i + 1}: the image count has {len(m.group(1))} digits, "
                        f"more than Python's int string limit of {sys.get_int_max_str_digits()}"
                    ) from e
            i += 1
            continue
        tok = s.split()
        if len(tok) < 10:
            raise ValueError(
                f"{p}:{i + 1}: image header needs 10 fields "
                f"(IMAGE_ID QW QX QY QZ TX TY TZ CAMERA_ID NAME), got {len(tok)}"
            )
        try:
            qw, qx, qy, qz, tx, ty, tz = (float(v) for v in tok[1:8])
            rot = _quat_wxyz_to_rot(qw, qx, qy, qz)
        except ValueError as e:
            raise ValueError(f"{p}:{i + 1}: {e}") from e
        if not (tok[0].isdigit() and tok[8].isdigit() and (tok[0] + tok[8]).isascii()):
            raise ValueError(
                f"{p}:{i + 1}: IMAGE_ID and CAMERA_ID must be unsigned ASCII integers, "
                f"got {tok[0]!r} and {tok[8]!r} "
                "(a POINTS2D line read as an image header?)"
            )
        centre = -rot.T @ np.array([tx, ty, tz], dtype=np.float64)
        if not np.all(np.isfinite(centre)):
            raise ValueError(f"{p}:{i + 1}: camera centre is not finite")
        pts = lines[i + 1].split() if i + 1 < len(lines) else []
        if len(pts) % 3:
            raise ValueError(
                f"{p}:{i + 2}: POINTS2D line has {len(pts)} values, not X Y POINT3D_ID triples "
                "(an image header without its POINTS2D line?)"
            )
        out.append(CameraPose(name=" ".join(tok[9:]), position=centre))
        i += 2  # this image's POINTS2D line (may be empty)
    if expected is not None and expected != len(out):
        raise ValueError(
            f"{p}: the header says {expected} images but {len(out)} were read (a truncated or edited file?)"
        )
    return out


def colmap_images_path(path: str | Path) -> Path:
    """images.txt itself, or a COLMAP model folder that holds it. A folder with only images.bin is refused."""
    p = Path(path)
    if not p.is_dir():
        return p
    if (p / "images.txt").is_file():
        return p / "images.txt"
    if (p / "images.bin").is_file():
        raise ValueError(
            f"{p} has images.bin but no images.txt; convert it first: "
            f"mkdir -p {p}_txt && colmap model_converter "
            f"--input_path {p} --output_path {p}_txt --output_type TXT"
        )
    raise ValueError(f"{p} has no images.txt")

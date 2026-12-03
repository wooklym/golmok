"""Spawn candidates for a basemap level: open ground spots (no building over them, a clear radius
around them, on a terrain tile) nearest a chosen point - the lat,lon that
`tools/ue/import-basemap.sh --spawn` takes (play plan P4). Picking the spot that looks most like the
neighbourhood stays a person's (or Opus's) choice; this lists spots where a PlayerStart stands on
the ground and not on a roof.

    golmok-basemap spawn-candidates ~/golmok_basemap/yeonnam --near 37.5637,126.9244 --count 5

Reads the build output only (manifest.json and tiles/b_*.glb). The building GLBs store
(east, up, -north) in the area's ENU frame (gltf.py), so every triangle seen from above is part of a
building footprint. A grid of `cell` m over the terrain tiles marks the cells whose centre lies in a
footprint; a cell is a candidate when the distance from its centre to the nearest marked cell
centre is at least `clearance` m. Candidates are ranked by distance to the near point (default:
the area origin), each at least `spacing` m from those ranked before it.

J-55: each spot also gets a facing - the compass heading (0 north, 90 east, in steps of 5 degrees)
of its longest clear sight line over the same grid (no footprint cell, on a terrain tile, up to
`reach` m; ties go to the smaller heading) - so that the printed --spawn line starts the player
looking down the street, not at a wall. Whether that view looks right stays a person's (or Opus's)
judgement.
"""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

import numpy as np
from pyproj import CRS, Transformer
from scipy.ndimage import distance_transform_edt

from .geo import EnuFrame

FLOAT, UINT16, UINT32 = 5126, 5123, 5125


def glb_triangles(path: Path) -> np.ndarray:
    """Every triangle of a GLB written by gltf.write_glb, as (T, 3, 3) ENU metres (east, north, up)."""
    data = Path(path).read_bytes()
    magic, _version, _length = struct.unpack_from("<III", data, 0)
    if magic != 0x46546C67:
        raise ValueError(f"{path}: not a GLB file")
    jlen = struct.unpack_from("<I", data, 12)[0]
    gltf = json.loads(data[20 : 20 + jlen])
    blen = struct.unpack_from("<I", data, 20 + jlen)[0]
    blob = data[28 + jlen : 28 + jlen + blen]
    acc, views = gltf.get("accessors", []), gltf.get("bufferViews", [])

    def read(i: int) -> np.ndarray:
        a = acc[i]
        v = views[a["bufferView"]]
        dtype = {FLOAT: np.float32, UINT16: np.uint16, UINT32: np.uint32}[a["componentType"]]
        width = {"SCALAR": 1, "VEC3": 3}[a["type"]]
        start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
        arr = np.frombuffer(blob, dtype=dtype, count=a["count"] * width, offset=start)
        return arr.reshape(-1, width) if width > 1 else arr

    tris = []
    for mesh in gltf.get("meshes", []):
        for prim in mesh.get("primitives", []):
            if prim.get("mode", 4) != 4 or "indices" not in prim:
                continue
            pos = read(prim["attributes"]["POSITION"]).astype(np.float64)
            enu = np.stack([pos[:, 0], -pos[:, 2], pos[:, 1]], axis=1)
            tris.append(enu[read(prim["indices"]).astype(np.int64).reshape(-1, 3)])
    return np.concatenate(tris) if tris else np.zeros((0, 3, 3))


def _cells(lo: float, hi: float, start: float, cell: float, size: int) -> tuple[int, int]:
    """The first and last grid index whose centre may lie between lo and hi (clipped to the grid)."""
    return max(math.floor((lo - start) / cell), 0), min(math.ceil((hi - start) / cell), size - 1)


def _footprints(grid_e: np.ndarray, grid_n: np.ndarray, tris: np.ndarray, taken: np.ndarray) -> None:
    """Mark in `taken` the cells whose centre lies inside the top view of a triangle (edges included)."""
    cell = grid_e[1] - grid_e[0] if len(grid_e) > 1 else 1.0
    for t in tris:
        a, b, c = t[:, :2]
        det = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(det) < 1e-12:  # a wall seen edge-on
            continue
        lo, hi = t[:, :2].min(axis=0), t[:, :2].max(axis=0)
        i0, i1 = _cells(lo[0], hi[0], grid_e[0], cell, len(grid_e))
        j0, j1 = _cells(lo[1], hi[1], grid_n[0], cell, len(grid_n))
        if i0 > i1 or j0 > j1:
            continue
        ee, nn = np.meshgrid(grid_e[i0 : i1 + 1], grid_n[j0 : j1 + 1], indexing="ij")
        l1 = ((b[1] - c[1]) * (ee - c[0]) + (c[0] - b[0]) * (nn - c[1])) / det
        l2 = ((c[1] - a[1]) * (ee - c[0]) + (a[0] - c[0]) * (nn - c[1])) / det
        inside = (l1 >= -1e-9) & (l2 >= -1e-9) & (l1 + l2 <= 1 + 1e-9)
        taken[i0 : i1 + 1, j0 : j1 + 1] |= inside


def _view(
    e: float, n: float, grid_e: np.ndarray, grid_n: np.ndarray, blocked: np.ndarray, cell: float, reach: float
) -> tuple[float, float]:
    """(heading, metres) of the longest clear sight line from (e, n): samples every cell / 2 m along
    72 compass headings (east = sin, north = cos); a line ends before its first sample in a blocked
    cell or off the grid."""
    headings = np.arange(0.0, 360.0, 5.0)
    t = np.arange(cell / 2, reach + cell / 4, cell / 2)
    rad = np.radians(headings)[:, None]
    i = np.floor((e + t * np.sin(rad) - grid_e[0]) / cell + 0.5).astype(np.int64)
    j = np.floor((n + t * np.cos(rad) - grid_n[0]) / cell + 0.5).astype(np.int64)
    inside = (i >= 0) & (i < len(grid_e)) & (j >= 0) & (j < len(grid_n))
    stop = ~inside
    stop[inside] = blocked[i[inside], j[inside]]
    first = np.where(stop.any(axis=1), stop.argmax(axis=1), len(t))
    dist = np.where(first == 0, 0.0, t[np.maximum(first - 1, 0)])
    k = int(np.argmax(dist))
    return float(headings[k]), float(dist[k])


def _frame(manifest: dict) -> EnuFrame:
    origin = manifest["origin"]
    return EnuFrame(lon=origin["lon"], lat=origin["lat"], height=origin["height_ellipsoidal"])


def _to_ecef() -> Transformer:
    return Transformer.from_crs(CRS.from_epsg(4979), CRS.from_epsg(4978), always_xy=True)


def candidates(
    folder: Path,
    near_en=(0.0, 0.0),
    count: int = 5,
    clearance: float = 4.0,
    cell: float = 1.0,
    spacing: float = 25.0,
    reach: float = 100.0,
) -> list[dict]:
    """The `count` open spots nearest `near_en` (east, north m): dicts with east, north, clear
    (m to the nearest footprint cell), lat, lon (WGS84, the tile builder's frame), heading and view (J-55: the
    compass heading of the longest clear sight line and its length in m, at most `reach`)."""
    if not (count >= 1 and clearance >= 0 and cell > 0 and spacing >= 0):
        raise ValueError("count must be >= 1, clearance and spacing >= 0, cell > 0")
    folder = Path(folder)
    manifest = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    boxes = [t["terrain_bbox_enu"] for t in manifest["tiles"] if t.get("terrain")]
    if not boxes:
        raise ValueError(f"{folder}: manifest.json lists no terrain tile")
    e_lo, n_lo = min(b[0][0] for b in boxes), min(b[0][1] for b in boxes)
    e_hi, n_hi = max(b[1][0] for b in boxes), max(b[1][1] for b in boxes)
    grid_e = np.arange(e_lo + cell / 2, e_hi, cell)
    grid_n = np.arange(n_lo + cell / 2, n_hi, cell)
    taken = np.zeros((len(grid_e), len(grid_n)), dtype=bool)
    for t in manifest["tiles"]:
        if t.get("buildings"):
            _footprints(grid_e, grid_n, glb_triangles(folder / t["buildings"]), taken)
    clear = distance_transform_edt(~taken) * cell if taken.any() else np.full(taken.shape, np.inf)
    ee, nn = np.meshgrid(grid_e, grid_n, indexing="ij")
    on_tile = np.zeros(taken.shape, dtype=bool)
    for (bx0, by0, _), (bx1, by1, _) in boxes:
        on_tile |= (ee >= bx0) & (ee <= bx1) & (nn >= by0) & (nn <= by1)
    ok = on_tile & ~taken & (clear >= clearance)
    dist = np.hypot(ee - near_en[0], nn - near_en[1])
    order = np.argsort(np.where(ok, dist, np.inf), axis=None, kind="stable")
    frame, to_ecef = _frame(manifest), _to_ecef()
    out: list[dict] = []
    for flat in order:
        i, j = np.unravel_index(flat, taken.shape)
        if not ok[i, j]:
            break
        e, n = float(grid_e[i]), float(grid_n[j])
        if any(math.hypot(e - c["east"], n - c["north"]) < spacing for c in out):
            continue
        x, y, z = frame.enu_to_ecef([e, n, 0.0])
        lon, lat, _ = to_ecef.transform(x, y, z, direction="INVERSE")
        heading, view = _view(e, n, grid_e, grid_n, taken | ~on_tile, cell, reach)  # J-55
        out.append({"east": e, "north": n, "clear": float(clear[i, j]), "lat": float(lat), "lon": float(lon),
                    "heading": heading, "view": view})  # fmt: skip
        if len(out) == count:
            break
    return out


def near_point(folder: Path, text: str | None) -> tuple[float, float]:
    """--near LAT,LON -> (east, north) m in the area's frame; None -> the area origin (0, 0)."""
    if text is None:
        return 0.0, 0.0
    bad = f"--near must be LAT,LON in decimal degrees (got {text!r})"
    try:
        lat, lon = (float(v) for v in text.split(","))
    except ValueError:
        raise ValueError(bad) from None
    if not (math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180):
        raise ValueError(bad)
    manifest = json.loads((Path(folder) / "manifest.json").read_text(encoding="utf-8"))
    height = manifest["origin"]["height_ellipsoidal"]
    enu = _frame(manifest).ecef_to_enu(list(_to_ecef().transform(lon, lat, height)))
    return float(enu[0]), float(enu[1])


def format_lines(folder: Path, found: list[dict]) -> list[str]:
    """One line per spot (lat,lon, east and north from the origin, clearance, heading and view - J-55), then
    the import command for the first spot with its heading."""
    lines = []
    for k, c in enumerate(found, 1):
        where = f"east {c['east']:.1f} m north {c['north']:.1f} m clear {c['clear']:.1f} m"
        look = f"heading {c['heading']:g} view {c['view']:.1f} m"
        lines.append(f"{k} {c['lat']:.6f},{c['lon']:.6f} {where} {look}")
    if not found:
        return ["no open spot with that clearance on the terrain tiles"]
    first = f"{found[0]['lat']:.6f},{found[0]['lon']:.6f},{found[0]['heading']:g}"
    lines.append(f"next: ./tools/ue/import-basemap.sh {folder} --spawn {first}")
    return lines

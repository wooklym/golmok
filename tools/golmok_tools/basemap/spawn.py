"""Spawn candidates for a basemap level: open ground spots (no building over them, a clear radius
around them, on a terrain tile) nearest a chosen point - the lat,lon that
`tools/ue/import-basemap.sh --spawn` takes (play plan P4). Picking the spot that looks most like the
neighbourhood stays a person's (or Opus's) choice; this lists spots where a PlayerStart stands on
the ground and not on a roof.

    golmok-basemap spawn-candidates ~/golmok_basemap/yeonnam --near 37.5637,126.9244 --count 5

Reads the build output only (manifest.json and tiles/b_*.glb). The building GLBs store
(east, up, -north) in the area's ENU frame (gltf.py), so every triangle seen from above is part of a
building footprint. A grid of `cell` m over the terrain tiles marks the cells whose centre lies in a
footprint; the distance from a cell centre to the nearest marked cell centre is only an upper bound
of the true clearance (J-54b - R321: on the Yeonnam build 8.2 % of the cells it passed at 4 m were
under 4 m, worst 2.80 m by an acute corner, and buildings past the terrain tiles were never seen).
So it only shortlists: each shortlisted cell, nearest the near point (default: the area origin)
first, gets its true clearance - the exact top-view distance from its centre to every building
triangle, those past the terrain tiles included - and is kept only when that is at least
`clearance` m and it is at least `spacing` m from the spots kept before it. `clear` is that true
distance.

J-55: each spot also gets a facing - the compass heading (0 north, 90 east, in steps of 5 degrees)
of its longest clear sight line over the same grid (no footprint cell, on a terrain tile, up to
`reach` m; ties go to the smaller heading) - so that the printed --spawn line starts the player
looking down the street, not at a wall. Whether that view looks right stays a person's (or Opus's)
judgement.
"""

from __future__ import annotations

import json
import math
import shlex
import struct
from pathlib import Path

import numpy as np
from pyproj import CRS, Transformer
from scipy.ndimage import distance_transform_edt

from .geo import EnuFrame

FLOAT, UINT16, UINT32 = 5126, 5123, 5125


def glb_triangles(path: Path) -> np.ndarray:
    """Every triangle of a GLB written by gltf.write_glb, as (T, 3, 3) ENU metres (east, north, up).
    A missing, truncated or broken file is a ValueError with one line (J-54b)."""
    try:
        return _glb_triangles(Path(path))
    except (OSError, struct.error, KeyError, IndexError, TypeError, ValueError) as exc:
        if isinstance(exc, ValueError) and str(exc).startswith(f"{path}: "):
            raise
        raise ValueError(f"{path}: not a readable GLB ({type(exc).__name__})") from None


def _glb_triangles(path: Path) -> np.ndarray:
    data = path.read_bytes()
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


class _Footprints:
    """The top view of every building triangle (walls seen edge-on dropped), bucketed by `bucket` m, for
    exact point distances (J-54b)."""

    def __init__(self, tris: np.ndarray, bucket: float = 8.0):
        t = tris[:, :, :2] if len(tris) else np.zeros((0, 3, 2))
        a, b, c = t[:, 0], t[:, 1], t[:, 2]
        det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
        self.t = t[np.abs(det) >= 1e-12]
        self.bucket = bucket
        self.cells: dict[tuple[int, int], list[int]] = {}
        lo = np.floor(self.t.min(axis=1, initial=np.inf) / bucket) if len(self.t) else np.zeros((0, 2))
        hi = np.floor(self.t.max(axis=1, initial=-np.inf) / bucket) if len(self.t) else np.zeros((0, 2))
        lo, hi = lo.astype(np.int64), hi.astype(np.int64)
        for k in range(len(self.t)):
            for i in range(lo[k, 0], hi[k, 0] + 1):
                for j in range(lo[k, 1], hi[k, 1] + 1):
                    self.cells.setdefault((i, j), []).append(k)

    def _near(self, e: float, n: float, r: float) -> np.ndarray:
        b = self.bucket
        ks = set()
        for i in range(math.floor((e - r) / b), math.floor((e + r) / b) + 1):
            for j in range(math.floor((n - r) / b), math.floor((n + r) / b) + 1):
                ks.update(self.cells.get((i, j), ()))
        return np.fromiter(ks, dtype=np.int64, count=len(ks))

    def distance(self, e: float, n: float) -> float:
        """Exact top-view distance (m) from (e, n) to the nearest building triangle (0 inside one; inf when
        there is none)."""
        if not len(self.t):
            return math.inf
        r = 2.0 * self.bucket
        while True:
            ks = self._near(e, n, r) if r < 1e5 else np.arange(len(self.t))
            if len(ks):
                d = _point_triangles(e, n, self.t[ks])
                if d <= r or r >= 1e5:  # nothing outside the searched square can be nearer than r
                    return d
            r *= 4.0


def _point_triangles(e: float, n: float, t: np.ndarray) -> float:
    """Minimum distance from (e, n) to the triangles t (K, 3, 2): 0 inside (edges included)."""
    p = np.array([e, n])
    a, b, c = t[:, 0], t[:, 1], t[:, 2]
    det = (b[:, 1] - c[:, 1]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 1] - c[:, 1])
    l1 = ((b[:, 1] - c[:, 1]) * (e - c[:, 0]) + (c[:, 0] - b[:, 0]) * (n - c[:, 1])) / det
    l2 = ((c[:, 1] - a[:, 1]) * (e - c[:, 0]) + (a[:, 0] - c[:, 0]) * (n - c[:, 1])) / det
    if np.any((l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1)):
        return 0.0
    best = math.inf
    for s, q in ((a, b), (b, c), (c, a)):
        d = q - s
        L2 = np.einsum("ij,ij->i", d, d)
        u = np.clip(np.einsum("ij,ij->i", p - s, d) / np.where(L2 > 0, L2, 1.0), 0.0, 1.0)
        best = min(best, float(np.min(np.hypot(*(s + d * u[:, None] - p).T))))
    return best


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


def _manifest(folder: Path) -> dict:
    """manifest.json of a build folder; a missing or broken one, or one without origin or tiles, is a
    ValueError with one line (J-54b - R321: they ended in a traceback with rc 1, the 'no candidate' rc)."""
    path = Path(folder) / "manifest.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: cannot read ({type(exc).__name__})") from None
    origin = manifest.get("origin") if isinstance(manifest, dict) else None
    if not isinstance(origin, dict) or any(k not in origin for k in ("lat", "lon", "height_ellipsoidal")):
        raise ValueError(f"{path}: no origin lat, lon, height_ellipsoidal")
    if not isinstance(manifest.get("tiles"), list):
        raise ValueError(f"{path}: no tiles list")
    return manifest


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
    (J-54b: the true m to the nearest building triangle seen from above), lat, lon (WGS84, the tile
    builder's frame), heading and view (J-55: the compass heading of the longest clear sight line and its
    length in m, at most `reach`)."""
    if not (count >= 1 and clearance >= 0 and cell > 0 and spacing >= 0):
        raise ValueError("count must be >= 1, clearance and spacing >= 0, cell > 0")
    folder = Path(folder)
    manifest = _manifest(folder)
    boxes = [t["terrain_bbox_enu"] for t in manifest["tiles"] if t.get("terrain")]
    if not boxes:
        raise ValueError(f"{folder}: manifest.json lists no terrain tile")
    e_lo, n_lo = min(b[0][0] for b in boxes), min(b[0][1] for b in boxes)
    e_hi, n_hi = max(b[1][0] for b in boxes), max(b[1][1] for b in boxes)
    grid_e = np.arange(e_lo + cell / 2, e_hi, cell)
    grid_n = np.arange(n_lo + cell / 2, n_hi, cell)
    taken = np.zeros((len(grid_e), len(grid_n)), dtype=bool)
    every = []
    for t in manifest["tiles"]:
        if t.get("buildings"):
            tris = glb_triangles(folder / t["buildings"])
            _footprints(grid_e, grid_n, tris, taken)
            every.append(tris)
    fps = _Footprints(np.concatenate(every) if every else np.zeros((0, 3, 3)))  # J-54b: past the tiles too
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
    kept: dict[tuple[int, int], list[tuple[float, float]]] = {}  # J-54b: picks bucketed by spacing
    sb = max(spacing, cell)
    for flat in order:
        i, j = np.unravel_index(flat, taken.shape)
        if not ok[i, j]:
            break
        e, n = float(grid_e[i]), float(grid_n[j])
        bi, bj = math.floor(e / sb), math.floor(n / sb)
        if spacing > 0 and any(
            math.hypot(e - pe, n - pn) < spacing
            for di in (-1, 0, 1)
            for dj in (-1, 0, 1)
            for pe, pn in kept.get((bi + di, bj + dj), ())
        ):
            continue
        true = fps.distance(e, n)  # J-54b: the raster value is only an upper bound
        if true < clearance:
            continue
        x, y, z = frame.enu_to_ecef([e, n, 0.0])
        lon, lat, _ = to_ecef.transform(x, y, z, direction="INVERSE")
        heading, view = _view(e, n, grid_e, grid_n, taken | ~on_tile, cell, reach)  # J-55
        out.append({"east": e, "north": n, "clear": true, "lat": float(lat), "lon": float(lon),
                    "heading": heading, "view": view})  # fmt: skip
        kept.setdefault((bi, bj), []).append((e, n))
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
    manifest = _manifest(Path(folder))
    height = manifest["origin"]["height_ellipsoidal"]
    enu = _frame(manifest).ecef_to_enu(list(_to_ecef().transform(lon, lat, height)))
    return float(enu[0]), float(enu[1])


def off_tiles(folder: Path, near_en) -> bool:
    """True when the near point (east, north m) lies on no terrain tile's box (J-54b: the command warns)."""
    boxes = [t["terrain_bbox_enu"] for t in _manifest(Path(folder))["tiles"] if t.get("terrain")]
    e, n = near_en
    return not any(b[0][0] <= e <= b[1][0] and b[0][1] <= n <= b[1][1] for b in boxes)


def format_lines(folder: Path, found: list[dict]) -> list[str]:
    """One line per spot (lat,lon to 7 decimals - about 1 cm, east and north from the origin, the true
    clearance, heading and view - J-55), then the import command for the first spot with its heading (the
    folder quoted for the shell - J-54b)."""
    lines = []
    for k, c in enumerate(found, 1):
        clear = f"{c['clear']:.1f} m" if math.isfinite(c["clear"]) else "open"
        where = f"east {c['east']:.1f} m north {c['north']:.1f} m clear {clear}"
        look = f"heading {c['heading']:g} view {c['view']:.1f} m"
        lines.append(f"{k} {c['lat']:.7f},{c['lon']:.7f} {where} {look}")
    if not found:
        return ["no open spot with that clearance on the terrain tiles"]
    first = f"{found[0]['lat']:.7f},{found[0]['lon']:.7f},{found[0]['heading']:g}"
    lines.append(f"next: ./tools/ue/import-basemap.sh {shlex.quote(str(folder))} --spawn {first}")
    return lines

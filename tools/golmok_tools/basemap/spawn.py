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
of its longest clear sight line, up to `reach` m - so that the printed --spawn line starts the player
looking down the street, not at a wall. J-55b (R328): the sight line is a true ray - it ends where it
first meets the top view of a building triangle (the same bucketed triangles as the clearance) or where
it leaves the terrain tiles (the union of their boxes, a missing tile is a gap), not at the first grid
cell whose centre is in a footprint (that threaded 1-2 m gaps: 73.5 m printed for a true 35.6 m); when
several headings tie for the longest line (often at `reach`), the middle of the widest run of tied
headings wins, not the smallest (that turned every open fan towards north). Whether that view looks
right stays a person's (or Opus's) judgement - the heading in the printed --spawn line can be edited.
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

    def near(self, e: float, n: float, r: float) -> np.ndarray:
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
            ks = self.near(e, n, r) if r < 1e5 else np.arange(len(self.t))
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


HEADINGS = np.arange(0.0, 360.0, 5.0)  # compass degrees, 0 north, 90 east


def _tile_exit(e: float, n: float, boxes: list, de: np.ndarray, dn: np.ndarray) -> np.ndarray:
    """For each direction (de, dn) the distance (m) at which the ray from (e, n) leaves the union of the
    terrain tile boxes (edges count as inside; 0 when (e, n) is on none) - J-55b."""
    out = np.zeros(len(de))
    for h in range(len(de)):
        spans = []
        for (x0, y0, _), (x1, y1, _) in boxes:
            t0, t1 = -math.inf, math.inf
            for p, d, lo, hi in ((e, de[h], x0, x1), (n, dn[h], y0, y1)):
                if abs(d) < 1e-12:
                    if not lo <= p <= hi:
                        t0, t1 = 1.0, 0.0
                        break
                    continue
                a, b = (lo - p) / d, (hi - p) / d
                t0, t1 = max(t0, min(a, b)), min(t1, max(a, b))
            if t0 <= t1 and t1 >= 0.0:
                spans.append((max(t0, 0.0), t1))
        end = 0.0
        for a, b in sorted(spans):
            if a > end + 1e-9:
                break
            end = max(end, b)
        out[h] = end  # off every box: no span starts at 0, so the loop stops at once
    return out


def _ray_block(
    e: float, n: float, fps: _Footprints, reach: float, de: np.ndarray, dn: np.ndarray
) -> np.ndarray:
    """For each direction (de, dn) the distance (m) at which the ray from (e, n) first meets an edge of a
    building triangle's top view (inf when none within reach) - J-55b."""
    ks = fps.near(e, n, reach) if len(fps.t) else np.zeros(0, dtype=np.int64)
    out = np.full(len(de), math.inf)
    if not len(ks):
        return out
    t = fps.t[ks]
    s = np.concatenate([t[:, 0], t[:, 1], t[:, 2]])  # edge starts
    q = np.concatenate([t[:, 1], t[:, 2], t[:, 0]])  # edge ends
    r = q - s
    w = s - np.array([e, n])
    d = np.stack([de, dn], axis=1)[:, None, :]  # (H, 1, 2)
    den = d[..., 0] * r[None, :, 1] - d[..., 1] * r[None, :, 0]  # d x r
    with np.errstate(divide="ignore", invalid="ignore"):
        tt = (w[None, :, 0] * r[None, :, 1] - w[None, :, 1] * r[None, :, 0]) / den  # (w x r) / (d x r)
        uu = (w[None, :, 0] * d[..., 1] - w[None, :, 1] * d[..., 0]) / den  # (w x d) / (d x r)
    hit = (np.abs(den) > 1e-12) & (tt >= 0.0) & (uu >= 0.0) & (uu <= 1.0)
    return np.where(hit, tt, math.inf).min(axis=1)


def _middle_of_widest_tie(tied: np.ndarray) -> int:
    """Index of the middle heading (the lower one of an even run) of the widest run of True in the circular
    array `tied`; among runs of the same width the first from heading 0 (J-55b)."""
    k = len(tied)
    if tied.all():
        return 0
    start = int(np.argmin(tied))  # a False: no run wraps past it
    best, best_len, run, length = 0, 0, None, 0
    for step in range(1, k + 1):
        i = (start + step) % k
        if tied[i]:
            run = i if run is None else run
            length += 1
            if length > best_len or (length == best_len and (run + (length - 1) // 2) % k < best):
                best, best_len = (run + (length - 1) // 2) % k, length
        else:
            run, length = None, 0
    return best


def _view(e: float, n: float, fps: _Footprints, boxes: list, reach: float) -> tuple[float, float]:
    """(heading, metres) of the longest clear sight line from (e, n) over the 5-degree compass headings
    (east = sin, north = cos): a true ray, ended by the first building triangle edge (top view) or by
    leaving the terrain tiles, at most `reach`; ties - the middle of the widest run of tied headings."""
    rad = np.radians(HEADINGS)
    de, dn = np.sin(rad), np.cos(rad)
    dist = np.minimum(
        np.minimum(_ray_block(e, n, fps, reach, de, dn), _tile_exit(e, n, boxes, de, dn)), reach
    )
    k = _middle_of_widest_tie(dist >= dist.max() - 1e-9)
    return float(HEADINGS[k]), float(dist[k])


def _frame(manifest: dict) -> EnuFrame:
    origin = manifest["origin"]
    return EnuFrame(lon=origin["lon"], lat=origin["lat"], height=origin["height_ellipsoidal"])


def _manifest(folder: Path) -> dict:
    """manifest.json of a build folder; a missing or broken one, or one without origin or tiles, is a
    ValueError with one line (J-54b - R321: they ended in a traceback with rc 1, the 'no candidate' rc); so
    is a non-number origin, a tiles entry that is not an object or a terrain tile without its box (J-55b -
    R331)."""
    path = Path(folder) / "manifest.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"{path}: cannot read ({type(exc).__name__})") from None
    origin = manifest.get("origin") if isinstance(manifest, dict) else None
    if not isinstance(origin, dict) or any(k not in origin for k in ("lat", "lon", "height_ellipsoidal")):
        raise ValueError(f"{path}: no origin lat, lon, height_ellipsoidal")
    if not all(_number(origin[k]) for k in ("lat", "lon", "height_ellipsoidal")):
        raise ValueError(f"{path}: origin lat, lon, height_ellipsoidal must be numbers")  # J-55b (R331)
    if not isinstance(manifest.get("tiles"), list):
        raise ValueError(f"{path}: no tiles list")
    for k, tile in enumerate(manifest["tiles"]):  # J-55b (R331): one line, not a traceback with rc 1
        if not isinstance(tile, dict):
            raise ValueError(f"{path}: tiles[{k}] is not an object")
        box = tile.get("terrain_bbox_enu")
        if tile.get("terrain") and not (
            isinstance(box, list)
            and len(box) == 2
            and all(isinstance(c, list) and len(c) >= 2 and all(_number(v) for v in c[:2]) for c in box)
        ):
            raise ValueError(
                f"{path}: tiles[{k}] is a terrain tile without terrain_bbox_enu [[e, n, z], [e, n, z]]"
            )
    return manifest


def _number(v) -> bool:
    """A finite JSON number (not a bool)."""
    return isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v)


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
        heading, view = _view(e, n, fps, boxes, reach)  # J-55, J-55b: a true ray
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

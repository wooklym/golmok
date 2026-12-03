"""Building footprints of a zone from the basemap build output (J-59) - the outlines WP-23/24/25 need.

    python -m golmok_tools.basemap.footprints ~/golmok_basemap/yeonnam \\
        unreal/Golmok/Config/Golmok/zone_alley_yeonnam.json

Reads the build output only (manifest.json and tiles/b_*.glb, written by build.py with buildings_mesh):
every building GLB is one mesh whose `extras.features[k]` holds the building id and attributes, whose
vertex attribute `_FEATURE_ID_0` holds k, and whose roof vertices carry TEXCOORD_1.y = 100 + category
(walls carry the category alone). The roof of a building is its footprint triangulated (holes kept),
so the union of a building's roof triangles seen from above is its footprint, in the area's ENU metres
(the GLB stores east, up, -north). A building id found in more than one tile is the union of all its
parts. It reads only GLBs as build.py writes them (no byte stride, no sparse or normalized accessors).

The zone file's `golmok.fronting_buildings` ids (WP-22) are looked up; the result goes to a JSON next to
the zone file (`<zone name>_footprints.json`): per building its id, the tiles it came from, the attributes
of the feature, the area and the polygon(s) - exterior counter-clockwise, holes clockwise, closed rings,
coordinates rounded to 1 cm - and (J-59b) its `base_z` and `top_z`: the lowest vertex of the building
(the wall base, which build.py sinks 0.3 m under the lowest ground of the footprint) and its flat roof, m up
in the same frame. The document carries the build's `origin` (lat, lon, height_ellipsoidal) and a `frame`
text, so it stands without the zone file. The editor's pure modules (street_pure, props_pure) will take
those rings as footprints. Exit 0 when every id was found, 1 when some were not (the file lists them), 2 on
a build folder, zone file or output path it cannot use (one line).
"""

from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path

import numpy as np
from shapely.geometry import MultiPolygon, Polygon
from shapely.geometry.polygon import orient
from shapely.ops import unary_union

FLOAT, UINT16, UINT32 = 5126, 5123, 5125
ROOF = 100.0
FORMAT = "golmok-zone-footprints/1"
FRAME = (
    "ENU m (x east, y north, z up) about `origin` (WGS84 lat, lon, ellipsoidal height m), the basemap "
    "build's frame; rings closed, exterior counter-clockwise; an Unreal level has (100 x, -100 y, 100 z) cm"
)


def _accessor(gltf: dict, blob: bytes, i: int) -> np.ndarray:
    a = gltf["accessors"][i]
    v = gltf["bufferViews"][a["bufferView"]]
    dtype = {FLOAT: np.float32, UINT16: np.uint16, UINT32: np.uint32}[a["componentType"]]
    width = {"SCALAR": 1, "VEC2": 2, "VEC3": 3}[a["type"]]
    start = v.get("byteOffset", 0) + a.get("byteOffset", 0)
    arr = np.frombuffer(blob, dtype=dtype, count=a["count"] * width, offset=start)
    return arr.reshape(-1, width) if width > 1 else arr


def roof_parts(path: Path) -> list[tuple[dict, np.ndarray, tuple[float, float]]]:
    """(feature attributes, roof triangles (K, 3, 2) east,north m, (lowest vertex, highest roof vertex) m up)
    for every feature of a building GLB that has a roof. A missing, truncated or broken file is a ValueError
    with one line."""
    try:
        data = Path(path).read_bytes()
        magic, _version, _length = struct.unpack_from("<III", data, 0)
        if magic != 0x46546C67:
            raise ValueError("magic")
        jlen = struct.unpack_from("<I", data, 12)[0]
        gltf = json.loads(data[20 : 20 + jlen])
        blen = struct.unpack_from("<I", data, 20 + jlen)[0]
        blob = data[28 + jlen : 28 + jlen + blen]
        out = []
        for mesh in gltf.get("meshes", []):
            feats = (mesh.get("extras") or {}).get("features") or []
            for prim in mesh.get("primitives", []):
                at = prim.get("attributes", {})
                if (
                    prim.get("mode", 4) != 4
                    or "indices" not in prim
                    or "_FEATURE_ID_0" not in at
                    or "TEXCOORD_1" not in at
                ):
                    continue
                pos = _accessor(gltf, blob, at["POSITION"]).astype(np.float64)
                en = np.stack([pos[:, 0], -pos[:, 2]], axis=1)
                up = pos[:, 1]
                fid = np.rint(_accessor(gltf, blob, at["_FEATURE_ID_0"])).astype(np.int64)
                roof = _accessor(gltf, blob, at["TEXCOORD_1"])[:, 1] >= ROOF - 0.5
                every = _accessor(gltf, blob, prim["indices"]).astype(np.int64).reshape(-1, 3)
                tri = every[roof[every].all(axis=1)]
                for k in np.unique(fid[tri[:, 0]]) if len(tri) else []:
                    mine = tri[fid[tri[:, 0]] == k]
                    zs = (float(up[every[fid[every[:, 0]] == k]].min()), float(up[mine].max()))
                    out.append((dict(feats[int(k)]) if int(k) < len(feats) else {"id": None}, en[mine], zs))
        return out
    except (OSError, struct.error, KeyError, IndexError, TypeError, ValueError) as exc:
        raise ValueError(f"{path}: not a readable building GLB ({type(exc).__name__})") from None


def _polygon(tris: np.ndarray):
    """The union of triangles seen from above (rounded to 1 cm), oriented: exterior CCW, holes CW."""
    parts = [Polygon(t) for t in np.round(tris, 6) if abs(Polygon(t).area) > 1e-9]
    geom = unary_union(parts)
    polys = list(geom.geoms) if isinstance(geom, MultiPolygon) else [geom]
    return [orient(p, 1.0) for p in polys if p.area > 1e-6]


def _ring(coords) -> list[list[float]]:
    return [[round(float(x), 2), round(float(y), 2)] for x, y in coords]


def footprints(folder: Path, ids) -> dict[str, dict]:
    """id -> {"tiles", "feature", "polygons" (shapely, oriented)} for the ids found in the build output."""
    folder = Path(folder)
    tiles = _manifest(folder)["tiles"]
    want = set(ids)
    found: dict[str, dict] = {}
    for t in tiles:
        if not t.get("buildings"):
            continue
        for feat, tris, (lo, hi) in roof_parts(folder / t["buildings"]):
            if feat.get("id") in want:
                rec = found.setdefault(feat["id"], {"tiles": [], "feature": feat, "tris": [], "z": [lo, hi]})
                rec["tiles"].append(t.get("id"))
                rec["tris"].append(tris)
                rec["z"] = [min(rec["z"][0], lo), max(rec["z"][1], hi)]
    for rec in found.values():
        rec["polygons"] = _polygon(np.concatenate(rec.pop("tris")))
    return found


def _manifest(folder: Path) -> dict:
    """manifest.json with a tiles list of objects; anything else is a ValueError with one line (J-59b - R327:
    `tiles` as an object was a traceback with rc 1, the 'missing ids' code)."""
    path = folder / "manifest.json"
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
        tiles = manifest["tiles"]
        if not isinstance(tiles, list) or not all(isinstance(t, dict) for t in tiles):
            raise TypeError("tiles")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"{path}: cannot read ({type(exc).__name__})") from None
    return manifest


def zone_footprints(folder: Path, zone_path: Path) -> dict:
    """The footprints JSON of a zone file's fronting buildings (format FORMAT)."""
    try:
        zone = json.loads(Path(zone_path).read_text(encoding="utf-8"))
        ids = [b["id"] for b in zone["golmok"]["fronting_buildings"]]
        if not all(isinstance(i, str) for i in ids):  # J-59b - R327: a list id was a traceback
            raise TypeError("id")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise ValueError(f"{zone_path}: cannot read the fronting buildings ({type(exc).__name__})") from None
    found = footprints(folder, ids)
    rows = []
    for i in ids:
        if i not in found:
            continue
        rec = found[i]
        feat = {k: v for k, v in rec["feature"].items() if k != "id"}
        rings = [(_ring(p.exterior.coords), [_ring(h.coords) for h in p.interiors]) for p in rec["polygons"]]
        area = sum(Polygon(ext, holes).area for ext, holes in rings)  # of the rounded rings
        rows.append(
            {"id": i, "tiles": sorted(set(rec["tiles"])), **feat, "area_m2": round(area, 2),
             "base_z": round(rec["z"][0], 2), "top_z": round(rec["z"][1], 2),
             "polygons": [{"exterior": ext, "holes": holes} for ext, holes in rings]}
        )  # fmt: skip
    origin = _manifest(Path(folder)).get("origin") or {}
    return {"format": FORMAT, "zone": zone["golmok"].get("zone"),
            "origin": {k: origin.get(k) for k in ("lat", "lon", "height_ellipsoidal")},
            "frame": FRAME,
            "source": "basemap build output tiles/b_*.glb (roof triangles by _FEATURE_ID_0)",
            "attribution": zone["golmok"].get("attribution", []), "buildings": rows,
            "missing": [i for i in ids if i not in found]}  # fmt: skip


def dumps(doc: dict) -> str:
    """The JSON text: the header keys indented, one building per line (a reviewable diff per building)."""
    head = json.dumps({k: v for k, v in doc.items() if k != "buildings"}, ensure_ascii=False, indent=1)
    rows = ",\n".join("  " + json.dumps(b, ensure_ascii=False) for b in doc["buildings"])
    return head[:-2] + ',\n "buildings": [\n' + rows + ("\n" if rows else "") + " ]\n}\n"


def out_path(zone_path: Path) -> Path:
    z = Path(zone_path)
    return z.with_name(z.stem + "_footprints.json")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m golmok_tools.basemap.footprints", description=__doc__.split("\n")[0]
    )
    ap.add_argument("folder", type=Path, help="build --out 폴더 (manifest.json·tiles/)")
    ap.add_argument("zone", type=Path, help="구역 파일 (zone_alley_yeonnam.json)")
    ap.add_argument("--out", type=Path, help="쓸 JSON (기본: 구역 파일 옆 <이름>_footprints.json)")
    args = ap.parse_args(argv)
    try:
        doc = zone_footprints(args.folder, args.zone)
    except ValueError as exc:
        print(f"footprints: {exc}", file=sys.stderr)
        return 2
    out = args.out or out_path(args.zone)
    try:
        out.write_text(dumps(doc), encoding="utf-8")
    except OSError as exc:  # J-59b - R327: a missing directory was a traceback with rc 1
        print(f"footprints: {out}: cannot write ({type(exc).__name__})", file=sys.stderr)
        return 2
    print(f"{len(doc['buildings'])} buildings, {len(doc['missing'])} missing -> {out}")
    for i in doc["missing"]:
        print(f"missing {i}")
    return 1 if doc["missing"] else 0


if __name__ == "__main__":
    sys.exit(main())

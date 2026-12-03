"""Street ground of the alley zone, first cut - the pure rules of WP-23 (J-57).

No `import unreal`; standard library only, so the editor step that lays the ground (WP-23) and tools/tests
import the same rules. Everything is plain data in basemap ENU metres (x east, y north; z 0 = the paved
surface - WP-23 drapes it on the terrain).

- Input: a centreline (the zone file's `golmok.enu.centreline_*`) and building footprints (rings in ENU m;
  the zone file carries only the interior candidate's - WP-23 passes the build output's).
- Stations every STEP m along the centreline. At each one a ray goes left and right (up to REACH m) to the
  first footprint wall. The paved edge stays WALL_BAND m off that wall (walls, gates and yard edges are not in
  the data - WP-22 section 7); a side with no wall within REACH is open and gets OPEN_HALF m. Each edge is the
  minimum over three stations, and a footprint corner within one step ahead or behind a station counts as a
  wall at its side offset - a pier or a corner between two stations cannot pull the edge into a wall.
- Sidewalk rule (a design rule for this zone): only where both sides have walls and the free width (wall to
  wall less the two bands) is at least SIDEWALK_FREE m - then a SIDEWALK_WIDTH m sidewalk on each side and a
  kerb line at the carriageway edge; narrower alleys are one shared surface (no kerb). A station whose
  carriageway is under MIN_CARRIAGEWAY m is flagged `narrow` (still paved).
- Kerb mesh: KERB_HEIGHT m face toward the road and a KERB_WIDTH m top, UVs in metres (u along the kerb, v
  across the unfolded section).
- `validate` lists the problems of a street collection (rings, footprint overlap, kerb/sidewalk pairing, mesh
  indices and UVs); an empty list is a pass.
"""

from __future__ import annotations

import math

STEP = 1.0
REACH = 12.0
WALL_BAND = 0.5
OPEN_HALF = 3.0
MIN_CARRIAGEWAY = 2.5
SIDEWALK_FREE = 9.0
SIDEWALK_WIDTH = 1.5
KERB_HEIGHT = 0.15
KERB_WIDTH = 0.15
EPS = 1e-9


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1])


def _cross(a, b):
    return a[0] * b[1] - a[1] * b[0]


def _ring(points) -> list[tuple[float, float]]:
    pts = [(float(p[0]), float(p[1])) for p in points]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts = pts[:-1]
    return pts


def inside(pt, ring) -> bool:
    """Even-odd test of a point against a ring (closed or not)."""
    r = _ring(ring)
    x, y = pt
    hit = False
    for i in range(len(r)):
        (x1, y1), (x2, y2) = r[i], r[(i + 1) % len(r)]
        if (y1 > y) != (y2 > y) and x < x1 + (y - y1) * (x2 - x1) / (y2 - y1):
            hit = not hit
    return hit


def _seg_hit(p, d, a, b):
    """Distance t >= 0 along the ray p + t*d to segment ab, or None."""
    e = _sub(b, a)
    den = _cross(d, e)
    if abs(den) < EPS:
        return None
    w = _sub(a, p)
    t = _cross(w, e) / den
    u = _cross(w, d) / den
    return t if t >= 0 and -EPS <= u <= 1 + EPS else None


def ray(p, d, footprints, reach=REACH):
    """Distance from p along the unit direction d to the first footprint edge, or None within `reach`."""
    best = None
    for fp in footprints:
        r = _ring(fp)
        for i in range(len(r)):
            t = _seg_hit(p, d, r[i], r[(i + 1) % len(r)])
            if t is not None and t <= reach and (best is None or t < best):
                best = t
    return best


def resample(line, step=STEP) -> list[tuple[float, float, float, float, float]]:
    """(s, e, n, te, tn): stations every `step` m along a polyline (and its end), with the unit tangent."""
    pts = [(float(p[0]), float(p[1])) for p in line]
    out = []
    s0 = 0.0
    nxt = 0.0
    for a, b in zip(pts, pts[1:], strict=False):
        seg = math.dist(a, b)
        if seg < EPS:
            continue
        te, tn = (b[0] - a[0]) / seg, (b[1] - a[1]) / seg
        while nxt <= s0 + seg + EPS:
            k = nxt - s0
            out.append((nxt, a[0] + te * k, a[1] + tn * k, te, tn))
            nxt += step
        s0 += seg
    if out and s0 - out[-1][0] > EPS:
        a, b = pts[-2], pts[-1]
        seg = math.dist(a, b)
        out.append((s0, b[0], b[1], (b[0] - a[0]) / seg, (b[1] - a[1]) / seg))
    return out


def stations(line, footprints, step=STEP) -> list[dict]:
    """Per station: s, e, n, the left normal (le, ln), the walls (m, None = open), the carriageway half-widths
    left/right, the sidewalk widths left/right and `narrow`."""
    raw = []
    corners = [p for fp in footprints for p in _ring(fp)]
    for s, e, n, te, tn in resample(line, step):
        le, ln = -tn, te
        wl = ray((e, n), (le, ln), footprints)
        wr = ray((e, n), (-le, -ln), footprints)
        for x, y in corners:  # a corner up to one step ahead or behind counts as a wall at its side offset
            along, side = (x - e) * te + (y - n) * tn, (x - e) * le + (y - n) * ln
            if abs(along) <= step and 0 < abs(side) <= REACH:
                if side > 0:
                    wl = side if wl is None else min(wl, side)
                else:
                    wr = -side if wr is None else min(wr, -side)
        raw.append((s, e, n, le, ln, wl, wr))
    edge = []
    for *_, wl, wr in raw:
        edge.append(tuple(OPEN_HALF if w is None else max(w - WALL_BAND, 0.0) for w in (wl, wr)))
    out = []
    for i, (s, e, n, le, ln, wl, wr) in enumerate(raw):
        near = edge[max(i - 1, 0) : i + 2]
        el, er = min(x[0] for x in near), min(x[1] for x in near)
        walls = wl is not None and wr is not None
        side = SIDEWALK_WIDTH if walls and el + er >= SIDEWALK_FREE else 0.0
        cl, cr = el - side, er - side
        out.append(
            {
                "s": s,
                "e": e,
                "n": n,
                "le": le,
                "ln": ln,
                "wall_left": wl,
                "wall_right": wr,
                "left": cl,
                "right": cr,
                "sidewalk_left": side,
                "sidewalk_right": side,
                "narrow": cl + cr < MIN_CARRIAGEWAY,
            }
        )
    return out


def _offset(st, off_key, extra=0.0, sign=1.0):
    pts = []
    for x in st:
        k = sign * (x[off_key] + extra)
        p = (x["e"] + x["le"] * k, x["n"] + x["ln"] * k)
        if pts and math.dist(p, pts[-1]) < 1e-6:
            continue
        pts.append(p)
    return pts


def _forward(pts, st):
    """Drop points that step backward along the line (inner side of a tight bend)."""
    out = []
    for p in pts:
        if len(out) >= 1 and math.dist(p, out[-1]) < 1e-6:
            continue
        if len(out) >= 2:
            d0 = _sub(out[-1], out[-2])
            if d0[0] * (p[0] - out[-1][0]) + d0[1] * (p[1] - out[-1][1]) <= 0:
                continue
        out.append(p)
    return out


def _runs(st, key):
    runs, cur = [], []
    for x in st:
        if x[key] > 0:
            cur.append(x)
        elif cur:
            runs.append(cur)
            cur = []
    if cur:
        runs.append(cur)
    return [r for r in runs if len(r) >= 2]


def kerb_mesh(line, outward) -> dict:
    """The kerb along `line` (ENU points at the carriageway edge): a KERB_HEIGHT face toward the road and
    a KERB_WIDTH top toward `outward` (+1 left of the line's direction, -1 right). positions [e, n, z], uvs
    [u, v] in metres, triangles [i, j, k] (counter-clockwise seen from the road and from above)."""
    pos, uvs, tris = [], [], []
    u = 0.0
    for i, p in enumerate(line):
        if i:
            u += math.dist(line[i - 1], p)
        a = line[max(i - 1, 0)]
        b = line[min(i + 1, len(line) - 1)]
        d = math.dist(a, b) or 1.0
        le, ln = -(b[1] - a[1]) / d * outward, (b[0] - a[0]) / d * outward
        top = (p[0] + le * KERB_WIDTH, p[1] + ln * KERB_WIDTH)
        pos += [[p[0], p[1], 0.0], [p[0], p[1], KERB_HEIGHT], [top[0], top[1], KERB_HEIGHT]]
        uvs += [[u, 0.0], [u, KERB_HEIGHT], [u, KERB_HEIGHT + KERB_WIDTH]]
    for i in range(len(line) - 1):
        a0, a1, a2, b0, b1, b2 = 3 * i, 3 * i + 1, 3 * i + 2, 3 * i + 3, 3 * i + 4, 3 * i + 5
        if outward > 0:
            tris += [[a0, b0, b1], [a0, b1, a1], [a1, b1, b2], [a1, b2, a2]]
        else:
            tris += [[a0, b1, b0], [a0, a1, b1], [a1, b2, b1], [a1, a2, b2]]
    return {"positions": pos, "uvs": uvs, "triangles": tris}


def street(line, footprints, name="", step=STEP) -> list[dict]:
    """GeoJSON-like features (ENU m) of one alley: the carriageway Polygon, sidewalk Polygons, kerb
    LineStrings (with their mesh in properties)."""
    st = stations(line, footprints, step)
    left = _forward(_offset(st, "left"), st)
    right = _forward(_offset(st, "right", sign=-1.0), st)
    ring = left + right[::-1]
    ring.append(ring[0])
    narrow = sum(1 for x in st if x["narrow"])
    feats = [
        {
            "type": "Feature",
            "properties": {
                "role": "carriageway",
                "name": name,
                "stations": len(st),
                "narrow_stations": narrow,
                "width_min": round(min(x["left"] + x["right"] for x in st), 3),
            },
            "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in ring]]},
        }
    ]
    for key, off, sign in (("sidewalk_left", "left", 1.0), ("sidewalk_right", "right", -1.0)):
        for run in _runs(st, key):
            kerb = _forward(_offset(run, off, sign=sign), run)
            back = _forward(_offset(run, off, extra=SIDEWALK_WIDTH, sign=sign), run)
            sw = kerb + back[::-1] + [kerb[0]]
            side = key.split("_")[1]
            feats.append(
                {
                    "type": "Feature",
                    "properties": {"role": "sidewalk", "name": name, "side": side},
                    "geometry": {"type": "Polygon", "coordinates": [[list(p) for p in sw]]},
                }
            )
            feats.append(
                {
                    "type": "Feature",
                    "properties": {
                        "role": "kerb",
                        "name": name,
                        "side": side,
                        "height_m": KERB_HEIGHT,
                        "mesh": kerb_mesh(kerb, sign),
                    },
                    "geometry": {"type": "LineString", "coordinates": [list(p) for p in kerb]},
                }
            )
    return feats


def zone_streets(zone: dict, footprints) -> dict:
    """The street collection of a zone file (its `golmok.enu` centrelines) with the given footprints."""
    enu = zone["golmok"]["enu"]
    feats = []
    for key in sorted(k for k in enu if k.startswith("centreline_")):
        feats += street(enu[key], footprints, key[len("centreline_") :])
    return {
        "type": "FeatureCollection",
        "features": feats,
        "golmok": {
            "frame": "ENU m (x east, y north, z 0 = paved surface)",
            "rules": {
                "step_m": STEP,
                "reach_m": REACH,
                "wall_band_m": WALL_BAND,
                "open_half_m": OPEN_HALF,
                "min_carriageway_m": MIN_CARRIAGEWAY,
                "sidewalk_free_m": SIDEWALK_FREE,
                "sidewalk_width_m": SIDEWALK_WIDTH,
                "kerb_height_m": KERB_HEIGHT,
                "kerb_width_m": KERB_WIDTH,
            },
        },
    }


def _crosses(a, b, c, d) -> bool:
    d1, d2 = _cross(_sub(b, a), _sub(c, a)), _cross(_sub(b, a), _sub(d, a))
    d3, d4 = _cross(_sub(d, c), _sub(a, c)), _cross(_sub(d, c), _sub(b, c))
    return d1 * d2 < -EPS and d3 * d4 < -EPS


def validate(fc: dict, footprints) -> list[str]:
    """Problems of a street collection; [] is a pass."""
    bad = []
    fps = [_ring(f) for f in footprints]
    kerbs = sidewalks = 0
    for i, f in enumerate(fc.get("features", [])):
        role, g = f["properties"].get("role"), f["geometry"]
        if g["type"] == "Polygon":
            r = [tuple(p) for p in g["coordinates"][0]]
            if len(r) < 4 or r[0] != r[-1]:
                bad.append(f"{i} {role}: ring not closed or under 4 points")
                continue
            segs = list(zip(r, r[1:], strict=False))
            for j in range(len(segs)):
                for k in range(j + 2, len(segs)):
                    if j == 0 and k == len(segs) - 1:
                        continue
                    if _crosses(*segs[j], *segs[k]):
                        bad.append(f"{i} {role}: ring crosses itself (segments {j}, {k})")
                        break
                else:
                    continue
                break
            for fp in fps:
                if any(inside(p, fp) for p in r[:-1]):
                    bad.append(f"{i} {role}: a vertex inside a footprint")
                    break
                fs = list(zip(fp, fp[1:] + fp[:1], strict=False))
                if any(_crosses(a, b, c, d) for a, b in segs for c, d in fs):
                    bad.append(f"{i} {role}: an edge crosses a footprint")
                    break
            sidewalks += role == "sidewalk"
        elif role == "kerb":
            kerbs += 1
            m = f["properties"]["mesh"]
            n = len(m["positions"])
            if len(m["uvs"]) != n or any(not 0 <= v < n for t in m["triangles"] for v in t):
                bad.append(f"{i} kerb: mesh indices or uv count")
            if any(not -EPS <= uv[1] <= KERB_HEIGHT + KERB_WIDTH + EPS for uv in m["uvs"]):
                bad.append(f"{i} kerb: v outside the section")
    if kerbs != sidewalks:
        bad.append(f"kerbs {kerbs} != sidewalks {sidewalks}")
    return bad

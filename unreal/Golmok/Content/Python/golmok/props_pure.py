"""Where the street furniture of the alley zone stands - the pure rules of WP-25 (J-58).

No `import unreal`; standard library only (and `street_pure`, J-57, for the paved edges), so the editor step
that places the meshes (WP-25) and tools/tests import the same rules. Positions are ENU metres (x east,
y north) on the paved surface; headings are compass degrees (0 north, 90 east) the object faces.

- Utility poles: along each centreline, equal gaps between POLE_MIN and POLE_MAX m (the count nearest
  POLE_TARGET m gaps), alternating left and right, standing POLE_SETBACK m beyond the paved edge (in the wall
  band - doors and gates are not in the data; POLE_SETBACK + WALL_CLEAR stays within street_pure.WALL_BAND,
  so a pole keeps WALL_CLEAR m off every wall the street edge saw). The whole row slides (same gaps) until no
  pole is within CROSSING_CLEAR m of a crossing. A pole faces the road.
- Street lights: a lamp on every LIGHT_EVERY-th pole (the first included), its arm toward the road.
- Drains (빗물받이): every DRAIN_SPACING m, alternating sides, DRAIN_INSET m inside the carriageway edge,
  none within CROSSING_CLEAR m of a crossing; the grate runs along the street.
- Manholes: one on each crossing, then one on the centreline every MANHOLE_SPACING m, none within
  CROSSING_CLEAR m of another manhole.
Everything is a pure function of its input - the same zone gives the same positions on every machine.
"""

from __future__ import annotations

import math

from . import street_pure as street

POLE_MIN = 30.0
POLE_MAX = 40.0
POLE_TARGET = 35.0
POLE_SETBACK = 0.25
WALL_CLEAR = 0.2
CROSSING_CLEAR = 8.0
LIGHT_EVERY = 2
LIGHT_HEIGHT = 5.0
DRAIN_SPACING = 30.0
DRAIN_INSET = 0.3
MANHOLE_SPACING = 60.0
PHASES = 21


def heading(de: float, dn: float) -> float:
    """Compass heading (degrees, 0 north, 90 east) of a direction."""
    return round(math.degrees(math.atan2(de, dn)) % 360.0, 3)


def _seg_dist(p, a, b) -> float:
    ab = (b[0] - a[0], b[1] - a[1])
    L2 = ab[0] ** 2 + ab[1] ** 2
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * ab[0] + (p[1] - a[1]) * ab[1]) / L2))
    return math.dist(p, (a[0] + ab[0] * t, a[1] + ab[1] * t))


def wall_distance(p, footprints) -> float:
    """Distance from p to the nearest footprint edge (0 inside a footprint); inf without footprints."""
    best = math.inf
    for fp in footprints:
        r = street._ring(fp)
        if street.inside(p, r):
            return 0.0
        for i in range(len(r)):
            best = min(best, _seg_dist(p, r[i], r[(i + 1) % len(r)]))
    return best


def _at(st, s):
    """The station nearest arc length s."""
    return min(st, key=lambda x: abs(x["s"] - s))


def _gaps(length: float) -> tuple[int, float]:
    n = max(1, round(length / POLE_TARGET))
    if length / n > POLE_MAX:
        n += 1
    if n > 1 and length / n < POLE_MIN:
        n -= 1
    return n, length / n


def poles(line, footprints, crossings=()) -> list[dict]:
    """Utility poles of one centreline: dicts e, n, s, side ("left"/"right"), heading, lamp."""
    st = street.stations(line, footprints)
    length = st[-1]["s"]
    n, gap = _gaps(length)
    best = None
    for k in range(PHASES):  # slide the row (same gaps) away from the crossings
        phase = gap * (0.5 + (k - PHASES // 2) / PHASES)
        ss = [phase + i * gap for i in range(n)]
        if ss[0] < 0 or ss[-1] > length:
            continue
        clear = min(
            (math.dist((_at(st, s)["e"], _at(st, s)["n"]), c) for s in ss for c in crossings),
            default=math.inf,
        )
        key = (clear >= CROSSING_CLEAR, -abs(k - PHASES // 2))
        if best is None or key > best[0]:
            best = (key, ss)
    out = []
    for i, s in enumerate(best[1]):
        x = _at(st, s)
        side = 1.0 if i % 2 == 0 else -1.0
        name = "left" if side > 0 else "right"
        edge = x[name] + x[f"sidewalk_{name}"]
        # inside the wall band: WALL_CLEAR off the wall (POLE_SETBACK + WALL_CLEAR <= the band)
        off = edge + POLE_SETBACK
        p = (x["e"] + x["le"] * side * off, x["n"] + x["ln"] * side * off)
        out.append(
            {
                "kind": "pole",
                "e": round(p[0], 3),
                "n": round(p[1], 3),
                "s": round(x["s"], 3),
                "side": name,
                "heading": heading(-x["le"] * side, -x["ln"] * side),
                "lamp": i % LIGHT_EVERY == 0,
            }
        )
    return out


def lights(pole_list) -> list[dict]:
    """Street lights on the poles with a lamp: e, n (the pole), height_m, heading (the arm, to the road)."""
    return [
        {"kind": "light", "e": p["e"], "n": p["n"], "height_m": LIGHT_HEIGHT, "heading": p["heading"]}
        for p in pole_list
        if p["lamp"]
    ]


def drains(line, footprints, crossings=()) -> list[dict]:
    """Drains of one centreline: e, n, s, side, heading (along the street)."""
    st = street.stations(line, footprints)
    out = []
    k = 0
    s = DRAIN_SPACING / 2
    while s <= st[-1]["s"]:
        x = _at(st, s)
        side = 1.0 if k % 2 == 0 else -1.0
        name = "left" if side > 0 else "right"
        off = max(x[name] - DRAIN_INSET, 0.0)
        p = (x["e"] + x["le"] * side * off, x["n"] + x["ln"] * side * off)
        if all(math.dist(p, c) >= CROSSING_CLEAR for c in crossings):
            out.append(
                {
                    "kind": "drain",
                    "e": round(p[0], 3),
                    "n": round(p[1], 3),
                    "s": round(x["s"], 3),
                    "side": name,
                    "heading": heading(x["ln"], -x["le"]),
                }
            )
        k += 1
        s += DRAIN_SPACING
    return out


def manholes(lines, crossings=()) -> list[dict]:
    """Manholes: one on each crossing, then every MANHOLE_SPACING m along each centreline (not within
    CROSSING_CLEAR m of another)."""
    out = [{"kind": "manhole", "e": float(c[0]), "n": float(c[1]), "heading": 0.0} for c in crossings]
    for line in lines:
        for s, e, n, te, tn in street.resample(line, 1.0):
            if (
                s > 0
                and s % MANHOLE_SPACING < 1.0 - 1e-9
                and all(math.dist((e, n), (m["e"], m["n"])) >= CROSSING_CLEAR for m in out)
            ):
                out.append(
                    {"kind": "manhole", "e": round(e, 3), "n": round(n, 3), "heading": heading(te, tn)}
                )
    return out


def zone_props(zone: dict, footprints) -> dict:
    """poles, lights, drains, manholes of a zone file (its `golmok.enu` centrelines and crossing)."""
    enu = zone["golmok"]["enu"]
    crossings = [tuple(enu["crossing"])] if enu.get("crossing") else []
    keys = sorted(k for k in enu if k.startswith("centreline_"))
    out = {"poles": [], "lights": [], "drains": []}
    for key in keys:
        name = key[len("centreline_") :]
        ps = poles(enu[key], footprints, crossings)
        out["poles"] += [dict(p, line=name) for p in ps]
        out["lights"] += [dict(p, line=name) for p in lights(ps)]
        out["drains"] += [dict(p, line=name) for p in drains(enu[key], footprints, crossings)]
    out["manholes"] = manholes([enu[k] for k in keys], crossings)
    return out

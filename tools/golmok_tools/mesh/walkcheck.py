"""golmok-mesh walkcheck: offline walkability screening of a zone collision mesh (J-41).

Screening, not a verdict: a 2.5D grid model with the player's capsule and movement limits. It finds likely
holes, snag steps, steep floors and low clearance next to the area reachable from the spawn. It does not
sweep a capsule and has no perching, ledge or jitter logic; gate G2 stays a walk in PIE (V-06).
J-41b: the wall band starts one step above the feet, the highest walkable floor within the radius that is at
most one step above the cell's floor (so stairs with risers up to 0.25 m are not blocked by the riser after
next), and a floor counts as standable when one of nine capsule positions in its cell is clear (so an
axis-aligned 0.9 m passage is open at any grid alignment at the default spacing; the cell is split into 3 x 3
squares a third of the cell on a side, and a wall sample is moved to the centre of its square, at most 1.7 cm
per axis at 0.10 m). J-41c: two neighbouring cells are not linked when either holds a wall sample more than
a step and at most the capsule height (1.84 m) above the lower of their floors (a thin low wall on a kerb
edge no longer reads as passable). At 0.10 m a sample more than 0.5 m above the lower floor in either cell
also keeps that floor from standing, so the 1.84 m end decides a link by itself only on a coarse grid: on a
flat floor a cell holding a sample in the band cannot stand up to about 0.445 m (the farthest two square
centres of a cell are sqrt(8)/3 of the spacing apart). Measured with the grid fixed and the scene moved in
1 cm steps along x and y (80 placements), leaving the 1.84 m end out changed the result from --spacing
0.446 m with a 5 mm patch and from 0.45 m with a 2 cm patch hanging over a flat floor, from 0.60 m with a
board across the street, and at none of the spacings tried from 0.10 to 0.445 m (J-41i).
Not handled: a drop that can be walked down but not up splits the area (reachable means within a step both
ways), a hole's edge flag follows the footprint and not the mesh boundary, slanted passages open less than
axis-aligned ones, a passage 0.84 to 0.87 m wide opens or not with the grid alignment, and the low side of
a thin wall on a kerb edge counts 0 to about 0.4 m times the wall length too much area (by grid position).
J-41f: a wall behind a kerb edge (kerb 0.10 to 0.25 m, top more than a step above the street and at most a
step above the kerb top) reads by the distance of its front face from the edge and by the grid alignment, not
by its height or thickness: 0.03 and 0.04 m behind blocked at every placement measured, 0.05 to 0.14 m blocked
or passable by grid alignment and angle (0.05 m read passable at some placements turned 30 or 45 degrees and,
axis-aligned, at one exact floating-point coordinate only - J-41h), 0.15 m and more passable at every
placement measured (the grid fixed, the scene moved in 1 mm steps across a cell and turned 0, 30, 45 and 90
degrees). A top at most a step above the street reads passable and one more than a step above the kerb top
blocked, at every distance measured. By a 2D reading of UE's StepUp (J-41e design, not a PIE walk) walls 0.05
to 0.14 m behind may read passable where they cannot be climbed, on every kerb height, and from 0.15 m such
walls are climbable, as read.

Limits are the numbers in unreal/Golmok/Source/Golmok/Player/GolmokCharacter.cpp (InitCapsuleSize(42, 92),
MaxStepHeight 25, SetWalkableFloorAngle(45)); tests/test_mesh_walkcheck.py pins them to those lines.
Collision is what UE imports: layers.collision.chunks when present, else layers.collision.uri (glTF Y-up),
plus blockers.json as thin boxes (the same boxes as blockers.glb).
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np

from . import blockers as bl
from .objio import read_mesh

RADIUS_M = 0.42  # InitCapsuleSize(42.f, 92.f)
HALF_HEIGHT_M = 0.92
STEP_M = 0.25  # MaxStepHeight = 25.f
WALKABLE_DEG = 45.0  # SetWalkableFloorAngle(45.f)
WALKABLE_Z = math.cos(math.radians(WALKABLE_DEG)) - 1e-9  # exactly 45 deg stays walkable after rounding
HEIGHT_M = 2.0 * HALF_HEIGHT_M
SNAG_MAX_M = 0.60  # a floor 0.25..0.60 m above reads as a snag step, higher reads as a wall
SPACING_M = 0.10
SPAWN_TOL_M = 0.05  # v2 spawn: the floor may sit this much above the stored feet height
PROBE_M = 3.0  # no spawn: highest floor at most 3 m above zone-local (0, 0, 0) (WP-15 section 1)
MERGE_Z_M = 1e-3
EPS = 1e-6
MAX_CELLS = 4_000_000
MAX_SAMPLES = 20_000_000
BATCH = 1_000_000
COMPONENT_MIN_M2 = 1.0
SCALE_WARN = 10.0  # a collision mesh whose XY bbox diagonal is over 10x the footprint's (a centimetre mesh?)
NEIGHBOURS = ((1, 0), (0, 1))
CLASSES = ("hole", "snag", "steep", "low_clearance")
NOTE = "screening only, not a walkability verdict (G2 stays a PIE walk)"


class WalkcheckError(ValueError):
    """A refusal; str() is the message the CLI prints after ERROR."""


def load_zone(manifest_path) -> dict:
    """Collision triangles, blocker boxes, footprint rings and start point (zone-local m) of a manifest."""
    from golmok_tools.zone import transform as zt

    mpath = Path(manifest_path)
    d = json.loads(mpath.read_text(encoding="utf-8"))
    col = (d.get("layers") or {}).get("collision")
    if not col:
        raise WalkcheckError(f"{mpath.name}: no layers.collision")
    uris = [c["uri"] for c in col.get("chunks") or []] or [col.get("uri") or "collision.glb"]
    vs, fs, off = [], [], 0
    for uri in uris:
        p = mpath.parent / uri
        if not p.is_file():
            raise WalkcheckError(f"collision file missing: {uri}")
        m = read_mesh(p, up="y")
        vs.append(m.v)
        fs.append(m.f_v + off)
        off += len(m.v)
    planes = 0
    buri = ((d.get("layers") or {}).get("blockers") or {}).get("uri")
    if buri:
        bp = mpath.parent / buri
        if not bp.is_file():
            raise WalkcheckError(f"blockers file missing: {buri}")
        doc = json.loads(bp.read_text(encoding="utf-8"))
        planes = len(doc.get("planes", []))
        bv, bf = bl.blockers_mesh(doc)
        vs.append(bv)
        fs.append(bf + off)
    m4 = zt.from_row_major(d["transform"])
    h = d["origin"]["height_ellipsoidal"]
    rings = []
    for ring in d["footprint_wgs84"]["coordinates"]:
        ecef = np.array([zt.geodetic_to_ecef(lat, lon, h) for lon, lat, *_ in ring])
        rings.append(zt.ecef_to_enu(m4, ecef)[:, :2])
    sp = d.get("spawn")
    start = (tuple(float(x) for x in sp["position_enu"]), "spawn") if sp else ((0.0, 0.0, 0.0), "origin")
    mode = "chunks" if col.get("chunks") else "single"
    info = {"collision_files": len(uris), "collision_mode": mode, "blocker_planes": planes}
    return {"v": np.vstack(vs), "f": np.vstack(fs), "rings": rings, "start": start, "info": info}


def _inside(px, py, rings) -> np.ndarray:
    """Even-odd point in polygon (holes included) for cell centres."""
    out = np.zeros(px.shape, bool)
    for r in rings:
        x, y = r[:, 0], r[:, 1]
        for k in range(len(r) - 1):
            x1, y1, x2, y2 = x[k], y[k], x[k + 1], y[k + 1]
            if y1 == y2:
                continue
            cross = (y1 > py) != (y2 > py)
            xs = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            out ^= cross & (px < xs)
    return out


def _hits(v, f, g):
    """Vertical lines through cell centres x triangles: (cell, z, unit normal z) per crossing."""
    x0, y0, s, nx, ny = g
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    n = np.cross(b - a, c - a)
    ln = np.linalg.norm(n, axis=1)
    lo, hi = np.minimum(np.minimum(a, b), c), np.maximum(np.maximum(a, b), c)
    i0 = np.maximum(np.ceil((lo[:, 0] - x0) / s - 0.5), 0).astype(np.int64)
    i1 = np.minimum(np.floor((hi[:, 0] - x0) / s - 0.5), nx - 1).astype(np.int64)
    j0 = np.maximum(np.ceil((lo[:, 1] - y0) / s - 0.5), 0).astype(np.int64)
    j1 = np.minimum(np.floor((hi[:, 1] - y0) / s - 0.5), ny - 1).astype(np.int64)
    w = np.maximum(i1 - i0 + 1, 0)
    cnt = w * np.maximum(j1 - j0 + 1, 0)
    cnt[(ln <= 1e-12) | (np.abs(n[:, 2]) <= 1e-9 * ln)] = 0
    tri = np.nonzero(cnt)[0]
    cum = np.cumsum(cnt[tri])
    out, k0 = [], 0
    while k0 < len(tri):
        base = cum[k0 - 1] if k0 else 0
        k1 = max(int(np.searchsorted(cum, base + BATCH, "right")), k0 + 1)
        tb = tri[k0:k1]
        t = np.repeat(tb, cnt[tb])
        k = np.arange(len(t)) - np.repeat(np.cumsum(cnt[tb]) - cnt[tb], cnt[tb])
        i, j = i0[t] + k % w[t], j0[t] + k // w[t]
        px, py = x0 + (i + 0.5) * s, y0 + (j + 0.5) * s
        e1, e2 = b[t] - a[t], c[t] - a[t]
        qx, qy = px - a[t, 0], py - a[t, 1]
        den = e1[:, 0] * e2[:, 1] - e2[:, 0] * e1[:, 1]
        u = (qx * e2[:, 1] - e2[:, 0] * qy) / den
        q = (e1[:, 0] * qy - qx * e1[:, 1]) / den
        ok = (u >= -1e-9) & (q >= -1e-9) & (u + q <= 1 + 1e-9)
        z = a[t, 2] + u * e1[:, 2] + q * e2[:, 2]
        out.append((j[ok] * nx + i[ok], z[ok], (n[t, 2] / ln[t])[ok]))
        k0 = k1
    if not out:
        return np.zeros(0, np.int64), np.zeros(0), np.zeros(0)
    return tuple(np.concatenate(x) for x in zip(*out, strict=True))


def _wall_samples(v, f, g):
    """Points every <= spacing/2 on non-walkable triangles (walls, steep and down-facing): (cell, z, part).

    part is which of the cell's 3 x 3 squares (a third of the cell on a side) the point falls in
    (3 * row + column, 0..8), for the capsule positions.
    """
    x0, y0, s, nx, ny = g
    a, b, c = v[f[:, 0]], v[f[:, 1]], v[f[:, 2]]
    n = np.cross(b - a, c - a)
    ln = np.linalg.norm(n, axis=1)
    sel = np.nonzero((ln > 1e-12) & (n[:, 2] < WALKABLE_Z * ln))[0]
    edge = np.max(np.stack([np.linalg.norm(b - a, axis=1), np.linalg.norm(c - a, axis=1),
                            np.linalg.norm(c - b, axis=1)]), axis=0)[sel]  # fmt: skip
    m = np.maximum(np.ceil(edge / (0.5 * s)), 1).astype(np.int64)
    total = int(((m + 1) * (m + 2) // 2).sum())
    if total > MAX_SAMPLES:
        raise WalkcheckError(f"{total} wall samples, over the cap {MAX_SAMPLES}: use a larger --spacing")
    cells, zs, parts = [], [], []
    for mm in np.unique(m):
        t = sel[m == mm]
        ii, jj = np.meshgrid(np.arange(mm + 1), np.arange(mm + 1), indexing="ij")
        keep = ii + jj <= mm
        u, q = ii[keep] / mm, jj[keep] / mm
        p = a[t][:, None] + u[None, :, None] * (b - a)[t][:, None] + q[None, :, None] * (c - a)[t][:, None]
        p = p.reshape(-1, 3)
        fx = np.floor((p[:, 0] - x0) * 3 / s).astype(np.int64)
        fy = np.floor((p[:, 1] - y0) * 3 / s).astype(np.int64)
        ix, iy = fx // 3, fy // 3
        ok = (ix >= 0) & (ix < nx) & (iy >= 0) & (iy < ny)
        cells.append(iy[ok] * nx + ix[ok])
        zs.append(p[ok, 2])
        parts.append((fy[ok] - 3 * iy[ok]) * 3 + fx[ok] - 3 * ix[ok])
    if not cells:
        return np.zeros(0, np.int64), np.zeros(0), np.zeros(0, np.int64)
    return np.concatenate(cells), np.concatenate(zs), np.concatenate(parts)


def _clusters(mask2d, g, edge2d=None) -> list[dict]:
    from scipy import ndimage

    x0, y0, s, _, _ = g
    lab, _ = ndimage.label(mask2d, structure=np.ones((3, 3), int))
    out = []
    for k, sl in enumerate(ndimage.find_objects(lab), start=1):
        here = lab[sl] == k
        box = [x0 + sl[1].start * s, y0 + sl[0].start * s, x0 + sl[1].stop * s, y0 + sl[0].stop * s]
        e = {"cells": int(here.sum()), "bbox": [round(float(x), 4) for x in box]}
        if edge2d is not None:
            e["edge"] = bool(edge2d[sl][here].any())
        out.append(e)
    return sorted(out, key=lambda e: (-e["cells"], e["bbox"]))


def check(v, f, rings, start, source="spawn", spacing=SPACING_M) -> dict:
    """Screening report (dict) for triangles v[f] (zone-local m, Z-up, outward winding)."""
    from scipy import ndimage
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components

    if len(f) == 0:
        raise WalkcheckError("collision mesh has no triangles")
    pts = np.vstack(rings)
    x0, y0 = pts.min(axis=0)
    used = v[np.unique(f)][:, :2]
    mesh_d, foot_d = np.hypot(*np.ptp(used, axis=0)), np.hypot(*np.ptp(pts, axis=0))
    warnings = []
    if mesh_d > SCALE_WARN * foot_d:
        warnings.append(
            f"collision mesh XY bbox diagonal {mesh_d:.1f} m is over {SCALE_WARN:g}x the footprint's"
            f" {foot_d:.1f} m (units? a centimetre mesh reads as all reachable)"
        )
    nx = int(math.ceil((pts[:, 0].max() - x0) / spacing - 1e-9))
    ny = int(math.ceil((pts[:, 1].max() - y0) / spacing - 1e-9))
    if nx * ny > MAX_CELLS:
        raise WalkcheckError(f"grid has {nx * ny} cells, over the cap {MAX_CELLS}: use a larger --spacing")
    g, s, nc = (x0, y0, spacing, nx, ny), spacing, nx * ny
    cx, cy = np.meshgrid(x0 + (np.arange(nx) + 0.5) * s, y0 + (np.arange(ny) + 0.5) * s)
    inside = _inside(cx, cy, rings).reshape(-1)
    (sx, sy, sz) = start
    six, siy = int(math.floor((sx - x0) / s)), int(math.floor((sy - y0) / s))
    if not (0 <= six < nx and 0 <= siy < ny and inside[siy * nx + six]):
        raise WalkcheckError(f"start point ({sx:.3f}, {sy:.3f}) is outside the footprint")
    cell, z, nz = _hits(v, f, g)
    o = np.lexsort((z, cell))
    cell, z, nz = cell[o], z[o], nz[o]
    new = np.ones(len(z), bool)
    new[1:] = (cell[1:] != cell[:-1]) | (z[1:] - z[:-1] > MERGE_Z_M)
    st = np.nonzero(new)[0]
    gc, gz = cell[st], z[st]
    gmax, gmin = np.maximum.reduceat(nz, st), np.minimum.reduceat(nz, st)
    up, down = gmax > 0, gmin < 0
    nxt = np.zeros(len(gz), bool)
    nxt[:-1] = gc[1:] == gc[:-1]
    above = np.full(len(gz), np.inf)
    above[:-1] = np.where(nxt[:-1], gz[1:], np.inf)
    inner = np.zeros(len(gz), bool)
    inner[:-1] = nxt[:-1] & up[1:] & ~down[1:]
    upok = up & ~inner & inside[gc]
    if not upok.any():
        raise WalkcheckError("no up-facing collision surface inside the footprint")
    clear = above - gz
    walk = gmax >= WALKABLE_Z
    cand = upok & walk & (clear >= HEIGHT_M - EPS)
    wc, wz, wp = _wall_samples(v, f, g)
    zb = min(wz.min() if len(wz) else 0.0, gz.min()) - 1.0
    big = max(wz.max() if len(wz) else 0.0, gz.max()) - zb + HEIGHT_M + 2.0
    keys = np.sort(wc * big + (wz - zb))
    pkeys = np.sort((wc * 9 + wp) * big + (wz - zb))
    ci = np.nonzero(cand)[0]
    k = int(RADIUS_M / s)
    disc = [(di, dj) for di in range(-k, k + 1) for dj in range(-k, k + 1)
            if (di * di + dj * dj) * s * s <= RADIUS_M * RADIUS_M + EPS]  # fmt: skip
    fl = np.nonzero(upok & walk)[0]
    fmax = np.full(nc, -np.inf)
    np.maximum.at(fmax, gc[fl], gz[fl])
    foot = np.zeros((2 * k + 1, 2 * k + 1), bool)
    foot[tuple(np.array(disc).T + k)] = True
    fmax = ndimage.maximum_filter(fmax.reshape(ny, nx), footprint=foot, mode="constant", cval=-np.inf)
    # feet: the capsule rests on the highest walkable floor within its radius at most one step above the floor
    feet = np.maximum(gz[ci], fmax.reshape(-1)[gc[ci]])
    hi = np.nonzero(feet > gz[ci] + STEP_M + EPS)[0]  # a floor above the step in reach: search the cells
    feet[hi] = gz[ci[hi]]
    fkeys = gc[fl] * big + (gz[fl] - zb)
    for di, dj in disc:
        ii, jj = gc[ci[hi]] % nx + di, gc[ci[hi]] // nx + dj
        ok = (ii >= 0) & (ii < nx) & (jj >= 0) & (jj < ny)
        base = (jj * nx + ii) * big - zb
        n = np.searchsorted(fkeys, base + gz[ci[hi]] + STEP_M + EPS, "right") - 1
        up_ = ok & (n >= 0) & (fkeys[np.maximum(n, 0)] > base + gz[ci[hi]])
        feet[hi[up_]] = np.maximum(feet[hi[up_]], gz[fl[n[up_]]])
    # nine capsule positions per cell (the centres of its 3 x 3 squares): a floor is blocked when each of them
    # has a wall sample (at the centre of its square) within the radius, one step to HEIGHT_M above the feet
    sub = np.array([(ax, ay) for ay in (-1, 0, 1) for ax in (-1, 0, 1)])
    k = int(RADIUS_M / s) + 1
    offs = []
    for di in range(-k, k + 1):
        for dj in range(-k, k + 1):
            dx = 3 * di + sub[None, :, 0] - sub[:, None, 0]
            dy = 3 * dj + sub[None, :, 1] - sub[:, None, 1]
            near_ = (dx * dx + dy * dy) * (s / 3) ** 2 <= RADIUS_M * RADIUS_M + EPS
            mask = (near_ * (1 << np.arange(9))[:, None]).sum(axis=0)
            if mask.any():
                offs.append((not (mask == 511).all(), di, dj, mask))
    hasw = np.zeros(nc, np.uint8)
    hasw[wc] = 1
    hasw = ndimage.maximum_filter(hasw.reshape(ny, nx), size=2 * k + 1, mode="constant").reshape(-1)
    act = np.nonzero(hasw[gc[ci]])[0]  # candidates with a wall sample near enough to matter, not yet blocked
    bits = np.zeros(len(ci), np.int64)
    for partial, di, dj, mask in sorted(offs, key=lambda e: e[0]):
        ii, jj = gc[ci[act]] % nx + di, gc[ci[act]] // nx + dj
        ok = (ii >= 0) & (ii < nx) & (jj >= 0) & (jj < ny)
        base = (jj * nx + ii) * big - zb + feet[act]
        n_lo = np.searchsorted(keys, base + STEP_M + EPS, "right")
        n_hi = np.searchsorted(keys, base + HEIGHT_M, "right")
        hit = np.nonzero(ok & (n_hi > n_lo))[0]
        if not partial:
            bits[act[hit]] = 511
        for c9 in np.nonzero(mask)[0] if partial else ():
            pb = ((jj[hit] * nx + ii[hit]) * 9 + c9) * big - zb + feet[act[hit]]
            n_lo = np.searchsorted(pkeys, pb + STEP_M + EPS, "right")
            n_hi = np.searchsorted(pkeys, pb + HEIGHT_M, "right")
            bits[act[hit[n_hi > n_lo]]] |= mask[c9]
        act = act[bits[act] != 511]
    stand = np.zeros(len(gz), bool)
    stand[ci[bits != 511]] = True
    top = sz + (SPAWN_TOL_M if source == "spawn" else PROBE_M)
    here = np.nonzero(upok & (gc == siy * nx + six) & (gz <= top))[0]
    if not len(here):
        raise WalkcheckError(f"no floor under the start point ({sx:.3f}, {sy:.3f}, {sz:.3f})")
    s0 = here[-1]
    if not stand[s0]:
        raise WalkcheckError(
            f"start floor at z {gz[s0]:.3f} is not standable (steep, low or within {RADIUS_M} m of a wall)"
        )
    sid = np.nonzero(stand)[0]
    sc = gc[sid]
    first = np.ones(len(sid), bool)
    first[1:] = sc[1:] != sc[:-1]
    rank = np.arange(len(sid)) - np.maximum.accumulate(np.where(first, np.arange(len(sid)), 0))
    table = np.full((nc, int(rank.max()) + 1), -1, np.int64)
    table[sc, rank] = np.arange(len(sid))
    rows, cols = [], []
    ai, aj = np.meshgrid(np.arange(nx), np.arange(ny))
    ai, aj = ai.reshape(-1), aj.reshape(-1)
    hw = np.zeros(nc, bool)
    hw[wc] = True
    for di, dj in NEIGHBOURS:
        ok = (ai + di >= 0) & (ai + di < nx) & (aj + dj < ny)
        ta, tb = table[ok], table[np.nonzero(ok)[0] + dj * nx + di]
        for ka in range(table.shape[1]):
            for kb in range(table.shape[1]):
                p, q = ta[:, ka], tb[:, kb]
                m = (p >= 0) & (q >= 0)
                m[m] = np.abs(gz[sid[p[m]]] - gz[sid[q[m]]]) <= STEP_M + EPS
                # J-41c: no link when either cell has a wall sample over a step (and at most HEIGHT_M) above
                # the lower floor
                w = np.nonzero(m)[0]
                w = w[hw[sc[p[w]]] | hw[sc[q[w]]]]
                lo = np.minimum(gz[sid[p[w]]], gz[sid[q[w]]]) - zb
                for cc in (sc[p[w]], sc[q[w]]):
                    n_lo = np.searchsorted(keys, cc * big + lo + STEP_M + EPS, "right")
                    n_hi = np.searchsorted(keys, cc * big + lo + HEIGHT_M, "right")
                    m[w[n_hi > n_lo]] = False
                rows.append(p[m])
                cols.append(q[m])
    r, c = np.concatenate(rows), np.concatenate(cols)
    _, lab = connected_components(
        coo_matrix((np.ones(len(r)), (r, c)), shape=(len(sid),) * 2), directed=False
    )
    lab0 = lab[np.searchsorted(sid, s0)]
    reach = lab == lab0
    reach2 = np.zeros(nc, bool)
    reach2[sc[reach]] = True
    rz = np.full(nc, np.inf)
    np.minimum.at(rz, sc[reach], gz[sid[reach]])
    dist, ind = ndimage.distance_transform_edt(~reach2.reshape(ny, nx), return_indices=True)
    near = (dist.reshape(-1) * s <= RADIUS_M + s + EPS) & ~reach2 & inside
    zref = rz.reshape(ny, nx)[ind[0], ind[1]].reshape(-1)[gc]
    dz, gn = gz - zref, near[gc]
    flags = {key: np.zeros(nc, bool) for key in CLASSES}
    support = np.zeros(nc, bool)
    support[gc[up & gn & (dz <= HEIGHT_M)]] = True
    flags["hole"] = near & ~support
    flags["snag"][gc[gn & stand & (dz > STEP_M + EPS) & (dz <= SNAG_MAX_M)]] = True
    steep = gn & upok & ~walk & (clear >= HEIGHT_M - EPS) & (dz >= -STEP_M) & (dz <= SNAG_MAX_M)
    flags["steep"][gc[steep]] = True
    low = gn & upok & walk & (clear < HEIGHT_M - EPS) & (np.abs(dz) <= STEP_M + EPS)
    flags["low_clearance"][gc[low]] = True
    anyup = np.zeros(nc, bool)
    anyup[gc[up]] = True
    full = (inside & ~anyup).reshape(ny, nx)
    lab2, _ = ndimage.label(full, structure=np.ones((3, 3), int))
    out = np.pad(~inside.reshape(ny, nx), 1, constant_values=True)
    touch = ndimage.binary_dilation(out, structure=np.ones((3, 3), bool))[1:-1, 1:-1] & full
    edge2 = np.isin(lab2, np.unique(lab2[touch])) & full
    defects = {}
    for key in CLASSES:
        cl = _clusters(flags[key].reshape(ny, nx), g, edge2 if key == "hole" else None)
        defects[key] = {"cells": int(flags[key].sum()), "clusters": cl}
    defects["hole"]["inner_cells"] = sum(e["cells"] for e in defects["hole"]["clusters"] if not e["edge"])
    comps = []
    for k in np.unique(lab):
        mk = lab == k
        if mk.sum() * s * s < COMPONENT_MIN_M2 - EPS:
            continue
        ci2 = sc[mk]
        box = [x0 + (ci2 % nx).min() * s, y0 + (ci2 // nx).min() * s,
               x0 + ((ci2 % nx).max() + 1) * s, y0 + ((ci2 // nx).max() + 1) * s]  # fmt: skip
        comps.append({"area_m2": round(float(mk.sum() * s * s), 4), "bbox": [round(float(x), 4) for x in box],
                      "spawn": bool(k == lab0)})  # fmt: skip
    comps.sort(key=lambda e: (-e["area_m2"], e["bbox"]))
    return {
        "schema": "golmok-walkcheck/1",
        "note": NOTE,
        "limits": {
            "radius_m": RADIUS_M,
            "half_height_m": HALF_HEIGHT_M,
            "step_m": STEP_M,
            "walkable_deg": WALKABLE_DEG,
            "snag_max_m": SNAG_MAX_M,
        },
        "grid": {"spacing_m": s, "cells": nc, "inside": int(inside.sum()), "triangles": int(len(f))},
        "warnings": warnings,
        "start": {"xyz": [round(float(x), 4) for x in (sx, sy, gz[s0])], "source": source},
        "reachable_m2": round(float(reach.sum() * s * s), 4),
        "components": comps,
        "defects": defects,
    }


def format_report(rep: dict, info: dict | None = None) -> list[str]:
    lim, g, d = rep["limits"], rep["grid"], rep["defects"]
    lines = [f"walkcheck: {rep['note']}"]
    r, hh, st, wd = lim["radius_m"], lim["half_height_m"], lim["step_m"], lim["walkable_deg"]
    lines.append(f"limits: radius_m {r:.2f} half_height_m {hh:.2f} step_m {st:.2f} walkable_deg {wd:.0f}")
    if info:
        mode, files, planes = info["collision_mode"], info["collision_files"], info["blocker_planes"]
        lines.append(f"input: {mode} files {files} blocker_planes {planes} triangles {g['triangles']}")
    lines.append(f"grid: spacing_m {g['spacing_m']:.2f} cells {g['cells']} inside {g['inside']}")
    lines += [f"warning: {w}" for w in rep.get("warnings", [])]
    x, y, z = rep["start"]["xyz"]
    lines.append(f"start: {rep['start']['source']} {x:.3f} {y:.3f} {z:.3f}")
    lines.append(f"reachable_m2 {rep['reachable_m2']:.2f}")
    lines.append(f"components {len(rep['components'])} (>= {COMPONENT_MIN_M2:.1f} m2)")
    for e in rep["components"]:
        b = e["bbox"]
        tag = " spawn" if e["spawn"] else ""
        lines.append(
            f"  component {e['area_m2']:.2f} m2 bbox {b[0]:.2f},{b[1]:.2f}..{b[2]:.2f},{b[3]:.2f}{tag}"
        )
    for key in CLASSES:
        extra = f" inner {d['hole']['inner_cells']}" if key == "hole" else ""
        lines.append(f"{key}_cells {d[key]['cells']} clusters {len(d[key]['clusters'])}{extra}")
        for e in d[key]["clusters"]:
            b = e["bbox"]
            tag = (" edge" if e["edge"] else " inner") if key == "hole" else ""
            lines.append(f"  {key} {e['cells']} bbox {b[0]:.2f},{b[1]:.2f}..{b[2]:.2f},{b[3]:.2f}{tag}")
    return lines


def _spacing(text: str) -> float:
    import argparse

    try:
        x = float(text)
    except ValueError:
        x = math.nan
    if not (math.isfinite(x) and x > 0):
        raise argparse.ArgumentTypeError(f"--spacing must be a finite number of metres above 0, not {text!r}")
    return x


def _fail_on(text: str) -> list[str]:
    import argparse

    keys = [k for k in text.split(",") if k]
    bad = [k for k in keys if k not in (*CLASSES, "inner_hole")]
    if bad or not keys:
        raise argparse.ArgumentTypeError(f"--fail-on: one or more of {', '.join((*CLASSES, 'inner_hole'))}")
    return keys


def add_subparser(sub) -> None:
    p = sub.add_parser(
        "walkcheck",
        help="충돌 메시 보행 선별(screening, not a verdict — G2는 PIE 걷기)",
        description="Offline walkability screening of a zone collision mesh with the player's capsule "
        f"(radius {RADIUS_M} m, half height {HALF_HEIGHT_M} m, step {STEP_M} m, walkable {WALKABLE_DEG:g} "
        "deg). "
        "Screening, not a verdict: 2.5D grid, no capsule sweep, no perching or jitter; G2 stays a PIE walk.",
    )
    p.add_argument(
        "manifest", type=Path, help="zone manifest.json (layers.collision, blockers, footprint, spawn)"
    )
    p.add_argument("--spacing", type=_spacing, default=SPACING_M, help="grid spacing (m)")
    p.add_argument("--json", type=Path, help="write the report as JSON")
    p.add_argument(
        "--fail-on", type=_fail_on, default=[], help="exit 1 if any: hole,inner_hole,snag,steep,low_clearance"
    )
    p.set_defaults(func=run)


def run(args) -> int:
    z = load_zone(args.manifest)
    rep = check(z["v"], z["f"], z["rings"], z["start"][0], z["start"][1], args.spacing)
    rep["input"] = z["info"]
    for line in format_report(rep, z["info"]):
        print(line)
    if args.json:
        Path(args.json).write_text(json.dumps(rep, indent=2) + "\n", encoding="utf-8")
    d = rep["defects"]
    counts = {**{k: d[k]["cells"] for k in CLASSES}, "inner_hole": d["hole"]["inner_cells"]}
    failed = [k for k in args.fail_on if counts[k] > 0]
    if failed:
        print(f"fail-on: {','.join(failed)}")
        return 1
    return 0

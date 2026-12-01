"""WP-15b: cross-check Map/GolmokMapModel.h (pure C++ map model) in g++ / clang++ CI.

The header has no Unreal dependency, so fixtures/ue/mapmodel_driver.cpp compiles it (with GolmokMapMath.h)
into a small stdin/stdout driver, built with -Wshadow -Wconversion on top of the travel-math flags (UE builds
shadowed variables as errors). Checked against a Python mirror: the markers, pixels and headings are
written from the formulas, while the hit test mirror (mirror_hit) is HitTest ported line by line, so it
checks the driver against the same rules, not against an independent derivation:

- markers: NW / SE corners through the bbox -> pixel formula (linear and Web Mercator), per-axis growth
  to the minimum size around the middle, closed on-texture test, interior / other-region zones not
  travelable, visited / current flags, non-finite or inverted bboxes and invalid textures give invalid
  markers that keep only Index and the caller flags (GolmokMapMath's invalid rule, and a Web Mercator
  texture with no Mercator height: both ends beyond the same +-85.0511 deg clamp, or one ulp high), and
  so do absurd inputs whose corners or centre are not finite (a +-1e308 bbox, a zone off a texture
  1e-310 deg wide, an infinite minimum size, a centre that overflows on the x or the y axis);
- hit test: smallest containing rect, then nearest centre within the radius, earlier marker on ties,
  travelable-only for a click;
- heading: 90 - yaw (east 0 -> 90, north 90 -> 0), and on a texture with non-square ground pixels the
  direction of a 1 cm ground step through GolmokMapMath::LonLatToPixel; the player marker is invalid
  (all zero) for an invalid texture, a non-finite lon / lat and a non-finite pixel position, while a
  non-finite yaw (NaN, +-inf) keeps it valid with heading 0;
- view: fit scale, texture <-> view round trips, ZoomAt keeps the point under the cursor fixed (1e-9),
  pan, ClampView keeps the viewport inside the texture and reaches its edges;
- the committed synthetic Zone Index (z_synthetic_001 / _interior / 002) on a texture around it.
Skipped when no C++ compiler is on PATH (the purity check still runs).
"""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
from zone_util import REPO

SOURCE_DIR = REPO / "unreal" / "Golmok" / "Source" / "Golmok"  # the header includes "Map/GolmokMapMath.h"
HEADER = SOURCE_DIR / "Map" / "GolmokMapModel.h"
DRIVER_SRC = Path(__file__).parent / "fixtures" / "ue" / "mapmodel_driver.cpp"
ZONES_JSON = REPO / "unreal" / "Golmok" / "Content" / "Golmok" / "Zones" / "index" / "zones.json"
ALLOWED_INCLUDES = {"cmath", "cstddef"}
# Unreal / Windows macro names (AssertionMacros.h check / verify / ensure, Platform.h TEXT,
# UnrealMathUtility.h PI and *_NUMBER, CoreMiscDefines.h INDEX_NONE, Windows min / max) stay out of the code.
MACRO_NAMES = (
    "PI",
    "UE_PI",
    "SMALL_NUMBER",
    "KINDA_SMALL_NUMBER",
    "BIG_NUMBER",
    "INDEX_NONE",
    "check",
    "verify",
    "ensure",
    "TEXT",
    "min",
    "max",
)
R_EARTH = 6378137.0


@pytest.fixture(scope="module")
def driver(tmp_path_factory) -> Path:
    compiler = next((p for name in ("g++", "clang++", "c++") if (p := shutil.which(name))), None)
    if not compiler:
        pytest.skip("no g++/clang++ on PATH")
    exe = tmp_path_factory.mktemp("mapmodel") / ("driver.exe" if sys.platform == "win32" else "driver")
    cmd = [
        compiler,
        "-std=c++17",
        "-ffp-contract=off",  # as test_ue_travel_math.py: no FMA contraction on arm64 clang
        "-O1",
        "-Wall",
        "-Wextra",
        "-Werror",
        "-pedantic",
        "-Wshadow",
        "-Wconversion",
        f"-I{SOURCE_DIR}",
        str(DRIVER_SRC),
        "-o",
        str(exe),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0 and not res.stderr.strip(), res.stdout + res.stderr
    return exe


def run(driver: Path, lines: list[str]) -> list[list[float]]:
    out = subprocess.run(
        [str(driver)],
        input="\n".join(lines) + "\n",
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=True,
    ).stdout
    rows = [[float(v) for v in line.split()] for line in out.splitlines()]
    assert len(rows) == len(lines)
    return rows


def fmt(*values) -> str:
    return " ".join(repr(float(v)) for v in values)


# ---- Python mirror -----------------------------------------------------------------------------------------


def merc_y(lat: float) -> float:
    lat = max(-85.0511287798066, min(85.0511287798066, lat))
    return (1.0 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2.0


def to_pixel(tex, w, h, merc, lon, lat):
    west, south, east, north = tex
    u = (lon - west) / (east - west)
    if merc:
        top, bottom = merc_y(north), merc_y(south)
        v = (merc_y(lat) - top) / (bottom - top)
    else:
        v = (north - lat) / (north - south)
    return u * w, v * h


def finite(*xs) -> bool:
    return all(math.isfinite(x) for x in xs)


def tex_ok(tex, w, h, merc) -> bool:
    ok = finite(*tex) and tex[2] > tex[0] and tex[3] > tex[1] and w > 0 and h > 0
    return ok and (not merc or merc_y(tex[1]) > merc_y(tex[3]))


def grow(lo, hi, size):
    if size > hi - lo:
        mid = 0.5 * (lo + hi)
        return mid - 0.5 * size, mid + 0.5 * size
    return lo, hi


def mirror_markers(tex, w, h, merc, zones, current, minpx):
    out = []
    for i, (west, south, east, north, interior, visited, outside) in enumerate(zones):
        m = dict(
            index=i,
            rect=(0.0, 0.0, 0.0, 0.0),
            c=(0.0, 0.0),
            valid=0,
            on=0,
            visited=int(visited),
            current=int(i == current),
            travel=0,
        )
        if tex_ok(tex, w, h, merc) and finite(west, south, east, north) and east >= west and north >= south:
            x0, y0 = to_pixel(tex, w, h, merc, west, north)
            x1, y1 = to_pixel(tex, w, h, merc, east, south)
            x0, x1 = grow(x0, x1, minpx)
            y0, y1 = grow(y0, y1, minpx)
            c = (0.5 * (x0 + x1), 0.5 * (y0 + y1))
            if finite(x0, y0, x1, y1, *c):
                m.update(rect=(x0, y0, x1, y1), c=c, valid=1)
                m["on"] = int(x1 >= 0.0 and x0 <= w and y1 >= 0.0 and y0 <= h)
                m["travel"] = int(not interior and not outside)
        out.append(m)
    return out


def markers_cmd(tex, w, h, merc, zones, current, minpx) -> str:
    body = " ".join(f"{fmt(z[0], z[1], z[2], z[3])} {int(z[4])} {int(z[5])} {int(z[6])}" for z in zones)
    return f"markers {fmt(*tex)} {w} {h} {merc} {current} {fmt(minpx)} {len(zones)} {body}".rstrip()


def parse_markers(row: list[float]) -> list[dict]:
    assert len(row) % 12 == 0
    out = []
    for k in range(0, len(row), 12):
        r = row[k : k + 12]
        out.append(
            dict(
                index=int(r[0]),
                rect=tuple(r[1:5]),
                c=tuple(r[5:7]),
                valid=int(r[7]),
                on=int(r[8]),
                visited=int(r[9]),
                current=int(r[10]),
                travel=int(r[11]),
            )
        )
    return out


def assert_markers(got: list[dict], want: list[dict], tol=1e-9):
    assert len(got) == len(want)
    for g, e in zip(got, want, strict=True):
        assert (g["index"], g["valid"], g["on"], g["visited"], g["current"], g["travel"]) == (
            e["index"],
            e["valid"],
            e["on"],
            e["visited"],
            e["current"],
            e["travel"],
        )
        assert np.abs(np.array(g["rect"]) - np.array(e["rect"])).max() <= tol
        assert np.abs(np.array(g["c"]) - np.array(e["c"])).max() <= tol


def mirror_hit(rects, px, py, radius, only):
    """rects: (x0, y0, x1, y1, valid, on, travel)."""
    if not finite(px, py):
        return -1
    ok = [bool(r[4] and r[5] and (r[6] or not only)) for r in rects]
    best, best_area = -1, 0.0
    for i, r in enumerate(rects):
        if ok[i] and r[0] <= px <= r[2] and r[1] <= py <= r[3]:
            area = (r[2] - r[0]) * (r[3] - r[1])
            if best < 0 or area < best_area:
                best, best_area = i, area
    if best >= 0 or not (radius >= 0.0) or not math.isfinite(radius):
        return best
    best_d2 = 0.0
    for i, r in enumerate(rects):
        if not ok[i]:
            continue
        dx, dy = px - 0.5 * (r[0] + r[2]), py - 0.5 * (r[1] + r[3])
        d2 = dx * dx + dy * dy
        if d2 <= radius * radius and (best < 0 or d2 < best_d2):
            best, best_d2 = i, d2
    return best


def hit_cmd(px, py, radius, only, rects) -> str:
    body = " ".join(f"{fmt(*r[:4])} {int(r[4])} {int(r[5])} {int(r[6])}" for r in rects)
    return f"hit {fmt(px, py, radius)} {int(only)} {len(rects)} {body}".rstrip()


def heading_diff(a: float, b: float) -> float:
    return abs((a - b + 180.0) % 360.0 - 180.0)


TEX = (126.9150, 37.5550, 126.9350, 37.5700)


# ---- purity ------------------------------------------------------------------------------------------------


def strip_comments(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", " ", text, flags=re.S)
    return re.sub(r"//[^\n]*", "", text)


def test_header_is_pure():
    text = HEADER.read_text(encoding="utf-8")
    assert text.lstrip().startswith("#pragma once")
    assert re.findall(r'^#include\s+"([^"]+)"', text, re.M) == ["Map/GolmokMapMath.h"]
    assert set(re.findall(r"^#include\s+<([^>]+)>", text, re.M)) <= ALLOWED_INCLUDES
    code = strip_comments(text)
    assert "namespace GolmokMapModel" in code
    for banned in (
        "CoreMinimal",
        "UCLASS",
        "UE_LOG",
        "std::min",
        "std::max",
        "std::vector",
        "std::string",
        "printf",
        "FVector",
        "using namespace",
        "new ",
        "malloc",
    ):
        assert banned not in code, banned
    hits = [name for name in MACRO_NAMES if re.search(rf"\b{name}\b", code)]
    assert hits == []


# ---- markers -----------------------------------------------------------------------------------------------


def random_zones(rng, n):
    zones = []
    for _ in range(n):
        lon = rng.uniform(TEX[0] - 0.002, TEX[2] + 0.002)
        lat = rng.uniform(TEX[1] - 0.002, TEX[3] + 0.002)
        dl, dp = rng.uniform(0.0, 0.002), rng.uniform(0.0, 0.0015)
        zones.append(
            (
                lon,
                lat,
                lon + dl,
                lat + dp,
                bool(rng.integers(2)),
                bool(rng.integers(2)),
                bool(rng.integers(2)),
            )
        )
    return zones


@pytest.mark.parametrize("merc", [0, 1])
@pytest.mark.parametrize("minpx", [0.0, 12.0, 40.0])
def test_markers_match_mirror(driver, merc, minpx):
    rng = np.random.default_rng(42 + merc)
    zones = random_zones(rng, 30)
    (row,) = run(driver, [markers_cmd(TEX, 2048, 1536, merc, zones, 7, minpx)])
    assert_markers(parse_markers(row), mirror_markers(TEX, 2048, 1536, merc, zones, 7, minpx))


def test_marker_corners_are_map_math_pixels(driver):
    zones = [
        (126.9200, 37.5600, 126.9260, 37.5650, False, False, False),
        (126.9300, 37.5580, 126.9310, 37.5585, False, False, False),
    ]
    for merc in (0, 1):
        (row,) = run(driver, [markers_cmd(TEX, 1000, 800, merc, zones, -1, 0.0)])
        ms = parse_markers(row)
        lines = []
        for z in zones:
            lines += [
                f"l2p {fmt(*TEX)} 1000 800 {merc} {fmt(z[0], z[3])}",
                f"l2p {fmt(*TEX)} 1000 800 {merc} {fmt(z[2], z[1])}",
            ]
        px = run(driver, lines)
        for k, m in enumerate(ms):
            assert m["rect"] == (
                px[2 * k][0],
                px[2 * k][1],
                px[2 * k + 1][0],
                px[2 * k + 1][1],
            )  # same call, bit-exact
        back = run(driver, [f"p2l {fmt(*TEX)} 1000 800 {merc} {fmt(m['rect'][0], m['rect'][1])}" for m in ms])
        for z, (lon, lat, ok) in zip(zones, back, strict=True):
            assert ok == 1.0 and abs(lon - z[0]) < 1e-11 and abs(lat - z[3]) < 1e-11


def test_min_marker_growth_is_per_axis_around_the_middle(driver):
    point = (126.9250, 37.5625, 126.9250, 37.5625, False, False, False)  # zero size
    thin = (126.9200, 37.5625, 126.9300, 37.5625, False, False, False)  # wide, zero height
    big = (126.9200, 37.5600, 126.9300, 37.5650, False, False, False)
    zones = [point, thin, big]
    (row,) = run(driver, [markers_cmd(TEX, 2000, 1500, 0, zones, -1, 10.0)])
    p, t, b = parse_markers(row)
    cx, cy = to_pixel(TEX, 2000, 1500, 0, 126.9250, 37.5625)
    assert p["rect"] == pytest.approx((cx - 5.0, cy - 5.0, cx + 5.0, cy + 5.0), abs=1e-9)
    assert p["c"] == pytest.approx((cx, cy), abs=1e-9)
    tx0, _ = to_pixel(TEX, 2000, 1500, 0, 126.9200, 37.5625)
    tx1, _ = to_pixel(TEX, 2000, 1500, 0, 126.9300, 37.5625)
    assert t["rect"] == pytest.approx((tx0, cy - 5.0, tx1, cy + 5.0), abs=1e-9)
    assert b["rect"] == pytest.approx(mirror_markers(TEX, 2000, 1500, 0, [big], -1, 0.0)[0]["rect"], abs=1e-9)
    for minpx in (0.0, -10.0, float("nan")):
        (row,) = run(driver, [markers_cmd(TEX, 2000, 1500, 0, [point], -1, minpx)])
        (m,) = parse_markers(row)
        assert m["rect"][0] == m["rect"][2] and m["rect"][1] == m["rect"][3]


def test_flags_interior_outside_visited_current(driver):
    base = (126.9200, 37.5600, 126.9210, 37.5610)
    zones = [(*base, i, v, o) for i in (False, True) for v in (False, True) for o in (False, True)]
    for current in (-1, 0, 5, 8, 100):
        (row,) = run(driver, [markers_cmd(TEX, 1024, 1024, 1, zones, current, 0.0)])
        ms = parse_markers(row)
        assert [m["index"] for m in ms] == list(range(8))
        assert [m["travel"] for m in ms] == [int(not z[4] and not z[6]) for z in zones]
        assert [m["visited"] for m in ms] == [int(z[5]) for z in zones]
        assert [m["current"] for m in ms] == [int(k == current) for k in range(8)]
        assert all(m["valid"] == 1 and m["on"] == 1 for m in ms)


def test_on_texture_is_the_closed_rectangle(driver):
    w, h = 1000, 800
    lon_of = lambda px: TEX[0] + px / w * (TEX[2] - TEX[0])  # noqa: E731
    lat_of = lambda py: TEX[3] - py / h * (TEX[3] - TEX[1])  # noqa: E731
    zones = [
        (lon_of(-50), lat_of(100), lon_of(0), lat_of(50), False, False, False),  # touches x = 0
        (lon_of(-50), lat_of(100), lon_of(-1), lat_of(50), False, False, False),  # left of the texture
        (
            lon_of(990),
            lat_of(900),
            lon_of(1100),
            lat_of(790),
            False,
            False,
            False,
        ),  # overlaps the south-east corner
        (lon_of(1001), lat_of(10), lon_of(1100), lat_of(5), False, False, False),  # east of the texture
        (TEX[2], lat_of(100), lon_of(1100), lat_of(50), False, False, False),  # touches x = w
        (lon_of(100), lat_of(900), lon_of(150), TEX[1], False, False, False),  # touches y = h
        (lon_of(100), TEX[3], lon_of(150), lat_of(-50), False, False, False),  # touches y = 0
    ]
    (row,) = run(driver, [markers_cmd(TEX, w, h, 0, zones, -1, 0.0)])
    assert [m["on"] for m in parse_markers(row)] == [1, 0, 1, 0, 1, 1, 1]
    assert [m["on"] for m in mirror_markers(TEX, w, h, 0, zones, -1, 0.0)] == [1, 0, 1, 0, 1, 1, 1]


def test_non_finite_and_inverted_inputs_give_invalid_markers(driver):
    nan, inf = float("nan"), float("inf")
    good = (126.9200, 37.5600, 126.9210, 37.5610, False, True, False)
    bad = [
        (nan, 37.5600, 126.9210, 37.5610, False, True, False),
        (126.9200, 37.5600, inf, 37.5610, False, True, False),
        (126.9200, -inf, 126.9210, 37.5610, False, True, False),
        (126.9210, 37.5600, 126.9200, 37.5610, False, True, False),  # east < west
        (126.9200, 37.5610, 126.9210, 37.5600, False, True, False),  # north < south
    ]
    (row,) = run(driver, [markers_cmd(TEX, 1024, 1024, 0, [good, *bad], 3, 20.0)])
    ms = parse_markers(row)
    assert ms[0]["valid"] == 1 and ms[0]["travel"] == 1
    for m in ms[1:]:
        assert (m["valid"], m["on"], m["travel"], m["rect"], m["c"]) == (
            0,
            0,
            0,
            (0.0, 0.0, 0.0, 0.0),
            (0.0, 0.0),
        )
        assert m["visited"] == 1  # caller flags pass through
    assert ms[3]["current"] == 1
    for tex, w, h in [
        ((126.93, 37.555, 126.915, 37.57), 1024, 1024),
        (TEX, 0, 1024),
        (TEX, 1024, 0),
        ((nan, *TEX[1:]), 1024, 1024),
        ((TEX[0], TEX[1], inf, TEX[3]), 1024, 1024),
    ]:
        (row,) = run(driver, [markers_cmd(tex, w, h, 1, [good], -1, 20.0)])
        (m,) = parse_markers(row)
        assert (m["valid"], m["on"], m["travel"], m["rect"]) == (0, 0, 0, (0.0, 0.0, 0.0, 0.0))
        # GolmokMapMath's own rule where it refuses the texture (IsValid, size): (0, 0, outside)
        if not (tex[2] > tex[0] and tex[3] > tex[1]) or w <= 0 or h <= 0:
            (l2p,) = run(driver, [f"l2p {fmt(*tex)} {w} {h} 1 {fmt(good[0], good[3])}"])
            assert l2p == [0.0, 0.0, 0.0]


def test_mercator_texture_with_both_ends_past_the_clamp_is_invalid(driver):
    # Both ends beyond the same +-85.0511 deg: MercatorY clamps them to one row, so the Web Mercator texture
    # has no height in pixels (LonLatToPixel would divide by zero) - invalid like an inverted bbox. As a
    # linear texture the same bbox is fine.
    zone_n = (126.2, 86.5, 126.4, 87.0, False, True, False)
    zone_s = (126.2, -87.0, 126.4, -86.5, False, True, False)
    for tex, zone in [((126.0, 86.0, 127.0, 88.0), zone_n), ((126.0, -88.0, 127.0, -86.0), zone_s)]:
        lat = 0.5 * (zone[1] + zone[3])
        rows = run(
            driver,
            [
                markers_cmd(tex, 1024, 1024, 1, [zone], 0, 0.0),
                f"player {fmt(*tex)} 1024 1024 1 {fmt(126.5, lat, 30.0)}",
                markers_cmd(tex, 1024, 1024, 0, [zone], 0, 0.0),
                f"player {fmt(*tex)} 1024 1024 0 {fmt(126.5, lat, 30.0)}",
            ],
        )
        (m,) = parse_markers(rows[0])
        assert (m["valid"], m["on"], m["travel"], m["rect"], m["c"]) == (0, 0, 0, (0.0,) * 4, (0.0, 0.0))
        assert (m["visited"], m["current"]) == (1, 1)  # caller flags pass through
        assert_markers([m], mirror_markers(tex, 1024, 1024, 1, [zone], 0, 0.0))
        assert rows[1] == [0.0, 0.0, 0.0, 0.0, 0.0]
        (m,) = parse_markers(rows[2])
        assert (m["valid"], m["on"], m["travel"]) == (1, 1, 1) and finite(*m["rect"], *m["c"])
        assert_markers([m], mirror_markers(tex, 1024, 1024, 0, [zone], 0, 0.0))
        assert rows[3][3:] == [1.0, 1.0] and finite(*rows[3][:3])
    # One end past the clamp, or the ends on both sides of the equator past it: a Mercator height, valid.
    for tex in [(126.0, 84.0, 127.0, 88.0), (126.0, -86.0, 127.0, 86.0)]:
        (row,) = run(driver, [markers_cmd(tex, 1024, 1024, 1, [zone_n], 0, 0.0)])
        (m,) = parse_markers(row)
        assert m["valid"] == 1 and finite(*m["rect"], *m["c"])
        assert_markers([m], mirror_markers(tex, 1024, 1024, 1, [zone_n], 0, 0.0))


def test_mercator_texture_one_ulp_high_is_invalid(driver):
    # MercatorY rounds both ends of a texture one ulp high at 37.5 deg to one value: no Mercator height, so
    # the marker and the player are invalid; the same bbox as a linear texture has a height and stays valid.
    # Only the results through MakeMarker and BuildPlayer are pinned, and their pixel check refuses the NaN y
    # as well, so IsValidTexture's Mercator-height term makes no difference the driver can see; its own use in
    # HeadingOnTextureDeg (fallback to HeadingScreenDeg) has no driver command and is not tested here.
    north = math.nextafter(37.5, 90.0)
    tex = (126.0, 37.5, 127.0, north)
    zone = (126.2, 37.5, 126.4, north, False, True, False)
    rows = run(
        driver,
        [
            markers_cmd(tex, 1024, 1024, 1, [zone], 0, 0.0),
            f"player {fmt(*tex)} 1024 1024 1 {fmt(126.5, 37.5, 30.0)}",
            markers_cmd(tex, 1024, 1024, 0, [zone], 0, 0.0),
        ],
    )
    (m,) = parse_markers(rows[0])
    assert (m["index"], m["valid"], m["on"], m["travel"]) == (0, 0, 0, 0)
    assert (m["rect"], m["c"], m["visited"], m["current"]) == ((0.0,) * 4, (0.0, 0.0), 1, 1)
    assert_markers([m], mirror_markers(tex, 1024, 1024, 1, [zone], 0, 0.0))
    assert rows[1] == [0.0] * 5
    (m,) = parse_markers(rows[2])
    assert m["valid"] == 1 and finite(*m["rect"], *m["c"])
    assert_markers([m], mirror_markers(tex, 1024, 1024, 0, [zone], 0, 0.0))


def test_absurd_inputs_with_non_finite_pixels_give_invalid_markers(driver):
    # Absurd inputs (finite bboxes and textures, or an infinite minimum size) whose corners come out infinite
    # or whose centre overflows on one axis: invalid like a non-finite bbox, keeping Index and the caller
    # flags (a marker at +-inf would hold every click point). A non-finite corner always makes the centre on
    # its axis non-finite, so dropping the header's corner terms changes nothing here; each centre term has a
    # case of its own with finite corners: thin (x) and flat (y).
    tex = (126.0, 37.0, 127.0, 38.0)
    good = (126.2, 37.2, 126.3, 37.3, False, True, False)
    wide = (-1e308, 37.2, 1e308, 37.3, False, True, False)  # x corners -inf / +inf, centre NaN
    tall = (126.2, -1e308, 126.3, 1e308, False, True, False)  # y corners (linear); Mercator clamps them
    narrow = (0.0, 0.0, 1e-310, 1.0)  # a texture 1e-310 deg wide
    on_narrow = (0.0, 0.2, 1e-310, 0.3, False, True, False)
    off_narrow = (0.5, 0.2, 0.6, 0.3, False, True, False)
    thin = (0.0, 0.0, 1e-300, 1.0)  # 1 px wide over 1e-300 deg: x corners 1e308, 1.5e308 px, Cx overflows
    on_thin = (0.0, 0.2, 1e-300, 0.3, False, True, False)
    far = (1e8, 0.2, 1.5e8, 0.3, False, True, False)
    flat = (0.0, 0.0, 1.0, 1e-300)  # 1 px high over 1e-300 deg: y corners -1.5e308, -1e308 px, Cy overflows
    on_flat = (0.2, 2e-301, 0.3, 3e-301, False, True, False)
    high = (0.2, 1e8, 0.3, 1.5e8, False, True, False)
    cases = [
        (tex, 1024, 1024, 0, [good, wide, tall], 0.0, [1, 0, 0]),
        (tex, 1024, 1024, 1, [good, wide, tall], 0.0, [1, 0, 1]),
        (narrow, 1024, 1024, 0, [on_narrow, off_narrow], 0.0, [1, 0]),
        (thin, 1, 1024, 0, [on_thin, far], 0.0, [1, 0]),
        (flat, 1024, 1, 0, [on_flat, high], 0.0, [1, 0]),
        (tex, 1024, 1024, 0, [good, good], float("inf"), [0, 0]),
        (tex, 1024, 1024, 0, [good, good], 1e308, [1, 1]),
        ((-1e308, -80.0, 1e308, 80.0), 1024, 1024, 0, [good, good], 0.0, [1, 1]),
    ]
    rows = run(driver, [markers_cmd(t, w, h, merc, zs, 1, minpx) for t, w, h, merc, zs, minpx, _ in cases])
    for (t, w, h, merc, zs, minpx, want), row in zip(cases, rows, strict=True):
        ms = parse_markers(row)
        assert [m["valid"] for m in ms] == want
        assert_markers(ms, mirror_markers(t, w, h, merc, zs, 1, minpx))
        for i, m in enumerate(ms):
            assert (m["index"], m["visited"], m["current"]) == (i, 1, int(i == 1))
            if m["valid"]:
                assert finite(*m["rect"], *m["c"])
            else:
                assert (m["on"], m["travel"], m["rect"], m["c"]) == (0, 0, (0.0,) * 4, (0.0, 0.0))


def test_finite_inputs_with_non_finite_player_position_are_invalid(driver):
    tex = (126.0, 37.0, 127.0, 38.0)
    rows = run(
        driver,
        [
            f"player {fmt(*tex)} 1024 1024 0 {fmt(1e308, 37.5, 30.0)}",  # x +inf
            f"player {fmt(*tex)} 1024 1024 0 {fmt(126.5, 1e308, 30.0)}",  # y -inf (linear)
            f"player {fmt(*tex)} 1024 1024 1 {fmt(-1e308, 37.5, 30.0)}",  # x -inf (Mercator)
            f"player {fmt(0.0, 0.0, 1e-310, 1.0)} 1024 1024 0 {fmt(0.5, 0.5, 30.0)}",  # 1e-310 deg wide
            f"player {fmt(0.0, -1e308, 1.0, 1e308)} 1024 1024 0 {fmt(0.5, 0.5, 30.0)}",  # finite px: valid
            f"player {fmt(*tex)} 1024 1024 1 {fmt(126.5, 1e308, 30.0)}",  # Mercator clamps: valid
        ],
    )
    for r in rows[:4]:
        assert r == [0.0] * 5
    for r in rows[4:]:
        assert r[3] == 1.0 and finite(*r[:3])


# ---- hit test ----------------------------------------------------------------------------------------------


def test_hit_nested_and_overlapping_smallest_area_wins(driver):
    big = (0.0, 0.0, 100.0, 100.0, 1, 1, 1)
    small = (40.0, 40.0, 60.0, 60.0, 1, 1, 1)
    mid = (30.0, 30.0, 80.0, 80.0, 1, 1, 1)
    cases = [
        (hit_cmd(50, 50, 0, True, [big, small, mid]), 1),
        (hit_cmd(50, 50, 0, True, [small, big, mid]), 0),
        (hit_cmd(70, 70, 0, True, [big, small, mid]), 2),
        (hit_cmd(10, 10, 0, True, [big, small, mid]), 0),
        (hit_cmd(60, 60, 0, True, [big, small, mid]), 1),  # closed edge of the small rect
        (hit_cmd(40, 40, 0, True, [big, small, mid]), 1),  # its closed north-west edge
        (hit_cmd(50, 50, 0, True, [mid, mid, big]), 0),  # equal area: earlier marker
        (hit_cmd(50, 50, 0, True, [big, mid, mid]), 1),
    ]
    rows = run(driver, [c for c, _ in cases])
    assert [int(r[0]) for r in rows] == [want for _, want in cases]


def test_hit_nearest_centre_within_radius(driver):
    a = (0.0, 0.0, 10.0, 10.0, 1, 1, 1)  # centre (5, 5)
    b = (30.0, 0.0, 40.0, 10.0, 1, 1, 1)  # centre (35, 5)
    cases = [
        (hit_cmd(20, 5, 15, True, [a, b]), 0),  # both exactly 15 away: earlier marker
        (hit_cmd(20, 5, 15, True, [b, a]), 0),
        (hit_cmd(21, 5, 15, True, [a, b]), 1),
        (hit_cmd(20, 5, 14.999, True, [a, b]), -1),
        (hit_cmd(20, 5, -15, True, [a, b]), -1),  # negative radius: no nearest phase
        (hit_cmd(20, 5, float("nan"), True, [a, b]), -1),
        (hit_cmd(20, 5, float("inf"), True, [a, b]), -1),
        (hit_cmd(float("nan"), 5, 15, True, [a, b]), -1),
        (hit_cmd(5, float("inf"), 15, True, [a, b]), -1),
        (hit_cmd(5, 5, 15, True, []), -1),
    ]
    rows = run(driver, [c for c, _ in cases])
    assert [int(r[0]) for r in rows] == [want for _, want in cases]


def test_hit_travelable_only_skips_interior_and_hidden(driver):
    interior = (40.0, 40.0, 60.0, 60.0, 1, 1, 0)
    parent = (0.0, 0.0, 100.0, 100.0, 1, 1, 1)
    off = (45.0, 45.0, 55.0, 55.0, 1, 0, 1)  # off the texture
    invalid = (45.0, 45.0, 55.0, 55.0, 0, 1, 1)
    cases = [
        (hit_cmd(50, 50, 0, True, [interior, parent]), 1),
        (hit_cmd(50, 50, 0, False, [interior, parent]), 0),  # hover shows the interior
        (hit_cmd(50, 50, 0, True, [off, invalid, parent]), 2),
        (hit_cmd(50, 50, 0, False, [off, invalid]), -1),
        (hit_cmd(150, 50, 1000, True, [interior, off, invalid]), -1),
        (hit_cmd(150, 50, 1000, False, [interior, off, invalid]), 0),
    ]
    rows = run(driver, [c for c, _ in cases])
    assert [int(r[0]) for r in rows] == [want for _, want in cases]


def test_hit_random_matches_mirror(driver):
    rng = np.random.default_rng(7)
    lines, want = [], []
    for _ in range(200):
        rects = []
        for _ in range(int(rng.integers(0, 8))):
            x0, y0 = rng.uniform(0, 200, 2).round(1)
            rects.append(
                (
                    x0,
                    y0,
                    x0 + round(float(rng.uniform(0, 60)), 1),
                    y0 + round(float(rng.uniform(0, 60)), 1),
                    *(int(v) for v in rng.random(3) < 0.85),
                )
            )
        px, py = rng.uniform(-20, 220, 2).round(1)
        radius = float(rng.choice([0.0, 5.0, 25.0, -1.0]))
        only = bool(rng.integers(2))
        lines.append(hit_cmd(px, py, radius, only, rects))
        want.append(mirror_hit(rects, px, py, radius, only))
    assert [int(r[0]) for r in run(driver, lines)] == want


# ---- player and heading ------------------------------------------------------------------------------------


def test_heading_cardinals(driver):
    cases = [
        (0.0, 90.0),
        (90.0, 0.0),
        (180.0, 270.0),
        (-90.0, 180.0),
        (360.0, 90.0),
        (450.0, 0.0),
        (-270.0, 0.0),
        (45.0, 45.0),
        (135.0, 315.0),
        (-1e-15, 90.0),
    ]
    rows = run(driver, [f"heading {fmt(y)}" for y, _ in cases])
    for (yaw, want), (got, norm) in zip(cases, rows, strict=True):
        assert heading_diff(got, want) < 1e-9 and 0.0 <= got < 360.0
        assert 0.0 <= norm < 360.0 and heading_diff(norm, yaw) < 1e-9
    for tok in ("nan", "inf", "-inf"):
        (row,) = run(driver, [f"heading {tok}"])
        assert row == [0.0, 0.0]


def conformal_tex_size(tex, w):
    """Height that makes a Web Mercator texture's pixels square on the ground."""
    return w * 360.0 * (merc_y(tex[1]) - merc_y(tex[3])) / (tex[2] - tex[0])


def test_heading_on_square_pixel_texture_equals_screen_heading(driver):
    rng = np.random.default_rng(11)
    yaws = list(rng.uniform(-400, 400, 40)) + [0.0, 90.0, 180.0, -90.0]
    w = 3000
    h = conformal_tex_size(TEX, w)  # 1736.6..., not an integer: scale the bbox to an integer height instead
    hi = int(round(h))
    north = TEX[3]
    south = TEX[3] - (TEX[3] - TEX[1]) * hi / h
    tex = (TEX[0], south, TEX[2], north)
    for _ in range(30):  # refine south so the integer height is conformal
        south = north - (north - south) * hi / conformal_tex_size((tex[0], south, tex[2], north), w)
        tex = (TEX[0], south, TEX[2], north)
    assert abs(conformal_tex_size(tex, w) - hi) < 1e-9
    lines = [f"player {fmt(*tex)} {w} {hi} 1 {fmt(126.925, 37.563, y)}" for y in yaws]
    lines += [f"heading {fmt(y)}" for y in yaws]
    rows = run(driver, lines)
    for k, _ in enumerate(yaws):
        assert heading_diff(rows[k][2], rows[len(yaws) + k][0]) < 1e-9


@pytest.mark.parametrize("merc", [0, 1])
def test_heading_on_stretched_texture_follows_a_ground_step(driver, merc):
    # a 4326-style export (square degree pixels: 2048 x 1536 over 0.02 x 0.015 deg): on the ground a pixel is
    # cos(37.56) = 0.79 as wide as it is tall
    rng = np.random.default_rng(5 + merc)
    w, h = 2048, 1536
    lines = []
    cases = []
    for _ in range(40):
        lon, lat, yaw = rng.uniform(126.918, 126.932), rng.uniform(37.558, 37.567), rng.uniform(-180, 180)
        step = 0.01  # metres
        dlat = math.degrees(step * math.sin(math.radians(yaw)) / R_EARTH)
        dlon = math.degrees(step * math.cos(math.radians(yaw)) / (R_EARTH * math.cos(math.radians(lat))))
        lines += [
            f"player {fmt(*TEX)} {w} {h} {merc} {fmt(lon, lat, yaw)}",
            f"l2p {fmt(*TEX)} {w} {h} {merc} {fmt(lon + dlon, lat + dlat)}",
        ]
        cases.append(yaw)
    rows = run(driver, lines)
    worst_square = 0.0
    for k, yaw in enumerate(cases):
        px, py, heading, valid, on = rows[2 * k]
        qx, qy, _ = rows[2 * k + 1]
        assert valid == 1.0 and on == 1.0
        step_heading = math.degrees(math.atan2(qx - px, -(qy - py))) % 360.0
        assert heading_diff(heading, step_heading) < 1e-4
        worst_square = max(worst_square, heading_diff(heading, (90.0 - yaw) % 360.0))
    assert worst_square > 5.0  # the plain 90 - yaw would be visibly wrong on this texture


def test_player_marker(driver):
    nan = float("nan")
    lines = [
        f"player {fmt(*TEX)} 1000 800 0 {fmt(126.925, 37.5625, 30.0)}",
        f"player {fmt(*TEX)} 1000 800 1 {fmt(126.940, 37.5625, 30.0)}",  # east of the texture: valid, off
        f"player {fmt(*TEX)} 1000 800 0 {fmt(nan, 37.5625, 30.0)}",
        f"player {fmt(*TEX)} 1000 800 0 {fmt(126.925, float('inf'), 30.0)}",
        f"player {fmt(*TEX)} 0 800 0 {fmt(126.925, 37.5625, 30.0)}",
        f"player {fmt(*TEX)} 1000 800 0 {fmt(126.925, 37.5625, nan)}",
        f"player {fmt(*TEX)} 1000 800 0 {fmt(126.925, 37.5625, float('inf'))}",
        f"player {fmt(*TEX)} 1000 800 0 {fmt(126.925, 37.5625, float('-inf'))}",
    ]
    rows = run(driver, lines)
    x, y = to_pixel(TEX, 1000, 800, 0, 126.925, 37.5625)
    assert rows[0][:2] == pytest.approx([x, y], abs=1e-9) and rows[0][3:] == [1.0, 1.0]
    x, y = to_pixel(TEX, 1000, 800, 1, 126.940, 37.5625)
    assert rows[1][:2] == pytest.approx([x, y], abs=1e-9) and rows[1][3:] == [1.0, 0.0]
    for r in rows[2:5]:
        assert r == [0.0, 0.0, 0.0, 0.0, 0.0]
    for r in rows[5:]:  # NaN, +inf, -inf yaw: heading 0 (Normalize360), position kept, valid
        assert r[:2] == rows[0][:2] and r[2] == 0.0 and r[3:] == [1.0, 1.0]


# ---- view --------------------------------------------------------------------------------------------------


FRAMES = [(1280.0, 720.0, 2048.0, 1536.0), (800.0, 800.0, 4096.0, 1024.0), (1920.0, 1080.0, 512.0, 2048.0)]


def fit(frame):
    return min(frame[0] / frame[2], frame[1] / frame[3])


def view_cmd(name, frame, view, *rest) -> str:
    return f"{name} {fmt(*frame)} {fmt(*view)} {fmt(*rest)}"


def test_fit_scale_and_centered_view(driver):
    rows = run(driver, [f"fit {fmt(*f)}" for f in FRAMES] + [f"centered {fmt(*f)}" for f in FRAMES])
    for f, (s, ok) in zip(FRAMES, rows[:3], strict=True):
        assert ok == 1.0 and s == pytest.approx(fit(f), rel=1e-15)
    for f, v in zip(FRAMES, rows[3:], strict=True):
        assert v == [1.0, f[2] / 2.0, f[3] / 2.0]
    bad = run(
        driver,
        [
            f"fit {fmt(0, 720, 2048, 1536)}",
            f"fit {fmt(1280, 720, float('nan'), 1536)}",
            f"fit {fmt(1280, -1, 2048, 1536)}",
            f"fit {fmt(1280, 720, 0, 1536)}",
            f"fit {fmt(1280, 720, 2048, 0)}",
            f"fit {fmt(1280, 720, 2048, -1)}",
        ],
    )
    assert bad == [[0.0, 0.0]] * 6
    centre = run(driver, [view_cmd("t2v", f, (1.0, f[2] / 2, f[3] / 2), f[2] / 2, f[3] / 2) for f in FRAMES])
    for f, (sx, sy, ok) in zip(FRAMES, centre, strict=True):
        assert (
            ok == 1.0 and sx == pytest.approx(f[0] / 2, abs=1e-9) and sy == pytest.approx(f[1] / 2, abs=1e-9)
        )


def test_texture_view_round_trip(driver):
    rng = np.random.default_rng(21)
    lines, pts = [], []
    for f in FRAMES:
        for _ in range(20):
            view = (rng.uniform(1, 8), rng.uniform(0, f[2]), rng.uniform(0, f[3]))
            t = (rng.uniform(-100, f[2] + 100), rng.uniform(-100, f[3] + 100))
            lines.append(view_cmd("t2v", f, view, *t))
            pts.append((f, view, t))
    rows = run(driver, lines)
    back = run(driver, [view_cmd("v2t", f, v, r[0], r[1]) for (f, v, _), r in zip(pts, rows, strict=True)])
    for (f, v, t), r, b in zip(pts, rows, back, strict=True):
        s = fit(f) * v[0]
        assert r[2] == 1.0 and b[2] == 1.0
        assert r[0] == pytest.approx((t[0] - v[1]) * s + f[0] / 2, abs=1e-9)
        assert r[1] == pytest.approx((t[1] - v[2]) * s + f[1] / 2, abs=1e-9)
        assert b[0] == pytest.approx(t[0], abs=1e-9) and b[1] == pytest.approx(t[1], abs=1e-9)
    assert (
        run(
            driver,
            [
                view_cmd("t2v", FRAMES[0], (0.0, 1, 1), 5, 5),
                view_cmd("v2t", FRAMES[0], (float("nan"), 1, 1), 5, 5),
            ],
        )
        == [[0.0, 0.0, 0.0]] * 2
    )


def test_zoom_at_keeps_the_cursor_point_fixed(driver):
    rng = np.random.default_rng(99)
    cases = []
    for f in FRAMES:
        for _ in range(40):
            view = (rng.uniform(1, 6), rng.uniform(0, f[2]), rng.uniform(0, f[3]))
            cursor = (rng.uniform(0, f[0]), rng.uniform(0, f[1]))
            factor = float(rng.choice([rng.uniform(0.2, 0.9), rng.uniform(1.1, 5.0), 1.0]))
            cases.append((f, view, cursor, factor))
    under = run(driver, [view_cmd("v2t", f, v, *c) for f, v, c, _ in cases])
    zoomed = run(driver, [view_cmd("zoomat", f, v, *c, k, 8.0) for f, v, c, k in cases])
    again = run(
        driver,
        [view_cmd("t2v", f, z, u[0], u[1]) for (f, _, _, _), z, u in zip(cases, zoomed, under, strict=True)],
    )
    for (_, v, c, k), z, a in zip(cases, zoomed, again, strict=True):
        assert z[0] == pytest.approx(min(8.0, max(1.0, v[0] * k)), rel=1e-15)
        assert abs(a[0] - c[0]) < 1e-9 and abs(a[1] - c[1]) < 1e-9
    f, v = FRAMES[0], (2.0, 700.0, 500.0)
    for factor in (0.0, -2.0, float("nan"), float("inf")):
        (z,) = run(driver, [view_cmd("zoomat", f, v, 100, 100, factor, 8.0)])
        assert z == list(v)
    (z,) = run(driver, [view_cmd("zoomat", f, v, float("nan"), 100, 2.0, 8.0)])
    assert z == list(v)


def test_pan_moves_the_texture_with_the_cursor(driver):
    f, v = FRAMES[1], (3.0, 2000.0, 500.0)
    (t,) = run(driver, [view_cmd("v2t", f, v, 300, 200)])
    (p,) = run(driver, [view_cmd("pan", f, v, 37.5, -12.25)])
    (s,) = run(driver, [view_cmd("t2v", f, p, t[0], t[1])])
    assert p[0] == 3.0 and abs(s[0] - 337.5) < 1e-9 and abs(s[1] - 187.75) < 1e-9
    assert run(driver, [view_cmd("pan", f, v, float("nan"), 1.0)]) == [list(v)]


def test_clamp_view_invariants(driver):
    rng = np.random.default_rng(3)
    cases = []
    for f in FRAMES:
        for _ in range(50):
            zoom = float(rng.choice([rng.uniform(0.2, 1.0), rng.uniform(1.0, 12.0), float("nan")]))
            view = (zoom, rng.uniform(-3000, 7000), rng.uniform(-3000, 7000))
            cases.append((f, view, float(rng.choice([1.0, 4.0, 8.0, 0.5]))))
    rows = run(driver, [view_cmd("clamp", f, v, m) for f, v, m in cases])
    twice = run(driver, [view_cmd("clamp", f, r, m) for (f, _, m), r in zip(cases, rows, strict=True)])
    for (f, _, maxz), r, t in zip(cases, rows, twice, strict=True):
        assert r == t  # idempotent
        assert 1.0 <= r[0] <= max(1.0, maxz)
        s = fit(f) * r[0]
        for c, view_size, tex_size in ((r[1], f[0], f[2]), (r[2], f[1], f[3])):
            half = view_size / 2 / s
            if 2 * half >= tex_size:
                assert c == tex_size / 2
            else:
                assert c - half >= -1e-9 and c + half <= tex_size + 1e-9


def test_clamp_view_reaches_the_texture_edges(driver):
    for f in FRAMES:
        far = run(
            driver, [view_cmd("clamp", f, (8.0, 1e6, 1e6), 8.0), view_cmd("clamp", f, (8.0, -1e6, -1e6), 8.0)]
        )
        se = run(driver, [view_cmd("t2v", f, far[0], f[2], f[3])])[0]
        nw = run(driver, [view_cmd("t2v", f, far[1], 0.0, 0.0)])[0]
        assert (
            abs(se[0] - f[0]) < 1e-9 and abs(se[1] - f[1]) < 1e-9
        )  # viewport's south-east corner on the texture's
        assert abs(nw[0]) < 1e-9 and abs(nw[1]) < 1e-9
    # zoom 1 on a texture wider than the viewport's aspect: x fits exactly, y is letterboxed and centred
    f = FRAMES[1]
    (r,) = run(driver, [view_cmd("clamp", f, (1.0, 10.0, 10.0), 8.0)])
    assert r[2] == f[3] / 2
    (c,) = run(driver, [view_cmd("clamp", FRAMES[0], (2.0, float("nan"), 100.0), 8.0)])
    assert c[1] == FRAMES[0][2] / 2  # a NaN centre clamps to the texture centre
    assert run(driver, [view_cmd("clamp", (0.0, 1.0, 1.0, 1.0), (2.0, 5.0, 5.0), 8.0)]) == [[2.0, 5.0, 5.0]]


def test_clamp_zoom(driver):
    cases = [
        (0.5, 8.0, 1.0),
        (3.0, 8.0, 3.0),
        (9.0, 8.0, 8.0),
        (float("nan"), 8.0, 1.0),
        (float("inf"), 8.0, 8.0),
        (3.0, 0.5, 1.0),
        (3.0, float("nan"), 1.0),
        (3.0, float("inf"), 1.0),
    ]
    rows = run(driver, [f"clampzoom {fmt(z, m)}" for z, m, _ in cases])
    assert [r[0] for r in rows] == [want for _, _, want in cases]


# ---- committed synthetic index -----------------------------------------------------------------------------


def index_zones():
    data = json.loads(ZONES_JSON.read_text(encoding="utf-8"))
    return [(z["id"], z["kind"], tuple(z["bbox_wgs84"])) for z in data["zones"]]


def test_synthetic_index_on_a_texture_around_it(driver):
    zones = index_zones()
    assert [z[0] for z in zones] == ["z_synthetic_001", "z_synthetic_001_interior", "z_synthetic_002"]
    bb = np.array([z[2] for z in zones])
    pad_lon, pad_lat = 0.001, 0.0008
    tex = (
        bb[:, 0].min() - pad_lon,
        bb[:, 1].min() - pad_lat,
        bb[:, 2].max() + pad_lon,
        bb[:, 3].max() + pad_lat,
    )
    inputs = [(*b, kind == "interior", zid == "z_synthetic_001", False) for zid, kind, b in zones]
    for merc in (0, 1):
        for minpx in (0.0, 24.0):
            (row,) = run(driver, [markers_cmd(tex, 1024, 768, merc, inputs, 0, minpx)])
            ms = parse_markers(row)
            assert_markers(ms, mirror_markers(tex, 1024, 768, merc, inputs, 0, minpx))
            assert [(m["valid"], m["on"], m["travel"], m["visited"], m["current"]) for m in ms] == [
                (1, 1, 1, 1, 1),
                (1, 1, 0, 0, 0),
                (1, 1, 1, 0, 0),
            ]
            rects = [(*m["rect"], m["valid"], m["on"], m["travel"]) for m in ms]
            got = run(
                driver,
                [
                    hit_cmd(*ms[2]["c"], 0, True, rects),
                    hit_cmd(*ms[1]["c"], 0, True, rects),
                    hit_cmd(*ms[1]["c"], 0, False, rects),
                    hit_cmd(*ms[1]["c"], 400, True, rects),
                ],
            )
            assert [int(r[0]) for r in got] == [
                2,
                -1,
                1,
                0,
            ]  # the interior's nearest travelable centre is its parent 001
    # a 4 km texture: the ~40 m zones are a few px, the minimum size takes over
    wide = (tex[0] - 0.02, tex[1] - 0.015, tex[2] + 0.02, tex[3] + 0.015)
    (row,) = run(driver, [markers_cmd(wide, 1024, 1024, 1, inputs, -1, 16.0)])
    for m in parse_markers(row):
        assert m["rect"][2] - m["rect"][0] == pytest.approx(16.0, abs=1e-9)
        assert m["rect"][3] - m["rect"][1] == pytest.approx(16.0, abs=1e-9)

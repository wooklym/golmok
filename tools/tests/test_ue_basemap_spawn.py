"""J-50 (play plan P4): a basemap level's PlayerStart at a chosen spot - golmok._pure.spawn_level_cm and the
spawn path of golmok.basemap_import.run / _place_player_start, without the editor.

- The pure function is checked against the tile builder's own frame (golmok_tools.basemap.geo.EnuFrame,
  pyproj): the level position of a lat,lon is 100 * east, -100 * north (basemap_import.TARGET: X east,
  Y south).
- The import side runs on a small stub of the few `unreal` names it calls (a ground hit, the actor
  subsystem, Vector, Rotator, log): the spawn is checked before anything is imported, a PlayerStart goes on
  the terrain hit under the spawn with the yaw of the heading, a roof or no hit falls back to the old search
  near the origin, and without a spawn the old search is unchanged.
"""

from __future__ import annotations

import importlib
import inspect
import json
import math
import sys
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

PY_DIR = Path(__file__).resolve().parents[2] / "unreal" / "Golmok" / "Content" / "Python"
ORIGIN = {"lat": 37.562, "lon": 126.925, "height_ellipsoidal": 12.577021336660614}  # ~/golmok_basemap/yeonnam
BOXES = [
    [[-1000.0 + 250.0 * i, -1000.0 + 250.0 * j, -3.0], [-750.0 + 250.0 * i, -750.0 + 250.0 * j, 2.5]]
    for i in range(8)
    for j in range(8)
]  # the 8 x 8 terrain tiles of a 1 km radius build
BAD = "spawn must be (lat, lon) or (lat, lon, heading) in finite degrees (got {})"
RANGE = "spawn {}, {}: lat must be -90..90 and lon -180..180 (lat first)"
NO_TILE = "spawn {}, {} is at east {} m, north {} m of the area origin: no terrain tile there"


@pytest.fixture(scope="module")
def mods():
    sys.modules.setdefault("unreal", types.ModuleType("unreal"))
    sys.path.insert(0, str(PY_DIR))
    try:
        yield SimpleNamespace(
            pure=importlib.import_module("golmok._pure"), bm=importlib.import_module("golmok.basemap_import")
        )
    finally:
        sys.path.remove(str(PY_DIR))


@pytest.fixture(scope="module")
def geo():
    pyproj = pytest.importorskip("pyproj")
    frame = importlib.import_module("golmok_tools.basemap.geo").EnuFrame(
        lon=ORIGIN["lon"], lat=ORIGIN["lat"], height=ORIGIN["height_ellipsoidal"]
    )
    ecef = pyproj.Transformer.from_crs(pyproj.CRS.from_epsg(4979), pyproj.CRS.from_epsg(4978), always_xy=True)
    return SimpleNamespace(frame=frame, ecef=ecef)


def _latlon(geo, east, north):
    """The lat,lon of an ENU point on the origin's tangent plane, as the tile builder's frame places it."""
    x, y, z = geo.frame.enu_to_ecef([east, north, 0.0])
    lon, lat, _ = geo.ecef.transform(x, y, z, direction="INVERSE")
    return float(lat), float(lon)


def test_spawn_matches_the_tile_builder_frame(mods, geo):
    # the tile builder's ENU (pyproj) and the level's axes: x = 100 * east, y = -100 * north (cm)
    points = ((0.0, 0.0), (1.0, 0.0), (0.0, 1.0), (-750.0, 420.0), (999.0, -999.0), (-1000.0, 1000.0))
    for east, north in points:
        lat, lon = _latlon(geo, east, north)
        x, y, yaw = mods.pure.spawn_level_cm(ORIGIN, (lat, lon), BOXES)
        assert abs(x - 100.0 * east) < 0.01 and abs(y + 100.0 * north) < 0.01, (east, north, x, y)
        assert yaw == 270.0
    for lat in (37.553, 37.562, 37.5708):
        for lon in (126.9137, 126.925, 126.9363):
            enu = geo.frame.ecef_to_enu(list(geo.ecef.transform(lon, lat, ORIGIN["height_ellipsoidal"])))
            east, north = mods.pure.latlon_to_enu_m(ORIGIN, lat, lon)
            assert abs(east - enu[0]) < 1e-4 and abs(north - enu[1]) < 1e-4, (lat, lon, east, north)


def test_spawn_heading_is_the_unreal_yaw(mods, geo):
    # compass heading (0 north, 90 east) -> yaw = heading - 90 in [0, 360); the forward vector (cos, sin) of
    # that yaw in the level (X east, Y south) is the heading's direction (sin h, -cos h)
    lat, lon = _latlon(geo, 10.0, 20.0)
    pairs = ((0, 270.0), (90, 0.0), (180, 90.0), (270, 180.0), (359.5, 269.5), (-90, 180.0), (450, 0.0))
    for heading, yaw in pairs:
        got = mods.pure.spawn_level_cm(ORIGIN, (lat, lon, heading), BOXES)[2]
        assert got == pytest.approx(yaw, abs=1e-9) and 0.0 <= got < 360.0, (heading, got)
        h = math.radians(heading)
        forward = (math.cos(math.radians(got)), math.sin(math.radians(got)))
        assert forward == pytest.approx((math.sin(h), -math.cos(h)), abs=1e-9), heading


@pytest.mark.parametrize(
    ("spawn", "message"),
    [
        ((float("nan"), 126.925), BAD.format("(nan, 126.925)")),
        ((37.562, float("inf")), BAD.format("(37.562, inf)")),
        ((37.562, 126.925, float("nan")), BAD.format("(37.562, 126.925, nan)")),
        ((True, 126.925), BAD.format("(True, 126.925)")),
        (("37.562", 126.925), BAD.format("('37.562', 126.925)")),
        ((37.562,), BAD.format("(37.562,)")),
        ((37.562, 126.925, 0, 0), BAD.format("(37.562, 126.925, 0, 0)")),
        ("37.562,126.925", BAD.format("'37.562,126.925'")),
        ((90.5, 126.925), RANGE.format(90.5, 126.925)),
        ((37.562, -180.5), RANGE.format(37.562, -180.5)),
        ((126.925, 37.562), RANGE.format(126.925, 37.562)),  # lon first
        ((37.58, 126.925), NO_TILE.format(37.58, 126.925, 0, 1998)),  # 2 km north, outside the tiles
    ],
)
def test_spawn_refusals(mods, spawn, message):
    with pytest.raises(ValueError) as error:
        mods.pure.spawn_level_cm(ORIGIN, spawn, BOXES)
    assert str(error.value) == message


def test_spawn_refusals_of_the_manifest(mods):
    nan_lon = {"lat": 37.562, "lon": math.nan, "height_ellipsoidal": 1.0}
    for origin in ({"lat": 37.562, "lon": 126.925}, nan_lon, None):
        with pytest.raises(ValueError) as error:
            mods.pure.spawn_level_cm(origin, (37.562, 126.925), BOXES)
        assert str(error.value) == "spawn: the manifest origin needs finite lat, lon and height_ellipsoidal"
    with pytest.raises(ValueError) as error:
        mods.pure.spawn_level_cm(ORIGIN, (37.562, 126.925), [])
    assert str(error.value) == NO_TILE.format(37.562, 126.925, 0, 0)
    edge = mods.pure.spawn_level_cm(ORIGIN, (37.562, 126.925), [[[0.0, 0.0, 0.0], [1.0, 1.0, 1.0]]])
    assert edge[:2] == pytest.approx((0.0, 0.0), abs=1e-6)  # a box edge counts as inside


class _Rec:
    def __init__(self):
        self.calls, self.logs, self.warnings = [], [], []


def _stub_unreal(rec, hits):
    """The `unreal` names of basemap_import's PlayerStart code. hits(x, y) -> (z, actor label) or None."""

    class Vector:
        def __init__(self, x, y, z):
            self.x, self.y, self.z = x, y, z

    class Rotator:
        def __init__(self, roll, pitch, yaw):
            self.roll, self.pitch, self.yaw = roll, pitch, yaw

    class Actor:
        def __init__(self, label):
            self.label = label

        def get_actor_label(self):
            return self.label

        def set_actor_label(self, label):
            rec.calls.append(("label", label))

        def set_folder_path(self, path):
            rec.calls.append(("folder", path))

    class Eas:
        def spawn_actor_from_class(self, cls, location, rotation=None):
            rot = None if rotation is None else (rotation.roll, rotation.pitch, rotation.yaw)
            rec.calls.append(("spawn", cls, (location.x, location.y, location.z), rot))
            return Actor("PlayerStart")

    class Ues:
        def get_editor_world(self):
            return "world"

    subs = {"EditorActorSubsystem": Eas(), "UnrealEditorSubsystem": Ues()}

    def ground_hit(world, x, y):
        rec.calls.append(("trace", round(x, 6), round(y, 6)))
        got = hits(x, y)
        return None if got is None else (Vector(x, y, got[0]), Actor(got[1]))

    unreal = SimpleNamespace(
        Vector=Vector,
        Rotator=Rotator,
        PlayerStart="PlayerStart",
        EditorActorSubsystem="EditorActorSubsystem",
        UnrealEditorSubsystem="UnrealEditorSubsystem",
        get_editor_subsystem=lambda name: subs[name],
        log=rec.logs.append,
        log_warning=rec.warnings.append,
    )
    return unreal, ground_hit


def test_player_start_at_the_spawn(mods, monkeypatch):
    rec = _Rec()
    unreal, ground_hit = _stub_unreal(rec, lambda x, y: (1250.0, "BM_terrain_3_4"))
    monkeypatch.setattr(mods.bm, "unreal", unreal)
    monkeypatch.setattr(mods.bm, "_ground_hit", ground_hit)
    mods.bm._place_player_start("yeonnam", (37.5625, 126.9241, 45.0), (-7905.5, -5549.25, 315.0))
    assert rec.calls == [
        ("trace", -7905.5, -5549.25),
        ("spawn", "PlayerStart", (-7905.5, -5549.25, 1370.0), (0.0, 0.0, 315.0)),
        ("label", "PlayerStart_yeonnam"),
        ("folder", "Basemap/yeonnam"),
    ]
    log = "PlayerStart on terrain at (-79.1, -55.5, 12.5) m, yaw 315.0 (spawn 37.5625, 126.9241)"
    assert rec.logs == [log]
    assert rec.warnings == []


def test_player_start_falls_back_when_the_spawn_is_on_a_roof(mods, monkeypatch):
    for label in ("BM_buildings_3_4", None):  # a roof, no hit at all

        def hits(x, y, label=label):
            if (x, y) == (0.0, 0.0):
                return (310.0, "BM_terrain_4_4")
            return None if label is None else (2900.0, label)

        rec = _Rec()
        unreal, ground_hit = _stub_unreal(rec, hits)
        monkeypatch.setattr(mods.bm, "unreal", unreal)
        monkeypatch.setattr(mods.bm, "_ground_hit", ground_hit)
        mods.bm._place_player_start("yeonnam", (37.5625, 126.9241), (-7905.5, -5549.25, 270.0))
        assert rec.calls[:3] == [
            ("trace", -7905.5, -5549.25),
            ("trace", 0.0, 0.0),
            ("spawn", "PlayerStart", (0.0, 0.0, 430.0), None),
        ], label
        assert rec.warnings == [
            "Spawn 37.5625, 126.9241: no open terrain there (a roof or a gap)"
            " - PlayerStart near the area origin instead."
        ], label
        assert rec.logs == ["PlayerStart on terrain at (0.0, 0.0, 3.1) m"], label


def test_player_start_without_a_spawn_is_unchanged(mods, monkeypatch):
    rec = _Rec()
    terrain_at = {(250.0, 0.0): (5.0, "BM_terrain_4_4")}  # the first ring's first hit (r 250, angle 0)
    unreal, ground_hit = _stub_unreal(rec, lambda x, y: terrain_at.get((x, y)))
    monkeypatch.setattr(mods.bm, "unreal", unreal)
    monkeypatch.setattr(mods.bm, "_ground_hit", ground_hit)
    mods.bm._place_player_start("yeonnam")
    assert [c for c in rec.calls if c[0] == "trace"][:2] == [("trace", 0.0, 0.0), ("trace", 250.0, 0.0)]
    assert ("spawn", "PlayerStart", (250.0, 0.0, 125.0), None) in rec.calls
    assert rec.logs == ["PlayerStart on terrain at (2.5, 0.0, 0.1) m"] and rec.warnings == []
    params = inspect.signature(mods.bm.run).parameters
    assert list(params) == ["folder", "area_name", "level", "spawn"] and params["spawn"].default is None


def test_run_checks_the_spawn_before_importing(mods, monkeypatch, tmp_path):
    folder = tmp_path / "yeonnam"
    folder.mkdir()
    tile = {"id": "0_0", "terrain": "tiles/t.glb", "terrain_bbox_enu": BOXES[0]}
    manifest = {"origin": ORIGIN, "attribution": ["a"], "tiles": [tile]}
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    touched = []
    monkeypatch.setattr(mods.bm, "unreal", SimpleNamespace())  # any unreal call would raise AttributeError
    monkeypatch.setattr(mods.bm, "_open_level", touched.append)
    monkeypatch.setattr(mods.bm, "_remove_area_actors", touched.append)
    with pytest.raises(ValueError) as error:
        mods.bm.run(str(folder), level="/Game/Golmok/Maps/L_Basemap_Yeonnam", spawn=(37.562, 126.925))
    assert str(error.value) == NO_TILE.format(37.562, 126.925, 0, 0)  # the origin: not in tile 0_0
    with pytest.raises(ValueError) as error:
        mods.bm.run(str(folder), spawn=(37.555, 126.917))
    needs = "basemap_import.run: spawn needs level (the PlayerStart is placed only in that level)"
    assert str(error.value) == needs
    assert touched == []

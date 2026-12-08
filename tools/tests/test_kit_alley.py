"""kit_alley 의 순수 부분을 시험한다. 모듈은 `import unreal` 을 하므로 빈 대역 모듈을 넣고 불러온다."""

import importlib.util
import json
import math
import random
import re
import sys
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODULE = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok" / "kit_alley.py"
SCRIPT = REPO / "tools" / "ue" / "add-kit.sh"
ATTRIBUTION = REPO / "unreal" / "Golmok" / "Content" / "Golmok" / "Kit" / "ATTRIBUTION.md"
CONFIG = REPO / "unreal" / "Golmok" / "Config"


def _load():
    saved = sys.modules.get("unreal")
    sys.modules["unreal"] = types.ModuleType("unreal")
    try:
        spec = importlib.util.spec_from_file_location("kit_alley_under_test", MODULE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if saved is None:
            del sys.modules["unreal"]
        else:
            sys.modules["unreal"] = saved
    return module


def _walk():
    data = json.loads((CONFIG / "Golmok" / "discoveries.json").read_text(encoding="utf-8"))
    return [(float(x), float(y)) for x, y in data["walk_path"]], data["spots"]


def _distance(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (dx**2 + dy**2)
    t = min(1.0, max(0.0, t))
    return math.hypot(a[0] + t * (b[0] - a[0]) - p[0], a[1] + t * (b[1] - a[1]) - p[1])


def test_simplify_keeps_the_ends_and_stays_near_the_walk_path():
    k = _load()
    walk, _ = _walk()
    path = k.simplify(walk, 160.0)
    assert path[0] == walk[0] and path[-1] == walk[-1]
    assert 3 <= len(path) < len(walk)
    for p in walk:
        assert min(_distance(p, path[i], path[i + 1]) for i in range(len(path) - 1)) <= 160.0 + 1e-6
    assert k.simplify([(0.0, 0.0), (5.0, 1.0), (10.0, 0.0)], 2.0) == [(0.0, 0.0), (10.0, 0.0)]
    assert k.simplify([(0.0, 0.0), (1.0, 0.0)], 2.0) == [(0.0, 0.0), (1.0, 0.0)]


def test_offset_moves_a_line_to_its_left_and_mitres_the_corner():
    k = _load()
    assert k.offset([(0.0, 0.0), (10.0, 0.0)], 3.0) == [(0.0, 3.0), (10.0, 3.0)]
    left = k.offset([(0.0, 0.0), (10.0, 0.0), (10.0, 10.0)], 2.0)
    assert left[0] == (0.0, 2.0)
    assert math.isclose(left[1][0], 8.0) and math.isclose(left[1][1], 2.0)
    assert math.isclose(left[2][0], 8.0) and math.isclose(left[2][1], 10.0)
    right = k.offset([(0.0, 0.0), (10.0, 0.0)], -3.0)
    assert right == [(0.0, -3.0), (10.0, -3.0)]


def test_every_discovery_spot_is_inside_the_lane():
    k = _load()
    walk, spots = _walk()
    path = k.simplify(walk, 160.0)
    for spot in spots:
        if spot["id"] == "corner_shop":  # the shop stands in an opening west of the walk path
            continue
        p = (float(spot["x"]), float(spot["y"]))
        d = min(_distance(p, path[i], path[i + 1]) for i in range(len(path) - 1))
        assert d < k.HALF - 60.0, (spot["id"], d)


def test_chunks_fill_the_run_with_buildings_of_three_to_six_modules():
    k = _load()
    rng = random.Random(1)
    for n in range(1, 80):
        sizes = k.chunks(n, rng)
        assert sum(sizes) == n
        if n >= 3:
            assert all(3 <= s <= 6 for s in sizes), (n, sizes)
        else:
            assert sizes == [n]


def test_openings_are_a_rectangle_or_a_circle():
    k = _load()
    openings = [("rect", 0.0, 0.0, 10.0, 5.0), ("circle", 100.0, 100.0, 20.0, 0.0)]
    assert k.in_opening(5.0, 2.0, openings) and not k.in_opening(11.0, 2.0, openings)
    assert k.in_opening(110.0, 110.0, openings) and not k.in_opening(121.0, 100.0, openings)


def test_materials_and_styles_name_only_what_the_tables_hold():
    k = _load()
    for name, (base, _orm, _normal, tint, kind) in k.MATS.items():
        assert name.startswith("MI_") and kind in ("pbr", "decal", "glass", "room")
        assert len(tint) == 3 and (base or kind == "glass")
    for style in k.STYLES.values():
        assert set(style) == {"ground", "door", "upper", "cornice", "side"}
    assert len(k.SIGN_BG) == 8 and len(k.BRICK_TINTS) >= 5 and len(k.FRAME_TINTS) >= 5


def test_the_zip_is_pinned_and_the_assets_go_to_the_local_folder():
    k = _load()
    assert re.fullmatch(r"[0-9a-f]{64}", k.ZIP_SHA256) and k.ZIP_BYTES == 234753092
    assert k.ROOT == "/Game/GolmokLocal/Kit/Downtown" and k.LEVEL == "/Game/Golmok/Maps/L_Alley"
    ini = (CONFIG / "DefaultGame.ini").read_text(encoding="utf-8")
    assert '+DirectoriesToAlwaysCook=(Path="/Game/GolmokLocal")' in ini
    assert '+DirectoriesToAlwaysCook=(Path="/Game/Golmok/Maps")' in ini
    ignore = (REPO / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "unreal/Golmok/Content/Golmok/Maps/L_Alley*" in ignore


def test_script_reads_the_pin_from_the_module_and_checks_the_hash():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "kit_alley.py" in text and "module.ZIP_SHA256" in text
    assert "shasum -a 256" in text and "golmok_die" in text
    assert "itch.io" not in text  # the address lives in the module only
    assert "curl" not in text  # the page hands the zip out through a web form: the script downloads nothing


def test_attribution_names_the_licence_the_hash_and_the_date():
    k = _load()
    text = ATTRIBUTION.read_text(encoding="utf-8")
    assert "CC0 1.0 Universal" in text and "Quaternius" in text
    assert k.ZIP_SHA256 in text and k.KIT_PAGE in text
    assert "확인일: 2026-12-08" in text


def test_the_game_starts_in_the_alley_level():
    k = _load()
    ini = (CONFIG / "DefaultEngine.ini").read_text(encoding="utf-8")
    assert f"GameDefaultMap={k.LEVEL}.L_Alley" in ini
    header = (REPO / "unreal" / "Golmok" / "Source" / "Golmok" / "UI" / "GolmokMenuSubsystem.h").read_text(
        encoding="utf-8"
    )
    assert f'StartMap = TEXT("{k.LEVEL}")' in header


def test_walk_is_long_enough_and_every_spot_and_look_point_stands_on_it():
    walk, spots = _walk()
    length = sum(math.dist(walk[i], walk[i + 1]) for i in range(len(walk) - 1))
    assert 20000.0 <= length <= 30000.0  # the MVP asks for 200 to 300 m
    looks = json.loads((CONFIG / "Golmok" / "looks.json").read_text(encoding="utf-8"))["points"]
    assert len({s["id"] for s in spots}) == len(spots) >= 15
    assert len({p["id"] for p in looks}) == len(looks) >= 16
    on_walk = [p for p in looks if p["x"] > -4600]  # the shop and what is inside it lie off the walk
    for s in spots[1:] + on_walk:
        here = (float(s["x"]), float(s["y"]))
        assert min(_distance(here, walk[i], walk[i + 1]) for i in range(len(walk) - 1)) <= 300.0, s["id"]


def test_shop_front_frames_the_door_and_the_window():
    k = _load()
    parts = {p[0]: p for p in k.shop_front_parts()}
    assert len(parts) == 11 and sum(1 for p in parts.values() if p[7] == "glass") == 1
    left, right, head = parts["DoorJambL"], parts["DoorJambR"], parts["DoorHead"]
    assert left[1] + left[4] / 2.0 == 120.0 and right[1] - right[4] / 2.0 == 270.0
    assert head[3] - head[6] / 2.0 == 225.0
    glass = parts["WinGlass"]
    assert (glass[1] - glass[4] / 2.0, glass[1] + glass[4] / 2.0) == (380.0, 780.0)
    assert (glass[3] - glass[6] / 2.0, glass[3] + glass[6] / 2.0) == (90.0, 230.0)


def test_window_rooms_show_known_models_inside_the_room():
    k = _load()
    src = (MODULE.parent / "ph_models.py").read_text(encoding="utf-8")
    assert len({d[0] for d in k.DISPLAYS}) == len(k.DISPLAYS) >= 8  # enough kinds that neighbours differ
    for theme in k.DISPLAYS:
        for width in (188.0, 388.0, 588.0):
            things = k.display_plan(random.Random(3), width, theme)
            assert len(things) >= 5, theme[0]
            for model, dx, depth, z, _turn, scale in things:
                assert f'"{model}":' in src, model
                assert abs(dx) <= width / 2.0 - 15.0, (theme[0], model, dx)
                assert (
                    30.0 <= depth <= 22.0 + k.ROOM_DEPTH - 8.0 and 0.0 <= z <= 200.0 and 0.5 <= scale <= 1.0
                )
    assert k.display_plan(random.Random(3), 388.0, k.DISPLAYS[0]) == k.display_plan(
        random.Random(3), 388.0, k.DISPLAYS[0]
    )
    text = MODULE.read_text(encoding="utf-8")
    assert 'open_over["MI_FakeInterior"]' in text and "M_Kit_Hole" in text
    assert "step * modules / 100.0 - 0.1" in text  # the dark core stays inside the side walls

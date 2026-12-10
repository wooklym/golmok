"""QA5-A: corner_shop의 순수 함수(shop_parts, light_points)를 unreal 없이 시험한다.
모듈을 가져오지 않고(import unreal 때문) 파일 글에서 ast로 필요한 마디만 뽑아 exec한다."""

import ast
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHOP = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok" / "corner_shop.py"
BASEMAP = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok" / "basemap_import.py"
DISCOVERIES = REPO / "unreal" / "Golmok" / "Config" / "Golmok" / "discoveries.json"
PURE = ("shop_parts", "light_points", "spill_points", "sign_code")


def test_poster_parts_use_the_poster_colors():
    """QA21-E: Poster_0·1·2 의 color 는 차례로 poster_0·poster_1·poster_2 (포스터 아틀라스 칸)."""
    ns = _load_pure()
    parts = ns["shop_parts"](0.0, 0.0, 0.0)
    by_label = {p["label"]: p for p in parts}
    assert [by_label[f"Poster_{i}"]["color"] for i in range(3)] == ["poster_0", "poster_1", "poster_2"]


def test_calendar_wears_the_fourth_poster_panel():
    """QA22-E: 달력 판의 color 는 poster_3; CalendarHead 판은 없다(머리띠가 그림에 있다)."""
    ns = _load_pure()
    by_label = {p["label"]: p for p in ns["shop_parts"](0.0, 0.0, 0.0)}
    assert by_label["Calendar"]["color"] == "poster_3"
    assert "CalendarHead" not in by_label


def test_spill_points_sit_outside_the_shop_front_on_the_ground():
    """QA24-C: spill_points 는 두 점, 모두 앞면 밖(y < 0)이고 높이 z 는 240.0 이다."""
    ns = _load_pure()
    pts = ns["spill_points"](0.0, 0.0, 0.0)
    assert len(pts) == 2
    assert all(y < 0.0 for _, y, _ in pts)
    assert all(z == 240.0 for _, _, z in pts)


def _load_pure():
    tree = ast.parse(SHOP.read_text(encoding="utf-8"))
    wanted = []
    for node in tree.body:
        if isinstance(node, ast.Import) and any(a.name in ("math", "random") for a in node.names):
            wanted.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name in PURE:
            wanted.append(node)
        elif isinstance(node, ast.Assign) and all(
            isinstance(t, ast.Name) and t.id.isupper() for t in node.targets
        ):
            wanted.append(node)
    ns = {}
    exec(compile(ast.fix_missing_locations(ast.Module(body=wanted, type_ignores=[])), str(SHOP), "exec"), ns)
    return ns


def test_parts_are_inside_the_lot_and_use_known_colors():
    ns = _load_pure()
    parts = ns["shop_parts"](0.0, 0.0, 0.0)
    assert len(parts) > 100
    labels = [p["label"] for p in parts]
    assert len(labels) == len(set(labels))
    for p in parts:
        assert p["color"] == "glow" or p["color"] in ns["COLORS"], p
        assert p["shape"] in ("cube", "cyl")
        assert -120.0 <= p["x"] <= ns["WIDTH"] + 30.0 and -120.0 <= p["y"] <= ns["DEPTH"] + 40.0, p
        assert min(p["sx"], p["sy"], p["sz"]) > 0.0


def test_door_and_window_openings_are_free():
    ns = _load_pure()
    floor_top = 10.0
    for p in ns["shop_parts"](0.0, 0.0, 0.0):
        if not p["collide"] or p["label"] in ("Floor", "Roof", "Step"):
            continue
        x_lo, x_hi = p["x"] - p["sx"] / 2.0, p["x"] + p["sx"] / 2.0
        y_lo, y_hi = p["y"] - p["sy"] / 2.0, p["y"] + p["sy"] / 2.0
        z_lo = p["z"] - p["sz"] / 2.0
        in_door = x_lo < 265.0 and x_hi > 125.0 and y_lo < 120.0 and y_hi > -60.0 and z_lo < floor_top + 220.0
        assert not in_door, f"문 앞을 막는다: {p['label']}"


def test_same_seed_same_shop_and_ground_moves_everything():
    ns = _load_pure()
    a = ns["shop_parts"](0.0, 0.0, 0.0)
    b = ns["shop_parts"](0.0, 0.0, 0.0)
    assert a == b
    c = ns["shop_parts"](100.0, 200.0, 50.0)
    assert c[0]["x"] == a[0]["x"] + 100.0 and c[0]["y"] == a[0]["y"] + 200.0 and c[0]["z"] == a[0]["z"] + 50.0
    assert ns["light_points"](0.0, 0.0, 0.0)[0][2] < 10.0 + ns["HEIGHT"]


def test_import_builds_the_shop_and_survives_its_failure():
    src = BASEMAP.read_text(encoding="utf-8")
    at = src.index("_corner_shop.ensure_shop()")
    assert "except Exception" in src[at : at + 200]
    assert at < src.index("save_current_level()")


def test_discovery_spot_stands_in_front_of_the_shop():
    ns = _load_pure()
    spots = json.loads(DISCOVERIES.read_text(encoding="utf-8"))["spots"]
    shop = next(s for s in spots if s["id"] == "corner_shop")
    assert ns["SHOP_X0"] < shop["x"] < ns["SHOP_X0"] + ns["WIDTH"]
    assert ns["SHOP_Y0"] - 400.0 < shop["y"] < ns["SHOP_Y0"]  # outside, in front of the south wall


def test_floor_carries_the_tag_the_game_looks_for():
    src = SHOP.read_text(encoding="utf-8")
    cpp = (REPO / "unreal/Golmok/Source/Golmok/Shop/GolmokShopSubsystem.cpp").read_text(encoding="utf-8")
    assert 'FLOOR_TAG = "GolmokShopFloor"' in src
    assert 'TEXT("GolmokShopFloor")' in cpp


def test_sign_reads_one_row_of_the_atlas():
    ns = _load_pure()
    code = ns["sign_code"](row=3, rows=16, flip_u=True, flip_v=False)
    assert "(3.0 + v) / 16.0" in code
    assert "1.0 > 0.5 ? 1.0 - UV.x" in code and "0.0 > 0.5 ? 1.0 - UV.y" in code
    assert "ROW" not in code and "FLIP" not in code
    assert any(p["label"] == "SignText" and p["color"] == "signtext" for p in ns["shop_parts"](0.0, 0.0, 0.0))


def test_each_shelf_board_holds_one_kind_of_goods():
    ns = _load_pure()
    parts = [p for p in ns["shop_parts"](0.0, 0.0, 0.0) if p["label"].startswith("Goods_0_0_")]
    assert len(parts) >= 6
    # QA21-G: 같은 종류만 놓이지만 크기는 물건마다 조금씩 다르다.
    assert len({p["shape"] for p in parts}) == 1
    assert len({p["color"] for p in parts}) <= 2


def test_goods_have_gaps_and_size_differences():
    """QA21-G: 선반 상품이 빈틈없이 같은 크기로 줄지어 반복되지 않는다."""
    ns = _load_pure()
    parts = ns["shop_parts"](0.0, 0.0, 0.0)
    goods = [p for p in parts if p["color"] in ns["GOODS"]]
    assert len(goods) >= 40, len(goods)
    assert len({p["sz"] for p in goods}) >= 8, len({p["sz"] for p in goods})


def test_clock_face_has_twelve_ticks():
    """QA21-H: 벽시계 문자판에 눈금 열두 개가 판 안에 있다."""
    ns = _load_pure()
    parts = ns["shop_parts"](0.0, 0.0, 0.0)
    ticks = [p for p in parts if p["label"].startswith("WallClockTick_")]
    assert len(ticks) == 12, len(ticks)
    face = next(p for p in parts if p["label"] == "WallClockFace")
    for p in ticks:
        assert abs(p["y"] - 250.0) <= 14.0, p
        assert abs(p["z"] - face["z"]) <= 14.0, p


def test_wall_decor_is_inside_the_room():
    ns = _load_pure()
    parts = ns["shop_parts"](0.0, 0.0, 0.0)
    labels = {p["label"] for p in parts}
    want = {
        "Dado_W",
        "Dado_E",
        "Poster_0",
        "Poster_1",
        "Poster_2",
        "WallClock",
        "Tube_0",
        "Tube_1",
        "Rug",
        "UmbrellaStand",
    }
    assert want <= labels, want - labels
    prefixes = ("Dado", "Poster", "WallClock", "Tube", "Rug", "Umbrella")
    decor = [p for p in parts if p["label"].startswith(prefixes)]
    assert decor
    for p in decor:
        assert 0.0 <= p["x"] <= ns["WIDTH"] and 0.0 <= p["y"] <= ns["DEPTH"], p
        assert p["color"] == "glow" or p["color"] in ns["COLORS"], p

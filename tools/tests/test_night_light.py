"""QA1-M: night_light.py는 unreal 없이 ast로 읽어 검사한다 (밤 달빛 조명)."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NIGHT = ROOT / "unreal/Golmok/Content/Python/golmok/night_light.py"
BASEMAP = ROOT / "unreal/Golmok/Content/Python/golmok/basemap_import.py"


def _consts():
    tree = ast.parse(NIGHT.read_text(encoding="utf-8"))
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            try:
                out[node.targets[0].id] = ast.literal_eval(node.value)
            except ValueError:
                pass
    return out


def test_moon_intensity_below_night_threshold():
    # 시간대 코드의 밤 문턱 0.1보다 작아야 낮에 달이 켜지지 않는다.
    value = _consts()["MOON_INTENSITY"]
    assert value == 0.05
    assert value < 0.1


def test_moon_is_second_atmosphere_light():
    assert "atmosphere_sun_light_index" in NIGHT.read_text(encoding="utf-8")


def test_moon_never_tagged():
    # 태그를 붙이는 호출이 있으면 안 된다(달을 해로 잡는다); 떼는 호출(tags, [])만 허용.
    src = NIGHT.read_text(encoding="utf-8")
    assert 'set_editor_property("tags", [unreal.Name(' not in src


def test_basemap_import_calls_ensure_moon_and_overwrites_terrain():
    src = BASEMAP.read_text(encoding="utf-8")
    assert "night_light.ensure_moon()" in src
    assert "build_terrain_material(overwrite=True)" in src


def test_lamp_candela_above_moon_but_small():
    # 가로등은 달보다 밝아야 밤에 보이지만, 프로젝트의 저조도 스케일 때문에 값은 작다(칸델라 14.0).
    consts = _consts()
    assert consts["LAMP_CANDELA"] == 14.0
    assert consts["LAMP_CANDELA"] > consts["MOON_INTENSITY"]


def test_lamp_body_parts_are_spawned():
    # 빛만 있던 QA2 골목에 몸체(기둥·팔·등갓)가 추가되었는지 글자로 확인한다.
    src = NIGHT.read_text(encoding="utf-8")
    for needle in ("StreetLightPole_", "StreetLightHead_", "/Engine/BasicShapes/Cylinder.Cylinder"):
        assert needle in src


def test_basemap_import_calls_ensure_streetlights():
    # 가로등은 방금 불러온 지형을 향해 쏘므로 임포트 끝(레벨 저장 직전)에 부른다.
    assert "ensure_streetlights()" in BASEMAP.read_text(encoding="utf-8")


def test_lamp_pole_blocks_player_and_head_glows():
    src = NIGHT.read_text(encoding="utf-8")
    assert 'set_collision_profile_name("BlockAll")' in src
    assert "ECC_CAMERA" in src  # the camera boom must not bounce off poles
    assert "MP_EMISSIVE_COLOR" in src and "StreetLightGlow_" in src

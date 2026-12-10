"""QA3-H: sky_clouds.py는 unreal 없이 글자로 읽어 검사한다 (볼류메트릭 구름 액터)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CLOUDS = ROOT / "unreal/Golmok/Content/Python/golmok/sky_clouds.py"
BASEMAP = ROOT / "unreal/Golmok/Content/Python/golmok/basemap_import.py"


def test_one_volumetric_cloud_actor_is_reused():
    src = CLOUDS.read_text(encoding="utf-8")
    assert "unreal.VolumetricCloud" in src
    assert "isinstance(a, unreal.VolumetricCloud)" in src  # found before spawned: no second actor
    assert "layer_bottom_altitude" in src


def test_import_calls_clouds_and_survives_their_failure():
    src = BASEMAP.read_text(encoding="utf-8")
    at = src.index("sky_clouds.ensure_clouds()")
    assert "except Exception" in src[at : at + 200]
    assert at < src.index("_remove_area_actors(area)", src.index("def run("))


def test_clouds_use_the_engine_instance_and_layer():
    src = CLOUDS.read_text(encoding="utf-8")
    assert "m_SimpleVolumetricCloud_Inst" in src
    assert "LAYER_BOTTOM_KM = 5.0" in src and "LAYER_HEIGHT_KM = 10.0" in src
    assert "MaterialInstanceConstantFactoryNew" not in src

"""QA2-B: rain_screen.py는 unreal 없이 글자로 읽어 검사한다 (화면 빗줄기 후처리 재질)."""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAIN = ROOT / "unreal/Golmok/Content/Python/golmok/rain_screen.py"
BASEMAP = ROOT / "unreal/Golmok/Content/Python/golmok/basemap_import.py"
NIGHT = ROOT / "unreal/Golmok/Content/Python/golmok/night_light.py"


def _rain_hlsl():
    src = RAIN.read_text(encoding="utf-8")
    head = 'RAIN_HLSL = r"""'
    start = src.index(head) + len(head)
    return src[start : src.index('"""', start)]


def test_rain_material_is_post_process_driven_by_rain_intensity():
    src = RAIN.read_text(encoding="utf-8")
    assert "MD_POST_PROCESS" in src
    assert "RainIntensity" in src
    assert "weighted_blendables" in src


def test_rain_hlsl_reads_its_inputs_and_returns_the_composited_scene():
    hlsl = _rain_hlsl()
    assert "Rain" in hlsl
    assert "UV" in hlsl
    assert "Scene" in hlsl
    assert "return scene + (streak" in hlsl


def test_basemap_import_calls_ensure_rain_screen():
    assert "rain_screen.ensure_rain_screen()" in BASEMAP.read_text(encoding="utf-8")


def test_night_light_sets_forward_shading_priority():
    assert "forward_shading_priority" in NIGHT.read_text(encoding="utf-8")

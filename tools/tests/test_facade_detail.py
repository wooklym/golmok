"""QA2-D: materials.py를 unreal 없이 ast로 읽어 파사드 벽 디테일 블록을 검사한다."""

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
MATERIALS = ROOT / "unreal/Golmok/Content/Python/golmok/materials.py"


def _facade_hlsl():
    tree = ast.parse(MATERIALS.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            if node.targets[0].id == "FACADE_HLSL":
                return ast.literal_eval(node.value)
    raise AssertionError("FACADE_HLSL 상수를 찾지 못했다")


def test_wall_detail_names_present():
    src = _facade_hlsl()
    for name in ["redWall", "brickCol", "wallD", "groundBand", "signBand", "signCol", "letters"]:
        assert name in src, name


def test_color_uses_detail_wall():
    assert "float3 color = lerp(wallD, glass, win);" in _facade_hlsl()


def test_no_preprocessor_lines():
    for line in _facade_hlsl().splitlines():
        assert not line.startswith("#"), line

"""Night window lighting and window frames of the basemap facade (QA1-N), pinned by value.

materials.py cannot be imported headless (`import unreal`), so - like test_facade_srgb_decode.py -
this file reads the module constants out of the source with ast and checks the shader texts as data.
"""

from __future__ import annotations

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MATERIALS = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok" / "materials.py"
WIN_EXPR = "step(0.22, fu) * step(fu, 0.78)"


def _const(name):
    """The value node assigned to `name` at the top of materials.py (no import)."""
    tree = ast.parse(MATERIALS.read_text(encoding="utf-8"))
    found = [
        node.value
        for node in tree.body
        if isinstance(node, ast.Assign) and [getattr(t, "id", None) for t in node.targets] == [name]
    ]
    assert len(found) == 1, f"materials.py: {len(found)} top-level assignments to {name}"
    return found[0]


def test_hlsl_constants_are_plain_string_literals():
    for name in ("FACADE_HLSL", "FACADE_EMISSIVE_HLSL", "TERRAIN_HLSL"):
        node = _const(name)
        assert isinstance(node, ast.Constant) and isinstance(node.value, str), name


def test_roof_is_black_and_last_statement_returns():
    code = _const("FACADE_EMISSIVE_HLSL").value
    assert "return float3(0" in code
    lines = [ln for ln in (raw.strip() for raw in code.splitlines()) if ln]
    assert lines[-1].startswith("return ")


def test_window_equation_copied_verbatim_into_both():
    assert WIN_EXPR in _const("FACADE_HLSL").value
    assert WIN_EXPR in _const("FACADE_EMISSIVE_HLSL").value


def test_nits_constant_is_point_zero_two():
    # QA1-W: 1.5 washed the lit windows out to white in daytime; night exposure makes 0.02 visible.
    node = _const("WINDOW_EMISSIVE_NITS")
    assert isinstance(node, ast.Constant) and node.value == 0.02


def test_hlsl_read_the_wetness_input():
    assert "Wet" in _const("FACADE_HLSL").value
    terrain = _const("TERRAIN_HLSL").value
    assert "Wet" in terrain
    assert "Puddle" in terrain


def test_weather_collection_parameter_is_wired():
    # QA1-W: the materials read Wetness/PuddleAmount from MPC_GolmokWeather.
    src = MATERIALS.read_text(encoding="utf-8")
    assert "MaterialExpressionCollectionParameter" in src
    assert '"PuddleAmount"' in src
    assert '"Wetness"' in src


def test_emissive_seed_is_byte_rounded():
    # QA1-N2: sub-byte noise in the decoded Tint shook the seed and made windows flicker like sand.
    code = _const("FACADE_EMISSIVE_HLSL").value
    assert "floor(Tint.rgb * 255.0 + 0.5)" in code
    assert "float tintSeed = dot(tq," in code


def test_emissive_window_has_gradient_and_curtain():
    code = _const("FACADE_EMISSIVE_HLSL").value
    assert "lerp(0.55, 1.0" in code  # vertical gradient: top 1.0, bottom 0.55
    assert "lerp(1.0, 0.35, curtain)" in code  # 40 % of lit windows: one half at 0.35x


def test_shop_window_shade_is_pinned():
    # QA2-A: display-window dimming (lower 35 %) and thin mullions, shop floors only.
    assert "float shopShade =" in _const("FACADE_EMISSIVE_HLSL").value


def test_terrain_hlsl_is_a_string_constant_with_folded_hashes():
    node = _const("TERRAIN_HLSL")
    assert isinstance(node, ast.Constant) and isinstance(node.value, str)
    code = node.value
    assert "fmod(" in code  # cell ids folded before hashing (float32 precision far from 0)
    assert "return float4(" in code


def test_terrain_graph_uses_the_custom_node():
    src = MATERIALS.read_text(encoding="utf-8")
    assert "GolmokTerrain" in src
    assert "MaterialExpressionWorldPosition" in src


def test_builder_wires_the_emissive_node():
    src = MATERIALS.read_text(encoding="utf-8")
    assert "MP_EMISSIVE_COLOR" in src
    assert "GolmokFacadeEmissive" in src

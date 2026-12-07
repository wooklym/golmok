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
    for name in ("FACADE_HLSL", "FACADE_EMISSIVE_HLSL"):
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


def test_nits_constant_is_six():
    node = _const("WINDOW_EMISSIVE_NITS")
    assert isinstance(node, ast.Constant) and node.value == 6.0


def test_builder_wires_the_emissive_node():
    src = MATERIALS.read_text(encoding="utf-8")
    assert "MP_EMISSIVE_COLOR" in src
    assert "GolmokFacadeEmissive" in src

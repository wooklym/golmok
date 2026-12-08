"""QA8-C: CC0 텍스처(ambientCG) 반입 기록과 셰이더 연결을 unreal 없이 검사한다."""

import ast
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PY = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok"
TEX = REPO / "unreal" / "Golmok" / "Content" / "Golmok" / "Textures"


def _constants(path, names):
    out = {}
    for node in ast.parse(path.read_text(encoding="utf-8")).body:
        if (
            isinstance(node, ast.Assign)
            and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in names
        ):
            out[node.targets[0].id] = ast.literal_eval(node.value)
    return out


def test_every_texture_has_both_files_and_an_attribution_row():
    c = _constants(PY / "cc0_textures.py", ("NAMES", "MEAN", "TILE_M", "SRC_DIR"))
    text = (TEX / "ATTRIBUTION.md").read_text(encoding="utf-8")
    assert "CC0 1.0" in text and "https://docs.ambientcg.com/license/" in text
    assert set(c["MEAN"]) == set(c["NAMES"]) == set(c["TILE_M"])
    for name in c["NAMES"]:
        for kind in ("color", "nr"):
            f = REPO / "unreal" / "Golmok" / "Content" / c["SRC_DIR"] / f"{name}_{kind}.jpg"
            assert f.is_file() and f.stat().st_size > 1000, f
            assert f"`{name}_{kind}.jpg`" in text
        assert all(0.0 < v < 1.0 for v in c["MEAN"][name])


def test_shaders_sample_the_textures_and_write_a_normal():
    c = _constants(PY / "materials.py", ("FACADE_HLSL", "TERRAIN_HLSL"))
    for pin in ("BrickC", "BrickN", "PlasterC", "PlasterN", "ConcC", "ConcN"):
        assert f"Texture2DSample({pin}, {pin}Sampler" in c["FACADE_HLSL"]
    for pin in ("AsphC", "AsphN"):
        assert f"Texture2DSample({pin}, {pin}Sampler" in c["TERRAIN_HLSL"]
    for src in c.values():
        assert "Nrm = normalize(" in src
        # no texture sampling inside a branch: every sample comes before the first `if`
        first_if = src.index("if (") if "if (" in src else len(src)
        assert src.rindex("Texture2DSample(") < first_if or "Texture2DSampleLevel" in src[first_if:]
    src = (PY / "materials.py").read_text(encoding="utf-8")
    assert src.count('mat.set_editor_property("tangent_space_normal", False)') == 2
    assert src.count("unreal.MaterialProperty.MP_NORMAL") == 2


def test_surface_names_point_at_known_textures():
    c = _constants(PY / "cc0_textures.py", ("NAMES", "SURFACES", "SURFACE_HLSL"))
    assert set(c["SURFACES"].values()) <= set(c["NAMES"])
    assert all(k.startswith(("MI_Shop_", "MI_Prop_")) for k in c["SURFACES"])
    for token in ("TILE_U", "TILE_V", "MEAN_RGB", "Nrm = normalize("):
        assert token in c["SURFACE_HLSL"]

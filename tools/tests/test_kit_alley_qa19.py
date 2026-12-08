"""QA19: the window room of a named shop shows what the name sells, and the room walls have a look."""

import importlib.util
import random
import sys
import types
from pathlib import Path

PY = Path(__file__).resolve().parents[2] / "unreal" / "Golmok" / "Content" / "Python" / "golmok"
MODULE = PY / "kit_alley.py"


def _load():
    saved = sys.modules.get("unreal")
    sys.modules["unreal"] = types.ModuleType("unreal")
    try:
        spec = importlib.util.spec_from_file_location("kit_alley_qa19_under_test", MODULE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if saved is None:
            del sys.modules["unreal"]
        else:
            sys.modules["unreal"] = saved
    return module


def test_every_shop_name_has_a_display_kind():
    k = _load()
    kinds = {d[0] for d in k.DISPLAYS + k.SIGN_DISPLAYS}
    assert len(k.SIGN_THEME) == 16  # one per row of the sign atlas
    assert set(k.SIGN_THEME) <= kinds
    assert len(kinds) == len(k.DISPLAYS) + len(k.SIGN_DISPLAYS)  # no kind twice


def test_sign_displays_use_known_models_and_fit_the_room():
    k = _load()
    src = (PY / "ph_models.py").read_text(encoding="utf-8")
    for theme in k.SIGN_DISPLAYS:
        for width in (188.0, 388.0, 588.0):
            things = k.display_plan(random.Random(5), width, theme)
            assert len(things) >= 4, theme[0]
            for model, dx, _depth, _z, _turn, _scale in things:
                assert f'"{model}":' in src, model
                assert abs(dx) <= width / 2.0 - 15.0, (theme[0], model, dx)


def test_room_looks_are_well_formed():
    k = _load()
    assert len(k.ROOM_LOOKS) >= 6
    for paint, paint2, stripe, wood, dado in k.ROOM_LOOKS:
        assert len(paint) == len(paint2) == len(wood) == 3
        assert all(0.0 <= c <= 1.0 for c in paint + paint2 + wood)
        assert stripe >= 0.0 and 0.0 <= dado <= 130.0
        assert max(paint) <= 0.9  # pale paint burns out under the room lamp
    assert 0.0 < k.SIGN_GLOW <= 1.0
    text = MODULE.read_text(encoding="utf-8")
    assert "golmok.{mod}" in text and '"rain_drops"' in text and '"soundscape"' in text
    assert "lc.set_intensity(0.5)" in text

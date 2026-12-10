"""QA21: 가게 포스터 아틀라스를 그리는 스크립트의 약속을 시험한다 (글꼴이 없으면 건너뛴다)."""

import importlib.util
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools/scripts/make_poster_atlas.py"


def _script():
    spec = importlib.util.spec_from_file_location("make_poster_atlas", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _render(mod):
    if not Path(mod.FONT).exists():
        pytest.skip("글꼴이 없어 포스터를 그릴 수 없다")
    return mod.render()


def test_atlas_is_three_posters_side_by_side():
    mod = _script()
    assert len(mod.POSTERS) == 3
    image = _render(mod)
    assert image.mode == "RGB"
    assert image.size == (mod.CELL_W * 4, mod.CELL_H) == (2048, 724)


def test_each_poster_has_more_than_one_colour():
    mod = _script()
    image = _render(mod)
    for i, (title, _, _) in enumerate(mod.POSTERS):
        x0 = i * mod.CELL_W
        cell = image.crop((x0 + 24, 24, x0 + mod.CELL_W - 24, mod.CELL_H - 24))
        assert len(cell.getcolors(maxcolors=100000)) >= 3, f"단색 포스터: {title}"


def test_calendar_cell_has_more_than_one_colour():
    mod = _script()
    image = _render(mod)
    x0 = 3 * mod.CELL_W
    cell = image.crop((x0 + 24, 24, x0 + mod.CELL_W - 24, mod.CELL_H - 24))
    assert len(cell.getcolors(maxcolors=100000)) >= 3, "단색 달력 칸"

"""QA18: 가게 상품 상표 아틀라스(PNG)와 그것을 읽는 가게 코드의 약속을 시험한다."""

import importlib.util
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools/scripts/make_goods_atlas.py"
PNG = REPO / "unreal/Golmok/Content/Golmok/Signs/goods_atlas.png"
SHOP = REPO / "unreal/Golmok/Content/Python/golmok/corner_shop.py"


def _script():
    spec = importlib.util.spec_from_file_location("make_goods_atlas", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_committed_atlas_has_one_cell_per_name():
    mod = _script()
    assert len(mod.NAMES) == mod.COLS * mod.ROWS == len(set(mod.NAMES))
    with Image.open(PNG) as image:
        assert image.mode == "RGB"
        assert image.size == (mod.CELL * mod.COLS, mod.CELL * mod.ROWS)
        for i, name in enumerate(mod.NAMES):
            x0, y0 = (i % mod.COLS) * mod.CELL, (i // mod.COLS) * mod.CELL
            cell = image.crop((x0 + 4, y0 + 4, x0 + mod.CELL - 4, y0 + mod.CELL - 4))
            assert len(cell.getcolors(maxcolors=100000)) >= 3, f"빈 칸: {name}"


def test_shop_reads_as_many_cells_as_the_atlas_has():
    mod = _script()
    src = SHOP.read_text(encoding="utf-8")
    assert f"GOODS_COLS = {mod.COLS}" in src and f"GOODS_ROWS = {mod.ROWS}" in src
    assert 'GOODS_ATLAS_PNG = "Golmok/Signs/goods_atlas.png"' in src
    assert "(cell + frac(UV) * 0.94 + 0.03) / float2(COLS, ROWS)" in src

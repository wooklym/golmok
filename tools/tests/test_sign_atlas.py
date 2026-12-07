"""QA6-C: 간판 글자 아틀라스(PNG)와 그것을 읽는 파사드 셰이더의 약속을 시험한다."""

import importlib.util
from pathlib import Path

from PIL import Image

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tools/scripts/make_sign_atlas.py"
PNG = REPO / "unreal/Golmok/Content/Golmok/Signs/sign_atlas.png"
MATERIALS = REPO / "unreal/Golmok/Content/Python/golmok/materials.py"


def _script():
    spec = importlib.util.spec_from_file_location("make_sign_atlas", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_committed_atlas_has_one_row_per_name():
    mod = _script()
    with Image.open(PNG) as image:
        assert image.mode == "RGB"
        assert image.size == (mod.ROW_W, mod.ROW_H * len(mod.NAMES))
        for i in range(len(mod.NAMES)):
            row = image.crop((0, i * mod.ROW_H, mod.ROW_W, (i + 1) * mod.ROW_H)).convert("L")
            assert row.getbbox() is not None, f"빈 줄: {mod.NAMES[i]}"
            left, _, right, _ = row.getbbox()
            assert left >= 4 and right <= mod.ROW_W - 4, f"글자가 줄 밖으로 나간다: {mod.NAMES[i]}"


def test_shader_reads_as_many_rows_as_the_atlas_has():
    mod = _script()
    src = MATERIALS.read_text(encoding="utf-8")
    assert f"SIGN_ROWS = {len(mod.NAMES)}" in src
    assert f"floor(nh * {len(mod.NAMES)}.0)" in src
    assert "Texture2DSampleLevel(SignTex, SignTexSampler, suv, 0)" in src
    assert '"SignTex"' in src

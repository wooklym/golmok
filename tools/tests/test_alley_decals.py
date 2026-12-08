"""alley_decals의 순수 함수 둘을 시험한다 — 모듈을 가져오지 않고(import unreal 때문),
파일 텍스트에서 ast로 ground_kinds·wall_kind만 뽑아 exec한다."""

import ast
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parents[2]
GOLMOK = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok"
DECALS = GOLMOK / "alley_decals.py"
BASEMAP = GOLMOK / "basemap_import.py"
CONTENT = REPO / "unreal" / "Golmok" / "Content" / "Golmok" / "Decals"


def _load_pure():
    tree = ast.parse(DECALS.read_text(encoding="utf-8"))
    wanted = [
        n
        for n in tree.body
        if (isinstance(n, ast.FunctionDef) and n.name in ("ground_kinds", "wall_kind"))
        or (
            isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "DECALS" for t in n.targets)
        )
    ]
    assert len(wanted) == 3, f"추출한 마디가 3개가 아니다: {len(wanted)}"
    ns = {"alley_props": SimpleNamespace(MANHOLE_EVERY=5)}
    exec(
        compile(ast.fix_missing_locations(ast.Module(body=wanted, type_ignores=[])), str(DECALS), "exec"), ns
    )
    return ns


def test_ground_kinds_manholes_alternate_and_patches_on_odd_probes():
    ns = _load_pure()
    kinds = [ns["ground_kinds"](i) for i in range(13)]
    assert kinds[2] == ["manhole_round"]
    assert kinds[7] == ["manhole_rect", "asphalt_patch"]
    assert kinds[12] == ["manhole_round"]
    assert kinds[0] == [] and kinds[1] == ["asphalt_patch"]


def test_wall_kind_shares():
    ns = _load_pure()
    rolls = [k / 100.0 for k in range(100)]
    got = [ns["wall_kind"](r) for r in rolls]
    assert got.count("leak_streaks") == 45 and got.count("leak_rust") == 20 and got.count("") == 35


def test_every_decal_has_its_picture_and_source_row():
    ns = _load_pure()
    text = (CONTENT / "ATTRIBUTION.md").read_text(encoding="utf-8")
    for name in ns["DECALS"]:
        assert (CONTENT / "src" / f"{name}.png").is_file(), name
        assert f"`{name}.png`" in text, name


def test_basemap_import_lays_decals_after_props():
    text = BASEMAP.read_text(encoding="utf-8")
    assert text.index("_alley_props.ensure_props()") < text.index("_alley_decals.ensure_decals()")

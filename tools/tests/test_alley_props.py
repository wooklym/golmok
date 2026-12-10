"""alley_props의 순수 함수 둘을 시험한다 — 모듈을 가져오지 않고(import unreal 때문),
파일 텍스트에서 ast로 import math·STEP_CM·walk_points·sag_points만 뽑아 exec한다."""

import ast
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
PROPS = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok" / "alley_props.py"
BASEMAP = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok" / "basemap_import.py"


def _load_pure():
    tree = ast.parse(PROPS.read_text(encoding="utf-8"))
    wanted = []
    for node in tree.body:
        if isinstance(node, ast.Import) and any(a.name == "math" for a in node.names):
            wanted.append(node)
        elif isinstance(node, ast.FunctionDef) and node.name in ("walk_points", "sag_points", "bush_blobs"):
            wanted.append(node)
        elif isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "STEP_CM" for t in node.targets
        ):
            wanted.append(node)
    assert len(wanted) == 5, f"추출한 마디가 5개가 아니다: {len(wanted)}"
    mod = ast.fix_missing_locations(ast.Module(body=wanted, type_ignores=[]))
    ns = {}
    exec(compile(mod, str(PROPS), "exec"), ns)
    return ns


def test_walk_points_steps():
    ns = _load_pure()
    assert ns["walk_points"]([(0, 0), (1800, 0)], 600) == [
        (0.0, 0.0, 1.0, 0.0),
        (600.0, 0.0, 1.0, 0.0),
        (1200.0, 0.0, 1.0, 0.0),
    ]


def test_walk_points_zero_length():
    ns = _load_pure()
    assert ns["walk_points"]([(0, 0), (0, 0)], 600) == []


def test_walk_points_keeps_step_across_short_segments():
    ns = _load_pure()
    pts = ns["walk_points"]([(0.0, 0.0), (400.0, 0.0), (800.0, 0.0), (1300.0, 0.0)], 600.0)
    assert [round(p[0]) for p in pts] == [0, 600, 1200]


def test_sag_points_parabola():
    ns = _load_pure()
    pts = ns["sag_points"]((0, 0, 100), (600, 0, 100), 90, 6)
    assert len(pts) == 7
    assert pts[0][2] == pytest.approx(100.0)
    assert pts[-1][2] == pytest.approx(100.0)
    assert pts[3][2] == pytest.approx(10.0)


def test_source_marks():
    text = PROPS.read_text(encoding="utf-8")
    for mark in ("PROP_TAG", "ensure_props", "TRACE_TYPE_QUERY1"):
        assert mark in text
    assert "ensure_props()" in BASEMAP.read_text(encoding="utf-8")


def test_bush_has_three_to_five_blobs_above_the_pot():
    import random

    ns = _load_pure()
    blobs = ns["bush_blobs"](random.Random(1))
    assert 3 <= len(blobs) <= 5
    assert all(dz > 0.0 and 15.0 < dia < 45.0 for _, _, dz, dia in blobs)

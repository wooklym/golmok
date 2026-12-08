"""QA18: 소품 모델 표(ph_models.MODELS), 저장소의 GLB, 출처 문서가 서로 맞는지 시험한다."""

import ast
import hashlib
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODULE = REPO / "unreal/Golmok/Content/Python/golmok/ph_models.py"
SRC = REPO / "unreal/Golmok/Content/Golmok/Props/src"
ATTRIBUTION = REPO / "unreal/Golmok/Content/Golmok/Props/ATTRIBUTION.md"


def _models():
    tree = ast.parse(MODULE.read_text(encoding="utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and node.targets[0].id == "MODELS":
            return ast.literal_eval(node.value)
    raise AssertionError("MODELS not found")


def _lfs_or_bytes_sha(path):
    """The sha256 of the GLB: read from the Git LFS pointer when the checkout has no LFS content."""
    head = path.read_bytes()[:200]
    if head.startswith(b"version https://git-lfs"):
        return re.search(rb"oid sha256:([0-9a-f]{64})", head).group(1).decode()
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_every_model_has_a_file_and_every_file_a_model():
    models = _models()
    files = {p.stem for p in SRC.glob("*.glb")}
    assert set(models) == files
    for name, size in models.items():
        assert len(size) == 3 and all(1.0 <= v <= 300.0 for v in size), name


def test_every_file_is_listed_with_its_hash_and_source():
    text = ATTRIBUTION.read_text(encoding="utf-8")
    assert "CC0" in text and "https://polyhaven.com/license" in text
    for path in sorted(SRC.glob("*.glb")):
        row = next((line for line in text.splitlines() if line.startswith(f"| `{path.name}`")), None)
        assert row, f"출처 표에 없다: {path.name}"
        assert f"https://polyhaven.com/a/{path.stem})" in row
        assert _lfs_or_bytes_sha(path) in row, f"해시가 다르다: {path.name}"

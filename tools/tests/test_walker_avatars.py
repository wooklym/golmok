"""walker_avatars 의 순수 부분을 시험한다. 모듈은 `import unreal` 을 하므로 빈 대역 모듈을 넣고 불러온다."""

import importlib.util
import re
import sys
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
PYTHON_ROOT = REPO / "unreal" / "Golmok" / "Content" / "Python"
MODULE = PYTHON_ROOT / "golmok" / "walker_avatars.py"


def _load():
    saved_unreal = sys.modules.get("unreal")
    saved_golmok = {k: v for k, v in sys.modules.items() if k == "golmok" or k.startswith("golmok.")}
    saved_path = list(sys.path)
    sys.modules["unreal"] = types.ModuleType("unreal")
    sys.path.insert(0, str(PYTHON_ROOT))
    try:
        spec = importlib.util.spec_from_file_location("walker_avatars_under_test", MODULE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.path[:] = saved_path
        for key in [k for k in sys.modules if k == "golmok" or k.startswith("golmok.")]:
            del sys.modules[key]
        sys.modules.update(saved_golmok)
        if saved_unreal is None:
            del sys.modules["unreal"]
        else:
            sys.modules["unreal"] = saved_unreal
    return module


def test_constants_come_from_human_character():
    w = _load()
    h = w.human_character
    assert w.SOURCE_REPO == h.SOURCE_REPO
    assert w.SOURCE_COMMIT == h.SOURCE_COMMIT
    assert re.fullmatch(r"[0-9a-f]{40}", w.SOURCE_COMMIT)


def test_avatars_are_two_avatars_of_eight_files_pinned_by_sha256():
    w = _load()
    assert sorted(w.AVATARS) == [
        "Female_Adult_01",
        "Female_Adult_05",
        "Male_Adult_03",
        "Male_Adult_08",
    ]
    for avatar, files in w.AVATARS.items():
        assert len(files) == 8, avatar
        assert f"{avatar}.fbx" in files, avatar
        for name, (folder, sha) in files.items():
            assert folder == "Export" if name.endswith(".fbx") else folder == "Textures", name
            assert re.fullmatch(r"[0-9a-f]{64}", sha), name


def test_source_url_follows_the_pinned_commit_and_the_folders():
    w = _load()
    url = w.source_url("Male_Adult_08", "Male_Adult_08.fbx")
    assert url.startswith(f"https://raw.githubusercontent.com/{w.SOURCE_REPO}/{w.SOURCE_COMMIT}/")
    assert url.endswith("/Assets/Avatars/Adults/Male_Adult_08/Export/Male_Adult_08.fbx")
    tex = w.source_url("Female_Adult_01", "f001_head_color.tga")
    assert tex.endswith("/Assets/Avatars/Adults/Female_Adult_01/Textures/f001_head_color.tga")


def test_dest_and_mesh_name():
    w = _load()
    assert w.dest("Female_Adult_01") == "/Game/GolmokLocal/Characters/Female_Adult_01"
    assert w.dest("Male_Adult_08") == "/Game/GolmokLocal/Characters/Male_Adult_08"
    assert w.mesh_name("Female_Adult_01") == "SKM_Female_Adult_01"
    assert w.mesh_name("Male_Adult_08") == "SKM_Male_Adult_08"

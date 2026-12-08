"""human_character 의 순수 부분을 시험한다. 모듈은 `import unreal` 을 하므로 빈 대역 모듈을 넣고 불러온다."""

import importlib.util
import re
import sys
import types
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
MODULE = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok" / "human_character.py"
SCRIPT = REPO / "tools" / "ue" / "add-human.sh"
ATTRIBUTION = REPO / "unreal" / "Golmok" / "Content" / "Golmok" / "Characters" / "ATTRIBUTION.md"


def _load():
    saved = sys.modules.get("unreal")
    sys.modules["unreal"] = types.ModuleType("unreal")
    try:
        spec = importlib.util.spec_from_file_location("human_character_under_test", MODULE)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        if saved is None:
            del sys.modules["unreal"]
        else:
            sys.modules["unreal"] = saved
    return module


def test_bone_names_follow_the_importer():
    h = _load()
    assert h.bone("") == "Bip01"
    assert h.bone("Pelvis") == "Bip01-Pelvis"
    assert h.bone("L Thigh") == "Bip01-L-Thigh"
    assert h.bone("R Finger12") == "Bip01-R-Finger12"


def test_chains_match_the_mannequin_names_and_only_legs_have_goals():
    h = _load()
    chains = h.chains()
    names = [c[0] for c in chains]
    assert len(names) == len(set(names)) == 21
    assert names[:3] == ["Spine", "Neck", "Head"]
    for side in ("Left", "Right"):
        for part in ("Leg", "Foot", "Clavicle", "Arm", "Thumb", "Index", "Middle", "Ring", "Pinky"):
            assert side + part in names
    by_name = {c[0]: c for c in chains}
    assert by_name["LeftLeg"] == ("LeftLeg", "Bip01-L-Thigh", "Bip01-L-Foot", "LeftFootIK")
    assert by_name["RightLeg"][3] == "RightFootIK"
    assert by_name["RightIndex"] == ("RightIndex", "Bip01-R-Finger1", "Bip01-R-Finger12", "")
    assert by_name["Spine"] == ("Spine", "Bip01-Spine", "Bip01-Spine2", "")
    assert [c[0] for c in chains if c[3]] == ["LeftLeg", "RightLeg"]
    for _, first, last, _ in chains:
        assert first.startswith("Bip01-") and last.startswith("Bip01-") and " " not in first + last


def test_files_are_pinned_by_commit_and_sha256():
    h = _load()
    assert re.fullmatch(r"[0-9a-f]{40}", h.SOURCE_COMMIT)
    assert h.FBX in h.FILES and len(h.FILES) == 8
    for name, (folder, sha) in h.FILES.items():
        assert folder in ("Export", "Textures")
        assert re.fullmatch(r"[0-9a-f]{64}", sha), name
        url = h.source_url(name)
        assert url == (
            f"https://raw.githubusercontent.com/microsoft/Microsoft-Rocketbox/{h.SOURCE_COMMIT}"
            f"/Assets/Avatars/Adults/Male_Adult_04/{folder}/{name}"
        )
    assert len({sha for _, sha in h.FILES.values()}) == 8


def test_assets_go_to_the_local_folder_that_is_always_cooked():
    h = _load()
    assert h.DEST == "/Game/GolmokLocal/Characters/Walker"
    assert h.ANIM_BP == "/Game/GolmokLocal/Characters/Walker/Anim/ABP_Unarmed_Walker"
    ini = (REPO / "unreal" / "Golmok" / "Config" / "DefaultGame.ini").read_text(encoding="utf-8")
    assert '+DirectoriesToAlwaysCook=(Path="/Game/GolmokLocal")' in ini


def test_script_reads_the_list_from_the_module_and_checks_hashes():
    text = SCRIPT.read_text(encoding="utf-8")
    assert "human_character.py" in text and "module.source_url(name)" in text
    assert "shasum -a 256" in text and "golmok_die" in text
    assert "raw.githubusercontent.com" not in text  # the address lives in the module only
    assert "add-mannequin.sh first" in text


def test_attribution_names_the_licence_commit_and_date():
    h = _load()
    text = ATTRIBUTION.read_text(encoding="utf-8")
    assert "MIT License" in text and "Copyright (c) 2020 Microsoft" in text
    assert h.SOURCE_COMMIT in text
    assert "확인일: 2026-12-08" in text
    assert "The above copyright notice and this permission notice shall be included in all" in text

"""QA19: Config/Golmok/soundscape.json and golmok.soundscape_pure (recordings, layers, sound spots)."""

import copy
import json
import sys
import wave
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "unreal/Golmok/Content/Python/golmok"))
import soundscape_pure as pure  # noqa: E402

CONFIG = REPO / "unreal/Golmok/Config/Golmok/soundscape.json"
ROOT = REPO / "unreal/Golmok/Content/Golmok/Soundscape"


@pytest.fixture(scope="module")
def data():
    return json.loads(CONFIG.read_text(encoding="utf-8"))


def test_committed_file_is_valid(data):
    assert pure.validate(data) is data
    assert pure.load(str(CONFIG)) == data
    assert [layer["id"] for layer in data["layers"]] == ["evening"]
    assert data["layers"][0]["presets"] == ["golden_evening"]
    assert set(data["spots"]) == {"fridge", "aircon", "clock", "neon"}


def test_every_recording_is_there_and_is_a_mono_48k_loop(data):
    for key, item in data["assets"].items():
        path = ROOT / item["source"]
        assert path.is_file(), key
        if path.stat().st_size < 1000:  # a Git LFS pointer in a checkout without LFS
            continue
        with wave.open(str(path)) as w:
            assert (w.getnchannels(), w.getframerate(), w.getsampwidth()) == (1, 48000, 2), key
            assert 15 <= w.getnframes() / 48000 <= 60, key


def test_attribution_file_matches_the_config(data):
    assert (ROOT / "ATTRIBUTION.md").read_text(encoding="utf-8") == pure.attribution(data)
    text = pure.attribution(data)
    for item in data["assets"].values():
        assert item["source_url"] in text and item["author"] in text


@pytest.mark.parametrize(
    "edit, message",
    [
        (lambda d: d.update(extra=1), "soundscape: expected"),
        (lambda d: d.update(schema_version=2), "schema_version"),
        (lambda d: d["assets"]["spot_fridge"].update(license="CC-BY-4.0"), "assets.spot_fridge.license"),
        (lambda d: d["assets"]["spot_fridge"].update(source="src/other.wav"), "assets.spot_fridge.source"),
        (
            lambda d: d["assets"]["spot_fridge"].update(asset="/Game/Other/SW_x.SW_x"),
            "assets.spot_fridge.asset",
        ),
        (
            lambda d: d["assets"]["spot_fridge"].update(source_url="http://example.com"),
            "assets.spot_fridge.source_url",
        ),
        (lambda d: d["assets"]["spot_fridge"].update(verified="yesterday"), "assets.spot_fridge.verified"),
        (lambda d: d["assets"]["spot_fridge"].pop("author"), "assets.spot_fridge: expected"),
        (lambda d: d["layers"][0].update(asset="nope"), "layers[0].asset"),
        (lambda d: d["layers"][0].update(presets=[]), "layers[0].presets"),
        (lambda d: d["layers"][0].update(gain=3), "layers[0].gain"),
        (lambda d: d["layers"][0].update(fade_seconds=-1), "layers[0].fade_seconds"),
        (lambda d: d["layers"][0].update(interior_gain=True), "layers[0].interior_gain"),
        (lambda d: d["spots"]["neon"].update(where="roof"), "spots.neon.where"),
        (lambda d: d["spots"]["neon"].update(outer_cm=50.0), "spots.neon.outer_cm"),
        (lambda d: d["spots"]["neon"].update(max=0), "spots.neon.max"),
        (lambda d: d["spots"]["neon"].update(asset="nope"), "spots.neon.asset"),
    ],
)
def test_bad_files_are_refused(data, edit, message):
    bad = copy.deepcopy(data)
    edit(bad)
    with pytest.raises(ValueError) as error:
        pure.validate(bad)
    assert str(error.value).startswith(message)


def test_plan_puts_spots_by_label(data):
    actors = [("Shop_Fridge", 10.0, 20.0, 105.0), ("Shop_Floor", 0.0, 0.0, 0.0)]
    actors += [(f"Prop_ACUnit_{k:04d}", 100.0 * k, 0.0, 250.0) for k in range(10)]
    actors += [(f"Sign_{k:03d}", 0.0, 100.0 * k, 318.0) for k in range(20)]
    actors += [
        ("Room_003_radio_0", 5.0, 5.0, 80.0),
        ("Room_003_radio_1", 6.0, 5.0, 80.0),
        ("Room_007_gifts_2", 9.0, 9.0, 95.0),
        ("Room_008_fruit_0", 1.0, 1.0, 85.0),
    ]
    plan = pure.plan(data, actors)
    kinds = [p[0] for p in plan]
    assert kinds.count("fridge") == 1 and ("fridge", 10.0, 20.0, 105.0) in plan
    assert kinds.count("aircon") == data["spots"]["aircon"]["max"] == 4
    assert kinds.count("neon") == data["spots"]["neon"]["max"] == 5
    assert sorted(p[1:] for p in plan if p[0] == "clock") == [
        (5.0, 5.0, 100.0),
        (9.0, 9.0, 115.0),
    ]  # one a room
    xs = sorted(p[1] for p in plan if p[0] == "aircon")
    assert xs == [100.0, 300.0, 600.0, 800.0]  # spread along the street, not the first four
    assert pure.plan(data, actors) == plan  # the same level gives the same spots
    assert pure.plan(data, []) == []


def test_plan_keeps_the_shop_wall_clock_spot(data):
    actors = [("Shop_WallClock", 1.0, 2.0, 3.0)]
    actors += [(f"Room_{k}_radio_0", 100.0 * k, 0.0, 80.0) for k in range(1, 6)]
    plan = pure.plan(data, actors)
    assert ("clock", 1.0, 2.0, 3.0) in plan  # the shop's wall clock is never spread away
    clocks = [p for p in plan if p[0] == "clock"]
    assert len(clocks) == data["spots"]["clock"]["max"] == 4

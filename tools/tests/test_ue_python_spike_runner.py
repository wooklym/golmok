"""unreal/.../golmok/spike_runner.py on the fake unreal (design section 5-5).

The PIE state machines are driven with fake_unreal.tick (fake clock on spike_runner._now, delayed screenshot
and CSV files), so every wait is checked in seconds, not ticks; the attended editor path is checked through
viewpoints.capture's on_done chain.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import fake_unreal
import golmok.spike_runner as sr
import golmok.viewpoints as viewpoints
import pytest
from fake_unreal import DEFAULT_LEVEL
from golmok import _pure as pure

LEVEL_NAME = "L_ZoneTest"
L_SPIKE = "/Game/Golmok/Maps/L_Spike_"
PLAY_KINDS = ("begin_play", "end_play", "console", "set_visual_visible", "play_settings", "quit_editor")


@pytest.fixture(autouse=True)
def _windows_host(monkeypatch):
    """WP-20: spike_runner picks the script and Saved candidates by sys.platform. The tests below were written
    for the Windows host (.ps1, %LOCALAPPDATA%), so they pin win32 and pass on every OS; the macOS tests
    switch to darwin themselves."""
    monkeypatch.setattr(sr, "_platform", lambda: "win32")


@pytest.fixture
def fake(monkeypatch, tmp_path):
    return fake_unreal.install(monkeypatch, tmp_path)


@pytest.fixture
def unreal(fake):
    return fake.module


def _save_viewpoints(fake, names):
    """Write Config/Golmok/Viewpoints/L_ZoneTest.json the way viewpoints.save does; returns the data."""
    store = Path(fake.config_dir) / "Golmok" / "Viewpoints" / f"{LEVEL_NAME}.json"
    store.parent.mkdir(parents=True, exist_ok=True)
    data = {
        name: {"location": [100.0 * i, -200.0, 150.0], "rotation": [0.0, -10.0, 90.0 + i]}
        for i, name in enumerate(names)
    }
    store.write_text(json.dumps(data, indent=1, sort_keys=True), encoding="utf-8")
    return data


def _write_walk(fake, name="walk_01", length_s=5.0):
    folder = Path(fake.saved_dir) / "Golmok" / "Paths"
    folder.mkdir(parents=True, exist_ok=True)
    walk = {
        "version": 1,
        "name": name,
        "samples": [
            {"t": 0.0, "p": [0.0, 0.0, 0.0], "r": [0.0, 0.0, 0.0]},
            {"t": length_s, "p": [100.0, 0.0, 0.0], "r": [0.0, 90.0, 0.0]},
        ],
    }
    path = folder / f"{name}.json"
    path.write_text(json.dumps(walk), encoding="utf-8")
    return path


def _play_calls(fake):
    return [c for c in fake.calls if c[0] in PLAY_KINDS]


def _shot_command(fake, tag, preset, name):
    """The explicit-size HighResShot the PIE capture sends (stem with "/" so FParse keeps the backslash-free
    quoted path; the engine appends the 00000 counter)."""
    stem = os.path.splitext(_shot(fake, tag, preset, name))[0].replace("\\", "/")
    return f'HighResShot 2560x1440 filename="{stem}"'


def _pie_tag_calls(fake, tag, presets, names, zone_id="z_x"):
    """The play-relevant records of one tag's PIE session (design D11; F1: explicit 2560x1440, no window)."""
    out = [
        ("set_visual_visible", zone_id, tag in ("a", "ac")),  # LAYERS (editor level)
        ("begin_play",),
        ("console", "golmok.hud 0"),
        ("set_visual_visible", zone_id, tag in ("a", "ac")),  # LAYERS_PIE
    ]
    for preset in presets:
        out.append(("console", f"golmok.tod {preset}"))
        for name in names:
            out += [
                ("console", f"golmok.path play vp_{name}"),
                ("console", _shot_command(fake, tag, preset, name)),
                ("console", "golmok.path stopplay"),
            ]
    out.append(("end_play",))
    return out


def _shot(fake, tag, preset, name):
    return os.path.normpath(pure.screenshot_path(fake.saved_dir, tag, preset, name))


def _run(fake, machine, max_ticks=5000, dt=0.1):
    """Tick until the state machine is done; returns the fake clock at that moment (seconds)."""
    for _ in range(max_ticks // 10):
        fake_unreal.tick(fake, 10, dt)
        if machine.done:
            return fake.clock
    raise AssertionError(f"not done after {max_ticks} ticks (state {machine.state})")


# ---- viewpoints, window, layers, layer levels ------------------------------------------------------------


def test_prepare_reports_missing(fake, unreal):
    _save_viewpoints(fake, ["far_01", "far_02", "mid_01", "near_01"])
    missing = sr.prepare()
    assert missing == ["far_03", "mid_02", "mid_03", "mid_04", "near_02", "near_03"]
    assert fake.logs[-1] == (
        "log",
        "spike_runner: viewpoints L_ZoneTest: 4 saved, "
        "missing=['far_03', 'mid_02', 'mid_03', 'mid_04', 'near_02', 'near_03']",
    )
    assert sr.prepare(level="/Game/Golmok/Maps/L_Other") == sorted(pure.VIEWPOINT_NAMES)
    assert fake.logs[-1][1].startswith("spike_runner: viewpoints L_Other: 0 saved, missing=[")
    assert sr.prepare(names=("far_01", "mid_01")) == [] and fake.logs[-1][1].endswith("4 saved, missing=[]")
    with pytest.raises(ValueError):
        sr.prepare(names=("far 01",))
    assert fake.calls == []


def test_configure_pie_window(fake, unreal, monkeypatch):
    assert sr.configure_pie_window() == "LevelEditorPlaySettings"
    assert fake.calls_of("play_settings") == [("play_settings", 1280, 720)]
    assert fake.play_settings.last_executed_play_mode_type == unreal.PlayModeType.PLAY_MODE_IN_EDITOR_FLOATING
    assert fake.logs[-1] == ("log", "spike_runner: PIE window 1280x720 x2 (LevelEditorPlaySettings)")
    assert not fake.logged("warning")
    assert sr.configure_pie_window((640, 360)) == "LevelEditorPlaySettings"
    assert fake.calls_of("play_settings") == [("play_settings", 640, 360)]  # consecutive sets collapse
    # the play-mode enum member missing: the size stays set, only the mode is left to the tester (#21)
    monkeypatch.delattr(unreal.PlayModeType, "PLAY_MODE_IN_EDITOR_FLOATING")
    fake.play_settings.last_executed_play_mode_type = None
    assert sr.configure_pie_window((800, 450)) == "LevelEditorPlaySettings"
    assert fake.calls_of("play_settings") == [("play_settings", 800, 450)]
    assert fake.play_settings.last_executed_play_mode_type is None
    assert fake.logged("warning") == [
        "spike_runner: WARNING PIE play mode: set 'New Editor Window (PIE)' by hand (runbook #21);"
        " unreal.PlayModeType.PLAY_MODE_IN_EDITOR_FLOATING not exposed"
    ]
    assert fake.logs[-1] == ("log", "spike_runner: PIE window 800x450 x2 (LevelEditorPlaySettings)")
    monkeypatch.delattr(unreal, "LevelEditorPlaySettings")
    how = sr.configure_pie_window()
    assert how == sr.MANUAL_WINDOW_HOW and how.startswith("manual: Editor Preferences") and "#21" in how
    assert fake.calls_of("play_settings") == [("play_settings", 800, 450)]  # nothing new recorded
    warning, done = fake.logs[-2:]
    assert warning[0] == "warning" and warning[1].startswith(
        "spike_runner: WARNING PIE window: manual: Editor Preferences > Level Editor > Play > New Window Size"
        " (runbook #21)"
    )
    assert done == ("log", f"spike_runner: PIE window 1280x720 x2 ({sr.MANUAL_WINDOW_HOW})")


def test_apply_layers_editor_and_pie(fake, unreal):
    fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    fake.add_actor(unreal.Actor, "Spike_b_lcc")
    fake.add_actor(unreal.Actor, "Spike_c_tiles")
    fake.add_actor(unreal.Actor, "Other")
    table = {
        "a": (True, False, False),
        "b": (False, True, False),
        "c": (False, False, True),
        "ac": (True, False, True),
    }
    for tag, (zone, b, c) in table.items():
        fake.calls.clear()
        state = sr.apply_layers(tag)
        assert state == {"zone_visual": zone, "spike_b": b, "spike_c": c, "actors": 3}
        assert fake.calls == [
            ("set_visual_visible", "z_x", zone),
            ("hidden_in_game", "Spike_b_lcc", not b),
            ("hidden_in_editor", "Spike_b_lcc", not b),
            ("hidden_in_game", "Spike_c_tiles", not c),
            ("hidden_in_editor", "Spike_c_tiles", not c),
        ]
        assert fake.logs[-1] == (
            "log",
            f"spike_runner: layers tag={tag} zone_visual={zone} Spike_b={b} Spike_c={c} (actors 3, editor)",
        )
    fake.level_editor.editor_request_begin_play()
    world = fake.editor_subsystem.get_game_world()
    fake.calls.clear()
    assert sr.apply_layers("ac", world)["actors"] == 3
    assert fake.calls == [  # PIE: no editor-only hiding
        ("set_visual_visible", "z_x", True),
        ("hidden_in_game", "Spike_b_lcc", True),
        ("hidden_in_game", "Spike_c_tiles", False),
    ]
    assert fake.logs[-1][1].endswith("(actors 3, pie)")
    with pytest.raises(ValueError):
        sr.apply_layers("d")

    class Plugin:  # a plugin actor without the hidden setters (runbook #19)
        props: dict = {}

        def get_actor_label(self):
            return "Spike_c_cesium"

        def set_actor_hidden_in_game(self, hidden):
            raise RuntimeError("not exposed")

        def set_editor_property(self, name, value):
            self.props[name] = value

    plugin = Plugin()
    fake.actors.append(plugin)
    assert sr.apply_layers("c")["actors"] == 4
    assert plugin.props == {"hidden": False}
    assert any("runbook #19" in text and "Spike_c_cesium" in text for _, text in fake.logs)


LAYER_LEVEL_KINDS = ("duplicate_asset", "delete_asset", "load_level", "save_map", "save_current_level")


def test_save_layer_levels(fake, unreal):
    """Save As per tag (runbook #18): reopen the base, save_map it to L_Spike_<tag> (the open world becomes
    the copy), apply the layers there and save; never duplicate_asset + load_level (World Memory Leaks)."""
    zone = fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    fake.add_actor(unreal.Actor, "Spike_b_lcc")
    assert sr.save_layer_levels(tags=("b",)) == [f"{L_SPIKE}b"]
    kinds = LAYER_LEVEL_KINDS + ("set_visual_visible", "hidden_in_game", "hidden_in_editor")
    assert [c for c in fake.calls if c[0] in kinds] == [
        ("load_level", DEFAULT_LEVEL),
        ("save_map", DEFAULT_LEVEL, f"{L_SPIKE}b"),
        ("set_visual_visible", "z_x", False),
        ("hidden_in_game", "Spike_b_lcc", False),
        ("hidden_in_editor", "Spike_b_lcc", False),
        ("save_current_level",),
        ("load_level", DEFAULT_LEVEL),
    ]
    assert fake.saved_levels == [f"{L_SPIKE}b", f"{L_SPIKE}b"]
    copies = {a.label: a for a in fake.levels[f"{L_SPIKE}b"]}
    assert copies["Zone_x"].get_editor_property("auto_managed") is False
    assert zone.get_editor_property("auto_managed") is True and fake.current_level == DEFAULT_LEVEL
    assert ("log", f"spike_runner: layer level {L_SPIKE}b saved (tag b)") in fake.logs
    assert fake.logged("warning") == []
    # default tags b, c, ac: an existing layer level is deleted first, and every tag starts from the base
    fake.calls.clear()
    assert sr.save_layer_levels() == [f"{L_SPIKE}b", f"{L_SPIKE}c", f"{L_SPIKE}ac"]
    per_tag = [
        [
            ("load_level", DEFAULT_LEVEL),
            ("save_map", DEFAULT_LEVEL, f"{L_SPIKE}{tag}"),
            ("save_current_level",),
        ]
        for tag in ("b", "c", "ac")
    ]
    assert [c for c in fake.calls if c[0] in LAYER_LEVEL_KINDS] == [
        ("delete_asset", f"{L_SPIKE}b"),
        *per_tag[0],
        *per_tag[1],
        *per_tag[2],
        ("load_level", DEFAULT_LEVEL),
    ]
    ac = {a.label: a for a in fake.levels[f"{L_SPIKE}ac"]}
    assert ac["Zone_x"].get_editor_property("auto_managed") is True and ac["Spike_b_lcc"].hidden_in_game
    c = {a.label: a for a in fake.levels[f"{L_SPIKE}c"]}
    assert c["Zone_x"].get_editor_property("auto_managed") is False and c["Spike_b_lcc"].hidden_in_game
    assert "duplicate_asset(" not in Path(sr.__file__).read_text("utf-8")


def test_save_layer_levels_opens_the_copy_when_save_map_does_not_rename(fake, unreal):
    """save_map_renames=False: SaveMap wrote L_Spike_<tag> but the base is still the open world (runbook
    #18), so the copy is opened from disk before any actor is touched."""
    fake.save_map_renames = False
    zone = fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    assert sr.save_layer_levels(tags=("b", "c")) == [f"{L_SPIKE}b", f"{L_SPIKE}c"]
    assert [c for c in fake.calls if c[0] in LAYER_LEVEL_KINDS] == [
        ("load_level", DEFAULT_LEVEL),
        ("save_map", DEFAULT_LEVEL, f"{L_SPIKE}b"),
        ("load_level", f"{L_SPIKE}b"),
        ("save_current_level",),
        ("load_level", DEFAULT_LEVEL),
        ("save_map", DEFAULT_LEVEL, f"{L_SPIKE}c"),
        ("load_level", f"{L_SPIKE}c"),
        ("save_current_level",),
        ("load_level", DEFAULT_LEVEL),
    ]
    assert fake.saved_levels == [f"{L_SPIKE}b", f"{L_SPIKE}b", f"{L_SPIKE}c", f"{L_SPIKE}c"]
    assert fake.logged("warning") == [
        f"spike_runner: WARNING save_map left {DEFAULT_LEVEL} open; opening {L_SPIKE}{tag} from disk"
        " (runbook #18)"
        for tag in ("b", "c")
    ]  # the runbook §8 step 2 check for the PC: SaveMap did not rename the open world
    for tag in ("b", "c"):
        copies = {a.label: a for a in fake.levels[f"{L_SPIKE}{tag}"]}
        assert copies["Zone_x"] is not zone and copies["Zone_x"].get_editor_property("auto_managed") is False
    assert zone.get_editor_property("auto_managed") is True and fake.current_level == DEFAULT_LEVEL


@pytest.mark.parametrize("renames", [True, False])
def test_save_layer_levels_never_modifies_the_base(fake, unreal, monkeypatch, renames):
    """Every actor edit (layers, AutoManaged) happens while L_Spike_<tag> is the open world and on its own
    actors; the base level's actors keep their state and the base is never saved."""
    fake.save_map_renames = renames
    fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    fake.add_actor(unreal.Actor, "Spike_b_lcc")
    fake.add_actor(unreal.Actor, "Spike_c_cesium")
    base_actors = list(fake.levels[DEFAULT_LEVEL])

    def snapshot():
        return [(a.label, a.hidden_in_game, a.hidden_in_editor, dict(a.props)) for a in base_actors]

    before, touched = snapshot(), []

    def spy(original):
        def call(self, *args):
            touched.append((fake.current_level, any(self is a for a in base_actors)))
            return original(self, *args)

        return call

    for cls, name in (
        (fake_unreal.FakeActor, "set_editor_property"),
        (fake_unreal.FakeActor, "set_actor_hidden_in_game"),
        (fake_unreal.FakeActor, "set_is_temporarily_hidden_in_editor"),
        (fake_unreal.FakeZoneActor, "set_visual_visible"),
    ):
        monkeypatch.setattr(cls, name, spy(getattr(cls, name)))
    assert sr.save_layer_levels() == [f"{L_SPIKE}b", f"{L_SPIKE}c", f"{L_SPIKE}ac"]
    assert touched and not any(on_base for _, on_base in touched)
    assert {level for level, _ in touched} == {f"{L_SPIKE}b", f"{L_SPIKE}c", f"{L_SPIKE}ac"}
    assert snapshot() == before and fake.levels[DEFAULT_LEVEL] == base_actors
    assert DEFAULT_LEVEL not in fake.saved_levels and fake.current_level == DEFAULT_LEVEL


def test_save_layer_levels_save_map_fails(fake, unreal, monkeypatch):
    zone = fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    monkeypatch.setattr(
        unreal.EditorLoadingAndSavingUtils, "save_map", staticmethod(lambda world, path: False)
    )
    with pytest.raises(RuntimeError) as err:
        sr.save_layer_levels()
    assert str(err.value) == (
        f"could not save {DEFAULT_LEVEL} as {L_SPIKE}b (runbook #18: File > Save Current Level As, then"
        " apply_layers('b'))"
    )
    assert fake.calls_of("set_visual_visible") == [] and fake.calls_of("save_current_level") == []
    assert fake.calls[-1] == ("load_level", DEFAULT_LEVEL) and fake.current_level == DEFAULT_LEVEL
    assert zone.get_editor_property("auto_managed") is True and f"{L_SPIKE}b" not in fake.registry


@pytest.mark.parametrize(
    "opened, message",
    [
        (False, f"could not open {L_SPIKE}b after saving it (runbook #18)"),
        (True, f"{DEFAULT_LEVEL} is open instead of {L_SPIKE}b; layers not applied (runbook #18)"),
    ],
)
def test_save_layer_levels_copy_not_open(fake, unreal, monkeypatch, opened, message):
    """No rename and the copy does not become the open world: stop before touching the base's actors."""
    fake.save_map_renames = False
    fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    load_level = fake.level_editor.load_level

    def load(path):
        if str(path).startswith(L_SPIKE):
            fake.calls.append(("load_level", str(path)))
            return opened  # True: reported as opened, but the base is still the editor world
        return load_level(path)

    monkeypatch.setattr(fake.level_editor, "load_level", load)
    with pytest.raises(RuntimeError) as err:
        sr.save_layer_levels(tags=("b",))
    assert str(err.value) == message
    assert fake.calls_of("set_visual_visible") == [] and fake.calls_of("save_current_level") == []
    assert fake.calls[-1] == ("load_level", DEFAULT_LEVEL)


L_OTHER = "/Game/Golmok/Maps/L_Other"
DIRTY_BASE = (
    f"{DEFAULT_LEVEL} has unsaved changes; save or discard them, then rerun save_layer_levels (runbook #18)"
)


@pytest.mark.parametrize("other_open", [False, True])
@pytest.mark.parametrize(
    "dirty",
    [
        {DEFAULT_LEVEL},
        {"/Game/__ExternalActors__/Golmok/Maps/L_ZoneTest/A/B/XYZ"},
        {"/Game/__ExternalObjects__/Golmok/Maps/L_ZoneTest/C/D"},
        {DEFAULT_LEVEL, L_OTHER},
    ],
)
def test_save_layer_levels_stops_on_a_dirty_base(fake, unreal, dirty, other_open):
    """Unsaved changes of the base (or of its one-file-per-actor packages) stop the run before anything is
    reopened, copied or saved: they may be layer flags capture_all left on it (J26), and nothing here writes
    the user's map (runbook #18). This wins over the open-map warning when another map is open."""
    zone = fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    if other_open:
        fake.level_editor.new_level(L_OTHER)
    fake.calls.clear()
    fake.dirty_maps = set(dirty)
    with pytest.raises(RuntimeError) as err:
        sr.save_layer_levels(tags=("b",), base_level=DEFAULT_LEVEL)
    assert str(err.value) == DIRTY_BASE and "runbook #18" in str(err.value)
    assert fake.calls == []  # no save_map to the base, no delete_asset, no load_level
    assert fake.saved_levels == [] and fake.dirty_maps == set(dirty) and fake.logged("warning") == []
    assert zone.get_editor_property("auto_managed") is True and f"{L_SPIKE}b" not in fake.registry


def test_save_layer_levels_ignores_other_dirty_maps(fake, unreal):
    """Dirty maps whose names merely start with the base's name (L_ZoneTest06, its external actors) are not
    the base: no error, no warning, and the base is not saved."""
    fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    fake.dirty_maps = {
        "/Game/Golmok/Maps/L_ZoneTest06",
        "/Game/__ExternalActors__/Golmok/Maps/L_ZoneTest06/A/B",
        "/Game/__ExternalObjects__/Golmok/Maps/L_ZoneTestX/C",
    }
    assert sr.save_layer_levels(tags=("b",)) == [f"{L_SPIKE}b"]
    assert fake.logged("warning") == [] and DEFAULT_LEVEL not in fake.saved_levels
    assert fake.calls_of("save_map") == [("save_map", DEFAULT_LEVEL, f"{L_SPIKE}b")]


@pytest.mark.parametrize("other_dirty", [False, True])
def test_save_layer_levels_from_another_open_map(fake, unreal, other_dirty):
    """base_level names a map that is not the open one (W1): the open map is never saved into the base; one
    warning says load_level(base) discards the open map's unsaved changes, then the run proceeds from the
    base on disk."""
    fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    fake.level_editor.new_level(L_OTHER)
    fake.add_actor(unreal.Actor, "Spike_b_other")
    fake.dirty_maps = {L_OTHER} if other_dirty else set()
    fake.calls.clear()
    assert sr.save_layer_levels(tags=("b",), base_level=DEFAULT_LEVEL) == [f"{L_SPIKE}b"]
    assert ("save_map", L_OTHER, DEFAULT_LEVEL) not in fake.calls
    assert [c for c in fake.calls if c[0] in LAYER_LEVEL_KINDS] == [
        ("load_level", DEFAULT_LEVEL),
        ("save_map", DEFAULT_LEVEL, f"{L_SPIKE}b"),
        ("save_current_level",),
        ("load_level", DEFAULT_LEVEL),
    ]
    assert DEFAULT_LEVEL not in fake.saved_levels and L_OTHER not in fake.saved_levels
    assert fake.logged("warning") == [
        f"spike_runner: WARNING open map {L_OTHER} is not {DEFAULT_LEVEL}; its unsaved changes will be"
        f" discarded by load_level({DEFAULT_LEVEL}) (runbook #18)"
    ]
    labels = {a.label for a in fake.levels[f"{L_SPIKE}b"]}
    assert "Zone_x" in labels and "Spike_b_other" not in labels  # the base's actors, not L_Other's
    assert fake.current_level == DEFAULT_LEVEL


@pytest.mark.parametrize(
    "form", [f"{DEFAULT_LEVEL}.L_ZoneTest", "\\Game\\Golmok\\Maps\\L_ZoneTest.L_ZoneTest"]
)
def test_save_layer_levels_normalises_base_level(fake, unreal, form):
    """base_level as an object path (or with backslashes) is the package sz._current_level_path() returns
    (W3): no open-map warning, the same calls as the default, and the dirty check still finds the base's
    external actor packages."""
    fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    assert sr.save_layer_levels(tags=("b",), base_level=form) == [f"{L_SPIKE}b"]
    assert [c for c in fake.calls if c[0] in LAYER_LEVEL_KINDS] == [
        ("load_level", DEFAULT_LEVEL),
        ("save_map", DEFAULT_LEVEL, f"{L_SPIKE}b"),
        ("save_current_level",),
        ("load_level", DEFAULT_LEVEL),
    ]
    assert fake.logged("warning") == []
    fake.calls.clear()
    fake.dirty_maps = {"/Game/__ExternalActors__/Golmok/Maps/L_ZoneTest/A/B/XYZ"}
    with pytest.raises(RuntimeError) as err:
        sr.save_layer_levels(tags=("b",), base_level=form)
    assert str(err.value) == DIRTY_BASE and fake.calls == []


def test_save_layer_levels_checks_before_touching_the_editor(fake, unreal, monkeypatch):
    """Unknown tags and a layer level as the base stop the run before any editor call (W10); no tags, no
    editor call at all."""
    fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    get_editor_subsystem = unreal.get_editor_subsystem

    def no_editor(*args):
        raise AssertionError(f"editor call {args}")

    monkeypatch.setattr(unreal, "get_editor_subsystem", no_editor)
    with pytest.raises(ValueError, match="unknown spike tag 'x'"):
        sr.save_layer_levels(tags=("b", "x"))
    assert sr.save_layer_levels(tags=()) == []
    layer = (
        f"{L_SPIKE}b is a layer level (it would be deleted and overwritten); open the base map or pass"
        " base_level=, then rerun save_layer_levels (runbook #18)"
    )
    for form in (f"{L_SPIKE}b", f"{L_SPIKE}b.L_Spike_b"):
        with pytest.raises(RuntimeError) as err:
            sr.save_layer_levels(tags=("b",), base_level=form)
        assert str(err.value) == layer
    assert fake.calls == [] and fake.logs == [] and f"{L_SPIKE}b" not in fake.registry
    # the open map is a layer level (a stopped run left it open): the same stop, it is neither deleted nor
    # reloaded
    monkeypatch.setattr(unreal, "get_editor_subsystem", get_editor_subsystem)
    fake.level_editor.new_level(f"{L_SPIKE}b")
    fake.calls.clear()
    with pytest.raises(RuntimeError) as err:
        sr.save_layer_levels()
    assert str(err.value) == layer and fake.calls == [] and f"{L_SPIKE}b" in fake.registry


def test_save_layer_levels_without_dirty_map_api(fake, unreal, monkeypatch):
    """An editor without get_dirty_map_packages: one warning, then every tag starts from the saved base
    (which is never written)."""
    fake.dirty_maps = {DEFAULT_LEVEL}
    monkeypatch.delattr(unreal.EditorLoadingAndSavingUtils, "get_dirty_map_packages")
    assert sr.save_layer_levels(tags=("b",)) == [f"{L_SPIKE}b"]
    assert fake.logged("warning") == [
        f"spike_runner: WARNING cannot check {DEFAULT_LEVEL} for unsaved changes (runbook #18); using its"
        " saved state"
    ]
    assert fake.calls_of("save_map") == [("save_map", DEFAULT_LEVEL, f"{L_SPIKE}b")]
    assert DEFAULT_LEVEL not in fake.saved_levels


# ---- PIE capture -------------------------------------------------------------------------------------------


def test_pie_capture_sequence_and_files(fake, unreal):
    fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    data = _save_viewpoints(fake, ["far_01", "mid_01"])
    presets, names = ("clear_noon", "golden_evening"), ("far_01", "mid_01")
    cap = sr.capture_all(tags=("a", "b"), presets=presets, names=names)
    assert isinstance(cap, sr._PieCapture) and len(fake.callbacks) == 1 and not cap.done
    seconds = _run(fake, cap)
    assert cap.done and fake.callbacks == {} and 30.0 < seconds < 60.0  # waits are seconds, not ticks
    n_calls = len(fake.calls)
    fake_unreal.tick(fake, 50)
    assert len(fake.calls) == n_calls  # a finished machine ignores further ticks
    # no play-settings write: editor_request_begin_play() plays in the level viewport whatever they say (F1)
    assert _play_calls(fake) == _pie_tag_calls(fake, "a", presets, names) + _pie_tag_calls(
        fake, "b", presets, names
    )
    # dwell paths: one per viewpoint, GolmokStatsMath layout, accepted by the (fake) C++ parser
    folder = Path(fake.saved_dir) / "Golmok" / "Paths"
    assert sorted(p.name for p in folder.iterdir()) == ["vp_far_01.json", "vp_mid_01.json"]
    for name in names:
        vp = data[name]
        text = (folder / f"vp_{name}.json").read_text("utf-8")
        assert text == pure.dwell_path_json(
            f"vp_{name}", LEVEL_NAME, vp["location"], vp["rotation"], created=cap.created
        )
        assert json.loads(text)["samples"][-1]["t"] == 600.0
    assert fake.logged("error") == [] and fake.playing is None
    # screenshots: 8 PNGs at the explicit 2560x1440 (not the 1014x550 level viewport x 2), in job order; the
    # engine's <name>00000.png counter file is renamed to <name>.png
    shots = [_shot(fake, t, p, n) for t, p, n in pure.capture_jobs(("a", "b"), presets, names)]
    assert cap.saved == shots and cap.missing == []
    for path in shots:
        assert pure.png_size(Path(path).read_bytes()[:24]) == (2560, 1440)
        assert not Path(pure.screenshot_fallback_path(path)).exists()
    captured = [t for k, t in fake.logs if t.startswith("spike_runner: captured ")]
    assert captured == [f"spike_runner: captured {path} (2560x1440)" for path in shots]
    pie = [t for k, t in fake.logs if t.startswith("spike_runner: PIE ")]
    assert pie == [
        "spike_runner: PIE begin tag=a",
        "spike_runner: PIE end tag=a",
        "spike_runner: PIE begin tag=b",
        "spike_runner: PIE end tag=b",
    ]
    root = os.path.join(os.path.normpath(fake.saved_dir), "Screenshots", "Golmok")
    assert fake.logs[-1] == ("log", f"spike_runner: done capture: 8 saved, 0 missing -> {root}")
    assert [t for k, t in fake.logs if t.startswith("spike_runner: layers")] == [
        "spike_runner: layers tag=a zone_visual=True Spike_b=False Spike_c=False (actors 1, editor)",
        "spike_runner: layers tag=a zone_visual=True Spike_b=False Spike_c=False (actors 1, pie)",
        "spike_runner: layers tag=b zone_visual=False Spike_b=True Spike_c=False (actors 1, editor)",
        "spike_runner: layers tag=b zone_visual=False Spike_b=True Spike_c=False (actors 1, pie)",
    ]
    assert not fake.logged("warning")


def test_pie_capture_removes_stale_counter_file(fake, unreal):
    """A <name>00000.png left by an aborted run is deleted before the HighResShot, so the engine writes
    00000 again (not 00001, which WAIT_FILE would never see)."""
    _save_viewpoints(fake, ["far_01", "mid_01"])
    presets, names = ("clear_noon", "golden_evening"), ("far_01", "mid_01")
    shots = [_shot(fake, t, p, n) for t, p, n in pure.capture_jobs(("a", "b"), presets, names)]
    for path in shots:
        stale = Path(pure.screenshot_fallback_path(path))
        stale.parent.mkdir(parents=True, exist_ok=True)
        stale.write_bytes(fake_unreal.png_bytes(4, 4))
    cap = sr.capture_all(tags=("a", "b"), presets=presets, names=names)
    fake_unreal.tick(fake, 5000)
    assert cap.done and cap.saved == shots and cap.missing == []
    for path in shots:
        assert pure.png_size(Path(path).read_bytes()[:24]) == (2560, 1440)
        assert not Path(pure.screenshot_fallback_path(path)).exists()
        assert not Path(f"{path[:-4]}00001.png").exists()
    assert not fake.logged("warning") and fake.logs[-1][1].startswith("spike_runner: done capture: 8 saved")


def test_pie_capture_warns_on_wrong_size(fake, unreal, monkeypatch):
    """The engine writes another size (e.g. SetResolution refused): kept, but flagged with a warning."""
    _save_viewpoints(fake, ["far_01"])
    real = unreal.SystemLibrary.execute_console_command

    def smaller(world_context_object, command, specific_player=None):
        return real(world_context_object, command.replace("2560x1440", "1280x720"), specific_player)

    monkeypatch.setattr(unreal.SystemLibrary, "execute_console_command", smaller)
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",))
    _run(fake, cap)
    shot = _shot(fake, "a", "clear_noon", "far_01")
    assert cap.saved == [shot] and cap.missing == []
    assert f"spike_runner: captured {shot} (1280x720)" in fake.logged("log")
    assert fake.logged("warning") == [
        f"spike_runner: WARNING {shot}: 1280x720, expected 2560x1440 (runbook #35)"
    ]


def test_pie_capture_missing_file_continues(monkeypatch, tmp_path):
    fake = fake_unreal.install(monkeypatch, tmp_path, screenshot_delay_s=10_000)
    fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    _save_viewpoints(fake, ["far_01", "mid_01"])
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01", "mid_01"))
    seconds = _run(fake, cap)
    shots = [_shot(fake, "a", "clear_noon", n) for n in ("far_01", "mid_01")]
    root = os.path.join(os.path.normpath(fake.saved_dir), "Screenshots", "Golmok")
    assert cap.done and cap.saved == [] and cap.missing == shots
    assert fake.logged("warning") == [
        f"spike_runner: missing {shots[0]} (timeout)",
        f"spike_runner: missing {shots[1]} (timeout)",
        f"spike_runner: done capture: 0 saved, 2 missing -> {root}",
    ]
    assert _play_calls(fake) == _pie_tag_calls(fake, "a", ("clear_noon",), ("far_01", "mid_01"))
    assert 60.0 < seconds < 90.0  # two FILE_TIMEOUT_S waits, then the run ended by itself


def test_pie_capture_exception_finishes_cleanly(fake, unreal, monkeypatch):
    _save_viewpoints(fake, ["far_01"])

    def boom(world_context_object, command, specific_player=None):
        raise RuntimeError("no console")

    monkeypatch.setattr(unreal.SystemLibrary, "execute_console_command", boom)
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",))
    fake_unreal.tick(fake, 100)
    assert cap.done and fake.callbacks == {} and not fake.pie
    assert fake.calls_of("begin_play") == [("begin_play",)] and fake.calls_of("end_play") == [("end_play",)]
    assert fake.logged("warning") == ["spike_runner: WARNING capture stopped in state HUD_OFF: no console"]
    assert fake.logs[-1] == ("log", "spike_runner: PIE end tag=a")
    fake_unreal.tick(fake, 10)  # finished machines ignore further ticks
    assert fake.calls_of("end_play") == [("end_play",)]


def test_pie_start_timeout(monkeypatch, tmp_path):
    fake = fake_unreal.install(monkeypatch, tmp_path, begin_play_starts_pie=False)
    _save_viewpoints(fake, ["far_01"])
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",))
    fake_unreal.tick(fake, 590)
    assert not cap.done and cap.state == "WAIT_PIE"
    fake_unreal.tick(fake, 20)
    assert cap.done and fake.callbacks == {}
    assert fake.logged("warning") == ["spike_runner: WARNING PIE did not start within 60 s (runbook #16)"]
    assert fake.calls_of("end_play") == [] and fake.calls_of("console") == []


def test_pie_world_fallback(fake, unreal, monkeypatch):
    monkeypatch.setattr(fake.editor_subsystem, "get_game_world", lambda: None)
    fake.level_editor.editor_request_begin_play()
    assert sr._pie_world() is None  # no EditorLevelLibrary by default
    monkeypatch.setattr(
        unreal,
        "EditorLevelLibrary",
        SimpleNamespace(get_pie_worlds=lambda b: [fake.pie_world]),
        raising=False,
    )
    assert sr._pie_world() is fake.pie_world
    assert fake.logged("warning") == [
        "spike_runner: WARNING UnrealEditorSubsystem.get_game_world() is None; using"
        " EditorLevelLibrary.get_pie_worlds (deprecated, runbook #15)"
    ]
    fake.level_editor.editor_request_end_play()
    _save_viewpoints(fake, ["far_01"])
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",))
    fake_unreal.tick(fake, 500)
    assert cap.done and cap.saved == [_shot(fake, "a", "clear_noon", "far_01")]


def test_pie_already_running_is_ended_first(monkeypatch, tmp_path):
    fake = fake_unreal.install(monkeypatch, tmp_path, pie=True)
    _save_viewpoints(fake, ["far_01"])
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",))
    assert fake.calls_of("end_play") == [("end_play",)] and cap.state == "WAIT_END"
    assert fake.logged("warning") == [
        "spike_runner: WARNING PIE is already running; ending it before the first tag"
    ]
    fake_unreal.tick(fake, 500)
    assert cap.done and cap.saved == [_shot(fake, "a", "clear_noon", "far_01")]
    assert fake.calls_of("begin_play") == [("begin_play",)] and len(fake.calls_of("end_play")) == 2


# ---- unattended exit: quit_editor (V-03 finding #3) --------------------------------------------------------


def _quit_line(what):
    return f"spike_runner: {what} finished; quitting the editor (quit_editor=True)"


def test_capture_quit_editor_after_done(fake, unreal):
    _save_viewpoints(fake, ["far_01"])
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",), quit_editor=True)
    _run(fake, cap)
    fake_unreal.tick(fake, 5)  # the quit runs on a later tick, once PIE has really ended
    assert fake.calls[-2:] == [("end_play",), ("quit_editor",)] and fake.calls_of("quit_editor") == [
        ("quit_editor",)
    ]
    texts = fake.logged()
    done = texts.index(f"spike_runner: done capture: 1 saved, 0 missing -> {cap.root}")
    assert texts.index(_quit_line("capture")) > done and fake.callbacks == {}
    fake_unreal.tick(fake, 50)
    assert fake.calls_of("quit_editor") == [("quit_editor",)]  # once


def test_quit_waits_for_pie_to_end(fake, unreal, monkeypatch):
    """end_play is asynchronous: the quit waits until PIE is gone (or QUIT_WAIT_S), never in _finish."""
    _save_viewpoints(fake, ["far_01"])
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",), quit_editor=True)
    fake_unreal.tick(fake, 45)  # in PIE, after the warm-up
    assert fake.pie and not cap.done
    monkeypatch.setattr(
        fake.level_editor, "editor_request_end_play", lambda: fake.calls.append(("end_play",))
    )
    cap._finish("stopped by hand", warn=True)  # PIE keeps running (a stuck end_play)
    assert cap.done and fake.calls_of("quit_editor") == [] and len(fake.callbacks) == 1
    fake_unreal.tick(fake, 10)
    assert fake.calls_of("quit_editor") == []
    fake_unreal.tick(fake, int(sr.QUIT_WAIT_S / 0.1) + 5)
    assert fake.calls_of("quit_editor") == [("quit_editor",)] and fake.callbacks == {}


def test_no_quit_by_default(fake, unreal):
    _save_viewpoints(fake, ["far_01"])
    _write_walk(fake, "walk_01", length_s=5.0)
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",))
    _run(fake, cap)
    perf = sr.perf_all(paths=("walk_01",), tags=("a",))
    _run(fake, perf)
    fake_unreal.tick(fake, 100)
    assert fake.calls_of("quit_editor") == [] and fake.callbacks == {}
    assert not any("quitting the editor" in t for t in fake.logged())


def test_quit_after_pie_start_timeout(monkeypatch, tmp_path):
    fake = fake_unreal.install(monkeypatch, tmp_path, begin_play_starts_pie=False)
    _save_viewpoints(fake, ["far_01"])
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",), quit_editor=True)
    fake_unreal.tick(fake, 620)
    assert cap.done and fake.calls_of("quit_editor") == [("quit_editor",)] and fake.callbacks == {}
    assert fake.logged("warning") == ["spike_runner: WARNING PIE did not start within 60 s (runbook #16)"]
    assert fake.logs[-1] == ("log", _quit_line("capture"))


def test_perf_quit_editor(fake, unreal):
    _write_walk(fake, "walk_01", length_s=5.0)
    perf = sr.perf_all(paths=("walk_01",), tags=("a",), quit_editor=True)
    _run(fake, perf)
    fake_unreal.tick(fake, 5)
    assert fake.calls[-2:] == [("end_play",), ("quit_editor",)]
    assert fake.logs[-1] == ("log", _quit_line("perf (PIE, reference only)"))


def test_quit_editor_fallbacks(fake, unreal, monkeypatch):
    _save_viewpoints(fake, ["far_01"])
    monkeypatch.delattr(unreal.SystemLibrary, "quit_editor")
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",), quit_editor=True)
    _run(fake, cap)
    fake_unreal.tick(fake, 5)
    assert fake.calls[-2:] == [("end_play",), ("console", "QUIT_EDITOR")]  # console fallback (pc-setup.md)
    assert fake.logged("warning")[-1] == (
        "spike_runner: WARNING unreal.SystemLibrary.quit_editor unavailable;"
        " sending QUIT_EDITOR (runbook #34)"
    )
    # neither: a warning, no exception, the machine is gone
    monkeypatch.delattr(unreal.SystemLibrary, "execute_console_command")
    fake.calls.clear()
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",), names=("far_01",), quit_editor=True)
    fake_unreal.tick(fake, 100)
    assert cap.done and fake.callbacks == {} and fake.calls_of("quit_editor") == []
    assert fake.logged("warning")[-1].startswith(
        "spike_runner: WARNING could not quit the editor: close it by hand (runbook #34)"
    )


def test_quit_editor_needs_pie_mode(fake, unreal):
    _save_viewpoints(fake, ["far_01"])
    with pytest.raises(ValueError, match="quit_editor needs mode='pie'"):
        sr.capture_all(mode="editor", quit_editor=True)
    assert fake.calls == [] and fake.callbacks == {}


def test_quit_editor_on_setup_error(fake, unreal):
    """A validation error before the machine exists still ends an unattended editor (then re-raises)."""
    with pytest.raises(RuntimeError, match="no saved viewpoints"):
        sr.capture_all(quit_editor=True)
    assert fake.calls == [("quit_editor",)]
    assert fake.logged("warning")[-1].startswith("spike_runner: WARNING capture could not start")
    assert fake.logs[-1] == ("log", _quit_line("capture (setup failed)"))
    fake.calls.clear()
    with pytest.raises(RuntimeError, match="record it first"):
        sr.perf_all(paths=("walk_01",), quit_editor=True)
    assert fake.calls == [("quit_editor",)]
    with pytest.raises(RuntimeError):
        sr.perf_all(paths=("walk_01",))
    assert fake.calls == [("quit_editor",)]  # default: no quit


def test_capture_all_validates_and_resolves_names(fake, unreal):
    with pytest.raises(RuntimeError, match="no saved viewpoints"):
        sr.capture_all()
    _save_viewpoints(fake, ["far_01", "mid_01"])
    with pytest.raises(ValueError):
        sr.capture_all(tags=("d",))
    with pytest.raises(ValueError):
        sr.capture_all(presets=("clear noon",))
    with pytest.raises(ValueError):
        sr.capture_all(mode="game")
    with pytest.raises(RuntimeError):
        sr.capture_all(names=("near_03",))
    assert fake.calls == [] and fake.callbacks == {} and not fake.logged("warning")
    cap = sr.capture_all(tags=("a",), presets=("clear_noon",))  # names None: the saved subset, with a warning
    assert cap.jobs == [("a", "clear_noon", "far_01"), ("a", "clear_noon", "mid_01")]
    assert fake.logged("warning") == [
        "spike_runner: WARNING viewpoints: far_02, far_03, mid_02, mid_03, mid_04, near_01, near_02, near_03"
        " not saved (viewpoints.save); capturing ['far_01', 'mid_01']"
    ]
    cap._finish("")


# ---- attended editor path ----------------------------------------------------------------------------------


def test_editor_capture_chains_tags(fake, unreal, monkeypatch):
    _save_viewpoints(fake, pure.VIEWPOINT_NAMES)
    calls = []

    def fake_capture(tag, names=None, presets=None, game_view=True, on_done=None):
        calls.append((tag, tuple(names), tuple(presets)))
        on_done([f"{tag}.png"], [])
        return SimpleNamespace(tag=tag)

    monkeypatch.setattr(viewpoints, "capture", fake_capture)
    cap = sr.capture_all(mode="editor")
    assert [c[0] for c in calls] == ["a", "b", "c", "ac"]
    assert all(c[1:] == (pure.VIEWPOINT_NAMES, pure.DEFAULT_PRESETS) for c in calls)
    assert cap.done and cap.saved == ["a.png", "b.png", "c.png", "ac.png"] and cap.missing == []
    assert [c.tag for c in cap.captures] == ["a", "b", "c", "ac"]
    layers = [t for _, t in fake.logs if t.startswith("spike_runner: layers")]
    assert [line.split()[2] for line in layers] == ["tag=a", "tag=b", "tag=c", "tag=ac"]
    assert all(line.endswith("(actors 0, editor)") for line in layers)
    assert fake.logs[-1][1].startswith("spike_runner: done capture (editor): 4 saved, 0 missing -> ")
    assert fake.callbacks == {}


def test_viewpoints_on_done_is_optional(fake, unreal):
    _save_viewpoints(fake, ["far_01"])
    plain = viewpoints.capture("a", names=["far_01"], presets=[None])
    assert plain.on_done is None
    fake_unreal.tick(fake, 60)
    assert plain.saved == [_shot(fake, "a", None, "far_01")]
    seen = []
    chained = viewpoints.capture(
        "b", names=["far_01"], presets=[None], on_done=lambda s, m: seen.append((s, m))
    )
    fake_unreal.tick(fake, 60)
    assert seen == [([_shot(fake, "b", None, "far_01")], [])] and chained.on_done is not None
    assert fake.callbacks == {}


# ---- PIE perf, -game scripts -------------------------------------------------------------------------------


# WAIT_CSV looks at the CSV folders every CSV_POLL_S (review F3), i.e. every third 0.1 s test tick: a change
# is seen up to 0.2 s late and the settle time and the timeout are judged at looks only.
POLL_TICK_S = 0.3


def _csv(fake, n=1):
    return os.path.normpath(os.path.join(fake.saved_dir, "Profiling", "CSV", f"Profile({n}).csv"))


def _csv_line(path, label="a_clear_noon_walk_01"):
    return ("log", f'spike_runner: csv {path} -> golmok-perf "{path}" --label {label} --markdown')


def _until(fake, predicate, max_ticks=2000):
    """Tick (0.1 s) until predicate() holds; returns the fake clock the deciding tick's callbacks ran at (the
    state machine's _now then; files the fake writes in that tick carry the clock + 0.1)."""
    for _ in range(max_ticks):
        at = fake.clock
        fake_unreal.tick(fake, 1)
        if predicate():
            return at
    raise AssertionError(f"not reached after {max_ticks} ticks")


def _perf_in_wait_csv(fake, monkeypatch, length_s=5.0):
    """perf_all on walk_01 (tag a, clear_noon, no %LOCALAPPDATA% candidate) ticked up to WAIT_CSV."""
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    _write_walk(fake, "walk_01", length_s=length_s)
    perf = sr.perf_all(paths=("walk_01",), tags=("a",), presets=("clear_noon",))
    _until(fake, lambda: perf.state == "WAIT_CSV")
    return perf


def test_pie_perf_waits_for_csv(fake, unreal, monkeypatch):
    """V-04 T5 (runbook §11 handover 6): the engine creates Profile(<stamp>).csv right at CsvProfile Start;
    WAIT_CSV takes it only after the path's end (its Stop flush) and CSV_SETTLE_S without a change."""
    with pytest.raises(RuntimeError, match="record it first: golmok.path record walk_01"):
        sr.perf_all(paths=("walk_01",), tags=("a",))
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    _write_walk(fake, "walk_01", length_s=5.0)
    perf = sr.perf_all(paths=("walk_01",), tags=("a",), presets=("clear_noon",))
    assert isinstance(perf, sr._PiePerf) and perf.lengths == {"walk_01": 5.0}
    fake_unreal.tick(fake, 63)  # BEGIN_PIE, 3 s warm-up, hud, layers, tod (3 s): the path just started
    assert perf.state == "WAIT_CSV" and perf.saved == [] and not perf.done
    assert fake.calls_of("console") == [
        ("console", "golmok.hud 0"),
        ("console", "golmok.tod clear_noon"),
        ("console", "golmok.path play walk_01 --csv"),
    ]
    assert not fake.logged("warning")
    play_at, csv = perf.play_at, _csv(fake)
    fake_unreal.tick(fake, 10)  # csv_delay_s 0.5: the file exists and grows (T5 took it here, 2 frames)
    assert os.path.isfile(csv) and perf.state == "WAIT_CSV" and perf.saved == []
    stop = _until(fake, lambda: any(t.startswith("GolmokDebugSubsystem: csv:") for t in fake.logged()))
    assert stop == pytest.approx(play_at + 5.0 + 0.2, abs=0.11)  # path end + the fake's csv_stop_s
    assert perf.state == "WAIT_CSV" and perf.saved == []
    done = _until(fake, lambda: perf.saved)
    upper = play_at + 5.2 + sr.CSV_SETTLE_S + POLL_TICK_S + 0.15  # at most one poll late (review R29-3)
    assert play_at + 5.2 + sr.CSV_SETTLE_S - 1e-6 <= done <= upper
    assert perf.saved == [csv] and _csv_line(csv) in fake.logs
    fake_unreal.tick(fake, 400)
    assert perf.done and fake.calls_of("end_play") == [("end_play",)] and fake.callbacks == {}
    root = os.path.join(os.path.normpath(fake.saved_dir), "Profiling", "CSV")
    assert fake.logs[-1] == (
        "log",
        f"spike_runner: done perf (PIE, reference only): 1 saved, 0 missing -> {root}",
    )
    assert fake.calls_of("play_settings") == []  # no window setup for the reference measurement


def test_pie_perf_csv_timeout(monkeypatch, tmp_path):
    """No CSV at all: missing after path length + CSV_GRACE_S (unchanged)."""
    fake = fake_unreal.install(monkeypatch, tmp_path, csv_delay_s=10_000)
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    _write_walk(fake, "walk_01", length_s=5.0)
    perf = sr.perf_all(paths=("walk_01",), tags=("a",), presets=("clear_noon",))
    fake_unreal.tick(fake, 600)  # 3 + 3 + (5 + 60) s
    assert not perf.done
    fake_unreal.tick(fake, 200)
    assert perf.done and perf.saved == [] and perf.missing == ["a_clear_noon_walk_01"]
    pattern = os.path.normpath(os.path.join(fake.saved_dir, "Profiling", "CSV", "Profile*.csv"))
    assert fake.logged("warning") == [
        f"spike_runner: missing {pattern} (timeout, a_clear_noon_walk_01)",
        f"spike_runner: done perf (PIE, reference only): 0 saved, 1 missing -> {os.path.dirname(pattern)}",
    ]


def test_pie_perf_csv_still_written_at_timeout(monkeypatch, tmp_path):
    """A CSV whose mtime keeps changing is never taken: missing at the timeout, naming the file."""
    fake = fake_unreal.install(monkeypatch, tmp_path, csv_stop_s=10_000)  # the capture never stops
    perf = _perf_in_wait_csv(fake, monkeypatch)
    play_at, csv = perf.play_at, _csv(fake)
    done = _until(fake, lambda: perf.state != "WAIT_CSV")
    assert play_at + 5.0 + sr.CSV_GRACE_S - 1e-6 <= done <= play_at + 5.0 + sr.CSV_GRACE_S + POLL_TICK_S
    assert perf.saved == [] and perf.missing == ["a_clear_noon_walk_01"] and os.path.getsize(csv) > 60
    pattern = os.path.normpath(os.path.join(fake.saved_dir, "Profiling", "CSV", "Profile*.csv"))
    warning = fake.logged("warning")[0]
    assert warning.startswith(
        f"spike_runner: missing {pattern} (timeout, a_clear_noon_walk_01; {csv} not complete: last change "
    ) and warning.endswith(" s after play, path 5.0 s)")
    last = float(re.search(r"last change (\d+\.\d) s after play", warning).group(1))
    assert 5.0 + sr.CSV_GRACE_S - 1.0 - 0.15 <= last <= done - play_at + 0.05  # written every csv_flush_s
    assert not any(line[1].startswith("spike_runner: csv ") for line in fake.logs)


@pytest.mark.parametrize(("length_s", "expect_done"), [(5.0, 5.2 + 2.0), (0.0, 0.5 + 2.0)])
def test_pie_perf_quiet_capture(monkeypatch, tmp_path, length_s, expect_done):
    """csv_flush_s=0: the engine writes nothing between creating the file and the Stop flush (a write buffer
    that fills slower than CSV_SETTLE_S). A known path length waits for the flush after the path's end; length
    0 (unknown) has no path condition, as before - only the settle time."""
    fake = fake_unreal.install(monkeypatch, tmp_path, csv_flush_s=0)
    if not length_s:
        monkeypatch.setattr(sr, "_path_length_s", lambda path: 0.0)
    perf = _perf_in_wait_csv(fake, monkeypatch)
    assert perf.lengths == {"walk_01": length_s}
    play_at = perf.play_at
    done = _until(fake, lambda: perf.saved)
    assert play_at + expect_done - 1e-6 <= done <= play_at + expect_done + POLL_TICK_S + 0.15
    assert perf.saved == [_csv(fake)] and _csv_line(_csv(fake)) in fake.logs
    assert perf.csv_max_gap == 0.0  # the file's appearance is not a writer flush: one change, no gap


def _stop_logged(fake):
    return any(t.startswith("GolmokDebugSubsystem: csv:") for t in fake.logged())


@pytest.mark.parametrize(
    ("flush_s", "lag_s", "length_s", "settle_s"),
    [
        (1.0, 0.0, 5.0, 2.0),  # the fake's default writer: 1.5 x 1 s < CSV_SETTLE_S, timing as before
        (3.0, 8.0, 5.0, 4.5),  # PR #44 review F1: taken at play + 8.6 s with the fixed 2 s, stop at + 13.2 s
        (20.0, 0.0, 45.0, 10.0),  # 1.5 x 20 s = 30 s, capped at CSV_SETTLE_MAX_S
    ],
)
def test_pie_perf_adaptive_settle(monkeypatch, tmp_path, flush_s, lag_s, length_s, settle_s):
    """Follow-up #29 (review F1): a writer that flushes every flush_s while hitches make the playback outlast
    the path's JSON length by lag_s. WAIT_CSV waits 1.5 x the largest gap seen between two changes of the
    file (at least CSV_SETTLE_S, at most CSV_SETTLE_MAX_S), so the file is taken only after its Stop flush."""
    fake = fake_unreal.install(monkeypatch, tmp_path, csv_flush_s=flush_s, csv_lag_s=lag_s)
    perf = _perf_in_wait_csv(fake, monkeypatch, length_s=length_s)
    play_at, csv = perf.play_at, _csv(fake)
    stop_at = fake.csv_captures[0]["stop_at"]
    assert stop_at == pytest.approx(play_at + length_s + lag_s + 0.2)  # + the fake's csv_stop_s
    _until(fake, lambda: _stop_logged(fake))
    assert perf.state == "WAIT_CSV" and perf.saved == []  # never taken before the Stop flush
    size = os.path.getsize(csv)
    done = _until(fake, lambda: perf.saved)
    assert perf.saved == [csv] and _csv_line(csv) in fake.logs and os.path.getsize(csv) == size
    assert perf.csv_max_gap == pytest.approx(flush_s, abs=POLL_TICK_S)  # changes seen at looks
    settle = pure.csv_settle_s(perf.csv_max_gap, sr.CSV_SETTLE_S, sr.CSV_SETTLE_MAX_S)
    assert settle == pytest.approx(settle_s, abs=1.5 * POLL_TICK_S)
    assert sr.CSV_SETTLE_S <= settle <= sr.CSV_SETTLE_MAX_S
    assert stop_at - 1e-6 <= perf.csv_changed_at < stop_at + POLL_TICK_S  # the Stop flush, seen at a look
    assert perf.csv_changed_at + settle - 1e-6 <= done < perf.csv_changed_at + settle + POLL_TICK_S
    assert stop_at + settle_s - 1.5 * POLL_TICK_S <= done <= stop_at + settle_s + 2 * POLL_TICK_S


def test_pie_perf_fixed_settle_takes_a_lagging_csv_early(monkeypatch, tmp_path):
    """The review F1 reproduction with the settle held at CSV_SETTLE_S (the rule before follow-up #29): a 3 s
    writer whose playback outlasts the path by 8 s is taken while it is still being written."""
    monkeypatch.setattr(sr, "CSV_SETTLE_MAX_S", sr.CSV_SETTLE_S)
    fake = fake_unreal.install(monkeypatch, tmp_path, csv_flush_s=3.0, csv_lag_s=8.0)
    perf = _perf_in_wait_csv(fake, monkeypatch)
    play_at, stop_at = perf.play_at, fake.csv_captures[0]["stop_at"]
    done = _until(fake, lambda: perf.saved or _stop_logged(fake))
    assert perf.saved == [_csv(fake)] and not _stop_logged(fake)
    assert play_at + 8.5 - 1e-6 <= done <= play_at + 8.5 + 2 * POLL_TICK_S < stop_at  # write at 6.5 s + 2 s


def test_pie_perf_settle_cap_then_timeout(monkeypatch, tmp_path):
    """A writer that flushes every 9 s through the timeout: the settle is min(1.5 x 9 s, CSV_SETTLE_MAX_S) =
    10 s, which a file changing every 9 s never reaches, so the timeout (path length + CSV_GRACE_S) rules as
    before - missing, naming the file and its last change."""
    fake = fake_unreal.install(monkeypatch, tmp_path, csv_flush_s=9.0, csv_lag_s=100.0)
    perf = _perf_in_wait_csv(fake, monkeypatch, length_s=20.0)
    play_at, csv = perf.play_at, _csv(fake)
    done = _until(fake, lambda: perf.state != "WAIT_CSV")
    assert play_at + 20.0 + sr.CSV_GRACE_S - 1e-6 <= done <= play_at + 20.0 + sr.CSV_GRACE_S + POLL_TICK_S
    assert perf.saved == [] and perf.missing == ["a_clear_noon_walk_01"] and not _stop_logged(fake)
    assert perf.csv_max_gap == pytest.approx(9.0, abs=POLL_TICK_S)
    assert pure.csv_settle_s(perf.csv_max_gap, sr.CSV_SETTLE_S, sr.CSV_SETTLE_MAX_S) == sr.CSV_SETTLE_MAX_S
    warning = fake.logged("warning")[0]
    assert f"(timeout, a_clear_noon_walk_01; {csv} not complete: last change " in warning
    last = float(re.search(r"last change (\d+\.\d) s after play", warning).group(1))
    assert last == pytest.approx(0.5 + 8 * 9.0, abs=POLL_TICK_S)  # created at 0.5 s, a row every 9 s


def test_pie_perf_polls_every_csv_poll_s(fake, unreal, monkeypatch, tmp_path):
    """Review F3: WAIT_CSV lists (glob) and stats both CSV folders at most every CSV_POLL_S of the state
    machine clock; the ticks in between touch no file."""
    local = tmp_path / "LocalAppData"
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    _write_walk(fake, "walk_01", length_s=5.0)
    perf = sr.perf_all(paths=("walk_01",), tags=("a",), presets=("clear_noon",))
    assert len(perf.csv_dirs) == 2
    globs, stats = [], []
    real_glob, real_stat = sr.glob.glob, sr.os.stat

    def counting_glob(pattern, *args, **kwargs):
        if pattern.endswith("Profile*.csv"):
            globs.append((fake.clock, pattern))
        return real_glob(pattern, *args, **kwargs)

    def counting_stat(path, *args, **kwargs):
        if isinstance(path, str) and re.fullmatch(r"Profile.*\.csv", os.path.basename(path)):
            stats.append(fake.clock)
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(sr.glob, "glob", counting_glob)
    monkeypatch.setattr(sr.os, "stat", counting_stat)
    _until(fake, lambda: perf.state == "WAIT_CSV")
    play_at = perf.play_at
    ticks = 0
    while not perf.saved:
        fake_unreal.tick(fake, 1)
        ticks += 1
    looks = sorted({at for at, _ in globs})
    assert all(at >= play_at for at in looks)
    assert all(b - a >= sr.CSV_POLL_S for a, b in zip(looks, looks[1:], strict=False))
    assert len(globs) == 2 * len(looks)  # both candidate folders at every look
    assert stats and set(stats) <= set(looks)  # isfile / getmtime / stat of the newest file only at looks
    assert ticks > 2 * len(looks)  # every third 0.1 s tick
    assert len(looks) >= (fake.clock - play_at) / POLL_TICK_S - 2


def test_pie_perf_two_candidate_folders(fake, unreal, monkeypatch, tmp_path):
    """Profile*.csv in both Saved candidates: the newest (last written) file is the candidate and a switch of
    file restarts the settle time; an earlier file in the other folder does not take the result."""
    local = tmp_path / "LocalAppData"
    other_dir = local / "UnrealEngine" / "5.8" / "Saved" / "Profiling" / "CSV"
    other_dir.mkdir(parents=True)
    other_1 = os.path.normpath(str(other_dir / "Profile(other1).csv"))
    other_2 = os.path.normpath(str(other_dir / "Profile(other2).csv"))
    _write_walk(fake, "walk_01", length_s=5.0)
    monkeypatch.setenv("LOCALAPPDATA", str(local))
    perf = sr.perf_all(paths=("walk_01",), tags=("a",), presets=("clear_noon", "night"))
    # job 1: a file in the other folder written after PLAY, before the project file appears
    _until(fake, lambda: perf.state == "WAIT_CSV")
    play_at = perf.play_at
    Path(other_1).write_text("FrameTime\n", encoding="utf-8")
    stamp = time.time() - 0.5  # newer than PLAY - 1 s (not_before), older than the project file
    os.utime(other_1, (stamp, stamp))
    fake_unreal.tick(fake, 2)
    assert perf.csv_stamp[0] == other_1 and perf.saved == []
    done = _until(fake, lambda: len(perf.saved) == 1)
    assert perf.saved == [_csv(fake, 1)] and done >= play_at + 5.2 + sr.CSV_SETTLE_S - 1e-6
    # job 2: a file written in the other folder after the project file's Stop flush takes over
    _until(fake, lambda: perf.state == "WAIT_CSV" and fake.csv_count == 2)
    _until(fake, lambda: fake.logged()[-1].startswith("GolmokDebugSubsystem: csv:"))
    fake_unreal.tick(fake, 10)
    assert len(perf.saved) == 1  # the project file (stopped 1 s ago) has not settled yet
    gap_before = perf.csv_max_gap
    Path(other_2).write_text("FrameTime\n", encoding="utf-8")
    stamp = time.time() + 5.0  # the newest file
    os.utime(other_2, (stamp, stamp))
    written = fake.clock
    _until(fake, lambda: perf.csv_stamp is not None and perf.csv_stamp[0] == other_2)
    # a switch of file resets the same-file write clock but keeps the job's largest gap (PR #47 review R29-2)
    assert perf.csv_written_at is None and perf.csv_max_gap == gap_before
    done = _until(fake, lambda: len(perf.saved) == 2)
    assert perf.saved[1] == other_2 and done >= written + sr.CSV_SETTLE_S - 1e-6
    assert _csv_line(other_2, "a_night_walk_01") in fake.logs
    _run(fake, perf)
    assert perf.missing == []


def test_game_scripts_written(fake, unreal, monkeypatch):
    monkeypatch.setenv("LOCALAPPDATA", "C:/Users/me/AppData/Local")
    with pytest.raises(RuntimeError, match="record it first"):
        sr.game_scripts(paths=("walk_01",))
    walk = _write_walk(fake, "walk_01")
    script = sr.game_scripts(paths=("walk_01",), tags=("a", "b"), presets=("clear_noon",))
    saved = os.path.normpath(fake.saved_dir)
    assert script == os.path.join(saved, "Golmok", "spike", "run_game_perf.ps1")
    raw = Path(script).read_bytes()
    assert raw.startswith(b"\xef\xbb\xbf") and b"\r\n" in raw and raw.replace(b"\r\n", b"").count(b"\n") == 0
    exe = os.path.join(os.path.normpath(str(fake.root / "Engine")), "Binaries", "Win64", "UnrealEditor.exe")
    assert sr._editor_exe() == exe and sr._uproject() == os.path.normpath(str(fake.root / "Golmok.uproject"))
    runs = []
    for tag, level in (("a", DEFAULT_LEVEL), ("b", f"{L_SPIKE}b")):
        label = f"{tag}_clear_noon_walk_01"
        argv = pure.game_command_line(
            exe, sr._uproject(), level, walk="walk_01", preset="clear_noon",
            log_path=os.path.join(saved, "Golmok", "spike", f"game_{label}.log"),
        )  # fmt: skip
        runs.append({"label": label, "argv": argv})
    expected = pure.powershell_script(
        runs,
        [os.path.normpath(str(walk))],
        pure.saved_dir_candidates(saved, "C:/Users/me/AppData/Local"),
        os.path.join(saved, "Golmok", "spike", "csv"),
        900,
    )
    body = raw.decode("utf-8-sig").replace("\r\n", "\n")
    assert body == expected
    assert body.count("\nInvoke-GolmokRun ") == 2 and "-csvCaptureFrames" not in body
    assert "UnrealEngine\\5.8\\Saved\\Profiling\\CSV" in body and f"{L_SPIKE}b" in body
    # the path JSON already lives in the project Saved: only the %LOCALAPPDATA% candidate gets a copy
    # (V-04 T5: Copy-Item onto itself warned)
    lines = body.splitlines()
    local_paths = "C:\\Users\\me\\AppData\\Local\\UnrealEngine\\5.8\\Saved\\Golmok\\Paths"
    assert lines[2] == f"$pathDirs = @('{local_paths}')"
    source = os.path.normpath(str(walk)).replace("/", "\\")
    assert lines[4] == (
        "foreach ($d in $pathDirs) { New-Item -ItemType Directory -Force -Path $d | Out-Null; "
        f"Copy-Item -Force '{source}' $d }}"
    )
    assert "-ini:" not in body  # discover_from_index=None: DefaultGame.ini decides
    assert fake.logs[-1] == ("log", f"spike_runner: -game script -> {script} (2 runs)")
    # engine folder: Paths.engine_dir -> UE_ROOT -> error (runbook #27)
    monkeypatch.delattr(unreal.Paths, "engine_dir")
    monkeypatch.delenv("UE_ROOT", raising=False)
    with pytest.raises(RuntimeError, match="runbook #27"):
        sr.game_scripts(paths=("walk_01",), tags=("a",))
    monkeypatch.setenv("UE_ROOT", "D:/UE_5.8")
    assert sr._editor_exe() == os.path.join(
        os.path.normpath("D:/UE_5.8"), "Binaries", "Win64", "UnrealEditor.exe"
    )
    assert (
        fake.logs[-1][1]
        == "spike_runner: WARNING unreal.Paths.engine_dir unavailable; using $env:UE_ROOT (runbook #27)"
    )
    assert sr.game_scripts(paths=("walk_01",), tags=("a", "b", "c", "ac"), presets=("clear_noon", "night"))
    assert fake.logs[-1][1].endswith("(8 runs)")


def test_game_scripts_label_suffix(fake, unreal, monkeypatch):
    """A second resolution / DLSS run must not overwrite the first run's CSV and log (L4-03)."""
    monkeypatch.setenv("LOCALAPPDATA", "C:/Users/me/AppData/Local")
    _write_walk(fake, "walk_01")

    def body(**kw):
        path = sr.game_scripts(paths=("walk_01",), tags=("a",), **kw)
        return Path(path).read_text("utf-8-sig")

    text = body()  # 1080p default: unchanged names
    assert "game_a_clear_noon_walk_01.log" in text
    assert "a_clear_noon_walk_01.csv" in text and "_1080p" not in text
    text = body(res=(2560, 1440))
    assert "game_a_clear_noon_walk_01_1440p.log" in text
    assert "a_clear_noon_walk_01_1440p.csv" in text and "game_a_clear_noon_walk_01.log" not in text
    assert "--label a_clear_noon_walk_01_1440p" in text
    text = body(res=(2560, 1440), label_suffix="1440p_dlss")
    assert "a_clear_noon_walk_01_1440p_dlss.csv" in text
    assert "game_a_clear_noon_walk_01_1440p_dlss.log" in text
    text = body(label_suffix="dlss")
    assert "a_clear_noon_walk_01_dlss.csv" in text
    assert "a_clear_noon_walk_01.csv" in body(res=(2560, 1440), label_suffix="")  # explicit: no suffix
    with pytest.raises(ValueError):
        body(label_suffix="bad name")


def test_game_scripts_no_self_copy_and_index_isolation(fake, unreal, monkeypatch):
    """No %LOCALAPPDATA%: the only candidate already holds the path JSON, so the script has no copy block;
    discover_from_index=False puts the -ini: override into every run before -ExecCmds (runbook #39)."""
    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    _write_walk(fake, "walk_01")
    script = sr.game_scripts(paths=("walk_01",), tags=("a", "b"), discover_from_index=False)
    body = Path(script).read_text("utf-8-sig").replace("\r\n", "\n")
    lines = body.splitlines()
    assert lines[2] == "$pathDirs = @()" and lines[3].startswith("$csvDirs = @('")
    assert not any(line.startswith("foreach ") for line in lines) and "Copy-Item -Force" not in body
    assert lines[4].startswith("New-Item -ItemType Directory -Force -Path ")
    ini = "'-ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False'"
    assert pure.ps_quote(pure.discover_from_index_arg(False)) == ini  # no spaces: no inner double quotes
    exec_cmds = "'-ExecCmds=\"golmok.hud 0, golmok.tod clear_noon, golmok.path play walk_01 --csv\"'"
    runs = [line for line in lines if line.startswith("Invoke-GolmokRun ")]
    assert len(runs) == 2
    for run in runs:
        assert f"'-nosplash', {ini}, {exec_cmds}, '-abslog=" in run
        assert run.count("-ini:") == 1 and run.count("-ExecCmds") == 1
    assert fake.logs[-1] == ("log", f"spike_runner: -game script -> {script} (2 runs)")
    assert "-ini:" not in Path(sr.game_scripts(paths=("walk_01",), tags=("a",))).read_text("utf-8-sig")


def test_platform_is_sys_platform(monkeypatch):
    monkeypatch.undo()  # drop the autouse win32 pin
    assert sr._platform() == sys.platform


def test_game_scripts_written_on_mac(fake, unreal, monkeypatch, tmp_path):
    """WP-20 (D-022): on darwin game_scripts writes run_game_perf.sh (LF, no BOM, executable) from
    pure.shell_script, with the editor binary inside UnrealEditor.app and the $HOME candidate (kept although
    the 2026-11-28 and 2026-11-29 Mac runs wrote their CSV under the project, runbook mac-setup §8 #27)."""
    monkeypatch.setattr(sr, "_platform", lambda: "darwin")
    home = tmp_path / "home"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("LOCALAPPDATA", "C:/Users/me/AppData/Local")  # ignored off Windows
    walk = _write_walk(fake, "walk_01")
    script = sr.game_scripts(paths=("walk_01",), tags=("a", "b"), presets=("clear_noon",))
    saved = os.path.normpath(fake.saved_dir)
    spike = os.path.join(saved, "Golmok", "spike")
    assert script == os.path.join(spike, "run_game_perf.sh")
    assert not os.path.exists(os.path.join(spike, "run_game_perf.ps1"))
    raw = Path(script).read_bytes()
    assert raw.startswith(b"#!/bin/sh\n") and b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf")
    if sys.platform != "win32":
        assert os.stat(script).st_mode & 0o111 == 0o111
    engine = os.path.normpath(str(fake.root / "Engine"))
    exe = os.path.join(engine, "Binaries", "Mac", "UnrealEditor.app", "Contents", "MacOS", "UnrealEditor")
    assert sr._editor_exe() == exe
    candidates = pure.platform_saved_dir_candidates(saved, {"HOME": str(home)}, "darwin")
    assert (
        candidates[1] == f"{pure._posix(str(home))}/Library/Application Support/Epic/UnrealEngine/5.8/Saved"
    )
    runs = []
    for tag, level in (("a", DEFAULT_LEVEL), ("b", f"{L_SPIKE}b")):
        label = f"{tag}_clear_noon_walk_01"
        argv = pure.game_command_line(
            exe, sr._uproject(), level, walk="walk_01", preset="clear_noon",
            log_path=os.path.join(spike, f"game_{label}.log"),
        )  # fmt: skip
        runs.append({"label": label, "argv": argv})
    expected = pure.shell_script(
        runs, [os.path.normpath(str(walk))], candidates, os.path.join(spike, "csv"), 900
    )
    assert raw.decode("utf-8") == expected
    assert expected.count("\ngolmok_run ") == 2 and "Application Support" in expected
    assert fake.logs[-1] == ("log", f"spike_runner: -game script -> {script} (2 runs)")
    # the editor poller searches the same candidates
    perf = sr.perf_all(paths=("walk_01",), tags=("a",), presets=("clear_noon",))
    assert perf.csv_dirs == pure.csv_dirs(candidates)


# ---- contact sheet, report ---------------------------------------------------------------------------------


def test_contact_sheet_and_report_written(fake, unreal, tmp_path):
    root = Path(fake.saved_dir) / "Screenshots" / "Golmok"
    shot = root / "a" / "clear_noon" / "far_01.png"
    shot.parent.mkdir(parents=True)
    shot.write_bytes(fake_unreal.png_bytes(2560, 1440))
    path = sr.contact_sheet()
    # os.path.join of the UE-style "/" saved dir gives mixed separators on Windows: compare normalized.
    assert os.path.normpath(path) == os.path.normpath(root / "contact_sheet.html")
    assert fake.logs[-1] == (
        "log",
        f"spike_runner: contact sheet -> {path}",
    )
    html = Path(path).read_text("utf-8")
    assert html.count("<table>") == len(pure.DEFAULT_PRESETS) and html.count("<img ") == 1
    assert 'href="a/clear_noon/far_01.png"' in html and "\\" not in html
    assert (
        html.count('class="missing"')
        == len(pure.TAGS) * len(pure.DEFAULT_PRESETS) * len(pure.VIEWPOINT_NAMES) - 1
    )
    photos = tmp_path / "photos"
    photos.mkdir()
    (photos / "far_01.jpg").write_bytes(b"\xff\xd8")
    (root / "ref").mkdir()
    (root / "ref" / "mid_01.png").write_bytes(fake_unreal.png_bytes(4, 4))
    html = Path(sr.contact_sheet(tags=("a",), presets=("clear_noon",), photos_dir=str(photos))).read_text(
        "utf-8"
    )
    assert "<th>photo</th>" in html and f'href="{pure.file_uri(str(photos / "far_01.jpg"))}"' in html
    html = Path(
        sr.contact_sheet(tags=("a",), presets=("clear_noon",), photos_dir=str(root / "ref"))
    ).read_text("utf-8")
    assert 'href="ref/mid_01.png"' in html  # a photo under the screenshot root is linked relatively
    text = sr.report_template()
    report = Path(fake.saved_dir) / "Golmok" / "spike" / "report_template.md"
    assert report.read_text("utf-8") == text and fake.logs[-1] == ("log", text)
    assert "| 항목 | (a) 메시 Nanite+Lumen | (b) Cesium splat | (c) XGRIDS LCC | (a+c) 하이브리드 |" in text
    assert pure.PERF_HEADER in text and "### 컨택트 시트" in text and '"<csv>"' in text
    csv_dir = report.parent / "csv"
    csv_dir.mkdir()
    (csv_dir / "a_clear_noon_walk_01.csv").write_text("FrameTime\n", encoding="utf-8")
    text = sr.report_template(perf_markdown="")
    assert '"Saved/Golmok/spike/csv/a_clear_noon_walk_01.csv" --label a_clear_noon_walk_01' in text
    text = sr.report_template(
        perf_markdown="| a_clear_noon_walk_01 | 9000 | 150.0 | 90.0 | 6.6 | 12.0 | 3.0 | 4.0 | 5.5 |\n"
    )
    assert "| a_clear_noon_walk_01 | 9000 |" in text and "golmok-perf" not in text


# ---- runbook drift: pc-verify-wp06.md §8/§9 expected blocks ----------------------------------------------

RUNBOOK_WP06 = Path(__file__).resolve().parents[2] / "docs" / "runbooks" / "pc-verify-wp06.md"


def _runbook_block(marker):
    """The spike_runner lines of the first fenced block of pc-verify-wp06.md that contains `marker`."""
    blocks, current = [], None
    for line in RUNBOOK_WP06.read_text("utf-8").splitlines():
        if line.strip().startswith("```"):
            if current is None:
                current = []
            else:
                blocks.append(current)
                current = None
        elif current is not None:
            current.append(line.strip())
    block = next(b for b in blocks if any(marker in line for line in b))
    return [line for line in block if line.startswith("spike_runner:")]


def _spike_lines(fake):
    return [text for _, text in fake.logs if text.startswith("spike_runner:")]


def test_layer_level_log_block_matches_runbook(fake, unreal):
    fake.add_actor("GolmokZone", "Zone_z_synthetic_scan_001", zone_id="z_synthetic_scan_001")
    fake.add_actor(
        "GolmokZone", "Zone_z_synthetic_scan_001_room", zone_id="z_synthetic_scan_001_room"
    )  # after §4
    fake.logs.clear()
    sr.save_layer_levels()
    assert _spike_lines(fake) == _runbook_block("spike_runner: layer level /Game/Golmok/Maps/L_Spike_b saved")


def test_csv_wait_constants_match_runbook():
    """Runbook §9 states the WAIT_CSV settle range: CSV_SETTLE_S 2 s, up to CSV_SETTLE_MAX_S 10 s."""
    assert (sr.CSV_SETTLE_S, sr.CSV_SETTLE_MAX_S, sr.CSV_POLL_S) == (2.0, 10.0, 0.25)
    lines = [line for line in RUNBOOK_WP06.read_text("utf-8").splitlines() if "`CSV_SETTLE_S` 2 s" in line]
    assert len(lines) == 1 and "`CSV_SETTLE_MAX_S` 10 s" in lines[0]


def test_pie_perf_log_block_matches_runbook(fake, unreal):
    fake.add_actor("GolmokZone", "Zone_z_synthetic_scan_001", zone_id="z_synthetic_scan_001")
    fake.add_actor(
        "GolmokZone", "Zone_z_synthetic_scan_001_room", zone_id="z_synthetic_scan_001_room"
    )  # after §4
    _write_walk(fake, "walk_01", length_s=5.0)
    fake.logs.clear()
    perf = sr.perf_all(paths=("walk_01",), tags=("a",))
    _run(fake, perf)
    saved = os.path.normpath(fake.saved_dir)
    patterns = []
    for line in _runbook_block("spike_runner: done perf (PIE, reference only)"):
        line = line.replace("\\", os.sep).replace(os.path.join("<Project>", "Saved"), saved)
        patterns.append(re.escape(line).replace(re.escape("Profile(…)"), r"Profile\(\d+\)"))
    lines = _spike_lines(fake)
    assert len(lines) == len(patterns), "\n".join(lines)
    for line, pattern in zip(lines, patterns, strict=True):
        assert re.fullmatch(pattern, line), (line, pattern)

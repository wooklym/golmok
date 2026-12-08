"""tools/tests/fake_unreal.py checked against the generated synthetic zone (design §5-0).

Every test installs the fake into the shared stub `unreal` for its own duration and drives it the way the
editor modules do (AssetImportTask -> AssetToolsHelpers, execute_console_command, slate ticks); the last two
tests run the real synthetic_zone / basemap_import / materials / viewpoints code on it.
"""

from __future__ import annotations

import importlib
import json
import os
import shutil
import sys
import time
import types
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("scipy")
pytest.importorskip("fast_simplification")

import fake_unreal  # noqa: E402
from fake_unreal import DEFAULT_LEVEL, ZONE_ROOT_CM  # noqa: E402
from golmok import _pure as pure  # noqa: E402

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "make_synthetic_zone.py"
ZONE = "z_synthetic_scan_001"
FOLDER = f"/Game/Golmok/Zones/{ZONE}/v1"
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
MISSING = object()


@pytest.fixture(scope="module")
def zone(tmp_path_factory):
    """One generated synthetic zone (with the interior room) shared by the module."""
    sys.path.insert(0, str(SCRIPT.parent))
    try:
        msz = importlib.import_module("make_synthetic_zone")
    finally:
        sys.path.remove(str(SCRIPT.parent))
    out = tmp_path_factory.mktemp("fake unreal zone")
    assert msz.main(["--out", str(out), "--interior", "--quiet"]) == 0
    return SimpleNamespace(
        version=out / "zones" / ZONE / "v1",
        tex=out / "recon" / ZONE / "tex",
        room_tex=out / "recon" / f"{ZONE}_room" / "tex",
    )


@pytest.fixture
def fake(monkeypatch, tmp_path):
    return fake_unreal.install(monkeypatch, tmp_path)


@pytest.fixture
def unreal(fake):
    return fake.module


def _import(unreal, path, dest, name=None, factory=None, options=None, replace=True):
    """AssetImportTask the way zone_import._import_task builds it; returns imported_object_paths."""
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", str(path))
    task.set_editor_property("destination_path", dest)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", replace)
    task.set_editor_property("save", False)
    if name:
        task.set_editor_property("destination_name", name)
    if factory is not None:
        task.set_editor_property("factory", factory)
    if options is not None:
        task.set_editor_property("options", options)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return task.get_editor_property("imported_object_paths")


def _box(mesh):
    box = mesh.get_bounding_box()
    return (box.min.x, box.min.y, box.min.z), (box.max.x, box.max.y, box.max.z)


def test_install_sets_names_and_restores_them(tmp_path):
    module = sys.modules.setdefault("unreal", types.ModuleType("unreal"))
    watched = ("StaticMesh", "GolmokZone", "log", "EditorLevelLibrary", "get_editor_subsystem")
    before = {n: getattr(module, n, MISSING) for n in watched}
    with pytest.MonkeyPatch.context() as mp:
        fake = fake_unreal.install(mp, tmp_path)
        assert (
            module.StaticMesh is fake_unreal.FakeStaticMesh and module.GolmokZone is fake_unreal.FakeZoneActor
        )
        assert module.get_editor_subsystem(module.LevelEditorSubsystem) is fake.level_editor
        assert module.get_editor_subsystem(module.EditorActorSubsystem) is fake.actor_subsystem
        assert module.get_editor_subsystem(module.StaticMeshEditorSubsystem) is fake.static_mesh_editor
        with pytest.raises(RuntimeError):
            module.get_editor_subsystem(object)
        assert not hasattr(module, "EditorLevelLibrary") and not hasattr(module, "CesiumGeoreference")
        assert module.Paths.project_saved_dir() == tmp_path.as_posix() + "/Saved/"
        assert (
            Path(fake.saved_dir).is_dir()
            and Path(fake.content_dir).is_dir()
            and Path(fake.config_dir).is_dir()
        )
        assert module.SystemLibrary.get_engine_version() == "5.8.3-fake"
        module.log("a")
        module.log_warning("b")
        module.log_error("c")
        assert fake.logs == [("log", "a"), ("warning", "b"), ("error", "c")] and fake.logged("error") == ["c"]
        assert fake.current_level == DEFAULT_LEVEL and module.EditorAssetLibrary.does_asset_exist(
            DEFAULT_LEVEL
        )
        assert module.get_default_object(module.LevelEditorPlaySettings) is fake.play_settings
        with pytest.raises(TypeError):
            fake_unreal.install(mp, tmp_path, no_such_knob=1)
        mp.delattr(module.SystemLibrary, "get_engine_version")  # hasattr branches remove static methods
        assert not hasattr(module.SystemLibrary, "get_engine_version")
        assert module.EditorAssetLibrary.load_asset("/Game/Nope") is None  # other methods keep working
    assert {n: getattr(module, n, MISSING) for n in watched} == before


def test_obj_import_maps_bounds_and_slots(fake, unreal, zone):
    obj = zone.version / "visual" / "c_e000_n000.obj"
    ui = unreal.FbxImportUI()
    ui.set_editor_property("is_obj_import", True)
    ui.set_editor_property("import_materials", False)
    ui.get_editor_property("static_mesh_import_data").set_editor_property("build_nanite", True)
    paths = _import(unreal, obj, FOLDER, "SM_c_e000_n000", factory=unreal.FbxFactory(), options=ui)
    assert paths[0] == f"{FOLDER}/SM_c_e000_n000.SM_c_e000_n000"
    assert fake.calls == [("import", "c_e000_n000.obj", FOLDER, "SM_c_e000_n000", "fbx")]
    mesh = unreal.EditorAssetLibrary.load_asset(paths[0])
    assert isinstance(mesh, unreal.StaticMesh) and mesh is unreal.EditorAssetLibrary.load_asset(
        f"{FOLDER}/SM_c_e000_n000"
    )
    # bbox_enu [[0, 0, 0], [15, 15, 6]] (expected.json) read as Y-up: 100 * M_OBJ = (x, z, -y) cm
    expected = json.loads((zone.version / "expected.json").read_text("utf-8"))["chunks"]["c_e000_n000"]
    assert expected["bbox_enu"] == [[0.0, 0.0, 0.0], [15.0, 15.0, 6.0]]
    assert _box(mesh) == ((0.0, 0.0, -1500.0), (1500.0, 600.0, 0.0))
    slots = [
        str(sm.get_editor_property("material_slot_name"))
        for sm in mesh.get_editor_property("static_materials")
    ]
    assert slots == ["ground", "facade"]  # usemtl order of the chunk OBJ
    assert mesh.get_material_index("facade") == 1 and mesh.get_material_index("nope") == -1
    # importer by-products: one Material per usemtl next to the mesh, also in imported_object_paths
    assert sorted(paths[1:]) == [f"{FOLDER}/facade.facade", f"{FOLDER}/ground.ground"]
    assert isinstance(unreal.EditorAssetLibrary.load_asset(f"{FOLDER}/facade"), unreal.Material)
    assert mesh.get_material(0).path == f"{FOLDER}/ground"
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mi = tools.create_asset("MI_facade", f"{FOLDER}/Materials", unreal.MaterialInstanceConstant, None)
    mesh.set_material(1, mi)
    assert fake.calls[-1] == ("set_material", f"{FOLDER}/SM_c_e000_n000", 1, f"{FOLDER}/Materials/MI_facade")
    assert mesh.get_material(1) is mi
    with pytest.raises(IndexError):
        mesh.set_material(2, mi)
    # knobs: generic slot names, no by-products, another mapping, a bounds offset
    fake.slot_names_from_usemtl = False
    fake.importer_makes_materials = False
    fake.obj_mapping = (1.0, IDENTITY)
    fake.bounds_offset["c_e000_n000.obj"] = (50.0, 0.0, 0.0)
    paths = _import(unreal, obj, FOLDER, "SM_c_e000_n000", factory=unreal.FbxFactory(), options=ui)
    mesh = unreal.EditorAssetLibrary.load_asset(paths[0])
    assert len(paths) == 1 and mesh.slots == ["Material_0", "Material_1"]
    assert _box(mesh) == ((50.0, 0.0, 0.0), (65.0, 15.0, 6.0))


def test_glb_import_uses_gltf_axes_and_mesh_name(fake, unreal, zone):
    glb = zone.version / "collision" / "c_e000_n000.glb"
    paths = _import(unreal, glb, FOLDER)
    assert paths == [f"{FOLDER}/collision_c_e000_n000.collision_c_e000_n000"]  # the glTF mesh name
    assert fake.calls == [("import", "c_e000_n000.glb", FOLDER, None, None)]
    mesh = unreal.EditorAssetLibrary.load_asset(paths[0])
    # glTF (E, U, -N) of bbox_enu [[0, 0, 0], [15, 15, 6]] -> M_GLB (x, -z, y) -> (E, N, U) * 100
    assert _box(mesh) == ((0.0, 0.0, 0.0), (1500.0, 1500.0, 600.0))
    assert mesh.slots == ["collision_c_e000_n000_mat"] and mesh.get_material(0) is None
    paths = _import(unreal, glb, FOLDER, "SM_collision")
    assert paths == [f"{FOLDER}/SM_collision.SM_collision"]
    fake.glb_mapping = (1.0, IDENTITY)
    paths = _import(unreal, glb, FOLDER, "SM_raw")
    assert _box(unreal.EditorAssetLibrary.load_asset(paths[0])) == ((0.0, 0.0, -15.0), (15.0, 6.0, 0.0))


def test_nested_glb_engine_udim_and_force_delete_knobs(fake, unreal, zone, tmp_path):
    # nested_glb: V-03 Interchange layout <dest>/<source stem>/StaticMeshes/<name>, material instances beside
    fake.nested_glb = True
    paths = _import(unreal, zone.version / "collision" / "c_e000_n000.glb", FOLDER, "SM_col")
    assert paths == [f"{FOLDER}/c_e000_n000/StaticMeshes/SM_col.SM_col"]
    mi = f"{FOLDER}/c_e000_n000/Materials/collision_c_e000_n000_mat"
    assert isinstance(fake.registry[mi], unreal.MaterialInstanceConstant)  # not in imported_object_paths
    # engine_udim_regex: '<stem>[._]####' (>= 1001) is one UDIM block unless import_udi_ms is False
    fake.engine_udim_regex = True
    png = tmp_path / "wall_1002.png"
    png.write_bytes(fake_unreal.png_bytes(64, 32))
    tex = unreal.EditorAssetLibrary.load_asset(_import(unreal, png, f"{FOLDER}/Textures", "T_wall")[0])
    assert tex.size == (128, 32)  # block (1, 0) of a 2 x 1 canvas
    options = unreal.InterchangeGenericAssetsPipeline()
    options.material_pipeline.texture_pipeline.import_udi_ms = False
    tex = unreal.EditorAssetLibrary.load_asset(
        _import(unreal, png, f"{FOLDER}/Textures", "T_wall", options=options)[0]
    )
    assert tex.size == (64, 32)
    # make_udim over an existing texture keeps the object; delete_asset nulls what pointed at the asset
    tiles = [fake_unreal.FakeTexture2D(fake, f"{FOLDER}/t{i}") for i in (0, 1)]
    coords = [unreal.IntPoint(0, 0), unreal.IntPoint(1, 0)]
    packed = unreal.UDIMTextureFunctionLibrary.make_udim_virtual_texture_from_texture2_ds(
        tex.path, tiles, coords
    )
    assert packed is tex and tex.size == (512, 256) and tex.tiles == [1001, 1002]
    mic = fake_unreal.FakeMaterialInstanceConstant(fake, f"{FOLDER}/MI_wall")
    mic.texture_params["BaseColor"], mic.parent = tex, fake.registry[mi]
    fake.registry[mic.path] = mic
    unreal.EditorAssetLibrary.delete_asset(tex.path)
    unreal.EditorAssetLibrary.delete_directory(f"{FOLDER}/c_e000_n000")
    assert mic.texture_params["BaseColor"] is None and mic.parent is None


def test_png_import_udim_merge_and_single(fake, unreal, zone, tmp_path):
    textures = f"{FOLDER}/Textures"
    paths = _import(unreal, zone.tex / "facade.1001.png", textures, "T_facade")
    tex = unreal.EditorAssetLibrary.load_asset(paths[0])
    assert paths == [f"{textures}/T_facade.T_facade"] and isinstance(tex, unreal.Texture2D)
    assert (tex.blueprint_get_size_x(), tex.blueprint_get_size_y()) == (512, 512)  # 2 x 2 blocks of 256
    assert tex.tiles == [1001, 1002, 1011]
    assert (
        tex.get_editor_property("virtual_texture_streaming") is True
        and tex.get_editor_property("srgb") is True
    )
    ground = unreal.EditorAssetLibrary.load_asset(_import(unreal, zone.tex / "ground.png", textures)[0])
    assert ground.path == f"{textures}/ground" and ground.size == (256, 256) and ground.tiles == []
    room = unreal.EditorAssetLibrary.load_asset(_import(unreal, zone.room_tex / "room.1001.png", textures)[0])
    assert room.path == f"{textures}/room" and room.size == (256, 256) and room.tiles == []
    fake.udim_merge = False
    single = unreal.EditorAssetLibrary.load_asset(_import(unreal, zone.tex / "facade.1001.png", textures)[0])
    assert single.path == f"{textures}/facade_1001" and single.size == (256, 256)
    fake.texture_vt_default = False
    plain = unreal.EditorAssetLibrary.load_asset(
        _import(unreal, zone.tex / "ground.png", textures, "T_ground")[0]
    )
    assert plain.get_editor_property("virtual_texture_streaming") is False
    plain.set_editor_property("virtual_texture_streaming", True)
    assert plain.get_editor_property("virtual_texture_streaming") is True
    fake.vt_settable = False
    plain.set_editor_property("virtual_texture_streaming", False)
    assert plain.get_editor_property("virtual_texture_streaming") is True  # the editor refused
    # UDIM fallback: tiles imported one by one, packed with block coordinates
    coords = [unreal.IntPoint(*pure.udim_block_coords(t)) for t in (1001, 1002, 1011)]
    udim_named = [
        unreal.EditorAssetLibrary.load_asset(
            _import(unreal, zone.tex / f"facade.{t}.png", f"{textures}/_tiles")[0]
        )
        for t in (1001, 1002, 1011)
    ]
    assert [t.path for t in udim_named] == [f"{textures}/_tiles/facade_{n}" for n in (1001, 1002, 1011)]
    # the engine's check(GetNumBlocks() == 1): a tile named [._]#### (or a merged texture) is an appError
    with pytest.raises(RuntimeError, match=r"GetNumBlocks\(\) == 1 .*facade\.1001\.png"):
        unreal.UDIMTextureFunctionLibrary.make_udim_virtual_texture_from_texture2_ds(
            f"{textures}/T_packed", udim_named, coords, keep_existing_settings=False, check_out_and_save=True
        )
    merged = unreal.EditorAssetLibrary.load_asset(f"{textures}/T_facade")
    with pytest.raises(RuntimeError, match="GetNumBlocks"):
        unreal.UDIMTextureFunctionLibrary.make_udim_virtual_texture_from_texture2_ds(
            f"{textures}/T_packed", [merged], coords[:1]
        )
    assert f"{textures}/T_packed" not in fake.registry
    tiles = []
    for t, (u, v) in zip((1001, 1002, 1011), ((0, 0), (1, 0), (0, 1)), strict=True):
        copy = tmp_path / f"T_facade_u{u}v{v}.png"  # zone_import._pack_udim_tiles copies (V-04b F1)
        shutil.copyfile(zone.tex / f"facade.{t}.png", copy)
        tiles.append(unreal.EditorAssetLibrary.load_asset(_import(unreal, copy, f"{textures}/_tiles")[0]))
    packed = unreal.UDIMTextureFunctionLibrary.make_udim_virtual_texture_from_texture2_ds(
        f"{textures}/T_packed", tiles, coords, keep_existing_settings=False, check_out_and_save=True
    )
    assert packed is unreal.EditorAssetLibrary.load_asset(f"{textures}/T_packed")
    assert packed.size == (512, 512) and packed.tiles == [1001, 1002, 1011]
    assert packed.get_editor_property("virtual_texture_streaming") is True
    assert fake.calls[-1] == ("make_udim", f"{textures}/T_packed", [(0, 0), (1, 0), (0, 1)])


def test_texture_dimensions_tag_and_nullrhi_block_size(fake, unreal, zone):
    # V-04 probe (-nullrhi): blueprint_get_size_x/y = the first block, tag Dimensions = the canvas, keys are
    # unreal.Name (the fake's dict misses a str lookup, like a dict copy of the real unreal.Map); the packed
    # texture and a single texture carry it too (runbook #42)
    lib = unreal.EditorAssetLibrary
    textures = f"{FOLDER}/Textures"
    fake.nullrhi = True
    merged = lib.load_asset(_import(unreal, zone.tex / "facade.1001.png", textures, "T_facade")[0])
    ground = lib.load_asset(_import(unreal, zone.tex / "ground.png", textures, "T_ground")[0])
    assert (merged.blueprint_get_size_x(), merged.blueprint_get_size_y()) == (256, 256)
    assert (ground.blueprint_get_size_x(), ground.blueprint_get_size_y()) == (256, 256)

    def tags(path):
        got = lib.get_tag_values(path)
        assert all(not isinstance(k, str) for k in got) and "Dimensions" not in got
        return {str(k): v for k, v in got.items()}

    for path in (merged.path, merged.get_path_name()):  # package or object path
        assert tags(path) == {"HasAlphaChannel": "False", "Dimensions": "512x512"}
    assert tags(ground.path)["Dimensions"] == "256x256"
    lib.rename_asset(merged.path, f"{textures}/T_moved")
    lib.save_loaded_asset(merged)
    assert tags(f"{textures}/T_moved")["Dimensions"] == "512x512" and tags(merged.path)["Dimensions"]
    assert lib.get_tag_values(f"{textures}/T_missing") == {} and lib.get_tag_values(f"{FOLDER}/x") == {}
    fake.dimensions_tag = False
    assert tags(ground.path) == {"HasAlphaChannel": "False"}
    fake.nullrhi = False
    assert (merged.blueprint_get_size_x(), merged.blueprint_get_size_y()) == (512, 512)  # RHI: the canvas


def test_obj_route_detection_and_ladder(fake, unreal, zone):
    obj = zone.version / "visual" / "c_w001_n000.obj"
    fake.importer_makes_materials = False

    def attempt(**kw):
        paths = _import(unreal, obj, FOLDER, "SM_c_w001_n000", **kw)
        return fake.calls[-1][4], len(paths)

    assert attempt(factory=unreal.FbxFactory(), options=unreal.FbxImportUI()) == ("fbx", 1)
    assert attempt(factory=unreal.FbxFactory()) == ("fbx", 1)  # FbxImportUI missing: the factory decides
    assert attempt(options=unreal.InterchangeGenericAssetsPipeline()) == ("interchange", 1)
    assert attempt(options=unreal.FbxImportUI()) == (
        "auto",
        0,
    )  # neither factory nor flag: not a ladder route
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    unreal.SystemLibrary.execute_console_command(world, "Interchange.FeatureFlags.Import.OBJ 0")
    assert fake.legacy_flag and ("console", "Interchange.FeatureFlags.Import.OBJ 0") in fake.calls
    assert attempt(options=unreal.FbxImportUI()) == ("legacy_flag", 1)
    assert attempt(factory=unreal.FbxFactory(), options=unreal.FbxImportUI()) == ("fbx", 1)
    fake.obj_routes_ok = {"interchange"}
    assert attempt(factory=unreal.FbxFactory(), options=unreal.FbxImportUI()) == ("fbx", 0)
    assert attempt(options=unreal.FbxImportUI()) == ("legacy_flag", 0)
    assert attempt(options=unreal.InterchangeGenericAssetsPipeline()) == ("interchange", 1)
    fake.fail_import = {"c_w001_n000.obj"}
    assert attempt(options=unreal.InterchangeGenericAssetsPipeline()) == ("interchange", 0)
    assert _import(unreal, obj.with_name("missing.obj"), FOLDER, factory=unreal.FbxFactory()) == []
    assert all(t.replace_existing and t.automated and not t.save for t in fake.tasks)
    # option objects carry the citations.md property names and nothing else
    pipeline = unreal.InterchangeGenericAssetsPipeline()
    pipeline.material_pipeline.texture_pipeline.import_udi_ms = True
    pipeline.material_pipeline.set_editor_property("import_materials", False)
    pipeline.mesh_pipeline.build_nanite = True
    pipeline.common_meshes_properties.force_all_mesh_as_type = (
        unreal.InterchangeForceMeshType.IFMT_STATIC_MESH
    )
    assert pipeline.material_pipeline.get_editor_property("texture_pipeline").import_udi_ms is True
    with pytest.raises(AttributeError):
        pipeline.material_pipeline.texture_pipeline.import_udims = True
    with pytest.raises(AttributeError):
        unreal.AssetImportTask().set_editor_property("destinationName", "x")
    with pytest.raises(AttributeError):
        unreal.FbxImportUI().get_editor_property("import_udi_ms")


def test_screenshot_files_appear_after_tick(fake, unreal, tmp_path):
    system = unreal.SystemLibrary
    editor = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    level_editor = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    system.execute_console_command(editor.get_editor_world(), "golmok.screenshot a far_01")  # no PIE
    assert fake.logged("error") == ["golmok.screenshot: ERROR no game viewport (PIE is not running)"]
    assert not fake.pending_files
    level_editor.editor_request_begin_play()
    pie = editor.get_game_world()
    system.execute_console_command(pie, "golmok.tod clear_noon")
    system.execute_console_command(pie, "golmok.hud 0")
    assert fake.preset == "clear_noon" and fake.hud is False
    system.execute_console_command(pie, "golmok.screenshot a far_01")
    path = Path(pure.screenshot_path(fake.saved_dir, "a", "clear_noon", "far_01"))
    fake_unreal.tick(fake, 2)  # 0.2 s of fake time < screenshot_delay_s
    assert not path.exists()
    fake_unreal.tick(fake, 2)
    assert path.exists() and fake.clock == pytest.approx(0.4)
    # the level viewport (editor_request_begin_play) x multiplier 2, whatever the new-window play settings say
    assert pure.png_size(path.read_bytes()[:24]) == (2028, 1100)
    settings = unreal.get_default_object(unreal.LevelEditorPlaySettings)
    settings.set_editor_property("new_window_width", 640)
    settings.set_editor_property("new_window_height", 360)
    settings.set_editor_property(
        "last_executed_play_mode_type", unreal.PlayModeType.PLAY_MODE_IN_EDITOR_FLOATING
    )
    assert fake.calls_of("play_settings") == [("play_settings", 640, 360)]  # one record for the pair
    assert not hasattr(unreal.PlayModeType, "PLAY_MODE_TYPE_PLAY_IN_EDITOR_FLOATING")  # not the 5.8 spelling
    fake.screenshot_fallback_name = True
    fake.viewport_size = (640, 360)
    system.execute_console_command(pie, "golmok.screenshot b near_03")
    fake_unreal.tick(fake, 4)
    fallback = Path(
        pure.screenshot_fallback_path(pure.screenshot_path(fake.saved_dir, "b", "clear_noon", "near_03"))
    )
    assert fallback.name == "near_0300000.png" and fallback.exists()
    assert pure.png_size(fallback.read_bytes()[:24]) == (1280, 720)
    system.execute_console_command(pie, "golmok.screenshot a,b x")
    assert fake.logged("error")[-1].startswith("golmok.screenshot: ERROR usage")
    # HighResShot <W>x<H> filename="<stem>": explicit size, engine counter name (next unused counter)
    stem = (tmp_path / "hr" / "far_01").as_posix()
    system.execute_console_command(pie, f'HighResShot 2560x1440 filename="{stem}"')
    system.execute_console_command(pie, f'HighResShot 2 filename="{stem}"')
    fake_unreal.tick(fake, 4)
    first, second = Path(f"{stem}00000.png"), Path(f"{stem}00001.png")
    assert pure.png_size(first.read_bytes()[:24]) == (2560, 1440)
    assert pure.png_size(second.read_bytes()[:24]) == (1280, 720)  # viewport 640 x 360 x 2
    assert fake.calls_of("console") == [
        ("console", "golmok.screenshot a far_01"),
        ("console", "golmok.tod clear_noon"),
        ("console", "golmok.hud 0"),
        ("console", "golmok.screenshot a far_01"),
        ("console", "golmok.screenshot b near_03"),
        ("console", "golmok.screenshot a,b x"),
        ("console", f'HighResShot 2560x1440 filename="{stem}"'),
        ("console", f'HighResShot 2 filename="{stem}"'),
    ]
    unreal.SystemLibrary.quit_editor()
    assert fake.calls[-1] == ("quit_editor",)
    # the attended editor path (viewpoints.py) goes through AutomationLibrary and needs no PIE
    level_editor.editor_request_end_play()
    shot = tmp_path / "editor" / "shot.png"
    unreal.AutomationLibrary.take_high_res_screenshot(2560, 1440, str(shot))
    assert fake.calls[-1] == ("high_res_screenshot", str(shot))
    fake_unreal.tick(fake, 4)
    assert pure.png_size(shot.read_bytes()[:24]) == (2560, 1440)


def test_path_play_and_csv(fake, unreal):
    system = unreal.SystemLibrary
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    system.execute_console_command(world, "golmok.path play vp_far_01")
    assert (
        fake.logged("error")[-1].startswith("golmok.path play: ERROR no path file") and fake.playing is None
    )
    paths_dir = Path(fake.saved_dir) / "Golmok" / "Paths"
    paths_dir.mkdir(parents=True)
    dwell = pure.dwell_path_json(
        "vp_far_01", "L_ZoneTest", (1.0, 2.0, 3.0), (0.0, -10.0, 90.0), created="2026-09-24"
    )
    (paths_dir / "vp_far_01.json").write_text(dwell, encoding="utf-8")
    system.execute_console_command(world, "golmok.path play vp_far_01")
    assert fake.playing == "vp_far_01" and not fake.pending_files
    system.execute_console_command(world, "golmok.path stopplay")
    assert fake.playing is None
    system.execute_console_command(world, "golmok.path stopplay")
    assert fake.logs[-1] == ("log", "golmok.path stopplay: ERROR not playing")
    walk = {
        "version": 1,
        "samples": [{"t": 0, "p": [0, 0, 0], "r": [0, 0, 0]}, {"t": 5, "p": [1, 0, 0], "r": [0, 0, 0]}],
    }
    (paths_dir / "walk_01.json").write_text(json.dumps(walk), encoding="utf-8")
    system.execute_console_command(world, "golmok.path play walk_01 --csv")
    csv = Path(fake.saved_dir) / "Profiling" / "CSV" / "Profile(1).csv"
    fake_unreal.tick(fake, 4)  # 0.4 s < csv_delay_s
    assert not csv.exists()

    def csv_lines():
        return [t for t in fake.logged() if t.startswith("GolmokDebugSubsystem: csv: ")]

    # V-04 T5: the engine creates the file right at CsvProfile Start and writes it until the path ends
    fake_unreal.tick(fake, 1)  # 0.5 s
    assert csv.read_bytes() == b"FrameTime\n" and csv_lines() == []
    fake_unreal.tick(fake, 10)  # 1.5 s: a row every csv_flush_s while the path plays
    assert csv.read_bytes() == b"FrameTime\n16.7\n"
    fake_unreal.tick(fake, 36)  # 5.1 s: the 5 s path is over, CsvProfile Stop writes csv_stop_s later
    assert csv.read_bytes().count(b"16.7\n") == 4 and csv_lines() == []
    fake_unreal.tick(fake, 1)  # 5.2 s: the last row, then the C++ LogLatestCsv line
    kind, msg = fake.logs[-1]
    assert csv.read_bytes().count(b"16.7\n") == 5
    assert kind == "log" and msg.startswith("GolmokDebugSubsystem: csv: ")
    assert os.path.normpath(msg.removeprefix("GolmokDebugSubsystem: csv: ")) == os.path.normpath(csv)
    fake_unreal.tick(fake, 30)
    assert csv.read_bytes().count(b"16.7\n") == 5 and len(csv_lines()) == 1  # finished: no more writes
    # golmok.path stopplay and the end of PIE stop a capture early (csv_stop_s later)
    for stop in (
        lambda: system.execute_console_command(world, "golmok.path stopplay"),
        unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).editor_request_end_play,
    ):
        system.execute_console_command(world, "golmok.path play walk_01 --csv")
        path = os.path.normpath(csv.with_name(f"Profile({fake.csv_count}).csv"))
        fake_unreal.tick(fake, 10)
        stop()
        fake_unreal.tick(fake, 1)
        assert csv_lines()[-1] != f"GolmokDebugSubsystem: csv: {path}"
        fake_unreal.tick(fake, 1)
        assert csv_lines()[-1] == f"GolmokDebugSubsystem: csv: {path}"
        assert Path(path).read_bytes() == b"FrameTime\n16.7\n"  # created at 0.5 s, stopped at 1.2 s
    sample = {"t": 1, "p": [0, 0, 0], "r": [0, 0, 0]}
    back = json.dumps({"version": 1, "samples": [sample, {**sample, "t": 0}]})
    for name, text, problem in (
        ("v2", json.dumps({"version": 2, "samples": [sample]}), "version must be 1"),
        ("back", back, "samples[].t must be monotonic"),
        ("empty", '{"version": 1, "samples": []}', "no samples"),
        ("junk", "{", "invalid JSON"),
    ):
        (paths_dir / f"{name}.json").write_text(text, encoding="utf-8")
        system.execute_console_command(world, f"golmok.path play {name} --csv")
        assert fake.logged("error")[-1].startswith(f"golmok.path play: ERROR {problem}")
    assert fake.csv_count == 3


def test_pie_begin_end_and_worlds(fake, unreal):
    editor = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    level_editor = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    statics = unreal.GameplayStatics
    fake.actors = []  # drop the seeded L_Dev lighting (lit=True) so the actor lists below are exact
    zone = fake.add_actor("GolmokZone", "Zone_z_x", zone_id="z_x")
    spike = fake.add_actor(unreal.Actor, "Spike_b_lcc")
    assert editor.get_game_world() is None and level_editor.is_in_play_in_editor() is False
    assert statics.get_player_controller(editor.get_editor_world(), 0) is None
    level_editor.editor_request_begin_play()
    assert fake.pie and level_editor.is_in_play_in_editor()
    pie = editor.get_game_world()
    assert pie.kind == "pie" and pie.get_name() == "L_ZoneTest"
    assert pie.get_path_name() == f"{DEFAULT_LEVEL}.L_ZoneTest" == editor.get_editor_world().get_path_name()
    assert statics.get_player_controller(pie, 0) is not None
    assert statics.get_all_actors_of_class(pie, unreal.GolmokZone) == [zone]
    assert statics.get_all_actors_of_class(pie, unreal.Actor) == [zone, spike]
    level_editor.editor_request_end_play()
    assert not fake.pie and editor.get_game_world() is None
    assert fake.calls == [("begin_play",), ("end_play",)]
    fake.begin_play_starts_pie = False
    level_editor.editor_request_begin_play()
    assert not fake.pie and fake.calls[-1] == ("begin_play",)


def test_registry_replace_rename_delete_list(fake, unreal, zone):
    library = unreal.EditorAssetLibrary
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    obj = zone.version / "visual" / "c_w001_n000.obj"
    fake.importer_makes_materials = False
    first = _import(unreal, obj, FOLDER, "SM_c_w001_n000", factory=unreal.FbxFactory())
    assert _import(unreal, obj, FOLDER, "SM_c_w001_n000", factory=unreal.FbxFactory()) == first
    assert set(fake.registry) == {DEFAULT_LEVEL, f"{FOLDER}/SM_c_w001_n000"}
    third = _import(unreal, obj, FOLDER, "SM_c_w001_n000", factory=unreal.FbxFactory(), replace=False)
    assert third == [f"{FOLDER}/SM_c_w001_n000_2.SM_c_w001_n000_2"]
    assert library.does_asset_exist(first[0]) and library.does_asset_exist(f"{FOLDER}/SM_c_w001_n000")
    assert library.rename_asset(f"{FOLDER}/SM_c_w001_n000_2", f"{FOLDER}/Textures/T_moved")
    assert fake.calls[-1] == ("rename", f"{FOLDER}/SM_c_w001_n000_2", f"{FOLDER}/Textures/T_moved")
    moved = library.load_asset(f"{FOLDER}/Textures/T_moved")
    assert moved.get_path_name() == f"{FOLDER}/Textures/T_moved.T_moved" and moved.get_name() == "T_moved"
    assert not library.does_asset_exist(f"{FOLDER}/SM_c_w001_n000_2")
    assert not library.rename_asset(f"{FOLDER}/nope", f"{FOLDER}/nope2")
    assert library.list_assets(FOLDER, recursive=True, include_folder=False) == [
        f"{FOLDER}/SM_c_w001_n000.SM_c_w001_n000",
        f"{FOLDER}/Textures/T_moved.T_moved",
    ]
    assert library.list_assets(FOLDER, recursive=False) == [f"{FOLDER}/SM_c_w001_n000.SM_c_w001_n000"]
    assert library.list_assets(FOLDER, recursive=False, include_folder=True)[-1] == f"{FOLDER}/Textures/"
    assert library.does_directory_exist(f"{FOLDER}/Textures") and not library.does_directory_exist(
        "/Game/Nope"
    )
    material = tools.create_asset(
        "M_ZoneScan", "/Game/Golmok/Materials", unreal.Material, unreal.MaterialFactoryNew()
    )
    assert (
        isinstance(material, unreal.Material)
        and library.load_asset("/Game/Golmok/Materials/M_ZoneScan") is material
    )
    assert fake.calls[-1] == ("create_asset", "M_ZoneScan", "/Game/Golmok/Materials", "Material")
    library.save_loaded_asset(material)
    assert fake.calls[-1] == ("save", "/Game/Golmok/Materials/M_ZoneScan")
    assert library.delete_asset(f"{FOLDER}/Textures/T_moved") and not library.delete_asset(
        f"{FOLDER}/Textures/T_moved"
    )
    assert fake.calls[-1] == ("delete_asset", f"{FOLDER}/Textures/T_moved")
    assert library.delete_directory(FOLDER) and fake.calls[-1] == ("delete_directory", FOLDER)
    assert set(fake.registry) == {DEFAULT_LEVEL, "/Game/Golmok/Materials/M_ZoneScan"}
    assert not library.does_directory_exist(FOLDER) and library.load_asset("/Game/Nope") is None


def test_actors_levels_and_slate(fake, unreal, monkeypatch):
    actors = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    level_editor = unreal.get_editor_subsystem(unreal.LevelEditorSubsystem)
    fake.actors = []  # drop the seeded L_Dev lighting (lit=True) so the actor lists below are exact
    zone = actors.spawn_actor_from_class(unreal.GolmokZone, unreal.Vector(0, 0, 0))
    assert isinstance(zone, unreal.GolmokZone) and isinstance(zone, unreal.Actor)
    assert fake.calls[-1][:2] == ("spawn", "GolmokZone")
    zone.set_actor_label("Zone_z_x")
    zone.set_editor_property("zone_id", "z_x")
    assert fake.calls[-1] == ("spawn", "GolmokZone", "Zone_z_x")  # the label lands in the spawn record
    assert zone.get_editor_property("zone_id") == "z_x" and zone.get_editor_property("auto_managed") is True
    with pytest.raises(TypeError):
        actors.spawn_actor_from_class(object, unreal.Vector(0, 0, 0))
    zone.rebuild_in_editor()
    t = zone.get_actor_transform()
    assert tuple(t.translation) == ZONE_ROOT_CM and t.rotation.rotator().yaw == 0.0
    assert tuple(t.transform_location(unreal.Vector(400.0, -340.0, 250.0))) == pytest.approx(
        (ZONE_ROOT_CM[0] + 400.0, ZONE_ROOT_CM[1] - 340.0, ZONE_ROOT_CM[2] + 250.0)
    )
    zone.set_visual_visible(False)
    zone.unload_in_editor()
    assert fake.calls[-3:] == [
        ("rebuild_in_editor", "z_x"),
        ("set_visual_visible", "z_x", False),
        ("unload_in_editor", "z_x"),
    ]
    light = actors.spawn_actor_from_class(unreal.PointLight, unreal.Vector(1, 2, 3), unreal.Rotator(0, 0, 0))
    component = light.get_component_by_class(unreal.PointLightComponent)
    component.set_intensity(3000.0)
    component.set_editor_property("temperature", 3000.0)
    assert ("set_intensity", (3000.0,)) in component.calls and component.props["temperature"] == 3000.0
    light.set_editor_property("tags", [unreal.Name("GolmokInteriorSetup")])
    assert (
        unreal.Name("GolmokInteriorSetup") in light.get_editor_property("tags")
        and "GolmokInteriorSetup" in light.tags
    )
    light.set_actor_hidden_in_game(True)
    light.set_editor_property("hidden", False)
    light.set_is_temporarily_hidden_in_editor(True)
    assert fake.calls_of("hidden_in_game") == [
        ("hidden_in_game", light.label, True),
        ("hidden_in_game", light.label, False),
    ]
    assert fake.calls_of("hidden_in_editor") == [("hidden_in_editor", light.label, True)]
    assert actors.get_all_level_actors() == [zone, light]
    sublevel = "/Game/Golmok/Zones/z_x/v1/L_z_x"
    assert (
        level_editor.new_level(sublevel)
        and fake.current_level == sublevel
        and actors.get_all_level_actors() == []
    )
    assert fake.calls[-1] == ("new_level", sublevel) and isinstance(
        fake.registry[sublevel], fake_unreal.FakeLevel
    )
    prop = fake.add_actor(unreal.Actor, "Prop_chair")
    assert level_editor.save_current_level() and fake.calls[-1] == ("save_current_level",)
    assert level_editor.load_level(DEFAULT_LEVEL) and actors.get_all_level_actors() == [zone, light]
    assert not level_editor.load_level("/Game/Nope") and fake.current_level == DEFAULT_LEVEL
    assert actors.destroy_actor(light) and fake.calls[-1] == ("destroy", light.label)
    assert actors.get_all_level_actors() == [zone] and not actors.destroy_actor(light)
    assert fake.levels[sublevel] == [prop]
    duplicate = unreal.EditorAssetLibrary.duplicate_asset(DEFAULT_LEVEL, "/Game/Golmok/Maps/L_Spike_b")
    assert isinstance(duplicate, fake_unreal.FakeLevel) and fake.calls[-1] == (
        "duplicate_asset",
        DEFAULT_LEVEL,
        "/Game/Golmok/Maps/L_Spike_b",
    )
    copies = fake.levels["/Game/Golmok/Maps/L_Spike_b"]
    assert (
        [a.label for a in copies] == ["Zone_z_x"]
        and copies[0] is not zone
        and isinstance(copies[0], unreal.GolmokZone)
    )
    ticks = []
    handle = unreal.register_slate_post_tick_callback(ticks.append)
    spike_runner = types.ModuleType("golmok.spike_runner")  # tick() binds its _now to the fake clock
    spike_runner._now = time.monotonic
    monkeypatch.setitem(sys.modules, "golmok.spike_runner", spike_runner)
    fake_unreal.tick(fake, 3, 0.5)
    assert ticks == [0.5, 0.5, 0.5] and fake.now() == pytest.approx(1.5)
    assert spike_runner._now is fake.now and spike_runner._now() == pytest.approx(1.5)
    unreal.unregister_slate_post_tick_callback(handle)
    fake_unreal.tick(fake, 2)
    assert len(ticks) == 3 and fake.clock == pytest.approx(1.7)


def test_existing_editor_modules_run_on_the_fake(fake, unreal, zone, monkeypatch):
    sz = importlib.import_module("golmok.synthetic_zone")
    bm = importlib.import_module("golmok.basemap_import")
    materials = importlib.import_module("golmok.materials")
    first, again = sz.find_or_spawn_zone("z_x", 1), sz.find_or_spawn_zone("z_x", 1)
    assert first is again and fake.calls_of("spawn") == [("spawn", "GolmokZone", "Zone_z_x")]
    assert first.get_folder_path() == "Golmok/Zones" and first.get_editor_property("version") == 1
    geo = sz.find_or_spawn_geo_origin(37.56, 126.923, 40.0)
    assert isinstance(geo, unreal.GolmokGeoOrigin) and geo.get_editor_property("latitude") == 37.56
    # lit=True (default): the initial level already holds the L_Dev lighting, so opening it spawns nothing
    lighting = [a for a in fake.actors if unreal.Name("GolmokLighting") in a.tags]
    assert [a.get_actor_label() for a in lighting] == ["Sun", "SkyLight", "HeightFog", "PostProcess"]
    assert [c[1] for c in fake.calls_of("spawn")] == ["GolmokZone", "GolmokGeoOrigin"]  # no lighting spawned
    n = len(fake.calls)
    assert sz.open_or_create_level(DEFAULT_LEVEL) is False
    assert fake.calls[n:] == [("load_level", DEFAULT_LEVEL)]
    # V-03 PC fix (dd2c538): opening a level without a DirectionalLight rebuilds the L_Dev lighting.
    fake.actors = [a for a in fake.actors if a not in lighting]
    n = len(fake.calls)
    assert sz.open_or_create_level(DEFAULT_LEVEL) is False and fake.calls[n] == ("load_level", DEFAULT_LEVEL)
    assert [c[1] for c in fake.calls[n:] if c[0] == "spawn"] == [
        "DirectionalLight", "SkyAtmosphere", "SkyLight", "ExponentialHeightFog", "PostProcessVolume"
    ]  # fmt: skip
    rebuilt = f"synthetic_zone: {DEFAULT_LEVEL} had no lighting; rebuilt the L_Dev lighting"
    assert fake.logs[-1] == ("log", rebuilt)
    sun = next(a for a in fake.actors if isinstance(a, unreal.DirectionalLight))
    assert sun.tags == [unreal.Name("GolmokLighting")]
    assert [c[0] for c in sun.component.calls][:2] == ["set_mobility", "set_editor_property"]
    n = len(fake.calls)
    assert sz.open_or_create_level(DEFAULT_LEVEL) is False
    assert fake.calls[n:] == [("load_level", DEFAULT_LEVEL)]  # a lit level is opened as is
    assert sz._current_level_path() == DEFAULT_LEVEL
    mesh = bm._import_glb(str(zone.version / "collision" / "c_w001_n000.glb"), f"{FOLDER}/_probe")
    assert mesh.path == f"{FOLDER}/_probe/collision_c_w001_n000"
    # bbox_enu [[-15, 0, -0.3], [0, 15, 5]] through the default glTF mapping
    lo, hi = bm._mesh_bounds(mesh)  # float32 positions in the GLB: -0.3 m is not exactly -30 cm
    assert [*lo, *hi] == pytest.approx([-1500.0, 0.0, -30.0, 0.0, 1500.0, 500.0], abs=1e-3)
    err, scale, m = bm._measure_import_mapping([((lo, hi), ((-15.0, 0.0, -0.3), (0.0, 15.0, 5.0)))])
    # M_GLB acts on glTF axes; measured from ENU boxes the importer mapping is M_GLB * G = identity
    assert scale == pytest.approx(100.0, rel=1e-6) and m == IDENTITY and err == pytest.approx(0.0, abs=1e-3)
    bm._set_nanite(mesh, True)
    assert fake.calls[-1] == ("set_nanite", mesh.path, True) and mesh.nanite.enabled is True
    monkeypatch.delattr(unreal.StaticMeshEditorSubsystem, "set_nanite_settings")
    bm._set_nanite(mesh, False)  # property fallback path
    assert fake.calls[-1] == ("set_nanite", mesh.path, False) and mesh.nanite.enabled is False
    bm._complex_collision(mesh)
    assert mesh.body_setup.collision_trace_flag == unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE
    facade = materials.build_facade_material()
    custom = next(e for e in facade.expressions if e.class_name == "MaterialExpressionCustom")
    # COLOR_0 holds sRGB palette bytes; the shader decodes them (white-walls fix, 2026-12-02)
    assert "pow((tintc + 0.055) / 1.055, 2.4)" in custom.props["code"]
    assert [c[0] for c in facade.connections] == [
        "MP_NORMAL",
        "MP_BASE_COLOR",
        "MP_ROUGHNESS",
        "MP_EMISSIVE_COLOR",
    ]
    assert facade.props["used_with_nanite"] is True
    assert materials.build_facade_material() is facade and len(facade.expressions) == 16  # kept as is
    deletes = len(fake.calls_of("delete_asset"))
    assert materials.build_facade_material(overwrite=True) is facade  # rebuilt in place, same asset
    assert len(fake.calls_of("delete_asset")) == deletes and len(facade.expressions) == 16
    assert ("delete_all_material_expressions", (facade,)) in fake.mel_calls
    material = materials.build_terrain_material()
    assert isinstance(material, unreal.Material) and material.props["used_with_nanite"] is True
    assert material.expressions[0].class_name == "MaterialExpressionTextureSampleParameter2D"
    assert material.expressions[0].props["parameter_name"] == "BaseColor"
    assert [c[0] for c in material.connections] == [
        "MP_NORMAL",
        "MP_BASE_COLOR",
        "MP_ROUGHNESS",
        "MP_SPECULAR",
    ]
    assert ("recompile_material", (material,)) in fake.mel_calls
    texture = fake_unreal.FakeTexture2D(fake, f"{FOLDER}/Textures/T_x")
    fake.registry[texture.path] = texture
    instance = materials.terrain_instance(texture, material, f"{FOLDER}/Materials/MI_x")
    assert instance.parent is material and instance.texture_params["BaseColor"] is texture
    assert instance.get_editor_property("parent") is material and fake.calls[-1] == ("save", instance.path)
    assert instance is materials.terrain_instance(
        texture, material, f"{FOLDER}/Materials/MI_x"
    )  # updated, not recreated


def test_viewpoints_capture_runs_on_the_fake(fake, unreal):
    viewpoints = importlib.import_module("golmok.viewpoints")
    editor = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    editor.set_level_viewport_camera_info(unreal.Vector(1.0, 2.0, 3.0), unreal.Rotator(0.0, -10.0, 90.0))
    viewpoints.save("far_01")
    store = Path(fake.config_dir) / "Golmok" / "Viewpoints" / "L_ZoneTest.json"
    assert json.loads(store.read_text("utf-8")) == {
        "far_01": {"location": [1.0, 2.0, 3.0], "rotation": [0.0, -10.0, 90.0]}
    }
    capture = viewpoints.capture("a", names=["far_01"], presets=[None])
    assert capture is not None and len(fake.callbacks) == 1
    fake_unreal.tick(fake, 60)
    shot = Path(fake.saved_dir) / "Screenshots" / "Golmok" / "a" / "current" / "far_01.png"
    # os.path.join of the UE-style "/"-path gives mixed separators on Windows: compare normalized paths.
    assert [os.path.normpath(p) for p in capture.saved] == [os.path.normpath(shot)]
    assert capture.missing == [] and shot.exists()
    assert pure.png_size(shot.read_bytes()[:24]) == (viewpoints.RES_X, viewpoints.RES_Y)
    kind, msg = fake.logs[-1]
    prefix, _, out_root = msg.rpartition(" -> ")
    assert not fake.callbacks and kind == "log" and prefix == "Capture 'a' done: 1 saved, 0 missing"
    assert os.path.normpath(out_root) == os.path.normpath(shot.parent.parent)
    shots = [(k, os.path.normpath(v)) for k, v in fake.calls_of("high_res_screenshot")]
    assert shots == [("high_res_screenshot", os.path.normpath(shot))]


def test_lit_knob(monkeypatch, tmp_path):
    lit = fake_unreal.install(monkeypatch, tmp_path / "lit")
    assert [a.get_actor_label() for a in lit.actors] == [label for _, label, _ in fake_unreal.L_DEV_LIGHTING]
    assert lit.calls == [] and any(isinstance(a, lit.module.DirectionalLight) for a in lit.actors)
    dark = fake_unreal.install(monkeypatch, tmp_path / "dark", lit=False)
    assert dark.actors == [] and dark.calls == []
    world = dark.editor_world
    assert dark.module.EditorLoadingAndSavingUtils.save_map(world, f"{DEFAULT_LEVEL}.L_ZoneTest") is True
    assert dark.calls == [("save_map", DEFAULT_LEVEL, DEFAULT_LEVEL)]


def test_undeletable_knob(monkeypatch, tmp_path):
    """undeletable (runbook §12 #8): delete_asset of a listed asset is False and keeps it; delete_directory
    deletes the rest and is False when it keeps one or the folder is listed."""
    kept, stays = f"{FOLDER}/a/T_kept", f"{FOLDER}/b"
    fake = fake_unreal.install(monkeypatch, tmp_path, undeletable=[kept, stays])
    library = fake.module.EditorAssetLibrary
    for name in ("a/T_kept", "a/T_gone", "b/T_x", "T_free"):
        fake.registry[f"{FOLDER}/{name}"] = fake_unreal.FakeTexture2D(fake, f"{FOLDER}/{name}")
    assert not library.delete_asset(kept) and kept in fake.registry
    assert fake.calls[-1] == ("delete_asset", kept)
    assert not library.delete_directory(f"{FOLDER}/a")
    assert fake.calls[-1] == ("delete_directory", f"{FOLDER}/a")
    assert kept in fake.registry and f"{FOLDER}/a/T_gone" not in fake.registry
    assert not library.delete_directory(stays) and not library.does_directory_exist(stays)  # assets went
    assert library.delete_asset(f"{FOLDER}/T_free")
    assert isinstance(fake.undeletable, set)  # a test may change it between runs
    fake.undeletable.clear()
    assert library.delete_directory(FOLDER) and not [k for k in fake.registry if k.startswith(FOLDER + "/")]
    assert fake_unreal.install(monkeypatch, tmp_path / "default").undeletable == set()


@pytest.mark.parametrize("renames", [True, False])
def test_save_map_save_as(monkeypatch, tmp_path, renames):
    """save_map to another path (runbook §12 #18): the copy exists with clones of the world's actors; with
    save_map_renames it becomes the open world, and the source keeps its own actors either way."""
    fake = fake_unreal.install(monkeypatch, tmp_path, save_map_renames=renames)
    unreal, dst = fake.module, "/Game/Golmok/Maps/L_Spike_b"
    zone = fake.add_actor("GolmokZone", "Zone_x", zone_id="z_x")
    fake.streaming_levels[(DEFAULT_LEVEL, "/Game/Sub")] = unreal.LevelStreamingDynamic(
        world_asset="/Game/Sub"
    )
    fake.dirty_maps.update({DEFAULT_LEVEL, "/Game/Other"})
    dirty = unreal.EditorLoadingAndSavingUtils.get_dirty_map_packages()
    assert [(p.get_name(), p.get_path_name()) for p in dirty] == [
        (DEFAULT_LEVEL, DEFAULT_LEVEL),
        ("/Game/Other", "/Game/Other"),
    ]
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    assert unreal.EditorLoadingAndSavingUtils.save_map(world, f"{dst}.L_Spike_b") is True
    assert fake.calls == [("save_map", DEFAULT_LEVEL, dst)] and fake.saved_levels == [dst]
    assert isinstance(
        fake.registry[dst], fake_unreal.FakeLevel
    ) and unreal.EditorAssetLibrary.does_asset_exist(dst)
    copy = next(a for a in fake.levels[dst] if a.label == "Zone_x")
    assert copy is not zone and zone in fake.levels[DEFAULT_LEVEL]
    assert (dst, "/Game/Sub") in fake.streaming_levels and (
        DEFAULT_LEVEL,
        "/Game/Sub",
    ) in fake.streaming_levels
    open_level = dst if renames else DEFAULT_LEVEL
    assert fake.current_level == fake.persistent_level == open_level
    assert world.get_path_name() == f"{open_level}.{open_level.rsplit('/', 1)[-1]}"
    assert fake.dirty_maps == ({"/Game/Other"} if renames else {DEFAULT_LEVEL, "/Game/Other"})
    if not renames:
        assert unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).load_level(dst)
        assert fake.actors == fake.levels[dst] and copy in fake.actors


def test_lod_build_settings_are_struct_copies(fake, unreal):
    """StaticMeshEditorSubsystem.get/set_lod_build_settings (zone_import full precision UVs; runbook #41)."""
    mesh = fake_unreal.FakeStaticMesh(fake, f"{FOLDER}/SM_x")
    sub = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
    settings = sub.get_lod_build_settings(mesh, 0)
    assert isinstance(settings, unreal.MeshBuildSettings) and settings.use_full_precision_u_vs is False
    settings.set_editor_property("use_full_precision_u_vs", True)
    assert mesh.lod_build[0].use_full_precision_u_vs is False  # a copy until it is set back
    sub.set_lod_build_settings(mesh, 0, settings)
    assert sub.get_lod_build_settings(mesh, 0).use_full_precision_u_vs is True
    assert fake.calls == [("set_lod_build", f"{FOLDER}/SM_x", 0, True)]

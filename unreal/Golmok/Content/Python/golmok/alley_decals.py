"""Ground and wall decals (QA10-C): manhole covers, patched asphalt, rain streaks and rust drips on walls.

The pictures are CC0 decals from ambientCG, packed as RGBA PNGs under Content/Golmok/Decals/src (see
Content/Golmok/Decals/ATTRIBUTION.md).  Decals follow the same walk line and wall traces as alley_props, are
tagged GolmokDecal and are rebuilt from scratch on every call (same seed, same result).
"""

import math
import os
import random

import unreal

from . import alley_props, night_light

DECAL_TAG = "GolmokDecal"
DECAL_FOLDER = "Props/Decals"
SRC_DIR = "Golmok/Decals/src"  # under Content
ASSET_DIR = "/Game/Golmok/Decals"
MATERIAL_NAME = "M_GolmokDecal"
SEED = 20261210
GROUND_DEPTH_CM = 14.0  # how far a ground decal reaches up and down (half extent); the alley slopes
WALL_DEPTH_CM = 5.0  # QA11-A: thin on walls, so the picture no longer smears over things in front of the wall
ROUGHNESS = 0.8
DARKEN = 0.5  # the scanned pictures are paler than the asphalt and plaster they lie on
# name: (width cm, height cm) of the picture on the surface
DECALS = {
    "manhole_round": (72.0, 72.0),
    "manhole_rect": (120.0, 60.0),
    "asphalt_patch": (240.0, 240.0),
    "leak_streaks": (280.0, 140.0),
    "leak_rust": (60.0, 240.0),
}
WALL_ROLL_DEG = 90.0  # turns the picture upright on a wall (decal local Y is the picture's up)


def ground_kinds(i):
    """Which ground decals probe i of the walk line gets: a manhole cover on every 5th probe (round and
    rectangular in turn, where alley_props puts its iron disc) and a patch of repaired asphalt on odd probes.  Pure."""
    kinds = []
    if i % alley_props.MANHOLE_EVERY == 2:
        kinds.append("manhole_round" if (i // alley_props.MANHOLE_EVERY) % 2 == 0 else "manhole_rect")
    if i % 2 == 1:
        kinds.append("asphalt_patch")
    return kinds


def wall_kind(roll):
    """Which wall decal a wall gets for a random roll in [0, 1): rain streaks (45 %)
    or none.  Pure.
    QA69-C: rust drips read as brown blobs on these walls, so they are off again."""
    if roll < 0.45:
        return "leak_streaks"
    return ""


def _texture(name):
    png = os.path.join(unreal.Paths.project_content_dir(), SRC_DIR, f"{name}.png")
    if not os.path.isfile(png):
        unreal.log_warning(f"alley_decals: {png} missing - no {name} decals")
        return None
    asset = f"T_Decal_{name}"
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", png)
    task.set_editor_property("destination_path", ASSET_DIR)
    task.set_editor_property("destination_name", asset)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return unreal.EditorAssetLibrary.load_asset(f"{ASSET_DIR}/{asset}")


def _parent():
    """M_GolmokDecal: deferred decal, texture parameter "Tex" (RGB colour, A opacity), fixed roughness."""
    path = f"{ASSET_DIR}/{MATERIAL_NAME}"
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.EditorAssetLibrary.load_asset(path)
        mel.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            MATERIAL_NAME, ASSET_DIR, unreal.Material, unreal.MaterialFactoryNew()
        )
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_DEFERRED_DECAL)
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSampleParameter2D, -400, 0)
    tex.set_editor_property("parameter_name", "Tex")
    dark = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -400, 200)
    dark.set_editor_property("r", DARKEN)
    mul = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -150, 0)
    mel.connect_material_expressions(tex, "RGB", mul, "A")
    mel.connect_material_expressions(dark, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(tex, "A", unreal.MaterialProperty.MP_OPACITY)
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -400, 300)
    rough.set_editor_property("r", ROUGHNESS)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def _materials():
    """{name: material instance} for every decal whose PNG is there."""
    parent = _parent()
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    out = {}
    for name in DECALS:
        tex = _texture(name)
        if tex is None:
            continue
        path = f"{ASSET_DIR}/MI_Decal_{name}"
        if unreal.EditorAssetLibrary.does_asset_exist(path):
            mi = unreal.EditorAssetLibrary.load_asset(path)
        else:
            mi = tools.create_asset(
                f"MI_Decal_{name}", ASSET_DIR, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew()
            )
        unreal.MaterialEditingLibrary.set_material_instance_parent(mi, parent)
        unreal.MaterialEditingLibrary.set_material_instance_texture_parameter_value(mi, "Tex", tex)
        unreal.EditorAssetLibrary.save_loaded_asset(mi)
        out[name] = mi
    return out


def _decal(eas, material, label, location, rotation, width, height, depth):
    actor = eas.spawn_actor_from_class(unreal.DecalActor, location, rotation)
    actor.set_actor_label(label)
    actor.set_folder_path(DECAL_FOLDER)
    actor.set_editor_property("tags", [unreal.Name(DECAL_TAG)])
    comp = actor.get_component_by_class(unreal.DecalComponent)
    comp.set_decal_material(material)
    comp.set_editor_property("decal_size", unreal.Vector(depth, width / 2.0, height / 2.0))
    comp.set_fade_screen_size(0.002)
    return actor


def ensure_decals():
    """Remove every actor tagged GolmokDecal and lay the decals again.  Returns the number of actors."""
    if not hasattr(unreal, "get_editor_subsystem") or not hasattr(unreal, "DecalActor"):
        return 0
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for actor in eas.get_all_level_actors():
        if any(str(t) == DECAL_TAG for t in actor.get_editor_property("tags")):
            eas.destroy_actor(actor)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    mats = _materials()
    rng = random.Random(SEED)
    count = 0
    for i, (x, y, dx, dy) in enumerate(alley_props.walk_points(night_light.walk_path())):
        ground = night_light._ground_z(world, x, y)
        if ground is None:
            continue
        along = math.degrees(math.atan2(dy, dx))
        for kind in ground_kinds(i):
            if kind not in mats:
                continue
            if kind == "asphalt_patch":  # off the centre line, turned any way
                off = rng.uniform(-120.0, 120.0)
                gx, gy, yaw = x - dy * off, y + dx * off, rng.uniform(0.0, 360.0)
                gz = night_light._ground_z(world, gx, gy)
                gz = ground if gz is None else gz
            else:  # on the iron disc of alley_props
                gx, gy, yaw, gz = x + dx * 150.0, y + dy * 150.0, along, ground
            w, h = DECALS[kind]
            _decal(eas, mats[kind], f"Decal_{kind}_{i:03d}", unreal.Vector(gx, gy, gz), unreal.Rotator(0.0, -90.0, yaw), w, h,
                   GROUND_DEPTH_CM)
            count += 1
        for side in (1.0, -1.0):
            sx, sy = -dy * side, dx * side
            kind = wall_kind(rng.random())
            height = rng.uniform(150.0, 230.0)
            if kind == "leak_streaks":  # above the shop glass of the ground floor
                height += 150.0
            if not kind or kind not in mats:
                continue
            wall = alley_props._wall(world, x, y, ground + height, sx, sy)
            if wall is None:
                continue
            wx, wy, normal_yaw = wall
            w, h = DECALS[kind]
            # the decal looks into the wall (against the wall normal); the picture's top is up
            _decal(eas, mats[kind], f"Decal_{kind}_{i:03d}_{int(side)}", unreal.Vector(wx, wy, ground + height),
                   unreal.Rotator(WALL_ROLL_DEG, 0.0, normal_yaw + 180.0), w, h, WALL_DEPTH_CM)
            count += 1
    unreal.log(f"alley_decals: {count} decals")
    return count

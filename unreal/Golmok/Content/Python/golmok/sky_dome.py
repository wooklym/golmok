"""Overcast sky dome (QA73): a big sphere with a CC0 sky photo on the inside, shown for the overcast preset."""

import os

import unreal

TAG = "GolmokSkyDome"
TEX_DIR = "/Game/Golmok/Textures"
TEX_NAME = "T_CC0_sky_overcast"
SRC = "Golmok/Textures/src/sky_overcast.jpg"
MAT_DIR = "/Game/Golmok/Materials"
MAT_NAME = "M_GolmokSkyDome"
BRIGHTNESS = 0.85  # QA74-A: with CONTRAST the mid greys fall, so the gain goes up
CONTRAST = 2.2  # QA74-A: power on the photo so the cloud shapes show
RADIUS_M = 1500.0


def texture():
    """Import the overcast sky photo as a texture asset, or return None when the source file is missing."""
    jpg = os.path.join(unreal.Paths.project_content_dir(), SRC)
    if not os.path.isfile(jpg):
        unreal.log_warning(f"{TAG}: {jpg} missing - no sky texture")
        return None
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", jpg)
    task.set_editor_property("destination_path", TEX_DIR)
    task.set_editor_property("destination_name", TEX_NAME)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return unreal.EditorAssetLibrary.load_asset(f"{TEX_DIR}/{TEX_NAME}")


def material(tex):
    """Create the unlit two-sided sky material: texture RGB times a Brightness scalar into emissive color."""
    path = f"{MAT_DIR}/{MAT_NAME}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mat = tools.create_asset(MAT_NAME, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary
    sample = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -600, 0)
    sample.set_editor_property("texture", tex)
    gain = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -600, 250)
    gain.set_editor_property("parameter_name", "Brightness")
    gain.set_editor_property("default_value", BRIGHTNESS)
    pw = mel.create_material_expression(mat, unreal.MaterialExpressionPower, -450, 0)
    pw.set_editor_property("const_exponent", CONTRAST)
    mel.connect_material_expressions(sample, "RGB", pw, "Base")
    mul = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 0)
    mel.connect_material_expressions(pw, "", mul, "A")
    mel.connect_material_expressions(gain, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def ensure():
    """Remove old domes tagged with TAG and place a single new sky dome (idempotent).

    Returns the number of domes placed (0 or 1).
    """
    if not hasattr(unreal, "get_editor_subsystem"):
        return 0
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    start = unreal.Vector(0.0, 0.0, 0.0)
    for actor in list(eas.get_all_level_actors()):
        if unreal.Name(TAG) in actor.tags:
            eas.destroy_actor(actor)
        if actor.get_actor_label() == "PlayerStart_Alley":
            start = actor.get_actor_location()
    tex = texture()
    if tex is None:
        return 0
    actor = eas.spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(start.x, start.y, 0.0),
        unreal.Rotator(0.0, 0.0, 0.0),
    )
    comp = actor.static_mesh_component
    comp.set_static_mesh(unreal.EditorAssetLibrary.load_asset("/Engine/BasicShapes/Sphere"))
    comp.set_material(0, material(tex))
    comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    # QA73-G: set_collision_enabled alone did not stick; the player start snapped to the top of the dome.
    comp.set_collision_profile_name("NoCollision")
    actor.set_actor_enable_collision(False)
    comp.set_editor_property("cast_shadow", False)
    # The default sphere mesh is 100 cm in diameter, so the scale factor equals the diameter in meters.
    actor.set_actor_scale3d(unreal.Vector(RADIUS_M * 2.0, RADIUS_M * 2.0, RADIUS_M * 2.0))
    actor.set_actor_label("SkyDome_Overcast")
    actor.set_folder_path("Kit/Sky")
    actor.set_editor_property("tags", [unreal.Name(TAG)])
    unreal.log(f"sky_dome: {RADIUS_M:.0f} m dome at {start.x:.0f}, {start.y:.0f}")
    return 1

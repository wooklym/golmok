"""CC0 3D models from Poly Haven (QA10-B): pot plants, a plastic chair, crates, boxes, a utility box.

The sources are single-file GLBs under Content/Golmok/Props/src (see Content/Golmok/Props/ATTRIBUTION.md).
A model is imported into /Game/Golmok/Props/PH/<name> the first time it is asked for; the imported
assets are generated files and stay out of git.  One model can be several static meshes (pot, soil,
leaves); they share one origin, so spawn() puts every mesh at the same place.
"""

import os

import unreal

SRC_DIR = "Golmok/Props/src"  # under Content
DEST = "/Game/Golmok/Props/PH"
# name: (width, depth, height) in cm, as measured from the source file - for layout only
MODELS = {
    "potted_plant_01": (59.0, 63.0, 134.0),
    "potted_plant_02": (73.0, 76.0, 63.0),
    "potted_plant_04": (17.0, 18.0, 27.0),
    "plastic_monobloc_chair_01": (64.0, 63.0, 88.0),
    "wooden_crate_01": (83.0, 41.0, 35.0),
    "cardboard_box_01": (39.0, 52.0, 34.0),
    "plastic_crate_01": (30.0, 41.0, 26.0),
    "utility_box_01": (52.0, 43.0, 112.0),
    "planter_box_01": (91.0, 41.0, 42.0),
    "watering_can_metal_01": (19.0, 45.0, 20.0),
    # QA18: the shop's till and goods, and what stands behind the shop windows of the lane
    "CashRegister_01": (60.0, 62.0, 62.0),
    "wooden_display_shelves_01": (37.0, 108.0, 156.0),
    "wine_bottles_01": (68.0, 8.0, 33.0),
    "food_apple_01": (10.0, 10.0, 9.0),
    "food_kiwi_01": (7.0, 7.0, 9.0),
    "food_lime_01": (6.0, 6.0, 8.0),
    "food_pomegranate_01": (11.0, 12.0, 11.0),
    "food_avocado_01": (10.0, 9.0, 14.0),
    "wicker_basket_01": (38.0, 30.0, 12.0),
    "korean_fire_extinguisher_01": (28.0, 37.0, 66.0),
    "brass_pot_01": (30.0, 30.0, 29.0),
    "pot_enamel_01": (26.0, 18.0, 18.0),
    "ceramic_vase_01": (20.0, 20.0, 40.0),
    "ceramic_vase_02": (22.0, 22.0, 31.0),
    "jug_01": (28.0, 17.0, 21.0),
    "tea_set_01": (92.0, 48.0, 16.0),
    "Television_01": (60.0, 47.0, 46.0),
    "boombox": (72.0, 19.0, 47.0),
    "alarm_clock_01": (10.0, 17.0, 13.0),
    "mantel_clock_01": (34.0, 13.0, 16.0),
    "book_encyclopedia_set_01": (55.0, 16.0, 24.0),
    "standing_picture_frame_01": (10.0, 20.0, 25.0),
    "Ukulele_01": (18.0, 5.0, 53.0),
    "wooden_stool_01": (43.0, 44.0, 44.0),
    "side_table_01": (55.0, 45.0, 55.0),
    "small_wooden_table_01": (92.0, 44.0, 53.0),
    "vintage_cabinet_01": (202.0, 67.0, 224.0),
    "Lantern_01": (12.0, 10.0, 29.0),
    "brass_vase_01": (23.0, 23.0, 69.0),
    "horse_statue_01": (16.0, 11.0, 22.0),
    "drawer_cabinet": (114.0, 49.0, 188.0),
    "korean_public_payphone_01": (40.0, 30.0, 74.0),
}
_cache = {}


def source(name):
    """Absolute path of the model's GLB."""
    return os.path.join(unreal.Paths.project_content_dir(), SRC_DIR, f"{name}.glb")


def _static_meshes(folder):
    found = []
    for path in sorted(unreal.EditorAssetLibrary.list_assets(folder, recursive=True)):
        asset = unreal.EditorAssetLibrary.load_asset(path)
        if isinstance(asset, unreal.StaticMesh):
            found.append(asset)
    return found


def _plain(mesh):
    """QA11-A: turn Nanite off for a small prop mesh.  The glTF importer gives it instances of an engine
    material that is not compiled for Nanite, so a packaged game drew the default material instead."""
    settings = mesh.get_editor_property("nanite_settings")
    if not settings.enabled:
        return
    settings.enabled = False
    mesh.modify()
    mesh.set_editor_property("nanite_settings", settings)
    unreal.EditorAssetLibrary.save_loaded_asset(mesh, False)  # False: save even when not marked dirty


def meshes(name):
    """The static meshes of a model, imported on first use.  [] when the GLB is missing or the import gave nothing."""
    if name in _cache:
        return _cache[name]
    found = []
    glb = source(name)
    folder = f"{DEST}/{name}"
    if name not in MODELS or not os.path.isfile(glb):
        unreal.log_warning(f"ph_models: {glb} missing - basic shapes instead of {name}")
    else:
        found = _static_meshes(folder)
        if not found:
            task = unreal.AssetImportTask()
            task.set_editor_property("filename", glb)
            task.set_editor_property("destination_path", folder)
            task.set_editor_property("automated", True)
            task.set_editor_property("replace_existing", True)
            task.set_editor_property("save", True)
            unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
            found = _static_meshes(folder)
            unreal.log(f"ph_models: imported {name}: {len(found)} meshes")
        for mesh in found:
            _plain(mesh)
    _cache[name] = found
    return found


def spawn(eas, name, label, location, yaw, folder, tag, scale=1.0):
    """One static mesh actor per mesh of the model at `location` (the model's ground point), turned by `yaw`
    degrees.  No collision.  Returns the actors ([] when the model is not available)."""
    actors = []
    for k, mesh in enumerate(meshes(name)):
        actor = eas.spawn_actor_from_class(unreal.StaticMeshActor, location, unreal.Rotator(0.0, 0.0, yaw))
        actor.set_actor_label(f"{label}_{k}")
        actor.set_folder_path(folder)
        actor.set_editor_property("tags", [unreal.Name(tag)])
        comp = actor.static_mesh_component
        comp.set_static_mesh(mesh)
        comp.set_mobility(unreal.ComponentMobility.STATIC)
        comp.set_collision_profile_name("NoCollision")
        actor.set_actor_scale3d(unreal.Vector(scale, scale, scale))
        actors.append(actor)
    return actors

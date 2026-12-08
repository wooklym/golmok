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

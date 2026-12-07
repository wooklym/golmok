"""Sky clouds (QA3-H): one engine VolumetricCloud actor in the level, so overcast, rain and evening
skies have structure.  The actor uses the engine default cloud material; calling ensure_clouds twice
leaves exactly one cloud actor."""

import unreal

CLOUD_LABEL = "GolmokClouds"
CLOUD_FOLDER = "Lighting"
LAYER_BOTTOM_KM = 1.5
LAYER_HEIGHT_KM = 3.0
CLOUD_PARENT = "/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud.m_SimpleVolumetricCloud"
CLOUD_MI_DIR = "/Game/Golmok/Materials"
CLOUD_MI_NAME = "MI_GolmokClouds"
CLOUD_COVERAGE = 0.25  # engine default instance: -0.2 (an almost empty sky)
CLOUD_DENSITY = 0.012  # engine default instance: 0.008


def _cloud_material():
    """Our instance of the engine cloud material with more coverage; values are rewritten on every call."""
    path = f"{CLOUD_MI_DIR}/{CLOUD_MI_NAME}"
    mel = unreal.MaterialEditingLibrary
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mi = unreal.EditorAssetLibrary.load_asset(path)
    else:
        tools = unreal.AssetToolsHelpers.get_asset_tools()
        mi = tools.create_asset(
            CLOUD_MI_NAME, CLOUD_MI_DIR, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew()
        )
        mel.set_material_instance_parent(mi, unreal.load_object(None, CLOUD_PARENT))
    mel.set_material_instance_scalar_parameter_value(mi, "Cloud_GlobalCoverage", CLOUD_COVERAGE)
    mel.set_material_instance_scalar_parameter_value(mi, "Cloud_GlobalDensity", CLOUD_DENSITY)
    mel.update_material_instance(mi)
    unreal.EditorAssetLibrary.save_asset(path)
    return mi


def ensure_clouds():
    """Find the VolumetricCloud actor, spawn it when missing, and rewrite its layer values."""
    if not hasattr(unreal, "get_editor_subsystem"):  # headless test stubs have no editor subsystems
        return None
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    cloud = next((a for a in eas.get_all_level_actors() if isinstance(a, unreal.VolumetricCloud)), None)
    created = cloud is None
    if created:
        cloud = eas.spawn_actor_from_class(unreal.VolumetricCloud, unreal.Vector(0, 0, 0), unreal.Rotator(0, 0, 0))
        cloud.set_actor_label(CLOUD_LABEL)
        cloud.set_folder_path(CLOUD_FOLDER)
    comp = cloud.get_component_by_class(unreal.VolumetricCloudComponent)
    comp.set_editor_property("layer_bottom_altitude", LAYER_BOTTOM_KM)
    comp.set_editor_property("layer_height", LAYER_HEIGHT_KM)
    comp.set_editor_property("material", _cloud_material())
    unreal.log(f"sky_clouds: {'spawned' if created else 'updated'} '{cloud.get_actor_label()}'")
    return cloud

"""Sky clouds (QA3-H): one engine VolumetricCloud actor in the level, so overcast, rain and evening
skies have structure.  The actor uses the engine default cloud material; calling ensure_clouds twice
leaves exactly one cloud actor."""

import unreal

CLOUD_LABEL = "GolmokClouds"
CLOUD_FOLDER = "Lighting"
LAYER_BOTTOM_KM = 5.0
LAYER_HEIGHT_KM = 10.0
# The engine's own instance: an instance of ours on the base material rendered no clouds at all (checked in PIE).
CLOUD_MATERIAL = "/Engine/EngineSky/VolumetricClouds/m_SimpleVolumetricCloud_Inst.m_SimpleVolumetricCloud_Inst"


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
    comp.set_editor_property("material", unreal.load_object(None, CLOUD_MATERIAL))
    unreal.log(f"sky_clouds: {'spawned' if created else 'updated'} '{cloud.get_actor_label()}'")
    return cloud

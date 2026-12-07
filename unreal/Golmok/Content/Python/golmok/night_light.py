"""Night lighting: a weak moon light so the night preset is not pitch black.

The night preset sets the sun to 0 lux, so the sky light goes to 0 as well and the
screen is black (game-screen experiment, QA1-M).  This module adds a DirectionalLight
"Moon" to the current level.  The moon is on all day at 0.05 lux, 1/200 of the day sun
(10 lux), so it is not visible during the day (it does not switch off), and it is NOT
tagged GolmokLighting - a tagged actor would be driven as the sun by the time-of-day
code (lighting.py / AGolmokTimeOfDay).
"""

import unreal

MOON_LABEL = "Moon"
MOON_FOLDER = "Lighting"
# The moon is on all day at this intensity: 1/200 of the day sun (10 lux), so it is
# simply not visible during the day - nothing switches it off (R340 B7).
MOON_INTENSITY = 0.05
MOON_COLOR = (0.55, 0.68, 1.0)  # cool bluish white
MOON_PITCH = -50.0
MOON_YAW = 200.0
LIGHTING_TAG = "GolmokLighting"


def ensure_moon():
    """Find the moon in the current editor level, spawn it when missing, and always
    rewrite its values (calling this twice leaves exactly one moon).

    The moon is deliberately left without the GolmokLighting tag: the time-of-day
    code picks tagged actors first, and a tagged moon would be treated as the sun.
    A tag left over from an earlier version is removed here.
    """
    if not hasattr(unreal, "get_editor_subsystem"):  # headless test stubs have no editor subsystems
        return None
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    moon = next(
        (a for a in eas.get_all_level_actors() if isinstance(a, unreal.DirectionalLight)
         and a.get_actor_label() == MOON_LABEL),
        None,
    )
    created = moon is None
    if created:
        moon = eas.spawn_actor_from_class(
            unreal.DirectionalLight, unreal.Vector(0, 0, 5000), unreal.Rotator(0.0, MOON_PITCH, MOON_YAW)
        )
        moon.set_actor_label(MOON_LABEL)
        moon.set_folder_path(MOON_FOLDER)

    comp = moon.get_component_by_class(unreal.DirectionalLightComponent)
    comp.set_mobility(unreal.ComponentMobility.MOVABLE)
    comp.set_intensity(MOON_INTENSITY)
    # R340 B7: no second shadow in daylight (the moon is on all day at 0.05 lux) and no second shadow pass.
    comp.set_editor_property("cast_shadows", False)
    comp.set_light_color(unreal.LinearColor(MOON_COLOR[0], MOON_COLOR[1], MOON_COLOR[2], 1.0))
    comp.set_editor_property("atmosphere_sun_light", True)
    # Second atmosphere light: the sky keeps its own sun index for the day sun.
    comp.set_editor_property("atmosphere_sun_light_index", 1)
    # QA2-B: the day sun wins forward shading (translucency, water); without a priority UE prints
    # "multiple directional lights are competing" on screen.
    comp.set_editor_property("forward_shading_priority", 0)
    for other in eas.get_all_level_actors():
        if isinstance(other, unreal.DirectionalLight) and other is not moon:
            other_comp = other.get_component_by_class(unreal.DirectionalLightComponent)
            other_comp.set_editor_property("forward_shading_priority", 1)
    moon.set_actor_rotation(unreal.Rotator(0.0, MOON_PITCH, MOON_YAW), False)

    # Never tagged: a GolmokLighting tag would make the time-of-day code drive it as the sun.
    if any(str(t) == LIGHTING_TAG for t in moon.get_editor_property("tags")):
        moon.set_editor_property("tags", [])

    unreal.log(f"{'spawned' if created else 'updated'} moon light '{MOON_LABEL}' at {MOON_INTENSITY} lux")
    return moon

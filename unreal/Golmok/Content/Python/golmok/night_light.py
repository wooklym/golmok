"""Night lighting: a weak moon light so the night preset is not pitch black.

The night preset sets the sun to 0 lux, so the sky light goes to 0 as well and the
screen is black (game-screen experiment, QA1-M).  This module adds a DirectionalLight
"Moon" to the current level.  The moon is on all day at 0.05 lux, 1/200 of the day sun
(10 lux), so it is not visible during the day (it does not switch off), and it is NOT
tagged GolmokLighting - a tagged actor would be driven as the sun by the time-of-day
code (lighting.py / AGolmokTimeOfDay).
"""

import json
import os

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


LAMP_TAG = "GolmokStreetLight"
LAMP_FOLDER = "Lighting/StreetLights"
LAMP_HEIGHT_CM = 480.0  # lamp height above the traced ground (cm)
# This project runs on a deliberately low light scale (the sun is 10 lux), so a lamp's candela stays
# small too: 6.0 lit the alley in the editor pass without washing out the night exposure.
LAMP_CANDELA = 6.0
LAMP_COLOR = (1.0, 0.78, 0.52)  # sodium warm
LAMP_RADIUS_CM = 1400.0  # attenuation radius: the pools of light of neighbouring lamps meet
LAMP_CONE_DEG = 62.0  # outer cone angle; the inner cone is half of it


def lamp_positions():
    """The lamp spots are the walk-through discovery points (QA2-E): where the player is meant to
    stop is where the alley should be lit. Returns [] when discoveries.json cannot be read.
    """
    path = os.path.join(unreal.Paths.project_config_dir(), "Golmok", "discoveries.json")
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)["spots"]
    except (OSError, ValueError, KeyError) as err:
        unreal.log_warning(f"night_light: no lamp spots from {path}: {err}")
        return []


def _ground_z(world, x, y):
    """Ground height below (x, y) from a long downward line trace, or None when it hits nothing."""
    hit = unreal.SystemLibrary.line_trace_single(
        world,
        unreal.Vector(x, y, 50000.0),
        unreal.Vector(x, y, -50000.0),
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
        True,
        [],
        unreal.DrawDebugTrace.NONE,
        True,
    )
    return hit.to_tuple()[4].z if hit else None


def ensure_streetlights():
    """Rebuild the street lamps in the current level from the discovery spots: destroy every actor
    tagged LAMP_TAG first, then spawn one SpotLight per spot that stands on ground, so calling this
    twice leaves exactly one set. Returns the number of lamps in the level.

    Must run while the imported terrain is in the level (basemap_import calls it just before the
    level save): each lamp gets its height from a trace onto that terrain.
    """
    if not hasattr(unreal, "get_editor_subsystem"):  # headless test stubs have no editor subsystems
        return 0
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for old in eas.get_all_level_actors():
        if any(str(t) == LAMP_TAG for t in old.get_editor_property("tags")):
            eas.destroy_actor(old)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    count = 0
    for i, spot in enumerate(lamp_positions()):
        x, y = float(spot["x"]), float(spot["y"])
        ground = _ground_z(world, x, y)
        if ground is None:
            unreal.log_warning(f"night_light: no ground under lamp spot {i} at ({x}, {y}) - skipped")
            continue
        lamp = eas.spawn_actor_from_class(
            unreal.SpotLight, unreal.Vector(x, y, ground + LAMP_HEIGHT_CM), unreal.Rotator(0.0, -90.0, 0.0)
        )
        lamp.set_actor_label(f"StreetLight_{i:02d}")
        lamp.set_folder_path(LAMP_FOLDER)
        lamp_tags = [unreal.Name(LAMP_TAG)]
        lamp.set_editor_property("tags", lamp_tags)

        comp = lamp.get_component_by_class(unreal.SpotLightComponent)
        comp.set_mobility(unreal.ComponentMobility.MOVABLE)
        comp.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
        comp.set_intensity(LAMP_CANDELA)
        comp.set_light_color(unreal.LinearColor(LAMP_COLOR[0], LAMP_COLOR[1], LAMP_COLOR[2], 1.0))
        comp.set_editor_property("attenuation_radius", LAMP_RADIUS_CM)
        comp.set_editor_property("outer_cone_angle", LAMP_CONE_DEG)
        comp.set_editor_property("inner_cone_angle", LAMP_CONE_DEG / 2.0)
        comp.set_editor_property("cast_shadows", False)  # ten extra shadow passes are not worth the look
        count += 1
    unreal.log(f"night_light: {count} street lamps in '{LAMP_FOLDER}'")
    return count

"""Screen-space rain (QA2-B): a post-process material that draws falling streaks and a grey haze,
driven by RainIntensity of MPC_GolmokWeather, and its hook-up to the level's unbound PostProcessVolume.

The Niagara rain system (NS_GolmokRain) does not exist yet, so the rain preset was invisible to the
player.  This is screen space on purpose: no asset to author, and it costs one full-screen pass.
"""

import unreal

from . import materials

RAIN_NAME = "M_GolmokRainScreen"
RAIN_PATH = f"{materials.MATERIAL_DIR}/{RAIN_NAME}"
STREAK_COLUMNS = 220.0  # streak columns across the screen
STREAK_GAIN = 0.16  # added brightness of a streak at full rain
HAZE_SHARE = 0.14  # share of grey haze mixed in at full rain

RAIN_HLSL = r"""
float rain = saturate(Rain);
float col = floor(UV.x * 220.0);
float speed = 7.0 + 3.0 * frac(sin(col * 91.7) * 4375.5);
float2 g = float2(UV.x * 220.0, UV.y * 5.0 - T * speed);
float2 c = floor(g);
float h = frac(sin(dot(c, float2(12.9898, 78.233))) * 43758.5453);
float f = frac(g.y);
float across = 1.0 - abs(frac(g.x) - 0.5) * 2.0;
float streak = step(1.0 - 0.16 * rain, h) * smoothstep(0.0, 0.15, f) * (1.0 - smoothstep(0.55, 1.0, f)) * across;
float2 g2 = float2((UV.x + UV.y * 0.05) * 70.0, UV.y * 2.5 - T * 9.0);
float2 c2 = floor(g2);
float h2 = frac(sin(dot(c2, float2(39.346, 11.135))) * 43758.5453);
float f2 = frac(g2.y);
float across2 = saturate(1.0 - abs(frac(g2.x) - 0.5) * 8.0);
float near = step(1.0 - 0.10 * rain, h2) * smoothstep(0.0, 0.1, f2) * (1.0 - smoothstep(0.4, 1.0, f2)) * across2;
float3 scene = lerp(Scene.rgb, float3(0.55, 0.58, 0.62), 0.14 * rain);
return scene + (streak * 0.16 + near * 0.12) * rain;
"""


def build_rain_material(overwrite=False):
    """M_GolmokRainScreen: post-process material (after tonemapping). overwrite=True rebuilds in place."""
    mel = materials._mel()
    if unreal.EditorAssetLibrary.does_asset_exist(RAIN_PATH):
        mat = unreal.EditorAssetLibrary.load_asset(RAIN_PATH)
        if not overwrite:
            return mat
        mel.delete_all_material_expressions(mat)
    else:
        mat, _ = materials._new_material(RAIN_NAME, False)
    mat.set_editor_property("material_domain", unreal.MaterialDomain.MD_POST_PROCESS)
    mat.set_editor_property("blendable_location", unreal.BlendableLocation.BL_SCENE_COLOR_AFTER_TONEMAPPING)

    scene = mel.create_material_expression(mat, unreal.MaterialExpressionSceneTexture, -700, 0)
    scene.set_editor_property("scene_texture_id", unreal.SceneTextureId.PPI_POST_PROCESS_INPUT0)
    uv = mel.create_material_expression(mat, unreal.MaterialExpressionScreenPosition, -700, 200)
    time = mel.create_material_expression(mat, unreal.MaterialExpressionTime, -700, 300)
    rain = materials._weather_param(mat, "RainIntensity", -700, 400)

    custom = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -350, 0)
    custom.set_editor_property("code", RAIN_HLSL)
    custom.set_editor_property("description", "GolmokRainScreen")
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    custom.set_editor_property("inputs", [materials._custom_input(n) for n in ("Scene", "UV", "T", "Rain")])
    mel.connect_material_expressions(scene, "Color", custom, "Scene")
    mel.connect_material_expressions(uv, "ViewportUV", custom, "UV")
    mel.connect_material_expressions(time, "", custom, "T")
    mel.connect_material_expressions(rain, "", custom, "Rain")
    mel.connect_material_property(custom, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    unreal.log(f"Built {RAIN_PATH}")
    return mat


def ensure_rain_screen():
    """Build the material and put it on the level's unbound PostProcessVolume (idempotent: the volume
    ends with exactly this one blendable).  Returns the volume, or None when the level has none."""
    if not hasattr(unreal, "get_editor_subsystem"):  # headless test stubs have no editor subsystems
        return None
    mat = build_rain_material(overwrite=True)
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    ppv = next(
        (a for a in eas.get_all_level_actors()
         if isinstance(a, unreal.PostProcessVolume) and a.get_editor_property("unbound")),
        None,
    )
    if ppv is None:
        unreal.log_warning("rain_screen: no unbound PostProcessVolume in the level - rain stays invisible")
        return None
    settings = ppv.get_editor_property("settings")
    blendables = unreal.WeightedBlendables()
    blendables.set_editor_property("array", [unreal.WeightedBlendable(1.0, mat)])
    settings.set_editor_property("weighted_blendables", blendables)
    ppv.set_editor_property("settings", settings)
    unreal.log(f"rain_screen: {RAIN_NAME} on post-process volume '{ppv.get_actor_label()}'")
    return ppv

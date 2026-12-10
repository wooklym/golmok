"""QA19: the materials of the rain you see in the street (UGolmokRainDropsSubsystem draws them).

    import golmok.rain_drops as r; r.ensure()

M_GolmokRainDrop moves thin streaks down around the camera, M_GolmokRainSplash opens rings on the ground.
Each instance carries three numbers (its place in a 20 m square, 0..1 twice, and when its cycle starts);
the place is fixed in the world and wraps round the camera.  How many show follows RainIntensity of
MPC_GolmokWeather.  The scalar GroundZ is set by the game.
"""

import unreal

from . import materials

FOLDER = "/Game/Golmok/Weather"
DROP = "M_GolmokRainDrop"
SPLASH = "M_GolmokRainSplash"
BOX_CM = 2000.0  # the same number as UGolmokRainDropsSubsystem::BoxCm
HEIGHT_CM = 1300.0
FALL_CM_S = 950.0
RING_SECONDS = 0.55

# Where an instance is drawn: the offset from where the component has it (Obj) to its place round the camera.
DROP_OFFSET_HLSL = f"""
float2 base = float2(D0, D1) * {BOX_CM};
float2 xy = Cam.xy + (frac((base - Cam.xy) / {BOX_CM}) - 0.5) * {BOX_CM};
float fall = frac(D2 + T * {FALL_CM_S / HEIGHT_CM});
float z = GroundZ + {HEIGHT_CM} * (1.0 - fall);
xy.x += fall * 90.0;
return float3(xy, z) - Obj;
"""
DROP_ALPHA_HLSL = """
float pick = frac(D0 * 7.31 + D1 * 3.17 + D2 * 5.03);
return pick < saturate(Rain) ? 0.30 : 0.0;
"""
SPLASH_OFFSET_HLSL = f"""
float turn = floor(D2 + T / {RING_SECONDS});
float2 base = frac(float2(D0, D1) + turn * float2(0.754877, 0.569840)) * {BOX_CM};
float2 xy = Cam.xy + (frac((base - Cam.xy) / {BOX_CM}) - 0.5) * {BOX_CM};
return float3(xy, GroundZ + 1.5) - Obj;
"""
# QA29-A: thinner, fainter rings - QA read the thick white rings as UI markers.
# QA31-C: softer, fainter rings with per-ring strength - QA still read them as chalk circles.
# QA32-B: raise strength to the middle - rings were barely visible in round 31 (reviewers B, C).
# QA32-E: band 0.07, no squaring, 0.30 - the soft wide band vanished on wet ground.
# QA35-C: band 0.10, 0.14 - when the rings do show they still read as chalk.
# QA39-B: 0.045 - still chalk at 0.14; a ring should only catch the eye as a glint.
# QA41-C: 0.018 - at 0.045 evaluators still saw white circles.
SPLASH_ALPHA_HLSL = f"""
float phase = frac(D2 + T / {RING_SECONDS});
float pick = frac(D0 * 5.71 + D1 * 9.13 + D2 * 2.39);
float r = length(UV - 0.5) * 2.0;
float ring = smoothstep(0.10, 0.0, abs(r - 0.15 - 0.8 * phase));
return pick < saturate(Rain) ? ring * (1.0 - phase) * (1.0 - phase) * (0.018 * (0.4 + 0.6 * pick)) : 0.0;
"""


def _build(name, offset_code, alpha_code, with_uv):
    mel = materials._mel()
    path = f"{FOLDER}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.EditorAssetLibrary.load_asset(path)
        mel.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, FOLDER, unreal.Material, unreal.MaterialFactoryNew()
        )
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    mat.set_editor_property("used_with_instanced_static_meshes", True)
    nodes = {}
    for k in range(3):
        node = mel.create_material_expression(
            mat, unreal.MaterialExpressionPerInstanceCustomData, -900, 150 * k
        )
        node.set_editor_property("data_index", k)
        nodes[f"D{k}"] = (node, "")
    nodes["T"] = (mel.create_material_expression(mat, unreal.MaterialExpressionTime, -900, 500), "")
    nodes["Cam"] = (
        mel.create_material_expression(mat, unreal.MaterialExpressionCameraPositionWS, -900, 600),
        "",
    )
    nodes["Obj"] = (
        mel.create_material_expression(mat, unreal.MaterialExpressionObjectPositionWS, -900, 700),
        "",
    )
    ground = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -900, 800)
    ground.set_editor_property("parameter_name", "GroundZ")
    ground.set_editor_property("default_value", 0.0)
    nodes["GroundZ"] = (ground, "")
    nodes["Rain"] = (materials._weather_param(mat, "RainIntensity", -900, 900), "")
    if with_uv:
        nodes["UV"] = (
            mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -900, 1000),
            "",
        )

    def custom(code, names, out_type, y):
        node = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -450, y)
        node.set_editor_property("code", code)
        node.set_editor_property("output_type", out_type)
        node.set_editor_property("inputs", [materials._custom_input(n) for n in names])
        for n in names:
            mel.connect_material_expressions(nodes[n][0], nodes[n][1], node, n)
        return node

    offset = custom(
        offset_code,
        ("D0", "D1", "D2", "T", "Cam", "Obj", "GroundZ"),
        unreal.CustomMaterialOutputType.CMOT_FLOAT3,
        0,
    )
    alpha = custom(
        alpha_code,
        ("D0", "D1", "D2", "T", "Rain") + (("UV",) if with_uv else ()),
        unreal.CustomMaterialOutputType.CMOT_FLOAT1,
        400,
    )
    colour = mel.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, -450, 800)
    colour.set_editor_property("constant", unreal.LinearColor(0.62, 0.66, 0.72, 1.0))
    mel.connect_material_property(colour, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.connect_material_property(alpha, "", unreal.MaterialProperty.MP_OPACITY)
    mel.connect_material_property(offset, "", unreal.MaterialProperty.MP_WORLD_POSITION_OFFSET)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def ensure():
    """Builds both materials again.  Returns their names."""
    if not hasattr(unreal, "AssetToolsHelpers"):  # headless test stubs
        return []
    _build(DROP, DROP_OFFSET_HLSL, DROP_ALPHA_HLSL, False)
    _build(SPLASH, SPLASH_OFFSET_HLSL, SPLASH_ALPHA_HLSL, True)
    unreal.log(f"rain_drops: built {DROP} and {SPLASH}")
    return [DROP, SPLASH]

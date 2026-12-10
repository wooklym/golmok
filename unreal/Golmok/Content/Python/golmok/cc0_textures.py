"""CC0 PBR textures (ambientCG, CC0 1.0) for the procedural materials: QA8-C.

The JPGs live under Content/Golmok/Textures/src (sources and licence: Content/Golmok/Textures/ATTRIBUTION.md).
Per material two files: <name>_color.jpg (sRGB base colour) and <name>_nr.jpg (R, G: OpenGL normal x, y;
B: roughness; linear). They are imported again on every call, like the sign atlas, so the .uasset files are
generated and stay out of git.

    import golmok.cc0_textures as t; t.color("brick"); t.nr("brick")
"""

import os

import unreal

TEX_DIR = "/Game/Golmok/Textures"
SRC_DIR = "Golmok/Textures/src"  # under Content
NAMES = (
    "asphalt", "brick", "plaster", "concrete", "tiles", "wood", "paving",
    "walltile", "painted", "stained", "corrugated"
)
# Mean linear base colour of each texture: the shaders divide by it, so a texture only adds detail around 1.0
# and the tint (building colour, orthophoto) keeps its brightness.
MEAN = {
    "asphalt": (0.195, 0.195, 0.195),
    "brick": (0.392, 0.170, 0.127),
    "plaster": (0.680, 0.653, 0.630),
    "concrete": (0.482, 0.482, 0.482),
    "tiles": (0.458, 0.351, 0.255),
    "wood": (0.330, 0.199, 0.113),
    "paving": (0.274, 0.263, 0.247),
    "walltile": (0.943, 0.942, 0.941),
    "painted": (0.515, 0.519, 0.496),
    "stained": (0.107, 0.096, 0.085),
    "corrugated": (0.322, 0.329, 0.342),
}
# Real size of one texture repeat in metres (u, v), estimated from the pattern (17 brick courses, 6 tiles, 16 paving courses, 8 wall tiles).
TILE_M = {
    "asphalt": (2.0, 2.0),
    "brick": (1.28, 1.28),
    "plaster": (2.5, 2.5),
    "concrete": (4.0, 2.0),
    "tiles": (1.8, 1.8),
    "wood": (2.0, 2.0),
    "paving": (1.6, 1.6),
    "walltile": (1.2, 1.2),
    "painted": (3.0, 1.5),
    "stained": (2.5, 2.5),
    "corrugated": (1.6, 1.6),  # QA66-A: 20 ribs per repeat, 8 cm a rib
}
FALLBACK_COLOR = "/Engine/EngineResources/DefaultTexture.DefaultTexture"
FALLBACK_NR = "/Engine/EngineResources/Gray.Gray"  # flat normal (0.5, 0.5), roughness 0.5


def asset_name(name, kind):
    """Pure: T_CC0_<name>_<kind> for kind "color" or "nr"."""
    if name not in NAMES or kind not in ("color", "nr"):
        raise ValueError(f"cc0_textures: unknown texture {name!r} / {kind!r}")
    return f"T_CC0_{name}_{kind}"


def _import(name, kind):
    fallback = FALLBACK_COLOR if kind == "color" else FALLBACK_NR
    jpg = os.path.join(unreal.Paths.project_content_dir(), SRC_DIR, f"{name}_{kind}.jpg")
    if not os.path.isfile(jpg):
        unreal.log_warning(f"cc0_textures: {jpg} missing - flat {name}")
        return unreal.EditorAssetLibrary.load_asset(fallback)
    asset = asset_name(name, kind)
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", jpg)
    task.set_editor_property("destination_path", TEX_DIR)
    task.set_editor_property("destination_name", asset)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    tex = unreal.EditorAssetLibrary.load_asset(f"{TEX_DIR}/{asset}")
    if tex is None:
        unreal.log_warning(f"cc0_textures: import of {jpg} failed - flat {name}")
        return unreal.EditorAssetLibrary.load_asset(fallback)
    if kind == "nr":
        tex.set_editor_property("srgb", False)
        unreal.EditorAssetLibrary.save_loaded_asset(tex)
    return tex


def color(name):
    """Base colour texture (sRGB) of `name`; the engine default texture when the JPG is missing."""
    return _import(name, "color")


def nr(name):
    """Normal (R, G, OpenGL) + roughness (B) texture of `name`, linear; flat grey when the JPG is missing."""
    return _import(name, "nr")


def texture_object(mat, name, kind, x, y):
    """A TextureObject node for the texture, with the sampler type its import settings need."""
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionTextureObject, x, y)
    tex = color(name) if kind == "color" else nr(name)
    node.set_editor_property("texture", tex)
    linear = kind == "nr" and tex is not None and tex.get_name().startswith("T_CC0_")
    node.set_editor_property(
        "sampler_type",
        unreal.MaterialSamplerType.SAMPLERTYPE_LINEAR_COLOR if linear else unreal.MaterialSamplerType.SAMPLERTYPE_COLOR,
    )
    return node


def custom_output(name):
    """An extra float3 output of a Custom node (FCustomOutput has no keyword constructor, like FCustomInput)."""
    out = unreal.CustomOutput()
    out.set_editor_property("output_name", name)
    out.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    return out


# QA8-D: textured surfaces for the shop and the alley props. Material instance name -> texture; the instance's
# "Color" parameter stays the tint (the texture only adds detail around its mean colour).
SURFACES = {
    "MI_Shop_floor": "tiles",
    "MI_Shop_wall": "plaster",
    "MI_Shop_wood": "wood",
    "MI_Shop_counter_top": "concrete",  # QA51-B: the flat counter top read as an untextured face
    "MI_Shop_roof": "concrete",
    "MI_Prop_curb": "concrete",
    "MI_Prop_pole": "concrete",
}
SURFACE_DIR = "/Game/Golmok/Materials/Props"
# Box projection by the dominant axis of the world normal (the props are axis-aligned boxes and cylinders).
# WP in cm; TILE_U / TILE_V (cm) and MEAN_RGB are written into the text by surface_code().
SURFACE_HLSL = r"""
float3 n = normalize(VN);
float3 a = abs(n);
float sx = step(a.y, a.x) * step(a.z, a.x);
float sy = (1.0 - sx) * step(a.z, a.y);
float sz = 1.0 - sx - sy;
float2 uv = (sx * float2(WP.y, -WP.z) + sy * float2(WP.x, -WP.z) + sz * WP.xy) / float2(TILE_U, TILE_V);
float3 c = Texture2DSample(C, CSampler, uv).rgb;
float3 nr = Texture2DSample(N, NSampler, uv).rgb;
float3 T = sx * float3(0.0, 1.0, 0.0) + (1.0 - sx) * float3(1.0, 0.0, 0.0);
float3 B = sz * float3(0.0, -1.0, 0.0) + (1.0 - sz) * float3(0.0, 0.0, 1.0);
Nrm = normalize(n + (T * (nr.x * 2.0 - 1.0) + B * (nr.y * 2.0 - 1.0)) * 0.8);
// QA44-C: grime near the ground (the lowest 1.4 m) and rain (MPC_GolmokWeather Wetness); QA45-C: 0.45, 0.30 did not show
float low = 1.0 - saturate(WP.z / 140.0);
float3 col = c / float3(MEAN_RGB) * Tint.rgb * (1.0 - 0.45 * low * low) * lerp(1.0, 0.62, Wet * 0.8);
float rough = lerp(lerp(0.35, 1.0, nr.z), 0.30, Wet * 0.7);
return float4(col, rough);
"""
_surface_cache = {}


def surface_code(name):
    """Pure: SURFACE_HLSL with the tile size (cm) and mean colour of `name` written in."""
    if name not in NAMES:
        raise ValueError(f"cc0_textures: unknown texture {name!r}")
    u, v = TILE_M[name]
    mean = ", ".join(f"{x:.3f}" for x in MEAN[name])
    return (
        SURFACE_HLSL.replace("TILE_U", f"{u * 100.0:.1f}").replace("TILE_V", f"{v * 100.0:.1f}").replace("MEAN_RGB", mean)
    )


def surface_material(name):
    """M_CC0_<name> under Materials/Props: the texture box-projected in world space, tinted by the vector
    parameter "Color" (the same parameter name as the engine's BasicShapeMaterial). Rebuilt once per session."""
    if name in _surface_cache:
        return _surface_cache[name]
    mel = unreal.MaterialEditingLibrary
    eal = unreal.EditorAssetLibrary
    asset = f"M_CC0_{name}"
    path = f"{SURFACE_DIR}/{asset}"
    if eal.does_asset_exist(path):
        mat = eal.load_asset(path)
        mel.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            asset, SURFACE_DIR, unreal.Material, unreal.MaterialFactoryNew()
        )
    wp = mel.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -900, -100)
    vn = mel.create_material_expression(mat, unreal.MaterialExpressionVertexNormalWS, -900, 50)
    tint = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -900, 200)
    tint.set_editor_property("parameter_name", "Color")
    tint.set_editor_property("default_value", unreal.LinearColor(1.0, 1.0, 1.0, 1.0))
    custom = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -550, 0)
    custom.set_editor_property("code", surface_code(name))
    custom.set_editor_property("description", f"GolmokCC0_{name}")
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT4)
    inputs = []
    for pin in ("WP", "VN", "Tint", "C", "N", "Wet"):
        ci = unreal.CustomInput()
        ci.set_editor_property("input_name", pin)
        inputs.append(ci)
    custom.set_editor_property("inputs", inputs)
    custom.set_editor_property("additional_outputs", [custom_output("Nrm")])
    mel.connect_material_expressions(wp, "", custom, "WP")
    mel.connect_material_expressions(vn, "", custom, "VN")
    mel.connect_material_expressions(tint, "", custom, "Tint")
    from golmok import materials as gm

    mel.connect_material_expressions(gm._weather_param(mat, "Wetness", -900, 600), "", custom, "Wet")
    mel.connect_material_expressions(texture_object(mat, name, "color", -900, 350), "", custom, "C")
    mel.connect_material_expressions(texture_object(mat, name, "nr", -900, 480), "", custom, "N")
    rgb = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -250, -60)
    alpha = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -250, 80)
    for ch in ("r", "g", "b", "a"):
        rgb.set_editor_property(ch, ch != "a")
        alpha.set_editor_property(ch, ch == "a")
    mel.connect_material_expressions(custom, "", rgb, "")
    mel.connect_material_expressions(custom, "", alpha, "")
    mel.connect_material_property(rgb, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(alpha, "", unreal.MaterialProperty.MP_ROUGHNESS)
    # QA68-C: 0 = as before; the shutter instance sets it
    metal = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -250, 220)
    metal.set_editor_property("parameter_name", "Metallic")
    metal.set_editor_property("default_value", 0.0)
    mel.connect_material_property(metal, "", unreal.MaterialProperty.MP_METALLIC)
    mel.connect_material_property(custom, "Nrm", unreal.MaterialProperty.MP_NORMAL)
    mat.set_editor_property("tangent_space_normal", False)
    mel.recompile_material(mat)
    eal.save_loaded_asset(mat)
    _surface_cache[name] = mat
    return mat


def surface_parent(instance_name):
    """The textured parent material for a prop material instance, or None when it stays a flat colour.
    None too when building the material fails: a flat colour is better than no prop."""
    name = SURFACES.get(instance_name)
    if name is None:
        return None
    try:
        return surface_material(name)
    except Exception as exc:  # noqa: BLE001
        unreal.log_warning(f"cc0_textures: surface material {name} failed: {exc}")
        return None

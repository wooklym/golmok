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
NAMES = ("asphalt", "brick", "plaster", "concrete", "tiles", "wood")
# Mean linear base colour of each texture: the shaders divide by it, so a texture only adds detail around 1.0
# and the tint (building colour, orthophoto) keeps its brightness.
MEAN = {
    "asphalt": (0.195, 0.195, 0.195),
    "brick": (0.392, 0.170, 0.127),
    "plaster": (0.680, 0.653, 0.630),
    "concrete": (0.482, 0.482, 0.482),
    "tiles": (0.458, 0.351, 0.255),
    "wood": (0.330, 0.199, 0.113),
}
# Real size of one texture repeat in metres (u, v), estimated from the pattern (17 brick courses, 6 tiles).
TILE_M = {
    "asphalt": (2.0, 2.0),
    "brick": (1.28, 1.28),
    "plaster": (2.5, 2.5),
    "concrete": (4.0, 2.0),
    "tiles": (1.8, 1.8),
    "wood": (2.0, 2.0),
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

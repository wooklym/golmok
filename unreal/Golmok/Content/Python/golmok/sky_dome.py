"""Overcast sky dome (QA73): a big sphere with a CC0 sky photo on the inside, shown for the overcast preset."""

import os

import unreal

TAG = "GolmokSkyDome"
TEX_DIR = "/Game/Golmok/Textures"
TEX_NAME = "T_CC0_sky_overcast"
SRC = "Golmok/Textures/src/sky_overcast.jpg"
MAT_DIR = "/Game/Golmok/Materials"
MAT_NAME = "M_GolmokSkyDome"
BRIGHTNESS = 1.0


def texture():
    """Import the overcast sky photo as a texture asset, or return None when the source file is missing."""
    jpg = os.path.join(unreal.Paths.project_content_dir(), SRC)
    if not os.path.isfile(jpg):
        unreal.log_warning(f"{TAG}: {jpg} missing - no sky texture")
        return None
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", jpg)
    task.set_editor_property("destination_path", TEX_DIR)
    task.set_editor_property("destination_name", TEX_NAME)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    return unreal.EditorAssetLibrary.load_asset(f"{TEX_DIR}/{TEX_NAME}")


def material(tex):
    """Create the unlit two-sided sky material: texture RGB times a Brightness scalar into emissive color."""
    path = f"{MAT_DIR}/{MAT_NAME}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        unreal.EditorAssetLibrary.delete_asset(path)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    mat = tools.create_asset(MAT_NAME, MAT_DIR, unreal.Material, unreal.MaterialFactoryNew())
    mel = unreal.MaterialEditingLibrary
    sample = mel.create_material_expression(mat, unreal.MaterialExpressionTextureSample, -600, 0)
    sample.set_editor_property("texture", tex)
    gain = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -600, 250)
    gain.set_editor_property("parameter_name", "Brightness")
    gain.set_editor_property("default_value", BRIGHTNESS)
    mul = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 0)
    mel.connect_material_expressions(sample, "RGB", mul, "A")
    mel.connect_material_expressions(gain, "", mul, "B")
    mel.connect_material_property(mul, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mat.set_editor_property("shading_model", unreal.MaterialShadingModel.MSM_UNLIT)
    mat.set_editor_property("two_sided", True)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat

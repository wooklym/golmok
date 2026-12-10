"""The fictional alley of the game, built from a CC0 modular kit (QA15).

The owner decided on 2026-12-08 that the alley does not have to reproduce the real place, so the level
/Game/Golmok/Maps/L_Alley is a made-up lane: real window, door, brick and cornice geometry from the
Quaternius "Downtown City MegaKit [Standard]" (CC0 1.0, see Content/Golmok/Kit/ATTRIBUTION.md) set along
the walk path of Config/Golmok/discoveries.json, so every discovery spot, look point and the corner shop
keep their coordinates.  The kit itself is not in git: tools/ue/add-kit.sh checks the zip's sha256,
unpacks it and calls run() here, which imports the meshes into /Game/GolmokLocal/Kit/Downtown (local,
always cooked), makes the materials and builds the level.

The pure functions (simplify, offset, chunks, in_opening) are tested without the editor in
tools/tests/test_kit_alley.py.
"""

import math
import os
import random
import traceback

import unreal

ZIP_NAME = "Downtown City MegaKit[Standard].zip"
ZIP_BYTES = 234753092
ZIP_SHA256 = "5b1a945576d54cdbb4ccc9c3d52711e6d530da74c74c586407ecc28b165335da"
KIT_PAGE = "https://quaternius.itch.io/downtown-city-megakit"
FBX_FOLDER = os.path.join("Exports", "FBX (Unreal Engine)")
TEX_FOLDER = "Textures"
ROOT = "/Game/GolmokLocal/Kit/Downtown"
MESH = ROOT + "/Meshes"
TEX = ROOT + "/Tex"
MAT = ROOT + "/Mat"
LEVEL = "/Game/Golmok/Maps/L_Alley"
TAG = "GolmokKit"
HALF = 300.0  # half the lane width (cm): a 6 m lane
SEED = 20261208
GROUND_TINT = (0.36, 0.36, 0.38)  # QA25-A: 밤에 빛 웅덩이가 보이게 밝힘
_src = {"tex": ""}  # where the unpacked kit's Textures folder is; set by run()


def say(*a):
    unreal.log("kit_alley: " + " ".join(str(x) for x in a))


# ---------------------------------------------------------------- pure geometry
def simplify(points, tol):
    """Douglas-Peucker."""
    if len(points) < 3:
        return list(points)
    (ax, ay), (bx, by) = points[0], points[-1]
    length = math.hypot(bx - ax, by - ay) or 1.0
    worst, at = 0.0, 0
    for i in range(1, len(points) - 1):
        px, py = points[i]
        d = abs((bx - ax) * (ay - py) - (ax - px) * (by - ay)) / length
        if d > worst:
            worst, at = d, i
    if worst <= tol:
        return [points[0], points[-1]]
    return simplify(points[: at + 1], tol)[:-1] + simplify(points[at:], tol)


def offset(points, h):
    """The polyline moved h to the left (mitre joints)."""
    out = []
    n = len(points)
    for i in range(n):
        dirs = []
        if i > 0:
            dirs.append((points[i][0] - points[i - 1][0], points[i][1] - points[i - 1][1]))
        if i < n - 1:
            dirs.append((points[i + 1][0] - points[i][0], points[i + 1][1] - points[i][1]))
        norms = []
        for dx, dy in dirs:
            ln = math.hypot(dx, dy)
            norms.append((-dy / ln, dx / ln))
        if len(norms) == 1:
            nx, ny = norms[0]
            out.append((points[i][0] + nx * h, points[i][1] + ny * h))
        else:
            mx, my = norms[0][0] + norms[1][0], norms[0][1] + norms[1][1]
            ml = math.hypot(mx, my)
            mx, my = mx / ml, my / ml
            cos_half = mx * norms[0][0] + my * norms[0][1]
            out.append((points[i][0] + mx * h / cos_half, points[i][1] + my * h / cos_half))
    return out


def chunks(n, rng):
    """Split n modules into buildings of 3-6 modules (a short run stays whole)."""
    out = []
    while n > 0:
        if n <= 6:
            out.append(n)
            break
        size = rng.choice([3, 4, 4, 5, 5, 6])
        if n - size < 3:
            size = n - 3
        out.append(size)
        n -= size
    return out


# ---------------------------------------------------------------- materials
# name: (base, orm, normal, tint, kind)
MATS = {
    "MI_Asphalt": ("T_Concrete_Asphalt_BaseColor", "T_Concrete_ORM", "T_Concrete_Normal", (0.38, 0.38, 0.4), "pbr"),
    "MI_Concrete": ("T_Concrete_BaseColor", "T_Concrete_ORM", "T_Concrete_Normal", (1, 1, 1), "pbr"),
    "MI_Dirt": ("T_Dirt_BaseColor", "T_Dirt_ORM", None, (1, 1, 1), "pbr"),
    "MI_InteriorFloor": ("T_MarbleFloor_BaseColor", "T_MarbleFloor_ORM", "T_MarbleFloor_Normal", (1, 1, 1), "pbr"),
    "MI_InteriorRoof": ("T_Concrete_BaseColor", "T_Concrete_ORM", "T_Concrete_Normal", (1, 1, 1), "pbr"),
    "MI_InteriorWall": ("T_Concrete_BaseColor", "T_Concrete_ORM", "T_Concrete_Normal", (0.25, 0.25, 0.25), "pbr"),
    "MI_Ornaments": ("T_Ornaments_BaseColor", "T_Ornaments_ORM", "T_Ornaments_Normal", (1, 1, 1), "pbr"),
    "MI_RedBrick": ("T_RedBrick_BaseColor", "T_RedBrick_ORM", "T_RedBrick_Normal", (1, 1, 1), "pbr"),
    "MI_RedBrick_Pale": ("T_RedBrick_BaseColor", "T_RedBrick_ORM", "T_RedBrick_Normal", (1.5, 1.35, 1.2), "pbr"),
    "MI_Roof_Slate": ("T_RoofSlate_BaseColor", "T_RoofSlate_ORM", "T_RoofSlate_Normal", (1, 1, 1), "pbr"),
    "MI_Trim": ("T_Trim_BaseColor", "T_Trim_ORM", "T_Trim_Normal", (1, 1, 1), "pbr"),
    "MI_Trim_Dark": ("T_Trim_BaseColor", "T_Trim_ORM", "T_Trim_Normal", (0.22, 0.22, 0.24), "pbr"),
    "MI_Trim_Green": ("T_Trim_BaseColor", "T_Trim_ORM", "T_Trim_Normal", (0.3, 0.5, 0.38), "pbr"),
    "MI_Trim_MetalConcrete": ("T_MetalConcrete_BaseColor", "T_MetalConcrete_ORM", "T_MetalConcrete_Normal", (1, 1, 1), "pbr"),
    "MI_StreetDecals": ("T_Street_Decals", None, None, (1, 1, 1), "decal"),
    "MI_Glass": (None, None, None, (0.02, 0.025, 0.03), "glass"),
    "MI_FakeInterior": ("T_lit_interior_1", None, None, (1, 1, 1), "room"),
    "MI_FakeInterior_1": ("T_lit_interior_1", None, None, (1, 1, 1), "room"),
    "MI_FakeInterior_2": ("T_lit_interior_2", None, None, (1, 1, 1), "room"),
    "MI_FakeInterior_3": ("T_lit_interior_1", None, None, (1, 1, 1), "room"),
    "MI_FakeInterior_4": ("T_dark_interior", None, None, (1, 1, 1), "room"),
}
# variants of a slot: name -> tint (a material instance each)
BRICK_TINTS = {"red": (1, 1, 1), "brown": (0.78, 0.64, 0.52), "dark": (0.5, 0.45, 0.45), "cream": (1.7, 1.55, 1.3),
               "grey": (1.05, 1.15, 1.25), "ochre": (1.5, 1.2, 0.75)}
# QA37-A: walls that are not brick: (cc0 texture, tint); QA38-A: no floor tiles on walls
# QA44-B: facade tiles, cracked paint and stained concrete join the plaster
WALL_LOOKS = [("plaster", (0.86, 0.80, 0.66)), ("walltile", (0.80, 0.78, 0.70)),
              ("painted", (0.80, 0.62, 0.52)), ("walltile", (0.52, 0.62, 0.60)),
              ("concrete", (0.50, 0.50, 0.48)), ("painted", (0.72, 0.74, 0.70))]
# QA38-A: the stone panels of a ground floor (slot MI_Trim), tinted per building; QA39-C: sage and stone lighter
BASE_TINTS = {"stone": (1.05, 1.00, 0.92), "grey": (0.70, 0.72, 0.75), "cream": (1.15, 1.10, 1.00),
              "rose": (1.00, 0.80, 0.72), "sage": (0.85, 0.90, 0.84), "slate": (0.50, 0.52, 0.56)}
# QA45-B: the ground floor wears a cc0 surface: name -> (texture, colour)
BASE_LOOKS = {"stone": ("plaster", (0.62, 0.58, 0.50)), "grey": ("concrete", (0.45, 0.46, 0.48)),
              "cream": ("painted", (0.70, 0.66, 0.56)), "rose": ("painted", (0.62, 0.46, 0.40)),
              "sage": ("walltile", (0.48, 0.54, 0.46)), "slate": ("walltile", (0.30, 0.32, 0.35))}
FRAME_TINTS = {"green": (0.3, 0.5, 0.38), "navy": (0.2, 0.27, 0.5), "wine": (0.5, 0.17, 0.18), "mustard": (0.75, 0.55, 0.16),
               "teal": (0.16, 0.45, 0.48), "black": (0.12, 0.12, 0.13), "white": (1.1, 1.08, 1.0)}
SIGN_BG = [(0.07, 0.25, 0.17), (0.55, 0.09, 0.08), (0.08, 0.16, 0.4), (0.75, 0.6, 0.12), (0.9, 0.88, 0.8), (0.1, 0.1, 0.11),
           (0.85, 0.4, 0.1), (0.15, 0.4, 0.42)]


def texture(name):
    path = f"{TEX}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        return unreal.EditorAssetLibrary.load_asset(path)
    src = None
    for folder in (os.path.join(_src['tex'], "Unreal-Normals"), _src['tex']):
        for ext in (".png", ".jpg"):
            cand = os.path.join(folder, name + ext)
            if src is None and os.path.isfile(cand):
                src = cand
    if src is None:
        say("no texture", name)
        return None
    t = unreal.AssetImportTask()
    t.set_editor_property("filename", src)
    t.set_editor_property("destination_path", TEX)
    t.set_editor_property("destination_name", name)
    t.set_editor_property("automated", True)
    t.set_editor_property("replace_existing", True)
    t.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([t])
    tex = unreal.EditorAssetLibrary.load_asset(path)
    if name.endswith("_ORM"):
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_MASKS)
    if name.endswith("_Normal"):
        tex.set_editor_property("srgb", False)
        tex.set_editor_property("compression_settings", unreal.TextureCompressionSettings.TC_NORMALMAP)
    unreal.EditorAssetLibrary.save_loaded_asset(tex)
    return tex


def sample(mat, tex, x, y, kind, uv=None):
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionTextureSample, x, y)
    node.set_editor_property("texture", tex)
    node.set_editor_property("sampler_type", kind)
    if uv is not None:
        unreal.MaterialEditingLibrary.connect_material_expressions(uv, "", node, "UVs")
    return node


def const3(mat, rgb, x, y):
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionConstant3Vector, x, y)
    node.set_editor_property("constant", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0))
    return node


def const1(mat, v, x, y):
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionConstant, x, y)
    node.set_editor_property("r", v)
    return node


def new_material(mname):
    path = f"{MAT}/{mname}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mat = unreal.EditorAssetLibrary.load_asset(path)
        unreal.MaterialEditingLibrary.delete_all_material_expressions(mat)
        return mat
    return unreal.AssetToolsHelpers.get_asset_tools().create_asset(mname, MAT, unreal.Material, unreal.MaterialFactoryNew())


def material(name, world_uv=False, mname=None):
    base, orm, normal, tint, kind = MATS[name]
    mat = new_material(mname or "M_Kit_" + name[3:])
    MP = unreal.MaterialProperty
    S = unreal.MaterialSamplerType
    if kind == "glass":
        mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_TRANSLUCENT)
        mat.set_editor_property("translucency_lighting_mode", unreal.TranslucencyLightingMode.TLM_SURFACE_PER_PIXEL_LIGHTING)
        unreal.MaterialEditingLibrary.connect_material_property(const3(mat, tint, -300, 0), "", MP.MP_BASE_COLOR)
        unreal.MaterialEditingLibrary.connect_material_property(const1(mat, 0.2, -300, 150), "", MP.MP_OPACITY)
        unreal.MaterialEditingLibrary.connect_material_property(const1(mat, 0.06, -300, 250), "", MP.MP_ROUGHNESS)
        unreal.MaterialEditingLibrary.connect_material_property(const1(mat, 1.0, -300, 350), "", MP.MP_SPECULAR)
    else:
        uv = None
        if world_uv:  # the ground: one texture repeat every 6 m of world XY
            wp = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -1200, 0)
            mask = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -1050, 0)
            mask.set_editor_property("r", True)
            mask.set_editor_property("g", True)
            mask.set_editor_property("b", True)
            mask.set_editor_property("a", False)
            unreal.MaterialEditingLibrary.connect_material_expressions(wp, "", mask, "")
            # height joins both axes, so the upright faces of a kerb get texture too instead of stretched lines
            uv = custom(mat, "return float2(P.x + P.z, P.y + P.z) / 600.0;", [("P", mask, "")],
                        unreal.CustomMaterialOutputType.CMOT_FLOAT2, -900, 0)
            ground_p = mask  # QA40-A: the world position, kept for the repair-slab patch below
        col = sample(mat, texture(base), -600, 0, S.SAMPLERTYPE_COLOR, uv)
        mul = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 0)
        tint_node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -600, 250)
        tint_node.set_editor_property("parameter_name", "Tint")
        tint_node.set_editor_property("default_value", unreal.LinearColor(tint[0], tint[1], tint[2], 1.0))
        unreal.MaterialEditingLibrary.connect_material_expressions(col, "RGB", mul, "A")
        unreal.MaterialEditingLibrary.connect_material_expressions(tint_node, "RGB", mul, "B")
        unreal.MaterialEditingLibrary.connect_material_property(mul, "", MP.MP_BASE_COLOR)
        if kind == "decal":
            mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
            unreal.MaterialEditingLibrary.connect_material_property(col, "A", MP.MP_OPACITY_MASK)
            unreal.MaterialEditingLibrary.connect_material_property(const1(mat, 0.7, -300, 300), "", MP.MP_ROUGHNESS)
        elif kind == "room":
            em = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionMultiply, -300, 300)
            glow = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -600, 400)
            glow.set_editor_property("parameter_name", "Glow")
            glow.set_editor_property("default_value", 0.3)
            unreal.MaterialEditingLibrary.connect_material_expressions(col, "RGB", em, "A")
            unreal.MaterialEditingLibrary.connect_material_expressions(glow, "", em, "B")
            unreal.MaterialEditingLibrary.connect_material_property(em, "", MP.MP_EMISSIVE_COLOR)
            unreal.MaterialEditingLibrary.connect_material_property(const1(mat, 0.9, -300, 500), "", MP.MP_ROUGHNESS)
        else:
            o = sample(mat, texture(orm), -600, 500, S.SAMPLERTYPE_MASKS, uv) if orm else None
            if o is not None:
                unreal.MaterialEditingLibrary.connect_material_property(o, "R", MP.MP_AMBIENT_OCCLUSION)
                unreal.MaterialEditingLibrary.connect_material_property(o, "B", MP.MP_METALLIC)
            n = sample(mat, texture(normal), -600, 800, S.SAMPLERTYPE_NORMAL, uv) if normal else None
            # QA43-C: paving blocks, one repeat every 1.6 m of world XY
            if world_uv and mname == "M_Kit_Ground":
                from golmok import cc0_textures
                uv2 = custom(mat, "return P.xy / 160.0;", [("P", ground_p, "")],
                             unreal.CustomMaterialOutputType.CMOT_FLOAT2, -900, 1700)
                pave = sample(mat, cc0_textures.color("paving"), -600, 1700, S.SAMPLERTYPE_COLOR, uv2)
                pnr = sample(mat, cc0_textures.nr("paving"), -600, 1900, S.SAMPLERTYPE_LINEAR_COLOR, uv2)
                base_node = custom(mat, GROUND_PAVE_HLSL,
                                   [("Pave", pave, "RGB"), ("Stain", noise(mat, 0.008, -900, 2000), "")],
                                   unreal.CustomMaterialOutputType.CMOT_FLOAT3, -300, 1700)
                pn = custom(mat, PAVE_NORMAL_HLSL, [("NR", pnr, "RGB")],
                            unreal.CustomMaterialOutputType.CMOT_FLOAT3, -300, 1900)
                weather(mat, base_node, o, pn, ground=True, rough=(pnr, "B"), normal_out="")
            else:
                weather(mat, mul, o, n, ground=world_uv)
    mat.set_editor_property("used_with_nanite", kind != "glass")  # Nanite cannot draw translucent glass
    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


WEATHER_HLSL = """
// QA16: MPC_GolmokWeather. Wet surfaces darken and turn glossy; on the ground PuddleAmount opens puddles
// where a slow noise is high, and a second, slower noise breaks the repeat of the texture.
float3 c = Base * lerp(0.84, 1.08, Macro);
c *= lerp(1.0, 0.55, Wet);
float r = lerp(Rough, WetRough, Wet * 0.85);
float edge = 1.0 - 0.3 * Puddle;
float p = smoothstep(edge - 0.07, edge, Noise) * saturate(Puddle * 4.0);
c = lerp(c, c * 0.6, p);
r = lerp(r, 0.05, p);
return float4(c, r);
"""
PUDDLE_NORMAL_HLSL = """
float edge = 1.0 - 0.3 * Puddle;
float p = smoothstep(edge - 0.07, edge, Noise) * saturate(Puddle * 4.0);
return normalize(lerp(Nrm, float3(0.0, 0.0, 1.0), p));
"""
GROUND_PAVE_HLSL = """
// QA43-H: 0.15, at 0.20 the alley was too bright
// QA43-C: paving blocks; the texture only adds detail around its mean
// QA44-D: 0.115 (0.15 washed out at noon) and broad stains from a slow noise
float stain = lerp(0.62, 1.0, smoothstep(0.25, 0.60, Stain));
return Pave / float3(0.274, 0.263, 0.247) * float3(0.115, 0.115, 0.11) * stain;
"""
PAVE_NORMAL_HLSL = """
// QA43-C: R, G hold an OpenGL normal; the engine wants green flipped
float2 xy = NR.rg * 2.0 - 1.0;
return normalize(float3(xy.x, -xy.y, 1.0));
"""


def custom(mat, code, inputs, out_type, x, y):
    """A Custom HLSL node; inputs is a list of (name, node, output name)."""
    from golmok import materials as gm

    node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionCustom, x, y)
    node.set_editor_property("code", code)
    node.set_editor_property("output_type", out_type)
    node.set_editor_property("inputs", [gm._custom_input(name) for name, _, _ in inputs])
    for name, src, out in inputs:
        unreal.MaterialEditingLibrary.connect_material_expressions(src, out, node, name)
    return node


def noise(mat, scale, x, y):
    node = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionNoise, x, y)
    node.set_editor_property("scale", scale)
    node.set_editor_property("levels", 3)
    node.set_editor_property("output_min", 0.0)
    node.set_editor_property("output_max", 1.0)
    return node


def weather(mat, base, orm, normal, ground, rough=None, normal_out="RGB"):
    """Base colour and roughness of a pbr kit material with the rain of MPC_GolmokWeather in it (QA16).
    Walls only get wet; the ground (world UVs) also gets puddles and a slow change of tone.
    QA43-B: rough is an optional (node, output name) that replaces the ORM green channel; normal_out names
    the output of the normal node."""
    from golmok import materials as gm

    mel = unreal.MaterialEditingLibrary
    MP = unreal.MaterialProperty
    wet = gm._weather_param(mat, "Wetness", -900, 1100)
    puddle = gm._weather_param(mat, "PuddleAmount", -900, 1200) if ground else const1(mat, 0.0, -900, 1200)
    slow = noise(mat, 0.0035, -900, 1300) if ground else const1(mat, 0.0, -900, 1300)
    macro = noise(mat, 0.0011, -900, 1400) if ground else const1(mat, 0.5, -900, 1400)
    if rough is None:
        rough = (orm, "G") if orm is not None else (const1(mat, 0.8, -900, 1500), "")
    out = custom(mat, WEATHER_HLSL, [("Base", base, ""), ("Rough", rough[0], rough[1]), ("Wet", wet, ""), ("Puddle", puddle, ""),
                                     ("Noise", slow, ""), ("Macro", macro, ""),
                                     ("WetRough", const1(mat, 0.14 if ground else 0.32, -900, 1600), "")],
                 unreal.CustomMaterialOutputType.CMOT_FLOAT4, -250, 1100)
    rgb = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -100, 1050)
    alpha = mel.create_material_expression(mat, unreal.MaterialExpressionComponentMask, -100, 1200)
    for ch in "rgba":
        rgb.set_editor_property(ch, ch != "a")
        alpha.set_editor_property(ch, ch == "a")
    mel.connect_material_expressions(out, "", rgb, "")
    mel.connect_material_expressions(out, "", alpha, "")
    mel.connect_material_property(rgb, "", MP.MP_BASE_COLOR)
    mel.connect_material_property(alpha, "", MP.MP_ROUGHNESS)
    if normal is not None:
        if ground:
            flat = custom(mat, PUDDLE_NORMAL_HLSL, [("Nrm", normal, normal_out), ("Puddle", puddle, ""),
                                                     ("Noise", slow, "")],
                          unreal.CustomMaterialOutputType.CMOT_FLOAT3, -250, 1400)
            mel.connect_material_property(flat, "", MP.MP_NORMAL)
        else:
            mel.connect_material_property(normal, normal_out, MP.MP_NORMAL)


def instance(name, parent, tint=None, scalars=None, vectors=None):
    path = f"{MAT}/{name}"
    if unreal.EditorAssetLibrary.does_asset_exist(path):
        mi = unreal.EditorAssetLibrary.load_asset(path)
    else:
        mi = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, MAT, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    unreal.MaterialEditingLibrary.set_material_instance_parent(mi, parent)
    if tint is not None:
        unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(mi, "Tint", unreal.LinearColor(tint[0], tint[1], tint[2], 1.0))
    for k, v in (scalars or {}).items():
        unreal.MaterialEditingLibrary.set_material_instance_scalar_parameter_value(mi, k, v)
    for k, v in (vectors or {}).items():
        unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(v[0], v[1], v[2], 1.0))
    unreal.EditorAssetLibrary.save_loaded_asset(mi)
    return mi


SIGN_GLOW = 0.15  # QA19/QA20-H: a lit name board, dimmed so the letters still read after dark
# QA32-A: a sign's spill lamp, colored to its board, lighting wall and floor; QA32-D: 7 was invisible
# QA33-A: a spot below the board, aimed down, so the board itself is not lit
SIGN_SPILL_CANDELA = 120.0  # QA64-A: 420 burned the shutter box under the sign
SIGN_WASH_CANDELA = 260.0  # QA59-B: the sign's own color on the wall and the lane around it
ROOM_NIGHT_CANDELA = 14.0  # QA62-A: the shop-window rooms glow at night
SIGN_HLSL = """
float a = Texture2DSampleLevel(Tex, TexSampler, float2(UV.x, (Row + UV.y) / 16.0), 0).r;
float3 ink = dot(Bg, float3(0.3, 0.6, 0.1)) > 0.45 ? float3(0.06, 0.06, 0.07) : float3(0.93, 0.91, 0.82);
return lerp(Bg, ink, a);
"""


def sign_parent():
    from golmok import materials as gm

    atlas = "/Game/Golmok/Materials/T_SignAtlas"
    if not unreal.EditorAssetLibrary.does_asset_exist(atlas):
        say("no sign atlas")
        return None
    mat = new_material("M_Kit_Sign")
    uv = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -700, 0)
    tex = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionTextureObject, -700, 160)
    tex.set_editor_property("texture", unreal.EditorAssetLibrary.load_asset(atlas))
    tex.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    row = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -700, 320)
    row.set_editor_property("parameter_name", "Row")
    bg = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -700, 420)
    bg.set_editor_property("parameter_name", "Bg")
    bg.set_editor_property("default_value", unreal.LinearColor(0.07, 0.25, 0.17, 1.0))
    custom = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionCustom, -400, 0)
    custom.set_editor_property("code", SIGN_HLSL)
    custom.set_editor_property("description", "GolmokKitSign")
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    custom.set_editor_property("inputs", [gm._custom_input(n) for n in ("UV", "Tex", "Row", "Bg")])
    unreal.MaterialEditingLibrary.connect_material_expressions(uv, "", custom, "UV")
    unreal.MaterialEditingLibrary.connect_material_expressions(tex, "", custom, "Tex")
    unreal.MaterialEditingLibrary.connect_material_expressions(row, "", custom, "Row")
    unreal.MaterialEditingLibrary.connect_material_expressions(bg, "RGB", custom, "Bg")
    glow = unreal.MaterialEditingLibrary.create_material_expression(mat, unreal.MaterialExpressionMultiply, -150, 160)
    # QA30-B: Glow is a parameter so the game can raise it at night.
    glow_param = unreal.MaterialEditingLibrary.create_material_expression(
        mat, unreal.MaterialExpressionScalarParameter, -400, 320
    )
    glow_param.set_editor_property("parameter_name", "Glow")
    glow_param.set_editor_property("default_value", SIGN_GLOW)
    unreal.MaterialEditingLibrary.connect_material_expressions(glow_param, "", glow, "B")
    unreal.MaterialEditingLibrary.connect_material_expressions(custom, "", glow, "A")
    unreal.MaterialEditingLibrary.connect_material_property(custom, "", unreal.MaterialProperty.MP_BASE_COLOR)
    unreal.MaterialEditingLibrary.connect_material_property(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    unreal.MaterialEditingLibrary.connect_material_property(const1(mat, 0.6, -150, 320), "", unreal.MaterialProperty.MP_ROUGHNESS)
    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def metal_parent():
    """QA57-A: M_Kit_Metal, a plain brushed metal: base colour from the vector parameter Tint, metallic 0.7,
    roughness 0.38. No texture, so no moulding grain shows on door frames and shutters."""
    mat = new_material("M_Kit_Metal")
    mel = unreal.MaterialEditingLibrary
    tint = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -400, 0)
    tint.set_editor_property("parameter_name", "Tint")
    tint.set_editor_property("default_value", unreal.LinearColor(0.55, 0.57, 0.6, 1.0))
    mel.connect_material_property(tint, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(const1(mat, 0.7, -150, 160), "", unreal.MaterialProperty.MP_METALLIC)
    mel.connect_material_property(const1(mat, 0.38, -150, 320), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def hole_material():
    """M_Kit_Hole: draws nothing.  It takes the place of the painted room on a window that has a real room behind."""
    if unreal.EditorAssetLibrary.does_asset_exist(f"{MAT}/M_Kit_Hole"):
        return asset(f"{MAT}/M_Kit_Hole")
    mat = new_material("M_Kit_Hole")
    mat.set_editor_property("blend_mode", unreal.BlendMode.BLEND_MASKED)
    unreal.MaterialEditingLibrary.connect_material_property(const1(mat, 0.0, -300, 0), "", unreal.MaterialProperty.MP_OPACITY_MASK)
    unreal.MaterialEditingLibrary.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def prepare_assets():
    mats = {name: material(name) for name in MATS}
    n = 0
    for p in unreal.EditorAssetLibrary.list_assets(MESH, recursive=False):
        a = unreal.EditorAssetLibrary.load_asset(p)
        if not isinstance(a, unreal.StaticMesh):
            continue
        for i, sm in enumerate(a.static_materials):
            m = mats.get(str(sm.material_slot_name))
            if m:
                a.set_material(i, m)
        if any(str(sm.material_slot_name) == "MI_Glass" for sm in a.static_materials):
            try:  # a mesh with a glass slot is drawn the ordinary way: Nanite would drop the glass
                ns = a.get_editor_property("nanite_settings")
                ns.set_editor_property("enabled", False)
                a.set_editor_property("nanite_settings", ns)
            except Exception:
                say("nanite off failed", p)
        body = a.get_editor_property("body_setup")
        if body:
            body.set_editor_property("collision_trace_flag", unreal.CollisionTraceFlag.CTF_USE_COMPLEX_AS_SIMPLE)
        unreal.EditorAssetLibrary.save_loaded_asset(a)
        n += 1
    material("MI_Asphalt", world_uv=True, mname="M_Kit_Ground")
    material("MI_Concrete", world_uv=True, mname="M_Kit_Kerb")
    for k, tint in BRICK_TINTS.items():
        instance(f"MI_Kit_Brick_{k}", mats["MI_RedBrick"], tint)
    for k, tint in FRAME_TINTS.items():
        instance(f"MI_Kit_Frame_{k}", mats["MI_Trim"], tint)
    from golmok import cc0_textures
    for i, (tex, tint) in enumerate(WALL_LOOKS):
        parent = cc0_textures.surface_material(tex)
        parent.set_editor_property("used_with_nanite", True)
        unreal.MaterialEditingLibrary.recompile_material(parent)
        unreal.EditorAssetLibrary.save_loaded_asset(parent)
        instance(f"MI_Kit_Wall_{i}", parent, vectors={"Color": tint})
    for k in BASE_TINTS:
        tex, colour = BASE_LOOKS[k]
        parent = cc0_textures.surface_material(tex)
        parent.set_editor_property("used_with_nanite", True)
        unreal.MaterialEditingLibrary.recompile_material(parent)
        unreal.EditorAssetLibrary.save_loaded_asset(parent)
        instance(f"MI_Kit_Base_{k}", parent, vectors={"Color": colour})
    # QA66-B: the shutters wear corrugated steel
    parent = cc0_textures.surface_material("corrugated")
    parent.set_editor_property("used_with_nanite", True)
    unreal.MaterialEditingLibrary.recompile_material(parent)
    unreal.EditorAssetLibrary.save_loaded_asset(parent)
    instance("MI_Kit_Shutter", parent, vectors={"Color": (0.42, 0.44, 0.46)},
             scalars={"Metallic": 0.8})  # QA68-D
    room_wall_parent(rebuild=True)
    parent = sign_parent()
    if parent:
        for row in range(16):
            for c, bg in enumerate(SIGN_BG):
                instance(f"MI_Kit_Sign_{row:02d}_{c}", parent, scalars={"Row": float(row)}, vectors={"Bg": bg})
    say("assets ready", n)


# ---------------------------------------------------------------- level
# QA18: what stands behind a shop window of the ground floor: (name, height of the stand in cm or 0 for none,
# things on the stand, things on the floor).  The names are models of golmok.ph_models; "fruit" is a basket of fruit.
DISPLAYS = [
    ("pottery", 95.0, ["ceramic_vase_01", "jug_01", "ceramic_vase_02", "brass_vase_01", "brass_pot_01"], []),
    ("kitchen", 95.0, ["tea_set_01", "pot_enamel_01", "brass_pot_01", "wicker_basket_01"], []),
    ("radio", 80.0, ["Television_01", "boombox", "mantel_clock_01", "alarm_clock_01"], []),
    ("gifts", 95.0, ["book_encyclopedia_set_01", "standing_picture_frame_01", "horse_statue_01", "Lantern_01", "mantel_clock_01"], []),
    ("fruit", 85.0, ["fruit", "fruit", "fruit"], ["wooden_crate_01"]),
    ("plants", 70.0, ["potted_plant_04", "potted_plant_02", "potted_plant_04", "watering_can_metal_01"], ["potted_plant_01"]),
    ("music", 95.0, ["Ukulele_01", "boombox", "Ukulele_01"], ["wooden_stool_01"]),
    ("wine", 95.0, ["wine_bottles_01", "jug_01", "wine_bottles_01", "wicker_basket_01"], []),
    ("furniture", 0.0, [], ["drawer_cabinet", "wooden_stool_01", "side_table_01"]),
    ("antique", 0.0, [], ["vintage_cabinet_01", "small_wooden_table_01"]),
]
# QA19: more kinds for the shops that carry a name, and which kind stands behind which name
# (the names are the rows of tools/scripts/make_sign_atlas.py NAMES).
SIGN_DISPLAYS = [
    ("books", 95.0, ["book_encyclopedia_set_01", "standing_picture_frame_01", "alarm_clock_01", "book_encyclopedia_set_01", "Lantern_01"], []),
    ("photo", 95.0, ["standing_picture_frame_01", "standing_picture_frame_01", "Lantern_01", "horse_statue_01"], ["small_wooden_table_01"]),
    ("tools", 80.0, ["watering_can_metal_01", "Lantern_01", "brass_pot_01", "pot_enamel_01"], ["utility_box_01", "plastic_crate_01"]),
    ("laundry", 85.0, ["wicker_basket_01", "jug_01", "wicker_basket_01"], ["wooden_stool_01", "plastic_crate_01"]),
    ("cafe", 80.0, ["tea_set_01", "potted_plant_04", "ceramic_vase_02", "tea_set_01"], ["potted_plant_01"]),
    ("pharmacy", 95.0, ["jug_01", "ceramic_vase_02", "alarm_clock_01", "potted_plant_04", "brass_vase_01"], []),
    ("salon", 95.0, ["standing_picture_frame_01", "ceramic_vase_01", "potted_plant_04", "Lantern_01"], ["wooden_stool_01"]),
]
SIGN_THEME = ("fruit", "kitchen", "laundry", "salon", "furniture", "pharmacy", "wine", "tools",
              "plants", "photo", "books", "kitchen", "cafe", "kitchen", "pottery", "books")
FRUITS = ["food_apple_01", "food_pomegranate_01", "food_lime_01", "food_kiwi_01", "food_avocado_01"]
# QA19: how the walls of a window room look: (wall colour, second colour of the stripes, stripe width in cm or 0
# for a plain wall, colour of the wood below the rail, height of the rail in cm or 0 for none)
ROOM_LOOKS = [
    ((0.80, 0.74, 0.60), (0.80, 0.74, 0.60), 0.0, (0.30, 0.19, 0.11), 95.0),
    ((0.62, 0.72, 0.66), (0.70, 0.79, 0.73), 14.0, (0.86, 0.84, 0.78), 90.0),
    ((0.78, 0.62, 0.58), (0.78, 0.62, 0.58), 0.0, (0.0, 0.0, 0.0), 0.0),
    ((0.64, 0.68, 0.78), (0.72, 0.75, 0.84), 22.0, (0.0, 0.0, 0.0), 0.0),
    ((0.86, 0.83, 0.76), (0.86, 0.83, 0.76), 0.0, (0.36, 0.24, 0.14), 110.0),
    ((0.70, 0.64, 0.52), (0.76, 0.70, 0.58), 9.0, (0.26, 0.17, 0.10), 95.0),
    ((0.52, 0.60, 0.56), (0.52, 0.60, 0.56), 0.0, (0.82, 0.80, 0.74), 100.0),
    ((0.84, 0.76, 0.62), (0.78, 0.68, 0.52), 30.0, (0.0, 0.0, 0.0), 0.0),
]
ROOM_WALL_HLSL = """
float3 c = Tint;
if (Stripe > 0.5) c = lerp(Tint, Tint2, step(0.5, frac((P.x + P.y) / Stripe)));
if (Dado > 0.5 && P.z < Dado) c = Wood * (0.86 + 0.14 * step(0.08, frac((P.x + P.y) / 12.0)));
if (Dado > 0.5 && abs(P.z - Dado) < 3.0) c = Wood * 0.55;
return c * 0.42;  // the lamp is close and the scene light scale is low
"""
ROOM_LIGHTS = [(1.0, 0.82, 0.62), (1.0, 0.93, 0.82), (0.86, 0.93, 1.0)]
SHELF_THINGS = ("ceramic_vase_01", "ceramic_vase_02", "jug_01", "brass_pot_01", "pot_enamel_01", "alarm_clock_01", "mantel_clock_01",
                "standing_picture_frame_01", "horse_statue_01", "Lantern_01", "potted_plant_04", "wine_bottles_01",
                "book_encyclopedia_set_01", "Ukulele_01")  # small enough for a 30 cm board
SHELF_ANY = ["ceramic_vase_02", "mantel_clock_01", "Lantern_01", "standing_picture_frame_01", "book_encyclopedia_set_01"]
SHELF_Z = (122.0, 178.0)  # two boards on the back wall
ROOM_DEPTH = 160.0  # behind the 22 cm of the wall piece
displays = []  # every theme once before any comes again
room_rng = random.Random(SEED + 18)


def room_wall_parent(rebuild=False):
    """M_Kit_RoomWall: a painted or papered wall, with wood below a rail when Dado is set."""
    if not rebuild and unreal.EditorAssetLibrary.does_asset_exist(f"{MAT}/M_Kit_RoomWall"):
        return asset(f"{MAT}/M_Kit_RoomWall")
    mat = new_material("M_Kit_RoomWall")
    mel = unreal.MaterialEditingLibrary
    wp = mel.create_material_expression(mat, unreal.MaterialExpressionWorldPosition, -900, 0)
    nodes = [("P", wp, "")]
    for k, name in enumerate(("Tint", "Tint2", "Wood")):
        node = mel.create_material_expression(mat, unreal.MaterialExpressionVectorParameter, -900, 150 + 150 * k)
        node.set_editor_property("parameter_name", name)
        node.set_editor_property("default_value", unreal.LinearColor(0.8, 0.76, 0.66, 1.0))
        nodes.append((name, node, "RGB"))
    for k, name in enumerate(("Stripe", "Dado")):
        node = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -900, 600 + 100 * k)
        node.set_editor_property("parameter_name", name)
        node.set_editor_property("default_value", 0.0)
        nodes.append((name, node, ""))
    col = custom(mat, ROOM_WALL_HLSL, nodes, unreal.CustomMaterialOutputType.CMOT_FLOAT3, -500, 0)
    mel.connect_material_property(col, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(const1(mat, 0.82, -300, 300), "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    unreal.EditorAssetLibrary.save_loaded_asset(mat)
    return mat


def display_plan(rng, width, theme):
    """Pure.  The things of one shop window room `width` cm wide, as (model, local x from the room's middle,
    depth behind the wall, z, turn, scale).  A stand along the glass carries the small things."""
    name, stand, on_stand, on_floor = theme
    out = []
    if stand > 0.0 and on_stand:
        n = max(2, int((width - 40.0) // 38.0))
        order = list(on_stand)
        rng.shuffle(order)
        for k in range(n):
            x = -(width - 70.0) / 2.0 + (width - 70.0) * (k + 0.5) / n
            thing = order[k % len(order)]
            if thing == "fruit":
                fruit = rng.choice(FRUITS)
                out.append(("wicker_basket_01", x, 62.0, stand, rng.uniform(-12.0, 12.0), 1.0))
                for j in range(7):
                    out.append((fruit, x + rng.uniform(-11.0, 11.0), 62.0 + rng.uniform(-8.0, 8.0), stand + 3.0 + 5.0 * (j // 4),
                                rng.uniform(0.0, 360.0), 1.0))
            else:
                out.append((thing, x + rng.uniform(-5.0, 5.0), 62.0 + rng.uniform(-6.0, 6.0), stand, rng.uniform(-20.0, 20.0), 1.0))
    pool = [thing for thing in on_stand if thing in SHELF_THINGS] or SHELF_ANY
    for z in SHELF_Z:  # the boards on the back wall
        n = max(2, int((width - 40.0) // 44.0))
        for k in range(n):
            x = -(width - 60.0) / 2.0 + (width - 60.0) * (k + 0.5) / n
            out.append((rng.choice(pool), x + rng.uniform(-6.0, 6.0), 22.0 + ROOM_DEPTH - 17.0, z + 2.0, rng.uniform(-25.0, 25.0), 1.0))
    for k, thing in enumerate(on_floor):
        x = -(width - 90.0) / 2.0 + (width - 90.0) * (k + 0.5) / len(on_floor)
        big = thing in ("vintage_cabinet_01", "drawer_cabinet")
        scale = min(1.0, (width - 30.0) / 202.0) if thing == "vintage_cabinet_01" else 1.0
        out.append((thing, x if not big or len(on_floor) > 2 else x - 20.0, 128.0 if big or stand > 0.0 else 75.0, 0.0,
                    rng.uniform(-8.0, 8.0), scale))
    return out


def display(eas, rng, at, yaw, lx0, lx1, folder, tag, kind=None):
    """A lit room behind the shop windows between local lx0 and lx1 of a facade: walls, floor, ceiling lamp,
    and real things to look at (Poly Haven models) on a stand by the glass."""
    from golmok import night_light, ph_models

    theme = next((d for d in DISPLAYS + SIGN_DISPLAYS if d[0] == kind), None)  # QA19: what the shop's name says it sells
    if theme is None:
        if not displays:
            displays.extend(rng.sample(DISPLAYS, len(DISPLAYS)))
        theme = displays.pop()
    width = lx1 - lx0
    mid = (lx0 + lx1) / 2.0
    look = rng.randrange(len(ROOM_LOOKS))
    paint, paint2, stripe, wainscot, dado = ROOM_LOOKS[look]
    wall = instance(f"MI_Kit_RoomWall_{look}", room_wall_parent(), scalars={"Stripe": stripe, "Dado": dado},
                    vectors={"Tint": paint, "Tint2": paint2, "Wood": wainscot})
    wood = instance("MI_Kit_Stand", asset(f"{MAT}/M_Kit_InteriorWall"), (0.5, 0.34, 0.2))
    floor = asset(f"{MAT}/M_Kit_InteriorFloor")

    def cube(label, lx, ly, cz, sx, sy, sz, mat):
        x, y = at(lx, ly)
        a = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x, y, cz), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw))
        a.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
        a.set_actor_scale3d(unreal.Vector(sx / 100.0, sy / 100.0, sz / 100.0))
        a.static_mesh_component.set_material(0, mat)
        a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        a.set_folder_path(folder)
        a.set_actor_label(f"Room_{label}_{count['rooms']:03d}")
        a.set_editor_property("tags", [unreal.Name(TAG)])

    back = -22.0 - ROOM_DEPTH
    cube("Back", mid, back - 4.0, 150.0, width + 12.0, 8.0, 300.0, wall)
    # the side walls stand inside the room's ends: the kit's own end wall reaches 20 cm in
    cube("SideA", lx0 + 10.0, back / 2.0 - 11.0, 150.0, 30.0, ROOM_DEPTH, 300.0, wall)
    cube("SideB", lx1 - 10.0, back / 2.0 - 11.0, 150.0, 30.0, ROOM_DEPTH, 300.0, wall)
    for z in SHELF_Z:
        cube(f"Board{int(z)}", mid, back + 17.0, z, width - 56.0, 30.0, 4.0, wood)
    cube("Ceiling", mid, back / 2.0 - 11.0, 296.0, width, ROOM_DEPTH, 6.0, wall)
    cube("Floor", mid, back / 2.0 - 11.0, 2.0, width, ROOM_DEPTH, 4.0, floor)
    cube("Lamp", mid, -100.0, 291.0, min(120.0, width - 60.0), 24.0, 4.0, night_light._glow_material())
    if theme[1] > 0.0:
        cube("Stand", mid, -62.0, theme[1] / 2.0, width - 30.0, 58.0, theme[1], wood)
    lx, ly = at(mid, -95.0)
    lamp = eas.spawn_actor_from_class(unreal.PointLight, unreal.Vector(lx, ly, 255.0), unreal.Rotator(0, 0, 0))
    lc = lamp.point_light_component
    lc.set_mobility(unreal.ComponentMobility.MOVABLE)
    lc.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
    lc.set_intensity(0.5)
    col = rng.choice(ROOM_LIGHTS)
    lc.set_light_color(unreal.LinearColor(col[0], col[1], col[2], 1.0))
    lc.set_attenuation_radius(360.0)
    lc.set_cast_shadows(False)
    lamp.set_folder_path(folder)
    lamp.set_actor_label(f"RoomLight_{count['rooms']:03d}")
    lamp.set_editor_property("tags", [unreal.Name(TAG)])
    # QA62-A: a warm lamp that comes on with the night, so the window glows onto the lane
    night = eas.spawn_actor_from_class(
        unreal.PointLight, unreal.Vector(lx, ly, 235.0), unreal.Rotator(0, 0, 0))
    nc = night.point_light_component
    nc.set_mobility(unreal.ComponentMobility.MOVABLE)
    nc.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
    nc.set_intensity(ROOM_NIGHT_CANDELA)
    nc.set_light_color(unreal.LinearColor(1.0, 0.8, 0.55, 1.0))
    nc.set_attenuation_radius(420.0)
    nc.set_cast_shadows(False)
    night.set_folder_path(folder)
    night.set_actor_label(f"RoomNight_{count['rooms']:03d}")
    night.set_editor_property("tags", [unreal.Name(TAG), unreal.Name("GolmokNightLight")])
    for k, (model, dx, depth, z, turn, scale) in enumerate(display_plan(rng, width, theme)):
        x, y = at(mid + dx, -depth)
        ph_models.spawn(eas, model, f"Room_{count['rooms']:03d}_{theme[0]}_{k}", unreal.Vector(x, y, z), yaw + turn, folder, TAG, scale)
    count["rooms"] += 1
    # QA26-D: 진열창 방마다 창 앞 길 위에 아래로 비추는 약한 등 하나를 둔다
    sx2, sy2 = at(mid, 70.0)  # ly가 양수이면 길 쪽이다
    spill = eas.spawn_actor_from_class(
        unreal.SpotLight, unreal.Vector(sx2, sy2, 200.0), unreal.Rotator(0.0, -90.0, 0.0)
    )
    sc = spill.spot_light_component
    sc.set_mobility(unreal.ComponentMobility.MOVABLE)
    sc.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
    sc.set_intensity(40.0)  # QA63-B: a warm pool on the lane in front of the window
    sc.set_light_color(unreal.LinearColor(1.0, 0.8, 0.55, 1.0))
    sc.set_attenuation_radius(300.0)
    sc.set_editor_property("outer_cone_angle", 45.0)
    sc.set_editor_property("inner_cone_angle", 15.0)
    sc.set_cast_shadows(False)
    spill.set_folder_path(folder)
    spill.set_actor_label(f"Window_Spill_{count['rooms']:03d}")
    spill.set_editor_property("tags", [unreal.Name(tag), unreal.Name("GolmokNightLight")])


STYLES = {
    "brick": {"ground": ["Trim_FirstFloor_Window_001", "Trim_FirstFloor_Window_001", "Trim_FirstFloor_Wall"], "door": "DoorFrame_Trim",
              "upper": ["Brick_Window_Trim", "Brick_Window_Trim_Single", "Brick_Window_Trim_Single", "Brick_Plain_3"],
              "cornice": "Cornice_Trim", "side": "Brick_Plain_3"},
    "pale": {"ground": ["Trim_Window", "Trim_Plain_3", "Trim_Window"], "door": "DoorFrame_Trim",
             "upper": ["Brick_Window_Square_Single", "Brick_Window_Square_Single", "Brick_TopTrim"],
             "cornice": "Cornice_Brick", "side": "Brick_Plain_3"},
    "metal": {"ground": ["Metal_FirstFloor_Window", "Metal_FirstFloor_Window", "Metal_FirstFloor_Wall"], "door": "DoorFrame_Metal_Single",
              "upper": ["Metal_Window_Half", "Metal_FullWindow", "Metal_Window_Half", "Metal_Plain_3"],
              "cornice": "Cornice_Metal", "side": "Metal_Plain_3"},
}
# QA55-B: the plain ground-floor wall piece a glass door stands in front of, per style
GROUND_WALL = {"brick": "Trim_FirstFloor_Wall", "pale": "Trim_Plain_3", "metal": "Metal_FirstFloor_Wall"}
count = {"n": 0, "lights": 0, "signs": 0, "rooms": 0}
sign_rows = []
cache = {}


def asset(path):
    if path not in cache:
        cache[path] = unreal.EditorAssetLibrary.load_asset(path)
    return cache[path]


def put(eas, name, x, y, z, yaw, folder, sx=1.0, over=None):
    mesh = asset(f"{MESH}/{name}")
    if mesh is None:
        say("missing mesh", name)
        return None
    actor = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x, y, z), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw))
    comp = actor.static_mesh_component
    comp.set_static_mesh(mesh)
    if sx != 1.0:
        actor.set_actor_scale3d(unreal.Vector(sx, 1.0, 1.0))
    if over:
        for i, sm in enumerate(mesh.static_materials):
            m = over.get(str(sm.material_slot_name))
            if m:
                comp.set_material(i, m)
    actor.set_folder_path(folder)
    actor.set_actor_label(f"{name}_{count['n']:04d}")
    actor.set_editor_property("tags", [unreal.Name(TAG)])
    count["n"] += 1
    return actor


def flat_band(eas, x, y, z, yaw, folder, width):
    """QA54-B: a flat concrete band on top of one facade module, in place of the western cornice.
    (x, y) is the module's centre on the facade line; the band sits 8 cm behind it, 24 cm high."""
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    actor = eas.spawn_actor_from_class(
        unreal.StaticMeshActor,
        unreal.Vector(x + s * 8.0, y - c * 8.0, z + 12.0),
        unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw),
    )
    comp = actor.static_mesh_component
    comp.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
    actor.set_actor_scale3d(unreal.Vector(width / 100.0, 0.36, 0.24))
    mat = asset(f"{MAT}/MI_Kit_Base_grey")
    if mat:
        comp.set_material(0, mat)
    comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
    actor.set_folder_path(folder)
    actor.set_actor_label(f"Band_{count['n']:04d}")
    actor.set_editor_property("tags", [unreal.Name(TAG)])
    count["n"] += 1
    return actor


def glass_door(eas, at, lx, yaw, folder):
    """QA55-A: an aluminium-framed glass double door on the facade, in place of the arched wooden door.
    at(lx, ly) turns facade-local cm into world x, y; lx is the door module's centre. Returns the part count."""
    frame = asset(f"{MAT}/MI_Kit_Alu") or asset(f"{MAT}/MI_Kit_Frame_white")
    glass = asset(f"{MAT}/M_Kit_Glass")
    dark = asset(f"{MAT}/MI_Kit_Core")
    parts = [
        ("DoorBack", 0.0, 3.0, 105.0, 94.0, 4.0, 202.0, dark),
        ("DoorGlass", 0.0, 6.5, 105.0, 92.0, 2.0, 200.0, glass),
        ("DoorPostL", -49.0, 5.0, 108.0, 6.0, 10.0, 216.0, frame),
        ("DoorPostR", 49.0, 5.0, 108.0, 6.0, 10.0, 216.0, frame),
        ("DoorHead", 0.0, 5.0, 213.0, 104.0, 10.0, 6.0, frame),
        ("DoorSplit", 0.0, 8.0, 105.0, 5.0, 3.0, 200.0, frame),
        ("DoorPullL", -9.0, 10.5, 105.0, 2.5, 2.5, 34.0, frame),
        ("DoorPullR", 9.0, 10.5, 105.0, 2.5, 2.5, 34.0, frame),
        ("ShutterBox", 0.0, 10.0, 233.0, 124.0, 20.0, 30.0, asset(f"{MAT}/MI_Kit_ShutterBox") or frame),
    ]
    for name, dx, ly, z, w, d, h, mat in parts:
        x, y = at(lx + dx, ly)
        actor = eas.spawn_actor_from_class(
            unreal.StaticMeshActor,
            unreal.Vector(x, y, z),
            unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw),
        )
        comp = actor.static_mesh_component
        comp.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
        actor.set_actor_scale3d(unreal.Vector(w / 100.0, d / 100.0, h / 100.0))
        if mat:
            comp.set_material(0, mat)
        comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        actor.set_folder_path(folder)
        actor.set_actor_label(f"{name}_{count['n']:04d}")
        actor.set_editor_property("tags", [unreal.Name(TAG)])
        count["n"] += 1
    return len(parts)


def shutter(eas, at, lx, yaw, folder):
    """QA56-B: a rolled-down steel shutter over a shop door, with its box on top.
    at(lx, ly) turns facade-local cm into world x, y; lx is the door module's centre. Returns the part count."""
    alu = asset(f"{MAT}/MI_Kit_Alu") or asset(f"{MAT}/MI_Kit_Base_grey")
    dark = asset(f"{MAT}/MI_Kit_Core")
    parts = [
        # QA67-C: the corrugated texture replaces the 13 dark slats
        ("ShutterPanel", 0.0, 5.0, 109.0, 110.0, 4.0, 218.0, asset(f"{MAT}/MI_Kit_Shutter") or alu),
        ("ShutterRailL", -57.0, 6.0, 109.0, 5.0, 8.0, 218.0, alu),
        ("ShutterRailR", 57.0, 6.0, 109.0, 5.0, 8.0, 218.0, alu),
        ("ShutterBox", 0.0, 10.0, 233.0, 124.0, 20.0, 30.0, asset(f"{MAT}/MI_Kit_ShutterBox") or alu),
        ("ShutterFoot", 0.0, 7.5, 5.0, 110.0, 3.0, 8.0, dark),
    ]
    for name, dx, ly, z, w, d, h, mat in parts:
        x, y = at(lx + dx, ly)
        actor = eas.spawn_actor_from_class(
            unreal.StaticMeshActor,
            unreal.Vector(x, y, z),
            unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw),
        )
        comp = actor.static_mesh_component
        comp.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
        actor.set_actor_scale3d(unreal.Vector(w / 100.0, d / 100.0, h / 100.0))
        if mat:
            comp.set_material(0, mat)
        comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        actor.set_folder_path(folder)
        actor.set_actor_label(f"{name}_{count['n']:04d}")
        actor.set_editor_property("tags", [unreal.Name(TAG)])
        count["n"] += 1
    return len(parts)


def door_lamp(eas, at, lx, yaw, folder):
    """QA65-A: a small wall lamp on the front of the shutter box, so the door light has a visible source."""
    from golmok import night_light

    cube = asset("/Engine/BasicShapes/Cube")
    parts = [
        ("DoorLamp_Shade", 23.0, 226.0, 18.0, 6.0, 8.0, asset(f"{MAT}/MI_Kit_Core")),
        ("DoorLamp_Glow", 23.0, 221.5, 14.0, 4.0, 1.0, night_light._glow_material()),
    ]
    for name, ly, z, w, d, h, mat in parts:
        x, y = at(lx, ly)
        actor = eas.spawn_actor_from_class(
            unreal.StaticMeshActor,
            unreal.Vector(x, y, z),
            unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw),
        )
        comp = actor.static_mesh_component
        comp.set_static_mesh(cube)
        actor.set_actor_scale3d(unreal.Vector(w / 100.0, d / 100.0, h / 100.0))
        if mat:
            comp.set_material(0, mat)
        comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        comp.set_editor_property("cast_shadow", False)
        actor.set_folder_path(folder)
        actor.set_actor_label(name)
        # QA68-B: the glow panel hides by day (GolmokTimeOfDay)
        tags = [unreal.Name(TAG)]
        if name == "DoorLamp_Glow":
            tags.append(unreal.Name("GolmokNightGlow"))
        actor.set_editor_property("tags", tags)


def window_bars(eas, at, lx, z, yaw, folder):
    """QA74-B: a steel window guard (seven uprights and two rails) in front of an upper-floor window.

    Returns the number of parts.
    """
    cube = asset("/Engine/BasicShapes/Cube")
    mat = asset(f"{MAT}/M_Kit_Metal")
    parts = []
    for dx in (-54.0, -36.0, -18.0, 0.0, 18.0, 36.0, 54.0):
        parts.append(("WindowBar", dx, 165.0, 1.6, 1.6, 126.0))
    parts.append(("WindowBarRail", 0.0, 102.0, 112.0, 2.0, 2.0))
    parts.append(("WindowBarRail", 0.0, 228.0, 112.0, 2.0, 2.0))
    for name, dx, dz, w, d, h in parts:
        x, y = at(lx + dx, 12.0)
        actor = eas.spawn_actor_from_class(
            unreal.StaticMeshActor,
            unreal.Vector(x, y, z + dz),
            unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw),
        )
        comp = actor.static_mesh_component
        comp.set_static_mesh(cube)
        actor.set_actor_scale3d(unreal.Vector(w / 100.0, d / 100.0, h / 100.0))
        if mat:
            comp.set_material(0, mat)
        comp.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        comp.set_collision_profile_name("NoCollision")
        comp.set_editor_property("cast_shadow", False)
        actor.set_folder_path(folder)
        actor.set_actor_label(name)
        actor.set_editor_property("tags", [unreal.Name(TAG)])
    return len(parts)


def building(eas, rng, ox, oy, yaw, modules, sx, label, shop=True, floors=None, style=None, ground=True, z0=0.0):
    """A building whose facade starts at (ox, oy) and runs `modules` pieces of 200 * sx cm along the local +X of yaw;
    the front is local +Y.  Returns its number of floors.  ground=False leaves the ground floor out (the upper
    floors of the corner shop, which has its own ground floor); z0 lifts everything."""
    first = 1 if not ground else 0
    style = style or rng.choice(["brick", "brick", "pale", "pale", "metal"])
    floors = floors or rng.choice([2, 3, 3, 3, 4, 4, 5])
    st = STYLES[style]
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    folder = f"Kit/{label}"
    step = 200.0 * sx
    brick = asset(f"{MAT}/MI_Kit_Brick_{rng.choice(list(BRICK_TINTS))}")
    # QA37-A: a separate rng so the original rng order (the alley layout) stays unchanged
    wall_rng = random.Random(f"wall-{label}-{ox:.0f}-{oy:.0f}")
    if wall_rng.random() < 0.95:  # QA54-A: 0.5 -> 0.95, red brick is the exception in this alley
        brick = asset(f"{MAT}/MI_Kit_Wall_{wall_rng.randrange(len(WALL_LOOKS))}") or brick
    frame = asset(f"{MAT}/MI_Kit_Frame_{rng.choice(list(FRAME_TINTS))}")
    over = {"MI_RedBrick": brick, "MI_RedBrick_Pale": brick, "MI_Trim_Green": frame}
    base = asset(f"{MAT}/MI_Kit_Base_{wall_rng.choice(sorted(BASE_TINTS))}")
    if base:
        over["MI_Trim"] = base
    if style == "metal":
        over["MI_Trim_Dark"] = frame
    over["MI_FakeInterior"] = asset(f"{MAT}/M_Kit_FakeInterior{rng.choice(['', '_1', '_2', '_4', '_2'])}")

    def at(lx, ly):
        return ox + c * lx - s * ly, oy + s * lx + c * ly

    door = rng.randrange(modules)
    open_over = dict(over)  # QA18: the painted room behind a ground-floor window gives way to a real one
    open_over["MI_FakeInterior"] = asset(f"{MAT}/M_Kit_Hole")
    windows = []
    kind = None  # QA19: set when the building gets a name board
    for m in range(modules):
        lx = step * (m + 0.5)
        x, y = at(lx, 0.0)
        if ground:
            piece = GROUND_WALL[style] if m == door else rng.choice(st["ground"])
            is_window = "Window" in piece
            put(eas, piece, x, y, 0.0, yaw, folder, sx, open_over if is_window else over)
            windows.append(is_window)
        if ground and m == door:
            if style == "metal":
                rng.choice(["Door_2", "Door_3"])  # QA55-B: keeps the dice order of the old door pick
            if random.Random(f"shutter-{label}-{ox:.0f}-{oy:.0f}").random() < 0.3:  # QA56-C
                shutter(eas, at, lx, yaw, folder)
            else:
                glass_door(eas, at, lx, yaw, folder)
            door_lamp(eas, at, lx, yaw, folder)
            lx2, ly2 = at(lx, 23.0)  # QA65-B: right under the lamp on the shutter box
            # QA25-F: 문등을 아래로만 비추는 스폿으로 바꾼다 (위 간판이 타지 않게)
            lamp = eas.spawn_actor_from_class(
                unreal.SpotLight, unreal.Vector(lx2, ly2, 219.0), unreal.Rotator(0.0, -90.0, 0.0)
            )
            lc = lamp.spot_light_component
            lc.set_mobility(unreal.ComponentMobility.MOVABLE)
            lc.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
            lc.set_intensity(6.0)  # QA63-A: 14 -> 6, the wall over the door burned white
            lc.set_source_radius(6.0)
            lc.set_light_color(unreal.LinearColor(1.0, 0.6, 0.3, 1.0))  # QA62-B: warmer than the evening sun
            lc.set_attenuation_radius(360.0)  # QA24-F: 반경을 줄여 문 앞만 비춤
            lc.set_editor_property("outer_cone_angle", 55.0)  # QA25-F: 원뿔 바깥
            lc.set_editor_property("inner_cone_angle", 20.0)  # QA25-F: 원뿔 안쪽
            lc.set_cast_shadows(False)
            lamp.set_folder_path(folder)
            lamp.set_actor_label(f"DoorLight_{count['lights']:03d}")
            lamp.set_editor_property("tags", [unreal.Name(TAG), unreal.Name("GolmokNightLight")])  # QA25-F: 밤 꼬리표
            count["lights"] += 1
        for f in range(1, floors):
            upper = rng.choice(st["upper"])
            put(eas, upper, x, y, z0 + 300.0 * f, yaw, folder, sx, over)
            # QA74-C: a window guard on about half of the single windows of
            # the first upper floor (own rng: the layout dice stay)
            if (
                f == 1
                and "Single" in upper
                and random.Random(f"bars-{label}-{ox:.0f}-{oy:.0f}-{m}").random() < 0.5
            ):
                window_bars(eas, at, lx, z0 + 300.0 * f, yaw, folder)
        flat_band(eas, x, y, z0 + 300.0 * floors, yaw, folder, step)  # QA54-B: was the cornice piece
    if ground:  # a concrete gutter strip along the foot of the front, and a drain grate at one end
        gx, gy = at(step * modules / 2.0, 17.0)
        strip = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(gx, gy, 1.0), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw))
        strip.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
        strip.set_actor_scale3d(unreal.Vector(step * modules / 100.0, 0.34, 0.06))
        strip.static_mesh_component.set_material(0, asset(f"{MAT}/M_Kit_Kerb"))
        strip.set_folder_path(folder)
        strip.set_actor_label(f"Gutter_{label}")
        strip.set_editor_property("tags", [unreal.Name(TAG)])
        dx, dy = at(step * (modules - 0.5 if door < modules / 2 else 0.5), 66.0)
        put(eas, "Prop_Drain", dx, dy, 0.5, yaw, folder)
        # QA23-B: invisible flat blocker over the whole front so the capsule cannot catch on doorway corners
        bx, by = at(step * modules / 2.0, 15.0)
        blocker = eas.spawn_actor_from_class(
            unreal.StaticMeshActor,
            unreal.Vector(bx, by, 120.0),
            unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw),
        )
        blocker.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
        blocker.set_actor_scale3d(unreal.Vector(step * modules / 100.0, 0.3, 2.4))
        blocker.static_mesh_component.set_hidden_in_game(True)
        blocker.static_mesh_component.set_visibility(False)
        blocker.static_mesh_component.set_cast_shadow(False)
        blocker.set_folder_path(folder)
        blocker.set_actor_label(f"Blocker_{label}")
        blocker.set_editor_property("tags", [unreal.Name(TAG)])
        # QA24-B: block the walking capsule only — camera and sight lines pass through the blocker
        blocker.static_mesh_component.set_collision_response_to_channel(
            unreal.CollisionChannel.ECC_CAMERA, unreal.CollisionResponseType.ECR_IGNORE)
        blocker.static_mesh_component.set_collision_response_to_channel(
            unreal.CollisionChannel.ECC_VISIBILITY, unreal.CollisionResponseType.ECR_IGNORE)
    if ground and shop and rng.random() < 0.75 and unreal.EditorAssetLibrary.does_asset_exist(f"{MAT}/MI_Kit_Sign_00_0"):
        if not sign_rows:  # every name once before any name comes again
            sign_rows.extend(rng.sample(range(16), 16))
        row = sign_rows.pop()
        kind = SIGN_THEME[row]
        bg_i = rng.randrange(len(SIGN_BG))
        mat = asset(f"{MAT}/MI_Kit_Sign_{row:02d}_{bg_i}")
        width = min(modules, 2) * step - 30.0
        centre = min(max(step * (door + 0.5), width / 2.0 + 15.0), step * modules - width / 2.0 - 15.0)
        bx, by = at(centre, 15.0)  # a dark box behind the name: the sign has depth and an edge
        back = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(bx, by, 318.0), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw))
        back.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
        back.set_actor_scale3d(unreal.Vector((width + 10.0) / 100.0, 0.3, 0.54))
        back.static_mesh_component.set_material(0, asset(f"{MAT}/MI_Kit_Alu") or asset(f"{MAT}/MI_Kit_Core"))
        back.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        back.set_folder_path(folder)
        back.set_actor_label(f"SignBack_{count['signs']:03d}")
        back.set_editor_property("tags", [unreal.Name(TAG)])
        x, y = at(centre, 31.0)
        board = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x, y, 318.0), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw + 180.0))
        board.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
        board.set_actor_scale3d(unreal.Vector(width / 100.0, 0.04, 0.46))
        board.static_mesh_component.set_material(0, mat)
        board.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        board.set_folder_path(folder)
        board.set_actor_label(f"Sign_{count['signs']:03d}")
        board.set_editor_property("tags", [unreal.Name(TAG), unreal.Name("GolmokNightSign")])
        lx, ly = at(centre, 90.0)  # a spot under the board in the sign's own color, aimed straight down
        glow = eas.spawn_actor_from_class(
            unreal.SpotLight, unreal.Vector(lx, ly, 255.0), unreal.Rotator(0.0, -90.0, 0.0)
        )
        gc = glow.spot_light_component
        gc.set_mobility(unreal.ComponentMobility.MOVABLE)
        gc.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
        gc.set_intensity(SIGN_SPILL_CANDELA)
        r, g, b = SIGN_BG[bg_i]  # keep the light visible even on a dark background
        gc.set_light_color(unreal.LinearColor(0.15 + 0.85 * r, 0.15 + 0.85 * g, 0.15 + 0.85 * b, 1.0))
        gc.set_attenuation_radius(650.0)
        gc.set_editor_property("outer_cone_angle", 45.0)
        gc.set_editor_property("inner_cone_angle", 20.0)
        gc.set_cast_shadows(False)
        glow.set_folder_path(folder)
        glow.set_actor_label(f"Sign_Glow_{count['signs']:03d}")
        sign_tags = [unreal.Name(TAG), unreal.Name("GolmokNightLight"), unreal.Name("GolmokSignLight")]
        glow.set_editor_property("tags", sign_tags)
        # QA59-B: wash the wall and the lane right around the board in the sign's own color
        wx, wy = at(centre, 40.0)
        wash_ox, wash_oy = at(centre, 140.0)
        out_yaw = math.degrees(math.atan2(wash_oy - wy, wash_ox - wx))
        wash = eas.spawn_actor_from_class(
            unreal.RectLight, unreal.Vector(wx, wy, 288.0),
            unreal.Rotator(roll=0.0, pitch=-50.0, yaw=out_yaw),
        )
        wc = wash.rect_light_component
        wc.set_mobility(unreal.ComponentMobility.MOVABLE)
        wc.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
        wc.set_intensity(SIGN_WASH_CANDELA)
        wc.set_light_color(unreal.LinearColor(0.15 + 0.85 * r, 0.15 + 0.85 * g, 0.15 + 0.85 * b, 1.0))
        wc.set_source_width(width)
        wc.set_source_height(24.0)
        wc.set_barn_door_angle(55.0)
        wc.set_barn_door_length(30.0)
        wc.set_attenuation_radius(420.0)
        wc.set_cast_shadows(False)
        wash.set_folder_path(folder)
        wash.set_actor_label(f"Sign_Wash_{count['signs']:03d}")
        wash.set_editor_property("tags", sign_tags)
        count["signs"] += 1
    m = 0
    while m < len(windows):  # one room behind every run of shop windows
        if not windows[m]:
            m += 1
            continue
        end = m
        while end < len(windows) and windows[end]:
            end += 1
        display(eas, room_rng, at, yaw, step * m + 6.0, step * end - 6.0, folder, TAG, kind)  # its own dice: the street stays as it was
        m = end
    # a solid dark core behind the facade: no light or view passes through the windows from the open back
    cx, cy = at(step * modules / 2.0, -572.0)  # QA18: its front is 192 cm back, behind the window rooms
    core = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(cx, cy, z0 + 150.0 * (floors + first) + 30.0), unreal.Rotator(roll=0.0, pitch=0.0, yaw=yaw))
    core.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
    # QA18: 10 cm narrower than the building, so it never shows through the side walls
    core.set_actor_scale3d(unreal.Vector(step * modules / 100.0 - 0.1, 7.6, 3.0 * (floors - first) + 0.5))  # up behind the cornice
    core.static_mesh_component.set_material(0, asset(f"{MAT}/MI_Kit_Core"))
    core.set_folder_path(folder)
    core.set_actor_label(f"Core_{label}")
    core.set_editor_property("tags", [unreal.Name(TAG)])
    depth = 4  # side walls and roof, 8 m back
    for f in range(first, floors):
        for d in range(depth):
            for end, side_yaw in ((0.0, yaw + 90.0), (step * modules, yaw - 90.0)):
                x, y = at(end, -100.0 - 200.0 * d)
                put(eas, st["side"], x, y, z0 + 300.0 * f, side_yaw, folder, 1.0, over)
    for m in range(0, modules, 2):
        for d in range(0, depth, 2):
            x, y = at(step * (m + 1.0), -200.0 - 200.0 * d)
            put(eas, "Roof_4x4", x, y, z0 + 300.0 * floors + 20.0, yaw, folder, sx)
    return floors


def in_opening(x, y, openings):
    for kind, a, b, c, d in openings:
        if kind == "rect" and a <= x <= c and b <= y <= d:
            return True
        if kind == "circle" and math.hypot(x - a, y - b) <= c:
            return True
    return False


def facade_line(eas, rng, ax, ay, bx, by, yaw, openings, label):
    """Buildings from (ax, ay) to (bx, by); their fronts are local +Y of yaw (local +X runs a -> b)."""
    length = math.hypot(bx - ax, by - ay)
    n = max(1, int(round(length / 200.0)))
    sx = length / (200.0 * n)
    ux, uy = (bx - ax) / length, (by - ay) / length
    free = [not in_opening(ax + ux * 200.0 * sx * (k + 0.5), ay + uy * 200.0 * sx * (k + 0.5), openings) for k in range(n)]
    k = 0
    b = 0
    ends = []
    while k < n:
        if not free[k]:
            k += 1
            continue
        run = k
        while run < n and free[run]:
            run += 1
        for size in chunks(run - k, rng):
            floors = building(eas, rng, ax + ux * 200.0 * sx * k, ay + uy * 200.0 * sx * k, yaw, size, sx, f"{label}_{b:02d}")
            ends.append(floors)
            k += size
            b += 1
    return ends


def build_level(level=LEVEL):
    from golmok import alley_decals, alley_props, basemap_import, corner_shop, night_light, rain_screen, setup_dev_level, sky_clouds

    instance("MI_Kit_Core", asset(f"{MAT}/M_Kit_Trim"), (0.012, 0.012, 0.014))
    instance("MI_Kit_Alu", metal_parent(), (0.55, 0.57, 0.6))  # QA56-A, QA57-A: a real metal parent
    instance("MI_Kit_ShutterBox", asset(f"{MAT}/M_Kit_Trim"), (0.3, 0.31, 0.33))  # QA64-B: matt, not metal
    basemap_import._open_level(level)
    count.update(n=0, lights=0, signs=0, rooms=0)
    del sign_rows[:]
    del displays[:]
    room_rng.seed(SEED + 18)
    hole_material()
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    if not any(isinstance(x, unreal.SkyLight) for x in eas.get_all_level_actors()):
        setup_dev_level._build_lighting()
    night_light.ensure_moon()
    rain_screen.ensure_rain_screen()
    sky_clouds.ensure_clouds()
    for actor in eas.get_all_level_actors():
        if any(str(t) == TAG for t in actor.get_editor_property("tags")) or isinstance(actor, unreal.PlayerStart):
            eas.destroy_actor(actor)
    rng = random.Random(SEED)
    walk = night_light.walk_path()
    last = walk[-1]
    prev = walk[-2]
    ln = math.hypot(last[0] - prev[0], last[1] - prev[1])
    tail = (last[0] + (last[0] - prev[0]) / ln * 900.0, last[1] + (last[1] - prev[1]) / ln * 900.0)
    path = simplify([(-7700.0, walk[0][1])] + walk + [tail], 160.0)
    say("path", [(round(x), round(y)) for x, y in path])
    # the ground: one slab, top at z = 0
    cx = (min(p[0] for p in path) + max(p[0] for p in path)) / 2.0
    cy = (min(p[1] for p in path) + max(p[1] for p in path)) / 2.0
    ground = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(cx, cy, -50.0), unreal.Rotator(0, 0, 0))
    ground.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
    ground.set_actor_scale3d(unreal.Vector(300.0, 160.0, 1.0))
    ground.static_mesh_component.set_material(0, instance("MI_Kit_Ground", asset(f"{MAT}/M_Kit_Ground"), GROUND_TINT))
    ground.set_actor_label("KitGround")
    ground.set_folder_path("Kit/Street")
    ground.set_editor_property("tags", [unreal.Name(TAG)])
    cross = next((s for s in night_light.lamp_positions() if s["id"] == "crossroads"), None)
    openings = [("rect", corner_shop.SHOP_X0 - 150.0, corner_shop.SHOP_Y0 - 300.0, corner_shop.SHOP_X0 + corner_shop.WIDTH + 150.0, corner_shop.SHOP_Y0 + 900.0)]
    if cross:
        openings.append(("circle", float(cross["x"]), float(cross["y"]), 520.0, 0.0))
    left = offset(path, HALF)
    right = offset(path, -HALF)
    for i in range(len(path) - 1):
        bearing = math.degrees(math.atan2(path[i + 1][1] - path[i][1], path[i + 1][0] - path[i][0]))
        # left side: the facade runs from the segment's end back to its start and faces the lane
        facade_line(eas, rng, left[i + 1][0], left[i + 1][1], left[i][0], left[i][1], bearing + 180.0, openings, f"L{i:02d}")
        facade_line(eas, rng, right[i][0], right[i][1], right[i + 1][0], right[i + 1][1], bearing, openings, f"R{i:02d}")
    # a column over every joint of the two facade lines
    for line in (left, right):
        for j in range(1, len(line) - 1):
            x, y = line[j]
            turn = math.degrees(math.atan2(path[j + 1][1] - path[j][1], path[j + 1][0] - path[j][0]) - math.atan2(path[j][1] - path[j - 1][1], path[j][0] - path[j - 1][0]))
            if in_opening(x, y, openings) or abs(turn) < 4.0:
                continue
            for f in range(4):
                put(eas, "Metal_Column_Small_Center", x, y, 300.0 * f, 0.0, "Kit/Joints")
    # both ends of the lane are closed by a building across it
    for at, nxt, turn, label in ((0, 1, -90.0, "EndW"), (len(path) - 1, len(path) - 2, 90.0, "EndE")):
        dx, dy = path[nxt][0] - path[at][0], path[nxt][1] - path[at][1]
        if at != 0:
            dx, dy = -dx, -dy
        ln = math.hypot(dx, dy)
        dx, dy = dx / ln, dy / ln
        bearing = math.degrees(math.atan2(dy, dx))
        nx, ny = -dy, dx
        sign = 1.0 if at == 0 else -1.0  # the facade's local +X starts on the left at the west end, on the right at the east end
        ox, oy = path[at][0] + nx * HALF * sign, path[at][1] + ny * HALF * sign
        building(eas, rng, ox, oy, bearing + turn, 4, 1.0, label, floors=4)
    # the side lanes of the crossroads end in a building 11 m from the centre line
    if cross:
        def seg_dist(i):
            (x1, y1), (x2, y2) = path[i], path[i + 1]
            t = ((cross["x"] - x1) * (x2 - x1) + (cross["y"] - y1) * (y2 - y1)) / ((x2 - x1) ** 2 + (y2 - y1) ** 2)
            t = min(1.0, max(0.0, t))
            return math.hypot(x1 + t * (x2 - x1) - cross["x"], y1 + t * (y2 - y1) - cross["y"])

        best = min(range(len(path) - 1), key=seg_dist)
        dx, dy = path[best + 1][0] - path[best][0], path[best + 1][1] - path[best][1]
        ln = math.hypot(dx, dy)
        dx, dy = dx / ln, dy / ln
        bearing = math.degrees(math.atan2(dy, dx))
        nx, ny = -dy, dx
        px, py = float(cross["x"]), float(cross["y"])
        building(eas, rng, px + nx * 1230.0 + dx * 600.0, py + ny * 1230.0 + dy * 600.0, bearing + 180.0, 6, 1.0, "CrossN", floors=3)
        building(eas, rng, px - nx * 1230.0 - dx * 600.0, py - ny * 1230.0 - dy * 600.0, bearing, 6, 1.0, "CrossS", floors=4)
    start = eas.spawn_actor_from_class(unreal.PlayerStart, unreal.Vector(walk[0][0], walk[0][1], 120.0),
                                       unreal.Rotator(roll=0.0, pitch=0.0, yaw=math.degrees(math.atan2(walk[1][1] - walk[0][1], walk[1][0] - walk[0][0]))))
    start.set_actor_label("PlayerStart_Alley")
    say("kit actors", count)
    night_light.LAMP_OFFSET_CM = HALF - 45.0  # the pole stands by the wall
    def lamps():
        n = night_light.ensure_streetlights()
        if n == 0:  # the first traces of a session can miss the new slab: the ground of this level is flat at 0
            night_light._ground_z = lambda world, x, y: 0.0
            n = night_light.ensure_streetlights()
        return n
    for name, fn in (("props", alley_props.ensure_props), ("lamps", lamps),
                     ("decals", alley_decals.ensure_decals), ("shop", corner_shop.ensure_shop)):
        try:
            say(name, fn())
        except Exception:
            say(name, "failed", traceback.format_exc())
    # the kit's own outdoor unit in place of the plain boxes, and no pale asphalt patches on the new ground
    swapped = 0
    for actor in list(eas.get_all_level_actors()):
        label = actor.get_actor_label()
        if label.startswith(("Decal_asphalt_patch", "Prop_Curb_", "Prop_Drain_")):  # the kit has its own gutter and drains
            eas.destroy_actor(actor)
        elif label.startswith("Decal_manhole"):  # the decal sheet reads as a white card here; the kit has a cast cover
            loc = actor.get_actor_location()
            eas.destroy_actor(actor)
            put(eas, "Prop_ManholeCover", loc.x, loc.y, 1.6, rng.uniform(0.0, 360.0), "Kit/Props")
        elif label.startswith("Prop_AC_"):
            loc, yaw = actor.get_actor_location(), actor.get_actor_rotation().yaw
            nx, ny = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
            eas.destroy_actor(actor)
            put(eas, "Prop_ACUnit", loc.x - nx * 22.0, loc.y - ny * 22.0, loc.z - 30.0, yaw - 90.0, "Kit/Props")
            swapped += 1
    say("ac units", swapped)
    # the corner shop keeps its own ground floor; a kit storey with a cornice makes it one of the street's buildings
    building(eas, rng, corner_shop.SHOP_X0 + corner_shop.WIDTH, corner_shop.SHOP_Y0, 180.0, 5, corner_shop.WIDTH / 1000.0,
             "ShopTop", floors=2, style="brick", ground=False, z0=22.0)
    say("shop front", shop_front(eas))
    for name, mod in (("soundscape", "soundscape"), ("rain drops", "rain_drops"), ("sky dome", "sky_dome")):
        try:
            m = __import__(f"golmok.{mod}", fromlist=[mod])
            say(name, m.run() if mod == "soundscape" else m.ensure())
        except Exception:
            say(name, "failed", traceback.format_exc())
    unreal.get_editor_subsystem(unreal.LevelEditorSubsystem).save_current_level()
    return count["n"]


def shop_front(eas):
    """The walk-in shop gets a real front: the kit's glazed door on the swinging leaf, a painted frame round
    the door and the window, mullions and glass in the window.  Returns the number of actors added."""
    from golmok import corner_shop

    door = next((a for a in eas.get_all_level_actors() if a.get_actor_label() == "Shop_Door"), None)
    if door is None:
        return 0
    x0, y0 = corner_shop.SHOP_X0, corner_shop.SHOP_Y0
    f = door.get_actor_location().z - 112.5  # top of the shop floor
    added = 0
    leaf = put(eas, "Door_2", x0 + 120.0, y0 + corner_shop.WALL / 2.0, f, 180.0, "Kit/Shop")
    if leaf is not None:
        leaf.set_actor_scale3d(unreal.Vector(1.5, 1.0, 225.0 / 220.0))
        leaf.static_mesh_component.set_mobility(unreal.ComponentMobility.MOVABLE)
        leaf.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        leaf.attach_to_actor(door, "", unreal.AttachmentRule.KEEP_WORLD, unreal.AttachmentRule.KEEP_WORLD,
                             unreal.AttachmentRule.KEEP_WORLD, False)
        door.static_mesh_component.set_visibility(False)  # the plain leaf stays as the hinge the game turns
        added += 1
    frame = asset(f"{MAT}/MI_Kit_Frame_green")
    glass = asset(f"{MAT}/M_Kit_Glass")

    def bar(label, lx, ly, cz, sx, sy, sz, mat):
        a = eas.spawn_actor_from_class(unreal.StaticMeshActor, unreal.Vector(x0 + lx, y0 + ly, f + cz), unreal.Rotator(roll=0.0, pitch=0.0, yaw=0.0))
        a.static_mesh_component.set_static_mesh(asset("/Engine/BasicShapes/Cube"))
        a.set_actor_scale3d(unreal.Vector(sx / 100.0, sy / 100.0, sz / 100.0))
        if mat is not None:
            a.static_mesh_component.set_material(0, mat)
        a.static_mesh_component.set_collision_enabled(unreal.CollisionEnabled.NO_COLLISION)
        a.set_folder_path("Kit/Shop")
        a.set_actor_label(f"ShopFront_{label}")
        a.set_editor_property("tags", [unreal.Name(TAG)])

    for label, lx, ly, cz, sx, sy, sz, mat in shop_front_parts():
        bar(label, lx, ly, cz, sx, sy, sz, glass if mat == "glass" else frame)
        added += 1
    return added


def shop_front_parts():
    """(label, x, y, z centre above the shop floor, size x, y, z, material) of the frame and glass of the shop
    front, in the shop's own cm.  The door opening is x 120..270, 225 high; the window x 380..780, z 90..230.  Pure."""
    t, d, y = 7.0, 20.0, 7.5  # member thickness, depth through the wall, wall centre
    parts = [
        ("DoorJambL", 120.0 - t / 2.0, y, 116.0, t, d, 232.0, "frame"),
        ("DoorJambR", 270.0 + t / 2.0, y, 116.0, t, d, 232.0, "frame"),
        ("DoorHead", 195.0, y, 225.0 + t / 2.0, 150.0 + 2.0 * t, d, t, "frame"),
        ("WinSill", 580.0, y - 3.0, 90.0 - t / 2.0, 400.0 + 2.0 * t, d + 8.0, t, "frame"),
        ("WinHead", 580.0, y, 230.0 + t / 2.0, 400.0 + 2.0 * t, d, t, "frame"),
        ("WinJambL", 380.0 - t / 2.0, y, 160.0, t, d, 140.0, "frame"),
        ("WinJambR", 780.0 + t / 2.0, y, 160.0, t, d, 140.0, "frame"),
        ("WinMullion0", 513.0, y, 160.0, 5.0, 10.0, 140.0, "frame"),
        ("WinMullion1", 647.0, y, 160.0, 5.0, 10.0, 140.0, "frame"),
        ("WinTransom", 580.0, y, 200.0, 400.0, 10.0, 4.0, "frame"),
        ("WinGlass", 580.0, y, 160.0, 400.0, 1.0, 140.0, "glass"),
    ]
    return parts


def import_meshes(fbx_dir):
    """Import every FBX of the kit into MESH.  Returns the number of files."""
    tasks = []
    for f in sorted(os.listdir(fbx_dir)):
        if not f.lower().endswith(".fbx"):
            continue
        t = unreal.AssetImportTask()
        t.set_editor_property("filename", os.path.join(fbx_dir, f))
        t.set_editor_property("destination_path", MESH)
        t.set_editor_property("automated", True)
        t.set_editor_property("replace_existing", True)
        t.set_editor_property("save", True)
        tasks.append(t)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    return len(tasks)


def run(src, level=LEVEL, force=False):
    """Build the alley level from the unpacked kit in folder `src` (the folder that holds Exports and
    Textures).  The meshes and materials are made once; force=True makes them again.  Returns the number
    of kit actors in the level."""
    _src["tex"] = os.path.join(src, TEX_FOLDER)
    try:
        if force or not unreal.EditorAssetLibrary.does_asset_exist(f"{MESH}/Roof_4x4"):
            say("imported", import_meshes(os.path.join(src, FBX_FOLDER)), "fbx files")
            prepare_assets()
        elif not unreal.EditorAssetLibrary.does_asset_exist(f"{MAT}/M_Kit_Kerb"):  # materials of an older build
            prepare_assets()
        n = build_level(level)
    except Exception:
        unreal.log_error("kit_alley: failed: " + traceback.format_exc())
        raise
    say("done -", n, "kit actors in", level)
    return n

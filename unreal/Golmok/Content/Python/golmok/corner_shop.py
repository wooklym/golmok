"""Corner shop (QA5-A): a small shop the player can walk into, on the empty lot west of the start.

MVP goal 3 is "one shop interior entered through a door".  Until a scanned interior exists, this
module builds one from engine basic shapes: four walls with a door and a window opening, a roof,
shelves with goods, a counter, a fridge, a table with stools and two warm ceiling lights.
Everything is tagged GolmokShop and rebuilt from scratch on every call (same seed, same result).
"""

import math
import os
import random

import unreal

from . import cc0_textures, night_light, ph_models

SHOP_TAG = "GolmokShop"
SHOP_FOLDER = "Props/Shop"
FLOOR_TAG = "GolmokShopFloor"  # UGolmokShopSubsystem finds the room by this tag
DOOR_TAG = "GolmokShopDoor"  # QA8-B: UGolmokShopSubsystem swings this leaf open when the player is near
SHOP_X0 = -7000.0  # south-west corner of the shop in level cm (the lot was probed: open, flat terrain)
SHOP_Y0 = 11500.0
WIDTH = 900.0  # along +x
DEPTH = 700.0  # along +y
HEIGHT = 300.0
WALL = 15.0
SEED = 20261209
LIGHT_CANDELA = 8.0
LIGHT_RADIUS_CM = 900.0
LIGHT_COLOR = (1.0, 0.80, 0.58)
SPILL_CANDELA = 12.0
SPILL_RADIUS_CM = 520.0
# QA7-F: the shop name on the sign board is one row of the facade sign atlas (golmok.materials builds the texture).
SIGN_ATLAS = "/Game/Golmok/Materials/T_SignAtlas"
SIGN_MATERIAL = "/Game/Golmok/Materials/Props/M_ShopSign"
SIGN_ROW = 0  # "연남슈퍼" (tools/scripts/make_sign_atlas.py NAMES)
SIGN_ROWS = 16
SIGN_FLIP_U = False
SIGN_FLIP_V = False
CUBE = "/Engine/BasicShapes/Cube.Cube"
CYLINDER = "/Engine/BasicShapes/Cylinder.Cylinder"
BASIC_MATERIAL = "/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"
COLORS = {
    "floor": (0.42, 0.30, 0.20),
    "wall": (0.82, 0.78, 0.68),
    "roof": (0.20, 0.21, 0.23),
    "sign": (0.07, 0.25, 0.17),
    "cream": (0.90, 0.86, 0.72),
    "counter_top": (0.42, 0.38, 0.33),  # QA50-B: the cream top blew out to white
    "awning": (0.62, 0.14, 0.10),
    "wood": (0.33, 0.21, 0.12),
    "white": (0.88, 0.89, 0.90),
    "dark": (0.08, 0.08, 0.09),
    "mat": (0.25, 0.10, 0.08),
    "red": (0.70, 0.12, 0.10),
    "yellow": (0.85, 0.66, 0.10),
    "green": (0.16, 0.45, 0.20),
    "blue": (0.12, 0.28, 0.62),
    "orange": (0.85, 0.40, 0.08),
    "signtext": (0.90, 0.86, 0.72),  # only when the atlas is missing; otherwise M_ShopSign
    "g_red": (0.58, 0.20, 0.18),
    "g_yellow": (0.78, 0.66, 0.30),
    "g_green": (0.28, 0.46, 0.30),
    "g_blue": (0.24, 0.36, 0.58),
    "g_orange": (0.76, 0.46, 0.22),
    "g_cream": (0.86, 0.82, 0.72),
    "g_brown": (0.36, 0.24, 0.16),
    "door": (0.13, 0.27, 0.20),  # QA9-C: painted door leaf
    "paper": (0.93, 0.92, 0.88),
    "dado": (0.20, 0.36, 0.30),
}
# QA18: every box, tin and bottle on the shelves carries one cell of the label atlas (tools/scripts/make_goods_atlas.py).
GOODS_ATLAS_PNG = "Golmok/Signs/goods_atlas.png"  # under Content
GOODS_ATLAS = "/Game/Golmok/Materials/T_GoodsAtlas"
GOODS_MATERIAL = "/Game/Golmok/Materials/Props/M_ShopGoods"
GOODS_COLS = 8
GOODS_ROWS = 4
GOODS = tuple(f"goods_{i:02d}" for i in range(GOODS_COLS * GOODS_ROWS))
COLORS = {**COLORS, **{name: (0.62, 0.56, 0.48) for name in GOODS}}  # the flat colour when the atlas is missing
GOODS_HLSL = """
float2 cell = float2(Col, Row);
float2 uv = (cell + frac(UV) * 0.94 + 0.03) / float2(COLS, ROWS);
return Texture2DSample(Tex, TexSampler, uv).rgb;
"""
# QA21-E: the three west-wall posters carry one panel of the poster atlas (QA21-D, three panels side by side).
POSTER_ATLAS_PNG = "Golmok/Signs/poster_atlas.png"  # under Content
POSTER_ATLAS = "/Game/Golmok/Materials/T_PosterAtlas"
POSTER_MATERIAL = "/Game/Golmok/Materials/Props/M_ShopPoster"
POSTERS = ("poster_0", "poster_1", "poster_2", "poster_3")
COLORS = {
    **COLORS,
    "poster_0": (0.8, 0.3, 0.25),  # the flat colours when the poster atlas is missing
    "poster_1": (0.5, 0.7, 0.85),
    "poster_2": (0.9, 0.8, 0.3),
    "poster_3": (0.93, 0.92, 0.88),  # QA22-E: the calendar panel's paper colour without the atlas
}
POSTER_HLSL = """
float2 uv = float2((Col + frac(UV.x)) / 4.0, frac(UV.y));
return Texture2DSample(Tex, TexSampler, uv).rgb;
"""
# QA7-F: what stands on a shelf board: (shape, width, depth, height) in cm - bottles, cup noodles, bags, boxes, tins.
GOODS_KINDS = (
    ("cyl", 7.0, 7.0, 22.0),
    ("cyl", 11.0, 11.0, 10.0),
    ("cube", 15.0, 6.0, 21.0),
    ("cube", 10.0, 10.0, 14.0),
    ("cube", 20.0, 12.0, 8.0),
    ("cyl", 8.0, 8.0, 11.0),
)


def shop_parts(x0=SHOP_X0, y0=SHOP_Y0, ground=0.0):
    """Every solid of the shop as a dict: label, shape ("cube" or "cyl"), x, y, z (centre, level cm),
    sx, sy, sz (size in cm), roll (degrees), color (key of COLORS, or "glow"), collide.  Pure (no unreal)."""
    f = ground + 10.0  # top of the floor slab
    parts = []

    def box(label, lx, ly, cz, sx, sy, sz, color, collide=True, roll=0.0, shape="cube"):
        parts.append({"label": label, "shape": shape, "x": x0 + lx, "y": y0 + ly, "z": cz,
                      "sx": sx, "sy": sy, "sz": sz, "roll": roll, "color": color, "collide": collide})

    # shell
    box("Floor", 450.0, 350.0, ground + 5.0, WIDTH, DEPTH, 10.0, "floor")
    box("Roof", 450.0, 350.0, f + HEIGHT + 6.0, WIDTH + 40.0, DEPTH + 60.0, 12.0, "roof")
    box("WallN", 450.0, DEPTH - WALL / 2.0, f + 150.0, WIDTH, WALL, HEIGHT, "wall")
    box("WallW", WALL / 2.0, 350.0, f + 150.0, WALL, DEPTH, HEIGHT, "wall")
    box("WallE", WIDTH - WALL / 2.0, 350.0, f + 150.0, WALL, DEPTH, HEIGHT, "wall")
    # south wall: door opening 120..270 (225 high), window opening 380..780 (90..230)
    box("WallS_A", 60.0, WALL / 2.0, f + 150.0, 120.0, WALL, HEIGHT, "wall")
    box("WallS_Lintel", 195.0, WALL / 2.0, f + 262.5, 150.0, WALL, 75.0, "wall")
    box("WallS_B", 325.0, WALL / 2.0, f + 150.0, 110.0, WALL, HEIGHT, "wall")
    box("WallS_Sill", 580.0, WALL / 2.0, f + 45.0, 400.0, WALL, 90.0, "wall")
    box("WallS_Head", 580.0, WALL / 2.0, f + 265.0, 400.0, WALL, 70.0, "wall")
    box("WallS_C", 840.0, WALL / 2.0, f + 150.0, 120.0, WALL, HEIGHT, "wall")
    # outside: doorstep, sign board with a stripe, awning over the window
    box("Step", 195.0, -45.0, f - 10.0, 200.0, 90.0, 10.0, "roof")
    box("Sign", 450.0, -5.0, f + 272.0, 720.0, 6.0, 48.0, "sign", collide=False)
    box("SignText", 450.0, -9.0, f + 272.0, 176.0, 2.0, 44.0, "signtext", collide=False)
    box("Awning", 580.0, -55.0, f + 236.0, 430.0, 115.0, 5.0, "awning", collide=False, roll=-18.0)
    box("Mat", 195.0, 70.0, f + 0.5, 120.0, 70.0, 1.0, "mat", collide=False)
    # QA8-B: the door leaf fills the opening when closed; no collision, so it never traps the player
    box("Door", 195.0, WALL / 2.0, f + 112.5, 150.0, 4.0, 225.0, "door", collide=False)
    # counter by the east wall, with a till
    box("Counter", 770.0, 430.0, f + 47.5, 60.0, 220.0, 95.0, "wood")
    box("CounterTop", 770.0, 430.0, f + 97.0, 70.0, 230.0, 4.0, "counter_top", collide=False)
    box("Till", 770.0, 380.0, f + 110.0, 30.0, 36.0, 22.0, "dark", collide=False)
    # QA9-C: what the look cards describe: candy jar and coin dish by the till, last year's calendar on the wall
    box("CandyJar", 770.0, 335.0, f + 108.0, 13.0, 13.0, 18.0, "g_red", collide=False, shape="cyl")
    box("CandyLid", 770.0, 335.0, f + 118.5, 14.0, 14.0, 3.0, "dark", collide=False, shape="cyl")
    box("CoinDish", 762.0, 425.0, f + 100.0, 14.0, 14.0, 2.0, "g_cream", collide=False, shape="cyl")
    # QA22-E: the calendar wears the atlas's fourth panel (poster_3); its art carries the red head band,
    # so the old CalendarHead plate is gone and nothing covers the picture.
    box("Calendar", WIDTH - WALL - 1.5, 430.0, f + 175.0, 2.0, 34.0, 46.0, "poster_3", collide=False)
    # fridge in the north-west corner with a lit front
    box("Fridge", 55.0, 600.0, f + 95.0, 70.0, 80.0, 190.0, "white")
    box("FridgeGlow", 91.0, 600.0, f + 105.0, 2.0, 66.0, 150.0, "glow", collide=False)
    # QA9-C: banana milk and cider on three racks behind the fridge door
    for r, rz in enumerate((40.0, 90.0, 140.0)):
        box(f"FridgeRack_{r}", 93.0, 600.0, f + rz, 4.0, 66.0, 1.5, "dark", collide=False)
        for k in range(7):
            drink = "g_yellow" if (k + r) % 2 == 0 else "g_green"
            box(f"FridgeDrink_{r}_{k}", 95.0, 573.0 + 9.0 * k, f + rz + 8.0, 6.0, 6.0, 14.0, drink, collide=False, shape="cyl")
    # table and two stools by the window
    box("TableTop", 580.0, 110.0, f + 72.0, 110.0, 60.0, 4.0, "wood", collide=False)
    box("TableLeg", 580.0, 110.0, f + 35.0, 8.0, 8.0, 70.0, "dark", shape="cyl")
    # QA9-C: a cup of noodles waiting on the window table, chopsticks across it
    box("CupNoodle", 560.0, 105.0, f + 79.5, 10.0, 10.0, 11.0, "g_cream", collide=False, shape="cyl")
    box("CupNoodleLid", 560.0, 105.0, f + 85.5, 10.5, 10.5, 1.0, "red", collide=False, shape="cyl")
    box("Chopsticks", 560.0, 105.0, f + 86.5, 16.0, 1.2, 0.6, "wood", collide=False)
    box("Stool_0", 525.0, 180.0, f + 22.0, 30.0, 30.0, 44.0, "awning", shape="cyl")
    box("Stool_1", 635.0, 180.0, f + 22.0, 30.0, 30.0, 44.0, "awning", shape="cyl")
    # ceiling lamps (lit panels; the lights themselves are spawned by ensure_shop)
    box("Lamp_0", 300.0, 350.0, f + HEIGHT - 3.0, 60.0, 60.0, 4.0, "glow", collide=False)
    box("Lamp_1", 620.0, 350.0, f + HEIGHT - 3.0, 60.0, 60.0, 4.0, "glow", collide=False)

    # QA20: wall decor so the room is not a bare box
    # (a) painted dado with a wood rail on top, west and east walls
    box("Dado_W", 17.0, 280.0, f + 45.0, 2.0, 520.0, 90.0, "dado", collide=False)
    box("DadoRail_W", 17.5, 280.0, f + 93.0, 3.0, 520.0, 6.0, "wood", collide=False)
    box("Dado_E", 883.0, 350.0, f + 45.0, 2.0, 660.0, 90.0, "dado", collide=False)
    box("DadoRail_E", 882.5, 350.0, f + 93.0, 3.0, 660.0, 6.0, "wood", collide=False)
    # (b) three posters with a head band, west wall (QA22-E: the atlas's fourth panel is the calendar, not a wall poster)
    poster_colors = POSTERS[:3]
    for i, ply in enumerate((120.0, 250.0, 380.0)):
        box(f"Poster_{i}", 16.5, ply, f + 170.0, 1.0, 60.0, 84.0, poster_colors[i], collide=False)
        box(f"PosterHead_{i}", 17.1, ply, f + 205.0, 1.0, 60.0, 14.0, "cream", collide=False)
    # (c) a square clock panel on the east wall (QA20-H: a thin cube with its thickness along x
    #     faces the room directly; roll turns around the x axis, which only shows a cylinder's side)
    clk_z = f + 215.0
    box("WallClock", 882.0, 250.0, clk_z, 4.0, 34.0, 34.0, "cream", collide=False)
    box("WallClockFace", 879.5, 250.0, clk_z, 1.0, 28.0, 28.0, "white", collide=False)
    box("WallClockHand_0", 878.8, 250.0, clk_z + 5.0, 0.6, 1.5, 11.0, "dark", collide=False)
    box("WallClockHand_1", 878.8, 254.0, clk_z, 0.6, 9.0, 1.5, "dark", collide=False)
    # QA21-H: twelve tick marks around the dial centre (y 250.0, clk_z) at radius 11.5, so the
    # face reads as a clock; every third mark (3·6·9·12시) is thicker.
    for k in range(12):
        a = math.radians(30.0 * k)
        ty = 250.0 + 11.5 * math.sin(a)
        tz = clk_z + 11.5 * math.cos(a)
        ts = 2.6 if k % 3 == 0 else 1.6
        box(f"WallClockTick_{k}", 878.9, ty, tz, 0.4, ts, ts, "dark", collide=False)
    # (d) two fluorescent tubes along the ceiling
    box("Tube_0", 300.0, 180.0, f + HEIGHT - 8.0, 120.0, 12.0, 5.0, "glow", collide=False)
    box("Tube_1", 620.0, 520.0, f + HEIGHT - 8.0, 120.0, 12.0, 5.0, "glow", collide=False)
    # (e) a mat in front of the counter
    box("Rug", 690.0, 430.0, f + 0.5, 150.0, 90.0, 1.0, "g_brown", collide=False)
    # (f) an umbrella stand by the door
    box("UmbrellaStand", 60.0, 60.0, f + 25.0, 26.0, 26.0, 50.0, "dark", shape="cyl")
    for i, (ux, ucolor) in enumerate(((57.0, "g_blue"), (63.0, "red"))):
        box(f"Umbrella_{i}", ux, 60.0, f + 40.0, 3.0, 3.0, 80.0, ucolor, collide=False, shape="cyl")

    rng = random.Random(SEED)

    def goods(prefix, lx, ly, z_top, length, along_x=True):
        # QA7-F: one kind of thing per board, in runs of three of the same colour, like a stocked shelf.
        # QA21-G: a shelf that repeats one cylinder and one box edge to edge reads as a pattern, not
        # as stock, so 15% of the spots stay empty and every item gets its own scale (0.92~1.08).
        shape, w, d, h = rng.choice(GOODS_KINDS)
        colors = rng.sample(GOODS, 2)
        pitch = w + 4.0
        n = int(length // pitch)
        for k in range(n):
            if rng.random() < 0.15:  # QA21-G: leave this spot empty (label k is skipped)
                continue
            scale = rng.uniform(0.92, 1.08)
            off = -(n - 1) * pitch / 2.0 + pitch * k
            gx, gy = (lx + off, ly) if along_x else (lx, ly + off)
            sx, sy = (w, d) if along_x else (d, w)
            gh = h * scale
            box(f"{prefix}_{k}", gx, gy, z_top + gh / 2.0, sx * scale, sy * scale, gh,
                colors[(k // 3) % 2], collide=False, shape=shape)

    # three shelf units along the north wall, four boards each
    for u, lx in enumerate((230.0, 430.0, 630.0)):
        box(f"ShelfBack_{u}", lx, DEPTH - WALL - 4.0, f + 100.0, 180.0, 6.0, 200.0, "wood")
        for b, h in enumerate((20.0, 70.0, 120.0, 170.0)):
            box(f"ShelfBoard_{u}_{b}", lx, DEPTH - WALL - 25.0, f + h, 180.0, 38.0, 4.0, "wood")
            goods(f"Goods_{u}_{b}", lx, DEPTH - WALL - 25.0, f + h + 2.0, 170.0)
            box(f"ShelfTag_{u}_{b}", lx, DEPTH - WALL - 44.5, f + h, 176.0, 1.0, 3.0, "white", collide=False)
    # QA9-C: the dusty matchboxes at the front of the lowest board
    for k in range(3):
        box(f"Matchbox_{k}", 160.0 + 7.0 * k, DEPTH - WALL - 41.0, f + 23.0, 5.0, 3.5, 1.6, "g_brown", collide=False)
    # a low stand in the middle of the room
    box("Stand", 350.0, 330.0, f + 45.0, 240.0, 55.0, 90.0, "wood")
    goods("StandGoods", 350.0, 330.0, f + 90.0, 230.0)
    return parts


def light_points(x0=SHOP_X0, y0=SHOP_Y0, ground=0.0):
    """Level positions (x, y, z) of the two ceiling lights.  Pure."""
    z = ground + 10.0 + HEIGHT - 35.0
    return [(x0 + 300.0, y0 + 350.0, z), (x0 + 620.0, y0 + 350.0, z)]


def spill_points(x0=SHOP_X0, y0=SHOP_Y0, ground=0.0):
    """Spill spots (x, y, z) just outside the shop front, at the window and the door.  Pure."""
    z = ground + 240.0
    return [(x0 + 580.0, y0 - 70.0, z), (x0 + 195.0, y0 - 70.0, z)]


SIGN_HLSL = """
float u = FLIP_U > 0.5 ? 1.0 - UV.x : UV.x;
float v = FLIP_V > 0.5 ? 1.0 - UV.y : UV.y;
float a = Texture2DSampleLevel(Tex, TexSampler, float2(u, (ROW + v) / ROWS), 0).r;
return lerp(float3(0.07, 0.25, 0.17), float3(0.92, 0.90, 0.80), a);
"""


def sign_code(row=SIGN_ROW, rows=SIGN_ROWS, flip_u=SIGN_FLIP_U, flip_v=SIGN_FLIP_V):
    """SIGN_HLSL with the constants written in.  Pure."""
    return (
        SIGN_HLSL.replace("FLIP_U", "1.0" if flip_u else "0.0")
        .replace("FLIP_V", "1.0" if flip_v else "0.0")
        .replace("ROWS", f"{float(rows):.1f}")
        .replace("ROW", f"{float(row):.1f}")
    )


def _sign_material():
    """M_ShopSign: the shop name (one atlas row) in cream on the sign green, faintly lit.  None without the atlas."""
    eal = unreal.EditorAssetLibrary
    if not eal.does_asset_exist(SIGN_ATLAS):
        unreal.log_warning(f"corner_shop: {SIGN_ATLAS} missing - sign without a name")
        return None
    from . import materials

    mel = unreal.MaterialEditingLibrary
    if eal.does_asset_exist(SIGN_MATERIAL):
        mat = eal.load_asset(SIGN_MATERIAL)
        mel.delete_all_material_expressions(mat)
    else:
        folder, name = SIGN_MATERIAL.rsplit("/", 1)
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    uv = mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -700, 0)
    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureObject, -700, 160)
    tex.set_editor_property("texture", eal.load_asset(SIGN_ATLAS))
    tex.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    custom = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -400, 0)
    custom.set_editor_property("code", sign_code())
    custom.set_editor_property("description", "GolmokShopSign")
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    custom.set_editor_property("inputs", [materials._custom_input(n) for n in ("UV", "Tex")])
    mel.connect_material_expressions(uv, "", custom, "UV")
    mel.connect_material_expressions(tex, "", custom, "Tex")
    glow = mel.create_material_expression(mat, unreal.MaterialExpressionMultiply, -150, 160)
    glow.set_editor_property("const_b", 0.012)
    mel.connect_material_expressions(custom, "", glow, "A")
    mel.connect_material_property(custom, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(glow, "", unreal.MaterialProperty.MP_EMISSIVE_COLOR)
    mel.recompile_material(mat)
    eal.save_loaded_asset(mat)
    return mat


def _goods_material():
    """M_ShopGoods: one cell (scalars Col, Row) of the goods label atlas.  None without the PNG."""
    eal = unreal.EditorAssetLibrary
    png = os.path.join(unreal.Paths.project_content_dir(), GOODS_ATLAS_PNG)
    if not os.path.isfile(png):
        unreal.log_warning(f"corner_shop: {png} missing - goods in flat colours")
        return None
    from . import materials

    folder, name = GOODS_ATLAS.rsplit("/", 1)
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", png)
    task.set_editor_property("destination_path", folder)
    task.set_editor_property("destination_name", name)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    atlas = eal.load_asset(GOODS_ATLAS)
    if atlas is None:
        unreal.log_warning(f"corner_shop: import of {png} failed - goods in flat colours")
        return None
    mel = unreal.MaterialEditingLibrary
    if eal.does_asset_exist(GOODS_MATERIAL):
        mat = eal.load_asset(GOODS_MATERIAL)
        mel.delete_all_material_expressions(mat)
    else:
        folder, name = GOODS_MATERIAL.rsplit("/", 1)
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    uv = mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -700, 0)
    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureObject, -700, 160)
    tex.set_editor_property("texture", atlas)
    tex.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    col = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -700, 320)
    col.set_editor_property("parameter_name", "Col")
    row = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -700, 420)
    row.set_editor_property("parameter_name", "Row")
    custom = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -400, 0)
    custom.set_editor_property("code", GOODS_HLSL.replace("COLS", f"{float(GOODS_COLS):.1f}").replace("ROWS", f"{float(GOODS_ROWS):.1f}"))
    custom.set_editor_property("description", "GolmokShopGoods")
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    custom.set_editor_property("inputs", [materials._custom_input(n) for n in ("UV", "Tex", "Col", "Row")])
    mel.connect_material_expressions(uv, "", custom, "UV")
    mel.connect_material_expressions(tex, "", custom, "Tex")
    mel.connect_material_expressions(col, "", custom, "Col")
    mel.connect_material_expressions(row, "", custom, "Row")
    rough = mel.create_material_expression(mat, unreal.MaterialExpressionConstant, -150, 200)
    rough.set_editor_property("r", 0.45)
    mel.connect_material_property(custom, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.connect_material_property(rough, "", unreal.MaterialProperty.MP_ROUGHNESS)
    mel.recompile_material(mat)
    eal.save_loaded_asset(mat)
    return mat


def _poster_material():
    """M_ShopPoster: one of three panels (scalar Col) of the poster atlas.  None without the PNG."""
    eal = unreal.EditorAssetLibrary
    png = os.path.join(unreal.Paths.project_content_dir(), POSTER_ATLAS_PNG)
    if not os.path.isfile(png):
        unreal.log_warning(f"corner_shop: {png} missing - posters in flat colours")
        return None
    from . import materials

    folder, name = POSTER_ATLAS.rsplit("/", 1)
    task = unreal.AssetImportTask()
    task.set_editor_property("filename", png)
    task.set_editor_property("destination_path", folder)
    task.set_editor_property("destination_name", name)
    task.set_editor_property("automated", True)
    task.set_editor_property("replace_existing", True)
    task.set_editor_property("save", True)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    atlas = eal.load_asset(POSTER_ATLAS)
    if atlas is None:
        unreal.log_warning(f"corner_shop: import of {png} failed - posters in flat colours")
        return None
    mel = unreal.MaterialEditingLibrary
    if eal.does_asset_exist(POSTER_MATERIAL):
        mat = eal.load_asset(POSTER_MATERIAL)
        mel.delete_all_material_expressions(mat)
    else:
        folder, name = POSTER_MATERIAL.rsplit("/", 1)
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
            name, folder, unreal.Material, unreal.MaterialFactoryNew()
        )
    uv = mel.create_material_expression(mat, unreal.MaterialExpressionTextureCoordinate, -700, 0)
    tex = mel.create_material_expression(mat, unreal.MaterialExpressionTextureObject, -700, 160)
    tex.set_editor_property("texture", atlas)
    tex.set_editor_property("sampler_type", unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    col = mel.create_material_expression(mat, unreal.MaterialExpressionScalarParameter, -700, 320)
    col.set_editor_property("parameter_name", "Col")
    custom = mel.create_material_expression(mat, unreal.MaterialExpressionCustom, -400, 0)
    custom.set_editor_property("code", POSTER_HLSL)
    custom.set_editor_property("description", "GolmokShopPoster")
    custom.set_editor_property("output_type", unreal.CustomMaterialOutputType.CMOT_FLOAT3)
    custom.set_editor_property("inputs", [materials._custom_input(n) for n in ("UV", "Tex", "Col")])
    mel.connect_material_expressions(uv, "", custom, "UV")
    mel.connect_material_expressions(tex, "", custom, "Tex")
    mel.connect_material_expressions(col, "", custom, "Col")
    mel.connect_material_property(custom, "", unreal.MaterialProperty.MP_BASE_COLOR)
    mel.recompile_material(mat)
    eal.save_loaded_asset(mat)
    return mat


def _materials():
    """One material instance per colour under /Game/Golmok/Materials/Props (created once), plus the lamp glow."""
    base = unreal.EditorAssetLibrary.load_asset(BASIC_MATERIAL)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    out = {"glow": night_light._glow_material()}
    for name, rgb in COLORS.items():
        path = f"/Game/Golmok/Materials/Props/MI_Shop_{name}"
        if unreal.EditorAssetLibrary.does_asset_exist(path):
            mi = unreal.EditorAssetLibrary.load_asset(path)
        else:
            mi = tools.create_asset(
                f"MI_Shop_{name}",
                "/Game/Golmok/Materials/Props",
                unreal.MaterialInstanceConstant,
                unreal.MaterialInstanceConstantFactoryNew(),
            )
            unreal.MaterialEditingLibrary.set_material_instance_parent(mi, base)
        textured = cc0_textures.surface_parent(f"MI_Shop_{name}")  # QA8-D
        if textured is not None:
            unreal.MaterialEditingLibrary.set_material_instance_parent(mi, textured)
        unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(
            mi, "Color", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0)
        )
        unreal.EditorAssetLibrary.save_loaded_asset(mi)
        out[name] = mi
    try:  # QA18: the goods carry labels
        goods = _goods_material()
    except Exception as exc:  # noqa: BLE001 - goods in flat colours are better than no shop
        unreal.log_warning(f"corner_shop: goods material failed: {exc}")
        goods = None
    if goods is not None:
        for i, name in enumerate(GOODS):
            mel = unreal.MaterialEditingLibrary
            mel.set_material_instance_parent(out[name], goods)
            mel.set_material_instance_scalar_parameter_value(out[name], "Col", float(i % GOODS_COLS))
            mel.set_material_instance_scalar_parameter_value(out[name], "Row", float(i // GOODS_COLS))
            unreal.EditorAssetLibrary.save_loaded_asset(out[name])
    try:  # QA21-E: the posters carry the poster atlas
        posters = _poster_material()
    except Exception as exc:  # noqa: BLE001 - posters in flat colours are better than no shop
        unreal.log_warning(f"corner_shop: poster material failed: {exc}")
        posters = None
    if posters is not None:
        for i, name in enumerate(POSTERS):
            mel = unreal.MaterialEditingLibrary
            mel.set_material_instance_parent(out[name], posters)
            mel.set_material_instance_scalar_parameter_value(out[name], "Col", float(i))
            unreal.EditorAssetLibrary.save_loaded_asset(out[name])
    try:
        sign = _sign_material()
    except Exception as exc:  # noqa: BLE001 - a sign without a name is better than no shop
        unreal.log_warning(f"corner_shop: sign material failed: {exc}")
        sign = None
    if sign is not None:
        out["signtext"] = sign
    return out


def ensure_shop():
    """Remove every actor tagged GolmokShop and build the shop again.  Returns the number of actors."""
    if not hasattr(unreal, "get_editor_subsystem"):  # headless test stubs have no editor subsystems
        return 0
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for actor in eas.get_all_level_actors():
        if any(str(t) == SHOP_TAG for t in actor.get_editor_property("tags")):
            eas.destroy_actor(actor)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    corners = [(SHOP_X0, SHOP_Y0), (SHOP_X0 + WIDTH, SHOP_Y0), (SHOP_X0, SHOP_Y0 + DEPTH),
               (SHOP_X0 + WIDTH, SHOP_Y0 + DEPTH), (SHOP_X0 + WIDTH / 2.0, SHOP_Y0 + DEPTH / 2.0)]
    heights = [night_light._ground_z(world, x, y) for x, y in corners]
    if any(h is None for h in heights):
        unreal.log_warning("corner_shop: no ground under the shop lot - skipped")
        return 0
    ground = max(heights)
    meshes = {"cube": unreal.EditorAssetLibrary.load_asset(CUBE), "cyl": unreal.EditorAssetLibrary.load_asset(CYLINDER)}
    mats = _materials()
    tags = [unreal.Name(SHOP_TAG)]
    count = 0
    # QA12-A: real plastic chairs (Poly Haven CC0) stand where the two cylinder stools are; the cylinders stay
    # as unseen blockers.  A chair, crates and a pot plant stand outside by the front wall.
    chairs = bool(ph_models.meshes("plastic_monobloc_chair_01"))
    floor = ground + 10.0
    models = (
        ("plastic_monobloc_chair_01", 525.0, 180.0, floor, 200.0),
        ("plastic_monobloc_chair_01", 635.0, 180.0, floor, 160.0),
        ("plastic_monobloc_chair_01", 720.0, -48.0, ground, 10.0),
        ("plastic_crate_01", 60.0, -34.0, ground, 90.0),
        ("plastic_crate_01", 60.0, -34.0, ground + 26.0, 78.0),
        ("cardboard_box_01", 110.0, -38.0, ground, 100.0),
        ("potted_plant_02", 340.0, -44.0, ground, 0.0),
        ("potted_plant_01", 820.0, -40.0, ground, 40.0),
        # QA18: a real till and the shop's pay phone on the counter, a fire extinguisher by the door,
        # and fruit for sale on a crate outside
        ("CashRegister_01", 770.0, 380.0, floor + 99.0, 90.0),
        ("korean_public_payphone_01", 772.0, 505.0, floor + 99.0, 90.0),
        ("korean_fire_extinguisher_01", 330.0, 45.0, floor, 0.0),
        ("wooden_crate_01", 455.0, -42.0, ground, 0.0),
        ("wicker_basket_01", 438.0, -42.0, ground + 35.0, 8.0),
        ("wicker_basket_01", 478.0, -40.0, ground + 35.0, -6.0),
    ) + tuple(("food_apple_01", 438.0 + dx, -42.0 + dy, ground + 38.0 + dz, 37.0 * k)
              for k, (dx, dy, dz) in enumerate(((-9, -5, 0), (0, 4, 0), (9, -4, 0), (-4, 5, 0), (5, -8, 0), (0, 0, 6), (-7, 0, 6)))
    ) + tuple(("food_pomegranate_01", 478.0 + dx, -40.0 + dy, ground + 38.0 + dz, 53.0 * k)
              for k, (dx, dy, dz) in enumerate(((-9, -5, 0), (2, 5, 0), (10, -4, 0), (-3, -7, 0), (0, 0, 7))))
    register = bool(ph_models.meshes("CashRegister_01"))
    for k, (name, lx, ly, z, turn) in enumerate(models):
        count += len(ph_models.spawn(eas, name, f"Shop_Model_{k}", unreal.Vector(SHOP_X0 + lx, SHOP_Y0 + ly, z), turn,
                                     SHOP_FOLDER, SHOP_TAG))
    for p in shop_parts(SHOP_X0, SHOP_Y0, ground):
        actor = eas.spawn_actor_from_class(
            unreal.StaticMeshActor, unreal.Vector(p["x"], p["y"], p["z"]), unreal.Rotator(p["roll"], 0.0, 0.0)
        )
        actor.set_actor_label(f"Shop_{p['label']}")
        actor.set_folder_path(SHOP_FOLDER)
        extra = {"Floor": [unreal.Name(FLOOR_TAG)], "Door": [unreal.Name(DOOR_TAG)]}.get(p["label"], [])
        actor.set_editor_property("tags", tags + extra)
        comp = actor.static_mesh_component
        comp.set_static_mesh(meshes[p["shape"]])
        comp.set_material(0, mats[p["color"]])
        comp.set_mobility(unreal.ComponentMobility.MOVABLE if p["label"] == "Door" else unreal.ComponentMobility.STATIC)
        comp.set_collision_profile_name("BlockAll" if p["collide"] else "NoCollision")
        if (chairs and p["label"].startswith("Stool")) or (register and p["label"] == "Till"):
            comp.set_visibility(False)
            actor.set_actor_hidden_in_game(True)
        actor.set_actor_scale3d(unreal.Vector(p["sx"] / 100.0, p["sy"] / 100.0, p["sz"] / 100.0))
        count += 1
    for i, (x, y, z) in enumerate(light_points(SHOP_X0, SHOP_Y0, ground)):
        light = eas.spawn_actor_from_class(unreal.PointLight, unreal.Vector(x, y, z), unreal.Rotator(0.0, 0.0, 0.0))
        light.set_actor_label(f"Shop_Light_{i}")
        light.set_folder_path(SHOP_FOLDER)
        light.set_editor_property("tags", tags)
        comp = light.get_component_by_class(unreal.PointLightComponent)
        comp.set_mobility(unreal.ComponentMobility.MOVABLE)
        comp.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
        comp.set_intensity(LIGHT_CANDELA)
        comp.set_light_color(unreal.LinearColor(LIGHT_COLOR[0], LIGHT_COLOR[1], LIGHT_COLOR[2], 1.0))
        comp.set_editor_property("attenuation_radius", LIGHT_RADIUS_CM)
        comp.set_editor_property("cast_shadows", True)  # without shadows the light leaks through the walls
        count += 1
    for i, (x, y, z) in enumerate(spill_points(SHOP_X0, SHOP_Y0, ground)):
        loc = unreal.Vector(x, y, z)
        light = eas.spawn_actor_from_class(unreal.PointLight, loc, unreal.Rotator(0.0, 0.0, 0.0))
        light.set_actor_label(f"Shop_Spill_{i}")
        light.set_folder_path(SHOP_FOLDER)
        light.set_editor_property("tags", list(tags) + [unreal.Name("GolmokNightLight")])  # QA25-F: 밤 꼬리표
        comp = light.get_component_by_class(unreal.PointLightComponent)
        comp.set_mobility(unreal.ComponentMobility.MOVABLE)
        comp.set_editor_property("intensity_units", unreal.LightUnits.CANDELAS)
        comp.set_intensity(SPILL_CANDELA)
        comp.set_light_color(unreal.LinearColor(LIGHT_COLOR[0], LIGHT_COLOR[1], LIGHT_COLOR[2], 1.0))
        comp.set_editor_property("attenuation_radius", SPILL_RADIUS_CM)
        comp.set_editor_property("cast_shadows", False)  # the pools sit outside the walls; no shadows needed
        count += 1
    unreal.log(f"corner_shop: {count} shop actors at ground {ground:.1f}")
    return count

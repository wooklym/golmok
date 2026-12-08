"""Alley props (QA3-D): utility poles with sagging wires, wall air-conditioner units, gas pipes and
plant pots along the walk line, built from engine basic shapes.

The walk line is walk_path of Config/Golmok/discoveries.json (the route the player can actually walk).  Every
STEP_CM along it a horizontal trace to each side finds the nearest wall; props are put against that
wall, so they follow the real building geometry.  Everything is tagged GolmokProp and rebuilt from
scratch on every call (same seed, same result).
"""

import math
import random

import unreal

from . import cc0_textures, night_light, ph_models

PROP_TAG = "GolmokProp"
PROP_FOLDER = "Props/Alley"
STEP_CM = 600.0  # one probe every 6 m of walk line
SIDE_REACH_CM = 900.0  # how far to each side a wall is looked for
POLE_EVERY = 4  # a utility pole every 4th probe (24 m), alternating sides
POLE_HEIGHT_CM = 850.0
SEED = 20261208
CYLINDER = "/Engine/BasicShapes/Cylinder.Cylinder"
CUBE = "/Engine/BasicShapes/Cube.Cube"
SPHERE = "/Engine/BasicShapes/Sphere.Sphere"
MANHOLE_EVERY = 5  # QA7-G: a manhole cover every 5th probe (30 m)
DRAIN_EVERY = 3  # QA7-G: a drain grate by the wall every 3rd probe (18 m)
BASIC_MATERIAL = "/Engine/BasicShapes/BasicShapeMaterial.BasicShapeMaterial"
COLORS = {
    "pole": (0.23, 0.22, 0.21),
    "wire": (0.02, 0.02, 0.02),
    "ac": (0.78, 0.78, 0.75),
    "gas": (0.80, 0.62, 0.08),
    "pot": (0.45, 0.20, 0.12),
    "plant": (0.10, 0.28, 0.09),
    "leaf": (0.16, 0.36, 0.12),
    "iron": (0.10, 0.10, 0.11),
    "curb": (0.46, 0.46, 0.44),
    "crate_r": (0.60, 0.14, 0.11),
    "crate_b": (0.13, 0.26, 0.52),
    "bag": (0.80, 0.82, 0.80),
}


def walk_points(positions, step_cm=STEP_CM):
    """Points every step_cm along the polyline through positions, each with the unit direction of
    its segment: [(x, y, dx, dy), ...].  Pure (no unreal)."""
    out = []
    carry = 0.0
    for (ax, ay), (bx, by) in zip(positions, positions[1:]):
        length = math.hypot(bx - ax, by - ay)
        if length < 1.0:
            continue
        dx, dy = (bx - ax) / length, (by - ay) / length
        t = carry
        while t < length:
            out.append((ax + dx * t, ay + dy * t, dx, dy))
            t += step_cm
        carry = t - length
    return out


def sag_points(a, b, sag_cm, pieces=6):
    """pieces + 1 points from a to b (x, y, z tuples) on a parabola that hangs sag_cm at the middle.  Pure."""
    pts = []
    for i in range(pieces + 1):
        t = i / pieces
        drop = 4.0 * sag_cm * t * (1.0 - t)
        pts.append((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t - drop))
    return pts


def _materials():
    """One dynamic-free material instance per colour under /Game/Golmok/Materials/Props (created once)."""
    base = unreal.EditorAssetLibrary.load_asset(BASIC_MATERIAL)
    tools = unreal.AssetToolsHelpers.get_asset_tools()
    out = {}
    for name, rgb in COLORS.items():
        path = f"/Game/Golmok/Materials/Props/MI_Prop_{name}"
        if unreal.EditorAssetLibrary.does_asset_exist(path):
            mi = unreal.EditorAssetLibrary.load_asset(path)
        else:
            mi = tools.create_asset(
                f"MI_Prop_{name}",
                "/Game/Golmok/Materials/Props",
                unreal.MaterialInstanceConstant,
                unreal.MaterialInstanceConstantFactoryNew(),
            )
            unreal.MaterialEditingLibrary.set_material_instance_parent(mi, base)
        textured = cc0_textures.surface_parent(f"MI_Prop_{name}")  # QA8-D
        if textured is not None:
            unreal.MaterialEditingLibrary.set_material_instance_parent(mi, textured)
        unreal.MaterialEditingLibrary.set_material_instance_vector_parameter_value(
            mi, "Color", unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0)
        )
        unreal.EditorAssetLibrary.save_loaded_asset(mi)
        out[name] = mi
    return out


def _part(eas, mesh, label, location, rotation, scale, material, collide=False):
    actor = eas.spawn_actor_from_class(unreal.StaticMeshActor, location, rotation)
    actor.set_actor_label(label)
    actor.set_folder_path(PROP_FOLDER)
    prop_tags = [unreal.Name(PROP_TAG)]
    actor.set_editor_property("tags", prop_tags)
    comp = actor.static_mesh_component
    comp.set_static_mesh(mesh)
    comp.set_material(0, material)
    comp.set_mobility(unreal.ComponentMobility.STATIC)
    if collide:  # things that stand on the ground block the player, but never the camera boom
        comp.set_collision_profile_name("BlockAll")
        comp.set_collision_response_to_channel(unreal.CollisionChannel.ECC_CAMERA, unreal.CollisionResponseType.ECR_IGNORE)
    else:
        comp.set_collision_profile_name("NoCollision")
    actor.set_actor_scale3d(scale)
    return actor


def _blocker(eas, cube, label, x, y, ground, yaw, width, depth, height, material):
    """QA10-B: an invisible box that makes the player walk around a model that has no collision of its own."""
    actor = _part(eas, cube, label, unreal.Vector(x, y, ground + height / 2.0), unreal.Rotator(0.0, 0.0, yaw),
                  unreal.Vector(width / 100.0, depth / 100.0, height / 100.0), material, collide=True)
    actor.static_mesh_component.set_visibility(False)
    actor.set_actor_hidden_in_game(True)
    return actor


def _model(eas, name, label, x, y, ground, yaw, scale=1.0):
    """QA10-B: a Poly Haven model standing on the ground; the number of actors it made (0 = not available)."""
    return len(ph_models.spawn(eas, name, label, unreal.Vector(x, y, ground), yaw, PROP_FOLDER, PROP_TAG, scale))


def bush_blobs(rng):
    """Three to five leaf blobs of a pot plant: [(dx, dy, dz, diameter cm), ...] around the top of the pot.  Pure."""
    out = [(0.0, 0.0, 22.0, rng.uniform(34.0, 42.0))]
    for _ in range(rng.randint(2, 4)):
        out.append((rng.uniform(-12.0, 12.0), rng.uniform(-12.0, 12.0), rng.uniform(26.0, 50.0), rng.uniform(20.0, 30.0)))
    return out


def _wall(world, x, y, z, dx, dy):
    """(hit x, hit y, wall yaw degrees) of the first wall from (x, y, z) towards (dx, dy), or None."""
    hit = unreal.SystemLibrary.line_trace_single(
        world,
        unreal.Vector(x, y, z),
        unreal.Vector(x + dx * SIDE_REACH_CM, y + dy * SIDE_REACH_CM, z),
        unreal.TraceTypeQuery.TRACE_TYPE_QUERY1,
        True,
        [],
        unreal.DrawDebugTrace.NONE,
        True,
    )
    if not hit:
        return None
    t = hit.to_tuple()
    loc, normal = t[4], t[6]
    return loc.x, loc.y, math.degrees(math.atan2(normal.y, normal.x))


def ensure_props():
    """Remove every actor tagged GolmokProp and build the props again.  Returns the number of actors."""
    if not hasattr(unreal, "get_editor_subsystem"):  # headless test stubs have no editor subsystems
        return 0
    eas = unreal.get_editor_subsystem(unreal.EditorActorSubsystem)
    for actor in eas.get_all_level_actors():
        if any(str(t) == PROP_TAG for t in actor.get_editor_property("tags")):
            eas.destroy_actor(actor)
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    cyl = unreal.EditorAssetLibrary.load_asset(CYLINDER)
    cube = unreal.EditorAssetLibrary.load_asset(CUBE)
    sphere = unreal.EditorAssetLibrary.load_asset(SPHERE)
    mats = _materials()
    rng = random.Random(SEED)
    zero = unreal.Rotator(0.0, 0.0, 0.0)
    count = 0
    pole_tops = []
    positions = night_light.walk_path()
    for i, (x, y, dx, dy) in enumerate(walk_points(positions)):
        ground = night_light._ground_z(world, x, y)
        if ground is None:
            continue
        if i % MANHOLE_EVERY == 2:  # QA7-G: manhole cover on the walk line
            _part(eas, cyl, f"Prop_Manhole_{i:03d}", unreal.Vector(x + dx * 150.0, y + dy * 150.0, ground + 0.6), zero,
                  unreal.Vector(0.62, 0.62, 0.012), mats["iron"])
            count += 1
        for side in (1.0, -1.0):
            sx, sy = -dy * side, dx * side  # unit vector to this side of the walk line
            wall = _wall(world, x, y, ground + 150.0, sx, sy)
            if wall is None:
                continue
            wx, wy, yaw = wall
            wall_rot = unreal.Rotator(0.0, 0.0, yaw)
            roll = rng.random()
            # QA7-G: a concrete kerb along the foot of the wall, and now and then a drain grate in front of it
            _part(eas, cube, f"Prop_Curb_{i:03d}_{int(side)}", unreal.Vector(wx - sx * 7.0, wy - sy * 7.0, ground + 4.0),
                  wall_rot, unreal.Vector(0.14, 3.0, 0.10), mats["curb"])
            count += 1
            if i % DRAIN_EVERY == 1:
                _part(eas, cube, f"Prop_Drain_{i:03d}_{int(side)}", unreal.Vector(wx - sx * 32.0, wy - sy * 32.0, ground + 0.5),
                      wall_rot, unreal.Vector(0.30, 0.50, 0.012), mats["iron"])
                count += 1
            if i % POLE_EVERY == 0 and side == (1.0 if (i // POLE_EVERY) % 2 == 0 else -1.0):
                px, py = wx - sx * 45.0, wy - sy * 45.0
                _part(eas, cyl, f"Prop_Pole_{i:03d}", unreal.Vector(px, py, ground + POLE_HEIGHT_CM / 2.0), zero,
                      unreal.Vector(0.28, 0.28, POLE_HEIGHT_CM / 100.0), mats["pole"], collide=True)
                _part(eas, cube, f"Prop_PoleArm_{i:03d}", unreal.Vector(px, py, ground + POLE_HEIGHT_CM - 60.0),
                      unreal.Rotator(0.0, 0.0, math.degrees(math.atan2(dy, dx)) + 90.0),
                      unreal.Vector(1.6, 0.08, 0.08), mats["pole"])
                pole_tops.append((px, py, ground + POLE_HEIGHT_CM - 55.0))
                count += 2
                # QA10-B: a utility box at the foot of every other pole, its back to the wall
                if (i // POLE_EVERY) % 2 == 0:
                    count += _model(eas, "utility_box_01", f"Prop_UtilityBox_{i:03d}", wx - sx * 26.0 + dx * 70.0,
                                    wy - sy * 26.0 + dy * 70.0, ground, yaw + 90.0)
                continue
            if roll < 0.45:  # air-conditioner outdoor unit on a bracket, first-floor height
                _part(eas, cube, f"Prop_AC_{i:03d}_{int(side)}",
                      unreal.Vector(wx - sx * 22.0, wy - sy * 22.0, ground + 300.0 + rng.uniform(0.0, 60.0)),
                      wall_rot, unreal.Vector(0.34, 0.85, 0.60), mats["ac"])
                count += 1
            elif roll < 0.65:  # gas pipe up the wall
                _part(eas, cyl, f"Prop_Gas_{i:03d}_{int(side)}",
                      unreal.Vector(wx - sx * 6.0, wy - sy * 6.0, ground + 160.0), zero,
                      unreal.Vector(0.05, 0.05, 3.2), mats["gas"])
                count += 1
            elif roll < 0.90:  # plant pot by the wall
                bx, by = wx - sx * 35.0, wy - sy * 35.0
                # QA10-B: real pot plants (Poly Haven CC0) with a smaller thing beside them; shapes only as a fallback
                plant = rng.choice(("potted_plant_01", "potted_plant_02", "potted_plant_02"))
                made = _model(eas, plant, f"Prop_Pot_{i:03d}_{int(side)}", bx, by, ground, rng.uniform(0.0, 360.0),
                              rng.uniform(0.85, 1.1))
                if made:
                    count += made
                    _blocker(eas, cube, f"Prop_PotBlock_{i:03d}_{int(side)}", bx, by, ground, yaw, 40.0, 40.0, 60.0, mats["pot"])
                    extra = rng.choice(("potted_plant_04", "watering_can_metal_01", "planter_box_01", "potted_plant_02", ""))
                    if extra:
                        ex, ey = bx + dx * 75.0, by + dy * 75.0
                        turn = yaw + 90.0 if extra == "planter_box_01" else rng.uniform(0.0, 360.0)
                        count += _model(eas, extra, f"Prop_PotExtra_{i:03d}_{int(side)}", ex, ey, ground, turn)
                    continue
                _part(eas, cyl, f"Prop_Pot_{i:03d}_{int(side)}", unreal.Vector(bx, by, ground + 14.0), zero,
                      unreal.Vector(0.30, 0.30, 0.28), mats["pot"], collide=True)
                for k, (ox, oy, oz, dia) in enumerate(bush_blobs(rng)):  # QA7-G: a bush of leaf blobs, not a cylinder
                    _part(eas, sphere, f"Prop_Plant_{i:03d}_{int(side)}_{k}", unreal.Vector(bx + ox, by + oy, ground + 28.0 + oz),
                          zero, unreal.Vector(dia / 100.0, dia / 100.0, dia * 0.9 / 100.0), mats["plant" if k % 2 == 0 else "leaf"])
                    count += 1
                count += 1
            else:  # QA7-G: two stacked plastic crates and a rubbish bag by the wall
                bx, by = wx - sx * 38.0, wy - sy * 38.0
                # QA10-B: stacked plastic crates, a box or a wooden crate, now and then a plastic chair (Poly Haven CC0)
                made = _model(eas, "plastic_crate_01", f"Prop_Crate_{i:03d}_{int(side)}_0", bx, by, ground, yaw + 90.0)
                if made:
                    count += made
                    count += _model(eas, "plastic_crate_01", f"Prop_Crate_{i:03d}_{int(side)}_1", bx, by, ground + 26.0,
                                    yaw + 90.0 + rng.uniform(-12.0, 12.0))
                    _blocker(eas, cube, f"Prop_CrateBlock_{i:03d}_{int(side)}", bx, by, ground, yaw, 34.0, 45.0, 52.0, mats["pot"])
                    second = rng.choice(("cardboard_box_01", "wooden_crate_01", "plastic_monobloc_chair_01"))
                    turn = yaw + 180.0 if second == "plastic_monobloc_chair_01" else yaw + 90.0
                    count += _model(eas, second, f"Prop_CrateExtra_{i:03d}_{int(side)}", bx + dx * 80.0 - sx * 6.0,
                                    by + dy * 80.0 - sy * 6.0, ground, turn + rng.uniform(-10.0, 10.0))
                    _part(eas, sphere, f"Prop_Bag_{i:03d}_{int(side)}", unreal.Vector(bx - dx * 55.0, by - dy * 55.0, ground + 17.0),
                          zero, unreal.Vector(0.42, 0.38, 0.34), mats["bag"])
                    count += 1
                    continue
                for k, color in enumerate(("crate_r", "crate_b")):
                    _part(eas, cube, f"Prop_Crate_{i:03d}_{int(side)}_{k}", unreal.Vector(bx, by, ground + 15.0 + 31.0 * k),
                          unreal.Rotator(0.0, 0.0, yaw + 8.0 * k), unreal.Vector(0.36, 0.52, 0.30), mats[color], collide=True)
                _part(eas, sphere, f"Prop_Bag_{i:03d}_{int(side)}", unreal.Vector(bx + dx * 55.0, by + dy * 55.0, ground + 17.0),
                      zero, unreal.Vector(0.42, 0.38, 0.34), mats["bag"])
                count += 3
    for n, (a, b) in enumerate(zip(pole_tops, pole_tops[1:])):
        for w, off in enumerate((-55.0, 0.0, 55.0)):  # three wires, spread along the cross arms
            pts = sag_points((a[0], a[1] + off, a[2]), (b[0], b[1] + off, b[2]), 90.0 + 20.0 * w)
            for k, (p, q) in enumerate(zip(pts, pts[1:])):
                length = math.dist(p, q)
                mid = unreal.Vector((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0, (p[2] + q[2]) / 2.0)
                yaw = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
                pitch = math.degrees(math.asin((q[2] - p[2]) / length)) if length > 0.0 else 0.0
                _part(eas, cyl, f"Prop_Wire_{n:02d}_{w}_{k}", mid, unreal.Rotator(0.0, pitch - 90.0, yaw),
                      unreal.Vector(0.02, 0.02, length / 100.0), mats["wire"])
                count += 1
    unreal.log(f"alley_props: {count} prop actors")
    return count

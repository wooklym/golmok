"""A human player character (QA13): a Microsoft Rocketbox avatar that walks with the mannequin's animations.

The avatar (Male_Adult_04, MIT licence - see Content/Golmok/Characters/ATTRIBUTION.md) is not in git:
tools/ue/add-human.sh downloads it from a pinned commit, checks every file's sha256 and calls run().
run() imports the FBX and its textures into /Game/GolmokLocal/Characters/Walker, builds an IK rig for
the mannequin and one for the avatar (a 3ds Max Biped skeleton, so the chains are listed by hand),
and copies ABP_Unarmed with its animations onto the avatar through an IK retargeter.  Everything it
makes is a generated, git-ignored asset; /Game/GolmokLocal is always cooked.
"""

import os

import unreal

SOURCE_REPO = "microsoft/Microsoft-Rocketbox"
SOURCE_COMMIT = "0943055db6ec570bcef9f2c8b41c9e5467c808f9"
SOURCE_DIR = "Assets/Avatars/Adults/Male_Adult_04"
# file name: (folder under SOURCE_DIR, sha256)
FILES = {
    "Male_Adult_04.fbx": ("Export", "fe0d026bc59e7d7ea8f4049edf77ee8040e050224b44a10fb4727b9b3d6efba0"),
    "m006_body_color.tga": ("Textures", "8dd7a0a1de383bd295f9f6f42b4ab484b2afa4ab920521a161bd18b18c3aae0f"),
    "m006_body_normal.tga": ("Textures", "1d5062e2c5012bca62c2090cf064c8e2d335daafb0ab62b431e47c628ad781a7"),
    "m006_body_specular.tga": ("Textures", "f3b693a9e7a6090f01a6e6f199eb9d53ba0b3f236ca596074fcb915d5bcfbc1f"),
    "m006_head_color.tga": ("Textures", "e889edd96192a396efec0bf0baed370fdff4a8d3b2efdc3809722eb19cd21941"),
    "m006_head_normal.tga": ("Textures", "ca51b8fd271751dd5b58493038c0ac4496c3c51a986d69541723a680ccbcf91b"),
    "m006_head_specular.tga": ("Textures", "dd4ca495955bab36c599030b880f78e8bb6f20d4112353298cdd8800d15a50ff"),
    "m006_opacity_color.tga": ("Textures", "3c5656dbad4872676c9469f6da09690c0e891148394165dda11b265cb2b014c0"),
}
FBX = "Male_Adult_04.fbx"
DEST = "/Game/GolmokLocal/Characters/Walker"
MESH_NAME = "SKM_Walker"
ANIM_DIR = DEST + "/Anim"
SUFFIX = "_Walker"
ANIM_BP = ANIM_DIR + "/ABP_Unarmed" + SUFFIX
SOURCE_MESH = "/Game/Characters/Mannequins/Meshes/SKM_Manny_Simple"
SOURCE_ANIM_BP = "/Game/Characters/Mannequins/Anims/Unarmed/ABP_Unarmed"
BONE_PREFIX = "Bip01"
LIMB_SOLVER = "/Script/IKRig.IKRigLimbSolver"
# QA13-F: after the automatic alignment the arms still hang away from the body; lower each upper arm this much more
ARM_LOWER_DEG = 9.0


def source_url(name):
    """Where add-human.sh downloads a file of FILES from (the pinned commit).  Pure."""
    return f"https://raw.githubusercontent.com/{SOURCE_REPO}/{SOURCE_COMMIT}/{SOURCE_DIR}/{FILES[name][0]}/{name}"


def bone(part):
    """The avatar's bone for a Biped part: bone("L Thigh") is "Bip01-L-Thigh" (the importer turns the
    spaces of the FBX names into dashes); bone("") is the root.  Pure."""
    return BONE_PREFIX if not part else f"{BONE_PREFIX}-{part.replace(' ', '-')}"


def chains():
    """The avatar's retarget chains as (chain, first bone, last bone, IK goal or ""), named like the chains
    the engine generates for the mannequin so that they map one to one.  Only the legs have a goal.  Pure."""
    out = [("Spine", bone("Spine"), bone("Spine2"), ""), ("Neck", bone("Neck"), bone("Neck"), ""), ("Head", bone("Head"), bone("Head"), "")]
    fingers = (("Thumb", 0), ("Index", 1), ("Middle", 2), ("Ring", 3), ("Pinky", 4))
    for side, s in (("Left", "L"), ("Right", "R")):
        out.append((f"{side}Leg", bone(f"{s} Thigh"), bone(f"{s} Foot"), f"{side}FootIK"))
        out.append((f"{side}Foot", bone(f"{s} Toe0"), bone(f"{s} Toe0"), ""))
        out.append((f"{side}Clavicle", bone(f"{s} Clavicle"), bone(f"{s} Clavicle"), ""))
        out.append((f"{side}Arm", bone(f"{s} UpperArm"), bone(f"{s} Hand"), ""))
        for finger, k in fingers:
            out.append((f"{side}{finger}", bone(f"{s} Finger{k}"), bone(f"{s} Finger{k}2"), ""))
    return out


def _import(src):
    """Import the FBX and the textures beside it; the skeletal mesh is DEST/SKM_Walker."""
    tasks = []
    for name in sorted(FILES):  # the FBX first: its importer picks up the textures of the same folder
        task = unreal.AssetImportTask()
        task.set_editor_property("filename", os.path.join(src, name))
        task.set_editor_property("destination_path", DEST)
        if name == FBX:
            task.set_editor_property("destination_name", MESH_NAME)
        task.set_editor_property("automated", True)
        task.set_editor_property("replace_existing", True)
        task.set_editor_property("save", True)
        tasks.append(task)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    return unreal.EditorAssetLibrary.load_asset(f"{DEST}/{MESH_NAME}")


def _rig(name, mesh, by_hand):
    """An IK rig for `mesh`: the engine's own definition for the mannequin, chains() and one limb solver per
    leg for the avatar (the limb solver moves only the leg, so the feet land where the mannequin's do)."""
    rig = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, DEST, unreal.IKRigDefinition, unreal.IKRigDefinitionFactory())
    ctrl = unreal.IKRigController.get_controller(rig)
    ctrl.set_skeletal_mesh(mesh)
    if not by_hand:
        if not ctrl.apply_auto_generated_retarget_definition():
            raise RuntimeError(f"human_character: no automatic retarget definition for {mesh.get_name()}")
        ctrl.apply_auto_fbik()
    else:
        if not ctrl.set_retarget_root(bone("Pelvis")):
            raise RuntimeError(f"human_character: {mesh.get_name()} has no bone {bone('Pelvis')}")
        for side, s in (("Left", "L"), ("Right", "R")):
            goal = ctrl.add_new_goal(f"{side}FootIK", bone(f"{s} Foot"))
            solver = ctrl.add_solver(LIMB_SOLVER)
            ctrl.set_start_bone(bone(f"{s} Thigh"), solver)
            ctrl.connect_goal_to_solver(goal, solver)
        for chain, first, last, goal in chains():
            if str(ctrl.add_retarget_chain(chain, first, last, goal)) != chain:
                raise RuntimeError(f"human_character: chain {chain} ({first} - {last}) was not added")
    unreal.EditorAssetLibrary.save_loaded_asset(rig)
    return rig


def _retargeter(source_rig, target_rig, source_mesh, target_mesh):
    rtg = unreal.AssetToolsHelpers.get_asset_tools().create_asset("RTG_Manny_Walker", DEST, unreal.IKRetargeter, unreal.IKRetargetFactory())
    ctrl = unreal.IKRetargeterController.get_controller(rtg)
    source, target = unreal.RetargetSourceOrTarget.SOURCE, unreal.RetargetSourceOrTarget.TARGET
    ctrl.set_ik_rig(source, source_rig)
    ctrl.set_ik_rig(target, target_rig)
    ctrl.set_preview_mesh(source, source_mesh)
    ctrl.set_preview_mesh(target, target_mesh)
    ctrl.remove_all_ops()
    ctrl.add_default_ops()
    ctrl.assign_ik_rig_to_all_ops(source, source_rig)
    ctrl.assign_ik_rig_to_all_ops(target, target_rig)
    ctrl.auto_map_chains(unreal.AutoMapChainType.EXACT, True)
    ctrl.auto_align_all_bones(target)
    for part, sign in (("L UpperArm", -1.0), ("R UpperArm", 1.0)):
        aligned = ctrl.get_rotation_offset_for_retarget_pose_bone(bone(part), target)
        lower = unreal.Rotator(pitch=sign * ARM_LOWER_DEG, yaw=0.0, roll=0.0).quaternion()
        ctrl.set_rotation_offset_for_retarget_pose_bone(bone(part), aligned * lower, target)
    unreal.EditorAssetLibrary.save_loaded_asset(rtg)
    return rtg


def run(src, force=False):
    """Build the character from the downloaded files in folder `src`.  Returns the AnimBP's object path.
    Does nothing when the AnimBP is already there, unless force (then the whole Walker folder is rebuilt)."""
    eal = unreal.EditorAssetLibrary
    if eal.does_asset_exist(ANIM_BP):
        if not force:
            unreal.log(f"human_character: {ANIM_BP} is already there (force=True rebuilds it)")
            return ANIM_BP
        eal.delete_directory(DEST)
    missing = [name for name in FILES if not os.path.isfile(os.path.join(src, name))]
    if missing:
        raise RuntimeError(f"human_character: {src} lacks {', '.join(sorted(missing))} - run tools/ue/add-human.sh")
    manny = eal.load_asset(SOURCE_MESH)
    if manny is None or not eal.does_asset_exist(SOURCE_ANIM_BP):
        raise RuntimeError("human_character: the mannequin pack is missing - run tools/ue/add-mannequin.sh first")
    human = _import(src)
    if human is None:
        raise RuntimeError(f"human_character: importing {FBX} gave no skeletal mesh")
    rtg = _retargeter(_rig("IK_Manny", manny, False), _rig("IK_Walker", human, True), manny, human)
    abp = unreal.AssetRegistryHelpers.get_asset_registry().get_asset_by_object_path(f"{SOURCE_ANIM_BP}.ABP_Unarmed")
    made = unreal.IKRetargetBatchOperation.duplicate_and_retarget([abp], manny, human, rtg, "", "", "", SUFFIX, ANIM_DIR, False, True, True)
    locked = 0
    for path in eal.list_assets(ANIM_DIR, recursive=True):
        asset = eal.load_asset(path)
        if isinstance(asset, unreal.AnimSequence):
            # the Biped root sits at hip height in the reference pose: locking to it would lift the character
            asset.set_editor_property("root_motion_root_lock", unreal.RootMotionRootLock.ANIM_FIRST_FRAME)
            locked += 1
    eal.save_directory(DEST, False, True)
    if not eal.does_asset_exist(ANIM_BP):
        raise RuntimeError(f"human_character: the retarget made {len(made)} assets but not {ANIM_BP}")
    unreal.log(f"human_character: {MESH_NAME} with {ANIM_BP} ({len(made)} retargeted assets, {locked} sequences)")
    return ANIM_BP

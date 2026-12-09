"""QA27-E: four extra Microsoft Rocketbox avatars for the walkers of the alley (MIT licence - see
Content/Golmok/Characters/ATTRIBUTION.md).

All of them come from the same repository and commit as the player avatar (human_character), so their
meshes share the skeleton SKM_Walker already has: this module makes no rig and runs no retarget, it only
puts a skeletal mesh on that skeleton.  The caller downloads each avatar's files into <src>/<avatar>/
(checking every file against the sha256 of AVATARS) and calls run(); SKM_Walker must exist already
(tools/ue/add-human.sh).  Everything made here is a generated, git-ignored asset under /Game/GolmokLocal.
"""

import os

import unreal

from golmok import human_character

SOURCE_REPO = human_character.SOURCE_REPO
SOURCE_COMMIT = human_character.SOURCE_COMMIT

# avatar: file name: (folder under Assets/Avatars/Adults/<avatar>, sha256)
AVATARS = {
    "Female_Adult_01": {
        "Female_Adult_01.fbx": ("Export", "8cbaf86576004b96469bc80df123b97fef788f4a7bb3f3eaa616fcfaf55698a3"),
        "f001_body_color.tga": (
            "Textures",
            "c038b01c5d05831c3f4e8c6daa18394e8a4851372acd3fcbdf30e7ee53c56cae",
        ),
        "f001_body_normal.tga": (
            "Textures",
            "86b9b5a5aa73bd97244b35f97f3799c31b3db70426d7d607cbdc2dd271ace346",
        ),
        "f001_body_specular.tga": (
            "Textures",
            "9b813e68b243074f74c4bbfb26d41cce2a70361efa09fcabe1962b4267bedb90",
        ),
        "f001_head_color.tga": (
            "Textures",
            "0d3153c59c54908d5f5194ffe3a7d882351f0dd74f9ef44ab3a2f164a3bf9d8e",
        ),
        "f001_head_normal.tga": (
            "Textures",
            "522f3372283ea4161ed56d85471be15e02628df73a966447e4456bc169d310b2",
        ),
        "f001_head_specular.tga": (
            "Textures",
            "302c56927d1d032084fb4faca784591dd8ab42e8bafb1029db157f73608eb251",
        ),
        "f001_opacity_color.tga": (
            "Textures",
            "12c9c366814e665687fe64056421213686b50a972a5ad47295f247d6a8ff7369",
        ),
    },
    "Male_Adult_08": {
        "Male_Adult_08.fbx": ("Export", "e0d979315a5f11050945522f9f084932807af2edeefbdb380a2c9aa36c9f9bb3"),
        "m014_body_color.tga": (
            "Textures",
            "9b6cef05b86497ffca6f131842950341302fa170e5ce3de1c2446501be774b91",
        ),
        "m014_body_normal.tga": (
            "Textures",
            "e77af685914352cf75755d45254cdab57d3af3c6fa848a1f2f871250eb87d3ab",
        ),
        "m014_body_specular.tga": (
            "Textures",
            "16afa1e387ff944626e2399d00de4fb0428ed25d01a1b1288723b41fe807a8d2",
        ),
        "m014_head_color.tga": (
            "Textures",
            "5d3723b8d6f6175b26adb1f2d46ade55b19630c2cee1bd2e43dbd293c6fa7d38",
        ),
        "m014_head_normal.tga": (
            "Textures",
            "0a43fbc692b1cf9237f21c869eb2192e16057aa62e34117e569f9b0c0a2b9796",
        ),
        "m014_head_specular.tga": (
            "Textures",
            "74506bb81943954c6923108a80c82bd647de5bbb3c834d14847471e9b5e89afa",
        ),
        "m014_opacity_color.tga": (
            "Textures",
            "282684b09dd7e3b7b521387240855773f419a90c67ba58ff9ad478a7ec01cc93",
        ),
    },
    "Female_Adult_05": {
        "Female_Adult_05.fbx": ("Export", "fffbb46af5f0f0323abad47f04f6067ec6f8757a345d5e53804601bbb77feca4"),
        "f005_body_color.tga": (
            "Textures",
            "e15c1c5c0a7fca62be865c426c69ecad703da904d2456d040bbba73cedae8e81",
        ),
        "f005_body_normal.tga": (
            "Textures",
            "ec9178c102448266f0c910a5ba9b0e87ee4d57c8d3428a6db5cdb4e28e5d15c2",
        ),
        "f005_body_specular.tga": (
            "Textures",
            "c3787081a845994f8852e83a8b4e6ec71a9b96c811f08466c52293f806999aba",
        ),
        "f005_head_color.tga": (
            "Textures",
            "4e3be559aab4a52d5b55c65447daa8922e633cac049361386a185753d072f1e6",
        ),
        "f005_head_normal.tga": (
            "Textures",
            "9a700fa27b8d840c22b42534a34e69e47d919524885e589dba2394e055ae2c25",
        ),
        "f005_head_specular.tga": (
            "Textures",
            "3bb55a2332d762e319620e30b4c53c98c5b6e1dd284c69335009ba8c2707d8b6",
        ),
        "f005_opacity_color.tga": (
            "Textures",
            "8573246d70931d4a2b0fc330024c2b3df4f450de368b4eedd21bb3276855d456",
        ),
    },
    "Male_Adult_03": {
        "Male_Adult_03.fbx": ("Export", "7064a9f50c95975c6d64ab0c5f5504364bad4ac987750728d0b5f1788fd59dcf"),
        "m004_body_color.tga": (
            "Textures",
            "13686c52f5a8552a7263545f22d79aeef7269112f8b48fc1e7864a13de0b045b",
        ),
        "m004_body_normal.tga": (
            "Textures",
            "27cba209d0091dc9865a08f0e5e8cf9521c673c68fddbdf9feca9a3dd2f14b05",
        ),
        "m004_body_specular.tga": (
            "Textures",
            "8aaa39ab5c7dd4b55d456c3268996f62cbb929d1916ffdf6ae3ca0c43c9f3e05",
        ),
        "m004_head_color.tga": (
            "Textures",
            "96130ef4c94702d8ee6004ce7d1c48f4b5fb6383ad70410f7316ff4031b031e4",
        ),
        "m004_head_normal.tga": (
            "Textures",
            "bd2b02627b56103f33e8c74b5ac1ac6f32fd396884869dcb6d3d2bcca5173a6a",
        ),
        "m004_head_specular.tga": (
            "Textures",
            "5ef06d4323549e77c0d2e267d44e6ef9e2b83292d387d87eeb1c21500466c391",
        ),
        "m004_opacity_color.tga": (
            "Textures",
            "7b7255ae4042577edbf3dff253b2a32231db6fe281cd8781306d9e26fcf9d03a",
        ),
    },
}


def source_url(avatar, name):
    """Where the downloader fetches one file of an avatar from (the pinned commit).  Pure."""
    folder = AVATARS[avatar][name][0]
    base = f"https://raw.githubusercontent.com/{SOURCE_REPO}/{SOURCE_COMMIT}/Assets/Avatars/Adults"
    return f"{base}/{avatar}/{folder}/{name}"


def dest(avatar):
    """The folder an avatar's assets go into.  Pure."""
    return f"/Game/GolmokLocal/Characters/{avatar}"


def mesh_name(avatar):
    """The skeletal mesh name of an avatar.  Pure."""
    return f"SKM_{avatar}"


def run(src, force=False):
    """Import both avatars from the folders <src>/<avatar>/ downloaded by the caller.  Returns the mesh
    paths.  An avatar already in the project is skipped unless force.  SKM_Walker (human_character) must
    be there first: its skeleton is the skeleton every imported mesh is bound to."""
    missing = []
    for avatar, files in AVATARS.items():
        for name in files:
            if not os.path.isfile(os.path.join(src, avatar, name)):
                missing.append(f"{avatar}/{name}")
    if missing:
        raise RuntimeError(f"walker_avatars: {src} lacks {', '.join(sorted(missing))}")
    eal = unreal.EditorAssetLibrary
    walker_path = f"{human_character.DEST}/{human_character.MESH_NAME}"
    walker = eal.load_asset(walker_path)
    if walker is None:
        raise RuntimeError(f"walker_avatars: no {walker_path} - run tools/ue/add-human.sh first")
    skeleton = walker.get_editor_property("skeleton")
    ready = []
    imported = []
    tasks = []
    for avatar in sorted(AVATARS):
        path = f"{dest(avatar)}/{mesh_name(avatar)}"
        if eal.does_asset_exist(path) and not force:
            unreal.log(f"walker_avatars: {path} is already there (force=True reimports it)")
            ready.append(path)
            continue
        for name in sorted(AVATARS[avatar]):  # the FBX first: it picks up the textures beside it
            task = unreal.AssetImportTask()
            task.set_editor_property("filename", os.path.join(src, avatar, name))
            task.set_editor_property("destination_path", dest(avatar))
            task.set_editor_property("automated", True)
            task.set_editor_property("replace_existing", True)
            task.set_editor_property("save", True)
            if name.endswith(".fbx"):
                task.set_editor_property("destination_name", mesh_name(avatar))
                ui = unreal.FbxImportUI()
                ui.set_editor_property("import_as_skeletal", True)
                ui.set_editor_property("import_mesh", True)
                ui.set_editor_property("import_animations", False)
                ui.set_editor_property("skeleton", skeleton)
                ui.set_editor_property("mesh_type_to_import", unreal.FBXImportType.FBXIT_SKELETAL_MESH)
                task.set_editor_property("options", ui)
            tasks.append(task)
        ready.append(path)
        imported.append(path)
    if tasks:
        unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks(tasks)
    for path in imported:
        if eal.load_asset(path) is None:
            raise RuntimeError(f"walker_avatars: importing gave no {path}")
    unreal.log(f"walker_avatars: {len(ready)} avatars ready")
    return ready

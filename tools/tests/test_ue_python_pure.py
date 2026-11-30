"""unreal/.../golmok/_pure.py with an empty stub `unreal` module (WP-06 design §5-1).

The module must import and run without the editor, an array library or the tools package; the tests inject a
dict-backed file system, compare parity functions with their originals (objio.split_map_line,
basemap_import._measure_import_mapping, synthetic_zone.expected_ue_bounds / boxes_glb) and parse the
documents the strings must match (docs/research/08-spike-results.md, GolmokZoneManifest.cpp,
GolmokStatsMath.h, DefaultGame.ini).
"""

from __future__ import annotations

import importlib
import inspect
import itertools
import json
import os
import re
import struct
import sys
import types
import zlib
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

REPO = Path(__file__).resolve().parents[2]
PY_DIR = REPO / "unreal" / "Golmok" / "Content" / "Python"
GOLMOK_DIR = PY_DIR / "golmok"
FIXTURES = Path(__file__).parent / "fixtures"
CHUNK_MANIFEST_MIN = FIXTURES / "ue" / "chunk_manifest_min.json"
ZONE_FIXTURES = FIXTURES / "zones"
RESEARCH_08 = REPO / "docs" / "research" / "08-spike-results.md"
ZONE_MANIFEST_CPP = REPO / "unreal" / "Golmok" / "Source" / "Golmok" / "Zones" / "GolmokZoneManifest.cpp"
STATS_MATH_H = REPO / "unreal" / "Golmok" / "Source" / "Golmok" / "Debug" / "GolmokStatsMath.h"
DEFAULT_GAME_INI = REPO / "unreal" / "Golmok" / "Config" / "DefaultGame.ini"
RUNBOOKS = (
    REPO / "docs" / "runbooks" / "pc-verify-wp06.md",
    REPO / "docs" / "runbooks" / "pc-spike.md",
    REPO / "docs" / "runbooks" / "pc-verify-wp09.md",
    REPO / "docs" / "runbooks" / "pc-verify-wp12.md",
)

ROOT = "/synthetic"
ZONE = "z_synthetic_scan_001"
TEX_DIR = f"{ROOT}/recon/{ZONE}/tex"
FACADE_REL = "../../../../recon/z_synthetic_scan_001/tex/facade.<UDIM>.png"
GROUND_REL = "../../../../recon/z_synthetic_scan_001/tex/ground.png"
MTL_TEXT = (
    f"newmtl ground\nKd 1 1 1\nmap_Kd {GROUND_REL}\n\nnewmtl facade\nKd 1 1 1\nmap_Kd -bm 1 {FACADE_REL}\n"
)
OBJ_HEADER = (
    "# golmok-mesh chunk {cid}\nmtllib scan.mtl\nv 0.000000 0.000000 0.000000\nv 1 0 0\nv 0 1 0\nvt 0 0\n"
    "usemtl ground\nf 1/1 2/1 3/1\nusemtl facade\nf 1/1 3/1 2/1\n"
)
PLANE = {
    "id": "glass_1",
    "center_enu": [-8.0, 5.0, 1.5],
    "normal_enu": [0.0, -1.0, 0.0],
    "size_m": [3.0, 2.5],
    "kind": "glass",
}
IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0))
FLIP_Y = ((1.0, 0.0, 0.0), (0.0, -1.0, 0.0), (0.0, 0.0, 1.0))


@pytest.fixture(scope="module")
def mods():
    """_pure plus the existing modules it must agree with, all on the shared empty stub `unreal`."""
    sys.modules.setdefault("unreal", types.ModuleType("unreal"))
    sys.path.insert(0, str(PY_DIR))
    try:
        yield SimpleNamespace(
            pure=importlib.import_module("golmok._pure"),
            sz=importlib.import_module("golmok.synthetic_zone"),
            bm=importlib.import_module("golmok.basemap_import"),
            materials=importlib.import_module("golmok.materials"),
            lp=importlib.import_module("golmok.lighting_presets"),
        )
    finally:
        sys.path.remove(str(PY_DIR))


# ---- helpers -------------------------------------------------------------------------------------------


class FakeFS:
    """Dict-backed file system for the injected exists/listdir/isdir/isfile/read_text callables."""

    def __init__(self):
        self.files: dict[str, str] = {}

    def add(self, path, content=""):
        self.files[path] = content

    def remove(self, path):
        del self.files[path]

    def isfile(self, path):
        return path in self.files

    def isdir(self, path):
        prefix = path.rstrip("/") + "/"
        return any(k.startswith(prefix) for k in self.files)

    def exists(self, path):
        return self.isfile(path) or self.isdir(path)

    def listdir(self, folder):
        prefix = folder.rstrip("/") + "/"
        names = {k[len(prefix) :].split("/", 1)[0] for k in self.files if k.startswith(prefix)}
        if not names:
            raise FileNotFoundError(folder)
        return sorted(names)

    def read_text(self, path):
        return self.files[path]


def signed_permutations():
    for perm in itertools.permutations(range(3)):
        for signs in itertools.product((1.0, -1.0), repeat=3):
            m = [[0.0] * 3 for _ in range(3)]
            for row, col in enumerate(perm):
                m[row][col] = signs[row]
            yield tuple(tuple(r) for r in m)


def apply(m, v):
    return tuple(sum(m[i][k] * v[k] for k in range(3)) for i in range(3))


def fake_import(bbox, scale, m):
    corners = [apply(m, c) for c in itertools.product(*zip(*bbox, strict=True))]
    lo = tuple(min(c[i] for c in corners) * scale for i in range(3))
    hi = tuple(max(c[i] for c in corners) * scale for i in range(3))
    return lo, hi


def read_glb(data: bytes):
    magic, version, total = struct.unpack_from("<4sII", data, 0)
    assert magic == b"glTF" and version == 2 and total == len(data)
    json_len, json_type = struct.unpack_from("<I4s", data, 12)
    assert json_type == b"JSON"
    gltf = json.loads(data[20 : 20 + json_len])
    bin_len, bin_type = struct.unpack_from("<I4s", data, 20 + json_len)
    assert bin_type == b"BIN\0"
    blob = data[28 + json_len : 28 + json_len + bin_len]
    views = gltf["bufferViews"]

    def view(i, dtype):
        v = views[i]
        return np.frombuffer(blob[v["byteOffset"] : v["byteOffset"] + v["byteLength"]], dtype=dtype)

    pos = view(0, np.float32).reshape(-1, 3)
    nrm = view(1, np.float32).reshape(-1, 3)
    idx = view(2, np.uint32).reshape(-1, 3)
    return gltf, pos, nrm, idx


def write_png_rgb(w: int, h: int, rows: list[bytes]) -> bytes:
    def chunk(tag, body):
        return (
            struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    raw = b"".join(b"\x00" + r for r in rows)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(raw, 6))
        + chunk(b"IEND", b"")
    )


def zone_fixture(name):
    return json.loads((ZONE_FIXTURES / name / "v1" / "manifest.json").read_text("utf-8"))


def table_after(text: str, heading_prefix: str):
    """(header cells, [first cell of each row]) of the first markdown table after a heading."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(heading_prefix))
    rows = []
    for line in lines[start + 1 :]:
        if line.startswith("|"):
            rows.append([c.strip() for c in line.strip().strip("|").split("|")])
        elif rows:
            break
    header, body = rows[0], rows[2:]  # rows[1] is the |---| separator
    return header, [r[0] for r in body]


def build_scenario(
    zone_id=ZONE,
    version=1,
    folder_zone=None,
    folder_version=None,
    kind="exterior",
    parent_zone=None,
    per_chunk=True,
    blockers=True,
):
    """The synthetic zone as import_plan sees it: manifest dict, WP-03 chunk manifest, folder, fake FS."""
    vdir = f"{ROOT}/zones/{folder_zone or zone_id}/v{folder_version or version}"
    fs = FakeFS()
    for cid in ("c_e000_n000", "c_w001_n000"):
        fs.add(f"{vdir}/visual/{cid}.obj", OBJ_HEADER.format(cid=cid))
        fs.add(f"{vdir}/collision/{cid}.glb", "glb")
    fs.add(f"{vdir}/visual/scan.mtl", MTL_TEXT)
    fs.add(f"{vdir}/collision.glb", "glb")
    fs.add(f"{vdir}/manifest.json", "{}")
    if blockers:
        fs.add(f"{vdir}/blockers.json", json.dumps({"planes": [PLANE]}))
    for name in ("facade.1001.png", "facade.1002.png", "facade.1011.png", "ground.png"):
        fs.add(f"{TEX_DIR}/{name}", "png")
    chunk_manifest = json.loads(CHUNK_MANIFEST_MIN.read_text("utf-8"))
    cm = {c["id"]: c for c in chunk_manifest["chunks"]}
    order = ("c_w001_n000", "c_e000_n000")  # grid order of golmok-mesh chunk (west cell first)
    collision = {"format": "glb", "uri": "collision.glb"}
    if per_chunk:
        collision["chunks"] = [
            {"id": cid, "uri": f"collision/{cid}.glb", "bbox_enu": cm[cid]["bbox_enu"]} for cid in order
        ]
    layers = {
        "visual": {
            "format": "nanite_mesh",
            "chunks": [
                {
                    "id": cid,
                    "uri": f"visual/{cid}.obj",
                    "bbox_enu": cm[cid]["bbox_enu"],
                    "tris": cm[cid]["tris"],
                }
                for cid in order
            ],
        },
        "collision": collision,
    }
    if blockers:
        layers["blockers"] = {"uri": "blockers.json"}
    manifest = {
        "schema_version": 1,
        "zone_id": zone_id,
        "version": version,
        "kind": kind,
        "parent_zone": parent_zone,
        "origin": {"lat": 37.562, "lon": 126.925, "height_ellipsoidal": 50.0},
        "layers": layers,
        "portals": [],
    }
    return SimpleNamespace(manifest=manifest, chunk_manifest=chunk_manifest, vdir=vdir, fs=fs)


def run_plan(pure, scn):
    return pure.import_plan(
        scn.manifest,
        scn.chunk_manifest,
        scn.vdir,
        exists=scn.fs.exists,
        listdir=scn.fs.listdir,
        read_text=scn.fs.read_text,
    )


def manifest_chunk(scn, cid):
    return next(c for c in scn.manifest["layers"]["visual"]["chunks"] if c["id"] == cid)


def expected_plan(vdir: str, collision_mode: str) -> dict:
    """Design §4-1 literal for the synthetic zone (paths under the fake FS root)."""
    folder = f"/Game/Golmok/Zones/{ZONE}/v1"
    mtl = f"{vdir}/visual/scan.mtl"
    chunks = {
        "c_e000_n000": (
            [[0.0, 0.0, 0.0], [15.0, 15.0, 6.0]],
            [[0.0, -1500.0, 0.0], [1500.0, 0.0, 600.0]],
            [1001, 1011],
        ),
        "c_w001_n000": (
            [[-15.0, 0.0, -0.3], [0.0, 15.0, 5.0]],
            [[-1500.0, -1500.0, -30.0], [0.0, 0.0, 500.0]],
            [1001, 1002],
        ),
    }
    if collision_mode == "chunks":
        collision = [
            {
                "id": cid,
                "name": f"SM_{ZONE}_collision_{cid}",
                "asset": f"{folder}/SM_{ZONE}_collision_{cid}",
                "glb": f"{vdir}/collision/{cid}.glb",
                "bbox_enu": bbox,
            }
            for cid, (bbox, _, _) in chunks.items()
        ]
    else:
        collision = [
            {
                "id": None,
                "name": f"SM_{ZONE}_collision",
                "asset": f"{folder}/SM_{ZONE}_collision",
                "glb": f"{vdir}/collision.glb",
                "bbox_enu": None,
            }
        ]
    return {
        "schema": 1,
        "zone_id": ZONE,
        "version": 1,
        "kind": "exterior",
        "parent_zone": None,
        "zone_dir": vdir,
        "asset_folder": folder,
        "content_rel": f"Golmok/Zones/{ZONE}/v1",
        "copy_files": ["blockers.json", "manifest.json"],
        "textures": [
            {
                "name": "T_facade",
                "asset": f"{folder}/Textures/T_facade",
                "base": "facade",
                "ext": "png",
                "dir": TEX_DIR,
                "tiles": [1001, 1002, 1011],
                "files": {
                    "1001": f"{TEX_DIR}/facade.1001.png",
                    "1002": f"{TEX_DIR}/facade.1002.png",
                    "1011": f"{TEX_DIR}/facade.1011.png",
                },
                "anchor": f"{TEX_DIR}/facade.1001.png",
                "block_coords": [[0, 0], [1, 0], [0, 1]],
                "canvas_blocks": [2, 2],
                "used_by": ["facade"],
            },
            {
                "name": "T_ground",
                "asset": f"{folder}/Textures/T_ground",
                "base": "ground",
                "ext": "png",
                "dir": TEX_DIR,
                "tiles": [],
                "files": {"single": f"{TEX_DIR}/ground.png"},
                "anchor": f"{TEX_DIR}/ground.png",
                "block_coords": [],
                "canvas_blocks": [1, 1],
                "used_by": ["ground"],
            },
        ],
        "materials": [
            {
                "name": "MI_facade",
                "asset": f"{folder}/Materials/MI_facade",
                "mtl_material": "facade",
                "mtl": mtl,
                "texture": "T_facade",
            },
            {
                "name": "MI_ground",
                "asset": f"{folder}/Materials/MI_ground",
                "mtl_material": "ground",
                "mtl": mtl,
                "texture": "T_ground",
            },
        ],
        "chunks": [
            {
                "id": cid,
                "name": f"SM_{cid}",
                "asset": f"{folder}/SM_{cid}",
                "obj": f"{vdir}/visual/{cid}.obj",
                "mtllib": ["scan.mtl"],
                "bbox_enu": bbox,
                "expected_ue_bounds_cm": ue,
                "tris": 66,
                "materials": ["facade", "ground"],
                "slots": {"facade": "MI_facade", "ground": "MI_ground"},
                "udim_tiles": tiles,
            }
            for cid, (bbox, ue, tiles) in chunks.items()
        ],
        "collision_mode": collision_mode,
        "collision": collision,
        "blockers": {"json": f"{vdir}/blockers.json", "planes": 1},
        "sublevel": None,
        "problems": [],
        "warnings": [],
    }


# ---- module, paths, names ------------------------------------------------------------------------------


def test_modules_import_with_empty_stub(mods):
    src = (GOLMOK_DIR / "_pure.py").read_text("utf-8")
    for forbidden in ("unreal", "numpy", "golmok_tools"):
        assert forbidden not in src, f"_pure.py must not mention {forbidden}"
    assert callable(mods.pure.import_plan) and isinstance(mods.pure.LOG, dict)
    # WP-06 modules import on the same empty stub (no unreal.X at import time); signatures per design §3
    sys.path.insert(0, str(PY_DIR))
    try:
        zi = importlib.import_module("golmok.zone_import")
        it = importlib.import_module("golmok.interior_setup")
        sr = importlib.import_module("golmok.spike_runner")
        vp = importlib.import_module("golmok.viewpoints")
        zx = importlib.import_module("golmok.zone_index")
    finally:
        sys.path.remove(str(PY_DIR))
    assert list(inspect.signature(zi.run).parameters) == [
        "zone_dir", "version", "level", "geo_origin", "save", "remeasure", "reimport_textures", "with_index",
    ]  # fmt: skip
    # WP-09 zone_index (design §3-7)
    assert list(inspect.signature(zx.plan).parameters) == ["zones_root", "index_dir"]
    assert list(inspect.signature(zx.sync).parameters) == ["zones_root", "index_dir", "content_dir"]
    assert list(inspect.signature(zx.describe).parameters) == ["content_dir"]
    assert issubclass(zx.ZoneIndexError, zi.ZoneImportError) and zx.ZoneIndexError.log_key == "zx.error"
    assert zx.INDEX_REL == f"{mods.pure.CONTENT_ZONES_REL}/{mods.pure.INDEX_DIR_NAME}"
    assert list(inspect.signature(it.run).parameters) == [
        "zone_dir", "version", "level", "save", "register", "remeasure", "reimport_textures",
    ]  # fmt: skip
    assert issubclass(it.InteriorSetupError, zi.ZoneImportError)
    assert list(inspect.signature(sr.capture_all).parameters) == [
        "tags", "presets", "names", "mode", "quit_editor",
    ]  # fmt: skip
    assert list(inspect.signature(sr.perf_all).parameters) == ["paths", "tags", "presets", "quit_editor"]
    assert list(inspect.signature(sr.game_scripts).parameters) == [
        "paths", "tags", "presets", "res", "base_level", "timeout_s", "label_suffix", "discover_from_index",
    ]  # fmt: skip
    assert list(inspect.signature(vp.capture).parameters) == [
        "tag", "names", "presets", "game_view", "on_done",
    ]  # fmt: skip
    # synthetic_zone.run keeps its signature (design D18):
    params = inspect.signature(mods.sz.run).parameters
    assert list(params) == ["geo_origin", "move_player_start", "import_assets", "level", "interior"]


def test_asset_paths_match_cpp_manifest_and_synthetic_zone(mods):
    pure, sz = mods.pure, mods.sz
    manifest, interior = zone_fixture("z_synthetic_001"), zone_fixture("z_synthetic_001_interior")
    assert (
        pure.asset_folder("z_synthetic_001", 1)
        == sz.asset_folder(manifest)
        == "/Game/Golmok/Zones/z_synthetic_001/v1"
    )
    assert pure.asset_folder(interior["zone_id"], 1) == sz.asset_folder(interior)
    assert pure.sublevel_package(interior["zone_id"], 1) == sz.sublevel_path(interior)
    assert (
        pure.chunk_asset("z_synthetic_001", 1, "chunk_00")
        == "/Game/Golmok/Zones/z_synthetic_001/v1/SM_chunk_00"
    )
    assert (
        pure.collision_asset("z_synthetic_001", 1)
        == "/Game/Golmok/Zones/z_synthetic_001/v1/SM_z_synthetic_001_collision"
    )
    assert pure.collision_asset("z_synthetic_001", 1, "c_e000_n000").endswith(
        "/SM_z_synthetic_001_collision_c_e000_n000"
    )
    assert pure.texture_asset("z_a", 2, "my tex") == "/Game/Golmok/Zones/z_a/v2/Textures/T_my_tex"
    assert pure.material_instance_asset("z_a", 2, "facade") == "/Game/Golmok/Zones/z_a/v2/Materials/MI_facade"
    assert pure.content_manifest_rel("z_a", 2) == "Golmok/Zones/z_a/v2"
    cpp = ZONE_MANIFEST_CPP.read_text("utf-8")
    for needle in ('"/Game/Golmok/Zones/%s/v%d"', 'SM_%s_collision"', 'SM_%s_collision_%s"', '"%s/L_%s"'):
        assert needle in cpp, needle
    assert pure.MATERIAL_DIR == mods.materials.MATERIAL_DIR
    assert pure.MASTER_MATERIAL == f"{pure.MATERIAL_DIR}/M_ZoneScan"
    paths = pure.asset_paths("z_synthetic_001", 1, "chunk_00")
    assert set(paths) == {
        "folder", "chunk", "collision", "collision_chunk", "sublevel", "textures_folder", "materials_folder",
        "manifest_rel", "probe",
    }  # fmt: skip
    folder = "/Game/Golmok/Zones/z_synthetic_001/v1"
    assert paths["folder"] == folder and paths["chunk"] == f"{folder}/SM_chunk_00"
    assert paths["collision"] == f"{folder}/SM_z_synthetic_001_collision"
    assert paths["collision_chunk"] == f"{folder}/SM_z_synthetic_001_collision_chunk_00"
    assert paths["sublevel"] == f"{folder}/L_z_synthetic_001" and paths["probe"] == f"{folder}/_probe"
    assert (
        paths["textures_folder"] == f"{folder}/Textures"
        and paths["materials_folder"] == f"{folder}/Materials"
    )
    assert paths["manifest_rel"] == "Golmok/Zones/z_synthetic_001/v1/manifest.json"
    assert set(pure.asset_paths("z_synthetic_001", 1)) == set(paths) - {"chunk", "collision_chunk"}
    with pytest.raises(ValueError):
        pure.asset_paths("Zone_1", 1)
    with pytest.raises(ValueError):
        pure.asset_paths("z_a", 1, "bad-id")


def test_asset_name_safe_and_object_path(mods):
    pure = mods.pure
    assert pure.asset_name_safe("my tex.v2") == "my_tex_v2"
    assert pure.asset_name_safe("1001x") == "_1001x"
    assert pure.asset_name_safe("facade") == "facade"
    with pytest.raises(ValueError):
        pure.asset_name_safe("")
    assert pure.object_path("/Game/A/B") == "/Game/A/B.B"
    assert pure.object_path("/Game/Golmok/Zones/z_a/v1/SM_x") == "/Game/Golmok/Zones/z_a/v1/SM_x.SM_x"


# ---- UDIM ----------------------------------------------------------------------------------------------


def test_udim_tile_of_official_rule_only(mods):
    pure = mods.pure
    assert pure.udim_tile_of("T_alley.1002.png") == 1002
    assert pure.udim_tile_of("x.png") is None
    assert pure.udim_tile_of("a.1000.png") is None
    assert pure.udim_tile_of("a.2001.png") is None
    assert pure.udim_tile_of("a.1001.PNG") == 1001
    assert pure.udim_split("a.b.1001.png") == ("a.b", 1001, "png")
    assert pure.udim_tile_of("a_1002.png") is None and pure.udim_suspect("a_1002.png")
    assert (
        not pure.udim_suspect("a.1002.png")
        and not pure.udim_suspect("a_1000.png")
        and not pure.udim_suspect("a_0999.png")
        and not pure.udim_suspect("a.png")
    )
    # the engine's UDIM rule ([._]####, >= 1001; UTextureFactory::UdimRegexPattern) is wider (runbook #38)
    assert all(pure.udim_suspect(n) for n in ("a.2048.png", "a_2048.png", "a_4096.jpg", "a.b_1001.PNG"))
    assert pure.udim_tile_of("D:\\tex\\wall.1003.jpg") == 1003


def test_udim_block_coords_and_canvas(mods):
    pure = mods.pure
    for tile, uv in (
        (1001, (0, 0)),
        (1002, (1, 0)),
        (1010, (9, 0)),
        (1011, (0, 1)),
        (1020, (9, 1)),
        (1999, (8, 99)),
    ):
        assert pure.udim_block_coords(tile) == uv, tile
    assert pure.udim_canvas_blocks([1001, 1002, 1011]) == (2, 2)
    assert pure.udim_canvas_blocks([]) == (1, 1)
    assert pure.udim_canvas_blocks([1001]) == (1, 1)
    for bad in (1000, 2000):
        with pytest.raises(ValueError):
            pure.udim_block_coords(bad)


def test_udim_group_token_explicit_plain(mods):
    pure = mods.pure
    tree = {"/tex": ["facade.1001.png", "facade.1002.PNG", "facade.1011.png", "ground.png", "room.1001.png"]}
    token = pure.udim_group("/tex/facade.<UDIM>.png", tree.__getitem__)
    assert token == {
        "base": "facade",
        "ext": "png",
        "dir": "/tex",
        "tiles": [1001, 1002, 1011],
        "files": {
            "1001": "/tex/facade.1001.png",
            "1002": "/tex/facade.1002.PNG",
            "1011": "/tex/facade.1011.png",
        },
        "anchor": "/tex/facade.1001.png",
    }
    assert pure.udim_group("/tex/facade.<udim>.png", tree.__getitem__)["tiles"] == [1001, 1002, 1011]
    explicit = pure.udim_group("/tex/room.1001.png", tree.__getitem__)
    assert explicit["tiles"] == [1001] and explicit["files"] == {"1001": "/tex/room.1001.png"}
    assert explicit["anchor"] == "/tex/room.1001.png" and explicit["base"] == "room"
    plain = pure.udim_group(
        "/tex/ground.png", lambda folder: pytest.fail("plain names never list the folder")
    )
    assert plain == {
        "base": "ground",
        "ext": "png",
        "dir": "/tex",
        "tiles": [],
        "files": {"single": "/tex/ground.png"},
        "anchor": "/tex/ground.png",
    }
    with pytest.raises(ValueError, match="duplicate tile 1001"):
        pure.udim_group("/tex/facade.<UDIM>.png", lambda _: tree["/tex"] + ["facade.1001.PNG"])
    empty = pure.udim_group("/tex/nothing.<UDIM>.png", tree.__getitem__)
    assert empty["tiles"] == [] and empty["files"] == {} and empty["anchor"] is None
    # a folder that does not exist behaves like an empty one
    missing = pure.udim_group("/nope/x.<UDIM>.png", lambda _: (_ for _ in ()).throw(FileNotFoundError()))
    assert missing["anchor"] is None


# ---- MTL / OBJ -------------------------------------------------------------------------------------------


def test_split_map_line_matches_objio(mods):
    objio = pytest.importorskip("golmok_tools.mesh.objio")
    lines = [
        "map_Kd -bm 1 tex/my file.png",
        "map_Kd -o 1 2 tex/a.png",
        "map_Kd tex/space name.png",
        "map_Kd D:\\tex\\abs.png",
        "map_Ka tex/ka.png",
        "Kd 1 1 1",
        "newmtl x",
        "  map_Kd  -s 1 2 3 tex/b.png",
        "bump -bm 0.5 tex/n.png",
        "map_Kd",
    ]
    for line in lines:
        assert mods.pure.split_map_line(line) == objio.split_map_line(line), line
    assert mods.pure.split_map_line(lines[0]) == ("map_Kd -bm 1", "tex/my file.png")
    assert mods.pure._MAP_OPTS == objio._MAP_OPTS and mods.pure._MAP_KEYS == objio._MAP_KEYS


def test_parse_mtl_and_resolve(mods):
    pure = mods.pure
    text = (
        "\ufeff# comment\nnewmtl ground\nKd 0.5 0.5 0.5\nmap_Kd tex/ground.png\n\n"
        "newmtl facade\nKd 1 1 1\nmap_Kd -bm 1 tex/facade.<UDIM>.png\n\nnewmtl bare\nKd 1 0 0\n"
    )
    mtl = pure.parse_mtl(text)
    assert list(mtl) == ["ground", "facade", "bare"]
    assert mtl["ground"] == {"map_Kd": "tex/ground.png", "Kd": [0.5, 0.5, 0.5]}
    assert mtl["facade"]["map_Kd"] == "tex/facade.<UDIM>.png"
    assert mtl["bare"] == {"map_Kd": None, "Kd": [1.0, 0.0, 0.0]}
    assert pure.parse_mtl("") == {}
    assert pure.resolve_map_path("tex/a.png", "/z/v1/visual") == "/z/v1/visual/tex/a.png"
    assert (
        pure.resolve_map_path("../../../../recon/x/tex/a.png", "/s/zones/z/v1/visual")
        == "/s/recon/x/tex/a.png"
    )
    assert pure.resolve_map_path("/abs/a.png", "/z") == "/abs/a.png"
    assert pure.resolve_map_path("D:\\tex\\abs.png", "/z") == "D:/tex/abs.png"
    assert pure.resolve_map_path("tex\\a.png", "D:\\z\\visual") == "D:/z/visual/tex/a.png"


def test_mtl_with_absolute_textures(mods):
    pure = mods.pure
    text = (
        "newmtl facade\nKd 1 1 1\nmap_Kd -bm 1 tex/facade.<UDIM>.png\nmap_Ka tex/ka.png\n# keep\n\n"
        "newmtl g\nmap_Kd D:\\abs\\g.png\n"
    )
    out = pure.mtl_with_absolute_textures(text, "/s/zones/z/v1/visual")
    lines = out.split("\n")
    assert "map_Kd -bm 1 /s/zones/z/v1/visual/tex/facade.<UDIM>.png" in lines
    assert "map_Ka /s/zones/z/v1/visual/tex/ka.png" in lines
    assert "map_Kd D:/abs/g.png" in lines
    keep = [line for line in text.splitlines() if not pure.split_map_line(line)]
    assert [line for line in out.splitlines() if not pure.split_map_line(line)] == keep
    assert len(out.splitlines()) == len(text.splitlines())
    assert out.endswith("\n") and not out.endswith("\n\n")


def test_obj_streaming_helpers(mods):
    pure = mods.pure
    lines = [
        "# c\n",
        "mtllib my model.mtl\n",
        "mtllib a.mtl\n",
        "v 0 0 0\n",
        "f 1 2 3\n",
        "mtllib late.mtl\n",
    ]
    assert pure.obj_mtllibs(lines) == ["my model.mtl", "a.mtl"]
    obj = [
        "usemtl ground\n",
        "f 1 2 3\n",
        "usemtl facade\n",
        "f 1 2 3\n",
        "usemtl ground\n",
        "usemtl glass\n",
    ]
    assert pure.usemtl_order(obj) == ["ground", "facade", "glass"]
    assert pure.parse_obj_bounds(["v 1 -2 3\n", "vt 0 0\n", "v -1 5 0.5 1.0\n", "f 1 2 2\n"]) == (
        (-1.0, -2.0, 0.5),
        (1.0, 5.0, 3.0),
    )
    with pytest.raises(ValueError):
        pure.parse_obj_bounds(["vt 0 0\n"])
    probe = pure.probe_obj_text()
    plines = probe.splitlines()
    assert sum(1 for line in plines if line.startswith("v ")) == 8
    assert sum(1 for line in plines if line.startswith("f ")) == 12
    assert "o probe" in plines and probe.endswith("\n")
    assert not any(line.startswith(("vn", "vt", "usemtl", "mtllib")) for line in plines)
    assert pure.parse_obj_bounds(plines) == pure.PROBE_BOX


# ---- plan --------------------------------------------------------------------------------------------------


def test_resolve_zone_dir(mods):
    pure = mods.pure
    fs = FakeFS()
    fs.add("/zones/z_a/v1/manifest.json", "{}")
    fs.add("/zones/z_a/v2/manifest.json", "{}")
    fs.add("/zones/z_a/v3/notes.txt", "")  # a v3 folder without a manifest is skipped
    fs.add("/zones/z_b/readme.txt", "")
    fs.add("C:/zones/z_a/v1/manifest.json", "{}")

    def resolve(path, version=None):
        return pure.resolve_zone_dir(path, version, fs.listdir, fs.isdir, fs.isfile)

    assert resolve("/zones/z_a/v2") == ("/zones/z_a/v2", 2)
    assert resolve("/zones/z_a/v2/", 2) == ("/zones/z_a/v2", 2)
    assert resolve("/zones/z_a") == ("/zones/z_a/v2", 2)
    assert resolve("/zones/z_a", 1) == ("/zones/z_a/v1", 1)
    assert resolve("/zones/z_a/v1/manifest.json") == ("/zones/z_a/v1", 1)
    assert resolve("C:\\zones\\z_a\\v1") == ("C:/zones/z_a/v1", 1)
    with pytest.raises(ValueError, match=r"version 3 requested but /zones/z_a/v3/manifest.json is missing"):
        resolve("/zones/z_a", 3)
    with pytest.raises(ValueError, match=r"no v<n> folder with manifest.json under /zones/z_b"):
        resolve("/zones/z_b")
    with pytest.raises(ValueError, match=r"/zones/nope is not a zone folder \(expected .../<zone_id>/v<n>\)"):
        resolve("/zones/nope")
    with pytest.raises(ValueError, match=r"/zones/z_a/v3 is not a zone folder"):
        resolve("/zones/z_a/v3")
    with pytest.raises(ValueError, match=r"version 1 requested but /zones/z_a/v2 is v2"):
        resolve("/zones/z_a/v2", 1)


@pytest.mark.parametrize("collision_mode", ["chunks", "single"])
def test_import_plan_shape_from_fixture(mods, collision_mode):
    scn = build_scenario(per_chunk=collision_mode == "chunks")
    plan = run_plan(mods.pure, scn)
    want = expected_plan(scn.vdir, collision_mode)
    assert plan == want
    assert list(plan) == list(want)  # key order of §4-1
    assert mods.pure.plan_problems(plan) == []
    # Windows-style input is normalized to '/' and a trailing separator is dropped
    scn.vdir = scn.vdir.replace("/", "\\") + "\\"
    assert run_plan(mods.pure, scn)["zone_dir"] == want["zone_dir"]


def _case_zone_id_invalid():
    return build_scenario(zone_id="Z-bad"), "zone_id invalid: Z-bad"


def _case_folder_zone():
    return build_scenario(folder_zone="z_other"), f"manifest: folder z_other != zone_id {ZONE}"


def _case_folder_version():
    return build_scenario(folder_version=2), "manifest: folder v2 != version 1"


def _case_visual_format():
    scn = build_scenario()
    scn.manifest["layers"]["visual"]["format"] = "splat_ply"
    return scn, "visual.format splat_ply is not nanite_mesh (D-010: only nanite_mesh is importable)"


def _case_chunk_manifest_missing():
    scn = build_scenario()
    scn.chunk_manifest = None
    return scn, "chunk_manifest.json missing (run golmok-mesh chunk)"


def _case_chunk_invalid_id():
    scn = build_scenario()
    manifest_chunk(scn, "c_e000_n000")["id"] = "bad-id"
    return scn, "chunk bad-id: invalid id"


def _case_chunk_uri_not_obj():
    scn = build_scenario()
    manifest_chunk(scn, "c_e000_n000")["uri"] = "visual/c_e000_n000.glb"
    return scn, (
        "chunk c_e000_n000: uri visual/c_e000_n000.glb is not .obj "
        "(WP-04/05 GLB fixtures: use synthetic_zone.run())"
    )


def _case_chunk_file_missing():
    scn = build_scenario()
    scn.fs.remove(f"{scn.vdir}/visual/c_e000_n000.obj")
    return scn, f"chunk c_e000_n000: file missing {scn.vdir}/visual/c_e000_n000.obj"


def _case_chunk_not_in_chunk_manifest():
    scn = build_scenario()
    scn.chunk_manifest["chunks"] = [c for c in scn.chunk_manifest["chunks"] if c["id"] != "c_e000_n000"]
    return scn, "chunk c_e000_n000: not in chunk_manifest.json"


def _case_bbox_mismatch():
    scn = build_scenario()
    manifest_chunk(scn, "c_e000_n000")["bbox_enu"] = [[0.0, 0.0, 0.0], [15.0, 15.0, 6.001]]
    return scn, "chunk c_e000_n000: bbox mismatch manifest vs chunk_manifest"


def _case_mtl_missing():
    scn = build_scenario()
    obj = f"{scn.vdir}/visual/c_e000_n000.obj"
    scn.fs.add(obj, scn.fs.read_text(obj).replace("mtllib scan.mtl", "mtllib other.mtl"))
    return scn, f"chunk c_e000_n000: mtl missing {scn.vdir}/visual/other.mtl"


def _case_material_not_in_mtl():
    scn = build_scenario()
    scn.fs.add(f"{scn.vdir}/visual/scan.mtl", MTL_TEXT.replace("newmtl facade", "newmtl facade_x"))
    return scn, f"material facade: not in {scn.vdir}/visual/scan.mtl (chunk c_e000_n000)"


def _case_no_map_kd():
    scn = build_scenario()
    scn.fs.add(f"{scn.vdir}/visual/scan.mtl", MTL_TEXT.replace(f"map_Kd -bm 1 {FACADE_REL}\n", ""))
    return scn, "material facade: no map_Kd (chunk c_e000_n000)"


def _case_texture_missing():
    scn = build_scenario()
    scn.fs.remove(f"{TEX_DIR}/ground.png")
    return scn, f"material ground: texture missing {TEX_DIR}/ground.png"


def _case_duplicate_tile():
    scn = build_scenario()
    scn.fs.add(f"{TEX_DIR}/facade.1001.PNG", "png")
    return scn, "texture facade: duplicate tile 1001"


def _case_asset_name_collision():
    scn = build_scenario()
    scn.fs.add(f"{ROOT}/recon/{ZONE}/tex2/ground.png", "png")
    other = FACADE_REL.replace("tex/facade.<UDIM>.png", "tex2/ground.png")
    scn.fs.add(f"{scn.vdir}/visual/scan.mtl", MTL_TEXT.replace(FACADE_REL, other))
    return scn, "texture ground: asset name collision T_ground"


def _case_collision_file_missing():
    scn = build_scenario(per_chunk=False)
    scn.fs.remove(f"{scn.vdir}/collision.glb")
    return scn, f"collision: file missing {scn.vdir}/collision.glb"


def _case_collision_chunk_file_missing():
    scn = build_scenario()
    scn.fs.remove(f"{scn.vdir}/collision/c_e000_n000.glb")
    return scn, f"collision chunk c_e000_n000: file missing {scn.vdir}/collision/c_e000_n000.glb"


def _case_blockers_file_missing():
    scn = build_scenario()
    scn.fs.remove(f"{scn.vdir}/blockers.json")
    return scn, f"blockers: file missing {scn.vdir}/blockers.json"


def _case_chunk_manifest_missing_entries():
    scn = build_scenario()
    scn.chunk_manifest["missing"] = {"mtl": ["/x/a.mtl"], "textures": []}
    return scn, "chunk_manifest.missing: mtl=['/x/a.mtl'] textures=[]"


def _case_interior_parent_missing():
    return build_scenario(kind="interior", parent_zone=None), "interior: parent_zone missing"


PROBLEM_CASES = [
    _case_zone_id_invalid,
    _case_folder_zone,
    _case_folder_version,
    _case_visual_format,
    _case_chunk_manifest_missing,
    _case_chunk_invalid_id,
    _case_chunk_uri_not_obj,
    _case_chunk_file_missing,
    _case_chunk_not_in_chunk_manifest,
    _case_bbox_mismatch,
    _case_mtl_missing,
    _case_material_not_in_mtl,
    _case_no_map_kd,
    _case_texture_missing,
    _case_duplicate_tile,
    _case_asset_name_collision,
    _case_collision_file_missing,
    _case_collision_chunk_file_missing,
    _case_blockers_file_missing,
    _case_chunk_manifest_missing_entries,
    _case_interior_parent_missing,
]


@pytest.mark.parametrize("case", PROBLEM_CASES, ids=lambda f: f.__name__[len("_case_") :])
def test_plan_problems_each_case(mods, case):
    scn, expected = case()
    plan = run_plan(mods.pure, scn)
    assert plan["problems"] == [expected]
    assert mods.pure.plan_problems(plan) == [expected]
    assert plan["warnings"] == []


def test_plan_warnings(mods):
    scn = build_scenario()
    scn.fs.add(f"{TEX_DIR}/ground_1002.png", "png")
    scn.fs.add(f"{scn.vdir}/visual/scan.mtl", MTL_TEXT.replace("tex/ground.png", "tex/ground_1002.png"))
    next(c for c in scn.chunk_manifest["chunks"] if c["id"] == "c_e000_n000")["udim_tiles"] = [1001, 1003]
    scn.fs.remove(f"{TEX_DIR}/facade.1001.png")
    plan = run_plan(mods.pure, scn)
    assert plan["problems"] == []
    assert plan["warnings"] == [
        "texture facade: tile 1001 missing; anchor is tile 1002",
        "texture T_ground_1002: 'ground_1002.png' matches the engine UDIM name rule ([._]####, >= 1001) but "
        "not BaseName.1001..1999.ext; imported as a single texture with UDIM detection off (runbook #38)",
        "chunk c_e000_n000: udim tile 1003 not in texture facade tiles [1002, 1011]",
    ]
    facade = next(t for t in plan["textures"] if t["name"] == "T_facade")
    assert facade["tiles"] == [1002, 1011] and facade["anchor"] == f"{TEX_DIR}/facade.1002.png"
    ground = next(t for t in plan["textures"] if t["name"] == "T_ground_1002")
    assert ground["tiles"] == [] and ground["files"] == {"single": f"{TEX_DIR}/ground_1002.png"}


def test_slot_assignment_three_stages(mods):
    pure = mods.pure
    wanted = {"facade": "MI_facade", "ground": "MI_ground", "glass": "MI_glass"}
    slots = ["facade", "Ground", "Material_2", "stray"]
    pairs, unmatched = pure.slot_assignment(slots, wanted, None)
    assert pairs == [(0, "MI_facade"), (1, "MI_ground")] and unmatched == ["Material_2", "stray"]
    pairs, unmatched = pure.slot_assignment(slots, wanted, ["facade", "ground", "glass", "other"])
    assert pairs == [(0, "MI_facade"), (1, "MI_ground"), (2, "MI_glass")] and unmatched == ["stray"]
    # usemtl only fills slots that are still unmatched and only with wanted materials
    pairs, unmatched = pure.slot_assignment(["Material_0", "Material_1"], wanted, ["ground", "nothing"])
    assert pairs == [(0, "MI_ground")] and unmatched == ["Material_1"]
    assert pure.slot_assignment([], wanted, None) == ([], [])


# ---- bbox, mapping, geo ----------------------------------------------------------------------------------


def test_expected_ue_bounds_matches_spec_and_synthetic_zone(mods):
    pure, sz, bm = mods.pure, mods.sz, mods.bm
    box = ((0.0, 10.0, 0.0), (10.0, 20.0, 1.0))
    assert pure.expected_ue_bounds(box) == ((0.0, -2000.0, 0.0), (1000.0, -1000.0, 100.0))
    assert pure.expected_ue_bounds(box) == sz.expected_ue_bounds([box])
    assert pure.expected_ue_bounds([[-15.0, 0.0, -0.3], [0.0, 15.0, 5.0]]) == (
        (-1500.0, -1500.0, -30.0),
        (0.0, 0.0, 500.0),
    )
    assert pure.TARGET == bm.TARGET
    want = ((0.0, -2000.0, 0.0), (1000.0, -1000.0, 100.0))
    assert pure.bounds_tolerance_cm(want) == 5.0
    assert pure.bounds_tolerance_cm(((0.0, 0.0, 0.0), (4000.0, 100.0, 100.0))) == 20.0
    assert pure.bounds_error_cm(((0.0, -2000.0, 0.5), (1000.0, -1001.0, 100.0)), want) == 1.0
    assert pure.bounds_error_cm(want, want) == 0.0


def test_measure_mapping_matches_basemap_import(mods):
    pure, bm = mods.pure, mods.bm
    tiles = [
        ((-400.0, -400.0, -2.0), (-200.0, -200.0, 1.0)),
        ((100.0, -30.0, -0.4), (120.0, -20.0, 9.6)),
        ((-15.0, 300.0, 1.5), (15.0, 330.0, 23.0)),
        ((200.0, 0.0, -1.0), (400.0, 200.0, 3.0)),
    ]
    count = 0
    for m in signed_permutations():
        for scale in (1.0, 100.0):
            samples = [(fake_import(b, scale, m), b) for b in tiles]
            got = pure.measure_mapping(samples)
            assert got == bm._measure_import_mapping(samples)
            err, s, mm = got
            assert mm == m and s == pytest.approx(scale, rel=1e-9) and err == pytest.approx(0.0, abs=1e-6)
            count += 1
    assert count == 96
    # the probe box alone is enough (three different extents)
    err, s, mm = pure.measure_mapping([(fake_import(pure.PROBE_BOX, 100.0, FLIP_Y), pure.PROBE_BOX)])
    assert mm == FLIP_Y and s == pytest.approx(100.0)


def test_resolve_geo_origin(mods):
    pure = mods.pure
    manifest = {"origin": {"lat": 37.562, "lon": 126.925, "height_ellipsoidal": 50.0}}
    assert pure.resolve_geo_origin(None, (1.0, 2.0, 3.0), manifest, None) == ((1.0, 2.0, 3.0), "kept")
    assert pure.resolve_geo_origin(None, None, manifest, None) == (
        (37.562, 126.925, 50.0),
        "spawned from zone origin (zone at level origin)",
    )
    assert pure.resolve_geo_origin("area", None, manifest, None) == (
        (37.56, 126.923, 40.0),
        "spec area origin",
    )
    assert pure.resolve_geo_origin("zone", (1.0, 2.0, 3.0), manifest, None) == (
        (37.562, 126.925, 50.0),
        "zone origin",
    )
    assert pure.resolve_geo_origin((1, 2, 3), None, manifest, None) == ((1.0, 2.0, 3.0), "given")
    seen = []

    def read_json(path):
        seen.append(path)
        return {"origin": {"lat": 37.55, "lon": 126.92, "height_ellipsoidal": 41.5}}

    assert pure.resolve_geo_origin("D:\\golmok_basemap\\yeonnam", None, manifest, read_json) == (
        (37.55, 126.92, 41.5),
        "basemap D:\\golmok_basemap\\yeonnam",
    )
    assert seen == ["D:/golmok_basemap/yeonnam/manifest.json"]
    with pytest.raises(ValueError):
        pure.resolve_geo_origin(42, None, manifest, None)


# ---- pre-transform ----------------------------------------------------------------------------------

OBJ_LINES = [
    "# 한글 주석\n",
    "mtllib scan.mtl\n",
    "o chunk\n",
    "v 1.5 -2.25 0.125\n",
    "v 3 4 5 0.5 0.25 0.75\n",
    "v -7 8 -9\r\n",
    "vt 0.1 0.2\n",
    "vn 0 0 1\n",
    "usemtl facade\n",
    "f 1/1/1 2/1/1 3/1/1\n",
    "\n",
]


def test_pretransform_obj_roundtrip_48_mappings(mods):
    pure = mods.pure
    for m in signed_permutations():
        for scale in (1.0, 100.0):
            a = pure.inverse_mapping_matrix(scale, m)
            flip = pure.det3(a) < 0
            out = list(pure.pretransform_obj_lines(OBJ_LINES, a))
            assert len(out) == len(OBJ_LINES)
            for src, dst in zip(OBJ_LINES, out, strict=True):
                key = src.split()[0] if src.split() else ""
                if key == "v":
                    toks, src_toks = dst.split(), src.split()
                    written = [float(t) for t in toks[1:4]]
                    imported = [scale * c for c in apply(m, written)]
                    want = apply(pure.TARGET, [float(t) for t in src_toks[1:4]])
                    assert np.allclose(imported, want, atol=1e-4), (m, scale, src)
                    assert toks[4:] == src_toks[4:]  # vertex colors / w survive
                    assert dst.endswith("\r\n") == src.endswith("\r\n")
                elif key == "vn":
                    assert dst.startswith("vn ") and len(dst.split()) == 4
                elif key == "f":
                    assert dst == ("f 3/1/1 2/1/1 1/1/1\n" if flip else src)
                else:
                    assert dst == src


def test_pretransform_obj_normals_and_winding(mods, tmp_path):
    pure = mods.pure
    a_flip = pure.inverse_mapping_matrix(100.0, IDENTITY)  # diag(1, -1, 1): det < 0
    assert pure.det3(a_flip) == -1.0 and pure.normal_matrix(a_flip) == FLIP_Y
    out = list(pure.pretransform_obj_lines(["vn 0 1 0\n", "vn 0.6 0 0.8\n", "f 1/1/1 2/2/2 3/3/3\n"], a_flip))
    assert out == [
        "vn 0.000000 -1.000000 0.000000\n",
        "vn 0.600000 0.000000 0.800000\n",
        "f 3/3/3 2/2/2 1/1/1\n",
    ]
    a_keep = pure.inverse_mapping_matrix(100.0, FLIP_Y)  # identity: det > 0
    assert a_keep == IDENTITY
    out = list(
        pure.pretransform_obj_lines(
            ["vn 0 1 0\n", "f 1/1/1 2/2/2 3/3/3\n", "f 4//4 5//5 6//6 7//7\n"], a_keep
        )
    )
    assert out == ["vn 0.000000 1.000000 0.000000\n", "f 1/1/1 2/2/2 3/3/3\n", "f 4//4 5//5 6//6 7//7\n"]
    # a scale-1 importer needs metre -> centimetre vertices; the normal matrix stays a unit permutation
    a_scaled = pure.inverse_mapping_matrix(1.0, IDENTITY)
    assert a_scaled == ((100.0, 0.0, 0.0), (0.0, -100.0, 0.0), (0.0, 0.0, 100.0))
    assert pure.normal_matrix(a_scaled) == FLIP_Y
    # streaming file copy: BOM dropped, CRLF kept, mtllib replaced, v lines counted
    src, dst = tmp_path / "in.obj", tmp_path / "out.obj"
    src.write_bytes(("\ufeff" + "".join(OBJ_LINES)).replace("\n", "\r\n").encode("utf-8"))
    assert pure.pretransform_obj_file(str(src), str(dst), a_flip, mtllib="SM_x.mtl") == 3
    text = dst.read_bytes().decode("utf-8")
    assert not text.startswith("\ufeff") and "\n" not in text.replace("\r\n", "")
    lines = text.split("\r\n")
    assert (
        lines[0] == "# 한글 주석"
        and lines[1] == "mtllib SM_x.mtl"
        and lines[3] == "v 1.500000 2.250000 0.125000"
    )
    assert lines[9] == "f 3/1/1 2/1/1 1/1/1"


def test_pretransform_glb_positions_normals_indices(mods):
    pure, sz = mods.pure, mods.sz
    boxes = [((0.0, 0.0, 0.0), (1.0, 2.0, 3.0)), ((5.0, 5.0, 5.0), (6.0, 7.0, 9.0))]
    data = sz.boxes_glb(boxes, "boxes")
    gltf0, pos0, nrm0, idx0 = read_glb(data)
    for m in (IDENTITY, FLIP_Y):
        a = pure.inverse_mapping_matrix(100.0, m)
        flip = pure.det3(a) < 0
        out = pure.pretransform_glb(data, a, rename="SM_test")
        assert len(out) % 4 == 0
        gltf, pos, nrm, idx = read_glb(out)
        ag, ug = pure.gltf_conjugate(a), pure.gltf_conjugate(pure.normal_matrix(a))
        assert np.allclose(pos, [apply(ag, p) for p in pos0], atol=1e-5)
        assert np.allclose(nrm, [apply(ug, n) for n in nrm0], atol=1e-6)
        assert np.array_equal(idx, idx0[:, [0, 2, 1]] if flip else idx0)
        acc = gltf["accessors"][0]
        assert np.allclose(acc["min"], pos.min(axis=0)) and np.allclose(acc["max"], pos.max(axis=0))
        assert gltf["meshes"][0]["name"] == "SM_test" and gltf["nodes"][0]["name"] == "SM_test"
        assert gltf["accessors"][1:] == gltf0["accessors"][1:] and gltf["bufferViews"] == gltf0["bufferViews"]
        assert gltf["buffers"] == gltf0["buffers"]
        # geometric and stored normals still agree (outward CCW winding survives the flip)
        for tri in idx:
            p0, p1, p2 = pos[tri]
            n = np.cross(p1 - p0, p2 - p0)
            assert n @ nrm[tri[0]] > 0
        assert flip == (m == IDENTITY)
        # the rewritten file yields the wanted UE bounds once the importer applies s*M
        lo, hi = pure.glb_bounds_enu(out)
        imported = [
            tuple(100.0 * c for c in apply(m, corner))
            for corner in itertools.product(*zip(lo, hi, strict=True))
        ]
        got = (
            tuple(min(c[i] for c in imported) for i in range(3)),
            tuple(max(c[i] for c in imported) for i in range(3)),
        )
        assert np.allclose(got, sz.expected_ue_bounds(boxes), atol=1e-3)
    # the identity matrix leaves geometry, winding and accessor bounds untouched (only names may change)
    _, pos_id, nrm_id, idx_id = read_glb(pure.pretransform_glb(data, IDENTITY))
    assert np.array_equal(pos_id, pos0) and np.array_equal(nrm_id, nrm0) and np.array_equal(idx_id, idx0)
    with pytest.raises(ValueError):
        pure.pretransform_glb(b"not a glb", IDENTITY)


def test_glb_bounds_and_triangle_count(mods):
    pure, sz = mods.pure, mods.sz
    box = ((1.0, 2.0, 3.0), (5.0, 9.0, 15.0))
    data = sz.boxes_glb([box], "SM_probe_glb")
    assert pure.glb_bounds_enu(data) == box
    assert pure.glb_triangle_count(data) == 12
    two = sz.boxes_glb([box, ((-1.0, -1.0, -1.0), (0.0, 0.0, 0.0))], "two")
    assert pure.glb_bounds_enu(two) == ((-1.0, -1.0, -1.0), (5.0, 9.0, 15.0))
    assert pure.glb_triangle_count(two) == 24


def test_gltf_conjugate(mods):
    pure = mods.pure
    g = pure.GLTF_G
    assert apply(g, (1.0, 2.0, 3.0)) == (1.0, 3.0, -2.0)  # ENU -> glTF (x, z, -y)
    points = [(1.0, 2.0, 3.0), (-4.5, 0.25, 7.0), (0.0, -1.0, 0.5)]
    for m in signed_permutations():
        a = pure.inverse_mapping_matrix(100.0, m)
        conj = pure.gltf_conjugate(a)
        for p in points:
            assert np.allclose(apply(conj, apply(g, p)), apply(g, apply(a, p)))
    assert pure.gltf_conjugate(IDENTITY) == IDENTITY


def test_png_size(mods):
    pure = mods.pure
    rows = [bytes([200, 60, 60] * 3) for _ in range(2)]
    data = write_png_rgb(3, 2, rows)
    assert pure.png_size(data[:24]) == (3, 2)
    assert pure.png_size(data) == (3, 2)
    assert (
        zlib.decompress(data[8 + 25 + 8 : -12 - 4]) == b"\x00" + rows[0] + b"\x00" + rows[1]
    )  # IDAT is zlib
    for bad in (b"", data[:20], b"\x89PNG\r\n\x1a\n" + b"\0" * 16, b"GIF89a" + b"\0" * 18):
        with pytest.raises(ValueError):
            pure.png_size(bad)


@pytest.mark.parametrize(
    ("value", "size"),
    [
        ("512x512", (512, 512)),  # V-04 probe: a merged 2 x 2 UDIM of 256 px tiles
        ("256x256", (256, 256)),
        ("2048x1024", (2048, 1024)),  # w first
        (" 512 X 256 ", (512, 256)),
        ("512x512x6", (512, 512)),  # suffixes are ignored
        ("512x512 (VT)", (512, 512)),
        ("4096x40960", (4096, 40960)),
        ("1x1", (1, 1)),
        ("0x0", None),
        ("512x0", None),
        ("0x512", None),
        ("", None),
        (None, None),
        ("unknown", None),
        ("512", None),
        ("x512", None),
        ("512 by 512", None),
        ("-512x512", None),
        ("Dimensions: 512x512", None),  # a prefix is not tolerated
    ],
)
def test_parse_dimensions_tag(mods, value, size):
    assert mods.pure.parse_dimensions_tag(value) == size


# ---- logs, results ----------------------------------------------------------------------------------


def test_log_formats_are_quoted_in_runbook(mods):
    pure = mods.pure
    text = "\n".join(p.read_text("utf-8") for p in RUNBOOKS)
    prefixes = pure.log_prefixes()
    for key, prefix in prefixes.items():
        assert prefix in text, f"{key}: {prefix!r} is not quoted in the runbooks"
    # full texts the PC session searches the Output Log for (zone_import._import_texture UDIM branches)
    for message in (
        "zone_import: WARNING texture T_facade: UDIM tiles not merged; using tile 1001 only (runbook #4)",
        "zone_import: WARNING texture T_facade: UDIM merge could not be verified by size (runbook #4)",
        "(merged by importer (size unknown))",
    ):
        assert message in text, message
    known = sorted(prefixes.values(), key=len, reverse=True)
    head = re.compile(r"^\s*(zone_import|interior_setup|spike_runner|basemap_import|zone_index):")
    for path in RUNBOOKS:
        in_block = False
        for no, line in enumerate(path.read_text("utf-8").splitlines(), 1):
            if line.strip().startswith("```"):
                in_block = not in_block
                continue
            if in_block and head.match(line):
                assert any(line.strip().startswith(p) for p in known), f"{path.name}:{no}: {line.strip()}"


def test_result_json_and_cache_shape(mods):
    pure = mods.pure
    plan = {"zone_id": ZONE, "version": 1, "asset_folder": f"/Game/Golmok/Zones/{ZONE}/v1"}
    mappings = {"obj": (100.0, IDENTITY, 0.0), "glb": {"scale": 100.0, "m": FLIP_Y, "err": 0.5}}
    assets = [{"kind": "chunk", "asset": "/Game/x/SM_a", "ok": True, "detail": {"tris": 66}}]
    result = pure.result_json(plan, mappings, assets, ["w1"], "fbx")
    assert list(result) == [
        "schema", "zone_id", "version", "asset_folder", "route", "obj_mapping", "glb_mapping",
        "assets", "warnings", "interior", "index",
    ]  # fmt: skip
    assert result["schema"] == 1 and result["route"] == "fbx" and result["interior"] is None
    assert result["index"] is None  # WP-09: zone_index.sync() result of run(with_index=True)
    index = {"dest": "C:/P/Content/Golmok/Zones/index", "zones": 3, "cells": 4, "removed": [], "missing": []}
    assert pure.result_json(plan, mappings, assets, [], "fbx", index)["index"] == index
    assert result["obj_mapping"] == {
        "scale": 100.0,
        "m": [[1.0, 0.0, 0.0], [0.0, 1.0, 0.0], [0.0, 0.0, 1.0]],
        "err": 0.0,
    }
    assert result["glb_mapping"]["m"][1] == [0.0, -1.0, 0.0] and result["glb_mapping"]["err"] == 0.5
    assert result["assets"] == assets and result["warnings"] == ["w1"]
    assert json.loads(json.dumps(result)) == result
    assert pure.importer_cache_valid(None, "5.8.3") is False
    assert pure.importer_cache_valid({"engine": "5.8.3", "obj": {}, "glb": {}}, "5.8.3") is True
    assert pure.importer_cache_valid({"engine": "5.8.3", "obj": {}}, "5.8.3") is False
    assert pure.importer_cache_valid({"engine": "5.8.2", "obj": {}, "glb": {}}, "5.8.3") is False
    assert (
        pure.fmt("zi.cache", state="hit", path="C:/x.json")
        == "zone_import: importer mapping cache hit -> C:/x.json"
    )
    with pytest.raises(KeyError):
        pure.fmt("zi.nope")
    assert pure.log_prefixes()["zi.warn"] == "zone_import: WARNING "
    assert pure.log_prefixes()["sr.cmd"] == "spike_runner: > "
    assert all(
        v.startswith(
            ("zone_import: ", "interior_setup: ", "spike_runner: ", "basemap_import: ", "zone_index: ")
        )
        for v in pure.log_prefixes().values()
    )
    assert sorted(k for k in pure.LOG if k.startswith("zx.")) == sorted(
        ["zx.plan", "zx.copied", "zx.removed", "zx.missing", "zx.warn", "zx.error", "zx.done"]
    )
    assert pure.log_prefixes()["zx.error"] == "zone_index: ERROR "
    assert (
        pure.fmt("zx.done", zones=3, cells=4, dest="C:/P/Content/Golmok/Zones/index")
        == "zone_index: done 3 zones, 4 cells -> C:/P/Content/Golmok/Zones/index"
    )
    line = pure.fmt(
        "zi.texture", asset="/Game/T", tiles=[1001, 1002], w=512, h=512, vt="on", how="merged by importer"
    )
    assert line == "zone_import: texture /Game/T tiles=[1001, 1002] size=512x512 vt=on (merged by importer)"


def test_summary_lines_mention_every_asset(mods):
    pure = mods.pure
    assets = [
        {"kind": "file", "asset": "Golmok/Zones/z/v1/manifest.json", "ok": True, "detail": {"bytes": 10}},
        {
            "kind": "texture",
            "asset": "/Game/z/Textures/T_facade",
            "ok": True,
            "detail": {"tiles": [1001], "vt": True},
        },
        {
            "kind": "material",
            "asset": "/Game/z/Materials/MI_facade",
            "ok": True,
            "detail": {"parent": "/Game/M"},
        },
        {"kind": "collision", "asset": "/Game/z/SM_z_collision", "ok": False, "detail": {}},
        {
            "kind": "chunk",
            "asset": "/Game/z/SM_c",
            "ok": True,
            "detail": {"tris": 66, "bounds_error_cm": 0.0},
        },
    ]
    lines = pure.summary_lines({"assets": assets})
    assert len(lines) == len(assets)
    for a in assets:
        assert sum(1 for line in lines if a["asset"] in line) == 1, a["asset"]
    assert [line.split()[1] for line in lines] == ["chunk", "collision", "texture", "material", "file"]
    assert "FAILED" in lines[1] and "ok" in lines[0]
    assert not any(line.startswith(("zone_import:", "interior_setup:", "spike_runner:")) for line in lines)


# ---- interior ---------------------------------------------------------------------------------------


def test_portal_pair_and_round_trip_on_fixtures(mods):
    pure = mods.pure
    parent, interior = zone_fixture("z_synthetic_001"), zone_fixture("z_synthetic_001_interior")
    pp, ip = pure.portal_pair(parent, interior)
    assert pp["id"] == "door_1" and ip["id"] == "door_out"
    check = pure.portal_round_trip_check(parent, interior)
    assert check["ok"] and check["dist_m"] < 0.01 and check["yaw_err_deg"] < 0.01
    assert check["parent_portal"] == "door_1" and check["interior_portal"] == "door_out"
    bad = json.loads(json.dumps(interior))
    bad["portals"][0]["pose_enu"]["yaw_deg"] = -80.0
    off = pure.portal_round_trip_check(parent, bad)
    assert not off["ok"] and off["yaw_err_deg"] == pytest.approx(10.0, abs=0.01)
    moved = json.loads(json.dumps(interior))
    moved["portals"][0]["pose_enu"]["position"] = [0.1, -3.5, 0.0]
    assert not pure.portal_round_trip_check(parent, moved)["ok"]
    assert pure.portal_round_trip_check(parent, moved, max_dist_m=0.2)["ok"]
    none = dict(interior, portals=[])
    with pytest.raises(ValueError):
        pure.portal_pair(parent, none)
    two = dict(interior, portals=[interior["portals"][0], interior["portals"][0]])
    with pytest.raises(ValueError):
        pure.portal_pair(parent, two)
    # ECEF helpers agree with the manifest's own origin_ecef and with numpy
    t = parent["transform"]
    assert np.allclose(pure.enu_to_ecef(t, (0.0, 0.0, 0.0)), parent["origin_ecef"])
    r = np.array(t).reshape(4, 4)
    assert np.allclose(pure.enu_to_ecef(t, (5.0, 9.5, 0.0)), r[:3, :3] @ [5.0, 9.5, 0.0] + r[:3, 3])
    assert np.allclose(pure.heading_ecef(t, 90.0), r[:3, 1])  # yaw 90 = north column


def test_interior_sublevel_specs(mods):
    pure = mods.pure
    interior = zone_fixture("z_synthetic_001_interior")
    specs = pure.interior_sublevel_specs(interior)
    assert len(specs) == 1
    (light,) = specs
    assert light["label"] == "Interior_Light_z_synthetic_001_interior" and light["kind"] == "point_light"
    assert light["location_cm"] == (0.0, 0.0, 250.0)
    assert light["intensity_cd"] == 3000.0 and light["kelvin"] == 3000.0
    assert light["tags"] == ["GolmokInteriorSetup"] == [pure.INTERIOR_SETUP_TAG]
    room = {"zone_id": "z_synthetic_scan_001_room", "layers": {"visual": {"chunks": [
        {"id": "c_e000_n000", "bbox_enu": [[0.0, 0.0, -0.2], [8.0, 6.8, 3.2]]}]}}}  # fmt: skip
    assert pure.interior_sublevel_specs(room)[0]["location_cm"] == (400.0, -340.0, 250.0)
    low = {
        "zone_id": "z_low",
        "layers": {"visual": {"chunks": [{"id": "c", "bbox_enu": [[0, 0, 0], [4, 4, 2.4]]}]}},
    }
    assert pure.interior_sublevel_specs(low)[0]["location_cm"] == (200.0, -200.0, 190.0)
    assert (
        "PostProcessVolume" in pure.FORBIDDEN_SUBLEVEL_CLASSES
        and "GolmokPortal" in pure.FORBIDDEN_SUBLEVEL_CLASSES
    )


# ---- spike ------------------------------------------------------------------------------------------


def test_viewpoints_presets_match_research_08(mods):
    pure, lp = mods.pure, mods.lp
    doc = RESEARCH_08.read_text("utf-8")
    names = pure.VIEWPOINT_NAMES
    assert len(names) == 10 and len(set(names)) == 10
    counts = {k: sum(1 for n in names if n.startswith(k + "_")) for k in ("far", "mid", "near")}
    m = re.search(r"원경 (\d+), 중경 (\d+), 근경\(0\.5m\) (\d+)", doc)
    assert m and (counts["far"], counts["mid"], counts["near"]) == tuple(int(v) for v in m.groups())
    assert all(pure.validate_name(n) == n for n in names)
    header, rows = table_after(doc, "### 시각 품질")
    assert rows == [row for row, _ in pure.QUALITY_ROWS]
    assert header[1:] == [pure.TAG_COLUMNS[t] for t in pure.TAGS]
    assert all(set(vps) <= set(names) for _, vps in pure.QUALITY_ROWS)
    cost_header, cost_rows = table_after(doc, "### 제작 비용")
    assert cost_rows == list(pure.COST_ROWS)
    assert cost_header[1:] == [pure.COST_COLUMNS[t] for t in pure.TAGS]
    cycle, presets = lp.load_presets()
    assert pure.DEFAULT_PRESETS == tuple(cycle)[:3] and "night" not in pure.DEFAULT_PRESETS
    condition = next(line for line in doc.splitlines() if "조명 프리셋" in line)
    assert all(p in condition for p in pure.DEFAULT_PRESETS)
    assert all(p in presets for p in pure.DEFAULT_PRESETS)


def test_layer_state_actor_group_jobs(mods):
    pure = mods.pure
    assert pure.layer_state("a") == {"zone_visual": True, "spike_b": False, "spike_c": False}
    assert pure.layer_state("b") == {"zone_visual": False, "spike_b": True, "spike_c": False}
    assert pure.layer_state("c") == {"zone_visual": False, "spike_b": False, "spike_c": True}
    assert pure.layer_state("ac") == {"zone_visual": True, "spike_b": False, "spike_c": True}
    with pytest.raises(ValueError):
        pure.layer_state("d")
    assert pure.spike_actor_group("Spike_b_lcc") == "spike_b"
    assert pure.spike_actor_group("Spike_c_tiles") == "spike_c"
    assert pure.spike_actor_group("Spike_x") is None and pure.spike_actor_group("Zone_x") is None
    assert pure.spike_actor_group("Spike_b") is None
    jobs = pure.capture_jobs(("a", "b"), ("p1", "p2"), ("n1", "n2"))
    assert jobs == [
        ("a", "p1", "n1"), ("a", "p1", "n2"), ("a", "p2", "n1"), ("a", "p2", "n2"),
        ("b", "p1", "n1"), ("b", "p1", "n2"), ("b", "p2", "n1"), ("b", "p2", "n2"),
    ]  # fmt: skip
    assert pure.missing_viewpoints({"mid_01": {}, "far_03": {}}) == [
        n for n in sorted(pure.VIEWPOINT_NAMES) if n not in ("mid_01", "far_03")
    ]
    assert pure.missing_viewpoints(dict.fromkeys(pure.VIEWPOINT_NAMES)) == []
    assert pure.perf_label("a", "clear_noon", "walk_01") == "a_clear_noon_walk_01"


def test_dwell_path_json_matches_cpp_layout(mods):
    pure = mods.pure
    text = pure.dwell_path_json(
        "vp_far_01",
        "L_ZoneTest",
        (17670.59, -22398.0, 1149.364),
        [0.0, -10.0, 90.0],
        created="2026-09-24T00:00:00Z",
    )
    layout = re.compile(
        r'^\{"version": 1, "name": "vp_far_01", "level": "L_ZoneTest", "hz": 10, '
        r'"created": "2026-09-24T00:00:00Z", "samples": \[\n'
        r'\{"t": 0\.000, "p": \[[^\]]*\], "r": \[[^\]]*\]\},\n'
        r'\{"t": 600\.000, "p": \[[^\]]*\], "r": \[[^\]]*\]\}\n\]\}\n$'
    )
    assert layout.match(text), text
    doc = json.loads(text)
    assert doc["samples"][0]["p"] == [17670.59, -22398.0, 1149.36]
    assert doc["samples"][0]["r"] == [
        -10.0,
        90.0,
        0.0,
    ]  # [pitch, yaw, roll] from viewpoints' [roll, pitch, yaw]
    assert doc["samples"][1]["t"] == 600.0 and doc["samples"][0]["t"] == 0.0
    assert (
        text.splitlines()[1]
        == '{"t": 0.000, "p": [17670.59, -22398.00, 1149.36], "r": [-10.000, 90.000, 0.000]},'
    )
    cpp = STATS_MATH_H.read_text("utf-8")
    for needle in ('"version"', '"samples"', '"t"', '"p"', '"r"'):
        assert needle in cpp, needle
    short = pure.dwell_path_json("vp_x", "L", (0, 0, 0), (0, 0, 0), dwell_s=30, hz=5)
    assert '"hz": 5' in short and '{"t": 30.000' in short and json.loads(short)["created"]
    with pytest.raises(ValueError):
        pure.dwell_path_json("bad name", "L", (0, 0, 0), (0, 0, 0))


def test_validate_name_exec_cmds_game_command_line(mods):
    pure = mods.pure
    assert pure.validate_name("far_01") == "far_01" and pure.validate_name("walk-01") == "walk-01"
    for bad in ("walk 01", "a,b", "", "x" * 65, 'q"'):
        with pytest.raises(ValueError):
            pure.validate_name(bad)
    assert (
        pure.exec_cmds(["golmok.hud 0", "golmok.tod clear_noon"])
        == '-ExecCmds="golmok.hud 0, golmok.tod clear_noon"'
    )
    with pytest.raises(ValueError):
        pure.exec_cmds(["golmok.tod a,b"])
    with pytest.raises(ValueError):
        pure.exec_cmds(['say "x"'])
    argv = pure.game_command_line(
        "C:/UE/UnrealEditor.exe", "D:/golmok/Golmok.uproject", "/Game/Golmok/Maps/L_ZoneTest",
        walk="walk_01", preset="clear_noon", log_path="D:/golmok/Saved/Golmok/spike/game_a.log",
    )  # fmt: skip
    assert argv == [
        "C:/UE/UnrealEditor.exe", "D:/golmok/Golmok.uproject", "/Game/Golmok/Maps/L_ZoneTest", "-game",
        "-RenderOffscreen", "-ResX=1920", "-ResY=1080", "-ForceRes", "-ExitAfterCsvProfiling", "-unattended",
        "-nosplash",
        '-ExecCmds="golmok.hud 0, golmok.tod clear_noon, golmok.path play walk_01 --csv"',
        "-abslog=D:/golmok/Saved/Golmok/spike/game_a.log",
    ]  # fmt: skip
    assert not any("csvCaptureFrames" in a for a in argv)
    assert "-ResX=2560" in pure.game_command_line(
        "e", "u", "m", walk="w", preset="p", res=(2560, 1440), log_path="l"
    )
    with pytest.raises(ValueError):
        pure.game_command_line("e", "u", "m", walk="walk 01", preset="p", log_path="l")


def test_saved_dir_candidates_newest_file(mods):
    pure = mods.pure
    both = pure.saved_dir_candidates("D:/P/Saved/", "C:/Users/x/AppData/Local")
    assert both == ["D:/P/Saved", "C:/Users/x/AppData/Local/UnrealEngine/5.8/Saved"]
    assert pure.saved_dir_candidates("D:\\P\\Saved", None) == ["D:/P/Saved"]
    assert pure.csv_dirs(both) == [
        "D:/P/Saved/Profiling/CSV",
        "C:/Users/x/AppData/Local/UnrealEngine/5.8/Saved/Profiling/CSV",
    ]
    assert pure.path_dirs(both) == [
        "D:/P/Saved/Golmok/Paths",
        "C:/Users/x/AppData/Local/UnrealEngine/5.8/Saved/Golmok/Paths",
    ]
    files = {
        "D:/P/Saved/Profiling/CSV/Profile(1).csv": 10.0,
        "D:/P/Saved/Profiling/CSV/Profile(2).csv": 50.0,
        "C:/Users/x/AppData/Local/UnrealEngine/5.8/Saved/Profiling/CSV/Profile(3).csv": 70.0,
        "C:/Users/x/AppData/Local/UnrealEngine/5.8/Saved/Profiling/CSV/old.csv": 90.0,
    }

    def glob(pattern):
        folder, name = pattern.rsplit("/", 1)
        prefix = name.split("*", 1)[0]
        return sorted(
            f for f in files if f.rsplit("/", 1)[0] == folder and f.rsplit("/", 1)[1].startswith(prefix)
        )

    newest = pure.newest_file(
        pure.csv_dirs(both), "Profile*.csv", 20.0, files.__contains__, files.__getitem__, glob
    )
    assert newest == "C:/Users/x/AppData/Local/UnrealEngine/5.8/Saved/Profiling/CSV/Profile(3).csv"
    assert (
        pure.newest_file(
            pure.csv_dirs(both), "Profile*.csv", 80.0, files.__contains__, files.__getitem__, glob
        )
        is None
    )
    only_project = pure.newest_file(
        pure.csv_dirs(both[:1]), "Profile*.csv", 0.0, files.__contains__, files.__getitem__, glob
    )
    assert only_project == "D:/P/Saved/Profiling/CSV/Profile(2).csv"


def test_powershell_script_quoting_and_layout(mods):
    pure = mods.pure
    assert pure.ps_quote("D:\\my dir\\Golmok.uproject") == "'\"D:\\my dir\\Golmok.uproject\"'"
    assert pure.ps_quote("D:\\it's\\x") == "'D:\\it''s\\x'"  # no spaces: only the PowerShell quoting
    assert pure.ps_quote("D:\\it's here\\my x") == "'\"D:\\it''s here\\my x\"'"
    assert pure.ps_quote('-ExecCmds="a, b"') == "'-ExecCmds=\"a, b\"'"
    assert pure.ps_quote("-abslog=D:\\my dir\\x.log") == "'-abslog=\"D:\\my dir\\x.log\"'"
    assert pure.ps_quote("-game") == "'-game'"
    saved = "D:/my project/Saved"
    candidates = pure.saved_dir_candidates(saved, "C:/Users/me/AppData/Local")
    runs = []
    for tag in ("a", "b"):
        label = pure.perf_label(tag, "clear_noon", "walk_01")
        argv = pure.game_command_line(
            "C:/UE/UnrealEditor.exe", "D:/my project/Golmok.uproject", f"/Game/Golmok/Maps/L_Spike_{tag}",
            walk="walk_01", preset="clear_noon", log_path=f"{saved}/Golmok/spike/game_{label}.log",
        )  # fmt: skip
        runs.append({"label": label, "argv": argv})
    script = pure.powershell_script(
        runs, [f"{saved}/Golmok/Paths/walk_01.json"], candidates, f"{saved}/Golmok/spike/csv", 900
    )
    lines = script.splitlines()
    assert lines[0] == "# generated by golmok.spike_runner.game_scripts - do not edit"
    assert lines[1] == "$ErrorActionPreference = 'Continue'"
    # the path JSON already lives in the project Saved: no Copy-Item onto itself (V-04 T5)
    local_paths = "C:\\Users\\me\\AppData\\Local\\UnrealEngine\\5.8\\Saved\\Golmok\\Paths"
    assert lines[2] == f"$pathDirs = @('{local_paths}')"
    assert (
        lines[3] == "$csvDirs = @('D:\\my project\\Saved\\Profiling\\CSV', "
        "'C:\\Users\\me\\AppData\\Local\\UnrealEngine\\5.8\\Saved\\Profiling\\CSV')"
    )
    assert (
        lines[4].startswith("foreach ($d in $pathDirs) {")
        and lines[4].count("Copy-Item -Force 'D:\\my project\\Saved\\Golmok\\Paths\\walk_01.json' $d") == 1
    )
    assert (
        lines[5]
        == "New-Item -ItemType Directory -Force -Path 'D:\\my project\\Saved\\Golmok\\spike\\csv' | Out-Null"
    )
    assert lines[6] == "function Invoke-GolmokRun($label, $exe, $argv, $timeoutSec, $log) {"
    body = lines[7 : lines.index("}")]
    assert any("Start-Process -FilePath $exe -ArgumentList $argv -PassThru -NoNewWindow" in b for b in body)
    assert any("$p.WaitForExit($timeoutSec * 1000)" in b and "$p.Kill()" in b for b in body)
    assert any("-Filter 'Profile*.csv'" in b and "$_.LastWriteTime -ge $t0" in b for b in body)
    assert any("'GolmokDebugSubsystem: csv:'" in b and "runbook #17" in b for b in body)
    run_lines = [line for line in lines if line.startswith("Invoke-GolmokRun ")]
    assert len(run_lines) == 2
    assert run_lines[0].startswith(
        "Invoke-GolmokRun 'a_clear_noon_walk_01' 'C:/UE/UnrealEditor.exe' "
        "@('\"D:/my project/Golmok.uproject\"', '/Game/Golmok/Maps/L_Spike_a', '-game',"
    )
    assert (
        "'-ExecCmds=\"golmok.hud 0, golmok.tod clear_noon, golmok.path play walk_01 --csv\"'" in run_lines[0]
    )
    assert run_lines[0].count("-ExecCmds") == 1
    assert run_lines[0].endswith(") 900 'D:/my project/Saved/Golmok/spike/game_a_clear_noon_walk_01.log'")
    assert "'-abslog=\"D:/my project/Saved/Golmok/spike/game_a_clear_noon_walk_01.log\"'" in run_lines[0]
    assert lines[-1] == (
        'Write-Output \'golmok-perf "D:\\my project\\Saved\\Golmok\\spike\\csv\\a_clear_noon_walk_01.csv" '
        '"D:\\my project\\Saved\\Golmok\\spike\\csv\\b_clear_noon_walk_01.csv" '
        "--label a_clear_noon_walk_01 --label b_clear_noon_walk_01 --markdown'"
    )
    assert script.endswith("\n") and "\r" not in script


def test_powershell_script_skips_the_source_folder(mods):
    """V-04 T5: the first $pathDirs entry was the folder the path JSON came from (Copy-Item onto itself
    warned). copy_path_dirs compares Windows paths normalized and case-insensitively."""
    pure = mods.pure
    both = pure.saved_dir_candidates("D:/My Project/Saved", "C:/Users/me/AppData/Local")
    local = "C:/Users/me/AppData/Local/UnrealEngine/5.8/Saved/Golmok/Paths"
    for source in (
        "D:/My Project/Saved/Golmok/Paths/walk_01.json",
        "D:\\My Project\\Saved\\Golmok\\Paths\\walk_01.json",
        "d:\\my project\\saved\\golmok\\paths\\walk_01.json",  # case-insensitive
        "D:/My Project/Saved/Golmok/Paths/../Paths//walk_01.json",  # normalized
    ):
        assert pure.copy_path_dirs([source], both) == [local], source
    # a file somewhere else keeps every candidate; so do path files from several folders (one of them would
    # otherwise miss the other's file)
    assert pure.copy_path_dirs(["E:/walks/walk_01.json"], both) == pure.path_dirs(both)
    mixed = ["D:/My Project/Saved/Golmok/Paths/walk_01.json", "E:/walks/walk_02.json"]
    assert pure.copy_path_dirs(mixed, both) == pure.path_dirs(both)
    in_local = "C:/users/ME/AppData/Local/UnrealEngine/5.8/Saved/Golmok/Paths/w.json"
    assert pure.copy_path_dirs([in_local], both) == ["D:/My Project/Saved/Golmok/Paths"]
    project = pure.saved_dir_candidates("D:/My Project/Saved", None)
    source = "D:/My Project/Saved/Golmok/Paths/walk_01.json"
    out_dir = "D:/My Project/Saved/Golmok/spike/csv"
    assert pure.copy_path_dirs([source], project) == []
    run = {"label": "a_clear_noon_walk_01", "argv": ["C:/UE/UnrealEditor.exe", "-game", "-abslog=D:/x.log"]}
    script = pure.powershell_script([run], [source], project, out_dir, 900)
    lines = script.splitlines()
    # "@()" is PowerShell's empty array; without candidates the copy block is left out
    assert lines[2] == "$pathDirs = @()"
    assert lines[3] == "$csvDirs = @('D:\\My Project\\Saved\\Profiling\\CSV')"
    assert lines[4] == (
        "New-Item -ItemType Directory -Force -Path 'D:\\My Project\\Saved\\Golmok\\spike\\csv' | Out-Null"
    )
    assert "foreach" not in script and "Copy-Item -Force" not in script
    with_local = pure.powershell_script([run], [source], both, out_dir, 900)
    assert with_local.splitlines()[4] == (
        "foreach ($d in $pathDirs) { New-Item -ItemType Directory -Force -Path $d | Out-Null; "
        "Copy-Item -Force 'D:\\My Project\\Saved\\Golmok\\Paths\\walk_01.json' $d }"
    )


def test_editor_exe_and_saved_candidates_per_platform(mods):
    """WP-20 (D-022): the editor binary and the per-user Saved candidate follow sys.platform; win32 stays
    exactly what it was."""
    pure = mods.pure
    engine = os.path.join("E", "UE_5.8", "Engine")
    assert pure.editor_exe(engine, "win32") == os.path.join(engine, "Binaries", "Win64", "UnrealEditor.exe")
    assert pure.editor_exe(engine, "darwin") == os.path.join(
        engine, "Binaries", "Mac", "UnrealEditor.app", "Contents", "MacOS", "UnrealEditor"
    )
    assert pure.editor_exe(engine, "linux") == os.path.join(engine, "Binaries", "Linux", "UnrealEditor")
    env = {"LOCALAPPDATA": "C:/Users/me/AppData/Local", "HOME": "/Users/me"}
    assert pure.platform_saved_dir_candidates("D:/P/Saved", env, "win32") == pure.saved_dir_candidates(
        "D:/P/Saved", "C:/Users/me/AppData/Local"
    )
    assert pure.platform_saved_dir_candidates("D:/P/Saved", {}, "win32") == ["D:/P/Saved"]
    mac = pure.platform_saved_dir_candidates("/Users/me/golmok/Saved/", env, "darwin")
    assert mac == [
        "/Users/me/golmok/Saved",
        "/Users/me/Library/Application Support/Epic/UnrealEngine/5.8/Saved",
    ]
    assert pure.platform_saved_dir_candidates("/p/Saved", {}, "darwin") == ["/p/Saved"]
    assert pure.platform_saved_dir_candidates("/p/Saved", env, "linux") == ["/p/Saved"]


def test_copy_path_dirs_posix(mods):
    """posix=True (run_game_perf.sh): POSIX keys, normalized, case kept; the Windows rule is unchanged."""
    pure = mods.pure
    both = ["/Users/me/golmok/Saved", "/Users/me/Library/Application Support/Epic/UnrealEngine/5.8/Saved"]
    user = both[1] + "/Golmok/Paths"
    for source in (
        "/Users/me/golmok/Saved/Golmok/Paths/walk_01.json",
        "/Users/me/golmok/Saved//Golmok/x/../Paths/w.json",
    ):
        assert pure.copy_path_dirs([source], both, posix=True) == [user], source
    assert pure.copy_path_dirs(["/tmp/w.json"], both, posix=True) == pure.path_dirs(both)
    assert pure.copy_path_dirs([user + "/w.json"], both, posix=True) == [
        "/Users/me/golmok/Saved/Golmok/Paths"
    ]
    assert pure.copy_path_dirs([source], both[:1], posix=True) == []


def test_sh_arg(mods):
    """The Start-Process quotes come off (one argv entry each); shlex quoting keeps spaces and quotes."""
    pure = mods.pure
    assert pure.sh_arg("-game") == "-game"
    assert pure.sh_arg('-ExecCmds="a 0, b"') == "'-ExecCmds=a 0, b'"
    assert pure.sh_arg("-abslog=/my dir/x.log") == "'-abslog=/my dir/x.log'"
    assert pure.sh_arg('"/my dir/G.uproject"') == "'/my dir/G.uproject'"
    assert pure.sh_arg("/it's/x") == "'/it'\"'\"'s/x'"
    off = "-ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False"
    assert pure.sh_arg(off) == f"'{off}'"  # '[' is quoted by shlex; the value reaches the engine unchanged


def _sh_runs(pure, exe, saved, uproject):
    runs = []
    for tag in ("a", "b"):
        label = pure.perf_label(tag, "clear_noon", "walk_01")
        argv = pure.game_command_line(
            exe, uproject, f"/Game/Golmok/Maps/L_Spike_{tag}", walk="walk_01", preset="clear_noon",
            log_path=f"{saved}/Golmok/spike/game_{label}.log",
        )  # fmt: skip
        runs.append({"label": label, "argv": argv})
    return runs


def test_shell_script_quoting_and_layout(mods):
    """WP-20: run_game_perf.sh mirrors powershell_script step by step (copy, run with timeout, newest CSV
    newer than the start, log check, golmok-perf line)."""
    pure = mods.pure
    saved = "/Users/me/my project/Saved"
    candidates = pure.platform_saved_dir_candidates(saved, {"HOME": "/Users/me"}, "darwin")
    exe = "/Users/Shared/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor.app/Contents/MacOS/UnrealEditor"
    runs = _sh_runs(pure, exe, saved, "/Users/me/my project/Golmok.uproject")
    script = pure.shell_script(
        runs, [f"{saved}/Golmok/Paths/walk_01.json"], candidates, f"{saved}/Golmok/spike/csv", 900
    )
    assert script.endswith("\n") and "\r" not in script and not script.startswith("\ufeff")
    lines = script.splitlines()
    assert lines[0] == "#!/bin/sh"
    assert lines[1] == "# generated by golmok.spike_runner.game_scripts - do not edit"
    user = "/Users/me/Library/Application Support/Epic/UnrealEngine/5.8/Saved"
    assert lines[2] == (
        f"for d in '{user}/Golmok/Paths'; do mkdir -p \"$d\" && "
        f"cp -f '{saved}/Golmok/Paths/walk_01.json' \"$d/\"; done"
    )
    assert lines[3] == f"mkdir -p '{saved}/Golmok/spike/csv'"
    assert lines[4] == "golmok_run() {"
    body = lines[5 : lines.index("}")]
    assert '  "$@" &' in body and '    if [ "$waited" -ge "$timeout_s" ]; then' in body
    assert not any("timeout " in b and "timeout_s" not in b and "$label" not in b for b in body)
    find = next(b for b in body if "find " in b)
    assert (
        f"find '{saved}/Profiling/CSV' '{user}/Profiling/CSV' -maxdepth 1 -type f -name 'Profile*.csv'"
        in find
    )
    assert '-newer "$marker"' in find
    assert any("'GolmokDebugSubsystem: csv:'" in b and "grep -q" in b for b in body)
    assert any("runbook #17" in b for b in body)
    # J-16: the game's exit code is kept right after wait; a timeout or a non-zero exit sets golmok_failed
    assert body[body.index('  wait "$pid" 2>/dev/null') + 1] == "  game_rc=$?"
    assert any("game exited with code $game_rc" in b and b.endswith(">&2") for b in body)
    assert lines[lines.index("}") + 1] == "golmok_failed=0"
    # J-16b: a failed mktemp sets golmok_failed; the log check needs a log newer than the marker file, which
    # is removed only after that check
    mk = body.index('  marker=$(mktemp "${TMPDIR:-/tmp}/golmok_run.XXXXXX") || {')
    assert body[mk + 2 : mk + 5] == ["    golmok_failed=1", "    return 1", "  }"]
    log_check = next(b for b in body if "grep -q 'GolmokDebugSubsystem: csv:'" in b)
    assert log_check.startswith('  if [ -z "$(find "$log" -newer "$marker" 2>/dev/null)" ] || ! grep -q ')
    assert body[-1] == '  rm -f "$marker"' and body.count('  rm -f "$marker"') == 1
    # J-16c: the out_dir/<label>.csv of an earlier run is removed before mktemp; no CSV of the run's own
    # (none found, or the copy failed) and a log without a new csv: line set golmok_failed
    out_q = f"'{saved}/Golmok/spike/csv'"
    assert body[2] == f'  rm -f {out_q}/"$label.csv"' and mk == 3
    i = body.index('  if [ -z "$csv" ]; then')
    assert body[i - 1] == find and body[i : i + 8] == [
        '  if [ -z "$csv" ]; then',
        '    echo "WARNING: $label no CSV newer than the run start (see $log)" >&2',
        "    golmok_failed=1",
        f'  elif cp -f "$csv" {out_q}/"$label.csv"; then',
        '    echo "csv $label -> $csv"',
        "  else",
        "    golmok_failed=1",
        "  fi",
    ]
    assert body[body.index(log_check) + 2 :] == ["    golmok_failed=1", "  fi", '  rm -f "$marker"']
    run_lines = [line for line in lines if line.startswith("golmok_run ")]
    assert len(run_lines) == 2
    assert run_lines[0].startswith(
        f"golmok_run a_clear_noon_walk_01 900 '{saved}/Golmok/spike/game_a_clear_noon_walk_01.log' '{exe}' "
        "'/Users/me/my project/Golmok.uproject' /Game/Golmok/Maps/L_Spike_a -game -RenderOffscreen"
    )
    assert "'-ExecCmds=golmok.hud 0, golmok.tod clear_noon, golmok.path play walk_01 --csv'" in run_lines[0]
    assert run_lines[0].endswith(f" '-abslog={saved}/Golmok/spike/game_a_clear_noon_walk_01.log'")
    q = "'\"'\"'"  # a ' inside shlex's single-quoted echo argument
    csv = f"{saved}/Golmok/spike/csv"
    assert lines[-2] == (
        f"echo 'golmok-perf {q}{csv}/a_clear_noon_walk_01.csv{q} {q}{csv}/b_clear_noon_walk_01.csv{q} "
        "--label a_clear_noon_walk_01 --label b_clear_noon_walk_01 --markdown'"
    )
    assert lines[-1] == 'exit "$golmok_failed"'  # J-16: 1 when a run timed out or its game exited non-zero
    # only the project candidate, which holds the path JSON: no copy line
    alone = pure.shell_script(runs, [f"{saved}/Golmok/Paths/walk_01.json"], [saved], f"{saved}/x", 900)
    assert not any(line.startswith("for d in ") for line in alone.splitlines())
    # the Windows script is untouched by the new code
    assert pure.powershell_script(runs, [], [saved], f"{saved}/x", 900).startswith("# generated by")


_FAKE_EDITOR = """#!/bin/sh
# fake UnrealEditor for run_game_perf.sh: records argv, writes a CSV and the log line, or sleeps (timeout),
# or exits STUB_EXIT right after the CSV without the log line (crash, J-16; with STUB_EXIT_MATCH only a run
# whose -abslog path contains it, J-16b); STUB_TERM0: the hang ends with exit 0 on SIGTERM (J-16b);
# J-16c: STUB_TERM9 ignores SIGTERM for 15 s (only kill -9 ends it sooner), STUB_NOCSV writes no CSV,
# STUB_NOLOG no log line, STUB_TWO an older CSV (a smaller name) a second before the real one;
# J-16d: STUB_TERM9 is a file that gets a TERM line for each SIGTERM (the stub keeps running),
# STUB_EXIT_LATE exits with that code after the CSV and the log line;
# J-16e: STUB_LOGNOCSV writes the CSV and a new log without the 'GolmokDebugSubsystem: csv:' line
# (one GolmokDebugSubsystem line and one csv: line of another logger);
# J-16f: STUB_LOGNOYET writes the CSV and only the subsystem's other csv: line ("csv: no Profile*.csv yet"),
# STUB_LOGNEAR the CSV and four lines that are not the csv: line (each matches one weakened grep);
# J-16g: STUB_LOGNEAR2 the CSV and four more such lines (each matches one broader grep), STUB_LOGUE the CSV
# and a log in UE's -abslog form ([time][frame] before LogGolmok) with the csv: line between two others;
# STUB_SLEEP_LOG is unset first, so the stub's own sleeps are real (only the script's sleeps are logged)
unset STUB_SLEEP_LOG
for a in "$@"; do printf '%s\\n' "$a"; done > "$STUB_ARGS"
log=
for a in "$@"; do case "$a" in -abslog=*) log=${a#-abslog=};; esac; done
if [ -n "$STUB_TERM9" ]; then
  trap 'echo TERM >> "$STUB_TERM9"' TERM
  i=0
  while [ "$i" -lt 150 ]; do sleep 0.1 > /dev/null 2>&1; i=$((i + 1)); done
  exit 3
fi
if [ -n "$STUB_SLEEP" ] && [ -n "$STUB_TERM0" ]; then
  sleep "$STUB_SLEEP" > /dev/null 2>&1 &
  c=$!
  trap 'kill "$c"; exit 0' TERM
  wait "$c"
  exit 3
fi
if [ -n "$STUB_SLEEP" ]; then exec sleep "$STUB_SLEEP"; fi
sleep 1
mkdir -p "$STUB_CSV_DIR"
if [ -n "$STUB_TWO" ]; then echo older > "$STUB_CSV_DIR/Profile(20261127_101009).csv"; sleep 1; fi
if [ -z "$STUB_NOCSV" ]; then echo FrameTime > "$STUB_CSV_DIR/Profile(20261127_101010).csv"; fi
if [ -n "$STUB_EXIT" ]; then case "$log" in *"$STUB_EXIT_MATCH"*) exit "$STUB_EXIT";; esac; fi
if [ -n "$STUB_LOGNOCSV" ]; then
  echo "LogGolmok: GolmokDebugSubsystem: path play walk_01 --csv" > "$log"
  echo "LogCsvProfiler: Display: csv: capture ended" >> "$log"
elif [ -n "$STUB_LOGNOYET" ]; then
  echo "LogGolmok: GolmokDebugSubsystem: csv: no Profile*.csv yet in $STUB_CSV_DIR (...)" > "$log"
elif [ -n "$STUB_LOGNEAR" ]; then
  echo "LogGolmok: GolmokDebugSubsystem: CsvProfile Start (path 'walk_01')" > "$log"
  echo "LogGolmok: GolmokDebugSubsystem: csv capture walk_01" >> "$log"
  echo "LogGolmok: GolmokDebugSubsystem: CSV: walk_01" >> "$log"
  echo "LogGolmok: GolmokPerfSubsystem: csv: walk_01" >> "$log"
elif [ -n "$STUB_LOGNEAR2" ]; then
  echo "LogGolmok: GolmokDebugSubsystem: path csv: walk_01" > "$log"
  echo "LogGolmok: GolmokDebugSubsystem:  csv: walk_01" >> "$log"
  echo "LogGolmok: GolmokDebugPerfSubsystem: csv: walk_01" >> "$log"
  echo "LogEngine: EngineDebugSubsystem: csv: walk_01" >> "$log"
elif [ -n "$STUB_LOGUE" ]; then
  t="[2026.11.30-00.00.0"; new="$STUB_CSV_DIR/Profile(20261127_101010).csv"
  echo "${t}0:000][  0]LogGolmok: GolmokDebugSubsystem: CsvProfile Start (path 'walk_01')" > "$log"
  echo "${t}1:000][ 60]LogGolmok: GolmokDebugSubsystem: csv: $new  ->  golmok-perf \\"$new\\"" >> "$log"
  echo "${t}2:000][120]LogExit: Exiting." >> "$log"
elif [ -z "$STUB_NOLOG" ]; then echo "LogGolmok: GolmokDebugSubsystem: csv: stop" > "$log"; fi
if [ -n "$STUB_EXIT_LATE" ]; then exit "$STUB_EXIT_LATE"; fi
"""

_STUB_KEYS = ("STUB_SLEEP", "STUB_EXIT", "STUB_EXIT_MATCH", "STUB_TERM0")
_STUB_KEYS += ("STUB_TERM9", "STUB_NOCSV", "STUB_NOLOG", "STUB_TWO")  # J-16c
_STUB_KEYS += ("STUB_EXIT_LATE",)  # J-16d
_STUB_KEYS += ("STUB_LOGNOCSV",)  # J-16e
_STUB_KEYS += ("STUB_LOGNOYET", "STUB_LOGNEAR")  # J-16f
_STUB_KEYS += ("STUB_LOGNEAR2", "STUB_LOGUE", "STUB_SLEEP_LOG")  # J-16g
_SH_CASES = ["ok", "timeout", "timeout0", "timeout9", "crash", "crash1", "nocsv", "nolog", "two", "readonly"]
_SH_CASES += ["late1"]  # J-16d
_SH_CASES += ["nocsvline"]  # J-16e
_SH_CASES += ["noyet", "near"]  # J-16f
_SH_CASES += ["near2", "uelog"]  # J-16g


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX sh script")
@pytest.mark.parametrize("case", _SH_CASES)
def test_shell_script_runs_against_a_fake_editor(mods, tmp_path, case):
    """Execute a generated run_game_perf.sh (WP-20): a fake editor in a folder with a space writes a CSV into
    the per-user candidate; an older CSV in the project candidate is ignored; the newest CSV lands in
    out_dir/<label>.csv. timeout: the editor hangs, is killed after timeout_s, the script warns and exits 1.
    crash (J-16, runbook mac-setup §8 #27): the editor exits 3 after writing the CSV and before the csv: log
    line; the CSV is still copied, the script warns with the exit code and exits 1. J-16b: timeout0 - the
    hang ends with exit 0 on SIGTERM (the Mac engine's SIGTERM handler requests a normal exit,
    MacPlatformMisc.cpp GracefulTerminationHandler) and still counts as a failure; crash1 - exit code 1, the
    editor-binary crash code of the engine reading (_Exit(1)); every case starts with an hour-old log of the
    same label that holds the csv: line, which must not count. J-16c (R197): every case also starts with an
    out_dir/<label>.csv of an earlier run, which is gone or replaced afterwards - except readonly, where
    out_dir and that file are read-only, the copy fails and the script exits 1; timeout9 - the hang ignores
    SIGTERM, so only the kill -9 after the 2 s grace ends it; nocsv / nolog - the game exits 0 without
    a CSV / without the log line and the run counts as failed; two - of two CSVs newer than the start
    the newest (by time, not by name) is taken. J-16d (R206): timeout9 - the stub logs each SIGTERM and
    keeps running, so the order is pinned: one TERM line, written about the 2 s grace before the script
    ends (TERM first, kill -9 last); late1 - the game exits 1 after the CSV and the csv: line, so only
    the exit code makes the script exit 1. J-16e (R213): timeout9 - the gap from the TERM line to the
    end of the script is about the 2 s grace (1.8 < gap < 2.5 s, halfway to a grace of 1.6 s and of 3 s;
    1.93-2.12 s measured idle and under load on the J-16e design Mac), so a grace of 1.6 s or 3 s
    fails (the window pins the grace only roughly: R224 found graces of 1.85-2.4 s still pass);
    nocsvline - the game writes the CSV and a new log without the 'GolmokDebugSubsystem: csv:' line,
    so only that grep makes the run fail. J-16f (R224): timeout9 - the TERM line comes about 1 s after
    the game's start (0.5 < term < 1.5 s), so the timeout check is -ge: a run is killed once timeout_s
    one-second waits have passed, not one wait later (-gt would send TERM about 2 s after the start; J-16g,
    R232: the lower bound is 0.25 s - 0.5 s was 0.12 s under a value seen under load);
    noyet - the subsystem's other csv: line ("csv: no Profile*.csv yet", GolmokDebugSubsystem.cpp) is
    the only log line, and it counts; near - four lines that are not that line (the capture-start line,
    "csv" without the colon, "CSV:" in capitals, another subsystem's "csv:") do not count. J-16g (R232):
    near2 - four more lines that keep "csv:" but not the exact 'GolmokDebugSubsystem: csv:' (a word
    between, two spaces, a longer subsystem name, another name before DebugSubsystem) do not count;
    uelog - a log in UE's -abslog form ("[time][frame]LogGolmok: ...") whose csv: line is the second of
    three lines counts (a grep anchored at LogGolmok, or on the first or the last line only, fails)."""
    import subprocess
    import time as _time

    pure = mods.pure
    saved = tmp_path / "my project" / "Saved"
    user = tmp_path / "home" / "Library" / "Application Support" / "Epic" / "UnrealEngine" / "5.8" / "Saved"
    (saved / "Golmok" / "Paths").mkdir(parents=True)
    (saved / "Golmok" / "spike").mkdir(parents=True)
    walk = saved / "Golmok" / "Paths" / "walk_01.json"
    walk.write_text("{}", encoding="utf-8")
    old_csv = saved / "Profiling" / "CSV" / "Profile(old).csv"
    old_csv.parent.mkdir(parents=True)
    old_csv.write_text("old\n", encoding="utf-8")
    os.utime(old_csv, (_time.time() - 3600, _time.time() - 3600))
    exe = tmp_path / "Epic Games" / "UE_5.8" / "UnrealEditor"
    exe.parent.mkdir(parents=True)
    exe.write_text(_FAKE_EDITOR, encoding="utf-8")
    exe.chmod(0o755)
    candidates = pure.platform_saved_dir_candidates(str(saved), {"HOME": str(tmp_path / "home")}, "darwin")
    assert candidates[1] == str(user)
    out_dir = saved / "Golmok" / "spike" / "csv"
    runs = _sh_runs(pure, str(exe), str(saved), str(tmp_path / "my project" / "Golmok.uproject"))[:1]
    old_log = saved / "Golmok" / "spike" / f"game_{runs[0]['label']}.log"
    old_log.write_text("LogGolmok: GolmokDebugSubsystem: csv: old\n", encoding="utf-8")
    os.utime(old_log, (_time.time() - 3600, _time.time() - 3600))
    out_dir.mkdir()
    stale = out_dir / f"{runs[0]['label']}.csv"
    stale.write_text("stale\n", encoding="utf-8")
    script = tmp_path / "run_game_perf.sh"
    timeout_s = 1 if case.startswith("timeout") else 60
    script.write_text(pure.shell_script(runs, [str(walk)], candidates, str(out_dir), timeout_s), "utf-8")
    script.chmod(0o755)
    env = dict(os.environ, STUB_ARGS=str(tmp_path / "args.txt"), STUB_CSV_DIR=str(user / "Profiling" / "CSV"))
    for key in _STUB_KEYS:
        env.pop(key, None)
    if case in ("timeout", "timeout0"):
        env["STUB_SLEEP"] = "60"
    switch = {"timeout0": "STUB_TERM0", "timeout9": "STUB_TERM9", "nocsv": "STUB_NOCSV"}
    switch.update(nolog="STUB_NOLOG", two="STUB_TWO", nocsvline="STUB_LOGNOCSV")
    switch.update(noyet="STUB_LOGNOYET", near="STUB_LOGNEAR")  # J-16f
    switch.update(near2="STUB_LOGNEAR2", uelog="STUB_LOGUE")  # J-16g
    if case in switch:
        env[switch[case]] = "1"
    signals = tmp_path / "signals.txt"
    if case == "timeout9":
        env["STUB_TERM9"] = str(signals)  # J-16d: the stub logs each SIGTERM there
    code = {"crash": "3", "crash1": "1", "late1": "1"}.get(case)
    if code:
        env["STUB_EXIT_LATE" if case == "late1" else "STUB_EXIT"] = code
    if case == "readonly":
        stale.chmod(0o444)
        out_dir.chmod(0o555)
    started = _time.monotonic()
    try:
        res = subprocess.run([str(script)], capture_output=True, text=True, env=env, timeout=40)
    finally:
        out_dir.chmod(0o755)
    elapsed = _time.monotonic() - started
    ended = _time.time()
    assert elapsed < (10 if case == "timeout9" else 30)  # timeout9: about 3 s with kill -9, 15 s without
    assert res.returncode == (0 if case in ("ok", "two", "noyet", "uelog") else 1), res.stderr
    assert (user / "Golmok" / "Paths" / "walk_01.json").read_text(encoding="utf-8") == "{}"  # copied
    args = (tmp_path / "args.txt").read_text(encoding="utf-8").splitlines()
    assert args == [a.replace('-ExecCmds="', "-ExecCmds=").rstrip('"') for a in runs[0]["argv"][1:]]
    assert "-ExecCmds=golmok.hud 0, golmok.tod clear_noon, golmok.path play walk_01 --csv" in args
    label = "a_clear_noon_walk_01"
    perf_line = f"golmok-perf '{out_dir}/{label}.csv' --label {label} --markdown"
    assert res.stdout.splitlines()[-1] == perf_line
    log = f"{saved}/Golmok/spike/game_{label}.log"
    no_csv = f"WARNING: {label} no CSV newer than the run start (see {log})"
    no_line = f"WARNING: {label} log has no 'GolmokDebugSubsystem: csv:' line (ExecCmds timing? runbook #17)"
    if case.startswith("timeout"):
        warnings = [x for x in res.stderr.splitlines() if x.startswith("WARNING: ")]  # sh adds job lines
        assert warnings == [f"WARNING: {label} timeout after 1 s", no_csv, no_line]
        assert not stale.exists()  # the old CSVs are not taken: neither the project one nor out_dir's
        if case == "timeout9":  # J-16d (R206 r11 r12 r14): TERM, the 2 s grace, then kill -9
            assert signals.is_file() and signals.read_text(encoding="utf-8") == "TERM\n"
            gap = ended - signals.stat().st_mtime
            assert 1.8 < gap < 2.5, gap  # J-16e (R213): the 2 s grace, not 1.6 s or 3 s
            term = signals.stat().st_mtime - (tmp_path / "args.txt").stat().st_mtime  # from the game's start
            assert 0.25 < term < 1.5, term  # J-16f (R224): -ge kills after timeout_s 1 s waits, not 2
    elif case == "nocsv":
        assert res.stderr.splitlines() == [no_csv] and len(res.stdout.splitlines()) == 1
        assert not stale.exists()
    elif case == "readonly":
        assert stale.read_text(encoding="utf-8") == "stale\n" and len(res.stdout.splitlines()) == 1
        err = res.stderr.splitlines()
        assert len(err) == 2 and err[0].startswith("rm: ") and err[1].startswith("cp: "), err
    else:
        new_csv = user / "Profiling" / "CSV" / "Profile(20261127_101010).csv"
        assert res.stdout.splitlines()[0] == f"csv {label} -> {new_csv}"
        assert out_dir.joinpath(f"{label}.csv").read_text(encoding="utf-8") == "FrameTime\n"
        assert len(res.stdout.splitlines()) == 2
        if case in ("ok", "two", "noyet", "uelog"):
            assert res.stderr == ""
        elif case in ("nolog", "nocsvline", "near", "near2"):  # J-16e, J-16f, J-16g: no csv: line
            assert res.stderr.splitlines() == [no_line]
        elif case == "late1":  # J-16d (R206 r28): the CSV and the csv: line are there, the exit code is 1
            assert res.stderr.splitlines() == [
                f"WARNING: {label} game exited with code 1 (crash? its CSV may be partial; see {log})"
            ]
        else:
            assert res.stderr.splitlines() == [
                f"WARNING: {label} game exited with code {code} (crash? its CSV may be partial; see {log})",
                no_line,
            ]


def _fake_setup(pure, tmp_path, n_runs, timeout_s=60):
    """J-16b: the layout of test_shell_script_runs_against_a_fake_editor with the first n_runs runs; each
    label's log is already there from an older run (an hour old, with the csv: line). J-16g: timeout_s."""
    import time as _time

    saved = tmp_path / "my project" / "Saved"
    user = tmp_path / "home" / "Library" / "Application Support" / "Epic" / "UnrealEngine" / "5.8" / "Saved"
    (saved / "Golmok" / "Paths").mkdir(parents=True)
    (saved / "Golmok" / "spike").mkdir(parents=True)
    walk = saved / "Golmok" / "Paths" / "walk_01.json"
    walk.write_text("{}", encoding="utf-8")
    exe = tmp_path / "Epic Games" / "UE_5.8" / "UnrealEditor"
    exe.parent.mkdir(parents=True)
    exe.write_text(_FAKE_EDITOR, encoding="utf-8")
    exe.chmod(0o755)
    candidates = pure.platform_saved_dir_candidates(str(saved), {"HOME": str(tmp_path / "home")}, "darwin")
    out_dir = saved / "Golmok" / "spike" / "csv"
    runs = _sh_runs(pure, str(exe), str(saved), str(tmp_path / "my project" / "Golmok.uproject"))[:n_runs]
    for run in runs:
        old_log = saved / "Golmok" / "spike" / f"game_{run['label']}.log"
        old_log.write_text("LogGolmok: GolmokDebugSubsystem: csv: old\n", encoding="utf-8")
        os.utime(old_log, (_time.time() - 3600, _time.time() - 3600))
    script = tmp_path / "run_game_perf.sh"
    script.write_text(pure.shell_script(runs, [str(walk)], candidates, str(out_dir), timeout_s), "utf-8")
    script.chmod(0o755)
    env = dict(os.environ, STUB_ARGS=str(tmp_path / "args.txt"), STUB_CSV_DIR=str(user / "Profiling" / "CSV"))
    for key in _STUB_KEYS:
        env.pop(key, None)
    return SimpleNamespace(saved=saved, script=script, env=env)


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX sh script")
@pytest.mark.parametrize("crashed", ["a", "b"])
def test_shell_script_failure_survives_a_later_run(mods, tmp_path, crashed):
    """J-16b (R175): two runs; the game of run <crashed> exits 1 before the csv: log line, the other exits 0.
    The script exits 1 either way (a later successful run does not reset golmok_failed) and warns only for
    the crashed run. J-16d (R206 r07): each run removes only its own out_dir copy, so both copies are
    there after the two runs."""
    import subprocess

    f = _fake_setup(mods.pure, tmp_path, 2)
    f.env["STUB_EXIT"] = "1"
    f.env["STUB_EXIT_MATCH"] = f"game_{crashed}_clear_noon"
    res = subprocess.run([str(f.script)], capture_output=True, text=True, env=f.env, timeout=40)
    assert res.returncode == 1, res.stderr
    label = f"{crashed}_clear_noon_walk_01"
    log = f"{f.saved}/Golmok/spike/game_{label}.log"
    assert res.stderr.splitlines() == [
        f"WARNING: {label} game exited with code 1 (crash? its CSV may be partial; see {log})",
        f"WARNING: {label} log has no 'GolmokDebugSubsystem: csv:' line (ExecCmds timing? runbook #17)",
    ]
    out = res.stdout.splitlines()
    assert [x.split(" -> ")[0] for x in out[:2]] == ["csv a_clear_noon_walk_01", "csv b_clear_noon_walk_01"]
    assert out[-1].startswith("golmok-perf ")
    copies = sorted(p.name for p in (f.saved / "Golmok" / "spike" / "csv").iterdir())
    assert copies == ["a_clear_noon_walk_01.csv", "b_clear_noon_walk_01.csv"]


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX sh script")
def test_shell_script_exits_1_when_mktemp_fails(mods, tmp_path):
    """J-16b (J-16 design 4): with TMPDIR at a missing folder mktemp fails; the game is not started, the
    script warns and exits 1 (golmok_run used to return 1 and the script ended with 0). J-16c: the
    out_dir/<label>.csv of an earlier run is removed before mktemp, so the golmok-perf line does not
    name it."""
    import subprocess

    f = _fake_setup(mods.pure, tmp_path, 1)
    f.env["TMPDIR"] = str(tmp_path / "missing")
    stale = f.saved / "Golmok" / "spike" / "csv" / "a_clear_noon_walk_01.csv"
    stale.parent.mkdir()
    stale.write_text("stale\n", encoding="utf-8")
    res = subprocess.run([str(f.script)], capture_output=True, text=True, env=f.env, timeout=40)
    assert res.returncode == 1, res.stderr
    warning = "WARNING: a_clear_noon_walk_01 cannot make a marker file (mktemp); the game was not started"
    assert warning in res.stderr.splitlines()
    assert not (tmp_path / "args.txt").exists()  # the fake editor never ran
    assert not stale.exists()
    assert res.stdout.splitlines()[-1].startswith("golmok-perf ")


_SLEEP_STUB = """#!/bin/sh
# J-16g: sleep for run_game_perf.sh on PATH; with STUB_SLEEP_LOG set it logs its argument and returns at once
if [ -n "$STUB_SLEEP_LOG" ]; then printf '%s\\n' "$*" >> "$STUB_SLEEP_LOG"; exit 0; fi
exec /bin/sleep "$@"
"""


@pytest.mark.skipif(sys.platform == "win32", reason="POSIX sh script")
def test_shell_script_wait_loop_counts_sleeps(mods, tmp_path):
    """J-16g (R232): the wait loop without a clock - a sleep stub first on PATH logs each argument and
    returns at once (the fake editor unsets STUB_SLEEP_LOG, so its own sleeps are real), the game hangs and
    timeout_s is 3: three passes of sleep 1 (waited + 1 each, -ge), then TERM, the sleep 2 grace and kill -9.
    A shorter or longer loop sleep, waited + 2, -gt, a timeout_s one off or another grace logs another list.
    /bin/sh runs sleep from PATH (it is no builtin of bash or dash)."""
    import subprocess

    f = _fake_setup(mods.pure, tmp_path, 1, timeout_s=3)
    stub = tmp_path / "stub bin" / "sleep"
    stub.parent.mkdir()
    stub.write_text(_SLEEP_STUB, encoding="utf-8")
    stub.chmod(0o755)
    sleeps = tmp_path / "sleeps.txt"
    path = f"{stub.parent}{os.pathsep}{f.env['PATH']}"
    f.env.update(STUB_SLEEP="60", STUB_SLEEP_LOG=str(sleeps), PATH=path)
    res = subprocess.run([str(f.script)], capture_output=True, text=True, env=f.env, timeout=40)
    assert res.returncode == 1, res.stderr
    assert sleeps.read_text(encoding="utf-8").splitlines() == ["1", "1", "1", "2"]
    warnings = [x for x in res.stderr.splitlines() if x.startswith("WARNING: ")]  # sh adds job lines
    assert warnings[0] == "WARNING: a_clear_noon_walk_01 timeout after 3 s"


def test_game_command_line_discover_from_index(mods):
    """runbook #39 (V-04 T5): a synthetic-zone -game run can switch the WP-09 index discovery off for its
    process only; None keeps the argv of before, the ini files stay as they are."""
    pure = mods.pure
    base = {"walk": "walk_01", "preset": "clear_noon", "log_path": "D:/my project/Saved/game_a.log"}

    def argv_of(**kw):
        return pure.game_command_line("C:/UE/UnrealEditor.exe", "D:/p/G.uproject", "/Game/M", **base, **kw)

    before = argv_of()
    assert argv_of(discover_from_index=None) == before
    assert not any(a.startswith("-ini:") for a in before)
    off = "-ini:Game:[/Script/Golmok.GolmokZoneSubsystem]:bDiscoverFromIndex=False"
    assert pure.discover_from_index_arg(False) == off
    assert pure.discover_from_index_arg(True) == off.replace("=False", "=True")
    exec_cmds = '-ExecCmds="golmok.hud 0, golmok.tod clear_noon, golmok.path play walk_01 --csv"'
    for value, arg in ((False, off), (True, pure.discover_from_index_arg(True))):
        argv = argv_of(discover_from_index=value)
        i = before.index("-nosplash") + 1
        # right before -ExecCmds, whose commands keep their order; -abslog= stays last
        assert argv == before[:i] + [arg] + before[i:]
        assert argv[i + 1] == before[i] == exec_cmds and argv[-1] == before[-1]
        assert " " not in arg and pure.ps_quote(arg) == f"'{arg}'"
    with pytest.raises(TypeError):
        argv_of(discover_from_index="False")
    # the section and key exist in DefaultGame.ini (the override names them); runbook §0 quotes the argument
    ini = [line.strip() for line in DEFAULT_GAME_INI.read_text("utf-8").splitlines()]
    start = ini.index(f"[{pure.ZONE_SUBSYSTEM_SECTION}]")
    end = next((i for i in range(start + 1, len(ini)) if ini[i].startswith("[")), len(ini))
    assert "bDiscoverFromIndex=True" in ini[start + 1 : end]  # the product default stays on
    assert off in RUNBOOKS[0].read_text("utf-8")


# fmt: off
CSV_COMPLETE_CASES = [
    # changed_at, now, play, length, settle, expected  (end = play + length; slack 1.0)
    (None, 500.0, 0.0, 73.0, 2.0, False),     # no CSV at all
    (0.25, 0.25, 0.0, 73.0, 2.0, False),      # V-04 T5: the file appears at CsvProfile Start
    (0.25, 2.25, 0.0, 73.0, 2.0, False),      # quiet for 2 s but the path is still playing
    (0.25, 80.0, 0.0, 73.0, 2.0, False),      # quiet since the start: no write at the path's end (yet)
    (71.75, 80.0, 0.0, 73.0, 2.0, False),     # last write before end - slack (a buffer flush, not Stop)
    (72.0, 74.0, 0.0, 73.0, 2.0, True),       # boundaries: change at end - slack, quiet exactly settle_s
    (72.0, 73.75, 0.0, 73.0, 2.0, False),     # quiet 1.75 s < settle_s
    (73.25, 75.25, 0.0, 73.0, 2.0, True),     # Stop flush 0.25 s after the end, quiet 2 s
    (73.25, 75.0, 0.0, 73.0, 2.0, False),     # ... quiet 1.75 s
    (79.5, 80.0, 0.0, 73.0, 2.0, False),      # still being written (mtime keeps changing)
    (72.25, 72.75, 0.0, 73.0, 0.5, False),    # settled early (settle 0.5) but now < end
    (72.25, 73.0, 0.0, 73.0, 0.5, True),      # now == end
    (104.0, 106.0, 100.0, 5.0, 2.0, True),    # play at 100: end 105, change at end - slack
    (103.75, 110.0, 100.0, 5.0, 2.0, False),  # change before end - slack
    (0.5, 2.5, 0.0, 0.0, 2.0, True),          # length 0: no path condition (as before), settle only
    (0.5, 2.25, 0.0, 0.0, 2.0, False),        # length 0, quiet 1.75 s
    (0.5, 2.5, 0.0, None, 2.0, True),         # unknown length
    (0.5, 2.5, 0.0, -3.0, 2.0, True),         # negative = unknown
    (0.5, 2.5, 0.0, float("nan"), 2.0, True),  # not finite = unknown
    (0.5, 2.5, 0.0, float("inf"), 2.0, True),
    # follow-up #29: the caller's adaptive settle (csv_settle_s) - PR #44 review F1, 3 s writer, playback late
    (78.0, 82.5, 0.0, 73.0, 4.5, True),       # 1.5 x 3 s gap: quiet exactly 4.5 s
    (78.0, 82.25, 0.0, 73.0, 4.5, False),     # quiet 4.25 s (the fixed 2 s took it at 80.0)
    (78.0, 88.0, 0.0, 73.0, 10.0, True),      # capped settle: quiet exactly 10 s
    (78.0, 87.75, 0.0, 73.0, 10.0, False),
    (0.5, 10.5, 0.0, 0.0, 10.0, True),        # length 0 still has no path condition
]
# fmt: on


@pytest.mark.parametrize(("changed_at", "now", "play", "length", "settle", "expected"), CSV_COMPLETE_CASES)
def test_csv_complete(mods, changed_at, now, play, length, settle, expected):
    assert mods.pure.csv_complete(changed_at, now, play, length, settle, 1.0) is expected


# fmt: off
CSV_SETTLE_CASES = [
    # max_gap, expected  (base 2.0 = CSV_SETTLE_S, cap 10.0 = CSV_SETTLE_MAX_S, 1.5 x gap)
    (None, 2.0),            # no change seen yet
    (0.0, 2.0),             # the file appeared and changed at most once (quiet capture)
    (1.0, 2.0),             # a 1 s writer: 1.5 s < base
    (4.0 / 3.0, 2.0),       # 1.5 x gap == base
    (1.5, 2.25),            # just above base
    (3.0, 4.5),             # PR #44 review F1 reproduction: flush 3 s
    (6.0, 9.0),
    (20.0 / 3.0, 10.0),     # 1.5 x gap == cap
    (7.0, 10.0),            # above the cap
    (20.0, 10.0),           # a 20 s writer: capped at 10 s, then the timeout rules
    (-1.0, 2.0),            # negative = no gap
    (float("nan"), 2.0),    # not finite = no gap
    (float("inf"), 2.0),
]
# fmt: on


@pytest.mark.parametrize(("max_gap", "expected"), CSV_SETTLE_CASES)
def test_csv_settle_s(mods, max_gap, expected):
    assert mods.pure.csv_settle_s(max_gap, 2.0, 10.0) == pytest.approx(expected)


def test_csv_settle_s_factor(mods):
    assert mods.pure.csv_settle_s(0.0, 2.0, 10.0, factor=3.0) == 2.0
    assert mods.pure.csv_settle_s(3.0, 2.0, 10.0, factor=3.0) == 9.0
    assert mods.pure.csv_settle_s(3.0, 2.0, 1.0) == 1.0  # the cap wins over the base (min of max)


def test_screenshot_paths(mods):
    pure = mods.pure
    ini = DEFAULT_GAME_INI.read_text("utf-8")
    folder = re.search(r"^ScreenshotFolder=(.+)$", ini, re.MULTILINE).group(1).strip()
    assert pure.SCREENSHOT_FOLDER == folder
    multiplier = int(re.search(r"^ScreenshotMultiplier=(\d+)$", ini, re.MULTILINE).group(1))
    assert pure.SCREENSHOT_MULTIPLIER == multiplier
    pfolder = re.search(r"^PathFolder=(.+)$", ini, re.MULTILINE).group(1).strip()
    assert pure.PATH_FOLDER == pfolder
    assert pure.path_dirs(["D:/P/Saved"]) == [f"D:/P/Saved/{pfolder}"]
    assert (
        pure.screenshot_path("D:/P/Saved", "a", "clear_noon", "far_01")
        == f"D:/P/Saved/{folder}/a/clear_noon/far_01.png"
    )
    assert (
        pure.screenshot_path("D:\\P\\Saved\\", "b", None, "mid_02")
        == f"D:/P/Saved/{folder}/b/current/mid_02.png"
    )
    assert pure.screenshot_fallback_path("D:/x/far_01.png") == "D:/x/far_0100000.png"
    assert pure.screenshot_fallback_path("D:/x/far_01.PNG") == "D:/x/far_0100000.png"
    assert pure.PIE_WINDOW[0] * multiplier == 2560 and pure.PIE_WINDOW[1] * multiplier == 1440


def test_contact_sheet_html(mods):
    pure = mods.pure
    presets, names = ("clear_noon", "night"), ("far_01", "far_02", "far_03")

    def image_rel(tag, preset, name):
        return None if tag == "c" else f"{tag}\\{preset}\\{name}.png"

    html_text = pure.contact_sheet_html(pure.TAGS, presets, names, image_rel, title="Golmok <spike> & co")
    assert html_text.startswith("<!doctype html>") and '<meta charset="utf-8">' in html_text
    assert html_text.count("<table>") == 2 and html_text.count("</table>") == 2
    assert html_text.count("<img ") == 2 * 3 * 3
    assert html_text.count('<td class="missing">missing</td>') == 2 * 1 * 3
    assert '<h2 id="clear_noon">clear_noon</h2>' in html_text and '<h2 id="night">night</h2>' in html_text
    assert 'href="a/clear_noon/far_01.png"' in html_text and 'alt="a/clear_noon/far_01"' in html_text
    assert "\\" not in html_text and 'loading="lazy"' in html_text
    assert "<h1>Golmok &lt;spike&gt; &amp; co</h1>" in html_text
    for column in pure.TAG_COLUMNS.values():
        assert f"<th>{column}</th>" in html_text
    assert "<th>photo</th>" not in html_text and "http" not in html_text
    with_photos = pure.contact_sheet_html(
        ("a",), presets, names, image_rel, photo_rel=lambda n: pure.file_uri(f"D:/photos/{n} shot.jpg")
    )
    assert "<th>photo</th>" in with_photos and 'href="file:///D:/photos/far_01%20shot.jpg"' in with_photos
    assert (
        pure.file_uri("/x/y.jpg") == "file:///x/y.jpg"
        and pure.file_uri("D:\\x\\y#1.jpg") == "file:///D:/x/y%231.jpg"
    )
    assert pure.contact_sheet_html(pure.TAGS, presets, names, image_rel) == pure.contact_sheet_html(
        pure.TAGS, presets, names, image_rel
    )


def test_report_template_matches_research_08(mods):
    pure = mods.pure
    perf_report = pytest.importorskip("golmok_tools.perf_report")
    doc = RESEARCH_08.read_text("utf-8")
    text = pure.report_template()
    header, rows = table_after(text, "### 시각 품질")
    doc_header, doc_rows = table_after(doc, "### 시각 품질")
    assert header == doc_header and rows == doc_rows
    cost_header, cost_rows = table_after(text, "### 제작 비용")
    doc_cost_header, doc_cost_rows = table_after(doc, "### 제작 비용")
    assert cost_header == doc_cost_header and cost_rows == doc_cost_rows
    perf_lines = perf_report.to_markdown([]).splitlines()
    assert perf_lines[0] == pure.PERF_HEADER and perf_lines[1] == pure.PERF_SEPARATOR
    perf_header, _ = table_after(text, "### 성능")
    assert "| " + " | ".join(perf_header) + " |" == perf_lines[0]
    assert "### 시점↔행 매핑" in text and "| 얇은 구조물(전선·철망·난간) | mid_04 |" in text
    assert "2560×1440" in text and all(p in text for p in pure.DEFAULT_PRESETS) and "far_01" in text
    assert "contact_sheet.html#clear_noon" in text
    assert "golmok-perf" in text and "--markdown" in text
    markdown = perf_report.to_markdown(
        [perf_report.Summary("a_clear_noon_walk_01", 9000, 150.0, 120.0, 6.5, 8.0, 2.0, 6.0, 5.5)]
    )
    filled = pure.report_template(perf_markdown=markdown, csv_labels=["a_clear_noon_walk_01"])
    assert filled.count(pure.PERF_HEADER) == 1 and "| a_clear_noon_walk_01 | 9000 | 150.0 |" in filled
    assert "golmok-perf" not in filled
    labelled = pure.report_template(csv_labels=["a_clear_noon_walk_01", "b_clear_noon_walk_01"])
    assert (
        '"Saved/Golmok/spike/csv/a_clear_noon_walk_01.csv"' in labelled
        and "--label b_clear_noon_walk_01" in labelled
    )


def test_no_unreal_api_outside_touchpoint_list(mods):
    api = re.compile(r"unreal\.([A-Za-z_]\w*)")
    known = {"log", "log_warning", "log_error"}
    for name in ("basemap_import", "synthetic_zone", "viewpoints", "lighting", "setup_dev_level"):
        known |= set(api.findall((GOLMOK_DIR / f"{name}.py").read_text("utf-8")))
    materials_src = (GOLMOK_DIR / "materials.py").read_text("utf-8")
    marker = "def build_zone_scan_material"
    old_materials, new_materials = (
        materials_src.split(marker, 1) if marker in materials_src else (materials_src, "")
    )
    known |= set(api.findall(old_materials))
    runbook = RUNBOOKS[0].read_text("utf-8")
    table = runbook[runbook.index("불확실 API") :]
    known |= set(api.findall(table))
    violations = []
    for name in ("zone_import", "interior_setup", "spike_runner", "zone_index"):
        for no, line in enumerate((GOLMOK_DIR / f"{name}.py").read_text("utf-8").splitlines(), 1):
            violations += [f"{name}.py:{no}: unreal.{n}" for n in api.findall(line) if n not in known]
    for no, line in enumerate(new_materials.splitlines(), 1):
        violations += [
            f"materials.py (new functions) line {no}: unreal.{n}" for n in api.findall(line) if n not in known
        ]
    assert violations == []


# ---- merge review (orchestrator, 2026-09-25) --------------------------------------------------------------


def _pack_glb(gltf: dict, blob: bytes) -> bytes:
    json_b = json.dumps(gltf, separators=(",", ":")).encode("utf-8")
    json_b += b" " * (-len(json_b) % 4)
    bin_b = blob + b"\0" * (-len(blob) % 4)
    total = 12 + 8 + len(json_b) + 8 + len(bin_b)
    return (
        struct.pack("<4sII", b"glTF", 2, total)
        + struct.pack("<I4s", len(json_b), b"JSON")
        + json_b
        + struct.pack("<I4s", len(bin_b), b"BIN\0")
        + bin_b
    )


def test_plan_material_instance_name_collision(mods):
    """MTL materials whose MI_ names differ only in case would share one asset path (UE names are
    case-insensitive)."""
    scn = build_scenario()
    scn.fs.add(
        f"{scn.vdir}/visual/scan.mtl", MTL_TEXT + f"\nnewmtl Facade\nKd 1 1 1\nmap_Kd -bm 1 {FACADE_REL}\n"
    )
    header = OBJ_HEADER.format(cid="c_w001_n000").replace("usemtl facade", "usemtl Facade")
    scn.fs.add(f"{scn.vdir}/visual/c_w001_n000.obj", header)
    entry = next(c for c in scn.chunk_manifest["chunks"] if c["id"] == "c_w001_n000")
    entry["materials"] = ["Facade" if m == "facade" else m for m in entry["materials"]]
    plan = run_plan(mods.pure, scn)
    assert plan["problems"] == ["material Facade: asset name collision MI_Facade (with material facade)"]


def test_plan_texture_name_collision_is_case_insensitive(mods):
    scn = build_scenario()
    scn.fs.add(f"{ROOT}/recon/{ZONE}/tex2/Ground.png", "png")
    other = FACADE_REL.replace("tex/facade.<UDIM>.png", "tex2/Ground.png")
    scn.fs.add(f"{scn.vdir}/visual/scan.mtl", MTL_TEXT.replace(FACADE_REL, other))
    plan = run_plan(mods.pure, scn)
    assert plan["problems"] == [
        "texture ground: asset name collision T_ground"
    ]  # T_Ground was registered first


def test_plan_warns_on_non_png_udim(mods):
    scn = build_scenario()
    for tile in ("1001", "1002", "1011"):
        scn.fs.remove(f"{TEX_DIR}/facade.{tile}.png")
        scn.fs.add(f"{TEX_DIR}/facade.{tile}.tif", "tif")
    scn.fs.add(f"{scn.vdir}/visual/scan.mtl", MTL_TEXT.replace("facade.<UDIM>.png", "facade.<UDIM>.tif"))
    plan = run_plan(mods.pure, scn)
    assert plan["problems"] == []
    assert plan["warnings"] == [
        "texture T_facade: UDIM tiles are .tif; the merge check reads PNG headers only (runbook #4) "
        "- export PNG"
    ]


def test_pretransform_glb_rejects_non_indexed_primitive_with_mirroring(mods):
    pure, sz = mods.pure, mods.sz
    data = sz.boxes_glb([((0.0, 0.0, 0.0), (1.0, 2.0, 3.0))], "box")
    gltf, blob = pure._glb_parts(data)
    for mesh in gltf["meshes"]:
        for prim in mesh["primitives"]:
            prim.pop("indices", None)
    stripped = _pack_glb(gltf, bytes(blob))
    a_flip = FLIP_Y  # a mirroring A (det < 0) given in ENU
    assert pure.det3(a_flip) < 0
    with pytest.raises(ValueError, match="non-indexed"):
        pure.pretransform_glb(stripped, a_flip)
    pure.pretransform_glb(stripped, IDENTITY)  # no mirroring: accepted


# ---- WP-09 zone index sync (design §3-7) ----------------------------------------------------------------

INDEX_FIXTURE = ZONE_FIXTURES / "index"


def _fixture_index() -> tuple[dict, dict[str, dict]]:
    zones = json.loads((INDEX_FIXTURE / "zones.json").read_text("utf-8"))
    cells = {
        p.name: json.loads(p.read_text("utf-8")) for p in sorted((INDEX_FIXTURE / "cells").glob("*.json"))
    }
    return zones, cells


def test_index_constants_and_cell_names_match_tools_index(mods):
    from golmok_tools.zone import index as tools_index

    pure = mods.pure
    assert pure.INDEX_DIR_NAME == tools_index.INDEX_DIR_NAME == "index"
    assert pure.INDEX_CELL_ZOOM == tools_index.CELL_ZOOM == 16
    assert (pure.INDEX_ZONES_NAME, pure.INDEX_CELLS_DIR) == ("zones.json", "cells")
    for z, x, y in ((16, 55873, 25379), (16, 0, 0), (20, 893983, 406079), (0, 0, 0)):
        name = pure.cell_name(z, x, y)
        assert name == tools_index.cell_name(z, x, y)
        assert pure.parse_cell_name(name) == (z, x, y)
    assert pure.parse_cell_name("16_55873_25379.json") == (16, 55873, 25379)
    for bad in ("16_-1_2.json", "x16_1_2.json", "16_1_2.txt", "16_1.json", "16_1_2_3.json", "16_1_2.json.bak",
                "16_1_+2.json", "", "cells"):  # fmt: skip
        assert pure.parse_cell_name(bad) is None, bad
    assert all(pure.parse_cell_name(n) is not None for n in sorted(_fixture_index()[1]))


def test_zones_root_of(mods):
    zones_root_of = mods.pure.zones_root_of
    root = os.path.normpath("/data/zones")
    assert zones_root_of("/data/zones/z_a_001") == root
    assert zones_root_of("/data/zones/z_a_001/") == root
    assert zones_root_of("/data/zones/z_a_001/v3") == root
    assert zones_root_of("/data/zones/z_a_001/v3/") == root
    assert zones_root_of("/data/zones/z_a_001/v3/manifest.json") == root
    assert zones_root_of(os.path.join("rel", "zones", "z_a_001", "v1")) == os.path.normpath("rel/zones")
    # what zone_import.run(with_index=True) passes: plan["zone_dir"] is the version folder
    assert zones_root_of(str(ZONE_FIXTURES / "z_synthetic_001" / "v1")) == os.path.normpath(
        str(ZONE_FIXTURES)
    )
    if os.name == "nt":
        assert zones_root_of(r"D:\golmok\zones\z_a_001\v2") == os.path.normpath(r"D:\golmok\zones")


def test_check_index_fixture_is_clean(mods):
    zones, cells = _fixture_index()
    assert mods.pure.check_index(zones, cells) == []
    assert len(cells) == 4 and [z["id"] for z in zones["zones"]] == sorted(z["id"] for z in zones["zones"])


@pytest.mark.parametrize(
    "case, needle",
    [
        ("schema_version", "schema_version"),
        ("cell_zoom", "cell_zoom"),
        ("zones_not_list", "zones must be a list"),
        ("bad_id", "bad id"),
        ("version_zero", "version"),
        ("unknown_kind", "kind"),
        ("priority_float", "priority"),
        ("bbox_three", "bbox_wgs84"),
        ("bbox_west_gt_east", "west > east"),
        ("manifest_path", "manifest"),
        ("duplicate_id", "duplicate id"),
        ("unsorted", "sorted by id"),
        ("cell_name", "file name"),
        ("cell_name_vs_content", "not the file name"),
        ("cell_zoom_15", "z must be 16"),
        ("cell_unknown_id", "not in zones.json"),
        ("cell_version_mismatch", "!= zones.json version"),
        ("cell_duplicate", "duplicate id"),
        ("cell_schema_version", "schema_version"),
        ("cell_row_without_version", "id and version"),
    ],
)
def test_check_index_error_cases(mods, case, needle):
    zones, cells = _fixture_index()
    first = zones["zones"][0]
    name = sorted(cells)[0]
    cell = cells[name]
    if case == "schema_version":
        zones["schema_version"] = 2
    elif case == "cell_zoom":
        zones["cell_zoom"] = 15
    elif case == "zones_not_list":
        zones["zones"] = {}
        cells = {}
    elif case == "bad_id":
        first["id"] = "Z_Bad"
        first["manifest"] = "Z_Bad/v1/manifest.json"
        cells = {}
    elif case == "version_zero":
        first["version"] = 0
        cells = {}
    elif case == "unknown_kind":
        first["kind"] = "bogus"
    elif case == "priority_float":
        first["priority"] = 1.5
    elif case == "bbox_three":
        first["bbox_wgs84"] = first["bbox_wgs84"][:3]
    elif case == "bbox_west_gt_east":
        w, s, e, n = first["bbox_wgs84"]
        first["bbox_wgs84"] = [e, s, w, n]
    elif case == "manifest_path":
        first["manifest"] = f"{first['id']}/v2/manifest.json"
    elif case == "duplicate_id":
        zones["zones"] = [zones["zones"][0], zones["zones"][0]]
        cells = {}
    elif case == "unsorted":
        zones["zones"] = list(reversed(zones["zones"]))
    elif case == "cell_name":
        cells = {"16_-1_2.json": cell}
    elif case == "cell_name_vs_content":
        cells = {"16_55873_25381.json": cell}
    elif case == "cell_zoom_15":
        cells = {"15_1_1.json": {**cell, "z": 15, "x": 1, "y": 1}}
    elif case == "cell_unknown_id":
        cell["zones"] = [*cell["zones"], {"id": "z_ghost_001", "version": 1}]
    elif case == "cell_version_mismatch":
        cell["zones"][0]["version"] = 2
    elif case == "cell_duplicate":
        cell["zones"] = [cell["zones"][0], cell["zones"][0]]
    elif case == "cell_schema_version":
        cell["schema_version"] = 2
    else:
        cell["zones"] = [{"id": cell["zones"][0]["id"]}]
    problems = mods.pure.check_index(zones, cells)
    assert len(problems) == 1, problems
    assert needle in problems[0], problems[0]


def test_check_index_reports_several_problems_at_once(mods):
    zones, cells = _fixture_index()
    zones["schema_version"] = 3
    zones["zones"][1]["kind"] = "room"
    cells["16_1_1.json"] = {
        "schema_version": 1,
        "z": 16,
        "x": 1,
        "y": 1,
        "zones": [{"id": "z_x_001", "version": 1}],
    }
    problems = mods.pure.check_index(zones, cells)
    assert len(problems) == 3 and problems[-1].startswith("cells/16_1_1.json")
    assert mods.pure.check_index("nope", {}) == ["zones.json: not a JSON object"]


def test_index_sync_plan_sorted_and_stale(mods):
    plan = mods.pure.index_sync_plan(
        "/idx",
        "/P/Content",
        ["16_2_1.json", "16_1_1.json", "16_1_1.json"],
        ["16_9_9.json", "16_1_1.json", "16_0_0.json"],
    )  # fmt: skip
    dest = os.path.normpath("/P/Content/Golmok/Zones/index")
    src = os.path.normpath("/idx")
    assert plan["dest"] == dest
    assert plan["copy"] == [
        (os.path.join(os.path.normpath("/idx"), "zones.json"), os.path.join(dest, "zones.json")),
        (os.path.join(src, "cells", "16_1_1.json"), os.path.join(dest, "cells", "16_1_1.json")),
        (os.path.join(src, "cells", "16_2_1.json"), os.path.join(dest, "cells", "16_2_1.json")),
    ]  # fmt: skip
    assert plan["remove"] == [
        os.path.join(dest, "cells", "16_0_0.json"),
        os.path.join(dest, "cells", "16_9_9.json"),
    ]
    empty = mods.pure.index_sync_plan("/idx/", "/P/Content/", [], [])
    assert empty["copy"] == [
        (os.path.join(os.path.normpath("/idx"), "zones.json"), os.path.join(dest, "zones.json"))
    ]
    assert empty["remove"] == []
    assert list(plan) == ["dest", "copy", "remove"]


def test_index_missing_manifests(mods):
    zones, _ = _fixture_index()
    have = {"z_synthetic_001/v1/manifest.json"}
    assert mods.pure.index_missing_manifests(zones, have.__contains__) == [
        "z_synthetic_001_interior", "z_synthetic_002",
    ]  # fmt: skip
    asked = []
    assert mods.pure.index_missing_manifests(zones, lambda rel: asked.append(rel) or True) == []
    assert asked == [f"{z['id']}/v{z['version']}/manifest.json" for z in zones["zones"]]
    assert mods.pure.index_missing_manifests({"zones": []}, lambda rel: False) == []

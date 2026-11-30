"""golmok-mesh refuses an output that names an input, or a folder, before it reads or writes anything (J-40f).

The input files hold no mesh, JSON or CSV on purpose: a check that ran after any read would print that read's
error instead of the refusal, so each exact ERROR line also pins the check as main's first action (R214).
"""

import os
import sys
from pathlib import Path

import pytest
from mesh_util import write_synthetic_obj

from golmok_tools.mesh.cli import main

NAMES = ("in.obj", "poses.json", "gps.csv", "manifest.json", "blockers.json")


def files(tmp_path):
    for name in NAMES:
        (tmp_path / name).write_bytes(b"keep " + name.encode() + b"\n")
    return {name: tmp_path / name for name in NAMES}


def snapshot(root):
    return {str(p.relative_to(root)): p.is_file() and p.read_bytes() for p in sorted(root.rglob("*"))}


def argv_for(cmd, f, out):
    """argv of one subcommand with every input from files(); out maps an output option to its path."""
    o = {"--out": f["in.obj"].parent / "o.obj", "--report": f["in.obj"].parent / "r.json", **out}
    if cmd == "reproject":
        a = ["reproject", f["in.obj"], "--src-crs", "EPSG:5186"]
        return [*a, "--manifest", f["manifest.json"], "--out", o["--out"]]
    if cmd == "georef":
        a = ["georef", "--mesh", f["in.obj"], "--poses", f["poses.json"], "--gps", f["gps.csv"]]
        return [*a, "--manifest", f["manifest.json"], "--out", o["--out"], "--report", o["--report"]]
    if cmd == "collision":
        a = ["collision", f["poses.json"], f["in.obj"], "--out", o["--out"], "--report", o["--report"]]
        return [*a, "--manifest", f["manifest.json"]]
    if cmd == "blockers build":
        a = ["blockers", "build", f["blockers.json"]]
        return [*a, "--manifest", f["manifest.json"], "--out", o["--out"]]
    return ["walkcheck", f["manifest.json"], "--json", o.get("--json", f["in.obj"].parent / "w.json")]


SAME = [
    ("reproject", "--out", "in.obj", "--out이 입력 메시와"),
    ("reproject", "--out", "manifest.json", "--out이 --manifest와"),
    ("georef", "--out", "in.obj", "--out이 입력 메시와"),
    ("georef", "--out", "poses.json", "--out이 --poses와"),
    ("georef", "--out", "gps.csv", "--out이 --gps와"),
    ("georef", "--out", "manifest.json", "--out이 --manifest와"),
    ("georef", "--report", "in.obj", "--report가 입력 메시와"),
    ("georef", "--report", "poses.json", "--report가 --poses와"),
    ("georef", "--report", "gps.csv", "--report가 --gps와"),
    ("georef", "--report", "manifest.json", "--report가 --manifest와"),
    ("collision", "--out", "in.obj", "--out이 입력 메시와"),
    ("collision", "--out", "manifest.json", "--out이 --manifest와"),
    ("collision", "--report", "in.obj", "--report가 입력 메시와"),
    ("collision", "--report", "manifest.json", "--report가 --manifest와"),
    ("blockers build", "--out", "blockers.json", "--out이 blockers 파일과"),
    ("blockers build", "--out", "manifest.json", "--out이 --manifest와"),
    ("walkcheck", "--json", "manifest.json", "--json이 입력 manifest와"),
]


@pytest.mark.parametrize(("cmd", "opt", "name", "words"), SAME, ids=[f"{c} {o}={n}" for c, o, n, _ in SAME])
def test_an_output_that_names_an_input_is_refused_first(tmp_path, capsys, cmd, opt, name, words):
    f = files(tmp_path)
    before = snapshot(tmp_path)
    assert main([str(a) for a in argv_for(cmd, f, {opt: f[name]})]) == 2
    assert capsys.readouterr().out == f"ERROR {words} 같은 파일이다: {f[name]}\n"
    assert snapshot(tmp_path) == before


def test_a_hard_link_to_an_input_is_the_same_file(tmp_path, capsys):
    f = files(tmp_path)
    link = tmp_path / "link.csv"
    try:
        os.link(f["gps.csv"], link)
    except (OSError, NotImplementedError):
        pytest.skip("hard link creation unavailable")
    before = snapshot(tmp_path)
    assert main([str(a) for a in argv_for("georef", f, {"--report": link})]) == 2
    assert capsys.readouterr().out == f"ERROR --report가 --gps와 같은 파일이다: {link}\n"
    assert snapshot(tmp_path) == before


FOLDER = [
    ("reproject", "--out", "--out이"),
    ("georef", "--out", "--out이"),
    ("georef", "--report", "--report가"),
    ("collision", "--out", "--out이"),
    ("collision", "--report", "--report가"),
    ("blockers build", "--out", "--out이"),
    ("walkcheck", "--json", "--json이"),
]


@pytest.mark.parametrize(("cmd", "opt", "who"), FOLDER, ids=[f"{c} {o}" for c, o, _ in FOLDER])
def test_an_output_that_is_a_folder_is_refused_first(tmp_path, capsys, cmd, opt, who):
    f = files(tmp_path)
    (tmp_path / "adir").mkdir()
    before = snapshot(tmp_path)
    assert main([str(a) for a in argv_for(cmd, f, {opt: tmp_path / "adir"})]) == 2
    assert capsys.readouterr().out == f"ERROR {who} 파일이 아니라 폴더다: {tmp_path / 'adir'}\n"
    assert snapshot(tmp_path) == before


def test_the_check_comes_before_a_missing_manifest(tmp_path, capsys):
    f = files(tmp_path)
    argv = argv_for("reproject", f, {"--out": f["in.obj"]})
    argv[5] = tmp_path / "no" / "manifest.json"
    assert main([str(a) for a in argv]) == 2
    assert capsys.readouterr().out == f"ERROR --out이 입력 메시와 같은 파일이다: {f['in.obj']}\n"


def test_an_os_error_after_the_check_is_an_error_line(tmp_path, capsys):
    f = files(tmp_path)
    (tmp_path / "dir.obj").mkdir()  # a folder as the input mesh: reading it raises an OSError
    argv = argv_for("reproject", f, {})
    argv[1] = tmp_path / "dir.obj"
    assert main([str(a) for a in argv]) == 2
    out = capsys.readouterr().out
    assert out.startswith("ERROR ") and out.count("\n") == 1 and "dir.obj" in out


@pytest.fixture
def chunked(tmp_path):
    obj = write_synthetic_obj(tmp_path / "recon")
    vis = tmp_path / "visual"
    assert main(["chunk", str(obj), "--size", "15", "--out", str(vis)]) == 0
    return obj, vis, sorted(vis.glob("c_*.obj"))[0]


OVERWRITE = ["own chunk", "relative", "symlink"]


@pytest.mark.parametrize("how", OVERWRITE)
def test_chunk_overwrite_refuses_an_input_in_the_out_folder(chunked, tmp_path, capsys, monkeypatch, how):
    obj, vis, own = chunked
    inp = own
    if how == "relative":
        monkeypatch.chdir(vis)
        inp = Path(own.name)
    elif how == "symlink":
        if sys.platform == "win32":
            pytest.skip("Windows: os.symlink needs a privilege (J-40d)")
        inp = tmp_path / "link.obj"
        try:
            os.symlink(own, inp)
        except (OSError, NotImplementedError):
            pytest.skip("symlink creation unavailable")
    capsys.readouterr()
    before = snapshot(vis)
    assert main(["chunk", str(inp), "--size", "15", "--out", str(vis), "--overwrite"]) == 2
    msg = f"ERROR --overwrite는 --out 폴더의 청크 파일을 지운다 — 입력이 그 폴더 안에 있다: {inp}\n"
    assert capsys.readouterr().out == msg
    assert snapshot(vis) == before


@pytest.mark.parametrize("where", ["elsewhere", "subfolder of --out"])
def test_chunk_overwrite_still_takes_an_input_outside_the_out_folder(chunked, where):
    obj, vis, own = chunked
    if where == "subfolder of --out":  # not deleted by --overwrite, which clears the folder itself
        (vis / "raw").mkdir()
        obj = Path(os.path.join(vis, "raw", "alley.obj"))
        obj.write_bytes((vis.parent / "recon" / "alley.obj").read_bytes())
    before = obj.read_bytes()
    assert main(["chunk", str(obj), "--size", "15", "--out", str(vis), "--overwrite"]) == 0
    assert obj.read_bytes() == before and own.is_file()

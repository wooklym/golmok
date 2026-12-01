"""golmok-mesh refuses an output that names an input, or a folder, before it reads or writes anything (J-40f).

The JSON input files hold no JSON on purpose: a check that ran after reading the poses, the manifest or the
blockers file would print that read's error instead of the refusal, so the exact ERROR line pins the check
before those reads (R214). The OBJ reader takes 'keep in.obj' as an empty mesh, so the check before the mesh
read is pinned by its own test with a face line the reader refuses (R220 k05). chunk --overwrite reads every
part before it deletes the old chunk set (J-40g); a part with no faces is refused in every mode (J-40h). A
face line cut off (fewer than three corners, or corners of two forms) is refused by the OBJ reader with its
line number, in every command that reads OBJ (J-40i), also between good lines and in a v/vt/vn part (J-40j);
the number is the line's own in the file when comment, blank and usemtl lines lie between the face lines,
and an index of 0 after every v and vt line is refused as out of range (J-40k).
"""

import os
import sys
from pathlib import Path

import pytest
from mesh_util import write_synthetic_obj

from golmok_tools.mesh import cli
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


@pytest.mark.parametrize(("cmd", "opt", "who"), FOLDER, ids=[f"{c} {o}" for c, o, _ in FOLDER])
def test_an_output_that_is_a_symlink_to_a_folder_is_refused_first(tmp_path, capsys, cmd, opt, who):
    """The folder check follows a symlink (R220 r12, r21)."""
    if sys.platform == "win32":
        pytest.skip("Windows: os.symlink needs a privilege (J-40d)")
    f = files(tmp_path)
    (tmp_path / "adir").mkdir()
    link = tmp_path / "dirlink"
    try:
        os.symlink(tmp_path / "adir", link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("symlink creation unavailable")
    before = snapshot(tmp_path)
    assert main([str(a) for a in argv_for(cmd, f, {opt: link})]) == 2
    assert capsys.readouterr().out == f"ERROR {who} 파일이 아니라 폴더다: {link}\n"
    assert snapshot(tmp_path) == before


def test_reproject_checks_before_it_reads_the_mesh(tmp_path, capsys):
    f = files(tmp_path)
    f["in.obj"].write_bytes(b"f 1 2 3\n")  # read_mesh raises ValueError on this face line (R220 k05)
    before = snapshot(tmp_path)
    assert main([str(a) for a in argv_for("reproject", f, {"--out": f["in.obj"]})]) == 2
    assert capsys.readouterr().out == f"ERROR --out이 입력 메시와 같은 파일이다: {f['in.obj']}\n"
    assert snapshot(tmp_path) == before


def test_an_error_of_another_kind_keeps_its_traceback(tmp_path, monkeypatch):
    """Only argparse errors, ValueError and OSError become ERROR lines (R220 r06)."""

    def boom(args):
        raise RuntimeError("boom")

    monkeypatch.setattr(cli, "cmd_inspect", boom)
    with pytest.raises(RuntimeError, match="boom"):
        main(["inspect", str(tmp_path / "x.obj")])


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


OVERWRITE = [
    "own chunk",
    "relative",
    "symlink",
    "relative --out",
    "symlinked --out",
    "upper-case --out",
    "first of two",
    "second of two",
]


@pytest.mark.parametrize("how", OVERWRITE)
def test_chunk_overwrite_refuses_an_input_in_the_out_folder(chunked, tmp_path, capsys, monkeypatch, how):
    obj, vis, own = chunked
    inp, out, parts = own, vis, None
    if how == "relative":
        monkeypatch.chdir(vis)
        inp = Path(own.name)
    elif how == "relative --out":  # the folder is compared as one file, not as the path given (R220 m01)
        monkeypatch.chdir(tmp_path)
        out = Path(vis.name)
    elif how in ("symlink", "symlinked --out"):
        if sys.platform == "win32":
            pytest.skip("Windows: os.symlink needs a privilege (J-40d)")
        link = tmp_path / ("link.obj" if how == "symlink" else "visual-link")
        try:
            os.symlink(own if how == "symlink" else vis, link, target_is_directory=how != "symlink")
        except (OSError, NotImplementedError):
            pytest.skip("symlink creation unavailable")
        inp, out = (link, vis) if how == "symlink" else (own, link)
    elif how == "upper-case --out":  # the same folder by another spelling (R220 m01b)
        out = tmp_path / vis.name.upper()
        if sys.platform == "win32" or not out.is_dir():
            pytest.skip("case-sensitive file system, or Windows")
    elif how != "own chunk":  # every part is checked, not only the first or the last (R220 m02, m18)
        parts = [inp, obj] if how == "first of two" else [obj, inp]
    capsys.readouterr()
    before = snapshot(vis)
    argv = ["chunk", *(str(p) for p in parts or [inp]), "--size", "15", "--out", str(out), "--overwrite"]
    assert main(argv) == 2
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


@pytest.mark.parametrize("how", ["--append", "new folder"])
def test_chunk_without_overwrite_takes_an_input_in_the_out_folder(chunked, tmp_path, how):
    """Only --overwrite deletes chunk files, so only it refuses an input in --out (R220 m03, r01)."""
    obj, vis, own = chunked
    if how == "new folder":
        vis = tmp_path / "visual2"
        vis.mkdir()
        own = vis / "alley.obj"
        own.write_bytes(obj.read_bytes())
    before = own.read_bytes()
    argv = ["chunk", str(own), "--size", "15", "--out", str(vis)]
    assert main(argv + (["--append"] if how == "--append" else [])) == 0
    assert own.read_bytes() == before


@pytest.mark.parametrize(("where", "errno"), [("a regular file", 17), ("under a regular file", 20)])
def test_chunk_out_at_or_under_a_regular_file_is_an_error_line(chunked, tmp_path, capsys, where, errno):
    """Every OSError is an ERROR line, not only a missing file or a folder (R220 m05, r14)."""
    obj, vis, own = chunked
    afile = tmp_path / "afile"
    afile.write_bytes(b"keep\n")
    out = afile if where == "a regular file" else afile / "visual"
    capsys.readouterr()
    assert main(["chunk", str(obj), "--size", "15", "--out", str(out)]) == 2
    got = capsys.readouterr().out
    assert got.startswith("ERROR " if sys.platform == "win32" else f"ERROR [Errno {errno}] ")
    assert got.count("\n") == 1 and afile.read_bytes() == b"keep\n"


UNREAD = [
    "missing",
    "unreadable OBJ",
    "unsupported type",
    "second of two",
    "first of two",
    "empty OBJ",
    "only v",
]
EMPTY = "면이 0개 — 빈 메시는 청크로 나누지 않는다(끊긴 내보내기인지 본다)"


@pytest.mark.parametrize("bad", UNREAD)
def test_chunk_overwrite_reads_every_part_before_it_deletes(chunked, tmp_path, capsys, bad):
    """A part that cannot be read stops --overwrite with the old chunk set kept (J-40g, R220 111 and 112), the
    first of two parts too (R228 q04), and a part with no faces: a 0-byte OBJ or v lines only (J-40h)."""
    obj, vis, own = chunked
    (tmp_path / "bad.obj").write_bytes(b"f 1 2 3\n")
    (tmp_path / "gps.csv").write_bytes(b"keep gps.csv\n")
    (tmp_path / "empty.obj").write_bytes(b"")
    (tmp_path / "v.obj").write_bytes(b"v 0 0 0\nv 1 0 0\nv 0 1 0\n")
    names = {"missing": "no.obj", "unsupported type": "gps.csv", "empty OBJ": "empty.obj", "only v": "v.obj"}
    inp = tmp_path / names.get(bad, "bad.obj")
    line = {
        "missing": f"[Errno 2] No such file or directory: {str(inp)!r}",
        "unsupported type": f"{inp}: file_type 'csv' not supported",
        "empty OBJ": f"{inp}: {EMPTY}",
        "only v": f"{inp}: {EMPTY}",
    }.get(bad, f"{inp}: face v index 3 out of range (0 v lines)")
    capsys.readouterr()
    before = snapshot(vis)
    parts = {"second of two": [obj, inp], "first of two": [inp, obj]}.get(bad, [inp])
    assert main(["chunk", *map(str, parts), "--size", "15", "--out", str(vis), "--overwrite"]) == 2
    assert capsys.readouterr().out == f"ERROR {line}\n"
    assert snapshot(vis) == before


@pytest.mark.parametrize("how", ["new folder", "--append"])
def test_chunk_part_with_no_faces_is_an_error_line_in_every_mode(chunked, tmp_path, capsys, how):
    """Without --overwrite a part with no faces is refused too, before any of it is written (J-40h): a new
    folder is not made, and --append keeps the folder and its manifest as they were (R228: rc 0 before)."""
    obj, vis, own = chunked
    (tmp_path / "empty.obj").write_bytes(b"")
    out = tmp_path / "visual2" if how == "new folder" else vis
    capsys.readouterr()
    before = snapshot(vis)
    argv = ["chunk", str(tmp_path / "empty.obj"), "--size", "15", "--out", str(out)]
    assert main(argv + (["--append"] if how == "--append" else [])) == 2
    assert capsys.readouterr().out == f"ERROR {tmp_path / 'empty.obj'}: {EMPTY}\n"
    assert snapshot(vis) == before and not (tmp_path / "visual2").exists()


def test_chunk_unsupported_type_is_an_error_line_without_overwrite(tmp_path, capsys):
    """The file type trimesh cannot read is an ERROR line in every mode, not a traceback (J-40g)."""
    (tmp_path / "gps.csv").write_bytes(b"keep gps.csv\n")
    vis = tmp_path / "visual"
    assert main(["chunk", str(tmp_path / "gps.csv"), "--size", "15", "--out", str(vis)]) == 2
    assert capsys.readouterr().out == f"ERROR {tmp_path / 'gps.csv'}: file_type 'csv' not supported\n"
    assert not vis.exists()


SHORT = "face with fewer than 3 vertex indices (cut off?)"
MIXED = "face corners with and without vt/vn indices (cut off?)"
CUT = {
    "two corners": ("f 1/1 12/12\n", SHORT),
    "one corner": ("f 1/1\n", SHORT),
    "no corner": ("f\n", SHORT),
    "third corner v only": ("f 1/1 12/12 13\n", MIXED),
    "third corner v/ at the end": ("f 1/1 12/12 13/", MIXED),
}


def cut_obj(folder, last):
    """The synthetic part cut off in its face lines: the lines up to its 600th face line, then `last` (J-40i).
    Returns the file and the number of the cut line."""
    src = write_synthetic_obj(folder)
    lines = src.read_text(encoding="utf-8").splitlines(keepends=True)
    keep = lines[: next(i for i, ln in enumerate(lines) if ln.startswith("f ")) + 600]
    src.write_text("".join(keep) + last, encoding="utf-8")
    return src, len(keep) + 1


@pytest.mark.parametrize("cut", CUT)
def test_chunk_overwrite_refuses_a_part_cut_off_in_its_face_lines(chunked, tmp_path, capsys, cut):
    """A part cut off in its face lines has faces, so the J-40h check let it through and --overwrite replaced
    the set with a partial one, rc 0 (R235). The OBJ reader refuses the cut line, with its number (J-40i)."""
    obj, vis, own = chunked
    last, why = CUT[cut]
    src, num = cut_obj(tmp_path / "cut", last)
    capsys.readouterr()
    before = snapshot(vis)
    assert main(["chunk", str(src), "--size", "15", "--out", str(vis), "--overwrite"]) == 2
    assert capsys.readouterr().out == f"ERROR {src}: line {num}: {why}\n"
    assert snapshot(vis) == before


READERS = ["inspect", "chunk new folder", "chunk --append", "collision", "reproject", "walkcheck"]


@pytest.mark.parametrize("cmd", READERS)
def test_every_command_that_reads_obj_refuses_a_cut_face_line(chunked, tmp_path, capsys, cmd):
    """inspect, chunk, collision, reproject and walkcheck (OBJ collision layer) share the reader (J-40i)."""
    obj, vis, own = chunked
    src, num = cut_obj(tmp_path / "cut", "f 1/1 12/12\n")
    (tmp_path / "zone.json").write_text(
        '{"layers": {"collision": {"uri": "cut/alley.obj"}}}', encoding="utf-8"
    )
    out = tmp_path / "new-out"
    argv = {
        "inspect": ["inspect", src],
        "chunk new folder": ["chunk", src, "--size", "15", "--out", out],
        "chunk --append": ["chunk", src, "--size", "15", "--out", vis, "--append"],
        "collision": ["collision", src, "--out", out],
        "reproject": [
            "reproject",
            src,
            "--src-crs",
            "EPSG:5186",
            "--manifest",
            tmp_path / "zone.json",
            "--out",
            out,
        ],
        "walkcheck": ["walkcheck", tmp_path / "zone.json"],
    }[cmd]
    capsys.readouterr()
    before = snapshot(vis)
    assert main([str(a) for a in argv]) == 2
    assert capsys.readouterr().out == f"ERROR {src}: line {num}: {SHORT}\n"
    assert snapshot(vis) == before and not out.exists()


FAST = {
    "a quad, then two indices": ("v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\nf 1 2 3 4\nf 1 2\n", 6, SHORT),
    "one line, corners of two forms": (
        "v 0 0 0\nv 1 0 0\nv 1 1 0\nvt 0 0\nvt 1 0\nvt 1 1\nf 1/1 2/2/2 3\n",
        7,
        MIXED,
    ),
}


@pytest.mark.parametrize("case", FAST)
def test_the_fast_path_takes_no_short_or_mixed_face_line(tmp_path, capsys, case):
    """The fast path took a batch whose count of indices matched three corners a line, so these two were read
    as wrong triangles, rc 0; now a batch goes there only when every line is the first one with other numbers
    and the first one is three corners of one form (J-40i)."""
    text, num, why = FAST[case]
    p = tmp_path / "odd.obj"
    p.write_text(text, encoding="utf-8")
    assert main(["inspect", str(p)]) == 2
    assert capsys.readouterr().out == f"ERROR {p}: line {num}: {why}\n"


def test_face_lines_off_the_fast_path_read_as_before(tmp_path):
    """Valid lines that differ in form (a quad, a trailing space, two spaces, a negative index, no last
    newline) go to the slow path and give the faces of the same mesh written plainly (J-40i)."""
    from golmok_tools.mesh.objio import read_obj

    v = "v 0 0 0\nv 1 0 0\nv 1 1 0\nv 0 1 0\n"
    (tmp_path / "plain.obj").write_text(v + "f 1 2 3\nf 1 3 4\nf 2 3 4\n", encoding="utf-8")
    (tmp_path / "odd.obj").write_text(v + "f 1 2 3 4 \nf  2 3 -1", encoding="utf-8")
    plain, odd = read_obj(tmp_path / "plain.obj"), read_obj(tmp_path / "odd.obj")
    assert odd.f_v.tolist() == plain.f_v.tolist() == [[0, 1, 2], [0, 2, 3], [1, 2, 3]]


V3 = "v 0 0 0\nv 1 0 0\nv 1 1 0\n"
V4 = V3 + "v 0 1 0\n"
VT3 = "vt 0 0\nvt 1 0\nvt 1 1\n"
VN3 = "vn 0 0 1\nvn 0 1 0\nvn 1 0 0\n"
ODD = {
    "v/vt/vn, last line cut after the third vt index": (
        V3 + VT3 + "vn 0 0 1\nf 1/1/1 2/2/1 3/3/1\nf 1/1/1 2/2/1 3/3",
        9,
        MIXED,
    ),
    "a short line in the middle": (V4 + "f 1 2 3\nf 1 2\nf 1 3 4\nf 2 3 4\n", 6, SHORT),
    "a line of two forms in the middle": (
        V4 + VT3 + "vt 0 1\nf 1/1 2/2 3/3\nf 1/1 3/3 4\nf 1/1 3/3 4/4\nf 2/2 3/3 4/4\n",
        10,
        MIXED,
    ),
    "f 1 2 3, f 1 2 3 4, f 1 2, f 1 2 3": (V4 + "f 1 2 3\nf 1 2 3 4\nf 1 2\nf 1 2 3\n", 7, SHORT),
    "f 1 2 3, f 1 2 3, f 1 2, f 1 2 3 4": (V4 + "f 1 2 3\nf 1 2 3\nf 1 2\nf 1 2 3 4\n", 7, SHORT),
    "a short line after a comment, a blank line and usemtl": (
        V4 + "f 1 2 3\n# c\n\nusemtl a\nf 1 2\nf 1 3 4\n",
        9,
        SHORT,
    ),
    "the only face line of two forms, v//vn second": (V3 + VT3 + VN3 + "f 1/1 2//2 3/3\n", 10, MIXED),
    "the only face line of two forms, v//vn third": (V3 + VT3 + VN3 + "f 1/1 2/2 3//3\n", 10, MIXED),
    "the only face line, four corners of two forms, count of three": (
        V3 + VT3 + "vn 0 0 1\nf 1/1/1 2//1 3//1 1//1\n",
        8,
        MIXED,
    ),
}


@pytest.mark.parametrize("case", ODD)
def test_a_cut_face_line_is_refused_with_its_line_number_in_the_file(tmp_path, capsys, case):
    """The J-40i tests put the bad line last or alone, so a check of the last line only, of vt only, of the
    shape of the last line only, of the first two corners, or a one-form test that takes four or more corners
    passed them (R242 v05, v12, v13, v03, m12, m18, m24, m15); a cut v/vt/vn line, a bad line between good
    ones and a first line of two forms with the count of one form are each refused at their own line (J-40j).
    A shape test of the first two lines only read the fourth case as four triangles, rc 0 (R257 o21), and a
    line count from the first face line, or one that skips comment and blank lines, named another line (R257
    o01, o02) (J-40k). Every case is one batch of face lines: a batch border is not tested here."""
    text, num, why = ODD[case]
    p = tmp_path / "odd.obj"
    p.write_text(text, encoding="utf-8")
    assert main(["inspect", str(p)]) == 2
    assert capsys.readouterr().out == f"ERROR {p}: line {num}: {why}\n"


def test_two_forms_of_one_shape_in_a_batch_read_as_the_slow_path_reads_them(tmp_path):
    """'1//1' and '1/1/1' have one shape without digits, so a v//vn line and a v/vt/vn line pass the
    shape test of the fast path; their count of numbers differs, so the size test sends the batch to the
    slow path, which reads both triangles (R242 m16: without the size test the reshape failed) (J-40j)."""
    from golmok_tools.mesh.objio import read_obj

    p = tmp_path / "two.obj"
    p.write_text(V3 + VT3 + "vn 0 0 1\nf 1//1 2//1 3//1\nf 1/1/1 2/2/1 3/3/1\n", encoding="utf-8")
    mesh = read_obj(p)
    assert mesh.f_v.tolist() == [[0, 1, 2], [0, 1, 2]] and mesh.f_vt is None
    assert mesh.f_vn.tolist() == [[0, 0, 0], [0, 0, 0]]


def test_negative_indices_in_lines_of_one_shape_read_as_relative(tmp_path):
    """Lines of one shape with negative (relative) indices pass the shape test of the fast path; the test for
    positive numbers sends them to the slow path, which counts back from the vertices read so far (R242 m17:
    without that test they were read as negative indices and refused) (J-40j)."""
    from golmok_tools.mesh.objio import read_obj

    p = tmp_path / "rel.obj"
    p.write_text(V4 + "f -4 -3 -2\nf -4 -2 -1\n", encoding="utf-8")
    assert read_obj(p).f_v.tolist() == [[0, 1, 2], [0, 2, 3]]


ZERO = {
    "v index 0": (V3 + "f 0 1 2\n", "face v index 4 out of range (3 v lines)"),
    "vt index 0, one form": (V3 + VT3 + "f 1/0 2/0 3/0\n", "face vt index 4 out of range (3 vt lines)"),
}


@pytest.mark.parametrize("case", ZERO)
def test_an_index_of_0_after_every_v_and_vt_line_is_refused_as_out_of_range(tmp_path, capsys, case):
    """OBJ indices start at 1. The slow path reads 0 like a relative index (the count of lines read so far
    plus 0), one past the last line, so after every v and vt line it is out of range; the message names that
    place (index 4 of 3 lines) and no line number. The test for positive numbers keeps these lines off the
    fast path (R257 o12: with >= 0 the vt line read as a face without UVs, rc 0, and the v line was refused
    as a face without a vertex index) (J-40k)."""
    text, why = ZERO[case]
    p = tmp_path / "zero.obj"
    p.write_text(text, encoding="utf-8")
    assert main(["inspect", str(p)]) == 2
    assert capsys.readouterr().out == f"ERROR {p}: {why}\n"


MODES = ["new folder", "--overwrite", "--append"]


@pytest.mark.parametrize("how", MODES)
def test_chunk_takes_a_part_with_one_triangle_in_every_mode(chunked, tmp_path, capsys, how):
    """The J-40h check refuses a part with no faces only: one triangle is a part (R235 x02, x03 survived)."""
    obj, vis, own = chunked
    one = tmp_path / "one" / "one.obj"
    one.parent.mkdir()
    one.write_bytes(b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
    out = tmp_path / "visual2" if how == "new folder" else vis
    capsys.readouterr()
    argv = ["chunk", str(one), "--size", "15", "--out", str(out)]
    assert main(argv + ([] if how == "new folder" else [how])) == 0
    assert f"one.obj: 청크 1개, 1 tris → {out}\n" in capsys.readouterr().out


@pytest.mark.parametrize("how", MODES)
def test_chunk_refuses_a_glb_part_with_no_faces_in_every_mode(chunked, tmp_path, capsys, how):
    """A GLB part with no faces is refused like an OBJ with none (R235 x16: an OBJ-only check survived)."""
    import numpy as np
    import trimesh

    obj, vis, own = chunked
    glb = tmp_path / "nof.glb"
    trimesh.Trimesh(vertices=np.eye(3), faces=np.zeros((0, 3), np.int64), process=False).export(glb)
    out = tmp_path / "visual2" if how == "new folder" else vis
    capsys.readouterr()
    before = snapshot(vis)
    argv = ["chunk", str(glb), "--size", "15", "--out", str(out)]
    assert main(argv + ([] if how == "new folder" else [how])) == 2
    assert capsys.readouterr().out == f"ERROR {glb}: {EMPTY}\n"
    assert snapshot(vis) == before and not (tmp_path / "visual2").exists()


@pytest.mark.parametrize("where", ["middle", "last"])
def test_chunk_overwrite_refuses_an_empty_middle_or_last_of_three(chunked, tmp_path, capsys, where):
    """--overwrite reads every part before it deletes, not only the first or the last (R235: every empty-part
    case gave the empty file as the only input)."""
    obj, vis, own = chunked
    other = write_synthetic_obj(tmp_path / "other")
    (other.parent / "alley.mtl").rename(other.parent / "alley2.mtl")
    other.write_text(
        other.read_text(encoding="utf-8").replace("mtllib alley.mtl", "mtllib alley2.mtl"), "utf-8"
    )
    empty = tmp_path / "empty.obj"
    empty.write_bytes(b"")
    parts = [obj, empty, other] if where == "middle" else [obj, other, empty]
    capsys.readouterr()
    before = snapshot(vis)
    assert main(["chunk", *map(str, parts), "--size", "15", "--out", str(vis), "--overwrite"]) == 2
    assert capsys.readouterr().out == f"ERROR {empty}: {EMPTY}\n"
    assert snapshot(vis) == before

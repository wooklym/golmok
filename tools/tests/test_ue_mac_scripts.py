"""WP-20 (D-022): tools/ue/*.sh, the Mac ports of tools/ue/*.ps1, checkable without Unreal.

- Text checks mirror test_ue_package_script.py and the add-gasp checks in test_ue_python_gasp_import.py /
  test_ue_wp19_fixture.py for the .ps1 files, plus bash 3.2 rules (macOS system bash) and LF line ends.
- Behaviour tests copy the scripts into a fake checkout and run them against a fake engine tree under a folder
  with spaces ("Epic Games"): stub Build.sh / RunUAT.sh / UnrealEditor-Cmd record their argv and the
  DEVELOPER_DIR they were called with, and the add-gasp job file; the editor stub writes the automation
  report or the add-gasp step report. Skipped on Windows.
- add-human.sh (QA13) is Mac only too (it downloads the human character and builds it headless).
- add-walkers.sh (QA27) is Mac only too (it downloads two more avatars for the walkers).
- add-kit.sh (QA15) is Mac only too (it unpacks the CC0 building kit and builds the alley level headless).
- play.sh (J-47) is Mac only: it has no .ps1, so it is in MAC_ONLY, not in SCRIPTS (the eight ports of the
  .ps1 files stay pinned there); the text and syntax checks run on both tuples. import-basemap.sh (J-49) is
  Mac only too; its tests fake the engine and `timeout` and run the generated script against a fake importer.
  J-49b: the fake `timeout` acts like macOS /usr/bin/timeout (own process group, passes SIGINT and SIGTERM on,
  `-k`), so a test can send Ctrl-C the way the terminal does and see whether the engine stops. J-49c: its `-k`
  ends its own process group by SIGKILL (exit 137, as `man timeout` says of macOS), the fake engine can ignore
  SIGTERM and records whether its stdin is /dev/null, and SIGHUP/SIGQUIT, the time limit with SIGKILL, the
  stop without timeout, a second signal, the start window and the manifest gaps of R288 have tests.
- J-49d (R297): the stop of import-basemap.sh survives stdout and stderr in a pipe whose reader is gone (it
  ignores SIGPIPE), a second SIGHUP or SIGQUIT does not start the stop again, and with timeout the script
  leaves the SIGKILL to timeout (the fake `timeout` can be told to send its -k later: FAKE_K_EXTRA).
- J-53: import-basemap.sh --spawn LAT,LON[,HEADING] reaches basemap_import.run(spawn=...) through
  GOLMOK_BASEMAP_SPAWN after golmok._pure.spawn_level_cm (copied into the fake checkout) has checked it.
- J-47c (R286): play.sh's -h/--help comes before common.sh and before any other argument check; --res sides of
  two digits are refused; the spelling check is also run on an emulated case-insensitive volume (BASH_ENV
  gives `[` the answers APFS gives), so a case-blind comparison fails on every volume.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import signal
import stat
import subprocess
import sys
import time
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
UE_DIR = REPO / "tools" / "ue"
SCRIPTS = (
    "common.sh",
    "build.sh",
    "generate-project-files.sh",
    "open-editor.sh",
    "package.sh",
    "test.sh",
    "add-mannequin.sh",
    "add-gasp.sh",
)
MAC_ONLY = ("play.sh", "import-basemap.sh", "add-human.sh", "add-kit.sh", "add-walkers.sh")
ALL_SCRIPTS = SCRIPTS + MAC_ONLY
posix_only = pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("bash"), reason="needs POSIX bash"
)


def _read(name: str) -> str:
    return (UE_DIR / name).read_text(encoding="utf-8")


def _code(name: str) -> str:
    """A script without its comment lines (comments mention GOLMOK_PKG_DIR and the old .ps1 names)."""
    return "\n".join(line for line in _read(name).splitlines() if not line.lstrip().startswith("#"))


# --- text checks ---


def test_every_ps1_has_a_bash_port():
    ports = {p.name for p in UE_DIR.glob("*.sh")}
    assert ports == set(ALL_SCRIPTS)
    assert {p.stem for p in UE_DIR.glob("*.ps1")} == {Path(n).stem for n in SCRIPTS}
    assert len(SCRIPTS) == 8 and not set(SCRIPTS) & set(MAC_ONLY)  # J-47: the eight ports stay pinned


@pytest.mark.parametrize("name", ALL_SCRIPTS)
def test_scripts_are_lf_bash32_and_source_common(name):
    raw = (UE_DIR / name).read_bytes()
    assert b"\r" not in raw and not raw.startswith(b"\xef\xbb\xbf"), name
    text = raw.decode("utf-8")
    # macOS ships bash 3.2: no associative arrays, mapfile/readarray, case conversion, ;& / |& or coproc.
    bash4 = (
        r"declare\s+-A",
        r"\bmapfile\b",
        r"\breadarray\b",
        r"\$\{[^}]*(,,|\^\^)",
        r";;&",
        r"\|&",
        r"coproc",
    )
    for pattern in bash4:
        assert not re.search(pattern, _code(name)), (name, pattern)
    if name == "common.sh":
        assert "set -euo pipefail" in text
        assert 'UE_ROOT="${UE_ROOT:-/Users/Shared/Epic Games/UE_5.8}"' in text
        assert 'UEEditorApp="$UERoot/Engine/Binaries/Mac/UnrealEditor.app"' in text
        assert 'UEEditor="$UEEditorApp/Contents/MacOS/UnrealEditor"' in text
        assert "DEVELOPER_DIR=" not in text  # honoured as the user set it, never overridden
    else:
        assert text.startswith("#!/bin/bash\n"), name
        assert 'source "$(dirname "${BASH_SOURCE[0]}")/common.sh"' in text, name
        if sys.platform != "win32":
            assert os.access(UE_DIR / name, os.X_OK), f"{name} is not executable"


def test_gitattributes_and_check_repo_cover_sh():
    attrs = (REPO / ".gitattributes").read_text(encoding="utf-8").splitlines()
    assert "*.sh text eol=lf" in attrs
    sys.path.insert(0, str(REPO / "tools" / "scripts"))
    try:
        import check_repo
    finally:
        sys.path.pop(0)
    assert ".sh" in check_repo.TEXT_SUFFIXES and ".ps1" in check_repo.TEXT_SUFFIXES


def test_uproject_targets_windows_and_mac():
    project = json.loads((REPO / "unreal" / "Golmok" / "Golmok.uproject").read_text(encoding="utf-8"))
    assert project["TargetPlatforms"] == ["Windows", "Mac"]


def test_package_env_dir_only_when_outdir_empty():
    code = _code("package.sh")
    match = re.search(r'^if \[ -z "\$OutDir" \]; then\n(.*?)^fi$', code, re.MULTILINE | re.DOTALL)
    assert match, 'package.sh lost its `if [ -z "$OutDir" ]; then ... fi` block'
    block = match.group(1)
    assert '"${GOLMOK_PKG_DIR:-}"' in block and "golmok_trim" in block
    assert 'OutDir="$RepoRoot/build/Mac"' in block
    assert code.count("GOLMOK_PKG_DIR") == block.count("GOLMOK_PKG_DIR")
    assert 'echo "Package output: $OutDir"' in code
    assert code.index('echo "Package output: $OutDir"') > code.index('if [ -z "$OutDir" ]')
    assert '"-archivedirectory=$OutDir"' in code and "-platform=Mac" in code
    assert "must never be distributed (D-021)" in code


def test_add_gasp_script_drives_gasp_import():
    text = _read("add-gasp.sh")
    assert "golmok/gasp_import.py" in text and "GOLMOK_GASP_JOB" in text
    assert "git add -A" in text  # the warning line ("Never `git add -A` ...")
    assert 'GaspProject="$HOME/UE/GASP_58"' in text
    for flag in ("--gasp-project)", "--verify)", "--force)", "--local-files)", "--manifest)"):
        assert flag in text, flag
    for step in ("migrate closure", "relocate migrate_report", "verify content_dir", "local_files local_dir",
                 "manifest migrate_report", "source_content ", "history ", "migrate-last-ok.json",
                 "--untracked-files=all", "ps -axo pid=,comm="):  # fmt: skip
        assert step in text, step
    force = text.index("add-gasp --force never overwrites an install")
    assert force < text.index("migrate closure") and '-e "$ManifestFile"' in text
    assert "*[[:space:]]*)" in text
    assert text.index("add-mannequin.sh first") < text.index("migrate closure")


# --- behaviour tests with a fake engine ---

STUB = """#!{python}
import json, os, shutil, sys
from pathlib import Path

entry = {{"exe": sys.argv[0], "argv": sys.argv[1:], "developer_dir": os.environ.get("DEVELOPER_DIR")}}
job_path = os.environ.get("GOLMOK_GASP_JOB")
if job_path:
    job = json.loads(Path(job_path).read_text(encoding="utf-8"))
    entry["job"] = job
    entry["job_bom"] = Path(job_path).read_bytes().startswith(b"\\xef\\xbb\\xbf")
    response = Path(os.environ["FAKE_GASP"]) / (job["step"] + ".json")
    if response.is_file():
        Path(job["result"]).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(response, job["result"])
for arg in sys.argv[1:]:
    if arg.startswith("-ReportExportPath=") and os.environ.get("FAKE_INDEX"):
        out = Path(arg.split("=", 1)[1])
        out.mkdir(parents=True, exist_ok=True)
        (out / "index.json").write_bytes(b"\\xef\\xbb\\xbf" + os.environ["FAKE_INDEX"].encode("utf-8"))
with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(entry) + "\\n")
print("noise that the scripts must discard")
sys.exit(int(os.environ.get("FAKE_RC", "0")))
"""


def _stub(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class Env:
    def __init__(self, tmp_path: Path, repo_name: str):
        self.root = tmp_path
        self.repo = tmp_path / repo_name
        ue = self.repo / "tools" / "ue"
        ue.mkdir(parents=True)
        for name in ALL_SCRIPTS:
            shutil.copy2(UE_DIR / name, ue / name)
        shutil.copytree(UE_DIR / "gasp", ue / "gasp")
        project = self.repo / "unreal" / "Golmok"
        (project / "Content" / "Python" / "golmok").mkdir(parents=True)
        (project / "Golmok.uproject").write_text("{}", encoding="utf-8")
        self.content = project / "Content"
        self.engine = tmp_path / "Epic Games" / "UE_5.8"
        stub = STUB.format(python=sys.executable)
        mac = self.engine / "Engine" / "Binaries" / "Mac"
        for exe in (
            mac / "UnrealEditor.app" / "Contents" / "MacOS" / "UnrealEditor",
            mac / "UnrealEditor-Cmd",
            self.engine / "Engine" / "Build" / "BatchFiles" / "Mac" / "Build.sh",
            self.engine / "Engine" / "Build" / "BatchFiles" / "RunUAT.sh",
        ):
            _stub(exe, stub)
        self.bin = tmp_path / "bin"
        _stub(self.bin / "open", stub)
        _stub(self.bin / "git", '#!/bin/sh\necho "?? some/untracked.txt"\nexit "${FAKE_GIT_RC:-0}"\n')
        self.log = tmp_path / "log.jsonl"
        self.gasp = tmp_path / "gasp-responses"
        self.gasp.mkdir()
        self.env = {
            "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "HOME": str(tmp_path / "home"),
            "UE_ROOT": str(self.engine),
            "GOLMOK_PYTHON": sys.executable,
            "FAKE_LOG": str(self.log),
            "FAKE_GASP": str(self.gasp),
        }

    def run(self, script: str, *args: str, **env: str) -> subprocess.CompletedProcess:
        full = dict(self.env)
        full.update(env)
        return subprocess.run(
            ["bash", str(self.repo / "tools" / "ue" / script), *args],
            env=full,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def run_relative(self, script: str, *args: str, **env: str) -> subprocess.CompletedProcess:
        """Run by a relative path from the repo root (CDPATH makes a bare `cd` print the directory)."""
        full = dict(self.env)
        full.update(env)
        return subprocess.run(
            ["bash", f"tools/ue/{script}", *args],
            env=full,
            cwd=self.repo,
            capture_output=True,
            text=True,
            timeout=60,
        )

    def calls(self) -> list[dict]:
        if not self.log.is_file():
            return []
        return [json.loads(line) for line in self.log.read_text(encoding="utf-8").splitlines()]

    @property
    def project(self) -> str:
        return str(self.repo / "unreal" / "Golmok" / "Golmok.uproject")

    def respond(self, step: str, **report) -> None:
        (self.gasp / f"{step}.json").write_text(json.dumps(report), encoding="utf-8")


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path, "my golmok")  # a space in the repo path too


@pytest.fixture
def gasp_env(tmp_path):
    e = Env(tmp_path, "golmok")  # add-gasp refuses a repo path with a space
    # J-06: the add-gasp editor guard runs real `ps`, so a running editor used to fail these
    # tests. Shadow `ps` (e.bin is first on PATH) with a stub reading two control files:
    # FAKE_PS_LIST lines "pid exe", FAKE_PS_CMDS lines "pid command line". Both start empty.
    _stub(
        e.bin / "ps",
        "#!/bin/sh\n"
        'case "$1" in\n'
        '    -axo) cat "${FAKE_PS_LIST:-/dev/null}" ;;\n'
        '    -o) grep -m1 "^$4 " "${FAKE_PS_CMDS:-/dev/null}" | cut -d" " -f2- ;;\n'
        "esac\n",
    )
    e.env["FAKE_PS_LIST"] = str(tmp_path / "ps-list.txt")
    e.env["FAKE_PS_CMDS"] = str(tmp_path / "ps-cmds.txt")
    Path(e.env["FAKE_PS_LIST"]).write_text("", encoding="utf-8")
    Path(e.env["FAKE_PS_CMDS"]).write_text("", encoding="utf-8")
    gasp = tmp_path / "home" / "UE" / "GASP_58"
    (gasp / "Content").mkdir(parents=True)
    (gasp / "GASP_58.uproject").write_text("{}", encoding="utf-8")
    (e.content / "Characters" / "Mannequins").mkdir(parents=True)
    e.gasp_project = gasp
    return e


@posix_only
@pytest.mark.parametrize("name", ALL_SCRIPTS)
def test_bash_syntax(name):
    result = subprocess.run(["bash", "-n", str(UE_DIR / name)], capture_output=True, text=True)
    assert result.returncode == 0, result.stderr


@posix_only
def test_missing_engine_fails(env):
    result = env.run("build.sh", UE_ROOT=str(env.root / "nowhere"))
    assert result.returncode == 1
    assert "Unreal Engine not found at" in result.stderr and "Set UE_ROOT" in result.stderr
    assert env.calls() == []


@posix_only
def test_build_passes_config_and_project(env):
    assert env.run("build.sh").returncode == 0
    assert env.run("build.sh", "DebugGame", UE_ROOT=str(env.engine) + "/").returncode == 0
    first, second = env.calls()
    assert first["exe"].endswith("Engine/Build/BatchFiles/Mac/Build.sh")
    assert first["argv"] == ["GolmokEditor", "Mac", "Development", f"-Project={env.project}", "-WaitMutex",
                             "-NoHotReloadFromIDE"]  # fmt: skip
    assert second["argv"][2] == "DebugGame"
    failed = env.run("build.sh", FAKE_RC="5")
    assert failed.returncode == 1 and "Build failed (5)" in failed.stderr
    extra = env.run("build.sh", "Development", "/x")
    assert extra.returncode == 1 and "build: unexpected argument /x" in extra.stderr


# --- DEVELOPER_DIR pass-through (§8 #8, J-14) ---
#
# The scripts must hand the user's DEVELOPER_DIR down to the engine batch files untouched and never set or
# override it themselves (UE-396802: pointing it at an Xcode 26.x Developer folder is the documented 5.8.3
# workaround, so silently resetting it would break that). The stub records the child's own
# os.environ["DEVELOPER_DIR"], so the assertion below checks what the child process actually saw, not the
# script text.


@posix_only
def test_scripts_never_set_developer_dir_themselves():
    for name in ALL_SCRIPTS:
        assert not re.search(r"(?<![\w:])DEVELOPER_DIR=", _code(name)), name
        assert "export DEVELOPER_DIR" not in _code(name), name
        assert "unset DEVELOPER_DIR" not in _code(name), name


@posix_only
def test_build_passes_developer_dir_untouched(env):
    # a sentinel with a space and a symlink-ish name, so truncation or re-quoting would show up
    sentinel = "/Applications/Xcode 26.app/Contents/Developer"
    assert env.run("build.sh", DEVELOPER_DIR=sentinel).returncode == 0
    assert env.calls()[-1]["developer_dir"] == sentinel


@posix_only
def test_package_and_test_pass_developer_dir_untouched(env):
    sentinel = "/Applications/Xcode 16.4.app/Contents/Developer"
    assert env.run("package.sh", DEVELOPER_DIR=sentinel, FAKE_RC="0").returncode == 0
    assert env.calls()[-1]["developer_dir"] == sentinel  # RunUAT.sh
    assert env.run("test.sh", DEVELOPER_DIR=sentinel, FAKE_INDEX=_index(1, 0)).returncode == 0
    assert env.calls()[-1]["developer_dir"] == sentinel  # UnrealEditor-Cmd


@posix_only
def test_generate_project_files_and_open_editor_pass_developer_dir(env):
    sentinel = "/Applications/Xcode 26.1.app/Contents/Developer"
    assert env.run("generate-project-files.sh", DEVELOPER_DIR=sentinel).returncode == 0
    assert env.calls()[-1]["developer_dir"] == sentinel
    assert env.run("open-editor.sh", DEVELOPER_DIR=sentinel).returncode == 0
    assert env.calls()[-1]["developer_dir"] == sentinel


@posix_only
def test_add_gasp_passes_developer_dir(gasp_env):
    sentinel = "/Applications/Xcode 26.1.app/Contents/Developer"
    gasp_env.respond("verify", ok=True, messages=[])
    assert gasp_env.run("add-gasp.sh", "--verify", DEVELOPER_DIR=sentinel).returncode == 0
    assert gasp_env.calls()[-1]["developer_dir"] == sentinel


@posix_only
def test_developer_dir_unset_stays_unset(env):
    # no DEVELOPER_DIR in the caller's environment → the child must not have picked one up from the scripts
    assert "DEVELOPER_DIR" not in env.env  # the test environment is already minimal (PATH/HOME/UE_ROOT/…)
    result = subprocess.run(
        ["bash", str(env.repo / "tools" / "ue" / "build.sh")],
        env={k: v for k, v in env.env.items() if k != "DEVELOPER_DIR"},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert env.calls()[-1]["developer_dir"] is None


@posix_only
def test_relative_path_with_cdpath(env):
    result = env.run_relative("build.sh", CDPATH=f".:{env.root}")
    assert result.returncode == 0, result.stderr
    assert env.calls()[-1]["argv"][3] == f"-Project={env.project}"


@posix_only
def test_generate_project_files(env):
    assert env.run("generate-project-files.sh").returncode == 0
    assert env.calls()[0]["argv"] == ["-ProjectFiles", f"-Project={env.project}", "-Game", "-Progress"]
    failed = env.run("generate-project-files.sh", FAKE_RC="3")
    assert failed.returncode == 1 and "Project file generation failed (3)" in failed.stderr


@posix_only
def test_open_editor_uses_open_without_waiting(env):
    assert env.run("open-editor.sh").returncode == 0
    call = env.calls()[0]
    assert call["exe"] == str(env.bin / "open")
    app = env.engine / "Engine" / "Binaries" / "Mac" / "UnrealEditor.app"
    assert call["argv"] == ["-n", "-a", str(app), "--args", env.project]


# --- play.sh (J-47): the game in a window, through `open` like open-editor.sh ---


def _umap(env: Env, *names: str) -> None:
    for name in names:
        path = env.content / f"{name}.umap"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")


def _play_argv(env: Env, game_map: str, res_x: str = "1920", res_y: str = "1080") -> list[str]:
    app = env.engine / "Engine" / "Binaries" / "Mac" / "UnrealEditor.app"
    return ["-n", "-a", str(app), "--args", env.project, game_map, "-game", "-windowed", f"-ResX={res_x}",
            f"-ResY={res_y}"]  # fmt: skip


@posix_only
def test_play_without_a_map_prefers_the_basemap_level(env):
    _umap(env, "Golmok/Maps/L_Dev", "Golmok/Maps/L_Basemap_Yeonnam")
    result = env.run("play.sh")
    assert result.returncode == 0, result.stderr
    (call,) = env.calls()
    assert call["exe"] == str(env.bin / "open")
    assert call["argv"] == _play_argv(env, "/Game/Golmok/Maps/L_Basemap_Yeonnam")
    assert "Play: /Game/Golmok/Maps/L_Basemap_Yeonnam (1920x1080)" in result.stdout.splitlines()


@posix_only
def test_play_without_a_map_falls_back_to_l_dev(env):
    _umap(env, "Golmok/Maps/L_Dev", "Golmok/Maps/L_Basemap_Seoul")
    result = env.run_relative("play.sh", CDPATH=f".:{env.root}")
    assert result.returncode == 0, result.stderr
    assert env.calls()[-1]["argv"] == _play_argv(env, "/Game/Golmok/Maps/L_Dev")
    assert "Play: /Game/Golmok/Maps/L_Dev (1920x1080)" in result.stdout.splitlines()


@posix_only
def test_play_without_any_level_names_the_commands_that_make_them(env):
    _umap(env, "Golmok/Maps/L_ZoneTest", "Golmok/Maps/l_dev")
    result = env.run("play.sh")
    assert result.returncode == 1 and env.calls() == []
    assert "play: no level to play - neither L_Basemap_Yeonnam.umap nor L_Dev.umap is in" in result.stderr
    assert "  L_Dev:             ./tools/ue/test.sh --setup-dev-level\n" in result.stderr
    assert 'b.run(r"<basemap folder>", level="/Game/Golmok/Maps/L_Basemap_Yeonnam")\n' in result.stderr


@posix_only
def test_play_named_map_and_window_size(env):
    _umap(env, "Golmok/Maps/L_Dev", "Golmok/Maps/L_Basemap_Yeonnam", "Golmok/Maps/Sub/L_Sub", "L_Top")
    cases = (
        (("L_Dev",), "/Game/Golmok/Maps/L_Dev", "1920", "1080"),
        (("/Game/Golmok/Maps/L_Dev",), "/Game/Golmok/Maps/L_Dev", "1920", "1080"),
        (("--res", "1280x720", "L_Dev"), "/Game/Golmok/Maps/L_Dev", "1280", "720"),
        (("L_Dev", "--res=2560x1440"), "/Game/Golmok/Maps/L_Dev", "2560", "1440"),
        (("Sub/L_Sub",), "/Game/Golmok/Maps/Sub/L_Sub", "1920", "1080"),
        (("/Game/L_Top",), "/Game/L_Top", "1920", "1080"),
        (("/Engine/Maps/Entry",), "/Engine/Maps/Entry", "1920", "1080"),
    )
    for args, game_map, res_x, res_y in cases:
        result = env.run("play.sh", *args)
        assert result.returncode == 0, (args, result.stderr)
        assert env.calls()[-1]["argv"] == _play_argv(env, game_map, res_x, res_y), args
        assert f"Play: {game_map} ({res_x}x{res_y})" in result.stdout.splitlines(), args
        unchecked = "play: /Engine/Maps/Entry is not under /Game - not checked here"
        assert (unchecked in result.stderr) == (game_map == "/Engine/Maps/Entry"), args
    assert len(env.calls()) == len(cases)


@posix_only
def test_play_refuses_a_missing_map_and_bad_arguments(env):
    _umap(env, "Golmok/Maps/L_Dev")
    maps = env.content / "Golmok" / "Maps"
    cases = (
        (("L_Nope",), f"play: map not found: /Game/Golmok/Maps/L_Nope (no {maps}/L_Nope.umap)"),
        (("l_dev",), f"play: map not found: /Game/Golmok/Maps/l_dev (no {maps}/l_dev.umap)"),
        (("/Game/Golmok/Maps/L_Dev.L_Dev",), "play: not a map name: '/Game/Golmok/Maps/L_Dev.L_Dev'"),
        (("../L_Dev",), "play: not a map name: '/Game/Golmok/Maps/../L_Dev'"),
        (("",), "play: not a map name: '/Game/Golmok/Maps/'"),
        (("/Game",), "play: not a map name: '/Game'"),
        (("L_Dev", "L_Dev"), "play: unexpected argument L_Dev"),
        (("--bogus",), "play: unknown option --bogus"),
        (("--res",), "play: --res needs a value"),
        (("--res", "1280"), "play: --res must be WxH, for example 1920x1080 (got '1280')"),
        (("--res=0x720",), "play: --res must be WxH, for example 1920x1080 (got '0x720')"),
        (("--res", "99x100"), "play: --res must be WxH, for example 1920x1080 (got '99x100')"),
        (("--res=100x99",), "play: --res must be WxH, for example 1920x1080 (got '100x99')"),
        (("--res", "1280x720x2"), "play: --res must be WxH, for example 1920x1080 (got '1280x720x2')"),
    )
    for args, message in cases:
        result = env.run("play.sh", *args)
        assert result.returncode == 1 and result.stderr == message + "\n", (args, result.stderr)
        assert result.stdout == "", args
    assert env.calls() == []


@posix_only
def test_play_reports_a_failed_open(env):
    _umap(env, "Golmok/Maps/L_Dev")
    failed = env.run("play.sh", FAKE_RC="3")
    assert failed.returncode == 1 and failed.stderr == "play: open failed (3)\n"
    assert env.calls()[-1]["argv"] == _play_argv(env, "/Game/Golmok/Maps/L_Dev")


@posix_only
def test_play_help(env):
    for flag in ("--help", "-h"):
        result = env.run("play.sh", flag)
        assert result.returncode == 0 and result.stderr == "", flag
        lines = result.stdout.splitlines()
        assert lines[0].startswith("Start the game (not the editor) in a window: the editor binary"), flag
        assert lines[2] == "Usage: ./tools/ue/play.sh [map] [--res WxH] [-h | --help]", flag
        assert lines[-1] == HELP_LAST, flag
    assert env.calls() == []


HELP_LAST = "  -h, --help  this text - first, wherever it stands, even without Unreal"


def _play_usage() -> str:
    # the header comment of play.sh (after the #! line, up to the first line that is not a comment), "# " cut
    lines = []
    for line in _read("play.sh").splitlines()[1:]:
        if not line.startswith("#"):
            break
        lines.append(line[2:] if line.startswith("# ") else line[1:])
    return "\n".join(lines) + "\n"


@posix_only
def test_play_help_comes_first(env):
    # J-47c (R286): -h/--help used to need an engine (common.sh stops first) and lost to an earlier bad
    # argument; the whole text is the header comment of play.sh
    usage = _play_usage()
    assert usage.startswith("Start the game (not the editor)") and usage.endswith(HELP_LAST + "\n")
    assert len(usage.splitlines()) == 10
    cases = (
        ((("--help",), {"UE_ROOT": str(env.root / "nowhere")})),
        ((("-h",), {"UE_ROOT": str(env.root / "nowhere")})),
        ((("--bogus", "--help"), {})),
        ((("a", "b", "-h"), {})),
        ((("--res", "--help"), {})),
        ((("--res=1x1", "/game", "-h"), {})),
    )
    for args, extra in cases:
        result = env.run("play.sh", *args, **extra)
        assert (result.returncode, result.stderr, result.stdout) == (0, "", usage), args
    assert env.calls() == []


@posix_only
def test_play_window_size_upper_bound(env):
    _umap(env, "Golmok/Maps/L_Dev")
    for res in ("16384x16384", "100x16384"):
        result = env.run("play.sh", "L_Dev", "--res", res)
        assert result.returncode == 0, (res, result.stderr)
        res_x, res_y = res.split("x")
        assert env.calls()[-1]["argv"] == _play_argv(env, "/Game/Golmok/Maps/L_Dev", res_x, res_y), res
    for res in ("16385x1080", "1920x16385", "99999x99999"):
        result = env.run("play.sh", "L_Dev", f"--res={res}")
        assert result.returncode == 1 and result.stdout == "", res
        assert result.stderr == f"play: --res must be at most 16384x16384 (got '{res}')\n", res
    assert len(env.calls()) == 2


@posix_only
def test_play_checks_the_spelling_of_every_folder(env):
    # R277: the case check covered only the file name, and `-f` (a folder named like a level) had no test.
    # The fake checkout sits on the volume the tests run on: APFS (macOS) ignores case, so there only the
    # name-by-name comparison refuses golmok/maps; a case-sensitive volume refuses them as missing folders.
    _umap(env, "Golmok/Maps/L_Dev", "Golmok/Maps/Sub/L_Sub")
    content = env.content
    maps = content / "Golmok" / "Maps"
    (maps / "L_Folder.umap").mkdir()
    (maps / "Notes").write_text("x", encoding="utf-8")
    root = "the content root is /Game, case too"
    cases = (
        ("L_Folder", f"play: map not found: /Game/Golmok/Maps/L_Folder (no {maps}/L_Folder.umap)"),
        ("sub/L_Sub", f"play: map not found: /Game/Golmok/Maps/sub/L_Sub (no {maps}/sub/L_Sub.umap)"),
        ("Notes/L_Dev", f"play: map not found: /Game/Golmok/Maps/Notes/L_Dev (no {maps}/Notes/L_Dev.umap)"),
        (
            "/Game/golmok/maps/L_Dev",
            f"play: map not found: /Game/golmok/maps/L_Dev (no {content}/golmok/maps/L_Dev.umap)",
        ),
        (
            "/Game/Golmok/maps/L_Dev",
            f"play: map not found: /Game/Golmok/maps/L_Dev (no {content}/Golmok/maps/L_Dev.umap)",
        ),
        ("/game/Golmok/Maps/L_Dev", f"play: map not found: /game/Golmok/Maps/L_Dev ({root})"),
        ("/GAME/Golmok/Maps/L_Dev", f"play: map not found: /GAME/Golmok/Maps/L_Dev ({root})"),
        ("/game", f"play: map not found: /game ({root})"),
    )
    for name, message in cases:
        result = env.run("play.sh", name)
        assert result.returncode == 1 and result.stderr == message + "\n", (name, result.stderr)
        assert result.stdout == "", name
    assert env.calls() == []
    good = env.run("play.sh", "Sub/L_Sub")
    assert good.returncode == 0, good.stderr
    assert env.calls()[-1]["argv"] == _play_argv(env, "/Game/Golmok/Maps/Sub/L_Sub")


# J-47c (R286): answers of a case-insensitive volume for [ -e | -f | -d <path> ] under one folder, whatever
# volume the tests run on: bash takes `[` as a function name (a function comes before the builtin), and
# BASH_ENV loads it into play.sh. A path part is matched to the folder listing without regard to case; any
# other test is the builtin.
NOCASE_BASH_ENV = r"""
NOCASE_ROOT=@ROOT@
[() {
    case "$#:$1:$2:$3" in
        "3:-e:$NOCASE_ROOT"/*"]" | "3:-f:$NOCASE_ROOT"/*"]" | "3:-d:$NOCASE_ROOT"/*"]") ;;
        *) builtin test "${@:1:$#-1}"; return ;;
    esac
    local real="$NOCASE_ROOT" rest="${2#"$NOCASE_ROOT"/}" part want got e name
    while :; do
        part="${rest%%/*}"
        want=$(printf '%s' "$part" | tr '[:upper:]' '[:lower:]')
        got=""
        for e in "$real"/*; do
            name=$(printf '%s' "${e##*/}" | tr '[:upper:]' '[:lower:]')
            if builtin test "$name" = "$want"; then got="$e"; break; fi
        done
        if builtin test -z "$got"; then return 1; fi
        real="$got"
        if builtin test "$part" = "$rest"; then break; fi
        rest="${rest#*/}"
    done
    builtin test "$1" "$real"
}
"""


@posix_only
def test_play_spelling_on_a_case_insensitive_volume(env, tmp_path):
    # a case-blind comparison (or a plain -e of the wrong spelling) passes l_dev and golmok/maps on APFS; with
    # the emulated volume it is caught on a case-sensitive volume too
    _umap(env, "Golmok/Maps/L_Dev")
    bash_env = tmp_path / "nocase.sh"
    bash_env.write_text(NOCASE_BASH_ENV.replace("@ROOT@", "'" + str(env.content) + "'"), encoding="utf-8")
    check = f'[ -f "{env.content}/golmok/maps/l_dev.umap" ] && [ -d "{env.content}/GOLMOK" ] && echo on'
    probe = subprocess.run(
        ["bash", "-c", check],
        env={**env.env, "BASH_ENV": str(bash_env)},
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert (probe.returncode, probe.stdout, probe.stderr) == (0, "on\n", ""), probe
    maps = env.content / "Golmok" / "Maps"
    cases = (
        ("l_dev", f"play: map not found: /Game/Golmok/Maps/l_dev (no {maps}/l_dev.umap)"),
        ("L_DEV", f"play: map not found: /Game/Golmok/Maps/L_DEV (no {maps}/L_DEV.umap)"),
        (
            "/Game/golmok/maps/L_Dev",
            f"play: map not found: /Game/golmok/maps/L_Dev (no {env.content}/golmok/maps/L_Dev.umap)",
        ),
    )
    for name, message in cases:
        result = env.run("play.sh", name, BASH_ENV=str(bash_env))
        assert (result.returncode, result.stderr, result.stdout) == (1, message + "\n", ""), name
    assert env.calls() == []
    good = env.run("play.sh", "L_Dev", BASH_ENV=str(bash_env))
    assert good.returncode == 0, good.stderr
    assert env.calls()[-1]["argv"] == _play_argv(env, "/Game/Golmok/Maps/L_Dev")


# --- import-basemap.sh (J-49): the basemap level re-created headlessly through UnrealEditor-Cmd ---
#
# The engine stub records its argv and the two GOLMOK_BASEMAP_* variables, then runs the generated Python
# script against a fake golmok.basemap_import whose run() records its arguments: what the importer gets.
# GOLMOK_TIMEOUT_BIN points at a stub `timeout` (records its argv, exit 124 after the limit), so the tests
# do not depend on /usr/bin/timeout being there.

IMPORT_STUB = """
import json, os, sys, time, types
from pathlib import Path

if os.environ.get("FAKE_IGNORE_TERM"):
    import signal
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
null, fd0 = os.stat(os.devnull), os.fstat(0)
try:
    fd3 = bool(os.fstat(3))
except OSError:
    fd3 = False
entry = {"exe": sys.argv[0], "argv": sys.argv[1:], "folder": os.environ.get("GOLMOK_BASEMAP_FOLDER"),
         "level": os.environ.get("GOLMOK_BASEMAP_LEVEL"), "pid": os.getpid(),
         "spawn": os.environ.get("GOLMOK_BASEMAP_SPAWN"),
         "stdin_null": (fd0.st_dev, fd0.st_ino) == (null.st_dev, null.st_ino), "fd3_open": fd3}
script = [a.split("=", 1)[1] for a in sys.argv[1:] if a.startswith("-ExecutePythonScript=")]
if script:
    entry["script"] = script[0]
    entry["text"] = Path(script[0]).read_text(encoding="utf-8")
    calls = []
    golmok = types.ModuleType("golmok")
    golmok.basemap_import = types.ModuleType("golmok.basemap_import")
    golmok.basemap_import.run = lambda *args, **kwargs: calls.append([list(args), kwargs])
    sys.modules.update({"golmok": golmok, "golmok.basemap_import": golmok.basemap_import})
    exec(compile(entry["text"], script[0], "exec"), {"__name__": "__main__"})
    entry["run"] = calls
with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps(entry) + "\\n")
print(os.environ.get("FAKE_STDOUT", "LogPython: Display: noise"))
if os.environ.get("FAKE_KILL_SELF"):
    os.kill(os.getpid(), 9)
time.sleep(float(os.environ.get("FAKE_SLEEP", "0")))
sys.exit(int(os.environ.get("FAKE_RC", "0")))
"""
TIMEOUT_STUB = """
import json, os, signal, subprocess, sys, time

args = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"exe": sys.argv[0], "argv": args}) + "\\n")
grace = None
if args[0] == "-k":
    grace, args = float(args[1]), args[2:]
os.setpgid(0, 0)  # like macOS /usr/bin/timeout without --foreground: the terminal's Ctrl-C does not reach it
got = []
for signo in (signal.SIGINT, signal.SIGTERM):
    signal.signal(signo, lambda signo, frame: got.append(signo))
child = subprocess.Popen(args[1:])
deadline, kill_at, timed_out = time.monotonic() + float(args[0]), None, False
while child.poll() is None:
    now = time.monotonic()
    if kill_at is None and (got or now >= deadline):
        timed_out = not got
        child.send_signal(got[0] if got else signal.SIGTERM)  # a signal it gets is passed on, as macOS does
        extra = float(os.environ.get("FAKE_K_EXTRA", "0"))  # J-49d: a -k later than the script's own loop
        kill_at = now + grace + extra if grace is not None else float("inf")
    elif kill_at is not None and now >= kill_at:
        os.killpg(0, signal.SIGKILL)  # macOS: -k sends SIGKILL to timeout's group, itself too (exit 137)
    time.sleep(0.02)
sys.exit(124 if timed_out else child.returncode if child.returncode >= 0 else 128 - child.returncode)
"""
HEADLESS = ["-nullrhi", "-unattended", "-stdout"]
DRY_SCRIPT = "-ExecutePythonScript=TEMP/import_basemap.py"
DRY_HEAD = (
    "import-basemap: dry run - nothing run or written; the command"
    " (TEMP is a temporary folder made at run time):"
)
NEW_LEVEL = "no .umap yet: the importer creates it with the dev-level lighting"
OLD_LEVEL = "its .umap exists: the importer opens it and replaces the actors in Basemap/yeonnam"
BASEMAP_LEVEL = "/Game/Golmok/Maps/L_Basemap_Yeonnam"
FOUND = "LogPython: Basemap {}: <n> actors placed. Attribution: ..."
LEVEL_RULE = (
    "import-basemap: --level must be /Game/Golmok/Maps/<name>, the name a letter then letters, digits or _"
)
NO_AREA = (
    "import-basemap: give --level for the folder '{}' - the default /Game/Golmok/Maps/L_Basemap_Yeonnam is"
    " only for a folder named yeonnam (manifest.json names no area; the importer uses the folder name)"
)
WARNING = (
    "import-basemap: warning - the engine exited 0 but its log has no importer line: the import may have done"
    " nothing (or -stdout lacks the LogPython lines - see the editor log)"
)
AREA_RULE = (
    "import-basemap: the folder name '{}' cannot be the area name (/Game/Golmok/Basemap/<area>): use letters,"
    " digits, _ or -, at most 64"
)


@pytest.fixture
def import_env(tmp_path):
    e = Env(tmp_path, "my golmok")
    mac = e.engine / "Engine" / "Binaries" / "Mac"
    _stub(mac / "UnrealEditor-Cmd", f"#!{sys.executable}\n{IMPORT_STUB}")
    _stub(e.bin / "fake-timeout", f"#!{sys.executable}\n{TIMEOUT_STUB}")
    e.cmd = str(mac / "UnrealEditor-Cmd")
    e.timeout = str(e.bin / "fake-timeout")
    e.tmp = tmp_path / "tmp"
    e.tmp.mkdir()
    e.env.update(GOLMOK_TIMEOUT_BIN=e.timeout, TMPDIR=str(e.tmp))
    e.saved = e.repo / "unreal" / "Golmok" / "Saved"
    golmok = REPO / "unreal" / "Golmok" / "Content" / "Python" / "golmok"
    for name in ("__init__.py", "_pure.py"):  # J-53: the --spawn check imports golmok._pure
        shutil.copy2(golmok / name, e.content / "Python" / "golmok" / name)
    return e


def _manifest(tiles: int = 2) -> dict:
    """What the importer reads (J-49b checks it first): origin, attribution, and per tile id and bboxes."""
    box = [[-60.0, -60.0, 20.0], [60.0, 60.0, 45.5]]
    rows = [
        {"id": f"0_{k}", "terrain": f"tiles/t_0_{k}.glb", "buildings": f"tiles/b_{k}.glb",
         "terrain_bbox_enu": box, "buildings_bbox_enu": box}
        for k in range(tiles)
    ]  # fmt: skip
    origin = {"lat": 37.56, "lon": 126.923, "height_ellipsoidal": 60.4}
    return {"format": "golmok-basemap/1", "origin": origin, "attribution": ["a", "b"], "tiles": rows}


def _basemap(folder: Path, tiles: int = 2, files: int | None = None, manifest: str | None = None) -> Path:
    """files None writes every tile file of _manifest(tiles) (J-49c: the check wants them all); k only the
    terrain files of the first k tiles."""
    (folder / "tiles").mkdir(parents=True)
    text = json.dumps(_manifest(tiles)) if manifest is None else manifest
    (folder / "manifest.json").write_text(text, encoding="utf-8")
    listed = [row[kind] for row in _manifest(tiles)["tiles"] for kind in ("terrain", "buildings")]
    for name in listed if files is None else listed[0 : 2 * files : 2]:
        (folder / name).write_bytes(b"glTF")
    return folder


def _last(result: subprocess.CompletedProcess) -> tuple[str, str]:
    """The log path and the found word of the last line."""
    pattern = (
        r"import-basemap: engine exit \d+; log (\S.*\.log) - success only if it has the importer's line "
    )
    match = re.fullmatch(pattern + r'"(.*)" \(found: (yes|no)\)', result.stdout.splitlines()[-1])
    assert match, result.stdout
    return match.group(1), match.group(2) + " " + match.group(3)


def _words(line: str) -> list[str]:
    """The printed command line as bash reads it back (the dry run quotes with printf %q)."""
    argv = ["bash", "-c", 'eval "set -- $1"; printf "%s\\0" "$@"', "_", line]
    out = subprocess.run(argv, capture_output=True, text=True, check=True, timeout=60).stdout
    return out.split("\0")[:-1]


@posix_only
def test_import_basemap_runs_the_importer_headless(import_env):
    env = import_env
    folder = _basemap(env.root / "basemap out" / "yeonnam")
    result = env.run("import-basemap.sh", str(folder))
    assert result.returncode == 0, result.stderr
    limit, call = env.calls()
    assert limit["exe"] == env.timeout and limit["argv"][:5] == ["-k", "30", "3600", env.cmd, env.project]
    script = call["script"]
    assert call["exe"] == env.cmd and limit["argv"][4:] == call["argv"]
    assert call["argv"] == [env.project, f"-ExecutePythonScript={script}", *HEADLESS]
    assert (call["folder"], call["level"]) == (str(folder), BASEMAP_LEVEL)
    assert call["run"] == [[[str(folder)], {"level": BASEMAP_LEVEL}]]
    assert str(folder) not in call["text"] and Path(script).name == "import_basemap.py"
    assert Path(script).parent.parent == env.tmp and list(env.tmp.iterdir()) == []  # removed at exit
    lines = result.stdout.splitlines()
    assert (
        lines[0]
        == f"import-basemap: folder {folder} (area yeonnam: 2 tiles in manifest.json, 4 tile files present)"
    )
    assert lines[1] == f"import-basemap: level {BASEMAP_LEVEL} ({NEW_LEVEL})"
    log, found = _last(result)
    assert found == FOUND.format("yeonnam") + " no"
    assert Path(log).parent == env.saved / "Golmok" / "import-basemap"
    assert Path(log).read_text(encoding="utf-8") == "LogPython: Display: noise\n"
    _umap(env, "Golmok/Maps/L_Basemap_Yeonnam")
    line = "[2026.12.01-12.54.39:732][  2]LogPython: Basemap yeonnam: 128 actors placed. Attribution: a / b"
    again = env.run("import-basemap.sh", f"{folder}/", FAKE_STDOUT=line)
    assert again.returncode == 0 and _last(again)[1] == FOUND.format("yeonnam") + " yes"
    assert f"import-basemap: level {BASEMAP_LEVEL} ({OLD_LEVEL})" in again.stdout.splitlines()
    assert env.calls()[-1]["run"] == [[[str(folder)], {"level": BASEMAP_LEVEL}]]
    # Without timeout (the fake one, a Python Popen, closes fds itself) the engine is the script's own child.
    alone = {**env.env, "GOLMOK_TIMEOUT_BIN": str(env.root / "no-timeout")}
    piped = subprocess.run(
        ["bash", str(env.repo / "tools" / "ue" / "import-basemap.sh"), str(folder)], env=alone, input="x\n",
        capture_output=True, text=True, timeout=60,
    )  # fmt: skip
    assert piped.returncode == 0 and env.calls()[-1]["stdin_null"] is True, piped.stderr  # R288 m24
    assert env.calls()[-1]["fd3_open"] is False  # the stop messages' fd 3 stays in the script


@posix_only
def test_import_basemap_passes_odd_paths_through_the_environment(import_env):
    env = import_env
    odd = _basemap(env.root / "out 'a\" $HOME `id` \\x;" / "yeonnam")
    seoul = _basemap(env.root / "basemap $1 'b'" / "seoul")  # J-49b: the area name itself must be plain
    level = "/Game/Golmok/Maps/L_Seoul_2"

    def saved() -> list[Path]:
        return sorted(env.saved.rglob("*")) if env.saved.exists() else []

    for folder, args, want in ((odd, (), BASEMAP_LEVEL), (seoul, ("--level", level), level)):
        before = saved()
        dry = env.run("import-basemap.sh", str(folder), *args, "--dry-run")
        assert dry.returncode == 0 and env.calls() == [], dry.stderr
        assert dry.stdout.splitlines()[-2] == DRY_HEAD
        words = [f"GOLMOK_BASEMAP_FOLDER={folder}", f"GOLMOK_BASEMAP_LEVEL={want}"]
        words += [env.timeout, "-k", "30", "3600"]
        assert _words(dry.stdout.splitlines()[-1]) == [*words, env.cmd, env.project, DRY_SCRIPT, *HEADLESS]
        assert saved() == before and list(env.tmp.iterdir()) == []
        result = env.run("import-basemap.sh", str(folder), *args)
        assert result.returncode == 0, result.stderr
        assert env.calls()[-1]["run"] == [[[str(folder)], {"level": want}]]
        assert _last(result)[1] == FOUND.format(folder.name) + " no"
        env.log.unlink()
    inside = _basemap(env.repo / "yeonnam")
    rel = env.run_relative("import-basemap.sh", "yeonnam", "--dry-run", CDPATH=str(odd.parent))
    assert rel.returncode == 0 and rel.stdout.splitlines()[0].startswith(f"import-basemap: folder {inside} (")


@posix_only
def test_import_basemap_refuses_bad_arguments(import_env):
    env = import_env
    b = env.root / "b"
    good = _basemap(b / "yeonnam")
    upper = _basemap(env.root / "c" / "Yeonnam")
    empty = _basemap(b / "empty", tiles=0, files=0)
    nofiles = _basemap(b / "nofiles", files=0)
    bare_tiles = _manifest()
    for row in bare_tiles["tiles"]:
        row.update(terrain="", buildings=None)
    nothing = _basemap(b / "nothing", manifest=json.dumps(bare_tiles))
    broken = _basemap(b / "broken", manifest='{"tiles": [')
    (b / "bare").mkdir()
    (b / "file.txt").write_text("x", encoding="utf-8")
    seconds = "import-basemap: --timeout must be whole seconds from 1 to 999999"
    cases = (
        ((), "import-basemap: give the basemap build folder (see --help)"),
        ((str(good), str(good)), f"import-basemap: unexpected argument {good}"),
        (("--bogus",), "import-basemap: unknown option --bogus"),
        ((str(good), "--level"), "import-basemap: --level needs a value"),
        ((str(good), "--timeout"), "import-basemap: --timeout needs a value"),
        ((str(good), "--timeout", "0"), f"{seconds} (got '0')"),
        ((str(good), "--timeout=1m"), f"{seconds} (got '1m')"),
        ((str(good), "--level", "L_Dev"), f"{LEVEL_RULE} (got 'L_Dev')"),
        ((str(good), "--level=/Game/Golmok/Maps/Sub/L_X"), f"{LEVEL_RULE} (got '/Game/Golmok/Maps/Sub/L_X')"),
        (
            (str(good), "--level", "/Game/Golmok/Maps/L_X.L_X"),
            f"{LEVEL_RULE} (got '/Game/Golmok/Maps/L_X.L_X')",
        ),
        ((str(good), "--level", "/game/golmok/maps/L_X"), f"{LEVEL_RULE} (got '/game/golmok/maps/L_X')"),
        ((str(good), "--level", '/Game/Golmok/Maps/L")'), f"{LEVEL_RULE} (got '/Game/Golmok/Maps/L\")')"),
        ((str(b / "none"),), f"import-basemap: not a folder: {b / 'none'}"),
        ((str(b / "file.txt"),), f"import-basemap: not a folder: {b / 'file.txt'}"),
        ((str(b / "bare"),), f"import-basemap: no manifest.json in {b / 'bare'}"),
        ((str(broken),), f"import-basemap: manifest.json is not readable JSON (JSONDecodeError) ({broken})"),
        ((str(empty),), f"import-basemap: manifest.json lists no tiles ({empty})"),
        (
            (str(nofiles),),
            "import-basemap: manifest.json tile 0_0 lists terrain tiles/t_0_0.glb, which is not in the"
            f" folder ({nofiles})",
        ),
        ((str(nothing),), f"import-basemap: manifest.json lists no tile files ({nothing})"),
        ((str(_basemap(b / "seoul")),), NO_AREA.format("seoul")),
        ((str(upper), "--dry-run"), NO_AREA.format("Yeonnam")),
    )
    for args, message in cases:
        result = env.run("import-basemap.sh", *args)
        assert result.returncode == 1 and result.stderr == message + "\n", (args, result.stderr)
        assert result.stdout == "", args
    assert env.calls() == [] and not env.saved.exists() and list(env.tmp.iterdir()) == []


@posix_only
def test_import_basemap_exit_code_time_limit_and_log_line(import_env):
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    failed = env.run("import-basemap.sh", folder, FAKE_RC="3")
    assert failed.returncode == 3 and failed.stdout.splitlines()[-1].startswith(
        "import-basemap: engine exit 3; "
    )
    other = env.run(
        "import-basemap.sh", folder, FAKE_STDOUT="LogPython: Basemap seoul: 3 actors placed. Attribution: a"
    )
    assert other.returncode == 0 and _last(other)[1] == FOUND.format("yeonnam") + " no"
    slow = env.run("import-basemap.sh", folder, "--timeout", "1", FAKE_SLEEP="20")
    assert (
        slow.returncode == 124 and "import-basemap: the time limit (1 s) stopped the engine\n" in slow.stderr
    )
    assert env.calls()[-2]["argv"][:4] == ["-k", "30", "1", env.cmd] and list(env.tmp.iterdir()) == []
    nowhere = str(env.root / "no-timeout")
    free = env.run("import-basemap.sh", folder, GOLMOK_TIMEOUT_BIN=nowhere)
    assert (
        free.returncode == 0
        and free.stderr == f"import-basemap: no {nowhere} - the engine runs without a time limit\n{WARNING}\n"
    )
    assert env.calls()[-1]["exe"] == env.cmd and env.calls()[-1]["argv"][0] == env.project
    spaced = env.root / "tmp space"
    spaced.mkdir()
    refused = env.run("import-basemap.sh", folder, TMPDIR=str(spaced))
    assert refused.returncode == 1 and refused.stderr.startswith(
        f"import-basemap: the temporary folder has a space ({spaced}/"
    )
    assert list(spaced.iterdir()) == [] and len(env.calls()) == 7


@posix_only
def test_import_basemap_help(import_env):
    for flag in ("--help", "-h"):
        result = import_env.run("import-basemap.sh", flag)
        assert result.returncode == 0 and result.stderr == "", flag
        lines = result.stdout.splitlines()
        assert lines[0].startswith("Re-create a basemap level headlessly: golmok.basemap_import.run("), flag
        assert lines[2].startswith("Usage: ./tools/ue/import-basemap.sh <basemap build folder> [--level "), (
            flag
        )
        assert lines[-1].startswith("An editor that has the same level open can conflict with the save"), flag
        text = " ".join(lines)  # J-49d (R297): the header says both
        assert "Without timeout both signals go to the engine's pid only: its child processes get none." in (
            text
        ), flag
        assert "(2>&1 | tee log, then Ctrl-C or a closed terminal): the stop ignores SIGPIPE." in text, flag
    assert import_env.calls() == []


def _engine_pid(env: Env) -> int:
    """The pid the fake engine wrote to FAKE_LOG before it went to sleep."""
    for _ in range(400):
        pids = [call["pid"] for call in env.calls() if "pid" in call]
        if pids:
            return pids[-1]
        time.sleep(0.05)
    raise AssertionError("the fake engine did not start")


def _default_sigint() -> None:
    """In the child before exec: SIGINT, SIGTERM, SIGHUP and SIGQUIT back to their defaults. A shell that
    starts with one ignored (anything launched with & from a script, nohup) cannot trap it, so the test would
    not see what a terminal does."""
    for signo in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
        signal.signal(signo, signal.SIG_DFL)


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


@posix_only
def test_import_basemap_ctrl_c_and_sigterm_stop_the_engine(import_env):
    # R282: timeout runs the engine in its own process group, so the terminal's Ctrl-C reached only the
    # script and the engine ran on. Each run starts the script in a new session: SIGINT goes to that whole
    # process group (what the terminal does), SIGTERM to the script only; with the fake timeout and without.
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    script = str(env.repo / "tools" / "ue" / "import-basemap.sh")
    nowhere = str(env.root / "no-timeout")
    runs = (
        (env.timeout, signal.SIGINT, 130),
        (env.timeout, signal.SIGTERM, 143),
        (nowhere, signal.SIGINT, 130),
        (nowhere, signal.SIGTERM, 143),
        (env.timeout, signal.SIGHUP, 129),  # J-49c (R288): closing the terminal
        (env.timeout, signal.SIGQUIT, 131),
        (nowhere, signal.SIGHUP, 129),
    )
    for limit, signo, code in runs:
        env.log.unlink(missing_ok=True)
        full = {**env.env, "GOLMOK_TIMEOUT_BIN": limit, "FAKE_SLEEP": "60"}
        run = subprocess.Popen(
            ["bash", script, folder], env=full, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            start_new_session=True, preexec_fn=_default_sigint,
        )  # fmt: skip
        engine = None
        try:
            engine = _engine_pid(env)
            if signo != signal.SIGTERM:  # the terminal signals the whole foreground process group
                os.killpg(run.pid, signo)
            else:
                run.send_signal(signo)
            sent = time.monotonic()
            out, err = run.communicate(timeout=15)
            took = time.monotonic() - sent
        finally:
            if run.poll() is None:
                os.killpg(run.pid, signal.SIGKILL)
                run.wait()
            left = engine is not None and _alive(engine)
            if left:
                os.kill(engine, signal.SIGKILL)
        name = signo.name
        assert not left, (limit, name, err)
        assert run.returncode == code and took < 5, (limit, name, run.returncode, took, err)
        assert f"import-basemap: {name} - stopping the engine (SIGTERM to pid " in err, (limit, name, err)
        assert list(env.tmp.iterdir()) == [], (limit, name)
        assert "engine exit" not in out, (limit, name)


@posix_only
def test_import_basemap_warns_when_the_engine_exits_0_without_the_success_line(import_env):
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    quiet = env.run("import-basemap.sh", folder)
    assert quiet.returncode == 0 and quiet.stderr == WARNING + "\n"
    assert _last(quiet)[1] == FOUND.format("yeonnam") + " no"
    line = "LogPython: Basemap yeonnam: 2 actors placed. Attribution: a / b"
    good = env.run("import-basemap.sh", folder, FAKE_STDOUT=line)
    assert good.returncode == 0 and good.stderr == "" and _last(good)[1] == FOUND.format("yeonnam") + " yes"
    failed = env.run("import-basemap.sh", folder, FAKE_RC="2")
    assert failed.returncode == 2 and failed.stderr == ""


@posix_only
def test_import_basemap_checks_the_manifest_and_the_area_name(import_env):
    env = import_env
    b = env.root / "b"

    def broken(name: str, change) -> Path:
        manifest = _manifest()
        change(manifest)
        return _basemap(b / name, manifest=json.dumps(manifest))

    origin = "has no origin with numbers lat, lon and height_ellipsoidal"
    attribution = "has no attribution list of strings"
    box = "_bbox_enu (two points of three numbers)"
    t0, t1 = f"tile 0_0 has no terrain{box}", f"tile 0_1 has no buildings{box}"
    cases = (
        (broken("o1", lambda m: m.pop("origin")), origin),
        (broken("o2", lambda m: m["origin"].update(lat="37.5")), origin),
        (broken("o3", lambda m: m["origin"].pop("height_ellipsoidal")), origin),
        (broken("o4", lambda m: m["origin"].update(lon=True)), origin),
        (broken("a1", lambda m: m.pop("attribution")), attribution),
        (broken("a2", lambda m: m.update(attribution="a")), attribution),
        (broken("a3", lambda m: m.update(attribution=["a", 3])), attribution),
        (broken("i1", lambda m: m["tiles"][1].pop("id")), "tile 1 has no id"),
        (broken("i2", lambda m: m["tiles"][0].update(id="")), "tile 0 has no id"),
        (broken("i3", lambda m: m["tiles"].append(5)), "tile 2 has no id"),
        (broken("x1", lambda m: m["tiles"][1].pop("buildings_bbox_enu")), t1),
        (broken("x2", lambda m: m["tiles"][0].update(terrain_bbox_enu=[[0, 0], [1, 1]])), t0),
        (broken("x3", lambda m: m["tiles"][0].update(terrain_bbox_enu=[[0, 0, 0]])), t0),
    )
    for folder, message in cases:
        result = env.run("import-basemap.sh", str(folder), "--level", "/Game/Golmok/Maps/L_X")
        want = f"import-basemap: manifest.json {message} ({folder})\n"
        assert result.returncode == 1 and result.stdout == "", folder
        assert result.stderr == want, (folder, result.stderr)
    odd = ("seoul $1", "서울", "a" * 65, "x.y")
    for name in odd:
        folder = _basemap(b / "names" / name)
        result = env.run("import-basemap.sh", str(folder), "--level", "/Game/Golmok/Maps/L_X", "--dry-run")
        assert result.returncode == 1 and result.stdout == "", name
        assert result.stderr == AREA_RULE.format(name) + "\n", (name, result.stderr)
    assert env.calls() == [] and not env.saved.exists() and list(env.tmp.iterdir()) == []
    plain = broken("p1", lambda m: m["tiles"][0].update(buildings="", buildings_bbox_enu=None))
    long_name = _basemap(b / "names" / ("A-z_" * 16))
    for folder in (plain, long_name):
        result = env.run("import-basemap.sh", str(folder), "--level", "/Game/Golmok/Maps/L_X", "--dry-run")
        assert result.returncode == 0, (folder, result.stderr)


@posix_only
def test_import_basemap_level_once_and_double_dash(import_env):
    env = import_env
    good = _basemap(env.root / "b" / "yeonnam")
    dash = _basemap(env.repo / "-yeonnam")
    level, other = "/Game/Golmok/Maps/L_X", "/Game/Golmok/Maps/L_Y"
    cases = (
        ((str(good), "--level", level, "--level", level), "import-basemap: --level given twice"),
        ((str(good), f"--level={level}", "--level", other), "import-basemap: --level given twice"),
        (("--", str(good), str(good)), f"import-basemap: unexpected argument {good}"),
        ((str(good), "--", str(good)), f"import-basemap: unexpected argument {good}"),
        (("--level", level, "--", "--dry-run"), "import-basemap: not a folder: --dry-run"),
    )
    for args, message in cases:
        result = env.run("import-basemap.sh", *args)
        assert result.returncode == 1 and result.stderr == message + "\n", (args, result.stderr)
        assert result.stdout == "", args
    bare = env.run_relative("import-basemap.sh", "--level", level, "--dry-run", "-yeonnam")
    assert bare.returncode == 1 and bare.stderr == "import-basemap: unknown option -yeonnam\n"
    ended = env.run_relative("import-basemap.sh", "--level", level, "--dry-run", "--", "-yeonnam")
    assert ended.returncode == 0, ended.stderr
    assert ended.stdout.splitlines()[0].startswith(f"import-basemap: folder {dash} (area -yeonnam: 2 tiles")
    assert env.calls() == [] and list(env.tmp.iterdir()) == []


def _start(env: Env, *args: str, **extra: str) -> tuple[subprocess.Popen, int]:
    """The script in a new session (as from a terminal) and the fake engine's pid."""
    env.log.unlink(missing_ok=True)
    run = subprocess.Popen(
        ["bash", str(env.repo / "tools" / "ue" / "import-basemap.sh"), *args], env={**env.env, **extra},
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True,
        preexec_fn=_default_sigint,
    )  # fmt: skip
    return run, _engine_pid(env)


def _finish(run: subprocess.Popen, engine: int, seconds: float) -> tuple[str, str, bool]:
    """stdout and stderr of the script, and whether the engine was still alive when the script ended."""
    try:
        out, err = run.communicate(timeout=seconds)
    finally:
        if run.poll() is None:
            os.killpg(run.pid, signal.SIGKILL)
            run.wait()
        left = _alive(engine)
        if left:
            os.kill(engine, signal.SIGKILL)
    return out, err, left


@posix_only
def test_import_basemap_time_limit_with_sigkill_still_reports_124(import_env):
    # R288: an engine that ignores SIGTERM made timeout -k end by SIGKILL; the script exited 137 with bash's
    # "Killed: 9" line and no time-limit message. Now: 124 and the message; 137 before the limit stays 137.
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    begin = time.monotonic()
    run, engine = _start(env, folder, "--timeout", "1", FAKE_IGNORE_TERM="1", FAKE_SLEEP="30",
                         GOLMOK_IMPORT_TEST_GRACE="1")  # fmt: skip
    out, err, left = _finish(run, engine, 20)
    assert not left and run.returncode == 124 and time.monotonic() - begin < 10, (run.returncode, err)
    limit = "import-basemap: the time limit (1 s) stopped the engine"
    assert err == limit + " (it did not end on SIGTERM: SIGKILL 1 s later)\n", err
    assert env.calls()[0]["argv"][:3] == ["-k", "1", "1"] and out.splitlines()[-1].startswith(
        "import-basemap: engine exit 124; "
    )
    killed = env.run("import-basemap.sh", folder, "--timeout", "60", FAKE_KILL_SELF="1")
    assert killed.returncode == 137 and killed.stderr == "", killed.stderr
    assert killed.stdout.splitlines()[-1].startswith("import-basemap: engine exit 137; ")
    assert list(env.tmp.iterdir()) == []


@posix_only
def test_import_basemap_without_timeout_kills_an_engine_that_ignores_sigterm(import_env):
    # R288: without /usr/bin/timeout nothing sent SIGKILL, so the script waited for ever.
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    nowhere = str(env.root / "no-timeout")
    run, engine = _start(env, folder, GOLMOK_TIMEOUT_BIN=nowhere, FAKE_IGNORE_TERM="1", FAKE_SLEEP="60",
                         GOLMOK_IMPORT_TEST_GRACE="1")  # fmt: skip
    run.send_signal(signal.SIGTERM)
    sent = time.monotonic()
    out, err, left = _finish(run, engine, 15)
    took = time.monotonic() - sent
    assert not left and run.returncode == 143 and 0.9 < took < 5, (run.returncode, took, err)
    assert err.splitlines()[1:] == [
        f"import-basemap: SIGTERM - stopping the engine (SIGTERM to pid {engine}) and waiting for it",
        f"import-basemap: the engine is still running after 1 s - SIGKILL to pid {engine}",
    ], err
    assert out.splitlines()[
        -1
    ] == "import-basemap: running the importer headless; the engine output goes to " + str(
        sorted((env.saved / "Golmok" / "import-basemap").iterdir())[-1]
    )
    assert list(env.tmp.iterdir()) == []


@posix_only
def test_import_basemap_second_signal_waits_for_the_first_stop(import_env):
    # R288 m16: a second signal while the engine is being stopped does not start a second stop.
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    run, engine = _start(env, folder, FAKE_IGNORE_TERM="1", FAKE_SLEEP="60", GOLMOK_IMPORT_TEST_GRACE="2")
    os.killpg(run.pid, signal.SIGINT)
    sent = time.monotonic()
    time.sleep(0.5)
    run.send_signal(signal.SIGTERM)
    out, err, left = _finish(run, engine, 15)
    took = time.monotonic() - sent
    assert not left and run.returncode == 130 and 1.5 < took < 8, (run.returncode, took, err)
    assert err.count("stopping the engine") == 1 and "SIGTERM - stopping" not in err, err
    assert list(env.tmp.iterdir()) == []


@posix_only
def test_import_basemap_signal_before_the_pid_is_recorded(import_env):
    # R288: a signal between starting the engine and Child=$! found no pid and left the engine running.
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    run, engine = _start(env, folder, FAKE_SLEEP="60", GOLMOK_IMPORT_TEST_START_PAUSE="2")
    run.send_signal(signal.SIGTERM)
    out, err, left = _finish(run, engine, 15)
    assert not left and run.returncode == 143, (run.returncode, err)
    assert re.fullmatch(
        r"import-basemap: SIGTERM - stopping the engine \(SIGTERM to pid \d+\) and waiting for it\n", err
    )
    bad = env.run("import-basemap.sh", folder, GOLMOK_IMPORT_TEST_START_PAUSE="10")
    assert bad.returncode == 1 and bad.stderr == (
        "import-basemap: GOLMOK_IMPORT_TEST_START_PAUSE is for tests only and must be 1 to 9\n"
    )
    grace = env.run("import-basemap.sh", folder, GOLMOK_IMPORT_TEST_GRACE="0")
    assert grace.returncode == 1 and grace.stderr == (
        "import-basemap: GOLMOK_IMPORT_TEST_GRACE is for tests only and must be 1 to 9\n"
    )
    assert list(env.tmp.iterdir()) == []


@posix_only
def test_import_basemap_stops_the_engine_when_the_output_pipe_is_gone(import_env):
    # R297: with stdout and stderr in a pipe whose reader is gone (`2>&1 | tee x.log`, then Ctrl-C or a
    # closed terminal - tee dies too) the stop's first echo raised SIGPIPE: bash died (-13) before it sent
    # SIGTERM and the engine ran on. The read end is closed once the engine runs, then the signal comes.
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    script = str(env.repo / "tools" / "ue" / "import-basemap.sh")
    nowhere = str(env.root / "no-timeout")
    runs = (
        (env.timeout, signal.SIGHUP, 129),  # the whole process group, as a closed terminal does
        (env.timeout, signal.SIGINT, 130),
        (nowhere, signal.SIGTERM, 143),  # the script only: without timeout the engine is in its group
    )
    for limit, signo, code in runs:
        env.log.unlink(missing_ok=True)
        read_end, write_end = os.pipe()
        full = {**env.env, "GOLMOK_TIMEOUT_BIN": limit, "FAKE_SLEEP": "60"}
        try:
            run = subprocess.Popen(
                ["bash", script, folder], env=full, stdout=write_end, stderr=write_end,
                start_new_session=True, preexec_fn=_default_sigint,
            )  # fmt: skip
        finally:
            os.close(write_end)
        engine, rc = None, None
        try:
            engine = _engine_pid(env)
            os.close(read_end)
            read_end = -1
            if signo == signal.SIGTERM:
                run.send_signal(signo)
            else:
                os.killpg(run.pid, signo)
            rc = run.wait(timeout=15)
        finally:
            if read_end != -1:
                os.close(read_end)
            if run.poll() is None:
                os.killpg(run.pid, signal.SIGKILL)
                run.wait()
            left = engine is not None and _alive(engine)
            if left:
                os.kill(engine, signal.SIGKILL)
        assert not left and rc == code, (limit, signo.name, rc)
        assert list(env.tmp.iterdir()) == [], (limit, signo.name)


@posix_only
def test_import_basemap_a_second_hup_or_quit_does_not_restart_the_stop(import_env):
    # R297 M18: a second SIGINT or SIGTERM had a test (R288 m16), a second SIGHUP or SIGQUIT had none - a stop
    # that ignores only INT and TERM starts again on them (a second message and another exit code).
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    for first, second, code in ((signal.SIGTERM, signal.SIGHUP, 143), (signal.SIGINT, signal.SIGQUIT, 130)):
        run, engine = _start(env, folder, FAKE_IGNORE_TERM="1", FAKE_SLEEP="60", GOLMOK_IMPORT_TEST_GRACE="2")
        if first == signal.SIGINT:
            os.killpg(run.pid, first)
        else:
            run.send_signal(first)
        time.sleep(0.5)
        run.send_signal(second)
        out, err, left = _finish(run, engine, 15)
        assert not left and run.returncode == code, (first.name, second.name, run.returncode, err)
        once = err.count("stopping the engine") == 1 and f"{second.name} - stopping" not in err
        assert once, (second.name, err)
        assert list(env.tmp.iterdir()) == [], second.name


@posix_only
def test_import_basemap_leaves_the_sigkill_to_timeout(import_env):
    # R297 M21: with timeout the child the script knows is timeout itself. Its own SIGKILL loop would kill
    # timeout and leave an engine that ignores SIGTERM running; here the fake timeout sends its -k 3 s after
    # its grace (FAKE_K_EXTRA), later than such a loop would.
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    run, engine = _start(env, folder, FAKE_IGNORE_TERM="1", FAKE_SLEEP="60", GOLMOK_IMPORT_TEST_GRACE="1",
                         FAKE_K_EXTRA="3")  # fmt: skip
    run.send_signal(signal.SIGTERM)
    sent = time.monotonic()
    out, err, left = _finish(run, engine, 20)
    took = time.monotonic() - sent
    assert not left and run.returncode == 143 and 3.5 < took < 12, (run.returncode, took, err)
    assert re.fullmatch(
        r"import-basemap: SIGTERM - stopping the engine \(SIGTERM to pid \d+\) and waiting for it\n", err
    ), err
    assert list(env.tmp.iterdir()) == []


SPAWN_RULE = (
    "import-basemap: --spawn must be LAT,LON or LAT,LON,HEADING in decimal degrees,"
    " for example 37.5605,126.9236,45"
)
SPAWN_RANGE = "import-basemap: spawn {}: lat must be -90..90 and lon -180..180 (lat first)"


@posix_only
def test_import_basemap_spawn_goes_to_the_importer(import_env):
    # J-53: --spawn reaches basemap_import.run(spawn=...) through GOLMOK_BASEMAP_SPAWN, after the importer's
    # own rule (golmok._pure.spawn_level_cm) checked it against manifest.json (origin 37.56, 126.923; +-60 m)
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    where = "east {} m, north {} m of the area origin, yaw {}"
    runs = (
        (("--spawn", "37.5603,126.9233,45"), [37.5603, 126.9233, 45.0], where.format(27, 33, 315)),
        (("--spawn=37.5597,126.9227",), [37.5597, 126.9227], where.format(-27, -33, 270)),
    )
    for args, spawn, at in runs:
        value = args[-1].split("=")[-1]
        result = env.run("import-basemap.sh", folder, *args)
        assert result.returncode == 0, result.stderr
        call = env.calls()[-1]
        assert call["run"] == [[[folder], {"level": BASEMAP_LEVEL, "spawn": spawn}]]
        assert call["spawn"] == value and value not in call["text"]
        tail = " (the PlayerStart goes on the terrain there, or near the origin if a roof is there)"
        assert result.stdout.splitlines()[1] == f"import-basemap: spawn {value}: {at}{tail}"
        dry = env.run("import-basemap.sh", folder, *args, "--dry-run")
        head = [f"GOLMOK_BASEMAP_FOLDER={folder}", f"GOLMOK_BASEMAP_LEVEL={BASEMAP_LEVEL}"]
        assert _words(dry.stdout.splitlines()[-1])[:3] == [*head, f"GOLMOK_BASEMAP_SPAWN={value}"]
    plain = env.run("import-basemap.sh", folder, GOLMOK_BASEMAP_SPAWN="37.5603,126.9233")  # not an option
    assert plain.returncode == 0 and env.calls()[-1]["spawn"] == "", plain.stderr
    assert env.calls()[-1]["run"] == [[[folder], {"level": BASEMAP_LEVEL}]]
    assert not [x for x in plain.stdout.splitlines() if x.startswith("import-basemap: spawn ")]
    assert list(env.tmp.iterdir()) == []


@posix_only
def test_import_basemap_refuses_a_bad_spawn(import_env):
    # J-53: the spelling here, the place with the importer's rule - each before the engine starts
    env = import_env
    folder = str(_basemap(env.root / "b" / "yeonnam"))
    no_tile = (
        "import-basemap: spawn 37.57, 126.923 is at east 0 m, north 1110 m of the area origin:"
        " no terrain tile there"
    )
    cases = (
        (("--spawn",), "import-basemap: --spawn needs a value"),
        (("--spawn", "37.5603"), f"{SPAWN_RULE} (got '37.5603')"),
        (("--spawn", "37.5603,126.9233,45,1"), f"{SPAWN_RULE} (got '37.5603,126.9233,45,1')"),
        (("--spawn", "37.5603;126.9233"), f"{SPAWN_RULE} (got '37.5603;126.9233')"),
        (("--spawn", "37.5603, 126.9233"), f"{SPAWN_RULE} (got '37.5603, 126.9233')"),
        (("--spawn=1e3,2",), f"{SPAWN_RULE} (got '1e3,2')"),
        (("--spawn", "1,2", "--spawn", "1,2"), "import-basemap: --spawn given twice"),
        (("--spawn", "91,126.9233"), SPAWN_RANGE.format("91.0, 126.9233")),
        (("--spawn", "126.923,37.56"), SPAWN_RANGE.format("126.923, 37.56")),  # lon first
        (("--spawn", "37.57,126.923"), no_tile),
    )  # fmt: skip
    for args, message in cases:
        result = env.run("import-basemap.sh", folder, *args)
        assert result.returncode == 1 and result.stderr == message + "\n", (args, result.stderr)
        assert result.stdout == "", args
    assert env.calls() == [] and list(env.tmp.iterdir()) == []


@posix_only
def test_import_basemap_manifest_gaps_of_r288(import_env):
    env = import_env
    b = env.root / "b"

    def broken(name: str, change, text: str | None = None) -> Path:
        manifest = _manifest()
        if change:
            change(manifest)
        return _basemap(b / name, manifest=text or json.dumps(manifest))

    later = broken("f2", lambda m: None)
    (later / "tiles" / "b_1.glb").unlink()
    text = json.dumps(_manifest())
    box = "tile 0_0 has no terrain_bbox_enu (two points of three numbers)"
    origin = "has no origin with numbers lat, lon and height_ellipsoidal"
    entry = "tile 0_0 has a terrain entry that is not a file name"
    NOT_JSON = ", which JSON does not allow"  # noqa: N806
    cases = (
        (broken("f1", lambda m: m["tiles"][0].update(terrain=1)), entry),
        (later, "tile 0_1 lists buildings tiles/b_1.glb, which is not in the folder"),
        (broken("d1", lambda m: m["tiles"][1].update(id="0_0")), "tile 0_0 is listed twice"),
        (broken("n1", None, text.replace("37.56", "NaN")), "has NaN" + NOT_JSON),
        (broken("n2", None, text.replace("126.923", "-Infinity")), "has -Infinity" + NOT_JSON),
        (broken("n3", None, text.replace("45.5", "1e999")), box),
        (broken("n4", None, text.replace("60.4", "1e999")), origin),
        (broken("deep", None, "[" * 100000 + "]" * 100000), "is nested too deeply to read"),
    )  # fmt: skip
    for folder, message in cases:
        result = env.run("import-basemap.sh", str(folder), "--level", "/Game/Golmok/Maps/L_X", "--dry-run")
        want = f"import-basemap: manifest.json {message} ({folder})\n"
        assert result.returncode == 1 and result.stdout == "" and result.stderr == want, (
            folder,
            result.stderr,
        )
    assert env.calls() == [] and list(env.tmp.iterdir()) == []


def _package_dir(env: Env, *args: str, **extra: str) -> tuple[subprocess.CompletedProcess, str]:
    before = len(env.calls())
    result = env.run("package.sh", *args, **extra)
    argv = env.calls()[before]["argv"] if len(env.calls()) > before else []
    out = [a.split("=", 1)[1] for a in argv if a.startswith("-archivedirectory=")]
    return result, out[0] if out else ""


@posix_only
def test_package_output_dir_rules(env):
    result, out = _package_dir(env)
    assert result.returncode == 0 and out == str(env.repo / "build" / "Mac")
    assert f"Package output: {out}" in result.stdout
    # whitespace-only GOLMOK_PKG_DIR counts as empty
    assert _package_dir(env, GOLMOK_PKG_DIR="  \t ")[1] == str(env.repo / "build" / "Mac")
    # trimmed, trailing slashes removed, spaces inside kept as one argument
    result, out = _package_dir(env, GOLMOK_PKG_DIR="  /Users/me/Golmok Pkg//  ")
    assert out == "/Users/me/Golmok Pkg" and "Package output: /Users/me/Golmok Pkg\n" in result.stdout
    assert _package_dir(env, GOLMOK_PKG_DIR="/")[1] == "/"
    # an explicit --out-dir always wins over the env var, untouched
    assert _package_dir(env, "--out-dir", "/tmp/a b/", GOLMOK_PKG_DIR="/env")[1] == "/tmp/a b/"
    assert _package_dir(env, "Shipping", "--out-dir=/x", GOLMOK_PKG_DIR="/env")[1] == "/x"
    result, out = _package_dir(env, "Shipping", "/tmp/out")  # positional OutDir, as package.ps1 binds it
    assert result.returncode == 0 and out == "/tmp/out"
    assert any(a == "-clientconfig=Shipping" for a in env.calls()[-1]["argv"])
    assert env.run("package.sh", "Shipping", "/a", "/b").returncode == 1
    twice = env.run("package.sh", "Shipping", "--out-dir", "/a", "/b")
    assert twice.returncode == 1 and "output dir given twice" in twice.stderr


@posix_only
def test_package_argv_warning_and_failure(env):
    result, _ = _package_dir(env, "Shipping")
    call = env.calls()[-1]
    assert call["exe"].endswith("Engine/Build/BatchFiles/RunUAT.sh")
    assert call["argv"] == [
        "BuildCookRun", f"-project={env.project}", "-platform=Mac", "-clientconfig=Shipping", "-build",
        "-cook", "-stage", "-pak", "-package", "-archive", f"-archivedirectory={env.repo}/build/Mac",
        "-utf8output", "-ubtargs=-NoHotReloadFromIDE",
    ]  # fmt: skip
    assert "GASP" not in result.stderr
    (env.content / "GASP").mkdir()
    result, _ = _package_dir(env)
    assert "Content/GASP exists" in result.stderr and "(D-021)" in result.stderr
    failed = env.run("package.sh", FAKE_RC="7")
    assert failed.returncode == 1 and "Packaging failed (7)" in failed.stderr
    assert env.run("package.sh", "--bogus").returncode == 1


def _index(succeeded: int, failed: int, not_run: int = 0, with_warnings: int = 0) -> str:
    return json.dumps({
        "succeeded": succeeded, "succeededWithWarnings": with_warnings, "failed": failed, "notRun": not_run,
        "tests": [
            {"state": "Success", "fullTestPath": "Golmok.Geo.Wgs84", "entries": []},
            {"state": "Fail", "fullTestPath": "Golmok.Zone.Load",
             "entries": [{"event": {"type": "Error", "message": "골목 zone missing"}}]},
        ],
    })  # fmt: skip


@posix_only
def test_test_runs_headless_and_prints_report(env):
    stale = env.repo / "unreal/Golmok/Saved/Automation/Report/stale.txt"
    stale.parent.mkdir(parents=True)
    stale.write_text("old", encoding="utf-8")
    result = env.run("test.sh", FAKE_INDEX=_index(5, 0, 1))
    assert result.returncode == 0, result.stderr
    assert not stale.exists()
    call = env.calls()[0]
    assert call["exe"].endswith("Engine/Binaries/Mac/UnrealEditor-Cmd")
    report = env.repo / "unreal/Golmok/Saved/Automation/Report"
    assert call["argv"] == [
        env.project, "-ExecCmds=Automation RunTests Golmok.;Quit", f"-ReportExportPath={report}",
        "-unattended", "-nullrhi", "-nosplash", "-nopause", "-nosound",
    ]  # fmt: skip
    assert result.stdout.splitlines() == [
        "Success    Golmok.Geo.Wgs84",
        "Fail       Golmok.Zone.Load",
        "    [Error] 골목 zone missing",
        "Succeeded: 5  Failed: 0  Not run: 1  Succeeded with warnings: 0",
    ]
    assert "noise" not in result.stdout


@posix_only
def test_test_flags(env):
    flags = ("--filter", "Golmok.Photo", "--setup-dev-level")
    assert env.run("test.sh", *flags, FAKE_INDEX=_index(1, 0)).returncode == 0
    assert env.calls()[-1]["argv"][1] == (
        "-ExecCmds=py import golmok.setup_dev_level as s; s.run(),Automation RunTests Golmok.Photo;Quit"
    )
    assert "-nullrhi" in env.calls()[-1]["argv"]
    assert env.run("test.sh", "--rhi", FAKE_INDEX=_index(1, 0)).returncode == 0
    assert "-nullrhi" not in env.calls()[-1]["argv"] and "" not in env.calls()[-1]["argv"]
    assert env.run("test.sh", FAKE_INDEX=_index(1, 0), GOLMOK_TEST_RHI="1").returncode == 0
    assert "-nullrhi" not in env.calls()[-1]["argv"]
    assert env.run("test.sh", FAKE_INDEX=_index(1, 0), GOLMOK_TEST_RHI="0").returncode == 0
    assert "-nullrhi" in env.calls()[-1]["argv"]
    assert env.run("test.sh", "--bogus").returncode == 1


@posix_only
def test_test_exit_rules(env):
    # the editor's own exit code is ignored; the report decides
    assert env.run("test.sh", FAKE_INDEX=_index(3, 0), FAKE_RC="9").returncode == 0
    failed = env.run("test.sh", FAKE_INDEX=_index(3, 1))
    assert failed.returncode == 1 and "Automation tests failed" in failed.stderr
    assert "Succeeded: 3  Failed: 1  Not run: 0" in failed.stdout
    assert env.run("test.sh", FAKE_INDEX=_index(0, 0)).returncode == 1
    missing = env.run("test.sh")
    assert missing.returncode == 1 and "No automation report at" in missing.stderr
    assert "Library/Logs/Unreal Engine/GolmokEditor/Golmok.log" in missing.stderr
    assert "Saved/Logs" not in missing.stderr


@posix_only
def test_test_exit_rules_with_warnings(env):
    # J-36: the report's "succeeded" counts successes without a warning, "succeededWithWarnings" the
    # others (UE AutomationControllerManager.cpp); a run whose only test warns still passes
    only_warned = env.run("test.sh", FAKE_INDEX=_index(0, 0, with_warnings=1))
    assert only_warned.returncode == 0, only_warned.stderr
    assert "Succeeded: 0  Failed: 0  Not run: 0  Succeeded with warnings: 1" in only_warned.stdout
    failed = env.run("test.sh", FAKE_INDEX=_index(0, 1, with_warnings=1))
    assert failed.returncode == 1 and "Automation tests failed" in failed.stderr
    assert "Succeeded: 0  Failed: 1  Not run: 0  Succeeded with warnings: 1" in failed.stdout
    nothing = env.run("test.sh", FAKE_INDEX=_index(0, 0, not_run=2))
    assert nothing.returncode == 1 and "Automation tests failed" in nothing.stderr


@posix_only
def test_add_mannequin(env):
    source = env.engine / "Templates/TemplateResources/High/Characters/Content"
    missing = env.run("add-mannequin.sh")
    assert missing.returncode == 1 and "Mannequin pack not found" in missing.stderr
    (source / "Mannequins" / "Meshes").mkdir(parents=True)
    (source / "Mannequins" / "Meshes" / "SKM_Manny.uasset").write_text("x", encoding="utf-8")
    first = env.run("add-mannequin.sh")
    assert first.returncode == 0 and "Copied mannequin pack to" in first.stdout
    assert (env.content / "Characters/Mannequins/Meshes/SKM_Manny.uasset").is_file()
    again = env.run("add-mannequin.sh")
    assert again.returncode == 0 and "Already present:" in again.stdout


def _jobs(env: Env) -> list[dict]:
    return [c["job"] for c in env.calls() if "job" in c]


@posix_only
def test_add_gasp_refuses_repo_path_with_space(env):
    result = env.run("add-gasp.sh", "--verify")
    assert result.returncode == 1 and "the repository path has a space" in result.stderr
    assert env.calls() == []


@posix_only
def test_add_gasp_verify_only(gasp_env):
    e = gasp_env
    e.respond("verify", ok=True, messages=["27 DDCvars", "39 tags"], package_count=812, digest="abc",
              source_package_count=812, source_digest="def")  # fmt: skip
    result = e.run("add-gasp.sh", "--verify")
    assert result.returncode == 0, result.stderr
    work = e.repo / "unreal/Golmok/Saved/Golmok/add-gasp"
    (job,) = _jobs(e)
    assert job == {
        "step": "verify", "content_dir": str(e.content),
        "local_dir": str(e.repo / "unreal/Golmok/Config/Golmok/local"),
        "tags_ini": str(e.repo / "unreal/Golmok/Config/Tags/GASP.ini"),
        "expected": str(e.repo / "tools/ue/gasp/expected.json"), "git_status": str(work / "git-status.txt"),
        "result": str(work / "verify.json"),
    }  # fmt: skip
    assert not e.calls()[0]["job_bom"]
    argv = e.calls()[0]["argv"]
    assert argv[0] == e.project and argv[1] == "-ExecutePythonScript=" + str(
        e.content / "Python/golmok/gasp_import.py"
    )
    assert argv[2:] == ["-unattended", "-nullrhi", "-nosplash", "-nopause", "-nosound"]
    assert (work / "git-status.txt").read_text(encoding="utf-8") == "?? some/untracked.txt\n"
    assert "    27 DDCvars\n    39 tags\n" in result.stdout
    summary = "add-gasp verify: 812 packages, digest abc, source 812 packages, source_digest def"
    assert summary in result.stdout
    e.respond("verify", ok=False, messages=["leak"])
    failed = e.run("add-gasp.sh", "--verify")
    assert failed.returncode == 1 and "add-gasp: verify failed" in failed.stderr
    git_failed = e.run("add-gasp.sh", "--verify", FAKE_GIT_RC="128")
    assert git_failed.returncode == 1 and "git status failed (128" in git_failed.stderr
    e.respond("verify", ok=True, messages=[], package_count=1, digest="a", source_package_count=1,
              source_digest="b")  # fmt: skip
    relative = e.run_relative("add-gasp.sh", "--verify", CDPATH=f".:{e.root}")
    assert relative.returncode == 0, relative.stderr
    assert e.calls()[-1]["job"]["content_dir"] == str(e.content)
    (e.gasp / "verify.json").unlink()
    none = e.run("add-gasp.sh", "--verify")
    assert none.returncode == 1 and "verify wrote no result" in none.stderr
    assert "Library/Logs/Unreal Engine/GolmokEditor/Golmok.log" in none.stderr
    assert "Saved/Logs" not in none.stderr


@posix_only
def test_add_gasp_install_flow(gasp_env):
    e = gasp_env
    e.respond("migrate", ok=True, messages=["migrated"], source_package_count=812, migrated=["a", "b", "c"],
              source_digest="s1")  # fmt: skip
    e.respond("relocate", ok=True, messages=[], exit=0)
    e.respond("verify", ok=True, messages=[], package_count=812, digest="d", source_package_count=812,
              source_digest="s1")  # fmt: skip
    result = e.run("add-gasp.sh")
    assert result.returncode == 0, result.stderr
    work = e.repo / "unreal/Golmok/Saved/Golmok/add-gasp"
    migrate, relocate, verify = _jobs(e)
    gasp = str(e.gasp_project)
    assert migrate == {
        "step": "migrate", "closure": str(e.repo / "tools/ue/gasp/closure.json"),
        "dest_content": str(e.content),
        "source_content": gasp + "/Content", "history": str(work / "migrated-history.json"),
        "result": str(work / "migrate.json"),
    }  # fmt: skip
    assert e.calls()[0]["argv"][0] == gasp + "/GASP_58.uproject"
    assert relocate["step"] == "relocate" and relocate["migrate_report"] == str(work / "migrate.json")
    assert relocate["gasp_project"] == gasp and set(relocate) == {
        "step", "migrate_report", "content_dir", "local_dir", "tags_ini", "gasp_project", "result"
    }  # fmt: skip
    assert verify["step"] == "verify" and e.calls()[1]["argv"][0] == e.project
    assert (work / "migrate-last-ok.json").is_file()
    assert "add-gasp migrate: 812 closure packages, 3 copied, source_digest s1" in result.stdout

    e.log.unlink()
    e.respond("relocate", ok=True, messages=["rename failed"], exit=2)
    two = e.run("add-gasp.sh", "--force")
    assert two.returncode == 2 and "GASP stays at the Migrate paths" in two.stderr
    assert [j["step"] for j in _jobs(e)] == ["migrate", "relocate"]


@posix_only
def test_add_gasp_install_guards(gasp_env):
    e = gasp_env
    e.respond("verify", ok=True, messages=[])
    local = e.repo / "unreal/Golmok/Config/Golmok/local"
    local.mkdir(parents=True)
    (local / "gasp_manifest.json").write_text("{}", encoding="utf-8")
    installed = e.run("add-gasp.sh")
    assert installed.returncode == 0 and "Already installed (" in installed.stdout
    assert [j["step"] for j in _jobs(e)] == ["verify"]
    (e.content / "GASP").mkdir()
    assert "Already installed: " in e.run("add-gasp.sh").stdout
    e.log.unlink()
    force = e.run("add-gasp.sh", "--force")
    assert force.returncode == 1 and "add-gasp --force never overwrites an install" in force.stderr
    assert e.calls() == []
    (e.content / "GASP").rmdir()
    shutil.rmtree(e.content / "Characters")
    mannequin = e.run("add-gasp.sh", "--force")
    assert mannequin.returncode == 1 and "add-mannequin.sh first" in mannequin.stderr
    assert e.calls() == []
    no_project = e.run("add-gasp.sh", "--gasp-project", str(e.root / "empty"))
    assert no_project.returncode == 1 and "No .uproject in" in no_project.stderr


@posix_only
def test_add_gasp_local_files_and_manifest(gasp_env):
    e = gasp_env
    e.respond("local_files", ok=True, messages=["tags written"])
    e.respond("manifest", ok=True, messages=[])
    e.respond("verify", ok=True, messages=[])
    assert e.run("add-gasp.sh", "--local-files").returncode == 0
    assert e.run("add-gasp.sh", "--manifest", "--gasp-project", str(e.gasp_project) + "/").returncode == 0
    local_files, _, manifest, _ = _jobs(e)
    assert set(local_files) == {"step", "local_dir", "tags_ini", "gasp_project", "result"}
    assert set(manifest) == {"step", "migrate_report", "content_dir", "local_dir", "gasp_project", "result"}
    assert manifest["migrate_report"].endswith("add-gasp/migrate-last-ok.json")
    assert manifest["gasp_project"] == str(e.gasp_project)
    e.respond("local_files", ok=False, messages=[])
    failed = e.run("add-gasp.sh", "--local-files")
    assert failed.returncode == 1 and "local_files failed" in failed.stderr


@posix_only
def test_add_gasp_refuses_while_an_editor_runs(gasp_env):
    # J-06: the guard must still refuse — now driven by the fake ps of gasp_env (pid 4242)
    # instead of a real sleep-as-UnrealEditor process, so nothing here races the machine.
    # The exe path keeps a space ("Epic Games") to also cover the "pid exe" line parsing.
    e = gasp_env
    exe = "/Users/tester/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor"
    Path(e.env["FAKE_PS_LIST"]).write_text(f"4242 {exe}\n", encoding="utf-8")
    Path(e.env["FAKE_PS_CMDS"]).write_text(f"4242 {exe} -Project={e.project}\n", encoding="utf-8")
    result = e.run("add-gasp.sh", "--verify")
    assert result.returncode == 1
    assert "close the Unreal Editor first (running: 4242" in result.stderr
    assert e.calls() == []


@posix_only
def test_add_gasp_refuses_while_gasp_project_editor_runs(gasp_env):
    # J-35 ①: the other blocking branch — an editor on the GASP project. The command line names only
    # GASP_58.uproject (never "Golmok.uproject"), so the guard must catch it via *"$GaspProject"*.
    e = gasp_env
    exe = "/Users/tester/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor"
    Path(e.env["FAKE_PS_LIST"]).write_text(f"4243 {exe}\n", encoding="utf-8")
    Path(e.env["FAKE_PS_CMDS"]).write_text(
        f"4243 {exe} -Project={e.gasp_project}/GASP_58.uproject\n", encoding="utf-8"
    )
    result = e.run("add-gasp.sh", "--verify")
    assert result.returncode == 1
    assert "close the Unreal Editor first (running: 4243" in result.stderr
    assert e.calls() == []


@posix_only
def test_add_gasp_ignores_editor_on_other_project(gasp_env):
    # J-35 ②: UnrealEditor* exe but the command line matches neither project → no refusal, and the
    # run reaches the editor stub (rc 0, non-empty calls) rather than failing for some other reason.
    e = gasp_env
    exe = "/Users/tester/Epic Games/UE_5.8/Engine/Binaries/Mac/UnrealEditor"
    Path(e.env["FAKE_PS_LIST"]).write_text(f"4244 {exe}\n", encoding="utf-8")
    Path(e.env["FAKE_PS_CMDS"]).write_text(
        f"4244 {exe} -Project=/Users/tester/Other/Other.uproject\n", encoding="utf-8"
    )
    e.respond("verify", ok=True, messages=[])
    result = e.run("add-gasp.sh", "--verify")
    assert result.returncode == 0, result.stderr
    assert "close the Unreal Editor" not in result.stderr
    assert e.calls() != []


@posix_only
def test_add_gasp_ignores_non_editor_with_golmok_project(gasp_env):
    # J-35 ③: the name filter (exe basename starting with UnrealEditor, as Name LIKE 'UnrealEditor%'
    # in add-gasp.ps1) must ignore other processes even when Golmok.uproject is in their command line.
    e = gasp_env
    Path(e.env["FAKE_PS_LIST"]).write_text("4245 /usr/bin/vim\n", encoding="utf-8")
    Path(e.env["FAKE_PS_CMDS"]).write_text(f"4245 /usr/bin/vim {e.project}\n", encoding="utf-8")
    e.respond("verify", ok=True, messages=[])
    result = e.run("add-gasp.sh", "--verify")
    assert result.returncode == 0, result.stderr
    assert "close the Unreal Editor" not in result.stderr
    assert e.calls() != []

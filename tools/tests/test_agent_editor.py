"""Agent editor: tools/mac/agent-editor.sh, tools/mac/uemcp.py, golmok.mcp_pure/mcp_toolset, init_unreal.py.

Runs without Unreal: argument text, the BlockedNames guard applied with UE 5.8.4's matching rule to the tool
list recorded from the real editor on 2026-12-02 (fixtures/agent_editor/tools-ue-5.8.4.txt), the start/stop
PID rules with stub lsof/ps, the uemcp URL and listener checks, the console allow list, the no-op path of
init_unreal.py, and regression guards that keep the plugin out of the project files.
Runbook: docs/runbooks/mac-agent-editor.md.
"""

from __future__ import annotations

import base64
import importlib.util
import json
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
MAC_DIR = REPO / "tools" / "mac"
SCRIPT = MAC_DIR / "agent-editor.sh"
UEMCP = MAC_DIR / "uemcp.py"
PROJECT = REPO / "unreal" / "Golmok"
PY_DIR = PROJECT / "Content" / "Python"
TOOLS_FIXTURE = Path(__file__).parent / "fixtures" / "agent_editor" / "tools-ue-5.8.4.txt"
INI_PREFIX = (
    "-ini:EditorPerProjectUserSettings:[/Script/ToolsetRegistry.ToolsetRegistrySettings]:+BlockedNames="
)

posix_only = pytest.mark.skipif(
    sys.platform == "win32" or not shutil.which("bash"), reason="needs POSIX bash"
)


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


uemcp = _load("uemcp_under_test", UEMCP)
mcp_pure = _load("golmok_mcp_pure_under_test", PY_DIR / "golmok" / "mcp_pure.py")


def _stub(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)


class Env:
    """A fake checkout (tools/mac + tools/ue/common.sh) and a fake engine under a folder with spaces."""

    def __init__(self, tmp_path: Path):
        self.repo = tmp_path / "repo"
        (self.repo / "tools" / "mac").mkdir(parents=True)
        (self.repo / "tools" / "ue").mkdir(parents=True)
        shutil.copy2(SCRIPT, self.repo / "tools" / "mac" / "agent-editor.sh")
        shutil.copy2(REPO / "tools" / "ue" / "common.sh", self.repo / "tools" / "ue" / "common.sh")
        (self.repo / "unreal" / "Golmok").mkdir(parents=True)
        (self.repo / "unreal" / "Golmok" / "Golmok.uproject").write_text("{}", encoding="utf-8")
        self.user_dir = self.repo / "unreal" / "Golmok" / "Saved" / "AgentUser"
        self.pid_file = self.user_dir / "agent-editor.pid"
        self.engine = tmp_path / "Epic Games" / "UE_5.8"
        self.editor_log = tmp_path / "editor-argv.txt"
        _stub(
            self.engine
            / "Engine"
            / "Binaries"
            / "Mac"
            / "UnrealEditor.app"
            / "Contents"
            / "MacOS"
            / "UnrealEditor",
            f'#!/bin/sh\nprintf "%s\\n" "$GOLMOK_AGENT_EDITOR" "$@" > "{self.editor_log}"\n',
        )
        self.bin = tmp_path / "bin"
        # lsof -t prints FAKE_LISTENER, lsof -Fn prints "n<FAKE_LISTEN_ADDR>" (nothing and exit 1 without a
        # listener); ps -o command= prints FAKE_PS_CMD for any PID.
        _stub(
            self.bin / "lsof",
            '#!/bin/sh\n[ -n "$FAKE_LISTENER" ] || exit 1\n'
            'case " $* " in *" -Fn "*) echo "p$FAKE_LISTENER";'
            ' echo "n${FAKE_LISTEN_ADDR:-127.0.0.1:18765}" ;;'
            ' *) echo "$FAKE_LISTENER" ;; esac\n',
        )
        _stub(self.bin / "ps", '#!/bin/sh\n[ -n "$FAKE_PS_CMD" ] || exit 1\necho "$FAKE_PS_CMD"\n')
        self.env = {
            "PATH": f"{self.bin}{os.pathsep}{os.environ.get('PATH', '')}",
            "HOME": str(tmp_path),
            "UE_ROOT": str(self.engine),
        }

    def run(self, *args: str, **extra: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            ["bash", "tools/mac/agent-editor.sh", *args],
            cwd=self.repo,
            env={**self.env, **extra},
            capture_output=True,
            text=True,
            timeout=60,
        )


def _detached_sleep() -> int:
    """PID of a `sleep 30` that is not our child (so a SIGTERM leaves no zombie that kill -0 still sees)."""
    out = subprocess.run(
        ["bash", "-c", "sleep 30 >/dev/null 2>&1 & echo $!"], capture_output=True, text=True, check=True
    ).stdout
    return int(out.strip())


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


def _code(path: Path) -> str:
    return "\n".join(
        line for line in path.read_text(encoding="utf-8").splitlines() if not line.lstrip().startswith("#")
    )


def blocked(name: str, patterns: list[str]) -> bool:
    """UE 5.8.4 NamePatternFilter.cpp: plain patterns are case-insensitive substrings (\\Q...\\E, (?i))."""
    return any(p.lower() in name.lower() for p in patterns)


def recorded_tools() -> list[str]:
    lines = TOOLS_FIXTURE.read_text(encoding="utf-8").splitlines()
    return [line for line in lines if line and not line.startswith("#")]


# --- agent-editor.sh: text ---


def test_script_is_lf_bash32_and_sources_common():
    raw = SCRIPT.read_bytes()
    assert b"\r\n" not in raw
    text = raw.decode("utf-8")
    assert text.startswith("#!/bin/bash\n")
    assert 'source "$(dirname "${BASH_SOURCE[0]}")/../ue/common.sh"' in text
    code = _code(SCRIPT)
    for bash4 in ("declare -A", "mapfile", "readarray", "&>>", ",,}", "^^}"):  # not in macOS bash 3.2
        assert bash4 not in code
    assert os.access(SCRIPT, os.X_OK) or sys.platform == "win32"


def test_script_only_signals_the_recorded_pid():
    code = _code(SCRIPT)
    # One kill, of the recorded PID, after agent_pid_is_ours checked its -UserDir; no pkill/killall, no -9.
    assert code.count("kill -TERM") == 1 and 'kill -TERM "$pid"' in code
    for forbidden in ("pkill", "killall", "kill -9", "kill -KILL"):
        assert forbidden not in code
    assert '*"-UserDir=$UserDir"*' in code


@posix_only
def test_args_carry_the_flags(tmp_path):
    e = Env(tmp_path)
    result = e.run("args")
    assert result.returncode == 0, result.stderr
    args = result.stdout.splitlines()
    assert args[0] == str(e.repo / "unreal" / "Golmok" / "Golmok.uproject")
    assert "-EnablePlugins=ModelContextProtocol,EditorToolset,AutomationTestToolset" in args
    assert "-ModelContextProtocolStartServer" in args
    assert "-ModelContextProtocolPort=18765" in args
    assert f"-UserDir={e.user_dir}" in args
    assert "-ExecCmds=ModelContextProtocol.EnableAnalytics 0" in args
    # Listener pinned to IPv4 loopback (HttpServerConfig.cpp: GEngineIni [HTTPServer.Listeners]).
    assert "-ini:Engine:[HTTPServer.Listeners]:DefaultBindAddress=127.0.0.1" in args
    patterns = [a[len(INI_PREFIX) :] for a in args if a.startswith(INI_PREFIX)]
    other_ini = [a for a in args if a.startswith("-ini:") and not a.startswith(INI_PREFIX)]
    assert patterns and other_ini == ["-ini:Engine:[HTTPServer.Listeners]:DefaultBindAddress=127.0.0.1"]


@posix_only
def test_code_running_and_file_reading_toolsets_are_blocked(tmp_path):
    # PR #275 review: ProgrammaticToolset.execute_tool_script escapes its sandbox (os.system); read_file sends
    # file contents to the LLM. Removing either pattern from agent-editor.sh must fail this test.
    patterns = _patterns(tmp_path)
    for required in ("ProgrammaticToolset", "AssetTools.read_file", "FabToolset", "AgentSkillToolset"):
        assert required in patterns, required
    for tool in (
        "editor_toolset.toolsets.programmatic.ProgrammaticToolset.execute_tool_script",
        "editor_toolset.toolsets.programmatic.ProgrammaticToolset.get_execution_environment",
        "editor_toolset.toolsets.asset.AssetTools.read_file",
    ):
        assert tool in recorded_tools() and blocked(tool, patterns), tool


def _patterns(tmp_path) -> list[str]:
    result = Env(tmp_path).run("args")
    return [a[len(INI_PREFIX) :] for a in result.stdout.splitlines() if a.startswith(INI_PREFIX)]


@posix_only
def test_block_patterns_survive_the_command_line(tmp_path):
    # -ini: splits values at commas; on macOS a '$' in an argument reached the editor as '"' (2026-12-02).
    for p in _patterns(tmp_path):
        assert p and not any(ch in p for ch in ',$"\\ ') and not p.startswith("/"), p


@posix_only
def test_guard_hides_every_disk_writing_tool(tmp_path):
    patterns = _patterns(tmp_path)
    tools = recorded_tools()
    assert len(tools) == 268
    hidden = sorted(t for t in tools if blocked(t, patterns))
    visible = [t for t in tools if not blocked(t, patterns)]
    # 2026-12-02: 268 -> 238 (+5 Golmok = 243); first PR 27, then +2 ProgrammaticToolset, +1 read_file.
    assert len(hidden) == 30 and len(visible) == 238
    leaf = {t.rsplit(".", 1)[1] for t in visible}
    for name in (
        "save_assets", "save_actor", "delete", "move", "duplicate", "write_file", "import_file",
        "create_folder",
        "commit_level_instance", "create_level_instance", "merge_actors", "update_metadata_tags",
        "InstallFabListing", "FabSignIn", "CreateSkill", "UpdateSkill", "execute_tool_script", "read_file",
    ):  # fmt: skip
        assert name not in leaf, name
    assert not any(t.startswith(("FabToolset.", "ToolsetRegistry.AgentSkillToolset.")) for t in visible)
    for needed in (
        "EditorToolset.EditorAppToolset.CaptureViewport",
        "EditorToolset.EditorAppToolset.StartPIE",
        "EditorToolset.EditorAppToolset.StopPIE",
        "EditorToolset.LogsToolset.GetLogEntries",
        "AutomationTestToolset.AutomationTestToolset.RunTestsByFilter",
        "editor_toolset.toolsets.scene.SceneTools.load_level",
        "editor_toolset.toolsets.scene.SceneTools.edit_level_instance",
        "editor_toolset.toolsets.asset.AssetTools.find_assets",
        "editor_toolset.toolsets.material.MaterialTools.delete_expression",  # in-memory graph edit
    ):
        assert needed in visible, needed
    golmok = ["golmok.mcp_toolset.GolmokTools." + n for n in GOLMOK_TOOLS]
    assert not any(blocked(t, patterns) for t in golmok)


@posix_only
def test_start_refuses_a_taken_port(tmp_path):
    e = Env(tmp_path)
    result = e.run("start", FAKE_LISTENER="4242")
    assert result.returncode != 0
    assert "port 18765 is taken by PID 4242" in result.stderr
    assert not e.pid_file.exists() and not e.editor_log.exists()


@posix_only
def test_start_records_the_editor_pid_and_env(tmp_path):
    e = Env(tmp_path)
    result = e.run("start")
    assert result.returncode == 0, result.stderr
    pid = e.pid_file.read_text(encoding="utf-8").strip()
    assert pid.isdigit() and f"started PID {pid}" in result.stdout
    for _ in range(100):  # the stub editor runs in the background
        if e.editor_log.exists() and e.editor_log.read_text(encoding="utf-8").strip():
            break
        subprocess.run(["sleep", "0.05"], check=False)
    argv = e.editor_log.read_text(encoding="utf-8").splitlines()
    assert argv[0] == "1"  # GOLMOK_AGENT_EDITOR
    assert "-RenderOffscreen" in argv and "-ModelContextProtocolPort=18765" in argv


@posix_only
def test_stop_does_not_signal_a_pid_that_is_not_ours(tmp_path):
    e = Env(tmp_path)
    victim = _detached_sleep()
    try:
        e.user_dir.mkdir(parents=True)
        e.pid_file.write_text(f"{victim}\n", encoding="utf-8")
        # ps reports a command line without our -UserDir (e.g. the owner's editor after PID reuse).
        result = e.run("stop", FAKE_PS_CMD="/x/UnrealEditor /Users/o/golmok/unreal/Golmok/Golmok.uproject")
        assert result.returncode == 0
        assert "nothing signalled" in result.stdout
        assert _alive(victim)
    finally:
        if _alive(victim):
            os.kill(victim, 15)


@posix_only
def test_stop_signals_our_recorded_pid(tmp_path):
    e = Env(tmp_path)
    ours = _detached_sleep()
    try:
        e.user_dir.mkdir(parents=True)
        e.pid_file.write_text(f"{ours}\n", encoding="utf-8")
        result = e.run("stop", FAKE_PS_CMD=f"/x/UnrealEditor p.uproject -UserDir={e.user_dir} -NoSplash")
        assert result.returncode == 0, result.stderr
        assert "exited" in result.stdout and not _alive(ours)
        assert not e.pid_file.exists()
    finally:
        if _alive(ours):
            os.kill(ours, 15)


@posix_only
def test_status_warns_when_the_listener_is_not_the_agent(tmp_path):
    e = Env(tmp_path)
    e.user_dir.mkdir(parents=True)
    e.pid_file.write_text("111\n", encoding="utf-8")
    result = e.run("status", FAKE_LISTENER="222", FAKE_PS_CMD=f"UnrealEditor -UserDir={e.user_dir}")
    assert result.returncode != 0
    assert "do not connect" in result.stderr


@posix_only
def test_status_refuses_a_non_loopback_listen_address(tmp_path):
    e = Env(tmp_path)
    e.user_dir.mkdir(parents=True)
    e.pid_file.write_text("111\n", encoding="utf-8")
    ps = f"UnrealEditor -UserDir={e.user_dir}"
    for addr in ("*:18765", "0.0.0.0:18765", "[::1]:18765", "192.168.0.5:18765"):
        result = e.run("status", FAKE_LISTENER="111", FAKE_LISTEN_ADDR=addr, FAKE_PS_CMD=ps)
        assert result.returncode != 0, addr
        assert f"listens on {addr}, not 127.0.0.1" in result.stderr


# --- uemcp.py ---


@pytest.mark.parametrize(
    "url",
    [
        "http://127.0.0.1:8000/mcp",
        "http://localhost:18765/mcp",
        "https://127.0.0.1:18765/mcp",
        "http://127.0.0.1:18765/mcp/",
        "http://0.0.0.0:18765/mcp",
        "http://example.com:18765/mcp",
    ],
)
def test_uemcp_refuses_other_urls(url):
    with pytest.raises(uemcp.UemcpError):
        uemcp.check_url(url)
    assert uemcp.main(["--url", url, "ping"]) == 2


def test_uemcp_accepts_only_the_agent_url():
    assert uemcp.check_url("http://127.0.0.1:18765/mcp") == uemcp.URL


def test_uemcp_listener_must_be_the_recorded_pid():
    assert uemcp.check_listener([501], 501) == 501
    for listeners, recorded in (([501], None), ([], 501), ([13306], 501), ([501, 13306], 501)):
        with pytest.raises(uemcp.UemcpError):
            uemcp.check_listener(listeners, recorded)
    assert uemcp.parse_lsof_pids("501\n13306\n") == [501, 13306]
    assert uemcp.parse_lsof_pids("") == []


def test_uemcp_checks_the_listener_before_every_request(monkeypatch):
    monkeypatch.setattr(uemcp, "listener_pids", lambda port=uemcp.PORT: [13306])
    monkeypatch.setattr(uemcp, "recorded_pid", lambda pid_file=uemcp.PID_FILE: 501)

    def no_network(*_a, **_k):
        raise AssertionError("must not connect")

    monkeypatch.setattr(uemcp.OPENER, "open", no_network)
    with pytest.raises(uemcp.UemcpError, match="refusing"):
        uemcp.Client().open()


def test_uemcp_never_uses_a_proxy(monkeypatch):
    # PR #275 review: urlopen follows HTTP_PROXY even for 127.0.0.1; uemcp's opener has an empty ProxyHandler.
    import http.server
    import threading
    import urllib.request

    # An empty ProxyHandler replaces the default (environment) one and registers no proxy methods at all.
    assert not [h for h in uemcp.OPENER.handlers if isinstance(h, urllib.request.ProxyHandler)]
    src = UEMCP.read_text(encoding="utf-8")
    assert "urllib.request.urlopen(" not in src and "ProxyHandler({})" in src

    class Ok(http.server.BaseHTTPRequestHandler):
        def do_GET(self):  # noqa: N802
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"direct")

        def log_message(self, *_a):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Ok)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        for var in ("http_proxy", "HTTP_PROXY", "all_proxy", "ALL_PROXY"):
            monkeypatch.setenv(var, "http://127.0.0.1:9")  # nothing listens there
        monkeypatch.delenv("no_proxy", raising=False)
        monkeypatch.delenv("NO_PROXY", raising=False)
        url = f"http://127.0.0.1:{server.server_port}/"
        assert uemcp.OPENER.open(url, timeout=10).read() == b"direct"
    finally:
        server.shutdown()
        server.server_close()


def test_uemcp_recorded_pid(tmp_path):
    f = tmp_path / "agent-editor.pid"
    assert uemcp.recorded_pid(f) is None
    f.write_text("4242\n", encoding="utf-8")
    assert uemcp.recorded_pid(f) == 4242
    f.write_text("oops", encoding="utf-8")
    assert uemcp.recorded_pid(f) is None


def test_uemcp_call_tool_args():
    assert uemcp.call_tool_args("EditorToolset.EditorAppToolset.StartPIE", {}) == {
        "tool_name": "StartPIE",
        "arguments": {},
        "toolset_name": "EditorToolset.EditorAppToolset",
    }
    assert uemcp.call_tool_args("list_toolsets", {}) == {"tool_name": "list_toolsets", "arguments": {}}
    with pytest.raises(uemcp.UemcpError):
        uemcp.call_tool_args("A.B", [])  # type: ignore[arg-type]
    with pytest.raises(uemcp.UemcpError):
        uemcp.call_tool_args("A.", {})


def test_uemcp_finds_images_in_json_text_and_content():
    png = b"\x89PNG\r\n\x1a\nfake"
    b64 = base64.b64encode(png).decode()
    # CaptureViewport on 5.8.4 puts the image inside the JSON text item (returnValue.image).
    result = {
        "content": [
            {
                "type": "text",
                "text": json.dumps({"returnValue": {"image": {"mimeType": "image/png", "data": b64}}}),
            },
            {"type": "image", "mimeType": "image/png", "data": b64},
            {"type": "text", "text": "not json"},
        ]
    }
    printable, images = uemcp.split_images(result)
    assert images == [("image/png", png), ("image/png", png)]
    assert b64 not in json.dumps(printable)
    assert printable["content"][2]["text"] == "not json"
    assert uemcp.returned_value({"content": [{"type": "text", "text": '{"returnValue": 3}'}]}) == 3


def test_uemcp_capture_args_switch_overlays_off():
    camera = {"location": {"x": 1, "y": 2, "z": 3}, "rotation": {"pitch": 0, "yaw": 0, "roll": 0}}
    args = uemcp.capture_args(camera)
    assert args["captureTransform"] == camera and args["bShowUI"] is False
    assert args["annotations"]["gridSpacing"] == 0 and args["annotations"]["maxLabelDistance"] == 0


# --- golmok.mcp_pure / mcp_toolset / init_unreal.py ---

GOLMOK_TOOLS = ("list_lighting_presets", "apply_lighting", "list_viewpoints", "goto_viewpoint", "console")


@pytest.mark.parametrize(
    "cmd",
    [
        "golmok.weather rain",
        "golmok.weather rain heavy instant",
        "golmok.weather surface 0.5 0.2",
        "golmok.tod status",
        "golmok.tod time 07:30",
        "golmok.hud 1",
        "golmok.stats",
        "golmok.zone.list",
        "stat fps",
        " stat unit ",
        "r.ScreenPercentage 100",
        "r.Shadow.Virtual.Enable 0",
        "ShowFlag.Game 1",
        "showflag.fog 0",
    ],
)
def test_console_allows(cmd):
    assert mcp_pure.check_console(cmd) == cmd.strip()


@pytest.mark.parametrize(
    "cmd",
    [
        "",
        "quit",
        "exit",
        "py import os",
        "obj gc",
        "savepackage",
        # PR #275 review: commands that write files
        "r.DumpGPU",
        "r.DumpGPU.Root /Users/kreativ/projects/golmok",
        "r.DumpGPU.Directory dump",
        "r.DumpingMovie 1",
        "r.DumpShaderDebugInfo 1",
        "stat startfile",
        "stat stopfile",
        "stat startfile /tmp/x.ue4stats",
        "golmok.save",
        "golmok.save reset",
        "golmok.load",
        "golmok.screenshot",
        "golmok.photo.shoot",
        "HighResShot 2",
        # path arguments and chaining
        "golmok.tod /etc/passwd",
        "golmok.weather ../../x",
        "golmok.tod ~",
        "golmok.tod C:\\x",
        'golmok.tod "a b"',
        "r.ScreenPercentage 100; quit",
        "r.ScreenPercentage 100|quit",
        "golmok.tod status\nquit",
        "golmok.tod status\rquit",
        "golmok.tod $HOME",
        # names that only share a prefix, wrong arity or value type
        "r.ScreenPercentageX 1",
        "r.ScreenPercentage abc",
        "r.ScreenPercentage 100 200",
        "golmok.stats now",
        "golmok.tod a b c",
        "stat",
        "stat fps unit",
        "statfps",
        "stat" + "x" * 300,
        "ModelContextProtocol.EnableAnalytics 1",
    ],
)
def test_console_refuses(cmd):
    with pytest.raises(ValueError):
        mcp_pure.check_console(cmd)


def test_console_list_is_exact_names_without_file_writers():
    names = set(mcp_pure.CONSOLE_COMMANDS)
    assert all(n == n.lower() and " " not in n for n in names)
    for bad in (
        "dump",
        "movie",
        "root",
        "directory",
        "startfile",
        "save",
        "load",
        "screenshot",
        "photo",
        "shot",
    ):
        assert not any(bad in n for n in names), bad
    assert set(mcp_pure.STAT_VIEWS) == {"fps", "unit", "gpu", "none"}


def test_agent_editor_flag_is_exact():
    assert mcp_pure.agent_editor_enabled({"GOLMOK_AGENT_EDITOR": "1"})
    for env in (
        {},
        {"GOLMOK_AGENT_EDITOR": ""},
        {"GOLMOK_AGENT_EDITOR": "0"},
        {"GOLMOK_AGENT_EDITOR": "true"},
    ):
        assert not mcp_pure.agent_editor_enabled(env)


def test_check_preset():
    assert mcp_pure.check_preset("night", {"night": {}}) == "night"
    with pytest.raises(ValueError, match="known: night"):
        mcp_pure.check_preset("noon", {"night": {}})


def test_toolset_has_no_save_or_code_execution_tool():
    text = (PY_DIR / "golmok" / "mcp_toolset.py").read_text(encoding="utf-8")
    names = [line.split("def ", 1)[1].split("(", 1)[0] for line in text.splitlines() if "    def " in line]
    assert tuple(names) == GOLMOK_TOOLS
    assert text.count("@toolset_registry.tool_call") == len(GOLMOK_TOOLS)
    for forbidden in (
        "exec(",
        "eval(",
        "save_asset",
        "save_package",
        "save_current_level",
        "importlib",
        "compile(",
    ):
        assert forbidden not in text, forbidden


def _run_init(env_value: str | None) -> subprocess.CompletedProcess:
    probe = (
        "import runpy, sys\n"
        f"runpy.run_path({str(PY_DIR / 'init_unreal.py')!r})\n"
        "print(sorted(m for m in sys.modules if m in ('unreal', 'golmok', 'toolset_registry')"
        " or m.startswith('golmok.')))\n"
    )
    env = {k: v for k, v in os.environ.items() if k != "GOLMOK_AGENT_EDITOR"}
    if env_value is not None:
        env["GOLMOK_AGENT_EDITOR"] = env_value
    env["PYTHONPATH"] = str(PY_DIR)
    return subprocess.run([sys.executable, "-c", probe], env=env, capture_output=True, text=True, timeout=60)


@pytest.mark.parametrize("value", [None, "0", "", "yes"])
def test_init_unreal_is_a_silent_noop_outside_the_agent_editor(value):
    # The owner's editor runs the same file after merge: without GOLMOK_AGENT_EDITOR=1 it imports nothing.
    result = _run_init(value)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "[]" and result.stderr == ""


def test_init_unreal_survives_a_missing_plugin():
    # GOLMOK_AGENT_EDITOR=1 without the editor (no unreal, no toolset_registry): no exception escapes.
    result = _run_init("1")
    assert result.returncode == 0, result.stderr


def test_init_unreal_reads_only_the_env_before_the_guard():
    lines = [
        line
        for line in (PY_DIR / "init_unreal.py").read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert lines[0] == "import os"
    assert lines[1] == 'if os.environ.get("GOLMOK_AGENT_EDITOR") == "1":'
    assert all(line.startswith((" ", "\t")) for line in lines[2:])


# --- regression guards: the plugin stays out of the project files ---


def test_uproject_does_not_enable_mcp_plugins():
    text = (PROJECT / "Golmok.uproject").read_text(encoding="utf-8")
    for name in ("ModelContextProtocol", "Toolset", "AIAssistant", "LiveCoding"):
        assert name not in text, name


def test_default_ini_does_not_open_editor_servers():
    for ini in sorted((PROJECT / "Config").glob("Default*.ini")):
        text = ini.read_text(encoding="utf-8", errors="replace").lower()
        for needle in (
            "defaultbindaddress=any",
            "bremoteexecution=true",
            "modelcontextprotocol",
            "toolsetregistrysettings",
            "bautostartserver",
        ):
            assert needle not in text, f"{ini.name}: {needle}"


def test_no_committed_mcp_client_config():
    # Claude sessions call uemcp.py; a project .mcp.json would also be picked up by the local-LLM session.
    for folder in (REPO, PROJECT, REPO / "tools"):
        assert not (folder / ".mcp.json").exists(), folder

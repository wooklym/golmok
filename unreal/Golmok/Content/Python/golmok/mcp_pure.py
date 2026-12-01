"""Pure rules for the agent editor's Golmok MCP toolset (golmok.mcp_toolset; docs/runbooks/mac-agent-editor.md).

Nothing from the editor API is imported here, so tools/tests/test_agent_editor.py runs every function on plain
Python.

- The toolset is registered only in the agent editor: the process environment has GOLMOK_AGENT_EDITOR=1 (set by
  tools/mac/agent-editor.sh) and the ToolsetRegistry Python package is importable (the plugin is on, which
  happens only through that script's -EnablePlugins). The owner's editor has neither, so init_unreal.py
  returns before importing anything from here.
- Console commands go through an explicit allow list of whole command names (no prefixes): a few Golmok
  look/debug commands, render settings and show flags that only change the view, and four `stat` views.
  Arguments are short words or numbers only, so no path or file name can be passed, and characters the console
  splits or that could name a path (`;` `|` line breaks `/` `\\` `~` quotes) are refused. Everything else is
  refused: quit, py, obj, r.DumpGPU*, r.DumpingMovie, r.DumpShaderDebugInfo, stat startfile/stopfile,
  golmok.save/load/screenshot/photo (they write files), and so on (PR #275 review).
"""

from __future__ import annotations

from collections.abc import Mapping

AGENT_ENV = "GOLMOK_AGENT_EDITOR"

# Lower-case command name -> maximum number of arguments. Exact names only.
CONSOLE_COMMANDS: dict[str, int] = {
    # Golmok (unreal/Golmok/Source/Golmok): change the look or log state, write nothing.
    "golmok.tod": 2,  # <preset>|next|list|status|time HH:MM|mode <m>|rate <n>
    "golmok.weather": 3,  # status | clear|overcast [instant] | rain [level] [instant] | surface <w> [p] | fx on|off
    "golmok.hud": 1,
    "golmok.stats": 0,
    "golmok.zone.list": 0,
    # Render settings and show flags (one numeric value).
    "r.screenpercentage": 1,
    "r.viewdistancescale": 1,
    "r.fog": 1,
    "r.volumetricfog": 1,
    "r.eyeadaptationquality": 1,
    "r.dynamicglobalilluminationmethod": 1,
    "r.reflectionmethod": 1,
    "r.shadow.virtual.enable": 1,
    "r.nanite": 1,
    "showflag.game": 1,
    "showflag.fog": 1,
    "showflag.postprocessing": 1,
    "showflag.lighting": 1,
    "showflag.bounds": 1,
    "showflag.collision": 1,
}
# `stat <view>`: only these views (stat startfile/stopfile write files).
STAT_VIEWS: tuple[str, ...] = ("fps", "unit", "gpu", "none")
CONSOLE_FORBIDDEN_CHARS: tuple[str, ...] = (";", "|", "\n", "\r", "/", "\\", "~", '"', "'", "`", "$")
CONSOLE_MAX_LEN = 80
ARG_MAX_LEN = 24


def _is_arg(token: str) -> bool:
    """A short word or number: letters, digits, '.', ':', '_', '+', '-' only."""
    return 0 < len(token) <= ARG_MAX_LEN and all(ch.isascii() and (ch.isalnum() or ch in "._:+-") for ch in token)


def agent_editor_enabled(environ: Mapping[str, str]) -> bool:
    """True only for the agent editor (GOLMOK_AGENT_EDITOR=1 exactly)."""
    return environ.get(AGENT_ENV) == "1"


def check_console(command: str) -> str:
    """The trimmed command when it is on the allow list, else ValueError with the reason."""
    if not isinstance(command, str):
        raise ValueError("console command must be a string")
    cmd = command.strip()
    if not cmd:
        raise ValueError("empty console command")
    if len(cmd) > CONSOLE_MAX_LEN:
        raise ValueError(f"console command longer than {CONSOLE_MAX_LEN} characters")
    for ch in CONSOLE_FORBIDDEN_CHARS:
        if ch in cmd:
            raise ValueError(f"{ch!r} is not allowed in a console command")
    name, *args = cmd.split()
    low = name.lower()
    if low == "stat":
        if len(args) != 1 or args[0].lower() not in STAT_VIEWS:
            raise ValueError(f"only 'stat {'|'.join(STAT_VIEWS)}' is allowed")
        return cmd
    if low not in CONSOLE_COMMANDS:
        raise ValueError(f"console command {name!r} is not on the allow list")
    if len(args) > CONSOLE_COMMANDS[low]:
        raise ValueError(f"{name}: at most {CONSOLE_COMMANDS[low]} argument(s)")
    for arg in args:
        if not _is_arg(arg):
            raise ValueError(f"{name}: argument {arg!r} is not a short word or number")
    if low.startswith(("r.", "showflag.")):
        for arg in args:
            try:
                float(arg)
            except ValueError:
                raise ValueError(f"{name}: the value must be a number") from None
    return cmd


def check_preset(name: str, presets: Mapping[str, object]) -> str:
    """The preset name when it exists, else ValueError listing the known ones."""
    if name not in presets:
        raise ValueError(f"unknown lighting preset {name!r}; known: {', '.join(sorted(presets))}")
    return name

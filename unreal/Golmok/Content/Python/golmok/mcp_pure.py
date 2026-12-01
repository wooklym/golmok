"""Pure rules for the agent editor's Golmok MCP toolset (golmok.mcp_toolset; docs/runbooks/mac-agent-editor.md).

Nothing from the editor API is imported here, so tools/tests/test_agent_editor.py runs every function on plain
Python.

- The toolset is registered only in the agent editor: the process environment has GOLMOK_AGENT_EDITOR=1 (set by
  tools/mac/agent-editor.sh) and the ToolsetRegistry Python package is importable (the plugin is on, which
  happens only through that script's -EnablePlugins). The owner's editor has neither, so init_unreal.py
  returns before importing anything from here.
- Console commands go through an allow list of prefixes. One command per call: separators that the console
  would split on (`;`, `|`, a line break) are refused, and so is anything that is not on the list (quit, exit,
  obj, py, savepackage, ...).
"""

from __future__ import annotations

from collections.abc import Mapping

AGENT_ENV = "GOLMOK_AGENT_EDITOR"

# Lower-case prefixes; a command matches when its lower-case text starts with one of them.
CONSOLE_ALLOWED_PREFIXES: tuple[str, ...] = (
    "golmok.",
    "stat ",
    "r.",
    "showflag.",
)
CONSOLE_FORBIDDEN_CHARS: tuple[str, ...] = (";", "|", "\n", "\r")
CONSOLE_MAX_LEN = 200


def agent_editor_enabled(environ: Mapping[str, str]) -> bool:
    """True only for the agent editor (GOLMOK_AGENT_EDITOR=1 exactly)."""
    return environ.get(AGENT_ENV) == "1"


def check_console(command: str) -> str:
    """The trimmed command when it is allowed, else ValueError with the reason."""
    if not isinstance(command, str):
        raise ValueError("console command must be a string")
    cmd = command.strip()
    if not cmd:
        raise ValueError("empty console command")
    if len(cmd) > CONSOLE_MAX_LEN:
        raise ValueError(f"console command longer than {CONSOLE_MAX_LEN} characters")
    for ch in CONSOLE_FORBIDDEN_CHARS:
        if ch in cmd:
            raise ValueError(f"one command per call: {ch!r} is not allowed")
    low = cmd.lower()
    if not any(low.startswith(p) for p in CONSOLE_ALLOWED_PREFIXES):
        allowed = ", ".join(repr(p) for p in CONSOLE_ALLOWED_PREFIXES)
        raise ValueError(f"console command {cmd!r} is not allowed (allowed prefixes: {allowed})")
    return cmd


def check_preset(name: str, presets: Mapping[str, object]) -> str:
    """The preset name when it exists, else ValueError listing the known ones."""
    if name not in presets:
        raise ValueError(f"unknown lighting preset {name!r}; known: {', '.join(sorted(presets))}")
    return name

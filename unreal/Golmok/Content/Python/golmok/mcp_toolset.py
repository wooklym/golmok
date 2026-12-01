"""Golmok tools for the agent editor's Unreal MCP server (docs/runbooks/mac-agent-editor.md).

Imported only by init_unreal.py in the agent editor (GOLMOK_AGENT_EDITOR=1 and the ToolsetRegistry plugin on,
see golmok.mcp_pure). It needs the Experimental ToolsetRegistry Python package, which the owner's editor does
not load. Pattern: Engine/Plugins/Experimental/Toolsets/EditorToolset/Content/Python/editor_toolset/toolsets
(UE 5.8.4).

The tools only change the editor's memory (lights, camera, console variables). There is deliberately no
save tool and no tool that runs arbitrary Python: either would get around the BlockedNames guard that
tools/mac/agent-editor.sh passes on the command line (which also blocks the engine's ProgrammaticToolset,
whose script sandbox can be escaped to os.system; PR #275 review).
"""

import unreal

import toolset_registry
from toolset_registry.registration import Registration

from . import lighting, mcp_pure, viewpoints


def _editor_world():
    sub = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem)
    return sub.get_game_world() or sub.get_editor_world()


@unreal.uclass()
class GolmokTools(unreal.ToolsetDefinition):
    """Golmok project tools: lighting presets, saved viewpoints and allow-listed console commands."""

    @toolset_registry.tool_call
    @staticmethod
    def list_lighting_presets() -> list[str]:
        """Returns the lighting preset names of Config/Golmok/lighting_presets.json (golmok.lighting).

        Returns:
            Preset names, for apply_lighting.
        """
        return list(lighting.reload())

    @toolset_registry.tool_call
    @staticmethod
    def apply_lighting(preset: str) -> str:
        """Applies a lighting preset to the open level in memory (golmok.lighting.apply). Nothing is saved.

        Args:
            preset: A name from list_lighting_presets, for example overcast_morning.

        Returns:
            A short confirmation.
        """
        mcp_pure.check_preset(preset, lighting.reload())
        lighting.apply(preset)
        return f"applied {preset}"

    @toolset_registry.tool_call
    @staticmethod
    def list_viewpoints() -> list[str]:
        """Returns the saved viewpoint names of the open level (Config/Golmok/Viewpoints/<level>.json).

        Returns:
            Viewpoint names, for goto_viewpoint.
        """
        return sorted(viewpoints._load())

    @toolset_registry.tool_call
    @staticmethod
    def goto_viewpoint(name: str) -> str:
        """Moves the level viewport camera to a saved viewpoint (golmok.viewpoints.goto).

        Args:
            name: A name from list_viewpoints.

        Returns:
            A short confirmation.
        """
        viewpoints.goto(name)
        return f"camera at {name}"

    @toolset_registry.tool_call
    @staticmethod
    def console(command: str) -> str:
        """Runs one allow-listed console command in the PIE world if one runs, else the editor world.

        Only whole command names from golmok.mcp_pure.CONSOLE_COMMANDS (a few golmok.* look commands, render
        settings, show flags) and stat fps|unit|gpu|none, with short word or number arguments. No paths.

        Args:
            command: The console command.

        Returns:
            The command that was run.
        """
        cmd = mcp_pure.check_console(command)
        unreal.SystemLibrary.execute_console_command(_editor_world(), cmd)
        return cmd


_registration = Registration([GolmokTools])


def register() -> bool:
    """Register GolmokTools with the ToolsetRegistry; False when the registry is not available."""
    return _registration.register()

# Editor startup hook (the Python plugin runs every init_unreal.py on its paths at editor start).
# Only the agent editor (tools/mac/agent-editor.sh sets GOLMOK_AGENT_EDITOR=1 and enables the Experimental
# ToolsetRegistry/ModelContextProtocol plugins on its command line) registers the Golmok MCP tools. In any
# other editor this file reads one environment variable and does nothing else: no import of unreal, golmok or
# toolset_registry. (The Python plugin itself logs one Display timing line for every startup script.)
# docs/runbooks/mac-agent-editor.md.
import os

if os.environ.get("GOLMOK_AGENT_EDITOR") == "1":
    try:
        from golmok import mcp_toolset

        mcp_toolset.register()
    except Exception as exc:  # noqa: BLE001 - a missing plugin must not break editor start
        try:
            import unreal

            unreal.log_warning(f"golmok: agent editor MCP toolset not registered: {exc!r}")
        except ImportError:
            pass

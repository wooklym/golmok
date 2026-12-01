#!/bin/bash
# Agent editor: a second Unreal Editor, run from its own git worktree, that serves Epic's engine-bundled
# "Unreal MCP" (Experimental ModelContextProtocol plugin, UE 5.8.4) on 127.0.0.1:18765 for Claude sessions.
# The plugins, the port and the user folder are given on the command line only: Golmok.uproject and
# Config/Default*.ini stay untouched, so the owner's editor never loads the plugin. Runbook:
# docs/runbooks/mac-agent-editor.md.
# Usage: ./tools/mac/agent-editor.sh start [--window] | status | stop | args
#   start     start the editor offscreen (-RenderOffscreen, no window) and record its PID
#   --window  start it with a window instead, in the background without taking focus (open -g -n)
#   status    recorded PID, whether it is alive, who listens on the port, MCP initialize ping
#   stop      ask the recorded PID (and only that PID) to quit with SIGTERM
#   args      print the editor arguments, one per line (nothing is started)
source "$(dirname "${BASH_SOURCE[0]}")/../ue/common.sh"

AgentPort=18765
AgentPlugins="ModelContextProtocol,EditorToolset,AutomationTestToolset"
AgentDir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" >/dev/null && pwd)"
UserDir="$RepoRoot/unreal/Golmok/Saved/AgentUser"
PidFile="$UserDir/agent-editor.pid"
# -UserDir moves Saved (config, logs, SaveGames) under UserDir; on macOS the log then leaves ~/Library/Logs
# (확인 2026-12-02: <UserDir>/Saved/Logs/Golmok.log).
LogFile="$UserDir/Saved/Logs/Golmok.log"

# Tool guard: ToolsetRegistrySettings.BlockedNames (UE 5.8.4 ToolsetRegistrySubsystem.h). A matching toolset or
# tool is hidden from list_toolsets/describe_toolset and call_tool refuses it ("Toolset not found"/"Tool not
# found"), also from inside ProgrammaticToolset scripts (확인 2026-12-02). A pattern is a case-insensitive
# substring of the toolset name or of the full tool name (Toolset.Tool); /slashed/ patterns would be regular
# expressions, but none is used: on macOS a '$' inside an argument reached the editor as '"' (확인 2026-12-02).
# Given as -ini: arguments, one per pattern: the same lines in the Saved user ini were NOT applied on 5.8.4
# (확인 2026-12-02), and -ini: splits its value at commas. So patterns are plain text without , $ " \ or spaces.
#   FabToolset, AgentSkillToolset: Fab sign-in/search/install (owner's Epic account); skill files written
#   ProgrammaticToolset: execute_tool_script runs Python whose sandbox only drops exec/eval/compile and checks
#     imports; ().__class__.__base__.__subclasses__() reaches os.system (PR #275 review). Blocked as a whole.
#   AssetTools.read_file: reads text files under /Game, plugin Content and Saved and hands them to the LLM
#   LiveCoding, MCPClient, ConfigSettings: not enabled here; blocked in case a later change enables them
#   the rest: every tool that saves, deletes, moves, writes or imports files, or creates a new package on disk
AgentBlockedNames=(
    "FabToolset"
    "AgentSkillToolset"
    "LiveCoding"
    "MCPClient"
    "ConfigSettings"
    "ProgrammaticToolset"
    "AssetTools.read_file"
    "AssetTools.save_assets"
    "AssetTools.delete"
    "AssetTools.move"
    "AssetTools.duplicate"
    "AssetTools.write_file"
    "AssetTools.create_folder"
    "AssetTools.update_metadata_tags"
    "SceneTools.save_actor"
    "SceneTools.commit_level_instance"
    "SceneTools.create_level_instance"
    "SceneTools.merge_actors"
    ".import_file"
)
AgentIniSection="[/Script/ToolsetRegistry.ToolsetRegistrySettings]"
# Listener address pinned to IPv4 loopback instead of relying on the engine default "localhost"
# (UE 5.8.4 HttpServerConfig.cpp: GEngineIni [HTTPServer.Listeners] DefaultBindAddress; HttpListener.cpp
# treats an IP string with SetIp). status refuses any other address.
AgentBindAddress="127.0.0.1"

agent_listener_pid() {
    # PID listening on 127.0.0.1:$AgentPort, or nothing. lsof exits 1 when there is no listener.
    lsof -nP -t -iTCP:"$AgentPort" -sTCP:LISTEN 2>/dev/null | head -n 1 || true
}

# Every address listening on the port (lsof -F n field), one per line, e.g. 127.0.0.1:18765.
agent_listener_addrs() {
    lsof -nP -iTCP:"$AgentPort" -sTCP:LISTEN -Fn 2>/dev/null | sed -n 's/^n//p' || true
}

agent_recorded_pid() {
    if [ -f "$PidFile" ]; then golmok_trim "$(cat "$PidFile")"; fi
}

# True when PID $1 is alive and its command line carries this worktree's -UserDir (guards against PID reuse).
agent_pid_is_ours() {
    local pid="$1" cmd
    [ -n "$pid" ] || return 1
    cmd="$(ps -o command= -p "$pid" 2>/dev/null || true)"
    case "$cmd" in *"-UserDir=$UserDir"*) return 0 ;; *) return 1 ;; esac
}

# Fills AgentArgs with the editor arguments (also printed by `agent-editor.sh args` for checks).
agent_args() {
    local pattern
    AgentArgs=("$Project"
        "-EnablePlugins=$AgentPlugins"
        "-ModelContextProtocolStartServer"
        "-ModelContextProtocolPort=$AgentPort"
        "-UserDir=$UserDir"
        "-ExecCmds=ModelContextProtocol.EnableAnalytics 0"
        "-ini:Engine:[HTTPServer.Listeners]:DefaultBindAddress=$AgentBindAddress"
        "-NoSplash")
    for pattern in "${AgentBlockedNames[@]}"; do
        case "$pattern" in *[,\$\"\\\ ]*) golmok_die "agent-editor: bad blocked-name pattern: $pattern" ;; esac
        AgentArgs+=("-ini:EditorPerProjectUserSettings:$AgentIniSection:+BlockedNames=$pattern")
    done
}

agent_start() {
    local window="$1" pid listener
    pid="$(agent_recorded_pid)"
    if agent_pid_is_ours "$pid"; then golmok_die "agent-editor: already running (PID $pid). Use status or stop."; fi
    listener="$(agent_listener_pid)"
    if [ -n "$listener" ]; then golmok_die "agent-editor: port $AgentPort is taken by PID $listener; not starting."; fi

    mkdir -p "$UserDir"
    agent_args

    if [ "$window" -eq 1 ]; then
        # -g: do not bring the app to the front. open does not hand back a PID, so find it by our -UserDir.
        open -g -n -a "$UEEditorApp" --env GOLMOK_AGENT_EDITOR=1 --args "${AgentArgs[@]}"
        pid=""
        for _ in $(seq 1 30); do
            pid="$(pgrep -f -- "-UserDir=$UserDir" | head -n 1 || true)"
            if [ -n "$pid" ]; then break; fi
            sleep 1
        done
        [ -n "$pid" ] || golmok_die "agent-editor: started with open, but found no process after 30 s."
    else
        GOLMOK_AGENT_EDITOR=1 nohup "$UEEditor" "${AgentArgs[@]}" -RenderOffscreen >/dev/null 2>&1 &
        pid=$!
    fi
    echo "$pid" > "$PidFile"
    echo "agent-editor: started PID $pid; log $LogFile"
    echo "agent-editor: ready when status shows the listener and an OK ping: $0 status"
}

agent_status() {
    local pid listener rc=0
    pid="$(agent_recorded_pid)"
    listener="$(agent_listener_pid)"
    echo "recorded PID: ${pid:-none}"
    if agent_pid_is_ours "$pid"; then echo "process: alive"; else echo "process: not running"; rc=1; fi
    echo "port $AgentPort listener: ${listener:-none}"
    if [ -n "$listener" ] && [ "$listener" != "$pid" ]; then
        echo "WARNING: the listener is not the recorded agent editor; do not connect." >&2
        rc=1
    fi
    local addr
    while IFS= read -r addr; do
        [ -n "$addr" ] || continue
        echo "listen address: $addr"
        if [ "$addr" != "$AgentBindAddress:$AgentPort" ]; then
            echo "WARNING: port $AgentPort listens on $addr, not $AgentBindAddress; do not connect." >&2
            rc=1
        fi
    done < <(agent_listener_addrs)
    echo "log: $LogFile"
    if [ "$rc" -eq 0 ] && [ -n "$listener" ]; then
        "$GolmokPython" "$AgentDir/uemcp.py" ping || rc=$?
    fi
    return "$rc"
}

agent_stop() {
    local pid i
    pid="$(agent_recorded_pid)"
    if ! agent_pid_is_ours "$pid"; then
        echo "agent-editor: no running agent editor recorded (PID file: ${pid:-none}); nothing signalled."
        rm -f "$PidFile"
        return 0
    fi
    kill -TERM "$pid"
    for i in $(seq 1 60); do
        if ! kill -0 "$pid" 2>/dev/null; then
            rm -f "$PidFile"
            echo "agent-editor: PID $pid exited after ${i} s."
            return 0
        fi
        sleep 1
    done
    golmok_die "agent-editor: PID $pid still running after 60 s; check it by hand (only that PID)."
}

[ "$#" -ge 1 ] || golmok_die "usage: agent-editor.sh start [--window] | status | stop | args"
case "$1" in
    start)
        Window=0
        if [ "$#" -ge 2 ]; then
            [ "$2" = "--window" ] || golmok_die "agent-editor: unknown argument $2"
            Window=1
        fi
        agent_start "$Window"
        ;;
    status) agent_status ;;
    args)
        agent_args
        printf '%s\n' "${AgentArgs[@]}"
        ;;
    stop) agent_stop ;;
    *) golmok_die "usage: agent-editor.sh start [--window] | status | stop | args" ;;
esac

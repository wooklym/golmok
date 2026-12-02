#!/bin/bash
# Re-create a basemap level headlessly: golmok.basemap_import.run(<folder>, level=<level>[, spawn=...]) in UnrealEditor-Cmd
# (-nullrhi -unattended -stdout, no window); the importer saves the level. Mac only - no .ps1 (J-49).
# Usage: ./tools/ue/import-basemap.sh <basemap build folder> [--level /Game/Golmok/Maps/<name>] [--timeout S] [--dry-run]
#   folder     a `golmok-basemap build` output folder: manifest.json (standard JSON - no NaN or Infinity) with
#              what the importer reads checked first: each tile's id (once) and, for each kind it lists, the
#              .glb file (a name, and the file is there) and <kind>_bbox_enu; origin (lat, lon, height_ellipsoidal);
#              attribution (a list of strings).
#              manifest.json names no area; the importer names it after the folder (yeonnam -> Basemap/yeonnam),
#              so the folder name must be letters, digits, _ or - (at most 64).
#   --level    the level to create or update, /Game/Golmok/Maps/<name> (a letter, then letters, digits, _); once.
#              Default /Game/Golmok/Maps/L_Basemap_Yeonnam, but only for a folder named yeonnam.
#   --spawn    where the level's PlayerStart goes (J-53, the importer's spawn of J-50): LAT,LON or LAT,LON,HEADING
#              in decimal degrees (heading: the compass direction the player faces, 0 north, 90 east); once. Checked
#              before the engine starts with the importer's rule: it must lie on a terrain tile of manifest.json.
#              Without it the PlayerStart goes on the terrain nearest the area origin.
#   --timeout  seconds before /usr/bin/timeout stops the engine (default 3600, exit code 124; SIGKILL 30 s later
#              if it is still running - still 124, said on stderr). Without /usr/bin/timeout the run has no time
#              limit and the script says so.
#   --dry-run  check the arguments and print the command; nothing is run or written.
#   --         ends the options (for a folder whose name starts with -).
# Ctrl-C, SIGTERM, closing the terminal (SIGHUP) or Ctrl-\ (SIGQUIT) stops the engine too: the script sends it
# SIGTERM (through timeout, which runs it in another process group and sends SIGKILL 30 s later; without timeout
# the script sends SIGKILL itself 30 s later), waits for it and exits 130, 143, 129 or 131. Without timeout both
# signals go to the engine's pid only: its child processes get none. This holds also when the output goes into a
# pipe whose reader is gone (2>&1 | tee log, then Ctrl-C or a closed terminal): the stop ignores SIGPIPE.
# The folder, the level and the spawn reach Python only through the environment (GOLMOK_BASEMAP_FOLDER,
# GOLMOK_BASEMAP_LEVEL, GOLMOK_BASEMAP_SPAWN - always set, empty without --spawn):
# the generated script is a fixed text in a temporary folder that is removed at exit.
# Exit code: the engine's (124 when the time limit stopped it, also when that took SIGKILL - timeout itself then
# ends by SIGKILL, which the shell reports as 137; 137 stays when the engine was killed before the limit). Tests
# only: GOLMOK_IMPORT_TEST_GRACE (1-9) replaces the 30 s and GOLMOK_IMPORT_TEST_START_PAUSE (1-9) waits that many
# seconds between starting the engine and recording its pid. Success is the importer's log line
# "LogPython: Basemap <area>: <n> actors placed. Attribution: ..." in the log named on the last line. When the
# engine exits 0 without it the script warns on stderr and keeps exit code 0: no real run has shown yet that
# -stdout carries the LogPython lines (the editor log ~/Library/Logs/Unreal Engine/GolmokEditor/ has them).
# An editor that has the same level open can conflict with the save: close the level (or the editor) first.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

golmok_import_usage() {
    awk 'NR > 1 && /^source / {exit} NR > 1 {sub(/^# ?/, ""); print}' "${BASH_SOURCE[0]}"
}

golmok_import_folder() {
    [ "$FolderGiven" -eq 0 ] || golmok_die "import-basemap: unexpected argument $1"
    Folder="$1"
    FolderGiven=1
}

golmok_import_spawn() {
    [ "$SpawnGiven" -eq 0 ] || golmok_die "import-basemap: --spawn given twice"
    Spawn="$1"
    SpawnGiven=1
}

golmok_import_level() {
    [ "$LevelGiven" -eq 0 ] || golmok_die "import-basemap: --level given twice"
    Level="$1"
    LevelGiven=1
}

# Ctrl-C reaches only this script: /usr/bin/timeout (macOS, without --foreground) runs the engine in its own
# process group. So the engine is stopped from here: SIGTERM to the child (timeout passes it on and sends SIGKILL
# $Grace s later; without timeout the child is the engine and this function sends SIGKILL after $Grace s), then
# wait for it; the EXIT trap removes the temporary folder. A signal between starting the engine and recording its
# pid finds Child=pending and takes the pid from $!. Its messages go to fd 3, the script's stderr (the wait below
# has stderr on /dev/null, and a trap that runs during it would inherit that); stderr may be a closed terminal
# (SIGHUP) or a pipe whose reader is gone (2>&1 | tee, then Ctrl-C): SIGPIPE is ignored first (R297: the first
# echo raised it, bash died before the SIGTERM and the engine ran on), and each echo has || true.
golmok_import_stop() {
    trap '' INT TERM HUP QUIT PIPE
    [ "$Child" != pending ] || Child="${!:-}"
    if [ -n "$Child" ]; then
        echo "import-basemap: $2 - stopping the engine (SIGTERM to pid $Child) and waiting for it" >&3 || true
        kill -TERM "$Child" 2>/dev/null || true
        if [ "$HasLimit" -eq 0 ]; then
            Waited=0
            while kill -0 "$Child" 2>/dev/null && [ "$Waited" -lt $((Grace * 10)) ]; do
                sleep 0.1
                Waited=$((Waited + 1))
            done
            if kill -0 "$Child" 2>/dev/null; then
                echo "import-basemap: the engine is still running after $Grace s - SIGKILL to pid $Child" >&3 || true
                kill -KILL "$Child" 2>/dev/null || true
            fi
        fi
        wait "$Child" 2>/dev/null || true
    fi
    exit "$1"
}

Folder=""
FolderGiven=0
Level=""
LevelGiven=0
Spawn=""
SpawnGiven=0
Limit=3600
Grace=30
DryRun=0
Child=""
HasLimit=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        -h | --help) golmok_import_usage; exit 0 ;;
        --level) [ "$#" -ge 2 ] || golmok_die "import-basemap: --level needs a value"; golmok_import_level "$2"; shift 2 ;;
        --level=*) golmok_import_level "${1#--level=}"; shift ;;
        --spawn) [ "$#" -ge 2 ] || golmok_die "import-basemap: --spawn needs a value"; golmok_import_spawn "$2"; shift 2 ;;
        --spawn=*) golmok_import_spawn "${1#--spawn=}"; shift ;;
        --timeout) [ "$#" -ge 2 ] || golmok_die "import-basemap: --timeout needs a value"; Limit="$2"; shift 2 ;;
        --timeout=*) Limit="${1#--timeout=}"; shift ;;
        --dry-run) DryRun=1; shift ;;
        --) shift; for a in "$@"; do golmok_import_folder "$a"; done; break ;;
        -*) golmok_die "import-basemap: unknown option $1" ;;
        *) golmok_import_folder "$1"; shift ;;
    esac
done
[ "$FolderGiven" -eq 1 ] || golmok_die "import-basemap: give the basemap build folder (see --help)"
LimitPattern='^[1-9][0-9]{0,5}$'
[[ "$Limit" =~ $LimitPattern ]] || golmok_die "import-basemap: --timeout must be whole seconds from 1 to 999999 (got '$Limit')"
# Tests only (the header): a short grace and a pause in the start window, each 1 to 9 s.
case "${GOLMOK_IMPORT_TEST_GRACE:-}" in "") ;; [1-9]) Grace="$GOLMOK_IMPORT_TEST_GRACE" ;; *) golmok_die "import-basemap: GOLMOK_IMPORT_TEST_GRACE is for tests only and must be 1 to 9" ;; esac
case "${GOLMOK_IMPORT_TEST_START_PAUSE:-}" in "" | [1-9]) ;; *) golmok_die "import-basemap: GOLMOK_IMPORT_TEST_START_PAUSE is for tests only and must be 1 to 9" ;; esac
LevelPattern='^/Game/Golmok/Maps/[A-Za-z][A-Za-z0-9_]{0,63}$'
if [ "$LevelGiven" -eq 1 ] && ! [[ "$Level" =~ $LevelPattern ]]; then
    golmok_die "import-basemap: --level must be /Game/Golmok/Maps/<name>, the name a letter then letters, digits or _ (got '$Level')"
fi
SpawnPattern='^-?[0-9]{1,3}([.][0-9]{1,9})?,-?[0-9]{1,3}([.][0-9]{1,9})?(,-?[0-9]{1,3}([.][0-9]{1,9})?)?$'
if [ "$SpawnGiven" -eq 1 ] && ! [[ "$Spawn" =~ $SpawnPattern ]]; then
    golmok_die "import-basemap: --spawn must be LAT,LON or LAT,LON,HEADING in decimal degrees, for example 37.5605,126.9236,45 (got '$Spawn')"
fi

[ -d "$Folder" ] || golmok_die "import-basemap: not a folder: $Folder"
# ./ keeps CDPATH out of the cd; pwd gives the absolute path the importer will see.
case "$Folder" in /*) ;; *) Folder="./$Folder" ;; esac
Folder="$(cd -- "$Folder" >/dev/null && pwd)"
Area="${Folder##*/}"
[ -n "$Area" ] || golmok_die "import-basemap: the folder has no name to use as the area: $Folder"
# The importer has no rule of its own: the area becomes /Game/Golmok/Basemap/<area> and the actor folder
# Basemap/<area>, so the name takes the repo's rule for such path names (golmok._pure.NAME_RE).
AreaPattern='^[A-Za-z0-9_-]{1,64}$'
[[ "$Area" =~ $AreaPattern ]] ||
    golmok_die "import-basemap: the folder name '$Area' cannot be the area name (/Game/Golmok/Basemap/<area>): use letters, digits, _ or -, at most 64"
[ -f "$Folder/manifest.json" ] || golmok_die "import-basemap: no manifest.json in $Folder"
# The path goes to Python as an argument (no jq on stock macOS); the output is "<tiles> <tile files present>".
Tiles="$("$GolmokPython" - "$Folder" <<'PY'
import json
import math
import os
import sys

folder = sys.argv[1]


class NotJson(ValueError):
    pass


def constant(name):
    raise NotJson(name)


try:
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f, parse_constant=constant)
except NotJson as error:
    print(f"manifest.json has {error}, which JSON does not allow")
    sys.exit(1)
except RecursionError:
    print("manifest.json is nested too deeply to read")
    sys.exit(1)
except (OSError, ValueError) as error:
    print(f"manifest.json is not readable JSON ({type(error).__name__})")
    sys.exit(1)
tiles = manifest.get("tiles") if isinstance(manifest, dict) else None
if not isinstance(tiles, list) or not tiles:
    print("manifest.json lists no tiles")
    sys.exit(1)


def number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def point(value):
    return isinstance(value, list) and len(value) == 3 and all(number(v) for v in value)


# What golmok.basemap_import.run reads, checked before the engine starts (it reads origin and attribution only
# after it has imported and saved the meshes): tile["id"], for each kind a tile lists the file folder/<uri>
# (a missing one stops the importer half way, after it saved the earlier meshes) and tile["<kind>_bbox_enu"],
# origin["lat"|"lon"|"height_ellipsoidal"], " / ".join(attribution). An id twice would give two actors one label.
seen = set()
for k, tile in enumerate(tiles):
    if not isinstance(tile, dict) or not isinstance(tile.get("id"), str) or not tile["id"]:
        print(f"manifest.json tile {k} has no id")
        sys.exit(1)
    if tile["id"] in seen:
        print(f"manifest.json tile {tile['id']} is listed twice")
        sys.exit(1)
    seen.add(tile["id"])
    for kind in ("terrain", "buildings"):
        uri = tile.get(kind)
        if not uri:
            continue
        if not isinstance(uri, str):
            print(f"manifest.json tile {tile['id']} has a {kind} entry that is not a file name")
            sys.exit(1)
        box = tile.get(f"{kind}_bbox_enu")
        if not (isinstance(box, list) and len(box) == 2 and all(point(p) for p in box)):
            print(f"manifest.json tile {tile['id']} has no {kind}_bbox_enu (two points of three numbers)")
            sys.exit(1)
        if not os.path.isfile(os.path.join(folder, uri)):
            print(f"manifest.json tile {tile['id']} lists {kind} {uri}, which is not in the folder")
            sys.exit(1)
origin = manifest.get("origin")
if not isinstance(origin, dict) or not all(number(origin.get(key)) for key in ("lat", "lon", "height_ellipsoidal")):
    print("manifest.json has no origin with numbers lat, lon and height_ellipsoidal")
    sys.exit(1)
attribution = manifest.get("attribution")
if not isinstance(attribution, list) or not all(isinstance(line, str) for line in attribution):
    print("manifest.json has no attribution list of strings")
    sys.exit(1)
present = sum(1 for tile in tiles for kind in ("terrain", "buildings") if tile.get(kind))
if present == 0:
    print("manifest.json lists no tile files")
    sys.exit(1)
print(len(tiles), present)
PY
)" || golmok_die "import-basemap: ${Tiles:-the manifest check failed} ($Folder)"
if [ "$LevelGiven" -eq 0 ]; then
    [ "$Area" = yeonnam ] || golmok_die "import-basemap: give --level for the folder '$Area' - the default /Game/Golmok/Maps/L_Basemap_Yeonnam is only for a folder named yeonnam (manifest.json names no area; the importer uses the folder name)"
    Level="/Game/Golmok/Maps/L_Basemap_Yeonnam"
fi
if [ "$SpawnGiven" -eq 1 ]; then
    # J-53: the importer's own rule (golmok._pure.spawn_level_cm, J-50) on this manifest, before the engine starts.
    SpawnAt="$("$GolmokPython" -B -I - "$RepoRoot/unreal/Golmok/Content/Python" "$Folder" "$Spawn" <<'PY'
import json
import os
import sys

sys.path.insert(0, sys.argv[1])
from golmok import _pure  # noqa: E402 - the standard library only, no editor

with open(os.path.join(sys.argv[2], "manifest.json"), encoding="utf-8") as f:
    manifest = json.load(f)
spawn = tuple(float(v) for v in sys.argv[3].split(","))
boxes = [tile["terrain_bbox_enu"] for tile in manifest["tiles"] if tile.get("terrain")]
try:
    x, y, yaw = _pure.spawn_level_cm(manifest["origin"], spawn, boxes)
except ValueError as error:
    print(error)
    sys.exit(1)
print(f"east {round(x / 100)} m, north {round(-y / 100)} m of the area origin, yaw {yaw:g}")
PY
)" || golmok_die "import-basemap: ${SpawnAt:-the spawn check failed}"
fi
echo "import-basemap: folder $Folder (area $Area: ${Tiles% *} tiles in manifest.json, ${Tiles#* } tile files present)"
[ "$SpawnGiven" -eq 0 ] || echo "import-basemap: spawn $Spawn: $SpawnAt (the PlayerStart goes on the terrain there, or near the origin if a roof is there)"
if [ -f "$RepoRoot/unreal/Golmok/Content/Golmok/Maps/${Level##*/}.umap" ]; then
    echo "import-basemap: level $Level (its .umap exists: the importer opens it and replaces the actors in Basemap/$Area)"
else
    echo "import-basemap: level $Level (no .umap yet: the importer creates it with the dev-level lighting)"
fi
golmok_require_editor_cmd

TimeoutBin="${GOLMOK_TIMEOUT_BIN:-/usr/bin/timeout}"
if [ -x "$TimeoutBin" ]; then HasLimit=1; fi
Script="TEMP/import_basemap.py"
if [ "$DryRun" -eq 0 ]; then
    Tmp="$(mktemp -d "${TMPDIR:-/tmp}/golmok-import-basemap.XXXXXX")"
    trap 'rm -rf "$Tmp"' EXIT
    exec 3>&2
    trap 'golmok_import_stop 130 SIGINT' INT
    trap 'golmok_import_stop 143 SIGTERM' TERM
    trap 'golmok_import_stop 129 SIGHUP' HUP
    trap 'golmok_import_stop 131 SIGQUIT' QUIT
    # -ExecutePythonScript=<file> stops at the first space (UE command line parsing).
    case "$Tmp" in *[[:space:]]*) golmok_die "import-basemap: the temporary folder has a space ($Tmp); set TMPDIR to a path without one" ;; esac
    Script="$Tmp/import_basemap.py"
    cat >"$Script" <<'PY'
# Written by tools/ue/import-basemap.sh. The folder, the level and the spawn come from the environment, not from this text.
import os

import golmok.basemap_import as basemap_import

spawn = os.environ.get("GOLMOK_BASEMAP_SPAWN", "")
extra = {"spawn": tuple(float(v) for v in spawn.split(","))} if spawn else {}
basemap_import.run(os.environ["GOLMOK_BASEMAP_FOLDER"], level=os.environ["GOLMOK_BASEMAP_LEVEL"], **extra)
PY
fi
if [ "$HasLimit" -eq 1 ]; then Run=("$TimeoutBin" -k "$Grace" "$Limit" "$UEEditorCmd"); else Run=("$UEEditorCmd"); fi
Run+=("$Project" "-ExecutePythonScript=$Script" -nullrhi -unattended -stdout)

if [ "$DryRun" -eq 1 ]; then
    echo "import-basemap: dry run - nothing run or written; the command (TEMP is a temporary folder made at run time):"
    printf '%q ' "GOLMOK_BASEMAP_FOLDER=$Folder" "GOLMOK_BASEMAP_LEVEL=$Level" ${Spawn:+"GOLMOK_BASEMAP_SPAWN=$Spawn"} "${Run[@]}"
    echo
    exit 0
fi
if [ "$HasLimit" -eq 0 ]; then
    echo "import-basemap: no $TimeoutBin - the engine runs without a time limit" >&2
fi
Work="$RepoRoot/unreal/Golmok/Saved/Golmok/import-basemap"
mkdir -p "$Work"
Log="$Work/import-$(date +%Y%m%d-%H%M%S)-$$.log"
echo "import-basemap: running the importer headless; the engine output goes to $Log"
rc=0
Started=$SECONDS
# In the background so that the traps run at once (bash runs a trap only after a foreground child); fd 3 (the
# stop messages) is closed in it, so that no engine process keeps the script's stderr open.
Child=pending
GOLMOK_BASEMAP_FOLDER="$Folder" GOLMOK_BASEMAP_LEVEL="$Level" GOLMOK_BASEMAP_SPAWN="$Spawn" "${Run[@]}" >"$Log" 2>&1 </dev/null 3>&- &
[ -z "${GOLMOK_IMPORT_TEST_START_PAUSE:-}" ] || sleep "$GOLMOK_IMPORT_TEST_START_PAUSE"
Child=$!
# { } 2>/dev/null: bash's own "Killed: 9" line for a child ended by SIGKILL.
{ wait "$Child" || rc=$?; } 2>/dev/null
Child=""
Killed=""
# macOS timeout -k ends itself by SIGKILL too (man timeout: "most shells report as 137"): that is the limit
# when it came at or after $Limit s.
if [ "$HasLimit" -eq 1 ] && [ "$rc" -eq 137 ] && [ $((SECONDS - Started)) -ge "$Limit" ]; then
    rc=124
    Killed=" (it did not end on SIGTERM: SIGKILL $Grace s later)"
fi
if [ "$HasLimit" -eq 1 ] && [ "$rc" -eq 124 ]; then
    echo "import-basemap: the time limit ($Limit s) stopped the engine$Killed" >&2
fi
Found=no
# The area goes to awk through the environment (awk -v would read backslashes in it as escapes).
if GOLMOK_LINE="LogPython: Basemap $Area: " awk 'index($0, ENVIRON["GOLMOK_LINE"]) && index($0, " actors placed. Attribution: ") {f = 1} END {exit !f}' "$Log"; then
    Found=yes
fi
if [ "$rc" -eq 0 ] && [ "$Found" = no ]; then
    echo "import-basemap: warning - the engine exited 0 but its log has no importer line: the import may have done nothing (or -stdout lacks the LogPython lines - see the editor log)" >&2
fi
echo "import-basemap: engine exit $rc; log $Log - success only if it has the importer's line \"LogPython: Basemap $Area: <n> actors placed. Attribution: ...\" (found: $Found)"
exit "$rc"

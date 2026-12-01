#!/bin/bash
# Re-create a basemap level headlessly: golmok.basemap_import.run(<folder>, level=<level>) in UnrealEditor-Cmd
# (-nullrhi -unattended -stdout, no window); the importer saves the level. Mac only - no .ps1 (J-49).
# Usage: ./tools/ue/import-basemap.sh <basemap build folder> [--level /Game/Golmok/Maps/<name>] [--timeout S] [--dry-run]
#   folder     a `golmok-basemap build` output folder: manifest.json listing at least one tile whose .glb is there.
#              manifest.json names no area; the importer names it after the folder (yeonnam -> Basemap/yeonnam).
#   --level    the level to create or update, /Game/Golmok/Maps/<name> (a letter, then letters, digits, _).
#              Default /Game/Golmok/Maps/L_Basemap_Yeonnam, but only for a folder named yeonnam.
#   --timeout  seconds before /usr/bin/timeout stops the engine (default 3600, exit code 124). Without
#              /usr/bin/timeout the run has no time limit and the script says so.
#   --dry-run  check the arguments and print the command; nothing is run or written.
# The folder and the level reach Python only through the environment (GOLMOK_BASEMAP_FOLDER, GOLMOK_BASEMAP_LEVEL):
# the generated script is a fixed text in a temporary folder that is removed at exit.
# Exit code: the engine's (124 when the time limit stopped it). Success is the importer's log line
# "LogPython: Basemap <area>: <n> actors placed. Attribution: ..." in the log named on the last line.
# An editor that has the same level open can conflict with the save: close the level (or the editor) first.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

golmok_import_usage() {
    awk 'NR > 1 && /^source / {exit} NR > 1 {sub(/^# ?/, ""); print}' "${BASH_SOURCE[0]}"
}

Folder=""
FolderGiven=0
Level=""
LevelGiven=0
Limit=3600
DryRun=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        -h | --help) golmok_import_usage; exit 0 ;;
        --level) [ "$#" -ge 2 ] || golmok_die "import-basemap: --level needs a value"; Level="$2"; LevelGiven=1; shift 2 ;;
        --level=*) Level="${1#--level=}"; LevelGiven=1; shift ;;
        --timeout) [ "$#" -ge 2 ] || golmok_die "import-basemap: --timeout needs a value"; Limit="$2"; shift 2 ;;
        --timeout=*) Limit="${1#--timeout=}"; shift ;;
        --dry-run) DryRun=1; shift ;;
        -*) golmok_die "import-basemap: unknown option $1" ;;
        *) [ "$FolderGiven" -eq 0 ] || golmok_die "import-basemap: unexpected argument $1"; Folder="$1"; FolderGiven=1; shift ;;
    esac
done
[ "$FolderGiven" -eq 1 ] || golmok_die "import-basemap: give the basemap build folder (see --help)"
LimitPattern='^[1-9][0-9]{0,5}$'
[[ "$Limit" =~ $LimitPattern ]] || golmok_die "import-basemap: --timeout must be whole seconds from 1 to 999999 (got '$Limit')"
LevelPattern='^/Game/Golmok/Maps/[A-Za-z][A-Za-z0-9_]{0,63}$'
if [ "$LevelGiven" -eq 1 ] && ! [[ "$Level" =~ $LevelPattern ]]; then
    golmok_die "import-basemap: --level must be /Game/Golmok/Maps/<name>, the name a letter then letters, digits or _ (got '$Level')"
fi

[ -d "$Folder" ] || golmok_die "import-basemap: not a folder: $Folder"
# ./ keeps CDPATH out of the cd; pwd gives the absolute path the importer will see.
case "$Folder" in /*) ;; *) Folder="./$Folder" ;; esac
Folder="$(cd -- "$Folder" >/dev/null && pwd)"
Area="${Folder##*/}"
[ -n "$Area" ] || golmok_die "import-basemap: the folder has no name to use as the area: $Folder"
[ -f "$Folder/manifest.json" ] || golmok_die "import-basemap: no manifest.json in $Folder"
# The path goes to Python as an argument (no jq on stock macOS); the output is "<tiles> <tile files present>".
Tiles="$("$GolmokPython" - "$Folder" <<'PY'
import json
import os
import sys

folder = sys.argv[1]
try:
    with open(os.path.join(folder, "manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
except (OSError, ValueError) as error:
    print(f"manifest.json is not readable JSON ({type(error).__name__})")
    sys.exit(1)
tiles = manifest.get("tiles") if isinstance(manifest, dict) else None
if not isinstance(tiles, list) or not tiles:
    print("manifest.json lists no tiles")
    sys.exit(1)
present = 0
for tile in tiles:
    for kind in ("terrain", "buildings"):
        uri = tile.get(kind) if isinstance(tile, dict) else None
        if isinstance(uri, str) and uri and os.path.isfile(os.path.join(folder, uri)):
            present += 1
if present == 0:
    print("none of the tile files that manifest.json lists is in the folder")
    sys.exit(1)
print(len(tiles), present)
PY
)" || golmok_die "import-basemap: $Tiles ($Folder)"
if [ "$LevelGiven" -eq 0 ]; then
    [ "$Area" = yeonnam ] || golmok_die "import-basemap: give --level for the folder '$Area' - the default /Game/Golmok/Maps/L_Basemap_Yeonnam is only for a folder named yeonnam (manifest.json names no area; the importer uses the folder name)"
    Level="/Game/Golmok/Maps/L_Basemap_Yeonnam"
fi
echo "import-basemap: folder $Folder (area $Area: ${Tiles% *} tiles in manifest.json, ${Tiles#* } tile files present)"
if [ -f "$RepoRoot/unreal/Golmok/Content/Golmok/Maps/${Level##*/}.umap" ]; then
    echo "import-basemap: level $Level (its .umap exists: the importer opens it and replaces the actors in Basemap/$Area)"
else
    echo "import-basemap: level $Level (no .umap yet: the importer creates it with the dev-level lighting)"
fi
golmok_require_editor_cmd

TimeoutBin="${GOLMOK_TIMEOUT_BIN:-/usr/bin/timeout}"
HasLimit=0
if [ -x "$TimeoutBin" ]; then HasLimit=1; fi
Script="TEMP/import_basemap.py"
if [ "$DryRun" -eq 0 ]; then
    Tmp="$(mktemp -d "${TMPDIR:-/tmp}/golmok-import-basemap.XXXXXX")"
    trap 'rm -rf "$Tmp"' EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    # -ExecutePythonScript=<file> stops at the first space (UE command line parsing).
    case "$Tmp" in *[[:space:]]*) golmok_die "import-basemap: the temporary folder has a space ($Tmp); set TMPDIR to a path without one" ;; esac
    Script="$Tmp/import_basemap.py"
    cat >"$Script" <<'PY'
# Written by tools/ue/import-basemap.sh. The folder and the level come from the environment, not from this text.
import os

import golmok.basemap_import as basemap_import

basemap_import.run(os.environ["GOLMOK_BASEMAP_FOLDER"], level=os.environ["GOLMOK_BASEMAP_LEVEL"])
PY
fi
if [ "$HasLimit" -eq 1 ]; then Run=("$TimeoutBin" "$Limit" "$UEEditorCmd"); else Run=("$UEEditorCmd"); fi
Run+=("$Project" "-ExecutePythonScript=$Script" -nullrhi -unattended -stdout)

if [ "$DryRun" -eq 1 ]; then
    echo "import-basemap: dry run - nothing run or written; the command (TEMP is a temporary folder made at run time):"
    printf '%q ' "GOLMOK_BASEMAP_FOLDER=$Folder" "GOLMOK_BASEMAP_LEVEL=$Level" "${Run[@]}"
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
GOLMOK_BASEMAP_FOLDER="$Folder" GOLMOK_BASEMAP_LEVEL="$Level" "${Run[@]}" >"$Log" 2>&1 </dev/null || rc=$?
if [ "$HasLimit" -eq 1 ] && [ "$rc" -eq 124 ]; then
    echo "import-basemap: the time limit ($Limit s) stopped the engine" >&2
fi
Found=no
# The area goes to awk through the environment (awk -v would read backslashes in it as escapes).
if GOLMOK_LINE="LogPython: Basemap $Area: " awk 'index($0, ENVIRON["GOLMOK_LINE"]) && index($0, " actors placed. Attribution: ") {f = 1} END {exit !f}' "$Log"; then
    Found=yes
fi
echo "import-basemap: engine exit $rc; log $Log - success only if it has the importer's line \"LogPython: Basemap $Area: <n> actors placed. Attribution: ...\" (found: $Found)"
exit "$rc"

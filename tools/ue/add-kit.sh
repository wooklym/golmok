#!/bin/bash
# Build the alley level (QA15): unpack the Quaternius "Downtown City MegaKit [Standard]" (CC0 1.0,
# Content/Golmok/Kit/ATTRIBUTION.md), check the zip's size and sha256 and build /Game/Golmok/Maps/L_Alley with
# golmok.kit_alley.run (mesh import into /Game/GolmokLocal/Kit/Downtown, materials, the level). Nothing of it is
# committed to git; run once per checkout, after add-mannequin.sh and add-human.sh. Mac only.
# Usage: ./tools/ue/add-kit.sh [--zip <file>] [--force] [--dry-run]
#   --zip <file>  the kit's zip; default unreal/Golmok/Saved/Golmok/add-kit/kit.zip
#   --force       import the meshes and make the materials again even when they are already there
#   --dry-run     print what would be checked and run; nothing is unpacked, run or written
# The zip is not downloaded by this script: the kit's page hands it out through a web form. Get the free
# "Standard" zip in a browser from the page named in golmok.kit_alley (KIT_PAGE) and pass it with --zip.
# The zip's name, size and sha256 come from golmok.kit_alley.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

Force=0
DryRun=0
Work="$RepoRoot/unreal/Golmok/Saved/Golmok/add-kit"
Zip="$Work/kit.zip"
while [ "$#" -gt 0 ]; do
    case "$1" in
        --zip) [ "$#" -ge 2 ] || golmok_die "add-kit: --zip needs a file"; Zip="$2"; shift 2 ;;
        --force) Force=1; shift ;;
        --dry-run) DryRun=1; shift ;;
        -h | --help) awk 'NR > 1 && /^source / {exit} NR > 1 {sub(/^# ?/, ""); print}' "${BASH_SOURCE[0]}"; exit 0 ;;
        *) golmok_die "add-kit: unknown argument $1" ;;
    esac
done
[ "$DryRun" -eq 1 ] || golmok_require_editor_cmd

# "<bytes> <sha256> <page>" read from the module without the editor (a stub stands in for `unreal`).
Pin="$("$GolmokPython" -B -I - "$RepoRoot/unreal/Golmok/Content/Python/golmok/kit_alley.py" <<'PY'
import importlib.util
import sys
import types

sys.modules["unreal"] = types.ModuleType("unreal")
spec = importlib.util.spec_from_file_location("kit_alley", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
print(module.ZIP_BYTES, module.ZIP_SHA256, module.KIT_PAGE)
PY
)" || golmok_die "add-kit: could not read the zip's pin from golmok/kit_alley.py"
read -r Bytes Sha Page <<<"$Pin"
Src="$Work/src"

if [ "$DryRun" -eq 1 ]; then
    echo "add-kit: dry run - nothing unpacked, run or written"
    echo "  zip $Zip  $Bytes bytes  sha256 $Sha  (from $Page)"
    echo "  then: GOLMOK_KIT_SRC=$Src GOLMOK_KIT_FORCE=$Force $UEEditorCmd $Project -run=pythonscript -script=<temporary file> -unattended -nosplash"
    exit 0
fi

[ -f "$Zip" ] || golmok_die "add-kit: no zip at $Zip - get the free Standard zip from $Page and pass it with --zip"
Got="$(shasum -a 256 "$Zip" | cut -d ' ' -f 1)"
[ "$Got" = "$Sha" ] || golmok_die "add-kit: $Zip has sha256 $Got, expected $Sha - not used"
if [ ! -d "$Src/Textures" ] || [ ! -d "$Src/Exports" ]; then
    echo "add-kit: unpacking the kit"
    rm -rf "$Src.part"
    mkdir -p "$Src.part"
    unzip -q -o "$Zip" -d "$Src.part" || golmok_die "add-kit: could not unpack $Zip"
    [ -d "$Src.part/Textures" ] && [ -d "$Src.part/Exports" ] ||
        golmok_die "add-kit: the zip has no Textures and Exports folders at its top ($Src.part)"
    rm -rf "$Src"
    mv "$Src.part" "$Src"
fi

Tmp="$(mktemp -d "${TMPDIR:-/tmp}/golmok-add-kit.XXXXXX")"
trap 'rm -rf "$Tmp"' EXIT
case "$Tmp" in *[[:space:]]*) golmok_die "add-kit: the temporary folder has a space ($Tmp); set TMPDIR to a path without one" ;; esac
cat >"$Tmp/add_kit.py" <<'PY'
# Written by tools/ue/add-kit.sh. The folder and the force flag come from the environment.
import os

import golmok.kit_alley as kit_alley

kit_alley.run(os.environ["GOLMOK_KIT_SRC"], force=os.environ.get("GOLMOK_KIT_FORCE") == "1")
PY
Log="$Work/add-kit-$(date +%Y%m%d-%H%M%S)-$$.log"
echo "add-kit: building the alley headless; the engine output goes to $Log"
rc=0
GOLMOK_KIT_SRC="$Src" GOLMOK_KIT_FORCE="$Force" "$UEEditorCmd" "$Project" -run=pythonscript "-script=$Tmp/add_kit.py" \
    -unattended -nosplash "-abslog=$Log" >/dev/null 2>&1 </dev/null || rc=$?
if grep -a -q "LogPython: kit_alley: done - " "$Log"; then
    echo "add-kit: done - $(grep -a -o 'kit_alley: done - .*' "$Log" | tail -1)"
    exit 0
fi
echo "add-kit: the build did not finish (engine exit $rc); see $Log" >&2
grep -a "kit_alley" "$Log" | tail -5 >&2 || true
exit 1

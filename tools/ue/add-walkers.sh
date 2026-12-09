#!/bin/bash
# Add the walker avatars (QA27-G): download every file of the two avatars listed in
# golmok.walker_avatars (Microsoft Rocketbox avatars, MIT licence, Content/Golmok/Characters/
# ATTRIBUTION.md) from the pinned commit, check every file's sha256 and import them with
# golmok.walker_avatars.run. Not committed to git; run once per checkout. add-human.sh must be run
# first - it builds the player character's skeleton, and every walker avatar uses that skeleton.
# Mac only.
# Usage: ./tools/ue/add-walkers.sh [--force] [--dry-run]
#   --force    re-import the avatars even when they are already in the project
#   --dry-run  print what would be downloaded and run; nothing is downloaded, run or written
# The files are kept in unreal/Golmok/Saved/Golmok/add-human/walkers/<avatar>/<name> and are not
# downloaded again when their sha256 matches. The file list, the commit and the hashes come from
# golmok.walker_avatars.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

Force=0
DryRun=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --force) Force=1; shift ;;
        --dry-run) DryRun=1; shift ;;
        -h | --help) awk 'NR > 1 && /^source / {exit} NR > 1 {sub(/^# ?/, ""); print}' "${BASH_SOURCE[0]}"; exit 0 ;;
        *) golmok_die "add-walkers: unknown argument $1" ;;
    esac
done
[ -e "$RepoRoot/unreal/Golmok/Content/Characters/Mannequins" ] || [ "$DryRun" -eq 1 ] ||
    golmok_die "add-walkers: the mannequin pack is missing - run ./tools/ue/add-mannequin.sh first"
golmok_require_editor_cmd

# Same parent as add-human.sh's download folder (Src="$Work/src" there); the module wants <src>/<avatar>/.
Work="$RepoRoot/unreal/Golmok/Saved/Golmok/add-human"
Src="$Work/walkers"
# "<avatar> <name> <sha256> <url>" per file, read from the module without the editor (a stub stands in for
# `unreal`; the module imports golmok.human_character, so Content/Python goes on sys.path).
List="$("$GolmokPython" -B -I - "$RepoRoot/unreal/Golmok/Content/Python/golmok/walker_avatars.py" <<'PY'
import os
import sys
import types

sys.modules["unreal"] = types.ModuleType("unreal")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(sys.argv[1]))))

import golmok.walker_avatars as module  # noqa: E402

for avatar in sorted(module.AVATARS):
    for name in sorted(module.AVATARS[avatar]):
        print(avatar, name, module.AVATARS[avatar][name][1], module.source_url(avatar, name))
PY
)" || golmok_die "add-walkers: could not read the file list from golmok/walker_avatars.py"

if [ "$DryRun" -eq 1 ]; then
    echo "add-walkers: dry run - nothing downloaded, run or written"
    echo "$List" | while read -r Avatar Name Sha Url; do echo "  $Avatar/$Name  sha256 $Sha  from $Url"; done
    echo "  then: GOLMOK_WALKERS_SRC=$Src GOLMOK_WALKERS_FORCE=$Force $UEEditorCmd $Project -run=pythonscript -script=<temporary file> -unattended -nosplash"
    exit 0
fi

mkdir -p "$Src"
echo "$List" | while read -r Avatar Name Sha Url; do
    mkdir -p "$Src/$Avatar"
    File="$Src/$Avatar/$Name"
    if [ -f "$File" ] && [ "$(shasum -a 256 "$File" | cut -d ' ' -f 1)" = "$Sha" ]; then
        echo "add-walkers: $Avatar/$Name is already there (sha256 ok)"
        continue
    fi
    echo "add-walkers: downloading $Avatar/$Name"
    curl --fail --silent --show-error --location --output "$File.part" "$Url" ||
        golmok_die "add-walkers: download failed: $Url"
    Got="$(shasum -a 256 "$File.part" | cut -d ' ' -f 1)"
    [ "$Got" = "$Sha" ] || golmok_die "add-walkers: $Avatar/$Name has sha256 $Got, expected $Sha - not used ($File.part)"
    mv "$File.part" "$File"
done

Tmp="$(mktemp -d "${TMPDIR:-/tmp}/golmok-add-walkers.XXXXXX")"
trap 'rm -rf "$Tmp"' EXIT
case "$Tmp" in *[[:space:]]*) golmok_die "add-walkers: the temporary folder has a space ($Tmp); set TMPDIR to a path without one" ;; esac
cat >"$Tmp/add_walkers.py" <<'PY'
# Written by tools/ue/add-walkers.sh. The folder and the force flag come from the environment.
import os

import unreal

import golmok.walker_avatars as walker_avatars

try:
    walker_avatars.run(os.environ["GOLMOK_WALKERS_SRC"], force=os.environ.get("GOLMOK_WALKERS_FORCE") == "1")
except Exception as error:  # noqa: BLE001 - the script below looks for this line
    unreal.log_error(f"walker_avatars: failed: {error}")
    raise
PY
Log="$Work/add-walkers-$(date +%Y%m%d-%H%M%S)-$$.log"
echo "add-walkers: importing the avatars headless; the engine output goes to $Log"
rc=0
GOLMOK_WALKERS_SRC="$Src" GOLMOK_WALKERS_FORCE="$Force" "$UEEditorCmd" "$Project" -run=pythonscript "-script=$Tmp/add_walkers.py" \
    -unattended -nosplash "-abslog=$Log" >/dev/null 2>&1 </dev/null || rc=$?
if grep -a -q "LogPython: walker_avatars: .* avatars ready" "$Log"; then
    echo "add-walkers: done - $(grep -a -o 'walker_avatars: .*' "$Log" | tail -1)"
    exit 0
fi
echo "add-walkers: the import did not finish (engine exit $rc); see $Log" >&2
grep -a "walker_avatars" "$Log" | tail -5 >&2 || true
exit 1

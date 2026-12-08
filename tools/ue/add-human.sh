#!/bin/bash
# Add the human player character (QA13): download the Microsoft Rocketbox avatar Male_Adult_04 (MIT licence,
# Content/Golmok/Characters/ATTRIBUTION.md) from a pinned commit, check every file's sha256 and build
# /Game/GolmokLocal/Characters/Walker with golmok.human_character.run (import, IK rigs, retarget of the
# mannequin's ABP_Unarmed). Not committed to git; run once per checkout, after add-mannequin.sh. Mac only.
# Usage: ./tools/ue/add-human.sh [--force] [--dry-run]
#   --force    rebuild the Walker folder even when its AnimBP is already there
#   --dry-run  print what would be downloaded and run; nothing is downloaded, run or written
# The files (about 90 MB) are kept in unreal/Golmok/Saved/Golmok/add-human/src and are not downloaded again
# when their sha256 matches. The file list, the commit and the hashes come from golmok.human_character.
source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

Force=0
DryRun=0
while [ "$#" -gt 0 ]; do
    case "$1" in
        --force) Force=1; shift ;;
        --dry-run) DryRun=1; shift ;;
        -h | --help) awk 'NR > 1 && /^source / {exit} NR > 1 {sub(/^# ?/, ""); print}' "${BASH_SOURCE[0]}"; exit 0 ;;
        *) golmok_die "add-human: unknown argument $1" ;;
    esac
done
[ -e "$RepoRoot/unreal/Golmok/Content/Characters/Mannequins" ] || [ "$DryRun" -eq 1 ] ||
    golmok_die "add-human: the mannequin pack is missing - run ./tools/ue/add-mannequin.sh first"
golmok_require_editor_cmd

Work="$RepoRoot/unreal/Golmok/Saved/Golmok/add-human"
Src="$Work/src"
# "<name> <sha256> <url>" per file, read from the module without the editor (a stub stands in for `unreal`).
List="$("$GolmokPython" -B -I - "$RepoRoot/unreal/Golmok/Content/Python/golmok/human_character.py" <<'PY'
import importlib.util
import sys
import types

sys.modules["unreal"] = types.ModuleType("unreal")
spec = importlib.util.spec_from_file_location("human_character", sys.argv[1])
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
for name in sorted(module.FILES):
    print(name, module.FILES[name][1], module.source_url(name))
PY
)" || golmok_die "add-human: could not read the file list from golmok/human_character.py"

if [ "$DryRun" -eq 1 ]; then
    echo "add-human: dry run - nothing downloaded, run or written"
    echo "$List" | while read -r Name Sha Url; do echo "  $Name  sha256 $Sha  from $Url"; done
    echo "  then: GOLMOK_HUMAN_SRC=$Src GOLMOK_HUMAN_FORCE=$Force $UEEditorCmd $Project -run=pythonscript -script=<temporary file> -unattended -nosplash"
    exit 0
fi

mkdir -p "$Src"
echo "$List" | while read -r Name Sha Url; do
    File="$Src/$Name"
    if [ -f "$File" ] && [ "$(shasum -a 256 "$File" | cut -d ' ' -f 1)" = "$Sha" ]; then
        echo "add-human: $Name is already there (sha256 ok)"
        continue
    fi
    echo "add-human: downloading $Name"
    curl --fail --silent --show-error --location --output "$File.part" "$Url" ||
        golmok_die "add-human: download failed: $Url"
    Got="$(shasum -a 256 "$File.part" | cut -d ' ' -f 1)"
    [ "$Got" = "$Sha" ] || golmok_die "add-human: $Name has sha256 $Got, expected $Sha - not used ($File.part)"
    mv "$File.part" "$File"
done

Tmp="$(mktemp -d "${TMPDIR:-/tmp}/golmok-add-human.XXXXXX")"
trap 'rm -rf "$Tmp"' EXIT
case "$Tmp" in *[[:space:]]*) golmok_die "add-human: the temporary folder has a space ($Tmp); set TMPDIR to a path without one" ;; esac
cat >"$Tmp/add_human.py" <<'PY'
# Written by tools/ue/add-human.sh. The folder and the force flag come from the environment.
import os

import unreal

import golmok.human_character as human_character

try:
    human_character.run(os.environ["GOLMOK_HUMAN_SRC"], force=os.environ.get("GOLMOK_HUMAN_FORCE") == "1")
except Exception as error:  # noqa: BLE001 - the script below looks for this line
    unreal.log_error(f"human_character: failed: {error}")
    raise
PY
Log="$Work/add-human-$(date +%Y%m%d-%H%M%S)-$$.log"
echo "add-human: building the character headless; the engine output goes to $Log"
rc=0
GOLMOK_HUMAN_SRC="$Src" GOLMOK_HUMAN_FORCE="$Force" "$UEEditorCmd" "$Project" -run=pythonscript "-script=$Tmp/add_human.py" \
    -unattended -nosplash "-abslog=$Log" >/dev/null 2>&1 </dev/null || rc=$?
if grep -a -q "LogPython: human_character: SKM_Walker with \|LogPython: human_character: .* is already there" "$Log"; then
    echo "add-human: done - $(grep -a -o 'human_character: .*' "$Log" | tail -1)"
    exit 0
fi
echo "add-human: the build did not finish (engine exit $rc); see $Log" >&2
grep -a "human_character" "$Log" | tail -5 >&2 || true
exit 1

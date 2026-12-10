#!/bin/bash
# Start the game (not the editor) in a window: the editor binary in -game mode, opened like open-editor.sh
# (`open -n`, no waiting). Mac only - there is no play.ps1 (J-47).
# Usage: ./tools/ue/play.sh [map] [--res WxH] [-h | --help]
#   map    a level by name under /Game/Golmok/Maps (L_Dev) or by content path (/Game/Golmok/Maps/L_Dev).
#          Without one: L_Basemap_Yeonnam when its .umap exists (a generated level, not in git), else L_Dev,
#          else stop with the commands that make them. A /Game map needs its .umap under unreal/Golmok/Content
#          spelled the same, case too, folders included (APFS ignores case, package paths do not); /game or
#          another spelling of that root is refused; another root (/Engine/..., a plugin) is passed on unchecked.
#   --res  window size, default 1920x1080, each side from 100 to 16384
#   -h, --help  this text - first, wherever it stands, even without Unreal

golmok_play_usage() {
    awk 'NR > 1 && !/^#/ {exit} NR > 1 {sub(/^# ?/, ""); print}' "${BASH_SOURCE[0]}"
}

# -h/--help first: common.sh stops when the engine is missing, and the loop below stops at a bad argument.
for arg in "$@"; do
    case "$arg" in -h | --help) golmok_play_usage; exit 0 ;; esac
done

source "$(dirname "${BASH_SOURCE[0]}")/common.sh"

Content="$RepoRoot/unreal/Golmok/Content"
Map=""
MapGiven=0
Res="1920x1080"
ResMax=16384

while [ "$#" -gt 0 ]; do
    case "$1" in
        --res) [ "$#" -ge 2 ] || golmok_die "play: --res needs a value"; Res="$2"; shift 2 ;;
        --res=*) Res="${1#--res=}"; shift ;;
        -*) golmok_die "play: unknown option $1" ;;
        *) [ "$MapGiven" -eq 0 ] || golmok_die "play: unexpected argument $1"; Map="$1"; MapGiven=1; shift ;;
    esac
done

ResPattern='^([1-9][0-9]{2,4})x([1-9][0-9]{2,4})$'
[[ "$Res" =~ $ResPattern ]] || golmok_die "play: --res must be WxH, for example 1920x1080 (got '$Res')"
ResX="${BASH_REMATCH[1]}"
ResY="${BASH_REMATCH[2]}"
if [ "$ResX" -gt "$ResMax" ] || [ "$ResY" -gt "$ResMax" ]; then
    golmok_die "play: --res must be at most ${ResMax}x${ResMax} (got '$Res')"
fi

# True when <dir>/<path>.umap exists with exactly this spelling, folders included (<path> may hold folders): for
# each part a glob gives the names as they are on disk, so a case-insensitive volume cannot pass l_dev or maps.
# The folders must be folders and the last part a file (a folder named L_Dev.umap is no level).
golmok_umap_exists() {
    local dir="$1" rest="$2.umap" part f hit
    while :; do
        part="${rest%%/*}"
        hit=0
        for f in "$dir"/*; do
            if [ "$f" = "$dir/$part" ]; then hit=1; break; fi
        done
        [ "$hit" -eq 1 ] || return 1
        if [ "$part" = "$rest" ]; then
            [ -f "$dir/$part" ] && return 0
            return 1
        fi
        [ -d "$dir/$part" ] || return 1
        dir="$dir/$part"
        rest="${rest#*/}"
    done
}

if [ "$MapGiven" -eq 0 ]; then
    if golmok_umap_exists "$Content/Golmok/Maps" L_Alley; then
        Map="/Game/Golmok/Maps/L_Alley"
    elif golmok_umap_exists "$Content/Golmok/Maps" L_Basemap_Yeonnam; then
        Map="/Game/Golmok/Maps/L_Basemap_Yeonnam"
    elif golmok_umap_exists "$Content/Golmok/Maps" L_Dev; then
        Map="/Game/Golmok/Maps/L_Dev"
    else
        {
            echo "play: no level to play - neither L_Basemap_Yeonnam.umap nor L_Dev.umap is in $Content/Golmok/Maps."
            echo "  L_Dev:             ./tools/ue/test.sh --setup-dev-level"
            echo "  L_Basemap_Yeonnam: in the editor's Python console"
            echo "    import golmok.basemap_import as b; b.run(r\"<basemap folder>\", level=\"/Game/Golmok/Maps/L_Basemap_Yeonnam\")"
        } >&2
        exit 1
    fi
else
    case "$Map" in /*) ;; *) Map="/Game/Golmok/Maps/$Map" ;; esac
    NamePattern='^(/[A-Za-z0-9_][A-Za-z0-9_-]*)+$'
    [[ "$Map" =~ $NamePattern ]] || golmok_die "play: not a map name: '$Map'"
    case "$Map" in
        /Game/*)
            golmok_umap_exists "$Content" "${Map#/Game/}" ||
                golmok_die "play: map not found: $Map (no $Content/${Map#/Game/}.umap)"
            ;;
        /Game) golmok_die "play: not a map name: '$Map'" ;;
        /[Gg][Aa][Mm][Ee] | /[Gg][Aa][Mm][Ee]/*) golmok_die "play: map not found: $Map (the content root is /Game, case too)" ;;
        *) echo "play: $Map is not under /Game - not checked here (the engine reports a missing map)" >&2 ;;
    esac
fi

echo "Play: $Map (${ResX}x${ResY})"
rc=0
open -n -a "$UEEditorApp" --args "$Project" "$Map" -game -windowed "-ResX=$ResX" "-ResY=$ResY" || rc=$?
if [ "$rc" -ne 0 ]; then golmok_die "play: open failed ($rc)"; fi

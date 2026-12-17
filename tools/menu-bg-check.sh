#!/bin/sh
# In-game check of patches 2059 and 3033 (needs your game files, a GPU and a display; not a host test). From a fresh
# profile on a copy of the run folder, scripted input reaches Level 1; then, through PAD_FILE, the script opens the
# pause menu's Debug Options (KZ_DEBUG_MENU=1), sets Next Level and resumes, which ends the level's current section on
# the VICTORY screen, and goes on, section after section, through the level's closing movie and its VICTORY, LEVELS
# levels in all (Level 1 has 4 sections); at the end it quits from the pause menu to the main menu. The log tells it
# where the game is (a movie opened or unloaded, the autosave after VICTORY's Continue, the main menu's movie after the
# quit), so a slow load or a long movie does not desync the input. It checks that the game's copy of the frame into a
# screen's background texture ran (a local-to-local "[NV0039]" line in the log), that no pause or VICTORY background
# is grainy (tools/menu_bg_classify.py, on the frames dumped while the script had one of them open: 7.4 in a report's
# screenshot, under 0.3 for the flat VICTORY and the tinted pause snapshot), that more than 8 movies opened (patch
# 3033), and that the main menu after quitting is visible (not dark).
# Usage: tools/menu-bg-check.sh [LEVELS] (default 2: 10 movies with the main menu's after the quit, more than 8: patch 3033;
# about 17 minutes). Close the game first: one instance at a time.
# KZ_BIN: another build (default work/build/KZ1HD).
set -eu
KZ_ROOT=$(cd "$(dirname "$(readlink -f "$0")")/.." && pwd)
. "$KZ_ROOT/tools/env.sh"
levels=${1:-2}   # two levels and the quit play 10 movies (patch 3033: the 8th used to fail)
bin=${KZ_BIN:-$KZ_WORK/build/KZ1HD}
if pgrep -x KZ1HD >/dev/null 2>&1; then echo "menu-bg-check: the game is running; close it first" >&2; exit 1; fi
out="$KZ_WORK/menu-bg-check"
rm -rf "$out"; mkdir -p "$out/frames"
cp -a "$KZ_VFS" "$out/vfs"
for t in NPUA80856 BCUS98116 NPEA00418 BCES01743; do rm -rf "$out/vfs/gamedata/dev_hdd0/home/00000001/savedata/$t"; done
trap 'rm -rf "$out/vfs"' EXIT
log="$out/run.log"; pad="$out/pad.txt"; win="$out/windows.txt"
: > "$pad"; : > "$win"
# Fresh profile to Level 1 (docs/dev/testing.md), blind: the menus are always the same. The times count flips
# (PAD_CLOCK=flips; 60 a second at the default frame-rate limit), so a run that crawls (a hidden window gets about one
# frame a second) still presses on the same screens.
script="1020:0x0008,1620:0x4000,2220:0x0008,2820:0x4000,3720:0x4000,4080:0x4000,4440:0x4000,4800:0x4000,5160:0x4000"
script="$script,5520:0x4000"
PS3RECOMP_VK_WINDOW=1 PS3_GCM_MAX_QUEUED_FLIPS=1 PS3_VERBOSE=0 KZ_DEBUG_MENU=1 KZ_VFS="$out/vfs" KZ_BIN="$bin" \
    PS3RECOMP_VK_DUMP="$out/frames/g%06u.ppm" PS3RECOMP_VK_DUMP_PRESENT="$out/frames/p%06u.ppm" PS3RECOMP_VK_DUMP_MS=3000 \
    PAD_CLOCK=flips PAD_SCRIPT="$script" PAD_FILE="$pad" "$KZ_ROOT/tools/run.sh" $((900 + 900 * levels)) "$log" &
run=$!
OPEN='kz-sail\] open '; UNLOAD="UnloadModule(id=0x001D"; OUTRO='kz-sail\] open .*/Outro\.avi'
CAMPAIGN='kz-sail\] open .*Campaign\.avi'; SAVE='AutoSave2('
count() { c=$(grep -ac -- "$1" "$log" 2>/dev/null) || true; echo "${c:-0}"; }
last() { l=$(grep -an -- "$1" "$log" 2>/dev/null | tail -n 1 | cut -d: -f1) || true; echo "${l:-0}"; }
alive() { kill -0 "$run" 2>/dev/null; }
now() { date +%s.%N; }
# press GAP MASK [REPORTS]: write the button for the game to take, wait until it took it, then GAP seconds
press() {
    g=$1; shift; echo "$*" > "$pad"; i=0
    while [ -s "$pad" ]; do alive && [ "$i" -lt 300 ] || return 1; sleep 0.1; i=$((i + 1)); done
    sleep "$g"
}
# wait_for PATTERN COUNT SECONDS: until the log has more than COUNT lines matching PATTERN
wait_for() { i=0; while [ "$(count "$1")" -le "$2" ]; do alive && [ "$i" -lt "$3" ] || return 1; sleep 1; i=$((i + 1)); done; }
# no movie playing: the last movie opened was unloaded
idle() { [ "$(last "$OPEN")" -lt "$(last "$UNLOAD")" ]; }
# the level is playable: no movie for 20 s in a row (a level's opening movie follows the menu movie at once)
wait_play() {
    i=0; s=0
    while [ "$s" -lt 20 ]; do
        alive && [ "$i" -lt 400 ] || return 1
        if idle; then s=$((s + 1)); else s=0; fi
        sleep 1; i=$((i + 1))
    done
}
drive() {
    stage="reaching Level 1"
    wait_for 'PAD_SCRIPT t=' 9 900 || return 1   # the tenth and last blind press
    sleep 5
    done_levels=0
    while [ "$done_levels" -lt "$levels" ]; do
        lv="level $((done_levels + 1))"
        stage="$lv: waiting for play"; wait_play || return 1
        stage="$lv: pause > Debug Options > Next Level"
        outros=$(count "$OUTRO"); saves=$(count "$SAVE"); opens=$(count "$OPEN")
        # pause, Debug Options (UP from Resume), X, DOWN x6 to Next Level, RIGHT (Yes), CIRCLE twice (resume)
        press 4 0x0008 || return 1; a=$(now)
        press 3 0x0010 4 || return 1
        press 3 0x4000 || return 1
        for _ in 1 2 3 4 5 6; do press 2 0x0040 4 || return 1; done
        press 3 0x0020 4 || return 1
        echo "pause $a $(now)" >> "$win"
        press 3 0x2000 || return 1
        press 10 0x2000 || return 1
        # a section ends on VICTORY; the last one plays the level's closing movie first, then the level's VICTORY
        new_level=0
        if [ "$(count "$OUTRO")" -gt "$outros" ]; then
            stage="$lv: the closing movie"
            i=0; until idle; do alive && [ "$i" -lt 300 ] || return 1; sleep 1; i=$((i + 1)); done
            sleep 4; new_level=1
        fi
        stage="$lv: VICTORY's Continue"
        a=$(now); sleep 6; echo "victory $a $(now)" >> "$win"
        press 2 0x4000 || return 1
        wait_for "$SAVE" "$saves" 20 || { press 2 0x4000 && wait_for "$SAVE" "$saves" 20; } || return 1
        if [ "$new_level" = 1 ]; then
            # the next level starts with the menu movie (then its own opening movie, if it has one)
            stage="$lv: loading the next level"; wait_for "$OPEN" "$opens" 120 || return 1
            done_levels=$((done_levels + 1))
        fi
    done
    stage="quitting to the main menu"; wait_play || return 1
    campaigns=$(count "$CAMPAIGN")
    # pause, UP twice from Resume (the menu wraps: Debug Options, then Quit; DOWN x5 is Restart), X, X (confirm)
    press 4 0x0008 || return 1; a=$(now)
    press 3 0x0010 4 || return 1
    press 3 0x0010 4 || return 1
    echo "pause $a $(now)" >> "$win"
    press 4 0x4000 || return 1
    press 4 0x4000 || return 1
    wait_for "$CAMPAIGN" "$campaigns" 40 || { press 4 0x4000 && wait_for "$CAMPAIGN" "$campaigns" 40; } || return 1
    a=$(now); sleep 12; echo "main $a $(now)" >> "$win"
}
route=
drive || route=$stage
menu_movie=$(($(count "$CAMPAIGN") - ${campaigns:-$(count "$CAMPAIGN")}))
# end the run: only the game this script started
tpid=$(pgrep -d, -x timeout -P "$run" || true)
[ -z "$tpid" ] || pkill -KILL -x KZ1HD -P "$tpid" || true
wait "$run" || true
if [ -n "$route" ]; then echo "route: stopped at: $route"; else echo "route: done"; fi
crawl=$(count 'kz-stall\] .*: 100[0-9]\.[0-9] ms')
[ "$crawl" -lt 30 ] || echo "menu-bg-check: $crawl frames took a second each (the window hidden, or the session locked?)"
rm -f "$out"/frames/g*.ppm
copies=$(grep -ac '^\[NV0039\] 0:0x[0-9A-F]* -> 0:0x' "$log" || true)
echo "local-to-local copies logged: $copies"
echo "main menu movie opened after the quit: $menu_movie"
# patch 3033: no movie's audio registration may fail, and no join may take a thread id that is not one
notify_full=$(grep -ac 'notify slots in use' "$log" || true)
bad_join=$(grep -aoE 'ppu_thread_join\(tid=[0-9]+\)' "$log" | tr -dc '0-9\n' | awk '$1 > 64' | wc -l)
movies=$(count "$OPEN")
echo "movies opened: $movies; notify slots full: $notify_full; joins of a bad thread id: $bad_join"
"${KZ_PY:-python3}" "$KZ_ROOT/tools/menu_bg_classify.py" "$out/frames" "$win" "$copies" "$menu_movie" "$notify_full" \
    "$bad_join" "$movies" "$levels" "$route"

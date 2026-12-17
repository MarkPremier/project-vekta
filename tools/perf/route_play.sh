#!/bin/bash
# Replays one recorded route (port/kz1hd/route.cpp) headless and leaves its log; used by tools/perf/ab.sh.
# Does not take the benchmark lock itself: the caller wraps it (ab.sh does).
#
#   tools/perf/route_play.sh <binary> <route> <level n> <out prefix>
#
# <route> is a route file or a name from the route registry (tools/perf/routes.tsv): <name>.route in KZ_ROUTES
# (default $KZ_WORK/routes). The game clock is the route's own (its "H tick_hz" line, 144 when it has none).
# The start is a saved profile's level list, as kz-route's route.sh "pick:<save>:<n>": ROUTE_SAVE (a savedata folder,
# copied into the VFS's savedata under the name its PARAM.SFO gives, SAVEDATA_DIRECTORY, after every edition's
# profile there is removed), level n from the top, Normal. The game reads its profile from the Killzone Trilogy
# disc's id whichever package installed it (BCUS98116 for the US edition, not NPUA80856): a folder copied under
# another name is never read, and the player's own profile would be.
# Environment: KZ_VFS (a test VFS, never the player's: its savedata is replaced; its kz1hd_pc.ini must be the one the
# route was recorded with, as the mouse look is replayed through mouse_invert/mouse_yaw/mouse_pitch and the FOV
# changes what the AI sees), ROUTE_SAVE (default: <route>.profile beside the route, if there is one), WIN=1 (a
# window), EXTRA_ENV="VAR=value ..." (more variables for the game), TOP_AT (seconds into the replay for the snapshot
# of the other processes' CPU, default 40), ROUTE_KEYS (the menu keys from the title screen into the level, instead of
# the default START, X, UP x12, DOWN x(n-1), X, Normal: pad masks as PAD_FILE takes them, separated by spaces, "_" for
# a space inside one, "@<s>" the seconds to hold it, else 2 s with "_" and 9 s without; for a save whose Campaign
# opens the "game in progress" dialog, or a fresh save with KZ_UNLOCK_LEVELS=1, whose list opens on the last level;
# the [kz-stats] level= field shows which level the keys reached), SHOTS=<n> (default unset: no frames; the frames
# tools/perf/shots_compare.py compares: every n route frames KZ_ROUTE_SHOTS raises <out>.trig and
# PS3RECOMP_VK_DUMP_TRIGGER dumps the presents made while it is there into <out>.shots/, numbered by present; headless
# they are the 1280x720 internal frame, not the window's). Beside the log: <out>.run.json
# (tools/perf/run_manifest.py: commit, binary hash, GPU and driver, the session header). The game runs as <binary
# dir>/KZ1HD-perf so that scripts which clean up with pkill -x KZ1HD leave it alone; only this script's own PID is
# ever killed.
set -u
bin=$(readlink -f "$1"); route=$2; n=$3; out=$(readlink -m "$4")
KZ_ROOT=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd); export KZ_ROOT
. "$KZ_ROOT/tools/env.sh"
[ -f "$route" ] || route=$(KZ_WORK=$KZ_WORK python3 "$KZ_ROOT/tools/perf/routes.py" path "$route") || exit 1
route=$(readlink -f "$route")
ROUTE_SAVE=${ROUTE_SAVE:-$route.profile}
hz=$(sed -n 's/^H tick_hz \([0-9][0-9]*\).*/\1/p' "$route" | head -1); hz=${hz:-144}
V=$KZ_VFS
[ -n "${ROUTE_SAVE:-}" ] && [ -d "$ROUTE_SAVE" ] || { echo "ROUTE_SAVE: a savedata folder"; exit 1; }
[ "$(readlink -f "$V")" != "$(readlink -f "$KZ_WORK/vfs")" ] || { echo "KZ_VFS is the player's vfs: use a test copy"; exit 1; }
log=$out.log
pad=$(mktemp); trap 'rm -f "$pad" "$out.trig"' EXIT
shots=
if [ -n "${SHOTS:-}" ]; then
    rm -rf "$out.shots"; mkdir -p "$out.shots"
    shots="KZ_ROUTE_SHOTS=$out.trig,$SHOTS PS3RECOMP_VK_DUMP_TRIGGER=$out.trig PS3RECOMP_VK_DUMP=$out.shots/%06u.ppm"
fi
D=$V/gamedata/dev_hdd0/home/00000001/savedata
sd=$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import edition_map as e
print(e.sfo_fields(sys.argv[2]).get("SAVEDATA_DIRECTORY", ""))' "$KZ_ROOT/tools" "$ROUTE_SAVE/PARAM.SFO")
case $sd in NPUA80856|BCUS98116|NPEA00418|BCES01743) ;; *) echo "ROUTE_SAVE: no Killzone HD PARAM.SFO (SAVEDATA_DIRECTORY '$sd')"; exit 1 ;; esac
rm -rf "$D/NPUA80856" "$D/BCUS98116" "$D/NPEA00418" "$D/BCES01743"; mkdir -p "$D"; cp -a "$ROUTE_SAVE" "$D/$sd"
keys=${ROUTE_KEYS:-"0x0008 0x4000 0x4000@4$(for _ in $(seq 12); do printf ' 0x0010_20@1'; done)$(for _ in $(seq 2 "$n"); do printf ' 0x0040_20@1'; done) 0x4000@5 0x0010_20@1 0x0010_20@1 0x0010_20@1 0x0040_20@1 0x4000@5 0x4000@1"}
run=$(dirname "$bin")/KZ1HD-perf; cmp -s "$bin" "$run" || cp -f "$bin" "$run"
libdir="$(dirname "$bin")/lib"; [ -d "$libdir" ] && export LD_LIBRARY_PATH="$libdir${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
cd "$V" || exit 1
mkdir -p "$V/route/bin"; ln -sfn "$V/PS3_GAME/USRDIR/EBOOT.elf" "$V/route/bin/EBOOT.elf"
# shellcheck disable=SC2086
env KZ_ROUTE_PLAY="$route" KZ_ROUTE_EXIT=1 KZ_ROUTE_LOOSE=1 KZ_TICK_HZ="$hz" KZ_GUEST_VBLANK_HZ="$hz" \
  KZ_STATS=1 PAD_FILE="$pad" PS3_VERBOSE=0 AUDIO_RATE=1 PS3RECOMP_VK_WINDOW=${WIN:-0} \
  GCM_PARK_SKIP=1 PS3RECOMP_VK_GUEST_PROGRAMS=1 \
  $shots ${EXTRA_ENV:-} "$run" "$V/route/bin/EBOOT.elf" > "$log" 2>&1 &
pid=$!
echo "$pid" > "$out.pid"
for _ in $(seq 120); do grep -aq "descriptor 2:" "$log" 2>/dev/null && break; kill -0 $pid 2>/dev/null || break; sleep 1; done
sleep 5
for k in $keys; do case $k in *@*) w=${k#*@}; k=${k%@*} ;; *_*) w=2 ;; *) w=9 ;; esac; echo "${k/_/ }" > "$pad"; sleep "$w"; done
for _ in $(seq 180); do grep -aq "^\[route\] replaying" "$log" && break; kill -0 $pid 2>/dev/null || break; sleep 1; done
{ echo "replay_start $(date +%s)"; echo "loadavg_start $(cut -d' ' -f1-3 /proc/loadavg)"; } > "$out.env"
(   # every thread's CPU time once a second while the replay runs: "t <monotonic s>" then "<tid> <utime+stime ticks> <name>"
    : > "$out.cpu"
    while kill -0 $pid 2>/dev/null; do
        { echo "t $(cut -d' ' -f1 /proc/uptime)"
          for t in /proc/$pid/task/*; do
              s=$(cat "$t/stat" 2>/dev/null) || continue
              rest=${s##*) }
              read -r -a f <<< "$rest"
              echo "${t##*/} $(( f[11] + f[12] )) $(cat "$t/comm" 2>/dev/null)"
          done; } >> "$out.cpu"
        sleep 1
    done
) &
(   # the other processes' CPU over 3 s (top's second sample is an instant reading, not a lifetime average)
    sleep "${TOP_AT:-40}"; kill -0 $pid 2>/dev/null || exit 0
    echo "loadavg_mid $(cut -d' ' -f1-3 /proc/loadavg)" >> "$out.env"
    top -b -n 2 -d 3 -w 200 | awk '/^top -/{n++} n==2' | awk 'f && $9+0 >= 3 {print "top " $9 " " $12} /PID/{f=1}' |
        grep -v " KZ1HD-perf$" | head -6 >> "$out.env"
) &
for _ in $(seq "${ROUTE_MAX:-1800}"); do kill -0 $pid 2>/dev/null || break; sleep 1; done   # ROUTE_MAX: seconds a replay may take
kill -9 $pid 2>/dev/null
wait $pid 2>/dev/null
echo "loadavg_end $(cut -d' ' -f1-3 /proc/loadavg)" >> "$out.env"
python3 "$KZ_ROOT/tools/perf/run_manifest.py" "$log" --binary "$bin" --route "$route" --note "level $n" ||
    echo "route_play: no $out.run.json" >&2
grep -a "^\[route\] replay ended\|^\[perf\] replay: [0-9]" "$log"

#!/bin/bash
# Soak test: a recorded route replayed in a loop (KZ_ROUTE_LOOP, loose, God mode) for hours,
# headless, sampling the game's memory every few seconds.
#
#   tools/perf/soak.sh <binary> <route> <level n> <hours> [out dir]
#
# The start is the one tools/perf/route_play.sh makes (which this script runs): ROUTE_SAVE, a saved profile's
# savedata folder, copied into the test VFS (KZ_VFS, never the player's), then level n from the top of its level
# list, Normal. Writes to <out dir> (default soak-<date> in the working directory):
#   game.log     the game's output: a [route] and [perf] summary for each loop
#   samples.csv  every SOAK_EVERY seconds (default 30): RSS, threads, fds, VRAM (nvidia-smi), the game's heap in use
#                and top chunk and its rumble slots (the last [kz-stats] line: gheap=, gtop=, rumble=), and the CPU
#                package temperature (the hwmon sensor labelled "Package id 0", Intel coretemp; 0 without one)
#   frames.txt   each loop's present intervals (KZ_PERF_OUT)
#   game.cpu     every thread's CPU time once a second (route_play.sh)
# and ends with tools/perf/frametimes.py soak <out dir>: memory growth per hour and fps per loop.
# SOAK_TMAX=<C> (default 0: off): three samples in a row above it kill the game and end the run with exit 3 and a
# "# soak: thermal abort" line (on stderr and at the end of samples.csv), so an unattended run cannot cook the CPU; it
# needs the "Package id 0" sensor.
# Benchmarks must not overlap: run it under the shared lock, e.g.
#   flock <repo>/work/bench.lock tools/perf/soak.sh ...
set -u
[ $# -ge 4 ] || { echo "usage: tools/perf/soak.sh <binary> <route> <level n> <hours> [out dir]" >&2; exit 2; }
bin=$(readlink -f "$1"); route=$(readlink -f "$2"); n=$3; hours=$4
here=$(cd "$(dirname "$(readlink -f "$0")")/../.." && pwd)
out=$(readlink -m "${5:-soak-$(date +%Y%m%d-%H%M)}")
every=${SOAK_EVERY:-30}
mkdir -p "$out"; : > "$out/frames.txt"
pidfile=$out/game.pid; rm -f "$pidfile"
ROUTE_MAX=$(awk "BEGIN{printf \"%d\", $hours * 3600 + 600}") \
EXTRA_ENV="KZ_ROUTE_LOOP=1000000 KZ_PERF_OUT=$out/frames.txt ${EXTRA_ENV:-}" \
  "$here/tools/perf/route_play.sh" "$bin" "$route" "$n" "$out/game" > /dev/null &
runner=$!
for _ in $(seq 60); do [ -s "$pidfile" ] && break; sleep 1; done
[ -s "$pidfile" ] || { echo "soak: the game did not start (see $out/game.log)" >&2; wait "$runner"; exit 1; }
pid=$(cat "$pidfile")
tmax=${SOAK_TMAX:-0}; hot=0
tin=$(grep -lx 'Package id 0' /sys/class/hwmon/hwmon*/temp*_label 2>/dev/null | head -1)
tin=${tin:+${tin%_label}_input}
if [ "$tmax" != 0 ] && [ ! -r "$tin" ]; then
    echo "soak: SOAK_TMAX needs a 'Package id 0' hwmon sensor" >&2; kill -9 "$pid"; wait "$runner"; exit 1
fi
echo "t_s,rss_mb,threads,fds,vram_mb,loops,gheap_mib,gtop_mib,rumble_slots,cpu_c" > "$out/samples.csv"
t0=$(date +%s); end=$((t0 + $(awk "BEGIN{printf \"%d\", $hours * 3600}")))
while kill -0 "$pid" 2>/dev/null && [ "$(date +%s)" -lt "$end" ]; do
    # C locale: mawk prints the user's decimal comma (pt_BR), which splits the CSV row
    rss=$(LC_ALL=C awk '/^VmRSS/{print $2/1024}' "/proc/$pid/status" 2>/dev/null)
    thr=$(awk '/^Threads/{print $2}' "/proc/$pid/status" 2>/dev/null)
    fds=$(find "/proc/$pid/fd" -mindepth 1 -maxdepth 1 2>/dev/null | wc -l)
    # the process table of nvidia-smi: "... <pid> <type> <name> <n>MiB |"
    vram=$(nvidia-smi 2>/dev/null | awk -v p="$pid" '$5 == p { v = $(NF-1); sub(/MiB/, "", v); print v }')
    loops=$(grep -ac '^\[route\] loop' "$out/game.log")
    st=$(tac "$out/game.log" | grep -am1 '^\[kz-stats\]')
    gh=$(sed -n 's/.* gheap=\([0-9.]*\)MiB gtop=\([0-9.]*\)MiB rumble=\([0-9]*\)\/.*/\1,\2,\3/p' <<< "$st")
    cpu=0; [ -n "$tin" ] && cpu=$(LC_ALL=C awk '{print $1/1000}' "$tin" 2>/dev/null)
    t=$(( $(date +%s) - t0 ))
    echo "$t,${rss:-0},${thr:-0},$fds,${vram:-0},$loops,${gh:-0,0,0},${cpu:-0}" >> "$out/samples.csv"
    if [ "$tmax" != 0 ] && awk "BEGIN{exit !(${cpu:-0} > $tmax)}"; then hot=$((hot + 1)); else hot=0; fi
    if [ "$hot" -ge 3 ]; then
        kill -9 "$pid" 2>/dev/null; wait "$runner" 2>/dev/null
        echo "# soak: thermal abort at ${t}s ${cpu} C (SOAK_TMAX=$tmax)" | tee -a "$out/samples.csv" >&2
        python3 "$here/tools/perf/frametimes.py" soak "$out"; exit 3
    fi
    sleep "$every"
done
kill -9 "$pid" 2>/dev/null; wait "$runner" 2>/dev/null
python3 "$here/tools/perf/frametimes.py" soak "$out"

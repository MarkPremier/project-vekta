# Measuring: frame times, CPU per thread, soak tests, Tracy and ASan

The measuring switches built into the port, and what they showed when they were added (2026-11-04). Everything here
is off by default and changes nothing in the game while off. Comparing two builds is in [perf-bench.md](perf-bench.md);
Vulkan validation and RenderDoc are in [testing.md](testing.md); where the time goes is in
[performance.md](performance.md); the map of all the tools is [tooling.md](tooling.md).

The code: `port/kz1hd/perf.cpp` (present intervals, CPU per thread, memory, the RenderDoc trigger),
`port/kz1hd/route.cpp` (one window per replay, `KZ_ROUTE_LOOP`), `tools/perf/` (`soak.sh`, `frametimes.py`,
`asan.supp`) and ps3recomp patch 3029 (`PS3_TRACE` spans as Tracy zones; thread names on Linux).

## Benchmarks must not overlap

Every run that starts the game takes the machine's benchmark lock, so that two games, or a game and a large build,
never share the CPU while one of them is measured: `flock work/bench.lock <script>` (`tools/perf/ab.sh`, `tools/perf/sweep.py` and the
`tools/tests/ingame_*.py` checks take it themselves; `tools/perf/route_play.sh` and `tools/perf/soak.sh` do not, so
that a script running them can hold it). `BENCH_LOCK` names another lock file. A large build started while something
else measures goes under the same lock, or under `nice -n 19`.

## Frame times and CPU per thread

A route replay (`KZ_ROUTE_PLAY`, [perf-bench.md](perf-bench.md)) ends with `[perf]` lines before its `[route]` summary,
measured from the first frame after the load to the end:

```
[perf] replay: 17284 presents in 76.94 s = 224.6 fps; ms p50 4.03 p90 6.06 p99 8.00 p99.9 14.02 max 1335.41; 1% low 45.5 fps, 0.1% low 7.1 fps; 124 stutters (> 2x median)
[perf] replay: histogram ms: <4.17 56.31% | 4.17-6.06 33.35% | 6.06-6.94 4.57% | 6.94-8.33 5.18% | 8.33-11.10 0.42% | 11.10-16.70 0.06% | 16.70-33.30 0.02% | >=33.3 0.08%
[perf] replay: thread CPU: KZ1HD-route/224180 89.1%, frame clock/224193 45.6%, spurs pm/224195 39.2%, ...
[perf] replay: memory RSS 1031.7 MB (peak 1090.7), 37 threads, 69 fds
```

- **Present intervals**, what the player sees, one per guest frame (`present_guest_frame` in `main.cpp`):
  percentiles, the longest, 1 % and 0.1 % low (the mean frame rate of the slowest frames) and stutters (intervals over
  twice the median).
- **Histogram**, its edges at the frame times of 240, 165, 144, 120, 90, 60 and 30 Hz: how many frames would fit each
  refresh rate.
- **CPU per thread**: each thread's CPU time over the window's wall time; 100 % is a thread that never waited. The
  main PPU thread near 100 % is the limit. Linux reads `/proc/self/task`; Windows takes the process's threads from a
  Toolhelp32 snapshot and their kernel and user time from `GetThreadTimes`, which counts in scheduler ticks, so a window
  of a few seconds is coarse to about a percent (`port/kz1hd/perf_threads.h`). ASSUMPTION: the tick is the default
  15.6 ms, finer while a timer resolution is raised (`timeBeginPeriod`); not measured on Windows.
- **Memory**: RSS, its peak, threads and open file descriptors. On Windows RSS is the working set and its peak
  (`GetProcessMemoryInfo`), and `fds` counts the open handles (`GetProcessHandleCount`), a larger number than the
  Linux descriptors.

Threads have names: `frame clock` in the port, and `ppu <name>`, `spu <group>:<n>`, `spurs pm`, `spurs kernel`,
`lv2 timer`, ... in the runtime (patch 3029: `prctl` on Linux, `SetThreadDescription` on Windows, read back with
`GetThreadDescription`, Windows 10 1607 and later). On Linux the first thread of the process, the main PPU thread,
keeps the executable's name, the name `pgrep -x` and `pkill -x` look for; on Windows the runtime names it `ppu main`
(`ppu_thread_register_main`), and a thread with no name shows as `thread`.

| Variable | What it does |
|---|---|
| `KZ_PERF_OUT=<file>` | appends each window's intervals: a `# <name>` line, then one interval in ms per line |
| `KZ_PERF_EVERY=<s>` | outside a replay: a window every `<s>` seconds, with the same lines |
| `KZ_RENDERDOC=<n>[,<count>]` | a RenderDoc capture from the n-th frame of a replay ([testing.md](testing.md)) |

`python3 tools/perf/frametimes.py show before.txt after.txt` prints the percentiles and histogram of each
`KZ_PERF_OUT` file and the change in fps, p50, p99, p99.9 and the lows. `frametimes.py`, `ab_report.py` and
`prof_report.py` take `--json` for the same numbers as one JSON document (`schema_version` 1). Every
`tools/perf/route_play.sh` run also leaves `<prefix>.run.json` (`tools/perf/run_manifest.py`): the commit and whether
the tree was dirty, the binary's sha256, the GPU and driver, and the `[kz-sys]` session header.

### Windows: PresentMon

The `[perf]` lines and `KZ_PERF_OUT` work on Windows too; they time each frame where the port hands it to the
backend. [PresentMon](https://github.com/GameTechDev/PresentMon) (Intel, MIT) times the presents from outside the
game, through the system's event tracing. Download its console program from its
[releases page](https://github.com/GameTechDev/PresentMon/releases) (`PresentMon-<version>-x64.exe`); it is not part
of the port. In a terminal started as administrator (or let it ask with `--restart_as_admin`), start the game, then:

```bat
PresentMon-2.6.1-x64.exe --process_name KZ1HD.exe --output_file kz.csv --timed 60 --terminate_after_timed
```

and on a machine with Python 3, in the repository:

```bash
python3 tools/perf/presentmon_csv.py kz.csv -o kz-presentmon.txt --app KZ1HD.exe
python3 tools/perf/frametimes.py show kz-presentmon.txt
```

`presentmon_csv.py` keeps the swap chain with the most frames and writes its intervals between presents in the
`KZ_PERF_OUT` format: the `MsBetweenPresents` column of PresentMon 2.4 and later (its column names checked against the
2.6.1 README on 2026-12-11), `FrameTime` of 2.0 to 2.3 and `--v2_metrics` (the time between CPU frame starts, not
strictly between presents), `msBetweenPresents` of 1.x and `--v1_metrics`. `--displayed` takes the time between frames
that reached the screen instead (`MsBetweenDisplayChange`, or `DisplayedTime` in 2.0 to 2.3 and `--v2_metrics`: how
long each frame stayed on screen). A `KZ_PERF_OUT` file of the same run and the PresentMon one side by side,
`frametimes.py show a.txt b.txt`, show what the swap chain adds to the port's own intervals.

## Stall log

Always on, in every run and so in every player's `play.log`: a `[kz-stall]` line for each frame of
50 ms or more and an `[rsx stall]` line for each single program or pipeline the RSX thread waited 20 ms or more for.
`KZ_STALL_MS=<frame ms>[,<wait ms>]` changes both (`0` turns that part off; `KZ_STALL_MS=0` alone turns both off).
The `[kz-stall]` line names the cause that took a quarter of the frame or more and lists every measured one:

    [kz-stall] 812.345 s, frame 48211: 73.4 ms, cause pipeline; program 1 in 3.2 ms, pipeline 2 in 61.0 ms, unaccounted 9.2 ms

`program` is a new program pair (decompile and shader modules), `pipeline` a new pipeline variant (the driver's
create, or the wait for a prewarm worker), `texture new` a texture's first creation and upload (`vkAllocateMemory`
included; from patch 2119 also the seen hook, the write-track protect, its content hashes and the release of an
evicted entry), `texture update` a cached texture uploaded again (patch 2110 measures these on the RSX side). With
none of them a quarter of the frame the cause is `movie` (a movie open), `2D screen` (no 3D picture: a menu or a
loading screen) or `unaccounted` (game code, a file read, the driver or the system: not measured). The times are
seconds of the monotonic clock; on Linux the same clock as the `[rsx pipe]` and `[rsx stall]` lines (not checked on
Windows).

Status, 2026-12-11: built and linked on Linux and checked by the host test `tools/tests/test_stall_log.sh` only.
Not yet run in the game and not yet built for Windows, so no `[kz-stall]` line from a real stutter is on record.

Bursts of new textures (OT7, seen in Battlefields with bots every 90 to 110 s on 2026-11-27): a new texture no
longer flushes the open batch and waits twice on the GPU for its first layout barrier (patch 2118);
`PS3RECOMP_VK_TEX_SYNC=1` brings that back for an A/B on the same build. A new texture that evicts a cache entry
still waits once, when the evicted image is released. `RSX_TEX_NEW_LOG=1` prints a `[rsx-tex] new` line per new
texture cache key (location, offset, format, size, content hash) and names a live entry with the same bytes, which
tells a texture moved in RSX memory from a new one, and the entry the key evicts, if any. Status, 2026-12-17: host
tests only, not yet run in the game.

## Soak tests

`KZ_ROUTE_LOOP=<n>` replays the route n times in a row in one process (always loose, as `KZ_ROUTE_LOOSE=1`, in God
mode): from the second time on the player starts wherever the last one left them, so it is an endurance test, not an
exact timedemo. Each loop ends with its own summary (`[route] loop <n> ended: ...`, `[perf] loop <n>: ...`); the sound
follows the route's clock across the loops.

```bash
KZ_VFS=work/vfs-route ROUTE_SAVE=<saves>/level-list \
  flock work/bench.lock tools/perf/soak.sh work/build/KZ1HD <route> <level n> 4 work/soak-l7
```

runs for 4 hours through `tools/perf/route_play.sh` (the same start as `tools/perf/ab.sh`: `ROUTE_SAVE` copied into a
test VFS, level n of its list, Normal) and writes `game.log`, `frames.txt` (each loop's intervals), `game.cpu`
(each thread's CPU time once a second) and `samples.csv` (every `SOAK_EVERY` seconds, default 30: RSS, threads,
descriptors, the process's VRAM from `nvidia-smi`, the game's heap in use, its top chunk and rumble slots from the
last `[kz-stats]` line (`gheap=`, `gtop=`, `rumble=`, [testing.md](testing.md#headless-runs)), and the CPU package
temperature from the hwmon sensor labelled `Package id 0`). `SOAK_TMAX=<C>` (default 0, off) ends the run with exit 3
after three samples in a row above it (a `# soak: thermal abort` line on stderr and in `samples.csv`). At the end
`frametimes.py soak` gives the growth per hour (least squares, from the end of the first loop, so the loads are not
counted) and the fps of each loop:

```
soak soak1: 0.10 h sampled, 5 loops
  RSS         948.1 ->    1012.4 MB, +814.69 MB/h (least squares)
  VRAM        252.0 ->     254.0 MB, +20.64 MB/h (least squares)
  threads      37.0 ->      37.0 , +0.00 per/h (least squares)
  fds          68.0 ->      68.0 , +0.00 per/h (least squares)
  fps per loop: first 224.9, last 195.1, min 178.4, max 237.7 (1% low first 62.0, last 123.2)
```

That one was 9 minutes, too short to tell a leak: the slope still holds the game loading what the route visits. A real
soak takes hours, and holds the benchmark lock all that time.

`frametimes.py heap <out dir or log>` gives, per level (`level=`), the visits, the game's heap min, max and last, the
smallest top chunk, the host heap's max and the rumble slots first, last and max. A visit is a run of lines with the
same name, so two loads of one level with no other level between count as one (whether the name changes in the menus
is not checked yet). A loop replays in place and never changes level ([route.cpp](../../port/kz1hd/route.cpp)): one
soak measures one level. `ROUTE_KEYS` replaces the menu keys `route_play.sh` presses to reach level n (see its header)
for saves whose menus differ; the `level=` field shows where they led.

## Tracy

[Tracy](https://github.com/wolfpld/tracy) shows each thread's timeline with zones, frames and waits, live.

- Every `PS3_TRACE_BEGIN/END` of the runtime is a Tracy zone named after the span (`rsx_fifo`, `vk_draw`, `gpu_wait`,
  `tex_hash`, `tex_upload`, `pipeline`, `spirv`, `readback`, `flip_wait`, `usleep`, `lwcond`) with its argument as the
  value. Patch 3029 adds `present`, `spurs_workload` (the workload's id) and `lwmutex_wait` (only when the lock had to
  wait: contention).
- Frame marks: one frame per present (`main.cpp`) and `game frame` at each pass of the game's main loop, with a
  `frame clock` zone around the wait for the game clock (`native_ppu/clock.cpp`).
- On demand (`TRACY_ON_DEMAND`): nothing is collected until a profiler connects.

The lifted code does not change, so switching it on or off rebuilds only the runtime and the port:

```bash
cmake -B port/kz1hd/build-measure -DKZ_TRACY_DIR=<a checkout of Tracy> port/kz1hd
```

The checkout must be the same version as the profiler that connects (`tracy-profiler`, or `tracy-capture` for a file),
as the protocol changes between versions. Tracy is BSD-3-Clause and is built only when given (NOTICE.md). GPU (Vulkan)
zones are left out: they need `hostQueryReset` at device creation, which the device shares with Reflex, and RenderDoc
already times draws on the GPU.

**State (2026-11-04):** the sources with Tracy compiled against Tracy 0.14.1's headers; a binary with Tracy was not
yet linked and run then.

## ASan and LSan

`-DKZ_ASAN=ON` turns on AddressSanitizer (and LeakSanitizer at exit) in the runtime and the port's own sources; the
lifted code stays as it is (the guest's memory is one mapping, which ASan does not see into). It is for soak tests
looking for host-side leaks and overruns:

```bash
cmake -B port/kz1hd/build-asan -DKZ_ASAN=ON ...   # the same options as the build being compared
LSAN_OPTIONS=suppressions=$PWD/tools/perf/asan.supp ASAN_OPTIONS=detect_leaks=1 <the run>
```

`tools/perf/asan.supp` silences the leaks of libraries outside the port (the NVIDIA driver, the Vulkan loader, SDL,
...). The game leaves through `_exit` (`kz_quit`), which skips LeakSanitizer's check; in an ASan build `kz_quit` runs it
first (`__lsan_do_recoverable_leak_check`). Switching it on or off rebuilds only the runtime and the port (about 160
files).

## Measured, 2026-11-04

Level 4 route, loose, 17284 frames, 144 Hz game clock, headless, each run alone on the machine under the lock (an RTX
3070 Ti on Linux).

| Run | fps | p50 / p99 / p99.9 (ms) | 1 % low | Frames > 33 ms | Position |
|---|---|---|---|---|---|
| Plain replay | 224.6 | 4.03 / 8.00 / 14.02 | 45.5 | 14 (the longest, 1.3 s, is the 2nd frame) | exact |
| Vulkan validation layer | 139.9 | 7.19 / 12.26 / 15.35 | 61.8 | 2 | exact |
| ASan + LSan | 190.8 | 4.99 / 10.09 / 12.10 | 86.3 | 1 | exact |

- The long frames of the plain replay come with new pipelines in the log: shader compiles. They vary from run to run
  (the 1 % low went from 45 to 87 between the three), so compare builds on p50, p99 and the mean, with two or more
  runs.
- CPU per thread in the plain replay: the main PPU thread 89 %, `frame clock` (vblank, FIFO and present) about 45 %,
  `spurs pm` 39 %, `spurs kernel` 8 %.
- ASan: no host memory error in the 17284 frames. LSan at exit: no leak outside the suppressions. RSS rises to about
  1.46 GB with ASan.
- The 9-minute soak above: threads and descriptors steady (37 and 68), VRAM 252 to 254 MB, RSS 948 to 1012 MB
  (including the first loops' loads). The fps fell from 225-238 in the first two loops to 178-195 later, when the
  player was already far from the recorded path (up to 30 m off) and the scene was another.

## Not done yet

- A Tracy capture of a linked build, to check the zones.
- A soak of several hours, with and without ASan.
- The thread CPU and memory lines on a real Windows machine: checked under Wine only (2026-12-11,
  `tools/wine-host-tests.sh`, `test_perf_threads`).
- `KZ_PROF` on Windows (scoped 2026-12-11, not built). `prof.cpp` is Linux only: a per-thread CPU-time timer sends
  `SIGPROF`, the handler takes the interrupted instruction pointer from the signal context, and `/proc/self/maps`
  places it. Windows has no per-thread CPU-time timer and no signal into a running thread, so its path would be a
  sampler thread that every millisecond suspends each of the process's threads (the Toolhelp32 list of
  `perf_threads.h`), reads its `Rip` with `GetThreadContext` (`CONTEXT_CONTROL`) and resumes it. That is wall-time
  sampling, as `KZ_PROF_WALL=1`; skipping a thread whose `QueryThreadCycleTime` has not moved since its last sample
  would come close to CPU-time sampling. The call stack (`KZ_PROF_STACK`) would be unwound with `RtlVirtualUnwind`
  on a copy of the stack, as the hang watchdog in `crash_report.c` already does; the `.maps` file would list the
  loaded modules and their bases (`EnumProcessModules`, `GetModuleInformation`), and `tools/prof_report.py` would
  symbolize against `KZ1HD.exe` with `llvm-addr2line` instead of `addr2line` on an ELF. Roughly 200 lines in
  `prof.cpp` and a change to `prof_report.py`: worth doing when a Windows run is slower than Linux on the same PC
  and the `[perf]` thread lines do not say why.

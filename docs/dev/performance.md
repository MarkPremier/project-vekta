# Killzone HD performance

The state of the performance work when it was paused (2026-10-21), so it can be picked up again without redoing
measurements or repeating ideas already ruled out.

Patch numbers in this note are the private series of that time, on ps3recomp v0.14.0; the patches were carried to
v0.18.0 and renumbered for this repository ([patch-numbers.md](patch-numbers.md)).

## Where we are

Picked up again on 2026-10-27 in Level 7's jungle section (the maintainer's save, about 1,000 draws per frame,
3440x1440): **about 137 fps** at 144 Hz.

Level 1, 144 Hz mode (`KZ_TICK_HZ=144 KZ_GUEST_VBLANK_HZ=144`): **about 131 to 134 fps** (about 70 on 2026-10-20 and
about 99 at the start of the native-rewrite stage). The default play setting stays at a steady 60 fps.

CPU use per thread, read from `/proc` during normal play: the game's main thread (PPU) is **95 % busy** and the
FIFO/RSX thread **61 %**. The limit is the game's translated PPU code.

A steady 144 fps needs about 10 % more on the main thread.

**2026-11-09/10, v0.4.0 (ps3recomp v0.19.0), no PGO**, rebased routes replayed headless and loose at 144 Hz
([perf-bench.md](perf-bench.md)): Level 7 about 127 to 133 fps, Level 1 about 137 to 144 fps (route timedemos, not the
play figures above); the main thread 94 to 96 % busy in every run, the RSX/FIFO thread (named "frame clock") 54 to
62 %, the busiest `spurs pm` thread 20 % (Level 7) and 45 % (Level 1). Session drift on a desktop in use reached 20 fps
over a day (Level 7 141.8 in the morning, about 119 at night, the same binary): only alternating pairs are comparable.

## What paid off

| Change | Where | Measured gain |
|---|---|---|
| Two frames in flight on the GPU: the frame's batch is no longer waited for (`RSX_VK_SYNC=1` restores the old way) | patch 0094, `rsx_vulkan_backend.c` | about 108 to 129 fps (alternating A/B) |
| Loads and stores of the translated code test one precomputed address range instead of 5 or 6 conditions | patches 0091 to 0093, `ppu_loader.cpp` and the lifter header | about 99 to 107 fps (separate sessions, less firm) |
| Flip cadence at 1000 Hz in play, a shorter `vm_write` | patches 0083 to 0085 | about 80 to 94 |
| PPU integer registers in local variables (`ppu_regcache.py`) plus PGO | patch 0086 | about 94 to 98 |
| AltiVec operations in SSE/AVX | patch 0089 | about 1 to 2 % |
| zlib inflate of FIOS blocks on the host instead of the SPU (`native_ppu/fios_inflate.cpp`; `KZ_FIOS_SPU=1` goes back to the SPU) | port | the main thread's read wait from 19 % to 6.5 %; about +3 fps |
| Vertex fetch per attribute, index dedupe without hashing | patch 0095 | about 1 % (alternating A/B) |
| Native functions: animation interpolation, vertex program upload and PSGL's `memcpy` | `native_ppu/` | each below the noise |
| Command hash in 8-byte steps, texture hash by ranges, direct FLOAT/UNORM8 vertex fetch (`RSX_HASH_BYTES=1`, `RSX_TEX_HASH_FULL=1`, `RSX_VTX_SLOW=1` restore the old ways) | patch 0107 | +2.3 %, +3.4 % and +2.5 % (alternating A/B, Level 7) |
| The PC menu's Lua script runs only when a short probe finds something pending | `pcoptions.cpp` | Lua on the main thread from 4.1 % to 0.6 % |
| A per-thread shortcut for table HLE calls (the allocator's `sys_lwmutex_lock/unlock`); `PS3_HLE_SLOW=1` restores the general path | patch 0108, `ppu_hle.cpp` | 126.5 to 129.2 fps (alternating A/B, Level 7) |
| The lock line shared with the SPUs waits by reading, with a pause, instead of repeated exchanges (`SPU_LOCKLINE_XCHG=1` restores the old way) | patch 0108, `spu_coherency.c` | 129.9 to 131.0 fps (alternating A/B, Level 7) |
| Inline memory stores only in the 80 functions that store the most (`tools/inline_hot_stores.py`, applied by the lift) | port | 131.5 to 136.8 fps (alternating A/B, Level 7); all 277 of the profile: the same (137.0 against 137.1) |
| A converted-vertex cache: draws the game repeats unchanged (about 70 %) reuse their converted vertices in GPU memory (`PS3RECOMP_ENG_VCACHE=0` restores the old way) | patches 2062, 2063 (v0.19.0, after ps3recomp PR #718) | RSX thread 0.5 to 0.6 ms less per frame (13 to 15 %), the whole process 4 to 7 % less CPU on the Level 7 and Level 1 routes; fps the same, since the main thread is the limit (2026-11-10) |
| The trampoline check (`DRAIN_TRAMPOLINE`) only after a direct call to a function that can return with one pending: 66,667 of 80,476 checks left out, 2.6 MB less code (`--lean-drain`; `KZ_LEAN_DRAIN=0` at lift time keeps them all) | patch 3049 | fps +2.2 % and +1.1 %, main thread -2.3 % and -2.0 % (Level 1 routes at 144 and 60 Hz); +0.7 % on the yard at 60 Hz, none measurable at 144 Hz (NITRO, 3 pairs each, 2026-12-20; "Lifter code generation" below) |
| Cg uniform sets that repeat the parameter's last value are skipped: the vertex setters run natively, and a fragment set equal to its shadow writes nothing to the program's microcode (`native_ppu/cg_skip.cpp`, `cg_skip.h`; `KZ_CG_SKIP=0` restores) | port | 94.2 to 98.1 fps, main thread 8.79 to 8.44 ms a frame (Level 1 route, 5 pairs, 2026-12-18); Canyon Crossing with bots 125.6 to 133.4 fps (one pair) |

On ps3recomp v0.18.0 every guest store is inline already (upstream #573/#574), so `inline_hot_stores.py` no longer
runs.

## What was tried and dropped

Each item was measured in alternating A/B on the same executable, unless noted, and reverted:

- Caching floating-point and vector registers too in `ppu_regcache` (about 95 against 97.7 fps).
- Inline memory stores in all the translated code, even with only the range and bitmap test: −3 % (6 MB more code
  costs more than the call). Tried twice. Only in the hot functions it gives +4 % (above).
- `preserve_most` on the `vm_write*` functions: no gain.
- Branches to another fragment as guaranteed tail calls (clang's `musttail`) instead of trampoline hand-offs, on
  top of patch 3049 (542 sites; 679 more drain checks then go): -0.17 % [-1.6, +1.2 %] on `fase1-082`, +2.8 %
  [-1.0, +6.6 %] on `fase1-082-60rb` with the runs on different outcomes (the two on the same one: 94.3 and 94.4 fps;
  NITRO, 3 pairs each, 2026-12-20). Not kept.
- Inline loads as `volatile` without the alignment branch: slower.
- Conditional stores of `g_spu_coh_armed` (cache contention): no gain.
- A direct table for indirect calls instead of the hash: no gain.
- A longer flip queue (`PS3_GCM_MAX_QUEUED_FLIPS=2`): no gain, and one frame more of input lag.
- Checking flips at 8000 Hz instead of 1000 Hz: no gain. The first measurement gave +3.7 %, but it was drift between
  sessions.
- Publishing fence references faster (`GCM_REF_GAP_US`): no gain.
- `lwcond` waits polling every 1 ms: no gain (the waits are really signalled).
- Hashing static textures only every 8 frames: no gain in fps, and a visual risk.
- ThinLTO across the translated files: −2 %.
- PGO redone after the changes: no change (2026-10-21) and −0.8 % (2026-10-27, 136.1 against 137.2). The profile in
  use stayed the one of 2026-10-20.
  On ps3recomp v0.19.0 (2026-11-09; a Level 1 combat route replayed loose as timedemo, headless, alternating A/B,
  4 runs each): `tools/pgo.sh`'s default play gave +2.2 % (201.7 against 206.2 fps; main thread 4.538 against
  4.415 ms per frame), and +1.5 % in a second, noisier session where a profile trained on four other combat routes
  (`KZ_PGO_ROUTES`) gave +3.8 % (faster in all four rounds). The 1 % lows were the same once the first 30 frames
  after the level loads are left out; no spike repeated at the same frame.
- Large memory pages: the kernel already uses them (THP `always`; about 430 of about 600 MB of anonymous memory in
  2 MB pages).

## What costs on the main thread

Measured 2026-11-09 on v0.19.0 (`KZ_PROF_STACK=1`, 20 s of CPU-time samples in a route replay, Level 7 / Level 1;
inclusive unless said otherwise). The figures of 2026-10-21 (v0.14) are in brackets.

- **PSGL (Sony's OpenGL ES, game code at about 0x2F0000 to 0x370000): 26.4 / 27.8 % of the main thread** [about 35 %].
  - `glDrawElements` = `func_003239CC` 10.5 / 10.9 % (its own time 0.1 %), `glDrawArrays` = `func_003238E0` 3.1 /
    2.0 %, `glBindBuffer` = `func_002FDFC4` 0.4 %. The engine calls PSGL mostly from its object drawing,
    `func_00054FFC` (13 to 14 %).
  - State validation: `func_0030B990` 5.6 / 6.7 % [about 9 %], 1.6 / 2.1 % of its own. It uses 30 dirty bits at
    context+0x1750, one block per bit. Counted (`KZ_PSGL_BITS=1`, on a side branch): bit 3 is set in every validation
    and the mask is exactly 0x8 in 51 % (Level 7) and 41 % (Level 1) of them; 17 to 19 masks in all, then 0x37DDE,
    0x33DDE, 0x37C9A.
  - Draw emission: `func_00354874` → `func_00353E08` 7.2 / 5.4 % [about 7 %].
  - Cg parameters: the dispatchers `0x36678C` 1.6 %, `0x366898` 1.2 to 1.3 %, `0x366998` 1.0 to 1.2 % (it calls the
    fragment constant patch `func_00344764`, 0.7 to 0.9 %), `0x366B74` 0.05 %.
  - The function with the most time of its own inside PSGL is `func_0030EEDC` (3.2 / 2.2 %): not command output but
    PSGL's heap allocator (behind `func_003117DC` and `func_0031D6E8`), a free list by size class whose time is list
    walking; about 80 % of its calls fail and walk every list.
- **The rest is the engine's own code, spread thin:** about 88 % of the samples are in translated PPU code, and no
  function outside PSGL has more than 3.4 % of its own time.
- **The memory store path:** 1.3 to 1.5 % of the main thread [`vm_write32` about 9 %]: every store is inline since
  v0.18.
- **Indirect calls and HLE:** 3.3 to 3.5 % and 2.3 to 2.9 % [about 3 % and 2.6 %]; libc 1.6 to 2.1 %, the SPU lock
  line about 1 %, lwmutex 0.4 %.
- **The RSX/FIFO thread:** vertex fetch and index remap 25 to 31 %, FIFO decode and method dispatch 29 to 33 %,
  Vulkan recording and the driver 27 %, shader and state analysis and hashes 7 %, the texture hash 3 % [about 13 %].
- **Animation:** `func_001879F0` (quaternions) is already native. `func_00055400` and its neighbours (0x54FFC to
  0x5B9B0) are the engine's object drawing.

## Native PSGL, 2026-11-09/10

Two routines were rewritten in C++ from their observed behaviour and checked under the store journal
(`KZ_NATIVE_VERIFY=1`, rebased Level 1 and 7 routes): both at 0 mismatches, both without a measurable gain in
alternating A/B on one executable (`KZ_NATIVE_PSGL=0` against native). Kept on branches of their own, not merged.

| Routine | Checked (L7 / L1) | A/B, main thread CPU per frame B − A (95 % interval) |
|---|---|---|
| PSGL's heap allocator `func_0030EEDC` | 7,978,789 / 10,372,228 calls, 0 mismatched (2 / 14 not compared, another thread changed the heap) | Level 1 +0.15 % [−0.2 %, +0.5 %], 4 pairs; Level 7 inconclusive (a busy browser) |
| validation for mask 0x8 and its block 3 `func_0035D898` (only when block 3 fits in the room already in the command buffer) | 3,084,574 / 2,384,649 and 3,003,281 / 3,494,833 calls, 0 mismatched | Level 7 −0.81 % [−1.96 %, +0.35 %], Level 1 +0.89 % [−0.89 %, +2.66 %], 6 pairs |

A faithful C++ version of a lifted routine of 1 to 3 % does not save measurable time: the lifted code at -O2 is close
to it, and the time is mostly memory and calls. The self time in a profile does not predict the gain when it is
memory latency.

Two lessons for the check itself: the lifted body against itself first gave 165 differences in 7,977,716 calls, all
another PPU thread unlinking from the same heap during the check (now counted as "not compared" with an input probe);
and a native body that writes the command buffer must run only when its commands fit in the room already there, since
the buffer's callback hands commands to the RSX, which an undo cannot take back.

## Redundant work in the command stream, 2026-11-10

Measured with local instrumentation in the RSX decoder (not a patch; rebased routes, 14,336 frames). Per frame, Level 7
/ Level 1: 56,700 / 60,100 method words, of which **62.8 / 65.6 % set a value the RSX already holds**; vertex constants
20,600 / 20,100 words (66 / 77 % equal), vertex program words 14,400 / 15,300 (55 / 48 %), other methods 21,600 /
24,700 (64 / 67 %); about 750 draws; 52 to 53 % of the draws use a fragment program (constants included) byte for byte
the previous draw's.

Who emits them: the vertex constants come from validation's block 3 (`func_0035D898`), which copies a prepared block
of constant loads; the fragment program constants from the Cg dispatchers, as one-vec4 image uploads into the program
in video memory (a subchannel-3 surface and a subchannel-5 image from CPU, about 1,700 a frame); texture state from
`func_0035D4A4` (20 words a call); draw emission repeats method 0x1714 4.5 times a draw (always equal). Of the
fragment constant uploads, those of dispatcher `0x36678C` carry the same 16 bytes as the last upload to the same place
95.5 % of the time; those of `0x366898` 5.8 %.

Ceiling of skipping what is redundant (an estimate, not measured): dispatcher `0x36678C` up to about 1.5 % of the
main thread, block 3 up to about 0.6 %; about 2 % in all (Level 7: about 0.15 ms of 7.2 ms a frame). On the RSX
thread up to about a fifth of its time, but it does not limit.

## Tools and measuring with care

The switches and scripts, and the locks a shared machine needs: [measuring.md](measuring.md) and
[tooling.md](tooling.md).

- **Compare only in alternating A/B on the same executable.** Use an environment switch, or two copies of the binary,
  both named `KZ1HD` in separate folders (`KZ_BIN=`); `pkill -x KZ1HD` does not kill copies with another name. Drift
  between sessions reaches ±3 fps and has already produced two false "gains".
- **Benchmarks at 144 Hz need `KZ_TICK_HZ=144 KZ_GUEST_VBLANK_HZ=144`.** `tools/pgo.sh` resets the test save, and with
  it the PC menu's setting. A result of about 61 fps means this was left out.
- **The first run after a rebuild sometimes does not reach the game** (pipeline caches). Do a warm-up run.
- **`KZ_PROF_WALL` distorts the result:** it delays the RSX thread and invents flip waits on the main thread (22 % that
  the trace showed to be about 0). To know which thread limits, read each thread's CPU use in `/proc` during a normal
  run. For waits, use `PS3_TRACE` with `tools/trace_frames.py`; there are `flip_wait`, `lwcond`, `usleep`,
  `rsx_fifo`, `gpu_wait` and `tex_hash` spans.
- **Profiles:**
  - `KZ_PROF=<start>,<seconds>,<file>` with `KZ_PROF_STACK=1`, then `tools/prof_report.py` with `--incl`, `--callers`
    or `--group`.
  - Per line: build with `-DCMAKE_CXX_FLAGS="-O1 -g1"` (the same generated code) and use
    `tools/prof_lines.py <prof> <bin> func_XXXXXXXX`, without `^`/`$`, because the name comes demangled.
- **Native PPU functions:**
  - They live in `port/kz1hd/native_ppu/`. `tools/lift.sh` passes their names to the lifter (`PPU_LIFT_NATIVE`), which
    emits the translated body as `<name>_lifted`.
  - `KZ_NATIVE_VERIFY=1` runs both versions and compares them.
  - `vm_block_plain()` says whether a block may be stored to directly.
  - Functions with wide effects (PSGL) are checked with the guest store journal (ps3recomp patch 3034): build with
    `-DKZ_STORE_JOURNAL=ON` in a folder of its own (`work/build-verify`; the option routes the lifted stores to the
    runtime while a journal is on, so it is for correctness runs only), and run with `KZ_NATIVE_VERIFY=1`.
    `native_ppu/verify.h` runs the native body with the journal on, undoes it, runs the lifted one with the journal on,
    and compares every byte either stored (above the entry stack pointer, without the caller's CR/LR save slots), r3
    and the registers a callee keeps; the lifted result stays. The counts (checked, mismatched, fallbacks) are printed
    at quit. `KZ_NATIVE_VERIFY_SELF=1` compares the lifted body with itself: the floor of the check (what the journal
    cannot undo, such as another thread's stores or state outside guest memory).
  - `KZ_NATIVE_PSGL=0` turns the native PSGL functions off (their lifted bodies run): the A side of an A/B on one
    executable (`tools/perf/ab.sh` with `A_ENV=KZ_NATIVE_PSGL=0`, [perf-bench.md](perf-bench.md)).

## Lower CPU use, and the reference projects' optimisations, 2026-11-10/11

Goal: the most frames with the least CPU. Every result is from `tools/perf/ab.sh` (6 alternating pairs per level on the
rebased Level 7 and Level 1 routes, headless, 144 Hz, paired B - A with a 95 % interval; [perf-bench.md](perf-bench.md)),
with the whole process's CPU per frame from `route_play.sh`'s per-second `/proc` samples. Standing still at the default
60 Hz, the main thread was about 99 % busy although it needs about 40 % of each frame: it waits for the game clock's
next tick by spinning in `func_0021C0F8` (66.6 % of its time, Level 7).

Kept:

| Change | Measured |
|---|---|
| The frame clock sleeps until about 2 ms before the next tick, then the game's own loop spins the rest and takes the tick as before (`native_ppu/clock.cpp`, `frame_wait.h`; `KZ_FRAME_WAIT_SPIN=1` restores) | standing still at 60 Hz, the main thread 98.6 to 43.7 % busy (Level 7) and 99.0 to 49.0 % (Level 1), about half a core less for the process; at 144 Hz a frame mostly takes longer than a tick, so there is little to wait |
| SPURS admits only workloads the game kicked or that asked for idle SPUs (`PS3_SPURS_WANTED=2`, patch 1017's mode 2 after Project Helghast's 1074; `PS3_SPURS_WANTED=0` restores) | process CPU per frame -4.6 % [-5.0, -4.2] (Level 7) and -6.0 % [-8.5, -3.5] (Level 1); fps +0.85 % [+0.19, +1.5] (Level 7), +1.45 % [-1.2, +4.2] (Level 1); standing still, the SPURS threads 19 to 15 % and 34 to 27 % of a core at 60 Hz |
| Each reservation context registered once (patch 3037, upstream #758): a correctness fix, after about 127 thread starts a thread could stop being told of reservation breaks | neutral: process -0.24 % [-1.1, +0.6] (Level 7), -0.24 % [-3.6, +3.1] (Level 1) |

Tried and not kept (local branches, no measurable gain):

| Change | Measured |
|---|---|
| An inline cache for indirect calls (`bctrl`), after infamous2-pc (indirect calls were 3.5 % of the main thread, self) | fps -0.80 % [-2.2, +0.6] (Level 7), +0.07 % [-4.0, +4.1] (Level 1) |
| 16-byte stores for the lifter's vector writes (functions using VMX are 18.5 to 22 % of the main thread; parts written in 4 and 8 bytes cannot be store-forwarded) | fps -0.66 % [-2.5, +1.2] (Level 7), +0.25 % [-3.4, +3.9] (Level 1) |
| SPURS changes of upstream #756, on top of `PS3_SPURS_WANTED=2` | process CPU +0.08 % [-0.65, +0.81] (Level 7), -0.87 % [-2.9, +1.1] (Level 1); one run left the route's path |

Upstream #732 and #731 (reservation and lock-line paths) were not tried: what they speed up is below 0.5 % of the main
thread here. The draw engine's vertex cache of upstream #718 became patches 2062 and 2063.

## Multiplayer maps, 2026-11-25

Battlefields > One Player > Team Deathmatch, 6 ISA + 7 Helghast bots (the menu's maximum), 2560x1440 windowed,
fps_limit 144, vsync off, field of view 87, the CPU capped at 4.0 GHz (the maintainer's i7-11700K reaches 96-99 C at a
map load at its stock clock), 100 s of play per run (match result screens and loads left out), two runs per map.
The 0.7.0 build.

| Map | fps (two runs) | 1 % low | draws per frame | main thread |
|---|---|---|---|---|
| Delta Creek | 130.7 / 129.7 | 72.7 / 70.9 | about 140 | 90 % |
| Canyon Crossing | 110.0 / 108.0 | 61.5 / 60.0 | about 560 | 95 % |
| Vektan Slums | 143.4 / 143.3 | 88.0 / 88.5 | about 110 | 88 % |
| Core Shaft | 143.3 / 143.3 | 86.9 / 86.9 | about 80 | 81 % |
| Park Terminal | 136.7 / 137.9 | 76.6 / 79.9 | about 190 | 94 % |
| Orbital Station | 142.6 / 142.7 | 83.5 / 81.5 | about 80 | 86 % |
| Southern Hills | 140.8 / 140.5 | 80.4 / 81.6 | about 120 | 85 % |
| Beachhead | 136.8 / 136.7 | 79.5 / 77.8 | about 165 | 90 % |

The GPU was 45 to 75 % busy. Field of view 120: Canyon Crossing 96.4 fps (700 draws), Delta Creek 119.1.

Main thread per presented frame, from `KZ_PROF_STACK=1 KZ_PROF_TS=1` samples taken in play only: Canyon Crossing
7.05 ms, of which world drawing (`func_0017FB14`) 3.03 ms, against 0.62 ms of 5.72 on Vektan Slums; the extra draws
cost about 5 us each, mostly PSGL's per-draw setup (`func_00054FFC`: `glDrawElements` `func_003239CC`, shader setup
`func_00059278`, `func_0005A578`, `func_00057E1C`). The bots cost little: the characters' skeletal animation
(`func_001B55F0`, shared by every animated entity; its pose moves the characters and is read by aiming, target points
and damage, so it is not cosmetic) 0.5 to 1.0 ms, the object movers (`func_00287FB0`) 0.2 to 0.65 ms. Nothing in
the main loop `func_0021AB28` runs at a fixed 30 Hz: at 144 Hz every update runs once a frame.

## NITRO baseline, 2026-12-11

The base numbers for v0.9.0's A/B tests on the second test machine ("NITRO": a laptop, i7-13620H, RTX 4050 Laptop
6 GB, NVIDIA driver 595.112.07, on AC power at every start), the v0.8.2 binary (commit 47262ff, sha256 `4ead23e02cf8`),
headless (1280x720 internal), the game pinned to cores 0-3, the package at or below 72 C at every start (checked below
75 C before each queue step; the runs inside `ab.sh` were checked afterwards from the temperature log), the warm
pipeline cache. Docker's VM ran alongside (10 to 26 % of a core). Every run has its `.run.json` beside its log (the
tools' commit, the binary hash, the GPU and driver). Seven were taken with the tools' tree dirty
(`aa-fase1-082-60rb/06-B` and `aa-patio9-082-144rb/01-A` to `06-B`): the uncommitted `routes.py` change of the exact
replay fix, which only judges logs; the binary hash is the same. The numbers are from `tools/perf/ab_report.py --json` and
`tools/perf/frametimes.py --json`. Only pairs on this machine compare with these; they do not compare with the
desktop's numbers above.

Route replays (`tools/perf/ab.sh`, the same binary as A and B, 3 pairs per route, every run accepted by the route
registry; [perf-bench.md](perf-bench.md)). A route replay is a timedemo: it runs as fast as the machine allows at the
route's game clock, so the 60 Hz routes also run above 60 fps. CPU is per presented frame.

| Route | fps (mean, range of 6) | 1 % low | p50 / p99 ms | main thread | all threads | A/A, B - A fps (95 %) | Runs |
|---|---|---|---|---|---|---|---|
| `fase1-082` (Level 1, 144 Hz) | 108.8 (108.1-109.4) | 57.8 | 9.10 / 15.92 | 8.73 ms (95 %) | 21.3 ms | -0.27 [-2.26, +1.72] | `aa-fase1-082/01-A` to `06-B` |
| `fase1-082-60rb` (Level 1, 60 Hz) | 84.7 (83.5-87.8) | 46.6 | 13.83 / 19.83 | 10.02 ms (88 %) | 27.6 ms | +1.27 [-4.00, +6.54] | `aa-fase1-082-60rb/01-A` to `06-B` |
| `patio9-082-144rb` (chapter 9 yard, 144 Hz) | 135.6 (133.7-139.7) | 80.8 | 7.04 / 11.05 | 6.66 ms (91 %) | 16.3 ms | -1.37 [-6.30, +3.56] | `aa-patio9-082-144rb/01-A` to `06-B` |
| `patio9-082-60rb` (chapter 9 yard, 60 Hz) | 126.5 (125.9-127.2) | 64.8 | 6.96 / 14.00 | 6.35 ms (81 %) | 15.4 ms | -0.07 [-1.43, +1.30] | `aa-patio9-082-60rb/01-A` to `06-B` |

Each A/A found no difference: every interval holds 0, for fps, the 1 % low, p50 and the main thread's and all
threads' CPU per frame. The played 60 Hz recording (`fase1-082-60`) and its rebase, alternating on AC, ran at 84.5,
83.9 and 84.0 fps against 83.7, 87.5 and 84.6 (`ab_report.py --json` of each folder; the recording's replays end loose,
so the report rejects them and gives no pairs). The 87.5 fps run took the lighter `rng@1193` outcome (p99 14.30 ms
against 20.64 to 20.83 in the other five); the other two (83.7, 84.6) bracket the recording's 83.9 to 84.5: the rebase
is not slower.

Two views (Battlefields, Team Deathmatch, Canyon Crossing, the menu's default bots, `fps_limit=144`, headless, 100 s
with both views turning; a local split-screen driver, not in the repository). Two runs each, alternating:

| Views | fps | 1 % low | p50 / p99 ms | busiest thread | Runs |
|---|---|---|---|---|---|
| one | 104.6 / 106.4 | 70.7 / 71.9 | 9.91, 9.07 / 13.04, 12.96 | 96 % | `v-1P-a`, `v-1P-b` |
| two | 77.4 / 78.8 | 55.9 / 55.0 | 12.96, 12.76 / 17.00, 16.99 | 98 % | `v-2P-A1`, `v-2P-A2` |

Profiles (`KZ_PROF_STACK=1`, 30 s, per frame, with the frame count estimated as the run's fps times 30 s, not
counted; the route profiles start 60 s into the replay): the second
view takes the main thread from 9.30 to 12.44 ms (world drawing `func_0017FB14` 5.89 to 7.80 ms, HUD `func_00226B20`
0.63 to 0.90 ms) and the RSX thread from 6.09 to 8.40 ms (`p-1P`, `p-2P`). In Level 1's fight the main thread takes
8.30 ms (world drawing 4.21, skinned meshes `func_001A30A4` 2.66) and the SPURS worker 5.18 ms (`prof/l1-144`); in the
chapter 9 yard the main thread takes 5.74 ms (world drawing 2.15, the characters' animation pass `func_001B55F0` 1.26)
(`prof/yard-144`).

Canyon Crossing in a 2560x1440 window (2026-12-12, the same 0.8.2 binary, sha256 `4ead23e02cf8`, driver 595.112.7,
cores 0-3, on AC; Battlefields, Team Deathmatch, the menu's maximum bots, `fps_limit=144`, 90 s measured after spawn; runs
`nitro-m2c` and `nitro-m2d`, each with its `run.run.json`):

| Run | fps | 1 % low | p50 / p99 ms | Frames over 2x p50 | Draws | Main thread | GPU | Peak package temperature |
|---|---|---|---|---|---|---|---|---|
| nitro-m2c | 114.0 | 65.8 | 8.12 / 13.92 | 24 | 558 | 96 % | 55 % | 85 C |
| nitro-m2d | 100.5 | 52.7 | 8.95 / 17.09 | 84 | 503 | 96 % | 49 % | 86 C |

The first run matches the two runs of 2026-12-10 without a manifest (110.6 and 112.5 fps). The second is about 12 % lower,
with more long frames and fewer draws on screen. The run itself does not say why (the main thread is at 96 % in both; the
desktop was not checked for other activity during the runs). Treat this map's number as a range of 100 to 114 fps until more pairs are taken.

Not measured here: the `prof1` spot with 13 bots and Level 7.

## Lifter code generation, 2026-12-20

Plan item OT10: another ps3recomp port gained from live-register analysis, tail calls, inlining small functions and
faster VMX. Here the lifted code had 80,476 trampoline checks (`DRAIN_TRAMPOLINE` after every call) and about 5,900
small leaf functions (no call, 16 lines of C or fewer). Live registers are already the work of `ppu_regcache.py`
(the compiler drops the dead reloads it leaves), and ThinLTO, which would inline the leaves, was -2 % (above), so the
first try was the checks.

A lifted function returns with `g_trampoline_fn` set only when its own body stores it (a branch to another fragment, a
tail call, a fall-through chain): every call it makes is drained before it goes on. Of the 68,670 checks after a
direct call, 66,667 follow a callee that never stores it, is lifted in the same run, reaches no syscall or HLE import
and is not a `PPU_LIFT_NATIVE` override; patch 3049's `--lean-drain` leaves those out (the 11,795 after indirect
calls stay). The program's code went from 86.29 to 83.63 MB.

Checked: a build whose left-out checks abort when a trampoline is pending (local, not committed) replayed
`fase1-082` (15,305 frames, all 53,365 events) and `patio9-082-60rb` (13,745 frames, 0 position differences) without
one. Measured on NITRO (`tools/perf/ab.sh`, 3 alternating pairs per route, headless, cores 0-3, each pair holding both
locks, AC, package below 75 C at each start; A = the same tree lifted with `KZ_LEAN_DRAIN=0`, binary `68533ad1aedf`,
B = `0bcab6b6729b`; B - A with the 95 % interval, `ab_report.py --json`):

| Route | fps | main thread ms/frame | all threads ms/frame |
|---|---|---|---|
| `fase1-082` (144 Hz) | 114.7, +2.18 % [+0.46, +3.90 %] | 8.14, -2.31 % [-4.2, -0.4 %] | -1.09 % [-2.7, +0.5 %] |
| `fase1-082-60rb` | 93.5, +1.14 % [+0.21, +2.07 %] | 9.17, -1.97 % [-2.3, -1.6 %] | -0.69 % [-1.4, 0.0 %] |
| `patio9-082-144rb` | 163.6, +0.37 % [-3.2, +3.9 %] | 5.38, -0.88 % [-4.9, +3.1 %] | 0.0 % [-2.0, +2.0 %] |
| `patio9-082-60rb` | 134.0, +0.72 % [+0.07, +1.37 %] | 5.62, -2.24 % [-2.8, -1.7 %] | -1.58 % [-2.3, -0.9 %] |

The visual check on `patio9-082-60rb` (`SHOTS=250`) passed all 45 judged frames of the three B runs. On that route
every B run took the second random state's fork at route line 12431 and every A run at 13437, both leaving the
route at frame 3557; the checking build's exact replay of the same route says it is timing, not a different
behaviour. Tail calls on top gave nothing measurable ("What was tried and dropped").

The full sweep with B (`tools/perf/sweep.py`, commit 88c4e21 clean, the same binary): 73 of 73 cells pass, 59.1 to
60.1 fps (mean 59.97) and 59.1 to 60.1 ticks a second. Against the sweep of 2026-12-19 (v0.20.0, before this patch,
59.8 to 60.1 fps) the only cells that moved by 0.5 fps or more are c3.3 and mp-DM-1 (60.0 to 59.1), inside the 59.0
to 60.1 of the sweep of 2026-12-17; the logs have the same 36 `stat callback returned error` lines as both.

## What is left

1. ~~Rewrite PSGL in C++, routine by routine.~~ Two steps measured (above): no gain within the A/B's resolution
   (about ±1 %). Doing the rest of validation block by block would give gains of that size each.
2. **Skip redundant work in PSGL** (the commands that set what the RSX already has): about 2 % of the main thread at
   most, mainly Cg dispatcher `0x36678C`. It changes the command stream, so it needs a check of the RSX state at
   every draw instead of byte by byte, and invalidation against everything else that writes that state.
   - 2026-12-17/18: the five Cg entries (`0x36678C`, `0x366898`, `0x366998`, `0x366A8C`, `0x366B74`) skip a fragment
     set whose words equal the parameter's shadow once a set of it has run since the program was set up, and do the
     plain vertex setters natively (`native_ppu/cg_skip.cpp`, `cg_skip.h`, host test `test_cg_skip`; `KZ_CG_SKIP=0`
     runs the lifted entries). About 83 % of the calls repeat the last value; in 300 s of Level 1 play 14.9 million
     fragment sets were skipped and 0.2 million sent. Why a skip leaves no stale constant is in `cg_skip.h` (RE notes 15,
     36, 39 and 69). Checked: `KZ_NATIVE_VERIFY=1` found 0 mismatches in 32.3 million vertex sets and 25.4 million
     fragment places (300 s of Level 1 play) and in 31.2 and 24.3 million on the Level 1 route; the visual check on
     `patio9-082-60rb` (`SHOTS=250`, 2 pairs) passed its 32 judged frames with no block over the bound. Measured
     (alternating A/B, `fase1-082-60rb`, 5 pairs, headless, cores 0-3, CPU capped at 4.0 GHz): 94.2 to 98.1 fps
     (+4.1 %, 95 % interval +1.7 to +6.0 fps), main thread 8.79 to 8.44 ms a frame (-3.9 %, -0.54 to -0.16 ms), the
     whole process -4.4 %. One pair in Canyon Crossing, the most bots the menu allows, 2560x1440, 144 fps limit, no
     vsync: 125.6 to 133.4 fps over 60 s. That is more than the 2 % estimated in "Redundant work in the command
     stream" above; why is not measured (the native vertex path also leaves out the lifted entries' own work). No gain
     was seen on `patio9-082-60rb` (the 2 visual pairs: 135.45 fps, +0.37 %, 95 % interval -23.6 to +24.6 fps;
     main thread 5.5 ms a frame there against 8.8 on the Level 1 route).
3. **Replace all of PSGL with a native GL-to-Vulkan implementation (driver HLE).** At most the 26 to 28 % that PSGL
   takes on the main thread, plus the decoding on the RSX thread, but a large project.
4. **The engine's own code** (about 72 % of the main thread, spread over thousands of functions): the next place to
   look for a steady 144 fps in Level 7, 5, 6 and 8.
   - 2026-12-17: `Rasterizer::FindDefaultPrograms` (`func_0005456C`, called from `DrawIndexed` when
     +0x3A4 or +0x3A8 is 0: the 2D draws) caches its result per key instead of building the key string each time
     (`native_ppu/defprog.cpp`, `defprog_cache.h`, host test `test_defprog_cache`; `KZ_DEFPROG_CACHE=0` runs the lifted body). RE note 36 puts
     the function at 0.054 ms a frame, 0.050 of it the key string. A hit skips that string's heap allocations and
     releases (an accepted difference, not checked). `KZ_NATIVE_VERIFY=1` compares +0x3A4/+0x3A8 after every hit.
     The test of the change is the inclusive samples under `func_0005456C` (`tools/prof_report.py --incl`, with
     `KZ_PROF_STACK=1`) on both sides of an A/B, not fps: 2026-12-17, about 0.002 ms a frame against 0.052 with
     `KZ_DEFPROG_CACHE=0` (Level 1 route, two pairs), and `KZ_NATIVE_VERIFY=1` found 0 mismatches in 123206
     calls. The expected 0.8 % is below the A/B's noise.
5. **The RSX thread (54 to 62 %):** not the limit.

# Moving to ps3recomp v0.20.0

Started 2026-12-17 on branch `feat/ps3recomp-bump`. The submodule moved from v0.19.0 (`ae92407`) to master
`e85647a3` (v0.20.0, 2026-11-21, and the two merges of 2026-11-22 that restore what the tag's merge lost: the
lwmutex hand-off #822, #646's registration, #804's InitOnce). There is no v0.21.0 (checked 2026-12-17). 263
upstream commits. The series was applied one patch at a time onto the new base with `git cherry-pick` (26
conflicts, each resolved by hand); a patch file was written again only when the old one no longer applied
exactly. The earlier move is in [ps3recomp-v019-migration.md](ps3recomp-v019-migration.md).

## What changed in the series

- **Dropped: 3037** (register each reservation context once). Upstream has the same change (#758, 20122d59); the
  pick was empty.
- **Remade: 0006.** The Vulkan backend stays the port's: the file is put back as v0.18.0 had it, as before. Not
  taken from upstream: #736 (present-rate report), #738 (direct engine presents), #746 (the backend on Windows with
  a Win32 window), #752 and #818 (present thread), #754 (unbound units read as transparent black), #782 (blend
  constant factors, `SET_BLEND_COLOR`) and 7af7a525 (the guest's polygon offset). The draw engine's new optional
  hooks (`set_blend_color`, `depth_snapshot_into`) stay unset in the port's backend.
- **New: 0009.** v0.20.0's new host tests follow the port's patches (as 0004 and 0008 do): fixtures link
  `runtime/ps3_trace.c` and `runtime/memory/vm_wtrack.c` or stub `ppu_prof_stamp_host`, `g_spu_dma_hook`,
  `ps3_system_time_us`; `tools/ppu_function_splice.py` reads the `PPU_CTX_RESTRICT` signature of patch 3030.
- **Kept the port's behaviour where the two overlap:**
  - 3007: the Linux mixer stays paced by the device queue; upstream's clock pacer (`audio_pace.h`, 64f22fe5) is
    unused.
  - 1015: the coordinator keeps its own condition variable; upstream's new waits on it (#711's workload shutdown,
    #820's store wake) moved to it, and `spurs_wake_all` wakes it too.
  - 3018: a store to the gcm put word leaves the store window for `vm_write32`'s slow path, so upstream's put hook
    (`PS3RECOMP_GCM_PPU_PUT_KICK`, off by default) still sees it.
  - 3031: upstream's own page write watch (3e01c170, `PS3RECOMP_VM_WRITE_WATCH`, off by default) sits beside the
    port's (`PS3RECOMP_WTRACK`, off by default).
- **Merged with upstream code next to it:** 3002 (`PS3RECOMP_USLEEP_SPIN_US`), 3009, 3011, 3038 (the lifter's
  `--resv-open-count`), 1014, 1017, 1018 (`SPURS_IDLE_PROBE=0`), 3024 to 3026 (the put word in `ppu_mm`), 2031
  (CMake), 5001, 5002 (the trophy set recorded at `RegisterContext`), 2036 (`depth_snapshot_into`), 2040 (the last
  flip time in microseconds), 2062, 3029 (the contention span around the FIFO hand-off lwmutex), 3033, 3034, 4023,
  0004, 0005; 3018 for the put word above. 40 patch files were written again (some only for moved context);
  158 apply unchanged.
- Every new upstream option stays at its default (off). Upstream's `PS3_USLEEP_WAIT_US` (#628) is off by default;
  patch 3050 (2026-12-23, plan item OT4) brings back the experiment patch 3041's `PS3_USLEEP_NAP`, also off, beside
  it, with a once-a-minute count of late sleeps for each, so one Windows build measures both. Only one is to stay.
  Patch 3051 (2026-12-23) keeps the nap, now on by default on Windows (`PS3_USLEEP_NAP=0` spins as before), and
  removes `PS3_USLEEP_WAIT_US`: on Windows 11 at 144 fps 98 % of its waits woke over 100 us late (about 212 us
  each), against 0.4 % of the naps (about 49 us each), which also halved the MultiStream thread's CPU (90 to 45 %).
- The lifters changed: a new lift is needed.

## Behaviour that differs from the v0.19.0 base

Upstream changes with no switch, to be checked in the game:

- lwmutex: an unlock hands the lock to the oldest waiter (#822). It may change the timing around the FIFO resync
  (CO2).
- `cellGcmGetLastFlipTime` answers the system time in microseconds, stamped when a flip completes (9d6f012a).
- Windows: the timebase and the system time count from host boot (9efa74be), as on Linux.
- SDL controllers of the Nintendo layout are mapped by position (725b8f5d).
- SPURS: `_cellSpursWorkloadAttributeInitialize` now reads its ninth argument, maxContention, from the guest stack
  (#646, fa9b20de; its registration restored by 316be1d4). Every earlier game log shows `maxC=1` for the nine
  `Wws_Job` workloads (`jm_hiprio` to `jm_generic`); `JobPort::Create` (`0x673B8`) passes the job port's own limit,
  capped at the instance's SPU count, so a job manager may now run on several SPU workers at once. This is the
  largest change in how the game's jobs run.
- SPURS: `cellSpursShutdownWorkload` and `cellSpursWaitForWorkloadShutdown` are real (bounded by
  `SPURS_SHUTDOWN_MS`, 2000 ms) and `cellSpursRemoveWorkload` answers `0x8041080A` while a policy module runs
  (21a07cb5). The game retries on exactly that value (`JobPort_RemoveWorkload`, `0x3A8F18`), but only from `main`'s
  teardown (`0x67050`), which the port never reaches: a quit ends the process (`kz_quit`).
- SPURS: `cellSpursGetInfo` fills the SPU thread ids with pseudo ids that `sys_spu_thread_write_snr` resolves
  (bb76103f); the game reads them only in `Wws::AddWorkload` and its SPU exception dump.
- Others: event queues published only once initialised (b074d964), semaphores and rwlocks pin their slot
  (0cefc827), heap free (25f4563d), one fd space for `sys_fs` and cellFs (e0bbc21d), memory containers from the
  default pool (ea7d547d), get published before an NV4097 semaphore release (5665266d), draws under an empty scissor
  dropped (45ef6fcd), `cellGcmSetPrepareFlip` returns the buffer id (104c1241), the trophy set recorded at
  `RegisterContext` (ed346edb).

## How it was checked (2026-12-17)

- `tools/ps3recomp-patched.sh`: 199 patches apply; the tree equals the rebased branch.
- ps3recomp's own tests on the patched tree (`tools/tests/test_upstream_suite.sh -j 4`): 193/193. In the first full
  run `test_spu_context_registries` timed out once under load (its lock-line race fixture); alone it passes in 16 s,
  three runs of three.
- The lift (`tools/lift.sh`, 4 jobs): 23481 functions lifted, in 38 s.
- The Linux build with the pinned toolchain (`KZ_LINUX_TOOLCHAIN=pinned tools/build.sh`, Zig for glibc 2.31) and the
  Windows build (`tools/build-win.sh`, the pinned llvm-mingw): both compile and link with no change to
  `port/kz1hd/` and none to the patches beyond those above. The backend put back from v0.18.0 compiles against the
  v0.20.0 draw engine.
- `tools/lint.sh`, `tools/check-tree.sh`, `tools/switches.py --check`, `tools/features.py --check`,
  `tools/website.py --check` and `tools/release/check_site.py`: clean.
- The release scrub (`assemble_payload.py`) over the payload's files: no key-like constant in v0.20.0's new files.
  It refused one new upstream file, `tools/test_check_public_tree.py` (the test of upstream's own tree guard), for
  its example Windows user path; the downloads now leave it out (`TOOLKIT_LEFT_OUT`, checked by
  `tools/tests/test_payload.py`). No player runs it.
- The game runs are in the next section.

## How it was checked in the game (2026-12-17 to 2026-12-19)

On one Linux machine (RTX 4050 Laptop, NVIDIA driver 595.112.7.0), headless (`PS3RECOMP_VK_WINDOW=0`), cores 0-3,
one run at a time under `work/bench.lock`, on AC and with the CPU below 75 C at each start, on test copies of the
game's VFS. A is the release branch before the move (3e6f8f0, Linux binary sha12 `249d07f5f32b`); B is this branch
(7eb3cd2, `32d0b33b7504`). Every run's manifest (`.run.json`) names its commit, a clean tree, the binary and the GPU;
the tools ran from B's tree, so A's runs are told apart by the binary's hash.

- Boot to the menu, 60 s each: both reach the menu movie. The log's `AddWorkloadWA` lines show `maxC=1` on the nine
  `Wws_Job` job managers in A and `maxC=4` in B, as expected from #646.
- Route replays (`tools/perf/ab.sh`, three A/B pairs per route): fase1-082, fase1-082-60rb, patio9-082-144rb and
  patio9-082-60rb each replay to the end with accepted outcomes in all six runs. B is slower by 1.3 to 2.8 % in fps
  on three routes (the interval excludes zero on fase1-082 and patio9-082-60rb), 4.2 % in 1 % low on
  patio9-082-144rb, and uses 6.5 to 9.3 % more CPU time per frame, carried by the SPU threads (+1.0 to +2.0 ms per
  frame). Not bisected; the likely cause is the job managers' maxContention of 4.
- Pictures (`tools/perf/shots_compare.py`, `SHOTS=250` on patio9-082-60rb): every B run passes against the three A
  runs, with no difference before the replay's documented fork.
- Soak (`tools/perf/soak.sh`, fase1-082 in a loop, 2 h per side): no growth in memory, threads or file descriptors,
  and no hang, on either side (B: RSS +0.39 MB/h, VRAM +0.22 MB/h). In B's fifth loop the player left the level and
  stayed out for the rest of the soak, so B's soak says little about play after that loop. Two more 1 h soaks of B
  (2026-12-19) did the same at loop 5 or 6, and so did a scratch build of B with every workload held at
  maxContention 1, so maxContention is not the cause. Only the first loop starts from the saved profile and replays
  exactly: there B matches A (at most 0.319 units off the recording, in both). Later loops are loose, starting where
  the last one ended (`docs/dev/measuring.md`), and the drift from the recording grows in both arms. It grows faster in
  B (loop 4: at most 92.5 units against 29.1 in A), until the player leaves the map. Hypothesis: the timing changes
  of the move make the loose replay drift further, as any change of frame timing can; it is not a gameplay fault,
  and no route replay (which starts from the save every time) diverged.
- Two-player FIFO stress (2P Team Deathmatch on Canyon Crossing, 14 runs per side of 192 s of play each, with a 4 ms
  sleep after each frame-end fence from a scratch build's stress hook): no FIFO resync (CO2), no hang and no crash on
  either side. User-handler waits: 1 in A, 6 in B, none deferred or late, the largest 0.2 ms; the difference is not
  significant (Fisher p=0.165, exact binomial p=0.125).
- The sweep of every campaign section and multiplayer cell (`tools/perf/sweep.py`, 73 cells, against 1B's sweep
  of 60a6353): 73 of 73 pass in B, 59.8 to 60.1 fps (A: 59.0 to 60.1). The frame pacing with the new
  `cellGcmGetLastFlipTime` holds the 60 fps limit everywhere.
- Features, one run per side: the intro and every Level 1 and Level 2 cutscene play with their audio; six checkpoint
  autosaves complete and the game continues from them after a restart; save files stay in the test VFS; Quit Game
  from the main menu and after pause > Quit exits with 0; over 20 minutes idle in Level 2 the audio device queue
  stays at 1024 samples and the output is never silent. The one difference is upstream's trophy change (ed346edb):
  B writes an empty `gamedata/trophies/NPWR03819.json` at `RegisterContext`, and on the next boot
  `GetRequiredDiskSpace` answers 0 bytes and the store loads from it.
- Windows build under Wine 11.0 (`tools/wine-test.sh --seconds 60`, an exe of 00b4bd5 with the same patch set): it
  reaches the menu at 60 fps.

Not checked: the Windows clock from host boot and a Nintendo-layout controller on real Windows, the Windows build of
7eb3cd2 on Windows itself, `KZ_STRESS_UCMD_STOP` (#229's stress, not in the tree), and soaks longer than 2 h.

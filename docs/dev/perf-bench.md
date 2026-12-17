# Benchmarking with recorded routes

How to compare two builds (or two settings) on the same scenes, and why the routes recorded by playing need a
rebase first. Measured 2026-11-09/10 on 55bd3b4 (v0.4.0, ps3recomp v0.19.0); the numbers are in the maintainer's
notes for that date.

## Why a played recording does not replay exactly

A route (`port/kz1hd/route.cpp`) replays the player's recorded input, frame by frame, from the player's first tick.
Two things make a replay leave the recorded path:

- **The settings.** The mouse look is recorded raw (`M dx dy`) and turned into a turn rate with the current
  `mouse_invert`, `mouse_yaw` and `mouse_pitch` (`pcoptions.cpp`), and `field_of_view` changes what the camera and the
  AI see. A route replayed with another `kz1hd_pc.ini` than the one it was recorded with goes its own way from the
  first mouse move (Level 7 of the testkit: position off at frame 162 with the player's settings; at frame 6703, as on
  the recording build, with the recording's `kz1hd_pc.ini`). **Replay a route with the `kz1hd_pc.ini` it was recorded
  with**, in a test VFS of its own. Film grain is one of those settings even though it only changes the image: the
  grain pass (`func_0029C030`) draws only while its alpha is above 2/255, and then takes two numbers from the game's
  global random generator per 32-pixel strip across the width the rasterizer reports (its slot 0x170), once per drawn
  view (so twice in split screen). How many strips that is has not been measured. `film_grain = 0` writes alpha 0
  (`port/kz1hd/native_ppu/post.cpp`) and removes all those draws, so a route recorded with grain and replayed
  without it, or the reverse, leaves the recorded random sequence at the first frame with grain (`rng@` in its
  signature). Keep `film_grain` the same on both sides of an A/B, and judge an A/B of `film_grain` itself on frame
  time, not on the route's outcomes. A low setting can drop the grain too: 10 % falls under 2/255 on a level whose
  grain strength (`Noise.Strength`) is below 0.0784. Inferred: only the defaults, one snapshot and Level 8 were read,
  all 0.12-0.15.
- **Loads on other threads.** The game reacts to resources that finish loading on other threads, and in a live
  recording they land on other frames than in a replay: in Level 7 a character's facial animation
  (`func_0022F6E0`) arrives in another frame, the faces' blink timer (`func_0022B220`) starts drawing from the random
  generator earlier or later, and from there the AI and the player's path differ. Of the eight testkit level routes
  only Level 4 replayed exactly. Replays agree with each other, though (eight Level 7 replays between 106 and
  142 fps: the same frames and the same position differences in all).

## Rebasing a route

`KZ_ROUTE_REBASE=<file>` next to `KZ_ROUTE_PLAY` (and `KZ_ROUTE_LOOSE=1`) writes what the replay gave the game and
what it found as a new route: the same input, the frame clock values, and the position and random generators this
build reaches. Later replays on the same build, settings and start follow it exactly. The writer is shared with the
recording (`port/kz1hd/route_rebase.h`, host test `tools/tests/test_route_rebase.sh`).

Result (2026-11-09, testkit Level 1 and 7 routes, the recording's `kz1hd_pc.ini`): each rebased route replayed twice,
headless, unpaced, loose: **0 position differences, no random-generator difference and no desync to the end**
(15305 and 14961 frames), against 10340 and 8258 frames off the recorded position before.

A rebased route belongs to one build's behaviour: a change that alters the game's logic (a lift of another EBOOT
translation, a fix in the runtime that changes timing the game reacts to) can make it diverge; the replay says so
(`position differs`, `random state differs`). Rebase again on the new base when that is intended. A change that
should not alter the game (a faster PSGL path) must keep 0 differences: the route is also a check.

## The route registry

`tools/perf/routes.tsv` names the routes the measuring tools know: for each name the level and the part of it the
route plays, the tick rate it was recorded at, whether it is rebased, what it serves (`ab`, `soak`, `visual`, or
`source`, a played recording kept only to rebase from), the frames and route events a full replay gives, the replay
outcomes accepted, the visual bound (see "Visual regression") and where the signatures were seen. The routes themselves are the player's recordings of the game
and never enter git: each lives in `work/routes/<name>.route` (`KZ_ROUTES` names another folder), recorded with
`KZ_ROUTE_REC=<file>` and rebased as above, with the start save beside it as `<name>.route.profile` (a savedata folder;
`ROUTE_SAVE` overrides it; the registry's `save` column names it when it is another route's, and then `ROUTE_SAVE` must
be set) and the `kz1hd_pc.ini` it was recorded with as `<name>.route.ini` (copy it into the test VFS yourself). `tools/perf/route_play.sh` and `tools/perf/ab.sh` take a registered name in place of a route file, and
run the game clock at the route's own rate (its `H tick_hz` line).

A rebased route does not always replay exactly: some runs fork on a frame where work from other threads lands (see
above). A signature names only the first difference: runs with the same signature can still split later (2026-12-11,
Level 1: `rng@2804` runs ended with 1182 or with 2399 position differences, and later forks land on varying frames).
The registry lists the outcomes accepted per route, as the first difference from the route (the lowest route line in
the `[route] ... differs` lines), and a bound on what follows (`posdiff`: the most position differences and the
largest offset seen in its accepted replays):

| Signature | Meaning |
|---|---|
| `none` | no difference from the route; passes on every route that accepts anything, listed or not |
| `rng@<line>=<now>` | the global random generator `0x012D8018` first differs at route line `<line>`, with value `<now>` |
| `rng2@<line>=<now>` | the second random state first differs at `<line>`, with value `<now>` |
| `pos@<line>` | the player's position first differs at `<line>` |
| `rng0x<address>@<line>=<now>` | another generator first differs; no route accepts it |
| `-` | nothing accepted (a `source` route) |

`tools/perf/routes.py check <name> <log>...` judges replay logs, and `tools/perf/ab_report.py` judges every run of an
A/B: a run passes only when it replayed to the end (`replay ended`, every event, no desync, not loose), with the
registered frame and event counts, position differences within the bound and an accepted outcome; a route not in the
registry accepts only `none`, and a soak log (`[route] loop N`) is not judged. Any other run is reported as `FAIL` with
the reason, its pair is left out of the differences and the report (and `ab.sh`) exits 1; a restarted `ab.sh` moves a
rejected run to `<out dir>/rejected/` and runs it again. Perf numbers are only ever compared within pairs; two accepted
outcomes can still differ late in the route (the Level 1 forks change the position from about frame 10112 of 15305),
which the frames and position differences columns show. The bound catches a run that strays further than any accepted
replay did, not a smaller change: acceptance shows that the replay ran to the end and stayed within what earlier
replays did, not that A and B played the same scene. A new outcome seen in a run is added to the registry only after
it repeats, with the date and runs.

## A/B runs

```bash
KZ_VFS=work/vfs-route ROUTE_SAVE=<saves>/fase1 \
  tools/perf/ab.sh <A binary> <B binary> <route> <level n> <pairs> <out dir>
```

- Runs A and B alternately (`AB_START=B` starts with B), each run under a benchmark lock (`BENCH_LOCK`, default
  `work/bench.lock`; point every script that starts the game at the same file: one game at a time on the machine), headless, 144 Hz clock (`KZ_TICK_HZ=144 KZ_GUEST_VBLANK_HZ=144`), loose.
  `A_ENV`/`B_ENV` set variables for one side only (an environment-switch A/B on one binary). `tools/perf/route_play.sh`
  is one run; it refuses the player's `work/vfs` and replaces the test VFS's savedata with `ROUTE_SAVE`.
- `tools/perf/ab_report.py <out dir>` (run at the end): per run fps, 1 % and 0.1 % low, p50 and p99 frame time, the main
  PPU thread's share and **its CPU time per frame** (from `perf.cpp`, which reads `/proc/self/task/<tid>/stat` at the
  first frame after the load and at the end), loadavg and the other processes using CPU (an instant `top` reading at
  40 s), frames and position differences (a warning when the runs did not all replay the same frames); then the
  paired difference B − A with a 95 % interval (Student's t over the pairs).
- The main thread's CPU per frame is the number to watch for main-thread work (PSGL, the engine): the main thread is
  the limit at 144 Hz (94–96 % busy in every run), and CPU per frame does not move when a run loses time waiting
  (a `KZ_JM_SKIP_US=10` run at 106 fps had the main thread 82 % busy at the same CPU per frame as the 119 fps runs).
- Session drift is large on a desktop that is in use: the same Level 7 replay went from 141.8 to about 119 fps over a
  day. Only paired runs are comparable; close the browser for small differences.

## Visual regression

`SHOTS=<n>` on `tools/perf/ab.sh` (or `tools/perf/route_play.sh`) also keeps frames every n route frames of each run:
`KZ_ROUTE_SHOTS` raises a trigger file for three route frames out of n and `PS3RECOMP_VK_DUMP_TRIGGER` dumps the presents
made while it is there into `<NN>-<A|B>.shots/`. Headless, the frames are the 1280x720 internal frame, not the
window's. At the end `tools/perf/shots_compare.py` judges each B run's frames against the A runs and writes
`visual.txt` (a line per frame) and a picture per differing frame in `visual-<NN>-B/` (the frame in grey, the differing
blocks in red); a failing frame makes the script exit 1. It compares port against port; a comparison with the PS3 is
the reference video's job.

```bash
KZ_VFS=work/vfs-route KZ_ROUTES=<routes> ROUTE_SAVE=<routes>/patio9-082-60.route.profile EXTRA_ENV=KZ_UNLOCK_LEVELS=1 \
  SHOTS=250 tools/perf/ab.sh <A binary> <B binary> patio9-082-60rb 9 2 <out dir>
```

- A frame is cut into 8x8 blocks and compared by their mean colour. A block differs when a channel mean is off by more
  than T (0-255); a frame fails with more than N differing blocks. T/N is the route's `visual` column in the registry;
  a route without one (`-`) is not judged, and `--tol`/`--blocks` set a bound by hand.
- Frames pair by moment, not by number: the dump numbers frames by present, and the load makes the count differ between
  runs. The presents made in the trigger's frames can lag by one frame in one run and not in the other, so every frame
  of a burst is compared with every frame of the other and the closest pair counts. With a trigger of one route frame
  (the first try, 2026-12-17) a turning camera gave 2924 differing blocks between two replays, and 2 of 14 shots got
  no present at all; with three, none of that.
- Replays of one build draw the same frames only until a run leaves the route (its first `[route] ... differs` line).
  After that the damage flash, smoke and enemies differ, even between runs with the same outcome (on 2026-12-17 a
  `KZ_MLAA=off` run, which changed nothing visible, differed from both same-outcome A runs in 8 of the 9 frames after
  its fork, and its twin in none). So `ab.sh` passes `--every $SHOTS`, the logs beside the shots place each shot on
  the route (shot i is route frame i*SHOTS), and a shot from the first frame where B or an A run left the route on is
  compared and reported (`PASS`/`DIFF (after the fork)`) but does not fail. A B run with no shot before that is not
  judged (exit 2), and `ab.sh` fails when no B run was judged. Pick `SHOTS` so that several shots fall before the
  route's first fork: on `patio9-082-60rb` the forks come at frame 3557 or 3849, so `SHOTS=250` judges 15 shots and
  `SHOTS=1000` only 4.
- The bound of `patio9-082-60rb`, 16/48, from replays of one build on 2026-12-17: before the fork, frames agreed to
  a largest block difference of 10 or less, except where the HUD's ammo counter was mid-animation on the first route
  frame (31 blocks over 16, largest 33.7) and a decal or two (up to 5 blocks, largest 30.9). A 64x64 patch painted into
  one shot (64 blocks) fails. Smaller or subtler changes are under the replay noise: a 16x16 patch (4 to 9 blocks) or
  `PS3RECOMP_VK_ANISO=1` (no anisotropic filtering: up to 50 blocks over 4, none over 16 but decals) pass; the host
  test (`tools/tests/test_shots_compare.py`) shows a 16x16 patch caught with a tighter bound.

## The sweep

`tools/perf/sweep.py` opens every campaign section and every multiplayer mode and map from the game's menus, one
headless game run each, and checks that each reaches play and holds the game clock: the regression run for a change
that touches the whole game (a lifter fix, a ps3recomp update). The cells are listed in `tools/perf/sweep.tsv`, next to
the route registry: the campaign's 36 sections and the 37 mode and map cells of Battlefields > One Player, by their
rows on the menus. A campaign cell starts on a fresh profile with `KZ_UNLOCK_LEVELS=1` and `KZ_DEBUG_MENU=1`: in a
build that is not a submission one the main menu's SQUARE opens a list of every level and, under each, its sections
(without `KZ_DEBUG_MENU` it opens the player's Select Level, levels only). A multiplayer cell starts from a saved
profile (`--save`).

```bash
flock -n work/bench.lock true &&   # nothing else is running the game
  tools/perf/sweep.py --vfs work/vfs-test --save <saves>/profile --out work/sweep-<date> [CELL...]
```

- `CELL` is a name or a pattern on it (`c3.*`, `mp-TDM-*`) or a kind (`campaign`, `mp`); none is all 73 cells.
  `--list` prints them, `--dry-run` prints each cell's files and input and runs nothing.
- Each cell rewrites the test VFS's `kz1hd_pc.ini` (1280x720, 60 fps limit, V-Sync off) and replaces its savedata
  (`--vfs` must be a test copy; the script refuses `work/vfs`), walks the menus on `PAD_FILE`, then measures 64 s in
  play while the player walks and turns (`PAD_STICK_FILE`) in God mode (`KZ_DEBUG_GOD`). It passes when the game is
  alive at the end and the game clock ran at 60 ticks a second (within 3 %); the fps over the same span is reported.
- Each cell waits for the benchmark lock itself (`BENCH_LOCK`), then until the CPU package is under 75 C (`--cool`), and
  runs on CPUs 0-3 (`--cores`). A cell takes 3 to 5 minutes, so the whole sweep is about 5 hours: run it unattended
  (`systemd-run --user`, a laptop on AC).
- In the out folder, per cell: `<name>.log`, `<name>.driver.txt` (each step and the `[kz-stats]` line at the marks),
  `<name>.run.json` (`tools/perf/run_manifest.py`; its note holds the result) and three pictures (`menu`, `play0`,
  `play1`, PPM from `PS3RECOMP_VK_DUMP_TRIGGER`); `results.tsv` has a line per cell. A cell with its `.run.json` there
  is kept when the sweep is started again; delete the file to redo it.
- The game's other variables come from the environment, so an A/B of a switch is two sweeps with and without it
  exported. The menu paths are fixed; a change to the menus (or a profile that starts elsewhere) shows as
  `PAD NOT READ` or a cell that never reaches play in `<name>.driver.txt`, and in the `menu` picture.

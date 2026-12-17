# Developer tools: which one answers which question

The tools the repository already has, sorted by the question they answer, with the page that explains each. Nothing
here is new machinery: it is a map. Every tool that reads the game needs your own files; the host tests and the
checks marked "no game" do not. `tools/check-deps.sh --dev` lists which optional debugging and measuring tools are
installed.

## Sharing one machine

Several people or agents on one machine must not measure while something else loads the CPU, and must not start two
games at once.

| Lock | Who takes it | How |
|---|---|---|
| `work/bench.lock` | every run that starts the game: route replays, A/B runs, soak tests, the sweep, the `ingame_*` checks, a play session | `flock work/bench.lock <command>`; `tools/perf/ab.sh`, `tools/perf/sweep.py` and `tools/tests/ingame_*.py` take it themselves, `route_play.sh` and `soak.sh` leave it to their caller; `BENCH_LOCK` names another file |
| `work/build.lock` | lifts, builds, `tools/ps3recomp-patched.sh`, the Windows cross build, VMs | `flock work/build.lock tools/build.sh` (with `KZ_JOBS=4` on a shared machine) |

A benchmark takes both, so that no build runs under it. A build started while something measures goes under
`build.lock` or under `nice -n 19` ([measuring.md](measuring.md)). Wait on a lock, hold it briefly, and stop only
the processes you started yourself.

## Is my setup ready?

| Question | Tool | Read |
|---|---|---|
| Are the build tools and libraries there? | `tools/check-deps.sh [--win] [--dev] [--json]` | [BUILDING.md](../BUILDING.md) |
| Are my game files the ones the port was made from? | `tools/check-game-files.py` | [GETTING-FILES.md](../GETTING-FILES.md) |
| Does anything I am about to commit hold game files, personal paths or keys? | `tools/check-tree.sh` (no game) | [AGENTS.md](../../AGENTS.md) |
| Does the patch series still apply? | `tools/ps3recomp-patched.sh` (no game) | [patch-numbers.md](patch-numbers.md) |

## Did I break something?

| Question | Tool | Read |
|---|---|---|
| Do the host tests pass (what CI runs)? | `tools/run-host-tests.sh`, `tools/lint.sh` (no game) | [AGENTS.md](../../AGENTS.md) |
| Do the host tests overrun memory or hit undefined behaviour? | `CC=clang CXX=clang++ KZ_SANITIZE=address,undefined tools/run-host-tests.sh` (CI's sanitizers job; its `--except` list says which tests cannot run so) | [ci.yml](../../.github/workflows/ci.yml) |
| Does the Windows side of the runtime still work? | `tools/wine-host-tests.sh` (no game), `tools/wine-test.sh` (the game under Wine) | [windows-build.md](windows-build.md) |
| Does the game still boot and reach a level? | `PS3RECOMP_VK_WINDOW=0 tools/run.sh <s> <log>` with `PAD_SCRIPT` | [testing.md](testing.md) |
| Do the frame-rate limits and the game clock hold? | `tools/tests/ingame_fps_limits.py` | its docstring |
| Does the internal resolution follow the settings? | `tools/tests/ingame_internal_res.py` | its docstring |
| Does every campaign section and multiplayer map still load and play? | `tools/perf/sweep.py` (`tools/perf/sweep.tsv`) | [perf-bench.md](perf-bench.md), "The sweep" |
| Does a picture match? | `PS3RECOMP_VK_DUMP`, `tools/ppm_sheet.py` | [testing.md](testing.md), "Pictures" |
| Does the Vulkan use pass validation? | `PS3RECOMP_VK_VALIDATION=1` | [testing.md](testing.md) |

## Is it faster, and where does the time go?

| Question | Tool | Read |
|---|---|---|
| Why did a frame stutter (shaders, textures, a load)? | the `[kz-stall]` and `[rsx stall]` lines, `KZ_STALL_MS` (always on) | [measuring.md](measuring.md), "Stall log" |
| Frame times and CPU per thread of one run | `KZ_ROUTE_PLAY` (a recorded route), the `[perf]` lines, `KZ_PERF_OUT`, `KZ_PERF_EVERY` | [measuring.md](measuring.md) |
| Is build B faster than build A, beyond noise? | `tools/perf/ab.sh`, then `tools/perf/ab_report.py [--json]` | [perf-bench.md](perf-bench.md) |
| Does build B draw a route like build A? | `SHOTS=<n> tools/perf/ab.sh`, `tools/perf/shots_compare.py` | [perf-bench.md](perf-bench.md), "Visual regression" |
| Compare two frame-time files | `tools/perf/frametimes.py show [--json]` | [measuring.md](measuring.md) |
| Which functions cost the most, per thread? | `KZ_PROF`, `tools/prof_report.py [--json]`, `tools/prof_lines.py` | [performance.md](performance.md), "Tools and measuring with care" |
| Where is a thread stuck or spinning? | `tools/stack_sample.sh` (with `KZ_PTRACER=1`) | its header |
| Which spans of a frame are slow? | `PS3_TRACE`, `tools/trace_frames.py`; live: Tracy (`KZ_TRACY_DIR`) | [measuring.md](measuring.md), "Tracy" |
| What does the GPU do in one frame? | RenderDoc with `KZ_RENDERDOC=<n>` | [testing.md](testing.md) |

What changed is known only next to what was run: every route replay, sweep cell and `ingame_*` check writes `<log>.run.json`
(`tools/perf/run_manifest.py`) with the commit, whether the tree was dirty, the binary's hash, the GPU and driver and
the session header. Compare two results only when their manifests say the same build, settings and machine, or say
exactly what differs.

## Does it hold up over hours?

| Question | Tool | Read |
|---|---|---|
| Memory, threads, descriptors and fps over hours | `tools/perf/soak.sh`, then `frametimes.py soak [--json]` | [measuring.md](measuring.md), "Soak tests" |
| Host-side leaks and overruns | `-DKZ_ASAN=ON`, `tools/perf/asan.supp` | [measuring.md](measuring.md), "ASan and LSan" |

## Why did it crash or hang?

| Question | Tool | Read |
|---|---|---|
| Is a player's report a known problem? | `tools/triage.py <play.log or support zip>`, `tools/crash-signatures.tsv` | [crash-reports.md](crash-reports.md), "Triage" |
| What do the players' reports say, by version, hardware and source? | `tools/triage.py reports INPUT ...` (RecompLauncher exports, support packages, `play.log` files, the reports file kept by hand; and `versions`, `hardware`, `issues`), `tools/feedback/report-issues.tsv`, `tools/feedback/reports.example.tsv` | [crash-reports.md](crash-reports.md), "Triage" |
| What happened at a crash or a hang? | the `[kz-crash]`/`[kz-hang]` report, `KZ_CRASH_DIR`; `KZ_CRASH_TEST` to make one | [crash-reports.md](crash-reports.md) |
| On which machine and settings did it run? | the `[kz-sys]` session header at the top of every log | [crash-reports.md](crash-reports.md), "The session header" |
| GPU hang or lost device | the device-lost report | [testing.md](testing.md), "GPU hangs and lost devices" |

## What does this switch do?

[switches.md](switches.md) lists every environment variable the game reads, the file that reads it (where its
meaning and default are written) and the docs that name it. It is generated by `tools/switches.py`.

## What is in the game's data?

| Question | Tool | Read |
|---|---|---|
| What is in a `.psarc`? | `tools/psarc_ls.py` | [formats.md](formats.md) |
| What does a game script do? | `tools/lua4dis.py` | [formats.md](formats.md) |
| Where is a US address in the European edition? | `tools/edition_map.py`, `re/eu/address_map.tsv` | [editions.md](editions.md) |
| What state does a lifted SPU function start from? | `tools/spu_capture.py`, `tools/spu_sym.py` | their docstrings |

## Reporting a result

A finding in a pull request, a doc or a note keeps four things apart, so a reader can tell what was seen from what
is believed:

- **Observation**: what was run (the command, the manifest or commit, the level, how long, the input) and what the
  log, the numbers or a picture showed.
- **Interpretation**: what the observation means, and what else could explain it.
- **Cause**: confirmed only by a change that removes the effect and a test that fails without it; until then, a
  hypothesis, said so.
- **Limits**: what was not run (another GPU, Windows, the European edition, a longer run) and the date.

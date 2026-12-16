# Crash reports, hang reports and the session header

What the game writes to its log (stderr, `work/play.log`) so a crash or a hang can be told apart and located from the
log alone, and how to test it without waiting for a real crash. The code is `port/kz1hd/crash_report.c` and
`port/kz1hd/sys_info.c`; `tools/release/support.py` and the launcher read these lines, so keep the formats.

## The session header

Right after the version line, one line per fact:

```
[kz] Project Vekta <version> ...
[kz-sys] os: Windows 11 (10.0.22631)
[kz-sys] cpu: AMD Ryzen 7 7800X3D 8-Core Processor
[kz-sys] cores: 8 cores, 16 threads
[kz-sys] memory: 31.2 GB, 22.9 GB available
[kz-sys] env: KZ_CRASH_DIR="~/Project Vekta/work/crash" KZ_STARTED_BY=setup
[kz-sys] started-by: setup
[kz-sys] settings: anisotropic=16 antialiasing=on ... vsync=fifo
[kz-sys] dlss: yes
```

- `os`: Windows from `RtlGetVersion`, with ` under Wine <version> on <host>` under Wine or Proton; Linux from
  `/etc/os-release` and `uname`.
- `env`: the `KZ_*` and `PS3*` variables set when the game started, before `kz1hd_pc.ini` adds its own; `settings`:
  `kz1hd_pc.ini` as read at start. Both are `name=value` pairs, sorted, space separated; a value with a space is in
  double quotes, and the home folder at the start of a value is written `~`.
- `started-by`: `KZ_STARTED_BY` (the launcher sets `setup`, `zip`, `recomplauncher`, `quiver` or `source`), else
  `unknown`.
- `display` lines come later, once the window exists (SDL's video runs on the frame clock's thread), one per
  monitor: `2560x1440@144Hz scale 125%`. The scale is the monitor's DPI over 96 and is written on Windows only; on
  Linux there is no one answer (X11's DPI is not the desktop's scale).
- The GPU and driver lines come from the Vulkan backend (`[RSX vulkan] driver: ...`).

## The crash report

An unhandled fault on any thread, or `abort()` (`std::terminate`, a failed assert):

```
[kz-crash] begin
[kz-crash] exception: 0xC0000005 EXCEPTION_ACCESS_VIOLATION        (Linux: signal: 11 SIGSEGV)
[kz-crash] address: 0x00007ff6a1b2c3d4
[kz-crash] access: write 0x0000000000000000
[kz-crash] module: KZ1HD.exe+0x2c3d4
[kz-crash] thread: 4242 spu 1:0
[kz-crash] uptime: 72.4 s
[kz-crash] version: Project Vekta <version> ...
[kz-crash] registers: rip=0x... rsp=0x... rbp=0x... eflags=0x...
[kz-crash] registers: rax=0x... (five lines in all)
[kz-crash] #0 KZ1HD.exe+0x2c3d4
[kz-crash] #1 KZ1HD.exe+0x1a0f00
[kz-crash] signature: KZ-3F2A-91C0
[kz-crash] render: <the last GPU passes, when the backend has them>
[kz-crash] end
```

- `exception`: the code in upper-case hex and its name; Windows' own codes, or `signal: N NAME` on Linux and for
  `abort()` on both (`signal: 22 SIGABRT` on Windows, `6` on Linux). `access` (read, write or execute, and the
  address) only for an access violation. `address` and `module` are where it faulted (for `abort()`, frame #0).
  `registers` are missing for `abort()`, which has no fault context.
- `thread`: the system's thread id and the name the runtime gave the thread (`ppu main`, `spu 1:0`, `audio mix`...;
  the rest of the line), `main` for the main thread, `unnamed` for a thread nobody named.
- Frames: up to 32, `#<n> <module>+0x<offset>`. #0 is the faulting instruction, the rest are return addresses. The
  offset is from the module's base on Windows (an RVA) and the ELF virtual address on Linux (the address less the
  load bias), which is what `addr2line -e`, `nm` and `llvm-symbolizer` take. Nothing is symbolized in the game: the
  lifted functions are named by guest address in the symbol table (`_Z13func_0037DE70P11ppu_context`), so the
  support package can name each frame later on the player's PC.
- `signature`: `KZ-` and 8 hex digits, the FNV-1a hash of the exception code (Linux: the signal number) and the first
  5 frames' `module+offset`, the same from run to run of the same build.
- A copy of the block, without the `[kz-crash] ` prefix, goes to `$KZ_CRASH_DIR/crash-YYYYmmdd-HHMMSS.txt` (local
  time; `-2`, `-3`... if the name is taken) when `KZ_CRASH_DIR` is set; the launcher sets it to `<work>/crash`, and
  the folder is made if it is not there.

How it is installed: `kz_crash_install` in `main()`, before `ppu_run`. `ppu_run`'s `ps3_stdio_init` installs the
runtime's own filter over it later, keeps it as its previous one and calls it between two flushes of the buffered
stdout and stderr, so the log has what the game printed before the crash, then the report, then the rest. The
vectored handlers (`vm_commit_veh`, the guard pages, the write tracking of patch 3031) run first and go on for the
faults they resolve; only what none of them took reaches the report. On Linux the same chain runs from
`win32_compat.c`'s SIGSEGV/SIGBUS/SIGILL/SIGFPE dispatcher.

The report is written line by line with `write()` / `WriteFile` to stderr's descriptor, from fixed buffers, because
the crashing thread may hold the stdio lock. A second thread that faults meanwhile waits; a fault inside the report
ends the process. On Windows the process then ends with the exception code as its exit status, without the Windows
Error Reporting dialog (`KZ_CRASH_WER=1` hands it to Windows instead); on Linux it ends by its signal.

Limits: `__fastfail` (Windows) runs no handler at all, so it has no report (the launcher still sees 0xC0000409). A
stack overflow is reported on the main thread (on Windows from a new thread with its own stack, on Linux from the
alternate signal stack) and on another thread only on Windows; on Linux the
runtime's threads have no alternate signal stack and die without a report. On Linux the unwinder may take the
loader's lock: a crash inside `dlopen` can stop the report after the lines before the frames.

## The hang report

When no new frame came for 5 s (`KZ_HANG_WATCH`) and the window is not minimized, once the game has shown its first
frame (so a long boot or the data step never counts), and again at 30 s; never more than three times a session, and
the game is never stopped:

```
[kz-hang] begin
[kz-hang] no new frame for 5 s
[kz-hang] version: ...
[kz-hang] uptime: 312.0 s
[kz-hang] frames: 8812
[kz-hang] frame loop: last ran 0.0 s ago
[kz-hang] thread: 4242 ppu main
[kz-hang] #0 ntdll.dll+0x9f6a4
[kz-hang] ...
[kz-hang] thread: 4250 frame clock
[kz-hang] ...
[kz-hang] end
```

`frames` is the guest's flip count; `frame loop: last ran` tells a game whose frame loop still runs (the guest is
stuck) from one stuck inside the loop (a present, the driver). Every thread but the watchdog's own follows, with up
to 32 frames each. Windows: a Toolhelp snapshot of the process's threads, each stopped (`SuspendThread`) only for
its registers and a copy of its stack, then let go and unwound on the copy. Linux: each thread in `/proc/self/task`
gets a real-time signal (`SIGRTMIN+6`) whose handler unwinds its own stack; a thread that does not answer in 0.5 s
is listed without frames. A copy goes to `$KZ_CRASH_DIR/hang-YYYYmmdd-HHMMSS.txt`. When frames come again the log
says `[kz] hang watch: frames again after N s`.

## Triage

`python3 tools/triage.py <play.log or support zip>` gives a first look at a report: the version, system, GPU and
driver from the session header, how the last run ended (the crash or hang report and its signature in `play.log`
only: a support package's older logs and `crash/` reports are earlier sessions), the known problems of
`tools/crash-signatures.tsv` the log matches with the files each was found in, the stall log's summary ([measuring.md](measuring.md), "Stall log") and
a frame limit above the display's refresh rate with V-Sync on. A support package is read without unpacking it, its
text files only. A row of the table is an id, the issue, regular expressions that must all match somewhere in the
log, and one line on what it is; a new row comes with a made-up case in `tools/tests/test_triage.py` (never a
player's log).

Players' reports from every source are counted together by `tools/triage_reports.py`, through `tools/triage.py`.
Its commands take any mix of these inputs, and every report keeps its origin: a source and a ref in it, with
`source:ref` as its key, so the same number in two sources is two reports.

| Input | Source | Ref |
|---|---|---|
| RecompLauncher's player-reports export (its `.zip`, or the folder it unpacks to: `reports.json`, and `play.log` of the last session for the reports that sent one) | `recomplauncher` | the report's id (a bare number elsewhere means this source) |
| the port's support package (`project-vekta-support-YYYYmmdd-HHMMSS.zip`; its date is the report's) | `support-package` | that standard name, which holds only a date; a package under any other name stops the run (give it a row in a reports file) |
| a loose `play.log` | `log` | the first 10 hex digits of its text's SHA-256: its file name may hold a PC or player name, so it is never printed (the same log twice stops the run) |
| a reports file, kept by hand in `work/feedback/` (never committed) | the row's: `recomplauncher` (a report no export holds), `quiver` (Quiver Launcher), `github`, `email`, `other`, ... | the row's: `#N`, `#N#issuecomment-M`, a hand-given id |

The reports file holds the reports that came by an issue comment, an email or another launcher: tab-separated, a
header line `source ref date version verdict system cpu gpu log`, one report a row (empty columns may be left off
the end). `date` is `YYYY-MM-DD`, `verdict` one of `Plays great`, `Has problems`, `Won't run` or empty (shown `?`),
and `log` a `play.log` or support package the maintainer saved (never fetched from GitHub), relative to the file:
its numbers are counted and its header fills the columns left empty. An unknown source or verdict, a ref with a
space, a bad date, a missing log or a wrong number of columns stops the run; the error names the line and the column,
never the cell's text. The ref, system, CPU and GPU of a row are printed as written, in every mode and in the issue
tables: never a player's name, PC name, path or note there. A ref is `#N`, `#N#issuecomment-M`, or letters, digits,
`.`, `_` and `-`. `tools/feedback/reports.example.tsv`
documents the columns with invented values. A report read from a log or a support package takes its version, system,
CPU, GPU, driver and RAM from the session header and has no verdict; a header that says `under Wine ... on Linux`
is Linux with Proton.

- `triage.py reports INPUT [MORE ...] [--json | --md]` (or just `triage.py EXPORT.zip`): one row per report, keyed by
  source and ref (when a RecompLauncher id is in two exports the newer `updated` wins and the old version and verdict
  are noted): source, ref, version, verdict, status, system, Proton, CPU, GPU, driver and RAM from the `pc` field, and for a report with a log
  the numbers of its `[kz-stats]` lines ([measuring.md](measuring.md)): gameplay windows (two lines 2 s apart whose
  ticks per second are above 20 and below 400; menus and loads freeze the clock, a counter that goes back at a level
  load skips the pair), their median and 5th-percentile fps (the value at `int(0.05 * n)` of the sorted windows),
  gaps of 50 and 100 ms or more in those windows, hangs (`[kz-hang] begin`), crashes (`[kz-crash] begin`), the
  `[launcher] session ended` line (without it, the game's own `[kz] quitting (...)` line is a normal end too:
  "no launcher line, quit"), the frame limit, V-Sync, display refresh and present mode at start, and the limits the
  gameplay windows ran under. The game clock runs at the limit (`pc_tick_hz` in `port/kz1hd/pc_rates.h`; 60 below
  100), so a window whose ticks per second are within 2 of 30, 60, 120, 144, 165 or 240 ran under that limit, also
  after the player changed it in the menu (the game prints only its first 8 `game clock at N Hz` lines); a limit
  counts when it held 5% of the windows, two at least, and the one with the most windows is the report's limit.
  Unlimited (a 1000 Hz clock) is above the gameplay bound, so its windows are not counted. Flags:
  `cold-cache` (a log with its header and no `pipeline list: building N` line, or N under 100: a first run's shader
  stutter, #121 Reports 14 and 16), `limit-over-refresh` (the limit at start, or the report's limit, above the
  display's refresh with V-Sync on: #121 Report 6), `limit-changed` (the windows ran under more than one limit, or
  under another than the one at start), `weapon-shake` (the note names the weapon,
  or the arms, near a word for shaking, in English, Portuguese, Spanish, French, German or Russian), `hang`,
  `crash`, `cut-log` (neither end line: sent with the game running; a log whose head was cut keeps its tail, so
  its end line, but has no settings line) and the ids of
  `tools/crash-signatures.tsv` it matches; `also` names the second source of a linked report.
- `triage.py versions INPUT ... [--since OLD.zip]`: per version, reports by verdict and by source, with and without
  a log, the
  median of the reports' median fps for each frame-limit bucket of the report's limit (30, 60, above 60, unknown;
  only reports in the same bucket compare) and the share of each flag (`weapon-shake` of every report, the others
  of the reports with a log); `--since` lists the reports that are new, gone, or changed version or verdict. A
  pre-release (`v0.9.0-rc1`) sorts below its release.
- `triage.py hardware INPUT ...`: reports by GPU family (NVIDIA RTX 50/40/30/20, GTX; AMD RDNA 4/3.5/3/2/1,
  iGPU, older; Intel Arc, iGPU), CPU family, system (Windows, Linux, Linux+Proton, Steam Deck) and RAM, and whether
  each has a "Plays great" on the newest version, each also by source, and the totals by source.
- `triage.py issues INPUT ... [--issue N] [--body-file N=FILE] [--out DIR]`: for each issue of
  `tools/feedback/report-issues.tsv` (source, ref, the issue, the report's label there, and an optional `also`;
  nothing else; a three-column row is the older form, a RecompLauncher id, the issue, the label), the
  numbers table that goes between `<!-- reports:begin -->` and `<!-- reports:end -->` in the issue body, as a
  unified diff of the body fetched read-only (`gh issue view N --json body`). Without the markers the diff adds them
  at the end and says so. It never writes to GitHub: with `--out` it writes the new body and prints the
  `gh issue edit` command for the maintainer (the path relative to the repository, or to `~`). The date in the
  table's note is the newest export's, with the count of the table's reports no export holds ("N other reports"). The Source and Id
  columns come from the mapping; a report in none of the inputs is "not in the inputs", one without a log "no log".
  The Limit column is the report's limit, with the others the windows ran under
  and the limit at start when it differs.

A report that arrives twice (a RecompLauncher report also posted on GitHub) is one report: the mapping's `also`
column on the main row names the other key (`github:#199`, or a bare RecompLauncher id), and every command counts it
once, under the main row's source, taking what that one lacks (a log, a field) from the other. Links go one step: a
key that is an `also` and also a main row with its own `also`, or an `also` of two rows, stops the run. `--mapping FILE`
(every command) reads another mapping. `versions --since` needs a RecompLauncher export among the inputs.

The output holds only what may be public (sources, refs, versions, verdicts, the status of the reply, the dates of the report,
the system and its edition, CPU and GPU names, the driver, the RAM, numbers): the note is only searched, and the
player's name, the replies, the logs' paths and their `[kz-sys] env` line are never printed. The exports, the
reports file and the saved logs stay in `work/`. Its test, `tools/tests/test_triage_reports.py`, builds made-up
inputs of each kind.

## Testing them

- `KZ_CRASH_TEST=<kind>` (default unset) makes the game fail on purpose, `KZ_CRASH_TEST_DELAY` seconds (default 5)
  after start:
  - `null-thread`: a write through a null pointer on a thread of its own (`kz crash test`), while the game runs;
  - `hang`: the frame loop stops for good (no presents, no flips), so the hang reports come at 5 and 30 s;
  - `null-main` (a read through a null pointer), `abort`, `illegal` (an invalid instruction), `stack` (endless
    recursion) and `fastfail` (`__fastfail` on Windows; `SIGKILL` on Linux, an end nothing in the process sees):
    on the main thread, after the delay, after `ps3_stdio_init` and before the game's code starts (the window is
    open).
  `gpu-lost` belongs to the Vulkan diagnostics.
- `KZ_HANG_WATCH=<seconds>` (default 5): the first hang report after that long, the second at six times as long;
  `0` turns the watchdog off.
- `KZ_CRASH_DIR=<folder>` (default unset): where the copies go.
- Host test: `tools/tests/test_crash_report.sh` builds `tools/tests/test_crash_report.c` with these files and
  ps3recomp's `ps3_stdio.c` and `win32_compat.c`, runs every kind in a child process and checks the blocks, the exit
  status, the signature on a second run, the copies, two threads crashing at once, the hang reports (and none with
  `KZ_HANG_WATCH=0` or the window minimized) and the session header; then `addr2line` on frame #0. The Windows build of
  the same program runs under Wine in `tools/wine-host-tests.sh`, without the `stack` kind (Wine hangs on the
  overflow before any handler runs; `KZ_CRASH_TEST_SKIP=<kinds>` leaves kinds out). That kind is checked on Windows
  itself: `test_crash_report.exe <empty folder>` from the same build, with `libwinpthread-1.dll` beside it.

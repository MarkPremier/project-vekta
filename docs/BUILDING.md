# Building

This page is for building from a Git clone or the source archive. To play, the release downloads build the port on
your PC with their own tools, on Windows too: [INSTALL.md](INSTALL.md).

The tested route from a clone is Linux x64: a native Linux build, and a Windows x64 exe cross-built on Linux. On
Windows, the release's setup program and zip build the port with the toolchain they carry, since 0.2.0
([Building on Windows or macOS](#building-on-windows-or-macos)); building from a clone on Windows itself is not
supported. As of 2026-10-30 every step below was run on the maintainer's machine (CachyOS, clang 23, an NVIDIA RTX
3070 Ti).

## The short way

After getting the code (step 1) and the tools (the table in step 2; Python's packages come by themselves), one
command does steps 2 to 4:

```sh
tools/install.sh
```

It asks where your files are (Enter keeps the path it offers), checks them as `tools/check-game-files.py` does,
then makes the venv, patches, lifts, prepares `work/vfs` and builds, with one progress bar. The paths are kept in
`work/paths.env`, which every script reads (a `KZ_*` variable you set still wins), so afterwards `tools/play.sh`
needs nothing else; it also offers an applications-menu entry with the project's icon (`tools/release/firstrun.py
--remove-desktop` takes it out). Run it again after an update or to point at other files: finished steps are skipped, and a
step that was stopped or failed is where the next run starts. The log is in `work/logs/` (your home folder written
as `~`). Without questions: `tools/release/firstrun.py --eboot PATH ...` (`--help`, `--dry-run` shows the plan).
It is `tools/release/firstrun.py`, after Project Pyrrhus's and Project Helghast's first-run builder.

It also asks once whether to download NVIDIA DLSS: yes means you accept NVIDIA's DLSS SDK licence
(<https://github.com/NVIDIA/DLSS/blob/v310.9.16/LICENSE.txt>; the question shows the text it downloaded), and the build
then fetches the SDK's files from NVIDIA's repository, checks them against the pins in `tools/release/toolchain.json`,
builds DLSS in and puts `libnvidia-ngx-dlss.so.310.9.16` beside `work/build/KZ1HD`. No means no download and no DLSS
(the PC menu shows it as "(not built)"); AMD FSR 3.1 is built either way. The answer is kept in `work/dlss-choice`;
to change it, run `tools/install.sh --dlss accept` or `--dlss decline`.

## 1. Get the code

```sh
git clone --recurse-submodules https://github.com/gustavomorinaga/project-vekta
cd project-vekta
```

Or, from a release, the source archive (`project-vekta-X.Y.Z-source.tar.gz` on the
[releases page](https://github.com/gustavomorinaga/project-vekta/releases)): it is the release's tree with ps3recomp at
its pinned commit, so no submodule step. Check it first, then unpack it:

```sh
sha256sum -c --ignore-missing SHA256SUMS
tar xzf project-vekta-X.Y.Z-source.tar.gz
cd project-vekta-X.Y.Z
```

The steps below are the same from there; only `tools/check-tree.sh` and the lint need a git checkout.

An existing clone without the submodule: `git submodule update --init`. On Windows checkouts keep
`core.autocrlf=false` for the checkout: some ps3recomp sources are CRLF and the patches carry those bytes
(`tools/ps3recomp-patched.sh` stops and says how to fix a submodule checked out with CRLF; the patch step itself
applies with `core.autocrlf` off whatever your Git configuration says, since 0.8.2).

## 2. Tools

| What | Arch / CachyOS packages | Notes |
|---|---|---|
| C/C++ compiler | `clang lld llvm` | clang is what the scripts call; `llvm-profdata` for `tools/pgo.sh` |
| Python 3.10+ | `python` | plus a venv for ps3recomp's tools, below |
| Vulkan | `vulkan-headers vulkan-icd-loader glslang spirv-tools` | a Vulkan driver for your GPU |
| Libraries | `sdl2-compat zlib` | SDL2 (or sdl2-compat over SDL3) |
| Movies | `ffmpeg` | loaded at run time; without it the game runs and skips the movies |
| Windows cross build | nothing more: `tools/build-win.sh` fetches its pinned toolchain on the first run | (`KZ_WIN_TOOLCHAIN=system`: `mingw-w64-gcc` and, from the AUR, `mingw-w64-sdl2 mingw-w64-zlib mingw-w64-glslang`) |

Other distributions have the same packages under their own names; glslang needs its development files too (Debian
and Ubuntu: `glslang-dev glslang-tools`; without them every frame is black). CMake and Ninja come from the venv:

```sh
python3 -m venv work/venv
work/venv/bin/pip install cmake ninja -r third_party/ps3recomp/requirements.txt
```

`tools/env.sh` puts `work/venv/bin` first on the `PATH` of every script and uses its Python (`KZ_PY`).
`tools/check-deps.sh` (`--win` for the cross build) says what is still missing.

**Optional, the sandbox:** `tools/sandbox.sh [--gpu] -- COMMAND` runs a command with the system, the repository and
your game files read-only, only `work/` and a private `/tmp` writable, and no network (bubblewrap, Linux only). For
example `tools/sandbox.sh tools/lift.sh`, or `tools/sandbox.sh --gpu tools/play.sh` for a run with a window. Checked
by its host test (2026-10-30); a full lift, build and run inside it is not tried yet.

## 3. Your files

Put your files where [GETTING-FILES.md](GETTING-FILES.md) says (or point the `KZ_*` variables at them) and check
them:

```sh
tools/check-game-files.py
```

## 4. Patch, lift, build

```sh
tools/ps3recomp-patched.sh   # work/ps3recomp-patched: ps3recomp v0.20.0 + port/patches, in series order
tools/lift.sh                # work/lift (the game's code as C++); a few minutes
tools/setup-vfs.sh           # work/vfs: the folder the game runs from, with the movies taken out of the archive
tools/build.sh               # work/build/KZ1HD
python3 tools/kzbuild.py data   # only for the disc package's .edat: the data archive, after the build (below)
```

- The Killzone Trilogy disc's package installs a `data_ps3.psarc.edat` of licence type 3, which RPCS3 decrypts only
  with the key the game itself passes when it starts. With such a game folder and no `data_ps3.psarc` yet,
  `check-game-files.py` says `PENDING` (or, when it finds no RPCS3 to make the archive with, fails before the build),
  `setup-vfs.sh` places the `.edat` (the game is not played until the archive is made), and `kzbuild.py data` (after
  the build) starts the built game once without a window: the game hands that key to the step over a pipe
  (`KZ_KLIC_PIPE`, set by the step only), the step gives it to your RPCS3's `--decrypt` on its input (on Windows,
  `tools/release/console_feed.py` runs RPCS3 in a hidden console, whose text it keeps for the log, and passes the
  key on RPCS3's input), keeps the result
  as `KZ_PSARC` when that is inside `work/`, else as `work/prep/data_ps3.psarc`, saved in `work/paths.env`, once its
  SHA-256 matches, and takes the movies out. Its RPCS3 is the disc route's pinned one, else the one "Use my RPCS3
  install" used, else the one in the RPCS3 folder the game is in, else `rpcs3` on `PATH`, an AppImage or the Flatpak
  (the Flatpak not tried yet). When `work/vfs` still names an archive that is gone, or has no `.edat`, the step places
  the `.edat` there again first. `KZ_DATA_TIMEOUT` (default 300 s) is how long it waits for the key; the game's log is
  `work/prepare-data.log`. On Windows this is checked under Wine with a stand-in RPCS3 only
  (`tools/wine-host-tests.sh`). The first run (`tools/install.sh`) does all this by itself.
- `tools/lift.sh` and `tools/build.sh` run as many jobs as the free memory and the physical cores allow (1.5 GiB
  each, at most 16, the rule `tools/install.sh` uses); the build has about 220 steps, and the lifted PPU code takes
  most of the time and memory. `KZ_JOBS=N` sets the number.
- `KZ_LEAN_DRAIN=0` (read by the lift, default on) lifts the PPU code with a trampoline check after every call, as
  before patch 3049; it is for an A/B of that patch (docs/dev/performance.md, "Lifter code generation").
- These scripts run `tools/kzbuild.py patch`, `lift`, `vfs` and `build`: the steps are Python, so the same code will
  build on Windows (`tools/kzbuild.py env` prints the paths they use).
- `KZ_MARCH` sets the CPU target (default `x86-64-v3`, AVX2; `x86-64-v4` for AVX-512 machines). For
  `x86-64-v2`/`v3`/`v4` the exe checks the CPU before anything else runs (`port/kz1hd/cpu_check.c`, compiled for
  baseline x86-64): on an older CPU it writes `[kz] CPU check: ...` to stderr and to `KZ_LOG`, shows a message box on
  Windows when started directly, and exits with code 75 (`port/kz1hd/kz_exit.h`) instead of crashing on its first
  AVX2 instruction. The first run's check (`tools/check-game-files.py --root`) and the Windows setup's first page
  test the CPU the same way before the build. Another `KZ_MARCH` (`native`, a CPU name, empty) builds no check.
  `KZ_CPU_LEVEL_MAX=<1-4>` (tests only, default unset) makes the check see at most that level.
- **The EBOOT check:** the lift writes the size and SHA-256 of the `EBOOT.elf` it lifts into
  `work/lift/gen/eboot_id.h` (`tools/kzbuild.py`'s `write_eboot_id`; nothing of the file itself). Before it loads the
  EBOOT, the exe compares that file with them (`port/kz1hd/eboot_check.h`, about 20 MB hashed) and logs `[kz] EBOOT
  ok (N ms)`. On a mismatch it logs both hashes' first 16 digits and what to do, opens no window, and exits with code
  76 (`port/kz1hd/kz_exit.h`). The launcher then offers the rebuild, and `tools/play.sh` repeats the line.
  `KZ_EBOOT_CHECK=0` (default on) skips it and says so in the log. A lift made before 0.6.0 has no `eboot_id.h`, so
  the exe skips the check (logged) until the next lift.
- Temporal upscalers: AMD FSR 3.1 is built from `third_party/fidelityfx-fsr3` (`-DKZ_FSR3=OFF` leaves it out), in
  the Linux build and the Windows exe. `KZ_DLSS_SDK=<the NVIDIA DLSS SDK folder>` builds DLSS in and copies its
  runtime library beside the program (`tools/build.sh` and `tools/build-win.sh` alike);
  `tools/release/fetch_toolchain.py --set dlss-sdk --accept-license [--os windows]` fetches that folder into
  `work/toolchain-cache/dlss-sdk` (the option says you accept NVIDIA's licence). See
  [dev/upscalers.md](dev/upscalers.md).
- After changing `port/patches/`, run `tools/ps3recomp-patched.sh` and `tools/lift.sh` again (the lifters are
  patched too), then `tools/build.sh`. The same after an update that adds or removes a function in
  `port/kz1hd/native_ppu/` (the lift is told which functions are native, and emits the others' lifted bodies), as
  the weapon field of view did: run `tools/lift.sh`, then `tools/build.sh`.
- Optional, about 15 minutes: `tools/pgo.sh` plays an instrumented build into Level 1 for ten minutes and rebuilds
  `work/build` with the profile. Measured on ps3recomp v0.19.0 (2026-11-09, a Level 1 combat route as timedemo,
  alternating A/B, 4 runs each): +1.5 to +2.2 % average fps with this play, about +3.8 % with a profile trained on
  other combat routes (`KZ_PGO_ROUTES="<route> ..."`: recorded routes replayed instead, see the script), the 1 % lows
  the same. Run it again after every lift: it ends with a check that the profile matches the lifted code and fails
  when it does not. `KZ_BUILD` names another build directory; it has to be one `tools/build.sh` configured (a copy of
  one cannot be reconfigured). It plays from `work/vfs-test`, which it makes from `work/vfs` (with its own copy of
  every file the game writes, so your saves are safe).

## 5. Play

```sh
tools/play.sh
```

A window opens; `KZ_FULLSCREEN=1` starts borderless. Keyboard and mouse, controllers, the PC options page and the
files it writes (`kz1hd_pc.ini`, `kz1hd_keys.ini`, saves under `gamedata/`) are described in
[FEATURES.md](FEATURES.md). The log goes to `work/play.log`.

**Options > PC > Effects Style** sets the four options below together, to PS3 Style or PS2 Style, and shows Custom when
they differ. Foliage and Reflections follow at once, the other two from the next start. It has no key of its own in
`kz1hd_pc.ini`. With all four in PS2 Style, level 2's Shaft also has the PS2's fog from the next start, full at 48 m and
not 65; the other levels have the same fog in the HD game as in the (European) PS2 game.

**Options > PC > Foliage** defaults to PS3 Style. PS2 Style samples the full-size texture for cut-outs with a strict
alpha test, so distant bushes keep their leaves, at the cost of a little more shimmer in motion. It applies at once
and is saved as `foliage = ps3` or `ps2`.

**Options > PC > Muzzle Flash** defaults to PS3 Style. Choose PS2 Style here or in Pause > PC and it
applies from the next start. The choice is saved in `kz1hd_pc.ini` as `muzzle_flash = ps3` or `ps2`.
PS2 Style changes the flashes of all guns, those of the other characters and the vehicles included: they show the
flames and not the thin streaks. Every weapon's flash pictures keep their 30 Hz time at any frame rate; the game
otherwise shows each for one frame.
Tracers also keep their 30 Hz length above 30 Hz; the game otherwise draws them shorter the higher the rate.
Bullets that hit barbed wire make sparks again, as on other metal; the HD game has only the sound.

The flashes are made from your own HD data as the game opens its archive (about half a second and 80 MB of memory);
nothing is written to disk, and no PS2 disc is needed. It works however the game is started. Only the tested weapons
file (`AllWeapons.Default.core`) is supported: with another one the log says so, and the flashes and the tracers stay
PS3 Style.

**Options > PC > Eye and Lamp Glow** (`eye_lamp_glow = ps3` or `ps2`) works the same way and on its own. PS2 Style lets
the glow of the Helghast's eyes, of lamps and signs and the light beams in the mall fade as they turn away from the
camera, as the PS2 game does. In PS3 Style half of the glow stays.

**Options > PC > Reflections** (`reflections = ps3` or `ps2`) is about the shine of metal, plastic and glass on
weapons, people, vehicles and in the levels. The game has two kinds, both a picture of a reflection, and PS2 Style looks
both up as the PS2 game does. The first follows the view: the HD game has it upside down and mirrored, so the light falls
on the sides of a gun and not on its top. The second follows the way a surface faces, as on shop signs, lamp posts and
wet roads: the HD game takes the same spot of the picture for all of it, so it does not change. It applies at once.

Headless runs for tests: `PS3RECOMP_VK_WINDOW=0 tools/run.sh SECONDS LOG`, with `PAD_SCRIPT="seconds:buttons,..."`
for scripted input (see `tools/run.sh` and `docs/dev/testing.md`).

## Tests without the game

What CI runs on every push and pull request needs no game files and no GPU: `tools/ps3recomp-patched.sh`,
`tools/check-tree.sh`, `tools/lint.sh` (shellcheck and ruff) and `tools/run-host-tests.sh` (the list is
`tools/host-tests.txt`; bash, Python 3, a C compiler and bubblewrap; `-j N` runs N tests at the same time, as CI
does). Write a new test in `tools/tests/` and add it to the list.

## Windows x64 (cross-built on Linux)

```sh
tools/build-win.sh           # work/build-win/KZ1HD.exe, with the DLLs it needs beside it
```

It uses the same lift as the Linux build and the pinned toolchain of `tools/release/toolchain.json`, the one the
Windows installer will bundle: llvm-mingw (clang, lld, libc++; `port/cmake/llvm-mingw.cmake`), SDL2, zlib, glslang
and the Vulkan headers. On the first run `tools/release/fetch_toolchain.py` downloads them into
`work/toolchain-cache` and checks each against its SHA-256, and `tools/release/build_win_deps.py` builds zlib and
glslang with that compiler into `work/win-deps` (about half a minute); later runs reuse both. The exe links its C++
runtime statically, so only `SDL2.dll` and FFmpeg's DLLs go beside it (FFmpeg 9.0.3, the port's own minimal LGPL-2.1-or-later build,
`tools/release/build_ffmpeg.py`, served from this repository's own release, [dev/deps-mirror.md](dev/deps-mirror.md); the movies need them); `vulkan-1.dll` comes with the GPU driver. On the maintainer's machine the
first run took two minutes, and the exe held 144 fps under Wine and Proton (`tools/wine-test.sh`). `KZ_WIN_TOOLCHAIN=system` builds the earlier way,
with the system clang and the distribution's MinGW-w64 packages (`port/cmake/clang-mingw.cmake`). clang's native TLS
avoids the cost of the thread-locals MinGW's GCC emulates.

The exe has AMD FSR 3.1 (from `third_party/fidelityfx-fsr3`, built with the same compiler). With
`KZ_DLSS_SDK=<the NVIDIA DLSS SDK folder>` it also has DLSS, and `nvngx_dlss.dll` goes beside it: NVIDIA ships the
NGX loader (`lib/Windows_x86_64/x64/nvsdk_ngx_s.lib`) for MSVC only, and ps3recomp patch 2052 links it with MinGW.
`tools/release/fetch_toolchain.py --set dlss-sdk --os windows --accept-license` fetches the Windows files into
`work/toolchain-cache/dlss-sdk` (the option says you accept NVIDIA's licence). NVIDIA's files stay on your machine:
no release carries them ([dev/upscalers.md](dev/upscalers.md), "Distribution").

- **Movies on Windows:** the FFmpeg 9.x DLLs (`avcodec-63`, `avformat-63`, `avutil-61`, `swresample-7`,
  `swscale-10`) must be beside the exe; `tools/build-win.sh` copies the pinned ones there (with
  `KZ_WIN_TOOLCHAIN=system`, put an LGPL build's there yourself). Without them, or with `KZ_NO_MOVIES=1`, the
  game logs it and goes on without movies.
- **Under Wine or Proton on Linux:** `KZ_BIN=work/build-win/KZ1HD.exe tools/play.sh` (`KZ_WINE` picks another
  runner). For Proton outside Steam, a one-line script works as `KZ_WINE`:
  `STEAM_COMPAT_DATA_PATH=<prefix> STEAM_COMPAT_CLIENT_INSTALL_PATH=$HOME/.steam/steam exec <proton dir>/proton run "$@"`.
  Killing that script does not stop the game: `WINEPREFIX=<prefix>/pfx <proton dir>/files/bin/wineserver -k`.
- **Checking it runs under Wine or Proton:** `tools/wine-test.sh` (Wine, or `--proton <proton dir>`) runs the exe
  for 60 s inside `tools/sandbox.sh`, with no window, no sound and a prefix of its own in `work/wine/`, and passes
  when the game keeps presenting at least 20 frames a second over the last 20 s (`--seconds`, `--min-fps`,
  `--window` to watch it). The first run makes the prefix.
- **Without the game:** `tools/wine-host-tests.sh` cross-builds the host tests that also build for Windows (with the
  pinned llvm-mingw and SDL2) and runs them under Wine, in a prefix of its own in `work/wine-host/`. CI runs it on
  every push and pull request.
- **The log:** the exe is a GUI program. Started from a shell, it logs to stderr; without one (double click, Steam,
  Proton) it writes `kz1hd.log` beside the exe. `KZ_LOG=<file>` picks another file, `KZ_CONSOLE=1` opens a console.
- **The version:** `KZ1HD --version` prints `Project Vekta <version> (patch set <id>, ps3recomp <commit>)` and exits
  (on Linux too); the same line opens every log. The version is the repository's `VERSION`, the patch set and commit
  are the patched toolkit's `.patchset`, written into the build folder's `kz_version.h` by `port/kz1hd/version.cmake`
  at configure time. On Windows the exe also carries it in its version block (Explorer, Properties, Details) and has
  a manifest (`port/kz1hd/app.manifest`: Windows 10/11, per-monitor DPI awareness v2).
- **On a Windows PC:** copy a folder with the exe and its DLLs
  and `work/vfs` with real files instead of links (`cp -L`: Windows does not follow these links), about 4.2 GB, and
  start the exe from inside `vfs` with the path of `PS3_GAME/USRDIR/EBOOT.elf`, setting the same variables as
  `tools/play.sh`. This is a test setup for an exe
  built here; a player uses the setup program or the zip
  ([Building on Windows or macOS](#building-on-windows-or-macos)).

Notes from the Windows bring-up (what changed, speed under Wine and on Windows):
[docs/dev/windows-build.md](dev/windows-build.md).

## Starting from a launcher

A release folder has one program at its top, so that a launcher that takes a downloaded package (Quiver, for one)
finds it: `Project Vekta.exe` in the Windows folder and `project-vekta` in the Linux one. The other scripts are in
`scripts/` (`tools/release/assemble_payload.py` refuses a folder with a second startable file at the top: on Windows
any `.exe`, `.bat` or `.cmd`; on Linux any `.sh`, file starting with `#!/` or ELF file, except `.txt`, `.dll`, `.so`
and `.json`). Started with no arguments from its folder, either one plays; before the first build it checks the
files and builds first (`tools/release/launch.py --build-if-needed`), asking nothing when RPCS3 and the game are in
their usual places. It needs no `HOME`, `USER` or `XDG_RUNTIME_DIR`.

- `--game DIR`, `--eboot FILE`, `--psarc FILE`, `--rpcs3 [DIR]`, `--disc PATH` (the copied disc or its package, with the official RPCS3 downloaded for it), or `KZ_GAME`, `KZ_EBOOT`, `KZ_PSARC` in the
  environment: where the files are. They are kept in `work/paths.env` once the check passes. A game folder given
  without a decrypted EBOOT (`--game` alone, as a launcher passes it) is taken as the folder RPCS3 installed: your
  RPCS3 makes the decrypted copy from its `EBOOT.BIN` (`--rpcs3` with that folder).
- `--prepare` (also `scripts/prepare.cmd`, `scripts/prepare.sh`): checks the files and builds with no window and
  no question. It prints `progress <0..1> <text>` lines and, on a failure, one `Reason: <text>` line at the end, and
  exits 0 when built. `--timeout SECS` stops it cleanly; the next run resumes.
- Before the game starts it checks that a Vulkan loader can be opened (`KZ_VULKAN_CHECK=0` skips that; default on).
- `--dlss accept` (or `decline`): the answer to NVIDIA's DLSS SDK licence, passed to `firstrun.py`.
- `recomplauncher.json` at the top of both folders tells a launcher such as RecompLauncher the same things: the game
  folder to ask for (and an optional decrypted `EBOOT.elf`), the prepare step with its DLSS tick (the licence is the
  player's to accept), the program to start, the saves, the log folders and the exit codes below. It also lists the
  PC page's settings (`config` and `settings`: `kz1hd_pc.ini`, so the launcher's game page shows and edits the same
  values, greyed out where the PC page greys them) and the size and CRC32 of the US PlayStation Store package and of
  each edition's decrypted EBOOT (`dumps`: a copy that matches gets the launcher's "verified" badge). It is written by
  `tools/release/recomplauncher.py` from `installer/recomplauncher.json`, with `prepare.version` set to `VERSION` and
  the exit codes taken from `kz_exit.h`. The tests check it against `tools/release/recomplauncher.schema.json`, the
  part of the format this project uses, written here.

The exit codes, one table for the exe and the launcher (`port/kz1hd/kz_exit.h`; `launch.py` reads it):

| Code | Name | What to do |
|---|---|---|
| 1 | `FAILED` | Something else went wrong: the end of work/play.log or the newest work/logs/firstrun-*.log says what. |
| 2 | `USAGE` | Wrong arguments: run with --help to see them. |
| 70 | `NOT_PREPARED` | The game is not built yet: start Project Vekta, or run its prepare step (--prepare), to check your files and build it. |
| 71 | `WRONG_EDITION` | These files are another edition or version of the game: the port needs NPUA80856, NPEA00418 or BCES01743 version 01.00 (docs/GETTING-FILES.md). |
| 72 | `FILE_MISSING` | Your copy of the game could not be used, or a file is missing: answer "Where is your game?" again with your copy (a folder, a .pkg or an .iso). |
| 73 | `NO_RPCS3` | No RPCS3 with the game was found: answer "Where is your game?" with your copy (a folder, a .pkg or an .iso). |
| 74 | `BUILD_FAILED` | The build stopped: the reason is at the end of the newest work/logs/firstrun-*.log. After a fix, start Project Vekta again: it goes on where it stopped. |
| 75 | `CPU` | This CPU is too old: the build needs x86-64-v3 (AVX2, FMA, BMI2: Intel Haswell or AMD Excavator, 2013 and later). |
| 76 | `EBOOT` | This build was made from another EBOOT.elf than the game folder's: run Verify and rebuild (Windows) or ./project-vekta --prepare (Linux). |
| 77 | `NO_VULKAN` | No Vulkan driver was found: install or update your graphics card's driver. |
| 78 | `GPU_LOST` | The graphics driver stopped responding (the GPU was lost): update the graphics driver, and attach the support package to a bug report. |
| 79 | `NO_DATA_KEY` | The game's data archive could not be prepared: the end of work/prepare-data.log and the newest work/logs/firstrun-*.log say why; check that the game is NPUA80856 version 01.00, then prepare again (it resumes). |
| 130 | `STOPPED` | Stopped by the player or the time limit: start again, and the build resumes where it stopped. |

Any other code is the game's own (a crash shows as Windows' or the shell's code for it).

## Building on Windows or macOS

Windows: a release folder, made on Linux, builds the port on the player's PC with nothing else installed (no Git,
no MSYS, no Python), and a setup program carries it. Since 0.2.0, `.github/workflows/release.yml` builds
both from the tag and publishes them beside the source archive: the setup program, and the folder as a zip.

```sh
tools/release/fetch_toolchain.py --host windows    # the Windows entries of tools/release/toolchain.json
tools/release/build_launcher.py                    # work/release/launcher/Project Vekta.exe
tools/release/assemble_payload.py --out work/release/payload --launcher "work/release/launcher/Project Vekta.exe" \
    [--zip work/release/project-vekta-<version>-windows.zip]
tools/release/build_setup.py --payload work/release/payload   # work/release/project-vekta-<version>-setup.exe
```

`build_setup.py` compiles `installer/vekta.iss` with the pinned Inno Setup (installed on the first run, checked by
SHA-256; under Wine on Linux). The setup program installs per user into `%LOCALAPPDATA%\Programs\ProjectVekta`. It
asks where your files are, on pages of its own: the installed game folder (NPUA80856 or NPEA00418), the decrypted
`EBOOT.elf`, and the decrypted `data_ps3.psarc` (the game folder's `.edat` is not taken: the port opens no encrypted
file since 0.9.0). It checks their kind and size before copying
anything and keeps them in `work\paths.env`. Then it builds the port in the wizard, with a progress bar and a Stop
button; the build's first step checks the files' SHA-256, and when it stops the wizard says why and opens its log. The
launcher (`Project Vekta.exe`) builds on its first start when that did not happen, then starts the game. A silent
install takes the files as switches: `/GAME=<dir> /EBOOT=<file> /PSARC=<file>`.

A page after those offers NVIDIA DLSS, with a box that is unticked by default: "Download NVIDIA DLSS (NVIDIA RTX
GPUs). I accept the NVIDIA DLSS SDK license", and the licence's link
(<https://github.com/NVIDIA/DLSS/blob/v310.9.16/LICENSE.txt>). Ticked, the build downloads the SDK's files from
NVIDIA's repository, checks them against their pins, builds DLSS in and puts `nvngx_dlss.dll` beside `KZ1HD.exe`;
unticked, nothing of NVIDIA's is downloaded and the build has AMD FSR 3.1 only. The answer goes to `firstrun.py
--dlss accept|decline` and `work\dlss-choice`, and an upgrade offers it again as it was. To change it, run the setup
again (or `scripts\run.cmd --dlss accept` / `--dlss decline` in the folder); a silent install takes `/DLSS=accept`.

Saves and settings (`kz1hd_pc.ini`, `kz1hd_keys.ini`, `gamedata/`) go to `%APPDATA%\Project Vekta`: the launcher runs
the game from there. With the setup's "Portable" task (`/MERGETASKS=portable`) they stay in the install folder's
`work\vfs`, as in the zip or a Git clone. `vekta-install.ini` in the install folder records the choice. Saves an
earlier version left in `work\vfs` are moved to `%APPDATA%` on the next start, never over a file already there.

The Start menu has, beside the game: "Verify and rebuild" (`launch.py --repair`: the install's files against
`manifest.json`, then the check of your game files and a rebuild of what changed), "Open saves folder"
(`--open-data`) and "Make a support package" (`--support-package`: one zip on the Desktop with the logs and settings,
your user folder written as `~`, no saves and no game files; `tools/release/support.py`).

The setup refuses an install folder the build cannot use: one with `[`, `]` or `;` in its path (CMake), one inside
OneDrive, or a drive's root, Windows, Program Files, Documents, the Desktop, the profile or Downloads; a silent
install with such a `/DIR=` ends with exit code 7 before writing anything. Installing over an earlier version
replaces the payload's own folders whole (the sources, the tools, the patched ps3recomp and the toolchain), so a file
the new version dropped does not linger; the build, the game folder, the logs and your choices stay, and only what
changed is rebuilt. The uninstaller asks whether to delete the saves and settings too (default No; a silent
uninstall keeps them).

The setup is dark, with its own side and header images at four DPI scales and its own setup and uninstall icons,
all in `installer/art/` and made by `tools/release/installer_art.py` in the site's palette, the same script that draws
the banner, the social preview and the README dividers in `assets/` (`--fetch-fonts` once for Rajdhani, then run it; `--check`, which the host tests run, says when an image
no longer matches the script).

The folder keeps this repository's layout: the port's sources, the patched ps3recomp in `work/ps3recomp-patched` (so
the player needs no Git) and the toolchain in `work/toolchain-cache` (llvm-mingw, CMake, Ninja, the embeddable
Python, SDL2, zlib, glslang, the Vulkan headers and FFmpeg). On Windows, `Project Vekta.exe` (the one program at the folder's top) builds on the first start and then plays
(`tools/release/launch.py --build-if-needed`): from the player's RPCS3 in its usual places without a question, or with
the first run's questions in `scripts\run.cmd`, which asks where your files are, checks them, asks once about NVIDIA
DLSS as `tools/install.sh` does, and builds `work/build-win/KZ1HD.exe` there (`tools/release/firstrun.py`; glslang and
zlib are compiled on the first run). `scripts\play.cmd` plays in a console. The launcher contract, `--prepare` and the
exit codes: "Starting from a launcher" below. Without the right to make symbolic links,
the game folder gets copies of the EBOOT and the archive. The payload's scrub refuses game files, home paths and
secrets; `manifest.json` lists every file with its SHA-256. macOS is not supported.

Linux, without a developer setup: from the release after 0.2.0 a Linux folder ships beside them, the same layout with
its own toolchain, so the player needs only Python 3.10 or newer (ps3recomp's tools), glibc 2.31 or newer (with that
Python: Ubuntu 22.04, Debian 12, Fedora 35, SteamOS 3 and later), SDL2 and a Vulkan driver, no compiler and no
packages to install. Its compiler is [Zig](https://ziglang.org) 0.17.0 (`zig cc`, pinned in
`tools/release/toolchain.json` from its PyPI wheel) aimed at `x86_64-linux-gnu.2.31` (`port/cmake/zig-linux.cmake`,
the wrappers in `tools/release/zig/`), so what it builds runs on any distribution with that glibc or newer; CMake,
Ninja, SDL2 (built to link against, the system's `libSDL2-2.0.so.0` is used at run time), zlib, glslang, the Vulkan
headers and FFmpeg 9's shared libraries (the port's own minimal build; placed in `work/build/lib`, as hard links where the file system makes them;
`tools/play.sh` puts that folder on the library path) come with it.

```sh
tools/release/fetch_toolchain.py --host native                          # Zig, CMake, Ninja, SDL2, FFmpeg
tools/release/fetch_toolchain.py --only zlib,glslang,vulkan-headers     # the sources it also builds
tools/release/assemble_payload.py --platform linux --out work/release/linux \
    [--tar work/release/project-vekta-<version>-linux.tar.xz]
```

There, `./project-vekta` (the one program at the folder's top) builds on the first start, from the player's RPCS3
without a question, and then plays; `scripts/run.sh` asks where your files are and builds (`KZ_LINUX_TOOLCHAIN=pinned`;
`tools/release/build_linux_deps.py` compiles SDL2, zlib and glslang on the first run), and `scripts/play.sh` plays. In a source
checkout `KZ_LINUX_TOOLCHAIN=pinned tools/install.sh` takes the same route. The release workflow unpacks the folder
in a Debian 11 container with no compiler, builds its libraries and ps3recomp's boot smoke test with it and runs
them (`tools/release/check_linux_folder.sh`). A launcher packaged as a Flatpak or AppImage around this folder is a
later step.

# Troubleshooting

By what you see. Each row has the exit code the game or its launcher ends with, what to do, and what to attach to a
bug report. The codes and their one-line texts are `port/kz1hd/kz_exit.h` (the same table is in
[BUILDING.md](BUILDING.md), "Starting from a launcher", and in each release folder's `recomplauncher.json`).

| What you see | Exit code | What to do | What to attach |
|---|---|---|---|
| The launcher says the game is not built yet | 70 | Start Project Vekta again and let it check your files and build (5 to 30 minutes), or run its prepare step (`scripts/prepare.cmd`, `scripts/prepare.sh`). | Nothing yet; if the build then fails, see below. |
| "These files are another edition or version of the game" | 71 | The port works with NPUA80856 (disc or PlayStation Store), NPEA00418 (European PlayStation Store) and a copy of the European disc (BCES-01743), each at version 01.00. A copy whose `EBOOT.BIN` was signed again for an older system software is taken when nothing else in it differs. [GETTING-FILES.md](GETTING-FILES.md) has the sizes and SHA-256 of each file. | The `DIFFERENT` line of the newest `work/logs/firstrun-*.log`. |
| "Your copy of the game could not be used, or a file is missing" | 72 | Answer "Where is your game?" again with your copy: start Project Vekta, or run `scripts\run.cmd` (`scripts/run.sh`). "I don't know what to pick" (`?` in the console) says what to pick for each kind of copy. | The `MISSING` or `WRONG` lines of the newest `work/logs/firstrun-*.log`. |
| "No RPCS3 with the game was found" | 73 | Answer "Where is your game?" with your copy (a folder, a .pkg or an .iso): start Project Vekta, or run `scripts\run.cmd` (`scripts/run.sh`). The game installed in your RPCS3 is found by itself; RPCS3 in another place: "Advanced" (`a` in the console) and its folder (where `rpcs3.exe` is, its config folder on Linux). | Where your RPCS3 is (no files from it). |
| The build stops partway (the bar stops, or the setup shows an error) | 74 | Read the end of the newest `work/logs/firstrun-*.log`: it names the step and the error. Fix what it says (free disk space, a folder path without `[ ] ;`, outside OneDrive, a PC clock that is right), then start again: the build resumes where it stopped. | That log, or the support package (Start menu: "Make a support package"). |
| "This CPU is too old" (or, before 0.6.0, a crash right at the start) | 75 | The build needs x86-64-v3 (AVX2, FMA, BMI2): Intel Haswell or AMD Excavator and later. There is no build for older CPUs in the release; a source build with `KZ_MARCH=""` is untested ([BUILDING.md](BUILDING.md)). | Your CPU's name. |
| "This build was made from another EBOOT.elf" | 76 | The game folder's `EBOOT.elf` is not the one the build was made from (another copy, or a file replaced after the build). Run "Verify and rebuild" (Windows Start menu) or `./project-vekta --prepare` (Linux). | The two `[kz] EBOOT check:` lines of `work/play.log`. |
| "No Vulkan driver was found" | 77 | Install or update your graphics card's driver (on Linux, the distribution's Vulkan driver, such as Mesa's for AMD and Intel). | Your graphics card and driver version. |
| The game closes while playing, and `work/play.log` has a line `[RSX vulkan] device lost in ...` | 78 | The graphics driver stopped responding (on Windows it is reset after 2 s). Update the graphics driver, then play again; if it happens again, report it. On AMD Radeon RX 5000 and 6000 cards under Windows this is being looked at (#129, [KNOWN_ISSUES.md](KNOWN_ISSUES.md)). | The support package (Start menu: "Make a support package"), or `work/play.log`: its `[RSX vulkan] gpu:`, `driver:` and `render:` lines say which GPU, which driver and what it was drawing. |
| The first run stops at "Preparing the game's data" (a disc package's game) | 79 | The port starts the game once, without a window, so that the game passes the key of its data archive to your RPCS3, which decrypts the archive. Read the end of `work/prepare-data.log` and of the newest `work/logs/firstrun-*.log`: they say whether the game stopped early, did not pass the key in time (`KZ_DATA_TIMEOUT`), or RPCS3 did not make the file. Check that the game is NPUA80856 version 01.00, then start again: the build resumes at that step. | Both logs (they hold no key). |
| Getting your game ready fails (your RPCS3 or the official one), and the build log shows RPCS3 ending with -1073741515 (0xC0000135, a DLL not found) | (none) | RPCS3 needs Microsoft's Visual C++ 2015-2022 runtime (x64), which a fresh Windows lacks: install it from [Microsoft's page](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist), check that RPCS3 starts, then run the setup or Project Vekta again. It also needs `vulkan-1.dll`, which your graphics card's driver installs; Windows 10 without one (no driver, or a virtual machine) lacks it, so install or update the driver first. | The newest `work/logs/firstrun-*.log`. |
| Windows 10 cannot open RPCS3's `.7z` download (Explorer or `tar` says "LZMA codec is unsupported") | (none) | Windows 10's own archive tools do not read that format (Windows 11's do): unpack it with [7-Zip](https://www.7-zip.org/), then point Project Vekta at the folder. | Nothing. |
| The PC switches off or restarts while the build compiles | (none) | The build uses one job per physical core for a few minutes (fewer when free memory is short: about 1.5 GB per job, 4 GB left to the system), at a lower priority, like any heavy load: a PC that switches off then is too hot or short of power (cooling, dust, power supply). Check that first. To build with fewer cores, set `KZ_JOBS` (for example `KZ_JOBS=4`) before starting the launcher or the setup step, or pass `--jobs 4` to `scripts/run.sh`, `scripts/prepare.sh` or `project-vekta --prepare` (`scripts\run.cmd`, `scripts\prepare.cmd` on Windows). The build resumes where it stopped. | The newest `work/logs/firstrun-*.log` and your CPU and power supply. |
| Nothing seems to happen when you start Project Vekta on Linux or a Steam Deck | (none) | Without a terminal it asks and shows its messages in a window made by `zenity` or `kdialog` (SteamOS and most desktops have one); with neither it opens a terminal, or sends a desktop notification. Run `scripts/run.sh` from a terminal to answer in it instead. | The newest `work/logs/firstrun-*.log`, if there is one. |
| The build or the setup step stopped after you cancelled it, or after a launcher's time limit | 130 | Start it again: it resumes where it stopped. | Nothing. |
| Wrong arguments | 2 | Run with `--help`: the options are listed in [BUILDING.md](BUILDING.md), "Starting from a launcher". | The command you ran. |
| Anything else (another exit code, a crash such as 0xC0000005, a hang, a black window) | 1 | When the game closes unexpectedly, the launcher says what the exit code means (an access violation, a stack overflow, a lost GPU, a signal on Linux), shows the crash signature when the game wrote one, and offers to make the support package; the last line of `work/play.log` says the same (`[launcher] session ended: ...`). Check [KNOWN_ISSUES.md](KNOWN_ISSUES.md) for the signature or the symptom. | The support package (answer yes when the launcher offers it, or make it later: see below). |

## Before the install: the PC exam

`tools/release/precheck.py` (since 0.9.0) examines the PC in a few seconds, before anything is downloaded, and says
for each problem what to do. `fail`: the install cannot work until it is fixed; `warn`: it can go on. It runs by
itself before every install, whichever way you install: its warnings are on the screen before Install, and it runs
again when the install starts (also from a launcher's prepare step, a silent setup and `--copy`), where a `fail`
stops the install with its fix (`RESULT ok=0 step=precheck` in the newest `work/logs/firstrun-*.log`, which also
lists the warnings).

| Item | What it looks at | What to do when it is not ok |
|---|---|---|
| `path` | The port's folder and its `work` folder: `[ ] ;` in the path, inside OneDrive, a PC clock behind the port's files (fail); a removable or network drive (warn). A space or an accent in the path is fine. | Move or unpack the port to a folder on a fixed drive, outside OneDrive, whose path has none of `[ ] ;`; set the PC's date and time right. |
| `space` | Free space on the drive of the `work` folder against what the install writes there (the build, and for your copy the RPCS3 download, the extraction and the decrypted files). | Free the space it names on that drive, or choose a folder on another drive. |
| `memory` | Available memory per compile job (about 1.5 GB each, 4 GB left to the system). | Close other programs (browsers, games, launchers). With one job only the build is slower, not broken. |
| `cpu` | The x86-64-v3 level the release is built for (AVX2, FMA, BMI2). | None: an older processor cannot run this release (exit code 75 above). |
| `vulkan` | A Vulkan loader (`vulkan-1.dll`, `libvulkan.so.1`). The build does not need it, the game does. | Install or update the graphics card's driver before playing. |
| `vcruntime` (Windows) | Microsoft's Visual C++ 2015-2022 runtime (x64), which RPCS3 needs (else it stops with 0xC0000135). It cannot ship with the port. | Install it from [Microsoft's page](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist). |
| `unpack` (Windows) | How RPCS3's `.7z` download will be unpacked: Windows 11's own `tar`, an installed 7-Zip, or 7-Zip's `7zr.exe`, downloaded with it. Always ok. | Nothing. |
| `github` | Only when the install needs a download, after you press Install and before the download starts (never on the screen before it): GitHub answers within 5 seconds ([PRIVACY.md](PRIVACY.md)). | Check the connection, and that no firewall or antivirus blocks Python, then start again. |
| `python`, `sdl2` (Linux) | Python 3.10 or newer; the system's SDL2 (`libSDL2-2.0.so.0`), which the game opens. | Install them from your distribution's packages (`python3`; `libsdl2-2.0-0` on Debian and Ubuntu, `SDL2` on Fedora, `sdl2` on Arch). |

Run it by hand from the port's folder: `python3 tools/release/precheck.py` (Windows release folder:
`work\toolchain-cache\python\python.exe tools\release\precheck.py`). Each item prints `item=`, `detail=` and,
when not ok, `fix=`; the last line is `result=ok`, `warn` or `fail`.

## Where the logs are

- `work/play.log`: the last game session (on Windows the game writes it itself; started from Explorer without the
  launcher, `kz1hd.log` beside `KZ1HD.exe`). After the session the launcher writes your home folder as `~` in it,
  folds a run of one repeated line into that line with `[repeated N times]`, and adds the line
  `[launcher] session ended: exit <code> (<meaning>) after <N> s, <kind>` (kinds: clean, quit, crash, hang-killed,
  gpu-lost, killed, failed).
- `work/logs/play-YYYYmmdd-HHMMSS.log`: the earlier sessions, named by when they started: the five newest, and the
  three newest that ended in a crash, a hang or a lost GPU.
- `work/logs/sessions.jsonl`: one line per session: start and end, seconds, exit code, kind, version and the crash
  or hang reports it left. A session with a start and no end did not finish (the PC lost power, or the game or the
  launcher was stopped from outside): the next start says so once.
- `work/crash/`: the crash and hang reports the game writes (`crash-*.txt`, `hang-*.txt`; the launcher tells the game
  this folder with `KZ_CRASH_DIR`). RecompLauncher's "Crash reports" button opens it.
- `work/logs/firstrun-*.log`: the check and the build, the five newest kept, with your home folder written as `~`.
- `work/install-record.jsonl` (since 0.9.0): one line where each install step starts and ends: the entry door (the
  setup, the zip, a launcher), the copy kind, the edition, the step, its time and the exit codes, with no paths and
  no names. It says at which step an install stopped, also one you closed halfway
  (`python3 tools/release/install_record.py` shows the last one). It stays on your PC; the support package carries
  it.
- The setup program's own log (Windows): `Setup Log YYYY-MM-DD #NNN.txt` in your Temp folder (Win+R, `%TEMP%`),
  one per run of the setup: the pages' choices and checks, including what the "Your game" page found.
- `work/crash/`: when the game crashes or stops showing new frames, `crash-*.txt` or `hang-*.txt` with where it
  happened (the same `[kz-crash]` or `[kz-hang]` lines are in `play.log`). Attach them with the log.
- **The support package**: one zip for a bug report, on the Desktop. The launcher offers it when the game closes
  unexpectedly; to make it at any time: the Windows Start menu's "Make a support package", `scripts\support.cmd`
  in the Windows zip, `scripts/support.sh` or `./project-vekta --support-package` in the Linux folder
  (`tools/release/launch.py --support-package` from source). It holds `play.log`, the three newest earlier logs,
  `sessions.jsonl`, `install-record.jsonl`, the ten newest crash and hang reports and a copy of each with the names of the game's functions
  (read from your own build's symbol table), the two newest build logs, your settings and key map, the error reports
  of the last 24 hours that Windows logged for `KZ1HD.exe` and its display driver events (on Linux, the kernel log's
  GPU lines, when your user may read it), `report.txt` if you typed a few words when asked, and `facts.txt` (the
  version, the system, the GPU and driver, how the last session ended, which of these it holds). Your home folder
  is written as `~` and the PC's name is taken out; it holds no saves and no game files, and nothing is sent: you
  attach it. After making it, the launcher offers to open the bug report form on GitHub with the version, the
  system and the crash signature filled in.

## Reporting a problem

Open an issue with the bug template (the launcher can open it filled in) and attach the support package, or what the
row above says. Never attach game files, saves, keys or firmware: the logs never hold them. Known problems with workarounds: [KNOWN_ISSUES.md](KNOWN_ISSUES.md).

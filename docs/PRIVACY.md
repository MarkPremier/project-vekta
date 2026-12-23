# What goes online and where your data goes

The short version is in the [README](../README.md#what-goes-online-and-where-your-data-goes).

## What goes online

Nothing, unless you choose it. The port, the setup program and the build make no network connection of their own.
The downloads are the ones you start: the release you download, or this repository with its ps3recomp submodule,
your system's packages and the build tools' Python packages. Four more happen only when you choose them, or press
Install after being told:

- **NVIDIA DLSS**: only if you accept NVIDIA's DLSS SDK licence when `tools/install.sh` or `scripts\run.cmd` asks,
  tick the Windows setup's DLSS box (unticked by default), or pass `--dlss accept`. The build then downloads the DLSS
  SDK's files from NVIDIA's repository on GitHub (`raw.githubusercontent.com/NVIDIA/DLSS`, pinned to v310.9.16 and
  checked by SHA-256) into `work/toolchain-cache/dlss-sdk/`. The question first downloads the licence's text from
  there, for you to read. Declined, nothing is downloaded and the build has no DLSS.
- **The official RPCS3, when your copy needs it**: when the copy you point at is not in an RPCS3 of yours (a disc
  copy, a `.pkg`, an `.iso`, a game folder copied from a PS3), the screen before Install says so, with its size (37 MB
  on Windows, 83 MB on Linux), and after Install the build downloads RPCS3 0.0.43-20640 from RPCS3's own
  GitHub releases (`github.com/RPCS3/rpcs3-binaries-linux` or `-win`, checked by SHA-256) into
  `work/toolchain-cache/rpcs3/`, to install the package and decrypt the game's files there. On Windows, when neither
  Windows nor an installed 7-Zip unpacks that download (Windows 10 without 7-Zip), 7-Zip's own `7zr.exe` 26.00 is
  downloaded too, from 7-Zip's GitHub releases (`github.com/ip7z/7zip`, checked by SHA-256), into
  `work/toolchain-cache/7zr/`. Nothing is downloaded from Sony.
- **Is GitHub reachable, before a download** (since 0.9.0): when an install needs a download (the official RPCS3,
  the DLSS SDK), after you press Install and before that download starts, the PC exam
  (`tools/release/precheck.py --online`) sends one `HEAD` request to `https://github.com/` and waits at most
  5 seconds, so that a blocked connection is said at once instead of halfway. The request carries no identifier and
  nothing is downloaded. The screen before Install makes no connection, and without a download to make the exam makes
  none either.
- **New-version check** (off by default): turned on with `KZ_VERSION_CHECK=1`, or with
  `tools/release/version_check.py --enable` in an install made by the setup program. The launcher then asks GitHub's
  public API for this project's latest release (`api.github.com/repos/gustavomorinaga/project-vekta/releases`) at
  most once a day, before the game starts, and names a newer one. The request carries no identifier; nothing is
  downloaded or installed. `tools/release/version_check.py --disable` or `KZ_VERSION_CHECK=0` turns it off.

**Bug reports go online only by your hand.** The support package (below) is a zip on your Desktop: the launcher
never uploads it. After making one, the launcher asks whether to open the bug report form on GitHub; only on a yes
it opens your web browser at `github.com/gustavomorinaga/project-vekta/issues/new`, with the port's version, your
system (operating system, GPU and driver), how you installed it and the crash signature written into the address.
GitHub sees that visit like any other; nothing is sent until you attach the zip and submit the form yourself.

A game launcher that installs the port (RecompLauncher, Quiver Launcher) makes its own connections under its own
rules; the port adds none to them.

**RecompLauncher's achievements**: when RecompLauncher starts the game, it names a local channel in `RL_SESSION` (a
Unix socket on Linux, a named pipe on Windows). The port then writes to it, on your PC only, the trophy set's ids,
names and descriptions, which trophies you already have, each new unlock, when a save is loaded, the port's version,
and "debug" when a debug option or scripted input is on. Nothing else, and nothing about you or your PC. The game
itself connects to no server; RecompLauncher handles your achievements under its own rules. Started any other way,
no channel is opened. `KZ_RL_ACH=0` turns it off.

**Project website** (`site/`): loads nothing from other servers. Its font, images and script are served with the
page from GitHub Pages, which, like any web host, receives your visit; the site itself sets no cookies, stores
nothing in your browser and keeps no statistics.

## Where your data goes

Everything stays in the folder the game runs from, `work/vfs/` (made by `tools/setup-vfs.sh`):

| What | Where |
|---|---|
| PC settings | `kz1hd_pc.ini` |
| Key map | `kz1hd_keys.ini` |
| Saves | `gamedata/dev_hdd0/home/00000001/savedata/` |
| Local trophy log | `gamedata/trophies/` |
| Log of the last run | `work/play.log` |
| Earlier game logs (five, and three that ended in a crash) | `work/logs/play-*.log` |
| How each session ended | `work/logs/sessions.jsonl` |
| How each install went: the entry door, the copy kind, the edition, each step's time and the exit codes; no paths and no names (since 0.9.0) | `work/install-record.jsonl` |
| Crash and hang reports (where in the program it stopped, no game data) | `work/crash/` |
| Compiled shaders and pipelines (made by your graphics driver from the game's shaders; safe to delete) | Windows: `work\vk-cache`; Linux: `~/.cache/ps3recomp-vk` |

The launcher writes your home folder as `~` in `work/play.log` after each session.

**The support package** (Start menu: "Make a support package", `scripts/support.cmd`, `scripts/support.sh`, or yes
when the launcher offers it after the game closed unexpectedly) collects into one zip on your Desktop: the logs and
crash reports above, the build logs, your settings and key map, and two things from outside the install folder,
read for it only: on Windows, the error reports Windows logged for `KZ1HD.exe` in the last 24 hours (Application log
events 1000, 1001 and 1002) and the display driver's events (System log event 4101 and the AMD, NVIDIA and Intel
driver sources), read with Windows' own `wevtutil`; on Linux, the GPU lines of the kernel log of the last 24 hours
(`journalctl -k`), when your user may read it. Your home folder becomes `~`, the PC's name and the event log's
Computer and User lines are taken out, and it never holds saves, game files or `work/paths.env` (where your game
files are). [TROUBLESHOOTING.md](TROUBLESHOOTING.md#where-the-logs-are) lists its contents.

Nothing is written outside the install's `work/` folder (but the support package on your Desktop, the shader
cache on Linux and, when you accept it, the applications-menu entry there), and nothing is written into your game
files or your RPCS3 folders. The Windows setup program is the one exception: unless you pick its "Portable" option,
the settings and saves go to `%APPDATA%\Project Vekta` instead (`scripts\play.cmd --move-data portable` or `--move-data appdata` moves them later, [INSTALL.md](INSTALL.md)).

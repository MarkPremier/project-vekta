# Installing Project Vekta

This page is for players. It describes version <!-- version -->0.8.2<!-- /version -->: the Windows setup program, the Windows zip,
and the Linux folder. Building from a Git clone is in [BUILDING.md](BUILDING.md).

Every download builds the port on your own PC, from your own game. Nothing of the game is in them, and nothing of the
game is downloaded. You answer one question, check what was found, and press Install. The first build takes 5 to 30
minutes: about five on a fast PC with an SSD, nearer half an hour with four cores and a hard disk.

> **About your game's licence.** The PlayStation software licence of your copy may not allow copying, changing or
> reverse engineering the game, and what the law allows differs from country to country. Building this port from
> your copy may go against that licence. Use the port only with a copy you own, and decide for yourself; see
> [LEGAL.md](LEGAL.md).

## One question: where is your game?

Every way in asks the same thing: **Where is your game?** You answer by pointing at a folder, a `.pkg` file or an
`.iso` file. The port works out what kind of copy it is. Before it asks, it looks where it already knows to look:
your RPCS3's usual places, RPCS3's game list, and the top of each drive (for a PS3 disc). It never searches your
Downloads, your Desktop or a whole disk. When it finds one copy, that copy is already filled in.

**I don't know what to pick.** This list is also behind the "I don't know what to pick" button (`?` in a console):

| Your copy | What to pick |
|---|---|
| Killzone HD installed in RPCS3 | It is found by itself. If it was not, pick your RPCS3 folder (where `rpcs3.exe` is). |
| The Killzone Trilogy disc, copied to this PC | The disc's folder (it has `PS3_EXTRA` in it), or the file `DATA000.PKG`. |
| The European Killzone HD disc (BCES-01743) | The disc's folder (it has `PS3_GAME` in it). |
| A disc image | The `.iso` file. |
| A PlayStation Store download | The `.pkg` file. If its `.rap` licence file is not in the same folder, you are asked for it. |
| A game folder copied from a PS3 | That folder (it has `PARAM.SFO` and `USRDIR` in it). |

Not sure? Pick the top folder of your copy. You see what was found before anything happens. A copy the port cannot
use (another game, an encrypted disc image, another version) gets one sentence that says what it is and what to pick
instead. [GETTING-FILES.md](GETTING-FILES.md) lists the tested editions, sizes and SHA-256 sums.

**Advanced.** Two things most players never need: an RPCS3 kept in another place (pick its folder, and the search
runs there), and decrypted files you already have (the installed game folder, `EBOOT.elf` and `data_ps3.psarc`).

**Then one screen before anything happens.** It shows:

- the edition it found, for example "Killzone HD, USA edition (NPUA80856), from an installed game folder";
- what it downloads. Only the official RPCS3 (one fixed build from RPCS3's own GitHub releases, 37 MB on
  Windows, 83 MB on Linux, checked by SHA-256), and only when your copy is not in an RPCS3 of yours. It goes into the
  port's own `work\toolchain-cache\rpcs3`, nowhere else. On Windows 10 without 7-Zip, 7-Zip's own `7zr.exe` (0.6 MB)
  comes with it to unpack it;
- the space it needs and the space free;
- about how long it takes on your PC, from its cores and free memory: about 4 to 8 minutes on a fast PC, 8 to 20 on
  a Steam Deck, 20 to 30 with four cores, 8 GB and a hard disk. These come from real installs;
- warnings about your PC, each with its fix (for example: no Vulkan driver, the folder is in OneDrive).

Press **Install**. One progress bar shows the rest: your game is made ready (your RPCS3, or the official one, decrypts
a copy of the game's files into the port's `work\prep` folder), then the game's code is translated and compiled.
You can stop it; the next start goes on from there.

On a fresh Windows, RPCS3 itself needs Microsoft's Visual C++ 2015-2022 runtime (x64) and your graphics card's
driver (for `vulkan-1.dll`); see [TROUBLESHOOTING.md](TROUBLESHOOTING.md). The Killzone Trilogy disc's data archive
needs the key the game passes when it starts: the install makes it in its last step, starting the game once without
a window ([GETTING-FILES.md](GETTING-FILES.md)). Which copies were tried with real files:
[KNOWN_ISSUES.md](KNOWN_ISSUES.md). An install up to 0.8.2 kept its decrypted archive in `work\edat-cache`; the
first run checks it and moves it to `work\prep`.

**Any copy, one option.** `Project Vekta.exe --copy PATH`, `./project-vekta --copy PATH` and
`tools/release/firstrun.py --copy PATH [--rap FILE]` take whatever you point at: the installed game folder, a copied
disc's folder or its package, a PlayStation Store `.pkg` with its `.rap`, or a decrypted disc image (`.iso`, read
without mounting it). The port says what it found, then prepares it by the right way (your RPCS3, or the official
RPCS3 downloaded as above); a copy on a removable drive or a mounted image is copied into `work\prep` first. RecompLauncher's game
box sends a Store package (with its `.rap` beside it) or an image this way too. The list of what is accepted:
[GETTING-FILES.md](GETTING-FILES.md#which-copy-to-point-at).

This project gives no instructions for decrypting anything. The setup and the scripts only read your files; your
own RPCS3, or the official one, decrypts copies of them into the port's `work` folder. The port itself opens no
encrypted file: for the Killzone Trilogy disc's data archive, the install hands RPCS3 the key your game passes when it
starts ([GETTING-FILES.md](GETTING-FILES.md)). Nothing is written into the game's or RPCS3's folders.

Your PC: Windows x64 or Linux x64, a CPU with AVX2, and a Vulkan graphics card and driver
([requirements.md](requirements.md)). Beside the 4 GB of game files, keep free from about 6 GB (a game installed
in your RPCS3) to about 10 GB (the Killzone Trilogy disc's package, which is installed first) in the port's folder,
and more when your copy is on a disc or a removable drive and is copied in first: the build takes about 3 GB and the
decrypted copy of the game's archive another 3 GB. The install shows the exact figure for your copy before it writes
anything ([requirements.md](requirements.md) has the sums).

Download from the [releases page](https://github.com/gustavomorinaga/project-vekta/releases). `SHA256SUMS` lists
each file's SHA-256 (up to 0.7.0 each file also had a `.sha256` beside it). From 0.7.0 on, each file also has a
signed statement of where it was built (a build provenance attestation, kept by GitHub): with [GitHub's CLI](https://cli.github.com),
`gh attestation verify project-vekta-X.Y.Z-setup.exe --repo gustavomorinaga/project-vekta` says whether this
repository's release workflow built that very file.

## Windows: the setup program

The file is `project-vekta-X.Y.Z-setup.exe`. It installs for your user only and needs no
administrator rights.

1. **Start the setup.** It installs into `%LOCALAPPDATA%\Programs\ProjectVekta` unless you pick another folder. It
   refuses a folder the build cannot use: one inside OneDrive, a drive's root, Windows, Program Files, Documents, the
   Desktop, Downloads or your profile folder, or a path with `[`, `]` or `;` in it.
2. **Pick the tasks.**
   - "Create a desktop shortcut".
   - "Build now, in this wizard": on by default. Untick it to build on the first start instead: the setup then
     does not ask where your game is, the first start does.
   - "Portable": off by default. Ticked, saves and settings stay in the install folder; left off, they go to
     `%APPDATA%\Project Vekta`, which every install on this PC that is not portable shares: tick it to try a second
     install without touching the saves of the first. To change it later, run
     `scripts\play.cmd --move-data portable` (or `--move-data appdata`) in the install folder: it moves the saves and settings and remembers the choice, and moves nothing when the
     other folder already has some.
3. **NVIDIA DLSS (optional).** This page shows only when an NVIDIA graphics driver is installed. The box is unticked
   by default. Ticking it accepts NVIDIA's DLSS SDK licence, and the build then downloads DLSS from NVIDIA's
   repository (the "Your game" page lists that download). Left unticked, nothing of NVIDIA's is downloaded, and the
   game uses AMD FSR 3.1 as its temporal upscaler.
4. **Your game.** One page asks "Where is your game?". A copy found on your PC is already in the box, and the page
   names it ("Found on this PC: ..."; several found: open the list). Otherwise press **Folder...** or **File...** and
   pick it. "I don't know what to pick" shows the list above; "Advanced..."
   is for an RPCS3 in another place or decrypted files. For a PlayStation Store `.pkg` without its `.rap` beside it,
   the setup asks for the `.rap`.
5. **Check what it found.** Press **Next**: the page shows the edition, the downloads, the space, the time and any
   warning, and the button becomes **Install**. Press it. A problem that stops the install (too little space, for
   example) keeps the button on **Next**: fix it and press **Next** again. With "Build now", the wizard then builds the port with one progress bar and a Stop button. When the
   build stops, the wizard says why and opens its log.
6. **Play.** At the end, tick "Play Project Vekta now", or start **Project Vekta** from the Start menu or the desktop.
   If the build did not run in the wizard, the first start asks where your game is, then builds; a build that
   stopped goes on where it stopped.

The Start menu also has:

- **Verify and rebuild**: checks the install and your files, then rebuilds what changed.
- **Open saves folder**: opens the folder with your saves and settings.
- **Make a support package**: puts one zip on the Desktop with the logs, the crash reports and the settings, for a
  bug report. It holds no saves and no game files, and your user folder is written as `~`. The launcher also offers
  it when the game closes unexpectedly.

To install a newer version, run its setup over the old one. The build, your file paths, your saves and your choices
stay. The uninstaller asks whether to delete your saves and settings too; the default is No.

## Windows: the zip

The file is `project-vekta-X.Y.Z-windows.zip`. It is the same folder as the setup program,
without the setup.

1. **Unpack the zip** into a folder of your own, keeping its folders. The zip does not check the folder the way the
   setup does, so avoid the places listed in step 1 above.
2. **Start `Project Vekta.exe`.** A small window asks "Where is your game?". A copy found on your PC is already
   in the box. Otherwise press **Folder...** or **File...**. "I don't know what to pick" and "Advanced..." are
   links under the box. Press **Next**.
3. **Answer the DLSS question** (once). Yes accepts NVIDIA's licence and downloads DLSS; No builds without it.
4. **Check what it found** and press **Install**. A console window shows one progress bar for 5 to 30 minutes. If
   something is wrong, a message says what and how to fix it. The log is in `work\logs\`.
5. **The game starts** when the build is done.
6. **Start `Project Vekta.exe` again** to play (`scripts\play.cmd` does the same in a console; add
   `--fullscreen` for full screen). The settings are in
   `work\vfs\PS3_GAME\USRDIR\kz1hd_pc.ini` and the log in `work\play.log`.

`scripts\run.cmd` asks the same question in a console (type or paste the path; Enter takes the copy in brackets;
`?` is the list above, `a` is Advanced). Run it again after you move your files. A build that was stopped resumes
there. If the small window cannot open, the console asks instead.
`scripts\run.cmd --dlss accept` or `scripts\run.cmd --dlss decline` changes the DLSS answer.

## Linux: the folder

The file is `project-vekta-X.Y.Z-linux.tar.xz` (a `.tar.gz` up to 0.6.0). It has its own compiler and build tools.
You need Python 3.10 or newer, glibc 2.31 or newer, SDL2 and a Vulkan driver.

1. **Unpack it:** `tar xf project-vekta-X.Y.Z-linux.tar.xz`.
2. **Start `./project-vekta`** (from a terminal, a file manager, a menu or Steam). It asks "Where is your game?".
   In a terminal you type or paste the path. With no terminal (the Steam Deck, a file manager) a window asks
   instead, made with `zenity` or `kdialog`: pick a copy found, a folder or a `.pkg`/`.iso` file. It then shows what
   it found and has **Install**, and a progress window runs while it builds. Every message is shown in a window too.
   With neither `zenity` nor `kdialog`, the question opens in a new terminal window. `scripts/run.sh` asks in the
   terminal and at the end offers an applications-menu entry.
3. **Start `./project-vekta`** to play (`scripts/play.sh` does the same).

## Installing through a launcher

<p>
<a href="https://recomplauncher.com/game/project-vekta"><img src="../assets/press/recomplauncher/badge-dark.svg" width="313" height="56" alt="Get it on RecompLauncher"></a>
<a href="https://quiverlauncher.com/apps/killzone-hd-project-vekta"><img src="../assets/press/quiver/badge@3x.png" width="203" height="56" alt="Get it on Quiver Launcher"></a>
</p>

A game launcher that installs downloaded packages can install the Windows zip or the Linux folder. Each folder has
one program at its top for the launcher to start: `Project Vekta.exe` on Windows, `project-vekta` on Linux.

1. **Add the package** to the launcher (the zip or the `.tar.xz` of a release).
2. **Give it your game** in its one field, "Where is your game?": a folder, a `.pkg` or an `.iso`, as in the list
   above. The second field is only for a PlayStation Store `.pkg` whose `.rap` licence file is not in the same
   folder. If the copy cannot be used, the launcher shows the reason in one sentence.
3. **Tick NVIDIA DLSS** (Windows only) only if you accept NVIDIA's licence; without it the port builds with AMD
   FSR 3.1. The Linux folder always builds with FSR 3.1: NVIDIA's Linux library does not link with its bundled
   toolchain. For DLSS on Linux, build with your system's compilers (docs/BUILDING.md).
4. **Let it prepare.** The launcher makes your copy ready and builds (5 to 30 minutes) without a window, with a
   progress bar. Nothing of the game is downloaded; only the official RPCS3, when your copy needs it.
5. **Play** from the launcher. The saves and settings stay in the folder (`work/vfs`), and the logs in `work`.
   RecompLauncher's page for the game also shows the PC settings (the same `kz1hd_pc.ini` the game's PC page
   writes) and, when it starts the game, your trophies as its achievements ([PRIVACY.md](PRIVACY.md)).

A launcher that only starts the program (Quiver) also works: the first start asks the one question in its own
window. If a step fails, the launcher shows the reason;
[TROUBLESHOOTING.md](TROUBLESHOOTING.md) says what each one means. For launcher developers:
[dev/launchers.md](dev/launchers.md). RecompLauncher and Quiver Launcher are third-party projects; their names and
the RecompLauncher badge are their owners' (the badges: [assets/press/](../assets/press/)).

## If something goes wrong

- [TROUBLESHOOTING.md](TROUBLESHOOTING.md): what you see, what to do and what to attach, for each exit code.
- [KNOWN_ISSUES.md](KNOWN_ISSUES.md) lists the open problems and their workarounds.
- An install over a version before 0.4.0 that failed at the link: delete `work\build-win` in the install folder
  (Linux: `work/build`) and run `scripts\run.cmd` (`scripts/run.sh`) again. Since 0.4.0 the build empties an old build folder
  itself.
- Open an issue with the bug template and attach the support package. When the game closes unexpectedly, the
  launcher offers to make it, then to open the bug form on GitHub filled in. To make it yourself: the Start menu's
  "Make a support package" (setup), `scripts\support.cmd` (Windows zip), `scripts/support.sh` or
  `./project-vekta --support-package` (Linux). [TROUBLESHOOTING.md](TROUBLESHOOTING.md#where-the-logs-are) says what
  it holds. Never attach game files or saves.

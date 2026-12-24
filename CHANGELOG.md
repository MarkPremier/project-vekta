# Changelog

What each release contains, newest first, in the style of [Keep a Changelog](https://keepachangelog.com/). The port
is always built from source on the player's machine: releases carry the source and, after 0.1.0, the Windows setup
program and folder that build it. Until a release that calls itself playable
([docs/RELEASE-CRITERIA.md](docs/RELEASE-CRITERIA.md)), every version is a pre-release.

## [Unreleased]

### Added
- One option for any copy of the game: `--copy PATH [--rap FILE]` (`firstrun.py`, the launchers) says what you
  pointed at (the game in your RPCS3, an installed folder, the Trilogy or European disc's folder or package, a
  PlayStation Store `.pkg` with its `.rap`, a decrypted disc image `.iso`, decrypted files) and prepares it. Store
  packages and disc images no longer need RPCS3 installed beforehand or the image opened by hand, and a copy on a USB
  drive or a mounted image is copied in first; anything else gets one sentence saying what to point at
  (`tools/release/intake.py`, [docs/GETTING-FILES.md](docs/GETTING-FILES.md#which-copy-to-point-at)). Tried
  with real copies on Windows and Linux; a US Store package and an original encrypted image are not tried yet.
- The PC exam before every install (`tools/release/precheck.py`): in a few seconds and before any download it checks
  the install folder (`[ ] ;`, OneDrive, a removable drive), the free space for your copy, the memory per build job,
  the processor (x86-64-v3), the Vulkan driver, on Windows Microsoft's Visual C++ runtime that RPCS3 needs and how
  RPCS3's download will be unpacked, on Linux Python 3.10 and SDL2, and, only after Install and when a download is
  needed, whether GitHub answers. Each problem comes with one sentence that says what to do. It runs by itself
  whichever way you install: its warnings are on the screen before Install, and a failed item stops the install
  there with its fix ([docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)).
- A local install record, `work/install-record.jsonl`: each install step's start, end, time and exit code, with the
  entry door, the copy kind and the edition, and no paths or names. The support package carries it and says at which
  step the last install stopped, also one closed halfway; `tools/triage.py` shows it. Nothing is sent anywhere.
- CI builds the port in a folder named with a space and an accent, on every pull request, in a Linux container (with
  the system's clang, and with the pinned Zig the Linux folder builds with) and on Windows on another drive:
  everything but the final link, from a stand-in lift (`tools/stub_lift.py`, `tools/hostile-path-build.sh`;
  `KZ_NO_LINK=1` in `tools/kzbuild.py`).
- `tools/install-matrix.py`: every accepted copy form through a clean install of a release candidate, in Linux
  containers and a Windows virtual machine: the one question as the doors ask it, then the install up to the end of
  the compile; a new release gate ([docs/RELEASE-CRITERIA.md](docs/RELEASE-CRITERIA.md)).
- Windows: the `[perf]` report (`KZ_PERF_EVERY`, route replays) now has the CPU use of each thread and the memory
  line, as on Linux. Making the report no longer holds up the frame being drawn (docs/dev/measuring.md).
- `tools/perf/presentmon_csv.py`: Windows frame times measured from outside the game with PresentMon (downloaded
  from its own page, not shipped with the port), read by `tools/perf/frametimes.py` (docs/dev/measuring.md).
- `play.log` now has a `[kz-stall]` line for every frame of 50 ms or more, saying what the game was doing meanwhile:
  building a shader program or a pipeline, creating textures, a movie, a menu or loading screen, or none of those.
  A long wait for one shader gets its own `[rsx stall]` line. A stutter report then shows whether it came from the
  shader cache, a burst of new textures or something else. `KZ_STALL_MS` changes the limits or turns the lines off
  ([docs/dev/measuring.md](docs/dev/measuring.md)).
- The `[kz-stats]` lines of `play.log` now end with the game's own memory: its heap in use (`gheap=`), the largest block
  still free for a level load (`gtop=`), its rumble slots (`rumble=`) and the level's name (`level=`). The `heap=`
  figure before them was always the port's own allocator, not the game's heap
  ([docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)). `tools/perf/frametimes.py heap` makes a table of them per level, and
  `tools/perf/soak.sh` samples them, with the CPU temperature and an optional thermal stop (`SOAK_TMAX`)
  ([docs/dev/measuring.md](docs/dev/measuring.md)).
- Options > PC > Effects Style sets Foliage, Muzzle Flash, Eye and Lamp Glow and Reflections to PS3 Style or PS2 Style
  together, and shows Custom when they differ. With all of them in PS2 Style, level 2's Shaft also has the thicker fog
  of the PS2 game from the next start.
- Options > PC > Foliage: PS2 Style keeps distant bushes as full as the PS2 game's. PS3 Style (default) is the PS3
  game's own look, where most of their leaves disappear at a distance. It applies at once.
- Options > PC > Muzzle Flash offers PS3 Style (default) and PS2 Style, from the next start. The latter gives the
  weapons of the player, the other characters and the vehicles the PS2 game's flashes, made in memory from the player's
  own HD data (#93).
- Options > PC > Eye and Lamp Glow offers PS3 Style (default) and PS2 Style, from the next start. In PS2 Style the glow
  of the Helghast's eyes, of lamps and signs and the mall's light beams fade as they turn away from the camera, as in
  the PS2 game; in PS3 Style half of the glow stays.
- PS2 Style also draws tracers at their 30 Hz length at any frame rate; at 60 fps the game draws them half as
  long (#93).
- Options > PC > Reflections: PS2 Style puts the shine of metal, plastic and glass where the PS2 game has it, on weapons,
  people, vehicles and in the levels. The HD game has one kind upside down and mirrored, and the other kind the same all
  over a surface. PS3 Style is the default. It applies at once.
- Muzzle Flash in PS2 Style also brings back the sparks of bullets on barbed wire, which the HD game lost.

### Changed
- Installing asks one question: "Where is your game?" (its folder, its `.pkg` or its `.iso`). It replaces the setup's
  four choices and the first run's numbered answers ("Use my RPCS3 install", "From my disc", "I have the files
  ready"), so a disc's folder given where RPCS3's was asked (report 209259) is simply taken. A copy found by itself
  is offered first; "I don't know what to pick" says what to pick for each kind of copy, and "Advanced" keeps
  decrypted files and an RPCS3 in another place. A PlayStation Store `.pkg` whose `.rap` is not beside it: you are
  asked for the `.rap`. Before anything happens one screen says what was found, what is downloaded, the space needed
  and free, about how long the build takes on this PC and the PC exam's warnings; then one Install and one progress
  bar. The same question is in the setup (one page, whose button reads Next until the copy is looked at, then
  Install; without "Build now" the first start asks instead), the zip (a window on Windows, `zenity` or `kdialog` on
  Linux and the Steam Deck, the console otherwise) and RecompLauncher (one field, and an optional `.rap` field)
  ([docs/INSTALL.md](docs/INSTALL.md)). The setup asks about NVIDIA DLSS only when an NVIDIA driver is installed, and
  lists its download on the screen before Install when ticked. An upgrade from 0.8.x starts from the copy it used.
- The failure messages (exit codes 72, 73 and 74, and the reasons the install gives) now say to answer "Where is your
  game?" again, or to install the game in your RPCS3 and start again, instead of naming choices and options that are
  gone ([docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md)).
- The official RPCS3 is downloaded when your copy needs it, without a separate question: the screen before Install
  names it and its size ([docs/PRIVACY.md](docs/PRIVACY.md)).
- Windows: the game's sound streaming thread no longer holds a processor core waiting out its short sleeps. A sleep
  under 1 ms now rests on a high-resolution timer for most of its length and waits out only the rest, so it still
  ends on time (patch 3051). On a Windows 11 PC at 144 fps that thread went from about 90 to 45 % of a core, the
  frame rate stayed the same and the slowest frames got a little faster; 0.4 % of those sleeps ended late, by about
  50 microseconds each. `PS3_USLEEP_NAP=0` restores the old wait. ps3recomp's own `PS3_USLEEP_WAIT_US` is removed:
  it made 98 % of those sleeps end about 0.2 ms late.
- Windows: the game's frame clock no longer holds a processor core between its ticks. While the next tick is more
  than 2.5 ms away it now waits for the graphics queue to have work, up to 1 ms at a time, instead of checking it
  without pause. On a Windows 11 PC at 60 fps that thread went from about 99 to 36 % of a core with the same frame
  rate and slowest frames; with the sleep change above, all of the game's threads together went from about 326 to
  218-234 % of a core. `KZ_FRAME_CLOCK_WAIT=0` restores the old check. Linux is unchanged.
- The translated game code checks for a pending jump into another piece of code only after the calls that can
  leave one (patch 3049): 66,667 of its 80,476 checks are gone and the program is 2.6 MB smaller. On the Level 1
  route replays the frame rate rose by 2.2 % (144 Hz) and 1.1 % (60 Hz), and the main thread uses about 2 % less
  time a frame; on the Level 9 yard route replay by 0.7 % at 60 Hz (its 45 compared frames within the visual
  check's bound) and no measurable change at 144 Hz (three pairs each). `KZ_LEAN_DRAIN=0` at lift time keeps
  every check ([docs/dev/performance.md](docs/dev/performance.md)).
- Fewer of the game's shader constant updates: about 83 % of the values the game sets before each draw are the
  ones already there. A fragment constant equal to the last one sent is no longer written again, and the vertex
  constant setters run natively. On a Level 1 route replay the frame rate rose by about 4 % (94 to 98 fps, five
  pairs) and in Canyon Crossing with bots from 126 to 133 fps (one pair). On a Level 9 route replay the 32 frames
  compared stayed within the visual check's bound (largest difference 5.7 of 255), and that route showed no
  measurable gain. `KZ_CG_SKIP=0` restores the old behaviour
  ([docs/dev/performance.md](docs/dev/performance.md)).
- ps3recomp moved from v0.19.0 to v0.20.0 (master `e85647a3`, with the two upstream merges after the tag): its
  lwmutex, event queue, GCM, file system and controller fixes. A Nintendo-layout controller now has its buttons
  mapped by position (`SDL_GAMECONTROLLER_USE_BUTTON_LABELS=1` keeps the labels). The patch series was re-applied:
  3037 dropped (now upstream), 0009 new; the Vulkan backend stays the port's
  ([docs/dev/ps3recomp-v020-migration.md](docs/dev/ps3recomp-v020-migration.md)).
- A texture the game uses for the first time no longer makes the GPU finish its work twice before going on (patch
  2118). In Battlefields with bots the first frame after a match restart now spends 3 to 10 ms on its new textures
  instead of 15 to 51 ms (two runs each way).
  `PS3RECOMP_VK_TEX_SYNC=1` restores the old behaviour ([docs/dev/measuring.md](docs/dev/measuring.md)).
- No download carries a key any more. The game's data archive (`data_ps3.psarc.edat`) is now opened by your own
  RPCS3 on every route, as the EBOOT already was: your RPCS3, or the official one, decrypts a copy of it into
  `work/prep/data_ps3.psarc` before the build (a few minutes more, 3.1 GB in `work`), and decrypted files (Advanced)
  must include the decrypted `data_ps3.psarc`. The port's runtime no longer opens `.edat` files: ps3recomp's
  EDAT reader and SDATA decryptor are not built (patch 4023) and are left out of the release folders and the source
  archive, and the release scrub refuses a key-like constant in any file ([docs/LEGAL.md](docs/LEGAL.md)). The
  "Preparing the game's data" step after the build does nothing for these copies. An install up to 0.8.2 that opened
  the archive itself keeps it: the first run checks the copy in `work/edat-cache` by SHA-256 and moves it to
  `work/prep/data_ps3.psarc`.
- The Killzone Trilogy disc's package: its data archive needs the key the game passes when it starts, which RPCS3
  alone does not have. The first run now makes it in "Preparing the game's data", after the build: it starts the game
  once without a window, the game's key goes over a pipe to your RPCS3, and RPCS3 decrypts the archive (about 20 s
  more on an SSD). The key is written to no file and no download holds it. On Windows the first run gives RPCS3 the key the
  same way, with RPCS3 in a hidden console of its own. A failed step ends with the new exit code 79.
- The roadmap no longer plans FSR Frame Generation, and its shadows item is gone: the levels captured draw no shadow
  maps whose resolution or distance could be raised ([docs/dev/frame-map.md](docs/dev/frame-map.md)). The known
  issues are brought up to 0.8.2, with the first-person weapon shaking at 60 fps reported on a slower PC (#121) and
  the Intel crash fix still waiting for its reporter (#208).
- FFmpeg, which plays the movies, is now the port's own minimal build instead of BtbN's: FFmpeg 9.0.3 with only what
  the game's 30 movies need (the AVI demuxer, the MPEG-4 Part 2 and MP3 decoders), no other library built in, under
  the LGPL-2.1-or-later (BtbN's build was LGPL-3.0 and carried dozens of other libraries). Its libraries are about 3.3
  MB on Linux and 3.7 MB on Windows instead of about 120 MB. It is built by `tools/release/build_ffmpeg.py` with the
  pinned Zig and llvm-mingw, which refuses a library that is not LGPL version 2.1 or later, and served with FFmpeg's
  source and the script from this repository's release `deps-ffmpeg-9.0.3-vekta1`
  ([docs/dev/deps-mirror.md](docs/dev/deps-mirror.md)).
- The game no longer hands its 624 post-processing jobs a frame to the job manager when the port would finish them
  without running them anyway (the default; the post effects shown come from the GPU passes). This takes about
  0.3 ms of main-thread CPU time off each frame in Level 1 and Level 9. `KZ_POST_QUEUE=1` hands them over as before
  ([docs/dev/wws-jm-post.md](docs/dev/wws-jm-post.md)).

### Fixed
- Windows setup: "Build now" no longer stops at "Preparing the game's data" with "no game folder at work\vfs yet" when
  the game folder is made of symbolic links. The setup passed Windows' RedirectionGuard on to the build, which then
  could not open them. A game file that is there but cannot be opened is now reported as that, with the system's error.
- An install that goes on after its game folder (`work/vfs`) lost its `EBOOT.elf` makes the folder again,
  instead of skipping the step as done.
- Linux and the Steam Deck: started without a terminal, the first run's messages and questions now show in a window
  (`zenity` or `kdialog`), or as a desktop notification, instead of only on the error output nobody sees.
- Updating a build that had no game folder yet no longer stops with a Python error in the launcher.
- Linux release folder: the build no longer stops at its last step ("unable to find dynamic system library
  'spirv-cross-c-shared'") on a PC that has the SPIRV-Cross development package installed.
- Preparing again after the decrypted data archive was moved or deleted no longer waits five minutes and stops
  with "the game did not pass the key of its data archive" (exit 79). The game folder the port runs from still
  named the old archive, so the game never asked for the key; the data step now places the encrypted
  `data_ps3.psarc.edat` there again first.
- The shader and pipeline caches now make their folder with every missing folder above it (patch 2122). A
  `PS3RECOMP_VK_CACHE` naming a nested folder that did not exist yet was never made, so nothing was saved and every
  run started with cold caches (seen on Windows: `pipeline list: could not rewrite ...`). A folder that cannot be made
  is now named once in `play.log`, with the reason.
- The game's own heap no longer grows by about 0.4 MiB each time a level is left for the menus. The game never
  freed a font's kerning lists when it unloaded the font (the PS3 game has the same leak), and the menus' fonts are
  loaded again after every level. Six Level 1 enter and quit cycles now end at the same heap size as the first
  (37.0 MiB in the menu, against 37.5 to 39.6 MiB on an earlier build); nothing on screen changes. `KZ_FONT_LEAK_FIX=0` keeps the
  old behaviour ([docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)).
- Uneven frames at the 30 fps limit: the flips were shown on a
  59.94 Hz cadence against the game's own 30.000 Hz clock, so every ~17 s a run of frames came out 17 and 50 ms
  apart. The cadence at 30 is now twice the game clock, 60.000 Hz with no drift (Level 1: 99.6 % of frames even
  against 94.6 %); game time is unchanged.
  `KZ_FLIP_LOCK30=0` brings back the old cadence ([docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)).
- The folder that holds the Killzone Trilogy disc's `DATA000.PKG`, or `PS3_EXTRA` itself, now counts as the disc
  copy, in the one question and in a launcher's game box.
- A launcher's game box (RecompLauncher's, or `--game` alone) no longer says "That folder is not an RPCS3 folder"
  (report 209259). Given the game's folder and no RPCS3 that has it, it says the game's `EBOOT.BIN` is encrypted and
  what to give instead. Given a folder without the game, it says the game is not there (no `PARAM.SFO` and no
  `USRDIR`), takes the Killzone HD folder one level down when there is one, names the folders inside it when several
  hold it, and says that a PlayStation Store copy (a `.rap` licence there) is given as its `.pkg`.
- Windows on Snapdragon laptops (Adreno GPUs) no longer freeze on the Select Character screen (#233). Qualcomm's
  own Vulkan driver never finished the frames that draw the character models; the game now uses Microsoft's Vulkan
  over Direct3D 12 for the same GPU there, which a tester played level 1 on at 60 fps (patch 2114). Anti-aliasing
  (MLAA) cannot run in that mode, so its row is greyed. `PS3RECOMP_VK_QUALCOMM_NATIVE=1` keeps Qualcomm's driver.
- A build stopped or cut by a crash or a power failure while it translates the game's code no longer leaves half of
  that code behind: it is written beside the old one and moved in only when complete, after it is safely on the
  disk. `tools/lift.sh` and `tools/build.sh` run by hand now take as many jobs as the first build does (from free
  memory and physical cores) instead of every thread; `KZ_JOBS` still sets the number.
- The shader cache no longer loses pipelines or grows without end (patch 2113). A pipeline list cut short, by a run
  that ended while it was writing, lost every pipeline added after it, so those were compiled again in every later
  run; some pipelines were also added again on every run. The list is now cleaned when the game starts. On Windows,
  compiled shaders no listed pipeline uses (left behind by an update, for example) are removed after 30 days; Linux
  keeps them, because its cache folder (`~/.cache/ps3recomp-vk`) may be shared with other builds.
- A probable cause of the first-person weapon shaking or showing another frame's pose on a slow or busy processor is
  addressed; the weapon was not yet checked frame by frame. The game wrote the next frame's bone matrices while the
  previous frame's skinning jobs could still be waiting, at 60 fps too (similar to report 5 in #121). Each frame now
  waits for those jobs before its first bone-matrix write (at most 10 ms, `KZ_SKIN_SYNC_US`). In the chapter 9 yard
  with the game on two cores, the frames simulated with skinning still pending fell from about 7,500 to 3 to 7 in a
  13,745-frame replay at 60 fps, with the same frame rate as 0.8.2; at 144 Hz, where two cores are the limit, it
  ran about 1 % slower than 0.8.2, less than the spread between runs (2026-12-11). The old
  `KZ_JM_GFX_SYNC_US` experiment, which never waited, is removed.
- Progress is loaded back on Windows (#219: with the European edition, every start began again at Level 1). The
  game's autosaves were written straight into `savedata` with an empty name instead of its own folder
  (`savedata/NPEA00418`), where the game never looked for them: the port read the folder's name twice, and on a PC
  where Windows placed the game's memory low the second read found nothing (patch 3042). Saves already written
  there can be moved into the game's folder by hand.
- Split screen, most often on Windows: the HUD, the pause menu and the menus could break during a match. At the end of
  each frame the game asks the graphics chip to call it back, and the callback, on the port's graphics interrupt
  thread, could write a few commands into the same command buffer the game was writing at that moment. Neither knew of
  the other, so commands were lost and some places were left holding old words, which the chip then read. The
  callback now waits until the chip has passed the point it waits for, and so writes nothing there; when that takes
  more than 20 ms it leaves the frame to the game's own thread, which does the same work itself. The same collision may explain freezes after such a break (#199)
  (`port/kz1hd/native_ppu/psgl_label_wait.cpp`; `KZ_USER_HANDLER_WAIT=0` goes back to the old behaviour;
  `KZ_STATS=1` counts the waits on its line).

## [0.8.2] - 2026-12-08 (pre-release)

### Fixed
- The first build no longer runs a PC short of memory (#209: a Steam Deck nearly froze and the build was stopped).
  The Linux folder's compiler added debug information nobody uses, which tripled the memory each of the game's
  largest files needs (about 3 GB instead of 1 GB); it is now off. The build also runs one job per physical core
  instead of every thread, keeps 4 GB free for the system and plans 1.5 GB per job, and always runs at a lower
  priority, so the PC stays usable while it compiles. `KZ_JOBS` and `--jobs` still choose another number.
- A copy of the European disc (BCES-01743) whose `EBOOT.BIN` was signed again for an older system software is taken.
  The setup's "From my disc" refused it with "RPCS3 made the file named below, but it is not the tested one". Its
  `EBOOT.elf` is the tested one but for one word, the SDK version in the program's process parameters: "Use my RPCS3
  install", the disc route and the first run now put that word back in the copy they keep in `work/prep`, and keep
  it only when its SHA-256 is then the tested file's, so the build is made from the same file as from any other
  copy. A file that differs in any other byte is refused as before. Checked on Windows 11 on 2026-12-05 with such
  a copy: it built, and a run reached Level 1 ([docs/dev/editions.md](docs/dev/editions.md)).
- "Use my RPCS3 install" finds the European disc's game when it is kept as an installed folder
  (`dev_hdd0/game/BCES01743`), and reads its own `data_ps3.psarc`; it said that RPCS3 had no Killzone HD.
- Steam Deck (SteamOS, Linux): the game no longer closes a moment after it starts (#209). Its screen offers more than
  64 picture formats, which the window took for an error: it gave up the window, and closing it from the wrong thread
  then crashed the game. The window now reads the whole list, and a window that has to be given up is closed by its
  own thread.
- Windows with an Intel GPU: the game no longer crashes inside Intel's Vulkan driver a short while into a level
  (#208). The shader cache was saved to disk while new shaders were being added to it, which that driver does not
  survive; the save now waits until no shader is being added.
- Trophies: a debug switch set to an empty value (`KZ_DEBUG_MENU=` or `KZ_UNLOCK_LEVELS=`) turned the debug menu or
  every level on and still let the session store trophies. A switch is now on only when it has a value, for the
  feature and for the trophy block alike.
- The shader cache is no longer written to disk again and again when nothing in it changed: a run whose shaders were
  all known already rewrote about 8 MB every 17 seconds. The game now writes the file only when its content changes.
- Building from a fresh clone on Windows: patch 3022 failed to apply ("patch does not apply" in `cellSaveData.c`) when
  Git's `core.autocrlf` was on, as Git for Windows sets it, even after the submodule was checked out again. The patch
  step now applies every patch with that setting off.
- The first build no longer skips the step that translates the game's code when that step's files are gone or
  were cut short (a build stopped halfway, or the work folder tidied by hand): it used to check only the game files
  and the port's own files, and the compile then failed with nothing to build. It now checks the translated files
  too and translates again when they are missing or changed. A file added to the game's folder no longer makes it
  translate the game again: the game folder counts by its place, its `PARAM.SFO` and its data file.

## [0.8.1] - 2026-12-02 (pre-release)

### Fixed
- Linux folder: the first run no longer stops while building its libraries when the folder's path has a space in it
  (for example a game launcher's "Recomp Library" folder): SDL2's install could not make its `libSDL2.so` link
  there (#195).
- A port folder moved to another folder or drive builds again (#193). The first run stopped before its first line
  when a saved path was on another drive than the old folder (RPCS3's game folder on D:, the port moved from C:): the
  setup waited two minutes, said "the build did not start" with an empty log, and its Yes opened
  C:\Windows\System32. The saved paths that pointed into the old folder now point to the new one, also when the
  build folder was deleted (work/paths.env now remembers its folder). Windows and Linux.
- An update whose install folder is gone (moved or renamed by hand) shows the folder page, so the update can go to
  where the folder is now, and the game files it remembers inside the old folder are taken from the new one. An
  update whose folder is there shows the page too, filled in with that folder and a note that the update goes
  there (#202; before, the page was hidden on an update).
- The setup's build page no longer stays on "Preparing the game's data" after a build that finished (#193): its
  last status lines could be lost while the setup was reading the file, and Stop then did nothing. The result is
  written again until it lands, the page also reads it from the build's log, and Stop stops waiting after 30 s.
- Any error before the build's steps now ends with its reason in the setup and the launchers, with the traceback in
  work/logs/firstrun-crash.log; with no log yet, the setup's Yes opens work\logs. A missing file saved inside another
  copy of the port folder is named as a moved folder, with how to give the files again.
- The build stamp's patch hash in a release folder ends in its patch set instead of "unknown".
- The game no longer freezes for good when the graphics command stream has to be skipped ahead (it did once in
  Skirmish on Park Terminal, on Windows): the "frame done" signals in the skipped part are still given to the game, so
  it loses a frame instead of waiting forever (#199).
- At every frame-rate limit above 30 the game no longer jumps about 0.13 s ahead in the first frame after the pause
  menu or another menu closes, a checkpoint loads or a level starts: the game clock's rate is now set in all five
  places the game reads it, not in one.
- Setup, the game from a disc (#202): the official RPCS3 download is unpacked on Windows 10 with a 7-Zip installed on
  any drive (found where its installer recorded it), and without any 7-Zip with 7-Zip's own `7zr.exe`, downloaded at
  a pinned version and checked by SHA-256; the build log names each try. The option is now "From my disc (the setup
  gets the official RPCS3)", and its page explains a disc image (`.iso`): open it as a drive, or extract it with
  7-Zip.
- Setup, "Your game" (#202): the reasons why "Use my RPCS3 install" is greyed out sit in a box that scrolls, instead
  of being cut off; a European disc in RPCS3's game list is named, with where it is and the way to take it; a disc
  copy, a European disc's `PS3_GAME` or a folder with an `.iso`, given as the installed game folder, gets the way to
  take it instead of "No PARAM.SFO".

### Added
- [docs/LEGAL.md](docs/LEGAL.md): why the port is built the way it is (interoperability in the US, the EU and
  Brazil, what is in the repository and why, decryption, names and marks), and
  [docs/RIGHTS-HOLDERS.md](docs/RIGHTS-HOLDERS.md): how notices from rights holders are handled. The README,
  docs/INSTALL.md and the setup's licence page now say that your game's own licence may not allow building the port
  from it.
- The release scrub refuses a 16-byte constant named like a key outside ps3recomp's EDAT reader, so a new key cannot
  reach a release without the notices being updated.
- The setup program writes its own log (`Setup Log <date> #<n>.txt` in `%TEMP%`) on every run, for bug reports.

### Changed
- The notices now say plainly what the downloads hold about keys: the repository holds none, but the downloads
  include ps3recomp, whose EDAT reader carries the EDAT format's fixed keys to open the disc's data archive. Earlier
  texts said the downloads held no key (NOTICE.md, docs/GETTING-FILES.md, docs/INSTALL.md, the setup, the site).
- NOTICE.md: the FFmpeg build in the release folders is LGPL-3.0 (it said LGPL-2.1 or later) and names the libraries
  built into it; Ninja's licence is in `licenses/`; the functions the port writes again from the game's behaviour are
  named, with no game code copied into them.

### Removed
- ps3recomp's `tools/extract_jobmods.py`, which holds keys of its own and which the port never runs, is no longer in
  the release folders or the source archive.

## [0.8.0] - 2026-11-28 (pre-release)

### Added
- Trophies in the game (#180, #181): when you earn one, a card slides in at the top right with the trophy's picture
  from your game's trophy set, its name, its grade and how many of the 59 you have, with a short sound made for
  Project Vekta ("Trophy Notices" and "Trophy Sound" on the PC page). A Trophies page in the pause menu and in Extras
  lists all 59 with the day you earned each; without the trophy set, it says so. The words follow the game's
  language. Started from RecompLauncher, the game reports its trophies to the launcher (Recomp Achievements), which
  shows its own toast instead of the card; the game goes online for none of it ([docs/PRIVACY.md](docs/PRIVACY.md)).
- More frame-rate limits on the PC page and in RecompLauncher: 120, 165, 240 and Unlimited (`fps_limit = 0`, a
  1000 Hz game clock), besides 30, 60 and 144. Experimental, for fast PCs and high-refresh monitors; 60 stays the
  default ([docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)).
- RecompLauncher: the game's page lists the PC settings (display, picture, upscaling, mouse, sound and language),
  read from and written to `kz1hd_pc.ini`, greyed out where the game's PC page greys them; and a PlayStation Store
  package or a decrypted EBOOT.elf that matches the US copy is shown as verified.
- RecompLauncher: the game box also takes the European edition, the folder RPCS3 installed it in (NPEA00418) or
  your European disc copied to the PC (BCES-01743), and a decrypted EBOOT.elf of the European edition is shown as
  verified. The release notes name the European edition too.
- The European edition of Killzone HD (NPEA00418, from the European PlayStation Store): the build finds it in the game
  folder, lifts it with its own addresses and plays it in the language the system asks for (its archive has English,
  French, German, Italian, Spanish and Dutch), with its saves in their own folder. Install it in your RPCS3 with its
  licence and choose "Use my RPCS3 install".
- The European disc of Killzone HD (BCES-01743): give a copy of the disc's folder to `--disc FOLDER` (or "From my
  Killzone Trilogy disc" in the setup). Its files are the European edition's; the official RPCS3 only decrypts a copy
  of its `EBOOT.BIN`, and the archive is read where it is ([docs/GETTING-FILES.md](docs/GETTING-FILES.md)).
- Two players on one PC (Game > Battlefields > Two Players, split screen): "Two Players" is now enabled with a single
  controller, whatever the Controllers setting. With one controller, player 1 plays on the keyboard and mouse and
  player 2 on the controller; with two or more, the first controller and the keyboard and mouse are player 1 and the
  second controller is player 2. The mouse turns only player 1's view (it used to turn both), and player 1's rumble
  no longer shakes player 2's controller. Each view's HUD follows the HUD Size and HUD Position settings in its own
  half of the screen, on a 16:9 display and a wider one, and is one player's HUD at half its size: the health and
  ammo panels keep their shape (the PS3 game squashes them in split screen), the ammo count sits centred on its
  bar, and the HUD's text (timer, scores, ammo count, prompts) keeps its shape too. Player 2's HUD has the same
  margins as player 1's (the PS3 game draws it 20 pixels higher, so its timer and scores touched the split line).
  With FSR 3 or DLSS on (Temporal), split screen shows both views: the temporal upscaler rests while two players
  play, and the scene is drawn at the upscaler's render size and stretched to the screen as with a lower Resolution
  Scale (patch 2092). One-player games are unchanged.

### Changed
- The release page has fewer files: `SHA256SUMS` lists the SHA-256 of every download, and the separate `.sha256`
  file beside each one is gone (`sha256sum -c --ignore-missing SHA256SUMS` checks what you downloaded).
- Trophies are kept more safely (#180): the trophy file is written in full to a temporary file and then put in
  place, so a crash or a power cut while saving keeps the old file. With a debug option that changes the game or input
  from a control script, trophies are not stored, and the log says so
  ([docs/dev/trophies.md](docs/dev/trophies.md#debug-options-that-block-trophies)).
- F12 no longer takes a developer capture (a `capture_<date>_<time>` folder in the game's folder): it was on in
  every build, and F12 is also Steam's screenshot key. Developers turn it on with `PS3RECOMP_CAPTURE_KEY=1`
  (ps3recomp patch 2089).
- The project site is lighter, faster and usable by everyone: screenshots as small WebP copies (the full PNG one
  click away), its own font file instead of Google Fonts, no layout jumps while it loads, and the whole site checked
  against WCAG 2.2 AA in both themes ([docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md#the-project-website)).
- The site works with a keyboard alone and with a game pad (Xbox, PlayStation, Nintendo or generic), with the pad's
  button pictures in the footer and a **Controls** list of every key and button.
- The site moved to the root of its address (<https://gustavomorinaga.github.io/project-vekta/>); the old `/site/`
  address sends you there. New: a FAQ section, a page for unknown addresses, a sitemap and link previews, and a
  printout of every section.
- Known issues: how fast each multiplayer map runs with the most bots, and what a wide field of view costs (9-12 %
  at 120).
- The site's News shows the first 8 items of each release and links the rest in the changelog, so the home view
  stays within its weight budget as a release grows.
- The docs are brought up to this release: the install, FAQ, status and troubleshooting pages name the European
  disc, split screen and the trophies; the privacy page says where the compiled shaders are kept; the known issues
  say what was not yet run (split screen with two people, the European edition past each level's start, the
  Windows shader cache on a real Windows).

### Fixed
- Windows: the shader and pipeline caches were off, so every run compiled the game's shaders again and stuttered
  where they were first met. They now live in the install's `work\vk-cache` (removed with the game); a damaged
  `pipelines.bin` is ignored instead of handed to the graphics driver (patch 2099).
- Windows (#121): the controllers, the keyboard and the mouse were read only 64 times a second, in the steps of the
  Windows system timer, so above 60 fps the view turned and the gun swayed in small jumps, and a press or a stick
  could arrive a frame late. They are read every 4 ms, as on Linux (patch 4022).
- Split screen: the game's helper jobs write parts of its graphics command stream while it is being read, and the
  reader now waits for a part still being written in two more cases: a write that covers a waiting point puts that
  point last (patch 1023), and a command whose data runs into an unwritten part waits for it instead of reading the
  wait as data (patch 2103). A 2-player session on Windows twice showed a broken HUD and pause menu after such a
  misread; long scripted matches never showed it, so these are precautions until it is seen in play again.
- Menus with the mouse (#180): hovering skips greyed-out items and selects a submenu's item at once, so the
  highlight keeps up with the pointer and a click opens Extras > Trophies.
- PC page with the mouse: after a Display Mode or Resolution change the selection stays on the row you were on. It
  jumped to whatever row the new window put under the pointer (often Frame Rate Limit), so the next left or right
  changed that row instead: the window changing under a pointer standing still counted as a mouse move.
- Mouse yaw turns by the same amount whatever the frame times: the game turns at the mean of a frame's turn rate and
  the last one's, so with frames of different lengths (at 144 when it dips, and at 240 and Unlimited) a flick turned
  up to 14 % more or less than its counts.
- Closing the game's window now ends the game also when the game has stopped responding (it showed no new frames):
  after 2 s the game quits as Quit Game does. On Windows such a game could not be closed at all, only from the Task
  Manager (ps3recomp patch 2090: the window has a thread of its own).
- A new resolution or display mode (window, borderless, fullscreen, Alt+Enter, a window resized by hand) is drawn at
  its full detail at once: the scene kept the size the game started with and was stretched until the next start.
  The Internal Resolution setting applies at once too, with DLSS and FSR 3.1 as well (ps3recomp patch 2093).
- Aspect Ratio and Widescreen apply at once: the picture takes its new shape without a restart (ps3recomp patch
  2094).
- Anisotropic Filtering applies at once (ps3recomp patch 2095).
- The Temporal Upscaler applies at once for AMD FSR 3.1: on, off or another mode, also when the game started without
  it. DLSS still needs a restart unless the game started with DLSS; its choices then say "(on restart)" (ps3recomp
  patch 2096).
- RecompLauncher: the game is "Easy Setup" again, as in 0.6.0. Since 0.7.0 the game folder and the disc were two
  optional boxes, and RecompLauncher counts Easy Setup only for a required one; now one box takes the installed
  folder, the disc's folder or its DATA000.PKG.
- Extras > Game Intro plays the whole opening movie again with "Opening Movie" off. The option skipped every
  showing of the movie, so Extras showed a black frame and went back to the menu; now it only skips the one at
  start-up.
- No more red lines along the top and bottom of the movies with an internal resolution above 1x (a higher
  resolution, DLSS or FSR; #158). The game draws each movie frame from a larger texture, and the scaled picture
  reached the rows past the frame; at 1x nothing changes.
- Extras > War Scenes picked with the mouse plays its bot battle instead of going straight back to the menu. The
  click's press lasted past the loading screen, and any button ends War Scenes, as on the PS3.
- At 144 fps a few game clock ticks (15 every 5 seconds) came 1 ms late, a slightly longer frame between two short
  ones: the 144 Hz rate is now stored a hair above 0.144 ticks per ms, as the game stores its own 30 Hz one.
- The game no longer stays on a black window forever after an earlier first run was stopped while it was writing
  its file cache (an empty or missing `cache.dat` under `work/vfs/cache/BCUS98116/fios`, or `BCES01743/fios` for the
  European disc): at start the port removes a cut-short cache, and the game makes a new one, the same bytes, as on a
  first run. The European PlayStation Store copy keeps no such cache.
- The launcher no longer calls a session "hang-killed" when the game stopped showing frames for a while, recovered
  and was then quit normally (it showed "exit 0: ok (hang-killed)"): a hang counts only when the game was still
  stuck at the end.
- Level Select's SELECT CHARACTER: the mouse no longer picks a character the level cannot be played with (the
  greyed rows). Hovering one selected it, and Select then started the level as that character; now the mouse, like
  the pad, leaves greyed rows alone.
- Mouse look (#121): looking up and down now turns the same amount per mouse movement as turning left and right, at
  the same slider value; before, vertical look was about a quarter as fast. Horizontal look is unchanged.
- Frame pacing at the 60 fps limit (#121): every frame is now shown for the same time in every V-Sync mode.
  Before, the frames alternated between about 14 and 21 ms unless V-Sync was set to the VRR mode. The 30 fps limit
  follows the same 59.94 Hz clock and is still uneven ([docs/KNOWN_ISSUES.md](docs/KNOWN_ISSUES.md)).
- Mouse look (#121): mouse movement made while the game window was out of focus, just before a menu opened or as
  the pointer was captured again no longer turns the view all at once afterwards (a sudden jump or flick).
- Mouse look (#121): a frame that runs slow no longer turns the view twice as far for the same mouse movement (most
  often at the 144 fps limit).
- Frame rate at the 60 fps limit in heavy scenes: a frame that takes a little more than 1/60 s is now shown as soon
  as it is done. It waited for the next 1/60 s tick, and the game starts its next frame only once the last one is
  shown, so such scenes (two players in split screen at a high resolution, or a slower PC) dropped between 60 and 30
  fps: a 2-player match at 3440x1440 on Windows ran at about 44 fps, with 30 to 71 frames of 50 ms or more in 3
  minutes, and now runs at about 51, with 1 to 7. Frames that fit in 1/60 s are shown as before, and no two frames
  less than 1/60 s apart.
- Windows: the worker that takes the post-processing chain's jobs never paused while it waited for one (a pause of
  50 microseconds is none there), so it kept a whole CPU core busy all game long. It now naps while idle: a 2-player
  match at 3440x1440 ran at about 67 fps instead of 59 at the 144 fps limit and about 54 instead of 50 at the 60
  limit, 1 player a little better too, with one core less in use.

## [0.7.0] - 2026-11-23 (pre-release)

### Added
- Reporting a crash (#129): when the game closes unexpectedly (a crash, a hang, a lost GPU, killed, an error code;
  not when you quit), the launcher says what the exit code means and shows the crash signature, and offers to make
  the support package; after it, to open the bug report form on GitHub with the version, system and signature
  filled in (only on a yes; the zip is never uploaded). A session that never ended (power loss) is named at the next
  start. `work/play.log` now ends with `[launcher] session ended: exit <code> (<meaning>) after <N> s, <kind>`, and
  `work/logs/sessions.jsonl` keeps one line per session.
- The support package also holds the earlier game logs, `sessions.jsonl`, the game's crash and hang reports with the
  names of its functions (from your own build's symbol table), Windows' error reports for the game and its display
  driver events of the last 24 hours (on Linux the kernel log's GPU lines), what the game's log says about the PC,
  and a line of your own when you make it in a terminal. `scripts/support.cmd` and `scripts/support.sh` make it in
  the Windows zip and the Linux folder, as the setup's Start menu entry does; RecompLauncher gets a "Crash reports"
  folder button.
- When the game crashes, its log now says where: a `[kz-crash]` block with the exception, the faulting module and
  offset, the thread, the uptime, the registers, up to 32 frames and a signature (`KZ-XXXX-XXXX`) that is the same
  each time the same crash happens, and a copy in `work/crash/crash-*.txt`. Before, a crash like the ones a few
  seconds into Level 1 on AMD GPUs (#129) left nothing in the log ([docs/dev/crash-reports.md](docs/dev/crash-reports.md)).
- When the game stops showing new frames for 5 s (and again at 30 s) while its window is not minimized, the log gets
  a `[kz-hang]` block with every thread's stack, and a copy in `work/crash/hang-*.txt`; the game is left running.
  `KZ_HANG_WATCH=0` turns this off.
- The log starts with the system it runs on: `[kz-sys]` lines for the system, CPU, cores, memory, monitors, the
  settings in `kz1hd_pc.ini`, the `KZ_*` and `PS3*` variables set (your home folder written as `~`), what started
  the game and whether the build has DLSS.
- `KZ_CRASH_TEST=<kind>` makes the game crash or hang on purpose, to check the reports on a build.
- The game straight from the Killzone Trilogy disc, with no RPCS3 installed: `--disc FOLDER` (the copied disc, or
  its `PS3_EXTRA` package) on `Project Vekta.exe`, `./project-vekta` and the prepare scripts downloads the official
  RPCS3 at a pinned version (checked by SHA-256), which installs the package into the port's `work` folder with no
  window and decrypts a copy of the EBOOT there; the disc is only read and an RPCS3 of yours is not touched
  (docs/INSTALL.md). The setup's "Your game" page offers it as "From my Killzone Trilogy disc", and
  recomplauncher.json as a disc field beside the game folder. On Windows 10, 7-Zip unpacks the RPCS3 download. The
  PlayStation Store package still goes through "Use my RPCS3 install".
- Each release file comes with a build provenance attestation: a statement, signed through Sigstore and kept by
  GitHub, that the repository's release workflow built that very file from the tagged commit.
  `gh attestation verify <file> --repo gustavomorinaga/project-vekta` checks a download against it
  ([docs/INSTALL.md](docs/INSTALL.md)).
- When the graphics driver stops responding (the GPU is lost), the game now says so in `play.log` (`[RSX vulkan]
  device lost in ...`, with the last passes the GPU was given) and ends with its own exit code, 78, whose text tells
  you to update the driver and report it; before, it closed without a word. A GPU that takes longer than 2 s logs
  `GPU has not finished for N s` each second. `KZ_CRASH_TEST=gpu-lost` tries this on a working GPU (ps3recomp
  patches 2084, 2085).
- `play.log` names the graphics card's driver and its version (for AMD and Intel also the release, such as
  `24.10.1`) and the card's video memory, for bug reports (patch 2082).

### Changed
- The game logs of the last sessions are kept: each earlier `work/play.log` moves to `work/logs/play-*.log` (the five
  newest, and the three newest that ended in a crash, a hang or a lost GPU). After a session `play.log` has your home
  folder written as `~` and each run of one repeated line folded into one line with `[repeated N times]`.
- The bug report form asks for the support package first, the version instead of a commit, and how you installed
  the port; it no longer asks you to edit your user name out of the log by hand.
- A new look shared with the Killzone 2 and Killzone 3 ports (Project Pyrrhus and Project Helghast, by
  undecuple): the README banner, the social preview, the Windows setup's pictures and the program icons (now
  lettered KZ1) are drawn in steel blue with a V chevron by one script, `tools/release/installer_art.py`, with the
  Rajdhani font. The project page is now a game-style menu that shows one section at a time and works with the
  keyboard and a game pad, with a screenshot viewer, a light theme and a plain page without script.
- The setup, the launcher's page and the docs now say the first build takes 5 to 30 minutes instead of about five:
  on four cores and a hard disk it took close to half an hour (#134).
- The install and troubleshooting pages say that RPCS3 needs Microsoft's Visual C++ runtime on a fresh Windows,
  without which "Use my RPCS3 install" fails (#136).
- The first run takes the movies out of the game's archive faster and with less memory: each movie is written to
  its file as it is read, instead of being put together in memory first, which copied the whole movie so far at
  every block (`tools/psarc_ls.py`; on made-up data a 31 MB movie took 2.8 s of copying, now 0.01 s). An archive
  that is cut short is named in the error.
- The release folders no longer carry two sets of files that no build reads (glslang's test shaders and the
  registry Vulkan's headers are generated from): about 55 MB and 3,400 files less on disk after install, and about
  5 MB less to download.
- The build no longer keeps a second and a third copy of FFmpeg's libraries and a second copy of the Vulkan headers:
  what it stages for the compile and beside the program are hard links to the toolchain folder's files where the
  file system makes them (NTFS, ext4, btrfs), and copies as before where it does not (exFAT). About 260 MB less
  disk on Windows and 280 MB less on Linux.
- The Linux folder is now a `.tar.xz` (`project-vekta-X.Y.Z-linux.tar.xz`), about a third smaller to download than
  the `.tar.gz` it replaces. `tar xf` unpacks it, and so do the launchers.
- The install and troubleshooting pages also say that on Windows 10 RPCS3's `.7z` needs 7-Zip to unpack, and that
  RPCS3 needs the graphics driver's `vulkan-1.dll`, which a Windows 10 without a driver lacks.
- The README is shorter and in the same shape as the Killzone 2 and Killzone 3 ports: a centred header, the status
  in key numbers and a table per platform, numbered install steps and the launcher badges. The detail moved to new
  pages: [docs/STATUS.md](docs/STATUS.md), [docs/PRIVACY.md](docs/PRIVACY.md) (what goes online and where your
  data goes), [docs/FAQ.md](docs/FAQ.md), [docs/ACCESSIBILITY.md](docs/ACCESSIBILITY.md) and [docs/AI.md](docs/AI.md).

### Fixed
- The setup's header image no longer touches the window's right edge (it sat flush at every display scale).
- A candidate fix for AMD Radeon RX 5000 and 6000 cards on Windows closing the game a few seconds into level 1
  (#129), not yet confirmed on those cards: the GPU now reads zeros instead of undefined memory when a draw reads
  past the end of a buffer (Vulkan's `robustBufferAccess`, which NVIDIA's driver did not need). `play.log` says
  `robustBufferAccess: on`; `PS3RECOMP_VK_ROBUST=0` turns it off for comparison (patch 2083).
- A second candidate fix for #129, from a tester's crash reports on an RX 6600: AMD's Windows driver closes the game
  while it compiles the MLAA pass (the game's anti-aliasing, redone as a GPU shader), every time, in the same place.
  On that driver the MLAA now uses a second form of its shader that does its arithmetic without 64-bit integers, the
  one thing it used that the glow and motion blur (which build there) do not: the picture is the same, byte for byte,
  and the RX 6600 that closed the game plays level 1 with it (patch 2087). Other cards keep the faster first form;
  cards without 64-bit integer support, which had no MLAA, now get it too. If a driver still closes the game while
  compiling it, the next start leaves the MLAA out on that driver (the glow and motion blur still run, the PC screen
  greys the Anti-aliasing row) and a new driver tries again. The log names each post pass as it compiles
  (`building the MLAA pass`, `the MLAA pass: built in N ms`); `PS3RECOMP_MLAA_BUILD=1` builds it whatever happened
  before (patches 2086-2087). The log line `GPU MLAA on local ...: ran` now appears only when the MLAA itself ran;
  with it off or not built it says `not applied` and that the other post passes ran (patch 2088).
- The build no longer stops at "Preparing the game's data" when the install folder's path has accented letters
  (a letter with an accent or a cedilla in a folder name): it said the game was not the tested version (#130).
- A PC without a working Vulkan driver now gets a message that says so when the game starts. Before, the game ran
  on with no window and closed after about 45 seconds without a word (#131).
- On a CPU too old for the port, `Project Vekta.exe` says so at once. Before, the message could take 30 to 90
  seconds on the first start after the PC was switched on, with nothing on screen meanwhile (#133).
- The setup fits a 1280x800 screen at 150% display scale (Next and Cancel were under the taskbar), and its "Your
  game" page shows its three choices without a scroll bar at 125% and above (#135).
- At 125% display scale the setup's "Your game" page shows all four choices and the note under them without a
  scroll bar or a cut line, and the DLSS page shows its whole text and checkbox.
- Uninstalling removes the install folder again: a file the game writes at start (`flashMP3.pic`) and the empty
  folders the build left in `work\vfs` kept it there. Saves and settings stay, as before (#132).
- While the game loads, before its first frame, the window is now refreshed about 60 times a second instead of
  about 5,000, which kept a CPU core and the GPU busy for nothing.
- On Linux, stopping the game (SIGTERM, Ctrl+C or the launcher) now works when the game is frozen: after 2 s it
  quits anyway, and a second Ctrl+C ends it at once. Before, only a forced kill did.

## [0.6.0] - 2026-11-20 (pre-release)

### Added
- "Get it on" badges for RecompLauncher and Quiver Launcher in the README, the install page and the project page,
  linking to the port's page on each. The RecompLauncher badge is the one from its press kit, unchanged; the Quiver
  badge is text only, since Quiver has no press kit and its logo is a mark. The project page's install box also lost
  its outdated lines: it lists the setup program and the release folders, and what goes online.
- `KZ1HD.exe` carries a version: Explorer's Details tab shows Project Vekta and the release, and `KZ1HD --version`
  (Windows and Linux) prints it with the patch set and the ps3recomp commit it was built from. The same line opens
  every log, so a log says which build wrote it.
- `KZ1HD.exe` has a Windows manifest: it declares Windows 10/11 and the per-monitor DPI awareness the game already
  asked for at run time.
- One program to start in each release folder: `Project Vekta.exe` on Windows and the new `project-vekta` on Linux.
  With no arguments it plays, and before the first build it checks your files and builds first, asking nothing
  when RPCS3 and the game are in their usual places. It takes `--game`, `--eboot`, `--psarc`, `--rpcs3 [DIR]` (or
  `KZ_GAME`, `KZ_EBOOT`, `KZ_PSARC`), kept in `work/paths.env`, and `--prepare`, which checks and builds with no
  window or question and prints `progress` lines for a launcher. Each failure has its own exit code and fix text,
  one table for the game and the launcher (`port/kz1hd/kz_exit.h`, listed in docs/BUILDING.md). A missing Vulkan
  driver is named before the game starts.
- `recomplauncher.json` at the top of the Windows and Linux folders, for launchers that read it (RecompLauncher):
  it names the game folder to ask for, the optional decrypted `EBOOT.elf`, the build step with its NVIDIA DLSS tick,
  the program to start, the saves, the logs and the exit codes. It is made from one source with the version stamped
  (`tools/release/recomplauncher.py`) and checked against a schema in the repository.
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md): what you see, what to do and what to attach, for each exit
  code; [docs/INSTALL.md](docs/INSTALL.md) has a section on installing through a game launcher, and
  [docs/dev/launchers.md](docs/dev/launchers.md) the contract for launcher developers. CONTRIBUTORS.md lists who
  helped.
- A CPU that is too old is named instead of crashing. The game is built for x86-64-v3 (AVX2, FMA, BMI2: Intel
  Haswell or AMD Excavator and later). On an older CPU it used to stop at once with an illegal-instruction crash. Now
  the game says which level it needs and which one the CPU has (a message box on Windows, the launcher's message, the
  log), and exits with code 75. The first run's check and the Windows setup's first page ask the same before the
  build: the first run stops there, and the setup asks whether to install anyway.
- The game checks that its `EBOOT.elf` is the one the build was made from (by size and SHA-256, in tens of
  milliseconds) before it starts. With another one (another version of the game, a file replaced after the build),
  it says so instead of running code that does not match, opens no window and exits with code 76; the launcher
  offers to rebuild. `KZ_EBOOT_CHECK=0` skips it.

### Changed
- No PS3 system software is needed any more. The music and the other MP3 streams are decoded by the port itself
  (minimp3, CC0) in place of the system software's MP3 decoder, which ran translated from your `dev_flash`; compared
  with it in Levels 1 and 4: the same frames, the same silences, samples within 50 dB SNR. The `flashMP3.pic` the game
  still asks for is a stand-in the port writes, with no code in it. The installers no longer ask for `dev_flash` or
  check its version; the RPCS3 route works with no firmware installed in RPCS3.
- The release folders keep their scripts in `scripts/`: `run.cmd`, `play.cmd` and the new `prepare.cmd` on Windows,
  `run.sh`, `play.sh` and `prepare.sh` on Linux, so that the launcher is the one program at the top (a launcher
  such as Quiver starts the one it finds there). An install over an earlier version removes the old `run.cmd` and
  `play.cmd`.
- The firmware's `libsre.prx` is no longer needed: the SPURS queue the game sends its compressed data requests
  through, which ran the firmware's own libsre code, is now in the port's runtime (ps3recomp patch 1022, checked
  against libsre on 46,000 random cases; after Project Pyrrhus patch 6003, MIT). The installers stop asking for it,
  and on the RPCS3 route your RPCS3 decrypts only the game's EBOOT. The lift no longer makes `work/fw`, and removes
  the one an earlier version made.

### Fixed
- The Linux folder builds the game again: `KZ1HD` called `mallinfo2`, which the folder's own toolchain (glibc 2.31)
  does not have, so its link stopped with "undefined symbol: mallinfo2". Builds with the system's compilers were
  not affected.
- NVIDIA DLSS is offered on Windows only in the release folders: NVIDIA's Linux library is built for GCC's C++
  library and does not link with the Linux folder's own toolchain, so a ticked DLSS stopped that build while
  compiling. The Linux folder now builds with AMD FSR 3.1 and says why; DLSS on Linux needs a build with the
  system's compilers (`tools/install.sh`).
- The number of build jobs can be capped for any way the build starts: `KZ_JOBS` in the environment (a launcher
  started with it included) and `--jobs N` on the prepare step (`scripts/prepare.sh`, `project-vekta --prepare`),
  which before took only the memory-based default. For a PC that gets too hot or switches off while compiling
  (docs/TROUBLESHOOTING.md).
- The Linux folder's first build no longer needs about 18 GB of memory: its bundled compiler took that much on one
  file of glslang (the shader compiler the build includes) at the usual optimisation. glslang is now built optimised
  for size, and the whole step peaks under 500 MB.

## [0.5.4] - 2026-11-20 (pre-release)

### Fixed
- "Use my RPCS3 install" on Windows: the RPCS3 the setup starts to decrypt the game gets only the Windows folders on
  its PATH. A PATH passed on by the program that opened the setup (a download manager in the report) could make RPCS3
  load that program's copy of `msvcp140.dll`, stop at its start-up check with a "Fatal Error" window and exit with 0
  without decrypting anything (#94). When RPCS3 stops at that check all the same, the setup now says so and names the
  DLL, instead of "RPCS3 did not make the file".

## [0.5.3] - 2026-11-19 (pre-release)

### Fixed
- The PlayStation Store copy of Killzone HD (NPUA80856) installs. Its `data_ps3.psarc.edat` is bound to the buyer's
  licence, which the port cannot open, so the first-run check stopped on it with "DIFFERENT" (#67). "Use my RPCS3
  install" now has your RPCS3 decrypt a copy of it too, with the licence (`.rap`) it already uses for the game, into
  `work/prep/data_ps3.psarc`: the same archive as the disc copy's, checked by its SHA-256. Without RPCS3, the check
  names the Store copy and says to use that route.
- Choosing Quit Game in the first seconds (as from the main menu right after the start) no longer shows "The game
  stopped right after it started": the launcher now takes the game's own quit line as the player's choice.

### Changed
- "Use my RPCS3 install" names, on the setup's build page, each file your RPCS3 is decrypting, and links instead
  of copying the game's files it decrypts when they are on the same drive as the port (no second 3 GB copy).

## [0.5.2] - 2026-11-18 (pre-release)

### Added
- Finding RPCS3 by hand: the setup's "Your game" page has a "Find RPCS3..." button, and `run.cmd`, `./run.sh` and
  `tools/install.sh` a fourth choice, "My RPCS3 is somewhere else", for an RPCS3 the automatic search did not find.
  The folder can be where `rpcs3.exe` is, RPCS3's config folder or the game folder RPCS3 installed; the setup keeps
  it for the next run (`/RPCS3=<dir>` gives it on the command line).

### Fixed
- The build works in an install folder with a space in its path (as `D:\Games\My Games\Project Vekta`): the
  force-included headers and the Windows toolchain's include and library folders are now quoted, where clang
  stopped with "no such file" on the part of the path after the space.
- "Use my RPCS3 install" finds a portable RPCS3 unzipped two folders down a drive or the home folder (as
  `D:\Games\PS3\rpcs3-...`), and a path anywhere inside RPCS3 (its `dev_hdd0\game\NPUA80856`, `dev_flash` or a
  file in them, or its game folder where `vfs.yml` keeps it outside RPCS3) now counts as pointing at that RPCS3.
- The first run (`run.cmd`, `./run.sh`, `tools/install.sh`) offers "Use my RPCS3 install" again after a failed check
  when the paths came from an earlier install or point into RPCS3, and takes `EBOOT.elf`, `data_ps3.psarc` or
  `libsre.prx` from a folder given for them. The check now says what a folder given for a file is (the installed
  game's folder holds only the encrypted `EBOOT.BIN` and `.edat`; a folder that is not `dev_flash`) instead of
  "nothing at", and how to go on.

### Changed
- The FFmpeg the Windows and Linux builds download is now served from this repository's own release
  (`deps-ffmpeg-n9.0.2-57-gd838f9f9ae`, BtbN's autobuild-2026-11-16-15-29 byte for byte, same SHA-256 pins), with
  FFmpeg's source for that build beside it, so a removed upstream build can no longer break a release as it did
  0.5.0. A new `deps-mirror` workflow publishes a re-pin ([docs/dev/deps-mirror.md](docs/dev/deps-mirror.md)).

## [0.5.1] - 2026-11-17 (pre-release)

### Added
- "Show me how" in the installers: the setup's "Your game" page, `run.cmd`, `./run.sh` and `tools/install.sh` now
  offer three choices, "Use my RPCS3 install", "I have the files ready" and "Show me how", which lists the steps to
  get the game and the firmware into RPCS3 and asks again. Without RPCS3 the scripts say why it cannot be used.
- The decrypted `data_ps3.psarc` is no longer needed: without it the port reads the installed game's own
  `USRDIR/data_ps3.psarc.edat`, as the package or RPCS3 installs it. After the build the install runs the game once
  without a window until the archive is open (about a minute; `tools/kzbuild.py data`), checks it and takes the movies
  out of it. The opened archive is kept in `work/edat-cache` (3.1 GB); nothing is written into the game folder. A
  decrypted `data_ps3.psarc` you already have keeps working as before.
- Use your RPCS3 install: when RPCS3 has Killzone HD (NPUA80856) and the PS3 firmware installed, `tools/install.sh`
  and the zip's `run.cmd` find them and offer to use them (`firstrun.py --rpcs3 [DIR]` without asking). Your RPCS3
  then decrypts copies of the game's `EBOOT.BIN` and the firmware's `libsre.sprx` into `work/prep`, each checked by
  SHA-256, and no file needs preparing by hand. RPCS3's settings for that run are kept in `work/prep`; nothing is
  written into the game's or RPCS3's folders. The setup program offers it on its new "Your game" page, which skips
  the file pages when it is chosen and says why when RPCS3 cannot be used.
- The first run's check also looks at where the port is: a folder path with `[`, `]` or `;` (the build tools stop on
  them), a folder inside OneDrive (it locks the build's files) and a PC clock behind the port's files (the build
  would never end) each stop it with what to do. An encrypted `EBOOT.BIN` or `.sprx`, or the `.edat` given as the
  decrypted archive, is named as such. A port folder that was moved or renamed is built again instead of failing in
  CMake, and the saved paths that pointed inside it follow it.
- The PS3 system software version is checked where it is picked: RPCS3 with another firmware than 4.93, or a
  `dev_flash` of another version on the setup's firmware page or in the first run's check, is refused with the
  version found and how to install 4.93, instead of a later "different file" on libsre.
- With less than 8 GB of free memory the build runs at a lower priority, so the PC stays usable while it compiles.
  `firstrun.py --cleanup` (also with `tools/install.sh` and `run.cmd`) removes, after a good build, what no later build
  reads: the toolchain's downloaded archives and the Windows libraries' build folder.
- The setup's "Portable" choice can be changed after the install: `play.cmd --move-data portable` or `--move-data
  appdata` moves the saves and settings and remembers it; nothing moves when the other folder already has some.
- A new-version check, off by default: once turned on (`KZ_VERSION_CHECK=1`, or `tools/release/version_check.py
  --enable`), the launcher asks GitHub for the latest release at most once a day and names a newer one. It sends
  nothing about you and downloads nothing (README, "What goes online").
- The game window has the project's icon, in its title bar and in the taskbar (Windows, Linux on X11). On Wayland the
  icon comes from the applications-menu entry `tools/install.sh` adds, which the window now matches (app id and
  window class `project-vekta`).
- 4:3 and 16:10 screens: the picture now fills the window instead of showing 16:9 with bars. The world's view is the
  game's own 4:3 one (its vertical FOV is 100 divided by the aspect: 75 degrees at 4:3, 62.5 at 16:10; 16:9 and
  wider unchanged), the HUD sits in the corners, menus and movies stay 16:9 with bars above and below.
- An "Aspect Ratio" row on the PC page (`aspect` in `kz1hd_pc.ini`: auto, 4:3, 16:10, 16:9, 21:9, 32:9): the
  picture at that ratio whatever the window's, with bars, and the menus and movies inside that box; applies on the
  next start.
- Crosshair Size in the PC settings: a slider for the weapon crosshair alone, from half to one and a half times the
  game's size (the middle of the slider is the game's), applied at once. It changes the crosshair's pieces, not where
  the game puts them, keeps them on whole pixels of the window so they stay sharp, and is the same share of the
  screen's height at any resolution and aspect. HUD Size no longer changes the crosshair. Original preset: the game's
  size (`crosshair_size` in `kz1hd_pc.ini`).
- Post-processing settings on the PC page, applied at once: Anti-aliasing (the game's own MLAA, or off), and
  Motion Blur, Film Grain and Glow from 0 % to 100 % in steps of 10 (`antialiasing`, `motion_blur`, `film_grain`,
  `glow` in `kz1hd_pc.ini`). 100 % is the game's own effect, unchanged; lower values scale the strength the game draws
  the effect with. The Original (PS3) preset sets them all to the game's. An older `motion_blur = on | off` reads as
  100 / 0. Colour grading stays the game's.
- Developer tools for performance work ([docs/dev/perf-bench.md](docs/dev/perf-bench.md),
  [docs/dev/performance.md](docs/dev/performance.md)): `KZ_ROUTE_REBASE` writes a route replay out as a route of the
  current build, so that later replays follow it exactly; `tools/perf/ab.sh` compares two builds in alternating runs
  on a route and reports the paired difference; ps3recomp patch 3034 (a guest store journal, built only with
  `-DKZ_STORE_JOURNAL=ON`) lets `KZ_NATIVE_VERIFY` check native functions with wide effects against their lifted
  bodies. Off unless used; the game itself is unchanged.
- Graphics debugging ([docs/dev/testing.md](docs/dev/testing.md), [docs/dev/frame-map.md](docs/dev/frame-map.md)):
  `PS3RECOMP_VK_VALIDATION=1` runs the game with the Vulkan validation layer and writes its messages to the log, each
  kind a few times and then as counts, with a total per kind at quit; under RenderDoc (`KZ_RENDERDOC=1 tools/play.sh`
  on Linux) F12 also takes a RenderDoc capture, in which every pass of the frame is named by what it draws into. Off
  unless used; the game itself is unchanged.
- A page for players, [docs/INSTALL.md](docs/INSTALL.md): numbered steps for the Windows setup program, the
  Windows zip and the Linux folder, with what each step asks and shows (after Project Helghast's install page).

### Changed
- Less CPU for the same frames: the draw engine keeps the converted vertices of draws the game repeats unchanged
  (about 70 % of them) in GPU memory instead of converting them again every frame. On the Level 7 and Level 1 test
  routes the RSX thread uses 0.5-0.6 ms less per frame (about 13-15 %), the whole game about 4-7 % less; frame
  rates the same. `PS3RECOMP_ENG_VCACHE=0` turns it off (after ps3recomp pull request #718).
- `tools/pgo.sh` (optional profile-guided build): it makes its own play folder (`work/vfs-test`) from `work/vfs`
  instead of failing on a fresh clone, ends with a check that the profile matches the lifted code (a stale profile
  was silently ignored), shows a failing step's log instead of hiding it, and can train on recorded routes
  (`KZ_PGO_ROUTES`). An instrumented build now writes its profile when the game quits, so a route replay that ends
  on its own leaves one. Measured gain on ps3recomp v0.19.0: about +2 % average fps with the default play, about
  +4 % trained on combat routes ([docs/BUILDING.md](docs/BUILDING.md)).

- Less CPU while the game waits for its next frame: at the default 60 fps the main thread spun through the wait and
  stayed about 99 % busy; it now sleeps until shortly before the next tick of the game clock and takes the tick
  exactly as before, about half a core less (`KZ_FRAME_WAIT_SPIN=1` goes back to spinning). The SPURS scheduler now
  runs only the work the game asked for, without probing idle SPUs, which used 4.6 to 6 % less CPU for the whole game
  on the Level 7 and Level 1 test routes with the same frame rates (`PS3_SPURS_WANTED=0` goes back to the old way;
  after Project Helghast's patch 1074) ([docs/dev/performance.md](docs/dev/performance.md)).
- Release notes: from 0.5.0 they start with how to install, the downloads and a link to the install page
  ([docs/INSTALL.md](docs/INSTALL.md)), before what is new; until 0.4.0 that paragraph came last
  (`tools/release/release_notes.py`). The Windows setup's line now says it asks for the files and builds in the
  wizard, as it does.

### Fixed
- The release files build again: the FFmpeg the Windows and Linux folders bundle is now taken from BtbN's
  autobuild-2026-11-16-15-29 (FFmpeg 9.0, n9.0.2-57-gd838f9f9ae); the earlier build had been removed, so 0.5.0 was
  tagged but never released. 0.5.1 is that release.
- After a check that found a file of the wrong kind (`WRONG`), `run.cmd` and `tools/install.sh` asked for every file
  again instead of only that one.
- Resolution on a display with many modes (Windows at 3440x1440): the Resolution row offers at most 16 sizes, and the
  one saved in `kz1hd_pc.ini` could fall off the end of the list. The row then showed the largest size while the
  window and the fullscreen mode stayed at the saved one (1280x720 by default), and choosing the size the row already
  showed changed nothing. The saved size is now always in the list. Borderless was not affected.
- Anti-aliasing at any resolution: the game's MLAA, its glow and the sprint motion blur only ran when the frame was
  drawn at exactly 1280x720. With the internal resolution scale, or the default fill to a window of any other size,
  none of the three ran and the picture had no anti-aliasing at all. They now run at the size the frame is drawn
  (ps3recomp patch 2080), with the same rules as the game's MLAA; at 1280x720 the result is unchanged.
- PC page: a row that depends on another is greyed out while that one makes it do nothing, and follows it at once:
  Resolution in borderless (the desktop's size), Aspect Ratio and HUD Position with Widescreen off, FSR Sharpness
  unless Upscaling is AMD FSR 1, Anti-aliasing while FSR 3.1 or DLSS runs (they replace the MLAA), NVIDIA Reflex
  without an NVIDIA driver that has it. A greyed row is skipped and keeps its value, with the pad and the mouse.
- PC page: the Original (PS3) preset now also sets the weapon's field of view to the game's and the temporal upscaler
  off; before, a wider weapon FOV or FSR 3.1 / DLSS stayed on after choosing it.
- PC page with the mouse: holding the button after clicking a value no longer changes the selected row once more.
- PC page: Display Mode and Resolution say "(detail on restart)": the window changes at once, but the frame is drawn
  at the new size only from the next start (until then the old size is scaled to the window).
- Borderless and fullscreen at Windows' display scaling above 100 %: the program did not tell Windows it handles DPI
  itself, so at 150 % a 1920×1200 display gave a 1280×800 picture, stretched (issue #18). It now asks for
  per-monitor DPI awareness, so the window, the swapchain and the PC page's display sizes are in real pixels
  (`SDL_WINDOWS_DPI_AWARENESS` in the environment overrides it).
- The glow of emissive effects (lights, an engine's exhaust; measured in the last level's docking bay) now shows: a
  depth buffer read as a colour texture now carries its stencil, which the game's glow uses as its mask, and the glow
  (until now only on the slow `KZ_MLAA=spu` path) runs on the GPU after the edge smoothing, equal to the PS3's chain on
  every pixel. `KZ_GLOW=<0-100>` sets its strength for tests (100, the game's, by default).
- Reservations: after many thread starts a thread could stop being told when another one broke its
  reservation (ps3recomp patch 3037, after upstream pull request #758).
- Scripted events at 60 and 144 fps: the level scripts' update ran once per frame, so above 30 fps everything they
  count in updates ran 2 to 5 times too fast. In the last level the platform ride to the main station took about
  12 s instead of about 49 s, the story events timed in seconds fell behind it and the section never ended. The
  update now runs 30 times per second of game time, as on the PS3, at every frame rate, and also on any frame with
  script messages waiting (area triggers, finished dialogue), which the game drops after the update
  (`KZ_SCRIPT_EVERY_FRAME=1` goes back to the old way). Objects a script moves step by step, such as that platform,
  slide a little every frame instead of jumping 30 times a second, which also made the voices of the characters
  riding it sound robotic (`KZ_SCRIPT_SMOOTH=0` turns the sliding off).
- Vulkan: a start without DLSS or FSR 3.1 after one with them no longer builds the upscaler's pipelines ahead, which
  the Vulkan validation layer reported as an error (`VUID-VkPipelineColorBlendStateCreateInfo-pAttachments-00605`);
  `independentBlend` is now on whenever the GPU has it (patch 2061).
- Windows, `run.cmd`: the `dev_flash` folder it offers was a Linux path (`~/.config/rpcs3/dev_flash`). RPCS3 keeps
  `dev_flash` in its own folder, beside `rpcs3.exe`, so on Windows the default is now `Game\dev_flash` in the
  install folder, as for the other files, and the question says where RPCS3 keeps it.
- `tools/check-game-files.py`: a required file that is not the tested version said "it may still work" on the line
  before the check stopped on it. It now says the check stops there; an optional file (the trophy set,
  `flashMP3.pic`) still only gets its line ([docs/GETTING-FILES.md](docs/GETTING-FILES.md)).
- [docs/BUILDING.md](docs/BUILDING.md) said building on Windows was not supported yet; the setup program and the zip
  have built the port on Windows since 0.2.0. It now says so, and that the page is for building from a clone.
- [docs/requirements.md](docs/requirements.md): the disk space is now measured instead of "a few GB": beside the
  4 GB of game files, about 2.4 GB on Windows (and 3.2 GB more where links cannot be made, for copies of the EBOOT
  and the archive) and about 1.9 GB on Linux.

## [0.4.0] - 2026-11-09 (pre-release)

### Added
- Developer switches for testing ([docs/dev/testing.md](docs/dev/testing.md)): `KZ_DEBUG_GOD=1` keeps the game's own
  God mode on, `KZ_DEBUG_GIVE` gives the player weapons and grenades once per level through the game's own
  `PLAYER:AddWeapon`, and `KZ_PROF=key,<seconds>,<file>` records a CPU profile each time F11 is pressed in the game's
  window. All are off unless set.

### Changed
- Field of view: the PC page's Field of View row is now the horizontal FOV at 16:9, 70 to 120 degrees (the game's
  is 87), with a second row, Weapon Field of View, for the first-person weapon; a wider window still shows more at
  the sides. A setting from an older version (vertical) is carried over.
- ps3recomp moved from v0.18.0 to v0.19.0: its SPURS, GCM, lv2 and file system fixes (81 pull requests). The patch
  series was re-applied: 1006 dropped (now upstream), 1017 smaller, 0006 to 0008 new; the Vulkan backend stays the
  port's. Levels 1 to 8 replay to their end; speed the same or better (levels 3, 4 and 8 faster)
  ([docs/dev/ps3recomp-v019-migration.md](docs/dev/ps3recomp-v019-migration.md)).

### Fixed
- Installing over an earlier version no longer fails at the link with undefined symbols (seen from the 0.3.1 test
  build to 0.4.0's: `ppu_thread_register_main_priority`, `ppu_thread_set_main_stack`, issue #18). The setup program
  and the release archives give every source file one fixed date, older than the objects the earlier build left, so
  Ninja took those objects as up to date and kept the earlier version's code; removing only CMake's cache did not
  change that. A build folder made from another version or patch set is now emptied and compiled again in full
  (`firstrun.py`). Workaround for an install that already failed: delete `work\build-win` (Linux folder:
  `work/build`) in the install folder and run `run.cmd` (`run.sh`) again.
- Ultrawide and wide FOV: the sky's fog band (Level 6) is no longer cut off at the screen's sides with hard grey
  edges: the sky camera's near plane now comes closer for a view wider than the game's.
- Ultrawide: the first-person weapon is no longer drawn half as large again as on a 16:9 screen (its FOV came
  from the camera's aspect, which the port widens).
- The field of view setting widens the world: before, it reached only the sky's camera, so the world stayed at the
  game's FOV and the sky and far mountains slid against it when turning.
- The pause menu's items no longer come back empty after opening one of its screens (Audio, Controls...) and
  going back: the PC item's list is made again with the game's own text format.
- VICTORY with the mouse: the statistics no longer darken under the pointer (the game keeps that list
  inactive), and Quit and Continue can be pointed at and clicked (also FAILED's Retry and Quit).
- Button prompts no longer turn back into PlayStation glyphs after a while (picking up and swapping weapons): the
  game reloads its button atlas over the same memory, and that copy now gets the player's glyphs again (patch 2060).
- Ultrawide: Rico's grenade icons stay next to his M224-A3's ammo panel instead of near the middle of the screen.
- The background of the VICTORY, FAILED and pause screens no longer turns into green static after a few levels in a
  long session: the game copies the frame into the screen's background texture when the screen opens, and with the
  MLAA on the GPU (the default) that copy was dropped, so the texture showed whatever a later level had left in that
  memory (patch 2059).
- The main menu no longer stays black after quitting from the pause menu late in a long session: every movie
  leaked one of cellAudio's 8 notify slots, so the 8th movie of a session could not start its sound and never
  played, and the menu waited for it behind its fade (patch 3033).
- Widescreen: the picture no longer shrinks to 16:9 with bars and stretches back during gameplay. A frame that took
  over 200 ms (a hitch) counted as a 2D screen; now a 2D screen must also keep showing frames without a 3D picture.
- Long sessions no longer slow down to about 70 fps from the fifth or sixth level on: the PC menu's Lua script was
  compiled again at every script call in each new Lua state once 16 states had been seen (a level makes two to five).
  It is now given to each state once (8 levels in a row: 68 to 90 fps before, 140 to 145 after).
- Black blocks over the menus and movies whenever the frame has bars (a 16:10 window or borderless display; AMD,
  issue #17): the window's present cleared the bars and copied the frame with no barrier between them, so the
  clear could land over the frame (patch 2053).
- Windows: a fullscreen window that loses the focus no longer goes headless ("the swapchain could not be
  recreated", issue #17): while minimized the window shows nothing, and the picture comes back when it is restored
  (patch 2054). Any other swapchain that cannot be recreated no longer closes the window either: the frames are
  skipped and the next presents try again, and the swapchain is also recreated after Alt+Enter, a restore or a move
  to another display at the same size (patch 2057, after Project Helghast and Project Pyrrhus on D3D12).
- Windows: `PS3_GCM_MAX_QUEUED_FLIPS` works. Its wait ended at once on Windows, so with V-Sync (FIFO, the only mode
  some AMD drivers offer) the menus and the opening movies ran 400 to 650 frames (3 to 4 s) ahead of the screen:
  slow menu input and stutter (issue #18). The Windows build under Wine now stays at 2 frames ahead (patch 2055).
  Between its checks the wait naps 100 us on a high-resolution timer, as on Linux, instead of `Sleep(1)` (at least
  1 ms), which saw each flip up to a millisecond late (patch 2058, after sp00nznet/ps3recomp#628).
- Windows: LV2 145 (`sys_time_get_current_time`) returns the wall clock, not the time since the PC started (it read
  January 1970); the Linux build was right (patch 3032). The game's own dates come through `cellRtc`, which was
  already right, so no effect in play is known. Found by Project Pyrrhus (issue #27, after its patch 6057).
- An update over an older install can no longer run the older build's translated shaders: the shader cache on disk
  (`PS3RECOMP_VK_CACHE`, default `~/.cache/ps3recomp-vk`) was keyed by the program and a version number bumped by
  hand, so a build whose shader translator or glslang changed without the bump read the older SPIR-V as its own. Its
  files and pipeline list are now keyed by the translator's id, a hash of its sources and the glslang version; the
  first start after such an update builds the cache again (patch 2056). Not seen in this port; Project Pyrrhus lost
  its sight's reticle that way (its issue #25, fixed by its patch 6047).

## [0.3.0] - 2026-11-05 (pre-release)

### Added
- Temporal upscalers on Linux and Windows (ENHANCEMENT, off by default): AMD FSR 3.1 and NVIDIA DLSS Super
  Resolution and DLAA, chosen on the PC page ("Temporal Upscaler (on restart)") or with `PS3RECOMP_TEMPORAL`, with the
  camera jittered and per-object motion vectors; the HUD is drawn at the output resolution (patches 2045 to 2052,
  [docs/dev/upscalers.md](docs/dev/upscalers.md)). FSR 3.1 is in every build, from the FidelityFX SDK's files
  vendored in `third_party/fidelityfx-fsr3/`. DLSS is downloaded from NVIDIA on your machine only if you accept
  NVIDIA's DLSS SDK licence: when `tools/install.sh` or `run.cmd` asks (`--dlss accept|decline`), or with the Windows
  setup's "Download NVIDIA DLSS" box, unticked by default; no release carries NVIDIA's files.
- The sprint motion blur runs on the GPU (patch 2043), also over an upscaled image (patch 2048).
- Button prompts: Kenney's Input Prompts (CC0) in the game's own finish, and pad pictures of our own for Xbox,
  Switch Pro and keyboard on the Controls screen, by the pad last touched (patch 4013).
- The pipelines a run used are listed and built ahead on worker threads at the next start (patch 2044).
- Developer tools: Tracy zones (patch 3029), frame-time and per-thread CPU measurement (`perf.cpp`, `tools/perf/`),
  recorded input routes replayed with the sound on the route's clock (`route.cpp`, patch 3028), opt-in guest write
  tracking (patch 3031), and the motion blur harness (`tools/mb_harness/`).
- The Windows setup program asks for your files on pages of its own (the game folder, the decrypted EBOOT, archive
  and libsre, and `dev_flash` for the music), checks their kind and size before copying anything, and builds the port
  in the wizard with a progress bar and a Stop button; when the build stops it says why and opens the log. Silent
  installs take the files as switches (`/GAME=` and the others). After Project Helghast's and Project Pyrrhus's
  setup programs (MIT). `release.yml` installs it on the Windows runner with stand-ins for the files
  (`tools/release/fake_game_files.py`) and checks that the build runs and stops at the check.
- Start menu entries "Verify and rebuild" (checks the installed files, then your game files, and rebuilds what
  changed), "Open saves folder" and "Make a support package" (a zip of the logs and settings for a bug report, without
  your user name, saves or game files). After Project Helghast's (MIT).
- The setup refuses install folders the build cannot use (`[ ] ;` in the path, OneDrive, system and profile
  folders), also for silent installs. Installing over an earlier version replaces the payload's folders whole, so
  nothing stale is left, and keeps the build, the game folder and the saves. The uninstaller asks whether to delete
  the saves and settings (default No).
- The setup program is dark, with side and header images for every screen scale and its own setup and uninstall
  icons (`tools/release/installer_art.py`).
- The Linux release folder (`tools/release/assemble_payload.py --platform linux --tar`): the port's sources, the
  patched ps3recomp and a pinned toolchain (Zig 0.17.0 as the C and C++ compiler, CMake, Ninja, SDL2, zlib, glslang,
  the Vulkan headers and FFmpeg 9's libraries), so a player needs only the usual desktop libraries (Python 3.10 or
  newer, glibc 2.31 or newer, SDL2, a Vulkan driver). `run.sh` asks for your files and builds there, `play.sh` starts
  the game. The binaries target glibc 2.31 (`port/cmake/zig-linux.cmake`, `tools/release/zig/`,
  `tools/release/build_linux_deps.py`); `KZ_LINUX_TOOLCHAIN=pinned` selects that toolchain in a source checkout too.
- Releases after 0.2.0 carry that folder as `project-vekta-X.Y.Z-linux.tar.gz`: `.github/workflows/release.yml`
  builds it and checks it in a Debian 11 container with no compiler (`tools/release/check_linux_folder.sh`).

### Changed
- The lifted PPU functions take their context as `__restrict` (patch 3030).
- A copy the setup program installed keeps its saves and settings in `%APPDATA%\Project Vekta`, so a new install or
  an uninstall leaves them alone; the setup's "Portable" option keeps them in the install folder instead. Saves an
  earlier version left in the install folder move there on the next start.

### Fixed
- Windows: the launcher stopped the game the moment it started whenever the last session's log (`work\play.log`)
  ended with its window being closed: it read that old log before the new game had emptied it. An install over an
  earlier version kept that log, so the game never opened until the old version was uninstalled; any start after a
  session closed by its window could hit it too. The launcher now empties the log before it starts the game.
- Installing over an earlier version: on a tester's Windows machine the game started and closed again at once, with
  nothing on screen, until the old version was uninstalled (its log went with the uninstall). The lift now starts
  from empty output folders, so no source an earlier version lifted is compiled in; the build now configures CMake afresh when the build folder was made from another
  version or patch set (`firstrun.py`); the launcher rebuilds before playing when the build there is not the one the
  installed files make (another version, patch set or DLSS choice, as when the setup's build was skipped or stopped);
  and a game that stops within 20 seconds of starting gets a message with the end of its log instead of silence.
- The Linux folder's build no longer stops at the compile step with "unknown CPU: 'x86'": its Zig wrappers spell
  the port's `-march=x86-64-v3` the way Zig names CPUs (`x86_64_v3`).
- The Linux folder's link no longer fails on `mallinfo2` (glibc 2.33; the folder targets 2.31): the stats line's
  heap count looks it up at run time and falls back to `mallinfo`.
- The limit of flips the game may queue ahead of the screen (`PS3_GCM_MAX_QUEUED_FLIPS`, default 2) no longer drifts:
  each flip done at once, instead of queued in the command buffer, loosened it by one for good (patch 2040). The
  `queued` value in the `[kz-stats]` lines stays at the real count.
- Windows: a controller that was detected but gave no input (seen on a OneXPlayer X2 Mini Pro's built-in Xbox-style
  pad, issue #19) works without setting `SDL_JOYSTICK_RAWINPUT=0` by hand: the port turns SDL's Raw Input joystick
  driver off (patch 4012). Setting `SDL_JOYSTICK_RAWINPUT=1` brings it back.
- GitHub shows the licence as MIT again (it read "Other", issue #27): `LICENSE` holds the MIT text alone, and the
  note that it covers only the port, not the game, moved to `NOTICE.md` and the README. Same terms as before.

## [0.2.0] - 2026-11-01 (pre-release)

### Added
- The Windows release folder (`tools/release/assemble_payload.py`): the port's sources, the patched ps3recomp and the
  pinned Windows toolchain, with no Git or MSYS needed. `run.cmd` asks for your files and builds `KZ1HD.exe` there,
  and `play.cmd` starts it (`tools/release/launch.py`).
- The Windows setup program (`installer/vekta.iss`, Inno Setup, per-user install) and the launcher `Project Vekta.exe`
  with the project's icon, which builds on its first start and then plays (`tools/release/build_launcher.py`,
  `build_setup.py`).
- Releases carry the Windows setup program and the Windows folder as a zip beside the source archive, each with a
  `.sha256`. `.github/workflows/release.yml` builds both from the tag: the folder on Linux, the setup program on
  Windows, where it is also installed, checked against the folder's `manifest.json` and uninstalled
  (`tools/release/check_install.py`); `tools/release/release_check.py` checks the five files.
- The build steps are one Python tool, `tools/kzbuild.py` (`patch`, `lift`, `vfs`, `build`), so the same code builds
  on Windows with the pinned toolchain; `tools/ps3recomp-patched.sh`, `tools/lift.sh`, `tools/setup-vfs.sh`,
  `tools/build.sh` and `tools/build-win.sh` run it and their output is unchanged. Where links cannot be made the game
  folder gets copies of the EBOOT and the archive.
- The Windows build's toolchain is pinned in the repository (`tools/release/toolchain.json`): llvm-mingw, SDL2, zlib,
  glslang, the Vulkan headers and FFmpeg 9 (its DLLs go beside the exe for the movies), fetched and checked by SHA-256 (`tools/release/fetch_toolchain.py`), zlib and
  glslang built with that compiler (`tools/release/build_win_deps.py`); `tools/build-win.sh` uses it, so the cross
  build needs no MinGW packages (`KZ_WIN_TOOLCHAIN=system` keeps the old route). The Windows setup program
  carries the same pins.
- An applications-menu entry with the project's own icon (`assets/icon.svg`): `tools/install.sh` offers it after a
  build (`firstrun.py --desktop`, `--remove-desktop`).
- `tools/install.sh`: one command asks where your files are, checks them, then patches, lifts and builds with one
  progress bar, and keeps the paths in `work/paths.env` for every script (`tools/release/firstrun.py`, after Project
  Pyrrhus's and Project Helghast's first-run builder); a stopped or failed run resumes at that step.
- `KZ_JOBS` sets the lift's and the compile's parallel jobs (the installer picks it from free memory).

### Fixed
- `tools/play.sh` names the missing step when there is no `work/vfs` or no build yet.

## [0.1.0] - 2026-10-31 (pre-release)

### Added
- The game's own MLAA anti-aliasing, reimplemented as a GPU compute pass equal to the SPU code (patches 2035 to 2037,
  `KZ_MLAA=gpu|spu|off`); the first frame no longer waits for the driver to compile it.
- NVIDIA Reflex (Off, On, On + Boost) on the PC page, through `VK_NV_low_latency2` (patch 2038).
- In-game key capture for remapping screens (patch 4011).
- `tools/wine-test.sh` runs the Windows build under Wine or Proton for a minute and says whether it held its frame
  rate; it passed at 144 fps under both on the maintainer's machine.
- `tools/mlaa_harness` and `tools/mlaa_probe`: the lifted MLAA jobs run outside the game, test patterns and checks.
- Releases: `VERSION` holds the one version string; `tools/release/bump_version.py` moves it everywhere and turns
  this section into the release's entry; a pushed tag builds a reproducible source archive (the tree with ps3recomp
  at its pinned commit) and opens a draft pre-release with notes from this file and SHA-256 sums
  ([docs/RELEASE-CRITERIA.md](docs/RELEASE-CRITERIA.md)).

### Changed
- The project page is generated whole from the repository (the feature table, the screenshots, this changelog,
  the requirements and the patch series) and laid out like the Killzone 2 and Killzone 3 ports' pages;
  `docs/FEATURES.md` gains a section on the port itself (builds, frame rate, installer).

### Fixed
- `tools/release/bump_version.py` leaves an empty `## [Unreleased]` above the entry it releases, and an empty entry is
  not news on the project page.
- `tools/ps3recomp-patched.sh` also works in an unpacked source archive, where there is no git checkout.
- An SPU write into a GPU-mapped range that overlaps one already unmapped is seen as GPU-mapped again (patch 2039),
  and the SPU poison-write diagnostic works with `SPU_POISON_DMA_WATCH` (patch 1019); both found by ps3recomp's own
  tests, which now run on the patched tree in CI (patch 0004).
- An SPU that reserves a line while another SPU's plain write to it is being copied now loses the reservation at once,
  not at the next 10 ms poll (patch 1020).

## [First public tree] - 2026-10-30

### Added
- The port of Killzone HD (NPUA80856) on ps3recomp v0.18.0 with 93 patches, built on Linux, and on Linux for Windows.
- Scripts that build it from the player's own files with no fixed paths (`tools/`), a checker for those files, and
  the function seeds of the lift as a table (`re/function_seeds.txt`).
- PC features: the in-game PC page (display, resolution, internal scale, V-Sync, frame-rate limit 30/60/144, FSR 1,
  anisotropic filtering, widescreen, field of view, HUD, presets, controllers, mouse, sound output, language, skip
  intro), direct mouse look, mouse in menus, remappable keys, device-aware button prompts, local trophies.
- Documentation in English: README, getting files, building, how it works, features, known issues, roadmap, and the
  engineering notes in `docs/dev/`.

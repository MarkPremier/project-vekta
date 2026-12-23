# Known issues

Last checked 2026-12-23, for 0.9.0. Each item says what happens, where, and what to do about it today. Details for
developers are linked.

## Install

- **A few copies are not yet tried with real files (2026-12-23, not released).** Real installs passed with the US
  Trilogy disc's image (Windows and Linux), and on Windows with the European Store package and its `.rap`, the
  European disc and the game installed in RPCS3 (both editions). Not tried: a US Store package, a game folder copied
  from a PS3, an original encrypted disc image (one made from a decrypted image was refused as it should be) and the
  Flatpak RPCS3 on Linux. If a Store package fails, install it in your own RPCS3, then start again: it is found by
  itself. If the data step stops with exit code 79, give the decrypted `data_ps3.psarc` yourself.
- **The new install was not run on a Steam Deck (2026-12-23).** 0.9.0's install, with its one question, was run on
  Windows and on desktop Linux. No Steam Deck was at hand for this release, so neither Game Mode nor Desktop Mode was
  tried there. If it fails on yours, please send the newest `work/logs/firstrun-*.log`.

## Game

- **Frame-rate limits of 120, 165, 240 and Unlimited are experimental (2026-11-26).** They run the game clock at the
  limit (Unlimited: 1000 Hz, the finest the game's millisecond timer allows), as the 144 Hz mode does, so they share
  its weapon ghosting and shaking below. Above the limit the frame rate is the PC's, mostly the speed of one
  processor core: in Level 1 (2026-11-26, VADER, the maintainer's i7-11700K, the game on 4 cores, V-Sync off, 1280x720 window) 120
  held 119.9 fps (1 % low 86), 144 held 143.9 (111), 165 held 164.7 (115), 240 ran 174 (105) and Unlimited 183 (101),
  the game's main thread about 95 % busy from 165 up; the game clock kept real time within 0.1 % at every limit.
  Mouse look turns as at 60 at every limit (0.04365 degrees per count; flicks and slow sweeps injected in Level 1,
  within 1.7 % at 60, 144, 240 and Unlimited).
  A heavier place runs lower: in Level 1's opening battle on the same PC (2026-11-27, scripted input, no window)
  the 144 limit ran at 115 to 123 fps (the 0.7.0 build: 118 to 120 in the same run), 240 at 121 and Unlimited at 120,
  with the game clock exact at each.
  Reports of how they run on your machine are welcome. The default 60 is not affected.
- **First-person weapon "ghosting" and shaking on slow or busy processors (updated 2026-12-11).** In busy places
  (the concrete yard with the Helghast dropships in chapter 9, "Hidden Pasts", identified by the maintainer on
  2026-11-12), the whole first-person weapon could show the same pose two frames running while the world moved, or
  shake; the PS3's motion blur then doubles it. Reported at 144 Hz, and at 60 fps on a slow processor (report 5 in
  #121 is similar). A probable cause is addressed in 0.9.0, not yet confirmed by looking at the frames:
  the game rewrote the bone matrices while the previous frame's skinning jobs could still be waiting. In a replay of
  the yard on two cores at 60 fps, frames simulated with skinning still pending fell from about 7,500 to 3 to 7 of
  13,745, with the frame rate of 0.8.2; at 144 Hz about 1 % slower, less than the spread between runs (2026-12-11).
  A wait that reaches its 10 ms bound still lets one through (`KZ_SKIN_SYNC_US` sets the bound). Workarounds on
  0.8.2 and older: play at 60 Hz, or set `KZ_JM_SKIP_US=10` (about 15 % slower in Level 7). Details:
  [dev/weapon-skin-sync.md](dev/weapon-skin-sync.md).
- **First-person weapon shaking in the 144 Hz mode (2026-11-12).** In the same yard of chapter 9, "Hidden Pasts",
  looking towards the rock face and the crashed dropship, the first-person weapon shakes strongly while the character
  model looks right. Three F12 captures (3 frames each) show the weapon moving in uneven steps (for example about 0.20
  and then 0.04 units in two frames that follow each other) with every part moving together and no frame repeating the
  previous pose, so it is not the ghosting above; with motion blur a large step looks doubled. Seen with the main
  branch's build too, and the same with `PS3_SPURS_WANTED=0` and with `KZ_FRAME_WAIT_SPIN=1`: not caused by the SPURS
  default or the frame clock wait. Cause not known yet.
- **First-person weapon shaking at 60 fps on a slower PC (reported 2026-12-03).** A player with a Xeon E5-2690 v3
  and a GTX 1660 SUPER on Windows sees the first-person weapon shake and jump while walking at the 30 and 60 fps
  limits; turning in place is smooth ([#121](https://github.com/gustavomorinaga/project-vekta/issues/121), Report 9).
  Not yet checked on the maintainer's machines. The player's own test build that held the job manager longer
  (`KZ_JM_SKIP_US=50`) had no shake but ran at about 29 fps in busy scenes (their numbers). The skinning wait
  described in the "ghosting" entry above is in 0.9.0; the player has not tried it yet.
- **Uneven frames at the 30 fps limit up to 0.8.2 (2026-11-26; evened in 0.9.0).** In Level 1 with the frame-rate limit at 30, frames were shown
  17, 33 or 50 ms apart instead of an even 33 (p99 50.0 ms, 1 % low 20 fps, V-Sync off, headless; the same on the
  release branch before and after the 60 fps latency work; again on 2026-11-27, where about a quarter of the
  2-second stretches had a 50 ms frame). 60 fps is even. Workaround on those versions: play at 60. Cause (measured 2026-12-17, Level 1
  route, V-Sync off): the game frames on its own clock at exactly 30.000 Hz, while the port showed flips on a 59.94 Hz
  cadence (16683 us a tick), so every ~17 s the frames crossed a tick's edge and a run of them came out 17 and 50 ms
  apart (93.6 % of frames even). The PS3 itself likely beats the same way (inferred: a 59.94 Hz vblank against a
  30.000 Hz clock). From 0.9.0 the cadence at the 30 limit is twice the game clock, 60.000 Hz with no drift
  (`port/kz1hd/flip_lock30.h`; `KZ_FLIP_LOCK30=0` turns it off, and is needed with it for a `KZ_VBLANK_HZ` below 100
  to count at 30): a pacing change of the port's presentation, the game clock is untouched. Checked 2026-12-17 in
  Level 1 (5.5 min of play, V-Sync off; 2.5 min with V-Sync on): 99.6 % of frames even (99.2 % with V-Sync on)
  against 94.6 % (94.0 %) with `KZ_FLIP_LOCK30=0` in the same build, and no 17 s beat. The ticks move about 15 to 20
  times while a level loads and starts and once after a long frame (a new texture), logged as
  `[kz] flip cadence moves at 30 fps`; the title and menus keep their rate. Below 30 the moves come often, with
  pacing no worse than before (host simulation).
- **One crash when a rocket exploded in Level 11 (2026-11-11).** At 144 Hz in `11.SDDockingBay` the game closed
  once when a rocket launcher shot exploded: an SPU job's host stack was 8 bytes off alignment. Not seen again in two
  full plays of the chapter. If it happens, keep `play.log` and the core and play on with the stack tripwire build
  (`[stackwatch]` lines): [dev/spu-stack-misalignment.md](dev/spu-stack-misalignment.md).
- **The heap to watch in long sessions (2026-11-08, relabelled 2026-12-17).** Not a known fault: in a 41-minute
  session at 144 Hz (the end of Level 3 to the start of Level 5) the port's host malloc heap rose and fell with each
  level load, between 63 and 188 MB, and ended at its highest, 188 MB; earlier sessions that day ended at 164 to
  180 MB. It drops at several loads, so it is not a steady leak. Those figures are `heap=` in the `[kz-stats]` lines:
  the host allocator's bytes in use (malloc; on Windows the process's private bytes), not the game's own 184 MiB heap,
  which lives in guest memory and which malloc never counts. From 0.9.0 the same lines end with the game's heap:
  `gheap=` (bytes in use), `gtop=` (its top chunk, the untouched tail; blocks freed below it count in neither, so
  after leaving a level the two add up to far less than 184 MiB), `rumble=` (rumble slots, count/capacity) and
  `level=` (it keeps the last level's name in the menus). If a very long session ever crashes or stutters while a level loads,
  look at `gtop=` first: `KZ_STATS=1` (on in `tools/play.sh`) logs them every 2 s in `play.log`, and
  `tools/perf/frametimes.py heap play.log` makes a table per level. On 2026-12-17 the game's heap grew by about
  0.42 MiB with each Level 1 enter and quit (six cycles on an earlier build, 37.5 to 39.6 MiB in the menu); 94 to 95 %
  of it (measured on a later build) was the kerning lists of the fonts the game unloads, which the PS3 game never
  frees either. The port frees them now (`KZ_FONT_LEAK_FIX=0` turns that off), and six cycles stay at 37.0 MiB in the
  menu. The rest of the growth, about 19 KB a cycle in the graphics library's node pool, was measured before the fix;
  the menu figure is logged in 0.1 MiB steps (each cycle's value is a median), too coarse to show it after.
- **Multiplayer maps below 144 fps, and a wide field of view costs (2026-11-25).** Battlefields with the most bots
  (6 + 7, Team Deathmatch, 2560x1440, the CPU held at 4.0 GHz, two runs each): Canyon Crossing averages 108-110 fps,
  Delta Creek about 130, Park Terminal and Beachhead about 137, the other four 140-143. The limit is the game's main
  thread, not the GPU: Canyon Crossing sends about four times the draws of the light maps, and each costs the game's
  graphics library (PSGL) about 5 us. `field_of_view = 120` draws more of the map and costs 9-12 %: Canyon Crossing
  109 to 96 fps, Delta Creek 130 to 119 with six times as many stutters. For the smoothest play on a slower CPU, keep
  the field of view near 87. Figures and method: [dev/performance.md](dev/performance.md).
- **White and black blotches on some foliage (2026-11-09).** In Level 6 (after its midpoint movie), at 3440x1440
  with the field of view at 120, the palm leaves at the screen's far left showed white and black blotches instead of
  their edges, as if their alpha test or blending went wrong. Seen once in a player's screenshot; not yet
  investigated (whether it also happens at 16:9 and the game's FOV, and which draws). Low priority. To look into it:
  an F12 capture where it shows, and the leaves' draws in its `draws.txt` (blend, alpha test, texture format).
- **The levels are not yet each compared with reference footage** of the PS3 game. The whole campaign plays from
  start to end on Linux and on Windows (the maintainer, 2026-11-16), the start of level 11 (Hope) is lit as in RPCS3,
  and a checkpoint save works end to end (2026-11-17).
- **Slow memory growth** of about 0.24 MB per minute standing still in Level 1 (15 minutes, 2026-10-17). Not a
  problem in a play session.
- **Film grain fades out in chapter 1's fourth part** (`1.HQGrounds`, 2026-11-16). Not a fault of the port: the game
  takes its grain from 0.15 to 0 in about 30 seconds there, the same in RPCS3, so the PC page's Film Grain has nothing
  to scale. The glow likewise shows only where the game draws its source (some spots of Level 11).
- **Two players in split screen were checked with scripted input only (2026-11-26).** Game > Battlefields > Two
  Players ran on Linux with player 2 on a virtual controller (every mode and map, 37 of 37 cells), not yet with two
  people, a real second controller or on Windows. Taking player 2's controller out pauses the match; putting it back
  resumes it. While two play, AMD FSR 3.1 and NVIDIA DLSS rest and the picture is stretched from their render size,
  as with a lower Internal Resolution. Reports are welcome.
- **In split screen, player 2 often sees no bullet tracers, and old bullet marks past the game's limit fade faster
  (2026-12-17).** This is the game's own code, which the port does not change. The tracer draw (`func_001D39C0`)
  runs for the first view per frame whose frustum holds the tracers' bounding box, and then resets that box to a
  small one at the map's origin; whenever player 1's view draws them, player 2's view gets none unless it looks
  toward the map's origin, its own shots included. Bullet marks are held in `DecalInstance` objects, one per
  surface material and ammunition, updated for each view that sees them through drawable slot 5 0xC3AA8 (0xC3524,
  which builds new marks at 0xC2FD8 and fades at 0xBFB50). Only the oldest marks of an instance over 3 x its
  `Decal Threshold` vertices fade, and with no frame guard they fade about twice as fast when both views see that
  instance in the same frame; marks under the threshold never fade. The fade speed is inferred from the code, not
  measured. Found by reading the game's code and counting calls per frame in four Two Players runs and one one-player run (Linux, scripted
  input); not compared against RPCS3 or a PS3. A fix for split screen would be an opt-in enhancement.
- **The European edition is not yet played through (2026-11-25).** Every level of NPEA00418 and of the European
  disc loads and reaches play on Linux, the German and Italian menus were seen, and on Windows the setup built both
  and reached the menu (a virtual machine). A save was loaded back on a real Windows with the European disc on
  2026-12-23 (the next level stayed unlocked after a restart; 0.9.0's fix for #219). Not yet checked: play past each
  level's start, and its Dutch, French and Spanish ([dev/editions.md](dev/editions.md)).
- **Trophies (2026-11-27).** The notice, its sound and the Trophies page were checked on Linux only, not yet on
  Windows, and no trophy has yet been earned live with RecompLauncher itself (its channel was checked with a stand-in
  launcher). Without the game's trophy set (`TROPDIR` in the game folder, [GETTING-FILES.md](GETTING-FILES.md)),
  nothing is stored and the Trophies page says the set was not found. With a debug option or scripted input on,
  trophies are not stored, by design. The trophy for a Battlefields win in split screen needs Game > Battlefields >
  Two Players. The Trophies page shows no trophy pictures (the notice does), and importing the trophies earned in
  RPCS3 is not there yet ([ROADMAP.md](ROADMAP.md)).

## PC

- **144 fps is not steady.** The 144 Hz mode runs at about 131 to 134 fps in Level 1 and Level 7 on the maintainer's
  machine, limited by the game's main PPU thread ([dev/performance.md](dev/performance.md)).
- **The sprint motion blur is stretched outside 16:9** (2026-11-12): the game draws it for a 16:9 screen (its taps
  across are 16/9 of those down, `mb_ref.c`) on the anamorphic frame, so on 21:9 it reaches further at the sides and
  on 4:3 less far; on 4:3 that is what the PS3 showed in its own 4:3 mode on a 4:3 TV. Off with `motion_blur = off`.
- **Surround sound** (5.1, 7.1) was checked channel by channel, not yet heard on a real surround system.
- **KDE Plasma on Wayland: holding A, S or D opens the accent popup and the key stays held
  ([#240](https://github.com/gustavomorinaga/project-vekta/issues/240), reported 2026-12-17 on Fedora with Plasma
  6.7).** The window library starts text input with the window, so Plasma offers accented letters for a held key (W
  has none, so it works). The fix (the game says it takes no typed text) waits for the reporter's test and is not in
  0.9.0. Until then: start the game with `SDL_VIDEODRIVER=x11` (the reporter's own workaround), or turn off "When a
  key is held: show accented and similar characters" in Plasma's keyboard settings (not tried by the maintainer).
- **A Vulkan validation error after turning DLSS or FSR 3.1 off** (2026-11-09): the next start built the upscaler's
  pipelines ahead from the pipeline list on disk, on a device created without `independentBlend`, which the
  validation layer reports as `VUID-VkPipelineColorBlendStateCreateInfo-pAttachments-00605` (10 errors for a list of
  203 pipelines, 113 of them the upscaler's, from a Level 1 run with FSR 3.1). No picture fault was seen. Fixed after
  0.4.0 (patch 2061): the same start built the other 90 and the layer reported nothing; with FSR 3.1, all 203 and
  nothing reported.

## Windows

- **Windows, AMD RX 5000/6000: the game closed a few seconds into level 1 in 0.6.0 (#129).** AMD's Vulkan driver
  (26.10.1, RX 6600) closed the game while compiling the MLAA pass (the game's anti-aliasing as a GPU shader). A test
  build with a second form of that shader, without the 64-bit integers the driver choked on, played level 1 through
  on the same card with the MLAA on; since 0.7.0 that form is used on AMD's Windows driver. If a driver still
  closes the game in that compile, the next start leaves the MLAA out on it (the glow and motion blur stay). If it
  still happens to you, attach the support package to #129.
- **Windows with an Intel GPU: the 0.8.2 fix for the crash a short while into a level is not yet confirmed** by the
  player who reported it ([#208](https://github.com/gustavomorinaga/project-vekta/issues/208), checked 2026-12-11).
  If it still happens to you, attach the support package there.
- **Large black blocks over the frame whenever it has bars** (AMD Radeon 8060S, issue #17): the menus and the opening
  movie are partly covered in a 1280×800 window and in borderless 1920×1200 or 1920×1080 on a 1920×1200 desktop, and
  not in fullscreen 1920×1080. The present cleared the bars and copied the frame with no barrier between the two,
  which the Vulkan validation layer reports on any GPU (2026-11-07). Fixed in 0.4.0 (patch 2053), confirmed on that
  card in borderless 1920×1200 and a 1280×800 window with the 0.3.1 test build (2026-11-08). Workaround in 0.3.0:
  fullscreen at a 16:9 resolution.
- **Stutter in the opening movies and the menus, and slow menu input** (AMD Radeon 8060S, issue #18), while play
  itself holds 60 fps. With V-Sync (FIFO, the only present mode that driver offers) the menus ran 400 to 650 frames
  ahead of the screen, because `PS3_GCM_MAX_QUEUED_FLIPS`'s wait ended at once on Windows; reproduced with the Windows
  build under Wine (2026-11-07). Fixed in 0.4.0 (patch 2055; since patch 2058 the wait also naps 100 us between its
  checks instead of at least 1 ms), confirmed on that card with the 0.3.1 test build: smooth movies and menus,
  `queued` 0 to 1 (2026-11-08).
- **A fullscreen window that loses the focus goes headless** in 0.3.0 (issue #17): the game keeps running with no
  picture. Fixed in 0.4.0 (patch 2054): the picture came back after Alt+Tab on Windows 11 with an NVIDIA card
  (2026-11-07); since patch 2057 no failure to recreate the swapchain closes the window (the frames are skipped and
  the presents try again). Workaround in 0.3.0: borderless or a window.
- **A controller that is detected but gives no input** (a OneXPlayer X2 Mini Pro's built-in Xbox-style pad, issue
  #19). Fixed in 0.3.0 (patch 4012), not yet confirmed on that machine; in 0.2.0 set `SDL_JOYSTICK_RAWINPUT=0`
  before starting the game.
- **Borderless on Windows can be shown as exclusive fullscreen
  ([#246](https://github.com/gustavomorinaga/project-vekta/issues/246), reported 2026-12-23).** One player (RTX
  5090) sees the borderless window presented as "Hardware: Legacy Flip", and a Discord stream of the game freezes.
  The maintainer's PC (RTX 3070 Ti) does not show it (always "Composed: Flip"), so the cause is not proven. Which
  mode it gets is the graphics driver's choice; a candidate change is with the reporter and is not in 0.9.0.
- **The freeze in "Vekta Evacuates" with the limit at Unlimited in 0.8.2
  ([#246](https://github.com/gustavomorinaga/project-vekta/issues/246)) is not proven fixed.** Its reporter played
  the level three times, and then the whole game, on a test build of 0.9.0's code with no freeze; at 60 and 144 it
  never froze in 0.8.2. The maintainer never reproduced it (Linux, three 15-minute runs at Unlimited, 2026-12-19),
  so the cause is inferred: 0.9.0 no longer hands the post-process jobs to the job queue that was stuck
  (`KZ_POST_QUEUE=1` hands them over as before).
- **Slower under Wine and Proton:** about 100 fps in Level 7 against about 134 for the Linux build (144 Hz mode,
  2026-10-28). On a real Windows, a 7-minute session held 140 to 144 fps most of the time with drops to 100 to 120.
- **No MangoHUD row** on the PC page of the Windows exe (MangoHUD is a Linux Vulkan layer; under Proton use it from
  the Linux side).
- **The shader cache on Windows is new in 0.8.0.** The game keeps its compiled shaders and pipelines in the install's
  `work\vk-cache`, so a second run does not stutter where the first one compiled them; `play.log` names the folder in
  a `shader cache:` line. The maintainer ran it under Wine only for 0.8.0 (2026-11-27) and on real Windows for 0.9.0
  (2026-12-23); players have run it on real Windows since 0.8.0 (#121, #208). 0.8.2 changed when it is saved, after a crash in Intel's driver (#208); that fix is not
  yet confirmed by its reporter.
- **The first run after an update compiles some shaders again.** A new release that changes how shaders are
  translated (0.9.0 does, with ps3recomp v0.20.0) makes the old cache's vertex shaders unusable, so the first run
  after the update shows about one 105 ms hitch when a level starts and a 26 ms wait at boot; the pipelines already
  seen are kept. Measured on Linux with the cache of the release before (2026-12-23). Keeping vertex shaders across
  such an update is planned for 0.10.0.
- **Changing Internal Resolution while playing with NVIDIA DLSS was not run** (2026-11-26; no DLSS on the test
  machine): it takes the path checked with AMD FSR 3.1. Choosing DLSS in a game started without it still needs a
  restart, and its choices say so.
- **The setup program was tried on one real Windows** (the maintainer's, 2026-10-31: the first build took about four
  minutes, then the game held 60 fps; 0.3.0's installed over 0.2.0 there on 2026-11-06 and played; 0.5.0's test
  setup on 2026-11-16, and the whole campaign played there; 0.9.0's test setups on 2026-12-23, with the copies named
  under Install above), not yet on a clean Windows machine.
- **The port is built on the player's PC**, by the setup program or on the first start (5 to 30 minutes, longer
  on a hard disk, and 6 to 10 GB of free space, by the copy: [requirements.md](requirements.md)): the game is not
  shipped, so it cannot be prebuilt.

## Building

- Only the two tested EBOOTs work, the US edition's and the European edition's, both version 01.00: the lift has
  their addresses built in ([GETTING-FILES.md](GETTING-FILES.md)).
- On Windows the build runs only from the release folder or the setup program (`Project Vekta.exe`, `scripts\run.cmd`), not from a Git
  clone;
  macOS is not supported.

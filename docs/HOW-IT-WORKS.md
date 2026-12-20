# How it works

Project Vekta runs Killzone HD's own code on a PC. Nothing of the game's logic is rewritten by hand: the PS3
program is translated to C++ ahead of time, compiled for x64, and given a PC stand-in for everything around it
(the PS3's system software, its SPU scheduler and its GPU).

| Layer | On the PS3 | In the port |
|---|---|---|
| Game code (PPU, PowerPC) | about 23,400 functions in the EBOOT | lifted to C++ by ps3recomp's `ppu_lifter.py`, compiled with clang; a handful of hot functions reimplemented in `port/kz1hd/native_ppu/` |
| SPU programs | 3 SPU ELFs, the WWS job manager's policy module and 11 job modules, plus the system software's MP3 decoder | lifted to C by ps3recomp's SPU tools; SPURS workloads run on host threads; some job loops reimplemented in `port/kz1hd/native/`; the MP3 decoder's call answered by minimp3 (`port/kz1hd/native/flashmp3.c`) |
| System libraries (lv2, `cell*`) | the PS3 system software | reimplemented on PC APIs by ps3recomp (high-level emulation), with this project's patches |
| SPURS LFQueue | firmware `libsre` | reimplemented in ps3recomp's runtime (patch 1022), checked against the firmware's own code |
| Graphics (RSX) | the game's GCM command stream | replayed on Vulkan by ps3recomp's draw engine and this project's Vulkan backend (window, present, scaling, FSR 1) |
| Movies | `cellSail` playing AVI files | `port/kz1hd/sail.cpp`, decoding with FFmpeg loaded at run time |
| Input | DualShock 3 through `cellPad` | SDL controllers, keyboard and mouse through `cellPad`, with mouse look written straight into the game's camera; in split screen the pads move to the two players' ports |
| Trophies | `sceNpTrophy`, synced with the PlayStation Network | kept on the PC, with names and pictures read from the game's own trophy set; the notice and the Trophies page are the port's (`port/kz1hd/trophies.cpp`, `trophy_notice.cpp`) |
| Data | `data_ps3.psarc` read by the game's file system code | the same: the game reads its own archive from the run folder |

## The build, step by step

1. `tools/ps3recomp-patched.sh` copies ps3recomp v0.20.0 (the submodule) and applies `port/patches/` in the order of
   `port/patches/series`. The submodule itself is never edited.
2. `tools/lift.sh` reads your decrypted EBOOT: ps3recomp's loader lists its segments, imports and the functions its
   tables name; `find_functions.py` completes the list with the seeds in `re/function_seeds.txt`; the PPU lifter
   writes the C++ (`work/lift/gen`). For the European edition the same seeds go through `re/eu/address_map.tsv`, the
   table of what moved, and each function keeps its US name ([dev/editions.md](dev/editions.md)). The SPU images and
   job modules are extracted and lifted (`work/lift/spu`). The system
   software's MP3 decoder is not: its call is answered by minimp3 (`port/kz1hd/native/flashmp3.c`).
3. `tools/build.sh` compiles the lifted code, ps3recomp's runtime and the port (`port/kz1hd`) into one program.
4. `tools/setup-vfs.sh` makes the folder the program runs in: the game's files where the PS3 would have them.

Functions the port reimplements are named in its sources (`func_XXXXXXXX` in `native_ppu/`, `*_spu_func_XXXX` in
`native/`); `tools/lift.sh` passes the names to the lifters, which emit the original as `<name>_lifted` so the native
version can fall back to it.

## Frame rate above 30

The PS3 game runs its logic at 30 Hz, paced by the console's vertical blank. The port drives the game's clock
itself and its vblank: the frame-rate limit on the PC page (30, 60, 120, 144, 165, 240 or Unlimited, a 1000 Hz clock) sets both, 60 being the default play
setting, and `KZ_TICK_HZ`, `KZ_VBLANK_HZ` and `KZ_GUEST_VBLANK_HZ` override them (`port/kz1hd/main.cpp`). The game runs
at most one frame ahead of the screen. At the 60 limit a frame is shown on the next 1/60 s tick, and one that missed
its tick is shown as soon as it is done, the ticks going on from there (`port/kz1hd/flip_late.h`; `KZ_FLIP_LATE=0`
waits for the next tick instead). At the 30 limit the ticks come at twice the game clock, 60.000 Hz, so a frame is
shown every second tick with no drift against the game's 30.000 Hz clock (`port/kz1hd/flip_lock30.h`;
`KZ_FLIP_LOCK30=0` uses the 59.94 Hz cadence instead; there a `KZ_VBLANK_HZ` below 100 counts only with
`KZ_FLIP_LOCK30=0`). The ticks' phase moves off a flip that lands within 2 ms of a tick, only after a tick that showed
nothing, so the title and menus, paced by the presents, keep one frame a tick; the moves are logged
(`[kz] flip cadence moves at 30 fps`). Logic tied to the frame rate was checked at 60 Hz (hints, movement, rate of fire); the
level scripts' `OnUpdate`, which the game calls once per frame and the scripts count in, runs 30 times per second of
game time at every rate (`port/kz1hd/script_rate.h`); the
limits of 120 and up are optional and experimental, with known problems ([KNOWN_ISSUES.md](KNOWN_ISSUES.md)).

## Graphics interrupts

The game's vblank, flip and user-command handlers run on a thread of their own, as on the PS3's graphics interrupt
thread (`cellGcmHleSetIsrThread`, on in `port/kz1hd/stubs.cpp`). At the end of each frame the game writes a user
command and, after it, a fence; the handler then waits for that fence before it starts the frame's post-processing
jobs. PSGL's wait writes into the command buffer when the fence has not been reached yet, the same buffer the render
thread is writing; a lock keeps the two apart only around the command and the fence. So on the interrupt thread the
port waits for the fence first, without that lock, and PSGL's wait finds it reached; when it does not come within
20 ms, the handler leaves the frame to the render thread, which queues it itself as the game does when the handler is
late (`port/kz1hd/native_ppu/psgl_label_wait.cpp`, [dev/wws-jm-post.md](dev/wws-jm-post.md);
`KZ_USER_HANDLER_WAIT=0` turns it off).

## Where to read more

- [docs/dev/recomp-plan.md](dev/recomp-plan.md): the original plan and the reasoning behind it.
- [docs/dev/port-journal.md](dev/port-journal.md): the dated journal of the port, from the first lift to the
  current state.
- [docs/dev/](dev/): performance work, the ps3recomp v0.18.0, v0.19.0 and v0.20.0 migrations, the Windows build, the WWS job manager and
  its post-processing jobs, data formats, the editions, the trophies, the launchers, and notes on other ports.

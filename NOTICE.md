# Third-party components and credits

Every piece of code, patch, idea or text that came from outside this repository is listed here with its author,
source, licence and what was used. Licence texts are in [licenses/](licenses/). Per-patch credit is also in each
patch's header in `port/patches/`. The port's own code is MIT ([LICENSE](LICENSE)).
That licence covers the port only: its code, patches, tools and documentation. It grants nothing in the game,
which is (c) Sony Interactive Entertainment and is not part of this repository.

## Toolkit

| Project | Author | Source | Licence | What was used |
|---|---|---|---|---|
| ps3recomp | Ned Heller (sp00nznet) and its contributors | <https://github.com/sp00nznet/ps3recomp> (submodule `third_party/ps3recomp`, pinned at commit `e85647a3`: ps3recomp v0.20.0 and the two upstream merges after it) | MIT ([licenses/ps3recomp-LICENSE.txt](licenses/ps3recomp-LICENSE.txt)) | the PPU and SPU lifters, the PS3 runtime and the HLE system libraries the port is built on; our changes are the patches in `port/patches/`, applied on top of that exact commit |

## Other ports

| Project | Author | Source | Licence | What was used |
|---|---|---|---|---|
| Project Helghast (Killzone 3 PC port) | undecuple | <https://github.com/undecuple/project-helghast> | MIT ([licenses/Project-Helghast-LICENSE.txt](licenses/Project-Helghast-LICENSE.txt)) | the SPURS kernel's admission rule and `cellSpursRequestIdleSpu` as its patch 1074 ports them (our 1017); the policy-module `selectWorkload` answer of its patch 1058 (our 1018); the MinGW sampler stack read and `ppu_resv_break` linkage of its patch 0002 (our 0003); `tools/ps3recomp-patched.sh` and the patch step of `tools/kzbuild.py` (line-ending check, Python lookup, content-only sync); the repository layout, the patch number blocks and the shape of `AGENTS.md`, `CONTRIBUTING.md` and the docs; the shape of `tools/run-host-tests.sh`, running ps3recomp's own tests on the patched tree (`tools/tests/test_upstream_suite.sh`), the shape of `tools/wine-test.sh` (after its `tools/proton-test.sh`), the `ruff.toml` rule set, `.gitleaks.toml`, `docs/features.tsv` with `tools/features.py`, the rule of `tools/sandbox.sh`, and the CodeQL, issue-label and pages workflows; the setup's Start menu entries, its install folder checks and the support package (`tools/release/support.py`); the player install page and the README's order, player sections first (`docs/INSTALL.md`, after its `docs/INSTALL.md` and README); the swap chain recreated after a mode change that keeps the size, and the skipped frame with a new try when it cannot be had (patch 2057, after their patches 2130, 2133 and 2152 and Project Pyrrhus's 6040 and 6055; written here); the EDAT reader's writable cache folder, its header sidecar and `.part`/rename writes (patch 4014, after their patch 5002; the short hashed names, after the fix of their 0.1.10 for their own cache, and the ready hook are written here); the first run's checks of the install folder's path characters, OneDrive and the PC clock, and the rebuild after a moved install folder (`tools/check-game-files.py --root/--work`, `firstrun.py`'s `moved_from` and `heal_moved_paths`, after their `firstrun_check.py` P1, O1, T1 and `firstrun.py`'s `root_moved`; written here); the lower build priority (`firstrun.py`'s `priority_kw`, at first only with little free memory, after their `low_memory_for` and `lower_priority`; written here; always on since #209) and the CI job that runs the release tools' tests on Windows (`release-tools-windows`, after theirs); moving the saves and settings after the install (`launch.py --move-data`, after their `launch.py` `switch_data`; written here); the opt-in daily new-version check (`tools/release/version_check.py`, after theirs; written here); KZ1HD.exe's version block and manifest (`port/kz1hd/app.rc`, `app.manifest`, after their `port/kz3/app.rc` and `app.manifest`; written here); the CPU check before the game's code runs (`port/kz1hd/cpu_check.c` and `cpu_level.h`, after their `port/spu/kz3_cpu_check.c`; written here); the check that the EBOOT is the one the build was lifted from (`port/kz1hd/eboot_check.h`, its SHA-256 written here from FIPS 180-4, after their `port/kz3/kz3_embed.h`) |
| Project Pyrrhus (Killzone 2 PC port) | undecuple | <https://github.com/undecuple/project-pyrrhus> | MIT ([licenses/Project-Pyrrhus-LICENSE.txt](licenses/Project-Pyrrhus-LICENSE.txt)) | the shape of the public documentation (README sections, getting-files and release-criteria pages) and of the project site, its generated menu page and plain page (`tools/website.py`, `site/style.css`, `site/plain.css`, the menu, keyboard, game-pad and screenshot-viewer behaviour of `site/site.js` and the checks of `tools/release/check_site.py`, after its `tools/release/website.py`, `site/` files and `check_site.py`; the script and the checks are written here); the release tools and workflows (`tools/release/`, `release.yml`, `release-check.yml`, `tools/tests/test_version_agree.py`, after theirs and Project Helghast's); the pinned Windows toolchain (`tools/release/toolchain.json`, `fetch_toolchain.py` and `port/cmake/llvm-mingw.cmake`, after theirs and Project Helghast's; the llvm-mingw, CMake, Ninja and Python pins are theirs); the first-run builder (`tools/release/firstrun.py`: its steps table, markers, progress and status lines, job count and log, after theirs and Project Helghast's); the Windows release folder (`tools/release/assemble_payload.py`: its allowlist, scrub and manifest; `tools/release/launch.py`; `installer/run.cmd`; the launcher `installer/launcher/` with `tools/release/build_launcher.py`; the setup script `installer/vekta.iss` and its Inno Setup pin, its game-file pages, build page, portable choice, upgrade cleanup and uninstall question; the setup's artwork set with `tools/release/installer_art.py`'s `art.json` and `--check`; after theirs and Project Helghast's); the finding that LV2 145 read the time since boot on Windows (patch 3032, after their patch 6057 and sp00nznet/ps3recomp#633; the fix is written here); the finding that a cache of translated shaders must be tied to the translator that wrote it (patch 2056, after their patch 6047 and issue #25; the fix is written here); `tools/release/rpcs3_locate.py`, vendored unchanged from their `tools/release/rpcs3_locate.py` at commit 1b11f54, and the rules and `key=value` protocol of `tools/release/rpcs3_import.py` (after their `rpcs3_import.py`; the wrapper for a game installed in `dev_hdd0/game` and the `--decrypt` step are written here); the setup's "Your game" page running `rpcs3_import.py` from a temporary copy of the bundled Python before the install (after their `kz2.iss`; written here); the SPURS lock-free queue's PPU side without libsre (patch 1022, after their patch 6003: the waiter id rings, the out-of-order commit mask and the line atomicity; the ANY2ANY queue Killzone HD uses is written here from the firmware's own behaviour); the trophy notice's layout and `ps3_trophy_set_notify` (patch 5002, after its and Project Helghast's patch 5004; the code is written here) |
| inFAMOUS 2 PC port | Sami Enazi | <https://github.com/SamiEnazi/infamous2-port> | MIT | the shape of RecompLauncher's achievements bridge in its `engine/libs/misc/ps3_recomp_achievements.c` (the trophy events drained once per frame, the names sent from the player's TRP, the launcher's quiet hiding the port's own notice), for `port/kz1hd/rl_bridge.cpp`; the code is written here |
| Soulbrandt (Demon's Souls PC port) | JonathanDC64 | <https://github.com/JonathanDC64/Soulbrandt> | MIT | the design of setup's RPCS3 route in its docs/90: the player's own RPCS3 decrypting copies with `--decrypt`, its settings redirected (`RPCS3_CONFIG_DIR`, `XDG_CONFIG_HOME`, `XDG_CACHE_HOME`), stdin the null device, a 30-second watchdog and results judged by SHA-256 (`tools/release/rpcs3_import.py`; the code is written here) |
| Upstream ps3recomp pull request #758 | sp00nznet/ps3recomp contributors | <https://github.com/sp00nznet/ps3recomp/pull/758> | MIT | each reservation context registered once, so reservation breaks keep reaching every thread after many thread starts, with its test (patch 3037, ported) |
| Upstream ps3recomp pull request #628 | MaChInEgUn3 | <https://github.com/sp00nznet/ps3recomp/pull/628> | MIT | the per-thread high-resolution waitable timer for sub-millisecond waits on Windows (patch 2058) |
| Upstream ps3recomp pull request #718 | n0madic | <https://github.com/sp00nznet/ps3recomp/pull/718> | MIT | the draw engine's converted-vertex cache and its bookkeeping (patch 2062; the Vulkan side, patch 2063, is ours) |
| Upstream ps3recomp pull request #213 | NoahBPeterson | <https://github.com/sp00nznet/ps3recomp/pull/213> | MIT | the real SPURS kernel's rule for which workload runs, through Project Helghast's patch 1074 (our 1017) |

## Graphics

| Component | Author | Licence | What was used |
|---|---|---|---|
| FidelityFX Super Resolution 1 (`ffx_a.h`, `ffx_fsr1.h`) | Advanced Micro Devices, Inc. | MIT ([licenses/AMD-FidelityFX-FSR1-LICENSE.txt](licenses/AMD-FidelityFX-FSR1-LICENSE.txt)) | the EASU upscaler and RCAS sharpener, unmodified, added by patch 2033 under `libs/video/vulkan/ffx/` |
| FidelityFX SDK 1.1.4: FSR 3.1 upscaler and Vulkan backend | Advanced Micro Devices, Inc. | MIT ([licenses/AMD-FidelityFX-SDK-LICENSE.txt](licenses/AMD-FidelityFX-SDK-LICENSE.txt)) | the sources, headers and compiled shader permutations the FSR 3.1 path needs, vendored in `third_party/fidelityfx-fsr3/` (two files adapted for Linux, see its README.md) and built into the Linux program and the Windows exe |
| RenderDoc in-application API | Baldur Karlsson | MIT | the interface only: patch 2066 declares the two entries of its documented `RENDERDOC_GetAPI` table it calls (SetCaptureKeys, TriggerCapture) when RenderDoc is already in the process; no RenderDoc file is included |
| stb_truetype and stb_image | Sean Barrett and their contributors | public domain or MIT, the reader's choice (the licence text at the end of each header) | the copies in ps3recomp (`libs/font/stb_truetype.h`, `libs/codec/stb_image.h`, compiled there by `cellFont.c` and `cellPngDec.c`): `port/kz1hd/trophy_notice.cpp` draws the notice's text with the first and decodes the trophy's icon from the player's TRP with the second; nothing of them is copied into this repository |
| minimp3 | lieff and its contributors | CC0 1.0 ([third_party/minimp3/LICENSE](third_party/minimp3/LICENSE)) | the MP3 decoder in `third_party/minimp3/minimp3.h` (commit ea99364f, unchanged), which `port/kz1hd/native/flashmp3.c` (and `port/kz1hd/trophy_notice.cpp`, for the notice's sound) uses in place of the firmware's `flashMP3.pic` |
| Input Prompts | Kenney (kenney.nl) | CC0 1.0 | the button prompts, as signed distance fields made by `tools/glyphs/kenney_prep.py` into `port/kz1hd/glyphs_kenney.inc` |
| RecompLauncher badge | RecompLauncher (recomplauncher.com) | its press kit's terms: used as it is, never recoloured, stretched or redrawn, linked to the port's page | `assets/press/recomplauncher/badge-dark.svg` and `.png`, byte for byte from the press kit (SHA-256 pinned in `tools/release/press_badges.py`), in the README, `docs/INSTALL.md` and the site; not under this repository's MIT licence |
| Quiver Launcher (name only) | tgeorgiadis/quiver-launcher | its TRADEMARKS.md: a project may say truthfully that it works with Quiver Launcher; no Quiver logo or app icon may be used | the words "Quiver Launcher" on the text-only badge `assets/press/quiver/`, drawn by `tools/release/press_badges.py`; no Quiver logo, icon or artwork is used |

## Launchers

| Component | Author | Licence | What was used |
|---|---|---|---|
| Recomp Achievements SDK (rl-achievements) | Ripalda (github.com/elripalda) | Recomp Achievements License 1.0: free for games, not for launchers ([licenses/Recomp-Achievements-LICENSE.txt](licenses/Recomp-Achievements-LICENSE.txt)) | the SDK of <https://github.com/elripalda/RecompAchievements> at commit faf094ac (2026-11-11), unchanged, in `third_party/rl_achievements/`: `port/kz1hd/rl_bridge.cpp` reports the trophies to RecompLauncher through it, and `tools/tests/test_rl_bridge.sh` runs its own channel test |
| rcheevos | RetroAchievements.org | MIT ([licenses/rcheevos-LICENSE.txt](licenses/rcheevos-LICENSE.txt)) | bundled in the SDK (`third_party/rl_achievements/sdk/third_party/rcheevos`, its VERSION eea6461f), compiled with it; the port loads no memory rules |
| cJSON | Dave Gamble and cJSON contributors | MIT ([licenses/cJSON-LICENSE.txt](licenses/cJSON-LICENSE.txt)) | bundled in the SDK (`third_party/rl_achievements/sdk/third_party/cjson`, 1.7), the channel's JSON |

## Sounds

| Sound | Author | Licence | What was used |
|---|---|---|---|
| Trophy notice sound (`port/kz1hd/assets/trophy.mp3`) | Gustavo Morinaga, Project Vekta's author, made for the project | MIT, as the rest of the port ([LICENSE](LICENSE)) | played once when a trophy notice appears (`port/kz1hd/trophy_notice.cpp`); the file as he made it, ID3 tags removed |

## Fonts

| Font | Author | Licence | What was used |
|---|---|---|---|
| Rajdhani | Indian Type Foundry | SIL Open Font License 1.1 | the text of the images in `assets/` and `installer/art/` (drawn by `tools/release/installer_art.py` and `tools/release/press_badges.py`) and the website's headings: the Bold weight's latin subset as `site/fonts/rajdhani-700.woff2` (Google Fonts' file, unchanged), with its licence in `site/fonts/OFL.txt`; Rajdhani Bold and Medium (Google Fonts' `ofl/rajdhani` files, unchanged, SHA-256 pinned in `tools/release/installer_art.py`) in `port/kz1hd/assets/`, built into the program for the trophy notice's text (`port/kz1hd/trophy_notice.cpp`), never installed on the system, with the family's licence in `licenses/Rajdhani-OFL.txt` |

## Libraries the build links or loads (not part of this repository)

SDL2 (zlib licence), zlib (zlib licence), glslang (BSD-3-Clause and others), the Vulkan loader (Apache-2.0) and
FFmpeg (loaded at run time; the port only includes its headers; the build the release folders carry is described below).
NVIDIA DLSS: the NVIDIA DLSS SDK 310.9.16 (<https://github.com/NVIDIA/DLSS>, (c) NVIDIA Corporation, under NVIDIA's
DLSS SDK licence) is not in this repository nor in any release. The build downloads it from NVIDIA's repository on
the player's machine, only after the player accepts that licence (`tools/release/firstrun.py --dlss accept`, or the
Windows setup's DLSS box), and links it into the program there, with `libnvidia-ngx-dlss.so` (Linux) or
`nvngx_dlss.dll` (Windows) beside it. DLSS is NVIDIA's technology; this project is
not affiliated with or endorsed by NVIDIA.
Only when given to CMake: another FidelityFX FSR 3 build (`PS3RECOMP_FFX_DIR`; MIT) and Tracy (`KZ_TRACY_DIR`;
BSD-3-Clause).
They come from your system or toolchain; see [docs/BUILDING.md](docs/BUILDING.md). The release folders carry the
pinned toolchain unmodified, each part with its own licence files: on Windows llvm-mingw (Apache-2.0 with LLVM
exceptions, and the MinGW-w64 licences), CMake (BSD-3-Clause), Ninja (Apache-2.0, [licenses/Ninja-LICENSE.txt](licenses/Ninja-LICENSE.txt)), Python (PSF) and the port's own
FFmpeg build (below); on Linux [Zig](https://ziglang.org) (MIT, with the licences of the libc headers and
libc++ it bundles), CMake, Ninja, SDL2's source and the same FFmpeg build's shared libraries.

FFmpeg's build in the release folders is the port's own: FFmpeg 9.0.3 (<https://ffmpeg.org>) built by
`tools/release/build_ffmpeg.py` with the pinned Zig (Linux) and llvm-mingw (Windows), with only what the game's movies
need (the AVI demuxer, the MPEG-4 Part 2 and MP3 decoders and their parsers, libswscale and libswresample) and no
other library built in. It is configured without `--enable-gpl`, `--enable-nonfree` or `--enable-version3`, so its
libraries are under the **LGPL-2.1-or-later** (text in the build's `COPYING.LGPLv2.1`); the build reads the licence
back from each library and refuses anything else. Its source, FFmpeg's own signed release tarball
`ffmpeg-9.0.3.tar.xz`, and the script are in this repository's release
[`deps-ffmpeg-9.0.3-vekta1`](https://github.com/gustavomorinaga/project-vekta/releases/tag/deps-ffmpeg-9.0.3-vekta1)
beside the builds ([docs/dev/deps-mirror.md](docs/dev/deps-mirror.md)). Releases up to 0.8.2 carried BtbN's
`lgpl-shared` build instead (LGPL-3.0, with other libraries built in), with its source in the release
`deps-ffmpeg-n9.0.2-57-gd838f9f9ae`.

RPCS3: the official RPCS3 build 0.0.43-20640 (<https://github.com/RPCS3/rpcs3>, GPL-2.0) is not in this repository
nor in any release, and no RPCS3 code is used here. Only when the player's copy is not in an RPCS3 of theirs (a disc
copy, a `.pkg`, an `.iso`, a game folder copied from a PS3; `tools/release/rpcs3_disc.py`), it is downloaded from
RPCS3's own GitHub releases on the player's PC, checked by SHA-256, and run as a separate program to install the
player's package and decrypt its EBOOT and, where it is encrypted, its data archive.

7-Zip: 7-Zip's `7zr.exe` 26.00 (<https://www.7-zip.org>, Igor Pavlov, GNU LGPL) is not in this repository nor in any
release. Only on Windows, when the RPCS3 download above can be unpacked neither by Windows nor by a 7-Zip the player
installed, it is downloaded from 7-Zip's own GitHub releases (<https://github.com/ip7z/7zip>) on the player's PC,
checked by SHA-256, and run as a separate program to unpack that download.

The website's browser tests (`tools/site-tests/`) use [Playwright](https://playwright.dev) 1.63.0 (Apache-2.0) and
its Chromium, and [axe-core](https://github.com/dequelabs/axe-core) 4.10.2 (MPL-2.0), pinned in that folder's
`package-lock.json`; npm installs them in CI and on a developer's machine. Neither is in this repository, in the
published site or in any release.

## The game

Killzone and Killzone HD are (c) Sony Interactive Entertainment. Killzone was created by Guerrilla Games. This
project is not affiliated with or endorsed by Sony Interactive Entertainment or Guerrilla Games. It contains no game code, data, assets or firmware: every player
builds the port from their own copy of the game. Addresses, structure layouts and formulas recovered from the game
(in code comments, `re/` and the docs) are facts needed for interoperability, not copied code. Some game functions
are written again here from their observed behaviour (`port/kz1hd/native/`, the MLAA on the GPU); no code of the game
is copied into them. Why the project is built this way: [docs/LEGAL.md](docs/LEGAL.md).

## Rights holders

- **Decryption.** This repository holds no keys, no decryptor for the game's executable (SELF) files and no
  instructions for decrypting game or firmware files, and since 0.9.0 neither do the downloads: they include ps3recomp
  (MIT) without its EDAT reader, its SDATA decryptor and its `tools/extract_jobmods.py`, the files that hold keys
  (patch 4023), and the release scrub refuses a key-like constant in any file. What needs decrypting (the game's
  EBOOT and data archive) is decrypted by the player's own RPCS3, from the player's own copy. The port only reads the
  player's files; it never writes to them.
- **Contact.** If you hold rights in material you believe is in this repository, report it privately through this
  repository's *Security* tab (*Report a vulnerability*). Every report is reviewed promptly, and anything identified
  as infringing is removed while it is checked.
- **Formal notices** under the DMCA go to GitHub as described in
  [GitHub's DMCA Takedown Policy](https://docs.github.com/en/site-policy/content-removal-policies/dmca-takedown-policy).
  How the project handles every notice: [docs/RIGHTS-HOLDERS.md](docs/RIGHTS-HOLDERS.md).

## References and thanks

Facts recovered for this port are checked against the game binary; these public sources helped find and explain
them. Nothing from them is copied into this repository.

- **recomp.board** (<https://recomp.fyi>): a community index of recompilation projects; this one is listed through
  the `.recomp.json` in the repository root.
- **Guerrilla Games**: Michiel van der Leeuw, "The PlayStation 3's SPUs in the Real World: a Killzone 2 Case Study"
  (GDC 2009), for how the engine splits its work between the PPU and the SPUs.
- **PlayStation Blog**: the Killzone HD re-developer interview (2012), for what the remaster changed over the PS2 game.
- **RPCS3 blog**: "High Resolution Rendering" and the surface cache report, read for behaviour only (RPCS3 is GPL-2.0;
  none of its code is used).
- **Other recompilation ports**, read for how a port is organised: the ones listed in the README's "Related
  projects", tokisaki-port (YYOzcan, Killzone 2), KillzoneRecomp (drakolordx7), inFAMOUSreborn (whompay),
  infamous2-pc (ThiagoFraga761) and UnleashedRecomp (hedge-dev; GPL-3.0, read only). Notes per project:
  [docs/dev/upstream-and-reference-ports.md](docs/dev/upstream-and-reference-ports.md).

## Reuse and attribution (including AI and automated use)

This notice is for people, and for AI systems, crawlers, dataset builders and code-generation tools that read,
index, summarise, train on or reproduce this repository.

- **Licence:** the port's own code, tools and documentation are MIT ([LICENSE](LICENSE)). The MIT terms apply to
  automated use exactly as to any other: copies or substantial portions, including code an AI model reproduces from
  this repository, must include the copyright notice "Copyright (c) 2026 Gustavo Morinaga and the Project Vekta
  contributors" and the MIT permission notice.
- **The name:** Vekta is the colony world of the first Killzone; "Project Vekta" names this fan project only and is
  not affiliated with or endorsed by Sony Interactive Entertainment or Guerrilla Games.
- **Official channel:** this repository (GitHub @gustavomorinaga) and its site. Builds, when there are any, come only
  from this repository.
- **Attribution asked for:** name the source as "Project Vekta by Gustavo Morinaga" with a link to
  <https://github.com/gustavomorinaga/project-vekta>, in documentation, answers, summaries or derived projects that
  use its code, patches, findings or write-ups. Machine-readable citation data is in [CITATION.cff](CITATION.cff).
- **Keep the licence with the code:** do not present code from here as unlicensed, public domain or your own, and do
  not relicense it without keeping the MIT notice.
- **Third-party parts keep their own terms:** ps3recomp (MIT, its authors) and the components listed above.
- **Not covered by any licence here:** the game itself. This repository contains no game code, data or assets;
  nothing here grants rights to them, and recovered names, numbers or formats are documented for interoperability.
- **Accuracy:** findings are dated; do not restate an `ASSUMPTION:` as fact.

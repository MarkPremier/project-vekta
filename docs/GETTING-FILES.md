# Getting your files ready

The port is built from your own copy of the game. This page says which files the scripts need, where they look for
them, and how they are checked. It does not explain how to decrypt anything: this project ships no decryption tools
or keys and gives no such instructions. The files below come from your own disc; no PS3 system software is needed.

Most players never need the details here: every way in asks one question, "Where is your game?", answered with a
folder, a `.pkg` or an `.iso`, and makes these files itself ([INSTALL.md](INSTALL.md)).

## What you need

| File | What it is | Where the scripts look (`tools/env.sh`) | Required |
|---|---|---|---|
| The installed game folder | Killzone HD, title **NPUA80856**, as installed from the `PS3_EXTRA` package of the **Killzone Trilogy** disc (US, BCUS98116) or bought on the US PlayStation Store; or the European edition, **NPEA00418**, from the European PlayStation Store, or the `PS3_GAME` folder of a copy of the European disc, **BCES-01743** (see below): `PARAM.SFO`, `TROPDIR/`, `USRDIR/` | `Game/NPUA80856/` (`KZ_GAME`) | yes |
| `EBOOT.elf` | the game's executable, decrypted: an ELF file, not the `EBOOT.BIN` container in `USRDIR` | `Game/EBOOT.elf` (`KZ_EBOOT`) | yes |
| `data_ps3.psarc` | the game's data archive, decrypted: a PSARC file, not the `USRDIR/data_ps3.psarc.edat` the package installs (your RPCS3 makes it, see below; the European disc has it as it is) | `Game/data_ps3.psarc` (`KZ_PSARC`) | yes |

No firmware: up to 0.5.x the port also needed two pieces of PS3 system software 4.93, the decrypted `libsre.prx` (the
SPURS queue through which the game sends work to an SPU task) and `dev_flash`'s `flashMP3.pic` (the music decoder).
From 0.6.0 the port's runtime does the queue itself (ps3recomp patch 1022) and decodes the music with minimp3; the
game still asks for `flashMP3.pic`, and the port gives it a stand-in it writes itself, with no code in it
([dev/flashmp3-native.md](dev/flashmp3-native.md)). A `libsre.prx` or `dev_flash` saved by an earlier install is no
longer read.

**The data archive.** The port opens no encrypted file (since 0.9.0; ps3recomp's EDAT reader is not built, patch
4023). The installed game's `USRDIR/data_ps3.psarc.edat` goes to your RPCS3 with the `EBOOT.BIN` (when your answer to "Where is your game?"
is the game in RPCS3) or to the disc route below, and comes back as `work/prep/data_ps3.psarc`, checked against the `data_ps3.psarc`
row below (about 3.1 GB more in `work`). The game folder is only read. Neither this repository nor the downloads hold
a key. An install up to 0.8.2 kept the archive the port had opened in `work/edat-cache`; the first run checks it by
SHA-256 and moves it to `work/prep/data_ps3.psarc`, so an upgrade decrypts nothing again.

**The disc package's archive.** The `.edat` the Killzone Trilogy disc's package installs (licence type 3) is opened
with a key the game itself passes when it starts, which RPCS3's `--decrypt` does not have (RPCS3 0.0.43 asks for it on
its input). So for that copy the first run decrypts only the `EBOOT.BIN` before the build, and makes the archive in its
last step, "Preparing the game's data" (`tools/kzbuild.py data`): it starts the built game once, without a window;
when the game passes that key, as it does at every start, the port hands it over a pipe to the install step, which
gives it to your RPCS3 (or the disc route's) on its input, and RPCS3 decrypts a copy of the `.edat` into
`work/prep/data_ps3.psarc`, checked by SHA-256. The key is written to no file, log or command line. Measured on
2026-12-11 on Linux with the US disc package and RPCS3 0.0.43-20284: the key came 2 s after the start, the whole step
took 22 s, the archive matched, and no file in `work` held the key. On Windows the install step runs RPCS3 in a hidden console and
gives it the key on its input the same way; first checked under Wine with a stand-in RPCS3, then run on a real Windows on 2026-12-23 with the US disc's image and the official RPCS3 ([KNOWN_ISSUES.md](KNOWN_ISSUES.md)). The Store copies (licence type 2, with the `.rap`) and the European disc (its
archive is not encrypted) do not need it.

**From your RPCS3.** `tools/install.sh`, the release folders' `Project Vekta.exe` and `./project-vekta` (with no question), `scripts\run.cmd` and
`scripts/run.sh` (or `tools/release/firstrun.py --rpcs3 [DIR]`) find
RPCS3 in its usual places, take the installed game folder, its `.edat` from it, and ask your RPCS3 to
decrypt a copy of `USRDIR/EBOOT.BIN` and of `USRDIR/data_ps3.psarc.edat` into `work/prep`
(`tools/release/rpcs3_import.py`; the disc package's `.edat` after the build, as above). The results must match the `EBOOT.elf` and `data_ps3.psarc` rows below. RPCS3's
settings for that run go to `work/prep` too; your game and RPCS3 folders are only read.

**The PlayStation Store copy.** The Store sells the same Killzone HD (NPUA80856, content ID
`UP9000-NPUA80856_00-GKILLZONE1000001`). Its `EBOOT.BIN` and `data_ps3.psarc.edat` differ from the disc package's,
but they decrypt to the same `EBOOT.elf` and `data_ps3.psarc` (measured on 2026-11-19). Its `.edat` is bound to the
buyer's licence (licence type 2 in its header, where the disc package's says 3). When you answer "Where is your game?" with the game in
your RPCS3 (it is found by itself), your RPCS3, which already has the game's licence (`.rap`) to run it, decrypts a copy of the `.edat` as for the disc's
package. On the same drive as the game the copy RPCS3 reads is a hard link, so no second 3 GB file is written; on
another drive it is a real copy for the length of the step.

**The European edition.** Killzone HD NPEA00418 (content ID `EP9000-NPEA00418_00-GKILLZONE1000001`, the European
PlayStation Store's; its archive has English, French, German, Italian, Spanish and Dutch text) is the same program as
NPUA80856 built again, its code moved by up to 232 bytes. The build finds the edition in the game folder's `PARAM.SFO`
and lifts it with the addresses of `re/eu/address_map.tsv` ([dev/editions.md](dev/editions.md)); its saves go to
`savedata/NPEA00418`. Its files are checked against the second table below. Install it in your RPCS3 with its licence
and point at it (or let it be found), as for the US Store copy.

**The European disc.** Killzone HD BCES-01743 (the European "Classics HD" disc, also in the European Killzone
Trilogy) holds the game itself, not a package. A copy of the disc's folder (`PS3_DISC.SFB` and `PS3_GAME/`) whose
files read as the game reads them has the European edition's program and archive, byte for byte: its `EBOOT.BIN`
decrypts to the `EBOOT.elf` of the second table and its `PS3_GAME/USRDIR/data_ps3.psarc` is that table's
`data_ps3.psarc` (measured on 2026-11-25). Give the disc copy's folder to the disc route below (`--disc FOLDER`, or
the disc copy's folder as the answer to "Where is your game?"): nothing is installed, the official RPCS3 decrypts a copy of
`EBOOT.BIN` into `work/prep`, and the port reads the archive where it is (the folder is only read). A raw image of the
disc, whose files are still encrypted as they are on the disc, is named and refused. Its `PARAM.SFO` is checked by
its fields (title `BCES01743`, version and app version 01.00), as a copy of the disc may change other bytes of it.

**A copy signed again for an older system software.** Some copies of the game carry an `EBOOT.BIN` that was signed
again for an older system software (the copy's `PARAM.SFO` names it in `PS3_SYSTEM_VER`), and some keep the disc's
game as an installed folder (`PARAM.SFO`, `TROPDIR` and `USRDIR` with no `PS3_GAME` above them, `CATEGORY` `HG`; in
RPCS3 `dev_hdd0/game/BCES01743`). Measured on 2026-12-05 on such a copy of the European disc: its `data_ps3.psarc` and
trophy set are the disc's, byte for byte, and its `EBOOT.BIN` decrypts to the European `EBOOT.elf` with one word
changed, the SDK version in the program's process parameters (3.30 where the tested file says 4.10; the last table
below). The port takes such a copy. The RPCS3 route, the disc route and the first run put that word back in
the copy of `EBOOT.elf` they keep in `work/prep`, and keep it only when its SHA-256 is then the tested file's: the
build is made from the same `EBOOT.elf` as from any other copy, and a file that differs in any other byte is refused
as before. Your own files are only read. Point at the folder (`--disc FOLDER`: the game folder itself,
when there is no `PS3_GAME`), or let the search find it in RPCS3: it finds `dev_hdd0/game/BCES01743` when your
RPCS3 has neither `NPUA80856` nor `NPEA00418` and reads the folder's own `data_ps3.psarc`. An `EBOOT.elf` of such a
copy that you give by hand is made into the tested file the same way, in `work/prep/EBOOT.elf`.

You can keep the files anywhere: set the variables in the third column to point at them, or link them into `Game/`.
`Game/` and `work/` are ignored by git, so nothing you put there can be committed by accident.

**From the disc, with no RPCS3 installed.** `--disc FOLDER` (the copied disc, or its `PS3_EXTRA` package) has the
official RPCS3, downloaded at a pinned version, install the package into `work/prep/disc` and decrypt `EBOOT.BIN` and
`data_ps3.psarc.edat` into `work/prep` ([INSTALL.md](INSTALL.md); `tools/release/rpcs3_disc.py`). Only the disc's package is taken
(3,182,645,568 bytes, SHA-256 `94e8db935dca69b5c8b46f21196a923da957fcaf123c895c51cdc6dde4f50179`); the installed files
are checked against the table below. A copy of the European disc is taken from its folder too (see above).

## Which copy to point at

`tools/release/firstrun.py --copy PATH [--rap FILE]` (and every entry door that asks where your game is) takes the
copy you have as it is and works out what it is (`tools/release/intake.py identify PATH` says so without doing
anything). Accepted, each with what happens to it:

| You point at | Recognised by | What the port does |
|---|---|---|
| The game installed in your RPCS3 (`dev_hdd0/game/NPUA80856` or `NPEA00418`, or RPCS3's folder) | the title in `PARAM.SFO` | your RPCS3 decrypts copies into `work/prep` ("From your RPCS3", above) |
| An installed game folder no RPCS3 of yours has (`PARAM.SFO` and `USRDIR`, copied from a PS3) | the title in `PARAM.SFO` | the official RPCS3 (downloaded, pinned) decrypts the copies; a Store copy's archive needs its `.rap` (given with `--rap`, or beside the folder named after the content ID) |
| The Killzone Trilogy disc copied to your PC (its folder with `PS3_EXTRA`, or `DATA000.PKG`) | the content ID in the package's header | the disc route ("From the disc", below) |
| The European disc BCES-01743 (its folder with `PS3_GAME`, or kept as an installed folder) | `PARAM.SFO` | the disc route; nothing is installed |
| A PlayStation Store `.pkg` with its `.rap` | the content ID in the package's header (`UP9000-NPUA80856_00-GKILLZONE1000001` or `EP9000-NPEA00418_00-GKILLZONE1000001`); the `.rap` beside the package named `<content ID>.rap`, or picked when the install asks for it (`--rap` on the command line) | both are linked (or copied) into a staging folder of `work/prep` and the official RPCS3 installs them there (`--installpkg`), then decrypts the copies; the staging folder is removed. The `.rap` is never read: only linked or copied |
| A decrypted disc image (`.iso`, US Trilogy or European disc) | its own ISO 9660 reader finds `PS3_GAME/PARAM.SFO` and `USRDIR/EBOOT.BIN` | the files the route needs are extracted into `work/prep/iso` (the European disc's game, about 3.5 GB more), without mounting the image or any other program; then the disc route |
| A disc listed in RPCS3's game list (`games.yml`) | RPCS3's folder | that disc, as above |
| Decrypted files (`EBOOT.elf` and `data_ps3.psarc`) | their first bytes and size | used as they are; the check below compares them by SHA-256 |

A copy on a removable drive or a mounted disc image is copied into `work/prep/copy` first (a stick pulled out or an
image unmounted during the build would stop it). A still-encrypted disc image (its `PARAM.SFO` does not start as a
`PARAM.SFO` does, or its `EBOOT.BIN` does not start with `SCE`) is refused with a sentence saying so; checked on 2026-12-23 with an image
encrypted again from a decrypted one, not yet with an original encrypted image. The Store package route was run on
Windows with the European Store package, its `.rap` and the official RPCS3 (2026-12-23); the US Store package is not
yet tried. Anything else gets one sentence: what was found there, and what to point at instead.

## Checking them

```sh
tools/check-game-files.py          # size, type and SHA-256 of each file
tools/check-game-files.py --quick  # skips hashing the 3 GB archive
```

Each line says `ok`, `MISSING`, `WRONG` (not the right kind of file: for example the `.edat` given as the
decrypted archive, or `EBOOT.BIN` instead of `EBOOT.elf`) or `DIFFERENT` (the right kind of file, but not the version
the port was made from). With no decrypted archive the check names the game's `.edat` and the RPCS3 route. During the first
run it also checks the folder the port is in (`--root`, `--work`): no `[`, `]` or `;` in its path, not inside
OneDrive, and a PC clock not behind the port's files. A required file that is missing, wrong or different stops the check, and the build with it;
an optional one (the trophy set) only gets its line. The tested versions:

| File | Size (bytes) | SHA-256 |
|---|---|---|
| `PARAM.SFO` | 1,040 | `352712c456e94be80fca0cd46dda271b96e81d7bf39365cf13448415dca6f642` |
| `TROPDIR/NPWR03819_00/TROPHY.TRP` | | `6a770bcec111b64c66a5f674f2107b8957334845d4876f4e8dbcfc93bbc10858` |
| `EBOOT.elf` | 19,706,080 | `c81aa91e35a76ff7d856095c392cee98bcc4b01879d7f13e5a389c6ee2d903fc` |
| `data_ps3.psarc` (what your RPCS3 opens the `.edat` to) | 3,147,174,243 | `341f3c61ee14836047659ebca863ab454fff14f712301ccf8e7f9029deb65d2d` |
| `USRDIR/data_ps3.psarc.edat` | 3,153,321,376 | `3c85c5321bccab33079896f5e74c06902e84648154b315af21e14878d93fe58b` |
| `USRDIR/data_ps3.psarc.edat` (PlayStation Store copy; your RPCS3 opens it) | 3,153,321,376 | `c130493bc0d9b32bf00aa42e4e24cce1187c76f802838929267ad3255241962a` |

The European edition (NPEA00418), measured on 2026-11-24 from the PlayStation Store's package:

| File | Size (bytes) | SHA-256 |
|---|---|---|
| `PARAM.SFO` | 1,040 | `039e155c9de824d8b8f73eb8c4cac7d84ebac395be8e7d51e47dd9a338ac02ea` |
| `TROPDIR/NPWR03819_00/TROPHY.TRP` | | `6a770bcec111b64c66a5f674f2107b8957334845d4876f4e8dbcfc93bbc10858` (the same set) |
| `EBOOT.elf` | 19,706,080 | `e4fc4f13b1bd940f52c5df16f4cc4bf0af88e17f4c1d2276b877a62490c57f52` |
| `data_ps3.psarc` (what your RPCS3 opens the `.edat` to) | 3,416,897,765 | `a6ca5f9ad6d2d27d90d9c1d539f3f3d95e4b6ed70639d44bbcde4247ea65b79d` |
| `USRDIR/data_ps3.psarc.edat` | 3,423,571,680 | `1001a9f1ff55c23df1f626d2c1f2b0506638faa3b5ddb8400b05dbef6d203ae0` |

What you give from a copy of the European disc (BCES-01743, version 01.00), measured on 2026-11-25:

| File | Size (bytes) | SHA-256 |
|---|---|---|
| `PS3_GAME/PARAM.SFO` | 1,040 | checked by its fields (title `BCES01743`, version 01.00); `3e728a1f14749043c007ee7b729bc70b8108b1b6f2bcbe2fe1c7a8125b618e5e` on the disc |
| `PS3_GAME/USRDIR/EBOOT.BIN` | 19,708,512 | `63cf04eddf64b8fba0b41ca7c63e329d135f08b99e97fa93308abd99b9e938ed` (decrypts to the `EBOOT.elf` above) |
| `PS3_GAME/USRDIR/data_ps3.psarc` | 3,416,897,765 | `a6ca5f9ad6d2d27d90d9c1d539f3f3d95e4b6ed70639d44bbcde4247ea65b79d` (the `data_ps3.psarc` above) |
| `PS3_GAME/TROPDIR/NPWR03819_00/TROPHY.TRP` | 4,599,680 | `6a770bcec111b64c66a5f674f2107b8957334845d4876f4e8dbcfc93bbc10858` (the same set) |

A copy of the European disc whose `EBOOT.BIN` was signed again (its `PARAM.SFO` names system software 3.40) and
which is kept as an installed folder (`dev_hdd0/game/BCES01743`), measured on 2026-12-05. Other such copies may differ in their `EBOOT.BIN`; what counts
is the `EBOOT.elf` it decrypts to:

| File | Size (bytes) | SHA-256 |
|---|---|---|
| `PARAM.SFO` | 1,040 | checked by its fields (title `BCES01743`, version 01.00); `CATEGORY` `HG`, `PS3_SYSTEM_VER` `03.4000` |
| `USRDIR/EBOOT.BIN` | 19,681,856 | `21f3555fd01c735dd383624d1e289180ad94a8020716a08cafb6a7ba96c73629` |
| the `EBOOT.elf` it decrypts to | 19,706,080 | `d644d8fdd6e0d7e477c1eb5759b900cf75f1d9c9911668ce6dfa9e83ef06c499`: the European `EBOOT.elf` above but for the SDK version word at file offset 0x5AC28C (0x00330001; 0x00410001 in the tested file) |
| `USRDIR/data_ps3.psarc` | 3,416,897,765 | `a6ca5f9ad6d2d27d90d9c1d539f3f3d95e4b6ed70639d44bbcde4247ea65b79d` (the `data_ps3.psarc` above) |
| `TROPDIR/NPWR03819_00/TROPHY.TRP` | 4,599,680 | `6a770bcec111b64c66a5f674f2107b8957334845d4876f4e8dbcfc93bbc10858` (the same set) |

The lift has addresses of these EBOOTs built in (`tools/lift.sh`, `re/function_seeds.txt`, `re/eu/address_map.tsv`,
the native functions in `port/kz1hd/`), so a different EBOOT will not work.

## Then

[docs/BUILDING.md](BUILDING.md): patch ps3recomp, lift, set up the run folder, build and play.

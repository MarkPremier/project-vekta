# Legal basis

This page explains why Project Vekta is built the way it is. It is the project's own reading of the law, written in
good faith, not legal advice, and it has not been reviewed by a lawyer. If you hold rights in the game and see
something here you object to, see [Rights holders](#rights-holders) below.

## What the project is

Project Vekta is a program that lets the owner of Killzone HD (PS3) play their own copy on a PC. Every player builds
the port on their own computer, from their own disc or PlayStation Store copy. The repository and the downloads
contain no game code, data, assets, saves or firmware. The port's own code is MIT; the game stays (c) Sony
Interactive Entertainment.

## What is in the repository, and why

| Kind of material | Example | Why it is here |
| --- | --- | --- |
| The port's own code | `port/`, `tools/`, patches to ps3recomp | Written for this project |
| Facts about the game | function addresses in `re/`, structure layouts and formulas in comments | Needed so the port can work with the player's copy; numbers and names, not code |
| Re-implemented behaviour | `port/kz1hd/native/` (blur, MLAA, job manager) | Written from the observed behaviour of game functions, to run them on a PC; no game code is copied into them |
| Third-party code | ps3recomp, FidelityFX, minimp3, fonts, the build toolchain | Each under its own licence, listed in [NOTICE.md](../NOTICE.md) |
| Screenshots | `docs/screenshots/` | Captured from the port, to document what it does |

The downloads also carry FFmpeg, which plays the movies: the port's own minimal build (`tools/release/build_ffmpeg.py`),
under the LGPL-2.1-or-later, with no GPL or nonfree part and no other library built in. The port loads it at run
time, so a player can replace it, and FFmpeg's source and the script are in the release that serves it
([dev/deps-mirror.md](dev/deps-mirror.md), [NOTICE.md](../NOTICE.md)).

## Interoperability

Recovering addresses, layouts and formulas from the game, and re-implementing some of its functions, is done only to
make an independently written program (the port and its runtime) work with the player's copy of the game. The laws
the project relies on:

- **United States.** 17 U.S.C. § 1201(f) allows reverse engineering, and making the information and means available,
  for the sole purpose of interoperability of an independently created program, to the extent that this does not
  infringe. Courts have treated copying done to reach unprotected, functional elements as fair use
  (*Sega v. Accolade*, 9th Cir. 1992; *Sony v. Connectix*, 9th Cir. 2000). 17 U.S.C. § 117(a) lets the owner of a
  copy of a program make an adaptation that is an essential step in using it with a machine.
- **European Union.** Directive 2009/24/EC, Article 5 (use by a lawful acquirer, observing and studying how a program
  works) and Article 6 (decompilation to obtain the information needed for interoperability). Article 8 makes contract
  terms that forbid what Articles 5(2), 5(3) and 6 allow null and void.
- **Brazil.** Lei 9.609/98, Article 6, sets out uses that do not infringe a program's rights, among them integrating
  a program into an operating environment when that is technically needed by the user and only for that user's own
  use.

These are limits, not blanket permissions: each has conditions, and none of them has been tested in court for a
static recompilation port.

## Decryption

The game's files on the disc and from the Store are encrypted. This project does not distribute the game in any
form, and it does not explain how to decrypt anything. When a step needs a decrypted file (the game's EBOOT and its
data archive), the player's own RPCS3, downloaded from RPCS3's official releases, decrypts a copy of the player's own
files, running as a separate program on the player's computer. The port itself opens no encrypted file.

One copy needs more: the data archive of the Killzone Trilogy disc's package is opened with a key the game itself
passes to the system when it starts, which RPCS3 does not have on its own. For that copy, and with the player's own
game, the install starts the port once without a window. When the game passes that key, as it does at every start
and as a PS3 receives it, the port's runtime writes it into a pipe the install step passes to it, and the install step gives
it to the player's RPCS3, which decrypts the archive. The decryption is still RPCS3's, on the player's computer and the player's own
copy. The port writes that key to no file, log or command line, keeps it only in memory until it is handed over, and
uses it for nothing else; neither the repository nor any download holds it. Up to 0.8.2 the runtime used the same key
itself to open the archive (the decision for 0.5.0 in issue #67); handing it to the player's RPCS3 instead was decided
by the maintainer on 2026-12-11, so that no download carries the format's keys. On Windows the install step gives it to
RPCS3 the same way, on its input, through a helper that runs RPCS3 in a windowless console.

The repository holds no key, and since 0.9.0 neither do the downloads. They include ps3recomp (MIT) without the three
files of it that hold keys: its EDAT reader and SDATA decryptor, which the port no longer builds (patch 4023), and its
`tools/extract_jobmods.py`, which the port never runs. The release scrub refuses a key-like constant in any file of
a download. Up to 0.8.2 the downloads carried the EDAT reader with the EDAT format's fixed keys, and the port's
runtime opened the disc's data archive with the key the game passes to the system at start.

## Using the game you own

The PlayStation software licence that comes with the game may restrict copying, modifying or reverse engineering it.
Building and playing the port may be against those terms even with a copy you own, and what the law allows depends
on where you live. You decide whether to use this project; you are responsible for that choice.

## Names and marks

Killzone and Killzone HD are trademarks of Sony Interactive Entertainment. The project uses the names only to say
which game the port works with. "Project Vekta" names this fan project; it is not affiliated with or endorsed by
Sony Interactive Entertainment or Guerrilla Games. "RecompLauncher" and "Quiver Launcher" are their owners' marks,
used as their press kit or trademark notes allow.

## Rights holders

See [docs/RIGHTS-HOLDERS.md](RIGHTS-HOLDERS.md) for how notices are handled.

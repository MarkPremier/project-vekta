# Release criteria

Project Vekta has no 1.0.0 release and no date for one. Versions below 1.0.0 are previews: **v0.x = preview**,
published as GitHub pre-releases, each saying what is missing. **v1.0.0 = the whole campaign playable start to
finish, on Linux and on Windows, at a steady 60 frames per second on the default settings.** This list, not a date,
is what a release is measured against. The first preview was v0.1.0 (2026-10-31).

## Gates for a v0.x tag (preview)

1. **CI green** on the commit that is tagged.
2. **A build anyone can repeat:** the tagged commit builds from the player's own files with the steps in
   [BUILDING.md](BUILDING.md), on a machine other than the maintainer's. **Relaxed for v0.1.0 only** (the
   maintainer's decision, 2026-10-30): the first preview may ship when the tagged release's own source archive,
   unpacked in a fresh folder, builds and plays on the maintainer's machine; its release notes say that no other
   machine has built it yet. **Relaxed again for v0.2.0**, the first release with the Windows setup program (the
   maintainer's decision, 2026-11-01): it was installed, built and played on the maintainer's machine, on Linux and on
   Windows; its notes say so and ask for reports. **Relaxed a third time for v0.3.0** (the maintainer's decision,
   2026-11-06): its setup program was installed over 0.2.0, built and played on the maintainer's Windows, and its notes
   say so and ask for reports. **Relaxed a fourth time for v0.5.0 and v0.5.1** (the maintainer's decision,
   2026-11-16; v0.5.0 was tagged, its release build stopped at a toolchain download, and v0.5.1 is that release): its
   test setup was installed, built and played on the maintainer's Windows, and the release on Linux on the same PC;
   its notes say so and ask for reports. **Relaxed a fifth time for v0.5.2** (the maintainer's decision, 2026-11-18):
   its test setup, with both fixes, was installed and built on the maintainer's Windows; its notes say so and
   ask for reports. **Relaxed a sixth time for v0.5.3** (the maintainer's decision, 2026-11-19): its test setup was
   installed, built and played on the maintainer's Windows from both the disc and the PlayStation Store copies; its
   notes say so and ask for reports. **Relaxed a seventh time for v0.8.0** (the maintainer's decision, 2026-11-27):
   its test setup was installed over 0.6.0 and played on the maintainer's Windows, by one and two players, the fixes
   that test led to (#188) were measured on the same PC, and on Linux a build of the same code loaded each of the
   campaign's 36 sections; its notes say so and ask for reports. **Relaxed an eighth time for v0.8.1** (the
   maintainer's decision, 2026-12-02): its test setup was installed over 0.8.0 on the maintainer's Windows, and the
   campaign's second chapter and a one-player Battlefield match were played; its notes say so and ask for reports.
   **Relaxed a ninth time for v0.8.2** (the maintainer's decision, 2026-12-08): its test setup was installed over
   0.8.1 on the maintainer's Windows and played; its notes say so and ask for reports. For every other release the
   gate applies as written.
3. **Known issues listed** in [KNOWN_ISSUES.md](KNOWN_ISSUES.md), and a `CHANGELOG.md` section for the version.
4. **One version string** in the tag, `CHANGELOG.md` and `CITATION.cff`.
5. **SHA256SUMS** published beside any file the release carries.
6. **Tags are never moved**; a fix is a new tag.
7. **Published as a pre-release** while the version is 0.x.
8. **The install matrix passed** (from 0.9.0): the release candidate's Linux folder and Windows zip, installed clean
   with each copy form the port accepts (`tools/install-matrix.py`'s scenarios: the game installed in the player's
   RPCS3 from the Store and from the Trilogy disc, the US Trilogy and European disc folders, decrypted `.iso` images,
   Store `.pkg` files with their `.rap`, an installed folder copied out, a disc listed in RPCS3's `games.yml`, and
   decrypted files), in a folder with a space and an accent, are taken by the doors' one question (`oneq.py find`
   answers, and `oneq.py check` on the copy answers `result=ok` and `block=0`) and reach the end of the compile in
   the Linux containers and in the Windows virtual machine; every scenario that does not ends in a message that
   says what to do, and none ends silently (no RESULT line or no install record). The machines have no GPU: the way
   to the menu is checked on the machines that have one (gate 2). Run on the matrix host, one build at a time (it
   holds the main checkout's `work/build.lock`, or `--lock FILE`): `tools/install-matrix.py --config FILE
   --windows` (`--dry-run` first: it prints every command and starts nothing; the Windows VM is started only by
   `--windows`, and shut down after its scenarios, also when the run is stopped, and seen off: forced off when it
   stays on). The summary
   (`work/install-matrix/<time>/summary.md`) goes into the release's pull request. A scenario the matrix could not
   run (exit 3, a copy not configured) is checked by hand with the same steps, and the pull request says which.
   CI's `hostile-path-linux` (the system's clang and the release folder's pinned Zig) and `hostile-path-windows` jobs
   (every pull request) cover the folder name without the game: everything but the final link builds from a
   stand-in lift (`tools/hostile-path-build.sh`).

## How a release is made

A release carries four files (three up to 0.2.0, which had no Linux folder) and `SHA256SUMS` (up to 0.7.0, also a
`.sha256` beside each file). None holds anything of the game; each builds
the port from the player's own files ([BUILDING.md](BUILDING.md)).

- `project-vekta-X.Y.Z-source.tar.gz`: the tagged tree with ps3recomp at its pinned commit
  (`tools/release/pack_source.py`, the same bytes from the same commit).
- `project-vekta-X.Y.Z-windows.zip`: the Windows folder (`tools/release/assemble_payload.py --zip`, also the same
  bytes from the same commit): the sources, the patched ps3recomp, the pinned toolchain and the launcher.
- `project-vekta-X.Y.Z-setup.exe`: that folder in the setup program (`tools/release/build_setup.py`, Inno Setup).
- `project-vekta-X.Y.Z-linux.tar.xz` (a `.tar.gz` up to 0.6.0): the Linux folder (`tools/release/assemble_payload.py --platform linux --tar`,
  the same bytes from the same commit): the sources, the patched ps3recomp and the pinned Zig toolchain.

Work for a release lands on its own branch, `release/vX.Y.Z`, made from `main` when the work starts; pull requests
target that branch, never `main`, and work branches are never named `release/*`.

1. With the gates above met, on an up-to-date `release/vX.Y.Z`: `python3 tools/release/bump_version.py X.Y.Z`. It
   writes `VERSION`, `CITATION.cff`, the README's release link and the `CHANGELOG.md` entry (from `## [Unreleased]`),
   regenerates the project page and checks the version mentions and the release notes.
2. Commit that ("Release vX.Y.Z"), merge it into `release/vX.Y.Z` through a pull request, then tag the merge commit
   `vX.Y.Z` and push the tag. A tag never moves: a later fix is a new version.
3. `.github/workflows/release.yml` checks the tag against `VERSION`, writes the notes from the `CHANGELOG.md` entry,
   builds the four files, installs and uninstalls the setup program on a Windows runner, builds the Linux folder's
   toolchain in a Debian 11 container with no compiler, signs the four files' build provenance (the `attest` job:
   an attestation GitHub stores, checked there against each file) and opens a **draft**
   pre-release with them. Read the draft and publish it by hand.
4. Publishing runs `.github/workflows/release-check.yml`, which checks the published release against the tag
   (`tools/release/release_check.py`): title, pre-release flag, the files, their sums, and the links.
5. After publishing, merge `release/vX.Y.Z` into `main` through a pull request ("Release vX.Y.Z"), so `main` holds
   the released content.

A dry run (Actions, release, "Run workflow") builds the files and previews the notes without publishing anything.
Its "attest" box also runs the `attest` job on the dry run's files: tick it to try that job before a tag (after a
change to it, or to the repository's settings), and leave it off otherwise, since what it signs goes to Sigstore's
public log for good.

## Release criteria for v1.0.0 (playable)

1. **The whole campaign** (levels 1 to 11) played from start to end on Linux and on Windows, each level checked
   against reference footage of the PS3 game, with no crash, hang or missing effect that changes play.
2. **Saves** made at checkpoints load back and continue, end to end.
3. **An installer or first-run build** that checks the player's own files and builds the port on their machine, on
   Linux and on Windows, without a developer setup.
4. **60 fps steady** on the default settings on the tested hardware, and the known issues of the 144 Hz mode either
   fixed or the mode marked experimental.
5. **Tested on more than one machine**: at least one clean Windows install and one GPU vendor other than NVIDIA.
6. **The docs match the release:** features, known issues, requirements and getting your files.
7. **Accurate label:** the README and release notes say what is translated, what is reimplemented and what is native,
   and how AI was used (README, "How AI was used").
8. **No emulator tells:** release builds expose none of the runtime's debug UI, hotkeys, overlays or diagnostic
   switches by default; only the port's own settings, styled like the game.

The numbers here are targets, not a statement about today: see the README's [Status](../README.md#status) table for
what works now.

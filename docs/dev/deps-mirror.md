# Third-party downloads served from this repository

The build downloads its toolchain and libraries from the places `tools/release/toolchain.json` names, each checked
against its SHA-256. Most of those places keep old versions for good. BtbN/FFmpeg-Builds did not: it removes most
dated builds after a while, and when the pinned one went away, 0.5.0's release could not be built. So the FFmpeg the
port uses is served from a release of this repository. Since 0.9.0 it is also the port's own build: a minimal FFmpeg
under the LGPL-2.1-or-later, made by `tools/release/build_ffmpeg.py` from FFmpeg's release tarball.

## How it works

- An entry with an `upstream_url` (today `ffmpeg-src`, FFmpeg's release tarball from ffmpeg.org) has its `url` under
  this repository's releases, `https://github.com/gustavomorinaga/project-vekta/releases/download/<tag>/<file>`;
  `upstream_url` is where the file came from, under the same file name. An entry with a `build` (today `ffmpeg` and
  `ffmpeg-linux`) is made by the script it names and has its `url` there too, with no `upstream_url`.
  `fetch_toolchain.py --check` refuses an entry that breaks these rules.
- The release `deps-ffmpeg-<version>` (today `deps-ffmpeg-9.0.3-vekta1`) holds FFmpeg's release tarball byte for
  byte (the source, for the LGPL), the two builds (`ffmpeg-<version>-win64-lgpl-2.1-shared.zip` and
  `ffmpeg-<version>-linux64-lgpl-2.1-shared.tar.xz`), `build_ffmpeg.py` itself and a `.sha256` beside each. It is a
  pre-release that is never marked "latest", so the releases page and the website still point at the port's own
  versions; `release-check.yml` skips `deps-*` tags.
- The SHA-256 the build checks is the one in `toolchain.json`: the file is the one the maintainer tested, wherever it
  is served from.

## The FFmpeg build

`tools/release/build_ffmpeg.py` turns every FFmpeg component and external library off and then on only what the
game's 30 movies need (AVI files with MPEG-4 Part 2 video and MP3 audio): the avi demuxer, the mpeg4, mp3float and
mp3 decoders, the mpeg4video and mpegaudio parsers, the file protocol, libswscale and libswresample. Neither
`--enable-gpl`, `--enable-nonfree` nor `--enable-version3` is given, and the script reads the licence back from each
built library and refuses anything but "LGPL version 2.1 or later" (`--check-licence DIR` does only that, on any
FFmpeg folder). It builds with the pinned Zig for glibc 2.31 (Linux) and the pinned llvm-mingw (Windows), in-tree in a
fresh copy with the tools found by `PATH`, so no path of the machine reaches the libraries, and packs with sorted
members and one fixed time, so that the same pins make the same bytes (two builds on the maintainer's machine, in
different folders, gave the same SHA-256 for both archives, 2026-12-11). It runs on Linux only.

The source is taken from FFmpeg's own site first, as the workflow does: `ffmpeg-src`'s `url` exists only once the
release is published, and `build_ffmpeg.py` does not fall back to `upstream_url` by itself.

```sh
tools/release/fetch_toolchain.py --only zig,llvm-mingw-linux                        # the toolchains
tools/release/mirror_deps.py --names ffmpeg-src --out work/ffmpeg-build              # the source, from upstream_url, checked against its pin
KZ_JOBS=4 tools/release/build_ffmpeg.py --out work/ffmpeg-build --offline            # both builds and their .sha256
```

`tools/movie-check.sh` then decodes every movie of the game with the result (`KZ_FFMPEG=<the unpacked archive>`;
`--win` builds the Windows checker to run beside the DLLs on Windows).

## Moving the FFmpeg pin

A new FFmpeg release, or any change to `build_ffmpeg.py` that changes what it builds, is a new version and so a new
tag: a published tag or asset is never replaced.

1. In `toolchain.json`, change `ffmpeg-src`'s `version`, `sha256` and the tag in its `url` (check the tarball's
   signature, `ffmpeg-<version>.tar.xz.asc`, with FFmpeg's release signing key), and the `version` of `ffmpeg` and
   `ffmpeg-linux` (`<FFmpeg version>-vekta<n>`). Set their `sha256` to `TO-FILL` and run
   `tools/release/mirror_deps.py --names ffmpeg-src --out <dir>` (the new tag does not exist yet, so the source comes
   from `upstream_url`), then `tools/release/build_ffmpeg.py --out <dir> --offline --fill`, which writes the hashes
   of what it built. Run `tools/movie-check.sh` with each build (Linux, and `--win` on Windows) before merging.
2. Merge it, then run the **deps-mirror** workflow (Actions, "Run workflow") from the branch it was merged into
   (until it publishes, the new `url`s do not exist and the builds that fetch FFmpeg fail): first without `publish`
   (a dry run: it downloads the source, checks its pin, builds both archives again with `--strict`, which fails
   unless each is the pin, and keeps them as an artifact), then with `publish`. It creates `deps-ffmpeg-<version>` at
   that commit and uploads what the release does not have yet; an asset already there is checked against the pin and
   kept.
3. Run `release.yml`'s dry run (workflow_dispatch) before tagging a version that uses it.

The first release, `deps-ffmpeg-n9.0.2-57-gd838f9f9ae` (BtbN's autobuild-2026-11-16-15-29, the pin of 0.5.1 to
0.8.2, LGPL-3.0 with other libraries built in), was published by hand with the two builds and their `.sha256`, and
the workflow then added FFmpeg's source for that build. It stays for the releases that used it.

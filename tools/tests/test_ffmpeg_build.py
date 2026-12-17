#!/usr/bin/env python3
"""Host test for tools/release/build_ffmpeg.py, the port's own minimal FFmpeg (no FFmpeg build, no network):

- the configure line asks for no GPL, nonfree or version-3 part, turns off every component and external library,
  and turns on only what the game's movies need (avi, mpeg4, mp3) and what port/kz1hd/ffmpeg_dyn.h loads;
- --check-licence passes libraries that say "LGPL version 2.1 or later" and refuses LGPL 3 (the BtbN build it
  replaces), a configuration with --enable-gpl, --enable-nonfree or --enable-version3, a library with no licence
  string and a missing library;
- the archives are the same bytes whatever the files' times and the folder they were staged in, and unpack with
  fetch_toolchain.py, links included, to what the Linux and Windows deps scripts read;
- the ffmpeg and ffmpeg-linux pins are built by this script and served with ffmpeg-src from one release."""
import os
import pathlib
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
REL = ROOT / "tools" / "release"
sys.path.insert(0, str(REL))
import build_ffmpeg as bf  # noqa: E402
import fetch_toolchain as ft  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print(f"FAIL: {what}")


# the configure line
line = bf.CONFIGURE + bf.TARGET["linux"] + bf.TARGET["windows"]
check(not any(a.startswith(("--enable-gpl", "--enable-nonfree", "--enable-version3")) for a in line),
      "no GPL, nonfree or version-3 part is asked for")
for a in ("--disable-everything", "--disable-autodetect", "--disable-programs", "--disable-network",
          "--enable-demuxer=avi", "--enable-decoder=mpeg4,mp3float,mp3", "--enable-protocol=file"):
    check(a in bf.CONFIGURE, f"configure gets {a}")
enabled = [a for a in bf.CONFIGURE if a.startswith("--enable-") and "=" in a]
check(len(enabled) == 4, f"only the demuxer, decoders, parsers and protocol are turned on: {enabled}")
dyn = (ROOT / "port" / "kz1hd" / "ffmpeg_dyn.h").read_text()
check('{ "avutil", "avcodec", "avformat", "swscale", "swresample" }' in dyn and set(bf.LIBS) ==
      {"avutil", "avcodec", "avformat", "swscale", "swresample"}, "the licence check covers every library the loader opens")


def lib(dirpath, name, licence=b"LGPL version 2.1 or later", config=b"--prefix=/ffmpeg --enable-shared"):
    p = dirpath / name
    p.write_bytes(b"\x7fELF\0junk\0" + config + b"\0lib" + name.split("-")[0].split(".")[0].removeprefix("lib")
                  .encode() + b" license: " + licence + b"\0tail")
    return p


with tempfile.TemporaryDirectory() as td:
    tmp = pathlib.Path(td)
    good = tmp / "good"
    good.mkdir()
    for n in bf.LIBS:
        lib(good, f"lib{n}.so.9.1.0")
        (good / f"lib{n}.so.9").symlink_to(f"lib{n}.so.9.1.0")
    libs = bf.libraries(str(good))
    check(len(libs) == 5, f"the libraries are the real files, not the links: {libs}")
    check(bf.check_licence(libs) == [], f"LGPL 2.1 or later passes: {bf.check_licence(libs)}")
    r = subprocess.run([sys.executable, str(REL / "build_ffmpeg.py"), "--check-licence", str(good)],
                       capture_output=True, text=True)
    check(r.returncode == 0 and "LGPL version 2.1 or later" in r.stdout, "--check-licence passes: " + r.stderr)

    win = tmp / "win"
    win.mkdir()
    for n in bf.LIBS:
        lib(win, f"{n}-9.dll")
    check(bf.check_licence(bf.libraries(str(win))) == [], "the Windows DLLs are read the same way")

    for what, kw in (("LGPL 3", {"licence": b"LGPL version 3 or later"}),
                     ("GPL", {"licence": b"GPL version 2 or later"}),
                     ("--enable-gpl", {"config": b"--enable-shared --enable-gpl"}),
                     ("--enable-nonfree", {"config": b"--enable-nonfree --enable-shared"}),
                     ("--enable-version3", {"config": b"--enable-version3"})):
        bad = tmp / what.strip("-").replace(" ", "")
        bad.mkdir()
        for n in bf.LIBS:
            lib(bad, f"lib{n}.so.9.1.0", **({} if n != "avcodec" else kw))
        check(len(bf.check_licence(bf.libraries(str(bad)))) == 1, f"a library with {what} is refused")
        r = subprocess.run([sys.executable, str(REL / "build_ffmpeg.py"), "--check-licence", str(bad)],
                           capture_output=True, text=True)
        check(r.returncode == 1 and "libavcodec" in r.stderr, f"--check-licence fails on {what}: {r.stderr}")
    (good / "libswscale.so.9.1.0").write_bytes(b"\x7fELF no strings")
    probs = bf.check_licence(bf.libraries(str(good)))
    check(any("no licence string" in p for p in probs) and any("libswscale" in p for p in probs),
          f"a library without its licence string, and so a missing library, is refused: {probs}")
    r = subprocess.run([sys.executable, str(REL / "build_ffmpeg.py"), "--check-licence", str(tmp / "win" / "x")],
                       capture_output=True, text=True)
    check(r.returncode == 1, "--check-licence on a folder without libraries fails")

    # archives: the same bytes from two stagings made at different times in different folders
    def stage(at, when):
        (at / "lib").mkdir(parents=True)
        (at / "include" / "libavutil").mkdir(parents=True)
        (at / "lib" / "libavutil.so.61.1.103").write_bytes(b"\x7fELF lib")
        (at / "lib" / "libavutil.so.61").symlink_to("libavutil.so.61.1.103")
        (at / "include" / "libavutil" / "avutil.h").write_text("#define X 1\n")
        (at / "README.txt").write_text("r\n")
        for p in at.rglob("*"):
            os.utime(p, (when, when), follow_symlinks=False)
        return at
    a, b = stage(tmp / "s1" / "x", time.time()), stage(tmp / "other" / "y", 1_000_000_000)
    os.chmod(b / "README.txt", 0o600)
    for ext in ("tar.xz", "zip"):
        fa, fb = tmp / f"a.{ext}", tmp / f"b.{ext}"
        bf.pack(str(a), "ffmpeg-top", str(fa))
        bf.pack(str(b), "ffmpeg-top", str(fb))
        check(fa.read_bytes() == fb.read_bytes(), f"the .{ext} is the same bytes from either staging")
        out = tmp / f"un-{ext}"
        ft.unpack(str(fa), ext, str(out), True)
        check((out / "lib" / "libavutil.so.61.1.103").read_bytes() == b"\x7fELF lib" and
              (out / "include" / "libavutil" / "avutil.h").is_file(), f"the .{ext} unpacks under its top folder")
        if ext == "tar.xz":
            check(os.readlink(out / "lib" / "libavutil.so.61") == "libavutil.so.61.1.103", "the tar keeps the links")

# the pins
m = ft.load()
by = {e["name"]: e for e in m["components"]}
for name in ("ffmpeg", "ffmpeg-linux"):
    e = by[name]
    check(e.get("build") == "tools/release/build_ffmpeg.py" and "upstream_url" not in e, f"{name} is built here")
    check(ft.expand(e)["url"].rsplit("/", 1)[1].startswith(f"ffmpeg-{e['version']}-")
          and "lgpl-2.1" in ft.expand(e)["url"], f"{name}'s file says its version and licence")
check(by["ffmpeg-src"]["upstream_url"].startswith("https://ffmpeg.org/releases/") and by["ffmpeg-src"]["host"] == "build",
      "the source is FFmpeg's release tarball, fetched only for the build")
check(by["ffmpeg"]["version"].startswith(by["ffmpeg-src"]["version"] + "-"), "the builds name the source's version")

if fails:
    print(f"test_ffmpeg_build: {fails} failure(s)")
    sys.exit(1)
print("test_ffmpeg_build: ok")

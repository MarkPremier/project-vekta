#!/usr/bin/env python3
"""Build the port's own minimal FFmpeg (LGPL-2.1-or-later) for Linux and Windows from FFmpeg's release tarball, with
the pinned toolchains, into the archives tools/release/toolchain.json pins (entries ffmpeg-linux and ffmpeg):

    tools/release/build_ffmpeg.py --out DIR [--target linux|windows|all] [--cache DIR] [--jobs N] [--offline] [--strict]
    tools/release/build_ffmpeg.py --check-licence DIR

What it holds: only what the game's 30 movies need (AVI files with MPEG-4 Part 2 video, DX50, and MP3 audio; read
with ffprobe from the installed game's Movies folder, 2026-12-11) and what port/kz1hd/sail.cpp calls (ffmpeg_dyn.h):
libavformat with the avi demuxer and the file protocol, libavcodec with the mpeg4, mp3float and mp3 decoders and the
mpeg4video and mpegaudio parsers, libswscale, libswresample and libavutil. No external library (--disable-autodetect),
no program, no hardware decoding, no network, no assembly files (--disable-x86asm: NASM would be one more pinned tool;
the C code decodes the 1280x720 movies). Neither --enable-gpl, --enable-nonfree nor --enable-version3 is given, so
the licence is LGPL version 2.1 or later; --check-licence reads it back from the built libraries and refuses anything
else, and the build runs it before packing.

The source is the ffmpeg-src entry (FFmpeg's signed release tarball, served beside the builds); the compilers are the
pinned Zig for x86_64-linux-gnu.2.31 (tools/release/zig/, the Linux folder's toolchain) and the pinned llvm-mingw
(llvm-mingw-linux) for Windows, both from --cache (fetch_toolchain.py --only zig,llvm-mingw-linux,ffmpeg-src). The
build is in-tree in a fresh copy, with tools named by PATH, so no path of this machine reaches the libraries (their
configuration string and __FILE__); the archives have sorted members, one fixed time and no owner, so the same pins
make the same bytes. --strict refuses an archive whose SHA-256 is not the pin: the deps-mirror workflow builds them
again with it and publishes only what matches. A pin still TO-FILL is written from the build (--fill).
Linux only (configure and make). Exit 0 = built, 1 = a step or a check failed, 2 = usage. Standard library only.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
import fetch_toolchain as ft  # noqa: E402

LIBS = ("avutil", "avcodec", "avformat", "swscale", "swresample")
# Every component off, then only these on (configure's names). The game's movies: avi + mpeg4 (DX50) + mp3.
CONFIGURE = ["--prefix=/ffmpeg", "--enable-shared", "--disable-static", "--disable-programs", "--disable-doc",
             "--disable-debug", "--disable-stripping", "--disable-autodetect", "--disable-x86asm",
             "--disable-network", "--disable-avdevice", "--disable-avfilter", "--disable-everything",
             "--enable-protocol=file", "--enable-demuxer=avi", "--enable-decoder=mpeg4,mp3float,mp3",
             "--enable-parser=mpeg4video,mpegaudio", "--enable-swscale", "--enable-swresample",
             "--enable-cross-compile", "--arch=x86_64",
             # no debug information: the C runtime's own objects carry some, with the folder they were linked in
             "--extra-ldflags=-Wl,-S"]
TARGET = {
    # tools/release/zig/ holds cc, ar and ranlib (Zig for glibc 2.31); nm only reads configure's test objects
    "linux": ["--target-os=linux", "--enable-pthreads", "--cc=cc", "--ar=ar", "--ranlib=ranlib", "--nm=nm"],
    "windows": ["--target-os=mingw32", "--enable-w32threads", "--cross-prefix=x86_64-w64-mingw32-",
                "--cc=x86_64-w64-mingw32-clang"],
}
ENTRY = {"linux": "ffmpeg-linux", "windows": "ffmpeg"}
BAD = re.compile(rb"--enable-(gpl|nonfree|version3)\b")
LICENCE_RX = re.compile(rb"lib(\w+) license: ([^\0]*)\0")
LGPL21 = b"LGPL version 2.1 or later"
FIXED_TIME = 315532800   # 1980-01-01 00:00:00 UTC, the earliest a zip can hold


def check_licence(paths):
    """Problems with the built libraries' licence, as strings: [] when every one says LGPL version 2.1 or later and
    none was configured with --enable-gpl, --enable-nonfree or --enable-version3. Reads the strings FFmpeg compiles
    into each library (avutil_license() and the configuration avutil_configuration() returns)."""
    out, seen = [], set()
    for p in paths:
        with open(p, "rb") as f:
            data = f.read()
        lic = LICENCE_RX.findall(data)
        if not lic:
            out.append(f"{os.path.basename(p)}: no licence string")
        for lib, text in lic:
            seen.add(lib.decode())
            if text != LGPL21:
                out.append(f"{os.path.basename(p)}: lib{lib.decode()} is {text.decode(errors='replace')!r}")
        m = BAD.search(data)
        if m:
            out.append(f"{os.path.basename(p)}: configured with {m.group(0).decode()}")
    missing = [n for n in LIBS if n not in seen]
    if missing:
        out.append("no library says it is " + ", ".join("lib" + n for n in missing))
    return out


def libraries(tree):
    """The shared libraries under tree (the .so.M.m.p files or the DLLs)."""
    out = []
    for d, _, files in os.walk(tree):
        out += [os.path.join(d, f) for f in files if re.fullmatch(r"(lib\w+\.so\.\d+\.\d+\.\d+|\w+-\d+\.dll)", f)
                and not os.path.islink(os.path.join(d, f))]
    return sorted(out)


def members(stage):
    """(relative path, full path) of everything under stage, sorted, folders first in their own order."""
    out = []
    for d, dirs, files in os.walk(stage):
        dirs.sort()
        for n in [*dirs, *sorted(files)]:
            full = os.path.join(d, n)
            out.append((os.path.relpath(full, stage).replace(os.sep, "/"), full))
    return sorted(out)


def pack(stage, top, dest):
    """stage as dest (.tar.xz or .zip) under the folder top, with nothing that changes between two builds."""
    tmp = dest + ".part"
    if dest.endswith(".zip"):
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
            for rel, full in members(stage):
                if os.path.isdir(full):
                    continue
                zi = zipfile.ZipInfo(f"{top}/{rel}", (1980, 1, 1, 0, 0, 0))
                zi.external_attr = 0o644 << 16
                zi.compress_type = zipfile.ZIP_DEFLATED
                with open(full, "rb") as f:
                    z.writestr(zi, f.read(), compresslevel=9)
    else:
        with tarfile.open(tmp, "w:xz", format=tarfile.PAX_FORMAT, preset=9) as t:
            def norm(ti):
                ti.uid = ti.gid = 0
                ti.uname = ti.gname = ""
                ti.mtime = FIXED_TIME
                ti.mode = 0o755 if ti.isdir() else 0o644
                ti.pax_headers = {}
                return ti
            t.add(stage, top, recursive=False, filter=norm)
            for rel, full in members(stage):
                t.add(full, f"{top}/{rel}", recursive=False, filter=norm)
    os.replace(tmp, dest)


def run(cmd, cwd, env, log):
    log.write("$ " + " ".join(cmd) + "\n")
    log.flush()
    if subprocess.run(cmd, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT).returncode != 0:
        raise RuntimeError(f"{' '.join(cmd[:2])} failed in {cwd}")


def build(target, src, cache, out_dir, jobs, tmp, manifest, strict=False, fill=False):
    """Configure, build and pack one target; returns the archive's path."""
    e = ft.expand(next(c for c in manifest["components"] if c["name"] == ENTRY[target]))
    fname = e["url"].rsplit("/", 1)[1]
    top = re.sub(r"\.(zip|tar\.xz)$", "", fname)
    tree = os.path.join(tmp, target, "src")
    shutil.copytree(src, tree, symlinks=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith(("CC", "CFLAGS", "LDFLAGS", "CPPFLAGS"))}
    env.update(LC_ALL="C", TZ="UTC", SOURCE_DATE_EPOCH=str(FIXED_TIME))
    if target == "linux":
        env["KZ_ZIG"] = os.path.join(cache, "zig", "zig")
        env["ZIG_GLOBAL_CACHE_DIR"] = os.path.join(tmp, "zig-cache")
        first = os.path.join(HERE, "zig")
    else:
        first = os.path.join(cache, "llvm-mingw-linux", "bin")
    env["PATH"] = os.pathsep.join([first, env.get("PATH", "")])
    stage = os.path.join(tmp, target, "stage")
    with open(os.path.join(tmp, f"{target}.log"), "w", encoding="utf-8") as log:
        print(f"{target}: configure", flush=True)
        run(["./configure", *CONFIGURE, *TARGET[target]], tree, env, log)
        if target == "linux":
            # Zig links sysctl() from its glibc 2.31 stubs but ships only the newest glibc's headers, which dropped
            # sys/sysctl.h; libavutil/cpu.c uses it only on the BSDs and macOS
            h = os.path.join(tree, "config.h")
            with open(h, encoding="utf-8") as f:
                text = f.read()
            with open(h, "w", encoding="utf-8") as f:
                f.write(text.replace("#define HAVE_SYSCTL 1\n", "#define HAVE_SYSCTL 0\n"))
        print(f"{target}: make -j{jobs}", flush=True)
        run(["make", f"-j{jobs}"], tree, env, log)
        run(["make", "install", f"DESTDIR={stage}"], tree, env, log)
    inst = os.path.join(stage, "ffmpeg")
    shutil.rmtree(os.path.join(inst, "share"), ignore_errors=True)
    shutil.rmtree(os.path.join(inst, "lib", "pkgconfig"), ignore_errors=True)   # they name the prefix only
    problems = check_licence(libraries(inst))
    if problems:
        raise RuntimeError("licence check: " + "; ".join(problems))
    shutil.copy(os.path.join(tree, "COPYING.LGPLv2.1"), os.path.join(inst, "COPYING.LGPLv2.1"))
    with open(os.path.join(inst, "README.txt"), "w", encoding="utf-8", newline="\n") as f:
        f.write(f"FFmpeg {os.path.basename(src).split('-', 1)[1]}, built by Project Vekta's "
                "tools/release/build_ffmpeg.py: only what the game's movies need. LGPL version 2.1 or later\n"
                "(COPYING.LGPLv2.1). The source is the ffmpeg-<version>.tar.xz beside this file in the same release\n"
                "(FFmpeg's own signed release tarball), and the build script is in the repository at the release's\n"
                f"tag. Configured with:\n  {' '.join(CONFIGURE + TARGET[target])}\n")
    os.makedirs(out_dir, exist_ok=True)
    dest = os.path.join(out_dir, fname)
    pack(inst, top, dest)
    got = ft.sha256_file(dest)
    with open(dest + ".sha256", "w", encoding="utf-8", newline="\n") as f:
        f.write(f"{got}  {fname}\n")
    print(f"{ENTRY[target]}: {fname} {got}" + ("" if got == e["sha256"] else f" (the pin is {e['sha256']})"),
          flush=True)
    if fill and e["sha256"] == ft.TO_FILL:
        ft.fill_hash(ft.MANIFEST, ENTRY[target], got)
    elif strict and got != e["sha256"]:
        os.remove(dest)
        raise RuntimeError(f"{fname}: SHA-256 {got} is not the pin {e['sha256']}; deleted it")
    return dest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out")
    ap.add_argument("--target", choices=("linux", "windows", "all"), default="all")
    ap.add_argument("--cache", default=os.path.join(ROOT, "work", "toolchain-cache"))
    ap.add_argument("--jobs", type=int, default=int(os.environ.get("KZ_JOBS", "0") or 0) or os.cpu_count() or 2)
    ap.add_argument("--offline", action="store_true", help="the source only from <cache>/downloads")
    ap.add_argument("--strict", action="store_true", help="an archive whose SHA-256 is not the pin is an error")
    ap.add_argument("--fill", action="store_true", help="write the SHA-256 into a pin that is TO-FILL")
    ap.add_argument("--check-licence", metavar="DIR", help="only check the libraries under DIR")
    a = ap.parse_args(argv)
    if a.check_licence:
        libs = libraries(a.check_licence)
        problems = check_licence(libs) if libs else [f"no FFmpeg library under {a.check_licence}"]
        for p in problems:
            print(f"build_ffmpeg: {p}", file=sys.stderr)
        if not problems:
            print(f"build_ffmpeg: {len(libs)} libraries, LGPL version 2.1 or later")
        return 1 if problems else 0
    if not a.out:
        ap.error("--out is needed to build")
    m = ft.load()
    src_entry = next(c for c in m["components"] if c["name"] == "ffmpeg-src")
    need = {"linux": "zig/zig", "windows": "llvm-mingw-linux/bin/x86_64-w64-mingw32-clang"}
    targets = ("linux", "windows") if a.target == "all" else (a.target,)
    missing = [p.split("/")[0] for t in targets for p in [need[t]] if not os.path.isfile(os.path.join(a.cache, p))]
    if missing:
        print(f"build_ffmpeg: not in {a.cache}: {', '.join(missing)} (fetch_toolchain.py --only "
              f"{','.join(missing)})", file=sys.stderr)
        return 1
    try:
        src = ft.fetch_one(src_entry, a.cache, offline=a.offline)
        with tempfile.TemporaryDirectory(prefix="kz-ffmpeg-") as tmp:
            # the tree's folder name says the version (README.txt); fetch_one strips it
            named = os.path.join(tmp, "ffmpeg-" + src_entry["version"])
            os.symlink(src, named)
            for t in targets:
                try:
                    build(t, named, a.cache, a.out, a.jobs, tmp, m, a.strict, a.fill)
                except RuntimeError:
                    log = os.path.join(tmp, f"{t}.log")
                    if os.path.isfile(log):
                        with open(log, encoding="utf-8", errors="replace") as f:
                            sys.stderr.write("".join(f.readlines()[-40:]))
                    raise
    except (OSError, ValueError, RuntimeError) as ex:
        print(f"build_ffmpeg: {ex}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

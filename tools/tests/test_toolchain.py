#!/usr/bin/env python3
"""Host test for tools/release/fetch_toolchain.py and the manifest tools/release/toolchain.json: the manifest is
sound; entries are picked by host; a download is checked against its pin, unpacked (zip, tar.gz, tar.xz, with and
without the top folder) and kept for the next run; a wrong hash is refused and deleted; a TO-FILL hash is refused
unless --fill, which writes the hash into the manifest; --offline never opens a URL; unsafe archive members (an
absolute path, "..", a zip symlink, a tar link out of the tree) are refused; build_win_deps.py names what is not
fetched yet; an entry served from our own releases (upstream_url, or build for one built here) is sound, and
mirror_deps.py stages its upstream file only when the hash is the pin. No network: the downloads come from a stand-in opener."""
import hashlib
import io
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
REL = ROOT / "tools" / "release"
sys.path.insert(0, str(REL))
import fetch_toolchain as ft  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


def zip_bytes(members, top="pkg-1.0/"):
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as z:
        for name, data in members.items():
            z.writestr(top + name, data)
    return b.getvalue()


def tar_bytes(members, mode="w:gz", top="pkg-1.0/", links=()):
    b = io.BytesIO()
    with tarfile.open(fileobj=b, mode=mode) as t:
        for name, data in members.items():
            info = tarfile.TarInfo(top + name)
            info.size, info.mode = len(data), 0o755 if name.endswith(".sh") else 0o644
            t.addfile(info, io.BytesIO(data))
        for name, target in links:
            info = tarfile.TarInfo(top + name)
            info.type, info.linkname = tarfile.SYMTYPE, target
            t.addfile(info)
    return b.getvalue()


class Opener:
    def __init__(self, files):
        self.files, self.calls = files, []

    def __call__(self, url):
        self.calls.append(url)
        return io.BytesIO(self.files[url])


def entry(name, url, data, archive, sha=None, strip=True, host="any"):
    return {"name": name, "host": host, "version": "1.0", "pin": "confirmed", "release_page": "https://example.org/",
            "url": url, "sha256": sha or hashlib.sha256(data).hexdigest(), "archive": archive, "strip_top": strip,
            "license": "MIT"}


# the real manifest
m = ft.load()
check(ft.validate(m) == [], f"toolchain.json is sound: {ft.validate(m)}")
strict = ft.validate(m, strict=True)
check(all("TO-" in p for p in strict), f"--strict only names what is still to fill or confirm: {strict}")
names = lambda host: {e["name"] for e in ft.entries_for(m, host)}  # noqa: E731
check("llvm-mingw-linux" in names("linux") and "llvm-mingw" not in names("linux"), "linux takes the cross compiler")
check({"llvm-mingw", "cmake", "ninja", "python"} <= names("windows") and "llvm-mingw-linux" not in names("windows"),
      "windows takes the Windows-hosted tools")
check({"sdl2", "zlib", "glslang", "vulkan-headers"} <= names("linux") & names("windows"), "the libraries go to both")
by = {e["name"]: e for e in m["components"]}
check(by["llvm-mingw"]["sha256"] == "317492c456aa27ee607a5919f1d2d38dcdc1112516a24d0bf4b00d078f52d17a",
      "the Windows llvm-mingw pin is Project Pyrrhus's")
check(ft.expand(by["zlib"])["url"].endswith("/v1.3.1/zlib-1.3.1.tar.gz"), "{version} is filled into the url")
bad = json.loads(json.dumps(m))
bad["components"][0]["url"] = "http://x.org/a.zip"
bad["components"][1]["sha256"] = "abc"
bad["components"][2]["host"] = "mac"
check(len(ft.validate(bad)) == 3, f"a plain-http url, a short hash and an unknown host are reported: {ft.validate(bad)}")

with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    cache = str(tmp / "cache")
    z = zip_bytes({"bin/tool.exe": b"exe", "LICENSE": b"MIT"})
    tg = tar_bytes({"include/a.h": b"h", "run.sh": b"#!/bin/sh"}, links=[("include/b.h", "a.h")])
    tx = tar_bytes({"lib/x.a": b"a"}, mode="w:xz")
    files = {"https://example.org/z.zip": z, "https://example.org/t.tar.gz": tg, "https://example.org/x.tar.xz": tx}
    op = Opener(files)
    out = io.StringIO()
    t1 = ft.fetch_one(entry("zz", "https://example.org/z.zip", z, "zip"), cache, opener=op, out=out)
    check(open(os.path.join(t1, "bin", "tool.exe"), "rb").read() == b"exe", "a zip is unpacked without its top folder")
    t2 = ft.fetch_one(entry("tt", "https://example.org/t.tar.gz", tg, "tar.gz"), cache, opener=op, out=out)
    check(os.readlink(os.path.join(t2, "include", "b.h")) == "a.h" and os.access(os.path.join(t2, "run.sh"), os.X_OK),
          "a tar.gz keeps its links inside the tree and its modes")
    t3 = ft.fetch_one(entry("xx", "https://example.org/x.tar.xz", tx, "tar.xz", strip=False), cache, opener=op, out=out)
    check(os.path.isfile(os.path.join(t3, "pkg-1.0", "lib", "x.a")), "a tar.xz is unpacked, with its top folder")
    n = len(op.calls)
    ft.fetch_one(entry("zz", "https://example.org/z.zip", z, "zip"), cache, opener=op, out=out)
    check(len(op.calls) == n, "an entry already unpacked from its pin is not fetched again")

    files["https://example.org/bad.zip"] = z
    e = entry("bad", "https://example.org/bad.zip", z, "zip", sha="0" * 64)
    try:
        ft.fetch_one(e, cache, opener=op, out=out)
        check(False, "a wrong hash is refused")
    except ValueError as err:
        check("pin is" in str(err) and not os.path.exists(os.path.join(cache, "downloads", "bad.zip")),
              "a wrong hash is refused and its download deleted")
    check(not os.path.exists(os.path.join(cache, "bad")), "nothing is unpacked from a wrong download")

    # TO-FILL: refused, then --fill writes the hash into the manifest
    man = tmp / "toolchain.json"
    fill_e = entry("fillme", "https://example.org/t.tar.gz", tg, "tar.gz", sha=ft.TO_FILL)
    man.write_text(json.dumps({"format": 1, "components": [entry("other", "https://example.org/z.zip", z, "zip",
                                                                  sha=ft.TO_FILL), fill_e]}, indent=1) + "\n")
    try:
        ft.fetch_one(fill_e, cache, manifest_path=str(man), opener=op, out=out)
        check(False, "TO-FILL is refused without --fill")
    except ValueError:
        pass
    ft.fetch_one(fill_e, cache, fill=True, manifest_path=str(man), opener=op, out=out)
    got = {c["name"]: c["sha256"] for c in json.loads(man.read_text())["components"]}
    check(got == {"other": ft.TO_FILL, "fillme": hashlib.sha256(tg).hexdigest()},
          f"--fill writes the hash of that entry only: {got}")

    # --offline: the download in the cache with the pinned hash, never the network
    shutil.rmtree(os.path.join(cache, "zz"))
    n = len(op.calls)
    ft.fetch_one(entry("zz", "https://example.org/z.zip", z, "zip"), cache, offline=True, opener=op, out=out)
    check(len(op.calls) == n and os.path.isdir(os.path.join(cache, "zz")), "--offline unpacks the cached download")
    try:
        ft.fetch_one(entry("nope", "https://example.org/none.zip", b"x", "zip"), cache, offline=True, opener=op, out=out)
        check(False, "--offline without the download is refused")
    except ValueError:
        pass

    # unsafe members
    for what, data, kind in [
            ("an absolute path", zip_bytes({"x": b"x"}, top="/abs/"), "zip"),
            ("a '..' path", zip_bytes({"../../evil": b"x"}, top=""), "zip"),
            ("a tar link out of the tree", tar_bytes({"a": b"a"}, links=[("l", "../../../etc/passwd")]), "tar.gz")]:
        p = tmp / f"u.{kind}"
        p.write_bytes(data)
        try:
            ft.unpack(str(p), kind, str(tmp / ("out-" + what.replace(" ", "-"))), True)
            check(False, f"{what} is refused")
        except ValueError:
            pass
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w") as zf:
        info = zipfile.ZipInfo("pkg/link")
        info.external_attr = (0o120777) << 16
        zf.writestr(info, "target")
    (tmp / "s.zip").write_bytes(b.getvalue())
    try:
        ft.unpack(str(tmp / "s.zip"), "zip", str(tmp / "out-sym"), True)
        check(False, "a zip symlink is refused")
    except ValueError:
        pass

    # build_win_deps names what is missing
    r = subprocess.run([sys.executable, str(REL / "build_win_deps.py"), "--cache", str(tmp / "empty"),
                        "--prefix", str(tmp / "deps")], capture_output=True, text=True)
    check(r.returncode == 1 and "llvm-mingw-linux" in r.stderr and "glslang" in r.stderr,
          "build_win_deps names what is not fetched: " + r.stderr)

# entries served from this repository's own releases (upstream_url) and tools/release/mirror_deps.py
import mirror_deps as md  # noqa: E402

real = ft.load()
for name in ("ffmpeg", "ffmpeg-linux", "ffmpeg-src"):
    e = next(c for c in real["components"] if c["name"] == name)
    check(("upstream_url" in e) != ("build" in e) and ft.expand(e)["url"].startswith(ft.OWN_RELEASES),
          f"{name} is served from this repository's own release, downloaded upstream or built here")
check(len({md.release_tag(ft.expand(c)["url"]) for c in real["components"] if c["name"].startswith("ffmpeg")}) == 1,
      "FFmpeg's source and its two builds share one release")
with tempfile.TemporaryDirectory() as td:
    tmp = pathlib.Path(td)
    data = zip_bytes({"bin/a.dll": b"dll"})
    own = ft.OWN_RELEASES + "deps-pkg-{version}/pkg-{version}.zip"

    def mirrored(sha, url=own, up="https://example.org/up/pkg-{version}.zip"):
        return {"format": 1, "components": [{"name": "pkg", "host": "any", "version": "1.0", "pin": "confirmed",
                "release_page": "https://example.org", "url": url, "upstream_url": up, "sha256": sha,
                "archive": "zip", "license": "MIT"}]}
    good = hashlib.sha256(data).hexdigest()
    check(ft.validate(mirrored(good)) == [], "an upstream_url entry under our releases is sound")
    check(any("upstream_url" in p for p in ft.validate(mirrored(good, url="https://example.org/pkg-{version}.zip"))),
          "an upstream_url entry whose url is not our release is refused")
    check(any("different files" in p for p in ft.validate(mirrored(good, up="https://example.org/other.zip"))),
          "url and upstream_url must name the same file")
    op = Opener({"https://example.org/up/pkg-1.0.zip": data})
    out = io.StringIO()
    tag = md.stage(mirrored(good), ["pkg"], str(tmp / "out"), str(tmp / "cache"), opener=op, out=out)
    check(tag == "deps-pkg-1.0", "the release tag comes from the url: " + tag)
    check((tmp / "out" / "pkg-1.0.zip").read_bytes() == data, "the upstream bytes are staged unchanged")
    check((tmp / "out" / "pkg-1.0.zip.sha256").read_text() == f"{good}  pkg-1.0.zip\n", "a .sha256 beside it")
    try:
        md.stage(mirrored("0" * 64), ["pkg"], str(tmp / "out2"), str(tmp / "cache2"), opener=op, out=out)
        check(False, "an upstream file whose hash is not the pin is refused")
    except ValueError:
        check(not (tmp / "out2" / "pkg-1.0.zip").exists(), "nothing staged on a wrong hash")
    try:
        md.stage(mirrored(good), ["nope"], str(tmp / "out3"), str(tmp / "cache"), opener=op, out=out)
        check(False, "a name without an upstream_url is refused")
    except ValueError:
        pass
    n = len(op.calls)
    md.stage(mirrored(good), ["pkg"], str(tmp / "out4"), str(tmp / "cache"), offline=True, opener=op, out=out)
    check(len(op.calls) == n, "--offline uses the download already in the cache")
    # an entry built here (build_ffmpeg.py) is never downloaded, only checked for the shared tag
    both = mirrored(good)
    both["components"].append({**both["components"][0], "name": "built", "build": "tools/release/build_ffmpeg.py"})
    del both["components"][1]["upstream_url"]
    check(ft.validate(both) == [], f"a build entry under our releases is sound: {ft.validate(both)}")
    check(md.stage(both, ["pkg", "built"], str(tmp / "out5"), str(tmp / "cache"), offline=True, opener=op, out=out)
          == "deps-pkg-1.0" and len(op.calls) == n, "a build entry joins the tag check without a download")
    both["components"][1]["url"] = "https://example.org/built.zip"
    check(any("build entry" in p for p in ft.validate(both)), "a build entry served from elsewhere is refused")

r = subprocess.run([sys.executable, str(REL / "fetch_toolchain.py"), "--check"], capture_output=True, text=True)
check(r.returncode == 0 and "manifest ok" in r.stdout, "--check passes on the real manifest")

# The Linux folder's glslang is built with -Os: the pinned Zig's clang takes about 18 GB on SPIRV/doc.cpp at -O1 and
# above (release.yml's linux job was killed for memory, exit 137; a 16 GB PC's first build would stop the same way)
bld = (ROOT / "tools" / "release" / "build_linux_deps.py").read_text()
check('GLSLANG_CXX_FLAGS = "-Os -DNDEBUG"' in bld and 'f"-DCMAKE_CXX_FLAGS_RELEASE={GLSLANG_CXX_FLAGS}"' in bld,
      "build_linux_deps.py builds glslang with -Os (not Release's -O3)")

# SDL2's install makes libSDL2.so with an unquoted ${CMAKE_COMMAND}: in a folder with a space in its path the link is
# not made and the install stops (#195), so build_linux_deps.py makes it before the install
import build_linux_deps  # noqa: E402
tmp = tempfile.mkdtemp()
try:
    b = os.path.join(tmp, "Recomp Library", "sdl2")
    os.makedirs(b)
    open(os.path.join(b, "libSDL2-2.0.so"), "wb").close()
    build_linux_deps.sdl2_dev_link(b)
    build_linux_deps.sdl2_dev_link(b)
    check(os.readlink(os.path.join(b, "libSDL2.so")) == "libSDL2-2.0.so", "sdl2_dev_link makes libSDL2.so, twice is fine")
finally:
    shutil.rmtree(tmp)
check(re.search(r"SDL2_OPTIONS, log, env,\s+sdl2_dev_link\)", bld), "the SDL2 build makes the link before its install")

print("test_toolchain:", "FAIL" if fails else "ok")
sys.exit(1 if fails else 0)

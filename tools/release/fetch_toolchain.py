#!/usr/bin/env python3
"""Fetch the pinned toolchains and libraries (tools/release/toolchain.json) into work/toolchain-cache:
download, check SHA-256, unpack.

    tools/release/fetch_toolchain.py [--host linux|windows|native|all] [--only NAME[,NAME]] [--cache DIR] [--fill | --offline]
    tools/release/fetch_toolchain.py --set NAME [--os linux|windows] [--accept-license | --license-only] [--cache DIR] [--offline]
    tools/release/fetch_toolchain.py --check [--strict]

After Project Pyrrhus's and Project Helghast's tools/release/fetch_toolchain.py (undecuple, MIT): the manifest's
TO-FILL / TO-CONFIRM rules, the refusal of a download whose hash is not the pin, and the zip member checks are
theirs; ours also unpacks .tar.gz and .tar.xz (SDL2's MinGW package, sources, the Linux-hosted llvm-mingw) and picks
the entries by host.

  --host     the entries for the cross build on Linux (linux, the default on Linux), for the Windows-hosted build
             (windows, the default on Windows), for the Linux build with the pinned toolchain (native: Zig, CMake,
             Ninja, SDL2's source and FFmpeg for Linux), or all of them; "any" entries come with linux and windows;
             "build" entries (FFmpeg's source for build_ffmpeg.py) come only with all or --only
  --cache    default work/toolchain-cache: downloads/<file>, <name>/ (the unpacked tree), fetched.json
  --fill     an entry whose sha256 is TO-FILL is fetched and its hash written into the manifest (trust on first fetch:
             compare it with the release page's published hash where there is one). Without it, TO-FILL is refused.
  --offline  only downloads already in downloads/ whose hash is the pin; never the network
  --check    validate the manifest only (no network); --strict also refuses TO-FILL hashes and TO-CONFIRM pins
  --set      one of the manifest's file_sets instead (single files, each with its own size and SHA-256, laid out under
             <cache>/<name>/ by their paths): only the files for --os (default: this machine's) and "any". A set with
             "consent" (the NVIDIA DLSS SDK) is fetched only with --accept-license, the player's acceptance of its
             licence (license_url); fetched by tools/release/firstrun.py's dlss step, never by the release builds.
             --license-only fetches just the set's licence text (license_file), for the player to read first

A tree already unpacked from the pinned hash is kept (fetched.json says which). A download whose hash is not the
pin is deleted and refused. Archive members with absolute paths, "..", or (in a zip) symlink modes are refused, and a
tar's links must stay inside the tree. Prints `<name> <folder>` for each entry. Exit 0 = ok, 1 = a check failed,
2 = usage. Standard library only, Python 3.8+.
"""
import argparse
import hashlib
import json
import os
import re
import shutil
import stat
import sys
import tarfile
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MANIFEST = os.path.join(HERE, "toolchain.json")
TO_FILL, TO_CONFIRM = "TO-FILL", "TO-CONFIRM"
HEX64 = re.compile(r"[0-9a-f]{64}")
NAME_RX = re.compile(r"[a-z0-9][a-z0-9.-]*")
HOSTS = ("linux", "windows", "any", "native", "build")
ARCHIVES = ("zip", "tar.gz", "tar.xz")
REQUIRED = ("name", "host", "version", "pin", "release_page", "url", "sha256", "archive", "license")
SET_REQUIRED = ("name", "version", "pin", "release_page", "url", "license", "files")
SET_OS = ("any", "linux", "windows")
MAX_DOWNLOAD = 1 << 30
# Where the downloads this repository re-serves (an entry with upstream_url) or builds (an entry with build) live: its
# own GitHub releases.
OWN_RELEASES = "https://github.com/gustavomorinaga/project-vekta/releases/download/"


def load(path=MANIFEST):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def expand(e):
    """The entry with '{version}' (and any other of its own string fields) filled into its url."""
    e = dict(e)
    if TO_CONFIRM not in e["url"]:
        e["url"] = e["url"].format(**{k: v for k, v in e.items() if isinstance(v, str)})
    return e


def validate(m, strict=False):
    """Problems with the manifest, as strings: [] when it is sound."""
    out, seen = [], set()
    if m.get("format") != 1:
        out.append("format must be 1")
    for e in m.get("components", []):
        name = e.get("name", "?")
        miss = [k for k in REQUIRED if k not in e]
        if miss:
            out.append(f"{name}: missing {', '.join(miss)}")
            continue
        if not NAME_RX.fullmatch(name) or name in seen:
            out.append(f"{name}: bad or repeated name")
        seen.add(name)
        if e["host"] not in HOSTS:
            out.append(f"{name}: host must be one of {', '.join(HOSTS)}")
        if e["archive"] not in ARCHIVES:
            out.append(f"{name}: archive must be one of {', '.join(ARCHIVES)}")
        if e["sha256"] != TO_FILL and not HEX64.fullmatch(e["sha256"]):
            out.append(f"{name}: sha256 is neither 64 hex digits nor {TO_FILL}")
        if TO_CONFIRM not in e["url"] and not e["url"].startswith("https://"):
            out.append(f"{name}: url must be https")
        if "upstream_url" in e:   # a download this repository serves from its own release (tools/release/mirror_deps.py)
            up, x = e["upstream_url"], expand(e)
            if not up.startswith("https://") or not x["url"].startswith(OWN_RELEASES):
                out.append(f"{name}: an upstream_url needs an https upstream and a url under {OWN_RELEASES}")
            elif up.format(**{k: v for k, v in e.items() if isinstance(v, str)}).rsplit("/", 1)[1] != \
                    x["url"].rsplit("/", 1)[1]:
                out.append(f"{name}: url and upstream_url name different files")
        if "build" in e and (not expand(e)["url"].startswith(OWN_RELEASES) or not os.path.isfile(
                os.path.join(ROOT, e["build"])) or "upstream_url" in e):
            # a download this repository builds and serves (tools/release/build_ffmpeg.py), never an upstream file
            out.append(f"{name}: a build entry needs a url under {OWN_RELEASES}, a script in the repository and no "
                       "upstream_url")
        if strict and e["sha256"] == TO_FILL:
            out.append(f"{name}: sha256 is {TO_FILL}")
        if strict and TO_CONFIRM in (e["pin"], e["version"], e["url"]):
            out.append(f"{name}: pin is {TO_CONFIRM}")
    for s in m.get("file_sets", []):
        name = s.get("name", "?")
        miss = [k for k in SET_REQUIRED if k not in s]
        if miss:
            out.append(f"{name}: missing {', '.join(miss)}")
            continue
        if not NAME_RX.fullmatch(name) or name in seen:
            out.append(f"{name}: bad or repeated name")
        seen.add(name)
        if not s["url"].startswith("https://") or "{path}" not in s["url"]:
            out.append(f"{name}: url must be https with {{path}}")
        if "consent" in s and not s.get("license_url", "").startswith("https://"):
            out.append(f"{name}: a set that needs consent needs an https license_url")
        paths = set()
        for f in s["files"]:
            fp = f.get("path", "")
            if safe_rel(fp) != fp or fp in paths:
                out.append(f"{name}: bad or repeated path {fp!r}")
            paths.add(fp)
            if f.get("os") not in SET_OS:
                out.append(f"{name}: {fp}: os must be one of {', '.join(SET_OS)}")
            if not HEX64.fullmatch(str(f.get("sha256", ""))) or not isinstance(f.get("size"), int) or f["size"] <= 0:
                out.append(f"{name}: {fp}: needs a sha256 (64 hex digits) and a size")
    return out


def entries_for(m, host, only=None):
    hosts = {"linux": ("linux", "any"), "windows": ("windows", "any"), "native": ("native",), "all": HOSTS}[host]
    es = [e for e in m["components"] if e["host"] in hosts]
    if only:
        es = [e for e in m["components"] if e["name"] in only]
    return es


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def place(src, dst):
    """dst as the file src without a second copy on disk: a hard link where the file system makes one, else (another
    drive, exFAT) a copy, made when dst is missing or older than src. For what the build stages out of the cache and
    only reads afterwards (FFmpeg's libraries are 120 MB, kept three times before). dst is replaced, never written
    in place, since it may be a link to another file. With a link, any other file at dst gives way, a newer one too:
    what is staged is the pinned file, also after a pin went back to an older build (where only a copy can be made,
    a newer file at dst stays, as it always did). Returns "kept", "link" or "copy"."""
    if os.path.exists(dst) and os.path.samefile(src, dst):
        return "kept"
    current = os.path.exists(dst) and os.path.getmtime(dst) >= os.path.getmtime(src)   # a copy that is not older
    tmp = dst + ".new"
    if os.path.lexists(tmp):
        os.remove(tmp)
    try:
        os.link(src, tmp)
        how = "link"
    except OSError:
        if current:
            return "kept"
        shutil.copy2(src, tmp)
        how = "copy"
    try:
        os.replace(tmp, dst)
    except OSError:
        os.remove(tmp)
        if not current:   # a current copy that is in use (the game is running) stays as it is
            raise
        return "kept"
    return how


def open_url(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "project-vekta-fetch"}),
                                  timeout=60)


def download(url, dest, opener=open_url):
    tmp = dest + ".part"
    n = 0
    with opener(url) as r, open(tmp, "wb") as f:
        while True:
            block = r.read(1 << 20)
            if not block:
                break
            n += len(block)
            if n > MAX_DOWNLOAD:
                raise ValueError(f"{url}: larger than {MAX_DOWNLOAD >> 20} MiB")
            f.write(block)
    os.replace(tmp, dest)


def safe_rel(name):
    """The member's path inside the tree, or None when it would leave it."""
    p = name.replace("\\", "/")
    if p.startswith("/") or re.match(r"^[A-Za-z]:", p):
        return None
    parts = [x for x in p.split("/") if x not in ("", ".")]
    if any(x == ".." for x in parts):
        return None
    return "/".join(parts)


def strip(rel, top):
    if not top:
        return rel
    parts = rel.split("/", 1)
    return parts[1] if len(parts) == 2 else ""


def unpack(path, kind, out, strip_top):
    """Unpack into out (which must not exist yet); refuses unsafe members."""
    os.makedirs(out)
    if kind == "zip":
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                rel = safe_rel(info.filename)
                if rel is None or stat.S_ISLNK(info.external_attr >> 16):
                    raise ValueError(f"{os.path.basename(path)}: unsafe member {info.filename!r}")
                rel = strip(rel, strip_top)
                if not rel:
                    continue
                dest = os.path.join(out, *rel.split("/"))
                if info.is_dir():
                    os.makedirs(dest, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with z.open(info) as src, open(dest, "wb") as f:
                    shutil.copyfileobj(src, f)
                mode = (info.external_attr >> 16) & 0o777
                if mode:
                    os.chmod(dest, mode | 0o600)
        return
    with tarfile.open(path, "r:" + kind.split(".")[1]) as t:
        links = []
        for m in t.getmembers():
            rel = safe_rel(m.name)
            if rel is None:
                raise ValueError(f"{os.path.basename(path)}: unsafe member {m.name!r}")
            rel = strip(rel, strip_top)
            if not rel:
                continue
            dest = os.path.join(out, *rel.split("/"))
            if m.isdir():
                os.makedirs(dest, exist_ok=True)
            elif m.isfile():
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with t.extractfile(m) as src, open(dest, "wb") as f:
                    shutil.copyfileobj(src, f)
                os.chmod(dest, (m.mode & 0o777) | 0o600)
            elif m.issym() or m.islnk():
                target = m.linkname if m.issym() else strip(safe_rel(m.linkname) or "", strip_top)
                base = os.path.dirname(rel) if m.issym() else ""
                inside = safe_rel(os.path.normpath(os.path.join(base, target)).replace(os.sep, "/"))
                if inside is None or os.path.isabs(target):
                    raise ValueError(f"{os.path.basename(path)}: link {m.name!r} leaves the tree")
                links.append((dest, target, m.issym(), inside))
        for dest, target, sym, inside in links:   # after the files, so a hard link's target exists
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if sym:
                os.symlink(target, dest)
            else:
                shutil.copy2(os.path.join(out, *inside.split("/")), dest)


def fill_hash(manifest_path, name, digest):
    """Write the hash for one entry into the manifest, keeping the rest of the file as it is."""
    with open(manifest_path, encoding="utf-8") as f:
        text = f.read()
    rx = re.compile(r'("name": "' + re.escape(name) + r'",(?:(?!"name":)[\s\S])*?"sha256": ")' + TO_FILL + '"')
    new, n = rx.subn(lambda mm: mm.group(1) + digest + '"', text, count=1)
    if n != 1:
        raise ValueError(f"{name}: no {TO_FILL} sha256 to fill in {manifest_path}")
    with open(manifest_path, "w", encoding="utf-8", newline="\n") as f:
        f.write(new)


def fetch_one(raw, cache, fill=False, offline=False, manifest_path=MANIFEST, opener=open_url, out=sys.stdout):
    """Fetch, check and unpack one entry; returns its folder. Raises ValueError with the reason."""
    e = expand(raw)
    name, want = e["name"], e["sha256"]
    if TO_CONFIRM in (e["url"], e["version"]):
        raise ValueError(f"{name}: its version or url is still {TO_CONFIRM} (see {e['release_page']})")
    if want == TO_FILL and not fill:
        raise ValueError(f"{name}: sha256 is {TO_FILL}; fetch it once with --fill and check the hash")
    tree = os.path.join(cache, name)
    done = read_fetched(cache)
    if want != TO_FILL and done.get(name) == want and os.path.isdir(tree):
        return tree
    dl_dir = os.path.join(cache, "downloads")
    os.makedirs(dl_dir, exist_ok=True)
    dl = os.path.join(dl_dir, os.path.basename(e["url"].split("?")[0]))
    if not (os.path.isfile(dl) and want != TO_FILL and sha256_file(dl) == want):
        if offline:
            raise ValueError(f"{name}: --offline and no download with the pinned hash at {dl}")
        print(f"{name}: downloading {e['url']}", file=out)
        download(e["url"], dl, opener)
    got = sha256_file(dl)
    if want == TO_FILL:
        fill_hash(manifest_path, name, got)
        print(f"{name}: sha256 {got} written to {os.path.relpath(manifest_path, ROOT)} (check it against "
              f"{e['release_page']})", file=out)
    elif got != want:
        os.remove(dl)
        raise ValueError(f"{name}: the download's sha256 is {got}, the pin is {want}; deleted it")
    if os.path.lexists(tree):
        shutil.rmtree(tree)
    unpack(dl, e["archive"], tree, e.get("strip_top", False))
    done[name] = got
    write_fetched(cache, done)
    return tree


def set_files(s, os_name):
    """The files of a file set for one OS: its own and the "any" ones."""
    return [f for f in s["files"] if f["os"] in ("any", os_name)]


def fetch_set(raw, cache, os_name, accepted=False, offline=False, opener=open_url, out=sys.stdout,
              license_only=False):
    """Fetch and check the files of one file set into <cache>/<name>/; returns that folder (with license_only, the
    licence file's path). A file already there with the pinned size and hash is kept; a download that is not the pin
    is deleted and refused."""
    s = dict(raw)
    name = s["name"]
    tree = os.path.join(cache, name)
    files = set_files(s, os_name)
    if license_only:
        files = [f for f in s["files"] if f["path"] == s.get("license_file")]
        if not files:
            raise ValueError(f"{name}: no license_file among its files")
    elif "consent" in s and not accepted:
        lic = s["license_url"].format(version=s["version"])
        raise ValueError(f"{name}: its licence must be accepted first ({lic}): --accept-license")
    for f in files:
        dest = os.path.join(tree, *f["path"].split("/"))
        if os.path.isfile(dest) and os.path.getsize(dest) == f["size"] and sha256_file(dest) == f["sha256"]:
            continue
        if offline:
            raise ValueError(f"{name}: --offline and no {f['path']} with the pinned hash at {dest}")
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        url = s["url"].format(version=s["version"], path=f["path"])
        print(f"{name}: downloading {url}", file=out)
        download(url, dest, opener)
        size, got = os.path.getsize(dest), sha256_file(dest)
        if (size, got) != (f["size"], f["sha256"]):
            os.remove(dest)
            raise ValueError(f"{name}: {f['path']} is {size} bytes, sha256 {got}; the pin is {f['size']} bytes, "
                             f"{f['sha256']}; deleted it")
    return os.path.join(tree, *files[0]["path"].split("/")) if license_only else tree


def read_fetched(cache):
    try:
        with open(os.path.join(cache, "fetched.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def write_fetched(cache, data):
    os.makedirs(cache, exist_ok=True)
    tmp = os.path.join(cache, "fetched.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1, sort_keys=True)
    os.replace(tmp, os.path.join(cache, "fetched.json"))


def main(argv=None, out=sys.stdout, opener=open_url):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--manifest", default=MANIFEST)
    ap.add_argument("--cache", default=os.path.join(os.environ.get("KZ_WORK") or os.path.join(ROOT, "work"),
                                                    "toolchain-cache"))
    ap.add_argument("--host", choices=("linux", "windows", "native", "all"), default="windows" if os.name == "nt" else "linux")
    ap.add_argument("--only", help="comma-separated entry names (any host)")
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--fill", action="store_true", help="fetch TO-FILL entries and write their hash")
    g.add_argument("--offline", action="store_true", help="never the network")
    ap.add_argument("--check", action="store_true", help="validate the manifest only")
    ap.add_argument("--strict", action="store_true", help="with --check: refuse TO-FILL and TO-CONFIRM")
    ap.add_argument("--set", help="fetch one of the manifest's file_sets instead of components")
    ap.add_argument("--os", choices=("linux", "windows"), default="windows" if os.name == "nt" else "linux",
                    help="with --set: the OS whose files to fetch")
    ap.add_argument("--accept-license", action="store_true",
                    help="with --set: the player accepted the set's licence (needed for a set with consent)")
    ap.add_argument("--license-only", action="store_true", help="with --set: fetch only the set's licence text")
    a = ap.parse_args(argv)
    try:
        m = load(a.manifest)
    except (OSError, ValueError) as e:
        print(f"fetch_toolchain: {a.manifest}: {e}", file=sys.stderr)
        return 2
    problems = validate(m, strict=a.strict)
    if a.check:
        for p in problems:
            print(f"fetch_toolchain: {p}", file=out)
        print(f"fetch_toolchain: manifest {'ok' if not problems else 'has problems'}", file=out)
        return 1 if problems else 0
    if problems:
        for p in problems:
            print(f"fetch_toolchain: {p}", file=sys.stderr)
        return 1
    if a.set:
        sets = [s for s in m.get("file_sets", []) if s["name"] == a.set]
        if not sets:
            print(f"fetch_toolchain: no file set named {a.set}", file=sys.stderr)
            return 2
        try:
            print(f"{a.set} {fetch_set(sets[0], a.cache, a.os, a.accept_license, a.offline, opener, out, a.license_only)}",
                  file=out)
        except (OSError, ValueError) as err:
            print(f"fetch_toolchain: {err}", file=sys.stderr)
            return 1
        return 0
    only = set(a.only.split(",")) if a.only else None
    es = entries_for(m, a.host, only)
    if only and len(es) != len(only):
        print(f"fetch_toolchain: no entry named {', '.join(sorted(only - {e['name'] for e in es}))}", file=sys.stderr)
        return 2
    bad = 0
    for e in es:
        try:
            print(f"{e['name']} {fetch_one(e, a.cache, a.fill, a.offline, a.manifest, opener, out)}", file=out)
        except (OSError, ValueError) as err:
            print(f"fetch_toolchain: {err}", file=sys.stderr)
            bad = 1
    return bad


if __name__ == "__main__":
    sys.exit(main())

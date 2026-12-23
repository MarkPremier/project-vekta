#!/usr/bin/env python3
"""The one door for the player's copy of the game: whatever the player points at (a folder, a .pkg, an .iso), say
what it is, which edition, and what the port does with it; then do it. Every entry door (the first run's questions,
the launchers' game box, the Windows setup, RecompLauncher) asks this module, so they all accept the same copies and
answer with the same sentence.

    tools/release/intake.py identify PATH [--rap FILE] [--work DIR]
    tools/release/intake.py find [--hint DIR]
    tools/release/intake.py prepare PATH --work DIR [--rap FILE]

identify and find print `key=value` lines (UTF-8, one per line, no value holds a newline), the last one
`result=ok|problem`. The keys, each left out when it does not apply:

    kind        installed | disc-us | disc-eu | pkg | pkg-store | iso | iso-encrypted | rpcs3-listed | decrypted |
                unknown | missing
    edition     us | eu | trilogy-us | unknown        (trilogy-us: the Killzone Trilogy disc's PS3_EXTRA package)
    title       NPUA80856 | NPEA00418 | BCES01743
    content_id  from a .pkg's header
    path        the folder or file the player pointed at, made absolute (the copy found inside it when there is one)
    need_rpcs3  1 when the official RPCS3 is used (downloaded at the pinned version, rpcs3_disc.PIN, when work/ does
                not have it yet)
    need_rap    1 for a PlayStation Store package whose licence (.rap) was neither given nor found beside it
    copy_first  1 when the copy is on a removable drive or a mounted disc image: it is copied (or extracted) into
                work/prep before anything else
    need_bytes  the free bytes the route needs in work/ (copy, install, the decrypted EBOOT.elf and data archive, the
                RPCS3 download)
    code        a stable problem id with result=problem: missing, not_a_game, other_edition, no_rap, iso_encrypted,
                not_iso, games_inside, archive, eu_disc_raw, eu_disc_files, game_incomplete, unreadable, not_found
    message     one plain sentence for the player: what was found, and what to point at instead when it cannot be used
    firstrun    the firstrun.py options this copy maps to, quoted for the shell (`--rpcs3 DIR`, `--disc PATH`,
                `--copy PATH --rap FILE`, `--game DIR --eboot FILE --psarc FILE`)

find prints one block per copy found, each starting with a `copy=N` line (N from 1, the best first), then
`found=N` and the result line (`result=problem` with code=not_found when nothing was found). prepare prints
rpcs3_disc.py's result lines (status=, game=, eboot=, psarc=, pending=, problem=).

What is recognised (docs/GETTING-FILES.md, "Which copy to point at"):
  - the game installed in the player's RPCS3 (PARAM.SFO and USRDIR in dev_hdd0/game/NPUA80856 or NPEA00418, or the
    RPCS3 folder itself): the player's RPCS3 decrypts copies of its EBOOT and data archive (rpcs3_import.py);
  - an installed game folder that no RPCS3 of the player's has (copied from a PS3, or an RPCS3 with no program):
    the official RPCS3 decrypts the copies; a PlayStation Store copy's archive needs its .rap (given, or
    <content id>.rap beside the folder);
  - the Killzone Trilogy disc copied to the PC (PS3_EXTRA, its DATA000.PKG) and the European disc BCES-01743 (its
    folder with PS3_GAME, or kept as an installed folder): the disc route (rpcs3_disc.py);
  - a PlayStation Store package (UP9000-NPUA80856_00-GKILLZONE1000001, EP9000-NPEA00418_00-GKILLZONE1000001) with
    its .rap (given, or named after the content ID beside the package): both are only linked or copied into a
    staging folder of work/prep, and the official RPCS3 installs them there with --installpkg (this module never
    reads the .rap: it only names it, checks that it is there, and links or copies it; a copy, when work/ is on
    another drive, moves its bytes without looking at them);
  - a decrypted disc image (.iso, US Trilogy or European disc): read here as ISO 9660, in pure Python, without
    mounting it or any other program; the files the route needs are extracted into work/prep/iso, then the disc
    route goes on from there. An image whose PARAM.SFO does not start with \\0PSF or whose EBOOT.BIN does not start
    with SCE\\0 is taken for an encrypted image and refused (tried on a rebuilt encrypted image, see _identify_iso);
  - a disc listed in RPCS3's games.yml (a folder or an .iso): taken as that disc;
  - decrypted files (EBOOT.elf and data_ps3.psarc): used as they are ("Advanced"); the check step judges them by
    SHA-256 (tools/check-game-files.py);
  - anything else: one sentence saying what is there and what to point at instead.

Rules: no keys and no decryption here (RPCS3 installs and decrypts, as in rpcs3_disc.py and rpcs3_import.py); the
player's files are only read; find() looks only where rpcs3_locate.py looks (RPCS3's usual places and its
games.yml, no wide scans) plus the top folder of each drive, for a PS3 disc's PS3_DISC.SFB, without listing it.
Standard library only, Python 3.8+.
"""
import argparse
import os
import shlex
import shutil
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import rpcs3_import as imp  # noqa: E402
import rpcs3_disc as rd  # noqa: E402

loc = imp.loc
edition_map = imp.edition_map
WINDOWS = os.name == "nt"

KINDS = ("installed", "disc-us", "disc-eu", "pkg", "pkg-store", "iso", "iso-encrypted", "rpcs3-listed", "decrypted",
         "unknown", "missing")
KEYS = ("kind", "edition", "title", "content_id", "path", "need_rpcs3", "need_rap", "copy_first", "need_bytes", "code",
        "message", "firstrun")
US_CID, EU_CID = rd.CONTENT_ID, rd.EU_CONTENT_ID
STORE_CIDS = {US_CID: imp.TITLE, EU_CID: imp.EU_TITLE}
TRILOGY_DISC = "BCUS98116"   # the Killzone Trilogy disc (US): Killzone HD is the package in its PS3_EXTRA
EDITION = {imp.TITLE: "us", imp.EU_TITLE: "eu", rd.EU_DISC_TITLE: "eu"}
NAMES = {"us": "the US edition", "eu": "the European edition", "trilogy-us": "the US Killzone Trilogy disc's package"}
GIB = 1024 ** 3
# Room for the official RPCS3 in work/toolchain-cache: its download (rpcs3_disc.PIN: 37 MB on Windows, 83 MB on
# Linux), and on Windows the folder it is unpacked into (ASSUMPTION: about 160 MB, not measured).
RPCS3_UNPACKED_WIN = 160 * 1024 ** 2
ARCHIVES = (".zip", ".7z", ".rar", ".tar", ".gz", ".xz", ".bz2", ".zst")
SFO_MAGIC, SCE_MAGIC, ELF_MAGIC, PSARC_MAGIC = b"\0PSF", b"SCE\0", b"\x7fELF", b"PSAR"
RAP_NOTE = "(the port never reads it: it only links or copies it for the official RPCS3)"


# ------------------------------------------------------------------------------------------------- small helpers
def _norm(path):
    return os.path.abspath(os.path.expanduser(str(path)))


def _head(path, n):
    """The first n bytes of a file the player pointed at (never a .rap), or b"" when it cannot be read."""
    if str(path).lower().endswith(".rap"):
        return b""
    try:
        with open(path, "rb") as f:
            return f.read(n)
    except OSError:
        return b""


def _size(path):
    try:
        return os.path.getsize(path)
    except OSError:
        return 0


def _listdir(path):
    try:
        return sorted(os.listdir(path))
    except OSError:
        return []


def _child(folder, name):
    """folder/name matched without regard to case (a copy made on Windows may say Ps3_game), else None."""
    for n in _listdir(folder):
        if n.upper() == name.upper():
            return os.path.join(folder, n)
    return None


def quote_args(args, windows=WINDOWS):
    """firstrun.py's options as one line: Windows' quoting (the setup's Pascal and the launcher pass it to
    CreateProcess), else the POSIX shell's."""
    return subprocess.list2cmdline(args) if windows else " ".join(shlex.quote(a) for a in args)


def rpcs3_bytes(work=None):
    """The bytes the official RPCS3 takes in work/, 0 when work/ already has the pinned one."""
    if work and rd.installed_exe(work):
        return 0
    return rd.PIN[rd.os_key()][1] + (RPCS3_UNPACKED_WIN if WINDOWS else 0)


def _decrypted_bytes(edition):
    ed = edition_map.EDITIONS["EU" if edition == "eu" else "US"]
    return ed["eboot"][0] + ed["psarc"][0]


def _tree_bytes(path):
    return rd.tree_stats(path)[1] if os.path.isdir(path) else _size(path)


# -------------------------------------------------------------------------------- removable drives, mounted images
def _linux_mount(path, mounts="/proc/self/mounts"):
    """(device, mount point, file system type) of the mount path lies on, from /proc/self/mounts; None if unknown."""
    try:
        with open(mounts, encoding="utf-8", errors="replace") as f:
            rows = [ln.split() for ln in f]
    except OSError:
        return None
    p, best = os.path.realpath(path), None
    for r in rows:
        if len(r) < 3:
            continue
        mp = r[1].replace("\\040", " ")
        if (p == mp or p.startswith(mp.rstrip("/") + "/")) and (best is None or len(mp) > len(best[1])):
            best = (r[0], mp, r[2])
    return best


def on_removable(path):
    """True when path is on a removable drive, an optical drive or a mounted disc image, whose copy is to be brought
    into work/ before the route starts (a stick can be pulled out, an image unmounted, during a 20-minute build).
    Windows: the drive's type (removable, or CD-ROM, which is also what a mounted .iso is). Linux: an iso9660 or udf
    file system, a loop device (a mounted image), a block device the kernel marks removable, or a mount under
    /media or /run/media (where the desktop mounts what is plugged in). A heuristic: a wrong answer only copies or
    does not copy."""
    p = _norm(path)
    if WINDOWS:
        try:
            import ctypes
            drive = os.path.splitdrive(p)[0]
            if not drive or drive.startswith("\\\\"):
                return False
            return ctypes.windll.kernel32.GetDriveTypeW(drive + "\\") in (2, 5)   # REMOVABLE, CDROM
        except (ImportError, AttributeError, OSError):
            return False
    m = _linux_mount(p)
    if not m:
        return False
    dev, mp, fstype = m
    if fstype in ("iso9660", "udf") or dev.startswith("/dev/loop") or dev.startswith("/dev/sr"):
        return True
    if mp.startswith(("/media/", "/run/media/")):
        return True
    if dev.startswith("/dev/"):
        name = os.path.basename(os.path.realpath(dev))
        for base in (name, name.rstrip("0123456789"), name.split("p")[0] if name.startswith(("mmcblk", "nvme")) else name):
            try:
                with open(f"/sys/block/{base}/removable", encoding="ascii") as f:
                    return f.read().strip() == "1"
            except OSError:
                continue
    return False


def _device(path):
    """st_dev of path, or of its nearest folder that exists (a work folder not made yet); None if unknown."""
    p = _norm(path)
    while True:
        try:
            return os.stat(p).st_dev
        except OSError:
            up = os.path.dirname(p)
            if up == p:
                return None
            p = up


def copy_first(path, work=None):
    """1 when the copy at path is to be brought into work/ first (on_removable), 0 when not, or when work/ is on the
    same drive (an SD card with both the port and the game: a copy there would only take the space twice)."""
    if not on_removable(path):
        return 0
    if work:
        here, there = _device(path), _device(work)
        if here is not None and here == there:
            return 0
    return 1


# ------------------------------------------------------------------------------------------------- ISO 9660 reader
class IsoError(Exception):
    pass


class Iso:
    """A read-only ISO 9660 image: its directory tree and the bytes of a file. Written for this module from ECMA-119
    (sectors of 2048 bytes, the volume descriptors from sector 16, directory records with little-endian extent and
    size); a file larger than 4 GB has several records with the "more extents" flag, read one after another. The
    Joliet tree (a supplementary volume descriptor with a UCS-2 escape sequence, names as the disc has them, lower
    case included) is read when there is one, else the primary one (upper-case names: CANON_NAMES puts back the ones
    the port reads by name). An image is the player's file, not ours: a directory larger than MAX_DIR_BYTES, deeper
    than MAX_DEPTH, a walk over MAX_ENTRIES entries or a directory that leads back to itself is refused (IsoError),
    and a name with a path separator or a dot-dot is left out."""
    SECTOR = 2048
    MAX_DIR_BYTES = 1 << 20     # a PS3 disc's biggest folder holds a few hundred names: a few sectors
    MAX_DEPTH = 16
    MAX_ENTRIES = 200000
    JOLIET = (b"%/@", b"%/C", b"%/E")

    def __init__(self, path):
        self.path = path
        self.joliet = False
        self.f = open(path, "rb")
        try:
            self.root = self._find_root()
        except Exception:
            self.f.close()
            raise

    def close(self):
        self.f.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    def _read(self, offset, n):
        self.f.seek(offset)
        return self.f.read(n)

    def _find_root(self):
        primary = joliet = None
        for i in range(16, 32):
            d = self._read(i * self.SECTOR, self.SECTOR)
            if len(d) < self.SECTOR or d[1:6] != b"CD001":
                if primary or joliet:
                    break
                raise IsoError("not an ISO 9660 image")
            if d[0] in (1, 2):
                rec = self._record(d, 156)
                if rec is not None:
                    root = {"name": "", "dir": True, "extents": [(rec[0], rec[1])], "size": rec[1]}
                    if d[0] == 1 and primary is None:
                        primary = root
                    elif d[0] == 2 and d[88:91] in self.JOLIET and joliet is None:
                        joliet = root
            if d[0] == 255:
                break
        if joliet:
            self.joliet = True
            return joliet
        if primary:
            return primary
        raise IsoError("no primary volume descriptor")

    @staticmethod
    def _record(buf, at):
        """(extent, size, flags, name) of the directory record at buf[at:], or None for padding."""
        n = buf[at] if at < len(buf) else 0
        if n < 34 or at + n > len(buf):
            return None
        extent, size = struct.unpack_from("<I", buf, at + 2)[0], struct.unpack_from("<I", buf, at + 10)[0]
        flags, nlen = buf[at + 25], buf[at + 32]
        return extent, size, flags, buf[at + 33:at + 33 + nlen]

    def _name(self, raw):
        name = raw.decode("utf-16-be", "replace") if self.joliet else raw.decode("ascii", "replace")
        return name.split(";")[0].rstrip(".")

    def listdir(self, entry):
        """{UPPER-CASE NAME: entry} of a directory entry (names without their ";1" version)."""
        out, last = {}, None
        if sum(size for _ext, size in entry["extents"]) > self.MAX_DIR_BYTES:
            raise IsoError(f"a directory of {entry['size']} bytes: not a disc image this port reads")
        for extent, size in entry["extents"]:
            data = self._read(extent * self.SECTOR, size)
            at = 0
            while at < len(data):
                if data[at] == 0:   # records never cross a sector: the rest of this one is padding
                    at = (at // self.SECTOR + 1) * self.SECTOR
                    continue
                rec = self._record(data, at)
                if rec is None:
                    break
                at += data[at]
                ext, sz, flags, raw = rec
                if raw in (b"\0", b"\1"):
                    continue
                name = self._name(raw)
                if not name or name in (".", "..") or any(c in name for c in "/\\:\0"):
                    continue   # never a path out of the folder it is extracted to
                key = name.upper()
                if last is not None and last["name"].upper() == key and last.get("more"):
                    last["extents"].append((ext, sz))   # the next extent of a file larger than 4 GB
                    last["size"] += sz
                    last["more"] = bool(flags & 0x80)
                    continue
                last = {"name": name, "dir": bool(flags & 2), "extents": [(ext, sz)], "size": sz,
                        "more": bool(flags & 0x80)}
                out[key] = last
        return out

    def lookup(self, rel):
        """The entry at rel ("PS3_GAME/PARAM.SFO", any case), or None."""
        e = self.root
        parts = [p for p in rel.replace("\\", "/").split("/") if p]
        if len(parts) > self.MAX_DEPTH:
            return None
        for part in parts:
            if not e["dir"]:
                return None
            e = self.listdir(e).get(part.upper())
            if e is None:
                return None
        return e

    def head(self, entry, n):
        ext, size = entry["extents"][0]
        return self._read(ext * self.SECTOR, min(n, size))

    def walk(self, entry, rel="", _state=None):
        """(relative path, file entry) of every file under a directory entry (bounded: see the class)."""
        state = _state or {"seen": set(), "count": 0}
        key = entry["extents"][0][0]
        if key in state["seen"]:
            raise IsoError("a directory of the image leads back to itself")
        state["seen"].add(key)
        if rel.count("/") >= self.MAX_DEPTH:
            raise IsoError(f"folders more than {self.MAX_DEPTH} deep")
        for e in self.listdir(entry).values():
            state["count"] += 1
            if state["count"] > self.MAX_ENTRIES:
                raise IsoError(f"more than {self.MAX_ENTRIES} files")
            r = f"{rel}/{e['name']}" if rel else e["name"]
            if e["dir"]:
                yield from self.walk(e, r, state)
            else:
                yield r, e

    def extract(self, entry, dest, block=4 << 20):
        """The file's bytes into dest (a partial file is left as dest.part and replaced when complete)."""
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".part"
        with open(tmp, "wb") as out:
            for ext, size in entry["extents"]:
                self.f.seek(ext * self.SECTOR)
                left = size
                while left:
                    b = self.f.read(min(block, left))
                    if not b:
                        raise IsoError(f"{entry['name']}: the image ends inside the file")
                    out.write(b)
                    left -= len(b)
        os.replace(tmp, dest)


# An image's ISO 9660 names (without a Joliet tree) are upper case; the files the port reads by name get the name a
# copy of the disc's folder has (rpcs3_disc.py, tools/kzbuild.py vfs). ASSUMPTION: the other names' case does not matter to the port (it reads
# only PARAM.SFO, TROPDIR, EBOOT.BIN and the data archive from the disc's game).
CANON_NAMES = {"DATA_PS3.PSARC": "data_ps3.psarc"}


def _out_rel(rel):
    """The path an image's file is extracted to, under its canonical name (CANON_NAMES)."""
    parts = rel.split("/")
    return parts[:-1] + [CANON_NAMES.get(parts[-1].upper(), parts[-1])]


def _iso_pkgs(iso):
    """The packages in the image's PS3_EXTRA: [(relative path, entry, content ID)]."""
    extra = iso.lookup("PS3_EXTRA")
    if not extra or not extra["dir"]:
        return []
    out = []
    for rel, e in iso.walk(extra, "PS3_EXTRA"):
        if rel.upper().endswith(".PKG"):
            h = iso.head(e, 0x80)
            cid = h[0x30:0x54].split(b"\0")[0].decode("ascii", "replace") if h[:4] == rd.PKG_MAGIC else None
            out.append((rel, e, cid))
    return out


# --------------------------------------------------------------------------------------------- the answer
def _answer(kind, path, result="ok", **kw):
    a = {"kind": kind, "path": path, "result": result}
    for k, v in kw.items():
        if v is not None:
            a[k] = v
    return a


def _problem(kind, path, code, message, **kw):
    return _answer(kind, path, "problem", code=code, message=message, **kw)


def _ok(kind, path, edition, message, firstrun, route, need_rpcs3, need_bytes, copy_first=0, **kw):
    return _answer(kind, path, edition=edition, message=message, firstrun=quote_args(firstrun), route=route,
                   need_rpcs3=need_rpcs3, need_bytes=need_bytes, copy_first=copy_first, args=list(firstrun), **kw)


def lines(ans):
    """The key=value lines of an answer (KEYS in order, then result)."""
    out = []
    for k in KEYS:
        v = ans.get(k)
        if v is None or v == "":
            continue
        out.append(f"{k}={' '.join(str(v).splitlines())}")
    out.append(f"result={ans.get('result', 'problem')}")
    return out


WHAT_TO_POINT = ("Point at the installed game's folder (with PARAM.SFO and USRDIR in it), your disc copy's folder "
                 "(with PS3_GAME or PS3_EXTRA in it), its DATA000.PKG, a PlayStation Store .pkg with its .rap, or "
                 "a disc image (.iso)")


# ------------------------------------------------------------------------------------------------ identify
def identify(path, rap=None, work=None, _depth=0):
    """What the player pointed at: a dict with KEYS (see the docstring) and "result" ok|problem, plus what prepare()
    needs ("route", "src", "args", ...). Never raises for anything the player gives; reads only names, sizes and the
    first bytes of the files it looks at (a package's header, a PARAM.SFO, the directory of an image), never a
    .rap. work: the port's work folder, to leave out the RPCS3 download when it is already there."""
    try:
        return _identify(path, rap, work, _depth)
    except (OSError, IsoError, ValueError, struct.error) as e:
        p = _norm(path) if path else ""
        return _problem("unknown", p, "unreadable", f"That could not be read ({type(e).__name__}: {e}).")


def _identify(path, rap, work, depth):
    if not path or not str(path).strip():
        return _problem("missing", "", "missing", "Nothing was given. " + WHAT_TO_POINT + ".")
    p = _norm(str(path).strip().strip("'\""))
    if rap:
        rap = _norm(str(rap).strip().strip("'\""))
    if not os.path.exists(p):
        return _problem("missing", p, "missing", "Nothing is there: the folder or file does not exist. "
                        + WHAT_TO_POINT + ".")
    if os.path.isfile(p):
        return _identify_file(p, rap, work, depth)
    return _identify_folder(p, rap, work, depth)


def _identify_file(p, rap, work, depth):
    low = os.path.basename(p).lower()
    if low.endswith(".rap"):
        return _problem("unknown", p, "no_pkg", "That is a PlayStation Store licence (.rap), not the game. Point at "
                        "the game's .pkg and give this .rap with it (or keep it beside the .pkg, named after its "
                        "content ID).")
    if low.endswith(ARCHIVES):
        return _problem("unknown", p, "archive", "That is a compressed archive. Unpack it first, then point at "
                        "what was inside it (the game's folder, the .pkg or the .iso).")
    head = _head(p, 0x8006)
    if head[:4] == rd.PKG_MAGIC:
        return _identify_pkg(p, rap, work)
    if head[0x8001:0x8006] == b"CD001" or low.endswith(".iso"):
        return _identify_iso(p, work)
    if low in ("param.sfo", "eboot.bin", "eboot.elf", "data_ps3.psarc", "data_ps3.psarc.edat", "ps3_disc.sfb"):
        d = os.path.dirname(p)
        if os.path.basename(d).upper() == "USRDIR" and low != "eboot.elf":
            d = os.path.dirname(d)
        if low == "eboot.elf" or low == "data_ps3.psarc":
            dec = _identify_decrypted(d, work)
            if dec:
                return dec
        return _identify_folder(d, rap, work, depth)
    return _problem("unknown", p, "not_a_game", f"That file ({os.path.basename(p)}) is not part of Killzone HD. "
                    + WHAT_TO_POINT + ".")


def _find_rap(pkg, cid, rap):
    """The licence for a Store package: the one given (it must be there), else <content ID>.rap beside the package
    (any case). Only names are compared: the file is never read here."""
    if rap:
        return rap if os.path.isfile(rap) else None
    want = (cid + ".rap").lower()
    for n in _listdir(os.path.dirname(pkg)):
        if n.lower() == want:
            return os.path.join(os.path.dirname(pkg), n)
    return None


def _identify_pkg(p, rap, work):
    cid = rd.pkg_content_id(p) or ""
    title = STORE_CIDS.get(cid)
    if not title:
        return _problem("pkg", p, "not_a_game", f"That package is another game's ({cid or 'no content ID'}), not "
                        "Killzone HD (NPUA80856 or NPEA00418).", content_id=cid or None, edition="unknown")
    edition = EDITION[title]
    copy = copy_first(p, work)
    if rap and not os.path.isfile(rap):
        return _problem("pkg-store", p, "no_rap", f"The licence given ({os.path.basename(rap)}) is not there. Give "
                        "the .rap of this package, or put it beside the package named " + cid + ".rap.",
                        content_id=cid, title=title, edition=edition, need_rap=1, need_rpcs3=1)
    found = _find_rap(p, cid, rap)
    if found:
        size = _size(p)
        need = size * (1 + copy) + size + _decrypted_bytes(edition) + rpcs3_bytes(work)
        return _ok("pkg-store", p, edition, f"The PlayStation Store package of Killzone HD ({NAMES[edition]}, "
                   f"{title}) with its licence: the official RPCS3 installs it in the port's work folder and makes "
                   f"the decrypted copies {RAP_NOTE}.", ["--copy", p, "--rap", found], "store", 1, need, copy,
                   title=title, content_id=cid, src=p, rap=found, need_rap=0)
    if cid == EU_CID:
        return _problem("pkg-store", p, "no_rap", f"That is the European PlayStation Store package ({cid}), but its "
                        f"licence was not found. Give its .rap too, or put it beside the package named {cid}.rap.",
                        content_id=cid, title=title, edition=edition, need_rap=1, need_rpcs3=1)
    # The US content ID without a licence: the Killzone Trilogy disc's package (the Store's has the same content ID
    # and size; rpcs3_disc.check_pkg tells them apart by SHA-256 and names a Store package then)
    need = _size(p) * copy + rd.NEED_FREE + rpcs3_bytes(work)
    return _ok("pkg", p, "trilogy-us", "The Killzone HD package of the Killzone Trilogy disc (NPUA80856): the "
               "official RPCS3 installs it in the port's work folder (a PlayStation Store package needs its .rap "
               "too).", ["--copy", p] if copy else ["--disc", p], "disc", 1, need, copy,
               title=imp.TITLE, content_id=cid, src=p, need_rap=0)


def _identify_iso(p, work):
    try:
        iso = Iso(p)
    except (OSError, IsoError) as e:
        return _problem("iso", p, "not_iso", f"That file is not a disc image this port can read ({e}). Point at "
                        "a .iso made from the disc, or at the disc's folder.")
    copy = copy_first(p, work)
    with iso:
        sfo_e, eboot_e = iso.lookup("PS3_GAME/PARAM.SFO"), iso.lookup("PS3_GAME/USRDIR/EBOOT.BIN")
        if not sfo_e:
            return _problem("iso", p, "not_a_game", "That disc image has no PS3_GAME/PARAM.SFO: it is not a PS3 "
                            "game disc. " + WHAT_TO_POINT + ".")
        sfo = iso.head(sfo_e, 1 << 16)
        eboot = iso.head(eboot_e, 4) if eboot_e else b""
        # An image whose files are still encrypted as on the disc has neither file's signature; a decrypted image has
        # both. Tried on Windows (2026-12-23) with the US disc's decrypted image encrypted again as on the disc; not
        # with an original image.
        if sfo[:4] != SFO_MAGIC or (eboot_e and eboot != SCE_MAGIC):
            return _problem("iso-encrypted", p, "iso_encrypted", "That disc image is still encrypted as it is on the "
                            "disc, and this port cannot read that kind of image. Use a decrypted image, or a "
                            "copy of the disc's folder whose files read as the game reads them "
                            "(docs/GETTING-FILES.md).", edition="unknown")
        fields = edition_map.sfo_fields_bytes(sfo)
        title = fields.get("TITLE_ID", "")
        if title == rd.EU_DISC_TITLE:
            game = iso.lookup("PS3_GAME")
            size = sum(e["size"] for _r, e in iso.walk(game))
            bad = _other_version(fields, title)
            if bad:
                return _problem("iso", p, "other_edition", bad, title=title, edition="eu")
            need = size + edition_map.EDITIONS["EU"]["eboot"][0] + rpcs3_bytes(work)
            return _ok("iso", p, "eu", "A decrypted image of the European Killzone HD disc (BCES01743): its game "
                       "files are extracted into the port's work folder and the official RPCS3 decrypts a copy of "
                       "its EBOOT.", ["--copy", p], "iso", 1, need, copy, title=title, src=p)
        if title == TRILOGY_DISC:
            pkgs = [x for x in _iso_pkgs(iso) if x[2] == US_CID]
            if not pkgs:
                return _problem("iso", p, "not_a_game", "That image of the Killzone Trilogy disc has no Killzone HD "
                                "package in its PS3_EXTRA folder.", edition="trilogy-us")
            need = pkgs[0][1]["size"] + rd.NEED_FREE + rpcs3_bytes(work)
            return _ok("iso", p, "trilogy-us", "A decrypted image of the Killzone Trilogy disc: its Killzone HD "
                       "package is extracted into the port's work folder and the official RPCS3 installs it.",
                       ["--copy", p], "iso", 1, need, copy, title=imp.TITLE, content_id=US_CID, src=p)
        return _problem("iso", p, "not_a_game", f"That is the disc image of another game ({title or 'no title'}), "
                        "not Killzone HD (the Killzone Trilogy disc BCUS98116 or the European disc BCES01743).",
                        edition="unknown", title=None)


def _other_version(fields, title):
    """A sentence when a known title's PARAM.SFO names another version than 01.00 (only a field that is there)."""
    for k in ("VERSION", "APP_VER"):
        v = fields.get(k)
        if v and v != "01.00":
            return (f"That is Killzone HD {title} version {v}, and the port was made from version 01.00. The port "
                    "cannot use this version yet. Please report it at github.com/gustavomorinaga/project-vekta/issues, "
                    "with the edition and version named here.")
    return None


def _identify_decrypted(d, work):
    """The decrypted files EBOOT.elf and data_ps3.psarc in d (or its USRDIR), judged by their first bytes and size
    (the check step hashes them), with the game folder found beside them; None when they are not there."""
    for base in (d, os.path.join(d, "USRDIR")):
        eboot, psarc = os.path.join(base, "EBOOT.elf"), os.path.join(base, "data_ps3.psarc")
        if os.path.isfile(eboot) and os.path.isfile(psarc):
            break
    else:
        return None
    if _head(eboot, 4) != ELF_MAGIC or _head(psarc, 4) != PSARC_MAGIC:
        return _problem("decrypted", d, "not_a_game", "EBOOT.elf and data_ps3.psarc are there but are not "
                        "decrypted files (an ELF and a PSARC). " + WHAT_TO_POINT + ".")
    size = _size(psarc)
    edition = next((("us" if k == "US" else "eu") for k, ed in edition_map.EDITIONS.items()
                    if ed["psarc"][0] == size), "unknown")
    game = next((g for g in (d, os.path.dirname(d), os.path.dirname(base)) if os.path.isfile(os.path.join(g, "PARAM.SFO"))),
                None)
    title = edition_map.sfo_title(os.path.join(game, "PARAM.SFO")) if game else None
    args = (["--game", game] if game else []) + ["--eboot", eboot, "--psarc", psarc]
    copy = copy_first(eboot, work)
    msg = ("Decrypted files (EBOOT.elf and data_ps3.psarc" + (f", {NAMES[edition]}" if edition != "unknown" else "")
           + "): used as they are; the check step compares them with the tested files.")
    if not game:
        msg += " The installed game's folder (with PARAM.SFO) is needed too: give it under Advanced."
    return _ok("decrypted", d, edition, msg, args, "decrypted", 0, (_size(eboot) + size) * copy, copy,
               title=title, eboot=eboot, psarc=psarc, game=game)


def _in_rpcs3(game):
    """rpcs3_import.resolve() of the RPCS3 that has this very game folder, or None."""
    root = imp.rpcs3_root_of(game)
    if not root and not imp._game_of(game):
        return None
    r = imp.resolve(game)
    if not r.get("game") or os.path.normcase(os.path.realpath(r["game"])) != os.path.normcase(os.path.realpath(game)):
        return None
    return r


def _identify_installed(game, rap, work, title, r=None):
    """An installed game folder (PARAM.SFO and USRDIR) of NPUA80856 or NPEA00418. r: resolve() of the RPCS3 that has
    it, when the player gave that RPCS3 (its vfs.yml may keep the game where the game's folder does not tell)."""
    edition = EDITION[title]
    fields = edition_map.sfo_fields(os.path.join(game, "PARAM.SFO"))
    bad = _other_version(fields, title)
    if bad:
        return _problem("installed", game, "other_edition", bad, title=title, edition=edition)
    usr = os.path.join(game, "USRDIR")
    missing = [n for n in ("EBOOT.BIN", "data_ps3.psarc.edat") if not os.path.isfile(os.path.join(usr, n))]
    if missing:
        return _problem("installed", game, "game_incomplete", f"That Killzone HD folder ({title}) is missing "
                        f"USRDIR/{' and USRDIR/'.join(missing)}: install or copy the game again.", title=title,
                        edition=edition)
    need = _decrypted_bytes(edition)
    r = r or _in_rpcs3(game)
    if r and r["status"] == "ok":
        return _ok("installed", game, edition, f"Killzone HD ({NAMES[edition]}, {title}) installed in your RPCS3: "
                   "your RPCS3 makes the decrypted copies in the port's work folder.", ["--rpcs3", game], "rpcs3", 0,
                   need, title=title, src=game, game=game)
    # No RPCS3 of the player's has it (copied from a PS3, or an RPCS3 whose program is not found): the official RPCS3
    # decrypts the copies. A Store copy's archive (licence type 1 or 2) needs its .rap.
    edat = os.path.join(usr, "data_ps3.psarc.edat")
    lic = imp.edat_license(edat)
    cid = _edat_content_id(edat)
    hdd0 = r.get("dev_hdd0") if r else None
    found = None
    if lic in (1, 2):
        if rap:
            found = rap if os.path.isfile(rap) else None
        elif cid:
            for d in (game, os.path.dirname(game)):
                found = found or _find_rap(os.path.join(d, "x"), cid, None)
        if not found and not hdd0:
            return _problem("installed", game, "no_rap", f"That Killzone HD folder ({title}) is a PlayStation Store "
                            "copy, and its data archive needs its licence: give its .rap too"
                            + (f", or put it beside the folder named {cid}.rap." if cid else "."), title=title,
                            edition=edition, need_rap=1, need_rpcs3=1, content_id=cid)
    copy = copy_first(game, work)
    need += _tree_bytes(game) * copy + rpcs3_bytes(work)
    args = ["--copy", game] + (["--rap", found] if found else [])
    return _ok("installed", game, edition, f"Killzone HD ({NAMES[edition]}, {title}), an installed game folder that "
               "no RPCS3 of yours has: the official RPCS3 makes the decrypted copies in the port's work folder"
               + (f" {RAP_NOTE}." if found else "."), args, "official", 1, need, copy, title=title, src=game,
               game=game, rap=found, hdd0=hdd0, content_id=cid, need_rap=0)


def _edat_content_id(edat):
    """The content ID in an .edat's NPD header (bytes 0x10 to 0x40), or None."""
    h = _head(edat, 0x40)
    if len(h) < 0x40 or h[:4] != b"NPD\0":
        return None
    return h[0x10:0x40].split(b"\0")[0].decode("ascii", "replace") or None


def _identify_disc_eu(p, work):
    g = rd.find_eu_disc(p)
    psarc_size = edition_map.EDITIONS["EU"]["psarc"][0]
    code = rd.eu_disc_problem(g, psarc_size)
    if code:
        return _problem("disc-eu", p, code, rd.HELP[code], title=rd.EU_DISC_TITLE, edition="eu")
    bad = _other_version(edition_map.sfo_fields(os.path.join(g, "PARAM.SFO")), rd.EU_DISC_TITLE)
    if bad:
        return _problem("disc-eu", p, "other_edition", bad, title=rd.EU_DISC_TITLE, edition="eu")
    copy = copy_first(g, work)
    need = edition_map.EDITIONS["EU"]["eboot"][0] + _tree_bytes(g) * copy + rpcs3_bytes(work)
    return _ok("disc-eu", p, "eu", "A copy of the European Killzone HD disc (BCES01743): the official RPCS3 decrypts "
               "a copy of its EBOOT, and its data archive is read " + ("from the copy made in the port's work folder."
                                                                       if copy else "where it is."),
               ["--copy", p] if copy else ["--disc", p], "disc", 1, need, copy, title=rd.EU_DISC_TITLE, src=p, game=g)


# How far the search for a disc's package looks under a folder (rpcs3_disc.find_pkg's walk had no limit but depth 5:
# a stray .pkg in a big folder, such as Downloads, made identify walk it all, longer than the setup's 60 s wait).
# PS3_EXTRA/<folder>/DATA000.PKG is 2 folders down, and the disc's folder may be one more below the answer.
WALK_DEPTH, WALK_DIRS, WALK_SECS, WALK_PKGS = 4, 400, 3.0, 40


def _find_pkg(p):
    """The disc's package (the US content ID) under folder p, PS3_EXTRA first, looking at most WALK_DEPTH folders
    deep, WALK_DIRS folders, WALK_SECS seconds and WALK_PKGS package headers: (path or None, None or "eu_pkg" or
    "no_pkg", [the European Store packages seen])."""
    hits, n, t0 = [], 0, time.monotonic()
    for base, dirs, files in os.walk(p):
        n += 1
        if base[len(p):].count(os.sep) >= WALK_DEPTH:
            dirs[:] = []
        dirs.sort(key=lambda d: (d.upper() != "PS3_EXTRA", d.upper()))
        hits += [os.path.join(base, f) for f in sorted(files) if f.lower().endswith(".pkg")]
        if n >= WALK_DIRS or len(hits) >= WALK_PKGS or time.monotonic() - t0 > WALK_SECS:
            break
    eu = []
    for h in hits[:WALK_PKGS]:
        cid = rd.pkg_content_id(h)
        if cid == US_CID:
            return h, None, eu
        if cid == EU_CID:
            eu.append(h)
    return None, "eu_pkg" if eu else "no_pkg", eu


def _looks_like_disc(p):
    """A folder laid out as a PS3 disc (or a part of one) whatever the game: PS3_GAME, PS3_EXTRA or PS3_DISC.SFB in
    it, PS3_EXTRA itself, or a folder holding a .pkg and no .rap."""
    names = _listdir(p)
    if os.path.basename(os.path.normpath(p)).upper() == "PS3_EXTRA":
        return True
    if any(n.lower().endswith(".pkg") for n in names) and not any(n.lower().endswith(".rap") for n in names):
        return True
    return any(n.upper() in ("PS3_GAME", "PS3_EXTRA", "PS3_DISC.SFB") for n in names)


def games_inside(d):
    """The folders right inside d whose PARAM.SFO names Killzone HD (NPUA80856, NPEA00418 or the European disc's
    BCES01743), by name."""
    return [n for n in _listdir(d)
            if edition_map.sfo_title(os.path.join(d, n, "PARAM.SFO")) in imp.TITLES + (rd.EU_DISC_TITLE,)]


def _identify_rpcs3(p, rap, work, depth):
    """An RPCS3 folder: the game installed in it, else a Killzone HD disc its games.yml lists."""
    r = imp.resolve(p)
    if r.get("game") and r["status"] == "ok":
        a = _identify_installed(r["game"], rap, work, r.get("title") or imp.TITLE, r) if r.get("title") != \
            rd.EU_DISC_TITLE else _identify_folder(r["game"], rap, work, depth + 1)
        if a["result"] == "ok" and a["route"] == "rpcs3":
            a["firstrun"], a["args"], a["path"] = quote_args(["--rpcs3", p]), ["--rpcs3", p], p
        return a
    if r.get("game"):
        a = _identify_installed(r["game"], rap, work, r.get("title") or imp.TITLE, r)
        if a["result"] == "ok" and a["route"] == "official":   # p, not the game: the build looks it up again from there
            a["args"][1] = a["path"] = p
            a["firstrun"] = quote_args(a["args"])
        return a
    for serial in (rd.EU_DISC_TITLE, TRILOGY_DISC):
        g = loc.game_path(p, serial)
        if g.get("ok") and depth < 2:
            a = identify(g["disc_dir"], rap, work, depth + 1)
            if a["result"] == "ok":
                a["kind"] = "rpcs3-listed"
                a["message"] = f"RPCS3 lists a Killzone HD disc ({serial}) at {g['disc_dir']}. " + a["message"]
            return a
    return _problem("unknown", p, "not_found", "That RPCS3 folder has no Killzone HD: it is not installed in its "
                    "dev_hdd0/game and no Killzone HD disc is in its game list. Install the game in RPCS3, or point "
                    "at your copy itself (" + WHAT_TO_POINT[9:] + ").")


def _identify_folder(p, rap, work, depth):
    names = _listdir(p)
    upper = {n.upper(): n for n in names}
    if loc.is_rpcs3(p):
        return _identify_rpcs3(p, rap, work, depth)
    if os.path.basename(p).upper() == "USRDIR" and os.path.isfile(os.path.join(os.path.dirname(p), "PARAM.SFO")):
        return _identify_folder(os.path.dirname(p), rap, work, depth)
    if rd.find_eu_disc(p):
        return _identify_disc_eu(p, work)
    sfo = os.path.join(p, upper.get("PARAM.SFO", "PARAM.SFO"))
    if os.path.isfile(sfo):
        title = edition_map.sfo_title(sfo)
        dec = _identify_decrypted(p, work)   # decrypted files kept beside the game's PARAM.SFO
        if dec:
            return dec
        if title in imp.TITLES:
            return _identify_installed(p, rap, work, title)
        if title == TRILOGY_DISC:   # the Trilogy disc's PS3_GAME: its package is in PS3_EXTRA, beside it
            return _identify_folder(os.path.dirname(p), rap, work, depth)
        return _problem("unknown", p, "not_a_game", f"That is another game's folder ({title or 'its PARAM.SFO has no '
                        'title'}), not Killzone HD (NPUA80856, NPEA00418 or BCES01743). " + WHAT_TO_POINT + ".",
                        edition="unknown")
    dec = _identify_decrypted(p, work)
    if dec:
        return dec
    if _looks_like_disc(p):
        pkg, code, eu = _find_pkg(p)
        if pkg:
            ident = _identify_pkg(pkg, rap, work)
            if ident["result"] == "ok" and ident["kind"] == "pkg":   # the disc's folder: the route takes it as it is
                copy = ident["copy_first"]
                ident.update(kind="disc-us", path=p, src=pkg if copy else p, message="A copy of the Killzone Trilogy "
                             "disc: the official RPCS3 installs its Killzone HD package in the port's work folder.")
                ident["args"] = ["--copy", pkg] if copy else ["--disc", p]
                ident["firstrun"] = quote_args(ident["args"])
            return ident
        if code == "eu_pkg" and eu:
            return _identify_pkg(eu[0], rap, work)
        title = edition_map.sfo_title(os.path.join(p, upper.get("PS3_GAME", "PS3_GAME"), "PARAM.SFO"))
        return _problem("unknown", p, "not_a_game", "That is a PS3 disc copy" + (f" of another game ({title})" if title
                        and title != TRILOGY_DISC else "") + ", but no Killzone HD package or game is in it. Point at "
                        "the Killzone Trilogy disc's folder (with PS3_EXTRA in it) or the European Killzone HD disc's "
                        "(with PS3_GAME in it).", edition="unknown")
    # A folder that holds the copy: a Store package (with its licence), one disc image, one game folder
    pkgs = [os.path.join(p, n) for n in names if n.lower().endswith(".pkg")]
    known = [x for x in pkgs if rd.pkg_content_id(x) in STORE_CIDS]
    if known and depth < 2:
        return identify(known[0], rap, work, depth + 1)
    isos = [os.path.join(p, n) for n in names if n.lower().endswith(".iso") and os.path.isfile(os.path.join(p, n))]
    if len(isos) == 1 and depth < 2:
        return identify(isos[0], rap, work, depth + 1)
    inside = games_inside(p)
    if len(inside) == 1 and depth < 2:
        return identify(os.path.join(p, inside[0]), rap, work, depth + 1)
    if inside:
        return _problem("unknown", p, "games_inside", "Killzone HD is in more than one folder inside that one ("
                        + ", ".join(inside) + "): point at the one to use.")
    if any(n.lower().endswith(".rap") for n in names):
        return _problem("unknown", p, "no_pkg", "That folder holds a PlayStation Store licence (.rap) but not the "
                        "game's package (.pkg) of Killzone HD. Point at the .pkg and give the .rap with it.")
    if len(isos) > 1:
        return _problem("unknown", p, "not_a_game", "That folder holds several disc images: point at the one of "
                        "Killzone HD.")
    what = f"{len(names)} item(s), none of them Killzone HD" if names else "nothing"
    return _problem("unknown", p, "not_a_game", f"That folder holds {what}. " + WHAT_TO_POINT + ".")


# ---------------------------------------------------------------------------------- the old rules, answered here
def is_disc(path):
    """The disc route's copies (rpcs3_disc.is_disc, launch.is_disc): the Killzone Trilogy disc or its package, the
    European disc; also a folder laid out as a PS3 disc that is not Killzone HD, so that the disc route names what
    is wrong with it. A Store package with its licence, an image, an installed game or decrypted files are not."""
    a = identify(path)
    if a["kind"] in ("disc-us", "disc-eu", "pkg"):
        return True
    if a["kind"] in ("unknown", "missing") and a.get("code") not in ("no_pkg",) and os.path.exists(_norm(path)):
        p = _norm(path)
        return p.lower().endswith(".pkg") if os.path.isfile(p) else _looks_like_disc(p)
    return False


def rpcs3_hint(paths, m=None):
    """firstrun.rpcs3_hint: the RPCS3 folder one of the given paths lies in (the player pointed into RPCS3's
    dev_hdd0 or dev_flash), or a game folder that an RPCS3 found elsewhere has (its vfs.yml keeps games outside its
    folder); else None. m: the rpcs3_import module (firstrun's tests give a stand-in)."""
    m = m or imp
    root_of = getattr(m, "rpcs3_root_of", None)
    for name in ("game", "eboot", "psarc"):
        r = root_of(paths.get(name)) if root_of and paths.get(name) else None
        if r:
            return r
    game_of = getattr(m, "_game_of", None)
    for name in ("game", "eboot"):
        p = paths.get(name)
        if game_of and p and game_of(p):
            r = m.resolve(p)
            if r.get("root") and r.get("game"):
                return p
    return None


# ------------------------------------------------------------------------------------------------------- find
def drive_roots():
    """The top folder of each drive: on Windows every drive letter that is a local, removable or optical drive (not a
    network drive); on Linux every mounted block device, but the system's own folders."""
    if WINDOWS:
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            mask = k32.GetLogicalDrives()
        except (ImportError, AttributeError, OSError):
            return []
        roots = [f"{chr(65 + i)}:\\" for i in range(26) if mask >> i & 1]
        return [r for r in roots if k32.GetDriveTypeW(r) in (2, 3, 5, 6)]
    try:
        with open("/proc/self/mounts", encoding="utf-8", errors="replace") as f:
            rows = [ln.split() for ln in f]
    except OSError:
        return []
    skip = ("/boot", "/snap", "/proc", "/sys", "/dev", "/run/user", "/var/lib")
    out = []
    for r in rows:
        if len(r) >= 2 and r[0].startswith("/dev/"):
            mp = r[1].replace("\\040", " ")
            if mp != "/" and not mp.startswith(skip) and mp not in out:
                out.append(mp)
    return out


def find(hint=None, drives=None, work=None):
    """The copies found without asking: the game in RPCS3's usual places (or hint) and the Killzone HD discs its
    games.yml lists (rpcs3_locate.py's places and rules: no wide scans, never a .rap, act.dat or exdata), and a PS3
    disc at the top folder of a drive (PS3_DISC.SFB: only whether it is there; drives: the folders to look at, else
    drive_roots()). A list of identify() answers, those that can be used first; copies that are not Killzone HD are
    left out."""
    seen, out = set(), []

    def add(path):
        key = os.path.normcase(os.path.realpath(path))
        if key in seen:
            return
        seen.add(key)
        a = identify(path, work=work)
        if a["kind"] not in ("unknown", "missing"):
            out.append(a)

    roots = [c["root"] for c in loc.find_rpcs3(hint or None) if c.get("root")]
    roots += [] if hint else imp.nested_portables()
    for root in roots:
        if loc.is_rpcs3(root):
            add(root)
    old = _quiet_errors()
    try:
        for d in (drive_roots() if drives is None else drives):
            if os.path.isfile(os.path.join(d, "PS3_DISC.SFB")):
                add(d)
    finally:
        _quiet_errors(old)
    out.sort(key=lambda a: a["result"] != "ok")
    return out


def _quiet_errors(mode=None):
    """Windows: no "There is no disk in the drive" box while drives are looked at (SetErrorMode); the old mode."""
    if not WINDOWS:
        return None
    try:
        import ctypes
        return ctypes.windll.kernel32.SetErrorMode(1 if mode is None else mode)   # SEM_FAILCRITICALERRORS
    except (ImportError, AttributeError, OSError):
        return None


# ---------------------------------------------------------------------------------------------------- prepare
def _place(src, dst):
    """dst as a hard link to src (no second copy, and the file is not even opened), else (another drive, or a file
    system without hard links) a byte-for-byte copy, which opens it but never looks at what is in it. Used for the
    .rap too: it is only ever handed on."""
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    try:
        os.remove(dst)
    except OSError:
        pass
    try:
        os.link(src, dst)
    except OSError:
        shutil.copyfile(src, dst)


def _copy_tree(src, dst, log, step=None):
    """src (a file or a folder) copied into dst; files already there with the same size are kept (a run stopped
    half-way goes on)."""
    files = [(src, dst)] if os.path.isfile(src) else [
        (os.path.join(b, n), os.path.join(dst, os.path.relpath(os.path.join(b, n), src)))
        for b, _d, fs in os.walk(src) for n in sorted(fs)]
    for i, (s, d) in enumerate(files):
        if os.path.isfile(d) and _size(d) == _size(s):
            continue
        if step:
            step(i, len(files), os.path.basename(s))
        os.makedirs(os.path.dirname(d), exist_ok=True)
        shutil.copyfile(s, d + ".part")
        os.replace(d + ".part", d)
    log(f"intake: {len(files)} file(s) copied from {loc.redact(src)} into {loc.redact(dst)}")
    return dst


def _space(work, need):
    os.makedirs(work, exist_ok=True)
    return shutil.disk_usage(work).free >= need


def _fail(code, text, status="problems"):
    return {"status": status, "problems": [{"code": code, "text": text}]}


def prepare(work, ident, exe=None, log=None, step=None):
    """Runs the route identify() chose: the paths firstrun saves, as rpcs3_import.prepare and rpcs3_disc.prepare give
    them ({"status": ok|problems|failed, "game", "eboot", "psarc", "pending", "exe", "problems"}). exe: an official
    RPCS3 (argv list) instead of the pinned download (tests)."""
    log = log or (lambda line: None)
    if ident.get("result") != "ok":
        return _fail(ident.get("code") or "not_a_game", ident.get("message") or "That copy cannot be used.")
    work = os.path.abspath(work)
    route, src = ident["route"], ident.get("src") or ident["path"]
    log(f"intake: {ident['kind']} ({ident.get('edition', 'unknown')}) at {loc.redact(ident['path'])}")
    prep = os.path.join(work, "prep")
    if route == "rpcs3":
        return imp.prepare(work, ident["path"], log=log, step=step)
    if route == "decrypted":
        res = {"status": "ok", "problems": [], "game": ident.get("game") or "", "eboot": ident["eboot"],
               "psarc": ident["psarc"]}
        if ident.get("copy_first"):
            if not _space(work, ident.get("need_bytes", 0)):
                return _fail("no_space", "Not enough free space in the install folder to copy the files in.")
            res["eboot"] = _copy_tree(ident["eboot"], os.path.join(prep, "EBOOT.elf"), log, step)
            res["psarc"] = _copy_tree(ident["psarc"], os.path.join(prep, "data_ps3.psarc"), log, step)
        return res
    if route == "iso":
        return _prepare_iso(work, ident, exe, log, step)
    if route == "store":
        return _prepare_store(work, ident, exe, log, step)
    if ident.get("copy_first"):
        if not _space(work, _tree_bytes(src)):
            return _fail("no_space", "Not enough free space in the install folder to copy the game in from its drive.")
        if route == "disc" and ident["kind"] == "disc-eu":
            src = _copy_tree(ident["game"], os.path.join(prep, "copy", rd.EU_DISC_TITLE, "PS3_GAME"), log, step)
            src = os.path.dirname(src)
        elif route == "official":
            src = _copy_tree(ident["game"], os.path.join(prep, "copy", ident["title"]), log, step)
        else:
            src = _copy_tree(src, os.path.join(prep, "copy", os.path.basename(src)), log, step)
    if route == "disc":
        return rd.prepare(work, src, exe, log, step)
    if route == "official":
        return _prepare_official(work, dict(ident, game=src if ident.get("copy_first") else ident["game"]), exe, log,
                                 step)
    return _fail("not_a_game", f"intake: no route {route}")


def _decrypt_into(work, exe, game, title, log, step, hdd0=None, scrub=True):
    """The official RPCS3 decrypts copies of the installed game's EBOOT.BIN and, unless it waits for the game's key
    (licence type 3), its data archive into work/prep: rpcs3_import.decrypt, judged by SHA-256. -> result dict."""
    prep = os.path.join(work, "prep")
    eboot_spec, archive = imp.files_for(title)
    edat = os.path.join(game, "USRDIR", "data_ps3.psarc.edat")
    eboot, psarc = os.path.join(prep, eboot_spec[1]), os.path.join(prep, imp.PSARC_NAME)
    want = [] if os.path.isfile(eboot) and imp.sha256(eboot) == eboot_spec[3] else \
        [(os.path.join(game, "USRDIR", eboot_spec[0]), eboot_spec)]
    pending = imp.needs_game_key(edat)
    if not pending and not (os.path.isfile(psarc) and _size(psarc) == archive[2] and imp.sha256(psarc) == archive[3]):
        want.append((edat, archive))
    res = {"status": "failed", "problems": [], "game": game, "edat": edat, "exe": exe}
    if want:
        try:
            d = imp.decrypt(exe, want, prep, log=log, hdd0=hdd0, step=step, title=title)
        finally:
            if scrub:   # RPCS3's own lines may name the licence: not kept
                try:
                    os.remove(os.path.join(prep, "rpcs3-decrypt.log"))
                except OSError:
                    pass
        if not d["ok"]:
            res["problems"] = d["problems"]
            return res
        if archive[1] in d["files"]:
            os.replace(d["files"][archive[1]], psarc)
    if pending and not os.path.isfile(psarc):
        import json
        with open(os.path.join(prep, imp.EXE_RECORD), "w", encoding="utf-8") as f:
            json.dump(exe, f)   # the data step uses this RPCS3 (kzbuild.data_rpcs3)
        res["pending"] = "key"
        log("rpcs3: the game's data archive needs the key the game passes when it starts: it is made after the build")
    res.update(status="ok", eboot=eboot, psarc=psarc)
    return res


def _rap_home(stage, rap, cid):
    """A dev_hdd0 of the staging folder with the licence where RPCS3 looks for it (home/00000001/exdata/<content
    ID>.rap), linked or copied (_place), never read; for rpcs3_import.decrypt's hdd0."""
    hdd0 = os.path.join(stage, "dev_hdd0")
    _place(rap, os.path.join(hdd0, *imp.EXDATA, cid + ".rap"))
    return hdd0


def _prepare_official(work, ident, exe, log, step):
    """An installed game folder no RPCS3 of the player's has: the pinned official RPCS3 decrypts the copies."""
    game, title = ident["game"], ident["title"]
    prep = os.path.join(work, "prep")
    os.makedirs(prep, exist_ok=True)
    if exe is None:
        exe, code = rd.fetch(work, log)
        if code:
            return _fail(code, rd.HELP[code], "failed")
    stage = os.path.join(prep, "stage")
    try:
        hdd0 = ident.get("hdd0")
        if ident.get("rap"):
            hdd0 = _rap_home(stage, ident["rap"], ident.get("content_id") or STORE_CIDS_BY_TITLE[title])
        return _decrypt_into(work, exe, game, title, log, step, hdd0=hdd0)
    finally:
        shutil.rmtree(stage, ignore_errors=True)


STORE_CIDS_BY_TITLE = {v: k for k, v in STORE_CIDS.items()}
STORE_INSTALL_TIMEOUT = rd.INSTALL_TIMEOUT


def _installed_game(cfg, title):
    """Where RPCS3 installs title under its redirected settings in cfg (rpcs3_disc.game_dir's layout)."""
    return os.path.join(os.path.dirname(rd.game_dir(cfg)), title)


def install_store(exe, stage, prep, title, log=None, timeout=STORE_INSTALL_TIMEOUT, grace=rd.GRACE, poll=0.25):
    """rpcs3 --headless --installpkg STAGE (the staging folder with the package and its .rap) with RPCS3's settings in
    prep/store-rpcs3; then the game folder moved to prep/store/<title> and RPCS3's settings and logs removed.
    Run on Windows (2026-12-23) with the real European package and its .rap, not yet on Linux. RPCS3's
    sources say that --installpkg given a folder installs its packages and takes the .rap files beside them; when that
    installs nothing, the package file itself is tried once. The install is judged by the files (PARAM.SFO naming the
    title, USRDIR/EBOOT.BIN and the .edat), and the decrypted copies by SHA-256 afterwards, not by RPCS3's exit code.
    -> (game folder or None, problems)."""
    log = log or (lambda line: None)
    cfg, final = os.path.join(prep, "store-rpcs3"), os.path.join(prep, "store", title)
    pkgs = [os.path.join(stage, n) for n in _listdir(stage) if n.lower().endswith(".pkg")]
    game = _installed_game(cfg, title)
    timed_out = False
    for target in [stage] + pkgs[:1]:
        shutil.rmtree(cfg, ignore_errors=True)
        os.makedirs(cfg)
        out_file = os.path.join(cfg, "rpcs3-install.txt")
        argv = list(exe) + ["--headless", "--installpkg", target]
        log("rpcs3: " + " ".join(loc.redact(a) if os.path.isabs(a) else a for a in argv))
        kw: dict = {"creationflags": 0x08000000} if WINDOWS else {"start_new_session": True}
        t0, done_at = time.monotonic(), None
        with open(out_file, "wb") as out:
            proc = subprocess.Popen(argv, cwd=cfg, env=rd.install_env(cfg), stdin=subprocess.DEVNULL, stdout=out,
                                    stderr=subprocess.STDOUT, **kw)
            while proc.poll() is None:
                now = time.monotonic()
                if done_at is None and rd.known_lines(cfg, out_file):
                    done_at = now
                if (done_at is not None and now - done_at > grace) or now - t0 > timeout:
                    timed_out = done_at is None
                    imp._stop(proc)
                    break
                time.sleep(poll)
            proc.wait()
        said = rd.known_lines(cfg, out_file)
        log(f"rpcs3: exit {proc.returncode} after {time.monotonic() - t0:.0f} s"
            + (" (stopped at the time limit)" if timed_out else "") + "".join(f"\nrpcs3: {s}" for s in said[:4]))
        rd.scrub_logs(cfg)
        if _store_ok(game, title) or timed_out:
            break
    if not _store_ok(game, title):
        shutil.rmtree(cfg, ignore_errors=True)
        code = "install_timeout" if timed_out else "install_failed"
        return None, [{"code": code, "text": rd.HELP[code].replace("Copy the package from the disc again; a damaged "
                                                                   "copy is refused.", "Check the package and its "
                                                                   ".rap, then try again.")}]
    shutil.rmtree(final, ignore_errors=True)
    os.makedirs(os.path.dirname(final), exist_ok=True)
    os.replace(game, final)
    shutil.rmtree(cfg, ignore_errors=True)   # with RPCS3's own copy of the licence
    log(f"rpcs3: the game is installed in {loc.redact(final)}")
    return final, []


def _store_ok(game, title):
    usr = os.path.join(game, "USRDIR")
    return edition_map.sfo_title(os.path.join(game, "PARAM.SFO")) == title and \
        all(os.path.isfile(os.path.join(usr, n)) for n in ("EBOOT.BIN", "data_ps3.psarc.edat"))


def _prepare_store(work, ident, exe, log, step):
    """A PlayStation Store package with its .rap: both linked (else copied) into work/prep/store-in, installed there by
    the official RPCS3 (install_store), then its EBOOT.BIN and .edat decrypted (with the licence in a staging
    dev_hdd0 of the same folder); the staging folder, with the licence, is removed afterwards."""
    title, cid = ident["title"], ident["content_id"]
    prep = os.path.join(work, "prep")
    final = os.path.join(prep, "store", title)
    stage = os.path.join(prep, "store-in")
    ready = _store_ok(final, title)
    if not ready and not _space(work, max(0, ident.get("need_bytes", 0) - rpcs3_bytes(None))):
        return _fail("no_space", "Not enough free space in the install folder: about "
                     f"{ident.get('need_bytes', 0) / GIB:.1f} GB is needed to install the Store package.")
    os.makedirs(prep, exist_ok=True)
    if exe is None:
        exe, code = rd.fetch(work, log)
        if code:
            return _fail(code, rd.HELP[code], "failed")
    try:
        shutil.rmtree(stage, ignore_errors=True)
        os.makedirs(stage)
        rap = os.path.join(stage, cid + ".rap")
        _place(ident["rap"], rap)
        if not ready:
            if step:
                step(0, 3, os.path.basename(ident["src"]))
            _place(ident["src"], os.path.join(stage, os.path.basename(ident["src"])))
            game, probs = install_store(exe, stage, prep, title, log)
            if probs:
                return {"status": "failed", "problems": probs, "exe": exe}
        hdd0 = _rap_home(stage, rap, cid)
        res = _decrypt_into(work, exe, final, title, log,
                            step and (lambda i, n, name: step(1 + i, 1 + n, name)), hdd0=hdd0)
        res["pkg"] = ident["src"]
        return res
    finally:
        shutil.rmtree(stage, ignore_errors=True)


def _prepare_iso(work, ident, exe, log, step):
    """A decrypted disc image: the files the route needs extracted into work/prep/iso (kept from an earlier run when
    their size is right), then the disc route on them. The European disc: its PS3_GAME folder (about 3.5 GB) and
    PS3_DISC.SFB, read there afterwards. The Trilogy disc: its Killzone HD package, removed once installed."""
    src, edition = ident["src"], ident["edition"]
    dest = os.path.join(work, "prep", "iso", ident.get("title") or "disc")
    with Iso(src) as iso:
        if edition == "eu":
            files = [(r, e) for r, e in iso.walk(iso.lookup("PS3_GAME"), "PS3_GAME")]
            sfb = iso.lookup("PS3_DISC.SFB")
            if sfb and not sfb["dir"]:
                files.append(("PS3_DISC.SFB", sfb))
        else:
            files = [(r, e) for r, e, cid in _iso_pkgs(iso) if cid == US_CID][:1]
        left = sum(e["size"] for r, e in files if _size(os.path.join(dest, *_out_rel(r))) != e["size"])
        if left and not _space(work, left):
            return _fail("no_space", f"Not enough free space in the install folder: about {left / GIB:.1f} GB is "
                         "needed to extract the disc image.")
        for i, (r, e) in enumerate(files):
            out = os.path.join(dest, *_out_rel(r))
            if _size(out) == e["size"] and os.path.isfile(out):
                continue
            if step:
                step(i, len(files), e["name"])
            iso.extract(e, out)
        log(f"intake: {len(files)} file(s) of the image extracted into {loc.redact(dest)}")
    target = dest if edition == "eu" else os.path.join(dest, *_out_rel(files[0][0]))
    res = rd.prepare(work, target, exe, log, step)
    if res["status"] == "ok" and edition != "eu":
        try:   # installed into work/prep/disc: the extracted package is not read again
            os.remove(target)
        except OSError:
            pass
    return res


# ------------------------------------------------------------------------------------------------ command line
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    a1 = sub.add_parser("identify", help="say what a folder or file is")
    a1.add_argument("path")
    a1.add_argument("--rap", help="the PlayStation Store licence (.rap) of a .pkg (never read: linked or copied)")
    a1.add_argument("--work", help="the port's work folder (the RPCS3 download is left out of need_bytes when there)")
    a2 = sub.add_parser("find", help="the copies found without asking")
    a2.add_argument("--hint", help="an RPCS3 folder to look at instead of the usual places")
    a2.add_argument("--work")
    a3 = sub.add_parser("prepare", help="identify, then run the route (the decrypted copies in WORK/prep)")
    a3.add_argument("path")
    a3.add_argument("--rap")
    a3.add_argument("--work", required=True)
    a3.add_argument("--rpcs3-exe", help="an official RPCS3 to use instead of the pinned download (tests)")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    if a.cmd == "identify":
        ans = identify(a.path, a.rap, a.work)
        print("\n".join(lines(ans)))
        return 0 if ans["result"] == "ok" else 1
    if a.cmd == "find":
        found = find(a.hint, work=a.work)
        out = []
        for i, ans in enumerate(found, 1):
            out.append(f"copy={i}")
            out += lines(ans)[:-1] + [f"copy_result={ans['result']}"]
        out.append(f"found={len(found)}")
        if any(x["result"] == "ok" for x in found):
            out.append("result=ok")
        else:
            out += ["code=not_found", "message=No copy of Killzone HD was found in RPCS3 or at the top of a drive. "
                    + WHAT_TO_POINT + ".", "result=problem"]
        print("\n".join(out))
        return 0 if out[-1] == "result=ok" else 1
    ans = identify(a.path, a.rap, a.work)
    res = prepare(a.work, ans, [a.rpcs3_exe] if a.rpcs3_exe else None, log=lambda line: print(line, file=sys.stderr))
    print("\n".join(rd.lines(res)))
    return 0 if res["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())

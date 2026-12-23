#!/usr/bin/env python3
"""Host test for tools/release/intake.py (the one door for the player's copy): every kind of copy is named with its
edition, route, firstrun options and space, from stand-in files made here (PARAM.SFO, package headers, .edat headers,
small ISO 9660 images written by this test); anything else gets one sentence. The routes run with a stand-in RPCS3:
the Store package and its .rap are only linked into a staging folder and installed with --installpkg, the .rap is
never opened by the port (open() refuses any .rap for the whole test), the European disc image is extracted without
mounting it, the copy on a removable drive is copied in first, and the old rules (rpcs3_disc.is_disc, launch.py's game
box) give the same answers. No game data, no RPCS3, no network."""
import builtins
import hashlib
import io
import json
import os
import pathlib
import shlex
import struct
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "release"))
import fake_game_files  # noqa: E402
import intake  # noqa: E402
import rpcs3_disc as rd  # noqa: E402
import rpcs3_import as ri  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


if os.name == "nt":
    print("test_intake: skipped on Windows (the stand-in RPCS3 is a POSIX script)")
    sys.exit(0)

# The port never reads a .rap where it can link it: any open() of one for reading fails the test (this test writes its stand-ins) (the stand-in RPCS3 runs in its own process).
RAP_OPENED = []
_real_open = builtins.open


def guarded_open(file, mode="r", *a, **k):
    if isinstance(file, (str, bytes, os.PathLike)) and os.fsdecode(file).lower().endswith(".rap") and "r" in mode:
        RAP_OPENED.append(os.fsdecode(file))
        raise PermissionError("test: the port must never open a .rap")
    return _real_open(file, mode, *a, **k)


builtins.open = guarded_open
io.open = guarded_open


def sha(b):
    return hashlib.sha256(b).hexdigest()


def spec(name, out):
    data = b"plain " + name.encode()
    return (name, out, len(data), sha(data))


# What the stand-in RPCS3 makes, and the tested files swapped for them
ri.EBOOT = spec("EBOOT.BIN", "EBOOT.elf")
ri.PSARC = spec("data_ps3.psarc.edat", "data_ps3.psarc.edat.unedat")
PSARC = b"PSAR stand-in archive"
intake.edition_map.EDITIONS["EU"].update(eboot=ri.EBOOT[2:], psarc=(len(PSARC), sha(PSARC)))
DISC_FILES = {"PARAM.SFO": "sfo", "USRDIR/EBOOT.BIN": "SCE\0 eboot", "USRDIR/data_ps3.psarc.edat": "NPD\0\0\0\0\1\0\0\0\3"}
rd.INSTALLED = {k: (len(v), sha(v.encode())) for k, v in DISC_FILES.items()}
rd.INSTALLED_FILES, rd.INSTALLED_BYTES = len(DISC_FILES), sum(len(v) for v in DISC_FILES.values())
rd.NEED_FREE = 0
rd.GRACE = 1


def sfo(title, **more):
    return fake_game_files.sfo(dict({"APP_VER": "01.00", "CATEGORY": "HG", "TITLE_ID": title}, **more))


def edat(lic, cid=""):
    return b"NPD\0" + struct.pack(">III", 3, lic, 0) + cid.encode().ljust(0x30, b"\0") + b"archive"


def pkg_bytes(cid, body=b"package body"):
    head = bytearray(0x80)
    head[:4] = rd.PKG_MAGIC
    head[0x30:0x30 + len(cid)] = cid.encode()
    return bytes(head) + body


def write(path, data):
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


# ---- a small ISO 9660 writer (the test's own; the reader under test is intake.Iso)
def make_iso(path, files, joliet=False, loop=False):
    """An ISO 9660 image of files ({"A/B.TXT": bytes}): one primary volume descriptor (upper-case names), with joliet a
    Joliet one too (the names as given), a terminator, then the directories and the files, each from a sector of its
    own. loop: the root holds a folder LOOP that is the root itself (a hostile image)."""
    S = 2048
    tree = {}
    for rel, data in files.items():
        d = tree
        parts = rel.split("/")
        for p in parts[:-1]:
            d = d.setdefault(p, {})
        d[parts[-1]] = data
    lba = [18]
    blobs = []

    def place(n):
        at = lba[0]
        lba[0] += max(1, -(-n // S))
        return at

    enc = ["ascii"]

    def rec(name, extent, size, isdir):
        nm = name if isinstance(name, bytes) else (name if isdir else name + ";1").encode(enc[0])
        n = 33 + len(nm) + (1 - len(nm) % 2)
        return (bytes([n, 0]) + struct.pack("<I", extent) + struct.pack(">I", extent) + struct.pack("<I", size)
                + struct.pack(">I", size) + bytes(7) + bytes([2 if isdir else 0, 0, 0]) + struct.pack("<H", 1)
                + struct.pack(">H", 1) + bytes([len(nm)]) + nm + bytes(1 - len(nm) % 2))

    def lay(d, parent):
        # first pass: the extents of the children, then this directory's records
        kids = {}
        for name, v in sorted(d.items()):
            if isinstance(v, dict):
                kids[name] = ("dir", v)
            else:
                kids[name] = ("file", v, place(len(v)))
        here = place(S)
        entries = []
        for name, k in kids.items():
            shown = name if enc[0] != "ascii" else name.upper()
            if k[0] == "dir":
                ext, size = lay(k[1], here)
                entries.append(rec(shown, ext, size, True))
            else:
                blobs.append((k[2], k[1]))
                entries.append(rec(shown, k[2], len(k[1]), False))
        if loop and parent is None:
            entries.append(rec("LOOP", here, S, True))
        body = rec(b"\0", here, S, True) + rec(b"\1", parent or here, S, True) + b"".join(entries)
        assert len(body) <= S
        blobs.append((here, body))
        return here, S

    lba[0] = 19   # sector 16 the primary descriptor, 17 the Joliet one (or a terminator), 18 the terminator
    root, size = lay(tree, None)
    pvd = bytearray(S)
    pvd[0:6] = b"\x01CD001"
    pvd[156:156 + 34] = rec(b"\0", root, size, True)
    term = bytearray(S)
    term[0:6] = b"\xffCD001"
    svd = term
    if joliet:
        enc[0] = "utf-16-be"
        jroot, jsize = lay(tree, None)
        svd = bytearray(S)
        svd[0:6] = b"\x02CD001"
        svd[88:91] = b"%/E"
        svd[156:156 + 34] = rec(b"\0", jroot, jsize, True)
    img = bytearray(lba[0] * S)
    img[16 * S:17 * S] = pvd
    img[17 * S:18 * S] = svd
    img[18 * S:19 * S] = term
    for at, data in blobs:
        img[at * S:at * S + len(data)] = data
    pathlib.Path(path).write_bytes(bytes(img))


# A stand-in RPCS3: --installpkg TARGET (a .pkg, or a folder holding one and its .rap) installs FAKE_FILES under the
# redirected settings in game/<the package's title>, and copies the folder's .rap files into its exdata; --decrypt
# makes <name>.elf / <name>.edat.unedat beside its input. Each run is logged with the licences in its exdata.
FAKE = r'''#!/usr/bin/env python3
import json, os, sys
args = sys.argv[1:]
cfg = os.environ.get("XDG_CONFIG_HOME", "")
ex = os.path.join(cfg, "rpcs3", "dev_hdd0", "home", "00000001", "exdata")
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"args": args, "cfg": cfg, "exdata": sorted(os.listdir(ex)) if os.path.isdir(ex) else []})
            + "\n")
if args[:2] == ["--headless", "--installpkg"]:
    t = args[2]
    pkgs = [t] if os.path.isfile(t) else [os.path.join(t, n) for n in os.listdir(t) if n.lower().endswith(".pkg")]
    head = open(pkgs[0], "rb").read(0x80)
    title = head[0x30:0x54].split(b"\0")[0].decode()[7:16]
    game = os.path.join(cfg, "rpcs3", "dev_hdd0", "game", title)
    for rel, data in json.loads(os.environ["FAKE_FILES"]).items():
        p = os.path.join(game, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(data.encode("latin-1"))
    if os.path.isdir(t):
        os.makedirs(ex, exist_ok=True)
        for n in os.listdir(t):
            if n.endswith(".rap"):
                open(os.path.join(ex, n), "wb").write(open(os.path.join(t, n), "rb").read())
    print("Successfully installed the package")
    sys.exit(0)
for i, a in enumerate(args):
    if a == "--decrypt":
        src = args[i + 1]
        out = src + ".unedat" if src.endswith(".edat") else src[: src.rfind(".")] + ".elf"
        open(out, "wb").write(b"plain " + os.path.basename(src).encode())
'''

with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    os.environ.update(HOME=str(tmp / "home"), XDG_CONFIG_HOME=str(tmp / "home" / ".config"))   # no RPCS3 of "ours"
    fake = write(tmp / "bin" / "rpcs3", FAKE.encode())
    fake.chmod(0o755)
    EXE = [str(fake)]
    flog = tmp / "fake.log"
    os.environ["FAKE_LOG"] = str(flog)

    def runs(since=0):
        return [json.loads(x) for x in flog.read_text().splitlines()[since:]] if flog.exists() else []

    def nruns():
        return len(runs())

    def ok(a, kind, what):
        check(a["result"] == "ok" and a["kind"] == kind, f"{what}: {a}")
        check(a["result"] != "ok" or (a["message"] and "\n" not in a["message"] and a["firstrun"]
                                      and shlex.split(a["firstrun"]) == a["args"]), f"{what}: message and options")

    def problem(a, code, what):
        check(a["result"] == "problem" and a.get("code") == code and a.get("message"), f"{what}: {a}")

    # ---- what cannot be used: one sentence each
    problem(intake.identify(str(tmp / "nothing")), "missing", "a path that is not there")
    check(intake.identify(str(tmp / "nothing"))["kind"] == "missing", "kind missing")
    problem(intake.identify(""), "missing", "nothing given")
    problem(intake.identify(str(write(tmp / "dl" / "kz.zip", b"PK\3\4"))), "archive", "a .zip is named")
    empty = tmp / "empty"
    empty.mkdir()
    write(empty / "readme.txt", b"x")
    a = intake.identify(str(empty))
    problem(a, "not_a_game", "an unrelated folder")
    check("1 item(s)" in a["message"] and a["kind"] == "unknown", f"it says what is there: {a['message']}")
    other = tmp / "other"
    write(other / "PARAM.SFO", sfo("BLUS00001"))
    check("BLUS00001" in intake.identify(str(other))["message"], "another game's folder is named by its title")
    lone = write(tmp / "lone" / "UP9000-NPUA80856_00-GKILLZONE1000001.rap", b"r" * 16)
    problem(intake.identify(str(lone)), "no_pkg", "a .rap alone")
    problem(intake.identify(str(lone.parent)), "no_pkg", "a folder with only a .rap")

    # ---- the game installed in the player's RPCS3
    rp = tmp / "RPCS3"
    (rp / "config").mkdir(parents=True)
    (rp / "config" / "vfs.yml").write_text("/dev_hdd0/: $(EmulatorDir)dev_hdd0/\n/dev_flash/: $(EmulatorDir)dev_flash/\n")
    (rp / "config" / "games.yml").write_text("")
    game = rp / "dev_hdd0" / "game" / "NPUA80856"
    write(game / "PARAM.SFO", sfo("NPUA80856"))
    write(game / "USRDIR" / "EBOOT.BIN", b"SCE\0 encrypted")
    write(game / "USRDIR" / "data_ps3.psarc.edat", edat(3))
    write(rp / "rpcs3", FAKE.encode()).chmod(0o755)
    for p in (game, rp, game / "USRDIR"):
        a = intake.identify(str(p))
        ok(a, "installed", f"installed in RPCS3, from {p.name}")
        check(a.get("edition") == "us" and a.get("title") == "NPUA80856" and a.get("need_rpcs3") == 0
              and a["args"][0] == "--rpcs3" and a["route"] == "rpcs3", f"the player's RPCS3 route: {a}")
    a = intake.identify(str(rp))
    check(a["args"] == ["--rpcs3", str(rp)] and a["need_bytes"] == intake._decrypted_bytes("us"),
          f"RPCS3's folder maps to --rpcs3 with it: {a}")

    # ---- the same, with dev_hdd0 moved out of RPCS3's folder by vfs.yml: a Store copy's licence is in that dev_hdd0
    far, rp2 = tmp / "far" / "hdd0", tmp / "RPCS3-far"
    write(rp2 / "config" / "vfs.yml", f"/dev_hdd0/: {far}/\n".encode())
    write(rp2 / "config" / "games.yml", b"")
    fgame = far / "game" / "NPEA00418"
    write(fgame / "PARAM.SFO", sfo("NPEA00418"))
    write(fgame / "USRDIR" / "EBOOT.BIN", b"SCE\0 encrypted")
    write(fgame / "USRDIR" / "data_ps3.psarc.edat", edat(2, "EP9000-NPEA00418_00-GKILLZONE1000001"))
    write(far / "home" / "00000001" / "exdata" / "EP9000-NPEA00418_00-GKILLZONE1000001.rap", b"L" * 16)
    program = write(rp2 / "rpcs3", FAKE.encode())
    program.chmod(0o755)
    a = intake.identify(str(rp2))
    ok(a, "installed", "a Store copy in a moved dev_hdd0")
    check(a.get("route") == "rpcs3" and a.get("args") == ["--rpcs3", str(rp2)], f"the player's RPCS3 route: {a}")
    program.unlink()   # its program is gone: the official RPCS3, still with the licence of that dev_hdd0
    a = intake.identify(str(rp2))
    ok(a, "installed", "the same without RPCS3's program")
    check(a.get("route") == "official" and a.get("args") == ["--copy", str(rp2)] and a.get("path") == str(rp2),
          f"the build is given RPCS3's folder, which leads to the licence: {a}")
    n = nruns()
    intake.prepare(str(tmp / "w-far"), a, exe=EXE)
    check(runs(n) and all(x["exdata"] == ["EP9000-NPEA00418_00-GKILLZONE1000001.rap"] for x in runs(n)),
          f"RPCS3 decrypts with the licence there: {runs(n)}")

    # ---- an installed folder no RPCS3 has (copied from a PS3): the official RPCS3
    ps3 = tmp / "from-ps3" / "NPUA80856"
    write(ps3 / "PARAM.SFO", sfo("NPUA80856"))
    write(ps3 / "USRDIR" / "EBOOT.BIN", b"SCE\0 encrypted")
    write(ps3 / "USRDIR" / "data_ps3.psarc.edat", edat(3))
    a = intake.identify(str(ps3))
    ok(a, "installed", "an installed folder outside RPCS3")
    check(a["route"] == "official" and a["need_rpcs3"] == 1 and a["args"] == ["--copy", str(ps3)]
          and a["need_bytes"] >= intake._decrypted_bytes("us") + rd.PIN["linux"][1], f"official route: {a}")
    work = tmp / "w-ps3"
    res = intake.prepare(str(work), a, exe=EXE)
    check(res["status"] == "ok" and res["eboot"] == str(work / "prep" / "EBOOT.elf") and res.get("pending") == "key"
          and (work / "prep" / "EBOOT.elf").read_bytes() == b"plain EBOOT.BIN"
          and json.loads((work / "prep" / ri.EXE_RECORD).read_text()) == EXE,
          f"EBOOT decrypted, the archive left to the data step with this RPCS3 recorded: {res}")
    store_game = tmp / "store-folder" / "NPUA80856"
    cid = "UP9000-NPUA80856_00-GKILLZONE1000001"
    write(store_game / "PARAM.SFO", sfo("NPUA80856"))
    write(store_game / "USRDIR" / "EBOOT.BIN", b"SCE\0 encrypted")
    write(store_game / "USRDIR" / "data_ps3.psarc.edat", edat(2, cid))
    a = intake.identify(str(store_game))
    problem(a, "no_rap", "an installed Store copy without its licence")
    check(a.get("need_rap") == 1 and cid in a["message"], f"need_rap, the licence's name: {a}")
    rap = write(store_game.parent / (cid + ".rap"), b"L" * 16)
    a = intake.identify(str(store_game))
    ok(a, "installed", "an installed Store copy with its licence beside it")
    check(a["args"] == ["--copy", str(store_game), "--rap", str(rap)], f"maps to --copy --rap: {a['args']}")
    n = nruns()
    work = tmp / "w-storefolder"
    res = intake.prepare(str(work), a, exe=EXE)
    check(res["status"] == "ok" and (work / "prep" / "data_ps3.psarc").read_bytes() == b"plain data_ps3.psarc.edat"
          and not res.get("pending"), f"the Store copy's archive decrypted at once: {res}")
    check(all(cid + ".rap" in r["exdata"] for r in runs(n)), f"RPCS3 had the licence in its exdata: {runs(n)}")
    check(not (work / "prep" / "stage").exists() and not list(work.rglob("*.rap")), "no licence is left in work")

    # ---- the Trilogy disc copied to the PC, and its package
    disc = tmp / "trilogy"
    write(disc / "PS3_GAME" / "PARAM.SFO", sfo("BCUS98116"))
    pkg = write(disc / "PS3_EXTRA" / "D0F4" / "DATA000.PKG", pkg_bytes(cid))
    rd.DISC_PKG = (len(pkg.read_bytes()), sha(pkg.read_bytes()))
    for p in (disc, disc / "PS3_EXTRA", disc / "PS3_GAME"):
        a = intake.identify(str(p))
        ok(a, "disc-us", f"the Trilogy disc from {p.name}")
        check(a.get("edition") == "trilogy-us" and a["args"][0] == "--disc" and a["need_rpcs3"] == 1,
              f"disc route: {a}")
    a = intake.identify(str(pkg))
    ok(a, "pkg", "the disc's package itself")
    check(a.get("content_id") == cid and a["args"] == ["--disc", str(pkg)] and a.get("edition") == "trilogy-us",
          f"the package: {a}")

    # ---- a big folder with a stray package (no .rap): the search for the disc's package is bounded (it walked the
    # whole folder, 5 levels deep, longer than the setup's 60 s wait)
    broad = tmp / "downloads"
    write(broad / "other.pkg", pkg_bytes("UP0000-OTHER0000_00-OTHERGAME0000001"))
    for i in range(30):
        (broad / f"a{i:02}" / "x" / "y").mkdir(parents=True)
    write(broad / "zz" / "PS3_EXTRA" / "D0F4" / "DATA000.PKG", pkg_bytes(cid))
    real_dirs = intake.WALK_DIRS
    a = intake.identify(str(broad))
    intake.WALK_DIRS = 20
    try:
        t0 = time.monotonic()
        b = intake.identify(str(broad))
        took = time.monotonic() - t0
    finally:
        intake.WALK_DIRS = real_dirs
    check(a["result"] == "ok" and a["kind"] == "disc-us" and b["result"] == "problem" and took < 2,
          f"the walk under a folder stops after WALK_DIRS folders: {a.get('kind')} {b.get('code')} {took:.1f} s")
    check(intake.WALK_DEPTH <= 4 and intake.WALK_SECS <= 5, "and goes at most 4 levels deep, for a few seconds")

    # ---- the European disc copied to the PC
    eud = tmp / "eu-disc"
    write(eud / "PS3_DISC.SFB", b".SFB")
    write(eud / "PS3_GAME" / "PARAM.SFO", sfo("BCES01743", VERSION="01.00"))
    write(eud / "PS3_GAME" / "USRDIR" / "EBOOT.BIN", b"SCE\0 disc eboot")
    write(eud / "PS3_GAME" / "USRDIR" / "data_ps3.psarc", PSARC)
    a = intake.identify(str(eud))
    ok(a, "disc-eu", "the European disc")
    check(a.get("edition") == "eu" and a.get("title") == "BCES01743" and a["args"] == ["--disc", str(eud)]
          and a["copy_first"] == 0, f"EU disc: {a}")
    raw = tmp / "eu-raw"
    write(raw / "PS3_GAME" / "PARAM.SFO", sfo("BCES01743"))
    write(raw / "PS3_GAME" / "USRDIR" / "EBOOT.BIN", b"\x93 encrypted")
    write(raw / "PS3_GAME" / "USRDIR" / "data_ps3.psarc", PSARC)
    problem(intake.identify(str(raw)), "eu_disc_raw", "a raw EU disc copy")
    newer = tmp / "eu-newer"
    write(newer / "PS3_GAME" / "PARAM.SFO", sfo("BCES01743", VERSION="01.01"))
    write(newer / "PS3_GAME" / "USRDIR" / "EBOOT.BIN", b"SCE\0 x")
    write(newer / "PS3_GAME" / "USRDIR" / "data_ps3.psarc", PSARC)
    a = intake.identify(str(newer))
    problem(a, "other_edition", "another version")
    check("01.01" in a["message"] and "cannot use this version yet" in a["message"] and
          "github.com/gustavomorinaga/project-vekta/issues" in a["message"] and "may not work" not in a["message"]
          and "docs/" not in a["message"], f"names the version, says it is refused, where to report it: {a}")

    # ---- on a removable drive or a mounted image: copied in first
    real_removable = intake.on_removable
    intake.on_removable = lambda p: True
    a = intake.identify(str(eud))
    check(a["result"] == "ok" and a["copy_first"] == 1 and a["args"] == ["--copy", str(eud)]
          and a["need_bytes"] >= len(PSARC), f"copy_first: {a}")
    work = tmp / "w-eu-copy"
    res = intake.prepare(str(work), a, exe=EXE)
    copied = work / "prep" / "copy" / "BCES01743" / "PS3_GAME"
    check(res["status"] == "ok" and res["psarc"] == str(copied / "USRDIR" / "data_ps3.psarc")
          and (copied / "USRDIR" / "data_ps3.psarc").read_bytes() == PSARC
          and res["eboot"] == str(work / "prep" / "EBOOT.elf"), f"the copy is read, not the drive: {res}")
    a = intake.identify(str(eud), work=str(tmp / "w-same-drive"))
    check(a["result"] == "ok" and a["copy_first"] == 0 and a["args"] == ["--disc", str(eud)],
          f"a removable drive that holds work/ too (the port and the game on one SD card): no copy: {a}")
    real_device = intake._device
    intake._device = lambda p: 2 if "w-other" in str(p) else 1
    a = intake.identify(str(eud), work=str(tmp / "w-other"))
    intake._device = real_device
    check(a["copy_first"] == 1, f"work/ on another drive: the copy is made: {a}")
    intake.on_removable = real_removable
    mounts = write(tmp / "mounts", b"/dev/sda1 / ext4 rw 0 0\n/dev/loop3 /media/pc/KZ\\040HD iso9660 ro 0 0\n")
    check(intake._linux_mount("/media/pc/KZ HD/PS3_GAME", str(mounts)) == ("/dev/loop3", "/media/pc/KZ HD", "iso9660")
          and intake._linux_mount("/srv/x", str(mounts))[1] == "/", "the mount of a path, longest first")

    # ---- PlayStation Store packages and their .rap
    sp = tmp / "store-pkg"
    spkg = write(sp / "KillzoneHD.pkg", pkg_bytes(cid, b"store body"))
    a = intake.identify(str(spkg))
    ok(a, "pkg", "a US package with no licence is taken for the disc's")
    srap = write(sp / (cid.lower() + ".rap"), b"L" * 16)   # the name in another case: matched by name only
    for p in (spkg, sp):
        a = intake.identify(str(p))
        ok(a, "pkg-store", f"a Store package with its licence beside it, from {p.name}")
        check(a["args"] == ["--copy", str(spkg), "--rap", str(srap)] and a.get("need_rap") == 0
              and a.get("title") == "NPUA80856" and a.get("edition") == "us", f"store: {a}")
    eucid = "EP9000-NPEA00418_00-GKILLZONE1000001"
    epkg = write(tmp / "eu-store" / "kz.pkg", pkg_bytes(eucid))
    a = intake.identify(str(epkg))
    problem(a, "no_rap", "the EU Store package without its licence")
    check(a.get("need_rap") == 1 and a.get("kind") == "pkg-store" and a.get("edition") == "eu", f"need_rap: {a}")
    erap = write(tmp / "elsewhere" / "my-licence.rap", b"E" * 16)
    a = intake.identify(str(epkg), rap=str(erap))
    ok(a, "pkg-store", "the EU Store package with its licence given")
    problem(intake.identify(str(epkg), rap=str(tmp / "gone.rap")), "no_rap", "a licence given that is not there")
    problem(intake.identify(str(write(tmp / "x.pkg", pkg_bytes("UP0001-BLUS00001_00-OTHERGAME0000001")))),
            "not_a_game", "another game's package")
    STORE_FILES = {"PARAM.SFO": sfo("NPEA00418").decode("latin-1"), "USRDIR/EBOOT.BIN": "SCE\0 store",
                   "USRDIR/data_ps3.psarc.edat": edat(2, eucid).decode("latin-1")}
    os.environ["FAKE_FILES"] = json.dumps(STORE_FILES)
    eu_ed = intake.edition_map.EDITIONS["EU"]
    saved = dict(eu_ed)
    eu_ed.update(psarc=ri.PSARC[2:])   # the stand-in decrypts the .edat to "plain data_ps3.psarc.edat"
    n = nruns()
    work = tmp / "w-store"
    before = epkg.read_bytes()
    res = intake.prepare(str(work), a, exe=EXE)
    eu_ed.update(saved)
    rs = runs(n)
    inst = [r for r in rs if "--installpkg" in r["args"]]
    check(res["status"] == "ok" and res["game"] == str(work / "prep" / "store" / "NPEA00418")
          and (work / "prep" / "EBOOT.elf").read_bytes() == b"plain EBOOT.BIN"
          and (work / "prep" / "data_ps3.psarc").read_bytes() == b"plain data_ps3.psarc.edat", f"store route: {res}")
    check(len(inst) == 1 and inst[0]["args"] == ["--headless", "--installpkg", str(work / "prep" / "store-in")]
          and inst[0]["cfg"].startswith(str(work / "prep")), f"--installpkg on the staging folder: {inst}")
    dec = [r for r in rs if "--decrypt" in r["args"]]
    check(dec and all(eucid + ".rap" in r["exdata"] for r in dec), f"the licence where RPCS3 looks for it: {dec}")
    check(not (work / "prep" / "store-in").exists() and not (work / "prep" / "store-rpcs3").exists()
          and not list(work.rglob("*.rap")), "the staging folder and every copy of the licence are removed")
    check(epkg.read_bytes() == before and _real_open(erap, "rb").read() == b"E" * 16, "the package and licence are only read")
    n = nruns()
    eu_ed.update(psarc=ri.PSARC[2:])
    check(intake.prepare(str(work), a, exe=EXE)["status"] == "ok" and not [r for r in runs(n) if "--installpkg" in r["args"]],
          "a second run keeps the install")
    eu_ed.update(saved)

    # ---- disc images, read here
    def iso_files(sfo_bytes, eboot=b"SCE\0 eboot", extra=None):
        f = {"PS3_DISC.SFB": b".SFB", "PS3_GAME/PARAM.SFO": sfo_bytes, "PS3_GAME/USRDIR/EBOOT.BIN": eboot,
             "PS3_GAME/USRDIR/DATA_PS3.PSARC": PSARC, "PS3_GAME/TROPDIR/NPWR03819_00/TROPHY.TRP": b"t" * 5000}
        f.update(extra or {})
        return f
    eiso = tmp / "images" / "Killzone HD (Europe).iso"
    eiso.parent.mkdir()
    make_iso(eiso, iso_files(sfo("BCES01743")))
    with intake.Iso(str(eiso)) as iso:
        e = iso.lookup("ps3_game/usrdir/data_ps3.psarc")
        check(e and e["size"] == len(PSARC) and iso.head(e, 4) == b"PSAR", "the reader finds a file in any case")
        got = sorted(r for r, _e in iso.walk(iso.lookup("PS3_GAME")))
        check(got == ["PARAM.SFO", "TROPDIR/NPWR03819_00/TROPHY.TRP", "USRDIR/DATA_PS3.PSARC", "USRDIR/EBOOT.BIN"],
              f"the reader walks the image's folders: {got}")
    a = intake.identify(str(eiso))
    ok(a, "iso", "a decrypted EU disc image")
    check(a.get("edition") == "eu" and a.get("title") == "BCES01743" and a["args"] == ["--copy", str(eiso)]
          and a["need_bytes"] >= len(PSARC) + 5000, f"EU image: {a}")
    work = tmp / "w-iso"
    res = intake.prepare(str(work), a, exe=EXE)
    out = work / "prep" / "iso" / "BCES01743"
    check(res["status"] == "ok" and (out / "PS3_GAME" / "USRDIR" / "data_ps3.psarc").read_bytes() == PSARC
          and (out / "PS3_GAME" / "TROPDIR" / "NPWR03819_00" / "TROPHY.TRP").read_bytes() == b"t" * 5000
          and res["eboot"] == str(work / "prep" / "EBOOT.elf"), f"extracted and prepared, no mount: {res}")
    # the Joliet tree's names, as the disc has them (lower case too), and a hostile image's limits
    jiso = tmp / "images" / "joliet.iso"
    make_iso(jiso, {"PS3_GAME/USRDIR/data_ps3.psarc": PSARC, "PS3_GAME/USRDIR/movies/Intro.bik": b"m"}, joliet=True)
    with intake.Iso(str(jiso)) as iso:
        got = sorted(r for r, _e in iso.walk(iso.lookup("PS3_GAME")))
        check(iso.joliet and got == ["USRDIR/data_ps3.psarc", "USRDIR/movies/Intro.bik"],
              f"the Joliet tree is read: names in the disc's own case: {got}")
    liso = tmp / "images" / "loop.iso"
    make_iso(liso, {"A/B.TXT": b"b"}, loop=True)
    with intake.Iso(str(liso)) as iso:
        try:
            list(iso.walk(iso.root))
            check(False, "a folder that leads back to itself is refused")
        except intake.IsoError as err:
            check("itself" in str(err), f"a folder that leads back to itself is refused: {err}")
        big = dict(iso.root, extents=[(iso.root["extents"][0][0], 64 << 20)], size=64 << 20)
        try:
            iso.listdir(big)
            check(False, "a directory larger than MAX_DIR_BYTES is refused")
        except intake.IsoError:
            pass
        check(iso.lookup("/".join(["A"] * 40)) is None, "a path deeper than MAX_DEPTH is not looked up")
    check(intake.identify(str(liso))["result"] == "problem", "identify answers a hostile image with a problem")
    jbad = tmp / "images" / "dots.iso"
    make_iso(jbad, {"PS3_GAME/x.txt": b"x"}, joliet=True)
    raw = bytearray(jbad.read_bytes())
    at = raw.rfind("x.txt;1".encode("utf-16-be"))
    raw[at:at + 14] = "..;1\0\0\0".encode("utf-16-be")
    jbad.write_bytes(bytes(raw))
    with intake.Iso(str(jbad)) as iso:
        check(list(iso.walk(iso.lookup("PS3_GAME"))) == [], "a name with dots or a separator is left out")
    enc = tmp / "images" / "encrypted.iso"
    make_iso(enc, iso_files(b"\x8a\x11 scrambled sfo", eboot=b"\x01\x02 scrambled"))
    a = intake.identify(str(enc))
    problem(a, "iso_encrypted", "an encrypted image")
    check(a["kind"] == "iso-encrypted", "kind iso-encrypted")
    tiso = tmp / "images" / "trilogy.iso"
    make_iso(tiso, iso_files(sfo("BCUS98116"), extra={"PS3_EXTRA/D0F4/DATA000.PKG": pkg.read_bytes()}))
    a = intake.identify(str(tiso))
    ok(a, "iso", "a Trilogy disc image")
    check(a.get("edition") == "trilogy-us" and a.get("content_id") == cid, f"trilogy image: {a}")
    os.environ["FAKE_FILES"] = json.dumps(DISC_FILES)
    work = tmp / "w-tiso"
    res = intake.prepare(str(work), a, exe=EXE)
    check(res["status"] == "ok" and res["game"] == str(work / "prep" / "disc" / "NPUA80856")
          and res.get("pending") == "key" and not (work / "prep" / "iso" / "NPUA80856" / "PS3_EXTRA" / "D0F4" /
                                                   "DATA000.PKG").exists(),
          f"the package extracted, installed by the disc route, then removed: {res}")
    write(tmp / "images" / "notiso.iso", b"just bytes" * 10)
    problem(intake.identify(str(tmp / "images" / "notiso.iso")), "not_iso", "an .iso that is not ISO 9660")
    other_iso = tmp / "other.iso"
    make_iso(other_iso, iso_files(sfo("BLUS00001")))
    problem(intake.identify(str(other_iso)), "not_a_game", "another game's image")

    # ---- a disc listed in RPCS3's games.yml
    rp2 = tmp / "RPCS3-2"
    (rp2 / "config").mkdir(parents=True)
    (rp2 / "config" / "games.yml").write_text(f"BCES01743: {eud}/\n")
    a = intake.identify(str(rp2))
    ok(a, "rpcs3-listed", "the EU disc in RPCS3's game list")
    check(a["args"] == ["--disc", str(eud)] and a.get("edition") == "eu", f"listed: {a}")

    # ---- decrypted files ("Advanced")
    dec_dir = tmp / "decrypted"
    write(dec_dir / "PARAM.SFO", sfo("NPUA80856"))
    write(dec_dir / "EBOOT.elf", b"\x7fELF stand-in")
    write(dec_dir / "data_ps3.psarc", PSARC)
    for p in (dec_dir, dec_dir / "EBOOT.elf"):
        a = intake.identify(str(p))
        ok(a, "decrypted", f"decrypted files from {p.name}")
        check(a["args"] == ["--game", str(dec_dir), "--eboot", str(dec_dir / "EBOOT.elf"), "--psarc",
                            str(dec_dir / "data_ps3.psarc")] and a["need_rpcs3"] == 0, f"decrypted: {a}")
    res = intake.prepare(str(tmp / "w-dec"), intake.identify(str(dec_dir)))
    check(res["status"] == "ok" and res["eboot"] == str(dec_dir / "EBOOT.elf"), f"used as they are: {res}")

    # ---- a folder that holds the copy
    box = tmp / "box"
    write(box / "one" / "Killzone HD" / "PARAM.SFO", sfo("NPEA00418"))
    write(box / "one" / "Killzone HD" / "USRDIR" / "EBOOT.BIN", b"SCE\0")
    write(box / "one" / "Killzone HD" / "USRDIR" / "data_ps3.psarc.edat", edat(3))
    a = intake.identify(str(box / "one"))
    check(a["result"] == "ok" and a["path"] == str(box / "one" / "Killzone HD") and a.get("edition") == "eu",
          f"the one game folder inside: {a}")
    write(box / "one" / "Second" / "PARAM.SFO", sfo("NPUA80856"))
    problem(intake.identify(str(box / "one")), "games_inside", "two game folders inside")
    a = intake.identify(str(eiso.parent / ".."), work=None)
    check(a["result"] in ("ok", "problem"), "never raises")

    # ---- find: RPCS3's places and the top of each drive, nothing else
    found = intake.find(str(rp), drives=[str(eud), str(tmp / "no-drive"), str(empty)])
    kinds = [f["kind"] for f in found]
    check("installed" in kinds and "disc-eu" in kinds and len(found) == 2, f"find: {kinds}")
    check(found[0]["result"] == "ok", "usable copies first")
    so = sys.stdout
    sys.stdout = buf = io.StringIO()
    try:
        rc = intake.main(["identify", str(spkg)])
        rc2 = intake.main(["identify", str(tmp / "nothing")])
    finally:
        sys.stdout = so
    lines = buf.getvalue().splitlines()
    first = lines[:lines.index("result=ok") + 1]
    keys = [ln.split("=", 1)[0] for ln in first]
    check(rc == 0 and rc2 == 1 and first[-1] == "result=ok" and "kind=pkg-store" in first
          and f"content_id={cid}" in first and all(k in intake.KEYS + ("result",) for k in keys)
          and "need_rap=0" in first, f"the command line's key=value lines: {first}")
    check(lines[-1] == "result=problem" and "code=missing" in lines, f"a problem's lines: {lines}")

    # ---- the old rules answer the same
    check(all(rd.is_disc(str(p)) for p in (disc, disc / "PS3_EXTRA", disc / "PS3_EXTRA" / "D0F4", pkg, eud)),
          "rpcs3_disc.is_disc: the discs and the disc's package")
    check(not any(rd.is_disc(str(p)) for p in (spkg, sp, eiso, ps3, dec_dir, tmp / "nothing")),
          "not a Store package with its licence, an image, an installed folder or decrypted files")
    import launch
    A = type("A", (), {"disc": None, "rpcs3": None, "eboot": None, "psarc": None, "jobs": None, "dlss": None})
    a = A()
    a.game = str(spkg)
    check(launch.firstrun_args(str(tmp), a, environ={}) == ["--copy", str(spkg)],
          "the launcher's game box sends a Store package to --copy (intake finds the .rap beside it)")
    a.game = str(eiso)
    check(launch.firstrun_args(str(tmp), a, environ={}) == ["--copy", str(eiso)], "and an image")
    a.game = str(disc)
    check(launch.firstrun_args(str(tmp), a, environ={}) == ["--copy", str(disc)],
          "and the disc: every copy goes --copy, intake.prepare picks the disc route")
    a = launch.parser().parse_args(["--copy", str(epkg), "--rap", str(erap)])
    check(launch.firstrun_args(str(tmp), a, environ={}) == ["--copy", str(epkg), "--rap", str(erap)],
          "the launcher's own --copy and --rap are passed on")
    import firstrun
    check(firstrun.rpcs3_hint({"game": str(game)}) == str(rp), "firstrun.rpcs3_hint through intake")
    c = type("C", (), {"work": str(tmp / "w-fr"), "paths": {}})()
    said = []
    check(firstrun.use_copy(c, str(dec_dir), say=said.append) == [] and c.paths["eboot"] == str(dec_dir / "EBOOT.elf")
          and "EBOOT.elf" in (tmp / "w-fr" / "paths.env").read_text(), f"firstrun --copy saves the paths: {c.paths}")
    check(firstrun.use_copy(c, str(empty)) and firstrun.main(["--rap", str(erap)]) == 2,
          "--copy names a problem; --rap without --copy is refused")

check(not RAP_OPENED, f"the port never opened a .rap: {RAP_OPENED}")
builtins.open = _real_open
io.open = _real_open

# Across drives (no hard link) the .rap is copied byte for byte: opened then, never read for its contents; the texts
# say so (they said "never opened")
with tempfile.TemporaryDirectory() as tmp:
    src, dst = pathlib.Path(tmp) / "a.rap", pathlib.Path(tmp) / "stage" / "b.rap"
    src.write_bytes(bytes(range(16)))
    real_link = os.link

    def no_link(a, b):
        raise OSError(18, "Invalid cross-device link")
    os.link = no_link
    try:
        intake._place(str(src), str(dst))
    finally:
        os.link = real_link
    check(dst.read_bytes() == src.read_bytes() and os.stat(dst).st_ino != os.stat(src).st_ino,
          "no hard link possible: the .rap is copied")
    check("never opens" not in intake.RAP_NOTE and "copies" in intake.RAP_NOTE and
          "never opened" not in intake.__doc__ + (intake._place.__doc__ or ""),
          f"the texts say the .rap is linked or copied, not that it is never opened: {intake.RAP_NOTE}")
if fails:
    print(f"test_intake: {fails} failure(s)")
    sys.exit(1)
print("test_intake: ok")

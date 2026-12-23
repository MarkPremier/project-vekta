#!/usr/bin/env python3
"""Host test for tools/kzbuild.py, the build steps tools/ps3recomp-patched.sh, tools/lift.sh, tools/setup-vfs.sh and
tools/build.sh run (and the installer runs on Windows): the paths come from the environment, else work/paths.env,
else the defaults, as in tools/env.sh; patch applies the series to a copy, rewrites only the files that changed and
writes .patchset, and refuses a patch left out of the series; lift calls ps3recomp's lifters (stand-ins here) with
the arguments and native-function lists of the shell script it replaced, writes seeds.json and removes the work/fw
of earlier versions (the firmware libsre's lift); vfs copies PARAM.SFO and TROPDIR, links the EBOOT and the archive, takes the movies out of a small
PSARC and keeps the saves; build configures and runs Ninja (stand-ins on PATH). No game data, no compiler."""
import io
import json
import os
import pathlib
import shutil
import struct
import subprocess
import sys
import tempfile
import zlib

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import kzbuild  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


def make_psarc(path, files):
    """A PSARC in the layout tools/psarc_ls.py reads: entry 0 is the name list, one zlib block per file."""
    names = list(files)
    blobs = [zlib.compress("\n".join(names).encode())] + [zlib.compress(files[n]) for n in names]
    sizes = [len("\n".join(names).encode())] + [len(files[n]) for n in names]
    n, esz = len(blobs), 30
    toclen = 32 + esz * n + 2 * n
    off, entries = toclen, b""
    for i, (b, ln) in enumerate(zip(blobs, sizes)):
        entries += b"\0" * 16 + struct.pack(">I", i) + ln.to_bytes(5, "big") + off.to_bytes(5, "big")
        off += len(b)
    with open(path, "wb") as f:
        f.write(struct.pack(">4sI4sIIIII", b"PSAR", 0x10004, b"zlib", toclen, esz, n, 65536, 2))
        f.write(entries + struct.pack(f">{n}H", *(len(b) for b in blobs)) + b"".join(blobs))


STUB = r"""import json, os, sys
name = os.path.basename(sys.argv[0])
with open(os.path.join(os.environ["KZ_WORK"], "argv.log"), "a") as f:
    f.write(json.dumps([name, sys.argv[1:], os.environ.get("PPU_LIFT_NATIVE"), os.environ.get("SPU_LIFT_NATIVE")])
            + "\n")
for i in range(3):
    print(name + " line " + str(i))
if name == "spu_lifter.py":
    print("12 function(s) lifted")
"""

base = {k: v for k, v in os.environ.items() if not k.startswith(("KZ_", "PS3"))}

with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)

    # paths: the defaults, work/paths.env, the environment first
    root = tmp / "tree"
    (root / "work").mkdir(parents=True)
    e = kzbuild.resolve(base, root=str(root))
    check(e["KZ_EBOOT"] == str(root / "Game" / "EBOOT.elf") and e["KZ_VFS"] == str(root / "work" / "vfs"),
          f"the defaults are under Game/ and work/: {e['KZ_EBOOT']} {e['KZ_VFS']}")
    check(e["KZ_PY"] == sys.executable, "without work/venv the lifters run with this Python")
    odd = str(tmp / 'my "files" $x')
    (root / "work" / "paths.env").write_text('# a comment\n: "${KZ_EBOOT:=' + odd.replace('"', '\\"').replace("$", "\\$")
                                             + '}"\n')
    check(kzbuild.resolve(base, root=str(root))["KZ_EBOOT"] == odd, "work/paths.env is read, odd characters and all")
    check(kzbuild.resolve(dict(base, KZ_EBOOT="/mine"), root=str(root))["KZ_EBOOT"] == "/mine",
          "a variable set in the environment wins over paths.env")
    check("PS3_DEV_FLASH" not in kzbuild.resolve(base, root=str(root)), "no dev_flash path: no firmware is read")

    # patch
    sub = root / "third_party" / "ps3recomp"
    (sub / "tools").mkdir(parents=True)
    (sub / "CMakeLists.txt").write_text("project(x)\n")
    (sub / "tools" / "a.py").write_text("one\ntwo\n")
    (sub / "tools" / "keep.py").write_text("same\n")
    (sub / ".git").write_text("gitdir: elsewhere\n")
    (root / "third_party" / "ps3recomp.pin").write_text("4e8f3ca8abcdef\n")
    pd = root / "port" / "patches"
    pd.mkdir(parents=True)
    (pd / "1001-a.patch").write_text("--- a/tools/a.py\n+++ b/tools/a.py\n@@ -1,2 +1,2 @@\n one\n-two\n+three\n")
    (pd / "series").write_text("# order\n1001-a.patch\n")
    env = dict(base, KZ_ROOT=str(root))
    pt = root / "work" / "ps3recomp-patched"
    e = kzbuild.resolve(env, root=str(root))
    try:
        kzbuild.cmd_patch(e, None)
    except kzbuild.Fail as err:
        check(False, f"patch applies: {err}")
    check((pt / "tools" / "a.py").read_text() == "one\nthree\n" and not (pt / ".git").exists()
          and not (root / "work" / "ps3recomp-patched.new").exists(), "the series is applied to a copy, without .git")
    import hashlib
    want = hashlib.sha256((pd / "series").read_bytes() + (pd / "1001-a.patch").read_bytes()).hexdigest()[:16]
    check((pt / ".patchset").read_text() == want + "-4e8f3ca\n", f"the .patchset: {(pt / '.patchset').read_text()!r}")
    os.utime(pt / "tools" / "keep.py", (1, 1))
    kzbuild.cmd_patch(e, None)
    check(os.path.getmtime(pt / "tools" / "keep.py") == 1, "an unchanged file is not rewritten")
    (pd / "1002-b.patch").write_text("")
    try:
        kzbuild.cmd_patch(e, None)
        check(False, "a patch not in the series is refused")
    except kzbuild.Fail as err:
        check("not in port/patches/series" in str(err), str(err))
    (pd / "1002-b.patch").unlink()

    # core.autocrlf=true (Git for Windows' default) in the config git apply reads: a patch that turns CRLF lines into
    # LF ones (3022, in ps3recomp's mixed cellSaveData.c) applies byte for byte; git apply turned every line CRLF, or
    # refused 3022
    crlf = tmp / "crlf"
    shutil.copytree(root / "third_party", crlf / "third_party")
    (crlf / "work").mkdir(parents=True)
    (crlf / "port" / "patches").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(crlf)], check=True)
    (crlf / "third_party" / "ps3recomp" / "tools" / "m.c").write_bytes(b"lf\nwin\r\nwin2\r\nlf2\n")
    (crlf / "port" / "patches" / "3001-m.patch").write_bytes(
        b"--- a/tools/m.c\n+++ b/tools/m.c\n@@ -1,4 +1,4 @@\n lf\n-win\r\n-win2\r\n+win\n+new\n lf2\n")
    (crlf / "port" / "patches" / "series").write_text("3001-m.patch\n")
    gcfg = tmp / "gitconfig-autocrlf"
    gcfg.write_text("[core]\n\tautocrlf = true\n")
    ec = kzbuild.resolve(dict(base, KZ_ROOT=str(crlf), GIT_CONFIG_GLOBAL=str(gcfg)), root=str(crlf))
    subprocess.run(["git", "-C", str(crlf), "config", "core.autocrlf", "true"], check=True)
    try:
        kzbuild.cmd_patch(ec, None)
        got = (crlf / "work" / "ps3recomp-patched" / "tools" / "m.c").read_bytes()
        check(got == b"lf\nwin\nnew\nlf2\n", f"the file's line endings are the patch's, byte for byte: {got!r}")
    except kzbuild.Fail as err:
        check(False, f"a CRLF-context patch applies with core.autocrlf=true: {err}")

    # lift, with stand-ins for ps3recomp's lifters
    for t in ("ppu_loader", "find_functions", "ppu_lifter", "ppu_regcache", "extract_spu_images", "lift_jobmods",
              "build_spu_workloads", "spu_lifter"):
        (pt / "tools" / f"{t}.py").write_text(STUB)
    (root / "tools").mkdir()
    (root / "tools" / "extract_spu_modules.py").write_text(STUB)
    (root / "re").mkdir()
    (root / "re" / "function_seeds.txt").write_text("# seeds\n0x10\n\n  0x20  \n")
    for d, f, text in [("native_ppu", "b.cpp", "void func_00AB(ppu_context* ctx)\n{\n}\nvoid func_00CD(int)\n"),
                       ("native_ppu", "a.cpp", "void func_0012(ppu_context* ctx)\n"),
                       ("native", "x.c", "void ab05_spu_func_01F0(spu_context* ctx)\nstatic void y(void)\n")]:
        (root / "port" / "kz1hd" / d).mkdir(parents=True, exist_ok=True)
        (root / "port" / "kz1hd" / d / f).write_text(text)
    files = tmp / "files"
    files.mkdir(parents=True)
    (files / "EBOOT.elf").write_text("EBOOT.elf")
    env = dict(base, KZ_EBOOT=str(files / "EBOOT.elf"), KZ_JOBS="5")
    e = kzbuild.resolve(env, root=str(root))
    try:
        kzbuild.cmd_lift(e, None)
    except kzbuild.Fail as err:
        check(False, f"lift runs: {err}")
    calls = [json.loads(line) for line in (root / "work" / "argv.log").read_text().splitlines()]
    check([c[0] for c in calls] == ["ppu_loader.py", "find_functions.py", "ppu_lifter.py", "ppu_regcache.py",
                                    "extract_spu_images.py", "extract_spu_modules.py", "lift_jobmods.py",
                                    "build_spu_workloads.py"],
          f"the lifters run in lift.sh's order (no MP3 decoder lift any more): {[c[0] for c in calls]}")
    ppu = calls[2]
    check(ppu[2] == "func_0012,func_00AB" and ppu[3] is None, f"PPU_LIFT_NATIVE in file order, then line: {ppu[2:]}")
    check(ppu[1][ppu[1].index("-j") + 1] == "5" and "--setjmp" in ppu[1], f"the PPU lift's arguments: {ppu[1]}")
    check("--lean-drain" in ppu[1], f"the PPU lift leaves out drains that never fire (patch 3049): {ppu[1]}")
    check(calls[5][3] == "ab05_spu_func_01F0" and calls[5][2] == "func_0012,func_00AB", "SPU_LIFT_NATIVE from SPU on")
    check(json.loads((root / "work" / "lift" / "analysis" / "seeds.json").read_text()) == ["0x10", "0x20"],
          "seeds.json: the seed lines without comments or blanks")
    eid = (root / "work" / "lift" / "gen" / "eboot_id.h").read_text()
    data = pathlib.Path(e["KZ_EBOOT"]).read_bytes()
    check(f'#define KZ_EBOOT_SHA256 "{hashlib.sha256(data).hexdigest()}"' in eid and
          f"#define KZ_EBOOT_SIZE {len(data)}LL" in eid,
          f"the lift writes gen/eboot_id.h with the size and SHA-256 of the EBOOT it lifted (eboot_check.h): {eid}")
    (root / "work" / "argv.log").unlink()
    kzbuild.cmd_lift(kzbuild.resolve(dict(env, KZ_LEAN_DRAIN="0"), root=str(root)), None)
    ppu = [json.loads(line) for line in (root / "work" / "argv.log").read_text().splitlines()][2]
    check("--lean-drain" not in ppu[1], f"KZ_LEAN_DRAIN=0 lifts with every drain: {ppu[1]}")
    (root / "work" / "argv.log").unlink()
    for d in ("flashmp3", "flashmp3_src"):   # an earlier version's lift of the firmware's MP3 decoder
        (root / "work" / "lift" / "spu" / d).mkdir(parents=True, exist_ok=True)
    # chunks an earlier lift left (another version's chunk count): the build globs these folders, so they go
    for d in ("lift", "fw"):
        (root / "work" / d / "gen").mkdir(parents=True, exist_ok=True)
        (root / "work" / d / "gen" / "old_recomp_099.cpp").write_text("int stale;\n")
    kzbuild.cmd_lift(e, None)
    names = [json.loads(line)[0] for line in (root / "work" / "argv.log").read_text().splitlines()]
    check("rebase_spu_elf.py" not in names and not any((root / "work" / "lift" / "spu" / d).exists()
          for d in ("flashmp3", "flashmp3_src")), "no MP3 decoder lift, and an earlier one's folders are removed")
    check(not (root / "work" / "lift" / "gen" / "old_recomp_099.cpp").exists(),
          "a lift leaves no source of an earlier lift in work/lift/gen")
    check(not (root / "work" / "fw").exists(), "a lift removes the firmware libsre's work/fw of earlier versions")
    # CO3: a lift cut short leaves the last complete lift in place, never half a folder
    gen, spu = root / "work" / "lift" / "gen", root / "work" / "lift" / "spu"
    (gen / "ppu_recomp_000.cpp").write_text("int whole;\n")
    (spu / "spu_workloads.c").write_text("int whole;\n")
    regcache = pt / "tools" / "ppu_regcache.py"
    regcache.write_text("import sys\nsys.exit(1)\n")
    try:
        kzbuild.cmd_lift(e, None)
        check(False, "a failing PPU step fails the lift")
    except kzbuild.Fail:
        pass
    regcache.write_text(STUB)
    check((gen / "ppu_recomp_000.cpp").read_text() == "int whole;\n" and not (gen / "old_recomp_099.cpp").exists()
          and (spu / "spu_workloads.c").read_text() == "int whole;\n",
          "a lift that failed half-way leaves the last lift's gen and spu as they were")
    # the PPU half done, the SPU half failing: the new gen must not move in beside the old spu (a mixed lift)
    bsw = pt / "tools" / "build_spu_workloads.py"
    bsw.write_text("import sys\nsys.exit(1)\n")
    try:
        kzbuild.cmd_lift(e, None)
        check(False, "a failing SPU step fails the lift")
    except kzbuild.Fail:
        pass
    bsw.write_text(STUB)
    check((gen / "ppu_recomp_000.cpp").read_text() == "int whole;\n"
          and (spu / "spu_workloads.c").read_text() == "int whole;\n",
          "a lift whose SPU half failed leaves the last lift's gen and spu, not the new gen beside the old spu")
    kzbuild.cmd_lift(e, None)
    check(not (gen / "ppu_recomp_000.cpp").exists() and (gen / "eboot_id.h").is_file() and
          not (root / "work" / "lift" / "gen.new").exists() and not (root / "work" / "lift" / "spu.new").exists(),
          "the next lift replaces both folders and leaves no gen.new or spu.new")

    # CO3: where os.sync is missing (Windows) move_in flushes each file before it moves the folders in
    src, dst = tmp / "mv.new", tmp / "mv"
    (src / "sub").mkdir(parents=True)
    (src / "sub" / "f.c").write_text("int x;\n")
    dst.mkdir()
    (dst / "old.c").write_text("")
    flushed = []
    real_sync, real_fsync = getattr(os, "sync", None), os.fsync
    if real_sync:
        del os.sync
    os.fsync = lambda fd: flushed.append(fd) or real_fsync(fd)
    try:
        kzbuild.move_in((str(src), str(dst)))
    finally:
        os.fsync = real_fsync
        if real_sync:
            os.sync = real_sync
    check(len(flushed) == 1 and (dst / "sub" / "f.c").read_text() == "int x;\n" and not (dst / "old.c").exists()
          and not src.exists(), f"without os.sync each file is flushed, then the folder moves in: {flushed}")

    # CO3: without KZ_JOBS, kzbuild.py run by hand takes firstrun.py's cap, not every core
    sys.path.insert(0, str(ROOT / "tools" / "release"))
    import firstrun
    e2 = kzbuild.resolve(dict(base), root=str(root))
    want = str(firstrun.jobs_for(firstrun.available_ram()))
    check(kzbuild.jobs(e2) == want and e2["KZ_JOBS"] == want, f"jobs without KZ_JOBS: {kzbuild.jobs(e2)}, want {want}")
    check(kzbuild.jobs(e) == "5", "KZ_JOBS still wins")

    # vfs
    game = files / "NPUA80856"
    (game / "TROPDIR" / "NPWR00001_00").mkdir(parents=True)
    (game / "PARAM.SFO").write_text("sfo")
    (game / "TROPDIR" / "NPWR00001_00" / "TROPHY.TRP").write_text("trp")
    make_psarc(files / "data_ps3.psarc", {"/Movies/intro.avi": b"AVI1" * 100, "/Menu/menu.avi": b"AVI2",
                                         "/levels/l1.core": b"core"})
    shutil.copy(ROOT / "tools" / "psarc_ls.py", root / "tools" / "psarc_ls.py")
    env = dict(base, KZ_GAME=str(game), KZ_EBOOT=str(files / "EBOOT.elf"), KZ_PSARC=str(files / "data_ps3.psarc"))
    e = kzbuild.resolve(env, root=str(root))
    u = root / "work" / "vfs" / "PS3_GAME" / "USRDIR"
    so = sys.stdout
    sys.stdout = out = io.StringIO()
    try:
        kzbuild.cmd_vfs(e, None)
        (u / "save.dat").write_text("mine")
        kzbuild.cmd_vfs(e, None)
    finally:
        sys.stdout = so
    check("(2 movies)" in out.getvalue(), f"two movies: {out.getvalue()}")
    check((u / "Movies" / "intro.avi").read_bytes() == b"AVI1" * 100 and (u / "Menu" / "menu.avi").is_file()
          and not (u / "levels").exists(), "the movies, and only them, are taken out of the archive")
    check(os.path.samefile(u / "EBOOT.elf", files / "EBOOT.elf") and os.path.samefile(u / "data_ps3.psarc",
          files / "data_ps3.psarc"), "the EBOOT and the archive are linked")
    check((u.parent / "PARAM.SFO").read_text() == "sfo" and (u.parent / "TROPDIR" / "NPWR00001_00" /
          "TROPHY.TRP").is_file(), "PARAM.SFO and TROPDIR are copied")
    check((u / "save.dat").read_text() == "mine", "a second run keeps the saves")

    # only the installed game's encrypted data_ps3.psarc.edat: refused (patch 4023: the port opens no .edat), named
    (game / "USRDIR").mkdir()
    (game / "USRDIR" / "data_ps3.psarc.edat").write_bytes(b"NPD\0" + b"x" * 60)
    (u / "data_ps3.psarc.edat").write_bytes(b"NPD\0")   # placed by an install up to 0.8
    e = kzbuild.resolve(dict(env, KZ_PSARC=str(files / "none.psarc")), root=str(root))
    for step in (kzbuild.cmd_vfs, kzbuild.cmd_data):
        try:
            step(e, None)
            check(False, f"{step.__name__}: only the .edat is refused")
        except kzbuild.Fail as err:
            check("encrypted" in str(err) and "RPCS3" in str(err), f"{step.__name__}: names the RPCS3 routes: {err}")
    e = kzbuild.resolve(env, root=str(root))
    sys.stdout = out = io.StringIO()
    try:
        kzbuild.cmd_vfs(e, None)
        kzbuild.cmd_data(e, None)
    finally:
        sys.stdout = so
    check(os.path.lexists(u / "data_ps3.psarc") and not os.path.lexists(u / "data_ps3.psarc.edat"),
          "the decrypted data_ps3.psarc is placed, an .edat left by an older install removed")
    check("nothing to prepare" in out.getvalue(), f"data: nothing to prepare: {out.getvalue()}")

    # the disc package's .edat (licence type 3) with no archive yet: vfs places the .edat; data starts the built game
    # (a stand-in) in its prepare mode, reads the key it sends over the pipe, gives it to RPCS3 (a stand-in) on its
    # input, keeps the archive RPCS3 made and places it with its movies. The key is made at run time and no file
    # under work/, nor the step's output, may hold it.
    sys.path.insert(0, str(ROOT / "tools" / "release"))
    import rpcs3_import   # noqa: E402
    (game / "USRDIR" / "data_ps3.psarc.edat").write_bytes(b"NPD\0" + (4).to_bytes(4, "big") + (3).to_bytes(4, "big")
                                                         + b"x" * 60)
    plain = tmp / "plain.psarc"
    make_psarc(plain, {"/Movies/intro.avi": b"AVI1" * 100, "/levels/l1.core": b"core"})
    import hashlib
    real_psarc, real_rpcs3 = rpcs3_import.PSARC, kzbuild.data_rpcs3
    rpcs3_import.PSARC = ("data_ps3.psarc.edat", "data_ps3.psarc.edat.unedat", plain.stat().st_size,
                          hashlib.sha256(plain.read_bytes()).hexdigest())
    side = tmp / "side"   # outside work/: what the stand-ins were told and saw
    side.mkdir()
    fake_game = side / "KZ1HD"
    fake_game.write_text(f"""#!{sys.executable}
import os, sys, time
mode = os.environ["FAKE_GAME"]
fd = int(os.environ["KZ_KLIC_PIPE"])
def is_open(n):
    try:
        os.fstat(n)
        return True
    except OSError:
        return False
others = [n for n in range(3, 1024) if n != fd and is_open(n)]
open({str(side / "game.txt")!r}, "w").write(repr(others) + " " + repr(sorted(k for k in os.environ
                                                    if k in ("KZ_PTRACER", "PS3_TRACE_X", "RSX_DUMP"))))
key = bytes.fromhex(open({str(side / "key")!r}).read())
print("[kz] prepare: waiting", flush=True)
u = os.path.join(os.environ["PS3_VFS_ROOT"], "PS3_GAME", "USRDIR")
# as the game: it asks for the key only when it opens the .edat, and it opens data_ps3.psarc first when one is there
if mode == "hang" or os.path.lexists(os.path.join(u, "data_ps3.psarc")) or \
        not os.path.isfile(os.path.join(u, "data_ps3.psarc.edat")):
    time.sleep(60)
rec = {{"ok": b"KZK1" + key, "short": (b"KZK1" + key)[:19], "long": b"KZK1" + key + b"!", "tag": b"KZK2" + key,
       "zero": b"KZK1" + bytes(16), "none": b""}}[mode]
os.write(fd, rec)
sys.exit(0 if mode == "ok" else 79)
""")
    fake_game.chmod(0o755)
    fake_rpcs3 = side / "rpcs3"
    fake_rpcs3.write_text(f"""#!{sys.executable}
import shutil, sys
print("Enter KLIC of data_ps3.psarc.edat", flush=True)
tok = sys.stdin.readline().strip()
print("read " + tok, flush=True)
open({str(side / "rpcs3.txt")!r}, "a").write("run\\n")
if tok == open({str(side / "key")!r}).read().upper():
    shutil.copyfile({str(plain)!r}, sys.argv[-1] + ".unedat")
""")
    fake_rpcs3.chmod(0o755)
    kzbuild.data_rpcs3 = lambda e: [str(fake_rpcs3)]
    prep_psarc = root / "work" / "prep" / "data_ps3.psarc"
    denv = dict(env, KZ_PSARC=str(prep_psarc), KZ_BIN=str(fake_game), KZ_DATA_TIMEOUT="3", KZ_PTRACER="1",
                PS3_TRACE_X="1", RSX_DUMP="1")

    def data_run(mode, key=None, vfs=True):
        key = key or os.urandom(16).hex()
        (side / "key").write_text(key)
        if (side / "rpcs3.txt").exists():
            (side / "rpcs3.txt").unlink()
        e = kzbuild.resolve(dict(denv, FAKE_GAME=mode), root=str(root))
        sys.stdout = out = io.StringIO()
        err = None
        try:
            if vfs:
                kzbuild.cmd_vfs(e, None)
            kzbuild.cmd_data(e, None)
        except kzbuild.Fail as x:
            err = str(x)
        finally:
            sys.stdout = so
        text = out.getvalue() + (err or "")
        leaks = [str(f) for f in (root / "work").rglob("*") if f.is_file() and not f.is_symlink()
                 and (key.encode() in f.read_bytes().lower() or bytes.fromhex(key) in f.read_bytes())]
        check(not leaks and key not in text.lower(), f"{mode}: no copy of the key under work/ or in the output: {leaks}")
        return err, text, (side / "rpcs3.txt").exists()

    for mode in ("none", "short", "long", "tag", "zero", "hang"):
        err, text, ran = data_run(mode)
        check(err and ("did not pass the key" in err if mode == "hang" else "without passing the key" in err)
              and not ran and not prep_psarc.exists(), f"{mode}: refused, RPCS3 never started: {err}")
    check(os.path.lexists(u / "data_ps3.psarc.edat") and not os.path.lexists(u / "data_ps3.psarc"),
          "while the archive is pending, vfs places the .edat (the game passes its key when it opens it)")
    seen = (side / "game.txt").read_text()
    check(seen == "[] []", f"the game inherits only the pipe's write end, and none of the trace or debug switches: {seen}")
    kzbuild.data_rpcs3 = lambda e: [str(side / "wrong-rpcs3")]
    (side / "wrong-rpcs3").write_text(f"#!{sys.executable}\nimport sys\nsys.stdin.read()\n")
    (side / "wrong-rpcs3").chmod(0o755)
    err, text, ran = data_run("ok")
    check(err and "did not make the data archive" in err and not prep_psarc.exists(), f"RPCS3 refuses the key: {err}")
    kzbuild.data_rpcs3 = lambda e: [str(fake_rpcs3)]
    err, text, ran = data_run("ok")
    check(err is None and ran and prep_psarc.read_bytes() == plain.read_bytes(), f"the archive made: {err} {text}")
    check(os.path.samefile(u / "data_ps3.psarc", prep_psarc) and not os.path.lexists(u / "data_ps3.psarc.edat")
          and (u / "Movies" / "intro.avi").is_file(), "then placed in work/vfs with its movies, the .edat link removed")
    check(not (root / "work" / "prep" / "in").exists(), "the copy RPCS3 read is removed")
    check("read <key>" in (root / "work" / "prep" / "rpcs3-decrypt.log").read_text(),
          "RPCS3's output is kept, with the key taken out")
    err, text, ran = data_run("ok")
    check(err is None and not ran and "nothing to prepare" in text, f"with the archive made: nothing to prepare: {text}")
    prep_psarc.unlink()
    # the archive moved away and the vfs step skipped as done (Windows, 2026-12-22): work/vfs still names the gone
    # archive, or has nothing; the data step places the .edat again instead of waiting out KZ_DATA_TIMEOUT
    for stale in ("archive", "nothing"):
        if stale == "nothing":
            prep_psarc.unlink(missing_ok=True)
            if os.path.lexists(u / "data_ps3.psarc"):
                os.remove(u / "data_ps3.psarc")
        err, text, ran = data_run("ok", vfs=False)
        check(err is None and ran and prep_psarc.read_bytes() == plain.read_bytes(),
              f"data step on a vfs with {stale} left: the .edat placed again, the archive made: {err} {text}")
    prep_psarc.unlink(missing_ok=True)
    # KZ_PSARC outside work (the default, Game/data_ps3.psarc, when nothing names the archive): the step makes
    # work/prep/data_ps3.psarc and saves it in work/paths.env, instead of failing after the build
    (root / "work" / "paths.env").write_text(': "${KZ_GAME:=/g}"\n: "${KZ_PSARC:=/elsewhere/data_ps3.psarc}"\n')
    denv["KZ_PSARC"] = str(side / "data_ps3.psarc")
    err, text, ran = data_run("ok")
    saved = kzbuild.read_paths_env(str(root / "work" / "paths.env"))
    check(err is None and ran and prep_psarc.read_bytes() == plain.read_bytes() and not (side / "data_ps3.psarc").exists()
          and saved == {"KZ_GAME": "/g", "KZ_PSARC": str(prep_psarc)},
          f"KZ_PSARC outside work: made in work/prep and saved: {err} {saved}")
    (root / "work" / "paths.env").unlink()
    denv["KZ_PSARC"] = str(prep_psarc)
    prep_psarc.unlink()
    rpcs3_import.PSARC, kzbuild.data_rpcs3 = real_psarc, real_rpcs3

    # data_rpcs3 itself: the disc route's pinned RPCS3 for a game it installed; else the RPCS3 route's record; else
    # the RPCS3 folder the game is in
    import rpcs3_disc   # noqa: E402
    w = root / "work"
    disc_game = w / "prep" / "disc" / "NPUA80856"
    disc_game.mkdir(parents=True)
    check(kzbuild.data_rpcs3(dict(e, KZ_GAME=str(disc_game))) is None, "disc game, no pinned RPCS3 yet: None")
    pinned = pathlib.Path(rpcs3_disc.rpcs3_dir(str(w))) / \
        os.path.basename(rpcs3_disc.PIN["linux"][0])
    pinned.parent.mkdir(parents=True)
    pinned.write_text("")
    check(kzbuild.data_rpcs3(dict(e, KZ_GAME=str(disc_game))) == [str(pinned)], "disc game: the pinned RPCS3")
    tree = tmp / "rpcs3tree"
    (tree / "config").mkdir(parents=True)
    (tree / "config" / "vfs.yml").write_text("")
    (tree / "rpcs3").write_text("")
    tgame = tree / "dev_hdd0" / "game" / "NPUA80856"
    tgame.mkdir(parents=True)
    check(kzbuild.data_rpcs3(dict(e, KZ_GAME=str(tgame))) == [str(tree / "rpcs3")], "a game in an RPCS3 folder: its rpcs3")
    (w / "prep" / rpcs3_import.EXE_RECORD).write_text(json.dumps([str(fake_rpcs3)]))
    check(kzbuild.data_rpcs3(dict(e, KZ_GAME=str(tgame))) == [str(fake_rpcs3)], "the RPCS3 route's record comes first")
    (w / "prep" / rpcs3_import.EXE_RECORD).write_text(json.dumps([str(side / "gone")]))
    check(kzbuild.data_rpcs3(dict(e, KZ_GAME=str(tgame))) == [str(tree / "rpcs3")], "a record whose program is gone: no")
    (w / "prep" / rpcs3_import.EXE_RECORD).unlink()
    shutil.rmtree(w / "prep" / "disc")
    (game / "USRDIR" / "data_ps3.psarc.edat").write_bytes(b"NPD\0" + b"x" * 60)

    # build, with stand-ins for CMake and Ninja
    bin_ = tmp / "bin"
    bin_.mkdir()
    for t in ("cmake", "ninja"):
        (bin_ / t).write_text('#!/bin/sh\necho "$(basename "$0") $*" >> "$KZ_WORK/build.log"\n')
        (bin_ / t).chmod(0o755)
    e = kzbuild.resolve(dict(base, PATH=str(bin_) + os.pathsep + base.get("PATH", ""), KZ_JOBS="3"), root=str(root))
    try:
        kzbuild.cmd_build(e, type("A", (), {"win": False})())
        check(False, "build without a lift is refused")
    except kzbuild.Fail as err:
        check("run tools/lift.sh first" in str(err), str(err))
    (root / "work" / "lift" / "gen").mkdir(parents=True, exist_ok=True)   # the lift above left eboot_id.h there
    (root / "work" / "lift" / "gen" / "ppu_recomp.h").write_text("")
    sys.stdout = io.StringIO()
    try:
        kzbuild.cmd_build(e, type("A", (), {"win": False})())
    finally:
        sys.stdout = so
    log = (root / "work" / "build.log").read_text().splitlines()
    check(log[0].startswith("cmake -G Ninja -S ") and "-DKZ_MARCH=x86-64-v3" in log[0] and
          f"-DRECOMP_DIR={root / 'work' / 'lift' / 'gen'}" in log[0], f"cmake configures the port: {log[0]}")
    check(log[1] == f"ninja -C {root / 'work' / 'build'} -j 3", f"ninja builds with KZ_JOBS: {log[1]}")

# the pinned Linux build takes no library of the system through pkg-config (an installed libspirv-cross-c-shared ended
# the link): kzbuild's own options, on a small project that asks pkg-config for one, also after a build that found it
if os.name != "nt" and shutil.which("cmake") and shutil.which("pkg-config") and shutil.which("make"):
    class Configured(Exception):
        pass

    def fake_run(argv, *a, **kw):
        if argv[0] == "cmake":
            raise Configured(argv)

    real_run, real_defs = kzbuild.run, kzbuild.lift_defs
    kzbuild.run, kzbuild.lift_defs = fake_run, lambda e: []
    with tempfile.TemporaryDirectory() as tmp:
        t = pathlib.Path(tmp)
        try:
            kzbuild.build_linux_pinned({"KZ_ROOT": str(ROOT), "KZ_WORK": str(t / "work"), "PATH": ""})
            argv = []
        except Configured as got:
            argv = got.args[0]
        finally:
            kzbuild.run, kzbuild.lift_defs = real_run, real_defs
        (t / "src").mkdir()
        (t / "src" / "CMakeLists.txt").write_text(
            "cmake_minimum_required(VERSION 3.16)\nproject(p NONE)\nfind_package(PkgConfig QUIET)\n"
            "if(PkgConfig_FOUND)\n  pkg_check_modules(SYS QUIET kz-system-lib)\nendif()\n"
            'if(PkgConfig_FOUND AND SYS_FOUND)\n  message(STATUS "took ${SYS_LIBRARIES}")\nendif()\n')
        (t / "kz-system-lib.pc").write_text("Name: x\nDescription: x\nVersion: 1\nLibs: -lkz-system-lib\n")
        opts = [x for x in argv if x.startswith("-D") and not x.startswith("-DCMAKE_TOOLCHAIN_FILE=")]

        def configure(args):
            r = subprocess.run(["cmake", "-G", "Unix Makefiles", "-S", str(t / "src"), "-B", str(t / "b"), *args],
                               capture_output=True, text=True, env=dict(os.environ, PKG_CONFIG_PATH=str(t)))
            return r.returncode, r.stdout + r.stderr
        rc, said = configure([])
        check(rc == 0 and "took kz-system-lib" in said, f"the small project finds the system's library: {said}")
        rc, said = configure(opts)
        check(opts and rc == 0 and "took" not in said, f"not with the pinned build's options: {said}")

# the wrappers run kzbuild.py
for script, cmd in [("lift.sh", "lift"), ("setup-vfs.sh", "vfs"), ("build.sh", "build"),
                    ("ps3recomp-patched.sh", "patch"), ("build-win.sh", "build --win")]:
    text = (ROOT / "tools" / script).read_text()
    check(f'kzbuild.py" {cmd} "$@"' in text, f"tools/{script} runs kzbuild.py {cmd}")
r = subprocess.run([sys.executable, str(ROOT / "tools" / "kzbuild.py"), "env"], capture_output=True, text=True,
                   env=dict(base, KZ_EBOOT="/x/EBOOT.elf"))
check(r.returncode == 0 and "KZ_EBOOT=/x/EBOOT.elf" in r.stdout, f"kzbuild.py env: {r.stdout}{r.stderr}")

print("test_kzbuild:", "FAIL" if fails else "ok")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""The build steps, in Python, so the same code runs on Linux and on Windows (the installer's own Python, CMake,
Ninja and llvm-mingw):

    tools/kzbuild.py patch        work/ps3recomp-patched: third_party/ps3recomp with port/patches/series applied
    tools/kzbuild.py lift         work/lift: the game's code as C++
    tools/kzbuild.py vfs          work/vfs: the folder the game runs from
    tools/kzbuild.py build        work/build/KZ1HD (Linux, clang) or work/build-win/KZ1HD.exe (Windows, llvm-mingw)
    tools/kzbuild.py build --win  work/build-win/KZ1HD.exe from Linux, with the pinned llvm-mingw
    tools/kzbuild.py data         the disc package's data archive, after the build (see cmd_data); nothing when
                                  data_ps3.psarc is already there
    tools/kzbuild.py env          the paths below, as the steps see them

tools/ps3recomp-patched.sh, tools/lift.sh, tools/setup-vfs.sh, tools/build.sh and tools/build-win.sh run these.
The paths are tools/env.sh's: each KZ_* variable from the environment, else work/paths.env (written by
tools/install.sh), else its default under Game/ and work/. KZ_JOBS: parallel jobs (default: firstrun.py's cap from
free memory and physical cores).
KZ_PY: the Python that runs ps3recomp's lifters (default work/venv's, else this one: they need only the standard
library). KZ_DLSS_SDK (default unset: no DLSS): the NVIDIA DLSS SDK folder, as tools/release/firstrun.py's dlss step
fetches it into work/toolchain-cache/dlss-sdk after the player accepted NVIDIA's licence; the build then has DLSS and
its runtime library goes beside the program (libnvidia-ngx-dlss.so.* beside KZ1HD, nvngx_dlss.dll beside KZ1HD.exe).
Unset, the build has no DLSS and no NVIDIA file is left beside it. KZ_DATA_TIMEOUT (default 300, seconds;
ASSUMPTION: enough for a slow hard disk, not measured): how long the data step waits for the game to pass its key.
KZ_NO_LINK=1 (default unset): the build step compiles every object and library but does not link the program (CI's
hostile-path job, with tools/stub_lift.py's stand-in lift; see ninja()).
Exit 0 = done, 1 = a step failed (its reason on
stderr). Standard library only, Python 3.8+.

The patch step is adapted from Project Helghast's tools/ps3recomp-patched.sh (undecuple, MIT): the line-ending check
and the content-only sync are theirs; the series file is ours.
"""
import argparse
import filecmp
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import edition_map   # noqa: E402  (tools/edition_map.py: the EU edition's addresses)
WINDOWS = os.name == "nt"
PATH_VARS = ("KZ_GAME", "KZ_EBOOT", "KZ_PSARC", "KZ_WORK", "KZ_VFS", "PS3RECOMP_DIR", "KZ_PY")
# The data archive the port was made from (docs/GETTING-FILES.md): the decrypted data_ps3.psarc (KZ_PSARC). The port
# opens no encrypted file (patch 4023): the installed game's data_ps3.psarc.edat is decrypted by the player's RPCS3
# first (tools/release/rpcs3_import.py, rpcs3_disc.py).
EDAT_NAME = "data_ps3.psarc.edat"


# ps3recomp files the downloads leave out (tools/release/assemble_payload.py, pack_source.py): the EDAT reader and
# the SDATA decryptor hold the NPDRM format's keys, and the port builds neither (patch 4023). Patches that change them
# skip them where they are missing; the patched tree is the same without them. Upstream's test of that reader (it
# includes edat.c) goes with it, so ps3recomp's suite still passes on a tree without them.
LEFT_OUT = ("libs/filesystem/edat.c", "runtime/ppu/sdata_decrypt.h", "tools/test_edat_guest_klicensee.py",
            "libs/filesystem/tests/test_edat_guest_klicensee.c", "libs/filesystem/tests/test_edat_guest_klicensee_np.c")


class Fail(Exception):
    pass


# ------------------------------------------------------------------------------------------------------------ paths
def read_paths_env(path):
    """work/paths.env's `: "${VAR:=value}"` lines as {VAR: value}."""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                m = re.match(r'^: "\$\{(\w+):=(.*)\}"$', line.strip())
                if m:
                    out[m.group(1)] = re.sub(r'\\([\\"$`])', r"\1", m.group(2))
    except OSError:
        pass
    return out


def venv_bin(work):
    return os.path.join(work, "venv", "Scripts" if WINDOWS else "bin")


def resolve(environ=None, root=ROOT):
    """tools/env.sh's values: {VAR: path} (and PATH with work/venv's tools first)."""
    e = dict(os.environ if environ is None else environ)
    work0 = e.get("KZ_WORK") or os.path.join(root, "work")
    for k, v in read_paths_env(os.path.join(work0, "paths.env")).items():
        e.setdefault(k, v)
    j = os.path.join
    d = {"KZ_GAME": j(root, "Game", "NPUA80856"), "KZ_EBOOT": j(root, "Game", "EBOOT.elf"),
         "KZ_PSARC": j(root, "Game", "data_ps3.psarc"), "KZ_WORK": work0}
    for k, v in d.items():
        e[k] = e.get(k) or v
    w = e["KZ_WORK"]
    e["KZ_VFS"] = e.get("KZ_VFS") or j(w, "vfs")
    e["PS3RECOMP_DIR"] = e.get("PS3RECOMP_DIR") or j(w, "ps3recomp-patched")
    if not e.get("KZ_PY"):
        venv_py = j(venv_bin(w), "python.exe" if WINDOWS else "python")
        e["KZ_PY"] = venv_py if os.path.isfile(venv_py) else sys.executable
    e["KZ_ROOT"] = root
    if os.path.isdir(venv_bin(w)):
        e["PATH"] = venv_bin(w) + os.pathsep + e.get("PATH", "")
    return e


def archive(e):
    """The player's decrypted data_ps3.psarc. The installed game's .edat is not opened by the port (patch 4023)."""
    if os.path.isfile(e["KZ_PSARC"]):
        return e["KZ_PSARC"]
    edat = os.path.join(e["KZ_GAME"], "USRDIR", EDAT_NAME)
    more = (f"; the game's {edat} is encrypted: install it in your RPCS3, then start again: it is found by itself "
            "(or answer \"Where is your game?\" with your copy)") if os.path.isfile(edat) else ""
    raise Fail(f"no {e['KZ_PSARC']} (KZ_PSARC; docs/GETTING-FILES.md){more}")


def pending_edat(e):
    """The installed game's data_ps3.psarc.edat when the data step is still to make the archive from it: no KZ_PSARC
    yet, and an .edat of licence type 3 (the disc's package: RPCS3 needs the key the game passes when it starts; see
    tools/release/rpcs3_import.py). Else None."""
    edat = os.path.join(e["KZ_GAME"], "USRDIR", EDAT_NAME)
    if os.path.isfile(e["KZ_PSARC"]):
        return None
    try:
        with open(edat, "rb") as f:
            head = f.read(12)
    except OSError:
        return None
    return edat if head[:4] == b"NPD\0" and int.from_bytes(head[8:12], "big") == 3 else None


def jobs(e):
    """KZ_JOBS, else firstrun.py's cap from free memory and physical cores (jobs_for): every core lifting and
    compiling at once ran a Steam Deck out of memory (#209), whichever way the build was started."""
    if not e.get("KZ_JOBS"):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "release"))
        import firstrun
        e["KZ_JOBS"] = str(firstrun.jobs_for(firstrun.available_ram()))
    return e["KZ_JOBS"]


# -------------------------------------------------------------------------------------------------------- running
def run(argv, e, stdout=None, cwd=None):
    """Runs argv; stdout: None = through, "null" = dropped, "capture" = returned, or a path to write it to.
    stderr goes through. A non-zero exit raises Fail."""
    out = None
    if not os.path.dirname(argv[0]):
        # A bare name from env's PATH: on Windows a child is looked up on this process's PATH, not on env's.
        argv = [shutil.which(argv[0], path=e.get("PATH")) or argv[0]] + list(argv[1:])
    try:
        if stdout == "capture":
            r = subprocess.run(argv, env=e, cwd=cwd, stdout=subprocess.PIPE, text=True, errors="replace")
            out = r.stdout
        elif stdout == "null":
            r = subprocess.run(argv, env=e, cwd=cwd, stdout=subprocess.DEVNULL)
        elif stdout:
            with open(stdout, "w", encoding="utf-8", newline="") as f:
                r = subprocess.run(argv, env=e, cwd=cwd, stdout=f)
        else:
            sys.stdout.flush()
            r = subprocess.run(argv, env=e, cwd=cwd)
    except OSError as err:
        raise Fail(f"cannot run {argv[0]}: {err}") from None
    if r.returncode:
        raise Fail(f"{os.path.basename(argv[0])} {' '.join(os.path.basename(a) for a in argv[1:2])} failed "
                   f"(exit {r.returncode})")
    return out


def tail(text, n):
    lines = text.splitlines()
    for line in lines[-n:]:
        print(line, flush=True)


def tail_file(path, n):
    with open(path, encoding="utf-8", errors="replace") as f:
        tail(f.read(), n)


def need_file(path, what):
    if not os.path.isfile(path):
        raise Fail(f"no {what} at {path}")


# ---------------------------------------------------------------------------------------------------------- patch
def git(e):
    g = shutil.which("git", path=e.get("PATH"))
    if not g:
        raise Fail("git is needed to apply port/patches (git apply)")
    return g


def crlf_count(g, sub, e):
    """Files checked out with CRLF that are stored with LF (Git for Windows' core.autocrlf=true)."""
    try:
        r = subprocess.run([g, "-C", sub, "ls-files", "--eol"], env=e, capture_output=True, text=True,
                           errors="replace")
    except OSError:
        return 0
    return sum(1 for line in r.stdout.splitlines() if line.split()[:2] == ["i/lf", "w/crlf"])


def read_series(root):
    with open(os.path.join(root, "port", "patches", "series"), encoding="utf-8") as f:
        series = [line.rstrip("\n").rstrip("\r") for line in f]
    series = [s for s in series if s.strip() and not s.startswith("#")]
    pdir = os.path.join(root, "port", "patches")
    for p in sorted(os.listdir(pdir)):
        if p.endswith(".patch") and not p.startswith(".") and p not in series:
            raise Fail(f"port/patches/{p} is not in port/patches/series")
    return series


def patchset_id(root, g, e):
    """The patch set a tree was made from: sha256 of the series and every patch (in name order), and the pin."""
    pdir = os.path.join(root, "port", "patches")
    h = hashlib.sha256()
    for name in ["series"] + sorted(p for p in os.listdir(pdir) if p.endswith(".patch") and not p.startswith(".")):
        with open(os.path.join(pdir, name), "rb") as f:
            h.update(f.read())
    sub = os.path.join(root, "third_party", "ps3recomp")
    pin = None
    if g:
        r = subprocess.run([g, "-C", sub, "rev-parse", "--short", "HEAD"], env=e, capture_output=True, text=True)
        if r.returncode == 0:
            pin = r.stdout.strip()
    if pin is None:
        try:
            with open(sub + ".pin", encoding="utf-8") as f:
                pin = "\n".join(line[:7] for line in f.read().rstrip("\n").split("\n"))
        except OSError:
            pin = "unknown"
    return f"{h.hexdigest()[:16]}-{pin}"


def sync_tree(new, pt):
    """Copies over only the files whose content changed (an unchanged file keeps its mtime, so the build recompiles
    only what the patch set changed) and removes the ones the new tree no longer has."""
    changed = removed = 0
    for d, _, files in os.walk(new):
        rel = os.path.relpath(d, new)
        os.makedirs(os.path.join(pt, rel), exist_ok=True)
        for f in files:
            a, b = os.path.join(d, f), os.path.join(pt, rel, f)
            if not os.path.exists(b) or not filecmp.cmp(a, b, shallow=False):
                shutil.copyfile(a, b)
                shutil.copymode(a, b)
                changed += 1
    for d, _, files in os.walk(pt):
        rel = os.path.relpath(d, pt)
        for f in files:
            if rel == "." and f == ".patchset":
                continue
            if not os.path.exists(os.path.join(new, rel, f)):
                os.remove(os.path.join(d, f))
                removed += 1
    return changed, removed


def cmd_patch(e, a):
    root = e["KZ_ROOT"]
    sub = os.path.join(root, "third_party", "ps3recomp")
    pt = os.path.abspath(e["PS3RECOMP_DIR"])
    if not os.path.isfile(os.path.join(sub, "CMakeLists.txt")):
        raise Fail("third_party/ps3recomp is empty; run: git submodule update --init")
    g = git(e)
    ge = dict(e, LC_ALL="C")   # git's messages are matched below
    n = crlf_count(g, sub, ge)
    if n:
        raise Fail(f"{n} file(s) in third_party/ps3recomp are checked out with Windows (CRLF) line endings but "
                   "stored with LF, so the patches would not apply. Turn core.autocrlf off for this repository and "
                   "the submodule, then write the submodule's files out again (this discards any edits in it):\n"
                   "  git config core.autocrlf false\n"
                   "  git -C third_party/ps3recomp config core.autocrlf false\n"
                   "  git -C third_party/ps3recomp rm -r -q --cached . && git -C third_party/ps3recomp reset -q --hard")
    series = read_series(root)
    absent = [f for f in LEFT_OUT if not os.path.isfile(os.path.join(sub, f))]
    # Patch a scratch copy (no git metadata), then sync it into the tree.
    new = pt + ".new"
    shutil.rmtree(new, ignore_errors=True)
    shutil.copytree(sub, new, symlinks=True, ignore=shutil.ignore_patterns(".git"))
    inside = os.path.normcase(new).startswith(os.path.normcase(os.path.abspath(root)) + os.sep)
    for name in series:
        p = os.path.join(root, "port", "patches", name)
        if not os.path.isfile(p):
            raise Fail(f"series names {name}, which is not in port/patches/")
        # Inside the repository, --directory from its root: a bare git apply in the copy would skip paths outside
        # it. Outside it (PS3RECOMP_DIR elsewhere), from the copy itself.
        # core.autocrlf off for the apply itself: with it on (Git for Windows' default, here or in the global
        # config), git apply reads the untracked copy's CRLF lines as LF and a patch whose context is CRLF (3022, in
        # the mixed cellSaveData.c) does not apply, even with the submodule checked out byte for byte.
        noeol = [g, "-c", "core.autocrlf=false", "-c", "core.eol=lf", "apply", "--verbose", "--whitespace=nowarn"]
        if inside:
            rel = os.path.relpath(new, root).replace(os.sep, "/")
            argv, cwd = noeol + [f"--directory={rel}"] + [f"--exclude={rel}/{f}" for f in absent] + [p], root
        else:
            argv, cwd = noeol + [f"--exclude={f}" for f in absent] + [p], new
        r = subprocess.run(argv, env=ge, cwd=cwd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                           errors="replace")
        if r.returncode:
            raise Fail(r.stdout.rstrip())
        if not re.search(r"^Applied patch .* cleanly" + (r"|^Skipped patch " if absent else ""), r.stdout, re.M):
            raise Fail(f"patch port/patches/{name} did not apply: {r.stdout.rstrip()}")
    print(f"applied {len(series)} patches", flush=True)
    os.makedirs(pt, exist_ok=True)
    changed, removed = sync_tree(new, pt)
    print(f"synced: {changed} file(s) changed, {removed} removed", flush=True)
    shutil.rmtree(new)
    with open(os.path.join(pt, ".patchset"), "w", encoding="utf-8", newline="\n") as f:
        f.write(patchset_id(root, g, ge) + "\n")


# ----------------------------------------------------------------------------------------------------------- lift
def native_names(folder, ext, pattern):
    """The functions a native folder reimplements (the lifters emit them as <name>_lifted), comma-separated."""
    rx = re.compile(pattern, re.M)
    names = []
    try:
        files = sorted(f for f in os.listdir(folder) if f.endswith(ext))
    except OSError:
        files = []
    for f in files:
        with open(os.path.join(folder, f), encoding="utf-8", errors="replace") as fh:
            names += rx.findall(fh.read())
    return ",".join(names)


def read_seeds(path):
    with open(path, encoding="utf-8") as f:
        return [line.strip() for line in f if not line.startswith("#") and line.strip()]


def edition(e):
    """The edition of Killzone HD in KZ_GAME, from its PARAM.SFO's TITLE_ID (tools/edition_map.py): US or EU.
    KZ_EDITION overrides it; a game folder without a PARAM.SFO is taken as US, the edition the port was made from."""
    if e.get("KZ_EDITION"):
        if e["KZ_EDITION"] not in edition_map.EDITIONS:
            raise Fail(f"KZ_EDITION is {e['KZ_EDITION']}: US or EU")
        return e["KZ_EDITION"]
    title = edition_map.sfo_title(os.path.join(e["KZ_GAME"], "PARAM.SFO"))
    if title is None:
        return "US"
    try:
        return edition_map.edition_of(title)
    except ValueError as x:
        raise Fail(str(x))


def guest(ed, rows, us):
    """A US EBOOT address the lift passes to a tool, in edition ed (re/eu/address_map.tsv), as 0x hex."""
    a = us if ed == "US" else edition_map.eu(us, rows)
    if a is None:
        raise Fail(f"0x{us:X} has no {ed} address in re/eu/address_map.tsv")
    return f"0x{a:X}"


def write_eboot_id(eboot, gen, ed="US"):
    """gen/eboot_id.h: the size and SHA-256 of the EBOOT the lift is made from, which port/kz1hd/main.cpp checks the
    EBOOT it loads against (eboot_check.h). Only the two numbers: nothing of the file is copied. An EU lift also
    defines KZ_EBOOT_EDITION_EU, which the build follows (lift_defs) and main.cpp checks against KZ_EDITION_EU."""
    h = hashlib.sha256()
    size = 0
    with open(eboot, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
            size += len(block)
    os.makedirs(gen, exist_ok=True)
    with open(os.path.join(gen, "eboot_id.h"), "w", encoding="utf-8", newline="\n") as f:
        f.write("/* written by tools/kzbuild.py lift: the EBOOT.elf this lift was made from (port/kz1hd/eboot_check.h) */\n"
                f'#define KZ_EBOOT_SHA256 "{h.hexdigest()}"\n#define KZ_EBOOT_SIZE {size}LL\n'
                + ("#define KZ_EBOOT_EDITION_EU 1\n" if ed == "EU" else ""))
    return h.hexdigest(), size


def cmd_lift(e, a):
    root, py = e["KZ_ROOT"], e["KZ_PY"]
    j = os.path.join
    t = j(e["PS3RECOMP_DIR"], "tools")
    p = j(root, "port", "kz1hd")
    k = j(e["KZ_WORK"], "lift")
    eboot = e["KZ_EBOOT"]
    if not os.path.isfile(j(t, "ppu_lifter.py")):
        raise Fail(f"no {j(t, 'ppu_lifter.py')}: run tools/ps3recomp-patched.sh first")
    need_file(eboot, "EBOOT (KZ_EBOOT; docs/GETTING-FILES.md)")
    os.makedirs(j(k, "analysis"), exist_ok=True)
    an = j(k, "analysis") + os.sep
    # The lifters write text in the locale's encoding: UTF-8 everywhere (on Windows they would use the code page;
    # their line endings stay the system's, which clang reads the same).
    e["PYTHONUTF8"] = "1"

    print("== PPU", flush=True)
    # The loader's view of the EBOOT (segments, imports, the functions its tables name), then the function list
    # from those and the seeds in re/function_seeds.txt.
    ed = edition(e)
    rows = edition_map.load() if ed != "US" else None
    print(f"edition: {ed}", flush=True)
    run([py, j(t, "ppu_loader.py"), eboot, "-o", an], e, "null")
    # The seeds are the US EBOOT's function starts; another edition's are the same functions, moved.
    seeds = read_seeds(j(root, "re", "function_seeds.txt"))
    if rows:
        seeds = [guest(ed, rows, int(s, 16)) for s in seeds]
    with open(j(k, "analysis", "seeds.json"), "w", encoding="utf-8") as f:
        json.dump(seeds, f)
    run([py, j(t, "find_functions.py"), eboot, "--seed-json", j(k, "analysis", "EBOOT.functions.json"),
         "--seed-json", j(k, "analysis", "seeds.json"), "--output", j(k, "analysis", "functions.json")], e, "null")
    # Functions port/kz1hd/native_ppu/ reimplements: the lifter emits them as <name>_lifted.
    e["PPU_LIFT_NATIVE"] = native_names(j(p, "native_ppu"), ".cpp", r"^void (func_[0-9A-F]*)\(ppu_context\* ctx\)$")
    # The build globs the folder's sources: a chunk an earlier lift left there (another version's chunk count) would be
    # compiled in, so each lift starts from an empty folder, as the SPU one does. Both are written beside their place
    # (gen.new, spu.new) and moved in only when complete, so a lift cut short never leaves half a folder (CO3).
    gen = j(k, "gen.new")
    shutil.rmtree(gen, ignore_errors=True)
    # Another edition's functions keep the US names the port calls (patch 3038's --func-names).
    names = []
    if rows:
        with open(j(k, "analysis", "functions.json"), encoding="utf-8") as f:
            starts = [int(fn["start"], 16) for fn in json.load(f)]
        with open(j(k, "analysis", "func_names.txt"), "w", encoding="utf-8", newline="\n") as f:
            f.writelines(f"0x{a:08X} {n}\n" for a, n in sorted(edition_map.func_names(starts, rows).items()))
        names = ["--func-names", j(k, "analysis", "func_names.txt")]
    # Patch 3049's --lean-drain: no trampoline check after a direct call that cannot leave one; KZ_LEAN_DRAIN=0 (read
    # here, at lift time; default on) lifts with every check, for an A/B.
    if e.get("KZ_LEAN_DRAIN", "1") != "0":
        names.append("--lean-drain")
    # 0x3B5CB0/0x3B5DD4: its libc setjmp/longjmp, which Lua 4.0 raises its errors with; 0x52F740: the code's end.
    run([py, j(t, "ppu_lifter.py"), eboot, "--functions", j(k, "analysis", "functions.json"), "--hle-stubs",
         j(k, "analysis", "EBOOT.imports.json"), "--setjmp", guest(ed, rows, 0x3B5CB0), "--longjmp",
         guest(ed, rows, 0x3B5DD4), "--code-end", guest(ed, rows, 0x52F740).lower(), *names, "--chunk-lines",
         "150000", "-j", jobs(e), "--output", gen + os.sep], e, j(k, "lift.log"))
    tail_file(j(k, "lift.log"), 2)
    # Guest registers in host locals inside each function (see the tool's header): ~+7% in Level 1 at 144 Hz.
    tail(run([py, j(t, "ppu_regcache.py"), gen], e, "capture"), 1)
    write_eboot_id(eboot, gen, ed)

    print("== SPU", flush=True)
    # Functions port/kz1hd/native/ reimplements: the lifter emits them as <name>_lifted.
    e["SPU_LIFT_NATIVE"] = native_names(j(p, "native"), ".c",
                                        r"^void ([a-z0-9_]*_spu_func_[0-9A-F]*)\(spu_context\* ctx\)$")
    s = j(k, "spu.new")
    shutil.rmtree(s, ignore_errors=True)
    os.makedirs(j(s, "images"))
    run([py, j(t, "extract_spu_images.py"), eboot, "--output", j(s, "images")], e, "null")
    tail(run([py, j(root, "tools", "extract_spu_modules.py"), eboot, "--out", s, "--pm", guest(ed, rows, 0x5B9180) + ":12160",
              "--ps3recomp", e["PS3RECOMP_DIR"]], e, "capture"), 1)
    tail(run([py, j(t, "lift_jobmods.py"), "--jobmods", j(s, "jobmods"), "--out", s, "--register",
              j(s, "jobmods_register.c"), "--symbol-prefix", "kz1"], e, "capture"), 1)
    tail(run([py, j(t, "build_spu_workloads.py"), "--images", j(s, "images"), "--lifted", s, "--out",
              j(s, "spu_workloads.c"), "--register-fn", "kz1_spu_register_all", "--constructor", "--title", "kz1hd"],
             e, "capture"), 1)

    # Both halves move in together, after the SPU one: a failed SPU lift keeps the old gen beside the old spu, never
    # the new PPU code beside the SPU code of another EBOOT. With spu go the folders of the firmware's MP3 decoder,
    # lifted here up to 0.5.x.
    move_in((gen, j(k, "gen")), (s, j(k, "spu")))

    # work/fw held the firmware libsre lifted by the port before 0.6.0; the SPURS queue it ran is in the runtime now.
    shutil.rmtree(j(e["KZ_WORK"], "fw"), ignore_errors=True)


def move_in(*pairs):
    """Puts each finished folder new in its dst's place: their files flushed to disk first, so that a crash or a power
    cut right after cannot leave the move done and a file empty (an empty spu_workloads.c, 2026-12-03)."""
    if hasattr(os, "sync"):
        os.sync()
    else:   # Windows: no os.sync; each file is flushed (FlushFileBuffers wants the file open for writing)
        for new, _ in pairs:
            for d, _, files in os.walk(new):
                for n in files:
                    fd = os.open(os.path.join(d, n), os.O_RDWR | getattr(os, "O_BINARY", 0))
                    try:
                        os.fsync(fd)
                    finally:
                        os.close(fd)
    for new, dst in pairs:
        shutil.rmtree(dst, ignore_errors=True)
        os.replace(new, dst)


# ------------------------------------------------------------------------------------------------------------ vfs
def link_or_copy(src, dst):
    """dst -> src: a symbolic link, else (Windows without the right to make one) a hard link, else a copy."""
    src = os.path.realpath(src)
    if os.path.lexists(dst):
        if not os.path.islink(dst) and os.path.isfile(dst) and os.path.samefile(src, dst):
            return "kept"
        os.remove(dst)
    try:
        os.symlink(src, dst)
        return "link"
    except OSError:
        pass
    try:
        os.link(src, dst)
        return "hard link"
    except OSError:
        shutil.copy2(src, dst)
        return "copy"


def cmd_vfs(e, a):
    j = os.path.join
    game, vfs = e["KZ_GAME"], e["KZ_VFS"]
    for f in (j(game, "PARAM.SFO"), e["KZ_EBOOT"]):
        if not os.path.isfile(f):
            raise Fail(f"no {f} (KZ_GAME, KZ_EBOOT; docs/GETTING-FILES.md)")
    edat = pending_edat(e)
    src = None if edat else archive(e)
    u = j(vfs, "PS3_GAME", "USRDIR")
    os.makedirs(u, exist_ok=True)
    shutil.copyfile(j(game, "PARAM.SFO"), j(vfs, "PS3_GAME", "PARAM.SFO"))
    if os.path.isdir(j(game, "TROPDIR")):
        shutil.copytree(j(game, "TROPDIR"), j(vfs, "PS3_GAME", "TROPDIR"), dirs_exist_ok=True)
    else:
        print(f"no TROPDIR in {game}: trophies are logged without their names", flush=True)
    # The game opens data_ps3.psarc and, when there is none, data_ps3.psarc.edat: only one of them is placed. The
    # .edat only until the data step has made the archive (the game then passes the archive's key, cmd_data).
    if edat:
        if os.path.lexists(j(u, "data_ps3.psarc")):
            os.remove(j(u, "data_ps3.psarc"))
        link_or_copy(e["KZ_EBOOT"], j(u, "EBOOT.elf"))
        link_or_copy(edat, j(u, EDAT_NAME))
        print(f"vfs: {vfs} (the data archive and its movies come in the data step, after the build)", flush=True)
        return
    if os.path.lexists(j(u, EDAT_NAME)):
        os.remove(j(u, EDAT_NAME))
    how = {link_or_copy(e["KZ_EBOOT"], j(u, "EBOOT.elf")), link_or_copy(src, j(u, "data_ps3.psarc"))}
    if "copy" in how:
        print("note: no links on this file system: EBOOT.elf and data_ps3.psarc were copied into the game folder",
              flush=True)
    extract_movies(e, src, u)


def extract_movies(e, psarc, u):
    run([sys.executable, os.path.join(e["KZ_ROOT"], "tools", "psarc_ls.py"), psarc, u, ".avi"], e, "null")
    n = sum(1 for _, _, fs in os.walk(u) for f in fs if f.endswith(".avi"))
    print(f"vfs: {e['KZ_VFS']} ({n} movies)", flush=True)


# The game's environment in the data step: none of the switches that trace, dump, record or let a debugger in, so
# nothing beyond the usual log is written while the process holds the key (KZ_PTRACER, LD_RECORD, KZ_CRASH_TEST and
# any *_DUMP* or *_TRACE* switch).
DATA_DROP = ("KZ_PTRACER", "LD_RECORD", "KZ_CRASH_TEST", "KZ_KLIC_PIPE")


def klic_from_game(argv, cwd, env, log, secs):
    """Starts the game in its prepare mode (main.cpp, KZ_KLIC_PIPE) with the write end of a new pipe, and reads what
    it sends: (record bytes, exit code or None, timed out). The game gets only that end (pass_fds on Linux; on
    Windows the pipe's HANDLE, inheritable and named alone in the start-up handle list); this process keeps none of
    it. The game is stopped after secs without a record, and 10 s after one. On Windows it is in a job that ends it
    when this process ends, even when the setup's stop button ends this process outright."""
    import signal
    import threading
    r, w = os.pipe()
    env = {k: v for k, v in env.items() if k not in DATA_DROP and "_DUMP" not in k and "_TRACE" not in k}
    job = None
    if WINDOWS:
        import msvcrt
        sys.path.insert(0, os.path.join(ROOT, "tools", "release"))
        import console_feed   # noqa: E402
        h = msvcrt.get_osfhandle(w)
        os.set_handle_inheritable(h, True)
        si = subprocess.STARTUPINFO()
        si.lpAttributeList = {"handle_list": [h]}
        kw = {"startupinfo": si, "close_fds": True, "creationflags": 0x08000000}   # CREATE_NO_WINDOW
        env["KZ_KLIC_PIPE"] = str(h)
    else:
        import fcntl
        if w < 3:   # the game refuses 0 to 2 (the standard streams)
            w2 = fcntl.fcntl(w, fcntl.F_DUPFD_CLOEXEC, 3)
            os.close(w)
            w = w2
        kw = {"pass_fds": (w,), "start_new_session": True}
        env["KZ_KLIC_PIPE"] = str(w)
    try:
        with open(log, "w", encoding="utf-8", errors="replace") as f:
            p = subprocess.Popen(argv, cwd=cwd, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                                 **kw)
    finally:
        os.close(w)
    if WINDOWS:
        try:
            job = console_feed.kill_on_close(p._handle)
        except OSError:
            p.kill()
            os.close(r)
            raise
    got = bytearray()

    def read():
        while len(got) <= 20:
            b = os.read(r, 21 - len(got))
            if not b:
                break
            got.extend(b)

    def kill():
        try:
            p.kill() if WINDOWS else os.killpg(p.pid, signal.SIGKILL)
        except OSError:
            pass
        p.wait()
    t = threading.Thread(target=read, daemon=True)
    t.start()
    try:
        t.join(secs)
        timed_out = t.is_alive()
        p.wait(10 if not timed_out else 0.1)
    except subprocess.TimeoutExpired:
        kill()
    except BaseException:   # stopped (cmd_data's SIGTERM, Ctrl+C): the game is in its own session, so stop it here
        kill()
        os.close(r)
        raise
    finally:
        if job:
            console_feed.close(job)
    t.join(5)
    os.close(r)
    return got, (None if timed_out else p.returncode), timed_out


def data_rpcs3(e):
    """The RPCS3 that decrypts the archive: the disc route's pinned one when the game was installed from the disc
    (work/prep/disc), else the one the RPCS3 route used (its record in work/prep, rpcs3_import.EXE_RECORD), else the
    player's own found from the RPCS3 folder the game is in (rpcs3_import.find_exe). An argv prefix, or None."""
    sys.path.insert(0, os.path.join(ROOT, "tools", "release"))
    import rpcs3_disc   # noqa: E402  (tools/release imports this module: import them only here)
    import rpcs3_import   # noqa: E402
    game = os.path.abspath(e["KZ_GAME"])
    prep = os.path.abspath(os.path.join(e["KZ_WORK"], "prep"))
    if game.startswith(os.path.join(prep, "disc") + os.sep):
        return rpcs3_disc.installed_exe(e["KZ_WORK"])
    return rpcs3_import.recorded_exe(prep) or rpcs3_import.find_exe(rpcs3_import.rpcs3_root_of(game))


def data_target(e):
    """Where the data step makes the archive: KZ_PSARC when it is in work, else work/prep/data_ps3.psarc (the default
    KZ_PSARC, Game/data_ps3.psarc, is outside work), which cmd_data then saves in work/paths.env."""
    w = os.path.abspath(e["KZ_WORK"])
    dst = os.path.abspath(e["KZ_PSARC"])
    return dst if dst.startswith(w + os.sep) else os.path.join(w, "prep", "data_ps3.psarc")


def save_psarc(work, path):
    """work/paths.env with its KZ_PSARC line set to path (firstrun.write_paths' form; the other lines are kept)."""
    p = os.path.join(work, "paths.env")
    try:
        with open(p, encoding="utf-8") as f:
            lines = [ln for ln in f.read().splitlines() if not ln.startswith(': "${KZ_PSARC:=')]
    except OSError:
        lines = []
    lines.append(': "${KZ_PSARC:=%s}"' % re.sub(r'([\\"$`])', r"\\\1", path))
    with open(p + ".tmp", "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(p + ".tmp", p)


def cmd_data(e, a):
    """With KZ_PSARC there: nothing. With the disc package's .edat (pending_edat): the built game runs once from
    work/vfs without a window and hands the key it passes for its data archive to this step over a pipe (main.cpp's
    prepare mode, patch 4024); the player's RPCS3 decrypts the archive with it into KZ_PSARC (rpcs3_import.decrypt
    with key=), checked by size and SHA-256; then work/vfs gets the archive and its movies (cmd_vfs). The key goes to
    no file, log or command line; the game's log is work/prepare-data.log. On Windows RPCS3 runs in a hidden console
    of its own and gets the key on its input from console_feed.py."""
    edat = pending_edat(e)
    if not edat:
        archive(e)
        print("data: the decrypted data_ps3.psarc is used as it is; nothing to prepare", flush=True)
        return
    w = os.path.abspath(e["KZ_WORK"])
    dst = data_target(e)
    exe = data_rpcs3(e)
    import launch   # noqa: E402  (tools/release, on sys.path since data_rpcs3; it imports this module)
    import rpcs3_import   # noqa: E402
    if not exe:
        raise Fail(rpcs3_import.HELP["no_exe"])
    u = os.path.join(e["KZ_VFS"], "PS3_GAME", "USRDIR")
    # A vfs step skipped as done can leave an archive that is gone, or no .edat: the game would then never ask for
    # the key and the step would wait out KZ_DATA_TIMEOUT (seen on Windows, 2026-12-22). Place the .edat again.
    if os.path.lexists(os.path.join(u, "data_ps3.psarc")) or not os.path.isfile(os.path.join(u, EDAT_NAME)):
        cmd_vfs(e, a)
    import signal
    # The stop button and firstrun's --timeout send SIGTERM to this process only: SystemExit lets klic_from_game and
    # rpcs3_import._run_one stop the game and RPCS3, which run in sessions of their own.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(130))
    try:
        argv, _, env, _ = launch.plan(e["KZ_ROOT"], e, data_step=True)
    except ValueError as err:
        raise Fail(str(err))
    log = os.path.join(w, "prepare-data.log")
    # The run folder, not the saves folder: the game stops at the archive's key, before it reads a save.
    env.update(PS3RECOMP_VK_WINDOW="0", KZ_LOG=log, PS3_VFS_ROOT=e["KZ_VFS"].replace("\\", "/"))
    secs = int(e.get("KZ_DATA_TIMEOUT") or 300)
    print(f"data: starting the game once, without a window, for the key of its data archive ({log})", flush=True)
    rec, rc, timed_out = klic_from_game(argv, e["KZ_VFS"], env, log, secs)
    if timed_out:
        raise Fail(f"the game did not pass the key of its data archive within {secs} s (KZ_DATA_TIMEOUT); see {log}")
    if len(rec) != 20 or rec[:4] != b"KZK1" or not any(rec[4:]):
        n = len(rec)
        rec[:] = bytes(len(rec))
        with open(log, encoding="utf-8", errors="replace") as f:
            last = "\n".join(f.read().splitlines()[-12:])
        raise Fail(f"the game stopped (exit {rc}) without passing the key of its data archive ({n} bytes came); the "
                   f"last lines of {log}:\n{last}")
    key = rec[4:].hex().upper()
    rec[:] = bytes(len(rec))
    print("data: the game passed its data key; your RPCS3 decrypts the archive now (3 GB, a minute or two)", flush=True)
    title = edition_map.sfo_title(os.path.join(e["KZ_GAME"], "PARAM.SFO"))
    spec = rpcs3_import.files_for(title if title in rpcs3_import.TITLES else rpcs3_import.TITLE)[1]
    prep = os.path.dirname(dst)
    res = rpcs3_import.decrypt(exe, [(edat, spec)], prep, log=lambda line: print(line, flush=True), key=key)
    del key
    if not res["ok"]:
        raise Fail("your RPCS3 did not make the data archive: " + "; ".join(p["text"] for p in res["problems"]))
    os.replace(res["files"][spec[1]], dst)
    if dst != os.path.abspath(e["KZ_PSARC"]):
        save_psarc(w, dst)
        print(f"data: KZ_PSARC is now {dst} (saved in {os.path.join(w, 'paths.env')})", flush=True)
        e["KZ_PSARC"] = dst
    cmd_vfs(e, a)


# ---------------------------------------------------------------------------------------------------------- build
def lift_defs(e):
    w = e["KZ_WORK"]
    if not os.path.isfile(os.path.join(w, "lift", "gen", "ppu_recomp.h")):
        raise Fail(f"no lift in {os.path.join(w, 'lift')}: run tools/lift.sh first")
    with open(os.path.join(w, "lift", "gen", "eboot_id.h"), encoding="utf-8") as f:
        ed = "EU" if "KZ_EBOOT_EDITION_EU" in f.read() else "US"   # the edition the lift was made from
    return [f"-DPS3RECOMP_DIR={e['PS3RECOMP_DIR']}", f"-DRECOMP_DIR={os.path.join(w, 'lift', 'gen')}",
            f"-DSPU_DIR={os.path.join(w, 'lift', 'spu')}", f"-DKZ_EDITION={ed}"]


OBJECT_EXT = (".o", ".obj", ".a", ".lib")


def objects_only(listing):
    """The targets of `ninja -t targets all` that are objects or static libraries: everything the program's link
    reads but the link itself (KZ_NO_LINK)."""
    out = []
    for line in listing.splitlines():
        name = line.rpartition(": ")[0].strip()
        if name.endswith(OBJECT_EXT):
            out.append(name)
    return out


def link_inputs(query):
    """The objects and static libraries `ninja -t query PROGRAM` names as the program's inputs (explicit and
    implicit): what its link reads (KZ_NO_LINK). Not every object in the build graph: ps3recomp is added with
    EXCLUDE_FROM_ALL, and its own tests (v0.20.0 brought one that does not build against the port's patches) stay
    out, as in a real build."""
    out, inputs = [], False
    for line in query.splitlines():
        t = line.strip()
        if t.startswith("input:"):
            inputs = True
            continue
        if t.startswith("outputs:"):
            inputs = False
            continue
        if inputs and not t.startswith("||"):
            name = t[1:].strip() if t.startswith("|") else t
            if name.endswith(OBJECT_EXT) and name not in out:
                out.append(name)
    return out


def ninja(e, b):
    """Ninja in the build folder. KZ_NO_LINK=1 (default unset; CI's hostile-path job, which builds from a stand-in
    lift, tools/stub_lift.py): every object and static library, not the program itself."""
    if e.get("KZ_NO_LINK") == "1":
        listed = run(["ninja", "-C", b, "-t", "targets", "all"], e, "capture")
        prog = next((n for n in ("KZ1HD.exe", "KZ1HD") if any(ln.startswith(n + ": ") for ln in listed.splitlines())),
                    None)
        targets = link_inputs(run(["ninja", "-C", b, "-t", "query", prog], e, "capture")) if prog else \
            objects_only(listed)
        if not targets:
            raise Fail(f"KZ_NO_LINK: ninja lists no object in {b}")
        print(f"build: KZ_NO_LINK=1, {len(targets)} objects and libraries, no link", flush=True)
        run(["ninja", "-C", b, "-j", jobs(e), *targets], e)
        return
    run(["ninja", "-C", b, "-j", jobs(e)], e)


def march(e):
    """The -march of the build (KZ_MARCH, default x86-64-v3): the Linux and Windows builds both pass it to CMake."""
    return e.get("KZ_MARCH") or "x86-64-v3"


def cpu_required(m):
    """The x86-64 level port/kz1hd/cpu_check.c checks for with -march=m (CMakeLists.txt's rule): 2, 3 or 4; 0 for
    any other -march (no check)."""
    r = re.fullmatch(r"x86-64-v([234])", m or "")
    return int(r.group(1)) if r else 0


def build_linux(e):
    """Linux build of the port: clang, Ninja and the Vulkan renderer. KZ_MARCH sets -march (default x86-64-v3).
    KZ_LINUX_TOOLCHAIN=pinned (the Linux release folder's run.sh sets it) builds with the pinned toolchain instead of
    the system's: build_linux_pinned."""
    if e.get("KZ_LINUX_TOOLCHAIN") == "pinned":
        return build_linux_pinned(e)
    b = e.get("KZ_BUILD") or os.path.join(e["KZ_WORK"], "build")
    defs = lift_defs(e)
    # -O1 for the base flags, as in the maintainer's build; the lifted PPU code gets KZ_PPU_OPT (-O2) on its own.
    run(["cmake", "-G", "Ninja", "-S", os.path.join(e["KZ_ROOT"], "port", "kz1hd"), "-B", b,
         "-DCMAKE_C_COMPILER=clang", "-DCMAKE_CXX_COMPILER=clang++", "-DCMAKE_C_FLAGS=-O1", "-DCMAKE_CXX_FLAGS=-O1",
         f"-DKZ_MARCH={march(e)}", "-DPS3RECOMP_RSX_VULKAN=ON", *dlss_defs(e), *defs], e, "null")
    ninja(e, b)
    place_dlss(e, b)
    if e.get("KZ_NO_LINK") != "1":
        print(f"build: {os.path.join(b, 'KZ1HD')}", flush=True)


# The NGX library each build links and the DLSS runtime library it puts beside the program (the SDK's own paths; NGX
# looks in the program's folder).
DLSS_FILES = {
    "linux": (("lib", "Linux_x86_64", "libnvsdk_ngx.a"), ("lib", "Linux_x86_64", "rel"),
              re.compile(r"^libnvidia-ngx-dlss\.so(\.[0-9.]+)?$")),
    "windows": (("lib", "Windows_x86_64", "x64", "nvsdk_ngx_s.lib"), ("lib", "Windows_x86_64", "rel"),
                re.compile(r"^nvngx_dlss\.dll$", re.I)),
}


def dlss_defs(e, target="linux"):
    """-DPS3RECOMP_DLSS_SDK from KZ_DLSS_SDK; empty when unset, so a build reconfigured after a decline drops it."""
    sdk = e.get("KZ_DLSS_SDK") or ""
    lib = os.path.join(*DLSS_FILES[target][0])
    if sdk and not os.path.isfile(os.path.join(sdk, lib)):
        raise Fail(f"KZ_DLSS_SDK={sdk} is not the DLSS SDK (no {lib.replace(os.sep, '/')})")
    return [f"-DPS3RECOMP_DLSS_SDK={sdk}"]


def place_dlss(e, b, target="linux"):
    """The DLSS runtime library beside the program when the build has DLSS; otherwise none is left there."""
    _, runtime, rx = DLSS_FILES[target]
    sdk = e.get("KZ_DLSS_SDK") or ""
    src = os.path.join(sdk, *runtime) if sdk else ""
    want = {n for n in os.listdir(src) if rx.match(n)} if src and os.path.isdir(src) else set()
    if not os.path.isdir(b):
        return
    for n in os.listdir(b):
        if rx.match(n) and n not in want:
            os.remove(os.path.join(b, n))
    for n in sorted(want):
        copy_newer(os.path.join(src, n), os.path.join(b, n))


LINUX_PINNED = ("zig", "cmake-linux", "ninja-linux", "sdl2-src", "ffmpeg-linux", "zlib", "glslang", "vulkan-headers")


def build_linux_pinned(e):
    """KZ1HD with the pinned Linux toolchain (tools/release/toolchain.json, host native): Zig as the compiler for
    x86_64-linux-gnu.2.31 (tools/release/zig/, port/cmake/zig-linux.cmake), the pinned CMake and Ninja, and the
    libraries build_linux_deps.py builds; nothing from the system but Python. The program needs only glibc 2.31 or
    newer, the system's libSDL2-2.0.so.0 and a Vulkan driver; the pinned FFmpeg goes to <build>/lib (links to the
    staged libraries, see place), which tools/play.sh puts on LD_LIBRARY_PATH."""
    root, w, j = e["KZ_ROOT"], e["KZ_WORK"], os.path.join
    b = e.get("KZ_BUILD") or j(w, "build")
    rel = j(root, "tools", "release")
    cache, deps = j(w, "toolchain-cache"), j(w, "linux-deps")
    run([sys.executable, j(rel, "fetch_toolchain.py"), "--only", ",".join(LINUX_PINNED)], e, "null")
    run([sys.executable, j(rel, "build_linux_deps.py"), "--cache", cache, "--prefix", deps], e)
    e["PATH"] = os.pathsep.join([j(cache, "cmake-linux", "bin"), j(cache, "ninja-linux"), e.get("PATH", "")])
    e["KZ_ZIG"] = j(cache, "zig", "zig")
    run(["cmake", "-G", "Ninja", "-S", j(root, "port", "kz1hd"), "-B", b,
         f"-DCMAKE_TOOLCHAIN_FILE={j(root, 'port', 'cmake', 'zig-linux.cmake')}", f"-DKZ_LINUX_DEPS={deps}",
         "-DCMAKE_C_FLAGS=-O1", "-DCMAKE_CXX_FLAGS=-O1", f"-DKZ_MARCH={march(e)}",
         "-DPS3RECOMP_RSX_VULKAN=ON", f"-DPS3RECOMP_VULKAN_INCLUDE_DIR={j(deps, 'include')}",
         f"-DKZ_FFMPEG_INCLUDE_DIR={j(deps, 'include')}", f"-DPython3_EXECUTABLE={sys.executable}",
         # the link-only SDL2 in linux-deps must never be found at run time: no build RPATH
         "-DCMAKE_SKIP_BUILD_RPATH=ON",
         # pkg-config answers with the system's libraries, past the toolchain file's rule that only linux-deps is
         # searched: ps3recomp's Metal shader part took an installed libspirv-cross-c-shared, which Zig cannot link
         "-DCMAKE_DISABLE_FIND_PACKAGE_PkgConfig=ON", *dlss_defs(e), *lift_defs(e)], e, "null")
    ninja(e, b)
    place_dlss(e, b)
    lib = j(b, "lib")
    os.makedirs(lib, exist_ok=True)
    for f in sorted(os.listdir(j(deps, "ffmpeg"))):
        src, dst = j(deps, "ffmpeg", f), j(lib, f)
        if os.path.islink(src):
            if os.path.lexists(dst):
                os.remove(dst)
            os.symlink(os.readlink(src), dst)
        else:
            place(src, dst)
    if e.get("KZ_NO_LINK") != "1":
        print(f"build: {j(b, 'KZ1HD')}", flush=True)


FFMPEG_HEADERS = ("libavcodec", "libavformat", "libavutil", "libswscale", "libswresample")


def copy_newer(src, dst):
    if not os.path.exists(dst) or os.path.getmtime(src) > os.path.getmtime(dst):
        shutil.copy2(src, dst)


def place(src, dst):
    """A library the program loads, beside it: a hard link to the staged file where the file system makes one, else a
    copy (fetch_toolchain.place). Not for the DLSS library, which stays a copy (place_dlss): players swap that file,
    and writing over a link would change the SDK's own file, which fetch_toolchain.py --set checks against its pin."""
    rel = os.path.join(ROOT, "tools", "release")
    if rel not in sys.path:
        sys.path.insert(0, rel)
    import fetch_toolchain   # noqa: E402
    return fetch_toolchain.place(src, dst)


def build_windows(e):
    """KZ1HD.exe with the pinned toolchain (tools/release/toolchain.json): llvm-mingw, SDL2, zlib, glslang, the
    Vulkan headers and FFmpeg's LGPL build, fetched and checked by fetch_toolchain.py, the libraries built and staged
    by build_win_deps.py (both do nothing when that is done). On Windows, CMake and Ninja come from the same cache."""
    root, w, j = e["KZ_ROOT"], e["KZ_WORK"], os.path.join
    b = e.get("KZ_BUILD") or j(w, "build-win")
    defs = lift_defs(e)
    rel = j(root, "tools", "release")
    cache = j(w, "toolchain-cache")
    deps = j(w, "win-deps")
    llvm = "llvm-mingw" if WINDOWS else "llvm-mingw-linux"
    tools = [llvm, "cmake", "ninja"] if WINDOWS else [llvm]
    if WINDOWS:   # the cache's CMake and Ninja, before any on PATH
        e["PATH"] = os.pathsep.join([j(cache, "cmake", "bin"), j(cache, "ninja"), e.get("PATH", "")])
    run([sys.executable, j(rel, "fetch_toolchain.py"), "--only",
         ",".join(tools + ["sdl2", "zlib", "glslang", "vulkan-headers"])], e, "null")
    # FFmpeg (served from this repository's deps-ffmpeg-* release): when it cannot be fetched (offline), the host's
    # headers and no DLLs.
    try:
        run([sys.executable, j(rel, "fetch_toolchain.py"), "--only", "ffmpeg"], e, "null")
    except Fail:
        print("note: FFmpeg's pinned build could not be fetched: the host's headers, no movie DLLs", flush=True)
    run([sys.executable, j(rel, "build_win_deps.py"), "--cache", cache, "--prefix", deps, "--llvm-mingw",
         j(cache, llvm)], e)
    ff = j(deps, "include")
    if not os.path.isfile(j(ff, "libavcodec", "avcodec.h")):
        ff = j(w, "win-headers")
        if not os.path.isdir(j(ff, "libavcodec")):
            if WINDOWS or not os.path.isdir("/usr/include/libavcodec"):
                raise Fail("no FFmpeg headers: fetch the pinned FFmpeg (tools/release/fetch_toolchain.py --only "
                           "ffmpeg; docs/dev/deps-mirror.md)")
            for h in FFMPEG_HEADERS:
                shutil.copytree(j("/usr/include", h), j(ff, h), dirs_exist_ok=True)
    run(["cmake", "-G", "Ninja", "-S", j(root, "port", "kz1hd"), "-B", b,
         f"-DCMAKE_TOOLCHAIN_FILE={j(root, 'port', 'cmake', 'llvm-mingw.cmake')}", f"-DLLVM_MINGW_ROOT={j(cache, llvm)}",
         f"-DKZ_WIN_DEPS={deps}", "-DCMAKE_BUILD_TYPE=Release", f"-DKZ_MARCH={march(e)}", *defs, "-DPS3RECOMP_RSX_VULKAN=ON",
         f"-DPS3RECOMP_VULKAN_INCLUDE_DIR={j(deps, 'include')}", f"-DKZ_FFMPEG_INCLUDE_DIR={ff}",
         # the build's generators (gen_hle_nids.py and ps3recomp's): this Python, the bundled one on Windows,
         # which is neither registered nor on PATH
         f"-DPython3_EXECUTABLE={sys.executable}", *dlss_defs(e, "windows")], e, "null")
    ninja(e, b)
    place_dlss(e, b, "windows")
    # SDL2 and the FFmpeg libraries the movie loader opens (not avdevice or avfilter).
    dll_dir = j(deps, "bin")
    for d in sorted(os.listdir(dll_dir)) if os.path.isdir(dll_dir) else []:
        if d.endswith(".dll") and not d.startswith(("avdevice-", "avfilter-")):
            place(j(dll_dir, d), j(b, d))
    if not any(f.startswith("avcodec-") and f.endswith(".dll") for f in os.listdir(b)):
        print(f"note: no FFmpeg DLLs in {b} (the movies are skipped)", flush=True)
    if e.get("KZ_NO_LINK") != "1":
        print(f"built: {j(b, 'KZ1HD.exe')}", flush=True)


def cmd_build(e, a):
    if a.win or WINDOWS:
        build_windows(e)
    else:
        build_linux(e)


def cmd_env(e, a):
    for k in PATH_VARS:
        print(f"{k}={e[k]}")


# ----------------------------------------------------------------------------------------------------------- main
def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sp = ap.add_subparsers(dest="cmd", required=True)
    for name in ("patch", "lift", "vfs", "data", "env"):
        sp.add_parser(name)
    bp = sp.add_parser("build")
    bp.add_argument("--win", action="store_true", help="the Windows exe, cross-built with the pinned llvm-mingw")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):   # a tool's message in another code page must not stop the step
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")
    e = resolve()
    try:
        {"patch": cmd_patch, "lift": cmd_lift, "vfs": cmd_vfs, "data": cmd_data, "build": cmd_build, "env": cmd_env}[a.cmd](e, a)
    except Fail as err:
        print(f"kzbuild {a.cmd}: {err}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

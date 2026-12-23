#!/usr/bin/env python3
"""The first run: check the player's own files, then patch, lift and build the port on their machine, as one command
with one progress bar, and remember where the files are.

    tools/release/firstrun.py [--game DIR] [--eboot FILE] [--psarc FILE] [--dev-flash DIR]
                              [--dlss accept|decline] [--jobs N] [--root DIR] [--status-file FILE] [--stop-file FILE]
                              [--bar] [--dry-run]
    tools/release/firstrun.py --rpcs3 [DIR] [other options]   (the game from the player's RPCS3)
    tools/release/firstrun.py --disc PATH [other options]     (the game from the disc, no RPCS3 installed)
    tools/release/firstrun.py --copy PATH [--rap FILE] [other options]   (any copy: intake.py says what it is)
    tools/release/firstrun.py --interactive [--rpcs3 DIR] [other options]   (one question: "Where is your game?")
    tools/release/firstrun.py --remove-desktop
    tools/release/firstrun.py --save-paths [--game DIR] [--eboot FILE] ...   (the Windows setup program)
    tools/install.sh                        (the same as --interactive --bar)

After Project Pyrrhus's and Project Helghast's tools/release/firstrun.py (undecuple, MIT): the table of steps with
weights and done-markers, the PROGRESS / RESULT / REASON lines, the status and stop files, the job count from free
memory and the log with the home folder taken out are theirs. The steps are ours: they run this repository's own
tools (tools/check-game-files.py and tools/kzbuild.py's patch, lift, vfs and build, which tools/ps3recomp-patched.sh,
tools/lift.sh, tools/setup-vfs.sh and tools/build.sh run too), so a build made here is the one docs/BUILDING.md
describes. On Windows the same steps build KZ1HD.exe with the pinned toolchain (tools/release/toolchain.json); there
is no venv there (ps3recomp's lifters need only the standard library, CMake and Ninja come with the toolchain).

The paths: each one from its option, else the environment (the KZ_* variables of tools/env.sh), else the last run's
work/paths.env, else the defaults under Game/. Once the check passes they are
written to work/paths.env, which tools/env.sh reads, so tools/play.sh and the other scripts find them without
exports (a variable set in the environment still wins).

--rpcs3 [DIR] (tools/release/rpcs3_import.py): the installed game folder and its data_ps3.psarc.edat
are taken from the player's RPCS3 (DIR, else the usual places), and that RPCS3 decrypts a copy of EBOOT.BIN and of the
.edat into work/prep (checked by SHA-256; the port opens no encrypted file itself since 0.9.0, patch 4023); those
paths are then saved like any others. The disc package's .edat (licence type 3) needs the key the game passes when it
starts: its archive is made in the data step, after the build. A copy of the European disc kept as an installed
folder (dev_hdd0/game/BCES01743) is taken too, with its own data_ps3.psarc read where it is.

--interactive (tools/release/oneq.py): one question, "Where is your game?", answered with a folder, a .pkg or an .iso
(a copy found where the port looks, intake.find, is offered as the answer; "?" lists what to pick for each kind of
copy, "a" is Advanced: decrypted files, or an RPCS3 in another place; --rpcs3 DIR looks there too), then one
confirmation (the edition found, what is downloaded, the space, the time, the PC check's warnings) and Install, then
one bar: the copy made ready by intake.prepare, then every step. A copy the check refuses asks the question again.

--disc PATH (tools/release/rpcs3_disc.py): the Killzone Trilogy disc's folder or its PS3_EXTRA package, with no RPCS3
installed: the official RPCS3, downloaded at a pinned version and SHA-256 into work/toolchain-cache/rpcs3, installs
the package into work/prep/disc and decrypts a copy of its EBOOT.BIN into work/prep; its data_ps3.psarc.edat is
decrypted by the same RPCS3 in the data step, after the build; the paths are saved like --rpcs3's.
A folder copy of the European Killzone disc (BCES-01743) needs no install: only its EBOOT.BIN is decrypted, and its
data_ps3.psarc is used where it is.

--copy PATH [--rap FILE] (tools/release/intake.py): whatever the player points at (an installed game folder, the
Trilogy or European disc's folder or package, a PlayStation Store .pkg with its .rap, a decrypted disc image .iso,
decrypted files) is identified and prepared by its route into work/prep, and the paths are saved like --disc's.

Before --copy, --disc and --rpcs3 the PC check runs (tools/release/precheck.py, pc_check): a failed item stops the run
there with its fix as the REASON (RESULT ok=0 step=precheck), a warning goes to the log. Its GitHub item runs only
when this run downloads the official RPCS3 (docs/PRIVACY.md). A run that resumes (work/paths.env saved earlier) is
not stopped for space: what it already wrote is counted as used.

The steps, each skipped when its marker in work/.firstrun says its inputs have not changed and, for the patch and
the lift, that what it made is still there as it left it (the sources' count and size; since 0.8.2):
  check     tools/check-game-files.py (every run; a missing or different required file stops here, and so does a CPU
            below the x86-64 level the build is made for, which ends --interactive without asking again). Before
            it, an EBOOT.elf that is the tested one but for the SDK version word of a copy signed again for an older
            system software is made into the tested file in work/prep/EBOOT.elf, which is used instead
            (before_check; tools/edition_map.py resigned_eboot). With no data_ps3.psarc given, the archive an
            earlier version prepared in work/edat-cache is checked by SHA-256 and moved to work/prep (legacy_archive)
  venv      work/venv with CMake, Ninja and ps3recomp's Python packages (pip: the one step that downloads; Linux
            with the system's compilers only: not on Windows nor with KZ_LINUX_TOOLCHAIN=pinned)
  patch     work/ps3recomp-patched: ps3recomp at its pinned commit with port/patches (a release folder ships it)
  lift      work/lift: the game's code as C++ (kzbuild.py lift)
  vfs       work/vfs: the folder the game runs from (kzbuild.py vfs; saves and settings there are kept)
  dlss      only when the player accepted NVIDIA's DLSS SDK licence (--dlss accept, or a yes to --interactive's
            question; the choice is kept in work/dlss-choice): the DLSS SDK files fetched from NVIDIA's repository and
            checked (tools/release/fetch_toolchain.py --set dlss-sdk, work/toolchain-cache/dlss-sdk); the compile
            then builds DLSS in and puts its runtime library beside the program. Declined or never answered: no
            download, no DLSS (the PC menu shows it as "(not built)"). On Windows the runtime library is
            nvngx_dlss.dll beside KZ1HD.exe, on the player's machine only. Run again with --dlss accept or
            --dlss decline to change the choice (the Windows setup passes its checkbox's answer)
  compile   work/build/KZ1HD, on Windows work/build-win/KZ1HD.exe (kzbuild.py build; every run: Ninja itself
            skips what is up to date). When the build stamp names another version or patch set than this tree (an
            install over an earlier release), the build folder in work/ is emptied first and everything is
            compiled again: the release files all carry one fixed date, older than the objects an earlier build
            left, so Ninja would take those objects as up to date (outside work/ only CMakeCache.txt is removed)
  data      kzbuild.py data (every run). With the decrypted data_ps3.psarc already there: nothing. For the disc
            package's .edat (licence type 3, the archive still to make): the built game runs once without a window,
            hands the key it passes at start to this step over a pipe (KZ_KLIC_PIPE), and the player's RPCS3 (or the
            disc route's pinned one) decrypts the archive with it into work/prep, checked by SHA-256; the movies are
            then taken out (on Windows RPCS3 runs in a hidden console: console_feed.py)
  stamp     work/build-stamp.json: the version, the patch set and the inputs this build was made from

After a build, --desktop (or a yes to --interactive's question) writes the applications-menu entry
($XDG_DATA_HOME/applications/project-vekta.desktop, icon assets/icon.svg) that starts tools/play.sh from this tree;
--remove-desktop takes it out again (Linux; on Windows the installer makes the shortcuts). --save-paths writes the
paths given (only those; the others keep their saved value) into work/paths.env and stops, without a check: the
setup program keeps the player's answers so, and the build or the first start then finds them.

Output: the steps' own lines, and PROGRESS step=i/n name=.. done=.. total=.. elapsed=s pct=..; at the end
RESULT ok=1|0 step=<the step that stopped it, or -> elapsed=s, with REASON <text> lines before a RESULT ok=0. --bar
prints one console progress bar instead of the raw lines (they still go to the log). The log is
work/logs/firstrun-<time>.log (the last five are kept), with the home folder written as ~. Exit 0 = built, 1 = a step
failed, 2 = bad arguments, 130 = stopped (Ctrl+C or the stop file): the next run resumes at that step.
Standard library only, Python 3.8+.
"""
import argparse
import dataclasses
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
MARKER_DIR = ".firstrun"
PATHS_FILE = "paths.env"
ROOT_LINE = "# root: "   # work/paths.env's record of the port folder it was written in (read_paths_root)
KEEP_LOGS = 5
GIB = 1 << 30
NINJA_RE = re.compile(r"^\[(\d+)/(\d+)\]")
REASON_MAX = 900
STATUS_RESULT_WAIT = 10.0   # seconds Runner.status retries the RESULT line (Windows sharing violations)
DLSS_CHOICE = "dlss-choice"
DLSS_SET = "dlss-sdk"
DLSS_LICENSE_URL = "https://github.com/NVIDIA/DLSS/blob/v310.9.16/LICENSE.txt"
# The player's files: (option, variable, what it is, default under the root); tools/env.sh has the same defaults.
INPUTS = [
    ("game", "KZ_GAME", "the installed game folder (NPUA80856 or NPEA00418: PARAM.SFO, TROPDIR, USRDIR)",
     ("Game", "NPUA80856")),
    ("eboot", "KZ_EBOOT", "the decrypted EBOOT (EBOOT.elf)", ("Game", "EBOOT.elf")),
    ("psarc", "KZ_PSARC", "the decrypted data archive (data_ps3.psarc, made by RPCS3 from the game's "
     "USRDIR/data_ps3.psarc.edat)", ("Game", "data_ps3.psarc")),
]
# What check-game-files.py names each input in its MISSING / WRONG / DIFFERENT lines.
INPUT_OF = {"PARAM.SFO": "game", "TROPHY.TRP": "game", "EBOOT.elf": "eboot",
            "data_ps3.psarc": "psarc"}


def _h16(text):
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def tree_hash(root, rels):
    """One hash of the named files and folders under root (relative path and content), in a fixed order; a missing
    one counts as missing, so adding it changes the hash."""
    h = hashlib.sha256()
    for rel in rels:
        p = os.path.join(root, rel)
        files = [p] if os.path.isfile(p) else sorted(
            os.path.join(d, f) for d, _, fs in os.walk(p) for f in fs) if os.path.isdir(p) else []
        if not files:
            h.update(f"missing {rel}\n".encode())
        for f in files:
            h.update(os.path.relpath(f, root).replace(os.sep, "/").encode() + b"\0")
            with open(f, "rb") as fh:
                h.update(hashlib.sha256(fh.read()).digest())
    return h.hexdigest()[:16]


def file_id(path):
    """A file's identity without reading it: its real path, size and mtime ("" when it is not there). The check step
    hashes the files; this only notices that the player pointed at another one, or replaced it. A folder (the game's)
    is its real path alone: its size and mtime change with any file added beside the game (#213), and what in it the
    steps read is named on its own (PARAM.SFO)."""
    try:
        st = os.stat(path)
        if os.path.isdir(path):
            return os.path.realpath(path)
        return f"{os.path.realpath(path)}:{st.st_size}:{int(st.st_mtime)}"
    except OSError:
        return ""


# ---------------------------------------------------------------------------------------------------------- context
@dataclasses.dataclass
class Ctx:
    root: str
    paths: dict                                  # option name -> path (INPUTS)
    jobs: int = 1
    low_priority: bool = True                    # the steps run at a lower priority (always since #209)
    work: str = ""
    python: str = sys.executable
    dlss: str = ""                               # "accept", "decline" or "" (never answered: no DLSS)
    cache: dict = dataclasses.field(default_factory=dict, repr=False)

    def __post_init__(self):
        self.work = self.work or os.environ.get("KZ_WORK") or os.path.join(self.root, "work")

    def dlss_on(self):
        """DLSS is built in only when the player accepted its licence, and never with the pinned Linux toolchain
        (dlss_unavailable)."""
        return self.dlss == "accept" and not dlss_unavailable()

    def w(self, *rel):
        return os.path.join(self.work, *rel)

    def t(self, *rel):
        return os.path.join(self.root, "tools", *rel)

    def env(self):
        e = dict(os.environ)
        for name, var, _, _ in INPUTS:
            if self.paths.get(name):
                e[var] = self.paths[name]
        e["KZ_WORK"] = self.work
        if self.dlss_on():
            e["KZ_DLSS_SDK"] = self.w("toolchain-cache", DLSS_SET)
        else:
            e.pop("KZ_DLSS_SDK", None)
        e["KZ_JOBS"] = str(self.jobs)
        e["PYTHONUNBUFFERED"] = "1"
        return e

    def part(self, key):
        """The inputs a step's marker depends on, as one hash per kind, computed once a run."""
        if key not in self.cache:
            r = self.root
            if key == "files":
                ids = {n: file_id(self.paths.get(n, "")) for n, *_ in INPUTS}
                ids["sfo"] = file_id(os.path.join(self.paths.get("game", ""), "PARAM.SFO"))
                v = _h16(json.dumps(ids, sort_keys=True))
            elif key == "venv":
                v = tree_hash(r, ["third_party/ps3recomp/requirements.txt"]) + sys.version.split()[0]
            elif key == "patch":
                v = tree_hash(r, ["port/patches", "third_party/ps3recomp.pin", "tools/kzbuild.py"]) + \
                    self.pin()
            elif key == "game":   # "files" without the archive, which the data step makes after the lift
                ids = {n: file_id(self.paths.get(n, "")) for n in ("game", "eboot")}
                ids["sfo"] = file_id(os.path.join(self.paths.get("game", ""), "PARAM.SFO"))
                v = _h16(json.dumps(ids, sort_keys=True))
            elif key == "lift":
                v = tree_hash(r, ["tools/kzbuild.py", "tools/extract_spu_modules.py", "re/function_seeds.txt", "re/eu",
                                  "tools/edition_map.py",
                                  "port/kz1hd/native", "port/kz1hd/native_ppu"])
            elif key == "vfs":
                v = tree_hash(r, ["tools/kzbuild.py", "tools/psarc_ls.py"])
            elif key == "dlss":
                v = _h16(str(self.dlss_on())) + tree_hash(r, ["tools/release/toolchain.json"])
            else:
                raise KeyError(key)
            self.cache[key] = v
        return self.cache[key]

    def pin(self):
        """ps3recomp's commit: the source archive's third_party/ps3recomp.pin, else the submodule's HEAD."""
        try:
            with open(os.path.join(self.root, "third_party", "ps3recomp.pin")) as f:
                return f.read().strip()
        except OSError:
            pass
        try:
            return subprocess.run(["git", "-C", os.path.join(self.root, "third_party", "ps3recomp"), "rev-parse",
                                   "HEAD"], capture_output=True, text=True, check=True).stdout.strip()
        except (OSError, subprocess.CalledProcessError):
            pass
        # a release folder ships the patched tree, not the pin: its .patchset names both (issue #193's "unknown")
        return read_patchset(self.work) or "unknown"

    def fingerprint(self, keys):
        return _h16("|".join(self.part(k) for k in keys))


@dataclasses.dataclass
class Step:
    name: str                                   # short id, also the marker file name
    label: str                                  # what the bar shows
    weight: float                               # share of the whole bar
    commands: object                            # Ctx -> list of argv lists, run in order
    keys: tuple = ()                            # Ctx.part kinds its marker depends on
    always: bool = False                        # run even when its marker says done
    ninja: bool = False                         # "[x/y]" lines are its progress
    after: object = None                        # Ctx -> None, in-process work after the commands
    before: object = None                       # Ctx -> str or None, in-process work before them (what it did)
    outputs: object = None                      # Ctx -> [path]: what it makes; gone or changed, the step runs again


def kzbuild(*args):
    return lambda c: [[c.python, c.t("kzbuild.py"), *args]]


# A step's outputs, as its marker records them: a file by its size, a folder by the number and total size of the
# sources in it (.c, .cpp, .h: the build reads only those, and a Python cache or a log written later does not count).
# Before 0.8.2 a marker named only the inputs, so a lift deleted, cut short or emptied by hand (#209: a build stopped
# for memory, then the folder tidied) was skipped as done and the compile failed with nothing to build.
OUTPUT_EXTS = (".c", ".cpp", ".h")


def output_id(path):
    """[files, bytes] for a folder (its sources), [1, size] for a file, None when it is missing or holds none."""
    if os.path.isfile(path):
        return [1, os.path.getsize(path)]
    n = size = 0
    for d, _, files in os.walk(path):
        for f in files:
            if f.endswith(OUTPUT_EXTS):
                try:
                    size += os.path.getsize(os.path.join(d, f))
                    n += 1
                except OSError:
                    pass
    return [n, size] if n else None


def outputs_of(c, step):
    """{path relative to work: output_id} for the step's outputs; {} for a step with none."""
    return {os.path.relpath(p, c.work).replace(os.sep, "/"): output_id(p) for p in (step.outputs(c) if step.outputs
                                                                                     else [])}


def lift_outputs(c):
    return [c.w("lift", "gen", "eboot_id.h"), c.w("lift", "gen"), c.w("lift", "spu", "spu_workloads.c"),
            c.w("lift", "spu")]


def patch_outputs(c):
    return [c.w("ps3recomp-patched", ".patchset"), c.w("ps3recomp-patched", "libs")]


def vfs_outputs(c):
    """The EBOOT.elf the game is started with (a link to a file that is gone counts as missing). Without it the data
    step has nothing to start and ended with "no game folder at work/vfs yet"."""
    return [c.w("vfs", "PS3_GAME", "USRDIR", "EBOOT.elf")]


def prepatched(c):
    """A release folder: no ps3recomp submodule, the patched tree shipped (tools/release/assemble_payload.py)."""
    return not os.path.isfile(os.path.join(c.root, "third_party", "ps3recomp", "CMakeLists.txt")) and \
        os.path.isfile(c.w("ps3recomp-patched", ".patchset"))


def cmd_patch(c):
    return [] if prepatched(c) else kzbuild("patch")(c)


def play_command(root):
    """What starts the game from this tree: the release folder's launcher (Project Vekta.exe, project-vekta), else
    tools/release/launch.py on Windows and tools/play.sh elsewhere."""
    if os.name == "nt":
        exe = os.path.join(root, "Project Vekta.exe")
        return exe if os.path.isfile(exe) else f"python {os.path.join(root, 'tools', 'release', 'launch.py')}"
    entry = os.path.join(root, "project-vekta")
    return entry if os.path.isfile(entry) else os.path.join(root, "tools", "play.sh")


def cmd_venv(c):
    # Windows and the pinned Linux toolchain bring CMake and Ninja; the lifters need only the standard library
    if os.name == "nt" or os.environ.get("KZ_LINUX_TOOLCHAIN") == "pinned":
        return []
    venv = c.w("venv")
    cmds = [] if os.path.isfile(os.path.join(venv, "bin", "python")) else [[c.python, "-m", "venv", venv]]
    return cmds + [[os.path.join(venv, "bin", "pip"), "install", "--disable-pip-version-check", "-q", "cmake",
                    "ninja", "-r", os.path.join(c.root, "third_party", "ps3recomp", "requirements.txt")]]


DLSS_LINUX_FOLDER = ("NVIDIA DLSS is not available in the Linux release folder (NVIDIA's Linux library is built "
                     "for GCC's C++ library, the folder's pinned toolchain uses LLVM's): this build uses AMD FSR 3.1. "
                     "For DLSS on Linux, build with your system's compilers (tools/install.sh, docs/BUILDING.md).")


def dlss_unavailable(environ=None):
    """True for the Linux release folder's pinned toolchain (KZ_LINUX_TOOLCHAIN=pinned): Zig links libc++, and
    libnvsdk_ngx.a needs libstdc++, so KZ1HD would not link with DLSS. Windows and the system's compilers are fine."""
    environ = os.environ if environ is None else environ
    return os.name != "nt" and environ.get("KZ_LINUX_TOOLCHAIN") == "pinned"


def cmd_dlss(c):
    if not c.dlss_on():
        return []
    return [[c.python, c.t("release", "fetch_toolchain.py"), "--set", DLSS_SET, "--accept-license", "--cache",
             c.w("toolchain-cache")]]


def read_dlss(work):
    try:
        with open(os.path.join(work, DLSS_CHOICE), encoding="utf-8") as f:
            v = f.read().strip()
        return v if v in ("accept", "decline") else ""
    except OSError:
        return ""


def write_dlss(work, choice):
    os.makedirs(work, exist_ok=True)
    with open(os.path.join(work, DLSS_CHOICE), "w", encoding="utf-8", newline="\n") as f:
        f.write(choice + "\n")


def read_patchset(work):
    try:
        with open(os.path.join(work, "ps3recomp-patched", ".patchset")) as f:
            return f.read().strip()
    except OSError:
        return None


def read_stamp(work):
    try:
        with open(os.path.join(work, "build-stamp.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def build_dir(c):
    """The compile step's CMake folder, as kzbuild.py picks it (KZ_BUILD wins)."""
    return os.environ.get("KZ_BUILD") or c.w("build-win" if os.name == "nt" else "build")


def under(path, folder):
    """path relative to folder when it is inside it, else None: outside it, not absolute, or on another drive. On
    Windows os.path.relpath raises ValueError for two drives (issue #193: the saved game folder in RPCS3's folder on
    D:, the port moved from C:, and the first run stopped before its first status line)."""
    if not (path and folder and os.path.isabs(path) and os.path.isabs(folder)):
        return None
    try:
        rel = os.path.relpath(path, folder)
    except ValueError:
        return None
    if rel in (os.curdir, os.pardir) or rel.startswith(os.pardir + os.sep) or os.path.isabs(rel):
        return None
    return rel


def same_dir(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def moved_from(c):
    """The port folder this one was moved or renamed from, else "": the folder the build folder's CMake cache was
    made in (CMake refuses such a cache, and Ninja would make the old folders again), else the folder work/paths.env
    was written in (# root, from 0.8.1; it is there when the build folder is not). After Project Helghast's
    root_moved (undecuple, MIT); written here."""
    home = ""
    try:
        with open(os.path.join(build_dir(c), "CMakeCache.txt"), encoding="utf-8", errors="replace") as f:
            home = next((ln.split("=", 1)[1].strip() for ln in f if ln.startswith("CMAKE_HOME_DIRECTORY:")), "")
    except OSError:
        pass
    if home:
        if same_dir(home, os.path.join(c.root, "port", "kz1hd")):
            return ""
        tail = os.path.normcase(os.path.normpath(home)).replace("\\", "/")
        return os.path.dirname(os.path.dirname(os.path.normpath(home))) if tail.endswith("/port/kz1hd") else home
    saved = read_paths_root(c.work)
    return saved if saved and not same_dir(saved, c.root) else ""


# Where the saved paths point inside the port folder: the defaults (INPUTS, under Game/) and the RPCS3 and disc
# routes' copies (work/prep, work/disc). A saved path that is gone and ends in one of these is looked for at the same
# place in this folder, also with no record of the old one (paths.env of 0.8.0 and earlier, build folder deleted).
OWN_FOLDERS = ("Game", "work")


def own_tail(path):
    """The part of path from its last Game or work folder on (case ignored on Windows), else None."""
    parts = re.split(r"[\\/]+", path)
    want = {os.path.normcase(f) for f in OWN_FOLDERS}
    for i in range(len(parts) - 2, 0, -1):
        if os.path.normcase(parts[i]) in want:
            return os.path.join(*parts[i:])
    return None


def heal_moved_paths(c):
    """After a move, the saved paths that are gone and pointed inside the old port folder (or at its Game/ or work/,
    see OWN_FOLDERS) are pointed at the same place in this one, when that is there. A path given as an option or in
    the environment is the player's and stays. Never raises: it runs before the first status line. Returns the old
    folder (or "moved" when only the tails gave it away), else ""."""
    try:
        old = moved_from(c)
        if old and old.endswith(os.path.join("port", "kz1hd")):
            return ""
        saved, changed = read_paths(c.work), False
        for name, p in saved.items():
            if os.path.exists(p):
                continue
            rel = under(p, old) if old else None
            rel = rel or own_tail(p)
            if not rel or not os.path.exists(os.path.join(c.root, rel)):
                continue
            new = os.path.join(c.root, rel)
            if same_dir(c.paths.get(name, ""), p):   # the run was going to use the stale saved path
                c.paths[name] = new
            saved[name] = new
            changed = True
        if changed:
            write_paths(c.work, saved, c.root)
            return old or "moved"
        return old
    except Exception as e:   # noqa: BLE001  (a surprise here must not stop the build before its status)
        print(f"firstrun: the saved paths were not checked for a moved folder ({type(e).__name__}: {e})",
              file=sys.stderr)
        return ""


def edition_map():
    """tools/edition_map.py (one folder up: each edition's sizes and hashes, and the re-signed copies)."""
    tools = os.path.dirname(HERE)
    if tools not in sys.path:
        sys.path.insert(1, tools)
    import edition_map as m   # noqa: E402
    return m


def before_check(c):
    """An EBOOT.elf the player gave that is the tested one but for the SDK version word of a copy signed again for an
    older system software (edition_map.resigned_eboot): the tested file is made from it in work/prep/EBOOT.elf and
    used instead, so the check, the lift and the game all get the file the port was made from. The player's file is
    only read. The RPCS3 and disc routes do the same when RPCS3 has made the file (rpcs3_import.decrypt). Never
    raises: any other file is left for the check to name. Also takes an earlier version's prepared archive
    (legacy_archive)."""
    said = [s for s in (legacy_archive(c), resigned_eboot(c)) if s]
    return ". ".join(said) or None


def legacy_archive(c):
    """Up to 0.8.x the port decrypted the game's data_ps3.psarc.edat itself into work/edat-cache, checked it by SHA-256
    and named the result in work/edat-cache/data_ps3.psarc.ok (the `data` step). Since 0.9.0 the port opens no
    encrypted file (patch 4023): when no data_ps3.psarc is given, that plaintext, checked again by size and SHA-256
    against the game's edition, is moved to work/prep/data_ps3.psarc and used, so an upgrade decrypts nothing again.
    Never raises: anything else is left for the check to name."""
    if os.path.isfile(c.paths.get("psarc", "")):
        return None
    try:
        with open(c.w("edat-cache", "data_ps3.psarc.ok"), encoding="utf-8") as f:
            dec = f.read().strip()
        m = edition_map()
        title = m.sfo_title(os.path.join(c.paths.get("game", ""), "PARAM.SFO"))
        size, digest = m.EDITIONS[m.edition_of(title) if title else "US"]["psarc"]
        if not os.path.isfile(dec) or os.path.getsize(dec) != size:
            return None
        h = hashlib.sha256()
        with open(dec, "rb") as f:
            for block in iter(lambda: f.read(1 << 22), b""):
                h.update(block)
        if h.hexdigest() != digest:
            return None
        dst = c.w("prep", "data_ps3.psarc")
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        os.replace(dec, dst)
    except (OSError, ValueError, KeyError):
        return None
    c.paths["psarc"] = dst
    c.cache.pop("files", None)
    return f"data_ps3.psarc: the archive an earlier version prepared ({dec}) was checked and moved to {dst}"


def resigned_eboot(c):
    try:
        m = edition_map()
        src = c.paths.get("eboot", "")
        title = m.sfo_title(os.path.join(c.paths.get("game", ""), "PARAM.SFO"))
        size, digest = m.EDITIONS[m.edition_of(title) if title else "US"]["eboot"]
        dst = c.w("prep", "EBOOT.elf")
        word = m.resigned_eboot(src, size, digest, dst=dst) if os.path.isfile(src) else None
    except (OSError, ValueError, KeyError):
        return None
    if word is None:
        return None
    c.paths["eboot"] = dst
    c.cache.pop("files", None)   # the steps' markers follow the file that is used
    c.cache.pop("game", None)
    return f"EBOOT.elf: {src} is {m.resigned_note(word)}. The tested file was made from it in {dst} and is used instead"


def before_compile(c):
    """A CMake folder left by another version or patch set (an install over an earlier release, the stamp of the
    build it holds says which) is emptied, so nothing that version compiled, configured or cached carries over. A
    folder without a stamp is treated the same. Removing only the cache is not enough: the setup program and the
    release archives give every source file the same fixed date (2026-01-01, for the same bytes from the same
    commit), older than any object a build made, so Ninja kept the earlier version's objects and the link failed
    on functions the new sources call (0.3.1 to 0.4.0, issue #18). A build folder outside work/ (KZ_BUILD set by
    hand) only loses its cache."""
    bdir = build_dir(c)
    cache = os.path.join(bdir, "CMakeCache.txt")
    if not os.path.isfile(cache):
        return None
    inside = os.path.normcase(os.path.abspath(bdir)).startswith(os.path.normcase(os.path.abspath(c.work)) + os.sep)
    old_root = moved_from(c)
    if old_root:
        if inside:
            shutil.rmtree(bdir)
        else:
            os.remove(cache)
        return f"a fresh build: the port folder was moved or renamed (it was {old_root})"
    stamp = read_stamp(c.work) or {}
    want = {"version": read_version(c.root), "patchset": read_patchset(c.work)}
    old = {k: stamp.get(k) for k in want}
    if old == want:
        return None
    if inside:
        shutil.rmtree(bdir)
        return f"a clean build: the build folder was made from {old}, this tree is {want}"
    os.remove(cache)
    return f"a fresh CMake configuration: the build folder was made from {old}, this tree is {want}"


def after_stamp(c):
    stamp = {"version": read_version(c.root), "built": datetime.datetime.now().isoformat(timespec="seconds"),
             "inputs": {k: c.part(k) for k in ("files", "patch", "lift", "vfs")}, "dlss": c.dlss_on()}
    patchset = read_patchset(c.work)
    if patchset is not None:
        stamp["patchset"] = patchset
    with open(c.w("build-stamp.json"), "w", encoding="utf-8") as f:
        json.dump(stamp, f, indent=2)
        f.write("\n")


# Weights from the maintainer's run of a fresh v0.1.0 folder (2026-10-31, 16 threads): check 3 s, patch ~10 s,
# lift 37 s, vfs 30 s, compile 109 s; the venv's pip about 15 s.
STEPS = [
    Step("check", "Checking your game files", 2,
         lambda c: [[c.python, c.t("check-game-files.py"), "--root", c.root, "--work", c.work]], always=True,
         before=before_check),
    Step("venv", "Installing the build tools", 6, cmd_venv, keys=("venv",)),
    Step("patch", "Patching ps3recomp", 5, cmd_patch, keys=("patch",), outputs=patch_outputs),
    Step("lift", "Translating the game's code", 20, kzbuild("lift"), keys=("game", "patch", "lift"),
         outputs=lift_outputs),
    Step("vfs", "Preparing the game folder", 15, kzbuild("vfs"), keys=("files", "vfs"),
         outputs=vfs_outputs),
    Step("dlss", "Downloading NVIDIA DLSS", 3, cmd_dlss, keys=("dlss",), always=True),
    Step("compile", "Compiling", 51, kzbuild("build"), always=True, ninja=True, before=before_compile),
    # Nothing when the archive came decrypted; for the disc package's, the game's key and RPCS3 (kzbuild.py data). The
    # archive it makes changes the files' identity: the stamp takes the new one.
    Step("data", "Preparing the game's data", 8, kzbuild("data"), always=True,
         after=lambda c: c.cache.pop("files", None)),
    Step("stamp", "Finishing", 1, lambda c: [], always=True, after=after_stamp),
]


def read_version(root):
    try:
        with open(os.path.join(root, "VERSION")) as f:
            return f.read().strip()
    except OSError:
        return "unknown"


# ----------------------------------------------------------------------------------------------------- helpers
def available_ram():
    """Available memory in bytes (/proc/meminfo; GlobalMemoryStatusEx on Windows), or None."""
    if os.name == "nt":
        try:
            import ctypes

            class MemStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + \
                           [(n, ctypes.c_ulonglong) for n in ("total", "avail", "tpage", "apage", "tvirt", "avirt",
                                                              "aext")]
            st = MemStatus()
            st.dwLength = ctypes.sizeof(MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                return int(st.avail)
        except (OSError, AttributeError, ValueError):
            pass
        return None
    try:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemAvailable:"):
                    return int(line.split()[1]) * 1024
    except (OSError, ValueError):
        pass
    return None


JOB_MEMORY = 3 * GIB // 2     # one compile job's budget (below)
JOB_RESERVE = 4 * GIB         # left to the system and the desktop while the build runs


def physical_cores():
    """The CPU's physical cores (SMT siblings counted once), or None when the system does not say: Linux
    /sys/devices/system/cpu/cpu*/topology, Windows GetLogicalProcessorInformationEx (RelationProcessorCore)."""
    if os.name == "nt":
        try:
            import ctypes
            k = ctypes.windll.kernel32
            n = ctypes.c_ulong(0)
            k.GetLogicalProcessorInformationEx(0, None, ctypes.byref(n))   # RelationProcessorCore: asks the size
            if not n.value:
                return None
            buf = ctypes.create_string_buffer(n.value)
            if not k.GetLogicalProcessorInformationEx(0, buf, ctypes.byref(n)):
                return None
            count, off = 0, 0
            while off < n.value:   # SYSTEM_LOGICAL_PROCESSOR_INFORMATION_EX: Relationship (4 bytes), Size (4 bytes)
                size = int.from_bytes(buf.raw[off + 4:off + 8], "little")
                if size <= 0:
                    break
                count += 1
                off += size
            return count or None
        except (OSError, AttributeError, ValueError):
            return None
    cores = set()
    base = "/sys/devices/system/cpu"
    try:
        for d in os.listdir(base):
            if not re.fullmatch(r"cpu\d+", d):
                continue
            t = os.path.join(base, d, "topology")
            try:
                with open(os.path.join(t, "core_id")) as f:
                    core = f.read().strip()
                with open(os.path.join(t, "physical_package_id")) as f:
                    pkg = f.read().strip()
            except OSError:
                continue
            cores.add((pkg, core))
    except OSError:
        return None
    return len(cores) or None


def jobs_for(avail, cores=None):
    """Compile and lift jobs: (available - JOB_RESERVE) / JOB_MEMORY, 1..min(physical cores, 16).
    The budget is measured, not guessed (VADER, 2026-12-05, one file at a time): the lifted ppu_recomp_*.cpp peak at
    0.9-1.1 GiB each with every compiler the port ships (llvm-mingw, the pinned Zig with -g0) or the system clang;
    1.5 GiB leaves headroom. The old rule, (available - 3 GiB) / 1 GiB up to every logical thread, gave a Steam Deck
    six jobs, and at 3 GiB each (Zig's debug info, before -g0) it ran out of memory and nearly froze (#209). Physical
    cores only: SMT threads add little to a compile and the PC stays usable (Gustavo, 2026-12-05). cores: the physical
    core count (default physical_cores(), else the logical count)."""
    cores = cores or physical_cores() or os.cpu_count() or 1
    if not avail:
        return max(1, min(cores, 4))
    return max(1, min(cores, 16, int((avail - JOB_RESERVE) // JOB_MEMORY)))


def env_jobs(environ=None):
    """KZ_JOBS from the environment (a whole number, 1 or more), else None: a player whose PC cannot take every core
    compiling (heat, power supply) caps the jobs for any way the build is started, a launcher's included."""
    v = (os.environ if environ is None else environ).get("KZ_JOBS", "").strip()
    return int(v) if v.isdigit() and int(v) >= 1 else None


def priority_kw(low):
    """subprocess.Popen arguments for a lower priority (POSIX nice 10, Windows below normal), else none."""
    if not low:
        return {}
    if os.name == "nt":
        return {"creationflags": 0x00004000}   # BELOW_NORMAL_PRIORITY_CLASS
    return {"preexec_fn": lambda: os.nice(10)}


# Left in work/ after a build and never read again by a later one: the toolchain's downloaded archives (each unpacked
# tree is kept, and fetch_toolchain.py only downloads again when the tree is gone) and the Windows libraries' build
# folder (build_win_deps.py keeps what it installs in work/win-deps).
CLEANUP = (("toolchain-cache", "downloads"), ("win-deps-build",))


def cleanup(work):
    """--cleanup: removes CLEANUP's folders under work; returns the bytes freed."""
    freed = 0
    for rel in CLEANUP:
        p = os.path.join(work, *rel)
        for d, _, files in os.walk(p):
            for f in files:
                try:
                    freed += os.path.getsize(os.path.join(d, f))
                except OSError:
                    pass
        shutil.rmtree(p, ignore_errors=True)
    return freed


def redactor(home=None, windows=None):
    """The home folder becomes ~ in the log (a log is meant to be attached to an issue). Either slash counts as a
    separator (CMake, Ninja and the game write C:/Users/<name> on Windows too), and on Windows the drive also matches
    CMake's mangled form (C_/Users/<name>) and the case is ignored."""
    windows = os.name == "nt" if windows is None else windows
    home = (home or os.path.expanduser("~")).rstrip("/\\")
    if len(home) <= 1:
        return lambda s: s
    parts = [re.escape(p) for p in re.split(r"[/\\]+", home)]
    if windows and re.fullmatch(r"[A-Za-z]:", parts[0].replace("\\", "")):
        parts[0] = parts[0][0] + "[:_]"
    rx = re.compile(r"[/\\]+".join(parts) + r"(?=[/\\]|\b|$)", re.I if windows else 0)
    return lambda s: rx.sub("~", s)


class Log:
    def __init__(self, path, redact):
        self.path, self.redact = path, redact
        os.makedirs(os.path.dirname(path), exist_ok=True)
        self.f = open(path, "w", encoding="utf-8", newline="\n")
        self.write(f"# started {datetime.datetime.now().isoformat(timespec='seconds')}")

    def write(self, line):
        self.f.write(self.redact(line.rstrip("\r\n")) + "\n")
        self.f.flush()

    def close(self):
        self.f.close()


def new_log(c, redact):
    d = c.w("logs")
    os.makedirs(d, exist_ok=True)
    old = sorted(n for n in os.listdir(d) if n.startswith("firstrun-") and n.endswith(".log"))
    for n in old[:max(0, len(old) - (KEEP_LOGS - 1))]:
        os.remove(os.path.join(d, n))
    return Log(os.path.join(d, f"firstrun-{datetime.datetime.now():%Y%m%d-%H%M%S}.log"), redact)


def marker_path(c, i, step):
    return c.w(MARKER_DIR, f"{i + 1:02d}-{step.name}.done")


def is_done(c, i, step):
    """The marker names these inputs, and the step's outputs are all there as the marker recorded them (a marker
    from before 0.8.2 records none: then they need only be there)."""
    try:
        with open(marker_path(c, i, step), encoding="utf-8") as f:
            m = json.load(f)
    except (OSError, ValueError):
        return False
    if not isinstance(m, dict) or m.get("inputs") != c.fingerprint(step.keys):
        return False
    now = outputs_of(c, step)
    if any(v is None for v in now.values()):
        return False
    was = m.get("outputs")
    return was is None or was == now


def mark_done(c, i, step, secs):
    p = marker_path(c, i, step)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    done = {"inputs": c.fingerprint(step.keys), "seconds": round(secs, 1)}
    if step.outputs:
        done["outputs"] = outputs_of(c, step)
    with open(p, "w", encoding="utf-8") as f:
        json.dump(done, f)


# -------------------------------------------------------------------------------------------- the saved paths
def read_paths(work):
    """The last run's work/paths.env as {option: path}; {} when there is none."""
    out = {}
    try:
        with open(os.path.join(work, PATHS_FILE), encoding="utf-8") as f:
            for line in f:
                m = re.match(r'^: "\$\{(\w+):=(.*)\}"$', line.strip())
                if m:
                    name = next((n for n, var, *_ in INPUTS if var == m.group(1)), None)
                    if name:
                        out[name] = m.group(2).replace('\\"', '"').replace("\\$", "$").replace("\\`", "`") \
                                              .replace("\\\\", "\\")
    except OSError:
        pass
    return out


def read_paths_root(work):
    """The port folder work/paths.env was written in (its # root line, from 0.8.1), else ""."""
    try:
        with open(os.path.join(work, PATHS_FILE), encoding="utf-8") as f:
            for line in f:
                if line.startswith(ROOT_LINE):
                    return line[len(ROOT_LINE):].strip()
    except OSError:
        pass
    return ""


def write_paths(work, paths, root=None):
    """work/paths.env for tools/env.sh: `: "${KZ_GAME:=...}"` keeps a value already set in the environment. root (the
    port folder) is kept as a comment: after a move, heal_moved_paths finds the saved paths that pointed inside it."""
    esc = lambda p: re.sub(r'([\\"$`])', r"\\\1", p)  # noqa: E731
    root = root or read_paths_root(work)
    lines = ["# Written by tools/release/firstrun.py: where your files are. tools/env.sh reads it; a variable set",
             "# in the environment wins. Run tools/install.sh again to change them, or edit this file."]
    if root:
        lines.append(ROOT_LINE + os.path.abspath(root))
    lines += [f': "${{{var}:={esc(paths[n])}}}"' for n, var, *_ in INPUTS if paths.get(n)]
    os.makedirs(work, exist_ok=True)
    tmp = os.path.join(work, PATHS_FILE + ".tmp")
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, os.path.join(work, PATHS_FILE))


def resolve_paths(root, work, given):
    """{option: path}: the option, else the environment, else work/paths.env, else the default."""
    saved = read_paths(work)
    out = {}
    for name, var, _, default in INPUTS:
        p = given.get(name) or os.environ.get(var) or saved.get(name) or os.path.join(root, *default)
        out[name] = os.path.abspath(os.path.expanduser(p))
    return out


# ------------------------------------------------------------------------------------------------------ runner
class Cancelled(Exception):
    pass


class Bar:
    """--bar: one console line that redraws, the step's label and the whole build's percentage."""
    def __init__(self, out):
        self.out, self.last = out, ""

    def show(self, pct, label):
        n = int(pct / 100 * 30)
        line = f"\r[{'#' * n}{'.' * (30 - n)}] {pct:5.1f}%  {label[:40]:<40}"
        if line != self.last:
            self.out.write(line)
            self.out.flush()
            self.last = line

    def end(self):
        if self.last:
            self.out.write("\n")
            self.out.flush()


class Runner:
    def __init__(self, ctx, steps, log, out=sys.stdout, status_file=None, bar=False, quiet=False):
        self.ctx, self.steps, self.log, self.out = ctx, steps, log, out
        self.status_file, self.status_head = status_file, ""
        self.bar = Bar(out) if bar else None
        self.quiet = quiet   # the steps' own lines only: no PROGRESS / RESULT lines on the console
        self.reasons, self.fail_inputs = [], set()
        self.cpu_failed = False   # the check's CPU line failed: no file the player gives fixes it
        self.t0 = time.monotonic()
        tot = sum(s.weight for s in steps) or 1.0
        self.frac = [s.weight / tot for s in steps]
        self.proc, self.stop_requested = None, False

    def note(self, event, **kw):
        """One line of the local install record (install_record.py: no paths, no names); never stops the build."""
        try:
            if HERE not in sys.path:
                sys.path.insert(0, HERE)
            import install_record
            install_record.note(self.ctx, event, **kw)
        except Exception:   # noqa: BLE001
            pass

    def watch_stop(self, path, poll=0.25):
        def loop():
            while not os.path.exists(path):
                time.sleep(poll)
            self.stop_requested = True
            self.stop_child()
        threading.Thread(target=loop, name="stop-file", daemon=True).start()

    def emit(self, line, to_log=True, show=True):
        if show and not self.bar and not (self.quiet and line.startswith(("PROGRESS ", "RESULT ", "LOG "))):
            print(line, file=self.out, flush=True)
        if to_log and self.log:
            self.log.write(line)
        if self.status_file and line.startswith(("LOG ", "PROGRESS ", "RESULT ")):
            self.status(line)

    def status(self, line):
        if line.startswith("LOG "):
            self.status_head = line
        tmp = self.status_file + ".tmp"
        tail = "".join(f"REASON {r}\n" for r in self.reasons) if line.startswith("RESULT ok=0") else ""
        # On Windows the replace fails while the setup has the status file open (it reads it every 250 ms). A lost
        # PROGRESS line is harmless, a lost RESULT line left the setup's build page waiting for ever (issue #193:
        # data, stamp and RESULT came within a millisecond, all during one read). So retry: briefly for PROGRESS,
        # up to STATUS_RESULT_WAIT seconds for the RESULT line.
        deadline = time.monotonic() + (STATUS_RESULT_WAIT if line.startswith("RESULT ") else 0.5)
        while True:
            try:
                with open(tmp, "w", encoding="utf-8") as f:
                    f.write(self.status_head + "\n" + (line if line != self.status_head else "") + "\n" + tail)
                os.replace(tmp, self.status_file)
                return True
            except OSError:
                if time.monotonic() >= deadline:
                    return False
                time.sleep(0.05)

    def progress(self, i, done, total):
        part = (done / total) if total else 0.0
        pct = 100.0 * (sum(self.frac[:i]) + self.frac[i] * min(1.0, part))
        self.emit(f"PROGRESS step={i + 1}/{len(self.steps)} name={self.steps[i].name} done={done} total={total} "
                  f"elapsed={int(time.monotonic() - self.t0)} pct={pct:.1f}")
        if self.bar:
            self.bar.show(pct, self.steps[i].label)

    def run_cmd(self, i, argv):
        step = self.steps[i]
        self.log.write(f"$ {shlex.join(argv) if hasattr(shlex, 'join') else ' '.join(argv)}")
        t = time.monotonic()
        captured = []
        try:
            self.proc = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                         encoding="utf-8", errors="replace", bufsize=1, env=self.ctx.env(),
                                         cwd=self.ctx.root, **priority_kw(self.ctx.low_priority))
        except OSError as e:
            self.emit(f"cannot start {argv[0]}: {e}")
            return 127, [str(e)]
        try:
            for line in self.proc.stdout:
                line = line.rstrip("\r\n")
                captured.append(line)
                self.emit(line)
                m = NINJA_RE.match(line) if step.ninja else None
                if m:
                    self.progress(i, int(m.group(1)), int(m.group(2)))
            rc = self.proc.wait()
            if self.stop_requested:
                raise Cancelled()
        except KeyboardInterrupt:
            self.stop_child()
            raise Cancelled()
        finally:
            self.proc = None
        self.log.write(f"# exit {rc} after {time.monotonic() - t:.1f} s")
        return rc, captured

    def stop_child(self):
        p = self.proc
        if p and p.poll() is None:
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()

    def run(self):
        c, n = self.ctx, len(self.steps)
        try:
            for i, step in enumerate(self.steps):
                if self.stop_requested:
                    raise Cancelled()
                if not step.always and is_done(c, i, step):
                    self.log.write(f"## step {i + 1}/{n} {step.name}: done earlier, skipped")
                    self.progress(i, 1, 1)
                    continue
                self.log.write(f"## step {i + 1}/{n} {step.name}: {step.label}")
                self.note("start", step=step.name)
                t = time.monotonic()
                did = step.before(c) if step.before else None
                if did:
                    self.emit(did)
                cmds = step.commands(c)
                self.progress(i, 0, len(cmds) or 1)
                for k, argv in enumerate(cmds):
                    rc, out = self.run_cmd(i, argv)
                    if rc != 0:
                        self.emit(f"step {step.name} failed: exit {rc}")
                        self.note("fail", step=step.name, exit=rc)
                        return self.failed(step.name, *self.why_failed(step, out, rc))
                    if not step.ninja:
                        self.progress(i, k + 1, len(cmds))
                if step.after:
                    step.after(c)
                if step.name == "check":
                    write_paths(c.work, c.paths, getattr(c, "root", None))
                self.progress(i, 1, 1)
                self.log.write(f"## step {step.name} done in {time.monotonic() - t:.1f} s")
                mark_done(c, i, step, time.monotonic() - t)
                self.note("done", step=step.name, secs=time.monotonic() - t)
            return self.result(True, "-")
        except (Cancelled, KeyboardInterrupt):
            self.stop_child()
            self.log.write("## stopped: the running step left no marker, the next run resumes there")
            self.result(False, "cancelled")
            return 130

    def why_failed(self, step, out, rc):
        """The check: one reason per file it found missing or different (and which inputs those are); another step:
        its last error line, else its last line."""
        if step.name == "check":
            fails = [ln for ln in out if re.match(r"^(MISSING|WRONG|DIFFERENT|FAIL)\s", ln)]
            for ln in fails:
                label = ln.split()[1].rstrip(":")   # "WRONG    EBOOT.elf: <path>: ..." names it with a colon
                if label in INPUT_OF:
                    self.fail_inputs.add(INPUT_OF[label])
                self.cpu_failed |= label == "CPU"
            if fails:
                return [" ".join(ln.split()) for ln in fails]
        lines = [ln.strip() for ln in out if ln.strip()]
        last = next((ln for ln in reversed(lines) if re.search(r"\b(error|no |FAILED)\b", ln, re.I)),
                    lines[-1] if lines else "")
        return [f'the step "{step.label}" failed (exit {rc})' + (f": {last[:REASON_MAX]}" if last else "")]

    def failed(self, step, *reasons):
        self.reasons = [" ".join(str(r).split())[:REASON_MAX] for r in reasons if str(r).strip()]
        for r in self.reasons:
            self.log.write(r)
            self.emit(f"REASON {r}", to_log=False)
        return self.result(False, step)

    def result(self, ok, step):
        if self.bar:
            self.bar.end()
        self.emit(f"RESULT ok={int(ok)} step={step} elapsed={int(time.monotonic() - self.t0)}")
        self.note("end", ok=ok, step=None if ok else step, secs=time.monotonic() - self.t0,
                  exit=0 if ok else 130 if step == "cancelled" else 1)
        return 0 if ok else 1


def dry_run(c, steps, out=sys.stdout):
    print(f"firstrun (dry run): {c.root}, work {c.work}, {c.jobs} jobs, DLSS {'on' if c.dlss_on() else 'off'}", file=out)
    for name, var, what, _ in INPUTS:
        print(f"  {var:<14} {c.paths.get(name, '')}" + ("" if os.path.exists(c.paths.get(name, "")) else
                                                         "   (not there)"), file=out)
    for i, s in enumerate(steps):
        state = "every run" if s.always else ("done" if is_done(c, i, s) else "to do")
        print(f"{i + 1}. {s.name:<8} {state:<9} {s.label}", file=out)
        for argv in s.commands(c):
            print(f"     $ {' '.join(argv)}", file=out)
    return 0


# ------------------------------------------------------------------------------------------------- interactive
# ------------------------------------------------------------------------------------------- the menu entry
DESKTOP_NAME = "project-vekta.desktop"


def desktop_path():
    """The applications-menu entry: $XDG_DATA_HOME/applications (default ~/.local/share/applications)."""
    data = os.environ.get("XDG_DATA_HOME") or os.path.join(os.path.expanduser("~"), ".local", "share")
    return os.path.join(data, "applications", DESKTOP_NAME)


def desktop_entry(root):
    """A freedesktop.org entry that starts the game from this tree (play_command: project-vekta in a release folder,
    else tools/play.sh), with assets/icon.svg as its icon."""
    q = lambda p: '"' + re.sub(r'([\\"`$])', r"\\\\\1", p) + '"'  # noqa: E731 (Exec quoting, then the escape layer)
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.5",
        "Name=Project Vekta",
        "GenericName=Killzone HD (PC port)",
        "Comment=Plays the PC port of Killzone HD built from your own game",
        f"Exec={q(play_command(root))}",
        f"Path={root}",
        f"Icon={os.path.join(root, 'assets', 'icon.svg')}",
        "Terminal=false",
        "Categories=Game;ActionGame;",
        "StartupNotify=true",
        "StartupWMClass=project-vekta",   # the game window's class / app id (main.cpp, ps3recomp patch 2081)
        "",
    ])


def install_desktop(root):
    p = desktop_path()
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as f:
        f.write(desktop_entry(root))
    return p


def remove_desktop():
    p = desktop_path()
    if os.path.exists(p):
        os.remove(p)
        return p
    return None


NOTICE = """Project Vekta {version}: first run
This builds the game on this PC from your own copy. Your files are only read, never changed."""


def rpcs3_import():
    """tools/release/rpcs3_import.py (beside this file; the tests replace this function with a stand-in)."""
    import rpcs3_import as m   # noqa: E402
    return m


def use_rpcs3(c, hint=None, say=print, step=None):
    """--rpcs3: the paths from the player's RPCS3 and its decrypted copies (rpcs3_import.prepare); saved in
    work/paths.env. Returns [] when done, else the problems' texts."""
    r = rpcs3_import().prepare(c.work, hint or None, log=say, step=step)
    if r["status"] != "ok":
        return [p["text"] for p in r["problems"]]
    c.paths.update(game=r["game"], eboot=r["eboot"])
    # RPCS3 opened the game's .edat into work/prep; the European disc's game kept as an installed folder: its own
    # data_ps3.psarc, read where it is
    c.paths["psarc"] = r["psarc"]
    write_paths(c.work, c.paths, getattr(c, "root", None))
    in_prep = r.get("psarc") and same_dir(os.path.dirname(r["psarc"]), os.path.dirname(r["eboot"]))
    made = "EBOOT.elf and data_ps3.psarc" if in_prep and not r.get("pending") else "EBOOT.elf"
    say(f"From RPCS3: the game in {r['game']}; {made} made by "
        f"your RPCS3 in {os.path.dirname(r['eboot'])}"
        + ("; data_ps3.psarc is made after the build, with the key the game passes" if r.get("pending") else ""))
    return []


def rpcs3_disc():
    """tools/release/rpcs3_disc.py (beside this file; the tests replace this function with a stand-in)."""
    import rpcs3_disc as m   # noqa: E402
    return m


def use_disc(c, disc, say=print, step=None):
    """--disc: the game installed from the player's disc by the pinned official RPCS3 and its decrypted EBOOT and data
    archive (rpcs3_disc.prepare); saved in work/paths.env. Returns [] when done, else the problems' texts."""
    r = rpcs3_disc().prepare(c.work, disc, log=say, step=step)
    if r["status"] != "ok":
        return [p["text"] for p in r["problems"]]
    c.paths.update(game=r["game"], eboot=r["eboot"])
    c.paths["psarc"] = r["psarc"]   # RPCS3's copy in work/prep, or the European disc's data_ps3.psarc where it is
    write_paths(c.work, c.paths, getattr(c, "root", None))
    say(f"From the disc: the game {'in' if r.get('psarc') else 'installed in'} {r['game']}; EBOOT.elf made in "
        f"{os.path.dirname(r['eboot'])}"
        + ("; data_ps3.psarc is made after the build, with the key the game passes" if r.get("pending") else ""))
    return []


def intake():
    """tools/release/intake.py (beside this file; the tests replace this function with a stand-in)."""
    import intake as m   # noqa: E402
    return m


def precheck():
    """tools/release/precheck.py (beside this file; the tests replace this function), or None."""
    try:
        import precheck as m   # noqa: E402
    except ImportError:
        return None
    return m


def pc_check(c, a, note=None):
    """The PC check before the routes of --copy, --disc and --rpcs3 (they used to start with none): [the REASON
    texts of the failed items] (the run stops), warnings written by note (the log). The copy's own bytes come from
    intake.identify (need_bytes), and GitHub is asked only when this run downloads the official RPCS3 (need_rpcs3 and
    not yet in work/)."""
    note = note or (lambda line: None)
    m = precheck()
    if m is None:
        return []
    path = a.copy or a.disc or a.rpcs3 or None
    game = need = None
    online = False
    if path:
        try:
            ident = intake().identify(path, rap=a.rap if a.copy else None, work=c.work)
        except Exception:   # noqa: BLE001  (the route says what is wrong with the copy)
            ident = {}
        if ident.get("result") == "ok":
            game = ident.get("src") or ident.get("path")
            need = int(ident.get("need_bytes") or 0)
            try:
                online = str(ident.get("need_rpcs3", 0)) == "1" and not rpcs3_disc().installed_exe(c.work)
            except Exception:   # noqa: BLE001
                online = False
    try:
        items = m.check(c.root, c.work, game=game, need_bytes=need, online=online)
    except Exception as e:   # noqa: BLE001  (a check that cannot answer never stops an install)
        note(f"precheck: not run: {type(e).__name__}: {e}")
        return []
    prep = os.path.join(c.work, "prep")
    # an earlier run's files are in work/ already (its paths saved, or a copy step stopped halfway in work/prep)
    resumed = os.path.isfile(os.path.join(c.work, PATHS_FILE)) or (os.path.isdir(prep) and any(os.scandir(prep)))
    out = []
    for i in items:
        status = i.get("status")
        if status == "fail" and i.get("item") == "space" and resumed:
            status = "warn"   # an earlier run's files are in work/ already: the free space left is not the need
        if status == "fail":
            out.append(("CPU: " if i.get("item") == "cpu" else "") + (i.get("fix") or i.get("detail") or ""))
        elif status == "warn":
            note(f"precheck: {i.get('item')}: {i.get('detail', '')}: {i.get('fix', '')}")
    return out


def record_context(**fields):
    """install_record.context(): the copy kind and edition the record cannot find itself; never raises."""
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import install_record
        install_record.context(**fields)
    except Exception:   # noqa: BLE001  (the record never stops an install)
        pass


def record_note(c, event, **fields):
    """install_record.note() outside a Runner (the question's own steps); never raises."""
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import install_record
        install_record.note(c, event, **fields)
    except Exception:   # noqa: BLE001
        pass


def use_copy(c, path, rap=None, say=print, step=None):
    """--copy: whatever copy of the game the player points at (intake.identify), prepared by its route
    (intake.prepare); the paths saved in work/paths.env like --disc's. Returns [] when done, else the problems'
    texts."""
    m = intake()
    ident = m.identify(path, rap=rap, work=c.work)
    record_context(copy=ident.get("kind"), edition=ident.get("edition"))
    if ident["result"] != "ok":
        return [ident["message"]]
    say(ident["message"])
    r = m.prepare(c.work, ident, log=say, step=step)
    if r["status"] != "ok":
        return [p["text"] for p in r["problems"]]
    for k in ("game", "eboot", "psarc"):
        if r.get(k):
            c.paths[k] = r[k]
    write_paths(c.work, c.paths, getattr(c, "root", None))
    say(f"Your copy is ready: EBOOT.elf in {os.path.dirname(r['eboot'])}"
        + ("; data_ps3.psarc is made after the build, with the key the game passes" if r.get("pending") else ""))
    return []


# The file each file input names; a folder given for one is looked into for it (in_folder: the Advanced answer of
# the question, decrypted files).
FILE_OF = {"eboot": "EBOOT.elf", "psarc": "data_ps3.psarc"}


def in_folder(name, path):
    """A folder given where a file is asked for: the file of that name in it (or in its USRDIR) when there is one,
    else the folder itself, which the check then names as a folder."""
    want = FILE_OF.get(name)
    if want and os.path.isdir(path):
        for p in (os.path.join(path, want), os.path.join(path, "USRDIR", want)):
            if os.path.isfile(p):
                return p
    return path


def rpcs3_hint(paths):
    """The RPCS3 folder one of the given paths lies in (the player pointed into RPCS3's dev_hdd0 or dev_flash), else
    None: intake.rpcs3_hint, with this module's rpcs3_import()."""
    import intake   # noqa: E402
    return intake.rpcs3_hint(paths, rpcs3_import())


DLSS_QUESTION = """NVIDIA DLSS (optional, for NVIDIA RTX graphics cards): this build can download the DLSS SDK from
NVIDIA's own repository and build DLSS in. It is NVIDIA's software under NVIDIA's licence, not this project's:
  {url}
  (its text, downloaded: {path})
Without it the port builds with AMD FSR 3.1 as its temporal upscaler, and DLSS shows as "(not built)".
To change this later: {again} --dlss accept (or --dlss decline)."""


def fetch_license(c):
    """The DLSS SDK licence's text, downloaded for the player to read (fetch_toolchain.py --license-only): its path,
    or None when it could not be fetched."""
    try:
        r = subprocess.run([c.python, c.t("release", "fetch_toolchain.py"), "--set", DLSS_SET, "--license-only",
                            "--cache", c.w("toolchain-cache")], capture_output=True, text=True, env=c.env(), timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None
    line = next((ln for ln in r.stdout.splitlines() if ln.startswith(DLSS_SET + " ")), "")
    return line.split(" ", 1)[1] if r.returncode == 0 and line else None


def ask_dlss(c, ask=input, say=print):
    """Once: the licence's link and text, then accept or decline; the answer is kept in work/dlss-choice."""
    path = fetch_license(c) or "(could not be downloaded; read it at the link)"
    say(DLSS_QUESTION.format(url=DLSS_LICENSE_URL, path=path, again="scripts\\run.cmd" if os.name == "nt" else "scripts/run.sh"))
    got = ask("Download NVIDIA DLSS and accept the NVIDIA DLSS SDK licence? [y/N] ").strip().lower()
    c.dlss = "accept" if got in ("y", "yes") else "decline"
    write_dlss(c.work, c.dlss)


def oneq():
    """tools/release/oneq.py (beside this file): the one question, its help, Advanced and the confirmation."""
    import oneq as m   # noqa: E402
    return m


PREP_SHARE = 20.0   # the bar's share for making the copy ready (intake.prepare) before the steps, when there is one
BUILD_TOOLS = "Download: the build tools (CMake, Ninja and ps3recomp's Python packages) from PyPI."


class SpanBar:
    """The steps' bar after the copy was made ready: their 0-100 % drawn on the rest of the same bar."""
    def __init__(self, bar, start):
        self.bar, self.start = bar, start

    def show(self, pct, label):
        self.bar.show(self.start + pct * (100.0 - self.start) / 100.0, label)

    def end(self):
        self.bar.end()


class StepRunner(Runner):
    """A Runner that remembers the step that stopped it (the first run asks the question again after the check)."""
    failed_step = ""

    def failed(self, step, *reasons):
        self.failed_step = step
        return super().failed(step, *reasons)


def make_ready(c, choice, bar, log):
    """The copy the question took, made ready by intake.prepare (package 1) on the first PREP_SHARE % of the bar; its
    paths saved like --rpcs3's. Returns [] when done, else the problems' texts."""
    label = "Getting your game ready"
    bar.show(0.0, label)

    def step(i, n, name):
        bar.show(PREP_SHARE * min(1.0, i / n if n else 0.0), f"{label}: {name}")
    try:
        r = oneq().intake().prepare(c.work, choice.ident, log=log.write, step=step)
    except Exception as e:   # noqa: BLE001  (any surprise is told, and the question is asked again)
        r = {"status": "problem", "problems": [{"text": f"it stopped: {type(e).__name__}: {e}"}]}
    if r.get("status") != "ok":
        bar.end()
        return [p.get("text", str(p)) for p in r.get("problems") or [{"text": "it did not finish"}]]
    c.paths.update(game=r["game"], eboot=r["eboot"])
    c.paths["psarc"] = r.get("psarc") or c.paths.get("psarc", "")
    write_paths(c.work, c.paths, getattr(c, "root", None))
    c.cache.clear()
    bar.show(PREP_SHARE, label)
    return []


def interactive(c, a, ask=input, say=print, out=sys.stdout):
    """The first run in a console: one question ("Where is your game?", oneq.choose), one confirmation with Install,
    then one bar for making the copy ready and every step. A copy the check refuses asks the question again."""
    q = oneq()
    ui = q.ConsoleUi(ask, say)
    say(NOTICE.format(version=read_version(c.root)))
    hint = getattr(a, "rpcs3", None) or None
    accepted = "NVIDIA DLSS: downloaded from NVIDIA during the build (you accepted its licence)."

    def dlss():
        if not c.dlss and not dlss_unavailable() and q.nvidia_present():   # Windows: only with an NVIDIA driver
            ask_dlss(c, ask, say)
        return accepted if c.dlss_on() else None
    extra = [BUILD_TOOLS] if cmd_venv(c) else []
    while True:
        choice = q.choose(ui, c.root, c.work, hint=hint, saved=read_paths(c.work), dlss=dlss, extra=extra)
        if choice is None:
            record_note(c, "end", ok=False, step="question", exit=130)
            say("Stopped. Nothing was installed.")
            return 130
        record_context(copy=choice.ident.get("kind"), edition=choice.ident.get("edition"))
        if choice.kind == "files":
            c.paths.update({n: in_folder(n, p) for n, p in choice.paths.items()})
            c.cache.clear()
        log = new_log(c, redactor())
        say(f"Installing. The log: {log.path}")
        r = StepRunner(c, STEPS, log, out=out, status_file=a.status_file, bar=True)
        if choice.kind == "copy":
            r.note("start", step="copy")
            t = time.monotonic()
            probs = make_ready(c, choice, r.bar, log)
            if probs:
                r.note("fail", step="copy", exit=1)
                r.note("end", ok=False, step="copy", secs=time.monotonic() - t, exit=1)
                log.close()
                say("Your game could not be made ready:\n" + "\n".join("  " + p for p in probs)
                    + "\nAnswer the question again, or q to quit.")
                continue
            r.note("done", step="copy", secs=time.monotonic() - t)
            r.bar = SpanBar(r.bar, PREP_SHARE)
        if a.stop_file:
            r.watch_stop(a.stop_file)
        rc = r.run()
        log.close()
        if rc == 0 or rc == 130:
            break
        if r.failed_step == "check" and not r.cpu_failed:
            say("\nYour game files did not pass the check:\n" + "\n".join("  " + x for x in r.reasons)
                + "\nAnswer the question again with another copy, or q to quit.")
            continue
        say("\nThe install stopped:\n" + "\n".join("  " + x for x in r.reasons) + f"\nThe whole log: {log.path}")
        return rc
    if rc == 0 and getattr(a, "cleanup", False):
        say(f"cleanup: {cleanup(c.work) / GIB:.2f} GB freed")
    if rc == 0:
        say(f"Done. Play with: {play_command(c.root)}")
        if os.name != "nt" and (a.desktop or (a.desktop is None and ask("Add Project Vekta to the applications menu? [Y/n] ").strip()
                                                  .lower() not in ("n", "no"))):
            say(f"Menu entry: {install_desktop(c.root)}")
    else:
        say("Stopped. Start it again to go on where it stopped.")
    return rc


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    for name, var, what, _ in INPUTS:
        ap.add_argument("--" + name.replace("_", "-"), dest=name, metavar="PATH", help=f"{what} ({var})")
    ap.add_argument("--dlss", choices=("accept", "decline"),
                    help="accept: you accept NVIDIA's DLSS SDK licence (" + DLSS_LICENSE_URL + "), and the build "
                         "downloads the SDK from NVIDIA and builds DLSS in; decline: no DLSS. Kept for later runs "
                         "(work/dlss-choice); --interactive asks once when it was never answered")
    ap.add_argument("--rpcs3", nargs="?", const="", metavar="DIR",
                    help="take the game from your RPCS3 (DIR, else the usual places); your RPCS3 "
                         "decrypts a copy of EBOOT.BIN into work/prep")
    ap.add_argument("--disc", metavar="PATH",
                    help="the game from your Killzone Trilogy disc (its folder, or PS3_EXTRA's package) or your "
                         "European Killzone disc (a copy of its folder) with no RPCS3 "
                         "installed: the official RPCS3 is downloaded (pinned, SHA-256 checked) to install and decrypt "
                         "it into work/")
    ap.add_argument("--copy", metavar="PATH",
                    help="your copy of the game, whatever it is (an installed game folder, a disc copy's folder or "
                         "package, a PlayStation Store .pkg, a disc image .iso): tools/release/intake.py says what it "
                         "is and prepares it into work/ (with the official RPCS3, downloaded pinned, when needed)")
    ap.add_argument("--rap", metavar="FILE",
                    help="with --copy: the PlayStation Store licence (.rap) of the .pkg, when it is not beside it "
                         "named after the content ID (never read: linked or copied for the official RPCS3)")
    ap.add_argument("--jobs", type=int, help="parallel jobs (default: KZ_JOBS, else from free memory)")
    ap.add_argument("--cleanup", action="store_true",
                    help="after a good build, remove what no later build reads (the toolchain's downloaded archives, "
                         "the Windows libraries' build folder)")
    ap.add_argument("--root", default=ROOT, help="the source tree (the tests use a copy)")
    ap.add_argument("--status-file", help="keep the LOG line and the latest PROGRESS/RESULT line in this file")
    ap.add_argument("--stop-file", help="stop when this file appears; the next run resumes there")
    ap.add_argument("--bar", action="store_true", help="one console progress bar instead of the steps' lines")
    ap.add_argument("--interactive", action="store_true", help="ask for the files, check them, then build")
    ap.add_argument("--dry-run", action="store_true", help="print the plan; run and write nothing")
    ap.add_argument("--desktop", action=argparse.BooleanOptionalAction if hasattr(argparse, "BooleanOptionalAction")
                    else "store_true", default=None,
                    help="add (--no-desktop: do not add) the applications-menu entry after a build; "
                         "--interactive asks when neither is given")
    ap.add_argument("--remove-desktop", action="store_true", help="remove the applications-menu entry and stop")
    ap.add_argument("--save-paths", action="store_true",
                    help="write the paths given as options (only those) into work/paths.env and stop: the Windows "
                         "setup program keeps the player's answers this way, before or instead of a build")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):   # a tool's message in another code page must not stop the run
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")
    if a.rap and not a.copy:
        print("firstrun: --rap goes with --copy", file=sys.stderr)
        return 2
    if a.jobs is not None and a.jobs < 1:
        print("firstrun: --jobs must be 1 or more", file=sys.stderr)
        return 2
    root = os.path.abspath(a.root)
    work = os.environ.get("KZ_WORK") or os.path.join(root, "work")
    avail = available_ram()
    c = Ctx(root=root, paths=resolve_paths(root, work, {n: getattr(a, n) for n, *_ in INPUTS}),
            jobs=a.jobs or env_jobs() or jobs_for(avail), work=work, low_priority=True)
    if a.dlss and not a.dry_run:
        write_dlss(work, a.dlss)
    c.dlss = a.dlss or read_dlss(work)
    if c.dlss == "accept" and dlss_unavailable():
        print(DLSS_LINUX_FOLDER)
    if a.save_paths:
        given = {n: os.path.abspath(os.path.expanduser(getattr(a, n))) for n, *_ in INPUTS if getattr(a, n)}
        if not given:
            print("firstrun: --save-paths needs at least one path option", file=sys.stderr)
            return 2
        write_paths(work, dict(read_paths(work), **given), root)
        print(f"paths: {os.path.join(work, PATHS_FILE)}")
        return 0
    if a.remove_desktop:
        p = remove_desktop()
        print(f"removed {p}" if p else f"no menu entry at {desktop_path()}")
        return 0
    if a.dry_run:
        return dry_run(c, STEPS)
    if a.interactive:
        say_moved(heal_moved_paths(c), print)
        try:
            return interactive(c, a)
        except (KeyboardInterrupt, EOFError):
            print("\nstopped")
            return 130
    log = new_log(c, redactor())
    r = Runner(c, STEPS, log, status_file=a.status_file, bar=a.bar)
    r.emit(f"LOG {log.path}")
    # after the LOG line: whatever happens next, the setup's build page and the launchers have the log (issue #193)
    say_moved(heal_moved_paths(c), r.emit)
    if a.copy or a.disc or a.rpcs3 is not None:
        said = legacy_archive(c)   # before the routes: with this archive they decrypt only the EBOOT
        if said:
            r.emit(said)
        probs = pc_check(c, a, note=log.write)
        if probs:
            print("firstrun: this PC cannot build the port yet:\n" + "\n".join("  " + p for p in probs),
                  file=sys.stderr)
            rc = r.failed("precheck", *probs)
            log.close()
            return rc
    if a.copy:
        r.emit(f"PROGRESS step=0/{len(STEPS)} name=copy done=0 total=0 elapsed=0 pct=0.0")
        t0 = time.monotonic()
        step = lambda i, n, name: r.emit(  # noqa: E731
            f"PROGRESS step=0/{len(STEPS)} name=copy done={i} total={n} elapsed={int(time.monotonic() - t0)} "
            f"pct=0.0 file={name}")
        try:
            probs = use_copy(c, a.copy, a.rap, say=r.emit, step=step)
        except Exception as e:   # noqa: BLE001  (any surprise still ends the setup's wait)
            probs = [f"the copy step stopped: {type(e).__name__}: {e}"]
        if probs:
            print("firstrun: your copy cannot be used:\n" + "\n".join("  " + p for p in probs), file=sys.stderr)
            rc = r.failed("copy", *("your copy cannot be used: " + p for p in probs))
            log.close()
            return rc
    elif a.disc:
        r.emit(f"PROGRESS step=0/{len(STEPS)} name=disc done=0 total=0 elapsed=0 pct=0.0")
        t0 = time.monotonic()
        step = lambda i, n, name: r.emit(  # noqa: E731
            f"PROGRESS step=0/{len(STEPS)} name=disc done={i} total={n} elapsed={int(time.monotonic() - t0)} "
            f"pct=0.0 file={name}")
        try:
            probs = use_disc(c, a.disc, say=r.emit, step=step)
        except Exception as e:   # noqa: BLE001  (any surprise still ends the setup's wait)
            probs = [f"the disc step stopped: {type(e).__name__}: {e}"]
        if probs:
            print("firstrun: the disc cannot be used:\n" + "\n".join("  " + p for p in probs), file=sys.stderr)
            rc = r.failed("disc", *("the disc cannot be used: " + p for p in probs))
            log.close()
            return rc
    elif a.rpcs3 is not None:
        # Before the steps, but inside the status protocol: the setup's build page waits for a RESULT line, so a
        # failure here must end with one (it hung on a failed --rpcs3 that only printed to stderr).
        r.emit(f"PROGRESS step=0/{len(STEPS)} name=rpcs3 done=0 total=0 elapsed=0 pct=0.0")
        t0 = time.monotonic()
        # one PROGRESS line per file RPCS3 decrypts, naming it: the setup shows which one (the PSN archive takes a
        # minute or more, and the page would otherwise look stuck)
        step = lambda i, n, name: r.emit(  # noqa: E731
            f"PROGRESS step=0/{len(STEPS)} name=rpcs3 done={i} total={n} elapsed={int(time.monotonic() - t0)} "
            f"pct=0.0 file={name}")
        what = "your RPCS3"
        try:
            hint, prob = a.rpcs3, None
            box = a.game and hint and same_dir(a.game, hint)
            if box:
                # the same folder as --game: launch.py's game box (firstrun_args), which never named RPCS3
                hint, prob = rpcs3_import().game_field(hint)
            if prob:
                what, probs = "the game", [prob["text"]]
            else:
                probs = use_rpcs3(c, hint, say=r.emit, step=step)
                imp = rpcs3_import()
                if box and imp._game_of(hint) and probs and probs[0] in (imp.HELP["not_found"], imp.HELP["not_rpcs3"]):
                    what, probs = "the game", [imp.HELP["game_no_rpcs3"]]   # the game is there, no RPCS3 has it
        except Exception as e:   # noqa: BLE001  (any surprise still ends the setup's wait)
            probs = [f"the RPCS3 step stopped: {type(e).__name__}: {e}"]
        if probs:
            print(f"firstrun: {what} cannot be used:\n" + "\n".join("  " + p for p in probs), file=sys.stderr)
            rc = r.failed("rpcs3", *(f"{what} cannot be used: " + p for p in probs))
            log.close()
            return rc
    if a.stop_file:
        r.watch_stop(a.stop_file)
    rc = r.run()
    log.close()
    if rc == 0 and a.cleanup:
        print(f"cleanup: {cleanup(c.work) / GIB:.2f} GB freed")
    if rc == 0 and a.desktop and os.name != "nt":
        print(f"Menu entry: {install_desktop(c.root)}")
    return rc


def say_moved(old, say):
    if old:
        where = "" if old == "moved" else f" (it was {old})"
        say(f"The port folder was moved{where}: the saved paths inside it now point here, and the build is made again")


def status_of(argv):
    """--status-file's value in argv, else None (for guarded_main, which runs when the parsing may have failed)."""
    for i, v in enumerate(argv):
        if v == "--status-file" and i + 1 < len(argv):
            return argv[i + 1]
        if v.startswith("--status-file="):
            return v.split("=", 1)[1]
    return None


def guarded_main(argv=None):
    """main(), and when it stops on an unexpected error: the traceback in work/logs/firstrun-crash.log and a RESULT
    line with the reason in the status file, so that the setup's build page and the launchers say what happened at
    once instead of waiting two minutes for a first line (issue #193)."""
    argv = sys.argv[1:] if argv is None else argv
    try:
        return main(argv)
    except (SystemExit, KeyboardInterrupt):
        raise
    except Exception as e:   # noqa: BLE001
        import traceback
        text = traceback.format_exc()
        sys.stderr.write(text)
        root = ROOT
        for i, v in enumerate(argv):
            if v == "--root" and i + 1 < len(argv):
                root = argv[i + 1]
        crash = os.path.join(os.environ.get("KZ_WORK") or os.path.join(os.path.abspath(root), "work"), "logs",
                             "firstrun-crash.log")
        try:
            os.makedirs(os.path.dirname(crash), exist_ok=True)
            with open(crash, "w", encoding="utf-8") as f:
                f.write(redactor()(text))
        except OSError:
            crash = ""
        status = status_of(argv)
        if status:
            head = ""
            try:
                with open(status, encoding="utf-8") as f:
                    head = f.readline().strip()
            except OSError:
                pass
            if not head.startswith("LOG ") and crash:
                head = f"LOG {crash}"
            reason = " ".join(f"the first run stopped on an error: {type(e).__name__}: {e}".split())[:REASON_MAX]
            try:
                with open(status + ".tmp", "w", encoding="utf-8") as f:
                    f.write(f"{head}\nRESULT ok=0 step=start elapsed=0\nREASON {reason}\n")
                os.replace(status + ".tmp", status)
            except OSError:
                pass
        return 1


if __name__ == "__main__":
    sys.exit(guarded_main())

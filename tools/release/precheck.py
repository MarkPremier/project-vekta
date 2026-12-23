#!/usr/bin/env python3
"""The PC exam before an install: what would stop the build on this PC, found in seconds and before any download, each
problem with one sentence that says what to do (the install's confirmation screen shows them).

    tools/release/precheck.py [--root DIR] [--work DIR] [--game PATH] [--need-bytes N] [--online] [--only ITEM,...]

Prints, for each item, `item=<id> status=ok|warn|fail`, then `detail=<what was found>` and, when not ok,
`fix=<one sentence>`; the last line is `result=ok|warn|fail` (the worst item). UTF-8, one value per line, no newline
in a value. Exit 0 for ok and warn, 1 for fail, 2 for bad arguments. The items:

  path       the port folder, its work folder and the game: [ ] or ; in the path (CMake stops on them), inside
             OneDrive (it locks the build's files), a PC clock behind the port's files (check-game-files.py's
             place_problems: the same checks the first run's check step makes, #84, #193), and a removable or network
             drive (warn: a drive letter that changes moves the install, #193; the game on one is copied first by the
             install). Spaces and letters outside ASCII are fine since #84, #130, #195 and #196: not checked
  space      free space on each drive against what the install writes there: the work folder's drive needs the build
             (BUILD_BYTES) plus --need-bytes (what tools/release/intake.py says the copy's route needs: the RPCS3
             download, an extraction, the decrypted EBOOT and archive); without --need-bytes, DEFAULT_BYTES
  memory     available memory per compile job (firstrun.available_ram and jobs_for, #209, #212): fail below
             MEMORY_FLOOR (1 GB, what one job needs at its peak), warn when the build gets one job only
  cpu        the x86-64 level the build is made for (KZ_MARCH, default x86-64-v3: AVX2, FMA, BMI2; #133). Linux reads
             /proc/cpuinfo, Windows asks the release folder's launcher (Project Vekta.exe --cpu-check, as
             check-game-files.py does) and, in a folder with no launcher, Windows' own AVX2 feature flag
  vulkan     a Vulkan loader opens (launch.vulkan_present; today checked only when the game starts, #131): warn, the
             build does not need it but the game does
  vcruntime  Windows: the Visual C++ 2015-2022 runtime RPCS3 needs, in System32 (#136; it cannot ship with the port,
             #94): warn with Microsoft's link. Not judged by loading it: this Python carries its own copy
  unpack     Windows: how the official RPCS3's .7z download would be unpacked (Windows' tar, an installed 7-Zip, else
             7-Zip's own 7zr.exe is downloaded: #202, #203). Report only, always ok
  github     only with --online (the install needs a download and the player is about to start it): GitHub answers
             in a few seconds (one HEAD request to https://github.com/, docs/PRIVACY.md "What goes online"). Warn when
             it does not
  python     Linux: Python 3.10 or newer (ps3recomp's tools need it; the release folder's scripts check it too)
  sdl2       Linux: the system's SDL2 (libSDL2-2.0.so.0), which the game opens: warn, the build does not need it

Python API: check(root, work, game=None, need_bytes=None, online=False, only=None, facts=None) -> [{item, status,
detail, fix}]; facts: a Facts (the OS's answers; the host test passes made-up ones). Reads only; writes nothing; no
network but --online's one request. Standard library only, Python 3.8+ (so that it can say an older one is too old).
"""
import argparse
import ctypes
import ctypes.util
import importlib.util
import os
import platform
import re
import shutil
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
ROOT = os.path.dirname(TOOLS)
GIB = 1 << 30
# What the build writes into work/ (measured 2026-11-14, docs/requirements.md: Windows 1.6 GB of lifted code, build,
# libraries and game folder, Linux 1.3 GB), with the toolchain's unpacked cache and room to spare. ASSUMPTION: the
# headroom (about 1 GB) is not measured.
BUILD_BYTES = {"windows": 3 * GIB, "linux": 5 * GIB // 2}
# Without --need-bytes: the build and the decrypted copies of the EBOOT and the archive (3.2 GB where Windows makes no
# links; the setup program reserves 5.8 GB for the same).
DEFAULT_BYTES = {"windows": 6 * GIB, "linux": 6 * GIB}
SPACE_MARGIN = GIB          # less than this beyond the need: warn
# Below this much available memory the check fails. The build always runs at least one job (firstrun.jobs_for), and
# one compile job peaks at 0.9 to 1.1 GB (firstrun.JOB_MEMORY's 1.5 GB is a budget with room): between this and the
# budget it only warns.
MEMORY_FLOOR = GIB
PYTHON_MIN = (3, 10)
VCRUNTIME = ("vcruntime140.dll", "vcruntime140_1.dll", "msvcp140.dll")
VCREDIST_URL = "https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist"
GITHUB_URL = "https://github.com/"
GITHUB_TIMEOUT = 5
ITEMS = ("path", "space", "memory", "cpu", "vulkan", "vcruntime", "unpack", "github", "python", "sdl2")
ORDER = {"ok": 0, "warn": 1, "fail": 2}
DRIVE_REMOVABLE, DRIVE_REMOTE = 2, 4     # GetDriveTypeW


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_game_files():
    """tools/check-game-files.py as a module (its place_problems, cpu_level and CPU texts)."""
    if TOOLS not in sys.path:
        sys.path.insert(0, TOOLS)
    return _load("check_game_files", os.path.join(TOOLS, "check-game-files.py"))


def _mount_point(path):
    p = os.path.abspath(path)
    while not os.path.ismount(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return p


def existing(path):
    """The path itself, else its nearest folder that exists (a work folder not made yet)."""
    p = os.path.abspath(path)
    while not os.path.exists(p):
        parent = os.path.dirname(p)
        if parent == p:
            break
        p = parent
    return p


class Facts:
    """The OS's answers the exam reads. Each method is one question, so that the host test can give its own."""

    def __init__(self, environ=None):
        self.environ = os.environ if environ is None else environ

    def system(self):
        return "windows" if os.name == "nt" else "linux"

    def drive(self, path):
        """An id of the drive (volume) the path is on: two paths with the same id share their free space."""
        p = existing(path)
        if os.name == "nt":
            return os.path.splitdrive(p)[0].upper() or p
        try:
            return str(os.stat(p).st_dev)
        except OSError:
            return p

    def drive_name(self, path):
        """How the player knows the drive: C: on Windows, the mount point on Linux."""
        p = existing(path)
        return (os.path.splitdrive(p)[0].upper() or p) if os.name == "nt" else _mount_point(p)

    def free_bytes(self, path):
        try:
            return shutil.disk_usage(existing(path)).free
        except OSError:
            return None

    def drive_kind(self, path):
        """fixed, removable, network or unknown."""
        p = existing(path)
        if os.name == "nt":
            try:
                t = ctypes.windll.kernel32.GetDriveTypeW(os.path.splitdrive(p)[0] + "\\")
            except (AttributeError, OSError):
                return "unknown"
            return {DRIVE_REMOVABLE: "removable", DRIVE_REMOTE: "network"}.get(t, "fixed")
        mp = _mount_point(p)
        try:
            with open("/proc/self/mounts", encoding="utf-8", errors="replace") as f:
                fstype = next((ln.split()[2] for ln in f if ln.split()[1:2] == [mp]), "")
        except OSError:
            fstype = ""
        if fstype in ("nfs", "nfs4", "cifs", "smb3", "sshfs", "fuse.sshfs"):
            return "network"
        try:
            st = os.stat(p)
            sys_dir = os.path.realpath(f"/sys/dev/block/{os.major(st.st_dev)}:{os.minor(st.st_dev)}")
            for d in (sys_dir, os.path.dirname(sys_dir)):   # a partition's disk is its parent
                rem = os.path.join(d, "removable")
                if os.path.isfile(rem):
                    with open(rem) as f:
                        if f.read().strip() == "1":
                            return "removable"
        except (OSError, ValueError):
            pass
        if mp.startswith(("/media/", "/run/media/")):   # where desktops mount USB drives
            return "removable"
        return "fixed"

    def available_ram(self):
        return firstrun().available_ram()

    def jobs_for(self, avail):
        return firstrun().jobs_for(avail)

    def cpu_need(self):
        if TOOLS not in sys.path:
            sys.path.insert(0, TOOLS)
        import kzbuild
        return kzbuild.cpu_required(kzbuild.march(self.environ))

    def cpu_level(self, root):
        cgf = check_game_files()
        level = cgf.cpu_level(root)
        if level is None and os.name == "nt":
            try:   # PF_AVX2_INSTRUCTIONS_AVAILABLE (40): the CPUs with AVX2 have FMA and BMI2 too
                ok = ctypes.windll.kernel32.IsProcessorFeaturePresent(40)
            except (AttributeError, OSError):
                return None
            return 3 if ok else 2
        return level

    def vulkan(self):
        launch = _launch()
        return launch.vulkan_present() if launch else None

    def vcruntime_missing(self):
        sys32 = os.path.join(self.environ.get("SystemRoot", r"C:\Windows"), "System32")
        return [n for n in VCRUNTIME if not os.path.isfile(os.path.join(sys32, n))]

    def unpack_tools(self):
        """Names of the tools that would try RPCS3's .7z, in order (rpcs3_disc.unpack_tools)."""
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import rpcs3_disc
        return [os.path.basename(argv[0]) for argv in rpcs3_disc.unpack_tools("rpcs3.7z", ".", self.environ)
                if os.path.isfile(argv[0])]

    def windows_build(self):
        try:
            return int(platform.version().split(".")[-1])
        except (ValueError, IndexError):
            return 0

    def github(self):
        """None when GitHub answered, else the error's name."""
        import urllib.request
        try:
            req = urllib.request.Request(GITHUB_URL, method="HEAD", headers={"User-Agent": "project-vekta-precheck"})
            with urllib.request.urlopen(req, timeout=GITHUB_TIMEOUT):
                return None
        except Exception as e:   # noqa: BLE001  (any failure is the answer)
            return type(e).__name__

    def python_version(self):
        return tuple(sys.version_info[:3])

    def sdl2(self):
        for name in ("libSDL2-2.0.so.0", ctypes.util.find_library("SDL2-2.0") or ""):
            if name:
                try:
                    ctypes.CDLL(name)
                    return True
                except OSError:
                    pass
        return False

    def place_problems(self, root, work):
        return check_game_files().place_problems(root, work, environ=self.environ)


_cache = {}


def firstrun():
    if "firstrun" not in _cache:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import firstrun as fr
        _cache["firstrun"] = fr
    return _cache["firstrun"]


def _launch():
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import launch
        return launch
    except Exception:   # noqa: BLE001  (no answer is "not checked")
        return None


def item(name, status, detail, fix=""):
    return {"item": name, "status": status, "detail": " ".join(str(detail).split()),
            "fix": " ".join(str(fix).split()) if status != "ok" else ""}


def gb(n):
    return f"{n / GIB:.1f} GB"


# ---------------------------------------------------------------------------------------------------------- items
def check_path(f, root, work, game):
    fails, warns, said = [], [], []
    for line in f.place_problems(root, work):
        text = line.replace("FAIL", "", 1).strip()
        if "OneDrive" in text:
            fails.append(("the port is inside OneDrive", "Move the port's folder out of OneDrive (for example to "
                          "C:\\Games\\Project Vekta) and start it from there."))
        elif "clock" in text:
            fails.append(("the PC's clock is behind the port's files", "Set the PC's date and time right (on Windows: "
                          "set the time automatically), then start again."))
        else:
            fails.append(("the port's folder path has [ ] or ;", "Move or unpack the port to a folder whose whole "
                          "path has none of the characters [ ] ;."))
    for what, path in (("port folder", root), ("work folder", work)):
        if not path:
            continue
        kind = f.drive_kind(path)
        if kind == "removable" and f.system() != "windows":
            # a Steam Deck's SD card is the usual place: no drive letter to change, it only has to stay in
            warns.append((f"the {what} is on a removable drive", "The port is on a removable drive (an SD card or "
                          "USB drive). Keep it connected while it builds and when you play."))
        elif kind in ("removable", "network"):
            warns.append((f"the {what} is on a {kind} drive", "Install the port on a fixed drive of this PC: a "
                          f"{kind} drive that is unplugged or gets another letter stops the build or moves the "
                          "install."))
    if game:
        kind = f.drive_kind(game)
        if kind in ("removable", "network"):
            said.append(f"the game is on a {kind} drive: the install copies it into the port's folder first, keep "
                        "the drive connected until then")
    if fails:
        return item("path", "fail", "; ".join(d for d, _ in fails + warns), fails[0][1])
    if warns:
        return item("path", "warn", "; ".join(d for d, _ in warns), warns[0][1])
    return item("path", "ok", "; ".join(said) or "no character the build refuses, not in OneDrive, on a fixed drive")


def check_space(f, root, work, game, need_bytes):
    system = f.system()
    need_work = BUILD_BYTES[system] + need_bytes if need_bytes is not None else DEFAULT_BYTES[system]
    drives = {}
    for what, path, need in (("work folder", work, need_work), ("port folder", root, 0), ("game", game, 0)):
        if not path:
            continue
        d = drives.setdefault(f.drive(path), {"name": f.drive_name(path), "need": 0, "free": f.free_bytes(path),
                                              "what": []})
        d["need"] += need
        d["what"].append(what)
    worst, details, fix = "ok", [], ""
    for d in drives.values():
        if "work folder" in d["what"]:
            mine = d
        if not d["need"]:
            continue
        free = d["free"]
        if free is None:
            details.append(f"{d['name']}: free space not known, about {gb(d['need'])} needed")
            continue
        details.append(f"{d['name']}: {gb(free)} free, about {gb(d['need'])} needed")
        if free < d["need"]:
            worst = "fail"
            fix = (f"Free at least {gb(d['need'] - free)} on {d['name']} (or choose a folder on another drive), "
                   "then start again.")
        elif free < d["need"] + SPACE_MARGIN and worst == "ok":
            worst = "warn"
            fix = f"Free some more space on {d['name']}: the install needs about {gb(d['need'])} and leaves little."
    out = item("space", worst, "; ".join(details) or "nothing to write", fix)
    if work:   # the numbers the install's confirmation shows (tools/release/oneq.py): the work folder's drive
        out.update(need=mine["need"], free=mine["free"])
    return out


def check_memory(f):
    fr = firstrun()
    avail = f.available_ram()
    if avail is None:
        return item("memory", "ok", "available memory not known: the build runs a few jobs at a time")
    jobs = f.jobs_for(avail)
    detail = f"{gb(avail)} available, {jobs} compile job{'s' if jobs != 1 else ''}"
    if avail < MEMORY_FLOOR:
        return item("memory", "fail", detail, "Close other programs (browsers, games, launchers) to free memory, "
                    f"at least {gb(MEMORY_FLOOR)}, then start again.")
    if jobs == 1 and avail < fr.JOB_RESERVE + fr.JOB_MEMORY:
        return item("memory", "warn", detail, "Close other programs while the port builds: with this little free "
                    "memory it builds one file at a time and takes longer.")
    return item("memory", "ok", detail)


def check_cpu(f, root):
    need = f.cpu_need()
    if not need:
        return item("cpu", "ok", "the build is made for no particular x86-64 level (KZ_MARCH)")
    have = f.cpu_level(root)
    if have is None:
        return item("cpu", "ok", f"not checked here (the build needs x86-64-v{need})")
    if have >= need:
        return item("cpu", "ok", f"x86-64-v{have} (the build needs x86-64-v{need})")
    needs = check_game_files().CPU_NEEDS.get(need, "")
    return item("cpu", "fail", f"x86-64-v{have}, the build needs x86-64-v{need} ({needs})",
                f"This processor is older than the release needs ({needs}); Project Vekta cannot run on this PC.")


def check_vulkan(f):
    ok = f.vulkan()
    if ok is None:
        return item("vulkan", "ok", "not checked here")
    if ok:
        return item("vulkan", "ok", "a Vulkan loader opens")
    return item("vulkan", "warn", "no Vulkan loader (vulkan-1.dll, libvulkan.so.1): the port builds, the game will "
                "not start", "Install or update your graphics card's driver (on Linux, your distribution's Vulkan "
                "driver, such as Mesa's for AMD and Intel) before playing.")


def check_vcruntime(f):
    missing = f.vcruntime_missing()
    if not missing:
        return item("vcruntime", "ok", "the Visual C++ runtime RPCS3 needs is installed")
    return item("vcruntime", "warn", f"missing from System32: {', '.join(missing)} (RPCS3 then stops with "
                "0xC0000135)", f"Install Microsoft's Visual C++ 2015-2022 runtime (x64) from {VCREDIST_URL}, then "
                "start again.")


def check_unpack(f):
    tools = f.unpack_tools()
    seven = [t for t in tools if t.lower() == "7z.exe"]
    if seven:
        how = "an installed 7-Zip"
    elif f.windows_build() >= 22000:
        how = "Windows' own tar (Windows 11)"
    else:
        how = "7-Zip's own 7zr.exe, downloaded with RPCS3 (Windows 10 without 7-Zip, #202)"
    return item("unpack", "ok", f"the RPCS3 download is unpacked with {how}")


def check_github(f):
    err = f.github()
    if not err:
        return item("github", "ok", "GitHub answers")
    return item("github", "warn", f"GitHub did not answer ({err}); the install downloads from it",
                "Check the internet connection (and that no firewall or antivirus blocks Python), then press Install "
                "again.")


def check_python(f):
    v = f.python_version()
    text = ".".join(str(x) for x in v[:3])
    if tuple(v[:2]) >= PYTHON_MIN:
        return item("python", "ok", f"Python {text}")
    return item("python", "fail", f"Python {text}, the build needs 3.10 or newer",
                "Install Python 3.10 or newer from your distribution's packages (Ubuntu 22.04, Debian 12, Fedora 35, "
                "SteamOS 3 and later have it), then start again.")


def check_sdl2(f):
    if f.sdl2():
        return item("sdl2", "ok", "the system's SDL2 opens")
    return item("sdl2", "warn", "no libSDL2-2.0.so.0: the port builds, the game will not start",
                "Install SDL2 from your distribution's packages (Debian and Ubuntu: libsdl2-2.0-0, Fedora: SDL2, "
                "Arch: sdl2) before playing.")


def check(root, work, game=None, need_bytes=None, online=False, only=None, facts=None):
    """[{item, status, detail, fix}] in ITEMS' order; only: the item names to run (default every one that applies
    to this system)."""
    f = facts or Facts()
    win = f.system() == "windows"
    want = set(only) if only else set(ITEMS)
    plan = [("path", lambda: check_path(f, root, work, game)),
            ("space", lambda: check_space(f, root, work, game, need_bytes)),
            ("memory", lambda: check_memory(f)),
            ("cpu", lambda: check_cpu(f, root)),
            ("vulkan", lambda: check_vulkan(f))]
    if win:
        plan += [("vcruntime", lambda: check_vcruntime(f)), ("unpack", lambda: check_unpack(f))]
    if online:
        plan.append(("github", lambda: check_github(f)))
    if not win:
        plan += [("python", lambda: check_python(f)), ("sdl2", lambda: check_sdl2(f))]
    out = []
    for name, run in plan:
        if name not in want:
            continue
        try:
            out.append(run())
        except Exception as e:   # noqa: BLE001  (an exam that cannot answer never stops the install)
            out.append(item(name, "ok", f"not checked: {type(e).__name__}"))
    return out


def result(items):
    return max((i["status"] for i in items), key=ORDER.get, default="ok")


def lines(items):
    out = []
    for i in items:
        out.append(f"item={i['item']} status={i['status']}")
        out.append(f"detail={i['detail']}")
        if i["fix"]:
            out.append(f"fix={i['fix']}")
    out.append(f"result={result(items)}")
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=ROOT, help="the port's folder (default: this tree)")
    ap.add_argument("--work", help="its work folder (default: KZ_WORK, else ROOT/work)")
    ap.add_argument("--game", help="the player's copy (a folder or a file), for its drive")
    ap.add_argument("--need-bytes", type=int, metavar="N",
                    help="bytes the copy's route writes into the work folder (tools/release/intake.py need_bytes)")
    ap.add_argument("--online", action="store_true",
                    help="the install needs a download and is about to start: also check that GitHub answers")
    ap.add_argument("--only", help="comma-separated items to run: " + ",".join(ITEMS))
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(encoding="utf-8", errors="replace")
    only = [x for x in re.split(r"[,\s]+", a.only or "") if x]
    bad = [x for x in only if x not in ITEMS]
    if bad or (a.need_bytes is not None and a.need_bytes < 0):
        print(f"precheck: unknown item {', '.join(bad)}" if bad else "precheck: --need-bytes must be 0 or more",
              file=sys.stderr)
        return 2
    root = os.path.abspath(a.root)
    work = os.path.abspath(a.work or os.environ.get("KZ_WORK") or os.path.join(root, "work"))
    items = check(root, work, a.game and os.path.abspath(a.game), a.need_bytes, a.online, only or None)
    print("\n".join(lines(items)), flush=True)
    return 1 if result(items) == "fail" else 0


if __name__ == "__main__":
    sys.exit(main())

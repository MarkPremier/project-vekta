#!/usr/bin/env python3
"""Host test for tools/release/precheck.py (the PC exam before an install): with made-up answers from the OS (a Facts
whose methods return what each case needs), each item says ok, warn or fail as it should, every warn and fail has
one sentence that says what to do, the worst item is the result, the Windows-only and Linux-only items appear only
there, GitHub is asked only with online=True, and the CLI prints item/detail/fix lines and result= last. Also the real
exam on this machine finishes in seconds. No game data, no network, writes only in its own temporary folder."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "release"))
spec = importlib.util.spec_from_file_location("precheck", os.path.join(ROOT, "tools", "release", "precheck.py"))
precheck = importlib.util.module_from_spec(spec)
spec.loader.exec_module(precheck)
GIB = precheck.GIB
fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


class Fake(precheck.Facts):
    """A healthy Linux PC unless a case changes one answer."""

    def __init__(self, **kw):
        super().__init__(environ=kw.pop("environ", {}))
        self.a = dict(system="linux", free=100 * GIB, kind="fixed", ram=16 * GIB, cpu=3, need=3, vulkan=True,
                      vc=[], tools=["tar.exe"], build=22631, github=None, py=(3, 12, 1), sdl2=True, drives={})
        self.a.update(kw)
        self.asked_github = 0

    def system(self):
        return self.a["system"]

    def drive(self, path):
        return self.a["drives"].get(path, "d0")

    def drive_name(self, path):
        return "C:" if self.a["system"] == "windows" else "/"

    def free_bytes(self, path):
        return self.a["free"]

    def drive_kind(self, path):
        k = self.a["kind"]
        return k(path) if callable(k) else k

    def available_ram(self):
        return self.a["ram"]

    def cpu_need(self):
        return self.a["need"]

    def cpu_level(self, root):
        return self.a["cpu"]

    def vulkan(self):
        return self.a["vulkan"]

    def vcruntime_missing(self):
        return self.a["vc"]

    def unpack_tools(self):
        return self.a["tools"]

    def windows_build(self):
        return self.a["build"]

    def github(self):
        self.asked_github += 1
        return self.a["github"]

    def python_version(self):
        return self.a["py"]

    def sdl2(self):
        return self.a["sdl2"]


def run(f, root="/games/Project Vekta A\u00e7\u00e3o", work=None, **kw):
    items = precheck.check(root, work or os.path.join(root, "work"), facts=f, **kw)
    return {i["item"]: i for i in items}, precheck.result(items)


def sentence(i):
    return i["fix"].endswith(".") and "\n" not in i["fix"] and len(i["fix"]) > 20


# a healthy Linux PC: everything ok, a path with a space and an accent included (fixed since #84, #130, #195)
got, res = run(Fake())
check(res == "ok", f"a healthy PC: result ok, got {res}: {got}")
check(list(got) == ["path", "space", "memory", "cpu", "vulkan", "python", "sdl2"],
      f"Linux items in order, no Windows ones and no GitHub without online: {list(got)}")
check(all(i["fix"] == "" for i in got.values()), "an ok item has no fix")

# path: [ ] ; and OneDrive fail (check-game-files.py's place_problems), a removable drive warns
with tempfile.TemporaryDirectory() as t:
    got, res = run(Fake(), root=os.path.join(t, "Vekta [1]"))
    check(got["path"]["status"] == "fail" and "[ ] ;" in got["path"]["fix"] and sentence(got["path"]),
          f"[ ] in the path fails with a fix: {got['path']}")
    od = os.path.join(t, "OneDrive - Contoso")
    got, res = run(Fake(environ={"OneDriveCommercial": od}), root=os.path.join(od, "Vekta"))
    check(got["path"]["status"] == "fail" and "OneDrive" in got["path"]["fix"] and res == "fail",
          f"a port inside OneDrive fails: {got['path']}")
got, res = run(Fake(kind="removable", system="windows"))
check(got["path"]["status"] == "warn" and "fixed drive" in got["path"]["fix"] and res == "warn",
      f"a port on a removable drive warns (Windows: its letter can change): {got['path']}")
got, res = run(Fake(kind="removable"))
check(got["path"]["status"] == "warn" and got["path"]["fix"] == "The port is on a removable drive (an SD card or USB "
      "drive). Keep it connected while it builds and when you play." and "letter" not in got["path"]["fix"],
      f"Linux (a Steam Deck's SD card): keep it connected, no drive letters: {got['path']}")
got, _ = run(Fake(kind=lambda p: "removable" if p.startswith("/media") else "fixed"), game="/media/usb/BCES01743")
check(got["path"]["status"] == "ok" and "copies it" in got["path"]["detail"],
      f"the game on a removable drive is said, not refused (the install copies it): {got['path']}")

# space: the work folder's drive against the build plus need_bytes; DEFAULT_BYTES without it; per drive
got, _ = run(Fake(free=4 * GIB))
check(got["space"]["status"] == "fail" and sentence(got["space"]),
      f"4 GB free with no need_bytes (default {precheck.DEFAULT_BYTES['linux'] / GIB} GB) fails: {got['space']}")
got, _ = run(Fake(free=7 * GIB // 2), need_bytes=GIB // 2)
check(got["space"]["status"] == "warn", f"3.5 GB free for the build plus 0.5 GB: warn (less than 1 GB spare): "
      f"{got['space']}")
got, _ = run(Fake(free=20 * GIB), need_bytes=7 * GIB)
check(got["space"]["status"] == "ok" and "9.5 GB needed" in got["space"]["detail"],
      f"20 GB free for the disc route's 7 GB and the build: ok, the need said: {got['space']}")
got, _ = run(Fake(free=10 * GIB, drives={"/w": "d1", "/r": "d2"}), root="/r", work="/w", need_bytes=7 * GIB)
check(got["space"]["status"] == "warn" and got["space"]["detail"].count("needed") == 1,
      f"only the work folder's drive needs space: {got['space']}")

# memory: firstrun's job budget (#209)
got, _ = run(Fake(ram=GIB * 9 // 10))
check(got["memory"]["status"] == "fail" and sentence(got["memory"]), f"0.9 GB available fails: {got['memory']}")
got, _ = run(Fake(ram=GIB * 5 // 4))
check(got["memory"]["status"] == "warn" and "1 compile job" in got["memory"]["detail"],
      f"1.25 GB available: the build runs one job (it was refused below 1.5 GB), warn: {got['memory']}")
got, _ = run(Fake(ram=5 * GIB))
check(got["memory"]["status"] == "warn" and "1 compile job" in got["memory"]["detail"],
      f"5 GB available: one job, warn: {got['memory']}")
got, _ = run(Fake(ram=None))
check(got["memory"]["status"] == "ok", f"memory not known: ok, said: {got['memory']}")

# cpu: below the build's x86-64 level fails (#133); not known is ok
got, res = run(Fake(cpu=2))
check(got["cpu"]["status"] == "fail" and "AVX2" in got["cpu"]["detail"] and res == "fail",
      f"an x86-64-v2 CPU fails for a v3 build: {got['cpu']}")
got, _ = run(Fake(cpu=None))
check(got["cpu"]["status"] == "ok" and "not checked" in got["cpu"]["detail"], f"CPU not known: {got['cpu']}")

# vulkan, sdl2: warn (the build does not need them, the game does); python below 3.10 fails
got, _ = run(Fake(vulkan=False, sdl2=False, py=(3, 9, 18)))
check(got["vulkan"]["status"] == "warn" and "driver" in got["vulkan"]["fix"], f"no Vulkan loader warns: {got['vulkan']}")
check(got["sdl2"]["status"] == "warn" and "libsdl2" in got["sdl2"]["fix"], f"no SDL2 warns: {got['sdl2']}")
check(got["python"]["status"] == "fail" and "3.10" in got["python"]["fix"], f"Python 3.9 fails: {got['python']}")

# Windows: vcruntime and unpack, no python/sdl2 items
got, res = run(Fake(system="windows", vc=["msvcp140.dll"], tools=[], build=19045))
check(list(got) == ["path", "space", "memory", "cpu", "vulkan", "vcruntime", "unpack"], f"Windows items: {list(got)}")
check(got["vcruntime"]["status"] == "warn" and precheck.VCREDIST_URL in got["vcruntime"]["fix"],
      f"a missing VC++ runtime warns with Microsoft's link (#136): {got['vcruntime']}")
check(got["unpack"]["status"] == "ok" and "7zr.exe" in got["unpack"]["detail"],
      f"Windows 10 without 7-Zip: 7zr.exe is said, ok (#203): {got['unpack']}")
got, _ = run(Fake(system="windows", tools=["tar.exe", "7z.exe"]))
check("installed 7-Zip" in got["unpack"]["detail"], f"an installed 7-Zip is named: {got['unpack']}")

# github: only when online
f = Fake()
run(f)
check(f.asked_github == 0, "GitHub is not asked without online")
got, _ = run(Fake(github="URLError"), online=True)
check(got["github"]["status"] == "warn" and sentence(got["github"]), f"GitHub unreachable warns: {got['github']}")

# an item that raises is "not checked", never a crash
class Broken(Fake):
    def vulkan(self):
        raise OSError("boom")


got, _ = run(Broken())
check(got["vulkan"]["status"] == "ok" and "not checked" in got["vulkan"]["detail"], f"a broken check: {got['vulkan']}")

# only=
got, _ = run(Fake(), only=["space", "cpu"])
check(list(got) == ["space", "cpu"], f"only: {list(got)}")

# the lines and the CLI on this machine: in seconds, result= last, exit 0 or 1
lines = precheck.lines([precheck.item("cpu", "fail", "x", "Do this.")])
check(lines == ["item=cpu status=fail", "detail=x", "fix=Do this.", "result=fail"], f"lines: {lines}")
with tempfile.TemporaryDirectory() as t:
    t0 = time.monotonic()
    p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "release", "precheck.py"), "--root", ROOT,
                        "--work", os.path.join(t, "work dir \u00e9"), "--need-bytes", "1000"],
                       capture_output=True, text=True, encoding="utf-8", timeout=60)
    secs = time.monotonic() - t0
    out = p.stdout.splitlines()
    check(p.returncode in (0, 1) and out and out[-1].startswith("result="), f"CLI: rc {p.returncode}, {p.stdout}"
          f"{p.stderr}")
    check(all(ln.split("=", 1)[0] in ("item", "detail", "fix", "result") for ln in out), f"CLI keys: {out}")
    check(secs < 20, f"the exam takes seconds, not {secs:.1f} s")
    check(not os.path.exists(os.path.join(t, "work dir \u00e9")), "the exam writes nothing (no work folder made)")
    p = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "release", "precheck.py"), "--only", "nope"],
                       capture_output=True, text=True)
    check(p.returncode == 2, f"an unknown item is a bad argument: {p.returncode}")

print("test_precheck: " + ("ok" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)

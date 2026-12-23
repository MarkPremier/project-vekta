#!/usr/bin/env python3
"""Host test for tools/switches.py: docs/dev/switches.md is what the code gives (a new getenv needs a regenerated
index), and the scanner finds a switch in the port, one a patch adds, and the docs that name it."""
import importlib.util
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
TOOL = os.path.join(ROOT, "tools", "switches.py")
fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


r = subprocess.run([sys.executable, TOOL, "--check"], capture_output=True, text=True)
check(r.returncode == 0, "docs/dev/switches.md is current: " + r.stdout.strip()[-400:])

# A tree of its own: one switch in the port, one added by a patch (and one only removed by it), one named in a doc.
with tempfile.TemporaryDirectory() as t:
    for d in ("tools", "port/kz1hd/native_ppu", "port/kz1hd/build/x", "port/patches", "docs/dev"):
        os.makedirs(os.path.join(t, d))
    open(os.path.join(t, "port/kz1hd/native_ppu/a.cpp"), "w").write('const char* e = getenv("KZ_TEST_A");\n')
    open(os.path.join(t, "port/kz1hd/build/x/gen.c"), "w").write('getenv("KZ_IN_BUILD");\n')
    open(os.path.join(t, "port/patches/series"), "w").write("# order\n2999-test.patch\n3000-test.patch\n")
    open(os.path.join(t, "port/patches/2999-test.patch"), "w").write(
        '+++ b/x.c\n+    if (getenv("PS3_TEST_B")) x();\n+    if (getenv("PS3_LATER_GONE")) z();\n'
        '-    if (getenv("PS3_GONE")) y();\n')
    open(os.path.join(t, "port/patches/3000-test.patch"), "w").write(
        '--- a/x.c\n-    if (getenv("PS3_LATER_GONE")) z();\n')
    open(os.path.join(t, "AGENTS.md"), "w").write("Run with KZ_TEST_A=1.\n")
    open(os.path.join(t, "docs/dev/testing.md"), "w").write("`PS3_TEST_B=1` does b.\n")
    spec = importlib.util.spec_from_file_location("switches", TOOL)
    sw = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(sw)
    sw.ROOT = t
    sw.OUT = os.path.join(t, "docs", "dev", "switches.md")
    text = sw.render()
    check("| `KZ_TEST_A` | [native_ppu/a.cpp](../../port/kz1hd/native_ppu/a.cpp) | [AGENTS.md](../../AGENTS.md) |" in text,
          "a port switch, its file and the doc naming it:\n" + text)
    check("| `PS3_TEST_B` | patch 2999 | [testing.md](testing.md) |" in text, "a switch a patch adds")
    check("PS3_GONE" not in text, "a getenv a patch removes is not listed")
    check("PS3_LATER_GONE" not in text, "a switch one patch adds and a later patch removes is not listed")
    check("KZ_IN_BUILD" not in text, "build folders are not scanned")
    check("2 switches: 1 read in" in text and "0 named in no doc" in text, "the counts")
    open(sw.OUT, "w").write(text)
    sys.argv = ["switches.py", "--check"]
    check(sw.main() == 0, "--check passes on what it wrote")
    open(os.path.join(t, "port/kz1hd/native_ppu/a.cpp"), "a").write('getenv("KZ_NEW");\n')
    check(sw.main() == 1, "--check fails once the code reads a switch the index does not list")

print("test_switches:", "FAIL" if fails else "ok")
sys.exit(1 if fails else 0)

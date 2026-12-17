#!/usr/bin/env python3
"""Host test for the files that hold keys and that no download carries (patch 4023, kzbuild.LEFT_OUT): ps3recomp
without libs/filesystem/edat.c and runtime/ppu/sdata_decrypt.h, as the source archive has it (pack_source.py), still
takes the whole patch series (tools/kzbuild.py patch skips those two where they are missing), and gives the patched
tree the repository gives, less those two files. The patched tree's build no longer uses them (CMakeLists.txt leaves
edat.c out, ppu_fs.cpp no longer includes sdata_decrypt.h). On that tree, less every ps3recomp file the source archive
leaves out, no file includes one that is left out, and ps3recomp's own tests that touch the EDAT reader, the SDATA
files or the SPU job modules pass (tools/tests/test_upstream_suite.sh).

Needs work/ps3recomp-patched (tools/ps3recomp-patched.sh; CI runs it first). Writes only to its temporary folder."""
import filecmp
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
sys.path.insert(0, str(ROOT / "tools" / "release"))
import kzbuild  # noqa: E402
import pack_source  # noqa: E402

fails = []


def check(cond, what):
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails.append(what)


have = ROOT / "work" / "ps3recomp-patched"
if not (have / ".patchset").is_file():
    print("test_patch_left_out: no work/ps3recomp-patched: run tools/ps3recomp-patched.sh first")
    sys.exit(1)

check(set(pack_source.LEFT_OUT) >= {f"third_party/ps3recomp/{f}" for f in kzbuild.LEFT_OUT},
      "the source archive leaves out every file kzbuild.LEFT_OUT names")
cml = (have / "CMakeLists.txt").read_text(encoding="utf-8")
fs = (have / "runtime" / "ppu" / "ppu_fs.cpp").read_text(encoding="utf-8")
check("edat\\\\.c$" in cml and (have / "libs" / "filesystem" / "edat_keyless.c").is_file(),
      "the build leaves edat.c out and has edat_keyless.c (patch 4023)")
check('#include "sdata_decrypt.h"' not in fs, "ppu_fs.cpp no longer includes sdata_decrypt.h (patch 4023)")

with tempfile.TemporaryDirectory() as tmp:
    root = pathlib.Path(tmp) / "pv"
    shutil.copytree(ROOT / "port" / "patches", root / "port" / "patches")
    sub = root / "third_party" / "ps3recomp"
    shutil.copytree(ROOT / "third_party" / "ps3recomp", sub, ignore=shutil.ignore_patterns(".git"))
    prefix = "third_party/ps3recomp/"
    gone = sorted(f[len(prefix):] for f in pack_source.LEFT_OUT if f.startswith(prefix))
    for f in gone:
        (sub / f).unlink()
    out = root / "work" / "ps3recomp-patched"
    e = kzbuild.resolve(dict(os.environ, KZ_WORK=str(root / "work"), PS3RECOMP_DIR=str(out)), root=str(root))
    e["KZ_ROOT"] = str(root)
    try:
        kzbuild.cmd_patch(e, None)
        ok = True
    except kzbuild.Fail as err:
        ok = False
        print(str(err)[-2000:])
    check(ok, "the series applies to ps3recomp without the files left out")
    if ok:
        diff = []
        for d, dirs, files in os.walk(have):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in files:
                rel = os.path.relpath(os.path.join(d, f), have).replace(os.sep, "/")
                if rel == ".patchset" or rel.endswith(".pyc") or rel in gone:
                    continue
                if not (out / rel).is_file() or not filecmp.cmp(have / rel, out / rel, shallow=False):
                    diff.append(rel)
        check(not diff, f"the same patched tree, less the files left out: {diff[:10]}")
        check(not any((out / f).exists() for f in kzbuild.LEFT_OUT), "the files left out stay out")
        names = {f.rsplit("/", 1)[-1] for f in gone}
        inc = re.compile(r'^\s*#\s*include\s*"([^"]+)"', re.M)
        bad = []
        for d, dirs, files in os.walk(out):
            for f in files:
                if f.endswith((".c", ".cpp", ".h", ".hpp", ".inc")):
                    text = (pathlib.Path(d) / f).read_text(encoding="utf-8", errors="replace")
                    bad += [f"{f}: {m}" for m in inc.findall(text) if m.rsplit("/", 1)[-1] in names]
        check(not bad, f"no file of the tree includes one that is left out: {bad[:5]}")
        related = sorted(f.stem for f in (out / "tools").glob("test_*.py")
                         if re.search(r"edat|sdata|jobmod", f.read_text(encoding="utf-8", errors="replace"), re.I))
        r = subprocess.run(["bash", str(ROOT / "tools" / "tests" / "test_upstream_suite.sh"), *related],
                           env=dict(os.environ, PS3RECOMP_DIR=str(out)), stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, text=True, errors="replace")
        check(r.returncode == 0 and related,
              f"ps3recomp's tests of those parts pass on the tree without them {related}: {r.stdout[-1500:]}")

print("test_patch_left_out:", "FAIL" if fails else "ok")
sys.exit(1 if fails else 0)

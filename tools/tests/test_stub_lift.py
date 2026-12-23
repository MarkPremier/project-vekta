#!/usr/bin/env python3
"""Host test for CI's hostile-path build pieces: tools/stub_lift.py writes work/lift/gen in the shape the build reads
(ppu_recomp.h with ps3recomp's header preamble and a declaration of every lifted function name the port's sources
use, a stub source, eboot_id.h, an empty spu folder) from no game file, and replaces an older lift; and
tools/kzbuild.py's KZ_NO_LINK picks only objects and static libraries out of `ninja -t targets all`. The compile
itself runs in CI (.github/workflows/ci.yml, hostile-path jobs). No game data, no network; writes only in its own
temporary folder."""
import importlib.util
import os
import re
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
spec = importlib.util.spec_from_file_location("stub_lift", os.path.join(ROOT, "tools", "stub_lift.py"))
stub = importlib.util.module_from_spec(spec)
spec.loader.exec_module(stub)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import kzbuild  # noqa: E402
fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


names = stub.used_names(os.path.join(ROOT, "port", "kz1hd"))
check(len(names) > 50 and all(re.fullmatch(r"func_[0-9A-Fa-f]{8}(_lifted)?", n) for n in names),
      f"the port's lifted names: {len(names)}")
with tempfile.TemporaryDirectory() as t:
    fake = os.path.join(t, "ps3recomp")
    os.makedirs(os.path.join(fake, "tools"))
    with open(os.path.join(fake, "tools", "ppu_lifter.py"), "w") as f:
        f.write('HEADER_PREAMBLE = """/* preamble */\\ntypedef struct ppu_context ppu_context;\\n"""\n')
    work = os.path.join(t, "work dir \u00e9")
    os.makedirs(os.path.join(work, "lift", "gen"))
    old = os.path.join(work, "lift", "gen", "ppu_recomp_0001.cpp")
    open(old, "w").close()
    got = stub.write(work, fake)
    gen = os.path.join(work, "lift", "gen")
    check(sorted(os.listdir(gen)) == ["eboot_id.h", "ppu_recomp.h", "stub.cpp"], f"gen: {sorted(os.listdir(gen))}")
    check(os.path.isdir(os.path.join(work, "lift", "spu")) and not os.listdir(os.path.join(work, "lift", "spu")),
          "an empty spu folder")
    h = open(os.path.join(gen, "ppu_recomp.h"), encoding="utf-8").read()
    check("/* preamble */" in h and all(f"void {n}(ppu_context* ctx);" in h for n in got), "the header")
    check("KZ_EBOOT_SIZE 0LL" in open(os.path.join(gen, "eboot_id.h")).read(), "eboot_id.h of nothing")
    check(kzbuild.lift_defs({"KZ_WORK": work, "PS3RECOMP_DIR": fake})[-1] == "-DKZ_EDITION=US",
          "kzbuild takes the stand-in lift")

listing = """KZ1HD: CXX_EXECUTABLE_LINKER__KZ1HD_
CMakeFiles/KZ1HD.dir/main.cpp.o: CXX_COMPILER__KZ1HD_unscanned_
ps3recomp_sdk/libps3recomp_runtime.a: CXX_STATIC_LIBRARY_LINKER__ps3recomp_runtime_
CMakeFiles/KZ1HD.dir/app.rc.obj: RC_COMPILER__KZ1HD_
all: phony
install: phony
kz_version.h: CUSTOM_COMMAND
"""
check(kzbuild.objects_only(listing) == ["CMakeFiles/KZ1HD.dir/main.cpp.o", "ps3recomp_sdk/libps3recomp_runtime.a",
                                        "CMakeFiles/KZ1HD.dir/app.rc.obj"], f"objects: {kzbuild.objects_only(listing)}")
query = """KZ1HD:
  input: CXX_EXECUTABLE_LINKER__KZ1HD_
    CMakeFiles/KZ1HD.dir/main.cpp.o
    CMakeFiles/KZ1HD.dir/app.rc.obj
    | ps3recomp_sdk/libps3recomp_runtime.a
    | ps3recomp_sdk/libps3recomp_runtime.a
    || kz_version.h
  outputs:
    all
"""
check(kzbuild.link_inputs(query) == ["CMakeFiles/KZ1HD.dir/main.cpp.o", "CMakeFiles/KZ1HD.dir/app.rc.obj",
                                     "ps3recomp_sdk/libps3recomp_runtime.a"],
      f"KZ_NO_LINK builds the program's link inputs only, not ps3recomp's own tests: {kzbuild.link_inputs(query)}")
print("test_stub_lift: " + ("ok" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)

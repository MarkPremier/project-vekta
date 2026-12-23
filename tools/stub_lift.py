#!/usr/bin/env python3
"""A stand-in lift for CI: the generated header and sources the port's build reads from work/lift, made without any
game file, so that everything but the final link (the runtime, its libraries and the port's own sources) compiles in
a pull request's CI job (.github/workflows/ci.yml, hostile-path).

    tools/stub_lift.py [--work DIR] [--ps3recomp DIR]

Writes WORK/lift/gen (default work/lift/gen) as tools/kzbuild.py lift would leave it in shape, not in content:
  ppu_recomp.h   the header preamble of the pinned, patched ppu_lifter.py (HEADER_PREAMBLE: the memory model, the
                 context, the function table's declaration), then a declaration `void NAME(ppu_context* ctx);` for
                 every lifted function name the port's own sources use (func_XXXXXXXX and their _lifted twins);
  stub.cpp       one translation unit including that header: the function table with only its sentinel;
  eboot_id.h     a size and SHA-256 of nothing (the zero-length input), so main.cpp's check compiles.
WORK/lift/spu is left empty: with no lifted SPU image the build configures and compiles without them (the CMake
file's "Lifted SPU: none found"). Nothing of the game is read or written: the names come from port/kz1hd's sources,
the preamble from ps3recomp. The program cannot be linked from it (the lifted functions have no bodies), so CI builds
every object (`ninja` with every target but KZ1HD's link: see ci.yml). Standard library only.
"""
import argparse
import hashlib
import importlib.util
import os
import re
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NAME_RX = re.compile(r"\bfunc_[0-9A-Fa-f]{8}(?:_lifted)?\b")
SOURCE_EXT = (".c", ".cpp", ".h", ".hpp", ".inc")


def used_names(port):
    """The lifted functions' names port/kz1hd's sources mention, sorted."""
    names = set()
    for d, _, files in os.walk(port):
        for f in files:
            if f.endswith(SOURCE_EXT):
                with open(os.path.join(d, f), encoding="utf-8", errors="replace") as fh:
                    names.update(NAME_RX.findall(fh.read()))
    return sorted(names)


def header_preamble(ps3recomp):
    """ppu_lifter.HEADER_PREAMBLE from the patched ps3recomp (imported, not run)."""
    path = os.path.join(ps3recomp, "tools", "ppu_lifter.py")
    if not os.path.isfile(path):
        raise SystemExit(f"stub_lift: no {path}: run tools/ps3recomp-patched.sh first")
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location("ppu_lifter_for_stub", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.HEADER_PREAMBLE


def write(work, ps3recomp, port=None):
    port = port or os.path.join(ROOT, "port", "kz1hd")
    gen, spu = os.path.join(work, "lift", "gen"), os.path.join(work, "lift", "spu")
    shutil.rmtree(gen, ignore_errors=True)
    shutil.rmtree(spu, ignore_errors=True)
    os.makedirs(gen)
    os.makedirs(spu)
    names = used_names(port)
    with open(os.path.join(gen, "ppu_recomp.h"), "w", encoding="utf-8", newline="\n") as f:
        f.write("/* tools/stub_lift.py: a stand-in for CI, not a lift */\n")
        f.write(header_preamble(ps3recomp))
        f.write("#ifdef __cplusplus\nextern \"C\" {\n#endif\n")
        f.writelines(f"void {n}(ppu_context* ctx);\n" for n in names)
        f.write("#ifdef __cplusplus\n}\n#endif\n")
    with open(os.path.join(gen, "stub.cpp"), "w", encoding="utf-8", newline="\n") as f:
        f.write('/* tools/stub_lift.py: the function table with only its sentinel */\n#include "ppu_recomp.h"\n'
                'extern "C" const func_entry function_table[] = {{0, nullptr, nullptr}};\n'
                'extern "C" const uint64_t function_table_count = 0;\n')
    with open(os.path.join(gen, "eboot_id.h"), "w", encoding="utf-8", newline="\n") as f:
        f.write("/* tools/stub_lift.py: no EBOOT */\n"
                f'#define KZ_EBOOT_SHA256 "{hashlib.sha256(b"").hexdigest()}"\n#define KZ_EBOOT_SIZE 0LL\n')
    return names


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--work", default=os.environ.get("KZ_WORK") or os.path.join(ROOT, "work"))
    ap.add_argument("--ps3recomp", help="the patched ps3recomp (default WORK/ps3recomp-patched)")
    a = ap.parse_args(argv)
    names = write(a.work, a.ps3recomp or os.path.join(a.work, "ps3recomp-patched"))
    print(f"stub lift: {len(names)} function names declared in {os.path.join(a.work, 'lift', 'gen', 'ppu_recomp.h')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Stand-in files for testing the Windows setup program's pages and its build in the wizard without the game:

    tools/release/fake_game_files.py DIR

Writes into DIR a game folder NPUA80856 whose PARAM.SFO holds only TITLE_ID, and EBOOT.elf and data_ps3.psarc
with the right first bytes and the tested sizes (tools/check-game-files.py; the archive is a sparse 3 GB
file where the file system allows) but no content. The setup program takes them, and the build's first step then
refuses them by their SHA-256: release.yml runs that path on the Windows runner. Nothing here comes from the game.
Prints the three setup switches (/GAME= /EBOOT= /PSARC=), one per line. Standard library only.
"""
import importlib.util
import os
import struct
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("cgf", os.path.join(os.path.dirname(HERE), "check-game-files.py"))
cgf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cgf)
SIZES = {label: size for label, _p, size, *_ in cgf.FILES}
TITLE = "NPUA80856"


def sfo(fields):
    """A PARAM.SFO with UTF-8 string fields (format 0x0204): header, index, key table, data table."""
    keys = b"".join(k.encode() + b"\0" for k in fields)
    keys += b"\0" * (-len(keys) % 4)
    index, data, koff = b"", b"", 0
    for k, v in fields.items():
        raw = v.encode() + b"\0"
        size = len(raw) + (-len(raw) % 4)
        index += struct.pack("<HHIII", koff, 0x0204, len(raw), size, len(data))
        data += raw + b"\0" * (size - len(raw))
        koff += len(k) + 1
    kt = 20 + len(index)
    return struct.pack("<4sIIII", b"\0PSF", 0x101, kt, kt + len(keys), len(fields)) + index + keys + data


def eboot_elf(sdk, tail=b"stand-in code and data"):
    """A stand-in ELF64 big-endian file with nothing of a program in it but its process parameters (one segment of
    type 0x60000001: size, magic, version and the SDK version word sdk), then tail. For the host tests of the copies
    signed again for an older system software (tools/edition_map.py resigned_eboot)."""
    param = struct.pack(">IIII", 0x24, 0x13BCC5F6, 0x00330000, sdk) + b"\0" * 0x14
    head = b"\x7fELF\x02\x02\x01\x66" + b"\0" * 8 + struct.pack(">HHIQQQIHHHHHH", 2, 21, 1, 0, 0x40, 0, 0, 0x40, 0x38,
                                                               1, 0x40, 0, 0)
    ph = struct.pack(">IIQQQQQQ", 0x60000001, 0, 0x78, 0, 0, len(param), len(param), 8)
    return head + ph + param + tail


def stand_in(path, magic, size):
    with open(path, "wb") as f:
        f.write(magic)
        f.truncate(size)


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print(__doc__.split("\n\n")[1], file=sys.stderr)
        return 2
    d = os.path.abspath(argv[0])
    game = os.path.join(d, TITLE)
    os.makedirs(os.path.join(game, "USRDIR"), exist_ok=True)
    with open(os.path.join(game, "PARAM.SFO"), "wb") as f:
        f.write(sfo({"TITLE_ID": TITLE}))
    files = {"eboot": ("EBOOT.elf", b"\x7fELF"), "psarc": ("data_ps3.psarc", b"PSAR")}
    out = {"GAME": game}
    for opt, (name, magic) in files.items():
        out[opt.upper()] = os.path.join(d, name)
        stand_in(out[opt.upper()], magic, SIZES[name])
    for k, v in out.items():
        print(f"/{k}={v}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

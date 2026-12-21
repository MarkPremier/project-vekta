"""Synthetic AllWeapons lump, including an unrelated mesh and non-position data."""
import os
from pathlib import Path
from struct import pack
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))
import kzbuild

LUMP = "LocalCache.PS3/Lumps/AllWeapons.Default.core"


def core(scale=1., duplicate=False):
    strings = b""
    for value in (b"RegularStaticMeshResource", b"other" * 14000,
                  b"source:weapons/player/m_82_modular_system/effects/flare.CoreText"):
        strings += pack(">I", len(value)) + value
        strings += bytes(-len(strings) % 4)
    prefix = b"Core<1.79><PSX3>" + pack(">III", 0, len(strings), 3) + strings

    def mesh(name, factor):
        base = bytes(16) + pack(">I", name) + bytes(44)
        vertices = b"".join(pack(">3fI2f", factor * x, -factor, 0., 0xff00ff00, 0.25, 1.) for x in range(3))
        return base + pack(">5I", 1, 7, 3, 0xa1, 1) + vertices + pack(">II3H", 3, 1, 0, 1, 2) + bytes(14)

    first, second = mesh(2 if duplicate else 1, 1.), mesh(2, scale)
    group = pack(">10I", 0, 2, 0, 0, 0, 0, len(first), 42, len(second), 43)
    group += bytes(-(len(prefix) + 4 + len(group)) % 16)
    return prefix + pack(">I", len(group)) + group + first + bytes(-len(first) % 16) + second + bytes(-len(second) % 16) + b"\xff" * 4


def archive(payload):
    files = [(LUMP + "\nintro.avi").encode(), payload, b"movie"]
    chunks = [[raw[i:i + 65536] for i in range(0, len(raw), 65536)] for raw in files]
    offset = 32 + 30 * len(files) + 2 * sum(map(len, chunks))
    header = pack(">4sI4sIIIII", b"PSAR", 0x10004, b"zlib", offset, 30, len(files), 65536, 2)
    sizes = body = b""
    i = 0
    for raw, parts in zip(files, chunks):
        header += bytes(16) + pack(">I", i) + len(raw).to_bytes(5, "big") + offset.to_bytes(5, "big")
        for part in parts:
            block = zlib.compress(part)
            sizes += pack(">H", len(block))
            body += block
            offset += len(block)
            i += 1
    return header + sizes + body


class Flash(unittest.TestCase):
    def test_vfs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "original.psarc"
            original = archive(core())
            src.write_bytes(original)
            (root / "PARAM.SFO").touch()
            (root / "EBOOT.elf").touch()
            vfs = root / "vfs"
            env = dict(os.environ, KZ_GAME=tmp, KZ_ROOT=str(ROOT), KZ_EBOOT=str(root / "EBOOT.elf"),
                       KZ_PSARC=str(src), KZ_VFS=str(vfs))
            dest = vfs / "PS3_GAME" / "USRDIR" / "data_ps3.psarc"
            dest.parent.mkdir(parents=True)
            os.link(src, dest)
            args = SimpleNamespace(m82_flash=True)
            kzbuild.cmd_vfs(env, args)
            self.assertEqual(src.read_bytes(), original)
            self.assertEqual((dest.parent / "intro.avi").read_bytes(), b"movie")
            subprocess.run([sys.executable, str(ROOT / "tools/psarc_ls.py"), str(dest), tmp, LUMP], check=True)
            self.assertEqual((root / LUMP).read_bytes(), core(1.35))
            modified = dest.read_bytes()
            for bad in (core(duplicate=True), core().replace(b"flare", b"other"), core()[:-30]):
                src.write_bytes(archive(bad))
                with self.assertRaises(kzbuild.Fail):
                    kzbuild.cmd_vfs(env, args)
                self.assertEqual(dest.read_bytes(), modified)
            src.write_bytes(original)
            kzbuild.cmd_vfs(env, None)
            self.assertEqual(dest.read_bytes(), original)

            # A prepared EDAT install uses the same copy path. Switching off
            # restores the EDAT link and removes the modified archive.
            from unittest.mock import patch
            edat = root / "USRDIR" / kzbuild.EDAT_NAME
            edat.parent.mkdir()
            edat.write_bytes(b"test")
            env["KZ_PSARC"] = str(root / "absent")
            with patch.object(kzbuild, "prepared_archive", return_value=str(src)):
                kzbuild.cmd_vfs(env, args)
                self.assertEqual(dest.read_bytes(), modified)
                kzbuild.cmd_vfs(env, None)
            self.assertFalse(dest.exists())
            self.assertEqual((dest.parent / edat.name).read_bytes(), b"test")


if __name__ == "__main__":
    unittest.main()

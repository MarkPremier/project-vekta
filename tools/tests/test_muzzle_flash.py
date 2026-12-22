"""Exercise the launcher against synthetic PSARC entries, with no game data."""

import re
import struct
import zlib
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import muzzle_flash as flash  # noqa: E402


class Style(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cwd = Path(tmp.name)
        self.base = self.cwd / "vfs"
        self.env = {"KZ_VFS": str(self.base)}
        self.ini = self.cwd / "kz1hd_pc.ini"
        self.rel = Path("PS3_GAME/USRDIR/data_ps3.psarc")
        self.src = self.base / self.rel
        self.src.parent.mkdir(parents=True)
        names = b"dir/AllWeapons.Default.core"
        header = struct.pack(">4sI4sIIIII", b"PSAR", 0x10004, b"zlib", 96, 30, 2, 65536, 2)

        def entry(i, size, start):
            return bytes(16) + struct.pack(">I", i) + size.to_bytes(5, "big") + start.to_bytes(5, "big")

        self.original = (
            header
            + entry(0, len(names), 96)
            + entry(1, 4, 96 + len(names))
            + struct.pack(">HH", len(names), 4)
            + names
            + b"test"
        )
        self.src.write_bytes(self.original)

    def test_no_game(self):
        self.assertIsNone(flash.select({"KZ_VFS": str(self.cwd / "missing")}))

    def test_archive_still_encrypted(self):
        # the disc package's folder before kzbuild.py's data step: only the .edat is there
        self.src.rename(self.src.with_name("data_ps3.psarc.edat"))
        self.ini.write_text("muzzle_flash=ps2")
        self.assertIsNone(flash.choose(self.env, self.fail, self.cwd))
        self.assertFalse((self.cwd / "vfs-flash").exists())

    def test_incompatible(self):
        self.ini.write_text("muzzle_flash=ps2")
        messages = []
        self.assertIsNone(flash.choose(self.env, messages.append, self.cwd))
        self.assertIn("unsupported AllWeapons", messages[0])
        self.assertEqual(self.src.read_bytes(), self.original)
        self.assertFalse((self.cwd / "vfs-flash" / self.rel).exists())

    def test_saved_style(self):
        for text, ps2 in (
            ("", False),
            ("muzzle_flash=ps3", False),
            ("#muzzle_flash=ps2", False),
            ("fps_limit=60\n muzzle_flash = ps2 \n", True),
            ("muzzle_flash=ps2\nmuzzle_flash=ps3", False),
        ):
            self.ini.write_text(text)
            self.assertEqual(flash.wanted(self.cwd), ps2, text)
        self.ini.unlink()
        self.assertFalse(flash.wanted(self.cwd))

    def test_archive_only_for_ps2(self):
        copy = self.cwd / "vfs-flash" / self.rel
        with patch.object(flash, "edit_core", side_effect=lambda data: data.extend(b"both")) as edit:
            self.assertIsNone(flash.choose(self.env, self.fail, self.cwd))
            self.assertFalse(copy.parents[2].exists())
            for fps in (60, 30):  # one archive for every frame rate
                self.ini.write_text(f"muzzle_flash=ps2\nfps_limit={fps}")
                mount = flash.choose(self.env, self.fail, self.cwd)
                self.assertEqual(Path(mount) / self.rel, copy)
            self.assertEqual(edit.call_count, 1)
            buf = copy.read_bytes()
            offset = int.from_bytes(buf[87:92], "big")
            self.assertEqual(buf[offset:], b"testboth")
            self.ini.write_text("muzzle_flash=ps3")
            self.assertIsNone(flash.choose(self.env, self.fail, self.cwd))
            self.assertFalse(copy.exists())
            self.ini.write_text("muzzle_flash=ps2")
            self.assertEqual(flash.choose(self.env, self.fail, self.cwd), mount)
            self.assertEqual(edit.call_count, 2)
        self.assertEqual(self.src.read_bytes(), self.original)

    def test_other_folder_kept(self):
        other = self.cwd / "vfs-flash" / self.rel
        other.parent.mkdir(parents=True)
        other.write_bytes(b"keep")
        self.assertIsNone(flash.choose(self.env, self.fail, self.cwd))
        self.assertEqual(other.read_bytes(), b"keep")

    def test_extra_block(self):
        with patch.object(flash, "edit_core", side_effect=lambda data: data.extend(bytes(flash.BLOCK))):
            buf = (Path(flash.select(self.env)) / self.rel).read_bytes()
        self.assertEqual(int.from_bytes(buf[12:16], "big"), 98)
        self.assertEqual(int.from_bytes(buf[57:62], "big"), 98)
        offset = int.from_bytes(buf[87:92], "big")
        self.assertEqual(zlib.decompress(buf[offset:]), b"test" + bytes(flash.BLOCK - 4))

    def test_unrelated_folder(self):
        self.ini.write_text("muzzle_flash=ps2")
        other = self.cwd / "vfs-flash" / self.rel
        other.parent.mkdir(parents=True)
        other.write_bytes(b"keep")
        with self.assertRaisesRegex(ValueError, "already in use"):
            flash.select(self.env)
        self.assertEqual(other.read_bytes(), b"keep")

    def test_repeats(self):
        root = Path(__file__).resolve().parents[2]
        header = (root / "port/kz1hd/pc_rates.h").read_text(encoding="utf8")
        repeats = re.search(r"pc_flash_repeats\[PC_FLASH_VARIANTS\] = \{ (.*?) \}", header)
        self.assertEqual(tuple(map(int, repeats[1].split(", "))), flash.REPEATS)
        self.assertIn(f"#define PC_FLASH_VARIANTS {len(flash.REPEATS)}\n", header)

    def test_block(self):
        red = (255, 0, 0)
        self.assertEqual(flash.atlas(struct.pack("<HHI", 0xF800, 0, 0) * 1024), [red] * 16384)
        self.assertEqual(
            flash.bc3([red + (255,)] * 16), b"\xff\xff" + bytes(6) + struct.pack("<HHI", 0xF800, 0xF800, 0)
        )


if __name__ == "__main__":
    unittest.main()

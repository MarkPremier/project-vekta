#!/usr/bin/env python3
"""The disc package's data step on Windows, run under Wine by tools/wine-host-tests.sh with the Windows Python:

  - tools/kzbuild.py klic_from_game hands the game (fake_game_klic.exe, built on the real port/kz1hd/klic_pipe.h) the
    pipe's HANDLE and gets its 20-byte record;
  - rpcs3_import._run_one(key=) gets that key to an RPCS3 that writes on its parent's console but reads the key from
    the standard input it was started with, never from CONIN$ (fake_rpcs3_console.exe, a GUI program, as rpcs3.exe
    --decrypt was seen to on Windows 11 on 2026-12-16): through console_feed.py, which runs it in a hidden console
    with the key on a pipe. A key typed into that console (the feed before 2026-12-16) never reaches the fake, as it
    never reached the real RPCS3;
  - a line of RPCS3's wider than the console comes out on one line of the log (the wrapped rows joined);
  - the key is not on the console's screen (it goes only through pipes), so not in the kept log;
  - a word that is not a key: RPCS3 asks again and stops at once (end of file on the pipe, or console_feed ends it
    when the question comes a second time), not at the watchdog;
  - the watchdog's stop also ends the RPCS3 under console_feed (its job).

    wine python.exe tools/tests/test_console_feed.py FAKE_RPCS3.exe FAKE_GAME.exe

The key is made by the fake game at run time; no key value is in this file. Exit 0 when every check passed.
"""
import ctypes
import os
import shutil
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path[0:0] = [os.path.join(ROOT, "tools", "release"), os.path.join(ROOT, "tools")]
import kzbuild  # noqa: E402
import rpcs3_import  # noqa: E402

failed = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what, flush=True)
    if not ok:
        failed.append(what)


def gone(pid_file):
    """The process whose id is in pid_file has ended (or never started)."""
    try:
        with open(pid_file) as f:
            pid = int(f.read())
    except (OSError, ValueError):
        return True
    k = ctypes.WinDLL("kernel32")
    k.OpenProcess.restype = ctypes.c_void_p
    h = k.OpenProcess(0x00100000, False, pid)   # SYNCHRONIZE
    if not h:
        return True
    try:
        return k.WaitForSingleObject(ctypes.c_void_p(h), 5000) == 0
    finally:
        k.CloseHandle(ctypes.c_void_p(h))


def run(rpcs3, tmp, name, key, watchdog=60):
    prep = os.path.join(tmp, name)
    os.makedirs(os.path.join(prep, "rpcs3"))
    src = os.path.join(prep, "data_ps3.psarc.edat")
    open(src, "wb").close()
    log = os.path.join(prep, "rpcs3-decrypt.log")
    t = time.monotonic()
    with open(log, "wb") as logf:
        rc, timed_out = rpcs3_import._run_one([rpcs3], os.path.join(prep, "rpcs3"), src, src + ".unedat", prep, logf,
                                              watchdog, key=key)
    with open(log, encoding="utf-8", errors="replace") as f:
        text = f.read()
    return src, rc, timed_out, text, time.monotonic() - t


def main(rpcs3, game):
    tmp = tempfile.mkdtemp(prefix="console_feed_")
    try:
        rec, rc, timed_out = kzbuild.klic_from_game([game], tmp, dict(os.environ), os.path.join(tmp, "game.log"), 60)
        check(not timed_out and rc == 0 and len(rec) == 20 and rec[:4] == b"KZK1" and any(rec[4:]),
              f"klic_from_game: the game's record over the pipe HANDLE (exit {rc}, {len(rec)} bytes)")
        key = bytes(rec[4:]).hex().upper()
        rec[:] = bytes(len(rec))

        src, rc, timed_out, text, secs = run(rpcs3, tmp, "good", key)
        try:
            with open(src + ".unedat") as f:
                got = f.read()
        except OSError:
            got = ""
        check(not timed_out and got == key, f"the key reached RPCS3's input (exit {rc}, {secs:.1f} s)")
        check("Enter KLIC of data_ps3.psarc.edat" in text and f"Decrypted {src} -> {src}.unedat" in text,
              "RPCS3's console text is in the kept log, a line wider than the console on one line")
        check(key.lower() not in text.lower() and "<key>" not in text, "the key is not on the console or in the log")
        check(gone(src + ".pid"), "RPCS3 has ended")

        src, rc, timed_out, text, secs = run(rpcs3, tmp, "wrong", "not-a-key", watchdog=60)
        check(not timed_out and secs < 30 and not os.path.exists(src + ".unedat") and "retrying" in text,
              f"a refused key: RPCS3 asks again and stops, not at the watchdog ({secs:.1f} s)")

        os.environ["FAKE_RPCS3_HANG"] = "1"
        src, rc, timed_out, text, secs = run(rpcs3, tmp, "hang", key, watchdog=5)
        del os.environ["FAKE_RPCS3_HANG"]
        check(timed_out and gone(src + ".pid"), "the watchdog's stop ends the RPCS3 under console_feed")
        del key
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    print(f"test_console_feed: {'FAIL ' + str(len(failed)) if failed else 'all passed'}")
    return 1 if failed else 0


if __name__ == "__main__":
    if os.name != "nt" or len(sys.argv) != 3:
        print("run under Windows or Wine: test_console_feed.py FAKE_RPCS3.exe FAKE_GAME.exe", file=sys.stderr)
        sys.exit(2)
    sys.exit(main(os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])))

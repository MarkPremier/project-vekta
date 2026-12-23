#!/usr/bin/env python3
"""Use my RPCS3 install: find Killzone HD (NPUA80856, or the EU edition NPEA00418) and the PS3 system software in the player's RPCS3, and make the
decrypted files the port needs (EBOOT.elf and data_ps3.psarc) by asking that same RPCS3 to decrypt a copy of each
(`rpcs3 --decrypt`) in a folder of the port (work/prep). The port opens no encrypted file itself (since 0.9.0, patch
4023): the game's data_ps3.psarc.edat goes to RPCS3 and comes back as work/prep/data_ps3.psarc. A PlayStation Store
copy's (licence type 2 or 1, bound to the buyer's .rap) is decrypted here. The disc package's (licence type 3, free)
needs the key the game itself passes when it starts, which RPCS3 does not have: --prepare decrypts only the EBOOT and
says `pending=key`, and the install's data step (tools/kzbuild.py data, after the build) starts the game once to get
that key and gives it to the same RPCS3 on its input (decrypt(key=)). On Windows RPCS3 runs in a hidden console of
its own, which console_feed.py reads for its output, and gets the key on its input from there.

    tools/release/rpcs3_import.py --detect  [--rpcs3 DIR] [--out FILE]
    tools/release/rpcs3_import.py --resolve [--rpcs3 DIR] [--exe PATH] [--out FILE]
    tools/release/rpcs3_import.py --prepare [--rpcs3 DIR] [--exe PATH] --work DIR [--out FILE]

Results are `key=value` lines, on stdout or in --out (UTF-8 with a BOM, which Inno Setup reads):
  --detect   status=ok|not_found, root=, source=
  --resolve  status=ok|problems|not_found, root=, title=, game=, edat=, exe=, problem=code|text (one per line)
  --prepare  the same, then status=ok|failed, eboot=, psarc= (the decrypted copies in DIR/prep; the European
             disc's game kept as an installed folder, dev_hdd0/game/BCES01743: its own data_ps3.psarc, where it
             is), pending=key (the archive is made after the build, where psarc= says), problem=
An EBOOT.elf that is the tested one but for the SDK version word of a copy signed again for an older system software
is kept with the tested word put back (edition_map.resigned_eboot, which checks the result's SHA-256).
Exit 0 when status=ok.

Rules (after Project Pyrrhus's rpcs3_import.py):
  - the player's game and RPCS3 folders are only read: the copies, RPCS3's own settings for this run and the results
    are all in DIR/prep (RPCS3_CONFIG_DIR on Windows, XDG_CONFIG_HOME and XDG_CACHE_HOME on Linux point there);
  - no keys and no decryption here: the player's RPCS3 decrypts, with what it already has;
  - RPCS3's exit code proves nothing (it is 0 after a failure too): each result is judged by its size and SHA-256
    against the tested files (docs/GETTING-FILES.md); stdin is the null device and a watchdog ends RPCS3 after
    WATCHDOG seconds without a new result (on Windows it waits on its console for a key when a file does not
    decrypt);
  - log text goes through rpcs3_locate.redact().

Built on rpcs3_locate.py, vendored unchanged from Project Pyrrhus (undecuple, MIT, tools/release/rpcs3_locate.py at
commit 1b11f54; licenses/Project-Pyrrhus-LICENSE.txt). That module is written for disc games listed in RPCS3's
games.yml; Killzone HD is a game installed in dev_hdd0/game, which it finds as an "update" folder and reports with
the problems missing_disc and no_decrypted_eboot. This wrapper drops those two for its titles and does not edit the
module. The `--decrypt` route (copies, redirected settings, null stdin, watchdog, judged by hash) follows Soulbrandt's
docs/90 (JonathanDC64, MIT); the code is written here. Standard library only, Python 3.8+ (rpcs3_locate: 3.11+ for
its own command line; the functions used here run on 3.8).
"""
import argparse
import glob
import hashlib
import json
import ntpath
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.dirname(HERE))
import rpcs3_locate as loc  # noqa: E402  (vendored unchanged from Project Pyrrhus)
import edition_map  # noqa: E402  (tools/edition_map.py: each edition's title ids, sizes and hashes)

TITLE = "NPUA80856"
EU_TITLE = "NPEA00418"
TITLES = (TITLE, EU_TITLE)   # looked for in this order: the US edition when RPCS3 has both
# The European disc (BCES-01743): RPCS3 lists it in games.yml (a folder or an .iso). It goes through the disc route
# (rpcs3_disc.py); resolve only says so, with where RPCS3 has it (#202). A copy of it made into an installed folder
# (dev_hdd0/game/BCES01743) is taken here when RPCS3 has neither of TITLES (eu_disc_installed).
EU_DISC_TITLE = "BCES01743"
# rpcs3_locate's problems that do not apply to a game installed in dev_hdd0/game (see the docstring)
IGNORED = ("missing_disc", "no_decrypted_eboot")
# The tested files (docs/GETTING-FILES.md, tools/check-game-files.py): (input, output, size, SHA-256)
EBOOT = ("EBOOT.BIN", "EBOOT.elf", 19706080, "c81aa91e35a76ff7d856095c392cee98bcc4b01879d7f13e5a389c6ee2d903fc")
# The data archive: the player's RPCS3 opens the game's .edat (a PSN copy's with the buyer's .rap) and writes
# <name>.unedat; a PSN copy's result is the same data_ps3.psarc as the disc copy's (measured 2026-11-19).
# Measured 2026-12-11 (RPCS3 0.0.43-20623, this module's decrypt() on the US disc package's installed .edat, licence
# type 3): with no game running RPCS3 has not the key the game passes at run time, asks for it on its input ("Enter
# KLIC"), gets end of file and exits 0 with no file. So that .edat waits for the data step (pending, see the
# docstring), which gives RPCS3 the key the game passed. Results are judged by SHA-256.
PSARC = ("data_ps3.psarc.edat", "data_ps3.psarc.edat.unedat", 3147174243,
         "341f3c61ee14836047659ebca863ab454fff14f712301ccf8e7f9029deb65d2d")
PSARC_NAME = "data_ps3.psarc"
EXE_RECORD = "rpcs3-exe.json"   # in work/prep: the RPCS3 route's command, for the data step (recorded_exe)
WATCHDOG = 30
WINDOWS = os.name == "nt"
FLATPAK_ID = "net.rpcs3.RPCS3"

HELP = {
    "not_found": "No RPCS3 folder was found. Pick RPCS3's folder (where rpcs3.exe is, or its config folder on "
                 "Linux), or pick your files yourself.",
    "not_rpcs3": "That folder is not an RPCS3 folder (no rpcs3.exe, vfs.yml or games.yml).",
    "no_game": "RPCS3 has no Killzone HD (NPUA80856, or NPEA00418 in Europe) installed in dev_hdd0/game. Install "
               "the game's package from the Killzone Trilogy disc, or your PlayStation Store copy with its licence, "
               "in RPCS3 (see its documentation), then check again.",
    "eu_disc_listed": "RPCS3 has the European Killzone HD disc (BCES01743) in its game list, at the place named "
                      "below. A disc game is not installed in dev_hdd0/game, so this way cannot take it: give "
                      "that disc folder (the one with PS3_GAME in it) or its decrypted image (.iso) when asked "
                      "\"Where is your game?\".",
    "game_incomplete": "The Killzone HD folder in RPCS3 is missing a file (named below). Install the game again in "
                       "RPCS3, then check again.",
    "no_exe": "The RPCS3 program itself was not found (rpcs3.exe, the rpcs3 command, an AppImage or the Flatpak). "
              "Pick it, or pick your files yourself.",
    "no_license": "RPCS3 needs this game's licence file (a .rap in its dev_hdd0/home/00000001/exdata folder) to "
                  "decrypt the file named below, and did not find it. Your copy is the PSN version of the game: "
                  "install its licence in RPCS3 as for playing it (see RPCS3's documentation), then try again.",
    "decrypt_failed": "RPCS3 did not make the file named below. Check that this RPCS3 runs the game, then try again, "
                      "or pick your files yourself.",
    "bad_runtime": "RPCS3 stopped at its start-up check of the Visual C++ runtime: it loaded the DLL named below "
                   "from another program's folder. Install the latest Microsoft Visual C++ 2015-2022 Redistributable "
                   "(x64), start this setup from File Explorer rather than from another program, then try again.",
    "wrong_file": "RPCS3 made the file named below, but it is not the tested one: the game must be NPUA80856 or "
                  "NPEA00418, version 01.00.",
    "no_game_here": "It is not in that folder, which has no PARAM.SFO and no USRDIR. Pick the installed game's "
                    "folder (NPUA80856, or NPEA00418 in Europe), the one with PARAM.SFO and USRDIR in it; or, with no "
                    "RPCS3, your copied disc's folder (with PS3_EXTRA or PS3_GAME in it) or its DATA000.PKG.",
    "games_inside": "It is not in that folder itself (no PARAM.SFO and no USRDIR), but in more than one folder "
                    "inside it (named below). Pick the one to use.",
    "store_pkg": "That folder holds a PlayStation Store copy's licence (a .rap file), not the installed game. Answer "
                 "\"Where is your game?\" with the Store package (.pkg), its .rap in the same folder: the official "
                 "RPCS3 installs it in the port's folder. Or install it in your RPCS3 and pick the game folder RPCS3 installed "
                 "(dev_hdd0/game/NPUA80856, or NPEA00418 in Europe).",
    "game_no_rpcs3": "Its EBOOT.BIN in that folder is encrypted, and no RPCS3 with this game was found to make the "
                     "decrypted copy. Pick the game folder your RPCS3 installed (dev_hdd0/game/NPUA80856, or NPEA00418 "
                     "in Europe), give a decrypted EBOOT.elf too, or pick your copied disc instead.",
}


def _problem(code, detail="", **fmt):
    return {"code": code, "text": HELP[code].format(**fmt) + (f" ({detail})" if detail else "")}


def edat_license(path):
    """The licence type in an .edat's NPD header (big-endian word at 0x08): 3 = free (the disc's package), 2 = local /
    1 = network (a PSN copy, bound to the buyer's .rap); None when not an NPD file."""
    try:
        with open(path, "rb") as f:
            head = f.read(12)
    except OSError:
        return None
    return int.from_bytes(head[8:12], "big") if len(head) == 12 and head[:4] == b"NPD\0" else None


def needs_game_key(path):
    """True for an .edat RPCS3 can decrypt only with the key the game passes at run time: licence type 3 (free, as on
    the disc's package)."""
    return edat_license(path) == 3


def redact_key(text, key):
    """text with every copy of the key's hex (either case) replaced by <key>."""
    return re.sub(re.escape(key), "<key>", text, flags=re.I) if key else text


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


# ---------------------------------------------------------------------------------------------------- the program
def find_exe(root, given=None, home=None):
    """The command that starts the player's RPCS3, as an argv prefix, or None. given (a file the player picked)
    first; then rpcs3.exe in the RPCS3 folder (Windows and portable installs); then the rpcs3 command, an AppImage in
    the usual folders and the Flatpak."""
    if given:
        return [given] if os.path.isfile(given) else None
    home = home or os.path.expanduser("~")
    if root:
        for name in ("rpcs3.exe", "rpcs3"):
            p = os.path.join(root, name)
            if os.path.isfile(p):
                return [p]
    if WINDOWS:
        return None
    p = shutil.which("rpcs3")
    if p:
        return [p]
    images = []
    for d in ("Applications", ".local/bin", "Downloads", "bin", "Games", "AppImages"):
        images += glob.glob(os.path.join(home, d, "*[Rr][Pp][Cc][Ss]3*.AppImage"))
    if images:
        return [max(images, key=os.path.getmtime)]   # the newest one
    if shutil.which("flatpak"):
        r = subprocess.run(["flatpak", "info", FLATPAK_ID], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if r.returncode == 0:
            return ["flatpak", "run", FLATPAK_ID]
    return None


def recorded_exe(prep):
    """The command the RPCS3 route recorded in prep (EXE_RECORD) when it left the archive to the data step, if its
    program is still there; else None."""
    try:
        with open(os.path.join(prep, EXE_RECORD), encoding="utf-8") as f:
            exe = json.load(f)
    except (OSError, ValueError):
        return None
    ok = isinstance(exe, list) and exe and all(isinstance(x, str) for x in exe) and \
        (os.path.isfile(exe[0]) or shutil.which(exe[0]))
    return exe if ok else None


# -------------------------------------------------------------------------------------------------- resolve
def rpcs3_root_of(path, depth=6):
    """The RPCS3 folder a path lies in (the first of it and its parents, up to depth levels, that rpcs3_locate takes
    for RPCS3), else None. A player who points at RPCS3's dev_hdd0/game/NPUA80856, dev_flash or any file in them
    means that RPCS3: rpcs3_locate itself only climbs out of config/, dev_hdd0/ and dev_flash/."""
    if not path:
        return None
    p = os.path.abspath(os.path.expanduser(str(path)))
    if os.path.isfile(p):
        p = os.path.dirname(p)
    for _ in range(depth + 1):
        if os.path.isdir(p) and loc.is_rpcs3(p):
            return p
        up = os.path.dirname(p)
        if up == p:
            break
        p = up
    return None


# Where a portable RPCS3 is unzipped one level deeper than rpcs3_locate looks (it checks D:\Games\*rpcs3* and
# D:\PS3\*rpcs3*, not D:\Games\PS3\*rpcs3*): <fixed drive or home>\<one of these>\<one of these>\*rpcs3*\
NESTED = ("Games", "Emulators", "Emulator", "Emulation", "PS3")


def nested_portables(bases=None):
    """Portable RPCS3 folders (rpcs3.exe beside them) two folders down a drive root or the home folder, as
    D:/Games/PS3/rpcs3-v0.0.28-...; Windows only, reads directory listings only."""
    if bases is None:
        if not WINDOWS:
            return []
        bases = [d for d, _ in loc._portable_bases() if os.path.splitdrive(d)[1] in ("\\", "/")]
        if os.environ.get("USERPROFILE"):
            bases.append(os.environ["USERPROFILE"])
    out = []
    for b in bases:
        for a in NESTED:
            for c in NESTED:
                if a == c:
                    continue
                for exe in sorted(glob.glob(os.path.join(glob.escape(b), a, c, "*[Rr][Pp][Cc][Ss]3*", "rpcs3.exe"))):
                    d = os.path.dirname(exe)
                    if d not in out:
                        out.append(d)
    return out


def _hints(hint):
    """The hints to try in turn: the RPCS3 folder the given path lies in (or the path itself); with none given, the
    usual places (None) and then the nested portable folders. A given path that is in no RPCS3 folder (a game folder
    that RPCS3's vfs.yml puts elsewhere) is tried as it is, then the usual places; see _game_of."""
    if hint:
        root = rpcs3_root_of(hint)
        if root:
            return [root]
        # only a game folder falls back to the usual places; any other folder must be RPCS3 itself, so a wrong pick
        # says "not an RPCS3 folder" instead of quietly using another RPCS3
        return [hint] + [None] + nested_portables() if _game_of(hint) else [hint]
    return [None] + nested_portables()


def _game_of(hint):
    """The game folder a hint names when it is not in an RPCS3 folder: the hint itself or the folder it is in, when
    a PARAM.SFO is there (else None). An RPCS3 found elsewhere counts only when its game (NPUA80856 or NPEA00418)
    is that folder."""
    if not hint or rpcs3_root_of(hint):
        return None
    p = os.path.abspath(os.path.expanduser(str(hint)))
    for d in (p, os.path.dirname(p), os.path.dirname(os.path.dirname(p))):
        if os.path.isfile(os.path.join(d, "PARAM.SFO")):
            return os.path.normcase(os.path.realpath(d))
    return None


def game_field(path):
    """A path from launch.py's game box, which it passes as --game and as the --rpcs3 hint. When it is neither a game
    folder nor an RPCS3 folder: the one folder inside it that holds Killzone HD (its PARAM.SFO's title), else a problem saying what
    is there instead of "not an RPCS3 folder" (the player never saw an RPCS3 box). -> (hint, problem or None); any
    other path is returned as it is, for resolve() to judge."""
    p = os.path.abspath(os.path.expanduser(str(path)))
    d = os.path.dirname(p) if os.path.isfile(p) else p
    if not os.path.isdir(d) or _game_of(p) or detect(p)["status"] == "ok":
        return path, None
    import intake   # here: intake imports this module. The same rule as every entry door's (intake.identify)
    names = sorted(os.listdir(d))
    games = intake.games_inside(d)
    if len(games) == 1:
        return os.path.join(d, games[0]), None
    if games:
        return path, _problem("games_inside", ", ".join(games))
    return path, _problem("store_pkg" if any(n.lower().endswith(".rap") for n in names) else "no_game_here")


def _game_path(res, title=None):
    title = title or _title_of(res) or TITLE
    t = res["titles"].get(title) or {}
    upd = t.get("update") or {}
    return upd.get("path") if upd.get("ok") else next((i["path"] for i in t.get("installs") or []
                                                       if i.get("name") == title), "")


def _has_game(res, title=None):
    if title is None:
        return _title_of(res) is not None
    t = res["titles"].get(title) or {}
    return bool((t.get("update") or {}).get("ok") or any(i.get("name") == title for i in t.get("installs") or []))


def _title_of(res):
    """The first of TITLES installed in the RPCS3 that res describes, or None."""
    return next((t for t in TITLES if _has_game(res, t)), None)


def files_for(title):
    """(EBOOT, PSARC) specs of an edition's title: (input, output, size, SHA-256) as EBOOT and PSARC are the US one's."""
    if title == TITLE:
        return EBOOT, PSARC
    ed = edition_map.EDITIONS[edition_map.edition_of(title)]
    return (EBOOT[0], EBOOT[1], *ed["eboot"]), (PSARC[0], PSARC[1], *ed["psarc"])


WANTS = {t: None for t in TITLES}


def eu_disc_installed(hdd0):
    """The European disc's game kept as an installed folder, dev_hdd0/game/BCES01743 with that title in its PARAM.SFO
    (a copy of the disc made into an HDD game: CATEGORY HG, measured 2026-12-05), else "". It holds the disc's own
    files: EBOOT.BIN and a plain data_ps3.psarc, no .edat."""
    game = os.path.join(hdd0, "game", EU_DISC_TITLE) if hdd0 else ""
    return game if game and edition_map.sfo_title(os.path.join(game, "PARAM.SFO")) == EU_DISC_TITLE else ""


def _found_game(res):
    """The game folder in the RPCS3 that res describes: one of TITLES', else the European disc's installed folder,
    else ""."""
    return (_game_path(res) if _has_game(res) else "") or eu_disc_installed(res.get("dev_hdd0"))


def detect(hint=None):
    game = _game_of(hint)
    for h in _hints(hint):
        if game and h != hint:
            r = loc.locate(h, WANTS)
            if not (r["ok"] and _same(_found_game(r), game)):
                continue
            return {"status": "ok", "root": r["root"], "source": r["source"]}
        # rpcs3_locate lists the usual places after a given folder: with one given, only that folder counts
        cands = [c for c in loc.find_rpcs3(h) if c.get("root") and (h is None or c.get("source") == "hint")]
        if cands:
            return {"status": "ok", "root": cands[0]["root"], "source": cands[0]["source"]}
    return {"status": "not_found"}


def _same(a, b):
    return bool(a) and os.path.normcase(os.path.realpath(a)) == b


def resolve(hint=None, exe=None, home=None):
    """What the player's RPCS3 has for the port: {"status", "root", "game", "edat", "exe" (argv),
    "problems": [{"code", "text"}]}. Reads only."""
    res = None
    game = _game_of(hint)
    for h in _hints(hint):
        r = loc.locate(h, WANTS)
        if game and h != hint and not (r["ok"] and _same(_found_game(r), game)):
            continue   # the game folder was given: only the RPCS3 that has that very folder
        if r["ok"] and _found_game(r):
            res = r
            break
        if res is None or (r["ok"] and not res["ok"]):
            res = r   # the first RPCS3 found (without the game) explains the problem best
    out = {"status": "not_found", "root": res.get("root"), "dev_hdd0": res.get("dev_hdd0") or "", "game": "", "edat": "",
           "exe": None, "problems": []}
    if not res["ok"]:
        code = "not_rpcs3" if res.get("code") == "not_rpcs3" else "not_found"
        out["problems"].append(_problem(code))
        return out
    title = _title_of(res) or TITLE
    out["title"] = title
    t = res["titles"][title]
    game = _game_path(res, title)
    probs = [p for p in t["problems"] if p["code"] not in IGNORED + ("missing_update",)]
    disc_game = "" if game else eu_disc_installed(res.get("dev_hdd0"))
    if disc_game:
        # The European disc's game kept as an installed folder: its archive is a plain data_ps3.psarc, read where it is
        out.update(title=EU_DISC_TITLE, game=disc_game, psarc=os.path.join(disc_game, "USRDIR", PSARC_NAME))
        missing = [n for n in ("USRDIR/EBOOT.BIN", "USRDIR/" + PSARC_NAME)
                   if not os.path.isfile(os.path.join(disc_game, n))]
        probs = [_problem("game_incomplete", ", ".join(missing))] if missing else []
    elif not game:
        probs = [_problem("no_game")]
        disc = loc.game_path(res["root"], EU_DISC_TITLE)
        if disc.get("ok"):
            probs.append(_problem("eu_disc_listed", disc["disc_dir"]))
    else:
        out["game"] = game
        missing = [n for n in ("PARAM.SFO", "USRDIR/EBOOT.BIN", "USRDIR/data_ps3.psarc.edat")
                   if not os.path.isfile(os.path.join(game, n))]
        if missing:
            probs.append(_problem("game_incomplete", ", ".join(missing)))
        out["edat"] = os.path.join(game, "USRDIR", "data_ps3.psarc.edat")
    out["exe"] = find_exe(res["root"], exe, home)
    if not out["exe"]:
        probs.append(_problem("no_exe"))
    out["problems"] = probs
    out["status"] = "problems" if probs else "ok"
    return out


# -------------------------------------------------------------------------------------------------- decrypt
def windows_path(environ):
    """The PATH a child RPCS3 gets on Windows: the Windows folders only. RPCS3 needs nothing from the player's PATH (its
    own DLLs are beside rpcs3.exe), and a PATH inherited from whatever started the setup can hold another program's
    Visual C++ runtime: in a report on 0.5.3 (issue #94) RPCS3 started by the setup loaded msvcp140.dll from a download
    manager's runtime\\bin (most likely the setup was opened from it and inherited its PATH) and stopped at its
    start-up check of these DLLs ("The module msvcp140.dll was incorrectly installed at ..."), with exit code 0 and no
    file, while the same RPCS3 run by hand from PowerShell decrypted the same EBOOT."""
    root = environ.get("SystemRoot") or environ.get("SYSTEMROOT") or environ.get("windir") or "C:\\Windows"
    return ";".join([ntpath.join(root, "System32"), root, ntpath.join(root, "System32", "Wbem")])


def rpcs3_env(cfg, environ=None, windows=WINDOWS):
    """The environment for a child RPCS3 whose settings, cache and log go to cfg, not to the player's own."""
    e = dict(os.environ if environ is None else environ)
    e["QT_COMMAND_LINE_PARSER_NO_GUI_MESSAGE_BOXES"] = "1"
    if windows:
        e["RPCS3_CONFIG_DIR"] = os.path.join(cfg, "")   # RPCS3 cuts the value after its last separator
        for k in [k for k in e if k.upper() == "PATH"]:
            del e[k]
        e["PATH"] = windows_path(e)
    else:
        e["XDG_CONFIG_HOME"] = os.path.join(cfg, "config")
        e["XDG_CACHE_HOME"] = os.path.join(cfg, "cache")
        e.setdefault("QT_QPA_PLATFORM", "offscreen")
    return e


def _argv(exe, cfg, inputs):
    argv = list(exe)
    if argv[:2] == ["flatpak", "run"]:
        argv[2:2] = [f"--filesystem={os.path.dirname(cfg)}", f"--env=XDG_CONFIG_HOME={cfg}/config",
                     f"--env=XDG_CACHE_HOME={cfg}/cache"]
    for p in inputs:
        argv += ["--decrypt", p]   # never "--decrypt=": that form misses RPCS3's headless path
    return argv


def _stop(proc):
    try:
        if WINDOWS:
            proc.kill()
            return
        # the AppImage's runtime and RPCS3 under it: our group only. SIGTERM first, so that the runtime unmounts
        # the AppImage (its FUSE helper, outside the group, outlives a SIGKILL)
        os.killpg(proc.pid, signal.SIGTERM)
        try:
            proc.wait(5)
            return
        except subprocess.TimeoutExpired:
            os.killpg(proc.pid, signal.SIGKILL)
    except OSError:
        pass


EXDATA = ("home", "00000001", "exdata")   # where RPCS3 looks for a game's licence (.rap) for its first user


def _exdata_copies(cfg, hdd0):
    """Copies the player's licence for this game (dev_hdd0/home/00000001/exdata/*NPUA80856*.rap or *NPEA00418*.rap,
    by name) to where
    RPCS3 looks under the redirected settings (RPCS3_CONFIG_DIR's dev_hdd0 on Windows, XDG_CONFIG_HOME/rpcs3/dev_hdd0
    on Linux): a PSN copy of the game needs it to decrypt the EBOOT and the .edat. The copies live in cfg and go with
    it. Files, not a link to the player's folder: on Windows neither a symbolic link nor a junction to exdata was
    followed in a 0.5.3 test (2026-11-19). Each file is a hard link where the drive allows (_place; it is a file like
    any other to RPCS3, and the port never opens it), else a copy. The player's folder is only read. Returns the
    names copied."""
    src = os.path.join(hdd0, *EXDATA)
    try:
        names = [n for n in os.listdir(src) if n.lower().endswith(".rap") and any(t in n.upper() for t in TITLES)]
    except OSError:
        return []
    for d in (os.path.join(cfg, "dev_hdd0", *EXDATA), os.path.join(cfg, "config", "rpcs3", "dev_hdd0", *EXDATA)):
        os.makedirs(d, exist_ok=True)
        for n in names:
            _place(os.path.join(src, n), os.path.join(d, n))   # a hard link when it can: the file is not even opened
    return names


def _feed(proc, key, logf):
    """key= runs: the key's hex and a newline on RPCS3's input, which is then closed (RPCS3 asks again after a wrong
    key and stops at end of file). RPCS3's output reaches the log line by line with any copy of the key taken out, so
    no file ever holds it, even when RPCS3 stops half-way."""
    def pump():
        for line in proc.stdout:
            logf.write(redact_key(line.decode("utf-8", "replace"), key).encode())
            logf.flush()
    t = threading.Thread(target=pump, daemon=True)
    t.start()
    try:
        proc.stdin.write(key.encode() + b"\n")
        proc.stdin.close()
    except OSError:   # RPCS3 already gone (BrokenPipeError): judged by its result like any other run
        pass
    return t


def _run_one(exe, cfg, src, out, prep, logf, watchdog, key=None):
    """One RPCS3 --decrypt run on one copy (RPCS3 stops a batch at its first failure). -> (exit code, timed out)."""
    argv = _argv(exe, cfg, [src])
    # CREATE_NO_WINDOW: on Windows console_feed gets a console of its own with no window, never one in Windows Terminal
    kw: dict = {"creationflags": 0x08000000} if WINDOWS else {"start_new_session": True}
    if key:
        kw.update(stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    else:
        kw.update(stdin=subprocess.DEVNULL, stdout=logf)
    if key and WINDOWS:   # RPCS3 writes on a console: console_feed gives it a hidden one and the key on its input
        import console_feed   # here: the setup's own copy of this module (vekta.iss, {tmp}\rp) has no console_feed
        argv = [console_feed.python_exe(), os.path.join(HERE, "console_feed.py"), "--"] + argv
    proc = subprocess.Popen(argv, cwd=prep, env=rpcs3_env(cfg), stderr=subprocess.STDOUT, **kw)
    try:
        job = console_feed.kill_on_close(proc._handle) if key and WINDOWS else None   # RPCS3 under it ends with it
    except OSError:
        proc.kill()
        raise
    pump = _feed(proc, key, logf) if key else None
    t0 = time.monotonic()
    timed_out = False
    try:
        while proc.poll() is None:
            if not os.path.isfile(out) and time.monotonic() - t0 > watchdog:
                _stop(proc)
                proc.wait()
                timed_out = True
                break
            time.sleep(0.25)
    except BaseException:   # stopped (kzbuild data's SIGTERM, Ctrl+C): RPCS3 is in its own session, so stop it here
        _stop(proc)
        proc.wait()
        raise
    finally:
        if job:
            console_feed.close(job)
    if pump:
        pump.join(10)
    return proc.returncode, timed_out


BAD_MODULE = "Found incorrectly installed module: "


def bad_module(cfg):
    """The DLL path RPCS3's start-up check refused (its "Found incorrectly installed module" line in RPCS3.log under
    the redirected settings), or None. RPCS3 shows that error in a window and still exits with 0."""
    for path in glob.glob(os.path.join(cfg, "**", "RPCS3.log"), recursive=True):
        try:
            with open(path, encoding="utf-8", errors="replace") as f:
                for line in f:
                    if BAD_MODULE in line:
                        m = line.split("path='", 1)
                        return m[1].split("'", 1)[0] if len(m) == 2 else line.split(BAD_MODULE, 1)[1].strip()
        except OSError:
            pass
    return None


def _place(src, copy):
    """The input RPCS3 decrypts: a hard link when src is on the same drive (instant, no second copy of a 3 GB file;
    RPCS3 only reads its input and writes the result beside it), else a copy. Removing it never touches src."""
    try:
        os.link(src, copy)
    except OSError:
        shutil.copyfile(src, copy)


def decrypt(exe, sources, prep, watchdog=WATCHDOG, log=None, hdd0=None, step=None, title=TITLE, key=None):
    """Copies each (source path, (in name, out name, size, sha)) into prep/in, runs RPCS3 --decrypt on each copy and
    checks each output. hdd0: the player's dev_hdd0, for the licence RPCS3 may need (see _exdata_copies). key: the
    32 hex digits of the key the game passed (tools/kzbuild.py data), given on RPCS3's input (on Windows through
    console_feed.py; see the docstring) and kept out of every file. Returns {"ok", "files": {out name: path}, "problems"}. The copies and
    RPCS3's settings are removed afterwards, also after an error; the good outputs are moved to prep; RPCS3's own
    lines are kept in prep/rpcs3-decrypt.log."""
    try:
        return _decrypt(exe, sources, prep, watchdog, log, hdd0, step, title, key)
    finally:
        for d in ("in", "rpcs3"):
            shutil.rmtree(os.path.join(prep, d), ignore_errors=True)


def _decrypt(exe, sources, prep, watchdog, log, hdd0, step, title, key):
    log = log or (lambda line: None)
    inp, cfg = os.path.join(prep, "in"), os.path.join(prep, "rpcs3")
    shutil.rmtree(inp, ignore_errors=True)
    shutil.rmtree(cfg, ignore_errors=True)
    os.makedirs(inp)
    os.makedirs(cfg)
    if key:
        log("rpcs3: the game's own key opens this file: no licence is needed")
    elif not hdd0:
        log("rpcs3: no licence folder for this copy (only a PlayStation Store copy needs one)")
    else:
        try:
            raps = _exdata_copies(cfg, hdd0)
            log(f"rpcs3: {len(raps)} licence file(s) for {title} found in {loc.redact(os.path.join(hdd0, *EXDATA))}"
                + (" (needed only for a PSN copy)" if not raps else ""))
        except OSError as e:
            log(f"rpcs3: the licence could not be copied ({e}); a PSN copy of the game may not decrypt")
    res = {"ok": True, "files": {}, "problems": []}
    logpath = os.path.join(prep, "rpcs3-decrypt.log")
    with open(logpath, "wb") as logf:
        for i, (src, (in_name, out_name, size, digest)) in enumerate(sources):
            if step:
                step(i, len(sources), out_name)   # firstrun.py's PROGRESS line: the setup names the file
            copy, out = os.path.join(inp, in_name), os.path.join(inp, out_name)
            _place(src, copy)
            log("rpcs3: " + " ".join(loc.redact(a) if os.path.isabs(a) else a for a in _argv(exe, cfg, [copy])))
            logf.flush()
            before = logf.tell()
            rc, timed_out = _run_one(exe, cfg, copy, out, prep, logf, watchdog, key)
            log(f"rpcs3: exit {rc}" + (f" (stopped after {watchdog} s without the file)" if timed_out else ""))
            if not os.path.isfile(out):
                with open(logpath, "rb") as f:
                    f.seek(before)
                    said = f.read().decode("utf-8", "replace")
                bad = bad_module(cfg)
                if bad:
                    log(f"rpcs3: RPCS3 stopped at its DLL check: {loc.redact(bad)}")
                    res["problems"].append(_problem("bad_runtime", f"{out_name}: {loc.redact(bad)}"))
                    continue
                code = "no_license" if "license file" in said or ".rap" in said else "decrypt_failed"
                res["problems"].append(_problem(code, out_name))
                continue
            got_size, got = os.path.getsize(out), sha256(out)
            log(f"rpcs3: {out_name} {got_size} bytes, SHA-256 {got[:16]}...")
            if got_size != size or got != digest:
                # A copy signed again for an older system software: the tested EBOOT.elf but for its SDK version
                # word, which is put back in this copy (edition_map.resigned_eboot checks the result's SHA-256)
                word = edition_map.resigned_eboot(out, size, digest, dst=out) if out_name == EBOOT[1] else None
                if word is None:
                    res["problems"].append(_problem("wrong_file",
                                                    f"{out_name}: {got_size} bytes, SHA-256 {got[:16]}..."))
                    continue
                log(f"rpcs3: {out_name} is {edition_map.resigned_note(word)}; the copy kept has the tested word "
                    f"(SHA-256 {digest[:16]}...)")
            final = os.path.join(prep, out_name)
            os.replace(out, final)
            res["files"][out_name] = final
    res["ok"] = not res["problems"]
    return res


def prepare(work, hint=None, exe=None, log=None, watchdog=WATCHDOG, step=None):
    """resolve(), then decrypt EBOOT.BIN and the game's .edat into work/prep. The result of resolve() plus "eboot",
    "psarc" and status ok|failed."""
    log = log or (lambda line: None)
    r = resolve(hint, exe)
    if r["status"] != "ok":
        return r
    prep = os.path.join(work, "prep")
    os.makedirs(prep, exist_ok=True)
    title = r.get("title") or TITLE
    eboot, archive = files_for(title)
    have = os.path.join(prep, eboot[1])
    want = [] if os.path.isfile(have) and sha256(have) == eboot[3] else \
        [(os.path.join(r["game"], "USRDIR", eboot[0]), eboot)]   # else kept from a last run
    psarc = os.path.join(prep, PSARC_NAME)
    in_game = r.pop("psarc", "")   # the European disc's game as an installed folder: its own data_ps3.psarc
    edat = bool(r["edat"])   # every installed copy but the European disc's, which has a plain data_ps3.psarc
    pending = edat and needs_game_key(r["edat"])
    if pending and not os.path.isfile(psarc):
        log("rpcs3: the game's data archive needs the key the game passes when it starts: it is made after the build")
        with open(os.path.join(prep, EXE_RECORD), "w", encoding="utf-8") as f:
            json.dump(r["exe"], f)   # the data step uses this RPCS3, not one found again (kzbuild.data_rpcs3)
    elif edat and not (os.path.isfile(psarc) and os.path.getsize(psarc) == archive[2] and sha256(psarc) == archive[3]):
        psn = edat_license(r["edat"]) in (1, 2)
        log("rpcs3: your RPCS3 opens the game's data archive too (3 GB, a minute or two)"
            + ("; it is a PSN copy's, bound to your licence" if psn else ""))
        want.append((r["edat"], archive))
    d = decrypt(r["exe"], want, prep, watchdog, log, r.get("dev_hdd0"), step, title) if want else \
        {"ok": True, "problems": []}
    if archive[1] in d.get("files", {}):
        os.replace(d["files"][archive[1]], psarc)
    r["problems"] = d["problems"]
    r["status"] = "ok" if d["ok"] else "failed"
    if d["ok"]:
        r["eboot"] = have
        if edat or in_game:
            r["psarc"] = psarc if edat else in_game
        if pending and not os.path.isfile(psarc):
            r["pending"] = "key"
    return r


# -------------------------------------------------------------------------------------------------- command line
def lines(res):
    out = [f"status={res['status']}"]
    for k in ("root", "source", "title", "game", "edat", "eboot", "psarc", "pending"):
        if res.get(k):
            out.append(f"{k}={res[k]}")
    if res.get("exe"):
        out.append("exe=" + " ".join(res["exe"]))
    out += [f"problem={p['code']}|{p['text']}" for p in res.get("problems", [])]
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--detect", action="store_true")
    g.add_argument("--resolve", action="store_true")
    g.add_argument("--prepare", action="store_true")
    ap.add_argument("--rpcs3", default="", help="RPCS3's folder (default: the usual places)")
    ap.add_argument("--exe", default="", help="the RPCS3 program (default: found from the folder, PATH, AppImages, "
                                              "the Flatpak)")
    ap.add_argument("--work", help="with --prepare: the port's work folder (the files go to WORK/prep)")
    ap.add_argument("--out", help="write the key=value lines here (UTF-8 with a BOM) instead of stdout")
    a = ap.parse_args(argv)
    if a.prepare and not a.work:
        ap.error("--prepare needs --work")
    if a.detect:
        res = detect(a.rpcs3)
    elif a.resolve:
        res = resolve(a.rpcs3, a.exe or None)
    else:
        res = prepare(a.work, a.rpcs3, a.exe or None, log=lambda line: print(line, file=sys.stderr))
    text = "\n".join(lines(res)) + "\n"
    if a.out:   # written aside and renamed: the setup polls for the file and must never read half of it
        with open(a.out + ".tmp", "w", encoding="utf-8-sig", newline="\r\n" if WINDOWS else "\n") as f:
            f.write(text)
        os.replace(a.out + ".tmp", a.out)
    else:
        sys.stdout.write(text)
    return 0 if res["status"] == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())

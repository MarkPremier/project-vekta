#!/usr/bin/env python3
"""Host test for tools/release/rpcs3_import.py ("use my RPCS3 install") and firstrun.py's --rpcs3: in a made-up RPCS3
folder with Killzone HD installed in dev_hdd0/game, the wrapper finds the game and its .edat (with no PS3 system software installed), drops the
two problems rpcs3_locate.py reports for a game that is not a disc, runs a stand-in RPCS3 with --decrypt on copies in
work/prep (its settings redirected there, stdin the null device), judges the results by hash, stops a hung RPCS3
with the watchdog, and never writes into the game's or RPCS3's folders. Also: rpcs3_locate.py is still the copy
vendored from Project Pyrrhus. No game data, no RPCS3, no network."""
import hashlib
import io
import os
import pathlib
import shutil
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "release"))
import fake_game_files  # noqa: E402
import firstrun  # noqa: E402
import rpcs3_import as ri  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


# rpcs3_locate.py is vendored unchanged from Project Pyrrhus (tools/release/rpcs3_locate.py at commit 1b11f54): its
# fixes are made upstream and the file is copied over whole, never edited here. A new copy changes this hash.
got = hashlib.sha256((ROOT / "tools" / "release" / "rpcs3_locate.py").read_bytes()).hexdigest()
check(got == "5ea2c6e42c0eb8e78abcd57381302494f86394c3a24d02bad0bcaab7bd9129ea",
      f"rpcs3_locate.py is Project Pyrrhus's copy, unedited: {got}")

# A stand-in RPCS3: records its environment and stdin, then makes <name>.elf / <name>.prx / <name>.edat.unedat beside
# each --decrypt input (as RPCS3 does). FAKE_MODE: ok, bad (wrong contents), hang (never finishes), none (makes nothing),
# dllcheck (stops at RPCS3's start-up check of the Visual C++ DLLs: its log line, exit 0, nothing made), elf (the
# result is the file FAKE_ELF names).
FAKE = r'''#!/usr/bin/env python3
import os, sys, time
mode = os.environ.get("FAKE_MODE", "ok")
with open(os.environ["FAKE_LOG"], "a") as f:
    ex = os.path.join(os.environ.get("XDG_CONFIG_HOME", ""), "rpcs3", "dev_hdd0", "home", "00000001", "exdata")
    f.write("|".join([os.environ.get("XDG_CONFIG_HOME", ""), os.environ.get("XDG_CACHE_HOME", ""),
                      repr(sys.stdin.read()) if mode != "klic" else "-", " ".join(sys.argv[1:]),
                      ",".join(sorted(os.listdir(ex))) if os.path.isdir(ex) else "-"]) + "\n")
if mode == "norap":
    print("RPCS3: SELF: Failed to locate the game license file: x/exdata/UP9000-NPUA80856_00-X.rap.")
if mode == "hang":
    time.sleep(60)
if mode == "dllcheck":
    d = os.path.join(os.environ["XDG_CACHE_HOME"], "rpcs3")
    os.makedirs(d, exist_ok=True)
    with open(os.path.join(d, "RPCS3.log"), "a") as f:
        f.write("E SYS: Found incorrectly installed module: 'msvcp140.dll' (path='D:\\Profile\\AppData\\Local\\"
                "Other\\runtime\\bin\\MSVCP140.dll', windows='C:\\Windows')\n")
    sys.exit(0)
if mode == "klic":   # asks for the key on its input as RPCS3 0.0.43 does, and says what it read (RPCS3 does not)
    print("Enter KLIC of data_ps3.psarc.edat", flush=True)
    tok = sys.stdin.readline().strip()
    print("read " + tok.lower() + " and " + tok.upper(), flush=True)
    if tok.upper() != os.environ["FAKE_KEY"].upper():
        sys.exit(0)
args = sys.argv[1:]
for i, a in enumerate(args):
    if a == "--decrypt" and mode not in ("none", "norap"):
        src = args[i + 1]
        out = src + ".unedat" if src.endswith(".edat") else src[: src.rfind(".")] + (".elf" if src.endswith(".BIN") else ".prx")
        with open(out, "wb") as f:
            if mode == "elf":
                f.write(open(os.environ["FAKE_ELF"], "rb").read())
            else:
                f.write(b"plain " + os.path.basename(src).encode() + (b" bad" if mode == "bad" else b""))
'''


def tree_state(path):
    """Every file and folder under path with its size and mtime: proof that nothing was written there."""
    out = {}
    for d, dirs, files in os.walk(path):
        for n in dirs + files:
            p = os.path.join(d, n)
            st = os.stat(p)
            out[p] = (st.st_size, st.st_mtime_ns)
    return out


def spec(name, out):
    data = b"plain " + name.encode()
    return (name, out, len(data), hashlib.sha256(data).hexdigest())


with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    rp = tmp / "RPCS3"                       # a portable RPCS3 folder
    (rp / "config").mkdir(parents=True)
    (rp / "config" / "vfs.yml").write_text("/dev_hdd0/: $(EmulatorDir)dev_hdd0/\n/dev_flash/: $(EmulatorDir)dev_flash/\n")
    (rp / "config" / "games.yml").write_text("")      # no disc listed: Killzone HD is an HDD game
    game = rp / "dev_hdd0" / "game" / "NPUA80856"
    (game / "USRDIR").mkdir(parents=True)
    (game / "PARAM.SFO").write_bytes(fake_game_files.sfo({"APP_VER": "01.00", "CATEGORY": "HG",
                                                          "TITLE_ID": "NPUA80856"}))
    (game / "USRDIR" / "EBOOT.BIN").write_bytes(b"SCE\0 encrypted eboot")
    (game / "USRDIR" / "data_ps3.psarc.edat").write_bytes(b"NPD\0 archive")
    ext = rp / "dev_flash" / "sys" / "external"
    ext.mkdir(parents=True)
    # an empty dev_flash: no system software is installed in this RPCS3, and none is needed
    exdata = rp / "dev_hdd0" / "home" / "00000001" / "exdata"   # the player's licences (a made-up name; never read)
    exdata.mkdir(parents=True)
    (exdata / "UP9000-NPUA80856_00-NOTAREALLICENCE.rap").write_bytes(b"x" * 16)
    (exdata / "UP9000-TEST00000_00-ANOTHERGAME00001.rap").write_bytes(b"y" * 16)   # another game's: never copied
    exe = rp / "rpcs3"
    exe.write_text(FAKE)
    exe.chmod(0o755)
    flog = tmp / "fake.log"
    os.environ["FAKE_LOG"] = str(flog)
    ri.EBOOT = spec("EBOOT.BIN", "EBOOT.elf")
    ri.PSARC = spec("data_ps3.psarc.edat", "data_ps3.psarc.edat.unedat")
    before = tree_state(rp)

    # resolve: found, the HDD game's two disc problems dropped, the program in the folder
    r = ri.resolve(str(rp))
    check(r["status"] == "ok" and r["problems"] == [], f"resolve: ok, no problems: {r['problems']}")
    check(r["game"] == str(game) and r["edat"] == str(game / "USRDIR" / "data_ps3.psarc.edat")
          and r["exe"] == [str(exe)] and "firmware" not in r, f"resolve: the paths, no firmware: {r}")
    check(ri.lines(r)[0] == "status=ok" and f"game={game}" in ri.lines(r), "resolve: key=value lines")

    # a path into RPCS3 (the game as it installed it, a file in it, dev_flash) means that RPCS3: a player who gave the
    # game's folder for every file (as in a report on 0.5.1) still gets the RPCS3 route
    check(ri.rpcs3_root_of(str(game)) == str(rp) and ri.rpcs3_root_of(str(game / "USRDIR" / "EBOOT.BIN")) == str(rp)
          and ri.rpcs3_root_of(str(ext)) == str(rp) and ri.rpcs3_root_of(str(tmp / "nowhere")) is None,
          "rpcs3_root_of climbs from dev_hdd0/game/NPUA80856, a file in it and dev_flash to the RPCS3 folder")
    r = ri.resolve(str(game))
    check(r["status"] == "ok" and r["game"] == str(game), f"resolve with the game's own folder as the hint: {r}")
    check(firstrun.rpcs3_hint({"eboot": str(game), "game": str(game)}) == str(rp)
          and firstrun.rpcs3_hint({"eboot": str(tmp / "nowhere")}) is None,
          "firstrun finds the RPCS3 the player's paths point into")
    check(firstrun.in_folder("eboot", str(game)) == str(game) and firstrun.in_folder("game", str(game)) == str(game),
          "a game folder given for EBOOT.elf (no EBOOT.elf in it) is kept, for the check to name")
    # check-game-files names the folder for what it is instead of "nothing at"
    env = dict(os.environ, KZ_GAME=str(game), KZ_EBOOT=str(game), KZ_PSARC=str(game))
    out = __import__("subprocess").run([sys.executable, str(ROOT / "tools" / "check-game-files.py"), "--quick"],
                                       capture_output=True, text=True, env=env).stdout
    check("MISSING  EBOOT.elf (required): " + str(game) + " is the installed game's folder" in out
          and "Use my RPCS3 install" in out and f"nothing at {game}\n" not in out,
          f"check-game-files on the report's paths says the folder is the encrypted game and how to go on: {out}")

    # prepare: the copies decrypted in work/prep, settings redirected there, stdin empty, folders untouched
    work = tmp / "work"
    p = ri.prepare(str(work), str(rp))
    prep = work / "prep"
    check(p["status"] == "ok" and p["eboot"] == str(prep / "EBOOT.elf") and p["psarc"] == str(prep / "data_ps3.psarc")
          and "libsre" not in p, f"prepare: ok, the EBOOT and the data archive in work/prep and nothing else: {p}")
    check((prep / "EBOOT.elf").read_bytes() == b"plain EBOOT.BIN"
          and (prep / "data_ps3.psarc").read_bytes() == b"plain data_ps3.psarc.edat",
          "prepare: the EBOOT and the archive made by RPCS3 are kept")
    call = flog.read_text().splitlines()
    cfg = str(prep / "rpcs3")
    check(len(call) == 2 and call[0].startswith(f"{cfg}/config|{cfg}/cache|''|--decrypt {prep}/in/EBOOT.BIN|")
          and call[1].startswith(f"{cfg}/config|{cfg}/cache|''|--decrypt {prep}/in/data_ps3.psarc.edat|"),
          f"prepare: one RPCS3 run each for the EBOOT and the .edat (patch 4023: the port opens no .edat), no "
          f"firmware file, settings in work/prep, stdin empty: {call}")
    check(all(c.endswith("|UP9000-NPUA80856_00-NOTAREALLICENCE.rap") for c in call),
          f"RPCS3 sees a copy of this game's licence, and no other, in its redirected settings: {call}")
    check(not (prep / "in").exists() and not (prep / "rpcs3").exists(), "prepare: the copies and settings are removed")
    check(tree_state(rp) == before, "prepare: nothing written into RPCS3's or the game's folders")
    p = ri.prepare(str(work), str(rp))
    check(p["status"] == "ok" and len(flog.read_text().splitlines()) == 2, "prepare again: the kept files are reused")
    check((exdata / "UP9000-NPUA80856_00-NOTAREALLICENCE.rap").read_bytes() == b"x" * 16,
          "the player's licence is still there after the clean-up (only the copy was removed)")

    # results judged by their hash, not by RPCS3's exit code
    (prep / "EBOOT.elf").unlink()
    (prep / "data_ps3.psarc").unlink()
    os.environ["FAKE_MODE"] = "bad"
    p = ri.prepare(str(work), str(rp))
    check(p["status"] == "failed" and [x["code"] for x in p["problems"]] == ["wrong_file"] * 2
          and not (prep / "EBOOT.elf").exists() and not (prep / "data_ps3.psarc").exists(),
          f"a result with another hash is refused: {p['problems']}")
    os.environ["FAKE_MODE"] = "none"
    p = ri.prepare(str(work), str(rp))
    check(p["status"] == "failed" and [x["code"] for x in p["problems"]] == ["decrypt_failed"] * 2,
          f"no result (exit 0 all the same): decrypt_failed: {p['problems']}")
    os.environ["FAKE_MODE"] = "norap"
    p = ri.prepare(str(work), str(rp))
    check(p["status"] == "failed" and p["problems"][0]["code"] == "no_license" and ".rap" in p["problems"][0]["text"],
          f"RPCS3 asking for the .rap is named as the missing licence: {p['problems']}")
    os.environ["FAKE_MODE"] = "dllcheck"
    p = ri.prepare(str(work), str(rp))
    # one RPCS3 run each for the EBOOT and the .edat (0.9.0; 0.6.0 to 0.8 ran it for the EBOOT only)
    check(p["status"] == "failed" and [x["code"] for x in p["problems"]] == ["bad_runtime"] * 2
          and "MSVCP140.dll" in p["problems"][0]["text"] and "Redistributable" in p["problems"][0]["text"],
          f"RPCS3 stopped by its DLL check (exit 0, issue #94) is named, with the DLL's path: {p['problems']}")
    os.environ["FAKE_MODE"] = "hang"
    t0 = time.monotonic()
    p = ri.prepare(str(work), str(rp), watchdog=1)
    check(p["status"] == "failed" and time.monotonic() - t0 < 20, "the watchdog stops an RPCS3 that never finishes")
    os.environ["FAKE_MODE"] = "ok"
    check(tree_state(rp) == before, "after the failures too, nothing written into RPCS3's or the game's folders")

    # decrypt(key=): the key's hex goes on RPCS3's input; what RPCS3 prints reaches rpcs3-decrypt.log without it, and no
    # file under work/ holds it (made at run time: no key value is written in this test)
    key = os.urandom(16).hex().upper()
    os.environ.update(FAKE_MODE="klic", FAKE_KEY=key)
    kwork = tmp / "work-key"
    src = tmp / "key-src.edat"
    src.write_bytes(b"NPD\0 key test")
    d = ri.decrypt([str(exe)], [(str(src), ri.PSARC)], str(kwork / "prep"), key=key)
    check(d["ok"] and (kwork / "prep" / ri.PSARC[1]).is_file(), f"decrypt(key=): RPCS3 read the key and made the file: {d}")
    logtext = (kwork / "prep" / "rpcs3-decrypt.log").read_text()
    check("read <key> and <key>" in logtext, f"RPCS3's output is kept with the key taken out: {logtext!r}")
    d = ri.decrypt([str(exe)], [(str(src), ri.PSARC)], str(kwork / "prep"), key="0" * 32)
    check(not d["ok"] and d["problems"][0]["code"] == "decrypt_failed", f"a wrong key: decrypt_failed: {d}")
    for f in kwork.rglob("*"):
        if f.is_file():
            b = f.read_bytes()
            check(key.encode() not in b.upper() and bytes.fromhex(key) not in b, f"no copy of the key in {f}")
    check(not (kwork / "prep" / "in").exists() and not (kwork / "prep" / "rpcs3").exists(),
          "the copies and RPCS3's settings are removed")
    os.environ["FAKE_MODE"] = "ok"

    # issue #94: on Windows RPCS3 gets only the Windows folders on PATH, never the PATH the setup was started with
    e = ri.rpcs3_env("C:\\vk\\work\\prep\\rpcs3", {"PATH": "C:\\Other\\runtime\\bin;C:\\Windows\\System32",
                                                    "Path": "C:\\Other\\runtime\\bin", "SYSTEMROOT": "C:\\Windows",
                                                    "USERPROFILE": "D:\\Profile"}, windows=True)
    check(e["PATH"] == "C:\\Windows\\System32;C:\\Windows;C:\\Windows\\System32\\Wbem" and "Path" not in e
          and e["USERPROFILE"] == "D:\\Profile" and "RPCS3_CONFIG_DIR" in e,
          f"Windows: RPCS3's PATH is the Windows folders only, the rest of the environment kept: {e}")
    check(ri.rpcs3_env("/c", {"PATH": "/usr/bin:/opt/x"}, windows=False)["PATH"] == "/usr/bin:/opt/x",
          "Linux: PATH unchanged")

    # what resolve reports when a piece is missing
    (game / "USRDIR" / "data_ps3.psarc.edat").rename(tmp / "x.edat")
    r = ri.resolve(str(rp))
    check([x["code"] for x in r["problems"]] == ["game_incomplete"] and "data_ps3.psarc.edat" in r["problems"][0]["text"],
          f"no .edat: game_incomplete names it: {r['problems']}")
    (tmp / "x.edat").rename(game / "USRDIR" / "data_ps3.psarc.edat")
    check(ri.resolve(str(tmp / "nowhere"))["problems"][0]["code"] in ("not_rpcs3", "not_found"),
          "a folder that is not RPCS3 is named so")

    # licence type 3 (the disc's package): RPCS3 has not the key, which the game passes when it starts, so only the EBOOT
    # is decrypted here and the archive is left to the data step after the build (pending=key). Licence type 2 (a PlayStation Store
    # copy, bound to the buyer's .rap) goes to RPCS3 and the result is saved as the data archive.
    edat = game / "USRDIR" / "data_ps3.psarc.edat"
    disc_edat = edat.read_bytes()
    check(ri.edat_license(str(tmp / "nothing")) is None and ri.edat_license(str(game / "PARAM.SFO")) is None,
          "no file, or a file that is not NPD: no licence type")
    edat.write_bytes(b"NPD\0" + (4).to_bytes(4, "big") + (3).to_bytes(4, "big") + b" disc package")
    check(ri.edat_license(str(edat)) == 3 and ri.needs_game_key(str(edat)), "licence type 3 read from the NPD header")
    psn_work = tmp / "work-psn"
    n0 = len(flog.read_text().splitlines())
    said = []
    p = ri.prepare(str(psn_work), str(rp), log=said.append)
    check(p["status"] == "ok" and p["psarc"] == str(psn_work / "prep" / "data_ps3.psarc") and p.get("pending") == "key"
          and "pending=key" in ri.lines(p) and not (psn_work / "prep" / "data_ps3.psarc").exists()
          and len(flog.read_text().splitlines()) == n0 + 1 and "--decrypt" in flog.read_text().splitlines()[-1]
          and "EBOOT.BIN" in flog.read_text().splitlines()[-1],
          f"licence type 3: only the EBOOT goes to RPCS3, the archive is pending: {p} {said}")
    edat.write_bytes(b"NPD\0" + (4).to_bytes(4, "big") + (2).to_bytes(4, "big") + b" psn copy")
    check(ri.edat_license(str(edat)) == 2, "licence type 2 read from the NPD header")
    before = tree_state(rp)
    said, steps = [], []
    p = ri.prepare(str(psn_work), str(rp), log=said.append, step=lambda i, n, name: steps.append((i, n, name)))
    check(steps == [(0, 1, "data_ps3.psarc.edat.unedat")], f"the step callback names each file RPCS3 decrypts: {steps}")
    check(os.stat(edat).st_nlink == 1, "the hard link to the game's .edat is gone after the run")
    call = flog.read_text().splitlines()
    check(any(x.startswith("rpcs3: 1 licence file(s) for NPUA80856 found in") for x in said),
          f"the log says whether RPCS3 can see a licence for the game (names only): {said}")
    check(p["status"] == "ok" and p["psarc"] == str(psn_work / "prep" / "data_ps3.psarc")
          and (psn_work / "prep" / "data_ps3.psarc").read_bytes() == b"plain data_ps3.psarc.edat"
          and f"psarc={psn_work / 'prep' / 'data_ps3.psarc'}" in ri.lines(p),
          f"licence type 2: RPCS3 decrypts the .edat into work/prep/data_ps3.psarc: {p}")
    check(len(call) == n0 + 2 and f"--decrypt {psn_work}/prep/in/data_ps3.psarc.edat|" in call[-1]
          and call[-1].endswith("|UP9000-NPUA80856_00-NOTAREALLICENCE.rap"),
          f"on a copy, with the player's licences visible through the copy: {call[n0:]}")
    check(tree_state(rp) == before and not (psn_work / "prep" / "in").exists(),
          "nothing written into RPCS3's or the game's folders, and the copy removed")
    p = ri.prepare(str(psn_work), str(rp))
    check(p["status"] == "ok" and p.get("psarc") and len(flog.read_text().splitlines()) == n0 + 2,
          "prepare again: the kept data_ps3.psarc is reused")
    c = firstrun.Ctx(root=str(ROOT), paths={}, work=str(psn_work))
    said = []
    check(firstrun.use_rpcs3(c, str(rp), said.append) == [] and c.paths.get("psarc") == p["psarc"]
          and firstrun.read_paths(c.work).get("psarc") == p["psarc"] and "data_ps3.psarc made" in said[-1],
          f"use_rpcs3 saves the data archive RPCS3 made: {c.paths} {said[-1:]}")
    (psn_work / "prep" / "data_ps3.psarc").unlink()
    os.environ["FAKE_MODE"] = "norap"
    p = ri.prepare(str(psn_work), str(rp))
    check(p["status"] == "failed" and [x["code"] for x in p["problems"]] == ["no_license"] and "psarc" not in p,
          f"no .rap for the PSN .edat: named as the missing licence: {p['problems']}")
    os.environ["FAKE_MODE"] = "ok"
    edat.write_bytes(disc_edat)

    # the command line: --out in UTF-8 with a BOM, exit 0 on ok
    out = tmp / "out.txt"
    rc = ri.main(["--resolve", "--rpcs3", str(rp), "--out", str(out)])
    check(rc == 0 and out.read_bytes().startswith(b"\xef\xbb\xbfstatus=ok"), "--resolve --out: BOM, status=ok")

    # firstrun --rpcs3: the paths come from RPCS3 and are saved; the interactive offer skips the questions
    c = firstrun.Ctx(root=str(ROOT), paths={}, work=str(tmp / "work2"))
    said = []
    check(firstrun.use_rpcs3(c, str(rp), said.append) == [] and c.paths["eboot"] == str(tmp / "work2" / "prep" /
          "EBOOT.elf") and c.paths["game"] == str(game) and "dev_flash" not in c.paths,
          f"use_rpcs3: the paths: {c.paths}")
    saved = firstrun.read_paths(c.work)
    check(saved.get("eboot") == str(tmp / "work2" / "prep" / "EBOOT.elf") and "libsre" not in saved,
          f"use_rpcs3: saved in paths.env: {saved}")
    c = firstrun.Ctx(root=str(ROOT), paths={}, work=str(tmp / "work3"))
    answers = iter([""])
    check(firstrun.offer_rpcs3(c, str(rp), ask=lambda q: next(answers), say=said.append) and
          c.paths.get("eboot", "").endswith("EBOOT.elf"), "the interactive offer, accepted, fills the paths")
    c = firstrun.Ctx(root=str(ROOT), paths={}, work=str(tmp / "work4"))
    check(not firstrun.offer_rpcs3(c, str(rp), ask=lambda q: "n", say=said.append) and "eboot" not in c.paths,
          "the interactive offer, declined, leaves the paths to the questions")
    c = firstrun.Ctx(root=str(ROOT), paths={}, work=str(tmp / "work4b"))
    said = []
    answers = iter(["3", "1"])
    check(firstrun.offer_rpcs3(c, str(rp), ask=lambda q: next(answers), say=said.append) and
          firstrun.SHOW_ME_HOW in said and c.paths.get("eboot", "").endswith("EBOOT.elf"),
          "Show me how prints the steps and asks again; 1 then uses RPCS3")
    c = firstrun.Ctx(root=str(ROOT), paths={}, work=str(tmp / "work4c"))
    said = []
    answers = iter(["1", ""])
    check(not firstrun.offer_rpcs3(c, str(tmp / "nowhere"), ask=lambda q: next(answers), say=said.append) and
          any("cannot be used" in s for s in said) and "eboot" not in c.paths,
          "no RPCS3: 1 says why and asks again; Enter picks the files")
    # "4. My RPCS3 is somewhere else": the player types its folder (here the game folder RPCS3 installed), then 1
    c = firstrun.Ctx(root=str(ROOT), paths={}, work=str(tmp / "work4d"))
    said = []
    answers = iter(["4", str(tmp / "nowhere"), "4", f'"{game}"', "1"])
    check(firstrun.offer_rpcs3(c, str(tmp / "nowhere"), ask=lambda q: next(answers), say=said.append)
          and sum("cannot be used" in s for s in said) == 2 and any(s.startswith("Found RPCS3 in") for s in said)
          and c.paths.get("eboot", "").endswith("EBOOT.elf") and c.paths.get("game") == str(game),
          f"4 asks for RPCS3's folder: a wrong one says why, the right one (even the game folder) is then used: {said}")
    err = io.StringIO()
    so, sys.stderr = sys.stderr, err
    try:
        os.environ["KZ_WORK"] = str(tmp / "work5")
        so2, sys.stdout = sys.stdout, io.StringIO()
        try:
            rc = firstrun.main(["--rpcs3", str(tmp / "nowhere"), "--root", str(ROOT), "--status-file",
                                str(tmp / "status")])
        finally:
            sys.stdout = so2
        del os.environ["KZ_WORK"]
    finally:
        sys.stderr = so
    check(rc == 1 and "cannot be used" in err.getvalue(), f"firstrun --rpcs3 with no RPCS3 stops and says why: {rc}")
    st = (tmp / "status").read_text().splitlines() if (tmp / "status").exists() else []
    check(len(st) >= 3 and st[0].startswith("LOG ") and st[1].startswith("RESULT ok=0 step=rpcs3")
          and st[2].startswith("REASON your RPCS3 cannot be used"),
          f"and its status file ends with RESULT and the reason, which the setup's build page waits for: {st}")

    # launch.py's game box passes the folder as --game and as --rpcs3 (firstrun_args). A folder that is neither the
    # game's nor RPCS3's says the game is not there (report 209259: "not an RPCS3 folder", with no RPCS3 box seen);
    # the one folder inside it that holds the game is taken; several are named by their folder names only; a Store
    # copy's .pkg and .rap say RPCS3 is needed once. A real RPCS3 folder or game folder there is kept as it was.
    box = tmp / "box"

    def kz(d, title="NPUA80856"):   # an installed game folder: PARAM.SFO with its title, USRDIR/EBOOT.BIN
        (d / "USRDIR").mkdir(parents=True)
        (d / "PARAM.SFO").write_bytes(fake_game_files.sfo({"APP_VER": "01.00", "CATEGORY": "HG", "TITLE_ID": title}))
        (d / "USRDIR" / "EBOOT.BIN").write_bytes(b"SCE\0 encrypted eboot")
    kz(box / "two" / "NPUA80856")
    kz(box / "two" / "NPEA00418", "NPEA00418")
    kz(box / "one" / "Killzone HD")
    kz(box / "one" / "Other game", "BLUS00001")   # another game beside it is not Killzone HD
    (box / "one" / "x.rap").write_bytes(b"x")    # a leftover licence does not hide the game folder
    (box / "none").mkdir()
    (box / "none" / "readme.txt").write_text("x")
    (box / "psn").mkdir()
    for n in ("game.pkg", "UP9000-NPUA80856_00-GKILLZONE1000001.rap"):
        (box / "psn" / n).write_bytes(b"x")
    check(ri.game_field(str(box / "one")) == (str(box / "one" / "Killzone HD"), None),
          f"the game box: the one Killzone HD folder inside is taken: {ri.game_field(str(box / 'one'))}")
    h, p = ri.game_field(str(box / "two"))
    check(p and p["code"] == "games_inside" and p["text"].endswith("(NPEA00418, NPUA80856)")
          and str(box) not in p["text"], f"several game folders inside: named by their names only: {p}")
    check(ri.game_field(str(box / "psn"))[1]["code"] == "store_pkg" and
          ri.game_field(str(box / "psn" / "game.pkg"))[1]["code"] == "store_pkg",
          "a Store copy's package and licence: RPCS3 is needed once")
    check(ri.game_field(str(rp)) == (str(rp), None) and ri.game_field(str(game)) == (str(game), None),
          "an RPCS3 folder or the game folder in the box is kept as it is")

    def box_run(folder, n):
        """firstrun.main as launch.py's game box calls it, with no RPCS3 anywhere (an empty home)."""
        err = io.StringIO()
        so, sys.stderr = sys.stderr, err
        so2, sys.stdout = sys.stdout, io.StringIO()
        env = {k: os.environ.get(k) for k in ("KZ_WORK", "HOME", "XDG_CONFIG_HOME")}
        os.environ.update(KZ_WORK=str(tmp / f"work{n}"), HOME=str(tmp / f"home{n}"),
                          XDG_CONFIG_HOME=str(tmp / f"home{n}" / ".config"))
        real_nested, ri.nested_portables = ri.nested_portables, lambda bases=None: []
        try:
            rc = firstrun.main(["--game", str(folder), "--rpcs3", str(folder), "--root", str(ROOT),
                                "--status-file", str(tmp / f"status{n}")])
        finally:
            sys.stdout, sys.stderr = so2, so
            ri.nested_portables = real_nested
            for k, v in env.items():
                os.environ.pop(k) if v is None else os.environ.__setitem__(k, v)
        st = (tmp / f"status{n}").read_text() if (tmp / f"status{n}").exists() else ""
        return rc, st, err.getvalue()
    rc, st, err = box_run(box / "none", 6)
    check(rc == 1 and "REASON the game cannot be used: It is not in that folder" in st
          and "RPCS3 folder" not in st and "RPCS3 folder" not in err,
          f"firstrun: the game box with no game says the game is not there, not 'not an RPCS3 folder': {st}")
    # report 209259's case: the game folder itself (or the folder above it), and no RPCS3 to decrypt its EBOOT
    for n, folder in ((7, box / "one" / "Killzone HD"), (8, box / "one")):
        rc, st, err = box_run(folder, n)
        check(rc == 1 and "REASON the game cannot be used: " + ri.HELP["game_no_rpcs3"] in st
              and "RPCS3 folder" not in st and "RPCS3 folder" not in err,
              f"firstrun: the game box with the game ({folder.name}) and no RPCS3 says the EBOOT needs RPCS3: {st}")

# A portable RPCS3 unzipped two folders down a drive (D:\\Games\\PS3\\rpcs3-v0.0.28-..._win64, as in the report),
# deeper than rpcs3_locate looks
with tempfile.TemporaryDirectory() as tmp:
    deep = pathlib.Path(tmp) / "Games" / "PS3" / "rpcs3-v0.0.28-15171-c0e97b4e_win64"
    (deep / "dev_hdd0").mkdir(parents=True)
    (deep / "rpcs3.exe").write_bytes(b"MZ")
    (pathlib.Path(tmp) / "Games" / "other").mkdir()
    check(ri.nested_portables([tmp]) == [str(deep)], f"nested_portables finds Games/PS3/rpcs3-*: "
          f"{ri.nested_portables([tmp])}")
    check(ri.nested_portables([str(pathlib.Path(tmp) / "Games")]) == [], "and only two folders down")

# The game folder outside the RPCS3 folder (vfs.yml puts dev_hdd0 elsewhere, as on the maintainer's machine): the
# game folder given as the hint finds the RPCS3 that has that very folder, and no other
with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    hdd0 = tmp / "PS3"
    game2 = hdd0 / "game" / "NPUA80856"
    (game2 / "USRDIR").mkdir(parents=True)
    (game2 / "PARAM.SFO").write_bytes(fake_game_files.sfo({"APP_VER": "01.00", "CATEGORY": "HG",
                                                           "TITLE_ID": "NPUA80856"}))
    (game2 / "USRDIR" / "EBOOT.BIN").write_bytes(b"SCE\0 encrypted eboot")
    (game2 / "USRDIR" / "data_ps3.psarc.edat").write_bytes(b"NPD\0 archive")
    rp2 = tmp / "rpcs3cfg"
    (rp2 / "config").mkdir(parents=True)
    (rp2 / "config" / "vfs.yml").write_text(f"/dev_hdd0/: {hdd0}/\n/dev_flash/: $(EmulatorDir)dev_flash/\n")
    (rp2 / "config" / "games.yml").write_text("")
    real_nested = ri.nested_portables
    ri.nested_portables = lambda bases=None: [str(rp2)]   # stands for the usual places of this machine
    try:
        check(ri.rpcs3_root_of(str(game2)) is None, "the game folder is in no RPCS3 folder")
        r = ri.resolve(str(game2))
        check(r["root"] == str(rp2) and r["game"] == str(game2), f"resolve from that game folder finds its RPCS3: {r}")
        check(ri.detect(str(game2))["status"] == "ok", "detect from that game folder too")
        other = tmp / "other" / "NPUA80856"
        other.mkdir(parents=True)
        (other / "PARAM.SFO").write_bytes((game2 / "PARAM.SFO").read_bytes())
        r = ri.resolve(str(other))
        check(r["status"] != "ok" or r["game"] != str(other), f"another copy of the game is not that RPCS3's: {r}")
        check(firstrun.rpcs3_hint({"eboot": str(game2)}) == str(game2), "firstrun takes it as the RPCS3 hint")
        r = ri.resolve(str(tmp / "nowhere"))
        check(r["status"] == "not_found" and r["problems"] and r["problems"][0]["code"] == "not_rpcs3"
              and ri.detect(str(tmp / "nowhere"))["status"] == "not_found",
              f"a folder that is neither RPCS3 nor a game folder is refused, not swapped for another RPCS3: {r}")
    finally:
        ri.nested_portables = real_nested

# The European disc (BCES01743) in RPCS3's game list, as a folder or an .iso: not taken, but named, and the player is
# sent to the disc route (#202)
with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    rp4 = tmp / "RPCS3"
    (rp4 / "config").mkdir(parents=True)
    (rp4 / "config" / "vfs.yml").write_text("/dev_hdd0/: $(EmulatorDir)dev_hdd0/\n")
    (rp4 / "rpcs3.exe").write_bytes(b"MZ")
    iso = tmp / "Killzone (Europe) (En,Fr,De,Es,It,Nl).iso"
    iso.write_bytes(b"iso")
    for listed in (iso, tmp / "disc"):
        if listed.suffix != ".iso":
            (listed / "PS3_GAME").mkdir(parents=True)
            (listed / "PS3_GAME" / "PARAM.SFO").write_bytes(fake_game_files.sfo({"TITLE_ID": "BCES01743"}))
        (rp4 / "config" / "games.yml").write_text(f"BCES01743: {listed}\n")
        r = ri.resolve(str(rp4))
        codes = [p["code"] for p in r["problems"]]
        check(r["status"] != "ok" and codes[:2] == ["no_game", "eu_disc_listed"]
              and str(listed) in r["problems"][1]["text"] and "From my disc" in r["problems"][1]["text"],
              f"the EU disc in games.yml ({listed.name}): named, with the way to take it: {r}")
    (rp4 / "config" / "games.yml").write_text("")
    check([p["code"] for p in ri.resolve(str(rp4))["problems"]][:1] == ["no_game"]
          and "eu_disc_listed" not in str(ri.resolve(str(rp4))), "no disc listed: only no_game")

# The EU edition (NPEA00418): found when it is the RPCS3's only Killzone HD, its own licence copied, its files checked
# against its own hashes (edition_map.EDITIONS), the US one taken first when RPCS3 has both
with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    rp3 = tmp / "RPCS3"
    (rp3 / "config").mkdir(parents=True)
    (rp3 / "config" / "vfs.yml").write_text("/dev_hdd0/: $(EmulatorDir)dev_hdd0/\n/dev_flash/: $(EmulatorDir)dev_flash/\n")
    (rp3 / "config" / "games.yml").write_text("")
    eu = rp3 / "dev_hdd0" / "game" / "NPEA00418"
    (eu / "USRDIR").mkdir(parents=True)
    (eu / "PARAM.SFO").write_bytes(fake_game_files.sfo({"APP_VER": "01.00", "CATEGORY": "HG", "TITLE_ID": "NPEA00418"}))
    (eu / "USRDIR" / "EBOOT.BIN").write_bytes(b"SCE\0 encrypted eboot")
    (eu / "USRDIR" / "data_ps3.psarc.edat").write_bytes(b"NPD\0\0\0\0\0\0\0\0\2 archive")   # licence type 2: a PSN copy
    ex3 = rp3 / "dev_hdd0" / "home" / "00000001" / "exdata"
    ex3.mkdir(parents=True)
    (ex3 / "EP9000-NPEA00418_00-NOTAREALLICENCE.rap").write_bytes(b"z" * 16)
    exe3 = rp3 / "rpcs3"
    exe3.write_text(FAKE)
    exe3.chmod(0o755)
    flog3 = tmp / "fake.log"
    os.environ["FAKE_LOG"] = str(flog3)
    r = ri.resolve(str(rp3))
    check(r["status"] == "ok" and r.get("title") == "NPEA00418" and r["game"] == str(eu)
          and "title=NPEA00418" in ri.lines(r), f"resolve finds the EU edition: {r}")
    check(ri.files_for("NPEA00418")[0][2:] == ri.edition_map.EDITIONS["EU"]["eboot"]
          and ri.files_for("NPEA00418")[1][2:] == ri.edition_map.EDITIONS["EU"]["psarc"],
          "the EU edition's EBOOT.elf and data_ps3.psarc are checked against its own sizes and hashes")
    said = []
    p = ri.prepare(str(tmp / "work"), str(rp3), log=said.append)
    call = flog3.read_text().splitlines() if flog3.exists() else []
    check(len(call) == 2 and all(c.endswith("|EP9000-NPEA00418_00-NOTAREALLICENCE.rap") for c in call)
          and call[1].split("|")[3].endswith("data_ps3.psarc.edat"),
          f"prepare: the EBOOT and the PSN .edat to RPCS3, with the EU licence: {call}")
    check(any(x.startswith("rpcs3: 1 licence file(s) for NPEA00418 found in") for x in said), f"the log names it: {said}")
    check(p["status"] == "failed" and {q["code"] for q in p["problems"]} == {"wrong_file"}
          and "NPEA00418" in p["problems"][0]["text"],
          f"a stand-in's output is not the EU edition's tested file: {p['problems']}")
    us = rp3 / "dev_hdd0" / "game" / "NPUA80856"
    shutil.copytree(eu, us)
    (us / "PARAM.SFO").write_bytes(fake_game_files.sfo({"APP_VER": "01.00", "CATEGORY": "HG", "TITLE_ID": "NPUA80856"}))
    check(ri.resolve(str(rp3)).get("title") == "NPUA80856", "with both installed, the US edition")

# A copy of the European disc kept as an installed folder (dev_hdd0/game/BCES01743, CATEGORY HG) whose EBOOT.BIN was
# signed again for an older system software (measured 2026-12-05): found when RPCS3 has neither store edition, its own
# data_ps3.psarc used where it is, and its EBOOT.elf, the tested one but for the SDK version word, kept with that word
# put back. Any other difference is still refused.
with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    rp5 = tmp / "RPCS3"
    (rp5 / "config").mkdir(parents=True)
    (rp5 / "config" / "vfs.yml").write_text("/dev_hdd0/: $(EmulatorDir)dev_hdd0/\n")
    (rp5 / "config" / "games.yml").write_text("")
    hg = rp5 / "dev_hdd0" / "game" / "BCES01743"
    (hg / "USRDIR").mkdir(parents=True)
    (hg / "PARAM.SFO").write_bytes(fake_game_files.sfo({"APP_VER": "01.00", "CATEGORY": "HG",
                                                        "PS3_SYSTEM_VER": "03.4000", "TITLE_ID": "BCES01743"}))
    (hg / "USRDIR" / "EBOOT.BIN").write_bytes(b"SCE\0 signed again")
    (hg / "USRDIR" / "data_ps3.psarc").write_bytes(b"PSAR stand-in archive")
    exe5 = rp5 / "rpcs3"
    exe5.write_text(FAKE)
    exe5.chmod(0o755)
    flog5 = tmp / "fake.log"
    tested = fake_game_files.eboot_elf(ri.edition_map.SDK_VERSION)
    resigned = tmp / "resigned.elf"
    resigned.write_bytes(fake_game_files.eboot_elf(0x00330001))
    os.environ.update(FAKE_LOG=str(flog5), FAKE_MODE="elf", FAKE_ELF=str(resigned))
    real_eu = dict(ri.edition_map.EDITIONS["EU"])
    ri.edition_map.EDITIONS["EU"]["eboot"] = (len(tested), hashlib.sha256(tested).hexdigest())
    try:
        before = tree_state(rp5)
        r = ri.resolve(str(rp5))
        check(r["status"] == "ok" and r.get("title") == "BCES01743" and r["game"] == str(hg) and r["edat"] == ""
              and r.get("psarc") == str(hg / "USRDIR" / "data_ps3.psarc") and "title=BCES01743" in ri.lines(r),
              f"resolve finds the European disc's game kept as an installed folder: {r}")
        check(ri.resolve(str(hg))["game"] == str(hg) and ri.detect(str(hg))["status"] == "ok",
              "and from that folder given as the hint")
        said = []
        work5 = tmp / "work"
        p = ri.prepare(str(work5), str(rp5), log=said.append)
        check(p["status"] == "ok" and p["eboot"] == str(work5 / "prep" / "EBOOT.elf")
              and (work5 / "prep" / "EBOOT.elf").read_bytes() == tested,
              f"a re-signed copy's EBOOT.elf is kept as the tested file, its SDK version word put back: {p}")
        check(p.get("psarc") == str(hg / "USRDIR" / "data_ps3.psarc") and not (work5 / "prep" / "data_ps3.psarc").exists(),
              f"its own data_ps3.psarc is the archive, read where it is: {p}")
        check(any("signed again" in x and "3.30" in x and "4.10" in x for x in said), f"the log says what was done: {said}")
        call = flog5.read_text().splitlines()
        check(len(call) == 1 and call[0].split("|")[3].endswith("EBOOT.BIN"), f"one RPCS3 run, for the EBOOT: {call}")
        check(tree_state(rp5) == before and resigned.read_bytes() != tested,
              "nothing written into RPCS3's or the game's folders")
        check(ri.prepare(str(work5), str(rp5))["status"] == "ok" and len(flog5.read_text().splitlines()) == 1,
              "prepare again: the kept EBOOT.elf is reused")
        c = firstrun.Ctx(root=str(ROOT), paths={}, work=str(work5))
        said = []
        check(firstrun.use_rpcs3(c, str(rp5), said.append) == [] and c.paths.get("game") == str(hg)
              and c.paths.get("psarc") == str(hg / "USRDIR" / "data_ps3.psarc")
              and firstrun.read_paths(c.work).get("psarc") == c.paths["psarc"]
              and "EBOOT.elf made" in said[-1] and "data_ps3.psarc made" not in said[-1],
              f"use_rpcs3 saves the game's own archive and says RPCS3 made only the EBOOT: {c.paths} {said[-1:]}")
        resigned.write_bytes(fake_game_files.eboot_elf(0x00330001, tail=b"stand-in code and DATA"))
        p = ri.prepare(str(tmp / "work-other"), str(rp5))
        check(p["status"] == "failed" and [x["code"] for x in p["problems"]] == ["wrong_file"] and "psarc" not in p
              and not (tmp / "work-other" / "prep" / "EBOOT.elf").exists(),
              f"an EBOOT.elf that differs in any other byte is still refused: {p}")
        (hg / "USRDIR" / "data_ps3.psarc").rename(tmp / "x.psarc")
        r = ri.resolve(str(rp5))
        check([x["code"] for x in r["problems"]] == ["game_incomplete"] and "data_ps3.psarc" in r["problems"][0]["text"],
              f"no archive in it: game_incomplete names it: {r['problems']}")
        (tmp / "x.psarc").rename(hg / "USRDIR" / "data_ps3.psarc")
        eu5 = rp5 / "dev_hdd0" / "game" / "NPEA00418"
        (eu5 / "USRDIR").mkdir(parents=True)
        (eu5 / "PARAM.SFO").write_bytes(fake_game_files.sfo({"APP_VER": "01.00", "CATEGORY": "HG",
                                                             "TITLE_ID": "NPEA00418"}))
        (eu5 / "USRDIR" / "EBOOT.BIN").write_bytes(b"SCE\0 encrypted eboot")
        (eu5 / "USRDIR" / "data_ps3.psarc.edat").write_bytes(b"NPD\0 archive")
        r = ri.resolve(str(rp5))
        check(r.get("title") == "NPEA00418" and r["game"] == str(eu5) and "psarc" not in r,
              f"with a store edition installed too, that one is taken: {r}")
    finally:
        ri.edition_map.EDITIONS["EU"] = real_eu
        os.environ["FAKE_MODE"] = "ok"
        os.environ.pop("FAKE_ELF", None)

print("test_rpcs3_import:", "FAIL" if fails else "ok")
sys.exit(1 if fails else 0)

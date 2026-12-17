#!/usr/bin/env python3
"""Host test for tools/release/rpcs3_disc.py (the game straight from the disc, with the official RPCS3 downloaded):
the package is found in a disc folder's PS3_EXTRA or given as a file, refused when it is an .iso, another game, the
PlayStation Store package or a damaged copy; the pinned download is checked by size and SHA-256 and a wrong one is
deleted; a stand-in RPCS3 started with exactly `--headless --installpkg` installs into the redirected settings (never
the player's), the install is judged by the files and not the exit code, RPCS3's logs (which name the licence) are
deleted, a hung RPCS3 is stopped; the installed EBOOT.BIN is decrypted into work/prep, and a second run reuses it all.
Small stand-in files replace the 3 GB package (the pins are swapped for theirs). No game data, no RPCS3, no network."""
import hashlib
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "release"))
import rpcs3_disc as rd  # noqa: E402
import rpcs3_import as ri  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


def sha(data):
    return hashlib.sha256(data).hexdigest()


if os.name == "nt":
    print("test_rpcs3_disc: skipped on Windows (the stand-in RPCS3 is a POSIX script; the Windows paths are checked "
          "by the pins and game_dir below)")
    sys.exit(0)

# Stand-in game files and the pins swapped for them.
FILES = {"PARAM.SFO": b"sfo", "USRDIR/EBOOT.BIN": b"encrypted eboot", "USRDIR/data_ps3.psarc.edat": b"edat data",
         "ICON0.PNG": b"icon"}
rd.INSTALLED = {k: (len(v), sha(v)) for k, v in FILES.items() if k != "ICON0.PNG"}
rd.INSTALLED_FILES, rd.INSTALLED_BYTES = len(FILES), sum(len(v) for v in FILES.values())
ELF = b"plain EBOOT.BIN"
ri.EBOOT = ("EBOOT.BIN", "EBOOT.elf", len(ELF), sha(ELF))
PLAIN = b"plain data_ps3.psarc.edat"
ri.PSARC = ("data_ps3.psarc.edat", "data_ps3.psarc.edat.unedat", len(PLAIN), sha(PLAIN))
rd.NEED_FREE = 0
REAL_PIN = dict(rd.PIN)
rd.GRACE = 1


def make_pkg(path, cid=rd.CONTENT_ID, body=b"package body"):
    head = bytearray(0x80)
    head[:4] = rd.PKG_MAGIC
    c = cid.encode()
    head[0x30:0x30 + len(c)] = c
    data = bytes(head) + body
    pathlib.Path(path).parent.mkdir(parents=True, exist_ok=True)
    pathlib.Path(path).write_bytes(data)
    return data


# A stand-in RPCS3: --headless --installpkg writes FILES under XDG_CONFIG_HOME/rpcs3/dev_hdd0/game/NPUA80856 and a log
# with a licence line; --decrypt makes EBOOT.elf (or <name>.edat.unedat) beside its input. FAKE_MODE: ok, bad (one file differs), hang
# (installs nothing, never ends), linger (installs, then stays running).
FAKE = r'''#!/usr/bin/env python3
import os, sys, time, json
mode = os.environ.get("FAKE_MODE", "ok")
args = sys.argv[1:]
with open(os.environ["FAKE_LOG"], "a") as f:
    f.write(json.dumps({"args": args, "cfg": os.environ.get("XDG_CONFIG_HOME", ""),
                        "stdin": sys.stdin.read()}) + "\n")
if args[:2] == ["--headless", "--installpkg"]:
    if mode == "hang":
        time.sleep(60)
    cfg = os.environ["XDG_CONFIG_HOME"]
    logd = os.path.join(os.environ["XDG_CACHE_HOME"], "rpcs3")
    os.makedirs(logd, exist_ok=True)
    with open(os.path.join(logd, "RPCS3.log"), "w") as f:
        f.write("klic: (a stand-in licence line)\nSuccessfully installed the package\n")
    game = os.path.join(cfg, "rpcs3", "dev_hdd0", "game", "NPUA80856")
    for rel, data in json.loads(os.environ["FAKE_FILES"]).items():
        p = os.path.join(game, *rel.split("/"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "wb") as f:
            f.write(data.encode())
    if mode == "bad":
        with open(os.path.join(game, "PARAM.SFO"), "wb") as f:
            f.write(b"SFO")
    if mode == "linger":
        time.sleep(60)
    sys.exit(143)
for i, a in enumerate(args):
    if a == "--decrypt":
        src = args[i + 1]
        if src.endswith(".edat"):
            with open(src + ".unedat", "wb") as f:
                f.write(b"plain " + os.path.basename(src).encode())
            continue
        with open(src[: src.rfind(".")] + ".elf", "wb") as f:
            elf = os.environ.get("FAKE_ELF")   # a prepared result (the re-signed copy below)
            f.write(open(elf, "rb").read() if elf else b"plain " + os.path.basename(src).encode())
'''

with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    fake = tmp / "rpcs3"
    fake.write_text(FAKE)
    fake.chmod(0o755)
    flog = tmp / "fake.log"
    os.environ.update(FAKE_LOG=str(flog), FAKE_FILES=__import__("json").dumps({k: v.decode() for k, v in FILES.items()}))
    home_cfg = tmp / "home-config"
    os.environ["XDG_CONFIG_HOME"] = str(home_cfg)   # the "player's own" settings: must stay untouched

    # ---- finding the package
    disc = tmp / "disc"
    (disc / "PS3_GAME").mkdir(parents=True)
    make_pkg(disc / "PS3_GAME" / "other.pkg", cid="UP9000-BCUS98116_00-OTHERGAME0000001")
    data = make_pkg(disc / "PS3_EXTRA" / "D0F4" / "DATA000.PKG")
    pkg, code = rd.find_pkg(disc)
    check(pkg == str(disc / "PS3_EXTRA" / "D0F4" / "DATA000.PKG") and code is None, f"found in PS3_EXTRA: {pkg} {code}")
    check(rd.find_pkg(disc / "PS3_EXTRA" / "D0F4" / "DATA000.PKG")[0], "the package file itself")
    # is_disc (the game box's and the questions' test) takes what find_pkg takes: the disc's folder, PS3_EXTRA itself,
    # the folder holding the package and the package; a Store copy's folder (.pkg with its .rap) is not the disc
    check(all(rd.is_disc(str(d)) for d in (disc, disc / "PS3_EXTRA", disc / "PS3_EXTRA" / "D0F4",
                                            disc / "PS3_EXTRA" / "D0F4" / "DATA000.PKG")),
          "the disc's folder, PS3_EXTRA, the package's folder and the package are the disc")
    store = tmp / "store"
    store.mkdir()
    for n in ("game.pkg", "game.rap"):
        (store / n).write_bytes(b"x")
    check(not rd.is_disc(str(store)) and not rd.is_disc(str(tmp / "nowhere")), "a Store copy's folder is not the disc")
    check(rd.find_pkg(disc / "PS3_GAME" / "other.pkg") == (None, "not_pkg"), "another game's package is refused")
    (tmp / "trilogy.iso").write_bytes(b"iso")
    check(rd.find_pkg(tmp / "trilogy.iso") == (None, "iso"), "an .iso is refused with its own text")
    check(rd.find_pkg(tmp / "nothing") == (None, "no_pkg"), "a missing path")
    check(rd.find_pkg(disc / "PS3_GAME")[1] == "no_pkg", "a folder without this game's package")
    eu = tmp / "eu"
    make_pkg(eu / "PS3_EXTRA" / "D0F4" / "DATA000.PKG", cid=rd.EU_CONTENT_ID)
    check(rd.find_pkg(eu) == (None, "eu_pkg") and rd.find_pkg(eu / "PS3_EXTRA" / "D0F4" / "DATA000.PKG") == (None, "eu_pkg"),
          "the EU edition's package is named, and sent to \"Use my RPCS3 install\"")

    # ---- the disc's package, not the Store's or a damaged one
    rd.DISC_PKG = (len(data), sha(data))
    check(rd.check_pkg(pkg) is None, "the disc's package passes")
    psn = make_pkg(tmp / "psn" / "x.pkg", body=b"package BODY")
    check(len(psn) == len(data) and rd.check_pkg(str(tmp / "psn" / "x.pkg")) == "psn_pkg", "same size, other hash: Store")
    make_pkg(tmp / "cut" / "x.pkg", body=b"pack")
    check(rd.check_pkg(str(tmp / "cut" / "x.pkg")) == "bad_pkg", "another size: a damaged copy")
    refused = rd.prepare(str(tmp / "w-cut"), str(tmp / "cut" / "x.pkg"), exe=["unused"])
    check(refused["status"] == "problems" and refused["problems"][0]["code"] == "bad_pkg"
          and not (tmp / "w-cut" / "prep").exists(), f"a refused package leaves no work/prep: {refused}")

    # ---- the pinned download
    work = tmp / "work"
    appimage = b"#!/bin/sh\nexit 0\n"
    url = "https://github.com/RPCS3/rpcs3-binaries-linux/releases/download/build-x/rpcs3-test_linux64.AppImage"
    rd.PIN = {"version": "test", "linux": (url, len(appimage), sha(appimage)), "windows": (url, 1, "0" * 64)}
    got = []

    def dl(u, dest, body=appimage):
        got.append(u)
        pathlib.Path(dest).write_bytes(body)

    exe, code = rd.fetch(str(work), download=lambda u, d: dl(u, d, b"tampered!\n" + appimage[10:]))
    check(exe is None and code == "bad_download", f"a wrong download is refused: {code}")
    check(not list((work / "toolchain-cache" / "rpcs3").glob("*.AppImage")), "and deleted")
    exe, code = rd.fetch(str(work), download=dl)
    check(code is None and exe and os.access(exe[0], os.X_OK), f"the pinned AppImage is kept, executable: {exe}")
    check(got[-1] == url, "downloaded from the pinned URL")
    n = len(got)
    check(rd.fetch(str(work), download=dl)[0] == exe and len(got) == n, "a second run does not download again")

    def broken(u, d):
        raise OSError("no network")
    check(rd.fetch(str(tmp / "w2"), download=broken) == (None, "download"), "a failed download has its own problem")

    # ---- install + decrypt with the stand-in RPCS3
    os.environ["FAKE_MODE"] = "ok"
    res = rd.prepare(str(work), str(disc), exe=[str(fake)])
    check(res["status"] == "ok", f"prepare: {res}")
    game = work / "prep" / "disc" / "NPUA80856"
    check(res.get("game") == str(game) and (game / "USRDIR" / "EBOOT.BIN").is_file(), "the game is in work/prep/disc")
    check(res.get("eboot") == str(work / "prep" / "EBOOT.elf") and (work / "prep" / "EBOOT.elf").read_bytes() == ELF,
          "EBOOT.elf decrypted into work/prep")
    check(res.get("edat", "").endswith("data_ps3.psarc.edat") and res.get("psarc") == str(work / "prep" / "data_ps3.psarc")
          and res.get("pending") == "key" and "pending=key" in rd.lines(res)
          and not (work / "prep" / "data_ps3.psarc").exists()
          and not any("data_ps3.psarc.edat" in a for x in flog.read_text().splitlines()
                      for a in __import__("json").loads(x)["args"]),
          "the package's .edat (licence type 3) is left for the data step after the build: no RPCS3 run on it")
    runs = [__import__("json").loads(x) for x in flog.read_text().splitlines()]
    inst = [r for r in runs if "--installpkg" in r["args"]]
    check(inst and inst[0]["args"] == ["--headless", "--installpkg", pkg], f"exact headless argv: {inst[:1]}")
    check(inst and inst[0]["cfg"].startswith(str(work / "prep")), "RPCS3's settings in work/prep")
    check(all(r["stdin"] == "" for r in runs), "stdin is the null device")
    check(not home_cfg.exists(), "the player's own settings were not touched")
    check(not (work / "prep" / "disc-rpcs3").exists(), "RPCS3's settings and logs are removed")
    check(not (work / "prep" / "rpcs3-decrypt.log").exists(), "the decrypt step's RPCS3 log is removed too")
    leaked = [p for p in work.rglob("*") if p.is_file() and b"klic" in p.read_bytes()]
    check(not leaked, f"after the install no file keeps the licence line: {leaked}")
    check(sha(data) == rd.DISC_PKG[1] and (disc / "PS3_EXTRA" / "D0F4" / "DATA000.PKG").read_bytes() == data,
          "the disc is only read")

    n = len(flog.read_text().splitlines())
    res = rd.prepare(str(work), str(disc), exe=[str(fake)])
    check(res["status"] == "ok" and len(flog.read_text().splitlines()) == n, "a second run reuses install and EBOOT")

    # ---- failures
    for mode, want in (("bad", "install_failed"), ("hang", "install_timeout")):
        os.environ["FAKE_MODE"] = mode
        w = tmp / ("w-" + mode)
        if mode == "hang":
            r_game, probs = rd.install([str(fake)], pkg, str(w / "prep"), timeout=2)
        else:
            os.makedirs(w / "prep")
            r_game, probs = rd.install([str(fake)], pkg, str(w / "prep"))
        check(r_game is None and probs and probs[0]["code"] == want, f"{mode}: {probs}")
        check(not (w / "prep" / "disc-rpcs3").exists(), f"{mode}: nothing left behind")
    os.environ["FAKE_MODE"] = "linger"
    w = tmp / "w-linger"
    r_game, probs = rd.install([str(fake)], pkg, str(w / "prep"), timeout=30)
    check(r_game and not probs, f"an RPCS3 that stays after a good install is ended and the install kept: {probs}")

    # ---- the European disc (BCES-01743): a folder copy, nothing installed, only EBOOT.BIN decrypted
    def sfo(title):
        key, val = b"TITLE_ID\0", title.encode() + b"\0"
        keys, dat = 20 + 16, 20 + 16 + len(key)
        return (b"\0PSF" + (0x101).to_bytes(4, "little") + keys.to_bytes(4, "little") + dat.to_bytes(4, "little")
                + (1).to_bytes(4, "little") + (0).to_bytes(2, "little") + (0x0204).to_bytes(2, "little")
                + len(val).to_bytes(4, "little") + len(val).to_bytes(4, "little") + (0).to_bytes(4, "little") + key
                + val)
    PSARC = b"PSAR stand-in archive"
    ri.edition_map.EDITIONS["EU"].update(eboot=(len(ELF), sha(ELF)), psarc=(len(PSARC), sha(PSARC)))
    eud = tmp / "eu-disc"
    (eud / "PS3_GAME" / "USRDIR").mkdir(parents=True)
    (eud / "PS3_GAME" / "PARAM.SFO").write_bytes(sfo("BCES01743"))
    (eud / "PS3_GAME" / "USRDIR" / "EBOOT.BIN").write_bytes(b"SCE\0 disc eboot")
    (eud / "PS3_GAME" / "USRDIR" / "data_ps3.psarc").write_bytes(PSARC)
    eg = str(eud / "PS3_GAME")
    check(rd.find_eu_disc(eud) == eg and rd.find_eu_disc(eud / "PS3_GAME") == eg
          and rd.find_eu_disc(eud / "PS3_GAME" / "USRDIR") == eg, "the EU disc from its folder, PS3_GAME or USRDIR")
    check(rd.find_eu_disc(disc) is None, "the Trilogy disc's PS3_GAME (another title) is not the EU disc")
    before = {p: p.read_bytes() for p in eud.rglob("*") if p.is_file()}
    weu = tmp / "w-eu"
    n = len(flog.read_text().splitlines())
    res = rd.prepare(str(weu), str(eud), exe=[str(fake)])
    runs = [__import__("json").loads(x) for x in flog.read_text().splitlines()[n:]]
    check(res["status"] == "ok" and res.get("game") == eg and res.get("psarc") == str(eud / "PS3_GAME" / "USRDIR" /
          "data_ps3.psarc") and (weu / "prep" / "EBOOT.elf").read_bytes() == ELF, f"EU disc prepared: {res}")
    check(runs and all("--installpkg" not in r["args"] for r in runs) and "--decrypt" in runs[0]["args"],
          f"the EU disc: nothing installed, only EBOOT.BIN decrypted: {runs}")
    check(not (weu / "prep" / "disc").exists(), "no install folder for the EU disc")
    check(before == {p: p.read_bytes() for p in eud.rglob("*") if p.is_file()}, "the EU disc is only read")
    n = len(flog.read_text().splitlines())
    check(rd.prepare(str(weu), str(eud), exe=[str(fake)])["status"] == "ok" and len(flog.read_text().splitlines()) == n,
          "a second run reuses the EU EBOOT.elf")
    (eud / "PS3_GAME" / "USRDIR" / "EBOOT.BIN").write_bytes(b"\x93\x11 still disc-encrypted")
    r = rd.prepare(str(tmp / "w-eu-raw"), str(eud), exe=[str(fake)])
    check(r["status"] == "problems" and r["problems"][0]["code"] == "eu_disc_raw", f"a raw disc copy is named: {r}")
    (eud / "PS3_GAME" / "USRDIR" / "EBOOT.BIN").write_bytes(b"SCE\0 disc eboot")
    (eud / "PS3_GAME" / "USRDIR" / "data_ps3.psarc").write_bytes(PSARC + b"x")
    r = rd.prepare(str(tmp / "w-eu-cut"), str(eud), exe=[str(fake)])
    check(r["status"] == "problems" and r["problems"][0]["code"] == "eu_disc_files", f"a wrong archive size: {r}")
    (eud / "PS3_GAME" / "USRDIR" / "data_ps3.psarc").write_bytes(PSARC)
    # The same disc's game kept as an installed folder (PARAM.SFO, USRDIR; no PS3_GAME above them, as in RPCS3's
    # dev_hdd0/game/BCES01743), its EBOOT.BIN signed again for an older system software (measured 2026-12-05): the
    # folder is taken as it is, and the EBOOT.elf RPCS3 makes, the tested one but for its SDK version word, is kept
    # with that word put back
    import fake_game_files
    hg = tmp / "hdd0" / "game" / "BCES01743"
    (hg / "USRDIR").mkdir(parents=True)
    (hg / "PARAM.SFO").write_bytes(sfo("BCES01743"))
    (hg / "USRDIR" / "EBOOT.BIN").write_bytes(b"SCE\0 signed again")
    (hg / "USRDIR" / "data_ps3.psarc").write_bytes(PSARC)
    check(rd.find_eu_disc(hg) == str(hg) and rd.find_eu_disc(hg / "USRDIR") == str(hg),
          "the EU disc's game as an installed folder is found from the folder itself")
    tested = fake_game_files.eboot_elf(ri.edition_map.SDK_VERSION)
    (tmp / "resigned.elf").write_bytes(fake_game_files.eboot_elf(0x00330001))
    ri.edition_map.EDITIONS["EU"]["eboot"] = (len(tested), sha(tested))
    os.environ["FAKE_ELF"] = str(tmp / "resigned.elf")
    said = []
    whg = tmp / "w-eu-hg"
    res = rd.prepare(str(whg), str(hg), exe=[str(fake)], log=said.append)
    check(res["status"] == "ok" and res.get("game") == str(hg) and (whg / "prep" / "EBOOT.elf").read_bytes() == tested
          and res.get("psarc") == str(hg / "USRDIR" / "data_ps3.psarc"),
          f"a re-signed copy: EBOOT.elf kept as the tested file, the SDK version word put back: {res}")
    check(any("signed again" in x for x in said), f"and the log says so: {said}")
    (tmp / "resigned.elf").write_bytes(fake_game_files.eboot_elf(0x00330001, tail=b"stand-in code and DATA"))
    res = rd.prepare(str(tmp / "w-eu-hg2"), str(hg), exe=[str(fake)])
    check(res["status"] == "failed" and res["problems"][0]["code"] == "wrong_file",
          f"an EBOOT.elf that differs in any other byte is still refused: {res}")
    del os.environ["FAKE_ELF"]
    ri.edition_map.EDITIONS["EU"]["eboot"] = (len(ELF), sha(ELF))
    out = tmp / "find-eu.txt"
    rc = rd.main(["--find", "--disc", str(eud), "--out", str(out)])
    text = out.read_text(encoding="utf-8-sig")
    check(rc == 0 and f"game={eg}" in text, f"--find on the EU disc: {rc} {text}")

    # ---- command line
    out = tmp / "find.txt"
    rc = rd.main(["--find", "--disc", str(disc), "--out", str(out)])
    text = out.read_text(encoding="utf-8-sig")
    check(rc == 0 and "status=ok" in text and f"pkg={pkg}" in text, f"--find: {rc} {text}")

    # ---- firstrun.py --disc and the launcher
    import firstrun
    import launch
    os.environ["FAKE_MODE"] = "ok"
    real = firstrun.rpcs3_disc
    firstrun.rpcs3_disc = lambda: type("Disc", (), {"prepare": staticmethod(
        lambda work, d, log=None, step=None: rd.prepare(work, d, exe=[str(fake)], log=log, step=step))})
    c = type("C", (), {"work": str(work), "paths": {"psarc": "/old/data_ps3.psarc"}})()
    said = []
    check(firstrun.use_disc(c, str(disc), said.append) == [] and c.paths.get("eboot") == str(work / "prep" / "EBOOT.elf")
          and c.paths.get("game") == str(game) and c.paths.get("psarc") == str(work / "prep" / "data_ps3.psarc"),
          f"use_disc: {c.paths}")
    saved = (work / "paths.env").read_text()
    check(str(game) in saved and "EBOOT.elf" in saved, f"use_disc saves the paths: {saved}")
    c3 = type("C", (), {"work": str(weu), "paths": {}})()
    check(firstrun.use_disc(c3, str(eud), said.append) == [] and c3.paths.get("game") == eg
          and c3.paths.get("psarc") == str(eud / "PS3_GAME" / "USRDIR" / "data_ps3.psarc")
          and c3.paths.get("eboot") == str(weu / "prep" / "EBOOT.elf"), f"use_disc saves the EU disc's archive: {c3.paths}")
    c2 = type("C", (), {"work": str(tmp / "w3"), "paths": {}})()
    probs = firstrun.use_disc(c2, str(tmp / "trilogy.iso"))
    check(probs and probs[0].startswith(rd.HELP["iso"][:30]), f"use_disc returns the problem's text: {probs}")
    # the first run's questions (--interactive): "5. From my disc" takes the disc's folder; the disc's package typed
    # where RPCS3's folder is asked (4) goes the disc's way too, instead of "not an RPCS3 folder"
    real_imp = firstrun.rpcs3_import
    firstrun.rpcs3_import = lambda: type("NoRpcs3", (), {"resolve": staticmethod(
        lambda hint: {"status": "not_found", "problems": []})})
    firstrun.rpcs3_disc = lambda: type("Disc", (), {"is_disc": staticmethod(rd.is_disc), "prepare": staticmethod(
        lambda work, d, log=None, step=None: rd.prepare(work, d, exe=[str(fake)], log=log, step=step))})
    for choice, given in (("5", disc), ("4", pkg)):
        c4 = type("C", (), {"work": str(work), "paths": {}})()
        said = []
        answers = iter([choice, str(given), "2"])
        took = firstrun.offer_rpcs3(c4, None, ask=lambda q: next(answers), say=said.append)
        check(took and c4.paths.get("eboot") == str(work / "prep" / "EBOOT.elf") and c4.paths.get("game") == str(game)
              and not any("not an RPCS3 folder" in s for s in said),
              f"the questions' {choice} with {os.path.basename(given)}: the game from the disc: {c4.paths} {said}")
    answers = iter(["3", "2"])
    said = []
    firstrun.offer_rpcs3(type("C", (), {"work": str(work), "paths": {}})(), None, ask=lambda q: next(answers),
                         say=said.append)
    check(any("5. From my disc" in s for s in said) and "From my disc" in firstrun.SHOW_ME_HOW
          and firstrun.SHOW_ME_HOW in said, "the questions offer the disc, and Show me how says so")
    firstrun.rpcs3_import = real_imp
    firstrun.rpcs3_disc = real
    a = type("A", (), {"disc": str(disc), "rpcs3": "", "game": None, "eboot": None, "psarc": None, "jobs": 4,
                       "dlss": None})()
    args = launch.firstrun_args(str(tmp), a, environ={})
    check(args == ["--disc", str(disc), "--jobs", "4"], f"the launcher passes --disc on, over --rpcs3: {args}")
    check(launch.classify("disc", [rd.HELP["psn_pkg"]], 1) == launch.WRONG_EDITION, "the Store package: edition code")
    check(launch.classify("data", ["the game did not pass the key of its data archive within 300 s"], 1)
          == launch.EXIT["NO_DATA_KEY"][0] and launch.classify("data", [], 130) == launch.STOPPED,
          "a failed data step: its own code (79), a stop still a stop")
    check(launch.classify("disc", [rd.HELP["no_pkg"]], 1) == launch.FILE_MISSING, "no package: the missing-file code")
    check(launch.classify("disc", [rd.HELP["eu_pkg"]], 1) == launch.WRONG_EDITION, "the EU package: edition code")
    check("--disc" in launch.parser().format_help(), "the launcher takes --disc")

# ---- unpacking RPCS3's Windows build (#202: 7-Zip installed on D:, Windows 10's tar cannot open the .7z)
with tempfile.TemporaryDirectory() as t:
    tmp = pathlib.Path(t)
    d7 = tmp / "D" / "Program Files (x86)" / "7-Zip"
    pf = tmp / "C" / "Program Files"
    for exe in (d7 / "7z.exe", pf / "7-Zip" / "7z.exe"):
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"MZ")
    env = {"ProgramFiles": str(pf), "ProgramW6432": str(pf), "ProgramFiles(x86)": str(tmp / "C" / "nothing"),
           "SystemRoot": str(tmp / "C" / "Windows")}
    exes = rd.seven_zip_exes(env, registry=lambda: [str(d7), str(tmp / "gone")], which=lambda n: None)
    check(exes == [str(d7 / "7z.exe"), str(pf / "7-Zip" / "7z.exe")],
          f"7-Zip found where its installer recorded it, then in Program Files, once each, only if there: {exes}")
    tools = rd.unpack_tools("a.7z", "out", env, registry=lambda: [str(d7)], which=lambda n: None)
    check(tools[0][0].endswith(os.path.join("System32", "tar.exe")) and [x[0] for x in tools[1:]] == exes
          and tools[1][1:] == ["x", "-y", "-oout", "a.7z"], f"Windows' tar first, then each 7-Zip: {tools}")

    bad = tmp / "bad.sh"
    bad.write_text("#!/bin/sh\necho 'ERROR: Unsupported Method : a.7z' >&2\nexit 2\n")
    good = tmp / "good.sh"
    good.write_text('#!/bin/sh\nfor a; do case "$a" in -o*) touch "${a#-o}/rpcs3.exe";; esac; done\n')
    for f in (bad, good):
        f.chmod(0o755)
    said = []
    dest = tmp / "rpcs3"
    ok = rd._unpack_7z("a.7z", str(dest), tools=[[str(tmp / "no-tar.exe")], [str(bad)],
                                                  [str(good), "x", "-y", "-o" + str(dest), "a.7z"]], log=said.append)
    check(ok and (dest / "rpcs3.exe").is_file(), f"the next tool is tried until rpcs3.exe is there: {said}")
    check(any("no-tar.exe is not there" in x for x in said)
          and any("failed (exit 2): ERROR: Unsupported Method" in x for x in said)
          and any(x.startswith("rpcs3: unpacked with") for x in said), f"each try is logged: {said}")
    check(not rd._unpack_7z("a.7z", str(tmp / "r2"), tools=[[str(bad)]], log=said.append), "no tool: False")

    # fetch on Windows: the pinned 7zr.exe when nothing installed unpacks it, checked by size and SHA-256
    seven = b"MZ 7zr stand-in"
    archive = b"7z stand-in"
    saved = (rd.WINDOWS, rd.PIN, rd.SEVENZR)
    rd.WINDOWS = True
    url7 = "https://github.com/RPCS3/rpcs3-binaries-win/releases/download/build-x/rpcs3-test_win64_msvc.7z"
    rd.PIN = {"version": "test", "windows": (url7, len(archive), sha(archive)), "linux": ("x", 1, "0" * 64)}
    rd.SEVENZR = ("test", "https://github.com/ip7z/7zip/releases/download/test/7zr.exe", len(seven), sha(seven))
    try:
        fetched = []

        def dl2(u, dest, fail7zr=False, body7zr=seven):
            fetched.append(u)
            if u.endswith("7zr.exe") and fail7zr:
                raise OSError("no network")
            pathlib.Path(dest).write_bytes(body7zr if u.endswith("7zr.exe") else archive)

        calls = []

        def unpack(a, d, tools=None, log=None):
            calls.append(tools)
            if tools is None:
                return False   # neither tar nor an installed 7-Zip
            os.makedirs(d, exist_ok=True)
            pathlib.Path(d, "rpcs3.exe").write_bytes(b"MZ")
            return tools[0][0].endswith("7zr.exe")

        w = tmp / "wwin"
        said = []
        exe, code = rd.fetch(str(w), log=said.append, download=dl2, unpack=unpack)
        z = w / "toolchain-cache" / "7zr" / "test" / "7zr.exe"
        check(code is None and exe == [str(w / "toolchain-cache" / "rpcs3" / "test" / "rpcs3.exe")]
              and calls[0] is None and calls[1][0] == [str(z), "x", "-y", "-o" + str(w / "toolchain-cache" / "rpcs3" / "test"),
                                                       str(w / "toolchain-cache" / "rpcs3" / "rpcs3-test_win64_msvc.7z")],
              f"7zr.exe unpacks it when nothing else does: {code} {exe} {calls}")
        check(fetched == [url7, rd.SEVENZR[1]] and z.is_file()
              and not (w / "toolchain-cache" / "rpcs3" / "rpcs3-test_win64_msvc.7z").exists(),
              f"downloaded from the pinned URLs, the archive deleted afterwards: {fetched}")
        check(rd.fetch_7zr(str(w), download=lambda u, d: fetched.append(u))[0] == str(z) and len(fetched) == 2,
              "a good 7zr.exe already there is not downloaded again")

        calls.clear()
        said = []
        w2 = tmp / "wwin2"
        res = rd.fetch(str(w2), log=said.append, download=lambda u, d: dl2(u, d, fail7zr=True), unpack=unpack)
        check(res == (None, "unpack") and not (w2 / "toolchain-cache" / "rpcs3" / "test").exists()
              and any("7zr.exe download failed" in x for x in said), f"no 7zr.exe either: unpack, logged: {res} {said}")
        w3 = tmp / "wwin3"
        res = rd.fetch(str(w3), download=lambda u, d: dl2(u, d, body7zr=b"MZ tampered"), unpack=unpack)
        check(res == (None, "unpack") and not (w3 / "toolchain-cache" / "7zr" / "test" / "7zr.exe").exists(),
              f"a wrong 7zr.exe is deleted and not run: {res}")
    finally:
        rd.WINDOWS, rd.PIN, rd.SEVENZR = saved

# ---- the pins and paths of the real thing
check(rd.CONTENT_ID.startswith("UP9000-NPUA80856"), "the content ID is Killzone HD's")
for k, suffix in (("linux", "_linux64.AppImage"), ("windows", "_win64_msvc.7z")):
    u, size, digest = REAL_PIN[k]
    check(u.startswith(f"https://github.com/RPCS3/rpcs3-binaries-{'linux' if k == 'linux' else 'win'}/releases/")
          and u.endswith(suffix) and REAL_PIN["version"] in u, f"{k}: the official RPCS3 build from its GitHub: {u}")
    check(size > 1 << 20 and len(digest) == 64 and digest == digest.lower(), f"{k}: pinned size and SHA-256")
v, u, size, digest = rd.SEVENZR
check(u == f"https://github.com/ip7z/7zip/releases/download/{v}/7zr.exe" and size > 100000 and len(digest) == 64
      and digest == digest.lower(), f"7zr.exe: 7-Zip's own GitHub release, pinned size and SHA-256: {u}")
print("test_rpcs3_disc:", "FAIL" if fails else "ok")
sys.exit(1 if fails else 0)

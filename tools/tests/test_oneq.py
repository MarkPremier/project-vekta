#!/usr/bin/env python3
"""Host test for tools/release/oneq.py, the one question ("Where is your game?") of every way in, and the doors in
tools/release/launch.py that ask it: the console's flow with scripted answers (the copy found offered as the answer,
"I don't know what to pick", Advanced, a .rap asked for a PlayStation Store package, a copy that is no game asked
again, quit); the confirmation's text (the edition, the official RPCS3's download line only when the copy needs it and
it is not in work/ yet, the space, the time estimate's arithmetic, the PC check's warnings, and the problems that stop
it); which window a door uses (zenity, kdialog, none; a terminal or not; Windows) and the commands those windows run
(subprocess replaced); the Windows window's answer file; the key=value command line the setup reads; and the
launcher's first start (the question with nothing given, the console in a terminal, a new terminal with no window,
the messages that were stderr only on Linux without a terminal). tools/release/intake.py and precheck.py (packages
1 and 2) are stand-ins here. No game, no network, no display."""
import io
import os
import pathlib
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "release"))
import oneq  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    print(("ok   " if cond else "FAIL ") + what)
    if not cond:
        fails += 1


GB = oneq.GB


class FakeIntake:
    """intake.py's contract: identify / find / prepare, with the contract's keys."""
    found = []
    calls = []

    @classmethod
    def find(cls, hint=None):
        cls.calls.append(("find", hint))
        return list(cls.found) if not hint else [dict(kind="installed", edition="eu", title="NPEA00418",
                                                      path=os.path.join(hint, "NPEA00418"), result="ok")]

    @classmethod
    def identify(cls, path, rap=None, work=None):
        cls.calls.append(("identify", path, rap))
        name = os.path.basename(path)
        if name == "holiday.jpg":
            return {"kind": "unknown", "result": "problem", "code": "not_a_game", "path": path,
                    "message": "That is a picture, not a game. Pick the folder of your copy."}
        if name.endswith(".pkg"):
            if not rap:   # as intake.py answers: a problem that asks for the .rap
                return {"kind": "pkg-store", "edition": "eu", "title": "NPEA00418", "path": path, "need_rpcs3": "1",
                        "need_rap": "1", "result": "problem", "code": "no_rap", "message": "Its licence was not found.",
                        "content_id": "EP9000-NPEA00418_00-GKILLZONE1000001"}
            return {"kind": "pkg-store", "edition": "eu", "title": "NPEA00418", "path": path, "need_rpcs3": "1",
                    "need_rap": "0", "need_bytes": str(7 * GB), "result": "ok",
                    "content_id": "EP9000-NPEA00418_00-GKILLZONE1000001"}
        if name.endswith(".iso"):
            return {"kind": "iso", "edition": "eu", "title": "BCES01743", "path": path, "need_rpcs3": 1,
                    "need_rap": 0, "need_bytes": 4 * GB, "result": "ok"}
        return {"kind": "installed", "edition": "us", "title": "NPUA80856", "path": path, "need_rpcs3": 0,
                "need_rap": 0, "need_bytes": 0, "result": "ok"}


class FakePrecheck:
    items = []

    @classmethod
    def check(cls, root, work, game=None, need_bytes=None):
        return list(cls.items)


oneq.intake = lambda: FakeIntake
oneq.precheck = lambda: FakePrecheck
oneq.machine = lambda: (8, 16 * GB, 8)
oneq.rpcs3_download = lambda work, ident: (37334950 if oneq.flag(ident.get("need_rpcs3", 0)) else 0)


def console(replies):
    answers = iter(replies)
    asked, said = [], []

    def ask(q):
        asked.append(q)
        try:
            return next(answers)
        except StopIteration:
            raise EOFError(f"no answer for {q!r}; asked {asked}") from None
    return oneq.ConsoleUi(ask, said.append), asked, said


with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    root, work = str(tmp / "port"), str(tmp / "port" / "work")
    installed = str(tmp / "rpcs3" / "dev_hdd0" / "game" / "NPUA80856")

    # ---- the console's flow
    FakeIntake.found = [dict(kind="installed", edition="us", title="NPUA80856", path=installed, result="ok")]
    ui, asked, said = console(["", ""])
    ch = oneq.choose(ui, root, work)
    text = "\n".join(said)
    check(ch is not None and ch.kind == "copy" and ch.args == ["--copy", installed],
          f"one copy found: it is the answer, Enter takes it, Enter installs: {ch}")
    check(asked[0] == f"Your game [{installed}]: " and asked[-1] == "Install now? [Y/n] " and len(asked) == 2,
          f"two questions in all, the found copy in brackets: {asked}")
    check(f"\n{oneq.QUESTION}\n{oneq.QUESTION_HINT}" in text and f"1. Killzone HD, USA edition (NPUA80856): {installed}"
          in text, "the question, its hint and the copy found are shown")
    check("Download:" not in text and "Found: Killzone HD (USA), installed in your RPCS3." in text,
          "a copy that needs no RPCS3 download has no download line")

    FakeIntake.found = []
    pkg = str(tmp / "dl" / "Killzone HD.pkg")
    rap = str(tmp / "dl" / "licence.rap")
    ui, asked, said = console(["?", str(tmp / "holiday.jpg"), f'"{pkg}"', rap, "y"])
    ch = oneq.choose(ui, root, work)
    text = "\n".join(said)
    check(oneq.help_text() in text and all(f"- {w}: " in text for w, _ in oneq.HELP_ROWS),
          "? shows what to pick for each kind of copy")
    check("That is a picture, not a game. Pick the folder of your copy." in text and
          sum(q.startswith("Your game") for q in asked) == 3, "a copy that is no game says why, then asks again")
    check(ch.kind == "copy" and ch.args == ["--copy", pkg, "--rap", rap] and oneq.RAP_QUESTION + ": " in asked and
          ("identify", pkg, rap) in FakeIntake.calls, f"a Store package asks for its .rap, then passes both: {ch}")
    check("Download: RPCS3, the PS3 emulator (37 MB, from RPCS3's own GitHub releases)." in text and
          "Found: Killzone HD (Europe), in a .pkg file." in text,
          "a copy that needs the official RPCS3 says it is downloaded, and its size")

    # the real intake.py: a European Store package with no .rap beside it answers result=problem code=no_rap; the
    # question asks for the .rap all the same (it was a dead end: only result=ok asked), then takes both
    import intake as real_intake  # noqa: E402
    import rpcs3_disc  # noqa: E402
    store = tmp / "store"
    store.mkdir()
    spkg, srap = store / "kzhd.pkg", store / "licence.rap"
    head = bytearray(0x100)
    head[:4] = rpcs3_disc.PKG_MAGIC
    head[0x30:0x30 + len(rpcs3_disc.EU_CONTENT_ID)] = rpcs3_disc.EU_CONTENT_ID.encode()
    spkg.write_bytes(bytes(head))
    srap.write_bytes(b"\0" * 16)
    real = real_intake.identify(str(spkg))
    check(real["result"] == "problem" and real.get("code") == "no_rap" and oneq.flag(real.get("need_rap")),
          f"intake.py: a Store package without its .rap is a problem that needs the .rap: {real}")
    oneq.intake = lambda: real_intake
    try:
        ui, asked, said = console([str(spkg), str(srap), ""])
        ch = oneq.choose(ui, root, work)
        check(ch is not None and ch.args == ["--copy", str(spkg), "--rap", str(srap)] and
              oneq.RAP_QUESTION in [s.strip() for s in said] and oneq.RAP_QUESTION + ": " in asked,
              f"with the real intake.py the .rap is asked for, then the package and the .rap are passed: {ch} {asked}")
        out = tmp / "store.txt"
        oneq.main(["check", str(spkg), "--root", root, "--out", str(out)])
        lines = out.read_text(encoding="utf-8-sig").splitlines()
        check("need_rap=1" in lines and "code=no_rap" in lines and not any(ln.startswith("line=") for ln in lines),
              f"check with the real intake.py: need_rap=1 and code=no_rap, no confirmation yet: {lines}")
    finally:
        oneq.intake = lambda: FakeIntake

    ui, asked, said = console(["q"])
    check(oneq.choose(ui, root, work) is None, "q quits")
    ui, asked, said = console([installed, "n", "q"])
    check(oneq.choose(ui, root, work) is None and sum(q.startswith("Your game") for q in asked) == 2,
          "No at the confirmation goes back to the question")

    # Advanced: RPCS3 in another place (the search runs there) and decrypted files
    ui, asked, said = console(["a", "1", str(tmp / "portable-rpcs3"), "", ""])
    ch = oneq.choose(ui, root, work)
    check(ch.args == ["--copy", str(tmp / "portable-rpcs3" / "NPEA00418")] and
          ("find", str(tmp / "portable-rpcs3")) in FakeIntake.calls,
          f"Advanced, RPCS3 elsewhere: the search runs there and its copy becomes the answer: {ch}")
    g, e, p = str(tmp / "files" / "NPUA80856"), str(tmp / "files" / "EBOOT.elf"), str(tmp / "files" / "data_ps3.psarc")
    ui, asked, said = console(["a", "2", g, e, p, ""])
    ch = oneq.choose(ui, root, work)
    check(ch.kind == "files" and ch.args == ["--game", g, "--eboot", e, "--psarc", p] and
          "in your decrypted files." in "\n".join(said), f"Advanced, decrypted files: the three paths: {ch}")
    check(any(oneq.ADVANCED_ROWS[0] in s and oneq.ADVANCED_ROWS[1] in s for s in said), "Advanced lists both ways")

    # the files saved by an earlier run are offered first
    os.makedirs(g)
    pathlib.Path(e).touch()
    pathlib.Path(p).touch()
    ui, asked, said = console(["", ""])
    ch = oneq.choose(ui, root, work, saved={"game": g, "eboot": e, "psarc": p})
    check(ch.kind == "saved" and ch.args == [] and asked[0] == f"Your game [{g}]: ",
          f"the files used last time are the answer when nothing else is found: {ch}")

    # DLSS: asked once, before the first confirmation; its line goes into the confirmation
    asks = []
    ui, asked, said = console([installed, "n", installed, ""])
    ch = oneq.choose(ui, root, work, dlss=lambda: asks.append(1) or "NVIDIA DLSS: downloaded.")
    check(asks == [1] and sum("NVIDIA DLSS: downloaded." in s for s in said) == 2, "the DLSS question is asked once")

    # DLSS is asked on Windows only with an NVIDIA driver (System32\\nvapi64.dll); on Linux as before
    sysroot = tmp / "Windows"
    (sysroot / "System32").mkdir(parents=True)
    check(not oneq.nvidia_present(True, {"SystemRoot": str(sysroot)}) and oneq.nvidia_present(False, {}),
          "no nvapi64.dll on Windows: no DLSS question; Linux: asked")
    (sysroot / "System32" / "nvapi64.dll").write_bytes(b"MZ")
    check(oneq.nvidia_present(True, {"SystemRoot": str(sysroot)}), "an NVIDIA driver on Windows: asked")
    import launch  # noqa: E402
    real_np = oneq.nvidia_present
    oneq.nvidia_present = lambda: False
    try:
        yes = []
        q = launch.dlss_question(str(tmp / "dl-root"), type("U", (), {"yes_no": lambda self, t: yes.append(t)})())
        check(q() is None and not yes, "the window door: no NVIDIA driver, no DLSS question")
        oneq.nvidia_present = lambda: True
        import firstrun as fr
        real_win, real_un = launch.kzbuild.WINDOWS, fr.dlss_unavailable
        fr.dlss_unavailable = lambda: False
        try:
            for win, script in ((True, "scripts\\run.cmd --dlss"), (False, "scripts/run.sh --dlss")):
                launch.kzbuild.WINDOWS = win
                yes.clear()
                launch.dlss_question(str(tmp / f"dl-{win}"), type("U", (), {
                    "yes_no": lambda self, t: yes.append(t)})())()
                check(len(yes) == 1 and script in yes[0], f"the DLSS question names this system's script: {yes}")
        finally:
            launch.kzbuild.WINDOWS, fr.dlss_unavailable = real_win, real_un
    finally:
        oneq.nvidia_present = real_np

    # ---- the confirmation
    ident = {"kind": "disc-us", "edition": "trilogy-us", "title": "NPUA80856", "need_rpcs3": 1, "need_bytes": 7 * GB}
    lines, probs = oneq.confirmation(ident, download=83306630, space=(8.6 * GB, 100 * GB), machine_=(4, 12 * GB, 4))
    check(lines == ["Found: Killzone HD (USA, from the Killzone Trilogy disc), in a copy of the disc.",
                    "Download: RPCS3, the PS3 emulator (83 MB, from RPCS3's own GitHub releases). The port uses it to "
                    "read your game's files. It stays inside the port's folder.",
                    "Space: 8.6 GB needed, 100.0 GB free.",
                    "Time: about 8 to 20 minutes on this PC (4 cores, 12 GB of free memory). Longer on a hard disk. "
                    "You can stop and go on later."] and probs == [], f"the confirmation, line by line: {lines}")
    lines, probs = oneq.confirmation(ident, download=0, space=(8.6 * GB, 3 * GB), checks=[
        {"item": "space", "status": "fail", "fix": "Free at least 5.6 GB on C:, then start again."},
        {"item": "vulkan", "status": "warn", "fix": "Install your graphics card's driver."},
        {"item": "path", "status": "fail", "fix": "Move the folder out of OneDrive."},
        {"item": "cpu", "status": "ok", "fix": ""}])
    check(not any(ln.startswith("Download") for ln in lines) and "Space: 8.6 GB needed, 3.0 GB free." in lines and
          probs == ["Problem: Free at least 5.6 GB on C:, then start again.", "Problem: Move the folder out of OneDrive."]
          and "Warning: Install your graphics card's driver." in lines,
          f"no download line without one; the PC check's failed items (too little space too) stop it, a warning does "
          f"not: {lines}")
    # the estimate: the jobs firstrun.py would run (cores and free memory), against the measured installs
    check([oneq.estimate(j) for j in (16, 8, 7, 4, 3, 2, 1, 0)] ==
          [(4, 8), (4, 8), (8, 20), (8, 20), (15, 25), (15, 25), (20, 30), (20, 30)],
          "the time estimate by jobs: 8+ 4-8 min, 4-7 8-20, 2-3 15-25, 1 20-30")
    import firstrun  # noqa: E402
    for what, cores, free, minutes in (("fast Windows PC, 238 s", 8, 24 * GB, 4), ("Linux desktop, 5-7 min", 8, 28 * GB, 6),
                                       ("Steam Deck, about 20 min", 4, 11 * 2**30, 20),
                                       ("4-core 8 GB VM on a hard disk, 22-24 min", 4, int(6.5 * 2**30), 23)):
        lo, hi = oneq.estimate(firstrun.jobs_for(free, cores))
        check(lo <= minutes <= hi, f"{what}: {lo} to {hi} minutes holds it")
    FakePrecheck.items = [{"item": "github", "status": "warn", "fix": "GitHub cannot be reached. Check the connection."}]
    lines, probs = oneq.summarise(root, work, {"kind": "iso", "edition": "eu", "title": "BCES01743", "need_rpcs3": 1,
                                               "need_bytes": 4 * GB})
    check(any(ln.startswith("Download: RPCS3, the PS3 emulator (37 MB,") for ln in lines) and
          not any(ln.startswith("Space:") for ln in lines) and lines[-1].startswith("Warning: GitHub"),
          f"summarise: the download, the PC check; no space line of its own without the check's: {lines}")
    FakePrecheck.items = []
    # Windows 10 with no 7-Zip: the RPCS3 download brings 7zr.exe along, and the confirmation says so
    check(oneq.sevenzr_download(work, True, 19045, []) == 601088 and oneq.sevenzr_download(work, True, 22631, []) == 0
          and oneq.sevenzr_download(work, True, 19045, ["C:/7-Zip/7z.exe"]) == 0 and
          oneq.sevenzr_download(work, False) == 0, "7zr.exe: only Windows 10 without 7-Zip downloads it")
    real_seven = oneq.sevenzr_download
    oneq.sevenzr_download = lambda work: 601088
    try:
        lines, _ = oneq.summarise(root, work, {"kind": "iso", "edition": "eu", "need_rpcs3": 1, "need_bytes": GB})
        lines2, _ = oneq.summarise(root, work, {"kind": "installed", "edition": "us", "need_rpcs3": 0})
    finally:
        oneq.sevenzr_download = real_seven
    check("Download: 7zr.exe, 7-Zip's small unpacker (0.6 MB, from 7-Zip's own GitHub releases). It unpacks RPCS3 on "
          "this PC. It stays inside the port's folder." in lines and not any("7zr" in ln for ln in lines2),
          f"the confirmation names the 7zr.exe download, only with RPCS3's: {lines}")
    # the real precheck.py: the space is counted once (intake's need_bytes passed as they are, the check adds the
    # build's own), in one unit; 10 GB free and 6 GB for the route is enough (it was "9.2 GB needed, 10.0 GB free" and
    # then "Free at least 1.8 GB", with Install blocked)
    import precheck as real_precheck  # noqa: E402

    class Facts(real_precheck.Facts):
        def system(self):
            return "windows"

        def drive(self, path):
            return "C:"

        def drive_name(self, path):
            return "C:"

        def free_bytes(self, path):
            return 10 * GB

        def drive_kind(self, path):
            return "fixed"

        def place_problems(self, root, work):
            return []
    real_check = real_precheck.check
    oneq.precheck = lambda: real_precheck
    real_precheck.check = lambda root, work, game=None, need_bytes=None, online=False: real_check(
        root, work, game, need_bytes, online, only=["space"], facts=Facts())
    try:
        lines, probs = oneq.summarise(root, work, {"kind": "iso", "edition": "eu", "need_rpcs3": 1,
                                                   "need_bytes": 6 * GB})
    finally:
        real_precheck.check = real_check
        oneq.precheck = lambda: FakePrecheck
    check("Space: 9.0 GB needed, 10.0 GB free." in lines and probs == [],
          f"the real PC check: intake's 6 GB plus the build's 3 GB, 10 GB free, nothing blocks: {lines} {probs}")

    check(oneq.found_line({"kind": "pkg", "edition": "trilogy-us", "need_rpcs3": 1}) ==
          "Found: Killzone HD (USA, from the Killzone Trilogy disc), in a .pkg file." and
          oneq.found_line({"kind": "installed", "edition": "eu", "need_rpcs3": 1}) ==
          "Found: Killzone HD (Europe), in a game folder.", "the Found line: the edition in short, then where")

    # ---- which window
    zen = lambda t: t == "zenity"   # noqa: E731
    kde = lambda t: t == "kdialog"   # noqa: E731
    both = lambda t: t in ("zenity", "kdialog")   # noqa: E731
    disp = {"DISPLAY": ":0"}
    check(oneq.pick_ui(work, True, disp, both, windows=False) == "console", "a terminal: the console's question")
    check(isinstance(oneq.pick_ui(work, False, {}, both, windows=True), oneq.WinUi), "Windows: its own window")
    check(oneq.pick_ui(work, False, disp, zen, windows=False).tool == "zenity", "no terminal, zenity: zenity")
    check(oneq.pick_ui(work, False, disp, kde, windows=False).tool == "kdialog", "no terminal, kdialog: kdialog")
    check(oneq.pick_ui(work, False, dict(disp, XDG_CURRENT_DESKTOP="KDE"), both, windows=False).tool == "kdialog" and
          oneq.pick_ui(work, False, disp, both, windows=False).tool == "zenity",
          "both: kdialog on KDE (the Steam Deck's desktop), zenity elsewhere")
    check(oneq.pick_ui(work, False, disp, lambda t: False, windows=False) is None and
          oneq.pick_ui(work, False, {}, both, windows=False) is None, "neither, or no display: none")
    check(oneq.terminal_argv(["sh", "run.sh"], disp, lambda t: t == "konsole") == ["konsole", "-e", "sh", "run.sh"]
          and oneq.terminal_argv(["sh"], {}, lambda t: True) is None, "a new terminal for the console's question")

    # ---- zenity and kdialog: the commands, with subprocess replaced
    class Run:
        def __init__(self, replies):
            self.replies, self.argvs = list(replies), []

        def __call__(self, argv, **kw):
            self.argvs.append(argv)
            self.kws = getattr(self, "kws", []) + [kw]
            rc, out = self.replies.pop(0) if self.replies else (1, "")
            return subprocess.CompletedProcess(argv, rc, out, "")
    found = [dict(kind="installed", edition="us", title="NPUA80856", path=installed, result="ok")]
    r = Run([(0, "0\n")])
    check(oneq.LinuxUi("zenity", run=r).question(found, installed) == installed and r.argvs[0][0] == "zenity" and
          "--list" in r.argvs[0] and f"Use Killzone HD, USA edition (NPUA80856): {installed}" in r.argvs[0],
          f"zenity: a list with the copy found; picking it answers: {r.argvs}")
    r = Run([(0, "1|\n"), (0, "/media/disc\n")])
    check(oneq.LinuxUi("zenity", run=r).question(found, "") == "/media/disc" and "--directory" in r.argvs[1],
          "zenity: Pick a folder... opens the folder picker")
    r = Run([(0, "2\n"), (0, "/dl/kz.iso\n")])
    check(oneq.LinuxUi("zenity", run=r).question(found, "") == "/dl/kz.iso" and
          any(a.startswith("--file-filter=") and "*.iso" in a and "*.pkg" in a for a in r.argvs[1]),
          "zenity: Pick a .pkg or .iso file... opens the file picker for those")
    r = Run([(0, "3\n")])
    check(oneq.LinuxUi("zenity", run=r).question(found, "") == oneq.HELP, "zenity: the help row")
    r = Run([(1, "")])
    check(oneq.LinuxUi("zenity", run=r).question(found, "") is None, "zenity: Quit")
    r = Run([(0, ""), (0, "0\n")])
    check(oneq.LinuxUi("zenity", run=r).question(found, installed) == installed and len(r.argvs) == 2 and
          "--radiolist" in r.argvs[0] and r.argvs[0][r.argvs[0].index("0") - 1] == "TRUE" and
          r.argvs[0].count("TRUE") == 1,
          f"zenity: a radio list with the copy found chosen; Next with no answer asks again (it quit before): "
          f"{r.argvs[0]}")
    check(oneq.LinuxUi("zenity", run=Run([(0, "")] * 9)).question([], "") is None,
          "zenity: a list that never answers stops after a few tries")
    z = oneq.LinuxUi("zenity", run=Run([(255, "")]))
    check(z.question(found, "") is None and z.failed, "zenity: an exit code other than 0 and 1 marks the window failed")
    r = Run([(0, "")])
    oneq.LinuxUi("zenity", run=r).info("x")
    env = r.kws[0]["env"]
    check("LD_LIBRARY_PATH" not in oneq.dialog_env({"SteamAppId": "1", "LD_LIBRARY_PATH": "/steam/rt"}) and
          oneq.dialog_env({"STEAM_RUNTIME": "1", "LD_LIBRARY_PATH": "/rt", "SYSTEM_LD_LIBRARY_PATH": "/usr/lib"})
          ["LD_LIBRARY_PATH"] == "/usr/lib" and
          oneq.dialog_env({"LD_LIBRARY_PATH": "/opt/x"})["LD_LIBRARY_PATH"] == "/opt/x" and isinstance(env, dict),
          "dialogs started from Steam get the system's library path, not Steam's runtime")
    r = Run([(0, "")])
    check(oneq.LinuxUi("zenity", run=r).confirm("Found: x") and "--ok-label=Install" in r.argvs[0] and
          "--cancel-label=Back" in r.argvs[0], "zenity: the confirmation's buttons are Install and Back")
    r = Run([(0, "4\n")])
    check(oneq.LinuxUi("kdialog", run=r).question(found, "") == oneq.ADVANCED and r.argvs[0][:4] ==
          ["kdialog", "--title", "Project Vekta", "--menu"], "kdialog: a menu; Advanced")
    r = Run([(0, "/games/kz\n")])
    check(oneq.LinuxUi("kdialog", run=r).pick_folder("x") == "/games/kz" and "--getexistingdirectory" in r.argvs[0],
          "kdialog: the folder picker")
    r = Run([(0, "")])
    check(oneq.LinuxUi("kdialog", run=r).confirm("y") and r.argvs[0][3:7] == ["--yes-label", "Install", "--no-label",
                                                                              "Back"], "kdialog: Install and Back")
    r = Run([(0, "")])
    oneq.LinuxUi("zenity", run=r).info("a <b> & c", error=True)
    check(r.argvs[0][2] == "--error" and "--text=a &lt;b&gt; &amp; c" in r.argvs[0], "zenity: messages escaped")

    check(all(f"- {w}: {p}" in oneq.help_text(True) for w, p in oneq.HELP_ROWS) and
          "rpcs3.exe" not in oneq.help_text(False) and ".config/rpcs3" in oneq.help_text(False),
          "the help names rpcs3.exe on Windows and RPCS3's settings folder on Linux")
    check(oneq.zenity_text("C:\\run & <x>") == "C:\\\\run &amp; &lt;x&gt;", "zenity: a backslash is not an escape")
    heights = []
    for n in (4, 5, 40):
        r = Run([(1, "")])
        oneq.LinuxUi("zenity", run=r).choose("t", ["x"] * n)
        heights += [int(a.split("=")[1]) for a in r.argvs[0] if a.startswith("--height=")]
    check(heights[1] - heights[0] >= 42 and heights[0] >= 390 and heights[2] <= 760,
          f"zenity: a list's window has room for every row and fits a 1280x800 screen: {heights}")
    r = Run([(1, ""), (1, "")])
    zui = oneq.LinuxUi("zenity", run=r)
    zui.pick_folder("x")
    zui.pick_file("x", ["iso"])
    home = os.path.expanduser("~")
    starts = [a.split("=", 1)[1] for v in r.argvs for a in v if a.startswith("--filename=")]
    check(len(starts) == 2 and all(os.path.dirname(s) == home and os.path.basename(s) for s in starts) and
          sum(a.startswith("--file-filter=") for a in r.argvs[1]) == 1,
          f"zenity's pickers open in the home folder, with one filter: {r.argvs}")

    class Popen:
        made = []

        def __init__(self, argv, **kw):
            self.argv, self.stdin, self.stopped = argv, io.StringIO(), False
            Popen.last = self
            Popen.made.append(self)

        def terminate(self):
            self.stopped = True
    zui = oneq.LinuxUi("zenity", popen=Popen)
    show, close = zui.progress()
    pulse = Popen.last
    show(0, "Getting your game ready (Tom & Jerry <1>)")
    show(42.6, "Compiling")
    fed = Popen.last.stdin.getvalue()
    check("--progress" in Popen.last.argv and "--pulsate" not in Popen.last.argv and fed == "42\n# Compiling\n",
          f"zenity's progress window is fed: {fed!r}")
    check("--pulsate" in pulse.argv and pulse.stopped and pulse.stdin.closed and Popen.last is not pulse,
          "zenity: a moving bar while the copy is made ready at 0 %, closed when the percentages start")
    close()
    Popen.made.clear()
    show, close = oneq.LinuxUi("zenity", popen=Popen).progress()
    show(0, "Getting your game ready (Tom & Jerry <1>)")
    check(Popen.made[0].stdin.getvalue() == "# Getting your game ready (Tom and Jerry (1))\n",
          f"zenity: the label reads the same as markup (zenity 3) and as text (zenity 4): {Popen.made[0].stdin.getvalue()!r}")
    kui = oneq.LinuxUi("kdialog", run=Run([(0, "org.kde.kdialog-1 /ProgressDialog\n")]), which=lambda t: t == "qdbus6")
    prog = kui.progress()
    check(prog is not None, "kdialog: a progress window through qdbus")
    Popen.made.clear()
    prog = oneq.LinuxUi("kdialog", popen=Popen, which=lambda t: t == "zenity").progress()
    check(prog is not None and Popen.made[0].argv[0] == "zenity", "kdialog without qdbus: zenity's bar when it is there")
    Popen.made.clear()
    show, close = oneq.LinuxUi("kdialog", popen=Popen, which=lambda t: False).progress()
    box = Popen.made[0]
    close()
    check(box.argv[:4] == ["kdialog", "--title", "Project Vekta", "--msgbox"] and "minutes" in box.argv[4] and
          box.stopped, f"kdialog alone: a box that says it is installing and for how long, closed at the end: {box.argv}")

    # Linux with no terminal: messages and questions in a window, else a notification
    r = Run([(0, "")])
    check(oneq.linux_message("No RPCS3", True, disp, zen, r) and r.argvs[0][:3] == ["zenity", "--title=Project Vekta",
                                                                                     "--error"], "a message in zenity")
    r = Run([(0, "")])
    check(oneq.linux_message("x", True, disp, lambda t: t == "notify-send", r) and r.argvs[0][0] == "notify-send",
          "no zenity nor kdialog: notify-send")
    check(not oneq.linux_message("x", True, {}, both, Run([])), "no display: nothing can be shown")
    check(oneq.linux_ask("Rebuild?", disp, kde, Run([(0, "")])) is True and
          oneq.linux_ask("Rebuild?", disp, kde, Run([(1, "")])) is False and
          oneq.linux_ask("Rebuild?", {}, kde, Run([])) is None, "yes or no in kdialog")

    # ---- Windows: the window writes its answer to a file (PowerShell replaced)
    def ps(answer):
        def run(argv, **kw):
            assert argv[0] == "powershell.exe" and argv[-2] == "-File" and "-EncodedCommand" not in argv
            run.script = pathlib.Path(argv[-1]).read_bytes()
            if answer is not None:
                pathlib.Path(kw["env"]["KZ_Q_OUT"]).write_text(answer + "\n", encoding="utf-8")
            run.env = kw["env"]
            return subprocess.CompletedProcess(argv, 0, "", "")
        return run
    w = oneq.WinUi(work, run=ps("path=D:\\Spiele\\Killzone HD.iso"))
    check(w.question(found, installed) == "D:\\Spiele\\Killzone HD.iso" and w.run.env["KZ_Q_HEAD"] == oneq.QUESTION
          and w.run.env["KZ_Q_DEFAULT"] == installed and w.run.env["KZ_Q_ITEMS"] == installed
          and "*.pkg;*.iso" in w.run.env["KZ_Q_FILTER"], "Windows: the question's window answers a path")
    check(w.run.env["KZ_Q_TEXT"].startswith("Found on this PC: Killzone HD, USA edition. Press Next to use it, or "
                                            "pick another copy.\n"),
          f"Windows: one copy found is named above the question: {w.run.env['KZ_Q_TEXT']!r}")
    w = oneq.WinUi(work, run=ps("path=x"))
    w.question(found * 2, "")
    check(w.run.env["KZ_Q_TEXT"].startswith("Found 2 copies on this PC: open the list to choose one."),
          "Windows: several copies found: open the list")
    w = oneq.WinUi(work, run=ps("action=pick1"))
    check(w.choose(oneq.ADVANCED, list(oneq.ADVANCED_ROWS)) == 1 and w.run.env["KZ_Q_MODE"] == "choose" and
          w.run.env["KZ_Q_ITEMS"] == "\n".join(oneq.ADVANCED_ROWS) and
          oneq.WinUi(work, run=ps("action=cancel")).choose(oneq.ADVANCED, list(oneq.ADVANCED_ROWS)) is None,
          "Windows: Advanced has one button for each choice, named by it, and Back (it was Yes and No)")
    check(oneq.WinUi(work, run=ps("action=help")).question(found, "") == oneq.HELP and
          oneq.WinUi(work, run=ps("action=cancel")).question(found, "") is None, "Windows: help and quit")
    check(oneq.WinUi(work, run=ps("action=ok")).confirm("x") and not oneq.WinUi(work, run=ps("action=cancel")).confirm("x"),
          "Windows: Install and Back")
    check(w.run.script.startswith(b"\xef\xbb\xbf") and b"FolderBrowserDialog" in w.run.script and
          b"\r\n" in w.run.script and b"TopMost" in w.run.script,
          "Windows: the window's script is a .ps1 file in work/logs (UTF-8 with BOM, CRLF), run with -File")
    flags = []
    w = oneq.WinUi(work, box=lambda text, f: flags.append(f) or 7)
    check(w.yes_no("DLSS?") is False and flags[-1] & 0x300 == 0x100 and flags[-1] & 0x0F == 0x04,
          "Windows: a yes or no box (the DLSS question) has No as its default button")
    w = oneq.WinUi(work, run=ps(None))
    check(w.question(found, "") is None and w.failed, "Windows: no answer file means PowerShell failed (the console then)")
    check(all(k in oneq.WIN_FORM for k in ("FolderBrowserDialog", "OpenFileDialog", "KZ_Q_OUT", "LinkLabel")),
          "the window has a folder button, a file button and the two links")

    # ---- the command line the setup reads
    out = tmp / "answer.txt"
    FakeIntake.found = found
    oneq.main(["find", "--out", str(out)])
    raw = out.read_bytes()
    lines = raw.decode("utf-8-sig").splitlines()
    check(raw.startswith(b"\xef\xbb\xbfoneq=1") and f"copy={installed}|Killzone HD, USA edition (NPUA80856)" in lines
          and lines[-1] == "result=ok", f"find: copy=PATH|EDITION lines, BOM, result last: {lines}")
    oneq.main(["check", pkg, "--root", root, "--out", str(out)])
    lines = out.read_text(encoding="utf-8-sig").splitlines()
    check("need_rap=1" in lines and "kind=pkg-store" in lines and not any(ln.startswith("line=") for ln in lines),
          f"check: a package without its .rap says so first: {lines}")
    oneq.main(["check", pkg, "--rap", rap, "--root", root, "--out", str(out)])
    lines = out.read_text(encoding="utf-8-sig").splitlines()
    check("line=Found: Killzone HD (Europe), in a .pkg file." in lines and "block=0" in lines and
          lines[-1] == "result=ok", f"check: the confirmation's lines: {lines}")
    oneq.main(["check", str(tmp / "holiday.jpg"), "--out", str(out)])
    lines = out.read_text(encoding="utf-8-sig").splitlines()
    check("result=problem" in lines and "message=That is a picture, not a game. Pick the folder of your copy." in lines,
          "check: a problem's message")

    # ---- the launcher's first start (launch.py)
    import launch  # noqa: E402

    class A:
        game = eboot = psarc = rpcs3 = copy = rap = disc = dlss = jobs = None
    lroot = tmp / "folder"
    (lroot / "scripts").mkdir(parents=True)
    (lroot / "scripts" / "run.sh").write_text("")
    check(launch.nothing_given(str(lroot), A(), {}), "nothing given or saved: the question")
    check(launch.nothing_given(str(lroot), None, {}) and launch.firstrun_args(str(lroot), None, {}) == ["--rpcs3"],
          "first_run(root) with no arguments, as update_build calls it, works (it raised TypeError before)")
    a = A()
    a.copy = "/x.iso"
    check(not launch.nothing_given(str(lroot), a, {}), "a copy given: no question")
    real = {k: getattr(launch, k) for k in ("in_terminal", "run_build")}
    real_pick, real_choose, real_term = oneq.pick_ui, oneq.choose, oneq.terminal_argv
    ran = []
    real_run = subprocess.run
    try:
        launch.kzbuild.WINDOWS = False
        subprocess.run = lambda argv, **kw: ran.append(argv) or subprocess.CompletedProcess(argv, 0)
        launch.in_terminal = lambda: True
        check(launch.ask_first(str(lroot), A()) == 0 and ran[-1] == ["sh", str(lroot / "scripts" / "run.sh")],
              f"Linux in a terminal: scripts/run.sh's question in this terminal: {ran}")
        launch.in_terminal = lambda: False
        oneq.pick_ui = lambda work, tty: None
        terms = []
        real_rit = launch.run_in_terminal
        launch.run_in_terminal = lambda root_, argv: terms.append(argv) or 0
        check(launch.ask_first(str(lroot), A()) == 0 and terms[-1] == ["sh", str(lroot / "scripts" / "run.sh")],
              "no terminal and no zenity or kdialog: the question in a new terminal")
        launch.run_in_terminal = real_rit
        oneq.terminal_argv = lambda argv, done=None: None
        check(launch.ask_first(str(lroot), A()) is None, "nothing at all can be shown: None (the automatic search)")

        class Gui:
            infos = []
            asked = []

            def info(self, text, error=False):
                Gui.infos.append(text)

            def yes_no(self, text):
                Gui.asked.append(text)
                return False

            def progress(self):
                return None
        oneq.pick_ui = lambda work, tty: Gui()
        oneq.choose = lambda ui, root, work, dlss=None: oneq.Choice("copy", {"path": "/g.iso"}, ["--copy", "/g.iso"])
        builds = []
        launch.run_build = lambda root, args, ui=None: builds.append((args, ui)) or (0, "RESULT ok=1 step=-", [])
        check(launch.ask_first(str(lroot), A()) == 0 and builds[-1][0] == ["--copy", "/g.iso"] and
              isinstance(builds[-1][1], Gui), "a window: the answer goes to firstrun.py --copy, with the window's bar")
        launch.run_build = lambda root, args, ui=None: (1, "RESULT ok=0 step=check", ["MISSING EBOOT.elf"])
        packages = []
        real_sp = launch.support_package
        launch.support_package = lambda root_, out="", environ=None, note=None: packages.append(note) or 0
        check(launch.ask_first(str(lroot), A()) == launch.FILE_MISSING and Gui.asked and
              "MISSING EBOOT.elf" in Gui.asked[-1] and Gui.asked[-1].endswith(launch.SUPPORT_OFFER) and not packages,
              "a failed build is told in the window, with its code, and a support package is offered")
        Gui.yes_no = lambda self, text: True
        launch.ask_first(str(lroot), A())
        check(packages == [""], "yes: the support package is made (no note asked: there is no terminal)")
        launch.support_package = real_sp
        Gui.yes_no = lambda self, text: Gui.asked.append(text) and False

        # once paths are saved (no question), a build with no terminal shows in the window's progress bar (it ran
        # out of sight for 20 minutes), and a failure offers the support package
        (lroot / "work").mkdir(exist_ok=True)
        (lroot / "work" / "paths.env").write_text("")
        launch.run_build = lambda root, args, ui=None: builds.append((args, ui)) or (0, "RESULT ok=1 step=-", [])
        check(launch.first_run(str(lroot), A()) == 0 and isinstance(builds[-1][1], Gui),
              f"first_run with saved paths and no terminal: the window's progress: {builds[-1]}")
        check(launch.update_build(str(lroot)) is True and builds[-1] == ([], builds[-1][1]) and
              isinstance(builds[-1][1], Gui), "a rebuild after an update with no terminal: the window's progress too")
        launch.run_build = lambda root, args, ui=None: (1, "RESULT ok=0 step=compile", ["error: x"])
        offers = []
        real_offer = launch.offer_report
        launch.offer_report = lambda root_, text: offers.append(text)
        launch.first_run(str(lroot), A())
        launch.offer_report = real_offer
        check(offers and "error: x" in offers[-1], f"a failed first run offers the support package: {offers}")
        (lroot / "work" / "paths.env").unlink()
        oneq.choose = lambda ui, root, work, dlss=None: None
        check(launch.ask_first(str(lroot), A()) == launch.STOPPED, "Quit: stopped, nothing built")
        # notify(): on Linux with no terminal the text is shown in a window too (it went only to stderr before)
        shown = []
        real_msg = oneq.linux_message
        oneq.linux_message = lambda text, error=True: shown.append(text) or True
        err, sys.stderr = sys.stderr, io.StringIO()
        try:
            launch.notify("No RPCS3 with Killzone HD was found.")
        finally:
            sys.stderr = err
            oneq.linux_message = real_msg
        check(shown == ["No RPCS3 with Killzone HD was found."], "notify with no terminal on Linux: a window too")
    finally:
        subprocess.run = real_run
        for k, v in real.items():
            setattr(launch, k, v)
        oneq.pick_ui, oneq.choose, oneq.terminal_argv = real_pick, real_choose, real_term
        launch.kzbuild.WINDOWS = os.name == "nt"

    # the questions in a new terminal: waited for until they end, even when the terminal program returns at once
    # (gnome-terminal: the launcher said "not built" while the question was still open)
    done = lroot / "work" / "logs" / "terminal-done"

    class Gone:
        def __init__(self, argv, **kw):
            Gone.argv = argv

        def poll(self):
            return 0
    steps = []

    def later(*writes):
        todo = list(writes)

        def sleep(_s):
            steps.append(1)
            if todo:
                name, text = todo.pop(0)
                pathlib.Path(str(done) + name).write_text(text)
        return sleep
    real_term = oneq.terminal_argv
    oneq.terminal_argv = lambda argv, done=None: real_term(argv, {"DISPLAY": ":0"}, lambda t: t == "gnome-terminal",
                                                           done)
    try:
        rc = launch.run_in_terminal(str(lroot), ["sh", "run.sh"], popen=Gone,
                                    sleep=later((".started", "4242\n"), (".tmp", ""), ("", "0\n")), alive=lambda pid: True)
        check(rc == 0 and Gone.argv[:5] == ["gnome-terminal", "--", "sh", "-c", oneq.TERMINAL_WRAP] and
              Gone.argv[5] == str(done) and Gone.argv[6:] == ["sh", "run.sh"] and len(steps) >= 3,
              f"a terminal that returns at once: waited for the questions' end: {rc} {Gone.argv}")
        rc = launch.run_in_terminal(str(lroot), ["sh", "run.sh"], popen=Gone,
                                    sleep=later((".started", "4242\n"), ("", "1\n")), alive=lambda pid: True)
        check(rc == launch.NOT_PREPARED, "the questions failed: not prepared")
        rc = launch.run_in_terminal(str(lroot), ["sh"], popen=Gone, sleep=later((".started", "4242\n")),
                                    alive=lambda pid: False)
        check(rc == launch.STOPPED, "the window closed during the questions: stopped")
        rc = launch.run_in_terminal(str(lroot), ["sh"], popen=Gone, sleep=lambda s: None, start_wait=0)
        check(rc is None, "the terminal never started the questions: None")
    finally:
        oneq.terminal_argv = real_term
    # the wrapper itself, in sh: the markers, the exit code, and after a failure it waits for Enter
    d2 = str(tmp / "wrap-done")
    r = subprocess.run(["sh", "-c", oneq.TERMINAL_WRAP, d2, "sh", "-c", "exit 3"], input="\n", capture_output=True,
                       text=True)
    check(r.returncode == 3 and open(d2).read().strip() == "3" and open(d2 + ".started").read().strip().isdigit() and
          "Press Enter" in r.stdout, f"the terminal wrapper: {r.returncode} {r.stdout!r}")

    # run_build with a progress window: the PROGRESS lines feed it, labelled by step
    class Proc:
        def __init__(self, argv, **kw):
            self.stdout = iter(["PROGRESS step=0/9 name=copy done=0 total=2 elapsed=0 pct=0.0 file=EBOOT.BIN\n",
                                "PROGRESS step=7/9 name=compile done=3 total=9 elapsed=9 pct=55.0\n"])
            Proc.argv = argv

        def wait(self):
            return 0
    fed = []

    class ProgUi:
        def progress(self):
            return (lambda pct, t: fed.append((pct, t))), (lambda: fed.append("closed"))
    rc, result, reasons = launch.run_build(str(lroot), ["--copy", "/g.iso"], ProgUi(), popen=Proc)
    check(fed == [(0.0, "Getting your game ready (EBOOT.BIN)"), (55.0, "Compiling"), "closed"] and
          "--bar" not in Proc.argv and "--copy" in Proc.argv, f"run_build feeds the window's bar: {fed}")

print("test_oneq:", "FAIL" if fails else "ok")
sys.exit(1 if fails else 0)

#!/usr/bin/env python3
"""One question: "Where is your game?". Every way in (the first run's console, the launcher's first start on Windows
and on Linux without a terminal, the Windows setup and RecompLauncher's game field) asks only this, answered by
pointing at a folder, a .pkg or an .iso; the port works out what kind of copy it is.

    tools/release/oneq.py find [--hint DIR] [--out FILE]
    tools/release/oneq.py check PATH [--rap FILE] [--decrypted] [--root DIR] [--out FILE]

The flow (choose()): look for a copy first, only where the port already looks (tools/release/intake.py find: RPCS3's
usual places, its games.yml, the root of each drive for a PS3 disc; never Downloads, the Desktop or a whole disk);
exactly one copy found is offered as the answer. Two extra ways out of the question: "I don't know what to pick" (a
short list of the kinds of copy accepted and what to pick for each, HELP_ROWS) and "Advanced" (decrypted files, or an
RPCS3 kept in another place). The answer goes to intake.identify; a PlayStation Store package without its .rap beside
it asks for the .rap. Then one confirmation (confirmation()): the edition found, what is downloaded (the official
RPCS3, only when the copy needs it and it is not already in work/), the space needed and free, a time estimate from
this PC's cores and memory (estimate(): measured, see ESTIMATES) and the PC check's warnings with their fixes
(tools/release/precheck.py). One Install, then one progress bar.

The two other packages of the plan are used only through intake() and precheck() here (the tests replace both):
intake.identify(path, rap) / find(hint) / prepare(work, ident, log=, step=) and precheck.check(root, work, game=,
need_bytes=), with the keys of their key=value contract (kind, edition, title, path, need_rpcs3, need_rap, need_bytes,
code, message; item, status, fix).

The doors: ConsoleUi (firstrun.py --interactive, scripts/run.cmd and run.sh, tools/install.sh), WinUi (the Windows
launcher's first start: one small window of the system's own, made with PowerShell and .NET Windows Forms, which every
Windows 10 and 11 has; nothing is installed), LinuxUi (zenity or kdialog, when the launcher starts with no terminal:
the Steam Deck, a file manager, a desktop shortcut) and the setup program (installer/vekta.iss runs `find` and `check`
with its own Python and reads their key=value lines). pick_ui() chooses.

The `check` and `find` commands print key=value lines, one per line (`line=` and `copy=` repeat), the first `oneq=1`,
the last `result=ok|problem`; --out writes them to a file in one rename, UTF-8 with a byte order mark, for the setup.
Standard library only, Python 3.8+.
"""
import argparse
import html
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
WINDOWS = os.name == "nt"
GB = 1 << 30   # one unit for every size shown, the PC check's (precheck.py): "GB" as Windows' Explorer counts them

# ------------------------------------------------------------------------------------------------- the words
QUESTION = "Where is your game?"
QUESTION_HINT = "Pick a folder, a .pkg file or an .iso file."
HELP = "I don't know what to pick"
ADVANCED = "Advanced"
# What to pick for each kind of copy the port takes (the plan's table of copies; docs/INSTALL.md has the same list)
HELP_ROWS = (
    ("Killzone HD installed in RPCS3",
     "It is found by itself. If it was not, pick your RPCS3 folder (where rpcs3.exe is)."),
    ("The Killzone Trilogy disc, copied to this PC",
     "The disc's folder (it has PS3_EXTRA in it), or the file DATA000.PKG."),
    ("The European Killzone HD disc (BCES-01743)", "The disc's folder (it has PS3_GAME in it)."),
    ("A disc image", "The .iso file."),
    ("A PlayStation Store download",
     "The .pkg file. If its .rap licence file is not in the same folder, you are asked for it."),
    ("A game folder copied from a PS3", "That folder (it has PARAM.SFO and USRDIR in it)."),
)
HELP_FOOT = "Not sure? Pick the top folder of your copy. You see what was found before anything happens."
ADVANCED_ROWS = ("My RPCS3 is in another place", "I have decrypted files (EBOOT.elf and data_ps3.psarc)")
RAP_QUESTION = "This is a PlayStation Store package. Pick its licence file (.rap)."
EDITIONS = {"us": "Killzone HD, USA edition", "eu": "Killzone HD, European edition",
            "trilogy-us": "Killzone HD from the Killzone Trilogy disc (USA)"}
# The confirmation's "Found:" line: the edition in short, then where the copy is (WHERE by kind; an installed game
# that the player's own RPCS3 reads, need_rpcs3=0, is "installed in your RPCS3")
FOUND = {"us": "Killzone HD (USA)", "eu": "Killzone HD (Europe)",
         "trilogy-us": "Killzone HD (USA, from the Killzone Trilogy disc)"}
WHERE = {"installed": "in a game folder", "disc-us": "in a copy of the disc", "disc-eu": "in a copy of the disc",
         "pkg": "in a .pkg file", "pkg-store": "in a .pkg file", "iso": "in a disc image (.iso)",
         "rpcs3-listed": "in your RPCS3's game list", "decrypted": "in your decrypted files",
         "saved": "in the files you used last time"}
# The first install's time, measured: a fast Windows PC 238 s (2026-11-21; 7 check, 49 lift, 60 data, 121 compile),
# the Linux desktop (VADER) 5 to 7 minutes, a Steam Deck about 20 minutes (#209: 4 cores, so 4 jobs) and a VM with 4
# cores, 8 GB and a hard disk 22 to 24 minutes (#134: one job). By the jobs firstrun.py would run (jobs_for: physical
# cores, 1.5 GB of free memory each): (at least this many jobs, fewest minutes, most minutes).
ESTIMATES = ((8, 4, 8), (4, 8, 20), (2, 15, 25), (1, 20, 30))


# rpcs3.exe is Windows' name; on Linux RPCS3 keeps its settings (games.yml, vfs.yml) in a folder of their own, hidden
# in the file pickers
RPCS3_WHERE = ("where rpcs3.exe is", "usually .config/rpcs3 in your home folder; Ctrl+H shows hidden folders")


def help_text(windows=WINDOWS):
    rows = [(what, pick if windows else pick.replace(*RPCS3_WHERE)) for what, pick in HELP_ROWS]
    return "\n".join([HELP + ":", ""] + [f"- {what}: {pick}" for what, pick in rows] + ["", HELP_FOOT])


# --------------------------------------------------------------------------------------- the other packages
def intake():
    """tools/release/intake.py (package 1; beside this file). The tests replace this function."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import intake as m   # noqa: E402
    return m


def precheck():
    """tools/release/precheck.py (package 2), or None when it is not there. The tests replace this function."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    try:
        import precheck as m   # noqa: E402
    except ImportError:
        return None
    return m


def flag(v):
    return str(v).strip().lower() in ("1", "true", "yes")


def find_copies(hint=None):
    """The copies intake.find() sees (only where the port already looks), usable ones only, as identify() dicts."""
    try:
        found = intake().find(hint) if hint else intake().find()
    except Exception as e:   # noqa: BLE001  (the search must never stop the question)
        print(f"oneq: the search for a copy stopped: {type(e).__name__}: {e}", file=sys.stderr)
        return []
    return [f for f in found or [] if f.get("result", "ok") == "ok" and f.get("path")
            and f.get("kind") not in ("unknown", "missing", "iso-encrypted")]


def identify(path, rap=None, work=None):
    """intake.identify(path, rap, work) as a dict; a problem answer when it stops. work lets intake leave out a copy
    to work/ that is not needed (the copy already on work/'s drive)."""
    kw = {k: v for k, v in (("rap", rap), ("work", work)) if v}
    try:
        r = dict(intake().identify(path, **kw))
    except Exception as e:   # noqa: BLE001
        return {"kind": "unknown", "result": "problem", "code": "error", "path": path,
                "message": f"That could not be read ({type(e).__name__}: {e})."}
    r.setdefault("path", path)
    return r


def needs_rap(ident):
    """A PlayStation Store copy whose licence (.rap) was not found: intake answers result=problem, code=no_rap,
    need_rap=1 (an answer that is ok but still needs the .rap is taken the same way)."""
    return flag(ident.get("need_rap", 0)) and (ident.get("result") == "ok" or ident.get("code") == "no_rap")


def copy_args(ident, rap=None):
    """firstrun.py's arguments for a copy the question took (package 1's --copy PATH [--rap FILE])."""
    rap = rap or ident.get("rap")
    return ["--copy", ident["path"]] + (["--rap", rap] if rap else [])


def edition_text(ident):
    name = EDITIONS.get(ident.get("edition"), "Killzone HD")
    return name + (f" ({ident['title']})" if ident.get("title") else "")


def found_note(found):
    """The Windows window's line above the question about the copies found (the setup says the same)."""
    if len(found) == 1:
        f = found[0]
        what = EDITIONS.get(f.get("edition")) or ("the files you used last time" if f.get("kind") == "saved" else
                                                  "Killzone HD")
        return f"Found on this PC: {what}. Press Next to use it, or pick another copy.\n"
    if found:
        return f"Found {len(found)} copies on this PC: open the list to choose one.\n"
    return ""


def label(ident):
    """One line for a copy in a list: the edition and the path."""
    return f"{edition_text(ident)}: {ident.get('path', '')}"


# ---------------------------------------------------------------------------------------------- the confirmation
def rpcs3_download(work, ident):
    """Bytes of the official RPCS3 download this copy needs (intake's need_rpcs3, and not yet in work/), else 0."""
    if not flag(ident.get("need_rpcs3", 0)):
        return 0
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import rpcs3_disc   # noqa: E402  (the pinned build: its size, and whether it is already in work/)
    if rpcs3_disc.installed_exe(work):
        return 0
    return rpcs3_disc.PIN[rpcs3_disc.os_key()][1]


def windows_build():
    import platform
    try:
        return int(platform.version().split(".")[-1])
    except (ValueError, IndexError):
        return 0


def sevenzr_download(work, windows=WINDOWS, build=None, sevens=None):
    """Bytes of 7-Zip's 7zr.exe that the RPCS3 download brings along on this PC, else 0: Windows 10 (Windows 11's own
    tar opens RPCS3's .7z) with no 7-Zip installed and no 7zr.exe in work/ yet (rpcs3_disc.fetch, #202)."""
    if not windows:
        return 0
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import rpcs3_disc   # noqa: E402
    if (windows_build() if build is None else build) >= 22000:
        return 0
    if rpcs3_disc.seven_zip_exes() if sevens is None else sevens:
        return 0
    ver, _url, size, _sha = rpcs3_disc.SEVENZR
    if os.path.isfile(os.path.join(work, "toolchain-cache", "7zr", ver, "7zr.exe")):
        return 0
    return size


SEVENZR_LINE = ("Download: 7zr.exe, 7-Zip's small unpacker ({mb:.1f} MB, from 7-Zip's own GitHub releases). It unpacks "
                "RPCS3 on this PC. It stays inside the port's folder.")


def machine():
    """(physical cores, free memory in bytes or None, the build's jobs): what firstrun.py would use."""
    if HERE not in sys.path:
        sys.path.insert(0, HERE)
    import firstrun   # noqa: E402
    cores = firstrun.physical_cores() or os.cpu_count() or 1
    free = firstrun.available_ram()
    jobs = firstrun.env_jobs() or firstrun.jobs_for(free, cores)
    return cores, free, jobs


def estimate(jobs):
    """(fewest, most) minutes for the first install with this many build jobs (ESTIMATES)."""
    for least, lo, hi in ESTIMATES:
        if jobs >= least:
            return lo, hi
    return ESTIMATES[-1][1:]


def estimate_line(cores, free, jobs):
    lo, hi = estimate(jobs)
    mem = f", {free / GB:.0f} GB of free memory" if free else ""
    return (f"Time: about {lo} to {hi} minutes on this PC ({cores} cores{mem}). Longer on a hard disk. "
            "You can stop and go on later.")


def run_precheck(root, work, game=None, need_bytes=None):
    """precheck.check()'s items as [{"item", "status", "fix"}]; [] when it is not there or stops."""
    m = precheck()
    if m is None:
        return []
    try:
        items = m.check(root, work, game=game, need_bytes=need_bytes)
    except Exception as e:   # noqa: BLE001
        print(f"oneq: the PC check stopped: {type(e).__name__}: {e}", file=sys.stderr)
        return []
    return [{"item": i.get("item") or i.get("id", ""), "status": i.get("status", "ok"),
             "fix": i.get("fix") or i.get("text") or i.get("message", ""), "need": i.get("need"),
             "free": i.get("free")} for i in items or []]


def gb(n):
    return f"{n / GB:.1f} GB"


def found_line(ident):
    """"Found: Killzone HD (USA, from the Killzone Trilogy disc), in a .pkg file." """
    kind = ident.get("kind")
    where = "installed in your RPCS3" if kind == "installed" and not flag(ident.get("need_rpcs3", 0)) else \
        WHERE.get(kind, "")
    return f"Found: {FOUND.get(ident.get('edition'), 'Killzone HD')}" + (f", {where}." if where else ".")


def confirmation(ident, *, download=0, space=None, machine_=None, checks=(), extra=()):
    """(lines, problems) for the confirmation: what was found, what is downloaded (only when download > 0), the space,
    the time, then the PC check's warnings. problems are the lines that stop the install (a failed check, too little
    space among them); the player fixes them and answers again. space: (bytes needed, bytes free or None) of the work
    folder's drive, as the PC check's space item counted them (it also says when they are too few). extra: more
    download lines (DLSS, the build tools)."""
    lines, problems = [], []
    lines.append(found_line(ident))
    if download:
        lines.append(f"Download: RPCS3, the PS3 emulator ({download / 1e6:.0f} MB, from RPCS3's own GitHub releases). "
                     "The port uses it to read your game's files. It stays inside the port's folder.")
    lines += list(extra)
    if space:
        need, free = space
        lines.append(f"Space: {gb(need)} needed, {gb(free)} free." if free is not None else
                     f"Space: about {gb(need)} needed.")
    if machine_:
        lines.append(estimate_line(*machine_))
    for c in checks:
        if c["status"] == "ok" or not c["fix"]:
            continue
        line = ("Problem: " if c["status"] == "fail" else "Warning: ") + c["fix"]
        lines.append(line)
        if c["status"] == "fail":
            problems.append(line)
    return lines, problems


def summarise(root, work, ident, extra=(), checks=None):
    """confirmation() for this PC: the download, the free space in work/, the time and the PC check."""
    need = int(ident.get("need_bytes") or 0)   # intake's bytes for the copy's route; the PC check adds the build's
    try:
        download = rpcs3_download(work, ident)
    except (ImportError, OSError, KeyError):
        download = 0
    try:
        seven = sevenzr_download(work) if download else 0
    except (ImportError, OSError, AttributeError, ValueError):
        seven = 0
    if seven:
        extra = [SEVENZR_LINE.format(mb=seven / 1e6)] + list(extra)
    try:
        mach = machine()
    except (ImportError, OSError):
        mach = None
    if checks is None:
        checks = run_precheck(root, work, game=ident.get("path"), need_bytes=need)
    sp = next((c for c in checks if c.get("item") == "space" and c.get("need")), None)
    return confirmation(ident, download=download, space=(sp["need"], sp.get("free")) if sp else None, machine_=mach,
                        checks=checks, extra=extra)


# ----------------------------------------------------------------------------------------------------- the flow
class Choice:
    """What the player chose: kind "copy" (args: --copy PATH [--rap FILE]), "files" (--game, --eboot, --psarc: the
    decrypted files) or "saved" (the paths saved last time; no arguments)."""
    def __init__(self, kind, ident, args, paths=None):
        self.kind, self.ident, self.args, self.paths = kind, ident, args, paths or {}

    def __repr__(self):
        return f"Choice({self.kind!r}, {self.args!r})"


def saved_copy(saved):
    """The paths saved by an earlier run (work/paths.env), as a found copy, when all three files are still there."""
    if saved and all(saved.get(n) and os.path.exists(saved[n]) for n in ("game", "eboot", "psarc")):
        return {"kind": "saved", "result": "ok", "path": saved["game"], "need_bytes": 0, "need_rpcs3": 0}
    return None


def advanced(ui, found):
    """The Advanced choices: RPCS3 in another place (the search runs there; returns the new list of copies) or the
    decrypted files (returns a Choice). None: back to the question with nothing changed."""
    pick = ui.choose(ADVANCED, list(ADVANCED_ROWS))
    if pick == 0:
        d = ui.pick_folder("Your RPCS3 folder (where rpcs3.exe is, or its config folder)" if WINDOWS else
                           f"Your RPCS3 folder ({RPCS3_WHERE[1]})")
        if not d:
            return None
        more = find_copies(d)
        if not more:
            ui.info(f"No Killzone HD was found in the RPCS3 at {d}. Install the game in that RPCS3 first, or answer "
                    "the question with your copy.", error=True)
            return None
        return more
    if pick == 1:
        game = ui.pick_folder("Your installed game folder (it has PARAM.SFO and USRDIR in it)")
        eboot = game and ui.pick_file("Your decrypted EBOOT.elf", ["elf"])
        psarc = eboot and ui.pick_file("Your decrypted data_ps3.psarc", ["psarc"])
        if not psarc:
            return None
        paths = {"game": game, "eboot": eboot, "psarc": psarc}
        ident = {"kind": "decrypted", "result": "ok", "path": game, "need_bytes": 0, "need_rpcs3": 0}
        return Choice("files", ident, ["--game", game, "--eboot", eboot, "--psarc", psarc], paths)
    return None


def choose(ui, root, work, hint=None, saved=None, dlss=None, extra=()):
    """The question, its help and Advanced, the .rap when needed, then the confirmation: a Choice, or None when the
    player quits. dlss(): called once before the first confirmation (the DLSS question), returns a download line or
    None. extra: download lines that always apply (the build tools on a source checkout)."""
    found = find_copies(hint)
    last = saved_copy(saved)
    if last:
        found = [last] + found
    asked_dlss, dlss_line = False, None
    while True:
        default = found[0]["path"] if len(found) == 1 else ""
        got = ui.question(found, default)
        if got is None:
            return None
        if got == HELP:
            ui.info(help_text())
            continue
        if got == ADVANCED:
            r = advanced(ui, found)
            if isinstance(r, list):
                found = r
                continue
            if r is None:
                continue
            choice = r
        else:
            path = os.path.abspath(os.path.expanduser(got.strip().strip("'\"")))
            known = next((f for f in found if f.get("path") == path), None)
            if known and known["kind"] == "saved":
                choice = Choice("saved", known, [])
            else:
                ident = identify(path, work=work)
                rap = None
                if needs_rap(ident):
                    ui.info(RAP_QUESTION)   # the system's file pickers do not show their title
                    rap = ui.pick_file(RAP_QUESTION, ["rap"])
                    if not rap:
                        continue
                    ident = identify(path, rap, work)
                if ident.get("result") != "ok":
                    ui.info(ident.get("message") or "That is not a copy of Killzone HD the port can use. "
                            + HELP_FOOT, error=True)
                    continue
                choice = Choice("copy", ident, copy_args(ident, rap))
        if dlss and not asked_dlss:
            asked_dlss, dlss_line = True, dlss()
        lines, problems = summarise(root, work, choice.ident, extra=list(extra) + ([dlss_line] if dlss_line else []))
        if problems:
            ui.info("\n".join(lines + ["", "Fix the problem above, then answer again."]), error=True)
            continue
        if ui.confirm("\n".join(lines)):
            return choice


# --------------------------------------------------------------------------------------------------------- the UIs
class ConsoleUi:
    """The question in a console (firstrun.py --interactive): typed or pasted paths, numbers for the found copies."""
    def __init__(self, ask=input, say=print):
        self.ask, self.say = ask, say

    def question(self, found, default):
        self.say("\n" + QUESTION + "\n" + QUESTION_HINT + " Type or paste its path (or drag it here).")
        if found:
            self.say("Found on this PC:")
            for i, f in enumerate(found, 1):
                self.say(f"  {i}. {label(f) if f['kind'] != 'saved' else 'The files you used last time: ' + f['path']}")
        self.say(f"  ? = {HELP}    a = {ADVANCED}    q = quit")
        while True:
            got = self.ask(f"Your game{f' [{default}]' if default else ''}: ").strip()
            if not got and default:
                return default
            if got.lower() in ("q", "quit"):
                return None
            if got in ("?", "h", "help"):
                return HELP
            if got.lower() in ("a", "advanced"):
                return ADVANCED
            if got.isdigit() and 1 <= int(got) <= len(found):
                return found[int(got) - 1]["path"]
            if got:
                return got

    def info(self, text, error=False):
        self.say("\n" + text)

    def confirm(self, text):
        self.say("\n" + text)
        return self.ask("Install now? [Y/n] ").strip().lower() not in ("n", "no")

    def yes_no(self, text):
        self.say("\n" + text)
        return self.ask("[y/N] ").strip().lower() in ("y", "yes")

    def choose(self, title, options):
        self.say("\n" + title + ":" + "".join(f"\n  {i}. {o}" for i, o in enumerate(options, 1)))
        got = self.ask("Your choice (Enter: back): ").strip()
        return int(got) - 1 if got.isdigit() and 1 <= int(got) <= len(options) else None

    def _path(self, title):
        got = self.ask(title + ": ").strip().strip("'\"")
        return os.path.abspath(os.path.expanduser(got)) if got else None

    def pick_folder(self, title):
        return self._path(title)

    def pick_file(self, title, exts):
        return self._path(title)


def run_quiet(argv, run=subprocess.run, **kw):
    """(exit code, stdout) of a dialog program; (None, "") when it cannot be started."""
    try:
        r = run(argv, capture_output=True, text=True, encoding="utf-8", errors="replace", **kw)
    except (OSError, ValueError):
        return None, ""
    return r.returncode, r.stdout


# Steam's runtime puts its own libraries first (LD_LIBRARY_PATH, LD_PRELOAD); the system's zenity or kdialog may not
# start with them. Steam keeps the system's values in SYSTEM_LD_LIBRARY_PATH and SYSTEM_LD_PRELOAD.
STEAM_MARKS = ("STEAM_RUNTIME", "SteamAppId", "SteamGameId", "STEAM_COMPAT_DATA_PATH", "SteamEnv")


def dialog_env(environ=None):
    """The environment for a dialog program: under Steam, the system's library path instead of Steam's."""
    env = dict(os.environ if environ is None else environ)
    if any(env.get(k) for k in STEAM_MARKS) or "steam" in env.get("LD_LIBRARY_PATH", "").lower():
        for var in ("LD_LIBRARY_PATH", "LD_PRELOAD"):
            system = env.pop("SYSTEM_" + var, None)
            if system:
                env[var] = system
            else:
                env.pop(var, None)
    return env


def zenity_text(text):
    """text for zenity's --text: markup, in which zenity also reads backslash escapes (a \\r in a path was lost)."""
    return html.escape(text).replace("\\", "\\\\")


def zenity_label(text):
    """One line for zenity's progress window: zenity 3 reads it as markup and zenity 4.0 as plain text, so the
    characters that differ are left out instead of escaped."""
    return " ".join(str(text).replace("&", "and").translate({ord("<"): "(", ord(">"): ")", ord("\\"): "/"}).split())


def zenity_height(rows):
    """A list window's height that shows every row (zenity 4.0.1: 42 pixels a row), at most a Steam Deck's screen."""
    return f"--height={min(720, 220 + 44 * rows)}"


class LinuxUi:
    """zenity or kdialog: a list for the question, the system's own file and folder pickers, message boxes, and a
    progress window fed by firstrun.py's PROGRESS lines (progress()). failed is True once the dialog program did not
    answer as it should (an exit code other than 0, OK, and 1, Cancel, or it could not start): the caller then asks in
    a terminal."""
    def __init__(self, tool, run=subprocess.run, popen=subprocess.Popen, which=shutil.which):
        self.tool, self.run, self.popen, self.which = tool, run, popen, which
        self.title = "Project Vekta"
        self.failed = False

    def _call(self, argv):
        rc, out = run_quiet(argv, self.run, env=dialog_env())
        if rc not in (0, 1):
            self.failed = True
        return rc, out

    def _z(self, *args):
        return self._call([self.tool, f"--title={self.title}", *args])

    def _k(self, *args):
        return self._call([self.tool, "--title", self.title, *args])

    def question(self, found, default):
        rows = [("copy", f["path"], "Use " + (label(f) if f["kind"] != "saved" else
                                             "the files you used last time: " + f["path"])) for f in found]
        rows += [("folder", "", "Pick a folder..."), ("file", "", "Pick a .pkg or .iso file..."),
                 ("help", "", HELP), ("advanced", "", ADVANCED + "...")]
        text = QUESTION + "\n" + QUESTION_HINT
        pick = next((i for i, r in enumerate(rows) if r[0] == "copy" and default and r[1] == default), 0)
        for _ in range(5):
            if self.tool == "zenity":
                # a radio list: one row is always chosen (the copy found, else the first), so Next always answers
                argv = ["--list", "--radiolist", f"--text={zenity_text(text)}", "--column=", "--column=",
                        "--column=Your game", "--hide-column=2", "--print-column=2", "--width=640",
                        zenity_height(len(rows)),
                        "--ok-label=Next", "--cancel-label=Quit"]
                for i, (_, _, shown) in enumerate(rows):
                    argv += ["TRUE" if i == pick else "FALSE", str(i), shown]
                rc, out = self._z(*argv)
            else:
                argv = ["--menu", text]
                for i, (_, _, shown) in enumerate(rows):
                    argv += [str(i), shown]
                rc, out = self._k(*argv)
            out = out.strip().split("|")[0]
            if rc != 0 or out:
                break
            # Next with no row chosen: the question again, not a silent quit
        if rc != 0 or not out.isdigit() or int(out) >= len(rows):
            return None
        what, path, _ = rows[int(out)]
        if what == "copy":
            return path
        if what == "help":
            return HELP
        if what == "advanced":
            return ADVANCED
        got = self.pick_folder(QUESTION) if what == "folder" else self.pick_file(QUESTION, ["pkg", "iso"])
        return got or self.question(found, default)

    def info(self, text, error=False):
        if self.tool == "zenity":
            self._z("--error" if error else "--info", f"--text={zenity_text(text)}", "--width=520")
        else:
            self._k("--error" if error else "--msgbox", text)

    def confirm(self, text):
        if self.tool == "zenity":
            rc, _ = self._z("--question", f"--text={zenity_text(text)}", "--ok-label=Install", "--cancel-label=Back",
                            "--width=560")
        else:
            rc, _ = self._k("--yes-label", "Install", "--no-label", "Back", "--yesno", text)
        return rc == 0

    def yes_no(self, text):
        return tool_yes_no(self.tool, text, self.run)

    def choose(self, title, options):
        if self.tool == "zenity":
            argv = ["--list", f"--text={zenity_text(title)}", "--column=", "--column=" + title, "--hide-column=1",
                    "--print-column=1", "--width=520", zenity_height(len(options)), "--ok-label=Next", "--cancel-label=Back"]
            for i, o in enumerate(options):
                argv += [str(i), o]
            rc, out = self._z(*argv)
        else:
            argv = ["--menu", title]
            for i, o in enumerate(options):
                argv += [str(i), o]
            rc, out = self._k(*argv)
        out = out.strip().split("|")[0]
        return int(out) if rc == 0 and out.isdigit() and int(out) < len(options) else None

    @staticmethod
    def _start(folder):
        """zenity's picker opened in folder: a name in it that is not there (zenity 4 opens the folder above the one
        it is given and marks it)."""
        return "--filename=" + os.path.join(folder, "Killzone HD")

    def pick_folder(self, title):
        start = os.path.expanduser("~")
        if self.tool == "zenity":
            rc, out = self._z("--file-selection", "--directory", self._start(start))
        else:
            rc, out = self._k("--getexistingdirectory", start)
        out = out.strip()
        return out if rc == 0 and out else None

    def pick_file(self, title, exts):
        start = os.path.expanduser("~")
        pats = " ".join(f"*.{e} *.{e.upper()}" for e in exts)
        if self.tool == "zenity":
            # one filter: with two, zenity 4.0.1 chooses neither and shows "(None)"
            rc, out = self._z("--file-selection", self._start(start), f"--file-filter={', '.join('.' + e for e in exts)} | {pats}")
        else:
            rc, out = self._k("--getopenfilename", start, f"{pats}|{title}")
        out = out.strip()
        return out if rc == 0 and out else None

    def _zenity_window(self, pulsate):
        argv = [self.tool, f"--title={self.title}", "--progress", "--auto-close", "--no-cancel", "--width=480",
                "--text=Installing..."] + (["--pulsate"] if pulsate else [])
        try:
            return self.popen(argv, stdin=subprocess.PIPE, text=True, env=dialog_env())
        except OSError:
            return None

    @staticmethod
    def _feed(p, text):
        try:
            p.stdin.write(text)
            p.stdin.flush()
            return True
        except (OSError, ValueError, AttributeError):
            return False

    @staticmethod
    def _end(p, last=""):
        try:
            if last:
                p.stdin.write(last)
            p.stdin.close()
        except (OSError, ValueError, AttributeError):
            pass

    def _zenity_progress(self):
        """zenity's bar: a moving (pulsating) bar while the copy is made ready at 0 % (it can take minutes and shows
        no percentage), then the real bar from the first percentage on. Its texts are escaped (zenity reads them as
        markup: an & emptied the label)."""
        state = {"pulse": None, "bar": None}

        def show(pct, text):
            label = f"# {zenity_label(text)}\n"
            if pct <= 0 and state["bar"] is None:
                if state["pulse"] is None:
                    state["pulse"] = self._zenity_window(True)
                if state["pulse"] is not None:
                    self._feed(state["pulse"], label)
                return
            if state["pulse"] is not None:
                self._end(state["pulse"])
                try:
                    state["pulse"].terminate()
                except (OSError, AttributeError):
                    pass
                state["pulse"] = None
            if state["bar"] is None:
                state["bar"] = self._zenity_window(False)
            if state["bar"] is not None:
                self._feed(state["bar"], f"{int(pct)}\n{label}")

        def close():
            for k in ("pulse", "bar"):
                if state[k] is not None:
                    self._end(state[k], "100\n")
                    state[k] = None
        # the window is opened at once, so that something shows from the first second
        state["pulse"] = self._zenity_window(True)
        if state["pulse"] is None:
            return None
        return show, close

    def _plain_box(self):
        """kdialog without qdbus (which feeds its bar): a box that says the install is running and about how long it
        takes, closed when it ends; None when it cannot be opened."""
        try:
            lo, hi = estimate(machine()[2])
        except Exception:   # noqa: BLE001
            lo, hi = ESTIMATES[-1][1:]
        text = (f"Installing Project Vekta. This takes about {lo} to {hi} minutes. You can use the PC meanwhile. "
                "This window closes by itself when the install ends.")
        try:
            p = self.popen([self.tool, "--title", self.title, "--msgbox", text], env=dialog_env())
        except OSError:
            return None

        def close():
            try:
                p.terminate()
            except (OSError, AttributeError):
                pass
        return (lambda pct, text: None), close

    def progress(self):
        """A progress window: (show(pct, text), close()) or None when it cannot be opened."""
        if self.tool == "zenity":
            return self._zenity_progress()
        qdbus = next((q for q in ("qdbus", "qdbus6", "qdbus-qt5") if self.which(q)), None)
        if not qdbus:
            if self.which("zenity"):
                return LinuxUi("zenity", self.run, self.popen, self.which).progress()
            return self._plain_box()
        rc, out = self._k("--progressbar", "Installing...", "100")
        ref = out.split()
        if rc != 0 or len(ref) != 2:
            return None

        def show(pct, text):
            run_quiet([qdbus, *ref, "Set", "", "value", str(int(pct))], self.run, env=dialog_env())
            run_quiet([qdbus, *ref, "setLabelText", text], self.run, env=dialog_env())

        def close():
            run_quiet([qdbus, *ref, "close"], self.run, env=dialog_env())
        return show, close


# One window of the system's own for the Windows launcher's first start: PowerShell and .NET Windows Forms (in every
# Windows 10 and 11), started hidden by pythonw. The texts come in KZ_Q_* variables (no quoting), the answer goes to
# the file KZ_Q_OUT (UTF-8) as key=value lines: path=..., or action=help|advanced|cancel|ok.
WIN_FORM = r"""
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
[System.Windows.Forms.Application]::EnableVisualStyles()
$utf8 = New-Object System.Text.UTF8Encoding $false
function Answer($k, $v) { [System.IO.File]::WriteAllText($env:KZ_Q_OUT, "$k=$v`n", $utf8) }
$mode = $env:KZ_Q_MODE
if ($mode -eq 'folder') {
  $d = New-Object System.Windows.Forms.FolderBrowserDialog
  $d.Description = $env:KZ_Q_TITLE
  $d.ShowNewFolderButton = $false
  if ($d.ShowDialog() -eq 'OK') { Answer 'path' $d.SelectedPath } else { Answer 'action' 'cancel' }
  exit 0
}
if ($mode -eq 'file') {
  $d = New-Object System.Windows.Forms.OpenFileDialog
  $d.Title = $env:KZ_Q_TITLE
  $d.Filter = $env:KZ_Q_FILTER
  if ($d.ShowDialog() -eq 'OK') { Answer 'path' $d.FileName } else { Answer 'action' 'cancel' }
  exit 0
}
$f = New-Object System.Windows.Forms.Form
$f.Text = 'Project Vekta'
$f.StartPosition = 'CenterScreen'
$f.FormBorderStyle = 'FixedDialog'
$f.MaximizeBox = $false
$f.MinimizeBox = $false
$f.AutoSize = $true
$f.AutoSizeMode = 'GrowAndShrink'
$f.Font = New-Object System.Drawing.Font('Segoe UI', 10)
$f.TopMost = $true
$f.Add_Shown({ $f.Activate() })
$col = New-Object System.Windows.Forms.FlowLayoutPanel
$col.FlowDirection = 'TopDown'
$col.AutoSize = $true
$col.Padding = New-Object System.Windows.Forms.Padding 14
$f.Controls.Add($col)
function Text($t, $big) {
  $l = New-Object System.Windows.Forms.Label
  $l.Text = $t
  $l.AutoSize = $true
  $l.MaximumSize = New-Object System.Drawing.Size 600, 0
  if ($big) { $l.Font = New-Object System.Drawing.Font('Segoe UI', 13, [System.Drawing.FontStyle]::Bold) }
  $col.Controls.Add($l)
}
function Row() {
  $r = New-Object System.Windows.Forms.FlowLayoutPanel
  $r.AutoSize = $true
  $r.WrapContents = $false
  $col.Controls.Add($r)
  return $r
}
function Button($row, $t, $act) {
  $b = New-Object System.Windows.Forms.Button
  $b.Text = $t
  $b.AutoSize = $true
  $b.Tag = $act
  $b.Add_Click({ param($s, $e) $script:act = $s.Tag; $f.Close() })
  $row.Controls.Add($b)
  return $b
}
$script:act = 'cancel'
Text $env:KZ_Q_HEAD $true
Text $env:KZ_Q_TEXT $false
if ($mode -eq 'choose') {
  $i = 0
  foreach ($t in ($env:KZ_Q_ITEMS -split "`n")) { if ($t) { [void](Button $col $t "pick$i"); $i++ } }
  $back = Row
  $f.CancelButton = (Button $back $env:KZ_Q_CANCEL 'cancel')
  [void]$f.ShowDialog()
  Answer 'action' $script:act
  exit 0
}
if ($mode -eq 'question') {
  $r = Row
  $box = New-Object System.Windows.Forms.ComboBox
  $box.Width = 430
  foreach ($i in ($env:KZ_Q_ITEMS -split "`n")) { if ($i) { [void]$box.Items.Add($i) } }
  $box.Text = $env:KZ_Q_DEFAULT
  $r.Controls.Add($box)
  $fb = New-Object System.Windows.Forms.Button
  $fb.Text = 'Folder...'
  $fb.AutoSize = $true
  $fb.Add_Click({
    $d = New-Object System.Windows.Forms.FolderBrowserDialog
    $d.Description = $env:KZ_Q_HEAD
    $d.ShowNewFolderButton = $false
    if ($d.ShowDialog() -eq 'OK') { $box.Text = $d.SelectedPath }
  })
  $r.Controls.Add($fb)
  $pb = New-Object System.Windows.Forms.Button
  $pb.Text = 'File...'
  $pb.AutoSize = $true
  $pb.Add_Click({
    $d = New-Object System.Windows.Forms.OpenFileDialog
    $d.Title = $env:KZ_Q_HEAD
    $d.Filter = $env:KZ_Q_FILTER
    if ($d.ShowDialog() -eq 'OK') { $box.Text = $d.FileName }
  })
  $r.Controls.Add($pb)
  $links = Row
  foreach ($pair in @(@($env:KZ_Q_HELP, 'help'), @($env:KZ_Q_ADVANCED, 'advanced'))) {
    $l = New-Object System.Windows.Forms.LinkLabel
    $l.Text = $pair[0]
    $l.Tag = $pair[1]
    $l.AutoSize = $true
    $l.Add_LinkClicked({ param($s, $e) $script:act = $s.Tag; $f.Close() })
    $links.Controls.Add($l)
  }
  $ok = 'next'
} else {
  $ok = 'ok'
}
$buttons = Row
$go = Button $buttons $env:KZ_Q_OK $ok
$f.AcceptButton = $go
if ($env:KZ_Q_CANCEL) { $f.CancelButton = (Button $buttons $env:KZ_Q_CANCEL 'cancel') }
[void]$f.ShowDialog()
if ($script:act -eq 'next') { Answer 'path' $box.Text } else { Answer 'action' $script:act }
"""


def powershell_argv(path):
    """PowerShell running the window's script from a file (-File; an -EncodedCommand is what antivirus programs flag
    in malware). -ExecutionPolicy Bypass for this one process only: Windows' default policy runs no script file."""
    return ["powershell.exe", "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-STA", "-File", path]


def write_form(work):
    """WIN_FORM in work/logs/oneq-form.ps1 (UTF-8 with a byte order mark, so that Windows PowerShell 5.1 reads it as
    UTF-8), rewritten only when it differs; its path."""
    path = os.path.join(work, "logs", "oneq-form.ps1")
    data = WIN_FORM.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8-sig")
    try:
        with open(path, "rb") as f:
            if f.read() == data:
                return path
    except OSError:
        pass
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path + ".tmp", "wb") as f:
        f.write(data)
    os.replace(path + ".tmp", path)
    return path


class WinUi:
    """The Windows launcher's first start: WIN_FORM's windows for the question, the confirmation and the pickers;
    message boxes for the rest. failed is True once PowerShell could not show a window (the caller then falls back to
    the console)."""
    def __init__(self, work, run=subprocess.run, box=None):
        self.work, self.run, self.failed = work, run, False
        self.box = box or self._box

    @staticmethod
    def _box(text, flags):
        import ctypes
        # MB_SETFOREGROUND | MB_TOPMOST: started by pythonw from a launcher, a box would open behind its window
        return ctypes.windll.user32.MessageBoxW(None, text, "Project Vekta", flags | 0x10000 | 0x40000)

    def form(self, mode, **env):
        out = os.path.join(self.work, "logs", "oneq-answer.txt")
        os.makedirs(os.path.dirname(out), exist_ok=True)
        if os.path.exists(out):
            os.remove(out)
        e = dict(os.environ, KZ_Q_MODE=mode, KZ_Q_OUT=out, **{"KZ_Q_" + k.upper(): v for k, v in env.items()})
        try:
            script = write_form(self.work)
        except OSError:
            self.failed = True
            return None, None
        rc, _ = run_quiet(powershell_argv(script), self.run, env=e,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            with open(out, encoding="utf-8-sig") as f:
                k, _, v = f.read().strip().partition("=")
        except OSError:
            self.failed = True
            return None, None
        return k, v

    def question(self, found, default):
        k, v = self.form("question", head=QUESTION, text=found_note(found) + QUESTION_HINT, default=default,
                         items="\n".join(f["path"] for f in found), help=HELP, advanced=ADVANCED + "...",
                         filter="Game files (*.pkg, *.iso)|*.pkg;*.iso|All files|*.*", ok="Next", cancel="Quit")
        if k == "path":
            return v.strip() or self.question(found, default)
        return {"help": HELP, "advanced": ADVANCED}.get(v)

    def info(self, text, error=False):
        self.box(text, 0x10 if error else 0x40)

    def yes_no(self, text):
        return self.box(text, 0x124) == 6   # MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 (No), IDYES

    def confirm(self, text):
        k, v = self.form("confirm", head="Ready to install", text=text, ok="Install", cancel="Back")
        return k == "action" and v == "ok"

    def choose(self, title, options):
        # one button for each choice, named by it, and Back
        k, v = self.form("choose", head=title, text="", items="\n".join(options), cancel="Back")
        if k == "action" and v.startswith("pick") and v[4:].isdigit() and int(v[4:]) < len(options):
            return int(v[4:])
        return None

    def pick_folder(self, title):
        k, v = self.form("folder", title=title)
        return v if k == "path" and v else None

    def pick_file(self, title, exts):
        pats = ";".join(f"*.{e}" for e in exts)
        k, v = self.form("file", title=title, filter=f"{title} ({pats})|{pats}|All files|*.*")
        return v if k == "path" and v else None


def nvidia_present(windows=WINDOWS, environ=None):
    """Whether to ask the DLSS question: on Windows only when an NVIDIA driver is installed (its nvapi64.dll in
    System32; DLSS runs on NVIDIA RTX cards only). On Linux always (no such simple sign; unchanged)."""
    if not windows:
        return True
    environ = os.environ if environ is None else environ
    return os.path.isfile(os.path.join(environ.get("SystemRoot", r"C:\Windows"), "System32", "nvapi64.dll"))


def linux_tool(environ=None, which=shutil.which):
    """zenity or kdialog (KDE's first on KDE, the Steam Deck's desktop), when there is a display; else None."""
    environ = os.environ if environ is None else environ
    if not (environ.get("DISPLAY") or environ.get("WAYLAND_DISPLAY")):
        return None
    order = ("kdialog", "zenity") if "KDE" in environ.get("XDG_CURRENT_DESKTOP", "").upper() else ("zenity", "kdialog")
    return next((which(t) and t for t in order if which(t)), None)


def pick_ui(work, tty, environ=None, which=shutil.which, windows=WINDOWS):
    """The UI for a door: "console" when there is a terminal, WinUi on Windows, LinuxUi (zenity, kdialog), else None
    (no way to show a window: the caller opens a terminal, or says why in a notification)."""
    if tty:
        return "console"
    if windows:
        return WinUi(work)
    t = linux_tool(environ, which)
    return LinuxUi(t) if t else None


TERMINALS = (("x-terminal-emulator", "-e"), ("konsole", "-e"), ("gnome-terminal", "--"), ("xfce4-terminal", "-x"),
             ("kgx", "--"), ("xterm", "-e"))


# The shell around the questions in a new terminal (terminal_argv's done=): it writes its process id to DONE.started
# when it starts and the exit code to DONE when it ends, so that the launcher waits for the questions even when the
# terminal program returns at once (gnome-terminal hands the window to its server); after a failure it keeps the
# window open until Enter, so the last lines can be read.
TERMINAL_WRAP = ('d=$0; echo $$ > "$d.started"; "$@"; rc=$?; if [ "$rc" != 0 ]; then printf "\\n%s" '
                 '"Press Enter to close this window. "; read -r _; fi; echo "$rc" > "$d.tmp"; mv -f "$d.tmp" "$d"; exit "$rc"')


def terminal_argv(argv, environ=None, which=shutil.which, done=None):
    """argv in a new terminal window (Linux, a display and one of TERMINALS), else None. done: a file for
    TERMINAL_WRAP's markers (wait for it with launch.run_in_terminal)."""
    environ = os.environ if environ is None else environ
    if not (environ.get("DISPLAY") or environ.get("WAYLAND_DISPLAY")):
        return None
    if done:
        argv = ["sh", "-c", TERMINAL_WRAP, done, *argv]
    for t, flag_ in TERMINALS:
        if which(t):
            return [t, flag_, *argv]
    return None


def linux_message(text, error=True, environ=None, which=shutil.which, run=subprocess.run):
    """A message the player sees with no terminal on Linux: zenity, kdialog, else notify-send. True when shown."""
    t = linux_tool(environ, which)
    if t:
        LinuxUi(t, run=run).info(text, error=error)
        return True
    env = os.environ if environ is None else environ
    if (env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")) and which("notify-send"):
        rc, _ = run_quiet(["notify-send", "-a", "Project Vekta", "Project Vekta", text], run, env=dialog_env())
        return rc == 0
    return False


def linux_ask(text, environ=None, which=shutil.which, run=subprocess.run):
    """Yes or no with no terminal on Linux (zenity or kdialog); None when neither can be shown."""
    t = linux_tool(environ, which)
    return tool_yes_no(t, text, run) if t else None


def tool_yes_no(tool, text, run=subprocess.run):
    if tool == "zenity":
        rc, _ = run_quiet([tool, "--title=Project Vekta", "--question", f"--text={zenity_text(text)}", "--width=520"],
                          run, env=dialog_env())
    else:
        rc, _ = run_quiet([tool, "--title", "Project Vekta", "--yesno", text], run, env=dialog_env())
    return rc == 0


# --------------------------------------------------------------------------------------------- the command line
def lines_of(pairs):
    return ["oneq=1"] + [f"{k}={' '.join(str(v).split())}" for k, v in pairs]


def cmd_find(a):
    found = find_copies(a.hint)
    return lines_of([("copy", f"{f['path']}|{edition_text(f)}") for f in found] + [("result", "ok")])


def cmd_check(a):
    root = os.path.abspath(a.root)
    work = os.environ.get("KZ_WORK") or os.path.join(root, "work")
    if a.decrypted:
        ident = {"kind": "decrypted", "result": "ok", "path": os.path.abspath(a.path), "need_bytes": 0,
                 "need_rpcs3": 0}
    else:
        ident = identify(os.path.abspath(a.path), a.rap, work)
    pairs = [(k, v) for k, v in ident.items() if k not in ("result",) and not isinstance(v, (list, dict))]
    if needs_rap(ident):
        # before the problem: a Store package without its .rap asks for the .rap (need_rap=1, code=no_rap), it is no
        # dead end
        return lines_of(pairs + [("result", "ok" if ident.get("result") == "ok" else "problem")])
    if ident.get("result") != "ok":
        return lines_of(pairs + [("result", "problem")])
    lines, problems = summarise(root, work, ident)
    return lines_of(pairs + [("line", ln) for ln in lines] + [("block", int(bool(problems))), ("result", "ok")])


def write_out(lines, out):
    if not out:
        sys.stdout.write("\n".join(lines) + "\n")
        return
    tmp = out + ".tmp"
    with open(tmp, "w", encoding="utf-8-sig", newline="\r\n" if WINDOWS else "\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, out)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f = sub.add_parser("find", help="the copies found where the port looks (copy=PATH|EDITION lines)")
    f.add_argument("--hint", help="look in this RPCS3 folder too")
    f.add_argument("--out")
    c = sub.add_parser("check", help="what PATH is and the confirmation's lines (line=...)")
    c.add_argument("path")
    c.add_argument("--rap", help="the .rap licence file of a PlayStation Store package")
    c.add_argument("--decrypted", action="store_true", help="PATH is the game folder of decrypted files")
    c.add_argument("--root", default=os.path.dirname(os.path.dirname(HERE)), help="the port's folder")
    c.add_argument("--out")
    a = ap.parse_args(argv)
    for s in (sys.stdout, sys.stderr):
        if hasattr(s, "reconfigure"):
            s.reconfigure(errors="replace")
    write_out(cmd_find(a) if a.cmd == "find" else cmd_check(a), a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

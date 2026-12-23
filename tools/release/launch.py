#!/usr/bin/env python3
"""Start the game from a built tree: the release folder's play.cmd (and the launcher) run this on Windows; on Linux
tools/play.sh does the same and stays the documented way.

    tools/release/launch.py [--root DIR] [--dry-run] [--fullscreen]

The paths are tools/kzbuild.py's (tools/env.sh's): the build (KZ_BIN, default work/build-win/KZ1HD.exe on Windows,
work/build/KZ1HD elsewhere) and the run folder (KZ_VFS, default work/vfs). The game runs from the run folder with tools/play.sh's settings (each one a default:
the environment wins) and its log goes to work/play.log. When the window closes the game is stopped, as play.sh
does. Without a build or a run folder it says which step is missing (run.cmd, or tools/install.sh).
Where the saves and settings go (kz1hd_pc.ini, kz1hd_keys.ini, gamedata/): the game runs from that folder. In a
copy the setup program installed (vekta-install.ini next to run.cmd) it is %APPDATA%/Project Vekta, unless the install
is portable ([install] portable=1): then it is the run folder, as in a Git clone or the Windows zip. Saves an earlier
version left in the run folder are moved there once (migrate), never over a file already there.
--dry-run prints the command, the folders and the settings and starts nothing.
Before the game starts, tools/release/version_check.py's daily check runs when the player turned it on (off by
default; one anonymous request to GitHub at most once a day) and a newer release is named in a message.
--move-data appdata|portable (a setup install only): moves the saves and settings to %APPDATA%/Project Vekta or back
into the run folder, and records the choice in vekta-install.ini, so a choice made in the setup can be changed later.
Nothing is overwritten: when the other folder already holds one of those files, nothing moves and it says which.
After Project Helghast's launch.py switch_data (undecuple, MIT); written here.

The Start menu's other entries (installer/vekta.iss [Icons]) run the launcher with one of these and start no game:
--repair ("Verify and rebuild"): the install's own files against manifest.json first (a missing or changed one means
"run the setup again over this folder"; nothing is rebuilt from a damaged install; a file CMake renamed to
<name>.included in the source tree counts as there), then, after a yes, firstrun.py --bar in a console of its own: the
check of your game files runs again, and every later step whose inputs changed (ninja rebuilds what changed). It ends
with a message that says how it went. --open-data ("Open saves folder"): the folder of the saves and settings in
Explorer. --support-package [--out DIR] ("Make a support package"): tools/release/support.py's zip, on the Desktop. --build-if-needed (the launcher, Project
Vekta.exe, passes it): before the first build with nothing given or saved, the one question, "Where is your game?"
(tools/release/oneq.py: a small window of the system's own on Windows, zenity or kdialog on Linux with no terminal,
the console's question in a terminal), then firstrun.py --copy with one bar, then the game starts if it built. With a build there that this install's files did not make (stale_build: its build-stamp.json names another
version, patch set or DLSS choice, as after an install over an earlier release without the build in the setup),
firstrun.py --bar rebuilds it first in a console of its own (run.cmd when no paths were saved yet), so the game of
an earlier version never starts from the new install. A game that ends within EARLY_EXIT seconds without its window
being closed or the player quitting it did not start: a message then says so, with the end of its log. One of the
exe's own exit codes (EXE_LINES, port/kz1hd/kz_exit.h: a CPU below the level the build is made for, an EBOOT.elf
other than the one the build was lifted from) gets its own message instead; the EBOOT's comes with an offer to rebuild
(as a stale build's), and the game starts once that build is done.

Each session is recorded (tools/release/sessions.py): before it, the last work/play.log moves to
work/logs/play-<start>.log (the five newest kept, and the three newest that ended in a crash, a hang or a lost GPU);
after it, play.log is rewritten with the home folder as ~ and runs of one repeated line folded, and ends with
`[launcher] session ended: exit <code> (<meaning>) after <N> s, <kind>`; work/logs/sessions.jsonl gets the session's
line. The game is told KZ_CRASH_DIR (work/crash, where it writes its crash and hang reports) and KZ_STARTED_BY
(started_by(): setup, recomplauncher, quiver, source or zip). A session that ends abnormally (a crash, a hang, a lost
GPU, killed, or an error code: not a quit or a clean exit) gets a message with what the code means and the crash
signature, and the offer of a support package; after it is made, the offer to open GitHub's bug form in the browser,
filled in (issue_url(); only on a yes: nothing is sent, the player attaches the zip). On Linux the question is asked
in a terminal, or with zenity or kdialog when there is none; every message goes to stderr and, on Linux with no
terminal, to a window too (oneq.linux_message: before 0.9.0 a player with no terminal saw nothing). A session that started and never ended (the PC lost power, the
launcher was stopped) is named once at the next start, with the same offer.

After Project Pyrrhus's and Project Helghast's tools/release/launch.py (undecuple, MIT), which decide the same
things for their launchers. Exit: the game's own code, 1 = not built yet, 2 = usage. Standard library only.
"""
import argparse
import configparser
import datetime
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import kzbuild  # noqa: E402
import sessions  # noqa: E402
import support  # noqa: E402

# tools/play.sh's settings (docs there): the environment wins over each.
SETTINGS = [
    ("GCM_PARK_SKIP", "1"), ("PS3RECOMP_VK_GUEST_PROGRAMS", "1"), ("PS3_VERBOSE", "0"), ("KZ_STATS", "1"),
    ("PS3_GCM_MAX_QUEUED_FLIPS", "1"),
]
FIXED = [("PS3RECOMP_VK_WINDOW", "1"), ("PS3_TITLE", "Killzone HD")]
# The game's own "[kz] quitting (<why>)" line (main.cpp kz_quit: the window closed, Quit Game, a signal) means the
# player ended it on purpose, however soon: Quit Game from the main menu within seconds is not a failed start.
CLOSED = (b"window closed", b"window disabled", b"[kz] quitting (")
INSTALL_INI = "vekta-install.ini"   # the setup program writes it in the install folder ([INI] in installer/vekta.iss)
SAVE_FOLDER = "Project Vekta"       # under %APPDATA% when the install is not portable
PLAYER_FILES = ("kz1hd_pc.ini", "kz1hd_keys.ini", "gamedata")   # what the game writes in the folder it runs from
# The exit codes, the one table (port/kz1hd/kz_exit.h: KZ1HD's own and this launcher's, each with the line the player
# is told). Read from there, so the exe, this file, the docs and recomplauncher.json never disagree.
KZ_EXIT_H = os.path.join(os.path.dirname(os.path.dirname(HERE)), "port", "kz1hd", "kz_exit.h")


def exit_codes(path=KZ_EXIT_H):
    """{name: (code, fix text)} from kz_exit.h's '#define KZ_EXIT_<NAME> <code> /* <text> */' lines."""
    with open(path, encoding="utf-8") as f:
        return {m.group(1): (int(m.group(2)), m.group(3)) for m in
                re.finditer(r"^#define KZ_EXIT_(\w+)\s+(\d+)\s*/\*\s*(.*?)\s*\*/", f.read(), re.M)}


EXIT = exit_codes()
EXIT_TEXT = {code: text for code, text in EXIT.values()}
EXIT_CPU, EXIT_EBOOT = EXIT["CPU"][0], EXIT["EBOOT"][0]
NOT_PREPARED, WRONG_EDITION, FILE_MISSING, NO_RPCS3, BUILD_FAILED, NO_VULKAN, STOPPED = (
    EXIT[n][0] for n in ("NOT_PREPARED", "WRONG_EDITION", "FILE_MISSING", "NO_RPCS3", "BUILD_FAILED", "NO_VULKAN",
                         "STOPPED"))
# KZ1HD writes its own line for these into the log: (the start of that line, the part of it not shown)
EXE_LINES = {EXIT_CPU: ("[kz] CPU check: ", "[kz] CPU check: "),
             EXIT_EBOOT: ("[kz] EBOOT check: This build", "[kz] EBOOT check: "),
             NO_VULKAN: ("[kz] Vulkan check: ", "[kz] Vulkan check: ")}
EARLY_EXIT = 20                     # seconds: a game that ends sooner, its window not closed, did not start
GPU_LOST = sessions.gpu_lost_code(EXIT)   # 78, KZ_EXIT_GPU_LOST (kz_exit.h, once the Vulkan diagnostics add it)
ISSUE_FORM = "https://github.com/gustavomorinaga/project-vekta/issues/new"


def install_settings(root):
    """vekta-install.ini's settings, or None in a folder the setup program did not install. A file that cannot be
    read counts as portable: the saves stay where they are."""
    path = os.path.join(root, INSTALL_INI)
    if not os.path.isfile(path):
        return None
    c = configparser.ConfigParser(interpolation=None)
    try:
        c.read(path, encoding="utf-8-sig")
    except (configparser.Error, OSError, UnicodeError):
        return {"portable": True}
    return {"portable": c.get("install", "portable", fallback="1").strip() != "0"}


def data_dir(root, run_folder, environ):
    """The folder the game runs from, which holds the saves and settings (see the docstring)."""
    ini = install_settings(root)
    appdata = environ.get("APPDATA", "")
    if ini is None or ini["portable"] or not appdata:
        return run_folder
    return os.path.join(appdata, SAVE_FOLDER)


def migrate(run_folder, data):
    """Moves the saves and settings an earlier version left in the run folder to data; returns what moved."""
    moved = []
    if os.path.normcase(os.path.abspath(run_folder)) == os.path.normcase(os.path.abspath(data)):
        return moved
    for name in PLAYER_FILES:
        src, dst = os.path.join(run_folder, name), os.path.join(data, name)
        if os.path.lexists(src) and not os.path.lexists(dst):
            os.makedirs(data, exist_ok=True)
            shutil.move(src, dst)
            moved.append(name)
    return moved


def move_data(root, to, environ=None):
    """--move-data: (ok, message). to is "appdata" or "portable"; see the docstring."""
    environ = os.environ if environ is None else environ
    ini = install_settings(root)
    if ini is None:
        return False, "only an install made by the setup program keeps its saves apart; here they are in the run folder"
    run_folder = kzbuild.resolve(environ, root=root)["KZ_VFS"]
    old = data_dir(root, run_folder, environ)
    appdata = environ.get("APPDATA", "")
    if to == "appdata" and not appdata:
        return False, "there is no %APPDATA% folder here"
    new = os.path.join(appdata, SAVE_FOLDER) if to == "appdata" else run_folder
    if os.path.normcase(os.path.abspath(old)) != os.path.normcase(os.path.abspath(new)):
        clash = [n for n in PLAYER_FILES if os.path.lexists(os.path.join(old, n)) and
                 os.path.lexists(os.path.join(new, n))]
        if clash:
            return False, (f"{new} already has {', '.join(clash)}: nothing was moved. Move or remove them there "
                           "first, so no save is overwritten")
        os.makedirs(new, exist_ok=True)
        for n in PLAYER_FILES:
            if os.path.lexists(os.path.join(old, n)):
                shutil.move(os.path.join(old, n), os.path.join(new, n))
    c = configparser.ConfigParser(interpolation=None)
    path = os.path.join(root, INSTALL_INI)
    try:
        c.read(path, encoding="utf-8-sig")
    except (configparser.Error, OSError, UnicodeError):
        pass
    if not c.has_section("install"):
        c.add_section("install")
    c.set("install", "portable", "1" if to == "portable" else "0")
    with open(path, "w", encoding="utf-8") as f:
        c.write(f)
    return True, f"the saves and settings are now in {new}"


def started_by(root, environ):
    """How this copy was installed and started, for the game's log ([kz-sys] started-by): recomplauncher or quiver
    when their variables are set (RecompLauncher sets RECOMPLAUNCHER=1 and RECOMPLAUNCHER_* for every game it starts,
    its docs/DEVELOPERS.md; for Quiver any QUIVER* variable, not yet confirmed), setup when the setup program installed
    it (vekta-install.ini), source in a Git clone, else zip (the Windows zip or the Linux folder)."""
    names = [k.upper() for k in environ]
    if any(k.startswith("RECOMPLAUNCHER") for k in names):
        return "recomplauncher"
    if any(k.startswith("QUIVER") for k in names):
        return "quiver"
    if os.path.isfile(os.path.join(root, INSTALL_INI)):
        return "setup"
    if os.path.exists(os.path.join(root, ".git")):
        return "source"
    return "zip"


def open_error(path):
    """Why a path that exists is no file os.path.isfile accepts: it hides the system's error (WinError 448 is a link
    that Windows' RedirectionGuard refuses to follow)."""
    try:
        os.stat(path)
    except OSError as err:
        code = getattr(err, "winerror", None)
        return f"{err.strerror} ({f'WinError {code}' if code else f'errno {err.errno}'})"
    return "it is not a file"


def plan(root, environ=None, fullscreen=False, data_step=False):
    """(argv, cwd, env, log path); ValueError names the missing step. cwd is data_dir's folder. data_step: the call
    from kzbuild.py data, which starts the game while work/vfs has only the .edat."""
    e = kzbuild.resolve(environ, root=root)
    e.pop("KZ_KLIC_PIPE", None)   # only the install's data step starts the game in its prepare mode (kzbuild.py data)
    w = e["KZ_WORK"]
    exe = e.get("KZ_BIN") or (os.path.join(w, "build-win", "KZ1HD.exe") if kzbuild.WINDOWS
                              else os.path.join(w, "build", "KZ1HD"))
    first = "run.cmd" if kzbuild.WINDOWS else "tools/install.sh"
    eboot = os.path.join(e["KZ_VFS"], "PS3_GAME", "USRDIR", "EBOOT.elf")
    if not os.path.isfile(eboot):
        if os.path.lexists(eboot):
            raise ValueError(f"{eboot} is there but cannot be opened: {open_error(eboot)}")
        raise ValueError(f"no game folder at {e['KZ_VFS']} yet: run {first} first")
    if not os.path.isfile(exe):
        raise ValueError(f"no build at {exe} yet: run {first} first")
    usr = os.path.dirname(eboot)
    if not data_step and os.path.isfile(os.path.join(usr, "data_ps3.psarc.edat")) and \
            not os.path.isfile(os.path.join(usr, "data_ps3.psarc")):
        raise ValueError(f"the game's data archive is not made yet: run {first} again (or tools/kzbuild.py data)")
    for k, v in SETTINGS:
        e.setdefault(k, v)
    for k, v in FIXED:
        e[k] = v
    if fullscreen or e.get("KZ_FULLSCREEN") == "1":
        e["PS3RECOMP_VK_DISPLAY"] = "borderless"
    log = os.path.join(w, "play.log")
    e.setdefault("KZ_CRASH_DIR", os.path.join(w, "crash"))   # the game's crash and hang reports
    e.setdefault("KZ_STARTED_BY", started_by(root, e))
    if kzbuild.WINDOWS:
        e.setdefault("KZ_LOG", log)   # the exe is a GUI program: it writes its own log there
    cwd = data_dir(root, e["KZ_VFS"], e)
    if cwd != e["KZ_VFS"]:
        # The game runs from the saves folder, so the folder it reads the game from is named: main.cpp takes it from
        # the EBOOT's path, but the raw file syscalls (sys_fs.c) and cellFs.c fall back to the working folder.
        e.setdefault("PS3_VFS_ROOT", e["KZ_VFS"].replace("\\", "/"))
    return [exe, eboot], cwd, e, log


def window_closed(log):
    try:
        with open(log, "rb") as f:
            data = f.read()
    except OSError:
        return False
    return any(c in data for c in CLOSED)


def closed_since(log, seen):
    """window_closed for a log that is being written, reading only what it gained since the last call: the whole
    file every second was a read as long as the session's log, for as long as the game ran. seen: [bytes read so
    far, the last few of them] (a mark may lie across two reads), [0, b""] at first. A log shorter than what was
    read was emptied (the exe does that when it starts): it is read from its start again."""
    try:
        with open(log, "rb") as f:
            if os.fstat(f.fileno()).st_size < seen[0]:
                seen[:] = [0, b""]
            f.seek(seen[0])
            new = f.read()
    except OSError:
        return False
    data = seen[1] + new
    seen[:] = [seen[0] + len(new), data[-(max(map(len, CLOSED)) - 1):]]
    return any(c in data for c in CLOSED)


def run(argv, cwd, env, log, poll=1.0):
    """Runs the game; its output goes to log (on Windows the exe writes KZ_LOG itself)."""
    own = env.get("KZ_LOG") == log
    if own:
        # The exe empties its log only once it runs: until then the file holds the last session, whose "window
        # closed" would stop this one at once (an install over an earlier version keeps that log). Empty it first.
        open(log, "wb").close()
    with open(os.devnull if own else log, "wb") as out:
        p = subprocess.Popen(argv, cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT)
        # The window closing leaves the process running headless: stop it then.
        seen = [0, b""]
        while p.poll() is None:
            if closed_since(log, seen):
                p.kill()
                break
            time.sleep(poll)
        return p.wait()


def in_terminal():
    """A terminal the player reads: stdin and stderr are one (Linux started from a shell, not from Steam, a file
    manager or a menu entry)."""
    return all(s is not None and s.isatty() for s in (sys.stdin, sys.stderr))


def notify(text, error=True):
    """A message the player sees: stderr, or a message box under pythonw (the launcher's Python has no console). On
    Linux with no terminal (the Steam Deck, a file manager, a menu entry) a window too (zenity or kdialog, else a
    notification: oneq.linux_message), as stderr is read by no one there."""
    if sys.stderr is not None:
        print(f"launch: {text}", file=sys.stderr)
        if not kzbuild.WINDOWS and not in_terminal():
            import oneq
            oneq.linux_message(text, error=error)
    elif kzbuild.WINDOWS:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, text, "Project Vekta", 0x10 if error else 0x40)


def ask(text):
    """Yes or no: a message box under pythonw, else a question on the console; on Linux with no terminal zenity or
    kdialog (neither there: no)."""
    if not kzbuild.WINDOWS and sys.stdin is not None and not in_terminal():
        import oneq
        if sys.stderr is not None:   # as notify: Steam's or the session's log keeps what the window said
            print(f"launch: {text}", file=sys.stderr)
        return bool(oneq.linux_ask(text))
    if sys.stdin is None or sys.stdout is None:
        if not kzbuild.WINDOWS:
            return False
        import ctypes
        return ctypes.windll.user32.MessageBoxW(None, text, "Project Vekta", 0x24) == 6   # MB_YESNO|MB_ICONQUESTION
    try:
        return input(f"{text} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:
        return False


def verify_install(root):
    """(files checked, [problems]): the install's own files against manifest.json's sizes and SHA-256."""
    try:
        with open(os.path.join(root, "manifest.json"), encoding="utf-8") as f:
            files = json.load(f)["files"]
    except (OSError, ValueError, KeyError):
        return 0, ["manifest.json (missing or unreadable)"]
    bad = []
    for e in files:
        p = os.path.join(root, *e["path"].split("/"))
        if not os.path.isfile(p):
            if not os.path.isfile(p + ".included"):   # zlib's CMake renames its zconf.h in the source tree
                bad.append(f"{e['path']} (missing)")
            continue
        h = hashlib.sha256()
        try:
            with open(p, "rb") as f:
                for chunk in iter(lambda: f.read(1 << 20), b""):
                    h.update(chunk)
        except OSError:
            bad.append(f"{e['path']} (unreadable)")
            continue
        if os.path.getsize(p) != e["size"] or h.hexdigest() != e["sha256"]:
            bad.append(f"{e['path']} (changed)")
    return len(files), bad


def console_python(root):
    """The Python with a console: the bundled python.exe in a release folder, else this one."""
    p = os.path.join(root, "work", "toolchain-cache", "python", "python.exe")
    return p if kzbuild.WINDOWS and os.path.isfile(p) else sys.executable


def status_reasons(path):
    """(the RESULT line, [REASON texts]) from firstrun.py's --status-file."""
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = f.read().splitlines()
    except OSError:
        return "", []
    result = next((ln for ln in lines if ln.startswith("RESULT ")), "")
    return result, [ln[7:] for ln in lines if ln.startswith("REASON ")]


def rebuild(root, run=subprocess.run):
    """firstrun.py --bar in a console of its own: (exit code, the RESULT line, [REASON texts])."""
    status = os.path.join(root, "work", "logs", "repair-status.txt")
    os.makedirs(os.path.dirname(status), exist_ok=True)
    if os.path.exists(status):
        os.remove(status)
    rc = run([console_python(root), os.path.join(HERE, "firstrun.py"), "--root", root, "--bar", "--status-file",
              status], cwd=root, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0)).returncode
    result, reasons = status_reasons(status)
    return rc, result, reasons


def stale_build(root):
    """Why the build in this release folder is not the one its files make, or None (see the docstring). Only a
    folder that ships the patched ps3recomp is checked: a Git clone builds with tools/build.sh, which writes no
    stamp."""
    import firstrun
    w = os.path.join(root, "work")
    patchset = firstrun.read_patchset(w)
    if patchset is None:
        return None
    stamp = firstrun.read_stamp(w)
    if stamp is None:
        return "the build has no stamp"
    for key, want in (("version", firstrun.read_version(root)), ("patchset", patchset)):
        if stamp.get(key) != want:
            return f"the build is {key} {stamp.get(key)}, this install {want}"
    choice = firstrun.read_dlss(w)
    if choice and stamp.get("dlss") != (choice == "accept"):
        return f"DLSS was {'built in' if stamp.get('dlss') else 'left out'}, the choice is now {choice}"
    return None


def window_ui(root):
    """Linux with no terminal (the Steam Deck, a file manager): the zenity or kdialog UI whose progress window shows a
    build, else None (Windows opens a console of its own; a terminal shows the bar)."""
    if kzbuild.WINDOWS or in_terminal():
        return None
    import oneq
    ui = oneq.pick_ui(os.path.join(root, "work"), False)
    return ui if hasattr(ui, "progress") else None


def update_build(root, run=subprocess.run):
    """--build-if-needed with a stale build: rebuild it; True when the game may start."""
    if not os.path.isfile(os.path.join(root, "work", "paths.env")):
        return first_run(root) == 0
    ui = window_ui(root)
    rc, result, reasons = run_build(root, [], ui) if ui else rebuild(root, run)
    if rc == 0 and "ok=1" in result:
        return True
    why = "\n".join(reasons) or (result or f"exit {rc}")
    notify(f"Project Vekta was updated, and the build for the new version did not finish:\n\n{why}\n\n"
           f"The log is in {os.path.join(root, 'work', 'logs')}. Start Project Vekta again after a fix: the build "
           "resumes where it stopped.")
    return False


def log_tail(log, lines=12, chars=1500):
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            text = [ln.rstrip() for ln in f.read().splitlines() if ln.strip()]
    except OSError:
        return ""
    return "\n".join(text[-lines:])[-chars:]


def exit_code_text(rc, log):
    """The message for one of KZ1HD's own exit codes (EXE_LINES): the exe's own line from the log, else kz_exit.h's
    text; None for any other code."""
    if rc not in EXE_LINES:
        return None
    (start, strip), text = EXE_LINES[rc], EXIT_TEXT[rc]
    try:
        with open(log, encoding="utf-8", errors="replace") as f:
            text = next((ln[len(strip):].strip() for ln in f if ln.startswith(start)), text)
    except OSError:
        pass
    return text


def early_exit_text(rc, log):
    tail = log_tail(log)
    return (f"The game stopped right after it started (exit code {rc}).\n\n" +
            (f"The end of its log:\n{tail}\n\n" if tail else "It wrote no log.\n\n") +
            f"The whole log: {log}")


def repair(root, run=subprocess.run):
    """--repair: verify the install, then check the game files again and rebuild what changed (docstring)."""
    checked, bad = verify_install(root)
    if bad:
        more = f"\n... and {len(bad) - 5} more" if len(bad) > 5 else ""
        notify(f"{len(bad)} of the {checked} files of this install are missing or changed:\n" + "\n".join(bad[:5]) +
               more + "\n\nRun the setup program again over this folder; your saves and settings stay.")
        return 1
    if not ask(f"The {checked} files of this install are intact.\n\nCheck your game files again and rebuild what "
               "changed? Steps whose inputs did not change are kept, so this takes from a minute to a full build; a "
               "console window shows the progress."):
        return 0
    rc, result, reasons = rebuild(root, run)
    if rc == 0 and "ok=1" in result:
        notify("Verified: the install's files are intact, your game files pass the check and the port is up to "
               "date.", error=False)
        return 0
    why = "\n".join(reasons) or (result or f"exit {rc}")
    notify(f"The check or the build did not finish:\n\n{why}\n\nThe log is in {os.path.join(root, 'work', 'logs')}.")
    return rc or 1


def saves_folder(root, environ=None):
    e = kzbuild.resolve(environ, root=root)
    return data_dir(root, e["KZ_VFS"], e)


def open_folder(path, select=False):
    """Explorer, with the file selected; on Linux the folder in the desktop's file manager (xdg-open) when there is a
    desktop, and the path printed."""
    if kzbuild.WINDOWS:
        subprocess.Popen(["explorer.exe", f"/select,{path}"] if select else ["explorer.exe", path])
        return
    if sys.stdout is not None:
        print(path)
    if (os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) and shutil.which("xdg-open"):
        try:
            subprocess.Popen(["xdg-open", os.path.dirname(path) if select else path], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL)
        except OSError:
            pass


def open_data(root):
    """--open-data: the saves and settings folder in Explorer (made if it is not there yet)."""
    d = saves_folder(root)
    try:
        os.makedirs(d, exist_ok=True)
    except OSError as err:
        notify(f"cannot open {d}: {err}")
        return 1
    open_folder(d)
    return 0


def desktop(environ=None):
    environ = os.environ if environ is None else environ
    home = environ.get("USERPROFILE") or os.path.expanduser("~")
    d = os.path.join(home, "Desktop")
    return d if os.path.isdir(d) else home


def can_ask():
    """Whether a yes or no can be asked: a message box on Windows, a terminal on Linux (a launcher's pipe never
    answers), or on Linux with no terminal a zenity or kdialog window (ask() uses it)."""
    if kzbuild.WINDOWS:
        return True
    if sys.stdin is not None and sys.stdin.isatty() and sys.stdout is not None:
        return True
    import oneq
    return sys.stdin is not None and oneq.linux_tool() is not None


def ask_note():
    """report.txt's text: a line typed in a terminal (Enter skips); nothing under a message box or a window."""
    if kzbuild.WINDOWS or sys.stdin is None or sys.stdout is None or not in_terminal():
        return ""
    try:
        return input("What were you doing when it happened? One line for report.txt in the package (Enter skips): ")
    except EOFError:
        return ""


def install_kind(root, environ=None):
    """The bug form's "How did you install it" answer."""
    environ = os.environ if environ is None else environ
    kind = environ.get("KZ_STARTED_BY") or started_by(root, environ)
    return {"setup": "Setup program (Windows)", "recomplauncher": "RecompLauncher", "quiver": "Quiver Launcher",
            "source": "From source (Git)"}.get(kind, "Windows zip" if kzbuild.WINDOWS else "Linux folder")


def issue_url(root, environ=None):
    """GitHub's bug form (.github/ISSUE_TEMPLATE/bug_report.yml), its fields filled from the package's facts."""
    import urllib.parse
    s = support.summary(root)
    sess = s["session"]
    system = "; ".join(x for x in (s["system"], s["gpu"] and f"GPU {s['gpu']}", s["driver"] and
                                   f"driver {s['driver']}") if x)
    log = []
    if sess:
        log.append(f"Last session: exit {sess.get('exit_text', sess.get('exit'))} ({sess.get('meaning', '')}) after "
                   f"{sess.get('seconds', '?')} s, {sess.get('kind', '?')}")
    if s["signature"]:
        log.append(f"Crash signature: {s['signature']}")
    log.append("The support package (project-vekta-support-*.zip) is attached above.")
    import firstrun
    red = firstrun.redactor()
    fields = {"template": "bug_report.yml", "version": s["version"],
              "platform": "Windows" if kzbuild.WINDOWS else "Linux", "install": install_kind(root, environ),
              "system": system[:300], "logs": "\n".join(log)}
    return ISSUE_FORM + "?" + urllib.parse.urlencode({k: red(v) for k, v in fields.items()})


def make_package(root, out="", environ=None, note=""):
    """support.py's zip: (path, [left out]); path "" when there was nothing to put in it. OSError when it cannot be
    written."""
    import firstrun
    stamp = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    return support.build(root, saves_folder(root, environ), out or desktop(environ), firstrun.redactor(), stamp,
                         note=note)


def support_package(root, out="", environ=None, note=None):
    """--support-package: support.py's zip; says where it is, opens its folder, then offers GitHub's bug form."""
    if note is None:
        note = ask_note()
    try:
        dest, skipped = make_package(root, out, environ, note)
    except OSError as err:
        notify(f"the support package could not be written: {err}")
        return 1
    if not dest:
        notify("Nothing to put in a support package yet: no logs and no settings. Start the game once, then try again.",
               error=False)
        return 1
    left = f"\n\nLeft out: {', '.join(skipped)}" if skipped else ""
    ready = (f"The support package is ready:\n{dest}\n\nIt holds the logs, the crash reports and the settings (your "
             f"user folder is written as ~), not your saves or game files. Attach it to your bug report.{left}")
    open_folder(dest, select=True)
    if can_ask():
        if ask(ready + "\n\nOpen the bug report form on GitHub in your browser? The version, your system and the "
                       "crash signature are filled in; you attach the zip there yourself, and nothing is sent until "
                       "you submit it."):
            import webbrowser
            webbrowser.open(issue_url(root, environ))
    else:
        notify(ready + f"\n\nThe bug report form: {ISSUE_FORM}?template=bug_report.yml", error=False)
    return 0


def unexpected_text(rec, log):
    """The message for a session that ended abnormally: what the code means and the crash signature."""
    lines = ["The game closed unexpectedly.", "",
             f"Exit {rec['exit_text']}: {rec['meaning']} ({rec['kind']}, after {rec['seconds']} s)."]
    if rec["kind"] == "gpu-lost" and GPU_LOST in EXIT_TEXT:
        lines.append(EXIT_TEXT[GPU_LOST])
    if rec.get("signature"):
        lines.append(f"Signature: {rec['signature']}")
    lines += ["", f"The log: {log}"]
    return "\n".join(lines)


def offer_report(root, text):
    """text, then "Make a support package now?": yes makes it (support_package). Without a way to ask, the text and
    how to make one later."""
    if not can_ask():
        notify(text + "\n\nFor a bug report, make a support package: " +
               ("scripts\\support.cmd" if kzbuild.WINDOWS else "scripts/support.sh or ./project-vekta --support-package"))
        return False
    if not ask(text + "\n\nMake a support package now? It is a zip of the logs and crash reports for a bug report; "
                      "nothing is sent anywhere."):
        return False
    support_package(root)
    return True


def check_unfinished(root, work, log):
    """At start: the last session never ended (sessions.jsonl): said once, with the support package's offer."""
    last = sessions.unfinished(work)
    if not last:
        return False
    offer_report(root, f"The last session (started {last.get('start', '?')}) did not end normally: the PC lost "
                       "power or restarted, or the game or the launcher was stopped from outside.")
    sessions.mark_interrupted(work, log)
    return True


def play(root, argv, cwd, env, log):
    """One session: the log history, the run, the session's line and record (sessions.py). (exit code, record)."""
    import firstrun
    work = env["KZ_WORK"]
    try:
        os.makedirs(env["KZ_CRASH_DIR"], exist_ok=True)
        sessions.rotate(work, log)
        sessions.prune(work)
        version = (support.manifest(root).get("version") or (firstrun.read_stamp(work) or {}).get("version") or
                   firstrun.read_version(root))
        sess = sessions.begin(work, version, env.get("KZ_STARTED_BY", ""))
    except OSError:
        sess = None
    before = sessions.report_files(work)
    t0 = time.monotonic()
    rc = run(argv, cwd, env, log)
    seconds = time.monotonic() - t0
    seen = sessions.scan(log)
    reports = sessions.reports_since(work, before)
    kind = sessions.classify(rc, seen, EXIT, reports)
    line = sessions.end_line(rc, seconds, kind, EXIT)
    rec = {"exit": rc, "exit_text": sessions.exit_text(rc), "meaning": sessions.meaning(rc, EXIT), "kind": kind,
           "seconds": int(seconds), "reports": reports, "signature": seen["signature"]}
    try:
        sessions.tidy(log, firstrun.redactor(), line)
        if sess is not None:
            rec = sessions.finish(work, sess, rc, seconds, kind, reports, seen["signature"], EXIT)
    except OSError:
        pass
    return rc, rec


INPUTS = (("game", "KZ_GAME"), ("eboot", "KZ_EBOOT"), ("psarc", "KZ_PSARC"))


def is_disc(path):
    """intake.is_disc: RecompLauncher's one game box takes the disc or its package too (recomplauncher.json), so a
    disc given as --game goes the --disc way."""
    import intake
    return intake.is_disc(path)


def nothing_given(root, a, environ=None):
    """No copy, no file, no RPCS3 folder given, none in the environment, and no paths saved by an earlier run."""
    environ = os.environ if environ is None else environ
    return not any(getattr(a, n, None) for n in ("game", "eboot", "psarc", "disc", "copy")) and \
        getattr(a, "rpcs3", None) is None and not any(environ.get(v) for _, v in INPUTS) and \
        not os.path.isfile(os.path.join(root, "work", "paths.env"))


def firstrun_args(root, a, environ=None):
    """firstrun.py's options for what the launcher was given. The game field (--game alone, as RecompLauncher's one
    box passes it: an installed game folder, a disc's folder, a .pkg or an .iso) and --copy go to firstrun.py --copy
    PATH (tools/release/intake.py says what the copy is and how to make it ready), with --rap FILE for a PlayStation
    Store package's licence. --game with --eboot (or KZ_EBOOT) and --psarc are the decrypted files, passed on as they
    are (all of them are saved in work/paths.env once the check passes); --disc PATH and --rpcs3 [DIR] too. With
    nothing given or saved, --rpcs3: RPCS3 and the game in their usual places, for a launcher that asks nothing
    (--prepare); the launcher's own first start asks the one question first (first_run)."""
    environ = os.environ if environ is None else environ
    game, disc = getattr(a, "game", None), getattr(a, "disc", None)
    copy, rap = getattr(a, "copy", None), getattr(a, "rap", None)
    # --game X --rpcs3 DIR keeps both: the game in that RPCS3 (firstrun.py's --rpcs3 way, which reads the hint); a
    # --copy would drop the RPCS3 the player named
    if game and not copy and not disc and not getattr(a, "eboot", None) and not environ.get("KZ_EBOOT") and \
            not getattr(a, "rpcs3", None):
        game, copy = None, game
    out = []
    for name, _ in INPUTS:
        v = game if name == "game" else getattr(a, name, None)
        if v:
            out += ["--" + name, os.path.abspath(v)]
    rpcs3 = getattr(a, "rpcs3", None)
    if copy:
        out += ["--copy", os.path.abspath(copy)] + (["--rap", os.path.abspath(rap)] if rap else [])
    elif disc:
        out += ["--disc", os.path.abspath(disc)]
    elif rpcs3 is not None:
        out += ["--rpcs3"] + ([os.path.abspath(rpcs3)] if rpcs3 else [])
    elif nothing_given(root, a, environ):
        out.append("--rpcs3")
    if getattr(a, "jobs", None):
        out += ["--jobs", str(a.jobs)]
    if getattr(a, "dlss", None):   # the player's answer to NVIDIA's DLSS SDK licence (recomplauncher.json's tick)
        out += ["--dlss", a.dlss]
    return out


def firstrun_env(root):
    """The environment firstrun.py builds in: the Linux release folder's pinned toolchain when it is there."""
    e = dict(os.environ)
    if not kzbuild.WINDOWS and os.path.isdir(os.path.join(root, "work", "toolchain-cache", "zig")):
        e["KZ_LINUX_TOOLCHAIN"] = "pinned"
    return e


def classify(step, reasons, rc, timed_out=False):
    """The exit code (kz_exit.h) for a first run that did not finish: firstrun.py's failing step and REASON lines."""
    import rpcs3_disc
    import rpcs3_import
    text = "\n".join(reasons)
    if timed_out or rc == 130 or step == "cancelled":
        return STOPPED
    if rc == 2:
        return EXIT["USAGE"][0]
    if "CPU: " in text:
        return EXIT_CPU
    if any(rpcs3_import.HELP[k][:40] in text for k in ("not_found", "not_rpcs3", "no_exe", "game_no_rpcs3")):
        return NO_RPCS3
    if step == "data":
        return EXIT["NO_DATA_KEY"][0]
    if any(rpcs3_disc.HELP[k][:40] in text for k in ("psn_pkg", "eu_pkg")):
        return FILE_MISSING   # a Store package that needs its .rap: "answer the question again", not another edition
    if "DIFFERENT" in text or rpcs3_import.HELP["wrong_file"][:40] in text or \
            any(rpcs3_disc.HELP[k][:40] in text for k in ("not_pkg", "bad_pkg")):
        return WRONG_EDITION
    if step in ("check", "rpcs3", "disc", "copy"):
        return FILE_MISSING
    return BUILD_FAILED


def progress_fields(line):
    """A PROGRESS line's key=value fields; file=, always the last one, is the rest of the line (names have spaces)."""
    head, _, name = line.partition(" file=")
    f = dict(kv.split("=", 1) for kv in head.split()[1:] if "=" in kv)
    return dict(f, file=name.strip()) if name.strip() else f


def prepare(root, a, out=None, popen=subprocess.Popen, poll=1.0):
    """--prepare: firstrun.py without a window or a question. Prints 'progress <0..1> <text>' lines, and on a
    failure one 'Reason: <text>' line at the end (RecompLauncher shows it to the player as it is); returns 0 when built, else kz_exit.h's code. --timeout SECS stops
    the run cleanly (firstrun.py's stop file; the next run resumes) and returns STOPPED."""
    import firstrun
    import threading
    out = out or sys.stdout
    labels = {st.name: st.label for st in firstrun.STEPS}
    labels["rpcs3"] = "Making the decrypted copies with your RPCS3"
    labels["disc"] = "Installing the game from your disc with the official RPCS3"
    labels["copy"] = "Getting your game ready"
    stop = os.path.join(root, "work", "logs", "prepare-stop")
    os.makedirs(os.path.dirname(stop), exist_ok=True)
    if os.path.exists(stop):
        os.remove(stop)
    argv = [console_python(root), os.path.join(HERE, "firstrun.py"), "--root", root, "--stop-file", stop,
            *firstrun_args(root, a)]
    p = popen(argv, cwd=root, env=firstrun_env(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
              encoding="utf-8", errors="replace", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    timed = threading.Event()
    if getattr(a, "timeout", None):
        def stop_later():
            if p.poll() is None:
                timed.set()
                open(stop, "w").close()
        threading.Timer(a.timeout, stop_later).start()
    ok, step, reasons = False, "", []
    for line in p.stdout:
        line = line.rstrip("\n")
        if line.startswith("PROGRESS "):
            f = progress_fields(line)
            label = labels.get(f.get("name"), f.get("name", ""))
            if f.get("file"):
                label += f" ({f['file']})"
            print(f"progress {min(1.0, float(f.get('pct', 0)) / 100):.3f} {label}", file=out, flush=True)
        elif line.startswith("REASON "):
            reasons.append(line[7:])
        elif line.startswith("RESULT "):
            f = dict(kv.split("=", 1) for kv in line.split()[1:] if "=" in kv)
            ok, step = f.get("ok") == "1", f.get("step", "")
    rc = p.wait()
    if ok and rc == 0:
        print("progress 1.000 Ready", file=out, flush=True)
        return 0
    code = classify(step, reasons, rc, timed.is_set())
    why = (f"stopped after {a.timeout} s (--timeout): " + EXIT_TEXT[code]) if timed.is_set() else \
        (reasons[0] if reasons else EXIT_TEXT[code])
    print(f"Reason: {' '.join(why.split())}", file=out, flush=True)
    return code


DLSS_GUI = ("NVIDIA DLSS (optional, for NVIDIA RTX graphics cards): download it from NVIDIA during the build?\n\n"
            "Yes means you accept NVIDIA's DLSS SDK licence: {url}\n\nNo: the game uses AMD FSR 3.1 instead. You can "
            "change this later with {script} --dlss accept.")


def dlss_question(root, ui):
    """The DLSS question of the window door, asked once (work/dlss-choice keeps the answer): a function for
    oneq.choose that returns the confirmation's line, or None."""
    import firstrun
    work = os.path.join(root, "work")

    def ask_once():
        import oneq
        if firstrun.dlss_unavailable() or not oneq.nvidia_present():
            return None   # no NVIDIA driver on this Windows PC: DLSS could not run, so it is not asked
        choice = firstrun.read_dlss(work)
        if not choice:
            choice = "accept" if ui.yes_no(DLSS_GUI.format(
                url=firstrun.DLSS_LICENSE_URL, script="scripts\\run.cmd" if kzbuild.WINDOWS else "scripts/run.sh")) else "decline"
            firstrun.write_dlss(work, choice)
        return "NVIDIA DLSS: downloaded from NVIDIA during the build." if choice == "accept" else None
    return ask_once


def run_build(root, args, ui=None, popen=subprocess.Popen, run=subprocess.run):
    """firstrun.py --bar with args: on Windows in a console of its own (its one bar), on Linux into ui's progress
    window (LinuxUi.progress, fed by the PROGRESS lines), else in this terminal. (exit code, RESULT line, [REASON])."""
    import firstrun
    status = os.path.join(root, "work", "logs", "first-status.txt")
    os.makedirs(os.path.dirname(status), exist_ok=True)
    if os.path.exists(status):
        os.remove(status)
    argv = [console_python(root), os.path.join(HERE, "firstrun.py"), "--root", root, "--status-file", status, *args]
    prog = ui.progress() if ui is not None and hasattr(ui, "progress") else None
    if prog is None:
        rc = run(argv[:4] + ["--bar"] + argv[4:], cwd=root, env=firstrun_env(root),
                 creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0)).returncode
    else:
        show, close = prog
        labels = {st.name: st.label for st in firstrun.STEPS}
        labels.update(copy="Getting your game ready", rpcs3="Making the decrypted copies with your RPCS3",
                      disc="Installing the game from your disc with the official RPCS3")
        p = popen(argv, cwd=root, env=firstrun_env(root), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                  encoding="utf-8", errors="replace")
        for line in p.stdout:
            if line.startswith("PROGRESS "):
                f = progress_fields(line)
                text = labels.get(f.get("name"), f.get("name", "")) + (f" ({f['file']})" if f.get("file") else "")
                show(min(99.0, float(f.get("pct", 0))), text)
        rc = p.wait()
        close()
    result, reasons = status_reasons(status)
    return rc, result, reasons


SUPPORT_OFFER = ("Make a support package now? It is a zip of the logs for a bug report. Nothing is sent "
                 "anywhere.")


def run_in_terminal(root, argv, popen=None, sleep=time.sleep, start_wait=20.0, alive=None):
    """argv (the first run's console questions) in a new terminal window (oneq.terminal_argv with its markers),
    waited for until the questions end, even when the terminal program returns at once (gnome-terminal): 0 when
    built, else kz_exit.h's code; None when no terminal could be opened or it never started the questions."""
    import oneq
    done = os.path.join(root, "work", "logs", "terminal-done")
    os.makedirs(os.path.dirname(done), exist_ok=True)
    for f in (done, done + ".started"):
        if os.path.exists(f):
            os.remove(f)
    term = oneq.terminal_argv(argv, done=done)
    if not term:
        return None
    alive = alive or _pid_alive
    try:
        p = (popen or subprocess.Popen)(term, cwd=root)
    except OSError:
        return None
    t0 = time.monotonic()
    while not os.path.exists(done):
        if os.path.exists(done + ".started"):
            try:
                with open(done + ".started", encoding="ascii") as f:
                    pid = int(f.read().strip() or 0)
            except (OSError, ValueError):
                pid = 0
            if pid and not alive(pid) and not os.path.exists(done):
                return STOPPED   # the window was closed while the questions were open
        elif p.poll() is not None and time.monotonic() - t0 > start_wait:
            return None
        sleep(0.5)
    try:
        with open(done, encoding="ascii") as f:
            rc = int(f.read().strip() or 1)
    except (OSError, ValueError):
        rc = 1
    return 0 if rc == 0 else (STOPPED if rc == 130 else NOT_PREPARED)


def _pid_alive(pid):
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except OSError:
        return True


def ask_first(root, a=None):
    """The launcher's first start with nothing given or saved: the one question (oneq.choose) in the system's own
    window (WinUi on Windows; zenity or kdialog on Linux with no terminal), or the first run's console questions in
    this terminal or a new one (scripts/run.sh, run.cmd when PowerShell cannot show the window). Returns 0 when
    built, else kz_exit.h's code; None when no question can be shown at all (the automatic search then runs, as
    before 0.9.0)."""
    import oneq
    work = os.path.join(root, "work")
    tty = not kzbuild.WINDOWS and in_terminal()
    ui = oneq.pick_ui(work, tty)
    script = os.path.join(root, "scripts", "run.cmd" if kzbuild.WINDOWS else "run.sh")
    if not os.path.isfile(script):
        script = None

    def console(argv):
        rc = subprocess.run(argv, cwd=root, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0)).returncode
        return 0 if rc == 0 else (STOPPED if rc == 130 else NOT_PREPARED)
    questions = (["cmd.exe", "/c", script] if kzbuild.WINDOWS else ["sh", script]) if script else \
        [console_python(root), os.path.join(HERE, "firstrun.py"), "--root", root, "--interactive", "--bar"]
    if ui == "console":
        return console(questions)
    if ui is None:
        return run_in_terminal(root, questions)
    choice = oneq.choose(ui, root, work, dlss=dlss_question(root, ui))
    if getattr(ui, "failed", False):
        # PowerShell, zenity or kdialog could not show its window: the console's questions (a new terminal on Linux)
        return console(questions) if kzbuild.WINDOWS else run_in_terminal(root, questions)
    if choice is None:
        return STOPPED
    args = choice.args + (["--jobs", str(a.jobs)] if getattr(a, "jobs", None) else [])
    rc, result, reasons = run_build(root, args, ui)
    if rc == 0 and "ok=1" in result:
        return 0
    step = re.search(r"step=(\S+)", result)
    code = classify(step.group(1) if step else "", reasons, rc)
    if code != STOPPED and ui.yes_no("\n".join([EXIT_TEXT[code]] + reasons[:3]) + "\n\n" + SUPPORT_OFFER):
        support_package(root, note="")
    return code


def first_run(root, a=None):
    """Before the first build (--build-if-needed). With nothing given or saved: the one question first (ask_first).
    Else firstrun.py --bar in a console of its own (on Windows; on Linux in this terminal) with what the launcher was
    given. When no question could be shown and the automatic search finds no RPCS3, the first run's questions
    (scripts/run.cmd, scripts/run.sh) where a console can show them. Returns 0 when built, else kz_exit.h's code; the
    reason is told."""
    if nothing_given(root, a):
        rc = ask_first(root, a)
        if rc is not None:
            return rc
    args = firstrun_args(root, a)
    # Linux with no terminal: the build in zenity's or kdialog's progress window (it ran out of sight before)
    rc, result, reasons = run_build(root, args, window_ui(root))
    if rc == 0 and "ok=1" in result:
        return 0
    step = re.search(r"step=(\S+)", result)
    code = classify(step.group(1) if step else "", reasons, rc)
    ask_here = kzbuild.WINDOWS or in_terminal()
    script = os.path.join(root, "scripts", "run.cmd" if kzbuild.WINDOWS else "run.sh")
    if code == NO_RPCS3 and args == ["--rpcs3"] and ask_here and os.path.isfile(script):
        argv = ["cmd.exe", "/c", script] if kzbuild.WINDOWS else ["sh", script]
        rc = subprocess.run(argv, cwd=root, creationflags=getattr(subprocess, "CREATE_NEW_CONSOLE", 0)).returncode
        return 0 if rc == 0 else (STOPPED if rc == 130 else NOT_PREPARED)
    if code == STOPPED:
        notify("\n".join([EXIT_TEXT[code]] + reasons[:3]))
    else:
        offer_report(root, "\n".join([EXIT_TEXT[code]] + reasons[:3]))
    return code


def vulkan_present():
    """Whether a Vulkan loader can be opened (vulkan-1.dll, libvulkan.so.1): without one the game cannot draw."""
    import ctypes
    try:
        (ctypes.WinDLL if kzbuild.WINDOWS else ctypes.CDLL)("vulkan-1.dll" if kzbuild.WINDOWS else "libvulkan.so.1")
        return True
    except OSError:
        return False


def parser():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", default=os.path.dirname(os.path.dirname(HERE)))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--fullscreen", action="store_true")
    ap.add_argument("--build-if-needed", action="store_true",
                    help="before the first build, check the files and build (the launchers Project Vekta.exe and "
                         "project-vekta pass it)")
    ap.add_argument("--prepare", action="store_true",
                    help="check the files and build without a window or a question: 'progress <0..1> <text>' lines, "
                         "a 'Reason: <text>' line on a failure, exit 0 when built (else kz_exit.h's code)")
    ap.add_argument("--timeout", type=float, metavar="SECS", help="with --prepare: stop after SECS (it resumes)")
    ap.add_argument("--jobs", type=int, metavar="N",
                    help="parallel build jobs (default: KZ_JOBS, else from free memory); fewer for a PC that gets "
                         "too hot or switches off while compiling")
    for name, var in INPUTS:
        ap.add_argument("--" + name, metavar="DIR" if name == "game" else "FILE",
                        help=f"your {name} ({var}; kept in work/paths.env)")
    ap.add_argument("--rpcs3", nargs="?", const="", metavar="DIR",
                    help="take the game from your RPCS3 (DIR, else its usual places)")
    ap.add_argument("--copy", metavar="PATH",
                    help="your game: a folder, a .pkg or an .iso (any copy the port takes: tools/release/intake.py)")
    ap.add_argument("--rap", metavar="FILE", help="with --copy: the .rap licence file of a PlayStation Store package")
    ap.add_argument("--disc", metavar="PATH",
                    help="install the game from your Killzone Trilogy disc (its folder, or PS3_EXTRA's package) or "
                         "your European Killzone disc (a copy of its folder) with the official RPCS3, downloaded for "
                         "this (no RPCS3 of yours needed)")
    ap.add_argument("--dlss", choices=("accept", "decline"),
                    help="accept: you accept NVIDIA's DLSS SDK licence and the build downloads it (firstrun.py --dlss)")
    ap.add_argument("--repair", action="store_true", help='"Verify and rebuild": check the install, then rebuild')
    ap.add_argument("--open-data", action="store_true", help='"Open saves folder"')
    ap.add_argument("--support-package", action="store_true", help='"Make a support package": a zip of the logs')
    ap.add_argument("--out", default="", help="with --support-package: the folder for the zip (default: the Desktop)")
    ap.add_argument("--move-data", choices=("appdata", "portable"),
                    help="move the saves and settings to %%APPDATA%%\\Project Vekta or into the install folder")
    return ap


def main(argv=None):
    ap = parser()
    a = ap.parse_args(argv)
    root = os.path.abspath(a.root)
    if a.prepare:
        return prepare(root, a)
    if a.repair:
        return repair(root)
    if a.open_data:
        return open_data(root)
    if a.support_package:
        return support_package(root, a.out)
    if a.move_data:
        ok, text = move_data(root, a.move_data)
        notify(text, error=not ok)
        return 0 if ok else 1
    try:
        argv_, cwd, env, log = plan(root, fullscreen=a.fullscreen)
    except ValueError as err:
        if not (a.build_if_needed and not a.dry_run):
            notify(f"{err}\n\n{EXIT_TEXT[NOT_PREPARED]}")
            return NOT_PREPARED
        rc = first_run(root, a)
        if rc:
            return rc
        try:   # the first run built it: play
            argv_, cwd, env, log = plan(root, fullscreen=a.fullscreen)
        except ValueError as err2:
            notify(str(err2))
            return NOT_PREPARED
    else:
        why = stale_build(root) if a.build_if_needed and not a.dry_run else None
        if why:
            if sys.stdout is not None:
                print(f"launch: rebuilding first: {why}")
            if not update_build(root):
                return 1
    if a.dry_run:
        print("run:", " ".join(f'"{x}"' if " " in x else x for x in argv_))
        print("in:", cwd, "(saves and settings)")
        print("log:", log)
        for k, _ in SETTINGS + FIXED + [("PS3RECOMP_VK_DISPLAY", ""), ("KZ_LOG", ""),
                                        ("PS3_VFS_ROOT", ""), ("KZ_CRASH_DIR", ""), ("KZ_STARTED_BY", "")]:
            if k in env:
                print(f"{k}={env[k]}")
        return 0
    try:
        os.makedirs(cwd, exist_ok=True)
        moved = migrate(env["KZ_VFS"], cwd)
    except OSError as err:
        notify(f"cannot use {cwd} for the saves: {err}")
        return 1
    if moved and sys.stdout is not None:
        print(f"launch: moved {', '.join(moved)} to {cwd}")
    import version_check   # off unless turned on (version_check.py; README "What goes online")
    news = version_check.check(root, env["KZ_WORK"], env)
    if news:
        notify(news, error=False)
    if os.environ.get("KZ_VULKAN_CHECK", "1") != "0" and not vulkan_present():   # KZ_VULKAN_CHECK=0 skips it
        notify(EXIT_TEXT[NO_VULKAN])
        return NO_VULKAN
    check_unfinished(root, env["KZ_WORK"], log)
    rc, rec = play(root, argv_, cwd, env, log)
    own = exit_code_text(rc, log)
    if rc == EXIT_EBOOT and a.build_if_needed:
        # the build was lifted from another EBOOT than the game folder's: the same rebuild as a stale build's
        if ask(own + "\n\nRebuild now (as Verify and rebuild does)? This takes as long as the first build.") and \
                update_build(root):
            rc, rec = play(root, argv_, cwd, env, log)
            if rec["kind"] in sessions.ABNORMAL:
                offer_report(root, unexpected_text(rec, log))
    elif own:
        notify(own)
    elif rec["seconds"] < EARLY_EXIT and not window_closed(log) and rec["kind"] not in sessions.BAD:
        offer_report(root, early_exit_text(rc, log))   # a genuine start failure
    elif rec["kind"] in sessions.ABNORMAL:
        offer_report(root, unexpected_text(rec, log))
    if sys.stdout is not None:
        print(f"log: {log}")
    return rc


if __name__ == "__main__":
    sys.exit(main())

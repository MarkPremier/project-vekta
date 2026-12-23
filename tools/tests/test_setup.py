#!/usr/bin/env python3
"""Host test for the Windows setup program's pieces: installer/vekta.iss names files the payload has (its LICENSE,
VERSION and the launcher) and its art; the launcher (installer/launcher/launcher.c) starts the Python and the script
at the paths assemble_payload.py gives them, and passes --build-if-needed, which launch.py takes; the launcher's
version block comes from VERSION; launch.py --build-if-needed in an empty folder says what is missing; the Inno Setup
pin is there; .cmd and .iss files keep CRLF; the pages check check-game-files.py's sizes, and the build in the
wizard passes firstrun.py's own options and labels its steps. No compiler and no Wine: tools/release/build_launcher.py and
build_setup.py run on the maintainer's machine (docs/BUILDING.md)."""
import io
import os
import json
import pathlib
import re
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "release"))
sys.path.insert(0, str(ROOT / "tools"))
import assemble_payload as ap  # noqa: E402
import build_launcher  # noqa: E402
import launch  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


iss = (ROOT / "installer" / "vekta.iss").read_bytes()
check(b"\r\n" in iss and b"\n" not in iss.replace(b"\r\n", b""), "vekta.iss has CRLF line endings")
text = iss.decode()
# Every payload file the script names is one assemble_payload.py puts there: a file rule's destination, or a file
# under a tree rule's (RULES as they are when this runs: a module dropped from the downloads fails here, review B1)
dests = {dst: (src, kind, opts) for src, dst, kind, opts in ap.RULES + ap.RULES_WINDOWS}


def in_payload(ref):
    rel = ref.replace("\\", "/")
    if rel in dests:
        return dests[rel][1] == "file"
    for dst, (src, kind, opts) in dests.items():
        if kind == "tree" and rel.startswith(dst + "/"):
            inner = rel[len(dst) + 1:]
            # the patched ps3recomp is made by tools/ps3recomp-patched.sh; .patchset is written there
            return src == ap.TOOLKIT or (ROOT / src / inner).is_file() and not any(
                ap.skipped(part, opts, i < inner.count("/")) for i, part in enumerate(inner.split("/")))
    return False


for ref in re.findall(r'\{#Payload\}\\\\?([^"\s;]+)', text):
    # work\toolchain-cache\python: the bundled Python assemble_payload.py fetches into the Windows payload (run.cmd's)
    # {#LauncherExe}: Project Vekta.exe, which assemble_payload.py --launcher puts at the payload's root
    check(ref in ("*", "{#LauncherExe}") or ref.startswith(ap.CACHE.replace("/", "\\") + "\\python\\")
          or in_payload(ref), f"vekta.iss names a payload file assemble_payload.py puts there: {ref}")
check('Source: "{#Payload}\\work\\ps3recomp-patched\\.patchset"' in text,
      "vekta.iss names .patchset itself (a wildcard skips hidden files)")
check('#define LauncherExe "Project Vekta.exe"' in text, "vekta.iss starts the launcher assemble_payload ships")
# ISPP reads any line whose first non-blank character is # as a directive ("Unknown preprocessor directive"): a
# Pascal #13#10 must not start a line
check(not [ln for ln in text.splitlines() if re.match(r"\s*#\d", ln)],
      "no line of vekta.iss starts with a #13#10 character literal (ISPP takes it for a directive)")


def code_problems(iss):
    """What ISCC refuses in [Code] though it reads well (6.7.3, PR 247's first compile on Windows): a line that starts
    with "[" after its indent (taken for a section tag), and a "{" inside a { comment } ("{tmp}" there ends the
    comment at its own "}"). {#Name} is the preprocessor's: replaced before the compiler reads the comment."""
    head, code = iss.replace("\r\n", "\n").split("\n[Code]\n", 1)
    first = head.count("\n") + 3
    out = [f"line {n}: starts with [" for n, ln in enumerate(code.split("\n"), first) if ln.lstrip().startswith("[")]
    code = re.sub(r"\{#[^}\n]*\}", lambda m: "#" * len(m.group()), code)
    for m in re.finditer(r"'[^'\n]*'|//[^\n]*|\(\*.*?\*\)|\{[^}]*\}", code, re.S):
        if m.group().startswith("{") and "{" in m.group()[1:]:
            out.append(f"line {first + code.count(chr(10), 0, m.start())}: {{ inside a comment")
    return out


check(not code_problems(text), f"vekta.iss's [Code] has nothing ISCC refuses: {code_problems(text)}")
sample = "[Files]\n[Code]\n{ from {tmp}\\rp }\nx := F('{app}', // {a}\n  ['b']);\n{ {#Doc} is fine }\n"
check(code_problems(sample) == ["line 5: starts with [", "line 3: { inside a comment"],
      f"and that check sees both mistakes: {code_problems(sample)}")
# The "Your game" page runs oneq.py from {tmp}\rp, in the payload's layout (tools\, tools\release\): every project
# module oneq.py and precheck.py reach (imported at the top or inside a function, or loaded by path as precheck.py
# loads check-game-files.py) is unpacked there at its own place, with port\kz1hd\kz_exit.h, which launch.py reads
# when it is imported (review m1: without launch.py, kzbuild.py and check-game-files.py the PC check said "not
# checked" for the path, the CPU and Vulkan)
rp = {}
for src, dest in re.findall(r'Source: "\{#Payload\}\\([^"*]+)"; DestDir: "\{tmp\}\\rp\\([^"]+)"; Flags: dontcopy', text):
    rp[src.replace("\\", "/")] = dest.replace("\\", "/")
check(all(os.path.dirname(s) == d for s, d in rp.items()), f"the helper's files keep the payload's layout: {rp}")


def own_module(name):
    for d in ("tools/release", "tools"):
        if (ROOT / d / f"{name}.py").exists():
            return f"{d}/{name}.py"
    return None


reach, todo = set(), ["tools/release/oneq.py", "tools/release/precheck.py"]
while todo:
    rel = todo.pop()
    if rel in reach:
        continue
    reach.add(rel)
    body = (ROOT / rel).read_text()
    names = set(re.findall(r"^\s*import (\w+)", body, re.M)) | set(re.findall(r"^\s*from (\w+) import", body, re.M))
    todo += [m for m in map(own_module, names) if m]
    todo += [f"tools/{f}" for f in re.findall(r'"(check-game-files\.py)"', body)]
check({"tools/release/launch.py", "tools/kzbuild.py", "tools/check-game-files.py"} <= reach,
      f"the helper reaches launch.py, kzbuild.py and check-game-files.py: {sorted(reach)}")
check(reach <= set(rp), f"vekta.iss unpacks every module the page's helper reaches into {{tmp}}\\rp: {sorted(reach - set(rp))}")
check(rp.get("port/kz1hd/kz_exit.h") == "port/kz1hd", "kz_exit.h, which launch.py reads, is unpacked beside them")
check((ROOT / "installer" / "art" / "vekta.ico").is_file() and "SetupIconFile=art\\vekta-setup.ico" in text,
      "the setup icon is there")
# The look: every image and icon the script names is in installer/art and matches art.json (installer_art.py --check)
for f in re.findall(r"art\\([\w-]+\.(?:bmp|ico))", text):
    check((ROOT / "installer" / "art" / f).is_file(), f"installer/art/{f} is there")
check("WizardStyle=modern dark" in text and "DisableWelcomePage=no" in text, "dark, with the Welcome page's image")
r = subprocess.run([sys.executable, str(ROOT / "tools/release/installer_art.py"), "--check", "--fonts",
                    str(ROOT / "work" / "no-fonts")], capture_output=True, text=True)
check(r.returncode == 0, f"the art is what installer_art.py made: {r.stdout}")
check("(else every install on this PC shares them)" in text
      and "'Every Project Vekta install on this PC that is not portable uses them.') then" in text,
      "the Portable task and the uninstaller say that the installs share their saves")
check("\r\nRedirectionGuard=no\r\n" in text,
      "the build the setup starts can open the game folder's links (Inno 6.7 hands its RedirectionGuard down)")
check("PrivilegesRequired=lowest" in text and "{localappdata}\\Programs\\ProjectVekta" in text,
      "a per-user install, by default into a folder without spaces")
# The pages check the files tools/check-game-files.py checks, with its sizes
import importlib.util  # noqa: E402
spec = importlib.util.spec_from_file_location("cgf", ROOT / "tools" / "check-game-files.py")
cgf = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cgf)
sizes = {label: size for label, _p, size, *_ in cgf.FILES}
for define, label in (("EbootSize", "EBOOT.elf"), ("PsarcSize", "data_ps3.psarc")):
    m = re.search(r'#define %s "(\d+)"' % define, text)
    check(m and int(m.group(1)) == sizes[label], f"vekta.iss {define} is check-game-files.py's size of {label}")
# dev_flash may appear only in [UninstallDelete]: the stand-in the game writes there and its empty folders (#132)
asked = re.sub(r"(?ms)^\[UninstallDelete\].*?(?=^\[)", "", text)
check("FlashPage" not in text and "#define Firmware" not in text and "dev_flash" not in asked,
      "the setup asks for no firmware (no dev_flash page)")
undel = re.search(r"(?ms)^\[UninstallDelete\](.*?)(?=^\[)", text).group(1)
check(r'Type: files; Name: "{app}\work\vfs\dev_flash\sys\external\flashMP3.pic"' in undel and
      r'Type: dirifempty; Name: "{app}\work\vfs"' in undel,
      "uninstall removes the game's flashMP3.pic stand-in and the build's empty work\\vfs folders (#132)")
check("'USRDIR\\data_ps3.psarc.edat'" not in text and "The decrypted archive is required" in text,
      "the wizard requires the decrypted archive: the game's .edat is not taken (patch 4023)")
# The build in the wizard runs firstrun.py with options it has, and names its steps
import firstrun  # noqa: E402
opts = set(re.findall(r"' --([a-z0-9-]+)", text))
known = {n.replace("_", "-") for n, *_ in firstrun.INPUTS} | {"root", "status-file", "stop-file", "save-paths", "dlss",
                                                              "copy", "rap"}
known |= {"hint", "decrypted", "out"}   # the "Your game" page's calls of oneq.py (find, check)
check(opts and opts <= known, f"vekta.iss passes only firstrun.py's and oneq.py's options: {sorted(opts - known)}")
import oneq  # noqa: E402
osrc = (ROOT / "tools/release/oneq.py").read_text()
check(all(f'"--{o}"' in osrc for o in ("hint", "rap", "decrypted", "root", "out")) and 'add_parser("find"' in osrc
      and 'add_parser("check"' in osrc, "oneq.py has the commands and options the page uses")
# "Your game": one page with the one question. oneq.py find fills the box before it is asked (exactly one copy: the
# answer), oneq.py check shows what was found and the confirmation; "I don't know what to pick" shows oneq.py's list,
# "Advanced..." an RPCS3 elsewhere or the decrypted files; Install is on the page (no Ready page). The build gets
# --copy (and --rap), or the decrypted files.
check("Quote(ExpandConstant('{tmp}\\rp\\tools\\release\\oneq.py')) + ' ' + Params + ' --out '" in text
      and "{tmp}\\rp\\python\\python.exe" in text and "P := 'find';" in text and "P := 'check ' + Quote(Answer);" in text
      and "DeleteFile(Res);" in text, "the page runs oneq.py find and check before the install, from a temporary copy")
files_sec = text[text.index("[Files]"):text.index("[Icons]")]
check(files_sec.index("oneq.py\"; DestDir: \"{tmp}") < files_sec.index('Source: "{#Payload}\\*"')
      and 'Source: "{#Payload}\\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs solidbreak'
      in files_sec, "the helper is unpacked from its own small solid block, ahead of the payload (no freeze)")
helper_code = text[text.index("function RunHelper("):text.index("procedure FindCopies(")]
check("ewWaitUntilTerminated" not in helper_code and "npbstMarquee" in helper_code,
      "the helper shows a progress page and never blocks the window")
check(f"CreateCustomPage(DlssPage.ID, 'Your game', '{oneq.QUESTION}')" in text and "DisableReadyPage=yes" in text
      and "WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall)" in text
      and "if (N = 1) and ((Answer = '') or (Hint <> '')) then SetBox(First);" in text,
      "one page asks the one question after the DLSS page, with the one copy found filled in and Install on it")
# The button reads Next until the answer has been looked at and can be used, then Install; the one copy the search
# found is named, and pressed Next looks at it (UX review)
btn = text[text.index("procedure SetCopyButton;"):text.index("{ The search before the question")]
check("if CopyOK and (CopyChecked = CheckKey) and (CheckedDir = WizardDirValue) then" in btn
      and "SetupMessage(msgButtonInstall)" in btn and "SetupMessage(msgButtonNext)" in btn
      and "  LookAtCopy;\r\n  SetCopyButton;" in text, "Next until the copy is accepted, then Install")
check("'Found on this PC: ' + Ed + '. Press Next to use it, or pick another copy.'" in text
      and "'Found ' + IntToStr(N) + ' copies on this PC: open the list to choose one.'" in text
      and "(Answer <> FoundFill)" in text, "the copy found is named, and waits for Next")
check("press Install again" not in text, "a problem says to press Next again, as the button reads")
flat = re.sub(r"' \+\r\n\s*'", "", text)
check(all(f"'- {what}: {pick}".replace("'s ", "''s ") in flat for what, pick in oneq.HELP_ROWS)
      and oneq.HELP_FOOT in flat and "'I don''t know what to pick'" in text,
      "I don't know what to pick: oneq.py's list, word for word")
check("MB_OKCANCEL, ['Open the full guide in your browser', 'Close'], 0) = IDOK then" in text
      and "ShellExec('open', '{#InstallDoc}'" in text and text.count("{#InstallDoc}") == 1,
      "the guide opens from a button; its address is in no message box (it was cut off there)")
check(all(r in text for r in oneq.ADVANCED_ROWS) and "TaskDialogMsgBox('Advanced'" in text and "FindCopies(D);" in text,
      "Advanced: RPCS3 in another place (the search runs there) or the decrypted files")
check("Result := ' --copy ' + Quote(RemoveBackslashUnlessRoot(Answer));" in text
      and "Result := Result + ' --rap ' + Quote(RapPath);" in text and "' --game ' + Quote(FGame)" in text,
      "the build gets --copy and --rap, or the decrypted files")
check(all(f"ResultValue(Lines, '{k}')" in text for k in ("result", "need_rap", "code", "block", "message", "kind"))
      and "Pos('line=', Lines[I]) = 1" in text and "Pos('copy=', Lines[I]) = 1" in text,
      "the page reads the keys oneq.py writes")
# A Store package without its .rap: intake.py answers result=problem code=no_rap need_rap=1, and the page asks for
# the .rap then, not only on result=ok (review M1)
rap_if = re.search(r"if \(ResultValue\(Lines, 'need_rap'\) = '1'\) and(.*?)then begin", text, re.S)
check(rap_if and "ResultValue(Lines, 'code') = 'no_rap'" in rap_if.group(1) and "GetOpenFileName('The licence file (.rap)"
      in text[rap_if.end():rap_if.end() + 400], "the page asks for the .rap on code=no_rap, whatever the result")
# Pressed again after a problem: the copy and the PC are looked at again before the problem is shown (review M3)
nbc = text[text.index("function NextButtonClick("):text.index("function ShouldSkipPage(")]
again = nbc[nbc.index("end else if not CopyOK then begin"):]
check(again.index("CheckCopy;") < again.index("MsgBox(CopyProblem") and "if not CopyOK and (CopyProblem <> '')" in again,
      "pressed again after a problem, the page checks again before it shows the problem")
src = (ROOT / "tools/release/firstrun.py").read_text()
for opt in ("root", "status-file", "stop-file", "save-paths"):
    check(f'"--{opt}"' in src, f"firstrun.py has --{opt}")
labels = set(re.findall(r"Name = '([a-z-]+)' then Result", text))
steps = {st.name for st in firstrun.STEPS}
# "copy", "rpcs3" and "disc" (firstrun.py --copy, --rpcs3, --disc, before the steps) are PROGRESS names of their own
check(labels and labels <= steps | {"copy", "rpcs3", "disc"} and steps - labels <= {"stamp"},
      f"StepLabel names firstrun.py's steps: {labels} {steps}")
check("tools\\release\\firstrun.py" in text and "work\\toolchain-cache\\python\\python.exe" in text,
      "the wizard runs the payload's firstrun.py with its Python")
for param in ("COPY", "RAP", "GAME", "EBOOT", "PSARC", "DISC", "RPCS3", "DLSS"):
    check(f"Pick('{param}'" in text or f"SetBox(ExpandConstant('{{param:{param}|}}'))" in text,
          f"/{param}= is taken on the command line")
# An upgrade from 0.8.x: its disc only when it built from the disc, its RPCS3 folder when from RPCS3 (review m8)
check("else if GetPreviousData('Source', '') = 'disc' then\r\n    SetBox(GetPreviousData('Disc', ''))" in text
      and "else if GetPreviousData('Source', '') = 'rpcs3' then\r\n    SetBox(GetPreviousData('Rpcs3Dir', ''));" in text
      and "Pick('DISC', 'Disc')" not in text, "0.8.x's remembered source: the disc or the RPCS3 folder, not both")
check("LIBSRE" not in text and "libsre" not in text.lower(), "no libsre.prx is asked for (the runtime's own LFQueue)")
# NVIDIA DLSS: an optional page whose box, unticked unless accepted before, accepts the licence firstrun.py shows;
# its answer goes to firstrun.py and work\dlss-choice, and setup ships no NVIDIA file
m_url = re.search(r'#define DlssLicenseURL "([^"]+)"', text)
check(m_url and m_url.group(1) == firstrun.DLSS_LICENSE_URL, "the setup links the licence firstrun.py names")
check("I accept the NVIDIA DLSS SDK license" in text and "DlssCheck.Checked := CompareText(Pick('DLSS', 'Dlss'), "
      "'accept') = 0" in text and "Checked := True" not in text, "the DLSS box is unticked unless accepted before")
check("' --dlss ' + DlssChoice" in text and "work\\dlss-choice'), DlssChoice" in text and
      "SetPreviousData(PreviousDataKey, 'Dlss'" in text, "the answer goes to firstrun.py, work\\dlss-choice and "
      "the next setup")
check(not re.search(r"(?im)^Source:.*(nvngx|nvsdk|dlss)", text), "setup names no NVIDIA file to install")
# The DLSS page only with an NVIDIA driver (System32\nvapi64.dll), and its download on the confirmation when ticked
# (review m6, UX)
skip = text[text.index("function ShouldSkipPage("):]
skip = skip[:skip.index("\nend;")]
check("{sys}\\nvapi64.dll" in text and "((PageID = DlssPage.ID) and not NvidiaPresent)" in skip
      and "if not NvidiaPresent and (ExpandConstant('{param:DLSS|}') = '') then DlssCheck.Checked := False;" in text,
      "the DLSS page is skipped without an NVIDIA driver, and no earlier yes is used unseen")
# "Build now" unticked: the question is not asked here, the first start asks it (once; review m7)
check("((PageID = CopyPage.ID) and not WizardIsTaskSelected('buildnow'))" in skip and "asks again" not in text,
      "without Build now the setup does not ask where the game is; the first start does, once")
check("'Download: NVIDIA DLSS, from NVIDIA''s own repository" in text and "Dlss := DlssCheck.Checked;" in text
      and "Result := Answer + '|' + RapPath + '|' + DlssChoice;" in text,
      "ticked, NVIDIA DLSS's download is on the confirmation, which is made again when the box changes")
check('Name: "{app}\\work\\toolchain-cache\\dlss-sdk"' in text, "the uninstaller removes the DLSS download")

for rel in ("installer/run.cmd", "installer/play.cmd", "installer/prepare.cmd", "installer/support.cmd"):
    data = (ROOT / rel).read_bytes()
    check(b"\n" not in data.replace(b"\r\n", b""), f"{rel} has CRLF line endings")

c = (ROOT / "installer" / "launcher" / "launcher.c").read_text()
check("\\\\work\\\\toolchain-cache\\\\python\\\\pythonw.exe" in c and ap.CACHE == "work/toolchain-cache",
      "the launcher's Python is where the payload puts it")
check("\\\\tools\\\\release\\\\launch.py" in c and "--build-if-needed" in c, "the launcher runs launch.py with "
      "--build-if-needed")
check(build_launcher.version_header("0.2.1") == '#define VEKTA_VER_COMMA 0,2,1,0\n#define VEKTA_VER_STR "0.2.1"\n',
      "the version block from VERSION")
rc = (ROOT / "installer" / "launcher" / "launcher.rc").read_text()
check('1 ICON "vekta.ico"' in rc and "VEKTA_VER_STR" in rc, "launcher.rc: icon and version")

m = json.loads((ROOT / "tools" / "release" / "toolchain.json").read_text())
inno = [t for t in m.get("build_tools", []) if t["name"] == "innosetup"]
check(len(inno) == 1 and re.fullmatch(r"[0-9a-f]{64}", inno[0]["sha256"]) and inno[0]["url"].startswith("https://"),
      "Inno Setup is pinned by SHA-256")

# Without a screen (CI), and with one: a stand-in zenity answers No and notes its command. The screen this test may be
# started from is never used: a real dialog waited 70 minutes for a click there (2026-12-23).
def on_screen(folder, display):
    """The environment of a PC with a screen and the stand-in zenity (display), or with no screen."""
    env = {k: v for k, v in os.environ.items() if k not in ("DISPLAY", "WAYLAND_DISPLAY", "XDG_CURRENT_DESKTOP")}
    if display:
        zen = pathlib.Path(folder, "zenity")
        zen.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >> "{folder}/asked"\nexit 1\n')
        zen.chmod(0o755)
        env.update(DISPLAY=":77", PATH=str(folder) + os.pathsep + env.get("PATH", ""))
    return env


for display in (False, True) if os.name != "nt" else (False,):
    with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as screen:
        err = io.StringIO()
        se = sys.stderr
        old_env = dict(os.environ)
        os.environ.clear()
        os.environ.update(on_screen(screen, display))
        # a game folder named (KZ_GAME) but not there: the check fails the same way on every machine, and no RPCS3 of
        # this machine is looked for (with nothing given, the first start would search RPCS3's usual places)
        os.environ["KZ_GAME"] = os.path.join(tmp, "no game here")
        sys.stderr = err
        try:
            r = launch.main(["--root", tmp, "--build-if-needed"])
        finally:
            sys.stderr = se
            os.environ.clear()
            os.environ.update(old_env)
        check(r == launch.FILE_MISSING and launch.EXIT_TEXT[launch.FILE_MISSING] in err.getvalue(),
              f"an empty folder, its game folder missing: the first run's check fails, and launch says so: {r} "
              f"{err.getvalue()}")
        if display:
            asked = pathlib.Path(screen, "asked").read_text()
            check("--progress" in asked and "--question" in asked and "support package" in asked,
                  f"with a screen and no terminal: a progress window, then the support package's question: {asked}")

with tempfile.TemporaryDirectory() as tmp:
    try:
        ap.plan(str(ROOT), tmp, str(pathlib.Path(tmp) / "missing.exe"))
        check(False, "a missing launcher refuses the payload")
    except ap.Refused as e:
        check("no launcher" in str(e), str(e))

# Where the saves go: the run folder without vekta-install.ini or when portable, else %APPDATA%\Project Vekta; the
# setup writes the key launch.py reads; an earlier version's saves move once and never over the player's files
with tempfile.TemporaryDirectory() as tmp:
    t = pathlib.Path(tmp)
    run_folder, appdata = str(t / "work" / "vfs"), str(t / "appdata")
    env = {"APPDATA": appdata}
    check(launch.data_dir(tmp, run_folder, env) == run_folder, "no vekta-install.ini (Git clone, zip): the run folder")
    (t / launch.INSTALL_INI).write_text("[install]\r\nportable=1\r\n")
    check(launch.data_dir(tmp, run_folder, env) == run_folder, "portable=1: the run folder")
    (t / launch.INSTALL_INI).write_text("[install]\r\nportable=0\r\n")
    data = launch.data_dir(tmp, run_folder, env)
    check(data == str(t / "appdata" / "Project Vekta"), f"portable=0: %APPDATA%: {data}")
    check(launch.data_dir(tmp, run_folder, {}) == run_folder, "no %APPDATA%: the run folder")
    (t / launch.INSTALL_INI).write_text("not an ini")
    check(launch.data_dir(tmp, run_folder, env) == run_folder, "an unreadable ini: the saves stay where they are")
    os.makedirs(os.path.join(run_folder, "gamedata", "dev_hdd0"))
    pathlib.Path(run_folder, "kz1hd_pc.ini").write_text("old")
    pathlib.Path(run_folder, "kz1hd_keys.ini").write_text("old keys")
    os.makedirs(data)
    pathlib.Path(data, "kz1hd_keys.ini").write_text("new keys")
    moved = launch.migrate(run_folder, data)
    check(moved == ["kz1hd_pc.ini", "gamedata"] and os.path.isdir(os.path.join(data, "gamedata", "dev_hdd0")),
          f"the old saves and settings moved: {moved}")
    check(pathlib.Path(data, "kz1hd_keys.ini").read_text() == "new keys" and
          pathlib.Path(run_folder, "kz1hd_keys.ini").exists(), "a file already in the data folder is kept")

# --move-data: the saves follow the choice changed after the install, never over a file already there
with tempfile.TemporaryDirectory() as tmp:
    t = pathlib.Path(tmp)
    env = {"APPDATA": str(t / "appdata"), "KZ_WORK": str(t / "work")}
    run_folder = t / "work" / "vfs"
    ok, text = launch.move_data(tmp, "appdata", env)
    check(not ok and "setup program" in text, f"--move-data outside a setup install says so: {text}")
    (t / launch.INSTALL_INI).write_text("[install]\nportable=1\n")
    (run_folder / "gamedata").mkdir(parents=True)
    (run_folder / "kz1hd_pc.ini").write_text("mine")
    ok, text = launch.move_data(tmp, "appdata", env)
    data = t / "appdata" / "Project Vekta"
    check(ok and (data / "kz1hd_pc.ini").read_text() == "mine" and (data / "gamedata").is_dir()
          and not (run_folder / "kz1hd_pc.ini").exists(), f"portable to %APPDATA%: the saves moved: {text}")
    check(launch.data_dir(tmp, str(run_folder), env) == str(data), "the choice is recorded in vekta-install.ini")
    (run_folder / "kz1hd_pc.ini").write_text("another")
    ok, text = launch.move_data(tmp, "portable", env)
    check(not ok and "kz1hd_pc.ini" in text and (data / "kz1hd_pc.ini").read_text() == "mine"
          and launch.data_dir(tmp, str(run_folder), env) == str(data),
          f"a file on both sides: nothing moves, the choice stays: {text}")
    (run_folder / "kz1hd_pc.ini").unlink()
    ok, text = launch.move_data(tmp, "portable", env)
    check(ok and (run_folder / "kz1hd_pc.ini").read_text() == "mine"
          and launch.data_dir(tmp, str(run_folder), env) == str(run_folder), f"back to the install folder: {text}")
    check(launch.migrate(run_folder, run_folder) == [], "portable: nothing moves")
iss_text = (ROOT / "installer" / "vekta.iss").read_text()
for v in ("1", "0"):
    check(re.search(rf'Filename: "{{app}}\\{launch.INSTALL_INI}"; Section: "install"; Key: "portable"; '
                    rf'String: "{v}"', iss_text), f"the setup writes portable={v} in {launch.INSTALL_INI}")

# The Start menu's entries run the launcher with options launch.py takes
import support  # noqa: E402
for opt in re.findall(r'Filename: "\{app\}\\\{#LauncherExe\}"; Parameters: "([^"]+)"', iss_text):
    check(f'"{opt}"' in (ROOT / "tools/release/launch.py").read_text(), f"launch.py takes {opt}")
check(len(re.findall(r'Parameters: "--', iss_text)) == 3, "three entries: repair, saves folder, support package")

# --repair: the install's files against manifest.json, then firstrun.py; its message says how it went
import hashlib  # noqa: E402
with tempfile.TemporaryDirectory() as tmp:
    t = pathlib.Path(tmp)
    (t / "a.txt").write_text("a")
    (t / "zlib").mkdir()
    (t / "zlib" / "zconf.h.included").write_text("z")
    files = [{"path": "a.txt", "size": 1, "sha256": hashlib.sha256(b"a").hexdigest()},
             {"path": "zlib/zconf.h", "size": 1, "sha256": hashlib.sha256(b"z").hexdigest()}]
    (t / "manifest.json").write_text(json.dumps({"files": files}))
    check(launch.verify_install(tmp) == (2, []), "intact, and a file CMake renamed counts as there")
    (t / "a.txt").write_text("b")
    n, bad = launch.verify_install(tmp)
    check(bad == ["a.txt (changed)"], f"a changed file is named: {bad}")
    said, asked, ran = [], [], []
    old = launch.notify, launch.ask
    launch.notify = lambda text, error=True: said.append((text, error))
    launch.ask = lambda text: asked.append(text) or True
    try:
        check(launch.repair(tmp, run=lambda *a, **k: ran.append(a)) == 1 and not ran and "setup program again" in
              said[-1][0], "a damaged install is not rebuilt")
        (t / "a.txt").write_text("a")

        class Done:
            def __init__(self, rc, lines):
                self.rc, self.lines = rc, lines

            def __call__(self, argv, **k):
                ran.append(argv)
                st = argv[argv.index("--status-file") + 1]
                pathlib.Path(st).write_text("LOG x\n" + "\n".join(self.lines) + "\n")
                return subprocess.CompletedProcess(argv, self.rc)
        check(launch.repair(tmp, run=Done(0, ["RESULT ok=1 step=- elapsed=3"])) == 0 and "Verified" in said[-1][0] and
              "--bar" in ran[-1] and ran[-1][1].endswith("firstrun.py"), f"a rebuild that passes: {said[-1]}")
        check(launch.repair(tmp, run=Done(1, ["RESULT ok=0 step=check", "REASON EBOOT.elf: DIFFERENT"])) == 1 and
              "EBOOT.elf: DIFFERENT" in said[-1][0], f"the reason a rebuild stopped: {said[-1]}")
    finally:
        launch.notify, launch.ask = old

# The support package: logs and settings, the home folder taken out, never saves or game files
with tempfile.TemporaryDirectory() as tmp:
    t = pathlib.Path(tmp)
    root, data, out = t / "app", t / "data", t / "out"
    (root / "work" / "logs").mkdir(parents=True)
    (data / "gamedata").mkdir(parents=True)
    (root / "work" / "play.log").write_text("using device 0: NVIDIA GeForce RTX 3070 Ti\nD:\\Profiles\\player\\x\n")
    for i in range(3):
        (root / "work" / "logs" / f"firstrun-2026110{i}-000000.log").write_text(f"run {i}\n")
    (root / "manifest.json").write_text(json.dumps({"version": "9.9.9", "commit": "abc", "patchset": "p"}))
    (data / "kz1hd_pc.ini").write_text("fov=90\n")
    (data / "gamedata" / "SAVE.DAT").write_text("save")
    (root / "work" / "paths.env").write_text("KZ_GAME=secret\n")

    def red(s):
        return s.replace("D:\\Profiles\\player", "~")
    dest, skipped = support.build(str(root), str(data), str(out), red, "20261102-000000", system=lambda: ({}, []))
    import zipfile  # noqa: E402
    with zipfile.ZipFile(dest) as z:
        names = sorted(z.namelist())
        body = {n: z.read(n).decode() for n in names}
    check(names == ["facts.txt", "kz1hd_pc.ini", "logs/firstrun-20261101-000000.log",
                    "logs/firstrun-20261102-000000.log", "play.log"], f"the files: {names}")
    check("~\\x" in body["play.log"] and "player" not in "".join(body.values()), "the user folder is taken out")
    check("Port version: 9.9.9" in body["facts.txt"] and "GPU: NVIDIA GeForce RTX 3070 Ti" in body["facts.txt"],
          f"facts: {body['facts.txt']}")
    check(dest.endswith("project-vekta-support-20261102-000000.zip"), dest)
    check(support.refused("EBOOT.elf") and support.refused("x.psarc") and support.refused("SAVE.DAT") and
          not support.refused("play.log"), "only text names, never game files")
    texts = {"big.log": "line\n" * 5000, "small.ini": "a=1\n"}
    trimmed = support.trim(texts, 2000)
    check(trimmed == ["big.log"] and sum(len(v) for v in texts.values()) <= 2000 and
          texts["big.log"].startswith(support.MARKER), "the oldest lines of the largest log go first")
    check(support.build(str(t / "none"), str(t / "none"), str(out), red, "x", system=lambda: ({}, [])) == ("", []),
          "nothing to collect")

# Stage 4: the uninstaller's saves folder is launch.py's; an install over an earlier one replaces only the payload's
# own folders (never the build, the game folder, the logs or the player's choices)
check("{userappdata}\\" + launch.SAVE_FOLDER + "'" in iss_text, "the uninstaller asks about launch.py's saves folder")
gone = re.findall(r'Type: filesandordirs; Name: "\{app\}\\([^"]+)"', iss_text.split("[InstallDelete]")[1].split("[")[0])
roots = {d.split("/")[0] if not d.startswith("work/") else "/".join(d.split("/")[:2]) for _, d, _, _ in ap.RULES}
roots |= {"work/toolchain-cache"}
check(gone and all(g.replace("\\", "/") in roots for g in gone), f"[InstallDelete] only the payload's folders: {gone}")
for kept in ("work\\vfs", "work\\lift", "work\\build-win", "work\\logs", "vekta-install.ini"):
    check(kept not in gone, f"an install over it keeps {kept}")
check("function PrepareToInstall" in iss_text and "InstallDirProblem(ExpandConstant('{app}'))" in iss_text,
      "a silent install with a bad /DIR= is refused too")

# The stand-ins release.yml installs with: the right kinds and sizes, refused only by their SHA-256
with tempfile.TemporaryDirectory() as tmp:
    r = subprocess.run([sys.executable, str(ROOT / "tools/release/fake_game_files.py"), tmp], capture_output=True,
                       text=True)
    sw = dict(line[1:].split("=", 1) for line in r.stdout.split())
    check(r.returncode == 0 and set(sw) == {"GAME", "EBOOT", "PSARC"}, f"three switches: {sw}")
    env = dict(os.environ, KZ_GAME=sw["GAME"], KZ_EBOOT=sw["EBOOT"], KZ_PSARC=sw["PSARC"])
    q = subprocess.run([sys.executable, str(ROOT / "tools/check-game-files.py"), "--quick"], capture_output=True,
                       text=True, env=env)
    for label in ("PARAM.SFO", "EBOOT.elf"):
        check(f"DIFFERENT {label}" in q.stdout, f"{label}: the right kind and size, another hash: {q.stdout}")
    check("ok       data_ps3.psarc" in q.stdout and q.returncode == 1, "the archive passes --quick; the check fails")
    # Without a decrypted archive the game folder's .edat is not taken (patch 4023): the check names RPCS3's route
    usr = os.path.join(sw["GAME"], "USRDIR")
    os.makedirs(usr, exist_ok=True)
    with open(os.path.join(usr, "data_ps3.psarc.edat"), "wb") as f:
        f.write(b"NPD\0")
    q = subprocess.run([sys.executable, str(ROOT / "tools/check-game-files.py"), "--quick"], capture_output=True,
                       text=True, env=dict(env, KZ_PSARC=os.path.join(tmp, "none.psarc")))
    check("MISSING  data_ps3.psarc (required)" in q.stdout and "only the encrypted data_ps3.psarc.edat" in q.stdout
          and "found by itself" in q.stdout and "ok       data_ps3.psarc.edat" not in q.stdout,
          f"no archive: the decrypted one is required, the game's .edat named with the RPCS3 route: {q.stdout}")

# The CPU question before the first page: the launcher (a dontcopy entry, first in [Files] so unpacking it reads
# nothing before it) runs --cpu-check in InitializeSetup against the level tools/kzbuild.py builds for by default
iss_text = (ROOT / "installer" / "vekta.iss").read_text()
files = iss_text.split("[Files]", 1)[1].split("\n[", 1)[0]
first = next(ln for ln in files.splitlines() if ln.startswith("Source:"))
check(first.startswith('Source: "{#Payload}\\{#LauncherExe}"') and "dontcopy" in first,
      f"the launcher is the first [Files] entry, dontcopy: {first}")
check(re.search(r"function InitializeSetup: Boolean;.*?ExtractTemporaryFile\('\{#LauncherExe\}'\).*?'--cpu-check'.*?"
                r"\(Level < \{#CpuLevel\}\)", iss_text, re.S) is not None,
      "InitializeSetup extracts the launcher and compares its --cpu-check level with CpuLevel")
sys.path.insert(0, str(ROOT / "tools"))
import kzbuild  # noqa: E402
m = re.search(r'#define CpuLevel "(\d)"', iss_text)
check(m is not None and int(m.group(1)) == kzbuild.cpu_required(kzbuild.march({})),
      f"the setup's CpuLevel is the level of tools/kzbuild.py's default KZ_MARCH: {m and m.group(1)}")
lc = (ROOT / "installer" / "launcher" / "launcher.c").read_text()
check('#include "../../port/kz1hd/cpu_level.h"' in lc and 'L"--cpu-check"' in lc and "return kz_cpu_level();" in lc,
      "the launcher's --cpu-check exits with port/kz1hd/cpu_level.h's level")

# Quote: one argument for the Microsoft C runtime's command-line rules (the bundled Python's argv). A backslash
# before the closing quote escapes it, so the trailing backslashes are doubled: a drive's root (E:\) as the answer
# or the install folder broke the whole line (review M4). The Pascal is checked statement for statement against this
# mirror, and the mirror against the C runtime's rules.
QUOTE_PAS = """function Quote(S: String): String;
var
  I: Integer;
begin
  I := Length(S);
  while (I > 0) and (S[I] = '\\') do begin
    S := S + '\\';
    I := I - 1;
  end;
  Result := '"' + S + '"';
end;"""


def quote(s):
    i = len(s)
    while i > 0 and s[i - 1] == "\\":
        s += "\\"
        i -= 1
    return '"' + s + '"'


def crt_argv(line):
    """The Microsoft C runtime's split of a command line (2008 and later rules), as Python's argv gets it."""
    args, cur, quoted, have, i = [], [], False, False, 0
    while i < len(line):
        c = line[i]
        if c == "\\":
            n = 0
            while i < len(line) and line[i] == "\\":
                n, i = n + 1, i + 1
            if i < len(line) and line[i] == '"':
                cur.append("\\" * (n // 2))
                if n % 2:
                    cur.append('"')
                    i += 1
            else:
                cur.append("\\" * n)
            have = True
            continue
        if c == '"':
            if quoted and line[i + 1:i + 2] == '"':
                cur.append('"')
                i += 2
                continue
            quoted, have = not quoted, True
        elif c in " \t" and not quoted:
            if have:
                args.append("".join(cur))
            cur, have = [], False
        else:
            cur.append(c)
            have = True
        i += 1
    if have:
        args.append("".join(cur))
    return args


iss_lf = iss.decode().replace("\r\n", "\n")
check(QUOTE_PAS in iss_lf, "vekta.iss's Quote is the one this test mirrors (trailing backslashes doubled)")
for path in ("E:\\", "C:\\Games\\Killzone HD\\", "D:\\a b", "C:\\x\\\\", "F:\\Killzone HD.iso", ""):
    line = quote("C:\\T\\rp\\oneq.py") + " check " + quote(path) + " --root " + quote("E:\\") + " --out " + \
        quote("C:\\T\\answer.txt")
    want = ["C:\\T\\rp\\oneq.py", "check", path, "--root", "E:\\", "--out", "C:\\T\\answer.txt"]
    check(crt_argv(line) == want, f"Quote: {path!r} comes back whole: {crt_argv(line)}")
check(crt_argv('"E:\\" --out "x"') != ["E:\\", "--out", "x"], "without the doubling a drive's root breaks the line")

# Pascal Script needs a routine declared (or declared `forward`) before its first use; the compile on Windows is the
# only other check (#202: GameProblem called HasIso, defined further down, and ISCC stopped)
iss_text = iss.decode()
code = iss_text[iss_text.index("[Code]"):]
code = re.sub(r"//.*", "", re.sub(r"'[^']*'", "''", re.sub(r"\{[^}]*\}", "", code)))
first_decl = {}
for m in re.finditer(r"(?m)^(?:function|procedure)\s+(\w+)", code):
    first_decl.setdefault(m.group(1), m.start())
used_early = [n for n, at in first_decl.items()
              if (u := re.search(r"\b%s\b" % n, code)) and u.start() < at]
check(not used_early, f"vekta.iss: each routine is declared before it is used: {used_early}")

print("test_setup:", "FAIL" if fails else "ok")
sys.exit(1 if fails else 0)

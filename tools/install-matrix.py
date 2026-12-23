#!/usr/bin/env python3
"""The install matrix: before each release, every copy form the port accepts goes through a clean install of the
release candidate, in Linux containers and (with --windows) a Windows virtual machine, up to the end of the compile
(the machines have no GPU: the game is not started). docs/RELEASE-CRITERIA.md makes its result a gate.

    tools/install-matrix.py --config FILE [--windows] [--only ID,...] [--images IMAGE,...] [--out DIR] [--dry-run]
    tools/install-matrix.py --example-config     (prints a config to start from)

Each scenario is a copy form (SCENARIOS) and a place: a fresh container per Linux image (podman, else docker), or the
Windows VM. There the release is unpacked into a folder with a space and an accent (HOSTILE; on Windows on
another drive than C:), the PC exam runs (tools/release/precheck.py), then the doors' one question as every door asks
it (tools/release/oneq.py find, and oneq.py check on the copy, as the setup's page and the launcher's first start
run them: DOOR_CHECKS), then firstrun.py with the copy's options (--copy PATH [--rap FILE], --rpcs3 DIR, or the
decrypted files) and --jobs 4 (KZ_JOBS=4). The work folder's install-record.jsonl (tools/release/install_record.py),
the first-run logs, the exam and the doors' answers come back into OUT/<scenario>/<place>/. A scenario passes when
the doors took the copy (find answered result=ok; check answered result=ok and block=0) and the record shows the
compile step done; anything else fails, with the record's line (the step it stopped at and the exit code) or the
doors' answer. An install that ended with no RESULT line, or left no record, fails as "silent", which the release
gate never accepts.

Machine rules (AGENTS.md, "One game and one heavy build at a time"): each scenario holds the build lock (flock) while
it runs, one at a time; KZ_JOBS=4. The lock is the main checkout's work/build.lock (the one every build on the
machine holds, also when this runs from a git worktree), or --lock FILE (the config's "lock"). The Windows VM is off
by default: only --windows starts it (after its snapshot is reverted, when the config names one), and it is shut
down when its scenarios end, failed or not, also when this run is stopped (SIGTERM, SIGHUP, Ctrl+C): the config's
"state" command must then say it is off ("off_text") within "stop_wait" seconds, else "force_stop" turns it off,
and a VM that still runs is an error. --dry-run prints every command, lock and VM step in order and runs none of
them.

The config (JSON, kept outside the repository: it names where the maintainer's own copies are):
  linux_release    the Linux folder's .tar.xz;  windows_release: the Windows .zip (copied into the VM)
  images           container images (default ubuntu:22.04); engine: podman or docker (default: whichever is there)
  copies           {scenario id: {"path": PATH, "rap": FILE}}: on the host for Linux; windows_copies: the same on
                   the VM (its own paths); a scenario with no copy configured is "not run", and the gate needs none
  windows          {"ssh": "user@host", "start": [argv], "stop": [argv], "revert": [argv] or null,
                   "state": [argv] (prints the VM's state), "off_text": "shut off", "force_stop": [argv],
                   "stop_wait": seconds, "boot_wait": seconds, "drive": "D:", "stage": "C:\\\\matrix"}
  lock             the build lock to hold (default: the main checkout's work/build.lock; --lock wins)
Exit 0 when every configured scenario passed and none is missing, 1 when one failed, 3 when one was not run, 2 for
bad arguments. Standard library only; Linux host (fcntl).
"""
import argparse
import base64
import datetime
import json
import os
import shlex
import shutil
import signal
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "tools", "release"))
import install_record  # noqa: E402

JOBS = 4
HOSTILE = "Vekta A\u00e7\u00e3o"   # a space and two letters outside ASCII
# The copy forms the port accepts (the plan's table of copy forms; tools/release/intake.py tells them apart) and
# the first-run options each is given. {copy} and {rap}: where the copy and its licence are, in the place it runs.
SCENARIOS = [
    ("installed-store-us", "the US PlayStation Store game installed in the player's RPCS3", "--rpcs3 {copy}"),
    ("installed-store-eu", "the European PlayStation Store game installed in the player's RPCS3", "--rpcs3 {copy}"),
    ("installed-trilogy", "the Trilogy disc's package installed in the player's RPCS3", "--rpcs3 {copy}"),
    ("disc-trilogy-us", "the US Killzone Trilogy disc's folder (PS3_EXTRA)", "--copy {copy}"),
    ("disc-eu", "the European disc's folder (BCES-01743, PS3_GAME)", "--copy {copy}"),
    ("iso-us", "a decrypted .iso of the US disc", "--copy {copy}"),
    ("iso-eu", "a decrypted .iso of the European disc", "--copy {copy}"),
    ("pkg-store-us", "the US PlayStation Store .pkg with its .rap", "--copy {copy} --rap {rap}"),
    ("pkg-store-eu", "the European PlayStation Store .pkg with its .rap", "--copy {copy} --rap {rap}"),
    ("installed-copy", "an installed game folder copied out of RPCS3 or a PS3", "--copy {copy}"),
    ("rpcs3-listed", "a disc folder listed in the player's RPCS3 (games.yml)", "--rpcs3 {copy}"),
    ("decrypted", "decrypted files (Advanced): the game folder, EBOOT.elf, data_ps3.psarc",
     "--game {copy}/game --eboot {copy}/EBOOT.elf --psarc {copy}/data_ps3.psarc"),
]
IDS = [s[0] for s in SCENARIOS]
# What each door runs before the install (tools/release/oneq.py): the search, then the check of the copy (the
# confirmation the player sees). Their answers come back as find.txt and check.txt (oneq.py --out: UTF-8 key=value
# lines). An RPCS3 folder (--rpcs3 scenarios) is also given to the search, as "Advanced: my RPCS3 is in another
# place" does; the decrypted files are checked as the setup's Advanced does (--decrypted on the game folder).
DOOR_FILES = ("find.txt", "check.txt")
PREPARE = {"apt": "apt-get update -qq && apt-get install -y -qq python3 xz-utils ca-certificates >/dev/null",
           "dnf": "dnf install -y -q python3 xz ca-certificates >/dev/null",
           "pacman": "pacman -Sy --noconfirm --quiet python xz >/dev/null"}
EXAMPLE = {
    "linux_release": "/path/to/project-vekta-X.Y.Z-linux.tar.xz",
    "windows_release": "/path/to/project-vekta-X.Y.Z-windows.zip",
    "images": ["ubuntu:22.04", "debian:12"],
    "engine": "podman",
    "copies": {"disc-trilogy-us": {"path": "/path/to/KILLZONE_TRILOGY"},
               "pkg-store-eu": {"path": "/path/to/EP9000-NPEA00418_00-GKILLZONE1000001.pkg",
                                "rap": "/path/to/EP9000-NPEA00418_00-GKILLZONE1000001.rap"}},
    "windows_copies": {"disc-trilogy-us": {"path": "E:\\copies\\KILLZONE_TRILOGY"}},
    "windows": {"ssh": "player@windows-vm", "start": ["virsh", "start", "win11"],
                "stop": ["virsh", "shutdown", "win11"], "revert": ["virsh", "snapshot-revert", "win11", "clean"],
                "state": ["virsh", "domstate", "win11"], "off_text": "shut off", "force_stop": ["virsh", "destroy", "win11"],
                "stop_wait": 180, "boot_wait": 600, "drive": "D:", "stage": "C:\\matrix"},
}


def manager(image):
    i = image.lower()
    if any(x in i for x in ("fedora", "rocky", "alma", "centos")):
        return "dnf"
    if "arch" in i or "steamos" in i:
        return "pacman"
    return "apt"


def options(template, copy, rap, sep="/"):
    """The first-run options for a scenario, as a list (each path one argument)."""
    out = []
    for tok in template.split():
        if "{copy}" in tok:
            out.append(tok.replace("{copy}", copy).replace("/", sep) if sep != "/" else tok.replace("{copy}", copy))
        elif "{rap}" in tok:
            out.append(rap or "")
        else:
            out.append(tok)
    return out


def door_args(args):
    """(find's options, check's options) for a scenario's first-run options: oneq.py as the doors run it."""
    if args[:1] == ["--rpcs3"]:
        return ["--hint", args[1]], [args[1]]
    if args[:1] == ["--game"]:
        return [], [args[1], "--decrypted"]
    check = [args[args.index("--copy") + 1]]
    if "--rap" in args:
        check += ["--rap", args[args.index("--rap") + 1]]
    return [], check


def default_lock(root=ROOT, run=subprocess.run):
    """The main checkout's work/build.lock: the git common folder's checkout, so that a worktree holds the same lock
    as every other build on the machine; this tree's own when git cannot say."""
    try:
        r = run(["git", "-C", root, "rev-parse", "--path-format=absolute", "--git-common-dir"], capture_output=True,
                text=True)
        common = r.stdout.strip() if r.returncode == 0 else ""
    except OSError:
        common = ""
    main = os.path.dirname(common) if common and os.path.basename(common) == ".git" else root
    return os.path.join(main, "work", "build.lock")


def linux_script(image, args):
    """The shell script a fresh container runs: unpack into the hostile folder, the exam, the first run."""
    home = f"/opt/{HOSTILE}"
    run = " ".join(shlex.quote(a) for a in args)
    finds, checks = door_args(args)
    return "\n".join([
        "set -u",
        PREPARE[manager(image)],
        f'mkdir -p "{home}" && tar -xf /release.tar.xz -C "{home}" --strip-components=1',
        f'cd "{home}"',
        "trap 'cp -r work/logs /results/ 2>/dev/null; cp work/install-record.jsonl /results/ 2>/dev/null' EXIT",
        "python3 tools/release/precheck.py --root \"$PWD\" > /results/precheck.txt 2>&1",
        " ".join(["python3 tools/release/oneq.py find", *map(shlex.quote, finds),
                  "--out /results/find.txt > /results/find.out 2>&1"]),
        " ".join(["python3 tools/release/oneq.py check", *map(shlex.quote, checks),
                  "--root \"$PWD\" --out /results/check.txt > /results/check.out 2>&1"]),
        f"KZ_LINUX_TOOLCHAIN=pinned KZ_STARTED_BY=matrix KZ_JOBS={JOBS} python3 tools/release/firstrun.py "
        f"--root \"$PWD\" --jobs {JOBS} {run} > /results/firstrun.out 2>&1",
        "echo \"firstrun exit $?\" >> /results/firstrun.out",
    ])


def linux_command(engine, image, release, copy, rap, template, results):
    """(argv) of one Linux scenario: a fresh container, the release, the copy and the licence read-only."""
    mounts = ["-v", f"{release}:/release.tar.xz:ro", "-v", f"{results}:/results"]
    cin = f"/copy/{os.path.basename(copy.rstrip('/'))}"
    mounts += ["-v", f"{copy}:{cin}:ro"]
    rin = None
    if rap:
        rin = f"/rap/{os.path.basename(rap)}"
        mounts += ["-v", f"{rap}:{rin}:ro"]
    return [engine, "run", "--rm", "-e", f"KZ_JOBS={JOBS}", *mounts, image, "sh", "-c",
            linux_script(image, options(template, cin, rin))]


def ps_encoded(script):
    """powershell -EncodedCommand's argument: the script in UTF-16LE, base64 (the accent survives ssh)."""
    return base64.b64encode(script.encode("utf-16-le")).decode("ascii")


def windows_script(win, sid, args):
    drive, stage = win.get("drive", "D:"), win.get("stage", "C:\\matrix")
    d = f"{drive}\\{HOSTILE}\\{sid}"
    q = lambda s: "'" + s.replace("'", "''") + "'"  # noqa: E731  (a PowerShell literal)
    argl = ", ".join(q(a) for a in args)
    finds, checks = door_args(args)
    return "\n".join([
        "$ErrorActionPreference = 'Continue'",
        f"$d = {q(d)}; $out = {q(stage + chr(92) + 'results' + chr(92) + sid)}",
        "Remove-Item -Recurse -Force $d, $out -ErrorAction SilentlyContinue",
        "New-Item -ItemType Directory -Force $d, $out | Out-Null",
        f"Expand-Archive -Path {q(stage + chr(92) + 'release.zip')} -DestinationPath $d",
        "$r = (Get-ChildItem $d -Directory | Select-Object -First 1).FullName",
        "$py = Join-Path $r 'work\\toolchain-cache\\python\\python.exe'",
        "& $py (Join-Path $r 'tools\\release\\precheck.py') --root $r *> (Join-Path $out 'precheck.txt')",
        f"& $py (Join-Path $r 'tools\\release\\oneq.py') find @({', '.join(q(a) for a in finds)}) --out "
        "(Join-Path $out 'find.txt') *> (Join-Path $out 'find.out')",
        f"& $py (Join-Path $r 'tools\\release\\oneq.py') check @({', '.join(q(a) for a in checks)}) --root $r --out "
        "(Join-Path $out 'check.txt') *> (Join-Path $out 'check.out')",
        f"$env:KZ_JOBS = '{JOBS}'; $env:KZ_STARTED_BY = 'matrix'",
        f"& $py (Join-Path $r 'tools\\release\\firstrun.py') --root $r --jobs {JOBS} @({argl}) *> "
        "(Join-Path $out 'firstrun.out')",
        "\"firstrun exit $LASTEXITCODE\" | Add-Content (Join-Path $out 'firstrun.out')",
        "Copy-Item (Join-Path $r 'work\\install-record.jsonl') $out -ErrorAction SilentlyContinue",
        "Copy-Item -Recurse (Join-Path $r 'work\\logs') $out -ErrorAction SilentlyContinue",
        "Remove-Item -Recurse -Force $d -ErrorAction SilentlyContinue",
    ])


def answer(path):
    """oneq.py's key=value lines (--out: UTF-8, with a BOM on Windows) as a dict; None when the file is not there."""
    try:
        with open(path, encoding="utf-8-sig", errors="replace") as f:
            return dict(ln.rstrip("\r\n").split("=", 1) for ln in f if "=" in ln)
    except OSError:
        return None


def door_problem(results_dir):
    """'' when the doors took the copy (find: result=ok; check: result=ok and block=0), else what they said."""
    found, checked = (answer(os.path.join(results_dir, n)) for n in DOOR_FILES)
    if found is None or found.get("result") != "ok":
        return "the doors' search (oneq.py find) did not answer result=ok"
    if checked is None:
        return "the doors' check (oneq.py check) gave no answer"
    if checked.get("result") != "ok" or checked.get("block") != "0":
        said = ", ".join(f"{k}={checked[k]}" for k in ("result", "block", "code", "kind") if k in checked)
        return f"the doors' check (oneq.py check) did not take the copy ({said})"
    return ""


def verdict(results_dir):
    """(pass|fail|silent, one line) from what came back: the doors' answers and the install record."""
    door = door_problem(results_dir)
    status, line = build_verdict(results_dir)
    if door and status == "pass":
        return "fail", door
    return status, f"{line}; {door}" if door else line


def build_verdict(results_dir):
    """(pass|fail|silent, one line) from the install record and the first run's output."""
    entries = install_record.read(results_dir)
    out = ""
    try:
        with open(os.path.join(results_dir, "firstrun.out"), encoding="utf-8", errors="replace") as f:
            out = f.read()
    except OSError:
        pass
    if not entries:
        return "silent", "no install record came back"
    run = install_record.runs(entries)[-1]
    line = install_record.describe(run)
    if any(n == "compile" for n, _ in run["steps"]):
        return "pass", line
    if "RESULT ok=0" not in out and "\nREASON " not in out and not run["ended"]:
        return "silent", line
    return "fail", line


class Matrix:
    def __init__(self, cfg, out, dry=False, run=subprocess.run, say=print, lock_path=None, sleep=time.sleep):
        self.cfg, self.out, self.dry, self._run, self.say, self.sleep = cfg, out, dry, run, say, sleep
        self.lock_path = lock_path or cfg.get("lock") or default_lock()
        self.rows = []

    def run(self, argv, **kw):
        self.say("$ " + " ".join(shlex.quote(a) for a in argv))
        if self.dry:
            return subprocess.CompletedProcess(argv, 0)
        return self._run(argv, **kw)

    def locked(self, what, fn):
        """fn() while this tree's work/build.lock is held (flock), so no other build runs beside it."""
        self.say(f"lock {self.lock_path}: {what}")
        if self.dry:
            return fn()
        import fcntl
        os.makedirs(os.path.dirname(self.lock_path), exist_ok=True)
        with open(self.lock_path, "a") as f:
            fcntl.flock(f, fcntl.LOCK_EX)
            try:
                return fn()
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)

    def record(self, sid, place, results):
        status, line = ("planned", "dry run") if self.dry else verdict(results)
        self.rows.append((sid, place, status, line))
        self.say(f"{sid} on {place}: {status}: {line}")

    def linux(self, ids, images):
        engine = self.cfg.get("engine") or shutil.which("podman") and "podman" or "docker"
        copies = self.cfg.get("copies", {})
        for sid in ids:
            c = copies.get(sid)
            for image in images:
                place = f"linux {image}"
                if not c:
                    self.rows.append((sid, place, "not run", "no copy configured"))
                    continue
                results = os.path.join(self.out, sid, image.replace("/", "_").replace(":", "_"))
                if not self.dry:
                    os.makedirs(results, exist_ok=True)
                tpl = dict((s[0], s[2]) for s in SCENARIOS)[sid]
                argv = linux_command(engine, image, self.cfg["linux_release"], c["path"], c.get("rap"), tpl, results)
                self.locked(f"{sid} on {place}", lambda a=argv: self.run(a))
                self.record(sid, place, results)

    def ssh(self, win, argv_or_script, script=False):
        host = win["ssh"]
        if script:
            self.say("# the PowerShell script below, sent encoded:\n" +
                     "\n".join("#   " + ln for ln in argv_or_script.splitlines()))
            return self.run(["ssh", host, "powershell", "-NoProfile", "-EncodedCommand", ps_encoded(argv_or_script)])
        return self.run(["ssh", host, *argv_or_script])

    def windows(self, ids):
        win = self.cfg.get("windows")
        if not win:
            raise SystemExit("install-matrix: --windows needs a \"windows\" section in the config")
        copies = self.cfg.get("windows_copies", {})
        todo = [sid for sid in ids if copies.get(sid)]
        for sid in ids:
            if not copies.get(sid):
                self.rows.append((sid, "windows", "not run", "no copy configured on the VM"))
        if not todo:
            return
        if win.get("revert"):
            self.run(list(win["revert"]))
        self.say("windows VM: start (it is shut down after its scenarios)")
        self.run(list(win["start"]))
        try:
            self.wait_ssh(win)
            stage = win.get("stage", "C:\\matrix")
            self.ssh(win, f"New-Item -ItemType Directory -Force '{stage}' | Out-Null", script=True)
            self.run(["scp", self.cfg["windows_release"], f"{win['ssh']}:{stage}\\release.zip"])
            for sid in todo:
                c = copies[sid]
                tpl = dict((s[0], s[2]) for s in SCENARIOS)[sid]
                args = options(tpl, c["path"], c.get("rap"), sep="\\")
                results = os.path.join(self.out, sid, "windows")
                if not self.dry:
                    os.makedirs(results, exist_ok=True)

                def one(sid=sid, args=args, results=results):
                    self.ssh(win, windows_script(win, sid, args), script=True)
                    self.run(["scp", "-r", f"{win['ssh']}:{stage}\\results\\{sid}\\*", results])
                self.locked(f"{sid} on windows", one)
                self.record(sid, "windows", results)
        finally:
            self.stop_vm(win)

    def vm_off(self, win):
        r = self._run(list(win["state"]), capture_output=True, text=True)
        return win.get("off_text", "shut off").lower() in (r.stdout or "").lower()

    def stop_vm(self, win):
        """Shut the VM down and see it off: its state command must say so within stop_wait seconds, else force_stop
        turns it off; a VM still running after that raises (the run must not end with it on)."""
        self.say("windows VM: shut down")
        self.run(list(win["stop"]))
        if not win.get("state"):
            self.say("windows VM: off not verified (no \"state\" command in the config)")
            return
        wait = float(win.get("stop_wait", 180))
        if self.dry:
            self.say(f"wait until {' '.join(win['state'])} says {win.get('off_text', 'shut off')!r} (up to {wait:.0f} s), "
                     f"else $ {' '.join(win.get('force_stop') or ['(no force_stop)'])}")
            return
        for forced in (False, True):
            for _ in range(int((wait if not forced else 60) // 5) + 1):   # polls 5 s apart
                if self.vm_off(win):
                    self.say("windows VM: off" + (" (forced)" if forced else ""))
                    return
                self.sleep(5)
            if forced or not win.get("force_stop"):
                break
            self.say(f"windows VM: still on after {wait:.0f} s: forced off")
            self.run(list(win["force_stop"]))
        raise RuntimeError("the Windows VM is still on after its shutdown: turn it off by hand")

    def wait_ssh(self, win):
        if self.dry:
            self.say(f"wait for ssh {win['ssh']} (up to {win.get('boot_wait', 600)} s)")
            return
        end = time.monotonic() + float(win.get("boot_wait", 600))
        while time.monotonic() < end:
            if self._run(["ssh", "-o", "ConnectTimeout=5", "-o", "BatchMode=yes", win["ssh"], "exit"]).returncode == 0:
                return
            self.sleep(10)
        raise RuntimeError(f"the Windows VM did not answer on ssh within {win.get('boot_wait', 600)} s")

    def summary(self):
        lines = ["| scenario | place | result | install record |", "|---|---|---|---|"]
        lines += [f"| {s} | {p} | {r} | {ln} |" for s, p, r, ln in self.rows]
        return "\n".join(lines) + "\n"


def on_signals():
    """SIGTERM and SIGHUP end the run as Ctrl+C does: by an exception, so that every finally runs (the VM's shut
    down above all), instead of the process ending where it is."""
    def stop(signum, _frame):
        raise KeyboardInterrupt(f"signal {signum}")
    for name in ("SIGTERM", "SIGHUP"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), stop)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--config", help="the matrix config (JSON; --example-config prints one)")
    ap.add_argument("--example-config", action="store_true")
    ap.add_argument("--windows", action="store_true", help="also the Windows VM (off by default; started and shut "
                                                            "down by this run)")
    ap.add_argument("--only", help="comma-separated scenario ids: " + ",".join(IDS))
    ap.add_argument("--images", help="comma-separated container images (default: the config's, else ubuntu:22.04)")
    ap.add_argument("--out", help="results folder (default work/install-matrix/<time>)")
    ap.add_argument("--dry-run", action="store_true", help="print the plan; run, start and lock nothing")
    ap.add_argument("--lock", help="the build lock to hold (default: the main checkout's work/build.lock)")
    a = ap.parse_args(argv)
    if a.example_config:
        print(json.dumps(EXAMPLE, indent=2, ensure_ascii=False))
        return 0
    if not a.config:
        print("install-matrix: --config FILE is needed (--example-config prints one)", file=sys.stderr)
        return 2
    with open(a.config, encoding="utf-8") as f:
        cfg = json.load(f)
    ids = [x for x in (a.only or "").split(",") if x] or IDS
    bad = [x for x in ids if x not in IDS]
    if bad:
        print(f"install-matrix: unknown scenario {', '.join(bad)} (known: {', '.join(IDS)})", file=sys.stderr)
        return 2
    images = [x for x in (a.images or "").split(",") if x] or cfg.get("images") or ["ubuntu:22.04"]
    out = a.out or os.path.join(ROOT, "work", "install-matrix", datetime.datetime.now().strftime("%Y%m%d-%H%M%S"))
    m = Matrix(cfg, out, dry=a.dry_run, lock_path=a.lock)
    on_signals()
    print(f"install matrix{' (dry run)' if a.dry_run else ''}: {len(ids)} scenario(s), images {', '.join(images)}, "
          f"Windows VM {'on' if a.windows else 'off'}, KZ_JOBS={JOBS}, results in {out}")
    m.linux(ids, images)
    if a.windows:
        m.windows(ids)
    text = m.summary()
    print(text)
    if not a.dry_run:
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "summary.md"), "w", encoding="utf-8") as f:
            f.write(text)
    states = {r for _, _, r, _ in m.rows}
    if states & {"fail", "silent"}:
        return 1
    if "not run" in states:
        return 3
    return 0


if __name__ == "__main__":
    sys.exit(main())

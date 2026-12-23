#!/usr/bin/env python3
"""The local install record: one JSON line per step of each install in work/install-record.jsonl, so that a support
package says at which step an install stopped, even one the player gave up on (the plan's decision 3, 2026-12-16).

    tools/release/install_record.py [--work DIR] [--all]     the last install (--all: every one kept), in words

What a line holds, and nothing else: the time (UTC, to the second), a random id per run, the event (start: a step
began; done: it ended, with its seconds; fail: its command failed, with its exit code; end: the run ended, ok or not,
with the step it stopped at, its seconds and the exit code), the step's name, the entry door (KZ_STARTED_BY, else
how the folder was installed: setup, zip, recomplauncher, quiver, source), the copy kind, the edition, the port's
version and the system (windows or linux). Every text value must be a short word (WORD below), so a path, a user
name or a PC name can never be written: anything else is written as "other". The file keeps the newest KEEP lines.
Nothing is sent anywhere: tools/release/support.py puts it in the support package, which the player attaches if
they want, and tools/triage.py reads it there.

firstrun.py's Runner calls note() where a step starts and ends (Runner.note). The copy kind comes from context()
when the caller set it (tools/release/intake.py's kind), else from firstrun.py's options: --copy (copy), --disc
(disc), --rpcs3 (installed), --game/--eboot/--psarc (decrypted), none (saved: the last run's paths). The edition is
the game folder's PARAM.SFO title (tools/edition_map.py). Standard library only, Python 3.8+; never raises from
note(): a record that cannot be written never stops an install.
"""
import argparse
import datetime
import json
import os
import re
import secrets
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "install-record.jsonl"
KEEP = 400
WORD = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._+-]{0,39}$")
TEXT_KEYS = ("event", "step", "door", "copy", "edition", "version", "os", "run", "code")
NUM_KEYS = ("secs", "exit")
BOOL_KEYS = ("ok",)
RUN = secrets.token_hex(4)
_context = {}


def word(v):
    """v when it is a short word, else "other" (a path or a name never passes: no / \\ : or space)."""
    v = str(v)
    return v if WORD.match(v) else "other"


def clean(fields):
    """Only the known keys, each text a word, each number a number."""
    out = {}
    for k in TEXT_KEYS:
        if fields.get(k) is not None:
            out[k] = word(fields[k])
    for k in NUM_KEYS:
        v = fields.get(k)
        if isinstance(v, bool) or not isinstance(v, (int, float)):
            continue
        out[k] = round(float(v), 1) if k == "secs" else int(v)
    for k in BOOL_KEYS:
        if fields.get(k) is not None:
            out[k] = bool(fields[k])
    return out


def context(**fields):
    """Sets what the record cannot find itself (door, copy, edition) for the rest of this run."""
    _context.update({k: v for k, v in fields.items() if v is not None})


def copy_kind(argv):
    """The copy kind from firstrun.py's options."""
    opts = {a.split("=", 1)[0] for a in argv if a.startswith("--")}
    for opt, kind in (("--copy", "copy"), ("--disc", "disc"), ("--rpcs3", "installed")):
        if opt in opts:
            return kind
    if opts & {"--game", "--eboot", "--psarc"}:
        return "decrypted"
    return "saved"


def door(root, environ=None):
    environ = os.environ if environ is None else environ
    if environ.get("KZ_STARTED_BY"):
        return environ["KZ_STARTED_BY"]
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import launch
        return launch.started_by(root, environ)
    except Exception:   # noqa: BLE001
        return "unknown"


def edition(game):
    try:
        tools = os.path.dirname(HERE)
        if tools not in sys.path:
            sys.path.insert(0, tools)
        import edition_map
        title = edition_map.sfo_title(os.path.join(game, "PARAM.SFO")) if game else None
        return edition_map.edition_of(title).lower() if title else "unknown"
    except Exception:   # noqa: BLE001
        return "unknown"


def version(root):
    try:
        with open(os.path.join(root, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "unknown"


def now():
    return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def append(work, fields, keep=KEEP):
    """Writes one line (cleaned) to work/install-record.jsonl, keeping the newest `keep` lines."""
    path = os.path.join(work, NAME)
    os.makedirs(work, exist_ok=True)
    line = json.dumps(dict({"t": now()}, **clean(fields)), separators=(",", ":"))
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            old = f.read().splitlines()
    except OSError:
        old = []
    lines = (old + [line])[-keep:]
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    os.replace(tmp, path)
    return path


def note(ctx, event, argv=None, environ=None, **fields):
    """One line for firstrun.py's Runner: ctx gives work, root and the game folder; never raises."""
    try:
        root = getattr(ctx, "root", "") or ""
        if "base" not in _context:
            _context["base"] = {
                "door": door(root, environ), "copy": copy_kind(sys.argv[1:] if argv is None else argv),
                "edition": edition((getattr(ctx, "paths", None) or {}).get("game")), "version": version(root),
                "os": "windows" if os.name == "nt" else "linux"}
        base = dict(_context["base"], **{k: v for k, v in _context.items() if k != "base"})
        return append(ctx.work, dict(base, run=RUN, event=event, **fields))
    except Exception:   # noqa: BLE001  (the record never stops an install)
        return None


# ---------------------------------------------------------------------------------------------------------- reading
def parse(text):
    """The lines of a record as dicts (a broken line is skipped)."""
    out = []
    for line in text.splitlines():
        try:
            d = json.loads(line)
        except ValueError:
            continue
        if isinstance(d, dict):
            out.append(d)
    return out


def read(work):
    try:
        with open(os.path.join(work, NAME), encoding="utf-8", errors="replace") as f:
            return parse(f.read())
    except OSError:
        return []


def runs(entries):
    """[{run, t, door, copy, edition, version, os, steps: [(name, secs)], last_step, ended, ok, exit, stopped_at,
    secs}] in the order they began."""
    by = {}
    for e in entries:
        r = by.setdefault(e.get("run", "?"), {"run": e.get("run", "?"), "t": e.get("t", ""), "steps": [],
                                              "last_step": "", "ended": False, "ok": False, "exit": None,
                                              "stopped_at": "", "secs": None, "fail_exit": None})
        for k in ("door", "copy", "edition", "version", "os"):
            if e.get(k) and not r.get(k):
                r[k] = e[k]
        ev = e.get("event")
        if ev == "start":
            r["last_step"] = e.get("step", "")
        elif ev == "done":
            r["steps"].append((e.get("step", ""), e.get("secs")))
        elif ev == "fail":
            r["fail_exit"] = e.get("exit")
            r["last_step"] = e.get("step", r["last_step"])
        elif ev == "end":
            r.update(ended=True, ok=bool(e.get("ok")), exit=e.get("exit"), secs=e.get("secs"))
            if not r["ok"]:
                r["stopped_at"] = e.get("step") or r["last_step"]
    for r in by.values():
        if not r["ended"]:
            r["stopped_at"] = r["last_step"] or "start"
    return list(by.values())


def describe(run):
    """One line about a run, for triage.py and facts.txt."""
    head = (f"{run['t']} {run.get('door') or '?'} door, copy {run.get('copy') or '?'}, edition "
            f"{run.get('edition') or '?'}, version {run.get('version') or '?'} ({run.get('os') or '?'})")
    steps = ", ".join(f"{n} {s:.0f} s" if isinstance(s, (int, float)) else n for n, s in run["steps"])
    if run["ok"]:
        tail = f"built in {run['secs']:.0f} s" if isinstance(run["secs"], (int, float)) else "built"
    elif run["ended"]:
        code = run["exit"] if run["exit"] is not None else "?"
        tail = f"stopped at step {run['stopped_at']} (exit {code}"
        tail += f", the step's command exit {run['fail_exit']})" if run["fail_exit"] is not None else ")"
    else:
        tail = f"never ended: last step {run['stopped_at']} (the window was closed, or the PC stopped)"
    return f"{head}: {tail}" + (f"; steps done: {steps}" if steps else "")


def summary(entries, n=1):
    """The newest n runs, described (newest last)."""
    return [describe(r) for r in runs(entries)[-n:]]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--work", default=os.environ.get("KZ_WORK") or os.path.join(os.path.dirname(os.path.dirname(HERE)),
                                                                                 "work"))
    ap.add_argument("--all", action="store_true", help="every install kept, not only the last")
    a = ap.parse_args(argv)
    entries = read(a.work)
    if not entries:
        print(f"no install record in {a.work}")
        return 0
    for line in summary(entries, n=len(entries) if a.all else 1):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""Host test for the local install record (tools/release/install_record.py) and its readers: firstrun.py's Runner
writes a line where each step starts, fails and ends; no path, user name or PC name reaches the file even when every
folder and the door carry them; the file keeps its newest lines; tools/release/support.py puts it in the support
package and facts.txt says where the last install stopped; tools/triage.py says it from the package and from the file
alone; an install that never ended is said as such. No game data, no network, writes only in its own temporary
folder."""
import importlib.util
import io
import json
import os
import socket
import sys
import tempfile
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "release"))
import firstrun  # noqa: E402
import install_record as ir  # noqa: E402
import support  # noqa: E402

spec = importlib.util.spec_from_file_location("triage", os.path.join(ROOT, "tools", "triage.py"))
triage = importlib.util.module_from_spec(spec)
spec.loader.exec_module(triage)
fails = 0
USER = "jane.player"
HOST = socket.gethostname()


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


# clean(): only known keys, only short words
c = ir.clean({"step": "compile", "door": "C:\\" + "Users\\" + USER + "\\Desktop", "copy": "/home/" + USER + "/kz.pkg",
              "edition": "us eu", "version": "0.9.0-rc1", "secs": 12.345, "exit": 3, "ok": 1, "path": "/x",
              "user": USER, "event": "start"})
check(c == {"step": "compile", "door": "other", "copy": "other", "edition": "other", "version": "0.9.0-rc1",
            "event": "start", "secs": 12.3, "exit": 3, "ok": True}, f"clean: {c}")
check(ir.word(HOST + "-PC.local/x") == "other" and ir.word("a" * 41) == "other" and ir.word("-x") == "other",
      "word() refuses a path, a long text and a leading dash")
check(ir.copy_kind(["--disc", "D:\\x"]) == "disc" and ir.copy_kind(["--rpcs3"]) == "installed" and
      ir.copy_kind(["--copy=/x", "--rap", "y"]) == "copy" and ir.copy_kind(["--eboot", "e"]) == "decrypted" and
      ir.copy_kind([]) == "saved", "copy_kind from firstrun's options")


def steps(fail_at=None):
    out = []
    for name in ("check", "lift", "compile", "data"):
        code = "import sys; print('[1/1] x'); sys.exit(%d)" % (3 if name == fail_at else 0)
        out.append(firstrun.Step(name, name.title(), 1, lambda c, code=code: [[sys.executable, "-c", code]],
                                 always=True))
    return out


def install(work, root, game, fail_at=None, door=None):
    ir._context.clear()
    ir.RUN = os.urandom(4).hex()
    os.environ.pop("KZ_STARTED_BY", None)
    if door:
        os.environ["KZ_STARTED_BY"] = door
    c = firstrun.Ctx(root=root, paths={"game": game}, jobs=1, work=work)
    log = firstrun.new_log(c, firstrun.redactor())
    r = firstrun.Runner(c, steps(fail_at), log, out=io.StringIO())
    rc = r.run()
    log.close()
    return rc


with tempfile.TemporaryDirectory() as t:
    # every folder carries a user name, a space and an accent, the PC's name too; the door is a path
    root = os.path.join(t, "home", USER, HOST + " Vekta A\u00e7\u00e3o")
    work = os.path.join(root, "work")
    game = os.path.join(t, "home", USER, "Games", "NPUA80856")
    os.makedirs(game)
    os.makedirs(work)
    with open(os.path.join(root, "VERSION"), "w") as f:
        f.write("0.9.0\n")
    rc_ok = install(work, root, game, door="zip")
    rc_bad = install(work, root, game, fail_at="compile", door=os.path.join(t, "home", USER, "launcher"))
    path = os.path.join(work, ir.NAME)
    text = open(path, encoding="utf-8").read()
    check(rc_ok == 0 and rc_bad == 1, f"the runs: {rc_ok} {rc_bad}")
    for bad in (USER, t, root, game, "home", "Vekta", "A\u00e7\u00e3o", "NPUA80856"):
        check(bad not in text, f"the record holds no path or name: {bad!r} found")
    if len(HOST) >= 3:
        check(HOST not in text, "the record holds no PC name")
    entries = [json.loads(ln) for ln in text.splitlines()]
    check(all(set(e) <= {"t", *ir.TEXT_KEYS, *ir.NUM_KEYS, *ir.BOOL_KEYS} for e in entries), "only the known keys")
    runs = ir.runs(entries)
    check(len(runs) == 2, f"two runs: {len(runs)}")
    ok, bad = runs
    check(ok["ok"] and ok["exit"] == 0 and [n for n, _ in ok["steps"]] == ["check", "lift", "compile", "data"] and
          ok["door"] == "zip" and ok["copy"] == "saved" and ok["version"] == "0.9.0" and ok["edition"] == "unknown",
          f"a good run: {ok}")
    check(not bad["ok"] and bad["stopped_at"] == "compile" and bad["exit"] == 1 and bad["fail_exit"] == 3 and
          bad["door"] == "other", f"a failed run stops at compile, exit 1, the command's exit 3: {bad}")
    said = ir.summary(entries)[0]
    check("stopped at step compile" in said and "check" in said, f"summary: {said}")

    # a run that never ended (the window was closed): its last started step
    ir.RUN = "deadbeef"
    ir.note(firstrun.Ctx(root=root, paths={}, work=work), "start", step="lift")
    last = ir.runs(ir.read(work))[-1]
    check(not last["ended"] and last["stopped_at"] == "lift" and "never ended" in ir.describe(last),
          f"an install that never ended: {last}")

    # the support package carries it and says where the last install stopped
    zpath, skipped = support.build(root, os.path.join(t, "saves"), os.path.join(t, "out"), firstrun.redactor(),
                                   "20261217-000000", system=lambda: ({}, []), exe="")
    with zipfile.ZipFile(zpath) as z:
        names = z.namelist()
        facts = z.read("facts.txt").decode()
        rec = z.read("install-record.jsonl").decode() if "install-record.jsonl" in names else ""
    check("install-record.jsonl" in names and rec.strip() == open(path, encoding="utf-8").read().strip(),
          f"the support package holds the record as written: {names}")
    check("Last install:" in facts and "never ended: last step lift" in facts and
          "install-record.jsonl (the install's steps)" in facts, f"facts.txt: {facts}")
    # triage: from the package, and from the file alone
    lines, _ = triage.report(triage.read_source(zpath), triage.load_table())
    check(any(ln.startswith("install: 3 recorded") for ln in lines) and any("stopped at step compile" in ln
                                                                          for ln in lines), f"triage: {lines}")
    lines, _ = triage.report(triage.read_source(path), triage.load_table())
    check(any("never ended" in ln for ln in lines), f"triage of the file alone: {lines}")
    lines, _ = triage.report({"play.log": "[kz] Project Vekta 0.8.2\n"}, triage.load_table())
    check(any(ln.startswith("install: no install record") for ln in lines), f"triage without a record: {lines}")

    # the file keeps its newest lines; a note that cannot write never raises
    for i in range(30):
        ir.append(work, {"event": "start", "step": f"s{i}"}, keep=10)
    kept = ir.read(work)
    check(len(kept) == 10 and kept[-1]["step"] == "s29", f"kept the newest 10: {len(kept)}")
    blocker = os.path.join(t, "a file")
    open(blocker, "w").close()
    check(ir.note(firstrun.Ctx(root=root, paths={}, work=os.path.join(blocker, "work")), "start", step="x") is None,
          "note() into a work folder that cannot be made returns None")
os.environ.pop("KZ_STARTED_BY", None)
print("test_install_record: " + ("ok" if not fails else f"{fails} failed"))
sys.exit(1 if fails else 0)

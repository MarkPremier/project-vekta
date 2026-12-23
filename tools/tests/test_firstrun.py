#!/usr/bin/env python3
"""Host test for tools/release/firstrun.py on a copy of the tree whose build scripts are stand-ins that only record
that they ran: the first run runs every step, writes work/paths.env, the markers and the build stamp; a second run
skips all but the check and the compile; a changed lift input re-runs the lift and nothing before it; a failed step
leaves no marker and the next run resumes there; a failed check names the files and stops; tools/env.sh reads
work/paths.env, and a variable set in the environment wins; the status file, the progress lines, the job count, the
log's home folder, --dry-run and --interactive. No game, no network."""
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools" / "release"))
import firstrun  # noqa: E402

# the PC check before the routes reads this PC (its space, memory, CPU): out of these runs (test_firstrun tests it)
firstrun.precheck = lambda: None

os.environ.pop("KZ_LINUX_TOOLCHAIN", None)   # the tests set it themselves where it matters (DLSS below)

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


STUB = """#!/bin/sh
echo "{name}" >> "$KZ_WORK/calls"
[ "$FAIL_STEP" = "{name}" ] && {{ echo "error: {name} broke"; exit 3; }}
{extra}
exit 0
"""


def fake_tree(tmp):
    root = tmp / "tree"
    for rel in ("tools/env.sh", "VERSION"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(ROOT / rel, root / rel)
    for rel in ("port/patches/series", "re/function_seeds.txt", "third_party/ps3recomp/requirements.txt",
                "tools/extract_spu_modules.py", "tools/psarc_ls.py", "port/kz1hd/native/a.c"):
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(rel + "\n")
    (root / "third_party/ps3recomp.pin").write_text("4e8f3ca\n")
    (root / "tools/kzbuild.py").write_text(
        "import os, sys\n"
        "cmd, w = sys.argv[1], os.environ['KZ_WORK']\n"
        "open(os.path.join(w, 'calls'), 'a').write(cmd + '\\n')\n"
        "if os.environ.get('FAIL_STEP') == cmd:\n"
        "    print('error: ' + cmd + ' broke')\n"
        "    sys.exit(3)\n"
        "if cmd == 'lift':\n"
        "    open(os.path.join(w, 'calls'), 'a').write(f\"jobs={os.environ['KZ_JOBS']} eboot={os.environ['KZ_EBOOT']}\\n\")\n"
        "    for d, f in (('gen', 'eboot_id.h'), ('gen', 'ppu_recomp_000.cpp'), ('spu', 'spu_workloads.c')):\n"
        "        os.makedirs(os.path.join(w, 'lift', d), exist_ok=True)\n"
        "        open(os.path.join(w, 'lift', d, f), 'w').write(f + ' lifted\\n')\n"
        "if cmd == 'patch':\n"
        "    os.makedirs(os.path.join(w, 'ps3recomp-patched', 'libs'), exist_ok=True)\n"
        "    open(os.path.join(w, 'ps3recomp-patched', '.patchset'), 'w').write('set\\n')\n"
        "    open(os.path.join(w, 'ps3recomp-patched', 'libs', 'a.c'), 'w').write('patched\\n')\n"
        "if cmd == 'vfs':\n"
        "    os.makedirs(os.path.join(w, 'vfs', 'PS3_GAME', 'USRDIR'), exist_ok=True)\n"
        "    open(os.path.join(w, 'vfs', 'PS3_GAME', 'USRDIR', 'EBOOT.elf'), 'w').write('elf')\n"
        "if cmd == 'build':\n"
        "    print('[1/2] cc a')\n"
        "    print('[2/2] link KZ1HD')\n")
    (root / "tools/check-game-files.py").write_text(
        "import os, sys\n"
        "open(os.path.join(os.environ['KZ_WORK'], 'calls'), 'a').write('check\\n')\n"
        "if os.environ.get('FAIL_STEP') == 'cpu':\n"
        "    print('FAIL     CPU: this build of Project Vekta needs a CPU with x86-64-v3 (AVX2), and this one has "
        "x86-64-v2. The game cannot run on it')\n"
        "    sys.exit(1)\n"
        "if os.environ.get('FAIL_STEP') == 'check':\n"
        "    print('MISSING  EBOOT.elf (required): nothing at ' + os.environ['KZ_EBOOT'])\n"
        "    print('ok       PARAM.SFO')\n"
        "    sys.exit(1)\n"
        "print('ok       EBOOT.elf')\n")
    venv = root / "work/venv/bin"
    venv.mkdir(parents=True)
    (venv / "python").write_text("#!/bin/sh\n")
    (venv / "pip").write_text(STUB.format(name="pip", extra=""))
    for p in [venv / "python", venv / "pip"] + list((root / "tools").glob("*.sh")):
        p.chmod(0o755)
    game = tmp / "my files"
    game.mkdir()
    for f in ("EBOOT.elf", "data_ps3.psarc"):
        (game / f).write_text(f)
    return root, game


def ctx(root, game, **kw):
    paths = firstrun.resolve_paths(str(root), str(root / "work"), {"eboot": str(game / "EBOOT.elf"),
                                                                  "psarc": str(game / "data_ps3.psarc"),
                                                                  "game": str(game)})
    return firstrun.Ctx(root=str(root), paths=paths, jobs=3, work=str(root / "work"), **kw)


def run(root, game, fail=None, status=None):
    calls = root / "work/calls"
    if calls.exists():
        calls.unlink()
    os.environ.pop("FAIL_STEP", None)
    if fail:
        os.environ["FAIL_STEP"] = fail
    c = ctx(root, game)
    out = io.StringIO()
    log = firstrun.new_log(c, firstrun.redactor())
    r = firstrun.Runner(c, firstrun.STEPS, log, out=out, status_file=status)
    rc = r.run()
    log.close()
    os.environ.pop("FAIL_STEP", None)
    got = [ln for ln in calls.read_text().split("\n") if ln] if calls.exists() else []
    return rc, out.getvalue(), [x for x in got if "=" not in x], r, got


for var in ("KZ_GAME", "KZ_EBOOT", "KZ_PSARC", "PS3_DEV_FLASH", "KZ_WORK"):
    os.environ.pop(var, None)

check([i[0] for i in firstrun.INPUTS] == ["game", "eboot", "psarc"],
      f"the first run asks for the game, the EBOOT and the archive, no firmware: {[i[0] for i in firstrun.INPUTS]}")

with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    root, game = fake_tree(tmp)
    status = str(tmp / "status.txt")

    rc, out, calls, r, raw = run(root, game, status=status)
    check(rc == 0 and "RESULT ok=1 step=-" in out, "the first run builds: " + out[-300:])
    pip = ["pip"] if firstrun.cmd_venv(ctx(root, game)) else []   # Windows and the pinned toolchain have no pip step
    check(calls == ["check"] + pip + ["patch", "lift", "vfs", "build", "data"], f"every step runs: {calls}")
    check(f"jobs=3 eboot={os.path.join(str(game), 'EBOOT.elf')}" in raw, f"the steps get the paths and the job count: {raw}")
    pcts = [float(ln.rsplit("pct=", 1)[1]) for ln in out.splitlines() if ln.startswith("PROGRESS ")]
    check(pcts == sorted(pcts) and pcts[-1] == 100.0, f"the progress only grows, to 100: {pcts[-5:]}")
    check("name=compile done=2 total=2" in out, "Ninja's [x/y] lines are the compile's progress")
    check("RESULT ok=1" in pathlib.Path(status).read_text(), "the status file holds the result")
    check((root / "work/build-stamp.json").is_file(), "the build stamp is written")
    check(len(list((root / "work/.firstrun").iterdir())) == len(firstrun.STEPS), "each step leaves a marker")
    check(firstrun.read_paths(str(root / "work"))["eboot"] == str(game / "EBOOT.elf"), "paths.env keeps the paths")

    rc, out, calls, _, _ = run(root, game)
    check(rc == 0 and calls == ["check", "build", "data"], f"a second run skips the finished steps: {calls}")

    # CO3: a step's outputs count too, not only its inputs (#209: a lift gone or cut short was skipped as done)
    shutil.rmtree(root / "work/lift/gen")
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "lift", "build", "data"], f"a deleted lift output re-runs the lift: {calls}")
    (root / "work/lift/gen/ppu_recomp_000.cpp").write_text("")
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "lift", "build", "data"], f"a lift output emptied or cut short re-runs the lift: {calls}")
    (root / "work/lift/spu/spu_workloads.c").unlink()
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "lift", "build", "data"], f"a missing SPU output re-runs the lift: {calls}")
    (root / "work/ps3recomp-patched/.patchset").unlink()
    rc, out, calls, _, _ = run(root, game)
    check(calls[:2] == ["check", "patch"], f"a patched tree without its .patchset re-runs the patch: {calls}")
    (root / "work/lift/gen/lift.log").write_text("a log written later\n")
    (root / "work/ps3recomp-patched/libs/__pycache__").mkdir()
    (root / "work/ps3recomp-patched/libs/__pycache__/x.pyc").write_text("cache")
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "build", "data"], f"files that are not sources (a log, a Python cache) do not count: {calls}")
    lift_marker = next((root / "work/.firstrun").glob("*-lift.done"))
    m = json.loads(lift_marker.read_text())
    check(set(m.get("outputs", {})) == {"lift/gen/eboot_id.h", "lift/gen", "lift/spu/spu_workloads.c", "lift/spu"},
          f"the lift's marker records its outputs: {m}")
    m.pop("outputs")
    lift_marker.write_text(json.dumps(m))
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "build", "data"], f"a marker from before 0.8.2 (no outputs) is done while they are there: {calls}")
    shutil.rmtree(root / "work/lift/spu")
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "lift", "build", "data"], f"... and not done once one is gone: {calls}")

    (root / "work/vfs/PS3_GAME/USRDIR/EBOOT.elf").unlink()
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "vfs", "build", "data"], f"a game folder without its EBOOT.elf is made again: {calls}")

    (root / "re/function_seeds.txt").write_text("changed\n")
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "lift", "build", "data"], f"a changed lift input re-runs the lift only: {calls}")

    (root / "port/patches/series").write_text("changed\n")
    rc, out, calls, _, _ = run(root, game, fail="lift")
    check(rc == 1 and "RESULT ok=0 step=lift" in out and "REASON" in out and "lift broke" in out,
          "a failed step says which and why: " + out[-300:])
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "lift", "build", "data"], f"the next run resumes at the failed step: {calls}")

    (game / "EBOOT.elf").write_text("another EBOOT")
    os.utime(game / "EBOOT.elf", (1, 1))
    rc, out, calls, _, _ = run(root, game)
    check(calls == ["check", "lift", "vfs", "build", "data"], f"another EBOOT re-runs the lift and the vfs: {calls}")

    rc, out, calls, r, _ = run(root, game, fail="check", status=status)
    check(rc == 1 and calls == ["check"] and "REASON MISSING EBOOT.elf" in out, "a failed check stops the run")
    check(r.fail_inputs == {"eboot"}, f"a failed check names the inputs: {r.fail_inputs}")
    check("REASON MISSING" in pathlib.Path(status).read_text(), "the status file has the reasons")

    # an install over an earlier release: a build folder from another version or patch set is emptied before the
    # compile (its objects are newer than the release's fixed-date sources, so Ninja would keep them), one from this
    # tree is kept
    bdir = pathlib.Path(firstrun.build_dir(ctx(root, game)))
    bdir.mkdir(parents=True, exist_ok=True)
    (bdir / "CMakeCache.txt").write_text("PS3RECOMP_FFX_DIR:PATH=/old\n")
    rc, out, calls, _, _ = run(root, game)
    check(rc == 0 and (bdir / "CMakeCache.txt").is_file() and "fresh CMake" not in out,
          "a cache from this tree's own build is kept")
    (root / "work/ps3recomp-patched").mkdir(parents=True, exist_ok=True)
    (root / "work/ps3recomp-patched/.patchset").write_text("new-series\n")
    (bdir / "sys_ppu_thread.c.obj").write_text("an object of the earlier version")
    rc, out, calls, _, _ = run(root, game)
    check(rc == 0 and not (bdir / "CMakeCache.txt").exists() and not (bdir / "sys_ppu_thread.c.obj").exists()
          and "a clean build" in out, f"another patch set empties the build folder before the compile: {out[-300:]}")
    stamp = firstrun.read_stamp(str(root / "work"))
    check(stamp.get("patchset") == "new-series", f"the stamp then names the new patch set: {stamp}")
    bdir.mkdir(parents=True, exist_ok=True)
    (bdir / "CMakeCache.txt").write_text("x\n")
    stamp["version"] = "0.1.0"
    (root / "work/build-stamp.json").write_text(firstrun.json.dumps(stamp))
    rc, out, calls, _, _ = run(root, game)
    check(not bdir.exists(), "another version empties the build folder before the compile")
    bdir.mkdir(parents=True, exist_ok=True)
    (bdir / "CMakeCache.txt").write_text("x\n")
    (root / "work/build-stamp.json").unlink()
    check(firstrun.before_compile(ctx(root, game)) and not bdir.exists(),
          "a build folder without a stamp is built afresh")
    # a build folder outside work/ (KZ_BUILD set by hand) only loses its cache
    outside = tmp / "own-build"
    outside.mkdir()
    (outside / "CMakeCache.txt").write_text("x\n")
    (outside / "keep.obj").write_text("x")
    os.environ["KZ_BUILD"] = str(outside)
    try:
        msg = firstrun.before_compile(ctx(root, game))
    finally:
        del os.environ["KZ_BUILD"]
    check(msg and not (outside / "CMakeCache.txt").exists() and (outside / "keep.obj").exists(),
          f"a build folder outside work/ keeps its objects: {msg}")
    run(root, game)

    # tools/env.sh reads paths.env; a variable already set wins; odd characters survive
    odd = str(tmp / 'a "b" $c `d` \\e')
    firstrun.write_paths(str(root / "work"), {"eboot": odd, "game": str(game)})
    check(firstrun.read_paths(str(root / "work"))["eboot"] == odd, "paths.env reads back what it wrote")
    sh = lambda env: subprocess.run(["sh", "-c", '. "$KZ_ROOT/tools/env.sh"; printf %s "$KZ_EBOOT"'],  # noqa: E731
                                    env=dict(os.environ, KZ_ROOT=str(root), **env), capture_output=True,
                                    text=True).stdout
    check(sh({}) == odd, f"tools/env.sh takes the saved path: {sh({})!r}")
    check(sh({"KZ_EBOOT": "/mine"}) == "/mine", "a variable set in the environment wins")
    check(firstrun.resolve_paths(str(root), str(root / "work"), {})["eboot"] == odd, "a run takes the saved paths")
    check(firstrun.resolve_paths(str(root), str(root / "work"), {"eboot": "/x"})["eboot"] == os.path.abspath("/x"),
          "an option beats the saved path")

    # --dry-run writes nothing
    before = sorted(p.name for p in (root / "work").iterdir())
    out = io.StringIO()
    firstrun.dry_run(ctx(root, game), firstrun.STEPS, out=out)
    check(sorted(p.name for p in (root / "work").iterdir()) == before and "kzbuild.py" in out.getvalue(),
          "--dry-run prints the plan and writes nothing")

    # --interactive: one question (tools/release/oneq.py, its own test is test_oneq.py), with intake.py and
    # precheck.py (packages 1 and 2) as stand-ins. "?" shows what to pick, a copy that is no game says why and asks
    # again, DLSS is asked once before the confirmation, Install makes the copy ready (intake.prepare) and builds, all
    # on one bar. A copy the check refuses asks the question again; a CPU below the build's level ends the run.
    import oneq  # noqa: E402
    prepared = []

    class FakeIntake:
        @staticmethod
        def find(hint=None):
            return []

        @staticmethod
        def identify(path, rap=None, work=None):
            if path.endswith("bad"):
                return {"kind": "unknown", "result": "problem", "code": "not_a_game", "path": path,
                        "message": "That is a picture, not a game."}
            return {"kind": "disc-us", "edition": "trilogy-us", "title": "NPUA80856", "path": path,
                    "need_rpcs3": 0, "need_rap": 0, "need_bytes": 0, "result": "ok"}

        @staticmethod
        def prepare(work, ident, exe=None, log=None, step=None):
            prepared.append(ident["path"])
            if ident["path"].endswith("broken"):
                return {"status": "problems", "problems": [{"text": "RPCS3 stopped."}]}
            step(0, 1, "EBOOT.BIN")
            log("prepared")
            return {"status": "ok", "game": str(game), "eboot": str(game / "EBOOT.elf"),
                    "psarc": str(game / "data_ps3.psarc"), "problems": []}
    real_intake, real_pre = oneq.intake, oneq.precheck
    class FakePre:   # precheck.py's space item: the work folder's drive, as the confirmation shows it
        @staticmethod
        def check(root, work, game=None, need_bytes=None, online=False):
            return [{"item": "space", "status": "ok", "detail": "", "fix": "", "need": 9 << 30, "free": 99 << 30}]
    oneq.intake, oneq.precheck = (lambda: FakeIntake), (lambda: FakePre)
    real_nvidia = oneq.nvidia_present
    oneq.nvidia_present = lambda *a, **k: True   # the DLSS question is asked on any PC here (Windows: NVIDIA only)
    real_license = firstrun.fetch_license
    firstrun.fetch_license = lambda c: str(tmp / "LICENSE.txt")   # no network in a test
    asked = []

    class A:
        status_file = stop_file = None
        desktop = False
        rpcs3 = None

    def interact(replies, fail_first=None):
        answers = iter(replies)
        said, console = [], io.StringIO()
        asked.clear()

        def ask(q):
            asked.append(q)
            try:
                return next(answers)
            except StopIteration:
                raise EOFError(f"no answer left for {q!r}; asked {asked}; said {said[-8:]}") from None
        real = firstrun.Runner.run
        state = {"failed": False}

        def run_once(self):
            if fail_first and not state["failed"]:
                os.environ["FAIL_STEP"] = fail_first
                state["failed"] = True
            rc = real(self)
            os.environ["FAIL_STEP"] = ""
            return rc
        firstrun.Runner.run = run_once
        try:
            c = ctx(root, game)
            c.paths = {}
            c.dlss = firstrun.read_dlss(c.work)   # as main() does
            rc = firstrun.interactive(c, A(), ask=ask, say=said.append, out=console)
        finally:
            firstrun.Runner.run = real
        return rc, c, said, console.getvalue()

    (root / "work" / "dlss-choice").unlink(missing_ok=True)
    import install_record  # noqa: E402
    install_record._context.clear()
    (root / "work" / install_record.NAME).unlink(missing_ok=True)
    rc, c, said, console = interact(["?", str(tmp / "bad"), str(tmp / "disc"), "n", ""])
    rec = install_record.read(str(root / "work"))
    check(rec and all(e.get("copy") == "disc-us" and e.get("edition") == "trilogy-us" for e in rec) and
          [e["event"] for e in rec if e.get("step") == "copy"] == ["start", "done"],
          f"the install record has the copy's kind and edition from the question, and the copy step: {rec[:3]}")
    text = "\n".join(said)
    check(rc == 0, f"--interactive builds after one question and Install: {said[-3:]}")
    check(sum(q.startswith("Your game") for q in asked) == 3 and oneq.help_text() in text
          and "That is a picture, not a game." in text,
          f"? shows what to pick, a copy that is no game says why, then the question again: {asked}")
    check("Found: Killzone HD (USA, from the Killzone Trilogy disc), in a copy of the disc." in text and (firstrun.BUILD_TOOLS in text) == bool(firstrun.cmd_venv(c)) and "Time: about" in text and "Space:" in text,
          f"the confirmation names the edition, the downloads, the space and the time: {text}")
    check(asked.index(next(q for q in asked if q.startswith("Install now"))) == len(asked) - 1
          and any(firstrun.DLSS_LICENSE_URL in s for s in said) and c.dlss == "decline"
          and firstrun.read_dlss(c.work) == "decline",
          f"DLSS is asked once, before the confirmation; Install is the last question: {asked}")
    check(prepared == [str(tmp / "disc")] and firstrun.read_paths(c.work).get("eboot") == str(game / "EBOOT.elf"),
          f"Install makes the copy ready with intake.prepare and saves its paths: {prepared}")
    check("Getting your game ready" in console and "100.0%" in console and "PROGRESS " not in console
          and console.count("\n") <= 2, f"one bar, from the copy to the end of the build: {console!r}")

    install_record._context.clear()
    (root / "work" / install_record.NAME).unlink(missing_ok=True)
    rc, c, said, _ = interact([str(tmp / "broken"), "", "q"])
    rec = install_record.read(str(root / "work"))
    check(rc == 130 and [(e["event"], e.get("step")) for e in rec] ==
          [("start", "copy"), ("fail", "copy"), ("end", "copy"), ("end", "question")] and rec[-1].get("exit") == 130,
          f"a copy that cannot be made ready, then Quit at the question, are in the record: {rec}")
    prepared.clear()
    rc, c, said, _ = interact([str(tmp / "disc"), "", "q"], fail_first="check")
    check(rc == 130 and any("did not pass the check" in s for s in said)
          and sum(q.startswith("Your game") for q in asked) == 2,
          f"a copy the check refuses asks the question again; q quits: rc {rc}, {asked}")
    calls = root / "work/calls"
    calls.unlink(missing_ok=True)
    rc, c, said, _ = interact([str(tmp / "disc"), ""], fail_first="cpu")
    checks_run = calls.read_text().split().count("check") if calls.exists() else 0
    check(rc == 1 and checks_run == 1 and any("CPU: this build of Project Vekta needs" in s for s in said)
          and sum(q.startswith("Your game") for q in asked) == 1,
          f"a failed CPU line ends the first run after one check, saying why: rc {rc}, {checks_run}, {asked}")
    oneq.intake, oneq.precheck = real_intake, real_pre
    oneq.nvidia_present = real_nvidia
    firstrun.fetch_license = real_license
    os.environ.pop("FAIL_STEP", None)

# the applications-menu entry: written under $XDG_DATA_HOME, quoted for the Exec rules, removed again (Linux only)
if os.name != "nt":
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["XDG_DATA_HOME"] = tmp
        odd = '/opt/my "odd" $dir'
        p = firstrun.install_desktop(odd)
        text = pathlib.Path(p).read_text()
        check(p == os.path.join(tmp, "applications", "project-vekta.desktop"), f"the entry goes to the menu folder: {p}")
        check('Exec="/opt/my \\\\"odd\\\\" \\\\$dir/tools/play.sh"' in text, f"Exec is quoted and escaped: {text}")
        check(f"Icon={odd}/assets/icon.svg" in text and "Categories=Game;" in text, "the entry has the icon and category")
        if shutil.which("desktop-file-validate"):
            r = subprocess.run(["desktop-file-validate", p], capture_output=True, text=True)
            check(r.returncode == 0, "desktop-file-validate accepts it: " + r.stdout + r.stderr)
        check(firstrun.remove_desktop() == p and not os.path.exists(p) and firstrun.remove_desktop() is None,
              "--remove-desktop removes it, once")
        del os.environ["XDG_DATA_HOME"]
check((ROOT / "assets/icon.svg").is_file(), "the icon the entry names is in the tree")

# --save-paths (the Windows setup program): writes only the paths given, keeps the others, runs no step
with tempfile.TemporaryDirectory() as tmp:
    work = os.path.join(tmp, "work")
    os.environ["KZ_WORK"] = work
    try:
        check(firstrun.main(["--root", tmp, "--save-paths"]) == 2, "--save-paths without a path is refused")
        win = "C:\\Games\\Kill zone\\EBOOT.elf"
        check(firstrun.main(["--root", tmp, "--save-paths", "--game", "/g/NPUA80856"]) == 0, "--save-paths writes")
        check(firstrun.main(["--root", tmp, "--save-paths", "--eboot", "/g/EBOOT.elf"]) == 0, "a second one adds")
        saved = firstrun.read_paths(work)
        check(saved == {"game": os.path.abspath("/g/NPUA80856"), "eboot": os.path.abspath("/g/EBOOT.elf")}, f"both kept, nothing else: {saved}")
        firstrun.write_paths(work, {"eboot": win})
        check(firstrun.read_paths(work) == {"eboot": win}, "a Windows path with spaces reads back the same")
        check(sorted(os.listdir(work)) == ["paths.env"], "no step ran: only paths.env in work/")
    finally:
        del os.environ["KZ_WORK"]

check(firstrun.jobs_for(None, cores=16) == 4, "unknown memory: four jobs")
check(firstrun.jobs_for(32 * firstrun.GIB, cores=16) == 16, "32 GiB free and 16 cores: 16 jobs")
check(firstrun.jobs_for(64 * firstrun.GIB, cores=32) == 16, "never more than 16 jobs")
check(firstrun.jobs_for(32 * firstrun.GIB, cores=8) == 8, "plenty of memory: one job per physical core (VADER: 8)")
# #209: a Steam Deck (4 physical cores, 8 threads, 9.1 GiB free) got 6 jobs from the old rule and ran out of memory
check(firstrun.jobs_for(int(9.1 * firstrun.GIB), cores=4) == 3, "Steam Deck with 9.1 GiB free: 3 jobs")
check(firstrun.jobs_for(14 * firstrun.GIB, cores=4) == 4, "Steam Deck with 14 GiB free: its 4 physical cores")
check(firstrun.jobs_for(7 * firstrun.GIB, cores=16) == 2, "7 GiB free: (7 - 4) / 1.5 = 2 jobs")
check(firstrun.jobs_for(2 * firstrun.GIB, cores=16) == 1, "little memory: one job")
pc = firstrun.physical_cores()
check(pc is None or (isinstance(pc, int) and 1 <= pc <= (os.cpu_count() or pc)),
      f"physical_cores is a count no larger than the logical threads, or None: {pc}")
check(firstrun.Ctx(root=".", paths={}, jobs=1, work=".").low_priority, "the build always runs at a lower priority")
for tool in ("c++", "cc"):   # #209: zig c++/cc add -gdwarf-4 themselves, tripling the lifted files' compile memory
    with open(os.path.join(ROOT, "tools", "release", "zig", tool)) as f:
        wrapper = f.read()
    check(f'{tool} -target x86_64-linux-gnu.2.31 -Wno-error=date-time -g0 "$@"' in wrapper,
          f"the Zig {tool} wrapper turns Zig's own debug info off, before the caller's flags")
check(firstrun.env_jobs({"KZ_JOBS": "4"}) == 4 and firstrun.env_jobs({}) is None and
      firstrun.env_jobs({"KZ_JOBS": "0"}) is None and firstrun.env_jobs({"KZ_JOBS": "x"}) is None,
      "KZ_JOBS caps the jobs when it is a whole number of 1 or more")
w = firstrun.redactor("D:\\Profiles\\jane", windows=True)
for leak in ("D:\\Profiles\\jane\\x", "D:/Profiles/jane/x", "d:/profiles/JANE/x", "D_/Profiles/jane/x"):
    check(w(leak) == "~" + leak[len("D:/Profiles/jane"):], f"Windows home in any spelling: {leak} -> {w(leak)}")
check(w("D:/Profiles/janet/x") == "D:/Profiles/janet/x", "another user's folder is left alone")
red = firstrun.redactor("/srv/players/jane")
check(red("/srv/players/jane/Games and /srv/players/janet/x") == "~/Games and /srv/players/janet/x", "the log writes the home as ~")

# Little free memory: lower priority for the steps; --cleanup removes only what no later build reads
check(firstrun.priority_kw(False) == {} and firstrun.priority_kw(True), "a lower priority only when asked")
if os.name != "nt":
    import subprocess as _sp
    r = _sp.run([sys.executable, "-c", "import os; print(os.nice(0))"], capture_output=True, text=True,
                **firstrun.priority_kw(True))
    check(r.stdout.strip() == str(min(19, os.nice(0) + 10)),
          f"the child runs 10 nice levels lower: {r.stdout.strip()}")
with tempfile.TemporaryDirectory() as tmp:
    w = pathlib.Path(tmp)
    for rel in ("toolchain-cache/downloads", "win-deps-build", "toolchain-cache/cmake", "build", "vfs"):
        (w / rel).mkdir(parents=True)
        (w / rel / "f.bin").write_bytes(b"x" * 1000)
    freed = firstrun.cleanup(str(w))
    check(freed == 2000 and not (w / "toolchain-cache" / "downloads").exists() and not (w / "win-deps-build").exists()
          and all((w / r / "f.bin").exists() for r in ("toolchain-cache/cmake", "build", "vfs")),
          f"--cleanup removes the downloads and win-deps-build only: {freed}")

# DLSS and the Linux release folder: libnvsdk_ngx.a needs libstdc++, the pinned Zig toolchain links libc++
pinned = {"KZ_LINUX_TOOLCHAIN": "pinned"}
check(firstrun.dlss_unavailable(pinned) == (os.name != "nt") and not firstrun.dlss_unavailable({}),
      "DLSS is unavailable only with the pinned Linux toolchain")
_old = os.environ.get("KZ_LINUX_TOOLCHAIN")
try:
    with tempfile.TemporaryDirectory() as tmp:
        c = firstrun.Ctx(root=tmp, paths={}, work=tmp, dlss="accept")
        os.environ.pop("KZ_LINUX_TOOLCHAIN", None)
        check(c.dlss_on() and firstrun.cmd_dlss(c), "accepted DLSS with the system's compilers: fetched and built")
        os.environ["KZ_LINUX_TOOLCHAIN"] = "pinned"
        if os.name != "nt":
            check(not c.dlss_on() and firstrun.cmd_dlss(c) == [] and "KZ_DLSS_SDK" not in c.env(),
                  "accepted DLSS in the Linux release folder: nothing fetched, the build uses FSR 3.1")
            rl = json.loads((pathlib.Path(firstrun.__file__).parents[2] / "installer" / "recomplauncher.json")
                            .read_text(encoding="utf-8"))
            opt = next(o for o in rl["prepare"]["options"] if o["id"] == "dlss")
            check(opt["os"] == ["windows"], f"recomplauncher.json offers DLSS on Windows only: {opt['os']}")
finally:
    if _old is None:
        os.environ.pop("KZ_LINUX_TOOLCHAIN", None)
    else:
        os.environ["KZ_LINUX_TOOLCHAIN"] = _old

# issue #193: a port folder moved to another drive. heal_moved_paths never raises (os.path.relpath raises ValueError
# on Windows for two drives: the saved game folder was in RPCS3's folder on D:, the port moved from C:), finds the old
# folder from the CMake cache, else paths.env's # root line, else the saved path's own Game/ or work/ tail, and leaves
# a path given as an option alone; any error before the steps still ends with a RESULT line and the log's place.
with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    old_root, new_root = tmp / "C" / "Games" / "ProjectVekta", tmp / "E" / "Recomps" / "ProjectVekta"
    other = tmp / "D" / "RPCS3" / "dev_hdd0" / "game" / "NPUA80856"
    other.mkdir(parents=True)
    work = new_root / "work"
    (work / "prep").mkdir(parents=True)
    (work / "prep" / "EBOOT.elf").write_text("e")
    (work / "prep" / "data_ps3.psarc").write_text("p")

    def saved_old(root_line=True, cache=True):
        firstrun.write_paths(str(work), {"game": str(other), "eboot": str(old_root / "work/prep/EBOOT.elf"),
                                         "psarc": str(old_root / "work/prep/data_ps3.psarc")},
                             str(old_root) if root_line else None)
        if not root_line:   # a paths.env of 0.8.0 and earlier: no # root line
            p = work / "paths.env"
            p.write_text("".join(ln for ln in p.read_text().splitlines(True) if not ln.startswith("# root:")))
        bdir = work / ("build-win" if os.name == "nt" else "build")
        shutil.rmtree(bdir, ignore_errors=True)
        if cache:
            bdir.mkdir(parents=True)
            (bdir / "CMakeCache.txt").write_text(f"CMAKE_HOME_DIRECTORY:INTERNAL={old_root / 'port' / 'kz1hd'}\n")

    def heal(given=None):
        c = firstrun.Ctx(root=str(new_root), paths=firstrun.resolve_paths(str(new_root), str(work), given or {}),
                         work=str(work))
        return firstrun.heal_moved_paths(c), c

    real_relpath = os.path.relpath

    def drives_relpath(path, start=os.curdir):
        if str(other) in str(path):   # what ntpath.relpath does for D:\... against C:\...
            raise ValueError("path is on mount 'D:', start on mount 'C:'")
        return real_relpath(path, start)

    os.path.relpath = drives_relpath
    try:
        check(firstrun.under(str(other), str(old_root)) is None, "under(): another drive is outside, not an error")
        for label, kw in (("the CMake cache", {}), ("paths.env's # root line", {"cache": False}),
                          ("the work/ tail alone", {"cache": False, "root_line": False})):
            saved_old(**kw)
            try:
                old, c = heal()
            except ValueError as e:
                old, c = None, None
                check(False, f"heal_moved_paths raised with the game on another drive ({label}): {e}")
            if c:
                check(old and c.paths["eboot"] == str(work / "prep/EBOOT.elf") and
                      c.paths["psarc"] == str(work / "prep/data_ps3.psarc") and c.paths["game"] == str(other),
                      f"a moved folder is found from {label}, the game folder elsewhere kept: {old} {c.paths}")
                saved = firstrun.read_paths(str(work))
                check(saved["eboot"] == str(work / "prep/EBOOT.elf") and
                      firstrun.read_paths_root(str(work)) == str(new_root),
                      f"paths.env then holds the new place and this folder ({label}): {saved}")
        saved_old()
        mine = tmp / "mine.elf"
        mine.write_text("m")
        old, c = heal({"eboot": str(mine)})
        check(c.paths["eboot"] == str(mine), f"an EBOOT given as an option stays the run's: {c.paths['eboot']}")
    finally:
        os.path.relpath = real_relpath
    check(firstrun.own_tail("C:\\Games\\ProjectVekta\\work\\prep\\EBOOT.elf") ==
          os.path.join("work", "prep", "EBOOT.elf") and firstrun.own_tail("/x/y/EBOOT.elf") is None,
          "own_tail: a Windows path's work/ tail, nothing for a path outside Game/ or work/")

    # an error before the steps: RESULT ok=0 with the reason, and the crash log as the LOG line
    status = tmp / "status.txt"
    real_main = firstrun.main
    firstrun.main = lambda argv=None: (_ for _ in ()).throw(RuntimeError("boom"))
    try:
        rc = firstrun.guarded_main(["--root", str(new_root), "--status-file", str(status)])
    finally:
        firstrun.main = real_main
    text = status.read_text() if status.exists() else ""
    check(rc == 1 and "RESULT ok=0 step=start" in text and "REASON the first run stopped on an error: RuntimeError: boom"
          in text and text.startswith("LOG ") and (work / "logs/firstrun-crash.log").is_file(),
          f"a crash before the steps still writes the status: {text!r}")

    # the release folder: no ps3recomp.pin and no git, the patched tree's .patchset names the patch (not "unknown")
    (work / "ps3recomp-patched").mkdir()
    (work / "ps3recomp-patched/.patchset").write_text("95072bcd0674440a-ae92407\n")
    c = firstrun.Ctx(root=str(new_root), paths={}, work=str(work))
    check(c.pin() == "95072bcd0674440a-ae92407", f"the release folder's patch hash ends in its patch set: {c.pin()}")

# CO10 / #213: the game's folder inside the port folder (a Steam Deck player kept the disc folder there; the build that
# stopped was the memory one fixed for #209). The steps run and skip as with a game folder elsewhere, nothing walks into
# it, and a port folder moved with the game inside points the saved paths at the game's new place.
with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    root, outside = fake_tree(tmp)
    game = root / "KILLZONE disc"
    shutil.move(str(outside), str(game))
    rc, out, calls, _, _ = run(root, game)
    pip = ["pip"] if firstrun.cmd_venv(ctx(root, game)) else []
    check(rc == 0 and calls == ["check"] + pip + ["patch", "lift", "vfs", "build", "data"],
          f"a game folder inside the port folder builds: {calls} {out[-300:]}")
    rc, out, calls, _, _ = run(root, game)
    check(rc == 0 and calls == ["check", "build", "data"], f"... and a second run skips as usual: {calls}")
    for part in ("files", "patch", "lift", "vfs"):
        before = ctx(root, game).part(part)
        (game / "extra.bin").write_text("a file the player added next to the game")
        check(ctx(root, game).part(part) == before, f"the {part} inputs do not read the game folder's other files")
        (game / "extra.bin").unlink()
    moved = tmp / "moved" / "tree"
    moved.parent.mkdir()
    shutil.move(str(root), str(moved))
    shutil.rmtree(moved / "work" / "build", ignore_errors=True)   # the paths.env # root line alone gives the move away
    c = firstrun.Ctx(root=str(moved), paths=firstrun.resolve_paths(str(moved), str(moved / "work"), {}),
                     work=str(moved / "work"))
    old = firstrun.heal_moved_paths(c)
    check(old == str(root) and c.paths["game"] == str(moved / "KILLZONE disc") and
          c.paths["eboot"] == str(moved / "KILLZONE disc" / "EBOOT.elf"),
          f"a moved port folder with the game inside finds the game in its new place: {old} {c.paths}")

# check-game-files.py names a missing saved file in another copy of the port folder as a moved folder
import importlib.util  # noqa: E402
_spec = importlib.util.spec_from_file_location("check_game_files", ROOT / "tools" / "check-game-files.py")
cgf = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(cgf)
check("moved or renamed" in cgf.moved_note("/old/ProjectVekta/work/prep/EBOOT.elf", "/new/ProjectVekta"),
      "a missing file in another port folder's work/ is called a moved folder")
check(cgf.moved_note("/new/ProjectVekta/work/prep/EBOOT.elf", "/new/ProjectVekta") == "" and
      cgf.moved_note("/d/RPCS3/EBOOT.elf", "/new/ProjectVekta") == "" and cgf.moved_note("/x/work/a", "") == "",
      "no such note in this folder, outside Game/ and work/, or without --root")

# An EBOOT.elf given by hand that is the tested one but for the SDK version word of a copy signed again for an older
# system software (measured 2026-12-05): the first run makes the tested file from it in work/prep and builds from that
# one; check-game-files.py, which only reads, names it. Stand-in ELFs; the US edition's size and hash swapped for theirs.
import hashlib  # noqa: E402
import fake_game_files  # noqa: E402
em = firstrun.edition_map()
tested = fake_game_files.eboot_elf(em.SDK_VERSION)
resigned = fake_game_files.eboot_elf(0x00330001)
real_us = dict(em.EDITIONS["US"])
em.EDITIONS["US"]["eboot"] = (len(tested), hashlib.sha256(tested).hexdigest())
try:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        root, game = fake_tree(tmp)
        (game / "EBOOT.elf").write_bytes(resigned)
        rc, out, calls, r, raw = run(root, game)
        made = root / "work" / "prep" / "EBOOT.elf"
        check(rc == 0 and made.is_file() and made.read_bytes() == tested and (game / "EBOOT.elf").read_bytes() == resigned,
              f"a re-signed copy's EBOOT.elf: the tested file is made in work/prep, the player's is only read: {out[-300:]}")
        check(f"eboot={made}" in " ".join(raw) and firstrun.read_paths(str(root / "work")).get("eboot") == str(made),
              f"the steps and paths.env get the file that was made: {raw}")
        check("signed again" in out and "3.30" in out, f"and the first run says so: {out[:400]}")
        c = ctx(root, game)
        c.paths["eboot"] = str(made)
        check(firstrun.before_check(c) is None and c.paths["eboot"] == str(made), "the tested file is left as it is")
        (game / "EBOOT.elf").write_bytes(resigned[:-1] + b"X")
        c = ctx(root, game)
        made.unlink()
        check(firstrun.before_check(c) is None and c.paths["eboot"] == str(game / "EBOOT.elf") and not made.exists(),
              "a file that differs in any other byte is left for the check to refuse")
        (game / "EBOOT.elf").write_bytes(resigned)
        real_files, real_argv, so = cgf.FILES, sys.argv, sys.stdout
        try:
            sys.argv = ["check-game-files.py"]
            for name, data, want_rc in (("resigned", resigned, 1), ("tested", tested, 0)):
                (tmp / name).write_bytes(data)
                cgf.FILES = [("EBOOT.elf", str(tmp / name), *em.EDITIONS["US"]["eboot"], b"\x7fELF", True, "the EBOOT")]
                sys.stdout = io.StringIO()
                rc = cgf.main()
                text = sys.stdout.getvalue()
                sys.stdout = so
                check(rc == want_rc and ("DIFFERENT EBOOT.elf" in text and "signed again" in text
                                         and "work/prep/EBOOT.elf" in text if want_rc else "ok       EBOOT.elf" in text),
                      f"check-game-files on the {name} file: {rc} {text}")
        finally:
            cgf.FILES, sys.argv, sys.stdout = real_files, real_argv, so
finally:
    em.EDITIONS["US"] = real_us

# An install up to 0.8.x (the disc or the disc package) left KZ_PSARC unset and used the plaintext the port had
# decrypted and checked in work/edat-cache. Since 0.9.0 the port decrypts nothing (patch 4023): the first run checks
# that plaintext again and moves it to work/prep/data_ps3.psarc. A stand-in archive; the US size and hash swapped.
fake_psarc = b"PSAR" + bytes(range(60))
real_us = dict(em.EDITIONS["US"])
em.EDITIONS["US"]["psarc"] = (len(fake_psarc), hashlib.sha256(fake_psarc).hexdigest())
try:
    with tempfile.TemporaryDirectory() as tmp:
        tmp = pathlib.Path(tmp)
        root, game = fake_tree(tmp)
        (game / "data_ps3.psarc").unlink(missing_ok=True)
        cache = root / "work" / "edat-cache"
        cache.mkdir(parents=True, exist_ok=True)
        dec = cache / "0123456789abcdef.dec"
        dec.write_bytes(fake_psarc[:-1] + b"X")
        (cache / "data_ps3.psarc.ok").write_text(f"{dec}\n")
        c = ctx(root, game)
        check(firstrun.before_check(c) is None and dec.is_file() and c.paths["psarc"] == str(game / "data_ps3.psarc"),
              "an earlier plaintext that is not the tested archive is left where it is")
        dec.write_bytes(fake_psarc)
        c = ctx(root, game)
        said = firstrun.before_check(c)
        made = root / "work" / "prep" / "data_ps3.psarc"
        check(said and "earlier version" in said and c.paths["psarc"] == str(made) and made.read_bytes() == fake_psarc
              and not dec.exists(), f"an upgrade takes the checked plaintext of work/edat-cache: {said} {c.paths}")
        check(firstrun.before_check(c) is None, "and leaves a given data_ps3.psarc alone")
        # --disc on an upgrade: that archive is taken before the disc route runs, whose Windows guard looks for it
        made.replace(dec)
        seen = []

        def disc_prepare(work, disc, log=None, step=None):
            seen.append(os.path.isfile(os.path.join(work, "prep", "data_ps3.psarc")))
            return {"status": "problems", "problems": [{"text": "stand-in"}]}
        real_disc, so = firstrun.rpcs3_disc, sys.stdout
        firstrun.rpcs3_disc = lambda: type("M", (), {"prepare": staticmethod(disc_prepare)})
        sys.stdout, real_err, sys.stderr = io.StringIO(), sys.stderr, io.StringIO()
        try:
            firstrun.main(["--root", str(root), "--game", str(game), "--disc", str(tmp / "disc")])
        finally:
            firstrun.rpcs3_disc, sys.stdout, sys.stderr = real_disc, so, real_err
        check(seen == [True] and made.read_bytes() == fake_psarc, f"--disc sees the upgrade's archive in work/prep: {seen}")
finally:
    em.EDITIONS["US"] = real_us

# issue #193 (second report): on Windows os.replace fails while the setup reads the status file; the RESULT line
# must still arrive (it was lost with the two lines before it, and the setup's page waited for ever)
with tempfile.TemporaryDirectory() as tmp:
    st = os.path.join(tmp, "status")
    r = firstrun.Runner(firstrun.Ctx(root=tmp, paths={}, work=tmp), [], None, out=io.StringIO(), status_file=st)
    r.emit("LOG x.log", to_log=False)
    real_replace, fails_left = firstrun.os.replace, [5]

    def busy_replace(a, b):
        if fails_left[0] > 0:
            fails_left[0] -= 1
            raise PermissionError(13, "The process cannot access the file because it is being used")
        return real_replace(a, b)

    firstrun.os.replace = busy_replace
    try:
        r.emit("RESULT ok=1 step=- elapsed=202", to_log=False)
    finally:
        firstrun.os.replace = real_replace
    check(open(st).read().splitlines()[:2] == ["LOG x.log", "RESULT ok=1 step=- elapsed=202"],
          f"the RESULT line survives a status file held open for a while: {open(st).read()!r}")

# The disc package's archive is made by the data step, after the lift and the build: its appearing must not make the
# next run lift again (the lift's marker follows the game and the EBOOT only), and the stamp takes the new archive.
names = [st.name for st in firstrun.STEPS]
check(names.index("data") > names.index("compile"), f"data runs after the build: {names}")
check([st.keys for st in firstrun.STEPS if st.name == "lift"][0][0] == "game", "the lift's marker leaves the archive out")
with tempfile.TemporaryDirectory() as t:
    t = pathlib.Path(t)
    (t / "g").mkdir()
    (t / "EBOOT.elf").write_bytes(b"elf")
    c = firstrun.Ctx(root=str(ROOT), paths={"game": str(t / "g"), "eboot": str(t / "EBOOT.elf"),
                                            "psarc": str(t / "data_ps3.psarc")}, work=str(t / "work"))
    g0, f0 = c.part("game"), c.part("files")
    (t / "data_ps3.psarc").write_bytes(b"PSAR")
    [st for st in firstrun.STEPS if st.name == "data"][0].after(c)
    check(c.part("files") != f0 and firstrun.Ctx(root=str(ROOT), paths=dict(c.paths), work=c.work).part("game") == g0,
          "after the data step the files' hash is taken again, and the lift's stays the same")

# The PC check before --copy, --disc and --rpcs3 (it ran only in the question's confirmation: the launchers' --prepare,
# the setup and RecompLauncher never ran it): a failed item ends the run with its fix as the REASON (step=precheck),
# a warning goes to the log, and GitHub is asked only when this run downloads the official RPCS3
with tempfile.TemporaryDirectory() as tmp:
    tmp = pathlib.Path(tmp)
    root = tmp / "port"
    (root / "work").mkdir(parents=True)
    (root / "VERSION").write_text("0.9.0\n")
    seen, prepared = [], []

    class Pre:
        items = []

        @staticmethod
        def check(root_, work, game=None, need_bytes=None, online=False):
            seen.append({"game": game, "need": need_bytes, "online": online})
            return list(Pre.items)

    class In:
        need_rpcs3 = 1

        @staticmethod
        def identify(path, rap=None, work=None):
            return {"kind": "iso", "result": "ok", "path": path, "need_bytes": 4 << 30, "need_rpcs3": In.need_rpcs3,
                    "message": "An image."}

        @staticmethod
        def prepare(work, ident, exe=None, log=None, step=None):
            prepared.append(ident["path"])
            return {"status": "problems", "problems": [{"text": "stand-in stops here"}]}

    class Rd:
        have = None

        @staticmethod
        def installed_exe(work):
            return Rd.have

    real = (firstrun.precheck, firstrun.intake, firstrun.rpcs3_disc)
    firstrun.precheck, firstrun.intake, firstrun.rpcs3_disc = (lambda: Pre), (lambda: In), (lambda: Rd)
    so, se = sys.stdout, sys.stderr

    def main(*args):
        st = tmp / "status.txt"
        st.unlink(missing_ok=True)
        sys.stdout, sys.stderr = io.StringIO(), io.StringIO()
        try:
            rc = firstrun.main(["--root", str(root), "--status-file", str(st), *args])
        finally:
            sys.stdout, sys.stderr = so, se
        logs = sorted((root / "work" / "logs").glob("firstrun-*.log"))
        return rc, st.read_text(), logs[-1].read_text() if logs else ""
    try:
        Pre.items = [{"item": "space", "status": "fail", "detail": "C: 2.0 GB free",
                      "fix": "Free at least 5.0 GB on C:, then start again."},
                     {"item": "vulkan", "status": "warn", "detail": "no loader", "fix": "Install a driver."}]
        rc, status, log = main("--copy", str(tmp / "kz.iso"))
        check(rc == 1 and "RESULT ok=0 step=precheck" in status and
              "REASON Free at least 5.0 GB on C:, then start again." in status and not prepared,
              f"--copy: a failed PC check stops before the copy, its fix is the REASON: {status!r}")
        check("precheck: vulkan" in log and "Install a driver." in log and "REASON Install a driver." not in status,
              "a warning goes to the log only")
        check(seen[-1] == {"game": str(tmp / "kz.iso"), "need": 4 << 30, "online": True},
              f"the check gets intake's bytes and the copy, and GitHub only for the RPCS3 download: {seen[-1]}")
        Rd.have = ["rpcs3"]
        main("--disc", str(tmp / "disc"))
        check(seen[-1]["online"] is False, "RPCS3 already in work/: no GitHub request")
        Rd.have, In.need_rpcs3 = None, 0
        main("--rpcs3", str(tmp / "rpcs3"))
        check(seen[-1]["online"] is False, "the player's own RPCS3: no download, no GitHub request")
        Pre.items = [{"item": "cpu", "status": "fail", "detail": "x86-64-v2", "fix": "This processor is too old."}]
        rc, status, _ = main("--copy", str(tmp / "kz.iso"))
        import launch  # noqa: E402
        reasons = [ln[7:] for ln in status.splitlines() if ln.startswith("REASON ")]
        check(launch.classify("precheck", reasons, rc) == launch.EXIT_CPU,
              f"a CPU the build cannot use is the launcher's CPU exit code: {reasons}")
        Pre.items = [{"item": "space", "status": "fail", "detail": "", "fix": "Free at least 1.0 GB on C:."}]
        (root / "work" / "paths.env").write_text("")
        rc, status, log = main("--copy", str(tmp / "kz.iso"))
        check("step=precheck" not in status and prepared and "precheck: space" in log,
              f"a run that resumes is not stopped for space (its files are in work/ already): {status!r}")
        import install_record  # noqa: E402
        rec = install_record.read(str(root / "work"))
        check(rec and rec[-1].get("copy") == "iso" and rec[-1].get("step") == "copy",
              f"--copy records intake's kind of copy (it recorded \"copy\"): {rec[-1:]}")
    finally:
        firstrun.precheck, firstrun.intake, firstrun.rpcs3_disc = real

print("test_firstrun:", "FAIL" if fails else "ok")
sys.exit(1 if fails else 0)

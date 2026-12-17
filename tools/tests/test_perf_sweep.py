#!/usr/bin/env python3
"""Host test for the sweep (tools/perf/sweep.py, tools/perf/sweep.tsv): no game, no GPU, files only in a temporary
folder. The checked-in list holds the campaign's 36 sections (4,4,3,4,4,3,3,3,2,2,4 per level) and the 37 mode and
map cells (8,8,6,5,5,5 per mode), names unique; a malformed or duplicated row is refused; a pattern or a kind selects
cells and one that names none is refused; each cell's input walks its rows on the menus (DOWN to the level and the
section on the level list, to the mode and the map on Battlefields' lists) and ends with the 64 s measured between
marks A and B; the verdict passes a 60 ticks/s span with the game alive and fails the rest; a cell's .run.json and
results.tsv line are written beside its log; a dry run prints every cell's files and input and skips the cells
already done; a run refuses the player's work/vfs and the mp cells refuse to start without --save."""
import json
import os
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "perf"))
import sweep  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


def run(*args, env=None):
    return subprocess.run([sys.executable, os.path.join(ROOT, "tools/perf/sweep.py"), *args], capture_output=True,
                          text=True, env=env)


rows = sweep.load()
camp = [r for r in rows if r["kind"] == "campaign"]
mp = [r for r in rows if r["kind"] == "mp"]
check(len(camp) == 36 and len(mp) == 37, f"{len(camp)} campaign and {len(mp)} mp cells, not 36 and 37")
per_level = [sum(1 for r in camp if r["row1"] == k) for k in range(11)]
check(per_level == [4, 4, 3, 4, 4, 3, 3, 3, 2, 2, 4], f"sections per level {per_level}")
per_mode = [sum(1 for r in mp if r["row1"] == k) for k in range(6)]
check(per_mode == [8, 8, 6, 5, 5, 5], f"maps per mode {per_mode}")
check(all(r["row2"] == i for k in range(11) for i, r in enumerate(x for x in camp if x["row1"] == k)),
      "a level's sections are not rows 0, 1, ... in order")
check(len({r["name"] for r in rows}) == 73, "cell names are not unique")

with tempfile.TemporaryDirectory() as tmp:
    for bad, why in (("c1.1\tcampaign\t0\t0\tL1\nc1.1\tcampaign\t0\t1\tL1b\n", "a duplicated name"),
                     ("c1.1\tcoop\t0\t0\tL1\n", "an unknown kind"),
                     ("c1.1\tcampaign\tx\t0\tL1\n", "a row not a number"),
                     ("c1.1\tcampaign\t0\t0\n", "four columns")):
        p = os.path.join(tmp, "bad.tsv")
        with open(p, "w") as f:
            f.write("# comment\nname\tkind\trow1\trow2\tlabel\n" + bad)
        try:
            sweep.load(p)
            check(False, f"a list with {why} was read")
        except ValueError:
            pass

    check([r["name"] for r in sweep.select(rows, ["c3.*"])] == ["c3.1", "c3.2", "c3.3"], "c3.* selects Level 3")
    check(len(sweep.select(rows, ["mp"])) == 37 and len(sweep.select(rows, [])) == 73, "kind or empty selection")
    check([r["name"] for r in sweep.select(rows, ["mp-SD-2", "c1.1"])] == ["c1.1", "mp-SD-2"], "list order kept")
    try:
        sweep.select(rows, ["c12.*"])
        check(False, "a pattern naming no cell was accepted")
    except ValueError:
        pass

    def downs(st):   # the DOWN presses in a row, between other steps
        runs, n = [], 0
        for s in st:
            if s[0] == "press" and s[1] == sweep.DOWN:
                n += 1
            elif s[0] == "press" and n:
                runs.append(n)
                n = 0
        return runs

    c = next(r for r in rows if r["name"] == "c3.2")
    st = sweep.steps(c)
    check(downs(st) == [2, 1], f"c3.2: DOWN runs {downs(st)}, not [2, 1] (level row 2, section row 1)")
    check(("until", sweep.PLAY, 240) in st, "a campaign cell does not wait for the level's scripts")
    m = next(r for r in rows if r["name"] == "mp-DOM-4")
    st = sweep.steps(m)
    check(downs(st) == [1, 2, 3], f"mp-DOM-4: DOWN runs {downs(st)}, not [1, 2, 3] (Battlefields, mode 2, map 3)")
    check(("until", sweep.PLAY, 240) in st, "an mp cell does not wait for the map's scripts")
    a, b = st.index(("mark", "A")), st.index(("mark", "B"))
    check(sum(s[1] for s in st[a:b] if s[0] == "sleep") == 64, "the measured span is not 64 s")
    check(st[b - 1] == ("stick", "128 128 128 128") and ("shot", "play1") == st[-1], "sticks centred, play1 at the end")

    ok = sweep.verdict({"A": (100, 6000, 6000), "B": (160, 9590, 9600)}, True)
    check(ok[0] and abs(ok[1] - 59.83) < 0.01 and ok[2] == 60.0, f"a 60 ticks/s span fails: {ok}")
    check(not sweep.verdict({"A": (100, 6000, 6000), "B": (160, 9590, 9600)}, False)[0], "a dead game passes")
    check(not sweep.verdict({"A": (100, 6000, 6000), "B": (160, 7000, 7000)}, True)[0], "a slow game clock passes")
    check(not sweep.verdict({"A": None, "B": None}, True)[0], "no stats passes")
    check(not sweep.verdict({}, True, reached=False)[0], "a level never in play passes")

    out = os.path.join(tmp, "out")
    os.makedirs(out)
    with open(os.path.join(out, "c1.1.log"), "w") as f:
        f.write("[kz-sys] os: Linux\n[RSX vulkan] gpu: Test GPU (driver 1.2.3)\n")
    binary = os.path.join(tmp, "KZ1HD")
    with open(binary, "wb") as f:
        f.write(b"not a game")
    line = sweep.finish(camp[0], out, binary, True, 59.8, 60.0, "in play")
    check(line.startswith("c1.1\tLevel 1, section 1\tPASS\t59.8\t60.0"), f"results line {line!r}")
    with open(os.path.join(out, "c1.1.run.json")) as f:
        j = json.load(f)
    check(j["gpu"] == "Test GPU (driver 1.2.3)" and j["binary"]["name"] == "KZ1HD" and j["log"] == "c1.1.log" and
          j["note"].startswith("sweep c1.1 (Level 1, section 1): PASS, 59.8 fps"), f"c1.1.run.json: {j}")
    with open(os.path.join(out, "results.tsv")) as f:
        res = f.read().splitlines()
    check(res[0].startswith("cell\t") and len(res) == 2, f"results.tsv: {res}")

    r = run("--out", out, "--dry-run", "c1.*", "mp-DD-5")
    lines = r.stdout.splitlines()
    check(r.returncode == 0 and len(lines) == 5, f"dry run: {r.returncode} {r.stdout} {r.stderr}")
    check(lines[0].startswith("c1.1 (Level 1, section 1): done, kept") and "c1.2 (Level 1, section 2): run: " +
          os.path.join(out, "c1.2") in lines[1], f"dry run states: {lines[:2]}")
    check("press 0x0040 x4; press 0x0040 x4; press 0x0040 x4; press 0x0040 x4; sleep 2; shot menu" in lines[4],
          f"dry run of mp-DD-5 does not walk to map row 4: {lines[4][:300]}")
    check(not os.path.exists(os.path.join(out, "c1.2.log")), "a dry run wrote a log")
    check(run("--list").stdout.count("\n") == 73, "--list does not print 73 cells")
    check(run("--list", "c99").returncode != 0, "--list of an unknown cell exits 0")

    work = os.path.join(tmp, "work")
    os.makedirs(os.path.join(work, "vfs/PS3_GAME/USRDIR"))
    open(os.path.join(work, "vfs/PS3_GAME/USRDIR/EBOOT.elf"), "w").close()
    env = dict(os.environ, KZ_WORK=work)
    r = run("--out", out, "--vfs", os.path.join(work, "vfs"), "c1.2", env=env)
    check(r.returncode != 0 and "player's run folder" in r.stderr, f"the player's vfs was accepted: {r.stderr}")
    test_vfs = os.path.join(tmp, "vfs-test")
    os.makedirs(os.path.join(test_vfs, "PS3_GAME/USRDIR"))
    open(os.path.join(test_vfs, "PS3_GAME/USRDIR/EBOOT.elf"), "w").close()
    r = run("--out", out, "--vfs", test_vfs, "mp-DM-1", env=env)
    check(r.returncode != 0 and "--save" in r.stderr, f"an mp cell started without --save: {r.stderr}")
    check(not os.path.exists(os.path.join(test_vfs, "kz1hd_pc.ini")), "a refused run touched the test VFS")
    # a test VFS of hard links into work/vfs: rewriting its ini leaves the player's ini alone
    player_ini = os.path.join(work, "vfs", "kz1hd_pc.ini")
    with open(player_ini, "w") as f:
        f.write("display=fullscreen\n")
    os.link(player_ini, os.path.join(test_vfs, "kz1hd_pc.ini"))
    sweep.prepare_vfs(test_vfs, camp[0], None)
    with open(player_ini) as f:
        check(f.read() == "display=fullscreen\n", "the test VFS's ini was written through a hard link")
    with open(os.path.join(test_vfs, "kz1hd_pc.ini")) as f:
        check("resolution=1280x720\n" in f.read(), "the test VFS's ini was not rewritten")

# stopping a cell kills the game, not only the `timeout` that forked it (the 2026-12-17 full sweep
# left every game running until systemd-oomd killed the lot)
p = sweep.launch(["timeout", "-s", "KILL", "60", "sleep", "300"])
child = None
for _ in range(100):
    with open(f"/proc/{p.pid}/task/{p.pid}/children") as f:
        kids = f.read().split()
    if kids:
        child = int(kids[0])
        break
    time.sleep(0.02)
check(child is not None, "the stand-in game did not start")
sweep.stop(p)
time.sleep(0.2)
gone = child is None or not os.path.exists(f"/proc/{child}") or \
    open(f"/proc/{child}/stat").read().split(")")[1].split()[0] == "Z"
check(gone, f"the game ({child}) outlived its cell")
if child is not None and not gone:
    os.kill(child, 9)

print("test_perf_sweep:", "FAIL" if fails else "PASS")
sys.exit(1 if fails else 0)

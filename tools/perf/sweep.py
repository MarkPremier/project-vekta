#!/usr/bin/env python3
"""The sweep: every campaign section and every multiplayer mode and map cell of tools/perf/sweep.tsv opened from the
game's menus, one headless game run each, with a .run.json per cell (docs/dev/perf-bench.md, "The sweep"). Needs the
game and a GPU; not a host test (tools/tests/test_perf_sweep.py checks everything here that needs no game).

    tools/perf/sweep.py --list [CELL...]
    tools/perf/sweep.py --out DIR --dry-run [CELL...]
    tools/perf/sweep.py --out DIR --vfs TEST_VFS [--bin KZ1HD] [--save SAVEDATA] [CELL...]

CELL: a cell's name or a pattern on it (c3.*, mp-TDM-*), or a kind (campaign, mp); none = all 73. Each cell: the test
VFS's kz1hd_pc.ini rewritten (1280x720, 60 fps limit, V-Sync off) and its savedata replaced (campaign: none, a fresh
profile with KZ_UNLOCK_LEVELS=1 and KZ_DEBUG_MENU=1, whose main menu then opens a list of every level and its
sections on SQUARE; mp: a copy of --save, a savedata folder, put under the name its PARAM.SFO gives as route_play.sh
does), the menus walked on PAD_FILE, then 64 s measured in play while the player walks and turns (PAD_STICK_FILE),
God mode (KZ_DEBUG_GOD). The cell passes when the game is alive at the end of the 64 s and the game clock ran at 60
ticks a second (within 3 %) over them; fps is the flips over the same span ([kz-stats]).
Files in DIR, per cell: <name>.log (the game's output), <name>.driver.txt (each step, with the [kz-stats] line at the
marks), <name>.run.json (tools/perf/run_manifest.py: commit, binary, GPU and driver, the session; the note holds the
result), <name>.<shot>.ppm (PS3RECOMP_VK_DUMP_TRIGGER: the menu where the cell is picked, play0 and play1 at the start
and end of the 64 s); results.tsv, a line per cell. A cell with its .run.json in DIR is not run again (the sweep can
be restarted); delete the file to redo it.
Each cell waits for the shared benchmark lock (BENCH_LOCK, default $KZ_WORK/bench.lock or work/bench.lock: one game at
a time on the machine), then until the CPU package is under --cool degrees (lm-sensors' "Package id 0"; 0 = no wait),
and runs on --cores. The game's other variables come from the environment (an A/B of a switch: export it).
"""
import argparse
import fcntl
import fnmatch
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, "tools"))
import edition_map  # noqa: E402
import run_manifest  # noqa: E402

COLS = ("name", "kind", "row1", "row2", "label")
START, X, SQ, DOWN = 0x0008, 0x4000, 0x8000, 0x0040
EDITIONS = ("NPUA80856", "BCUS98116", "NPEA00418", "BCES01743")
INI = {"display": "window", "resolution": "1280x720", "fps_limit": "60", "vsync": "off", "intro": "off",
       "widescreen": "on", "aspect": "auto", "scale": "100", "upscaler": "linear", "temporal": "off", "overlay": "off",
       "reflex": "off", "controllers": "merged", "antialiasing": "mlaa"}
HZ = 60   # the game clock at the 60 fps limit (pc_tick_hz)
PLAY = r"mission scripts' OnUpdate"   # a campaign level's scripts run: the level is in play
STATS = re.compile(r"\[kz-stats\] t=(\d+)s flips=(\d+) .*?ticks=(\d+)")


def load(path=None):
    """The cells of the sweep list, in order"""
    path = path or os.path.join(HERE, "sweep.tsv")
    rows, seen = [], set()
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line or line.startswith("#") or line.startswith("name\t"):
            continue
        f = line.split("\t")
        if len(f) != len(COLS) or f[1] not in ("campaign", "mp") or not (f[2].isdigit() and f[3].isdigit()):
            raise ValueError(f"{path}: not a cell (name, kind campaign|mp, row1, row2, label): {line[:60]}")
        if f[0] in seen:
            raise ValueError(f"{path}: {f[0]} twice")
        seen.add(f[0])
        rows.append(dict(zip(COLS, f), row1=int(f[2]), row2=int(f[3])))
    return rows


def select(rows, pats):
    """The cells a pattern or a kind names, in the list's order; no pattern: all. A pattern that names none: error"""
    if not pats:
        return rows
    for p in pats:
        if not any(p == r["kind"] or fnmatch.fnmatchcase(r["name"], p) for r in rows):
            raise ValueError(f"{p}: no cell in the sweep list")
    return [r for r in rows if any(p == r["kind"] or fnmatch.fnmatchcase(r["name"], p) for p in pats)]


def steps(cell):
    """The input of one cell: ('sleep', s), ('press', mask, frames), ('until', regex, s), ('shot', label),
    ('mark', label), ('stick', "lx ly rx ry"). A press waits until the game has read the previous one, so the sleeps
    only need to cover a menu's animation. The menu paths are the 0.8.0 sweeps'."""
    if cell["kind"] == "campaign":
        # main menu > SQUARE: the level list of a build that is not a submission one (KZ_DEBUG_MENU) > level >
        # section > difficulty (the first) > character (the first)
        s = [("sleep", 28), ("press", START, 4), ("sleep", 3), ("press", X, 4), ("sleep", 3), ("press", X, 4),
             ("sleep", 4), ("press", SQ, 10), ("sleep", 4)] + [("press", DOWN, 4)] * cell["row1"] + \
            [("press", X, 10), ("sleep", 2)] + [("press", DOWN, 4)] * cell["row2"] + \
            [("sleep", 1), ("shot", "menu"), ("press", X, 30), ("sleep", 3), ("press", X, 30), ("sleep", 3),
             ("press", X, 30), ("until", PLAY, 240), ("sleep", 30)]
    else:   # main menu > Battlefields > One Player > mode > map > bots > Create
        s = [("sleep", 28), ("press", START, 4), ("sleep", 3), ("press", X, 4), ("sleep", 3), ("press", DOWN, 4),
             ("sleep", 1), ("press", X, 30), ("sleep", 4), ("press", X, 30), ("sleep", 4), ("press", X, 30),
             ("sleep", 4)] + [("press", DOWN, 4)] * cell["row1"] + [("sleep", 1), ("press", X, 30), ("sleep", 4)] + \
            [("press", DOWN, 4)] * cell["row2"] + \
            [("sleep", 2), ("shot", "menu"), ("press", X, 30), ("sleep", 4), ("press", X, 30), ("sleep", 4),
             ("press", X, 30), ("sleep", 75), ("until", PLAY, 240)]   # the map's scripts run too (2026-12-17 logs)
    walk = []
    for _ in range(4):   # 64 s: forward and turning right, then strafing left and turning left
        walk += [("stick", "128 40 170 128"), ("sleep", 8), ("stick", "60 128 90 128"), ("sleep", 8)]
    return s + [("shot", "play0"), ("mark", "A")] + walk + [("stick", "128 128 128 128"), ("mark", "B"),
                                                           ("shot", "play1")]


def fmt(step):
    k = step[0]
    if k == "press":
        return f"press 0x{step[1]:04X} x{step[2]}"
    return f"{k} {step[1]}" + (f" {step[2]}s" if k == "until" else "")


def verdict(marks, alive, reached=True):
    """(passed, fps, ticks per second, why) from the [kz-stats] (t, flips, ticks) at marks A and B"""
    a, b = marks.get("A"), marks.get("B")
    if not reached:
        return False, None, None, "the level never reached play"
    if not a or not b or b[0] <= a[0]:
        return False, None, None, "no [kz-stats] span between the marks: the game stopped before play"
    dt = b[0] - a[0]
    fps, tps = (b[1] - a[1]) / dt, (b[2] - a[2]) / dt
    if not alive:
        return False, fps, tps, "the game ended during the measured span"
    if abs(tps / HZ - 1.0) > 0.03:
        return False, fps, tps, f"game clock {tps:.1f} ticks/s, not {HZ}"
    return True, fps, tps, "in play"


def temp():
    try:
        out = subprocess.run(["sensors"], capture_output=True, text=True).stdout
    except OSError:
        return None
    m = re.search(r"Package id 0:\s+\+([\d.]+)", out)
    return float(m.group(1)) if m else None


def prepare_vfs(vfs, cell, save):
    ini = os.path.join(vfs, "kz1hd_pc.ini")
    with open(ini + ".t", "w") as f:   # a new file: a test VFS made of hard links must not write through to work/vfs
        f.writelines(f"{k}={v}\n" for k, v in INI.items())
    os.replace(ini + ".t", ini)
    sd = os.path.join(vfs, "gamedata/dev_hdd0/home/00000001/savedata")
    for e in EDITIONS:
        shutil.rmtree(os.path.join(sd, e), ignore_errors=True)
    os.makedirs(sd, exist_ok=True)
    if cell["kind"] == "mp":
        name = edition_map.sfo_fields(os.path.join(save, "PARAM.SFO")).get("SAVEDATA_DIRECTORY", "")
        if name not in EDITIONS:
            raise ValueError(f"--save: no Killzone HD PARAM.SFO (SAVEDATA_DIRECTORY '{name}')")
        shutil.copytree(save, os.path.join(sd, name))


def launch(argv, **kw):
    """Start the game in its own process group: `timeout` forks the game, so killing `timeout` alone
    leaves a hung game running (the 2026-12-17 full sweep piled them up until systemd-oomd stepped in)."""
    return subprocess.Popen(argv, start_new_session=True, **kw)


def stop(p):
    try:   # the whole group, even when `timeout` itself is already gone
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    p.wait()


def run_cell(cell, a):
    n = cell["name"]
    base = os.path.join(a.out, n)
    dump = base + ".dump"
    shutil.rmtree(dump, ignore_errors=True)
    os.makedirs(dump)
    pad, stick, trig = base + ".pad", base + ".stick", base + ".trigger"
    open(pad, "w").close()
    with open(stick, "w") as f:
        f.write("128 128 128 128\n")
    env = dict(os.environ, KZ_STATS="1", PAD_FILE=pad, PAD_STICK_FILE=stick, PS3RECOMP_VK_DUMP=dump + "/f%06u.ppm",
               PS3RECOMP_VK_DUMP_TRIGGER=trig, PS3RECOMP_VK_WINDOW="1" if a.window else "0", GCM_PARK_SKIP="1",
               PS3RECOMP_VK_GUEST_PROGRAMS="1", KZ_DEBUG_GOD="1")
    if cell["kind"] == "campaign":
        env.update(KZ_UNLOCK_LEVELS="1", KZ_DEBUG_MENU="1")
    libdir = os.path.join(os.path.dirname(a.bin), "lib")   # the pinned Linux toolchain's FFmpeg (tools/run.sh)
    if os.path.isdir(libdir):
        env["LD_LIBRARY_PATH"] = libdir + (":" + env["LD_LIBRARY_PATH"] if env.get("LD_LIBRARY_PATH") else "")
    log = base + ".log"
    marks, reached, alive = {}, True, False
    lock = open(a.lock, "a")
    fcntl.flock(lock, fcntl.LOCK_EX)
    try:
        prepare_vfs(a.vfs, cell, a.save)
        c = temp()
        while a.cool and c is not None and c >= a.cool:
            time.sleep(15)
            c = temp()
        dl = open(base + ".driver.txt", "w")
        t0 = time.time()

        def say(s):
            dl.write(f"{time.time() - t0:7.1f} {s}\n")
            dl.flush()

        say(f"{n} ({cell['label']}): package {c} C")
        with open(log, "wb") as lf:
            p = launch(["taskset", "-c", a.cores, "timeout", "-s", "KILL", str(a.secs), a.bin,
                                  os.path.join(a.vfs, "PS3_GAME/USRDIR/EBOOT.elf")],
                                 cwd=a.vfs, env=env, stdout=lf, stderr=subprocess.STDOUT)

        def text():
            with open(log, "rb") as f:
                return f.read().decode("latin1")

        def stats():
            m = STATS.findall(text())
            return tuple(map(int, m[-1])) if m else None

        try:
            for st in steps(cell):
                if p.poll() is not None:
                    say("game exited")
                    break
                k = st[0]
                if k == "sleep":
                    time.sleep(st[1])
                elif k == "until":
                    end = time.time() + st[2]
                    while time.time() < end and p.poll() is None and not re.search(st[1], text()):
                        time.sleep(0.3)
                    reached = bool(re.search(st[1], text()))
                    say(f"until {st[1]}: {'ok' if reached else 'TIMEOUT'}")
                    if not reached:
                        break
                elif k == "press":
                    end = time.time() + 20
                    while os.path.getsize(pad) and p.poll() is None and time.time() < end:
                        time.sleep(0.05)
                    if os.path.getsize(pad):
                        say("PAD NOT READ: the game is stuck")
                        break
                    with open(pad, "w") as f:
                        f.write(f"0x{st[1]:04X} {st[2]}\n")
                    time.sleep(0.35 + st[2] / 60.0)
                    say(fmt(st))
                elif k == "stick":
                    with open(stick + ".t", "w") as f:
                        f.write(st[1] + "\n")
                    os.replace(stick + ".t", stick)
                elif k == "shot":
                    before = set(os.listdir(dump))
                    open(trig, "w").close()
                    time.sleep(0.5)
                    os.remove(trig)
                    time.sleep(0.5)
                    new = sorted(set(os.listdir(dump)) - before)
                    if new:
                        os.replace(os.path.join(dump, new[-1]), f"{base}.{st[1]}.ppm")
                    say(f"shot {st[1]} ({len(new)} frames)")
                elif k == "mark":
                    marks[st[1]] = stats()
                    say(f"MARK {st[1]} | {marks[st[1]]}")
            alive = p.poll() is None
        finally:
            stop(p)
            say(f"exit {p.returncode}")
            dl.close()
    finally:
        fcntl.flock(lock, fcntl.LOCK_UN)
        lock.close()
        shutil.rmtree(dump, ignore_errors=True)
        for f in (pad, stick, trig):
            if os.path.exists(f):
                os.remove(f)
    ok, fps, tps, why = verdict(marks, alive, reached)
    return finish(cell, a.out, a.bin, ok, fps, tps, why)


def finish(cell, out, binary, ok, fps, tps, why):
    """The cell's .run.json and its results.tsv line; returns the line"""
    n = cell["name"]
    res = (f"{n}\t{cell['label']}\t{'PASS' if ok else 'FAIL'}\t{'-' if fps is None else f'{fps:.1f}'}\t"
           f"{'-' if tps is None else f'{tps:.1f}'}\t{why}")
    note = (f"sweep {n} ({cell['label']}): {'PASS' if ok else 'FAIL'}, "
            f"{'-' if fps is None else f'{fps:.1f}'} fps, {'-' if tps is None else f'{tps:.1f}'} ticks/s; {why}")
    with open(os.path.join(out, n + ".run.json"), "w", encoding="utf-8") as f:
        json.dump(run_manifest.manifest(os.path.join(out, n + ".log"), binary, None, note), f, indent=1,
                  sort_keys=True)
        f.write("\n")
    path = os.path.join(out, "results.tsv")
    new = not os.path.exists(path)
    with open(path, "a", encoding="utf-8") as f:
        if new:
            f.write("cell\tlabel\tresult\tfps\tticks_per_s\twhy\n")
        f.write(res + "\n")
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cells", nargs="*")
    ap.add_argument("--list", action="store_true", help="print the cells and stop")
    ap.add_argument("--out")
    ap.add_argument("--dry-run", action="store_true", help="print each cell's files and input; run nothing")
    ap.add_argument("--vfs", help="a test VFS (never work/vfs): its kz1hd_pc.ini and savedata are replaced")
    ap.add_argument("--bin", default=os.path.join(os.environ.get("KZ_WORK") or os.path.join(ROOT, "work"),
                                                  "build/KZ1HD"))
    ap.add_argument("--save", help="a savedata folder with a Killzone HD profile: the start of the mp cells")
    ap.add_argument("--cores", default="0-3")
    ap.add_argument("--cool", type=float, default=75.0)
    ap.add_argument("--secs", type=int, default=600, help="the most one cell's game may run")
    ap.add_argument("--window", action="store_true", help="a window instead of headless")
    ap.add_argument("--lock", default=os.environ.get("BENCH_LOCK") or os.path.join(
        os.environ.get("KZ_WORK") or os.path.join(ROOT, "work"), "bench.lock"))
    a = ap.parse_args(argv)
    try:
        cells = select(load(), a.cells)
    except ValueError as e:
        sys.exit(f"sweep.py: {e}")
    if a.list:
        for c in cells:
            print(f"{c['name']}\t{c['kind']}\t{c['label']}")
        return 0
    if not a.out:
        sys.exit("sweep.py: --out is needed")
    a.out = os.path.abspath(a.out)
    todo = [c for c in cells if not os.path.exists(os.path.join(a.out, c["name"] + ".run.json"))]
    if a.dry_run:
        for c in cells:
            state = "run" if c in todo else "done, kept"
            print(f"{c['name']} ({c['label']}): {state}: {os.path.join(a.out, c['name'])}.log .driver.txt "
                  f".run.json; {'; '.join(fmt(s) for s in steps(c))}")
        return 0
    if not a.vfs or not os.path.isfile(os.path.join(a.vfs, "PS3_GAME/USRDIR/EBOOT.elf")):
        sys.exit("sweep.py: --vfs must be a test VFS with PS3_GAME/USRDIR/EBOOT.elf")
    a.vfs = os.path.abspath(a.vfs)
    work = os.environ.get("KZ_WORK") or os.path.join(ROOT, "work")
    if os.path.realpath(a.vfs) == os.path.realpath(os.path.join(work, "vfs")):
        sys.exit("sweep.py: --vfs is the player's run folder: use a test copy")
    if any(c["kind"] == "mp" for c in todo) and not (a.save and os.path.isfile(os.path.join(a.save, "PARAM.SFO"))):
        sys.exit("sweep.py: the mp cells need --save, a savedata folder with its PARAM.SFO")
    a.bin = os.path.abspath(a.bin)
    os.makedirs(a.out, exist_ok=True)
    bad = 0
    for c in todo:
        r = run_cell(c, a)
        bad += "\tFAIL\t" in r
        print(r, flush=True)
    print(f"sweep: {len(todo) - bad} of {len(todo)} cells passed ({len(cells) - len(todo)} kept from before)")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())

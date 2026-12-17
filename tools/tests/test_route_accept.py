#!/usr/bin/env python3
"""Host test for the route registry and the acceptance of replays (tools/perf/routes.py, tools/perf/routes.tsv) and
for its use in tools/perf/ab_report.py. Synthetic [route] logs in a temporary folder, no game, no GPU.

A replay passes only with a full replay, the registered frame and event counts, position differences within the
registered bound and an accepted outcome: none, or the first difference (lowest route line) as a registered signature.
Another generator's difference, a soak loop, a stuck replay and CRLF line endings are each judged right. ab_report.py counts a pair only when both runs pass
and exits 1 when one fails. The checked-in registry must parse and use only the documented signature forms."""
import json
import os
import re
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "perf"))
import routes  # noqa: E402

fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


def log(fps=120.0, frames=1000, events=4000, of=None, diffs=(), loose=False, how="ended", pos=(0, "0"), tag="replay"):
    """A replay log as route.cpp writes it; diffs: lines before the summary"""
    of = events if of is None else of
    return ("[route] replaying from the player's first tick\n" + "".join(d + "\n" for d in diffs) +
            f"[perf] replay: {frames} presents in 10.00 s = {fps:.1f} fps; ms p50 8.00 p90 9.00 p99 10.00 p99.9 11.00 "
            "max 12.00; 1% low 50.0 fps, 0.1% low 40.0 fps; 3 stutters (> 2x median)\n"
            f"[route] {tag} {how}: {frames} frames in 10.00 s = {fps:.1f} fps, 1% low 50.0 fps, {pos[0]} position "
            f"differences (at most {pos[1]}), {events} of {of} events" + (" (loose: desynced, the rest replayed as input only)" if loose else "")
            + "\n")


RNG = "[route] random state 0x012D8018 differs at line 2804 after 808 frames: recorded 42141ae6, now 0958197a"
RNG_F = "[route] random state differs as frame 808 starts (line 2805): recorded c40eabd8, now 0de29065"
RNG2 = "[route] second random state differs as frame 8641 starts (line 29956): recorded 73dab02b, now 494e68fc"
POS = "[route] position differs at line 35191 after 10112 frames: recorded 1 2 3, now 1 2 4"
DESYNC = "[route] first desync at line 31232 after 8976 frames (the game asked for a frame, the route has a pad read): going on loose"
REG = ("# test registry\n" + "\t".join(routes.COLS) + "\n" +
       "r1\t1\tLevel 1\t144\tyes\tab\t1000\t4000\tnone,rng@2804=0958197a,rng2@29956=494e68fc\t2399/0.319\t-\tsave\tnotes\n"
       "src\t1\tLevel 1\t60\tno\tsource\t-\t-\t-\t-\t-\tsave\tnotes\n"
       "nonone\t1\tLevel 1\t60\tyes\tab\t1000\t4000\trng2@307=949ff527\t-\t-\tsave\tnotes\n")

with tempfile.TemporaryDirectory() as t:
    reg = os.path.join(t, "routes.tsv")
    open(reg, "w").write(REG)
    os.environ["KZ_ROUTE_REGISTRY"] = reg
    rows = routes.load()
    r1 = rows["r1"]

    def acc(text, row=r1):
        return routes.accept(text, row)

    # accepted outcomes; the first difference is the lowest route line, wherever it is printed
    check(acc(log()) == (True, "none"), "an exact replay passes")
    check(acc(log(diffs=(RNG, RNG_F, POS))) == (True, "rng@2804=0958197a"), "the 0x012D8018 fork at line 2804 passes")
    check(acc(log(diffs=(POS, RNG2))) == (True, "rng2@29956=494e68fc"), "the second fork at line 29956 passes")
    # everything else fails
    ok, why = acc(log(diffs=(RNG.replace("0958197a", "0958197b"),)))
    check(not ok and "rng@2804=0958197b" in why, f"another value at the same line fails ({why})")
    ok, why = acc(log(diffs=(POS,)))
    check(not ok and "pos@35191" in why, f"a position difference first fails ({why})")
    check(not acc(log(frames=999))[0], "another frame count fails")
    check(not acc(log(events=4001, of=4001))[0], "another event count fails")
    check(not acc(log(events=3999))[0], "events left over fail")
    check(not acc(log(diffs=(DESYNC,), loose=True))[0], "a loose desync fails")
    check(not acc(log(how="desynced"))[0], "a strict desync fails")
    check(not acc("[route] replaying from the player's first tick\n")[0], "an unfinished replay fails")
    check(not acc(log(), rows["src"])[0], "a source route accepts nothing")
    check(acc(log(), rows["nonone"]) == (True, "none"), "an exact replay passes even when the registry lists only forks")
    check(acc(log(frames=5), None)[0] and not acc(log(diffs=(RNG,)), None)[0], "an unregistered route: only none")
    # the position bound: a run with an accepted first difference but more or larger later differences fails
    check(acc(log(diffs=(RNG,), pos=(2399, "0.319")))[0], "position differences at the bound pass")
    ok, why = acc(log(diffs=(RNG,), pos=(2400, "0.319")))
    check(not ok and "2400 position differences" in why, f"more position differences than the bound fail ({why})")
    check(not acc(log(diffs=(RNG,), pos=(993, "0.411")))[0], "a larger offset than the bound fails")
    check(acc(log(pos=(9999, "1e+03")), rows["nonone"])[0], "no bound: any position differences")
    # another generator's difference is never accepted, even when it is the first
    ok, why = acc(log(diffs=(RNG.replace("0x012D8018", "0x012D801C").replace("line 2804", "line 10"), RNG)))
    check(not ok and "rng0x012D801C@10" in why, f"another generator's difference fails ({why})")
    # CRLF line endings, a soak loop and a stuck replay
    check(acc(log(diffs=(RNG,)).replace("\n", "\r\n")) == (True, "rng@2804=0958197a"), "a CRLF log is judged the same")
    ok, why = acc(log(tag="loop 3"))
    check(not ok and "soak" in why, f"a soak loop is not judged as a replay ({why})")
    ok, why = acc(log(how="stuck: pad reads without frames (loose)"))
    check(not ok and "stuck" in why, f"a stuck replay fails as stuck ({why})")

    # ab_report: pairs 1-2 (A none, B rng@2804) and 5-6 pass; run 3 has an unknown fork, so pair 3-4 is left out
    ab = os.path.join(t, "ab")
    os.makedirs(ab)
    open(os.path.join(ab, "setup.txt"), "w").write("A a\nB b\nroute /x y/r1.route level 1 pairs 3 vfs v\n")
    unknown = RNG.replace("line 2804", "line 100")
    for tag, text in (("01-A", log(100.0)), ("02-B", log(110.0, diffs=(RNG,))), ("03-A", log(50.0, diffs=(unknown,))),
                      ("04-B", log(200.0)), ("05-B", log(112.0)), ("06-A", log(102.0, diffs=(RNG2,)))):
        open(os.path.join(ab, tag + ".log"), "w").write(text)
    rep = os.path.join(ROOT, "tools", "perf", "ab_report.py")
    r = subprocess.run([sys.executable, rep, "--json", ab], capture_output=True, text=True)
    d = json.loads(r.stdout) if r.stdout.strip().startswith("{") else None
    check(r.returncode == 1 and d is not None, f"ab_report exits 1 with JSON when a run fails (rc {r.returncode})")
    if d:
        check(d["route"] == "r1" and d["registered"] and d["accepted"] is False, "ab_report: route r1, not accepted")
        check([x["accepted"] for x in d["runs"]] == [True, True, False, True, True, True], "ab_report: per-run verdicts")
        check(d["runs"][1]["outcome"] == "rng@2804=0958197a" and "rng@100" in d["runs"][2]["reject"], "ab_report: why")
        check(d["pairs"] == 2, f"ab_report: the failed run's pair is left out, 2 pairs, got {d['pairs']}")
        diff = {x["key"]: x for x in d["differences"]}
        check(abs(diff["fps"]["b_minus_a"] - 10.0) < 1e-9, "ab_report: fps B - A over the accepted pairs is 10")
    r = subprocess.run([sys.executable, rep, ab], capture_output=True, text=True)
    check(r.returncode == 1 and "FAIL 03-A" in r.stdout and "FAIL: 1 run(s)" in r.stdout, "ab_report text: FAIL lines")
    os.remove(os.path.join(ab, "03-A.log"))
    open(os.path.join(ab, "03-A.log"), "w").write(log(100.0))
    r = subprocess.run([sys.executable, rep, ab], capture_output=True, text=True)
    check(r.returncode == 0 and "3 pairs" in r.stdout, "ab_report: all runs accepted, exit 0, 3 pairs")

    # routes.py path: <KZ_ROUTES>/<name>.route for a registered name, exit 1 otherwise
    env = dict(os.environ, KZ_ROUTES=os.path.join(t, "rt"))
    rp = os.path.join(ROOT, "tools", "perf", "routes.py")
    r = subprocess.run([sys.executable, rp, "path", "r1"], capture_output=True, text=True, env=env)
    check(r.returncode == 0 and r.stdout.strip() == os.path.join(t, "rt", "r1.route"), "routes.py path r1")
    r = subprocess.run([sys.executable, rp, "path", "nope"], capture_output=True, text=True, env=env)
    check(r.returncode != 0, "routes.py path: an unknown name fails")

# the checked-in registry parses, and every signature has a documented form
del os.environ["KZ_ROUTE_REGISTRY"]
SIG = re.compile(r"^(none|rng2?@\d+=[0-9a-f]{8}|pos@\d+)$")
real = routes.load()
check(len(real) > 0, "tools/perf/routes.tsv has routes")
for name, row in real.items():
    check(all(SIG.match(s) for s in row["accept"]), f"{name}: signatures {row['accept']}")
    check(row["tick_hz"].isdigit() and row["level"].isdigit() and row["rebased"] in ("yes", "no"), f"{name}: columns")
    check(set(row["measures"].split(",")) <= {"ab", "soak", "visual", "source"}, f"{name}: measures")
    check(("source" in row["measures"]) == (not row["accept"]), f"{name}: a source route accepts nothing, others some")
    check(("source" in row["measures"]) == (row["posdiff"] is None), f"{name}: every accepting route has a bound")

if fails:
    sys.exit(f"test_route_accept: {fails} failure(s)")
print("test_route_accept: ok")

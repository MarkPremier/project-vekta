#!/usr/bin/env python3
"""Host test for tools/perf/frametimes.py heap (the game's heap per level from the [kz-stats] lines, KZ_STATS=1) and
for soak on the samples.csv that tools/perf/soak.sh writes now (ten columns read by name, the guest heap among them,
and the "# soak: thermal abort" line). The old six-column file is tools/tests/test_report_json.py's. Synthetic logs in
a temporary folder; no game data."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
FT = os.path.join(ROOT, "tools/perf/frametimes.py")
fails = 0


def check(cond, what):
    global fails
    print(("ok   " if cond else "FAIL ") + what)
    fails += not cond


def line(t, host, g, top, n, cap, level):
    return (f"[kz-stats] t={t}s flips=0 queued=0 gap=0ms heap={host}MB ticks=0 uh=0/0/0/0 uhmax=0.0ms skin busy=0 "
            f"late=0 stale=0 wait=0ms maxwait=0us gheap={g:.1f}MiB gtop={top:.1f}MiB rumble={n}/{cap} level={level}\n")


def run(*args):
    r = subprocess.run([sys.executable, FT, *args, "--json"], capture_output=True, text=True)
    try:
        return json.loads(r.stdout)
    except ValueError:
        print(r.stdout, r.stderr)
        return None


with tempfile.TemporaryDirectory() as t:
    # level 1, then 2, then 1 again with a heap that has grown; a line from an older build (no gheap=) in between
    log = [line(0, 60, 0.0, 0.0, 0, 0, "-")]
    log += [line(2 + 2 * i, 80 + i, 120.0 + i, 60.0 - i, i, 8, "1.Trenches") for i in range(5)]
    log += ["[kz-stats] t=12s flips=0 queued=0 gap=0ms heap=90MB ticks=0\n", "[route] loop 1 ended\n"]
    log += [line(14 + 2 * i, 85, 130.0, 50.0, 0, 0, "2.Offices") for i in range(3)]
    log += [line(20 + 2 * i, 95, 126.0 + 2 * i, 54.0 - 2 * i, 3 + i, 16, "1.Trenches") for i in range(3)]
    open(os.path.join(t, "game.log"), "w").write("".join(log))
    d = run("heap", t)
    check(d is not None and d["report"] == "heap", "heap --json prints the report")
    lv = {v["level"]: v for v in (d or {}).get("levels", [])}
    check(list(lv) == ["-", "1.Trenches", "2.Offices"], "levels in order of first visit: %s" % list(lv))
    a = lv.get("1.Trenches", {})
    check(a.get("visits") == 2 and a.get("samples") == 8,
          "Level 1: 2 visits, 8 lines: %s/%s" % (a.get("visits"), a.get("samples")))
    check((a.get("gheap_min"), a.get("gheap_max"), a.get("gheap_last")) == (120.0, 130.0, 130.0),
          "Level 1: gheap min/max/last")
    check(a.get("gtop_min") == 50.0 and a.get("host_heap_max") == 95, "Level 1: smallest top chunk, host heap max")
    check((a.get("rumble_first"), a.get("rumble_last"), a.get("rumble_max"), a.get("rumble_cap_max")) == (0, 5, 5, 16),
          "Level 1: rumble first, last, max, capacity")
    check(lv.get("2.Offices", {}).get("visits") == 1, "Level 2: 1 visit")
    check(a.get("seconds") == 12 and lv.get("2.Offices", {}).get("seconds") == 4,
          "time per level counts only its own visits: %s/%s s" % (a.get("seconds"), lv.get("2.Offices", {}).get("seconds")))
    r = subprocess.run([sys.executable, FT, "heap", os.path.join(t, "game.log")], capture_output=True, text=True)
    check(r.returncode == 0 and "1.Trenches" in r.stdout and "0 -> 5" in r.stdout, "heap table from a log path")

    # soak.sh's samples.csv now: read by name, the guest heap as a series, the thermal abort line skipped
    open(os.path.join(t, "samples.csv"), "w").write(
        "t_s,rss_mb,threads,fds,vram_mb,loops,gheap_mib,gtop_mib,rumble_slots,cpu_c\n" +
        "".join(f"{i * 360},{1000 + i},40,90,800,{i},{120 + i},{60 - i},{i},70.5\n" for i in range(6)) +
        "# soak: thermal abort at 1800s 86.0 C (SOAK_TMAX=85)\n")
    d = run("soak", t)
    s = (d or {}).get("series") or {}
    check(abs(s.get("RSS", {}).get("per_hour", 0) - 10.0) < 1e-6, "soak: RSS by name, 10 MB/h")
    check(abs(s.get("gheap", {}).get("per_hour", 0) - 10.0) < 1e-6 and s.get("gheap", {}).get("unit") == "MiB",
          "soak: gheap series, 10 MiB/h")
    check(s.get("CPU", {}).get("last") == 70.5 and d.get("loop_count") == 5, "soak: CPU column and loops by name")

print("test_frametimes_heap: " + ("ok" if not fails else "FAIL (%d)" % fails))
sys.exit(1 if fails else 0)

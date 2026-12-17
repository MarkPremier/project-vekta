#!/usr/bin/env bash
# Host test for port/kz1hd/guest_heap.h and the [kz-stats] line that prints it (main.cpp, KZ_STATS=1). Part 1 runs
# kz_guest_stats_read over a fake guest image (the data segment and a small heap, laid out as gHeap 0x12F9940, the
# game system *0x828734, its rumble manager and GamePlayInfo): the numbers, the level name made safe for a line split
# on spaces and '=', and every bad pointer (boot, out of the heap, count above capacity, a pointer near the end) read
# with no word outside the image. Part 2 takes the format string of the line from main.cpp, fills it with sample
# values and checks that every parser of the line still reads it: tools/triage_reports.py, ingame_fps_limits.py,
# the sed of mlaa_harness/capture.sh and mlaa_probe/run_l7.sh, the awk of wine-test.sh, and tools/perf/frametimes.py
# heap; and that level= is the last field. No game data.
set -uo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
fails=0
check() { if [ "$1" = 0 ]; then echo "ok   $2"; else echo "FAIL $2"; fails=$((fails + 1)); fi; }
cat >"$out/t.c" <<'C'
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "guest_heap.h"
#define HLO 0x11000000u
#define HHI 0x11100000u
static unsigned char *data, *heap;
static int stray;
static unsigned char* at(uint32_t a)
{
    if (a >= KZ_GDATA_LO && a <= KZ_GDATA_HI - 4) return data + (a - KZ_GDATA_LO);
    if (a >= HLO && a <= HHI - 4) return heap + (a - HLO);
    return 0;
}
static uint32_t rd(void* ctx, uint32_t a)
{
    (void)ctx;
    unsigned char* p = at(a);
    if (!p) { stray++; return 0xFFFFFFFFu; }
    return (uint32_t)p[0] << 24 | (uint32_t)p[1] << 16 | (uint32_t)p[2] << 8 | p[3];
}
static void wr(uint32_t a, uint32_t v) { unsigned char* p = at(a); p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
static void name(uint32_t gpi, const char* s, size_t n) { memset(at(gpi + 0x0C), 0, 100); memcpy(at(gpi + 0x0C), s, n); }
static int fails;
static void expect(const char* what, uint32_t used, uint32_t top, uint32_t n, uint32_t cap, const char* level)
{
    kz_guest_stats s;
    stray = 0;
    kz_guest_stats_read(rd, 0, &s);
    int ok = s.in_use == used && s.top == top && s.rumble_count == n && s.rumble_cap == cap && !strcmp(s.level, level) && !stray;
    printf("%s %s: in_use %u top %u rumble %u/%u level %s, %d reads outside\n", ok ? "ok  " : "FAIL", what, s.in_use,
           s.top, s.rumble_count, s.rumble_cap, s.level, stray);
    fails += !ok;
}
int main(void)
{
    data = calloc(KZ_GDATA_HI - KZ_GDATA_LO, 1); heap = calloc(HHI - HLO, 1);
    expect("boot: all zero", 0, 0, 0, 0, "-");
    const uint32_t end = HHI - 0x10, top = HLO + 0x80008, gs = HLO + 0x100, mgr = HLO + 0x400, gpi = HLO + 0x800;
    wr(KZ_GHEAP, HLO); wr(KZ_GHEAP + 4, end); wr(KZ_GHEAP + 0x450, 0x80000); wr(KZ_GHEAP + 0x38, top);
    wr(top + 4, 0x7FFF1);   /* bit 0: the previous chunk is in use */
    expect("heap, no game system yet", 0x80000, 0x7FFF0, 0, 0, "-");
    wr(KZ_GGAMESYSTEM, gs); wr(gs + 0xB0, mgr); wr(mgr + 4, 3); wr(mgr + 8, 4); wr(gs + 0x78, gpi);
    name(gpi, "2.Offices", 9);
    expect("a level", 0x80000, 0x7FFF0, 3, 4, "2.Offices");
    name(gpi, "a b=c\x01\xE9", 7);
    expect("spaces, '=' and other bytes", 0x80000, 0x7FFF0, 3, 4, "a_b_c__");
    char longname[100]; memset(longname, 'x', 100); name(gpi, longname, 100);
    char x99[100]; memset(x99, 'x', 99); x99[99] = 0;
    expect("no terminator in 100 bytes: clipped to 99", 0x80000, 0x7FFF0, 3, 4, x99);
    name(gpi, "", 0);
    expect("empty name", 0x80000, 0x7FFF0, 3, 4, "-");
    name(gpi, "MP_Level1", 9);
    wr(mgr + 4, 5);
    expect("count above capacity: no rumble", 0x80000, 0x7FFF0, 0, 0, "MP_Level1");
    wr(mgr + 4, 3);
    wr(gs + 0xB0, end - 8);
    expect("manager too near the heap's end", 0x80000, 0x7FFF0, 0, 0, "MP_Level1");
    wr(gs + 0xB0, 0x30000000u);
    expect("manager outside the heap and data", 0x80000, 0x7FFF0, 0, 0, "MP_Level1");
    wr(gs + 0xB0, mgr);
    wr(gs + 0x78, end - 50);
    expect("level name past the heap's end", 0x80000, 0x7FFF0, 3, 4, "-");
    wr(gs + 0x78, gpi);
    wr(KZ_GGAMESYSTEM, 0xFFFFFF00u);
    expect("game system pointer wild", 0x80000, 0x7FFF0, 0, 0, "-");
    wr(KZ_GGAMESYSTEM, gs);
    wr(KZ_GHEAP + 0x38, 0x40000000u);
    expect("top chunk outside the heap", 0x80000, 0, 3, 4, "MP_Level1");
    wr(KZ_GHEAP + 0x38, top); wr(top + 4, 0x7FFFFFF0u);
    expect("top chunk size past the end", 0x80000, 0, 3, 4, "MP_Level1");
    wr(top + 4, 0x7FFF1); wr(KZ_GHEAP + 0x450, 0x200000);
    expect("in use above the heap's size", 0, 0x7FFF0, 3, 4, "MP_Level1");
    wr(KZ_GHEAP + 0x450, 0x80000); wr(KZ_GHEAP + 4, 0x30000000u);
    expect("heap end past user memory: nothing", 0, 0, 0, 0, "-");
    return fails != 0;
}
C
"${CC:-cc}" -std=gnu17 -O1 -Wall -Wextra -Werror -I "$ROOT/port/kz1hd" "$out/t.c" -o "$out/t" && "$out/t"
check $? "guest_heap.h over a fake image"

python3 - "$ROOT" "$out" <<'PY'
import os, re, subprocess, sys
root, out = sys.argv[1], sys.argv[2]
src = open(os.path.join(root, "port/kz1hd/main.cpp")).read()
m = re.search(r'fprintf\(stderr, "(\[kz-stats\][^"]*)\\n"', src)
assert m, "no [kz-stats] fprintf in main.cpp"
fmt = re.sub(r"%(ll|l|z)", "%", m.group(1))
vals = {"u": 7, "d": 1, "f": 135.4, "s": "2.Offices"}
specs = re.findall(r"%[.\d]*([udfs])", fmt)
first = fmt % tuple(vals[c] for c in specs)
second = re.sub(r"t=7s", "t=9s", first).replace("flips=7", "flips=127").replace("ticks=7", "ticks=247")
log = os.path.join(out, "game.log")
open(log, "w").write(first + "\n" + second + "\n")
print("line:", second)
bad = 0
def ok(cond, what):
    global bad
    print(("ok   " if cond else "FAIL ") + what)
    bad += not cond
sys.path.insert(0, os.path.join(root, "tools"))
import triage_reports
ok([g for g in triage_reports.STATS_RX.findall(second)] == [("9", "127", "7", "247")], "triage_reports.py STATS_RX")
g = re.search(r"\[kz-stats\] t=(\d+)s flips=(\d+) .* ticks=(\d+)", second)
ok(g and g.groups() == ("9", "127", "247"), "ingame_fps_limits.py regex")
r = subprocess.run(["sh", "-c", 'tail -1 "$1" | sed "s/.*ticks=//" | awk "{print \\$1}"', "x", log], capture_output=True, text=True)
ok(r.stdout.strip() == "247", "capture.sh / run_l7.sh sed: " + r.stdout.strip())
r = subprocess.run(["awk", '/\\[kz-stats\\]/ { match($0, /t=[0-9]+/); t = substr($0, RSTART + 2, RLENGTH - 2) + 0; '
                    'match($0, /flips=[0-9]+/); f = substr($0, RSTART + 6, RLENGTH - 6) + 0; print t, f }', log],
                   capture_output=True, text=True)
ok(r.stdout.split("\n")[1] == "9 127", "wine-test.sh awk: " + r.stdout.split("\n")[1])
ok(second.split()[-1] == "level=2.Offices", "level= is the last field")
ok("gheap=135.4MiB gtop=135.4MiB rumble=7/7" in second, "gheap, gtop and rumble fields")
r = subprocess.run([sys.executable, os.path.join(root, "tools/perf/frametimes.py"), "heap", log, "--json"],
                   capture_output=True, text=True)
ok(r.returncode == 0 and '"2.Offices"' in r.stdout, "frametimes.py heap reads it")
sed = re.search(r"gh=\$\(sed -n '([^']*)'", open(os.path.join(root, "tools/perf/soak.sh")).read())
r = subprocess.run(["sed", "-n", sed.group(1) if sed else "q"], input=second, capture_output=True, text=True)
ok(r.stdout.strip() == "135.4,135.4,7", "soak.sh sed: " + r.stdout.strip())
sys.exit(bad != 0)
PY
check $? "the [kz-stats] line of main.cpp and its parsers"
echo "test_guest_heap: $([ $fails = 0 ] && echo ok || echo "FAIL ($fails)")"
[ $fails = 0 ]

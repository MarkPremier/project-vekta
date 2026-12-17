#!/usr/bin/env python3
"""Visual regression between runs of one route: compares the frames each run dumped (route_play.sh with SHOTS=<n>:
KZ_ROUTE_SHOTS and PS3RECOMP_VK_DUMP_TRIGGER) and says PASS or FAIL per frame of B and for the whole run. Port against
port only: a comparison with the PS3 is another tool (the reference video).

    shots_compare.py <A shots dir>... <B shots dir> [--route NAME] [--tol T] [--blocks N] [--diff DIR] [--every N]

Each frame is cut into 8x8 blocks and compared by the blocks' mean colour: a block differs when one of its channel
means differs by more than T (0-255), and a frame fails when more than N of its blocks differ. The bound comes from the
route registry's "visual" column (tools/perf/routes.tsv, T/N) for --route; --tol and --blocks override it; a route
without one (-) cannot be judged and fails.

Replays of one build draw the same frames only until a run leaves the route (the first "[route] ... differs" line
of its log, a fork such as rng2@13437): after it the damage flash, smoke and enemies differ even between runs that
took the same route outcome. So each frame of B is compared with the closest of the A runs given, and with --every N
(the SHOTS of the runs: shot i is route frame i*N, read with the <run>.log beside each <run>.shots) a shot at or after
the first frame where B or an A run left the route is reported (PASS or DIFF, "after the fork") but does not fail.
With --every the shot count must be the one the replay's frames give (a missing shot cannot be placed); without it
every shot is judged. No shot before the fork: not judged (exit 2).

The frames pair by moment: route_play.sh dumps one burst of presents per trigger, numbered by present (the number
differs between runs), so a burst is a run of consecutive numbers; an A run's bursts pair with B's at the present
offset most of them agree on, within a quarter of the shot spacing, and every frame of a burst is compared with every
frame of the other, keeping the closest: the trigger lasts three route frames, and the presents made in them can lag
by a frame in one run and not in the other (with a one-frame trigger, same-outcome replays of 2026-12-17 differed in
2924 blocks on a turning camera, and 2 of 14 shots got no present). A shot of B that no A run has is reported (MISS)
and not judged; runs that do not line up (more than half of the shots unpaired) fail.

--diff writes, per differing frame, a PPM of B in grey with the differing blocks in red. Exit 0 when every judged
frame passes, 1 when one fails, 2 when B is not judged. Pure Python on the binary PPMs the dump writes (P6, read as
tools/menu_bg_classify.py reads them), no Pillow. docs/dev/perf-bench.md, "Visual regression".
"""
import argparse
import glob
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from menu_bg_classify import read_ppm  # noqa: E402
import routes  # noqa: E402

B = 8   # block side in pixels


def block_means(img):
    """(bw, bh, [mean R, G, B of each block, row by row, flattened]) of whole 8x8 blocks"""
    w, h, px = img
    bw, bh = w // B, h // B
    sums = [0] * (bw * bh * 3)
    mv = memoryview(px)
    for y in range(bh * B):
        o, base = y * w * 3, (y // B) * bw * 3
        for bx in range(bw):
            s = o + bx * B * 3
            k = base + bx * 3
            sums[k] += sum(mv[s:s + B * 3:3])
            sums[k + 1] += sum(mv[s + 1:s + B * 3:3])
            sums[k + 2] += sum(mv[s + 2:s + B * 3:3])
    return bw, bh, [v / (B * B) for v in sums]


def compare(a, b, tol):
    """(blocks over tol, largest block difference, the over-tol block indexes) of two block_means of one size"""
    if a[:2] != b[:2]:
        raise ValueError(f"frame sizes differ: {a[0] * B}x{a[1] * B} and {b[0] * B}x{b[1] * B}")
    ma, mb = a[2], b[2]
    worst, over = 0.0, []
    for i in range(0, len(ma), 3):
        d = max(abs(ma[i] - mb[i]), abs(ma[i + 1] - mb[i + 1]), abs(ma[i + 2] - mb[i + 2]))
        worst = max(worst, d)
        if d > tol:
            over.append(i // 3)
    return len(over), worst, over


def write_diff(path, img, bw, over):
    """the frame in grey, the differing blocks in red"""
    w, h, px = img
    bad = set(over)
    with open(path, "wb") as f:
        f.write(b"P6\n%d %d\n255\n" % (w, h))
        for y in range(h):
            row = bytearray(w * 3)
            for x in range(w):
                o = (y * w + x) * 3
                g = (px[o] * 299 + px[o + 1] * 587 + px[o + 2] * 114) // 2000   # half bright
                row[x * 3:x * 3 + 3] = (255, g, g) if (y // B) * bw + x // B in bad else (g, g, g)
            f.write(row)


def bursts(folder):
    """[(first present number, [path, ...]) per burst]: the dumped PPMs by present number, split where the numbers
    stop being consecutive"""
    files = sorted(glob.glob(os.path.join(folder, "*.ppm")), key=lambda p: int(os.path.basename(p).split(".")[0]))
    out, last = [], None
    for p in files:
        n = int(os.path.basename(p).split(".")[0])
        if last is None or n != last + 1:
            out.append((n, []))
        out[-1][1].append(p)
        last = n
    return out


def pair(ba, bb):
    """[(A burst, B burst or None)]: B's present numbers run at an offset from A's (the load took other presents), so
    the offset is the one most bursts agree on, and a burst of B pairs with the A burst it puts within a quarter of
    A's smallest burst spacing (route frames and presents drift apart by a few over a route)"""
    gaps = [b[0] - a[0] for a, b in zip(ba, ba[1:])]
    slack = max(2, min(gaps) // 4) if gaps else 2
    votes = {d: sum(1 for x in ba for y in bb if abs(y[0] - x[0] - d) <= slack)
             for d in {b[0] - a[0] for a in ba for b in bb}}
    off = max(votes, key=lambda d: (votes[d], -abs(d))) if votes else 0
    return [(a, next((b for b in bb if abs(b[0] - a[0] - off) <= slack), None)) for a in ba]


def closest(fa, fb, means, tol):
    """(blocks over tol, largest difference, over-tol blocks, frame of fa, frame of fb) of the closest frames of two
    bursts"""
    best = None
    for pa in fa:
        for pb in fb:
            n, worst, over = compare(means(pa)[1], means(pb)[1], tol)
            if best is None or (n, worst) < best[:2]:
                best = (n, worst, over, pa, pb)
    return best


FORK = re.compile(r"^\[route\] [^\n]*?(?:differs|desync)[^\n]*?(?:as frame (\d+) starts|after (\d+) frames)", re.M)
ENDED = re.compile(r"^\[route\] replay ended: (\d+) frames", re.M)


def replay(shots_dir):
    """(route frames replayed, first route frame where the run left the route or None) from the <run>.log beside
    <run>.shots; (None, None) without a log"""
    log = shots_dir.rstrip("/" + os.sep)
    log = (log[:-6] if log.endswith(".shots") else log) + ".log"
    if not os.path.isfile(log):
        return None, None
    text = open(log, errors="replace").read()
    ended = ENDED.findall(text)
    forks = [int(m[0] or m[1]) for m in FORK.findall(text)]
    return (int(ended[-1]) if ended else None), (min(forks) if forks else None)


def run(a_dirs, b_dir, tol, blocks, diff_dir=None, say=print, every=None):
    """True when every judged frame of B passes against the closest of the A runs (a_dirs: one or more), False when
    one fails, None when no frame could be judged. every: the route frames between shots (SHOTS); with it, a shot from
    the first frame where B or an A run left the route on (a fork) is compared but does not fail"""
    if isinstance(a_dirs, str):
        a_dirs = [a_dirs]
    bb = bursts(b_dir)
    if not bb:
        say(f"FAIL no frames in {b_dir}")
        return False
    fork = None
    if every:
        frames, fork = replay(b_dir)
        if frames is None:
            say(f"FAIL no replay summary beside {b_dir}: the shots cannot be placed on the route")
            return False
        if len(bb) != -(-frames // every):
            say(f"FAIL {len(bb)} shots in B, {-(-frames // every)} expected from {frames} frames every {every}: "
                "a shot is missing, so they cannot be placed on the route")
            return False
        forks = [f for f in [fork] + [replay(d)[1] for d in a_dirs] if f is not None]
        fork = min(forks) if forks else None
        say(f"the runs leave the route at frame {fork}: shots from there on are compared, not judged" if fork is not None
            else "no run left the route: every shot is judged")
    # per A run, its burst at each of B's moments
    at = []
    for d in a_dirs:
        ba = bursts(d)
        pairs = pair(bb, ba) if ba else [(b, None) for b in bb]
        got = sum(a is not None for _, a in pairs)
        if got * 2 < len(bb) or len(ba) - got > len(bb) // 2:
            say(f"FAIL {len(ba)} frames in {d} and {len(bb)} in B, {got} paired: the runs do not line up")
            return False
        at.append([a for _, a in pairs])
    if diff_dir:
        os.makedirs(diff_dir, exist_ok=True)
    say(f"bound: a block differs over {tol:g}, a frame fails with more than {blocks} such blocks; "
        f"each frame of B against the closest of {len(a_dirs)} A run(s)")
    cache = {}

    def means(p):
        if p not in cache:
            img = read_ppm(p)
            cache[p] = (img, block_means(img))
        return cache[p]

    bad = judged = missing = 0
    for i, b in enumerate(bb):
        try:
            cands = [closest(b[1], a[i][1], means, tol) for a in at if a[i] is not None]
        except ValueError as e:   # another frame size: a change of resolution or crop
            say(f"FAIL shot {i}: {e}")
            return False
        if not cands:   # a run whose trigger got no present (seen with a one-frame trigger)
            say(f"MISS shot {i}: {os.path.basename(b[1][0])} has no frame in A (not judged)")
            missing += 1
            continue
        n, worst, over, pb, pa = min(cands, key=lambda c: c[:2])
        ib, mb = means(pb)
        ok = n <= blocks
        late = fork is not None and i * every >= fork
        tag = ("PASS" if ok else "DIFF") + " (after the fork)" if late else "PASS" if ok else "FAIL"
        if not late:
            judged += 1
            bad += not ok
        say(f"{tag} shot {i}: {os.path.basename(pb)} vs {os.path.basename(pa)}: "
            f"{n} of {mb[0] * mb[1]} blocks over {tol:g} (largest difference {worst:.1f})")
        if diff_dir and n:
            write_diff(os.path.join(diff_dir, f"shot{i:03d}.ppm"), ib, mb[0], over)
    if not judged:
        say("NOT JUDGED: no shot before the runs left the route")
        return None
    late = len(bb) - judged - missing
    say(f"{'PASS' if not bad else 'FAIL'}: {judged - bad} of {judged} judged frames within the bound"
        + (f", {late} after the fork" if late else "") + (f", {missing} not in A" if missing else ""))
    return not bad


def main(argv):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("a", nargs="+", help="the A runs' shots folders, then B's")
    ap.add_argument("--route")
    ap.add_argument("--tol", type=float)
    ap.add_argument("--blocks", type=int)
    ap.add_argument("--diff")
    ap.add_argument("--every", type=int)
    x = ap.parse_args(argv)
    if len(x.a) < 2:
        ap.error("give at least one A shots folder and the B one")
    tol, blocks = x.tol, x.blocks
    if x.route:
        row = routes.load().get(x.route)
        if row is None:
            sys.exit(f"shots_compare.py: {x.route} is not in the route registry")
        if row["visual"]:
            tol = row["visual"][0] if tol is None else tol
            blocks = row["visual"][1] if blocks is None else blocks
    if tol is None or blocks is None:
        print("FAIL no visual bound: give --route with a registered one, or --tol and --blocks")
        return 1
    ok = run(x.a[:-1], x.a[-1], tol, blocks, x.diff, every=x.every)
    return 2 if ok is None else 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

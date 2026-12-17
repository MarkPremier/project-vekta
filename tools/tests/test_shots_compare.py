#!/usr/bin/env python3
"""Host test for the visual regression comparator (tools/perf/shots_compare.py) and the route registry's visual bound.
Synthetic PPM frames in a temporary folder, no game, no GPU: identical runs pass; grain-like noise under the bound
passes; a 16x16 block recoloured or moved fails, and only that frame; bursts pair at the offset most agree on whatever
the present numbers, and the closest frame of a burst counts; a shot missing in a run is not judged; B is judged
against the closest of several A runs; with --every, a shot after the first fork (from the logs beside the shots) is
reported and does not fail, and a shot count the replay's frames do not give fails; runs that do not line up, another
frame size, no frames and a route without a bound fail."""
import os
import random
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools", "perf"))
import routes  # noqa: E402
import shots_compare as sc  # noqa: E402

fails = 0
W, H = 160, 96


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


def frame(seed):
    """a smooth picture with some edges, the same for one seed"""
    px = bytearray(W * H * 3)
    for y in range(H):
        for x in range(W):
            o = (y * W + x) * 3
            px[o:o + 3] = bytes(((x * 3 + seed * 17) % 256, (y * 5 + seed * 29) % 256, ((x // 20 + y // 12) * 40) % 256))
    return px


def noisy(px, amp, rnd):
    """every pixel moved by up to amp, as film grain and dither move it"""
    return bytearray(min(255, max(0, v + rnd.randint(-amp, amp))) for v in px)


def paint(px, x0, y0, rgb):
    px = bytearray(px)
    for y in range(y0, y0 + 16):
        for x in range(x0, x0 + 16):
            px[(y * W + x) * 3:(y * W + x) * 3 + 3] = bytes(rgb)
    return px


def move(px, x0, y0, dx):
    """the 16x16 block at x0,y0 copied dx pixels to the right"""
    out = bytearray(px)
    for y in range(y0, y0 + 16):
        s = (y * W + x0) * 3
        d = (y * W + x0 + dx) * 3
        out[d:d + 48] = px[s:s + 48]
    return out


def save(folder, frames):
    """frames: {present number: pixels}"""
    os.makedirs(folder, exist_ok=True)
    for n, px in frames.items():
        with open(os.path.join(folder, "%06u.ppm" % n), "wb") as f:
            f.write(b"P6\n# dump\n%d %d\n255\n" % (W, H) + bytes(px))
    return folder


def judge(a, b, tol=6, blocks=0):
    out = []
    ok = sc.run(a, b, tol, blocks, say=out.append)
    return ok, out


with tempfile.TemporaryDirectory() as t:
    rnd = random.Random(1)
    base = {100: frame(1), 101: frame(1), 300: frame(2), 500: frame(3)}   # 3 bursts, the first of two presents
    A = save(os.path.join(t, "A"), base)
    # the same moments in B under other present numbers (B loaded slower)
    shift = {n + 57: px for n, px in base.items()}
    check(judge(A, save(os.path.join(t, "same"), shift))[0], "identical frames pass")
    # grain: +-12 per pixel on every pixel moves an 8x8 block's mean by about 1
    grain = {n: noisy(px, 12, rnd) for n, px in shift.items()}
    ok, out = judge(A, save(os.path.join(t, "grain"), grain))
    check(ok, f"noise under the bound passes ({out})")
    # a 16x16 block recoloured in the second shot only: 4 blocks of 8x8, that frame fails, the others pass
    red = dict(grain)
    red[357] = paint(red[357], 64, 40, (250, 10, 10))
    ok, out = judge(A, save(os.path.join(t, "red"), red), blocks=3)
    check(not ok, "a recoloured 16x16 block fails")
    check([ln.split()[0] for ln in out[1:4]] == ["PASS", "FAIL", "PASS"] and "4 of 240 blocks" in out[2],
          f"only the changed frame fails, with its 4 blocks ({out})")
    check(judge(A, os.path.join(t, "red"), blocks=4)[0], "the same change within a 4-block bound passes")
    # the same block moved 8 pixels right: its old and new places differ
    mv = dict(shift)
    mv[557] = move(mv[557], 32, 32, 8)
    check(not judge(A, save(os.path.join(t, "moved"), mv))[0], "a 16x16 block moved by 8 pixels fails")
    # the closest frame of B's burst counts: B's burst holds the frame before and the one A dumped
    burst = {200: frame(9), 201: frame(1), 300: frame(2), 500: frame(3)}
    check(judge(A, save(os.path.join(t, "burst"), burst))[0], "a burst compares with its closest frame")
    # a shot one run missed (no present in its trigger), the first one included: the rest still pair and pass; a
    # shot of B that no A run has is reported and not judged
    ok, out = judge(A, save(os.path.join(t, "short"), {357: frame(2), 557: frame(3)}))
    check(ok and "2 of 2 judged frames" in out[-1], f"a shot B missed is not judged ({out})")
    ok, out = judge(os.path.join(t, "short"), A)
    check(ok and out[1].startswith("MISS shot 0") and "1 not in A" in out[-1], f"a shot A missed: MISS ({out})")
    # runs that do not line up: most shots unpaired fails; a change beside a missed shot still fails
    check(not judge(save(os.path.join(t, "few"), {900: frame(2)}), A)[0], "most shots unpaired fails")
    lone = {357: paint(frame(2), 64, 40, (250, 10, 10)), 557: frame(3)}
    check(not judge(A, save(os.path.join(t, "lone"), lone))[0], "a change still fails beside a missed shot")
    # several A runs: each frame of B against the closest; a frame two A runs disagree on (a damage flash) passes when B
    # matches either, and a change none of them has still fails
    A2 = save(os.path.join(t, "A2"), {n + 9: (paint(px, 0, 0, (200, 0, 0)) if n == 300 else px) for n, px in base.items()})
    flash = save(os.path.join(t, "flash"), {n + 3: (paint(px, 0, 0, (200, 0, 0)) if n == 300 else px)
                                            for n, px in base.items()})
    check(not judge(A, flash)[0] and sc.run([A, A2], flash, 6, 0, say=lambda s: None), "the closest A run counts")
    check(not sc.run([A, A2], os.path.join(t, "red"), 6, 3, say=lambda s: None), "a change no A run has fails")
    # the fork: with --every, the logs beside the shots place each shot on the route (shot i = frame i*every); a shot
    # from the first frame where B or an A run left the route on is compared but does not fail
    fork = "[route] second random state differs as frame 150 starts (line 30): recorded 1, now 2\n"
    end = "[route] replay ended: 300 frames in 1.00 s = 300.0 fps, 1% low 9.0 fps, 0 position differences (at most 0)\n"
    late = save(os.path.join(t, "late"), {n + 3: (paint(px, 0, 0, (200, 0, 0)) if n == 500 else px)
                                          for n, px in base.items()})
    for name, text in (("A", end), ("late", fork + end), ("red", end)):
        open(os.path.join(t, name + ".log"), "w").write(text)
    check(sc.replay(late) == (300, 150) and sc.replay(A) == (300, None), "frames and fork read from the log")
    out = []
    check(sc.run([A], late, 6, 0, say=out.append, every=100) and out[-2].startswith("DIFF (after the fork) shot 2")
          and "1 after the fork" in out[-1], f"a change after the fork is reported, not failed ({out})")
    check(not sc.run([A], os.path.join(t, "red"), 6, 3, say=lambda s: None, every=100), "a change before it fails")
    open(os.path.join(t, "late.log"), "w").write(fork.replace("frame 150", "frame 0") + end)
    check(sc.run([A], late, 6, 0, say=lambda s: None, every=100) is None, "no shot before the fork: not judged")
    out = []
    check(not sc.run([A], late, 6, 0, say=out.append, every=50) and "cannot be placed" in out[-1],
          f"a shot count the frames do not give fails ({out})")
    for name in ("A", "late", "red"):
        os.remove(os.path.join(t, name + ".log"))
    out = []
    check(not sc.run([A], late, 6, 0, say=out.append, every=100) and "no replay summary" in out[-1],
          f"--every without a log fails ({out})")
    # another frame size fails, it does not crash
    small = save(os.path.join(t, "small"), {})
    with open(os.path.join(small, "000157.ppm"), "wb") as f:
        f.write(b"P6\n80 48\n255\n" + bytes(80 * 48 * 3))
    check(not sc.run([A], small, 6, 0, say=lambda s: None), "another frame size fails")

    # the registry's visual column: T/N parsed; the command line takes it for --route, and a route without one fails
    reg = os.path.join(t, "routes.tsv")
    with open(reg, "w") as f:
        f.write("\t".join(routes.COLS) + "\n"
                "v\t1\tL\t60\tyes\tab,visual\t10\t40\tnone\t-\t6/3\tsave\tn\n"
                "nv\t1\tL\t60\tyes\tab\t10\t40\tnone\t-\t-\tsave\tn\n")
    env = dict(os.environ, KZ_ROUTE_REGISTRY=reg)
    os.environ["KZ_ROUTE_REGISTRY"] = reg
    check(routes.load()["v"]["visual"] == (6.0, 3) and routes.load()["nv"]["visual"] is None, "visual column parsed")
    cmd = [sys.executable, os.path.join(ROOT, "tools", "perf", "shots_compare.py"), A]
    r = subprocess.run(cmd + [os.path.join(t, "grain"), "--route", "v"], env=env, capture_output=True, text=True)
    check(r.returncode == 0 and "over 6," in r.stdout, f"--route takes the registry's bound ({r.stdout})")
    r = subprocess.run(cmd + [os.path.join(t, "red"), "--route", "v"], env=env, capture_output=True, text=True)
    check(r.returncode == 1, "a change over the registry's bound exits 1")
    r = subprocess.run(cmd + [A, "--route", "nv"], env=env, capture_output=True, text=True)
    check(r.returncode == 1 and "no visual bound" in r.stdout, "a route without a bound is not judged")
    del os.environ["KZ_ROUTE_REGISTRY"]
    # the checked-in registry: every visual bound is T/N or -
    check(all(r["visual"] is None or r["visual"][0] >= 0 for r in routes.load().values()), "registry visual bounds")

if fails:
    sys.exit(f"test_shots_compare: {fails} failure(s)")
print("test_shots_compare: ok")

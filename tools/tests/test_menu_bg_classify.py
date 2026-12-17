#!/usr/bin/env python3
"""Host test for tools/menu_bg_classify.py (tools/menu-bg-check.sh's judge, patch 2059), on synthetic frames: a flat
dark VICTORY-like background passes, the same with per-pixel noise (the 2059 bug's grain) fails, and a green-streaked
menu-movie-like frame and a green corridor-like frame dumped outside the pause and VICTORY windows are not judged
(the old classifier took both for grainy backgrounds: 2026-12-16 run on NITRO). No game data, no Pillow."""
import importlib.util
import os
import pathlib
import random
import shutil
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("menu_bg_classify", ROOT / "tools/menu_bg_classify.py")
mbc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mbc)
fails = 0


def check(cond, what):
    global fails
    if not cond:
        fails += 1
        print("FAIL:", what)


W, H = 320, 180
rng = random.Random(2059)


def frame(pixel):
    return bytes(c for y in range(H) for x in range(W) for c in pixel(x, y))


def clamp(v):
    return max(0, min(255, v))


def victory(x, y):
    """flat dark green-tinted background, lighter bars where the items are"""
    return (22, 30, 24) if y < H * 0.25 or (y // 12) % 2 else (40, 48, 42)


def noisy(x, y):
    r, g, b = victory(x, y)
    n = rng.randint(-14, 14)
    return clamp(r + n), clamp(g + rng.randint(-14, 14)), clamp(b + n)


def movie(x, y):
    """the main menu's Campaign.avi: thin bright green streaks on dark green"""
    return (30, 70, 34) if x % 5 == 0 else (14, 24, 16)


def corridor(x, y):
    """a green corridor wall: panels and seams"""
    v = 40 + (x * 7) % 23 + (y // 3) % 2 * 6
    return (v, v + 10, v - 2)


def main_menu(x, y):
    return (90, 100, 92) if (x // 20 + y // 20) % 2 else (20, 30, 22)


def tint(px):
    """mean G-R and G-B over the crop the old classifier tested (its "menu" gate)"""
    x0, x1, y0, y1 = int(W * 0.3), int(W * 0.45), int(H * 0.12), int(H * 0.2)
    gr = [px(x, y)[1] - px(x, y)[0] for y in range(y0, y1) for x in range(x0, x1)]
    gb = [px(x, y)[1] - px(x, y)[2] for y in range(y0, y1) for x in range(x0, x1)]
    return sum(gr) / len(gr), sum(gb) / len(gb)


d = tempfile.mkdtemp(prefix="menubg-")
try:
    t0 = 1_800_000_000
    shots = [("p000270.ppm", movie, t0 + 10), ("p001290.ppm", victory, t0 + 100), ("p003000.ppm", noisy, t0 + 200),
             ("p006750.ppm", corridor, t0 + 300), ("p008000.ppm", main_menu, t0 + 400)]
    for name, px, t in shots:
        p = os.path.join(d, name)
        with open(p, "wb") as f:
            f.write(b"P6\n# a comment\n%d %d\n255\n" % (W, H) + frame(px))
        os.utime(p, (t, t))
    img = {name: mbc.read_ppm(os.path.join(d, name)) for name, _, _ in shots}
    check(img["p001290.ppm"][:2] == (W, H), "read_ppm reads the size past a comment")

    # the fixtures are what they stand for
    check(mbc.background_grain(img["p001290.ppm"]) < 0.3, "the flat VICTORY background has no grain")
    check(mbc.background_grain(img["p003000.ppm"]) > mbc.GRAINY, "the noisy background is grainy")
    for name, px in (("p000270.ppm", movie), ("p006750.ppm", corridor)):
        g = mbc.background_grain(img[name])
        gr, gb = tint(px)
        check(g > mbc.GRAINY and 3 < gr < 20 and 3 < gb < 20,
              f"{name} has the green tint and the grain the old classifier took for a grainy menu ({g:.2f}, {gr:.1f}, {gb:.1f})")

    win = os.path.join(d, "windows.txt")

    def run(lines, *nums, route=""):
        with open(win, "w") as f:
            f.write("".join("%s %d %d\n" % x for x in lines))
        out = mbc.main(["menu_bg_classify.py", d, win] + [str(n) for n in nums] + ([route] if route else []))
        return out, mbc.judge(d, mbc.read_windows(win))

    ok_nums = (2, 1, 0, 0, 9, 2)   # copies, menu movie, notify full, bad joins, movies, levels
    clean = [("victory", t0 + 95, t0 + 105), ("main", t0 + 395, t0 + 405)]
    out, (menus, main) = run(clean, *ok_nums)
    check(out is None, f"flat VICTORY, menu movie and corridor outside the windows: passes ({out})")
    check([m[0] for m in menus] == ["p001290.ppm"], f"only the VICTORY frame is judged ({menus})")
    check([m[0] for m in main] == ["p008000.ppm"] and main[0][1] > 12, f"the main menu frame is judged lit ({main})")

    out, (menus, _) = run(clean + [("pause", t0 + 195, t0 + 205)], *ok_nums)
    check(out and "grainy background in p003000.ppm" in out and "p000270" not in out and "p006750" not in out,
          f"per-pixel noise on a pause background fails, and only that frame ({out})")

    out, _ = run(clean, 2, 1, 0, 0, 8, 2)
    check(out and "only 8 movies" in out, "8 movies over two levels fail (patch 3033)")
    out, _ = run(clean, 2, 0, 0, 0, 9, 2)
    check(out and "did not reach the main menu" in out, "no main menu movie after the quit fails")
    out, _ = run(clean, *ok_nums, route="level 1: waiting for play")
    check(out and "route went wrong: level 1: waiting for play" in out, "a route failure fails")
    out, _ = run([("main", t0 + 395, t0 + 405)], *ok_nums)
    check(out and "no pause or VICTORY frame" in out, "no judged menu frame fails")
finally:
    shutil.rmtree(d)

if fails:
    sys.exit(f"test_menu_bg_classify: {fails} failure(s)")
print("test_menu_bg_classify: ok")

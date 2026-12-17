#!/usr/bin/env python3
"""Judges the frames tools/menu-bg-check.sh dumped (patch 2059). Only frames dumped while the script had a pause menu
or a VICTORY screen open (the windows it wrote, "kind start end" in seconds since the epoch, against the frames'
modification times) are judged for grain, so the main menu's green movie and a green level are never taken for the
grainy background. Frames in a "main" window (after the quit) must show the main menu, not a dark screen.
Pure Python on the binary PPMs the dump writes, so its host test (tools/tests/test_menu_bg_classify.py) needs no
Pillow.
Usage: menu_bg_classify.py FRAMES WINDOWS COPIES MENU_MOVIE NOTIFY_FULL BAD_JOIN MOVIES LEVELS [ROUTE_FAILURE]"""
import glob
import os
import statistics
import sys

GRAINY = 2.0   # mean neighbour difference: 7.4 in a report's screenshot, under 0.3 for the flat VICTORY and pause


def read_ppm(path):
    """(width, height, RGB bytes) of a binary PPM (P6, maxval 255)"""
    with open(path, "rb") as f:
        data = f.read()
    tok, i = [], 0
    while len(tok) < 4:
        while data[i:i + 1].isspace():
            i += 1
        if data[i:i + 1] == b"#":
            i = data.index(b"\n", i)
            continue
        j = i
        while not data[j:j + 1].isspace():
            j += 1
        tok.append(data[i:j])
        i = j
    if tok[0] != b"P6" or tok[3] != b"255":
        raise ValueError("%s: not a binary 8-bit PPM" % path)
    w, h = int(tok[1]), int(tok[2])
    return w, h, data[i + 1:i + 1 + w * h * 3]


def luma(img, x0, y0, x1, y1):
    """rows of luma (ITU-R 601, as Pillow's "L") of a crop"""
    w, _, px = img
    rows = []
    for y in range(y0, y1):
        o = (y * w + x0) * 3
        rows.append([(px[k] * 299 + px[k + 1] * 587 + px[k + 2] * 114 + 500) // 1000
                     for k in range(o, o + (x1 - x0) * 3, 3)])
    return rows


def grain(rows):
    """mean difference between horizontal neighbours, on every other pixel"""
    d = [abs(r[x] - r[x + 1]) for r in rows[::2] for x in range(0, len(r) - 1, 2)]
    return sum(d) / len(d)


def background_grain(img):
    """grain of the flat area above a menu's items (left of the PAUSE or VICTORY title)"""
    w, h, _ = img
    return grain(luma(img, int(w * 0.3), int(h * 0.12), int(w * 0.45), int(h * 0.2)))


def read_windows(path):
    with open(path) as f:
        return [(k, float(a), float(b)) for k, a, b in (line.split() for line in f if line.strip())]


def judge(frames, windows):
    """([(frame, grain)] of the pause and VICTORY frames, [(frame, mean, std)] of the frames after the quit)"""
    menus, main_menu = [], []
    for f in sorted(glob.glob(os.path.join(frames, "p*.ppm")), key=os.path.getmtime):
        t = os.path.getmtime(f)
        kind = next((k for k, a, b in windows if a <= t <= b), None)
        if kind is None:
            continue
        img = read_ppm(f)
        name = os.path.basename(f)
        if kind == "main":
            w, h, _ = img
            L = [v for r in luma(img, w // 4, h // 8, w * 3 // 4, h * 7 // 8)[::2] for v in r[::2]]
            main_menu.append((name, round(statistics.mean(L), 1), round(statistics.pstdev(L), 1)))
        else:
            menus.append((name, round(background_grain(img), 2)))
    return menus, main_menu


def main(argv):
    frames, windows = argv[1], read_windows(argv[2])
    copies, menu_movie, notify_full, bad_join, movies, levels = (int(a) for a in argv[3:9])
    route = argv[9] if len(argv) > 9 else ""
    menus, main_menu = judge(frames, windows)
    for m in menus:
        print("%s menu background grain %s" % m)
    for m in main_menu:
        print("%s after quitting: mean %s std %s" % m)
    fail = []
    if route:
        fail.append("the route went wrong: " + route)
    if not menus:
        fail.append("no pause or VICTORY frame in the dumps")
    if copies == 0:
        fail.append("no local-to-local NV0039 copy: the screens' background was not copied")
    grainy = [m[0] for m in menus if m[1] > GRAINY]
    if grainy:
        fail.append("a grainy background in " + ", ".join(grainy))
    if notify_full or bad_join:
        fail.append("a movie's audio could not start (notify slots full: %d, bad thread joins: %d)" % (notify_full, bad_join))
    if levels >= 2 and movies <= 8:
        fail.append("only %d movies opened (patch 3033 needs more than 8)" % movies)
    if menu_movie == 0:
        fail.append("the quit did not reach the main menu (its movie never opened after the quit)")
    if not main_menu:
        fail.append("no frame after quitting to the main menu")
    elif all(m[1] < 12 for m in main_menu[-3:]):
        fail.append("the main menu is dark after quitting")
    if fail:
        return "FAIL: " + "; ".join(fail)
    print("menu-bg-check: ok")
    return None


if __name__ == "__main__":
    sys.exit(main(sys.argv))

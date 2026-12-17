#!/usr/bin/env python3
"""The route registry (tools/perf/routes.tsv) and the acceptance of a replay against it.

    routes.py path <name>               the route file of a registered name: $KZ_ROUTES/<name>.route
                                        (KZ_ROUTES default: $KZ_WORK/routes, or work/routes); exit 1 if unknown
    routes.py check <name> <log>...     PASS or FAIL for each replay log; exit 1 if any fails

A replay passes when its log (port/kz1hd/route.cpp's [route] lines) shows a full replay, "replay ended" with every
route event consumed and no desync, the registered frame and event counts, no more position differences and no larger
offset than the registry's posdiff bound, and an outcome the registry accepts: "none" (no difference from the route;
it passes on every route that accepts anything) or the first difference as rng@<line>=<now> (the global random
generator 0x012D8018, "random state ... differs"), rng2@<line>=<now> ("second random state differs") or pos@<line>
("position differs"); the first is the one with the lowest route line. Another generator's difference gives
rng0x<address>@<line>=<now>, which no registry row lists, so the run fails. A route not in the registry accepts only
"none". A soak log (KZ_ROUTE_LOOP, "[route] loop N ...") is not judged: it fails. KZ_ROUTE_REGISTRY names another
registry file (the host test uses it). docs/dev/perf-bench.md, "The route registry".
"""
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
COLS = ("name", "level", "phase", "tick_hz", "rebased", "measures", "frames", "events", "accept", "posdiff", "visual",
        "save", "notes")

# \r?$: a log with CRLF line endings read as raw text (open() in text mode already drops the \r)
SUMMARY = re.compile(r"^\[route\] (replay|loop \d+) (ended|desynced|stuck[^\n]*?): (\d+) frames in [^\n]*?, "
                     r"(\d+) position differences \(at most ([^)\s]*)\)(?:, (\d+) of (\d+) events)?"
                     r"( \(loose: desynced[^\n]*)?\r?$", re.M)
DIFFS = (  # (kind, pattern): each gives the route line and, for the generators, the value now
    ("rng", re.compile(r"^\[route\] random state 0x(?P<addr>[0-9A-F]{8}) differs at line (?P<line>\d+) after \d+ "
                       r"frames: recorded \w+, now (?P<now>\w+)", re.M)),
    ("rng", re.compile(r"^\[route\] random state differs as frame \d+ starts \(line (?P<line>\d+)\): recorded \w+, "
                       r"now (?P<now>\w+)", re.M)),
    ("rng2", re.compile(r"^\[route\] second random state differs as frame \d+ starts \(line (?P<line>\d+)\): "
                        r"recorded \w+, now (?P<now>\w+)", re.M)),
    ("pos", re.compile(r"^\[route\] position differs at line (?P<line>\d+) ", re.M)),
)


def load(path=None):
    """{name: row dict} from the registry; accept as a list of signatures, posdiff as (count, offset) or None, visual as
    (block tolerance, blocks) or None"""
    path = path or os.environ.get("KZ_ROUTE_REGISTRY") or os.path.join(HERE, "routes.tsv")
    rows = {}
    for line in open(path, encoding="utf-8"):
        line = line.rstrip("\n")
        if not line or line.startswith("#") or line.startswith("name\t"):
            continue
        f = line.split("\t")
        if len(f) != len(COLS):
            raise ValueError(f"{path}: {len(f)} columns, not {len(COLS)}: {line[:60]}")
        r = dict(zip(COLS, f))
        r["accept"] = [] if r["accept"] == "-" else r["accept"].split(",")
        r["posdiff"] = None if r["posdiff"] == "-" else (int(r["posdiff"].split("/")[0]), float(r["posdiff"].split("/")[1]))
        r["visual"] = None if r["visual"] == "-" else (float(r["visual"].split("/")[0]), int(r["visual"].split("/")[1]))
        rows[r["name"]] = r
    return rows


def outcome(text):
    """What a replay log shows: None if no summary line, else a dict with tag, how, frames, posdiff, posmax, events,
    of, loose, signature"""
    m = None
    for m in SUMMARY.finditer(text):
        pass   # the last summary: a log has one per replay
    if not m:
        return None
    first = None
    for kind, rx in DIFFS:
        for d in rx.finditer(text):
            line = int(d["line"])
            k = kind if d.groupdict().get("addr") in (None, "012D8018") else f"rng0x{d['addr']}"
            sig = f"{k}@{line}" + (f"={d['now']}" if kind != "pos" else "")
            if first is None or line < first[0]:
                first = (line, sig)
    return {"tag": m[1], "how": m[2], "frames": int(m[3]), "posdiff": int(m[4]), "posmax": float(m[5]),
            "events": int(m[6]) if m[6] else None, "of": int(m[7]) if m[7] else None, "loose": bool(m[8]),
            "signature": first[1] if first else "none"}


def accept(text, row):
    """(True, signature) or (False, the reason) for one replay log; row None = a route not in the registry"""
    o = outcome(text)
    if o is None:
        return False, "no [route] summary: the replay did not finish"
    if o["tag"] != "replay":
        return False, f"a soak log ({o['tag']}): only a single replay is judged"
    if o["how"] != "ended" or o["loose"] or re.search(r"^\[route\] (first )?desync at line", text, re.M):
        return False, f"the replay desynced ({o['how']}{', loose' if o['loose'] else ''})"
    if o["events"] is not None and o["events"] != o["of"]:
        return False, f"{o['events']} of {o['of']} events replayed"
    accepted = row["accept"] if row else ["none"]
    if row:
        for key in ("frames", "events"):
            if row[key] != "-" and str(o[key]) != row[key]:
                return False, f"{o[key]} {key}, the registry says {row[key]}"
        if row["posdiff"] and (o["posdiff"] > row["posdiff"][0] or o["posmax"] > row["posdiff"][1]):
            return False, (f"{o['posdiff']} position differences (at most {o['posmax']:g}), the registry allows "
                           f"{row['posdiff'][0]} (at most {row['posdiff'][1]:g})")
    # an exact replay is the route itself: it passes on every route that accepts anything (not a source route)
    if o["signature"] not in accepted and not (o["signature"] == "none" and accepted):
        return False, f"outcome {o['signature']} is not accepted ({','.join(accepted) or '-'})"
    return True, o["signature"]


def route_path(name):
    base = os.environ.get("KZ_ROUTES") or os.path.join(os.environ.get("KZ_WORK") or os.path.join(HERE, "..", "..", "work"),
                                                       "routes")
    return os.path.join(base, name + ".route")


def main(argv):
    if len(argv) == 2 and argv[0] == "path":
        if argv[1] not in load():
            sys.exit(f"routes.py: {argv[1]} is not in the route registry (tools/perf/routes.tsv)")
        print(os.path.normpath(route_path(argv[1])))
        return 0
    if len(argv) >= 3 and argv[0] == "check":
        row = load().get(argv[1])
        if row is None:
            print(f"routes.py: {argv[1]} is not in the registry: only an exact replay (none) passes")
        bad = 0
        for log in argv[2:]:
            ok, why = accept(open(log, errors="replace").read(), row)
            bad += not ok
            print(f"{'PASS' if ok else 'FAIL'} {log}: {why}")
        return 1 if bad else 0
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

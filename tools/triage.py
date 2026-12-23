#!/usr/bin/env python3
"""First look at a player's report: a play.log (or any log the port wrote) or a support package (.zip).

    python3 tools/triage.py play.log
    python3 tools/triage.py project-vekta-support-YYYYmmdd-HHMMSS.zip
    python3 tools/triage.py reports INPUT ...      (exports, support packages, logs, reports files; also versions,
                                                  hardware, issues: tools/triage_reports.py)

Prints the facts (version, system, GPU and driver, from the session header), how the run ended (a crash or hang
report and its signature), the known problems of tools/crash-signatures.tsv the log matches, the stall log's summary
(the [kz-stall] and [rsx stall] lines: long frames by cause, the worst ones, long shader waits) and a frame limit
above the display's refresh rate with V-Sync on (#121, Report 6), and the install record's last installs (at which
step each stopped: work/install-record.jsonl, tools/release/install_record.py). A support package is read without
unpacking it: only its .log, .txt and .json(l) members; an install-record.jsonl can be given alone too. Standard library only; nothing is sent anywhere.
"""
import argparse
import os
import re
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TABLE = os.path.join(ROOT, "tools", "crash-signatures.tsv")
TEXT_EXT = (".log", ".txt", ".json", ".jsonl")
MAX_MEMBER = 64 << 20    # bytes read of one member of a zip

SYS_RX = re.compile(r"^\[kz-sys\] ([\w-]+): (.*)$", re.M)            # as tools/release/support.py
DRIVER_RX = re.compile(r"^\[RSX vulkan\] driver: (.*)$", re.M)
GPU_RX = re.compile(r"using device \d+: ([^\n]+)")
VERSION_RX = re.compile(r"^(?:\[kz\] )?(Project Vekta \S+.*)$", re.M)
SIG_RX = re.compile(r"\[kz-(crash|hang)\] signature: (KZ-[0-9A-Fa-f]{4}-[0-9A-Fa-f]{4})")
EXC_RX = re.compile(r"^\[kz-crash\] (?:exception|signal): (.*)$", re.M)
# port/kz1hd/stall_log.h
STALL_RX = re.compile(r"^\[kz-stall\] ([\d.]+) s, frame (\d+): ([\d.]+) ms, cause ([\w ]+?)(?:, movie open)?(?:, no 3D)?;",
                      re.M)
WAIT_RX = re.compile(r"^\[rsx stall\] ([\d.]+) s: (program|pipeline) ([\d.]+) ms \((.*)\)$", re.M)
DISPLAY_RX = re.compile(r"^\[kz-sys\] display: \d+x\d+@(\d+)Hz", re.M)


def load_table(path=TABLE):
    """[(id, issue, [compiled regexes], what)] from the signatures table."""
    rows = []
    with open(path, encoding="utf-8") as f:
        for n, line in enumerate(f, 1):
            line = line.rstrip("\n")
            if not line or line.startswith("#") or line.startswith("id\t"):
                continue
            cols = line.split("\t")
            if len(cols) != 4:
                raise ValueError(f"{path}:{n}: {len(cols)} columns, not 4")
            rows.append((cols[0], cols[1], [re.compile(p, re.M) for p in cols[2].split(" && ")], cols[3]))
    return rows


def read_source(path):
    """{name: text}: the file itself, or each text member of a zip."""
    if zipfile.is_zipfile(path):
        out = {}
        with zipfile.ZipFile(path) as z:
            for info in z.infolist():
                if info.is_dir() or not info.filename.lower().endswith(TEXT_EXT):
                    continue
                with z.open(info) as f:
                    out[info.filename] = f.read(MAX_MEMBER).decode("utf-8", "replace")
        return out
    with open(path, encoding="utf-8", errors="replace") as f:
        return {os.path.basename(path): f.read()}


def main_log(texts):
    """The game log the facts come from: play.log when there is one, else the largest text."""
    for name in texts:
        if os.path.basename(name) == "play.log":
            return texts[name]
    return max(texts.values(), key=len) if texts else ""


def signatures(texts, table):
    """[(id, issue, what, [members])]: the rows whose expressions are all found in the texts together, with the
    members that hold any of them (a support package also holds earlier sessions' logs and reports)."""
    joined = "\n".join(texts.values())
    return [(i, issue, what, [n for n, t in texts.items() if any(r.search(t) for r in rxs)])
            for i, issue, rxs, what in table if all(r.search(joined) for r in rxs)]


def stalls(log):
    """{frames, by_cause {cause: (count, ms)}, worst [(ms, t, frame, cause)], waits [(ms, t, kind, how)]}"""
    by, worst = {}, []
    for t, frame, ms, cause in STALL_RX.findall(log):
        c, s = by.get(cause, (0, 0.0))
        by[cause] = (c + 1, s + float(ms))
        worst.append((float(ms), float(t), int(frame), cause))
    worst.sort(reverse=True)
    waits = sorted(((float(ms), float(t), kind, how) for t, kind, ms, how in WAIT_RX.findall(log)), reverse=True)
    return {"frames": len(worst), "by_cause": by, "worst": worst[:5], "waits": waits}


def settings(log):
    m = re.search(r"^\[kz-sys\] settings: (.*)$", log, re.M)
    return dict(kv.split("=", 1) for kv in m.group(1).split() if "=" in kv) if m else {}


def limit_over_refresh(log):
    """"" or a note when the frame limit is above every display's refresh rate with V-Sync on (#121, Report 6)."""
    s = settings(log)
    rates = [int(r) for r in DISPLAY_RX.findall(log) if int(r) > 0]    # SDL gives 0 for an unknown rate
    try:
        fps = int(s.get("fps_limit", ""))
    except ValueError:
        return ""
    if not rates or s.get("vsync") == "off" or fps <= 0 or fps <= max(rates):
        return ""
    return (f"frame limit {fps} above the display's {max(rates)} Hz with V-Sync {s.get('vsync', '?')}: frames are "
            f"capped at the refresh while the game clock runs at the limit, so ticks per frame are uneven (#121 Report 6)")


def report(texts, table):
    log = main_log(texts)
    out = []
    sysf = {}
    for k, v in SYS_RX.findall(log):
        sysf.setdefault(k, v.strip())
    ver = VERSION_RX.search(log)
    drv = DRIVER_RX.search(log)
    gpu = GPU_RX.search(log)
    out.append(f"version: {ver.group(1).strip() if ver else 'unknown'}")
    out.append(f"system: {sysf.get('os', '?')}; cpu: {sysf.get('cpu', '?')}")
    out.append(f"gpu: {gpu.group(1).strip() if gpu else '?'}; driver: {drv.group(1).strip() if drv else '?'}")
    # the last run's ending is in its own log; a support package's older logs and crash/ reports are other sessions
    sig = SIG_RX.search(log)
    exc = EXC_RX.search(log)
    if sig:
        out.append(f"ended: {sig.group(1)} report, signature {sig.group(2)}" + (f" ({exc.group(1).strip()})" if exc else ""))
    elif "[kz-hang] begin" in log:
        out.append("ended: hang report (no signature)")
    else:
        out.append("ended: no crash or hang report")
    found = signatures(texts, table)
    out.append(f"known problems: {len(found)}")
    for i, issue, what, members in found:
        out.append(f"  {i} ({issue}): {what} [in {', '.join(members)}]")
    st = stalls(log)
    if st["frames"]:
        causes = ", ".join(f"{c} {n} ({ms:.0f} ms)" for c, (n, ms) in
                           sorted(st["by_cause"].items(), key=lambda kv: -kv[1][1]))
        out.append(f"long frames: {st['frames']}: {causes}")
        for ms, t, frame, cause in st["worst"]:
            out.append(f"  {ms:.1f} ms at {t:.3f} s (frame {frame}): {cause}")
    else:
        out.append("long frames: none logged" + ("" if "[kz-stall]" in log else " (no [kz-stall] lines: a build before 0.9.0?)"))
    if st["waits"]:
        ms, t, kind, how = st["waits"][0]
        out.append(f"shader waits: {len(st['waits'])}, longest {kind} {ms:.1f} ms at {t:.3f} s ({how})")
    note = limit_over_refresh(log)
    if note:
        out.append("note: " + note)
    out += install_lines(texts)
    return out, found


def install_lines(texts, n=3):
    """The install record's newest n installs, one line each ("install: none recorded" when there is no record)."""
    sys.path.insert(0, os.path.join(ROOT, "tools", "release"))
    import install_record
    rec = next((t for name, t in texts.items() if os.path.basename(name) == install_record.NAME), None)
    if rec is None:
        return ["install: no install record (a package from before 0.9.0, or no install ran here)"]
    entries = install_record.parse(rec)
    lines = install_record.summary(entries, n)
    return [f"install: {len(install_record.runs(entries))} recorded"] + ["  " + ln for ln in lines]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    import triage_reports    # a RecompLauncher export: tools/triage_reports.py
    if argv and argv[0] in triage_reports.COMMANDS:
        return triage_reports.main(argv)
    if argv and os.path.exists(argv[0]) and triage_reports.is_export(argv[0]):
        return triage_reports.main(["reports"] + argv)
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("source", help="a play.log or a support package (.zip)")
    ap.add_argument("--table", default=TABLE, help="the signatures table (default: tools/crash-signatures.tsv)")
    a = ap.parse_args(argv)
    lines, _ = report(read_source(a.source), load_table(a.table))
    print(f"triage: {a.source}")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main())

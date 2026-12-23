#!/usr/bin/env python3
"""Writes docs/dev/switches.md: every environment variable the game reads, where it is read and which docs name it.

    python3 tools/switches.py           write docs/dev/switches.md
    python3 tools/switches.py --check   exit 1 if docs/dev/switches.md is not what it would write

The names come from the code itself: each getenv("NAME") in port/kz1hd/ (the files) and each one a patch to ps3recomp
adds (the patch's number, from port/patches/series). The docs column lists the files under docs/ and
AGENTS.md that name the variable; an empty one is a switch documented only where it is read, which is allowed
(AGENTS.md: "Environment switches are documented where they are read"), but a reader has to open the code. Names
built at run time (PAD_SCRIPT_1 from "PAD_SCRIPT_%d", ...) are not found, their base name usually is; nor are the
ones the pinned ps3recomp reads without a patch of ours. Standard library
only; reads the tree, writes one file.
"""
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "dev", "switches.md")
GETENV = re.compile(r'\bgetenv\s*\(\s*"([A-Za-z0-9_]+)"\s*\)')
SRC_EXT = (".c", ".cc", ".cpp", ".h", ".hpp")


def port_reads():
    """{name: sorted paths} for port/kz1hd/ (files, not lines: a line number would change with every edit above it)"""
    found = {}
    base = os.path.join(ROOT, "port", "kz1hd")
    for d, dirs, files in os.walk(base):
        dirs[:] = sorted(x for x in dirs if not x.startswith("build"))
        for f in sorted(files):
            if not f.endswith(SRC_EXT):
                continue
            p = os.path.join(d, f)
            rel = os.path.relpath(p, ROOT).replace(os.sep, "/")
            for name in GETENV.findall(open(p, encoding="utf-8", errors="replace").read()):
                found.setdefault(name, set()).add(rel)
    return {k: sorted(v) for k, v in found.items()}


def patch_reads():
    """{name: sorted patch numbers} for the lines the patches in port/patches/series add"""
    found = {}
    pdir = os.path.join(ROOT, "port", "patches")
    for entry in open(os.path.join(pdir, "series"), encoding="utf-8"):
        entry = entry.strip()
        if not entry or entry.startswith("#"):
            continue
        num = entry.split("-", 1)[0]
        added, removed, kept = set(), set(), []
        for line in open(os.path.join(pdir, entry), encoding="utf-8", errors="replace"):
            if line.startswith("+") and not line.startswith("+++"):
                added.update(GETENV.findall(line))
                kept.append(line)
            elif line.startswith("-") and not line.startswith("---"):
                removed.update(GETENV.findall(line))
            elif line.startswith(" "):
                kept.append(line)
        # a later patch that drops an earlier patch's getenv retires the switch, unless the patched lines still
        # name it in quotes (another getenv beside it, or a helper such as padv_env_name("PAD_VIRTUAL_FILE", ...))
        for name in removed - added:
            if not any('"%s"' % name in line for line in kept):
                found.pop(name, None)
        for name in added:
            found.setdefault(name, set()).add(num)
    return {k: sorted(v) for k, v in found.items()}


def doc_mentions(names):
    """{name: sorted doc paths that name it}"""
    docs = [os.path.join(ROOT, "AGENTS.md")]
    for d, dirs, files in os.walk(os.path.join(ROOT, "docs")):
        dirs.sort()
        docs += [os.path.join(d, f) for f in sorted(files) if f.endswith(".md")]
    out = {n: [] for n in names}
    for p in docs:
        if p == OUT:
            continue
        text = open(p, encoding="utf-8", errors="replace").read()
        words = set(re.findall(r"[A-Za-z0-9_]+", text))
        rel = os.path.relpath(p, os.path.join(ROOT, "docs", "dev")).replace(os.sep, "/")
        for n in names:
            if n in words:
                out[n].append(rel)
    return out


def render():
    port, patches = port_reads(), patch_reads()
    names = sorted(set(port) | set(patches))
    docs = doc_mentions(names)
    undocumented = sum(1 for n in names if not docs[n])
    lines = [
        "# Environment switches",
        "",
        "Every environment variable the game reads, generated from the code by `tools/switches.py`; never edit it by",
        "hand (`python3 tools/switches.py` rewrites it, a host test runs it with `--check`). What a switch does and its",
        "default are written where it is read (the second column); the third names the docs that explain it. Not listed:",
        "names built at run time (`PAD_SCRIPT_1`..`_3`), and what the pinned ps3recomp reads without a patch of ours.",
        "",
        f"{len(names)} switches: {len(port)} read in `port/kz1hd/`, {len(patches)} added by patches to ps3recomp "
        f"(by patch number, [patch-numbers.md](patch-numbers.md)); {undocumented} named in no doc.",
        "",
        "| Switch | Read in | Docs |",
        "|---|---|---|",
    ]
    for n in names:
        where = []
        for path in port.get(n, []):
            where.append(f"[{path.removeprefix('port/kz1hd/')}](../../{path})")
        if n in patches:
            where.append("patch " + ", ".join(patches[n]))
        refs = ", ".join(f"[{os.path.basename(d)}]({d})" for d in docs[n])
        lines.append(f"| `{n}` | {'; '.join(where)} | {refs} |")
    return "\n".join(lines) + "\n"


def main():
    text = render()
    if "--check" in sys.argv[1:]:
        old = open(OUT, encoding="utf-8").read() if os.path.exists(OUT) else ""
        if old != text:
            new_rows = set(text.splitlines()) - set(old.splitlines())
            gone = set(old.splitlines()) - set(text.splitlines())
            for line in sorted(gone):
                print("- " + line)
            for line in sorted(new_rows):
                print("+ " + line)
            print("docs/dev/switches.md is not what tools/switches.py writes: run python3 tools/switches.py and commit it")
            return 1
        print("docs/dev/switches.md: up to date")
        return 0
    with open(OUT, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)
    print(f"wrote {os.path.relpath(OUT, ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env bash
# The build in a hostile install path, with no game: CI's hostile-path jobs (.github/workflows/ci.yml) run it on every
# pull request, in a Linux container and on Windows (another drive than the system's), so that a path the build
# cannot take is found before a player's install stops on it (#84, #130, #193 and #195 were all found by players).
#   tools/hostile-path-build.sh DEST
# Copies this tree (without .git and work/) into DEST/src, then, with work/ in DEST/src/work, patches ps3recomp
# (tools/kzbuild.py patch), writes the stand-in lift (tools/stub_lift.py: the declarations the port uses, no game
# code), runs the install's own PC exam (tools/release/precheck.py, which must not refuse the path), and builds with
# KZ_NO_LINK=1: every object of ps3recomp's runtime, its libraries and the port's own sources, not the final link
# (the stand-in lift has no function bodies). DEST must hold a space and a character outside ASCII (the CI jobs give
# "Vekta Acao" with a c-cedilla and an a-tilde, HOSTILE_NAME in ci.yml). On Windows the build is kzbuild's own (the
# pinned llvm-mingw and libraries, fetched and checked); on Linux the system's clang, CMake and Ninja
# (KZ_LINUX_TOOLCHAIN=pinned for the pinned Zig, as the Linux release folder builds; CI runs both). KZ_JOBS caps the
# jobs.
set -euo pipefail
here=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
dest=${1:?usage: tools/hostile-path-build.sh DEST}
# Git Bash on Windows: the native form (D:/a/...), which Python, CMake and Ninja read as it is
if command -v cygpath >/dev/null 2>&1; then dest=$(cygpath -m "$dest"); fi
case "$dest" in *" "*) ;; *) echo "hostile-path-build: $dest has no space" >&2; exit 2 ;; esac
if ! LC_ALL=C grep -q '[^ -~]' <<<"$dest"; then echo "hostile-path-build: $dest has no character outside ASCII" >&2; exit 2; fi
py=${PYTHON:-python3}
command -v "$py" >/dev/null || py=python
mkdir -p "$dest/src"
(cd "$here" && tar --exclude=./work --exclude=.git -cf - .) | (cd "$dest/src" && tar -xf -)
cd "$dest/src"
export KZ_WORK="$dest/src/work" PYTHONUTF8=1
echo "== hostile path: $dest/src"
"$py" tools/kzbuild.py patch
"$py" tools/stub_lift.py --work "$KZ_WORK"
echo "== the PC exam on this path (tools/release/precheck.py)"
"$py" tools/release/precheck.py --root "$dest/src" --work "$KZ_WORK" --only path | tee "$dest/precheck.txt"
grep -q '^item=path status=ok' "$dest/precheck.txt" || { echo "hostile-path-build: the exam refused the path" >&2; exit 1; }
echo "== build, every object, no link"
KZ_NO_LINK=1 "$py" tools/kzbuild.py build
echo "hostile-path-build: done in $dest/src"

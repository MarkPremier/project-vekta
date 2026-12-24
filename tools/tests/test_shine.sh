#!/usr/bin/env bash
# Builds and runs test_shine.cpp against port/kz1hd/shine.h and the patched tree's rsx_dispatch.c
# (tools/ps3recomp-patched.sh first): patch 2123's hooks.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KZ_ROOT="$ROOT"; . "$ROOT/tools/env.sh"
P="$PS3RECOMP_DIR"
grep -q rsx_dispatch_set_vp_hooks "$P/libs/video/rsx_dispatch.h" ||
  { echo "FAIL: no patch 2123 in $P; run tools/ps3recomp-patched.sh" >&2; exit 1; }
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
"${CC:-cc}" -std=gnu17 -O1 -w -I "$P/include" -I "$P/libs/video" -c "$P/libs/video/rsx_dispatch.c" -o "$out/d.o"
"${CXX:-c++}" -std=gnu++20 -O1 -UNDEBUG -Wall -Werror -I "$ROOT/port/kz1hd" -I "$P/include" -I "$P/libs/video" \
  "$ROOT/tools/tests/test_shine.cpp" "$out/d.o" -o "$out/t"
timeout 60 "$out/t"

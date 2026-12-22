#!/usr/bin/env bash
# Builds and runs test_fs_view.cpp against the patched tree (tools/ps3recomp-patched.sh first): patch 4025's hook,
# with a ppu_recomp.h of its own (the generated one needs a lift).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KZ_ROOT="$ROOT"; . "$ROOT/tools/env.sh"
P="$PS3RECOMP_DIR"
[[ -f "$P/runtime/ppu/ppu_fs_view.h" ]] || { echo "FAIL: no ppu_fs_view.h in $P; run tools/ps3recomp-patched.sh" >&2; exit 1; }
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
echo '#include "ppu_context.h"' > "$out/ppu_recomp.h"
"${CXX:-c++}" -std=gnu++20 -O1 -UNDEBUG -w -I "$out" -I "$P/include" -I "$P/runtime/ppu" -I "$P/runtime/memory" \
  "$ROOT/tools/tests/test_fs_view.cpp" -o "$out/t"
timeout 60 "$out/t" "$out"

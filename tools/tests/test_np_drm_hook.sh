#!/usr/bin/env bash
# Builds and runs test_np_drm_hook.c against the patched tree (tools/ps3recomp-patched.sh first): patch 4024's hook.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KZ_ROOT="$ROOT"; . "$ROOT/tools/env.sh"
P="$PS3RECOMP_DIR"
[[ -f "$P/libs/network/sceNp.c" ]] || { echo "FAIL: no sceNp.c in $P; run tools/ps3recomp-patched.sh" >&2; exit 1; }
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
"${CC:-cc}" -std=gnu17 -O1 -UNDEBUG -w -I "$P/include" -I "$P/libs/network" "$ROOT/tools/tests/test_np_drm_hook.c" \
  -o "$out/t"
timeout 60 "$out/t"

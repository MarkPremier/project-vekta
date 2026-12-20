#!/usr/bin/env bash
# Patch 3049's --lean-drain on the patched tree (tools/ps3recomp-patched.sh first): ps3recomp's own check of which
# direct calls lose their trampoline drain (tools/test_ppu_lean_drain.py). tools/tests/test_kzbuild.py checks that
# the lift passes the option, and that KZ_LEAN_DRAIN=0 does not.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KZ_ROOT="$ROOT"; . "$ROOT/tools/env.sh"
t="$PS3RECOMP_DIR/tools/test_ppu_lean_drain.py"
[[ -f "$t" ]] || { echo "FAIL: no $t; run tools/ps3recomp-patched.sh" >&2; exit 1; }
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
cd "$out"   # the lifter writes nothing here; a stray file would land in the temporary folder
PYTHONDONTWRITEBYTECODE=1 timeout 120 python3 "$t"

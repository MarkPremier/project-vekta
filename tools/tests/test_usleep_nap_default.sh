#!/usr/bin/env bash
# PS3_USLEEP_NAP is on by default on Windows and PS3_USLEEP_WAIT_US is gone (patch 3051). Builds and runs
# test_usleep_nap_default.c against the patched tree (tools/ps3recomp-patched.sh first), then checks sys_timer.c.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
KZ_ROOT="$ROOT"; . "$ROOT/tools/env.sh"
P="$PS3RECOMP_DIR"
T="$P/runtime/syscalls/sys_timer.c"
[[ -f "$P/runtime/syscalls/usleep_nap.h" && -f "$T" ]] || { echo "FAIL: no usleep_nap.h in $P; run tools/ps3recomp-patched.sh" >&2; exit 1; }
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
"${CC:-cc}" -std=gnu17 -O1 -UNDEBUG -Wall -Werror -I "$P/runtime/syscalls" "$ROOT/tools/tests/test_usleep_nap_default.c" -o "$out/t"
timeout 60 "$out/t"
if grep -q 'getenv("PS3_USLEEP_WAIT_US")' "$T"; then echo "FAIL: sys_timer.c still reads PS3_USLEEP_WAIT_US" >&2; exit 1; fi
grep -q 'on = usleep_nap_wanted(e);' "$T" \
    || { echo "FAIL: sys_timer.c does not read PS3_USLEEP_NAP through usleep_nap_wanted()" >&2; exit 1; }
echo "ok   sys_timer.c: PS3_USLEEP_WAIT_US gone, PS3_USLEEP_NAP read through usleep_nap_wanted()"

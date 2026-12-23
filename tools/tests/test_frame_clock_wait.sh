#!/usr/bin/env bash
# Builds and runs test_frame_clock_wait.c: KZ_FRAME_CLOCK_WAIT on by default on Windows, off on Linux.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
"${CC:-cc}" -std=gnu17 -O1 -UNDEBUG -Wall -Werror -I "$ROOT/port/kz1hd" "$ROOT/tools/tests/test_frame_clock_wait.c" -o "$out/t"
timeout 60 "$out/t"

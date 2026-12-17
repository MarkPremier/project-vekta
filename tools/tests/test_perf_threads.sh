#!/usr/bin/env bash
# Builds and runs test_perf_threads.cpp against port/kz1hd/perf_threads.h (the Windows side runs in
# tools/wine-host-tests.sh).
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
"${CXX:-c++}" -std=gnu++17 -O1 -UNDEBUG -Wall -Werror -I "$ROOT/port/kz1hd" "$ROOT/tools/tests/test_perf_threads.cpp" \
  -o "$out/t" -pthread
timeout 60 "$out/t"

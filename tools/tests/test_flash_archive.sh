#!/usr/bin/env bash
# Builds and runs test_flash_archive.cpp against port/kz1hd/flash_archive.h, flash_fields.h, flash_core.h and the
# *_patches.h.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
"${CXX:-c++}" -std=c++17 -O1 -UNDEBUG -Wall -Werror -I "$ROOT/port/kz1hd" "$ROOT/tools/tests/test_flash_archive.cpp" \
  -o "$out/t" -lz
timeout 60 "$out/t" "$out"

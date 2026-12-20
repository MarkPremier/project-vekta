#!/usr/bin/env bash
# Builds and runs test_font_kerning.c against port/kz1hd/font_kerning.h.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
"${CC:-cc}" -std=c99 -O1 -UNDEBUG -Wall -Werror -I "$ROOT/port/kz1hd" "$ROOT/tools/tests/test_font_kerning.c" -o "$out/t"
timeout 60 "$out/t"

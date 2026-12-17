#!/usr/bin/env bash
# Builds test_post_queue.cpp against port/kz1hd/native_ppu/post_queue.cpp, with a ppu_recomp.h of its own (the
# generated one needs a lift), and runs it once per switch setting: the decision is read once per process.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
cat > "$out/ppu_recomp.h" <<'H'
#pragma once
#include <stdint.h>
#include <string.h>
typedef struct ppu_context { uint64_t gpr[32]; uint64_t lr; uint64_t thread_id; } ppu_context;
extern uint8_t* vm_base;
static inline uint32_t vm_read32(uint64_t a) { const uint8_t* p = vm_base + (uint32_t)a; return (uint32_t)p[0] << 24 | p[1] << 16 | p[2] << 8 | p[3]; }
static inline void vm_write32(uint64_t a, uint32_t v) { uint8_t* p = vm_base + (uint32_t)a; p[0] = v >> 24; p[1] = v >> 16; p[2] = v >> 8; p[3] = v; }
void func_00110D50_lifted(ppu_context* ctx);
H
"${CXX:-c++}" -std=c++17 -O1 -UNDEBUG -Wall -Werror -Wno-address -pthread -I "$out" -I "$ROOT/port/kz1hd/native_ppu" \
    "$ROOT/tools/tests/test_post_queue.cpp" -o "$out/t"
#               jm skipped  KZ_POST_QUEUE  published
run() { echo "-- jm skipped=$1 KZ_POST_QUEUE=${2:-unset}"; if [ -n "$2" ]; then KZ_POST_QUEUE=$2 timeout 60 "$out/t" "$1" "$3"; else env -u KZ_POST_QUEUE timeout 60 "$out/t" "$1" "$3"; fi; }
run 1 ""  0
run 1 0   0
run 1 1   1
run 0 ""  1
run 0 0   1

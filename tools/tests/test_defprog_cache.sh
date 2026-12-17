#!/usr/bin/env bash
# Builds and runs test_defprog_cache.cpp against port/kz1hd/native_ppu/defprog_cache.h and defprog.cpp, with a
# ppu_recomp.h of its own (the generated one needs a lift): the context's registers and guest memory only.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
cat > "$out/ppu_recomp.h" <<'H'
#pragma once
#include <stdint.h>
#include <string.h>
typedef struct ppu_context { uint64_t gpr[32]; uint64_t lr; uint64_t thread_id; } ppu_context;
extern uint8_t* vm_base;
static inline uint32_t vm_read32(uint64_t a) { uint32_t v; memcpy(&v, vm_base + (uint32_t)a, 4); return __builtin_bswap32(v); }
static inline uint8_t vm_read8(uint64_t a) { return vm_base[(uint32_t)a]; }
static inline void vm_write32(uint64_t a, uint32_t v) { v = __builtin_bswap32(v); memcpy(vm_base + (uint32_t)a, &v, 4); }
void func_0005456C_lifted(ppu_context* ctx);
void func_003D28EC_lifted(ppu_context* ctx);
void func_003D2798_lifted(ppu_context* ctx);
H
"${CXX:-c++}" -std=c++17 -O1 -UNDEBUG -Wall -Werror -I "$out" -I "$ROOT/port/kz1hd/native_ppu" \
    "$ROOT/tools/tests/test_defprog_cache.cpp" -o "$out/t"
timeout 60 "$out/t"

#!/usr/bin/env bash
# Builds and runs test_cg_skip.cpp against port/kz1hd/native_ppu/cg_skip.h and cg_skip.cpp, with a ppu_recomp.h of
# its own (the generated one needs a lift): the context's registers and guest memory only. Runs it twice: KZ_CG_SKIP
# on (the default) and off.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
cat > "$out/ppu_recomp.h" <<'H'
#pragma once
#include <stdint.h>
#include <string.h>
typedef struct ppu_context { uint64_t gpr[32]; double fpr[32]; uint64_t lr; } ppu_context;
extern uint8_t* vm_base;
static inline uint32_t vm_read32(uint64_t a) { uint32_t v; memcpy(&v, vm_base + (uint32_t)a, 4); return __builtin_bswap32(v); }
static inline void vm_write32(uint64_t a, uint32_t v) { v = __builtin_bswap32(v); memcpy(vm_base + (uint32_t)a, &v, 4); }
void func_0036678C_lifted(ppu_context* ctx);
void func_00366898_lifted(ppu_context* ctx);
void func_00366998_lifted(ppu_context* ctx);
void func_00366A8C_lifted(ppu_context* ctx);
void func_00366B74_lifted(ppu_context* ctx);
void func_00342660_lifted(ppu_context* ctx);
void func_0034249C_lifted(ppu_context* ctx);
H
"${CXX:-c++}" -std=c++17 -O1 -UNDEBUG -Wall -Werror -I "$out" -I "$ROOT/port/kz1hd/native_ppu" \
    "$ROOT/tools/tests/test_cg_skip.cpp" -o "$out/t"
timeout 60 "$out/t"
timeout 60 "$out/t" off

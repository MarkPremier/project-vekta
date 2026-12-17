#!/usr/bin/env bash
# Builds and runs test_label_wait.cpp against port/kz1hd/native_ppu/label_wait.h and psgl_label_wait.cpp, with a
# ppu_recomp.h of its own (the generated one needs a lift): the context's registers and guest memory reads only.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
out=$(mktemp -d); trap 'rm -rf "$out"' EXIT
cat > "$out/ppu_recomp.h" <<'H'
#pragma once
#include <stdint.h>
#include <string.h>
typedef struct ppu_context { uint64_t gpr[32]; uint64_t lr; uint64_t thread_id; } ppu_context;
extern uint8_t* vm_base;
static inline uint32_t vm_read32(uint64_t a) { uint32_t v; __atomic_load(reinterpret_cast<uint32_t*>(vm_base + (uint32_t)a), &v, __ATOMIC_ACQUIRE); return __builtin_bswap32(v); }
static inline uint8_t vm_read8(uint64_t a) { return __atomic_load_n(vm_base + (uint32_t)a, __ATOMIC_ACQUIRE); }
static inline void vm_write32(uint64_t a, uint32_t v) { v = __builtin_bswap32(v); __atomic_store(reinterpret_cast<uint32_t*>(vm_base + (uint32_t)a), &v, __ATOMIC_RELEASE); }
void func_00355334_lifted(ppu_context* ctx);
void func_00110E74_lifted(ppu_context* ctx);
H
"${CXX:-c++}" -std=c++17 -O1 -UNDEBUG -Wall -Werror -pthread -I "$out" -I "$ROOT/port/kz1hd/native_ppu" \
    "$ROOT/tools/tests/test_label_wait.cpp" -o "$out/t"
timeout 60 "$out/t"

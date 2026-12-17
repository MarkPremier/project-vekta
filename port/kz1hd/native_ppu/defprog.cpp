/*
 * Rasterizer::FindDefaultPrograms, func_0005456C, with its result cached (defprog_cache.h). See native_ppu.h.
 * DrawIndexed calls it (0x553D4) when +0x3A4 or +0x3A8 is 0: the 2D draws (grain strips, blits, quads).
 *
 * A hit applies the cached lookups with the guest's rule and writes +0x3A4/+0x3A8 as the lifted body would; it
 * builds no key string. A miss runs the lifted body, which calls the two map lookups func_003D28EC and
 * func_003D2798 (wrapped below only to record the index each returns), and stores the result.
 *
 * KZ_DEFPROG_CACHE=0 runs the lifted body on every call (default 1, the cache).
 *
 * Accepted difference: a hit skips func_0010C140's String allocations and releases (about 30 per call), which all
 * end before the function returns. Neither verifier sees the game's heap: KZ_NATIVE_VERIFY=1 runs the lifted body
 * after every hit and compares only +0x3A4/+0x3A8 (kz_native_check, "func_0005456C"); misses are counted as
 * "ran the lifted body", and so are the calls the cache does not take (more than 16 layers, no memory).
 * ASSUMPTION: the heap's state after an alloc/free pair is not observable by the game (not shown; a later allocation
 * could land at another address than it does on the PS3).
 *
 * EU: the caller's range 0x54FFC-0x553D8 differs in two instructions and 0x517B0-0x5193C also differs
 * (re/eu/address_map.tsv, "changed"); this file names no address in them. 0x5456C, 0x10C140 and the lookups are the
 * same code, the data address 0x82859C the same in both.
 */
#include "native_ppu.h"
#include <stdlib.h>
#define KZ_DEFPROG_R32(a) vm_read32(a)
#define KZ_DEFPROG_R8(a) vm_read8(a)
#include "defprog_cache.h"

namespace {

thread_local kz_defprog_cache* t_cache;   /* per thread: only the render thread draws, so one in practice */
thread_local int t_rec;                   /* set while a miss runs the lifted body */
thread_local uint32_t t_idx[2];
thread_local unsigned t_seen;

bool enabled()
{
    static const bool on = !(getenv("KZ_DEFPROG_CACHE") && atoi(getenv("KZ_DEFPROG_CACHE")) == 0);
    return on;
}

}  // namespace

void func_003D28EC(ppu_context* ctx)
{
    func_003D28EC_lifted(ctx);
    if (t_rec) { t_idx[0] = (uint32_t)ctx->gpr[3]; t_seen |= 1; }
}

void func_003D2798(ppu_context* ctx)
{
    func_003D2798_lifted(ctx);
    if (t_rec) { t_idx[1] = (uint32_t)ctx->gpr[3]; t_seen |= 2; }
}

void func_0005456C(ppu_context* ctx)
{
    const uint32_t rast = (uint32_t)ctx->gpr[3];
    uint32_t key[KZ_DEFPROG_KEY_MAX];
    const int n = enabled() ? kz_defprog_key(rast, 0x0082859Cu, key) : -1;
    if (n >= 0 && !t_cache) t_cache = (kz_defprog_cache*)calloc(1, sizeof *t_cache);
    if (n < 0 || !t_cache) {
        if (__builtin_expect(kz_native_verify, 0) && enabled()) kz_native_fallback("func_0005456C");
        func_0005456C_lifted(ctx);
        return;
    }

    if (const kz_defprog_entry* e = kz_defprog_find(t_cache, key, n)) {
        const uint32_t v0 = vm_read32(rast + 0x3A4u), f0 = vm_read32(rast + 0x3A8u);
        uint32_t v = v0, f = f0;
        kz_defprog_apply(e, &v, &f, vm_read32(rast + 0x2F4u), vm_read32(rast + 0x2F8u));
        if (__builtin_expect(!kz_native_verify, 1)) {
            if (v != v0) vm_write32(rast + 0x3A4u, v);
            if (f != f0) vm_write32(rast + 0x3A8u, f);
            return;
        }
        func_0005456C_lifted(ctx);
        const uint32_t mine[2] = {v, f}, lifted[2] = {vm_read32(rast + 0x3A4u), vm_read32(rast + 0x3A8u)};
        kz_native_check("func_0005456C", mine, lifted, sizeof mine);
        return;
    }

    if (__builtin_expect(kz_native_verify, 0)) kz_native_fallback("func_0005456C");
    t_rec = 1; t_seen = 0;
    func_0005456C_lifted(ctx);
    t_rec = 0;
    if (t_seen == 3) kz_defprog_store(t_cache, key, n, t_idx);
}

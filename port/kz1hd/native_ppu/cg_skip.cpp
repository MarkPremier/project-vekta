/*
 * The five Cg uniform entries the engine calls before every draw, with repeated fragment sets skipped and the plain
 * vertex setters done natively (cg_skip.h has the what and the why). See native_ppu.h.
 *
 * KZ_CG_SKIP=0 runs the lifted entries on every call (default 1).
 *
 * Why on by default: a skipped fragment set leaves the microcode as the set would have left it (cg_skip.h, from the
 * EBOOT), and the vertex path is the setter itself. Checked 2026-12-17/18: KZ_NATIVE_VERIFY=1 compared 32.3 million
 * vertex sets and 25.4 million fragment places in 300 s of Level 1 play (and 31.2 million and 24.3 million on the
 * Level 1 route) with 0 mismatches; the Level 9 visual route (patio9-082-60rb, 2 pairs) drew its 32 judged frames
 * with no block over the bound and at most 5.7 of 255 apart. The one accepted difference is the unread padding word
 * of 3-float and 1-float constants (cg_skip.h, ASSUMPTION). KZ_CG_SKIP=0 stays as the A side of an A/B and as the
 * way back if a shader is ever seen to read that word.
 *
 * KZ_NATIVE_VERIFY=1 runs the lifted entry on every handled call as well (its result is the one kept):
 *   - "cg vertex": the slot's n words and the dirty word ctx+0x1750 after the lifted setter, against what the native
 *     path computed from the same state;
 *   - "cg fragment": for a call that would have been skipped, the value words the lifted setter wrote for each place
 *     in the microcode, read back from the command buffer, against the last words written to that place by a set
 *     through these entries (a place not seen before counts as not compared), and the shadow before and after.
 * Fragment calls that would not be skipped are counted as "ran the lifted body".
 *
 * A [kz-cg] line on stderr gives the counts every 2^22 calls and at quit.
 *
 * EU: the setter addresses go through KZ_GA (the PSGL range moves by 160 bytes); data addresses are the same.
 */
#include "native_ppu.h"
#include <atomic>
#include <stdio.h>
#include <stdlib.h>
#include <unordered_map>
#include <vector>
#define KZ_CG_R32(a) vm_read32(a)
#include "cg_skip.h"

namespace {

std::atomic<uint32_t> s_gen{1};             /* bumped by every program set-up and release */
thread_local std::vector<kz_cg_prime>* t_prime;
std::atomic<unsigned long> s_calls, s_vertex, s_vertex_equal, s_skipped, s_sent, s_other;

struct Place { uint32_t w[4]; int k; };
thread_local std::unordered_map<uint32_t, Place>* t_places;   /* KZ_NATIVE_VERIFY: last words per microcode place */

bool enabled()
{
    static const bool on = !(getenv("KZ_CG_SKIP") && atoi(getenv("KZ_CG_SKIP")) == 0);
    return on;
}

void report()
{
    fprintf(stderr, "[kz-cg] calls=%lu vertex=%lu (equal %lu) fragment skipped=%lu sent=%lu other=%lu\n",
            s_calls.load(), s_vertex.load(), s_vertex_equal.load(), s_skipped.load(), s_sent.load(), s_other.load());
}

uint32_t fw(double d)
{
    const float f = (float)d;
    uint32_t u;
    memcpy(&u, &f, 4);
    return u;
}

kz_cg_prime* prime_slot(uint32_t h)
{
    if (!t_prime) t_prime = new std::vector<kz_cg_prime>();
    const uint32_t i = h & 0x3FFFFFu;
    if (i >= t_prime->size()) t_prime->resize(i + 1u + 256u, kz_cg_prime{0, 0});
    return &(*t_prime)[i];
}

/* KZ_NATIVE_VERIFY, fragment: what the lifted setter wrote, checked against the last words of each place. */
struct FragCheck { bool candidate; int n; unsigned compared, unknown, bad; };
void on_place(void* arg, uint32_t off, const uint32_t* w, int k)
{
    FragCheck* c = (FragCheck*)arg;
    if (!t_places) t_places = new std::unordered_map<uint32_t, Place>();
    auto it = t_places->find(off);
    const int n = c->n < k ? c->n : k;
    if (c->candidate) {
        if (it == t_places->end()) c->unknown++;
        else {
            c->compared++;
            kz_native_check("cg fragment", it->second.w, w, 4u * (size_t)n);
        }
    }
    Place& p = (*t_places)[off];
    memcpy(p.w, w, 4u * (size_t)k);
    p.k = k;
}

void run(ppu_context* ctx, int e, void (*lifted)(ppu_context*))
{
    const unsigned long calls = ++s_calls;
    if ((calls & ((1ul << 22) - 1)) == 0) report();
    if (calls == 1) kz_native_at_quit(report);
    const uint32_t ctxw = vm_read32(KZ_CG_CTX_EA), h = (uint32_t)ctx->gpr[3];
    const uint32_t rec = enabled() ? kz_cg_record(ctxw, h) : 0;
    const kz_cg_setter s = rec ? kz_cg_classify(vm_read32(vm_read32(rec + (e == 4 ? 0xCu : 4u)))) : kz_cg_setter{KZ_CG_OTHER, 0};
    if ((s.kind == KZ_CG_OTHER) || (e == 4) != (s.n == 16)) {
        s_other++;
        lifted(ctx);
        return;
    }

    uint32_t v[16];
    if (e == 4) {
        const uint32_t m = (uint32_t)ctx->gpr[4];
        for (int i = 0; i < 16; i++) v[i] = vm_read32(m + 4u * (uint32_t)i);
    } else {
        const int nf = 4 - e;
        uint32_t f[4] = {0, 0, 0, 0};
        for (int i = 0; i < nf; i++) f[i] = fw(ctx->fpr[1 + i]);
        kz_cg_vector_buffer(nf, f, v);
    }
    const uint32_t slot = vm_read32(rec + 0x10u);
    const bool equal = kz_cg_equal(slot, v, s.n);

    if (s.kind == KZ_CG_VERTEX) {
        s_vertex++;
        if (equal) s_vertex_equal++;
        const uint32_t dirty = vm_read32(ctxw + 0x1750u) | 8u;
        if (__builtin_expect(!kz_native_verify, 1)) {
            if (!equal)
                for (int i = 0; i < s.n; i++) vm_write32(slot + 4u * (uint32_t)i, v[i]);
            vm_write32(ctxw + 0x1750u, dirty);
            return;
        }
        lifted(ctx);
        uint32_t mine[17], got[17];
        memcpy(mine, v, 4u * (size_t)s.n);
        mine[s.n] = dirty;
        for (int i = 0; i < s.n; i++) got[i] = vm_read32(slot + 4u * (uint32_t)i);
        got[s.n] = vm_read32(ctxw + 0x1750u);
        kz_native_check("cg vertex", mine, got, 4u * (size_t)(s.n + 1));
        return;
    }

    kz_cg_prime* pr = prime_slot(h);
    const uint32_t gen = s_gen.load(std::memory_order_acquire);
    const bool candidate = equal && pr->rec == rec && pr->gen == gen;
    if (candidate && __builtin_expect(!kz_native_verify, 1)) {
        s_skipped++;
        return;
    }
    s_sent += !candidate;
    s_skipped += candidate;
    if (__builtin_expect(!kz_native_verify, 1)) {
        lifted(ctx);
        *pr = kz_cg_prime{rec, gen};
        return;
    }
    uint32_t before[4], after[4];
    for (int i = 0; i < s.n; i++) before[i] = vm_read32(slot + 4u * (uint32_t)i);
    const uint32_t cur0 = vm_read32(KZ_CG_CB_EA + 0x1Cu);
    lifted(ctx);
    const uint32_t cur1 = vm_read32(KZ_CG_CB_EA + 0x1Cu);
    *pr = kz_cg_prime{rec, gen};
    FragCheck c{candidate, s.n, 0, 0, 0};
    if (kz_cg_parse(cur0, cur1, on_place, &c) < 0 || c.unknown) {
        if (candidate) kz_native_skip("cg fragment");
    }
    if (candidate) {
        for (int i = 0; i < s.n; i++) after[i] = vm_read32(slot + 4u * (uint32_t)i);
        kz_native_check("cg fragment shadow", before, after, 4u * (size_t)s.n);
    } else {
        kz_native_fallback("cg fragment");
    }
}

}  // namespace

/* cgProgram_InitFromBinary and cgProgram_FreeRuntime: a program's records and microcode come and go. */
void func_00342660(ppu_context* ctx)
{
    s_gen.fetch_add(1, std::memory_order_acq_rel);
    func_00342660_lifted(ctx);
    s_gen.fetch_add(1, std::memory_order_acq_rel);
}
void func_0034249C(ppu_context* ctx)
{
    s_gen.fetch_add(1, std::memory_order_acq_rel);
    func_0034249C_lifted(ctx);
    s_gen.fetch_add(1, std::memory_order_acq_rel);
}

void func_0036678C(ppu_context* ctx)
{ run(ctx, 0, func_0036678C_lifted); }
void func_00366898(ppu_context* ctx)
{ run(ctx, 1, func_00366898_lifted); }
void func_00366998(ppu_context* ctx)
{ run(ctx, 2, func_00366998_lifted); }
void func_00366A8C(ppu_context* ctx)
{ run(ctx, 3, func_00366A8C_lifted); }
void func_00366B74(ppu_context* ctx)
{ run(ctx, 4, func_00366B74_lifted); }

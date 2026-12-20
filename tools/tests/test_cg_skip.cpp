// The Cg uniform entries of port/kz1hd/native_ppu/cg_skip.cpp (cg_skip.h) against a model of the lifted entries and
// setters in fake guest memory: the entries' handle check and 16-byte buffers, the plain vertex setters (copy n
// words into the slot, OR 8 into ctx+0x1750), the plain fragment setters (copy n words into the shadow, write the
// setter's command words for every place of the constant, which the model's "RSX" then stores in its microcode) and
// one setter the wrapper does not handle. After every call the slot, the dirty word and the microcode words the
// shader reads must be what the always-lifted model gives. Covers: vertex vectors, a 4f entry on a 3-float parameter,
// the matrix; a fragment set skipped only when equal and primed; a parameter whose shadow already equals its first
// value (not primed); a program set-up or release unpriming everything; a record replaced under the same handle;
// bad handles; an unhandled setter; KZ_CG_SKIP=0 (argument "off"); and KZ_NATIVE_VERIFY passing on the faithful model
// and catching a shadow changed behind the entries' back.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <vector>
uint8_t* vm_base;
int kz_native_verify;
static int g_lifted, g_bad, g_checked, g_fallback, g_skipped_check, g_ok = 1;
void kz_native_check(const char*, const void* a, const void* b, size_t n) { g_checked++; if (memcmp(a, b, n)) g_bad++; }
void kz_native_fallback(const char*) { g_fallback++; }
void kz_native_skip(const char*) { g_skipped_check++; }
void kz_native_at_quit(void (*)(void)) {}
#include "cg_skip.cpp"

#define CHECK(c) do { if (!(c)) { fprintf(stderr, "FAIL %s:%d: %s\n", __FILE__, __LINE__, #c); g_ok = 0; } } while (0)

static const uint32_t CTX = 0x00100000u, TBL = 0x00110000u, REC = 0x00120000u, OPD = 0x00130000u, SLOTS = 0x00140000u,
                      MAT = 0x00150000u, CB = 0x00200000u, NREC = 12;
static uint32_t rd(uint32_t a) { return vm_read32(a); }
static void wr(uint32_t a, uint32_t v) { vm_write32(a, v); }
static uint32_t fbits(float f) { uint32_t u; memcpy(&u, &f, 4); return u; }

// The model's microcode, by RSX offset, and each fragment record's places.
static std::map<uint32_t, uint32_t> g_ucode;
static std::map<uint32_t, std::vector<uint32_t>> g_places;
static uint32_t g_garbage = 0xDEAD0000u;

static void emit(uint32_t& p, uint32_t w) { wr(p, w); p += 4; }
static void model_setter(uint32_t code, uint32_t rec, const uint32_t* v)
{
    const kz_cg_setter s = kz_cg_classify(code);
    const uint32_t slot = rd(rec + 0x10);
    if (s.kind == KZ_CG_OTHER) { wr(slot, v[0] ^ 0x5A5A5A5Au); return; }   // something the wrapper must leave alone
    for (int i = 0; i < s.n; i++) wr(slot + 4u * i, v[i]);
    if (s.kind == KZ_CG_VERTEX) { wr(CTX + 0x1750, rd(CTX + 0x1750) | 8u); return; }
    uint32_t p = rd(KZ_CG_CB_EA + 0x1C);
    const auto& pl = g_places[rec];
    if (!pl.empty()) { emit(p, 0x46188); emit(p, 0xFEED0000u); }
    for (uint32_t at : pl) {
        const int k = s.n >= 3 ? 4 : 2;
        emit(p, 0x4630C); emit(p, at & ~0x3Fu); emit(p, 0x86300); emit(p, 0xB); emit(p, 0x10001000u);
        emit(p, 0xCA304); emit(p, (at >> 2) & 0xF); emit(p, 0x10000u | k); emit(p, 0x10000u | k);
        emit(p, k == 4 ? 0x10A400u : 0x8A400u);
        for (int i = 0; i < k; i++) {
            const uint32_t w = i < s.n ? rd(slot + 4u * i) : g_garbage++;   // the setter leaves the rest as the buffer held
            emit(p, w);
            g_ucode[at + 4u * i] = w;                                       // what the RSX then stores
        }
    }
    wr(KZ_CG_CB_EA + 0x1C, p);
}

// The lifted entries: the handle check, the buffer, the setter through the record's descriptor.
static void model_entry(ppu_context* ctx, int e)
{
    g_lifted++;
    const uint32_t rec = kz_cg_record(CTX, (uint32_t)ctx->gpr[3]);
    if (!rec) return;   // the entries report a Cg error or call nothing
    uint32_t v[16];
    if (e == 4) for (int i = 0; i < 16; i++) v[i] = rd((uint32_t)ctx->gpr[4] + 4u * i);
    else {
        uint32_t f[4] = {0, 0, 0, 0};
        for (int i = 0; i < 4 - e; i++) f[i] = fbits((float)ctx->fpr[1 + i]);
        kz_cg_vector_buffer(4 - e, f, v);
    }
    model_setter(rd(rd(rec + (e == 4 ? 0xC : 4))), rec, v);
}
void func_0036678C_lifted(ppu_context* c) { model_entry(c, 0); }
void func_00366898_lifted(ppu_context* c) { model_entry(c, 1); }
void func_00366998_lifted(ppu_context* c) { model_entry(c, 2); }
void func_00366A8C_lifted(ppu_context* c) { model_entry(c, 3); }
void func_00366B74_lifted(ppu_context* c) { model_entry(c, 4); }
void func_00342660_lifted(ppu_context*) {}
void func_0034249C_lifted(ppu_context*) {}

static uint32_t g_opd_next = OPD;
static uint32_t opd(uint32_t code) { const uint32_t d = g_opd_next; g_opd_next += 8; wr(d, code); return d; }
// Record i (handle i + 1) with the given setter code at +4 (or +0xC for a matrix), its slot at SLOTS + 0x100 i.
static uint32_t make_rec(uint32_t i, uint32_t code, bool matrix, uint32_t rec_ea = 0)
{
    const uint32_t rec = rec_ea ? rec_ea : REC + 0x40 * i;
    wr(rec + 4, opd(matrix ? 0x00326164u : code));
    wr(rec + 0xC, opd(matrix ? code : 0x00326B84u));
    wr(rec + 0x10, SLOTS + 0x100 * i);
    wr(TBL + 4 * i, rec);
    return rec;
}

static void call(int e, uint32_t h, float x, float y = 0, float z = 0, float w = 0, uint32_t mat = 0)
{
    ppu_context c{};
    c.gpr[3] = h; c.gpr[4] = mat;
    c.fpr[1] = x; c.fpr[2] = y; c.fpr[3] = z; c.fpr[4] = w;
    if (e == 0) func_0036678C(&c); else if (e == 1) func_00366898(&c); else if (e == 2) func_00366998(&c);
    else if (e == 3) func_00366A8C(&c); else func_00366B74(&c);
}

// The microcode words the shader reads (n of each place) equal the shadow.
static bool ucode_holds_shadow(uint32_t rec, int n)
{
    for (uint32_t at : g_places[rec])
        for (int i = 0; i < n; i++)
            if (g_ucode[at + 4u * i] != rd(rd(rec + 0x10) + 4u * i)) return false;
    return true;
}

int main(int argc, char** argv)
{
    const bool off = argc > 1 && !strcmp(argv[1], "off");
    if (off) setenv("KZ_CG_SKIP", "0", 1);
    vm_base = (uint8_t*)calloc(1, 0x02000000u);
    wr(KZ_CG_CTX_EA, CTX);
    wr(CTX + 0x177C, TBL); wr(CTX + 0x177C + 8, NREC);
    wr(KZ_CG_CB_EA + 0x18, CB + 0x100000); wr(KZ_CG_CB_EA + 0x1C, CB);

    const uint32_t v4 = make_rec(0, 0x00326128u, false);       // handle 1: vertex float4
    const uint32_t v3 = make_rec(1, 0x003260F4u, false);       // handle 2: vertex float3
    const uint32_t vm = make_rec(2, 0x00326B20u, true);        // handle 3: vertex float4x4
    const uint32_t f4 = make_rec(3, 0x00344160u, false);       // handle 4: fragment float4, two places
    const uint32_t f3 = make_rec(4, 0x00332E04u, false);       // handle 5: fragment float3
    const uint32_t f2 = make_rec(5, 0x00344764u, false);       // handle 6: fragment float2
    const uint32_t f1 = make_rec(6, 0x00333118u, false);       // handle 7: fragment float1
    const uint32_t ot = make_rec(7, 0x00326164u, false);       // handle 8: a vertex array setter, not handled
    make_rec(8, 0x00344160u, false); wr(TBL + 4 * 8, 0);       // handle 9: no record
    g_places[f4] = {0x9000, 0x9050};
    g_places[f3] = {0x9100};
    g_places[f2] = {0x9208};
    g_places[f1] = {0x9304};
    (void)v3;

    // Vertex: native when on (no lifted call), the slot and bit 8 as the setter leaves them, equal or not.
    int l0 = g_lifted;
    call(0, 1, 1, 2, 3, 4);
    CHECK(rd(rd(v4 + 0x10) + 12) == fbits(4) && (rd(CTX + 0x1750) & 8));
    wr(CTX + 0x1750, 0);
    call(0, 1 | (5u << 22), 1, 2, 3, 4);                       // equal, with array-element bits: bit 8 again
    CHECK(rd(CTX + 0x1750) == 8);
    wr(rd(v3 + 0x10) + 12, 0x77777777u);
    call(0, 2, 5, 6, 7, 8);                                    // a 4f entry on a float3: three words, the fourth kept
    CHECK(rd(rd(v3 + 0x10) + 8) == fbits(7) && rd(rd(v3 + 0x10) + 12) == 0x77777777u);
    call(1, 2, 9, 10, 11);
    CHECK(rd(rd(v3 + 0x10) + 8) == fbits(11));
    for (int i = 0; i < 16; i++) wr(MAT + 4 * i, fbits((float)i));
    call(4, 3, 0, 0, 0, 0, MAT);
    CHECK(rd(rd(vm + 0x10) + 60) == fbits(15));
    CHECK(g_lifted - l0 == (off ? 5 : 0));

    // Fragment: the first set is sent; an equal one is skipped; a changed one is sent; the shader's words follow.
    l0 = g_lifted;
    uint32_t cur = rd(KZ_CG_CB_EA + 0x1C);
    call(0, 4, 1, 2, 3, 4);
    CHECK(g_lifted - l0 == 1 && rd(KZ_CG_CB_EA + 0x1C) != cur && ucode_holds_shadow(f4, 4));
    cur = rd(KZ_CG_CB_EA + 0x1C);
    call(0, 4, 1, 2, 3, 4);
    CHECK(g_lifted - l0 == (off ? 2 : 1) && (off || rd(KZ_CG_CB_EA + 0x1C) == cur) && ucode_holds_shadow(f4, 4));
    call(0, 4, 1, 2, 3, 5);
    CHECK(g_lifted - l0 == (off ? 3 : 2) && ucode_holds_shadow(f4, 4));
    // 3, 2, 1 floats, each through the entry of its size: second call skipped.
    for (int k = 0; k < 3; k++) {
        const uint32_t h = 5 + k, rec = (k == 0 ? f3 : k == 1 ? f2 : f1);
        l0 = g_lifted;
        call(1 + k, h, 0.5f, 0.25f, 0.125f);
        call(1 + k, h, 0.5f, 0.25f, 0.125f);
        CHECK(g_lifted - l0 == (off ? 2 : 1) && ucode_holds_shadow(rec, 3 - k));
    }

    // Not primed: the shadow already holds the first value (a parameter without a default starts at 0).
    const uint32_t fz = make_rec(9, 0x00344160u, false);       // handle 10
    g_places[fz] = {0x9400};
    g_ucode[0x9400] = 0x3F800000u;                             // what the compiler put in the microcode
    l0 = g_lifted;
    call(0, 10, 0, 0, 0, 0);
    CHECK(g_lifted - l0 == 1 && ucode_holds_shadow(fz, 4));

    // A program set-up or release unprimes every parameter.
    l0 = g_lifted;
    { ppu_context c{}; func_00342660(&c); }
    call(0, 4, 1, 2, 3, 5);
    call(0, 4, 1, 2, 3, 5);
    { ppu_context c{}; func_0034249C(&c); }
    call(0, 4, 1, 2, 3, 5);
    CHECK(g_lifted - l0 == (off ? 3 : 2));

    // A new record under the same handle is not primed, even with an equal shadow.
    const uint32_t fn = make_rec(3, 0x00344160u, false, REC + 0x40 * 11);
    g_places[fn] = {0x9500};
    for (int i = 0; i < 4; i++) wr(rd(fn + 0x10) + 4u * i, fbits((float)(i + 1) + (i == 3)));
    l0 = g_lifted;
    call(0, 4, 1, 2, 3, 5);
    CHECK(g_lifted - l0 == 1 && ucode_holds_shadow(fn, 4));

    // Bad handles and an unhandled setter run the lifted entry.
    l0 = g_lifted;
    call(0, 0, 1); call(0, 9, 1); call(0, 200, 1); call(0, 8, 1);
    CHECK(g_lifted - l0 == 4 && rd(rd(ot + 0x10)) == (fbits(1) ^ 0x5A5A5A5Au));
    call(4, 1, 0, 0, 0, 0, MAT);                               // the matrix entry on a vector parameter: +0xC is not handled
    CHECK(g_lifted - l0 == 5);

    // KZ_NATIVE_VERIFY: the faithful model passes; a shadow changed without an upload is caught.
    if (!off) {
        kz_native_verify = 1;
        g_bad = g_checked = 0;
        call(0, 1, 1, 2, 3, 4); call(0, 1, 7, 2, 3, 4); call(4, 3, 0, 0, 0, 0, MAT);
        call(0, 4, 1, 2, 3, 5); call(0, 4, 1, 2, 3, 5); call(1, 5, 0.5f, 0.25f, 0.125f); call(3, 7, 0.5f);
        CHECK(g_checked >= 6 && g_bad == 0);
        wr(rd(fn + 0x10) + 4, fbits(9));                       // another writer, no upload
        call(0, 4, 1, 9, 3, 5);                                // equal to the shadow, not to the microcode
        CHECK(g_bad > 0);
        kz_native_verify = 0;
    }

    if (!g_ok) return 1;
    printf("test_cg_skip%s: ok\n", off ? " (KZ_CG_SKIP=0)" : "");
    return 0;
}

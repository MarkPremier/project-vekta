// The cache of Rasterizer::FindDefaultPrograms (port/kz1hd/native_ppu/defprog_cache.h, defprog.cpp) against a model
// of the lifted body in fake guest memory: the model builds the key string from the layer fields func_0010C140 reads,
// looks it up in two open-addressed maps through the wrapped lookups, and applies func_0005456C's rule. Every call
// through the cache must leave +0x3A4/+0x3A8 as the model does from the same state, and a repeated call must not
// run the lifted body. Covers: a hit; a miss keeping the previous value and the fallback when that is 0; a found
// entry whose value is 0 taking the current fallback on every hit; a value changed or an entry cleared in place;
// an insert; each of the eleven layer fields, the layer count and the string pointer at 0x82859C changing the key;
// and KZ_NATIVE_VERIFY comparing a hit with the lifted body.
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <vector>
uint8_t* vm_base;
static int g_lifted, g_bad, g_checked, g_fallback;
int kz_native_verify;
void kz_native_check(const char*, const void* a, const void* b, size_t n) { g_checked++; if (memcmp(a, b, n)) g_bad++; }
void kz_native_fallback(const char*) { g_fallback++; }
#include "defprog.cpp"

static const uint32_t R = 0x00100000u, ARR = 0x00180000u, LAYER0 = 0x00200000u, VMAP = 0x00300000u,
                      FMAP = 0x00310000u, TAIL = 0x0082859Cu, MASK = 31;
static std::vector<std::string> g_strings;   // a map entry's word 1 indexes this
static std::string g_key;                     // the key the model is looking up

static uint32_t rd(uint32_t a) { return vm_read32(a); }
static void wr(uint32_t a, uint32_t v) { vm_write32(a, v); }

// The lookups' bodies: probe every used slot for the key (the real maps hash; the index is what matters here).
static void lookup(ppu_context* ctx)
{
    const uint32_t map = (uint32_t)ctx->gpr[3], arr = rd(map + 4), mask = rd(map + 0xC);
    ctx->gpr[3] = 0xFFFFFFFFu;
    for (uint32_t i = 0; i <= mask; i++)
        if ((rd(arr + i * 12) & 0x80000000u) && g_strings[rd(arr + i * 12 + 4)] == g_key) { ctx->gpr[3] = i; return; }
}
void func_003D28EC_lifted(ppu_context* ctx) { lookup(ctx); }
void func_003D2798_lifted(ppu_context* ctx) { lookup(ctx); }

static std::string key_string(uint32_t r)
{
    char b[256];
    std::string s;
    const uint32_t list = r + 0x3B0, n = rd(list), arr = rd(list + 8);
    snprintf(b, sizeof b, "%d;", (int)n); s += b;
    for (uint32_t i = 0; i < n; i++) {
        const uint32_t l = rd(arr + 4 * i);
        snprintf(b, sizeof b, "%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d|", (int)rd(l), (int)rd(l + 0x10), vm_read8(l + 0x28) != 0,
                 (int)rd(l + 0x2C), (int)rd(l + 0x30), vm_read8(l + 0x34) != 0xFF, (int)rd(l + 0x38), (int)rd(l + 0x4C),
                 (int)rd(l + 0x54), rd(l + 0x5C) != 0, vm_read8(l + 0x71) & 1);
        s += b;
    }
    snprintf(b, sizeof b, "%x", rd(TAIL)); s += b;   // the string 0x82859C points to stands for itself
    return s;
}

// The lifted func_0005456C, after its decompiled text (kb.py fn 0x5456C).
void func_0005456C_lifted(ppu_context* ctx)
{
    g_lifted++;
    const uint32_t r = (uint32_t)ctx->gpr[3];
    g_key = key_string(r);
    ppu_context c = *ctx;
    c.gpr[3] = r + 0x2D4; func_003D28EC(&c);
    int32_t i = (int32_t)c.gpr[3];
    if (i == -1) i = (int32_t)rd(r + 0x2E0) + 1;
    if (i >= 0 && i <= (int32_t)rd(r + 0x2E0) && (rd(rd(r + 0x2D8) + i * 12) & 0x80000000u)) wr(r + 0x3A4, rd(rd(r + 0x2D8) + i * 12 + 8));
    c = *ctx;
    c.gpr[3] = r + 0x2E4; func_003D2798(&c);
    i = (int32_t)c.gpr[3];
    uint32_t f = rd(r + 0x3A8);
    if (i == -1) i = (int32_t)rd(r + 0x2F0) + 1;
    if (i <= (int32_t)rd(r + 0x2F0) && i >= 0 && (rd(rd(r + 0x2E8) + i * 12) & 0x80000000u)) {
        f = rd(rd(r + 0x2E8) + i * 12 + 8);
        wr(r + 0x3A8, f);
    }
    if (rd(r + 0x3A4) == 0) wr(r + 0x3A4, rd(r + 0x2F4));
    if (f == 0) wr(r + 0x3A8, rd(r + 0x2F8));
}

static int fails;
static void check(bool ok, const char* what) { printf("%s %s\n", ok ? "ok  " : "FAIL", what); if (!ok) fails++; }

// Puts the current key into map `map` (base of its entries) with `value`, in the next free slot; bumps the count.
static uint32_t put(uint32_t map_head, uint32_t value)
{
    const uint32_t arr = rd(map_head + 4);
    g_strings.push_back(key_string(R));
    for (uint32_t i = 0; i <= MASK; i++)
        if (!(rd(arr + i * 12) & 0x80000000u)) {
            wr(arr + i * 12, 0x80000000u | i); wr(arr + i * 12 + 4, (uint32_t)g_strings.size() - 1); wr(arr + i * 12 + 8, value);
            wr(map_head + 8, rd(map_head + 8) + 1);
            return arr + i * 12;
        }
    abort();
}

// One call through the cache and one through the model from the same +0x3A4/+0x3A8; true when they agree.
// *ran: whether the cached call ran the lifted body.
static bool same(uint32_t v0, uint32_t f0, bool* ran)
{
    ppu_context ctx{};
    ctx.gpr[3] = R;
    wr(R + 0x3A4, v0); wr(R + 0x3A8, f0);
    const int before = g_lifted;
    func_0005456C(&ctx);
    *ran = g_lifted != before;
    const uint32_t cv = rd(R + 0x3A4), cf = rd(R + 0x3A8);
    wr(R + 0x3A4, v0); wr(R + 0x3A8, f0);
    func_0005456C_lifted(&ctx);
    return cv == rd(R + 0x3A4) && cf == rd(R + 0x3A8);
}
// Two calls: the first may miss, the second must hit; both must agree with the model.
static void twice(uint32_t v0, uint32_t f0, const char* what)
{
    bool ran1, ran2;
    const bool a = same(v0, f0, &ran1), b = same(v0, f0, &ran2);
    std::string w = what;
    check(a && b, (w + ": same result as the lifted body").c_str());
    check(!ran2, (w + ": the repeated call hits the cache").c_str());
}

int main()
{
    vm_base = (uint8_t*)calloc(1, 16u << 20);
    g_strings.push_back("");
    // The rasterizer: two maps, the fallbacks, one layer.
    wr(R + 0x2D8, VMAP); wr(R + 0x2E0, MASK); wr(R + 0x2E8, FMAP); wr(R + 0x2F0, MASK);
    wr(R + 0x2F4, 0xF00Fu); wr(R + 0x2F8, 0xF11Fu);
    wr(R + 0x3B0, 1); wr(R + 0x3B8, ARR); wr(ARR, LAYER0);
    wr(TAIL, 0x00532D00u);
    for (uint32_t o = 0; o < 0x80; o += 4) wr(LAYER0 + o, 0x01010101u * (o + 1));

    const uint32_t va = put(R + 0x2D4, 0xA0A0u);
    put(R + 0x2E4, 0xB0B0u);
    twice(0x1111, 0x2222, "a key in both maps");

    // A key in neither map: the previous values stay, or take the fallback when 0.
    wr(LAYER0, 7);
    twice(0x1111, 0x2222, "a key in no map keeps the previous pair");
    twice(0, 0, "a key in no map with a previous 0 takes the fallback");

    // Found with the value 0: the fallback, read again on every hit.
    wr(LAYER0, 8);
    put(R + 0x2D4, 0); put(R + 0x2E4, 0);
    twice(0x1111, 0x2222, "a found 0 takes the fallback");
    wr(R + 0x2F4, 0xF22Fu); wr(R + 0x2F8, 0xF33Fu);
    { bool ran; check(same(0x1111, 0x2222, &ran) && !ran, "a found 0 takes the new fallback on a hit"); }

    // In-place changes of the cached entry, and an insert.
    wr(LAYER0, 0x01010101u);
    twice(0x1111, 0x2222, "back to the first key");
    wr(va + 8, 0xA1A1u);
    { bool ran; check(same(0x1111, 0x2222, &ran) && ran, "a value changed in place is a miss"); }
    wr(va, rd(va) & 0x7FFFFFFFu);
    { bool ran; check(same(0x1111, 0x2222, &ran) && ran, "an entry cleared in place is a miss"); }
    twice(0x1111, 0x2222, "a cleared entry");
    wr(LAYER0, 9);
    twice(0x3333, 0x4444, "a key not yet in the maps");
    put(R + 0x2D4, 0xC0C0u);
    { bool ran; check(same(0x3333, 0x4444, &ran) && ran, "inserting the key is a miss"); }
    twice(0x3333, 0x4444, "the inserted key");

    // Every field of the key: a change gives a key with values of its own.
    static const struct { uint32_t off; int byte; uint32_t alt; } fields[] = {
        {0x00, 0, 11}, {0x10, 0, 12}, {0x28, 1, 0}, {0x2C, 0, 13}, {0x30, 0, 14}, {0x34, 1, 0xFF},
        {0x38, 0, 15}, {0x4C, 0, 16}, {0x54, 0, 17}, {0x5C, 0, 0}, {0x71, 1, 0}};
    wr(LAYER0, 0x01010101u);
    auto set = [](uint32_t off, int byte, uint32_t v) { if (byte) vm_base[LAYER0 + off] = (uint8_t)v; else wr(LAYER0 + off, v); };
    auto get = [](uint32_t off, int byte) { return byte ? (uint32_t)vm_read8(LAYER0 + off) : rd(LAYER0 + off); };
    auto other_tail = [] { wr(TAIL, 0x00532D40u); };
    auto base_tail = [] { wr(TAIL, 0x00532D00u); };
    auto two_layers = [] { wr(R + 0x3B0, 2); wr(ARR + 4, LAYER0 + 0x100); };
    auto one_layer = [] { wr(R + 0x3B0, 1); };
    // Every variant goes into the maps first, so the map headers stay as they are while the keys change.
    for (const auto& fd : fields) {
        const uint32_t keep = get(fd.off, fd.byte);
        set(fd.off, fd.byte, fd.alt);
        put(R + 0x2D4, 0xD000u + fd.off); put(R + 0x2E4, 0xE000u + fd.off);
        set(fd.off, fd.byte, keep);
    }
    other_tail(); put(R + 0x2D4, 0xD100u); put(R + 0x2E4, 0xE100u); base_tail();
    two_layers(); put(R + 0x2D4, 0xD200u); put(R + 0x2E4, 0xE200u); one_layer();
    twice(0x5555, 0x6666, "the unchanged layer");
    for (const auto& fd : fields) {
        const uint32_t keep = get(fd.off, fd.byte);
        set(fd.off, fd.byte, fd.alt);
        char what[64];
        snprintf(what, sizeof what, "layer field +0x%02X in the key", fd.off);
        twice(0x5555, 0x6666, what);
        set(fd.off, fd.byte, keep);
    }
    other_tail();
    twice(0x5555, 0x6666, "the pointer at 0x82859C in the key");
    base_tail();
    two_layers();
    twice(0x5555, 0x6666, "the layer count in the key");
    one_layer();
    { bool ran; check(same(0x5555, 0x6666, &ran) && !ran, "the unchanged layer still hits"); }

    // KZ_NATIVE_VERIFY: a hit runs the lifted body as well and compares the pair.
    kz_native_verify = 1;
    { bool ran; same(0x5555, 0x6666, &ran); }
    check(g_checked == 1 && g_bad == 0, "KZ_NATIVE_VERIFY compares a hit with the lifted body");
    wr(LAYER0, 21);
    { bool ran; same(0x5555, 0x6666, &ran); }
    check(g_fallback == 1, "KZ_NATIVE_VERIFY counts a miss as a lifted call");
    {   // More layers than the key holds: the lifted body, counted as well.
        const uint32_t keep = rd(R + 0x3B0);
        wr(R + 0x3B0, KZ_DEFPROG_LAYERS + 1);
        bool ran;
        check(same(0x5555, 0x6666, &ran) && ran && g_fallback == 2, "KZ_NATIVE_VERIFY counts an uncached call");
        wr(R + 0x3B0, keep);
    }
    kz_native_verify = 0;

    printf(fails ? "%d FAILED\n" : "all passed\n", fails);
    return fails ? 1 : 0;
}

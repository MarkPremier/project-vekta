/*
 * The cache of the default program pair (native_ppu/defprog.cpp). Plain C so that a host test can build it
 * (tools/tests/test_defprog_cache.cpp).
 *
 * Rasterizer::FindDefaultPrograms, func_0005456C(this r3), runs from DrawIndexed (slot 35, 0x54FFC, its one caller,
 * at 0x553D4) when +0x3A4 or +0x3A8 is 0: the 2D draws (grain strips, blits, quads; RE note 36). It builds a key
 * string from the layer list at this+0x3B0 (func_0010C140), looks it up in two string maps, the vertex one at
 * +0x2D4 (func_003D28EC) and the fragment one at +0x2E4 (func_003D2798), and then:
 *   - vertex: when the index is in range and the entry's word 0 has bit 31 set, +0x3A4 = entry word 2;
 *   - fragment: the same with +0x3A8;
 *   - a miss keeps the previous value; then a 0 in +0x3A4 (+0x3A8) takes +0x2F4 (+0x2F8).
 * A map is { +0x0, entries +0x4, +0x8, mask +0xC }, 12-byte entries { hash | 0x80000000 when used, key String,
 * value }; a lookup index of -1 becomes mask + 1, which is out of range. Building the key string is most of the
 * function's time (0.050 of 0.054 ms per frame, RE note 36).
 *
 * The cache keeps, per key, the raw result of the two lookups (found or not, the entry's value) and applies the
 * guest's rule above on every call, so a found entry whose value is 0 still takes the fallback from the current
 * +0x2F4/+0x2F8. The key is every guest word the key string is made of, read the way func_0010C140 reads them
 * (from its disassembly, the lifted body: Ghidra's text loses some): the layer count at list+0, and for each layer
 * (list+8 points to the layer pointers) the words at +0x00, +0x10, +0x2C, +0x30, +0x38, +0x4C, +0x54 and +0x5C and
 * the bytes at +0x28, +0x34 and +0x71; plus the pointer at 0x82859C (the string appended last) and the rasterizer
 * itself. Equal words give an equal string; unequal words may give an equal one, which only costs a miss.
 * ASSUMPTION: the strings those pointers and the rodata ones (0x532CF0, 0x539D30..0x539D48) point to never change.
 *
 * A hit also needs the two map headers (+0x2D4..+0x2F3) and, for each lookup that found an index in range, that
 * entry's three words to be what they were when the entry was stored. An insert changes the header's count or moves
 * entries (the maps are open-addressed); a value changed in place changes the entry. Either makes the next call a
 * miss, which runs the lifted body again. ASSUMPTION: a remove followed by an insert of the cached key that leaves
 * the header and the old slot's words as they were does not happen (the maps are filled when programs are created).
 *
 * The includer defines KZ_DEFPROG_R32(ea) and KZ_DEFPROG_R8(ea), big-endian guest reads.
 */
#ifndef KZ_DEFPROG_CACHE_H
#define KZ_DEFPROG_CACHE_H
#include <stdint.h>
#include <string.h>

#define KZ_DEFPROG_LAYERS 16                              /* more layers than this: the lifted body, uncached */
#define KZ_DEFPROG_KEY_MAX (3 + 11 * KZ_DEFPROG_LAYERS)
#define KZ_DEFPROG_SLOTS 256                              /* shortcut: direct-mapped, a collision is a miss; 2-way if the miss count says so */

typedef struct {
    uint32_t nkey;                     /* 0: empty */
    uint32_t key[KZ_DEFPROG_KEY_MAX];
    uint32_t head[8];                  /* the two map headers, +0x2D4..+0x2F3 */
    uint32_t idx[2];                   /* the lookups' indices after the -1 rule */
    uint8_t in_range[2];
    uint32_t ent[2][3];                /* the entries at those indices, when in range */
} kz_defprog_entry;

typedef struct { kz_defprog_entry slot[KZ_DEFPROG_SLOTS]; } kz_defprog_cache;

/* The key words of rasterizer `rast` (see above); the count, or -1 when the layer count is out of what fits. */
static inline int kz_defprog_key(uint32_t rast, uint32_t tail_ptr_ea, uint32_t* key)
{
    static const uint8_t words[8] = {0x00, 0x10, 0x2C, 0x30, 0x38, 0x4C, 0x54, 0x5C};
    static const uint8_t bytes[3] = {0x28, 0x34, 0x71};
    const uint32_t list = rast + 0x3B0u;
    const int32_t count = (int32_t)KZ_DEFPROG_R32(list);
    if (count < 0 || count > KZ_DEFPROG_LAYERS) return -1;
    int n = 0;
    key[n++] = rast;
    key[n++] = KZ_DEFPROG_R32(tail_ptr_ea);
    key[n++] = (uint32_t)count;
    const uint32_t arr = KZ_DEFPROG_R32(list + 8u);
    for (int32_t i = 0; i < count; i++) {
        const uint32_t layer = KZ_DEFPROG_R32(arr + 4u * (uint32_t)i);
        for (int k = 0; k < 8; k++) key[n++] = KZ_DEFPROG_R32(layer + words[k]);
        for (int k = 0; k < 3; k++) key[n++] = KZ_DEFPROG_R8(layer + bytes[k]);
    }
    return n;
}

static inline uint32_t kz_defprog_hash(const uint32_t* key, int n)
{
    uint32_t h = 2166136261u;
    for (int i = 0; i < n; i++) h = (h ^ key[i]) * 16777619u;
    return h ^ (h >> 16);
}

/* Reads the map headers and the entries at the lookups' indices into e (key fields untouched). */
static inline void kz_defprog_snap(uint32_t rast, const uint32_t raw_idx[2], kz_defprog_entry* e)
{
    for (int k = 0; k < 8; k++) e->head[k] = KZ_DEFPROG_R32(rast + 0x2D4u + 4u * (uint32_t)k);
    for (int m = 0; m < 2; m++) {
        const uint32_t arr = e->head[4 * m + 1], mask = e->head[4 * m + 3];
        int32_t i = (int32_t)raw_idx[m];
        if (i == -1) i = (int32_t)(mask + 1u);
        e->idx[m] = (uint32_t)i;
        e->in_range[m] = i >= 0 && i <= (int32_t)mask;
        for (int w = 0; w < 3; w++)
            e->ent[m][w] = e->in_range[m] ? KZ_DEFPROG_R32(arr + (uint32_t)i * 0xCu + 4u * (uint32_t)w) : 0;
    }
}

/* The entry for this key whose maps still read as they did, or NULL. */
static inline const kz_defprog_entry* kz_defprog_find(const kz_defprog_cache* c, const uint32_t* key, int n)
{
    const kz_defprog_entry* e = &c->slot[kz_defprog_hash(key, n) % KZ_DEFPROG_SLOTS];
    if (e->nkey != (uint32_t)n || memcmp(e->key, key, (size_t)n * 4u)) return 0;
    const uint32_t rast = key[0];
    for (int k = 0; k < 8; k++)
        if (KZ_DEFPROG_R32(rast + 0x2D4u + 4u * (uint32_t)k) != e->head[k]) return 0;
    for (int m = 0; m < 2; m++) {
        if (!e->in_range[m]) continue;
        const uint32_t ea = e->head[4 * m + 1] + e->idx[m] * 0xCu;
        for (int w = 0; w < 3; w++)
            if (KZ_DEFPROG_R32(ea + 4u * (uint32_t)w) != e->ent[m][w]) return 0;
    }
    return e;
}

/* Stores the result of a lifted call: the key and the lookups' raw indices (as func_003D28EC/func_003D2798 returned). */
static inline void kz_defprog_store(kz_defprog_cache* c, const uint32_t* key, int n, const uint32_t raw_idx[2])
{
    kz_defprog_entry* e = &c->slot[kz_defprog_hash(key, n) % KZ_DEFPROG_SLOTS];
    e->nkey = (uint32_t)n;
    memcpy(e->key, key, (size_t)n * 4u);
    kz_defprog_snap(key[0], raw_idx, e);
}

/* func_0005456C's rule after the lookups: *vp, *fp are +0x3A4, +0x3A8 before the call and after it on return. */
static inline void kz_defprog_apply(const kz_defprog_entry* e, uint32_t* vp, uint32_t* fp, uint32_t fallback_v, uint32_t fallback_f)
{
    if (e->in_range[0] && (e->ent[0][0] & 0x80000000u)) *vp = e->ent[0][2];
    if (e->in_range[1] && (e->ent[1][0] & 0x80000000u)) *fp = e->ent[1][2];
    if (*vp == 0) *vp = fallback_v;
    if (*fp == 0) *fp = fallback_f;
}
#endif

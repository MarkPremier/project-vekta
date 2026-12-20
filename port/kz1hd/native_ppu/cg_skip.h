/*
 * Repeated Cg uniform sets (native_ppu/cg_skip.cpp). Plain C so that a host test can build it
 * (tools/tests/test_cg_skip.cpp).
 *
 * The engine's uniform senders (Rasterizer::SendVertexUniforms 0x59278, SendVertexUniformsAll 0x584B0,
 * SendFragmentUniforms 0x5A578) call cgGLSetParameter4f 0x36678C, 3f 0x366898, 2f 0x366998, 1f 0x366A8C and
 * cgGLSetMatrixParameter 0x366B74 before every draw without comparing; about 83 % of the calls repeat the value the
 * parameter already holds (2026-12-17, Level 1 route; work/re-kb notes 15, 36, 39 and 69 for the addresses below).
 *
 * An entry splits the handle (low 22 bits: index into the parameter table *(ctx+0x177C), ctx = *0x13216C0; bits
 * 22..31: an array element), checks it like cgCheckHandle 0x3719B4, and calls the parameter record's own setter
 * through a function descriptor: record +4 for the vector entries, +0xC (row-major) for the matrix entry. The
 * vector entries pass a 16-byte buffer: 4f {x, y, z, w}, 3f {x, y, z, z}, 2f {x, y, y, y}, 1f {x, x, x, x}
 * (singles, from the lifted bodies); the matrix entry passes its pointer r4. The setter, chosen by the parameter's
 * type when the program was set up (tables 0x5C1188 and 0x5C1208), copies the first n words. Only these setters
 * are handled; every other one (arrays, shared parameters, other matrix shapes) runs the lifted entry:
 *   - plain vertex setters 0x3260A4, 0x3260C8, 0x3260F4, 0x326128 (n = 1..4) and the 4x4 row-major matrix setter
 *     0x326B20 (n = 16): copy n words into the slot *(rec+0x10), which is the parameter's place in the program's
 *     prepared constant block, and OR 8 into the dirty word ctx+0x1750; the next draw's validation block for bit 8
 *     copies the whole block into the command buffer. Done natively here, which is exactly the setter.
 *   - plain fragment setters 0x333118, 0x344764, 0x332E04, 0x344160 (n = 1..4): copy n words into the shadow
 *     *(rec+0x10), then write an inline image of the shadow into every place the constant sits in the program's
 *     microcode in video memory (2 command words, then 12 or 14 per place). A call is skipped when its n words
 *     equal the shadow and the parameter is primed (below): the microcode then already holds those words.
 *
 * Why a skipped fragment set leaves no stale constant (work/re-kb, verified readings): the microcode of a Cg
 * fragment program enters video memory once, when the program is set up (cgProgram_InitFromBinary 0x342660 through
 * 0x31E284, after psgl_FragmentProgramApplyDefaults 0x327C74 wrote each default into the host copy and the shadow
 * alike); nothing uploads it again (the other uploader 0x32A61C serves the fixed-function programs); the PSGL heap
 * may move the block (psgl_HeapCompact 0x31032C), but with RSX copies of its contents, and every set asks for the
 * block's current offset (0x30E20C); the bound program's microcode is used in place (the bit-0x40 block emits its
 * offset); the only other writer of microcode is the shared-constant block (bit 0x100, 0x351928), and the game has
 * no shared parameters. So after a set has run, the places hold the shadow's words until the next set. Primed: a
 * set of this record has run through these entries since the last program set-up or release (0x342660, 0x34249C),
 * which covers a parameter without a default, whose shadow starts at 0 while the microcode holds what the compiler
 * put there. Accepted difference: a 3-float constant's w and a 1-float one's y are written from whatever the
 * command buffer held (RE note 69, finding 6), so a skipped set keeps the previous such word instead of a new one;
 * ASSUMPTION: the shaders never read those words.
 *
 * The includer defines KZ_CG_R32(ea) (a big-endian guest read) and includes edition.h (KZ_GA).
 */
#ifndef KZ_CG_SKIP_H
#define KZ_CG_SKIP_H
#include <stdint.h>
#include <string.h>

#define KZ_CG_CTX_EA 0x013216C0u   /* PSGL's context word (the Cg entries' TOC slot 0x5E6D98, the setters' 0x5E6974) */
#define KZ_CG_CB_EA 0x01321700u    /* the command-buffer header: +0x18 end, +0x1C cursor (TOC slot 0x5E6964) */

enum { KZ_CG_OTHER = 0, KZ_CG_VERTEX = 1, KZ_CG_FRAGMENT = 2 };
typedef struct { int kind, n; } kz_cg_setter;

/* What the setter whose code starts at `code` does (see above). */
static inline kz_cg_setter kz_cg_classify(uint32_t code)
{
    kz_cg_setter s = {KZ_CG_OTHER, 0};
    const uint32_t vtx[4] = {KZ_GA(0x003260A4u), KZ_GA(0x003260C8u), KZ_GA(0x003260F4u), KZ_GA(0x00326128u)};
    const uint32_t frag[4] = {KZ_GA(0x00333118u), KZ_GA(0x00344764u), KZ_GA(0x00332E04u), KZ_GA(0x00344160u)};
    for (int i = 0; i < 4; i++) {
        if (code == vtx[i]) { s.kind = KZ_CG_VERTEX; s.n = i + 1; }
        if (code == frag[i]) { s.kind = KZ_CG_FRAGMENT; s.n = i + 1; }
    }
    if (code == KZ_GA(0x00326B20u)) { s.kind = KZ_CG_VERTEX; s.n = 16; }
    return s;
}

/* The record of handle h as the entries find it, or 0 where they would report an error or call nothing. */
static inline uint32_t kz_cg_record(uint32_t ctxw, uint32_t h)
{
    const uint32_t base = KZ_CG_R32(ctxw + 0x177Cu), count = KZ_CG_R32(ctxw + 0x177Cu + 8u), i = h & 0x3FFFFFu;
    if (i == 0 || i - 1u >= count) return 0;
    const uint32_t rec = KZ_CG_R32(base + (i - 1u) * 4u);
    if (rec == 0 || (rec >= base && rec < base + count * 4u)) return 0;
    return rec;
}

/* The 16-byte buffer a vector entry builds from its nf float arguments (single words). */
static inline void kz_cg_vector_buffer(int nf, const uint32_t f[4], uint32_t buf[4])
{
    for (int i = 0; i < 4; i++) buf[i] = f[i < nf ? i : nf - 1];
}

/* Whether the n words at guest address ea equal v. */
static inline int kz_cg_equal(uint32_t ea, const uint32_t* v, int n)
{
    for (int i = 0; i < n; i++)
        if (KZ_CG_R32(ea + 4u * (uint32_t)i) != v[i]) return 0;
    return 1;
}

/* Primed records, by handle index: the record and the program generation of its last set that ran. */
typedef struct { uint32_t rec, gen; } kz_cg_prime;

/* The command words a fragment setter wrote between cur0 and cur1: for each place, the RSX offset of the constant
 * (the 0x30C offset plus 4 x the 0x304 point) and its value words, through fn(arg, offset, words, count). Returns
 * the number of places, or -1 when the words are not the setter's sequence (the buffer wrapped or was flushed). */
typedef void (*kz_cg_place_fn)(void* arg, uint32_t offset, const uint32_t* words, int count);
static inline int kz_cg_parse(uint32_t cur0, uint32_t cur1, kz_cg_place_fn fn, void* arg)
{
    if (cur1 < cur0 || ((cur1 - cur0) & 3u)) return -1;
    uint32_t p = cur0, off = 0, pt = 0;
    int places = 0, have_off = 0, have_pt = 0;
    while (p < cur1) {
        const uint32_t w = KZ_CG_R32(p);
        if (w == 0x00046188u) {                        /* destination DMA, 0xFEED0000 */
            if (KZ_CG_R32(p + 4u) != 0xFEED0000u) return -1;
            p += 8u;
        } else if (w == 0x0004630Cu) {                 /* surface offset */
            off = KZ_CG_R32(p + 4u); have_off = 1; p += 8u;
        } else if (w == 0x00086300u) {                 /* format and pitch */
            p += 12u;
        } else if (w == 0x000CA304u) {                 /* point, size out, size in */
            pt = KZ_CG_R32(p + 4u); have_pt = 1; p += 16u;
        } else if (w == 0x0010A400u || w == 0x0008A400u) {   /* the image: 4 or 2 words */
            const int k = (int)((w >> 18) & 0x7FFu);
            uint32_t v[4];
            if (!have_off || !have_pt || p + 4u + 4u * (uint32_t)k > cur1) return -1;
            for (int i = 0; i < k; i++) v[i] = KZ_CG_R32(p + 4u + 4u * (uint32_t)i);
            fn(arg, off + (pt & 0xFu) * 4u, v, k);
            places++; have_off = have_pt = 0;
            p += 4u + 4u * (uint32_t)k;
        } else {
            return -1;
        }
    }
    return p == cur1 ? places : -1;
}
#endif

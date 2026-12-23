/*
 * ENHANCEMENT: changes to a few numbers inside a piece of the player's own game files, for PS2 Style. The piece is
 * known by its SHA-256 and only the named fields are written, so nothing of the game is in here.
 *
 * An RSX vertex program instruction is four big-endian words. The fields used here:
 *   word 0, bit 21       take the absolute value of source 0
 *   word 1, bits 22-26   the vector operation: 2 is MUL, 4 is MAD
 *   word 1, bits 12-20   the number of the constant
 *   word 1, bits 0-7     the high 8 bits of source 0
 *   word 2, bits 23-31   the low 9 bits of source 0
 *   word 2, bits 6-22    source 1
 * A source has 17 bits: the kind of register in bits 0-1 (3 is the constant that word 1 names), a temporary register's
 * number in bits 2-7, and from bit 8 up, two bits each, the components that go to w, z, y and x (0 is x, 1 is y).
 */
#ifndef KZ_FLASH_FIELDS_H
#define KZ_FLASH_FIELDS_H
#include "eboot_check.h"   /* kz_sha256 */
#include "flash_archive.h"

struct FlashField { int word, bit, bits; uint32_t value; };

/* `piece` with these fields changed. It must be the one with this SHA-256. */
static inline FlashBytes flash_with_fields(FlashBytes piece, const char* sha256, const std::vector<FlashField>& fields)
{
    char hex[65];
    kz_sha256 s;
    kz_sha256_init(&s);
    kz_sha256_update(&s, piece.data(), piece.size());
    kz_sha256_hex(&s, hex);
    flash_require(!strcmp(hex, sha256), "unexpected content");
    for (const FlashField& f : fields) {
        const uint32_t mask = (uint32_t)(((uint64_t)1 << f.bits) - 1) << f.bit;
        uint8_t* p = &piece.at(4 * (size_t)f.word + 3) - 3;
        flash_put(p, ((uint32_t)flash_be(p, 4) & ~mask) | (f.value << f.bit & mask), 4);
    }
    return piece;
}

/* The HD shaders' constant c is (0.5, 1): c.yyyy, as a source. */
enum { FLASH_MUL = 2, FLASH_C_YYYY = 3 | 1 << 8 | 1 << 10 | 1 << 12 | 1 << 14 };

/* MAD o1.x, r1.x, c.x, c.x -> MUL o1.x, |r1.x|, c.y: the strength of a panel from how squarely it faces the camera */
static inline FlashBytes flash_facing_ps2(const FlashBytes& instruction)
{
    return flash_with_fields(instruction, "51a3c29884aad888d60978d5327d965a82326ffb36ade5bc22dc8770de6983e3",
                             { { 0, 21, 1, 1 }, { 1, 22, 5, FLASH_MUL }, { 2, 6, 17, FLASH_C_YYYY } });
}

/* MUL r1.xyz, r1.x, r2 -> MUL r1.xyz, c.y, r2: the normal keeps the length it is stored with */
static inline FlashBytes flash_normal_as_is(const FlashBytes& instruction)
{
    return flash_with_fields(instruction, "c6c6c917ad705bf3f1c7852d306895d2bee971ca572e9cf18ed35175d04068f7",
                             { { 1, 12, 9, 466 }, { 1, 0, 8, FLASH_C_YYYY >> 9 }, { 2, 23, 9, FLASH_C_YYYY & 511 } });   /* c is constant 466 */
}
#endif

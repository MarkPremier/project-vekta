/* PS2 Style reflections: the shine of metal, plastic and glass, on weapons, people, vehicles and levels.
 *
 * Both of the game's reflections are pictures, looked up by where a surface faces. The HD game's vertex programs get
 * both wrong. This changes the programs as the game uploads and uses them (ps3recomp patch 2123), so it can be switched
 * while the game runs.
 *
 * STQ_REFLECTION: the mirrored view direction. HD works it out with MUL r3.xyz, r1.w, -r3: a view direction from the
 * surface to the camera. What follows needs it from the camera to the surface, as in the PS2 game, so in HD the picture
 * is upside down and left is right. kz_shine_upload takes the minus away. The instruction is named by the SHA-256 of
 * its first three words, not written out: it is the game's.
 *
 * STQ_ENVY: the normal N as the camera sees it. In the PS2 game u is 0.5 + 0.5 * N.right and v is 0.5 - 0.5 * N.up. HD
 * programs have u = v = 1 instead, so a surface has one colour of the picture and nothing moves. kz_shine_draw puts the
 * PS2's steps in front of the program and has its MOV take their result.
 */
#ifndef KZ_SHINE_H
#define KZ_SHINE_H
#include <cstdint>
#include <cstring>
#include "eboot_check.h"   /* kz_sha256 */

#ifndef KZ_SHINE_SHA256   /* a test has its own */
#define KZ_SHINE_SHA256 "e74eb08c23e0f16b2318803b8cdf4deafa3434313f73f54ad2ac8d579837b0d0"
#endif

/* Third word of an instruction to use for the title's word2. */
static inline uint32_t kz_shine_ps2(uint32_t word0, uint32_t word1, uint32_t word2)
{
    enum : uint32_t { TEMP = 3, MUL = 2, MINUS = 1u << 22 };   /* writes r3, a MUL alone, with a minus on source 1 */
    if (((word0 >> 15) & 63) != TEMP || (word1 >> 22) != MUL || !(word2 & MINUS)) return word2;
    static uint32_t seen[2][3];   /* the last instruction with another hash, and the last with that one */
    const uint32_t w[3] = { word0, word1, word2 };
    if (!memcmp(seen[1], w, sizeof w)) return word2 & ~MINUS;
    if (!memcmp(seen[0], w, sizeof w)) return word2;
    uint8_t bytes[12];
    for (int i = 0; i < 12; i++) bytes[i] = (uint8_t)(w[i / 4] >> (24 - 8 * (i % 4)));
    char hex[65];
    kz_sha256 s;
    kz_sha256_init(&s);
    kz_sha256_update(&s, bytes, sizeof bytes);
    kz_sha256_hex(&s, hex);
    const bool is = !strcmp(hex, KZ_SHINE_SHA256);
    memcpy(seen[is], w, sizeof w);
    return is ? word2 & ~MINUS : word2;
}

/* A source of a vertex program instruction, 17 bits: the kind of register, a temporary register's number, two bits for
 * the component each of w, z, y and x takes, and the sign. */
enum : uint32_t { KZ_VP_TEMP = 1, KZ_VP_INPUT = 2, KZ_VP_CONST = 3, KZ_VP_XYZW = 0x1B00, KZ_VP_XXXX = 0, KZ_VP_YYYY = 0x5500,
                  KZ_VP_ZZZZ = 0xAA00, KZ_VP_WWWW = 0xFF00, KZ_VP_MINUS = 1u << 16 };
static constexpr uint32_t kz_vp_r(uint32_t n, uint32_t swizzle = KZ_VP_XYZW) { return KZ_VP_TEMP | n << 2 | swizzle; }

/* MOV out.xy, constant.xxxx: of the game's 3310 vertex programs only the 17 with this reflection have it. */
static inline bool kz_shine_one_spot(const uint32_t w[4])
{
    enum : uint32_t { MOV = 1, OUTPUT = 1u << 30, XY = 12 };
    const uint32_t from = (w[1] & 255) << 9 | w[2] >> 23;
    return ((w[1] >> 22) & 31) == MOV && (w[0] & OUTPUT) && ((w[3] >> 13) & 15) == XY && (from & ~(63u << 2)) == (KZ_VP_CONST | KZ_VP_XXXX);
}

/* rsx_dsp_vp_hooks.upload */
static inline int kz_shine_upload(uint32_t w[4])
{
    w[2] = kz_shine_ps2(w[0], w[1], w[2]);
    return kz_shine_one_spot(w);
}

/* rsx_dsp_vp_hooks.draw. The camera's axes are not in these programs' constants. But x and y of c256 to c258, the
 * matrix from the object to the screen, are the camera's right and up as the object sees them, each times a scale; so
 * they are divided by their length, as the normal is. The normal is input 2, and the MOV's constant is 1. */
enum { KZ_SHINE_STEPS = 16 };
static inline uint32_t kz_shine_draw(const uint32_t* program, uint32_t instrs, uint32_t* out, uint32_t cap)
{
    enum : uint32_t { MUL = 2, ADD = 3, MAD = 4, DP3 = 5, RCP = 2, RSQ = 4, NONE = 63, X = 8, Y = 4, Z = 2, W = 1, XY = 12 };
    const uint32_t N = KZ_VP_INPUT, C = KZ_VP_CONST | KZ_VP_XYZW, UNUSED = KZ_VP_INPUT | KZ_VP_XYZW, M = 256, UV = 29, LEN = 30, INV = 31;
    if (instrs + KZ_SHINE_STEPS > cap) return 0;
    uint32_t mov = 0;
    while (mov < instrs && !kz_shine_one_spot(program + 4 * mov)) mov++;
    if (mov == instrs) return 0;
    const uint32_t one = (program[4 * mov + 1] >> 12) & 511;
    uint32_t* o = out;
    auto put = [&](uint32_t vec, uint32_t to, uint32_t mask, uint32_t constant, uint32_t a, uint32_t b, uint32_t c, uint32_t scalar) {
        const uint32_t t = scalar ? NONE : to;
        *o++ = 0x1C6C | t << 15;   /* no condition */
        *o++ = scalar << 27 | vec << 22 | constant << 12 | 2 << 8 | a >> 9;
        *o++ = (a & 511) << 23 | b << 6 | c >> 11;
        *o++ = (c & 2047) << 21 | (scalar ? mask << 17 | to << 7 : mask << 13 | NONE << 7) | 31 << 2;
    };
    auto vec = [&](uint32_t op, uint32_t to, uint32_t mask, uint32_t constant, uint32_t a, uint32_t b, uint32_t c) { put(op, to, mask, constant, a, b, c, 0); };
    auto scalar = [&](uint32_t op, uint32_t to, uint32_t mask, uint32_t from) { put(0, to, mask, 0, UNUSED, UNUSED, from, op); };
    vec(MUL, UV, XY, M + 1, N | KZ_VP_YYYY, C, UNUSED);                                      /* N.right and N.up, times the scales */
    vec(MAD, UV, XY, M + 0, N | KZ_VP_XXXX, C, kz_vp_r(UV));
    vec(MAD, UV, XY, M + 2, N | KZ_VP_ZZZZ, C, kz_vp_r(UV));
    vec(MUL, LEN, XY, M + 0, C, C, UNUSED);
    vec(MAD, LEN, XY, M + 1, C, C, kz_vp_r(LEN));
    vec(MAD, LEN, XY, M + 2, C, C, kz_vp_r(LEN));
    vec(DP3, LEN, Z, 0, N | KZ_VP_XYZW, N | KZ_VP_XYZW, UNUSED);
    scalar(RSQ, INV, X, kz_vp_r(LEN, KZ_VP_XXXX));
    scalar(RSQ, INV, Y, kz_vp_r(LEN, KZ_VP_YYYY));
    scalar(RSQ, INV, Z, kz_vp_r(LEN, KZ_VP_ZZZZ));
    vec(MUL, UV, XY, 0, kz_vp_r(UV), kz_vp_r(INV), UNUSED);
    vec(MUL, UV, XY, 0, kz_vp_r(UV), kz_vp_r(INV, KZ_VP_ZZZZ), UNUSED);
    vec(ADD, LEN, W, one, KZ_VP_CONST | KZ_VP_XXXX, UNUSED, KZ_VP_CONST | KZ_VP_XXXX);        /* 2, and from it 0.5 */
    scalar(RCP, INV, W, kz_vp_r(LEN, KZ_VP_WWWW));
    vec(MAD, UV, X, 0, kz_vp_r(UV), kz_vp_r(INV, KZ_VP_WWWW), kz_vp_r(INV, KZ_VP_WWWW));
    vec(MAD, UV, Y, 0, kz_vp_r(UV) | KZ_VP_MINUS, kz_vp_r(INV, KZ_VP_WWWW), kz_vp_r(INV, KZ_VP_WWWW));
    memcpy(o, program, instrs * 16);
    o += 4 * mov;
    const uint32_t from = kz_vp_r(UV);
    o[1] = (o[1] & ~255u) | from >> 9;
    o[2] = (o[2] & 0x7FFFFFu) | (from & 511) << 23;
    return instrs + KZ_SHINE_STEPS;
}
#endif

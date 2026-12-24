/* PS2 Style reflections: port/kz1hd/shine.h, and the hooks of ps3recomp patch 2123 it uses (rsx_dispatch.c). The game's
 * programs are not in this file: the mirrored view direction is checked with a hash of the test's own, and the normal's
 * reflection with a small program of its own, run by the interpreter below before and after. */
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <memory>
#include "rsx_dispatch.h"
#include "eboot_check.h"
#define KZ_SHINE_SHA256 "09a9ea8f841e1c28ccd8e412b4ad3b2dd8c56c684d62f1b7fb4b8751d97bd443"   /* of the three words in `mine` */
#include "shine.h"

#define EXPECT(c, what) do { if (!(c)) { printf("FAIL: %s\n", what); return 1; } } while (0)

struct V { float f[4]; };
struct Vp { V in[16], constant[512], temp[64], out[32]; };

/* The operations the programs here use; stops at the end bit. Returns the instructions run, 0 for one it does not know. */
static u32 run(Vp& m, const u32* w, u32 max)
{
    for (u32 n = 1; n <= max; n++, w += 4) {
        const u32 raw[3] = { (w[1] & 255) << 9 | w[2] >> 23, (w[2] >> 6) & 0x1FFFF, (w[2] & 63) << 11 | w[3] >> 21 };
        V s[3], r = {};
        for (int k = 0; k < 3; k++) {
            const u32 kind = raw[k] & 3, reg = (raw[k] >> 2) & 63;
            const V& v = kind == 1 ? m.temp[reg] : kind == 2 ? m.in[(w[1] >> 8) & 15] : m.constant[(w[1] >> 12) & 511];
            for (int i = 0; i < 4; i++) s[k].f[i] = v.f[(raw[k] >> (14 - 2 * i)) & 3] * (raw[k] >> 16 ? -1.0f : 1.0f);
        }
        const u32 vec = (w[1] >> 22) & 31, sca = w[1] >> 27, to = (w[0] >> 15) & 63, sto = (w[3] >> 7) & 63, o = (w[3] >> 2) & 31;
        const float x = s[2].f[0], one = sca == 2 ? 1 / x : sca == 4 ? 1 / std::sqrt(std::fabs(x)) : 0;
        if (vec > 5 || (sca != 0 && sca != 2 && sca != 4)) return 0;
        for (int i = 0; i < 4; i++) {
            const float a = s[0].f[i], b = s[1].f[i], c = s[2].f[i];
            r.f[i] = vec == 1 ? a : vec == 2 ? a * b : vec == 3 ? a + c : vec == 4 ? a * b + c
                   : s[0].f[0] * s[1].f[0] + s[0].f[1] * s[1].f[1] + s[0].f[2] * s[1].f[2];
        }
        for (int i = 0; i < 4; i++) {
            if (vec && (w[3] >> (16 - i) & 1)) {
                if (to != 63) m.temp[to].f[i] = r.f[i];
                if ((w[0] >> 30 & 1) && o != 31) m.out[o].f[i] = r.f[i];
            }
            if (sca && (w[3] >> (20 - i) & 1) && sto != 63) m.temp[sto].f[i] = one;
        }
        if (w[3] & 1) return n;
    }
    return 0;
}

static void op(u32* w, u32 vec, u32 sca, int out, u32 to, u32 mask, u32 input, u32 constant, u32 a, u32 b, u32 c, u32 sto, u32 smask)
{
    w[0] = 0x1C6C | to << 15 | (out >= 0 ? 1u << 30 : 0);
    w[1] = sca << 27 | vec << 22 | constant << 12 | input << 8 | a >> 9;
    w[2] = (a & 511) << 23 | b << 6 | c >> 11;
    w[3] = (c & 2047) << 21 | smask << 17 | mask << 13 | sto << 7 | (out >= 0 ? (u32)out : 31u) << 2;
}

static int upload_nothing(u32*) { return 0; }
static u32 s_draws;
static u32 count_draw(const u32* p, u32 n, u32* out, u32 cap) { s_draws++; return kz_shine_draw(p, n, out, cap); }

int main()
{
    const u32 mine[3] = { 3u << 15 | 0x11, 2u << 22 | 0x2233, 1u << 22 | 0x445566u % (1u << 22) };
    for (int again = 0; again < 2; again++) {   /* the second time from what it has seen */
        EXPECT(kz_shine_ps2(mine[0], mine[1], mine[2]) == (mine[2] & ~(1u << 22)), "the named instruction loses its minus");
        EXPECT(kz_shine_ps2(mine[0] | 0x100, mine[1], mine[2]) == mine[2], "one like it with another hash stays");
    }
    EXPECT(kz_shine_ps2(mine[0], mine[1], mine[2] & ~(1u << 22)) == (mine[2] & ~(1u << 22)), "without the minus: stays");
    EXPECT(kz_shine_ps2(4u << 15, mine[1], mine[2]) == mine[2], "to another register: stays");
    EXPECT(kz_shine_ps2(mine[0], 3u << 22, mine[2]) == mine[2], "another operation: stays");
    EXPECT(kz_shine_ps2(0, 0, 0) == 0, "zeros stay");

    /* o3 = N * c260; o10.xy = c460.x with r1.x = 1 / N.w beside it; o5 = r1.x */
    u32 p[12];
    const u32 N = KZ_VP_INPUT | KZ_VP_XYZW, C = KZ_VP_CONST | KZ_VP_XYZW, CX = KZ_VP_CONST | KZ_VP_XXXX;
    op(p, 2, 0, 3, 63, 15, 2, 260, N, C, N, 63, 0);
    op(p + 4, 1, 2, 10, 63, 12, 2, 460, CX, N, KZ_VP_INPUT | KZ_VP_WWWW, 1, 8);
    op(p + 8, 1, 0, 5, 63, 15, 2, 0, kz_vp_r(1, KZ_VP_XXXX), N, N, 63, 0);
    p[11] |= 1;
    u32 up[12];
    memcpy(up, p, sizeof p);
    EXPECT(!kz_shine_upload(up) && kz_shine_upload(up + 4) && !kz_shine_upload(up + 8), "only the MOV is marked");
    EXPECT(!memcmp(up, p, sizeof p), "and nothing is changed at the upload");
    u32 other[4];
    op(other, 1, 0, 10, 63, 14, 2, 460, CX, N, N, 63, 0);
    EXPECT(!kz_shine_upload(other), "xyz: not it");
    op(other, 1, 0, 10, 63, 12, 2, 460, KZ_VP_CONST | KZ_VP_YYYY, N, N, 63, 0);
    EXPECT(!kz_shine_upload(other), "the constant's y: not it");
    op(other, 1, 0, 10, 63, 12, 8, 460, N, N, N, 63, 0);
    EXPECT(!kz_shine_upload(other), "an input: not it");
    op(other, 1, 0, -1, 4, 12, 2, 460, CX, N, N, 63, 0);
    EXPECT(!kz_shine_upload(other), "to a temporary register: not it");

    u32 q[12 + 4 * KZ_SHINE_STEPS];
    EXPECT(kz_shine_draw(p, 3, q, 3 + KZ_SHINE_STEPS - 1) == 0, "no room: the program stays");
    EXPECT(kz_shine_draw(p + 8, 1, q, 99) == 0, "no such MOV: the program stays");
    EXPECT(kz_shine_draw(p, 3, q, 3 + KZ_SHINE_STEPS) == 3 + KZ_SHINE_STEPS, "the PS2's steps come first");
    srand(1);
    auto rnd = [] { return rand() / (float)RAND_MAX * 2 - 1; };
    auto unit = [](float* v) { const float l = std::sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); for (int i = 0; i < 3; i++) v[i] /= l; };
    for (int t = 0; t < 200; t++) {
        auto a = std::make_unique<Vp>(), b = std::make_unique<Vp>();
        for (auto& v : a->in) for (float& f : v.f) f = rnd();
        for (auto& v : a->constant) for (float& f : v.f) f = rnd();
        a->constant[460] = { { 1, 0, 0, 0 } };
        /* the camera's right and up as the object sees them; the matrix has them times the projection and the object's size */
        float right[3] = { rnd(), rnd(), rnd() }, up3[3] = { rnd(), rnd(), rnd() }, n[3];
        unit(right);
        const float d = right[0] * up3[0] + right[1] * up3[1] + right[2] * up3[2];
        for (int i = 0; i < 3; i++) up3[i] -= d * right[i];
        unit(up3);
        const float size = 0.01f + 3 * std::fabs(rnd()), px = 0.5f + std::fabs(rnd()), py = 1 + std::fabs(rnd());
        for (int i = 0; i < 3; i++) { a->constant[256 + i].f[0] = right[i] * px * size; a->constant[256 + i].f[1] = up3[i] * py * size; }
        memcpy(n, a->in[2].f, sizeof n);
        unit(n);
        *b = *a;
        EXPECT(run(*a, p, 3) == 3 && run(*b, q, 3 + KZ_SHINE_STEPS) == 3 + KZ_SHINE_STEPS, "both programs run to their end");
        EXPECT(a->out[10].f[0] == 1 && a->out[10].f[1] == 1, "the title's program looks at one spot");
        const float u = 0.5f + 0.5f * (n[0] * right[0] + n[1] * right[1] + n[2] * right[2]);
        const float v = 0.5f - 0.5f * (n[0] * up3[0] + n[1] * up3[1] + n[2] * up3[2]);
        EXPECT(std::fabs(b->out[10].f[0] - u) < 1e-4f && std::fabs(b->out[10].f[1] - v) < 1e-4f, "the PS2's place in the picture");
        EXPECT(!memcmp(&a->out[3], &b->out[3], sizeof(V)) && !memcmp(&a->out[5], &b->out[5], sizeof(V)), "every other output stays, the MOV's RCP too");
    }

    auto rsx = std::make_unique<rsx_dispatch>();
    auto upload = [&] {
        rsx_dispatch_method(rsx.get(), 0x1E9C, 5);   /* from instruction 5 */
        for (u32 i = 0; i < 12; i++) rsx_dispatch_method(rsx.get(), 0x0B80 + 4 * i, p[i]);
    };
    auto length = [&](u32 start, u32 k) { return rsx_dsp_vp_hooked(rsx.get(), start, &k) == rsx->vp + 4 * start ? 0 : k; };
    static const rsx_dsp_vp_hooks on = { kz_shine_upload, count_draw }, none = { upload_nothing, count_draw };
    upload();
    EXPECT(!memcmp(rsx->vp + 20, p, sizeof p) && length(5, 3) == 0, "no hooks: the title's program");
    rsx_dispatch_set_vp_hooks(&on);
    EXPECT(length(5, 3) == 0, "hooks after the upload: the title's program");
    upload();
    EXPECT(!memcmp(rsx->vp + 20, p, sizeof p) && length(5, 3) == 3 + KZ_SHINE_STEPS && s_draws == 1, "a marked program is drawn with the steps");
    EXPECT(length(5, 1) == 0 && length(7, 1) == 0 && s_draws == 1, "a program without the marked instruction is not asked about");
    rsx_dispatch_set_vp_hooks(nullptr);
    EXPECT(length(5, 3) == 3 + KZ_SHINE_STEPS, "a change does not count before the next upload");
    upload();
    EXPECT(length(5, 3) == 0, "after it: the title's program");
    rsx_dispatch_set_vp_hooks(&none);
    upload();
    EXPECT(length(5, 3) == 0 && s_draws == 2, "an upload clears the old mark");
    printf("ok\n");
    return 0;
}

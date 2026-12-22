/* The rates behind the frame-rate limit and the mouse look (port/kz1hd/pc_rates.h, #121): below 100 fps the flip
 * cadence is a whole number of flips per game tick, so every frame is shown for the same time, and the mouse turns
 * pitch the same degrees per count as yaw. */
#include <math.h>
#include <stdio.h>
#include "pc_rates.h"

int main(void)
{
    int fails = 0;
#define EXPECT(c, what) do { if (!(c)) { fprintf(stderr, "FAIL: %s\n", what); fails++; } else printf("ok   %s\n", what); } while (0)
    static const int limits[] = { 30, 60 };
    for (int i = 0; i < 2; i++) {
        const double r = pc_flip_hz(limits[i]) / pc_tick_hz(limits[i]);
        char what[96];
        snprintf(what, sizeof what, "limit %d: %.3f flips per game tick, a whole number", limits[i], r);
        EXPECT(fabs(r - round(r)) < 0.01 && round(r) >= 1, what);
    }
    EXPECT(pc_tick_hz(144) == 144 && pc_flip_hz(144) == 144.0 && pc_guest_vblank_hz(144) == 144.0,
           "limit 144: clock, cadence and the game's vblanks at 144, as before");
    EXPECT(pc_guest_vblank_hz(60) == 59.94 && pc_guest_vblank_hz(30) == 59.94, "below 100 the game sees the PS3's 59.94 vblanks");
    EXPECT(pc_tick_hz(30) == 30 && pc_tick_hz(60) == 60, "the game clock follows the limit");
    {   /* the higher limits: clock and the game's vblanks at the limit, a 144 Hz cadence in menus (raised in play) */
        static const int hi[] = { 120, 144, 165, 240 };
        int good = 1;
        for (int i = 0; i < 4; i++)
            good &= pc_tick_hz(hi[i]) == hi[i] && pc_guest_vblank_hz(hi[i]) == (double)hi[i] && pc_flip_hz(hi[i]) == 144.0;
        EXPECT(good, "limits 120, 144, 165, 240: clock and vblanks at the limit, cadence 144");
    }
    EXPECT(pc_tick_hz(0) == 1000 && pc_guest_vblank_hz(0) == 1000.0 && pc_flip_hz(0) == 144.0,
           "Unlimited (0): a 1000 Hz clock, a tick per ms of the game's timer");
    EXPECT(pc_tick_hz(5000) == 1000 && pc_tick_hz(-1) == 30, "an odd value: at most 1000, below 0 the game's 30");

    {   /* a PS2 Style flash of three pictures: 100 ms from its first frame at any rate, each picture 33.3 ms */
        int good = 1, whole = 1;
        for (int fps = 30; fps <= 1000; fps++) {
            const double dt = 1.0 / fps;
            int n[3] = { 1, 0, 0 };   /* the first frame shows the first picture */
            unsigned p = 0;
            for (int i = 1; p < 3; i++) { p = pc_flash_picture(p, i * dt, dt); if (p < 3) n[p]++; }
            for (int i = 0; i < 3; i++) good &= fabs(n[i] * dt - 1 / 30.0) <= dt + 1e-9;
            good &= fabs((n[0] + n[1] + n[2]) * dt - 0.1) <= dt / 2 + 1e-9;
            if (fps % 30 == 0) whole &= n[0] == fps / 30 && n[1] == fps / 30 && n[2] == fps / 30;
        }
        EXPECT(good, "PS2 Style flash: 100 ms to half a frame at every rate from 30 to 1000 fps");
        EXPECT(whole, "PS2 Style flash: the pictures are equally long at multiples of 30");
        EXPECT(pc_flash_picture(0, 0.05, 0.05) == 1 && pc_flash_picture(1, 0.15, 0.05) == 2,
               "PS2 Style flash: at 20 fps no picture is skipped");
    }

    const double pitch = KZ_LOOK_PITCH_DEG_PER_COUNT * KZ_LOOK_PITCH_SCALE;
    char what[96];
    snprintf(what, sizeof what, "mouse: pitch %.5f deg/count over yaw %.5f = %.4f, within 1 +- 3%%", pitch,
             KZ_LOOK_YAW_DEG_PER_COUNT, pitch / KZ_LOOK_YAW_DEG_PER_COUNT);
    EXPECT(fabs(pitch / KZ_LOOK_YAW_DEG_PER_COUNT - 1.0) <= 0.03, what);
    EXPECT(fabs(KZ_LOOK_K - 0.022 * 3.14159265 / 180.0 / 2.27) < 1e-9, "mouse: yaw's constant is 0.7.0's");

    /* The game (pc_rates.h, measured 2026-11-26): a frame of n ticks turns n x the mean of its rate and the last
     * frame's; the totals below play that. */
    {
        static const unsigned steps[] = { 1, 2, 0, 3, 1, 1 };
        static const int counts[] = { 10, 400, 7, 30, -5, 0 };
        struct pc_look_carry c = { 0 };
        unsigned now = 1000; double turn = 0, prev = 0; int given = 0, held = 0; float qx, qy;
        pc_look_frame(&c, now, 60, 0, 0, &qx, &qy);   /* primes */
        for (int i = 0; i < 6 + 20; i++) {
            const unsigned n = i < 6 ? steps[i] : 1;
            const int k = i < 6 ? counts[i] : 0;
            now += n; given += k;
            const unsigned got = pc_look_frame(&c, now, 60, k, 0, &qx, &qy);
            if (got) { turn += n * (qx + prev) / 2.0; prev = qx; }
            if (i < 6 && !steps[i]) held = c.x == counts[i] && got == 0;
        }
        char w[96];
        snprintf(w, sizeof w, "mouse: frames of 1,2,0,3,1 ticks turn %.3f counts' worth of %d", turn, given);
        EXPECT(fabs(turn - given) < 1e-3, w);
        EXPECT(held, "mouse: a frame with no tick keeps its counts for the next");
        EXPECT(pc_look_frame(&c, now + 5000, 60, 50, 0, &qx, &qy) == 1 && qx == 50.0f,
               "mouse: a jump of the clock (a load) counts as one tick and drops what was owed");
    }
    {   /* equal frames: counts / ticks, as before 2026-11-26 (bit for bit at one tick a frame) */
        struct pc_look_carry c = { 0 };
        unsigned now = 70; float qx, qy; int good = 1;
        pc_look_frame(&c, now, 60, 0, 0, &qx, &qy);
        static const int counts[] = { 3, 0, -7, 1000, 1, -1000, 0 };
        for (int i = 0; i < 7; i++) { pc_look_frame(&c, ++now, 60, counts[i], -counts[i], &qx, &qy);
                                      good &= qx == (float)counts[i] && qy == (float)-counts[i]; }
        for (int i = 0; i < 7; i++) { now += 8; pc_look_frame(&c, now, 1000, counts[i], 0, &qx, &qy);
                                      good &= fabsf(qx - counts[i] / 8.0f) < 1e-4f; }
        EXPECT(good, "mouse: frames of equal ticks get counts / ticks per tick");
        good = 1;   /* pitch: counts / ticks on every frame, whatever the frames around it */
        static const unsigned n[] = { 7, 9, 11, 8 };
        for (int i = 0; i < 4; i++) { now += n[i]; pc_look_frame(&c, now, 1000, 500, 400, &qx, &qy);
                                      good &= qy == 400.0f / (float)n[i]; }
        EXPECT(good, "mouse: pitch gets counts / ticks of its own frame (no mean with the last)");
    }
    {   /* Unlimited, the bursts measured in Level 1: frames of 7 to 11 ticks; a 1000-count burst on a 7-tick frame
         * followed by 9: 1/n alone turned 1000 x (1 + 9/7) / 2 = 1143 (+14 %) for good. Now the next frame pays
         * that back: within 2 % two frames on, 0.1 % after 16. */
        static const unsigned n[] = { 8, 7, 9, 11, 7, 10, 8, 9, 7, 11, 8, 8, 9, 10, 7, 8 };
        struct pc_look_carry c = { 0 };
        unsigned now = 5000; double prev = 0, worst_soon = 0, worst = 0; float qx, qy;
        pc_look_frame(&c, now, 1000, 0, 0, &qx, &qy);
        for (int b = 0; b < 15; b++) {   /* a burst on frame b, then frames from the table */
            double turn = 0, soon = 0;
            for (int i = 0; i < 16; i++) {
                const unsigned t = n[(b + i) % 16];
                now += t;
                pc_look_frame(&c, now, 1000, i == 0 ? 1000 : 0, 0, &qx, &qy);
                turn += t * (qx + prev) / 2.0; prev = qx;
                if (i == 2) soon = turn;
            }
            if (fabs(soon / 1000.0 - 1.0) > worst_soon) worst_soon = fabs(soon / 1000.0 - 1.0);
            if (fabs(turn / 1000.0 - 1.0) > worst) worst = fabs(turn / 1000.0 - 1.0);
        }
        char w[120];
        snprintf(w, sizeof w, "mouse: at 1000 Hz a burst turns its counts within %.2f %% two frames on, %.3f %% after 16",
                 100 * worst_soon, 100 * worst);
        EXPECT(worst_soon <= 0.02 && worst <= 0.001, w);
    }
    /* the jump limit: 8 ticks up to 144 Hz (unchanged), 1/8 s above; an Unlimited (1000 Hz) frame of 10 ticks
     * (~100 fps) is divided, not taken for a load */
    EXPECT(pc_look_max_jump(30) == 8 && pc_look_max_jump(60) == 8 && pc_look_max_jump(144) == 8,
           "mouse: up to 144 Hz a jump is more than 8 ticks, as before");
    EXPECT(pc_look_max_jump(165) == 20 && pc_look_max_jump(240) == 30 && pc_look_max_jump(1000) == 125,
           "mouse: above 144 Hz a jump is more than 1/8 s of ticks");
    {
        struct pc_look_carry c = { 0 };
        unsigned now = 5000; float qx, qy;
        pc_look_frame(&c, now, 1000, 0, 0, &qx, &qy);
        EXPECT(pc_look_frame(&c, now + 10, 1000, 100, 0, &qx, &qy) == 10 && qx == 10.0f,
               "mouse: at 1000 Hz a 10-tick frame gets 1/10 of the counts per tick");
        EXPECT(pc_look_frame(&c, now + 10 + 400, 1000, 40, 0, &qx, &qy) == 1, "mouse: at 1000 Hz a 400 ms jump counts as one tick");
    }
    if (fails) return 1;
    puts("test_pc_rates: ok");
    return 0;
}

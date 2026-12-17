/*
 * KZ_FLIP_LOCK30 (main.cpp, default 1; 0 = the KZ_VBLANK_HZ cadence as before): at the 30 fps limit the flip cadence
 * is twice the game clock, 60.000 Hz, with no drift. Header-only, plain C, so a host test can check it
 * (tools/tests/test_flip_lock30.c).
 *
 * At the 30 limit the game frames on its own clock (WaitForTick, func_0021C0F8), exactly 30.000 Hz: its swap returns
 * at once, as PSGL waits only for the previous flip's semaphore (*0x1321EA8, posted by the flip handler 0x360D28;
 * bufferingMode 2). A flip is shown on the next tick of the flip cadence, which was 59.94 Hz truncated to 16683 us:
 * two ticks, 33366 us, against a game frame of 33333.3, so the flips came 32.7 us earlier on the ticks each frame,
 * and every ~17 s (measured 16.92 to 17.2 s, 2026-12-17, Level 1 route, V-Sync off) a run of them arrived on a tick's
 * edge and were shown 17 and 50 ms apart; 93.6 % of frames were 2 ticks. KZ_VBLANK_HZ=60 (16666 us, still truncated)
 * moved the beat to ~418 s, as the arithmetic says (work/v090-evidence/1E, co4-30 and co4-30-vb60).
 *
 * Here tick k of the cadence is at base + k x 1000000 / 60 us, in whole microseconds but computed from k each time,
 * so two ticks are one game frame on average (33333/33334 us) and the flips never drift across the ticks. Flips are
 * still shown on whole ticks (presenting each one the moment it is reached was measured worse, 2026-10-15, main.cpp).
 * With no drift the phase stays where it starts, so it is set: a flip reached (outside a tick's own drain) less than
 * KZ_FLIP_LOCK30_EDGE from a tick moves the ticks to half a tick after it, the farthest from both edges. The edge
 * zone measured above was about 0.3 ms wide (runs of ~10 frames at 32.7 us, ~206 at 1.3 us); 2 ms is the margin
 * (ASSUMPTION: chosen, not measured). A move happens only when the tick before showed nothing (as flip_late.h's
 * `idle`): in play at 30 every second tick shows nothing, so the flips' edges move the ticks; where the game is paced
 * by the presents (title, menus and loading screens run at the vblank rate, a build time after each present), the
 * tick before showed the last frame and the ticks stay, so those screens keep one frame a tick. While the game holds
 * 30, a move costs one frame shown up to half a tick early or late, once; in the game (2026-12-17, Level 1) the
 * ticks moved 15 to 20 times while a level loaded and started and once after a long frame, then not again. Below 30 the flips cross the ticks freely
 * and moves come often (hundreds a minute at 36 to 45 ms frames, simulated), with pacing no worse than the old
 * cadence; the count is logged (`[kz] flip cadence moves at 30 fps`).
 *
 * Not changed: the game clock (game time is untouched: this is the port's presentation, not gameplay), the vblanks
 * the game sees (KZ_GUEST_VBLANK_HZ, 59.94; only PSGL's flip wait counts them, pc_rates.h), the 60 limit (the game
 * waits for its flips there, so the cadence paces it and it is even) and from 100 up. The PS3 itself likely beats the
 * same way (inferred, not measured: a 59.94 Hz vblank against a 30.000 Hz timebase clock).
 */
#ifndef KZ_FLIP_LOCK30_H
#define KZ_FLIP_LOCK30_H

#define KZ_FLIP_LOCK30_EDGE 2000ull   /* us */

struct kz_flip_lock30 {
    unsigned long long base, k;   /* tick k is at base + k x 1e6 / hz, us */
    unsigned hz;                  /* the cadence: twice the game clock */
    unsigned long long anchors;   /* phase moves */
    int idle;                     /* the last tick showed nothing */
};

/* mode: KZ_FLIP_LOCK30; game_hz: the game clock (g_kz_tick_hz); cadence_hz: the cadence asked for (KZ_VBLANK_HZ). */
static inline int kz_flip_lock30_armed(int mode, int game_hz, double cadence_hz)
{
    return mode && game_hz == 30 && cadence_hz > 0 && cadence_hz < 100.0;
}

static inline void kz_flip_lock30_start(struct kz_flip_lock30* s, int game_hz, unsigned long long now)
{
    s->hz = 2u * (unsigned)game_hz; s->base = now; s->k = 0; s->anchors = 0; s->idle = 0;
}

/* the next tick, us */
static inline unsigned long long kz_flip_lock30_next(const struct kz_flip_lock30* s)
{
    return s->base + s->k * 1000000ull / s->hz;
}

/* a tick fired; `presented`: it showed a flip */
static inline void kz_flip_lock30_tick(struct kz_flip_lock30* s, int presented) { s->k++; s->idle = !presented; }

/* The drain reached a flip at `now`, outside a tick's own drain. Moves the ticks only after a tick that showed nothing. */
static inline void kz_flip_lock30_reach(struct kz_flip_lock30* s, unsigned long long now)
{
    const unsigned long long period = 1000000ull / s->hz, next = kz_flip_lock30_next(s);
    const unsigned long long to_next = next > now ? next - now : 0, from_prev = now + period > next ? now + period - next : 0;
    if (!s->idle || (to_next >= KZ_FLIP_LOCK30_EDGE && from_prev >= KZ_FLIP_LOCK30_EDGE)) return;
    s->base = now + period / 2; s->k = 0; s->anchors++;
}

#endif

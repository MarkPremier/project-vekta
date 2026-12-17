/* flip_lock30.h (KZ_FLIP_LOCK30): at the 30 fps limit the flip cadence is twice the game clock, 60.000 Hz with no
 * drift, its phase set off the flips' edges. A simulated game frames on its own 30 Hz clock (whole milliseconds, as
 * the game's timer: 33, 33, 34 ms) and its flip reaches the drain a build time later (its swap does not wait); the
 * frame clock shows a flip on the next tick, its passes 100 us apart, and drains once per tick as main.cpp does.
 * Checked: when it arms; the tick arithmetic has no drift; 1020 frames (34 s) are all shown 2 ticks apart, where the
 * old cadence (59.94 Hz truncated to 16683 us) shows 17/50 ms pairs; a start on a tick's edge and a build time that
 * moves across a tick cost one move each and then stay even; a game paced by the presents (title, menus, loading
 * screens: the next flip a build time after each present) keeps one frame a tick, with at most the first flip moving the ticks. */
#include <stdio.h>
#include <stdlib.h>
#include "flip_lock30.h"

static int fails;
#define EXPECT(c, ...) do { if (!(c)) { fprintf(stderr, "FAIL: " __VA_ARGS__); fputc('\n', stderr); fails++; } \
                            else { printf("ok   " __VA_ARGS__); putchar('\n'); } } while (0)

#define PASS 100ull
#define OLD_TICK_US 16683ull   /* (uint64_t)(1e6 / 59.94), main.cpp before */
#define NFRAMES 1020

enum { W_STEADY, W_SHIFT };
static unsigned long long u(unsigned i) { unsigned h = i * 2654435761u; h ^= h >> 15; h *= 2246822519u; h ^= h >> 13; return h % 300; }
/* a frame's build time, us, with 0 to 0.3 ms of jitter (the edge zone measured 2026-12-17) */
static unsigned long long work(int kind, unsigned long long w0, unsigned i)
{
    const unsigned long long w = kind == W_SHIFT && i >= NFRAMES / 2 ? w0 + 8000 : w0;
    return w + u(i);
}

struct result { int n; unsigned long long t[NFRAMES + 8]; unsigned long long anchors; };

/* lock: the new cadence, else the old one; start: when the frame clock starts, us after the game's first tick */
static void run(int lock, int kind, unsigned long long w0, unsigned long long start, struct result* r)
{
    struct kz_flip_lock30 s = {0};
    const unsigned long long t0 = 1000000;   /* the game's first tick */
    unsigned long long next = t0 + start, arrive[NFRAMES];
    for (unsigned i = 0; i < NFRAMES; i++) arrive[i] = t0 + (unsigned long long)i * 100 / 3 * 1000 + work(kind, w0, i);
    if (lock) kz_flip_lock30_start(&s, 30, next);
    unsigned reached = 0;   /* flips the drain reached */
    int pending = 0, flipped_this_tick = 0;
    r->n = 0;
    for (unsigned long long now = t0 + start; r->n < NFRAMES && now < t0 + 60000000ull; now += PASS) {
        if (now >= next) flipped_this_tick = 0;
        while (now >= next) {
            const int presented = pending;
            if (pending) { r->t[r->n++] = now; pending = 0; }
            if (!flipped_this_tick && reached < NFRAMES && arrive[reached] <= now) { reached++; pending = 1; flipped_this_tick = 1; }
            if (lock) { kz_flip_lock30_tick(&s, presented); next = kz_flip_lock30_next(&s); } else next += OLD_TICK_US;
        }
        if (!flipped_this_tick && reached < NFRAMES && arrive[reached] <= now) {
            reached++; pending = 1; flipped_this_tick = 1;
            if (lock) { kz_flip_lock30_reach(&s, now); next = kz_flip_lock30_next(&s); }
        }
    }
    r->anchors = lock ? s.anchors : 0;
}

/* a game paced by the presents for 2 s: presents a second (rounded) and moves */
static void paced(unsigned long long build, unsigned long long* per_s, unsigned long long* moves)
{
    struct kz_flip_lock30 s;
    const unsigned long long t0 = 1000000;
    unsigned long long next = t0, arrive = t0 + build, first = 0, last = 0;
    int pending = 0, flipped_this_tick = 0, n = 0;
    kz_flip_lock30_start(&s, 30, t0);
    for (unsigned long long now = t0; now < t0 + 2000000; now += PASS) {
        if (now >= next) flipped_this_tick = 0;
        while (now >= next) {
            const int presented = pending;
            if (pending) { if (!first) first = now; last = now; n++; pending = 0; arrive = now + build; }
            if (!flipped_this_tick && arrive <= now) { flipped_this_tick = 1; pending = 1; arrive = ~0ull; }
            kz_flip_lock30_tick(&s, presented); next = kz_flip_lock30_next(&s);
        }
        if (!flipped_this_tick && arrive <= now) {
            flipped_this_tick = 1; pending = 1; arrive = ~0ull;
            kz_flip_lock30_reach(&s, now); next = kz_flip_lock30_next(&s);
        }
    }
    *per_s = n > 1 ? (unsigned long long)((n - 1) * 1e6 / (double)(last - first) + 0.5) : 0;
    *moves = s.anchors;
}

/* frames from `from` on not shown 2 ticks (33.3 ms) apart */
static int uneven(const struct result* r, int from)
{
    int bad = 0;
    for (int i = from + 1; i < r->n; i++) {
        const long long d = (long long)(r->t[i] - r->t[i - 1]) - 33333;
        if (d < -1000 || d > 1000) bad++;
    }
    return bad;
}

int main(void)
{
    EXPECT(kz_flip_lock30_armed(1, 30, 59.94) && kz_flip_lock30_armed(1, 30, 60.0), "armed at the 30 limit");
    EXPECT(!kz_flip_lock30_armed(0, 30, 59.94), "not armed with KZ_FLIP_LOCK30=0");
    EXPECT(!kz_flip_lock30_armed(1, 60, 59.94) && !kz_flip_lock30_armed(1, 144, 144.0), "not armed at 60 or 144");
    EXPECT(!kz_flip_lock30_armed(1, 30, 144.0) && !kz_flip_lock30_armed(1, 30, 0.0), "not armed with a cadence of 100 up or none");

    { struct kz_flip_lock30 s; kz_flip_lock30_start(&s, 30, 5);
      long long worst = 0;
      for (unsigned long long k = 1; k <= 2000000; k++) {   /* 9.3 hours of game frames */
          kz_flip_lock30_tick(&s, 1); kz_flip_lock30_tick(&s, 0);
          const long long d = (long long)kz_flip_lock30_next(&s) - (long long)(5 + k * 1000000 / 30);
          if (d > worst || -d > worst) worst = d < 0 ? -d : d;
      }
      EXPECT(worst <= 1, "two ticks are one game frame: %lld us off after 2,000,000 frames", worst);
      EXPECT(s.hz == 60, "the cadence is 60 Hz at the 30 game clock"); }

    struct result r;
    run(0, W_STEADY, 10000, 0, &r);
    const int old_bad = uneven(&r, 2);
    EXPECT(r.n == NFRAMES && old_bad > 0, "the old cadence: %d of %d frames not 2 ticks apart", old_bad, r.n);

    run(1, W_STEADY, 10000, 0, &r);
    EXPECT(r.n == NFRAMES && uneven(&r, 2) == 0, "%d frames at 30, all 2 ticks apart (%d not), %llu moves", r.n,
           uneven(&r, 2), r.anchors);
    { long long mean = (long long)(r.t[r.n - 1] - r.t[1]) / (r.n - 2);
      EXPECT(mean == 33333, "a frame every %lld us", mean); }

    /* start with a tick 0.1 ms after the flips: on the edge for good without the move */
    run(1, W_STEADY, 10000, 10100 - 16667, &r);
    EXPECT(r.anchors == 1 && uneven(&r, 3) == 0, "a start on a tick's edge: %llu move, then %d uneven", r.anchors, uneven(&r, 3));
    run(1, W_STEADY, 10000, 9900 - 16667, &r);
    EXPECT(r.anchors == 1 && uneven(&r, 3) == 0, "just before a tick's edge: %llu move, then %d uneven", r.anchors, uneven(&r, 3));

    /* the build time moves 8 ms halfway (a heavier scene), across a tick */
    run(1, W_SHIFT, 10000, 0, &r);
    EXPECT(r.anchors <= 2 && uneven(&r, 2) <= 2, "a build time that crosses a tick: %llu moves, %d uneven frames",
           r.anchors, uneven(&r, 2));

    /* paced by the presents: the next flip arrives a build time after the last one is shown. A build time near 0 or
     * near a tick put the flips on a tick's edge every frame; before the `idle` rule each such flip moved the ticks
     * (300 us: 115 presents/s, 16 ms: 41/s). */
    { const unsigned long long builds[] = {300, 1500, 8000, 15000, 16000};
      for (unsigned b = 0; b < sizeof builds / sizeof *builds; b++) {
          unsigned long long moves, per_s;
          paced(builds[b], &per_s, &moves);
          EXPECT(per_s == 60 && moves <= 1, "paced by the presents, build %llu us: %llu presents/s, %llu moves",
                 builds[b], per_s, moves);
      } }

    if (fails) { fprintf(stderr, "%d failed\n", fails); return 1; }
    printf("all passed\n");
    return 0;
}

/*
 * The length of a bullet's tracer above 30 Hz (pcoptions.cpp, draw_tracers).
 * Header-only, plain C, so a host test can check it (tools/tests/test_tracer_tail.c).
 *
 * func_001D39C0 (BulletTrails) draws each bullet as a strip from its tail to its head, both fractions of the
 * bullet's path: the head is age / life (+0x2C and +0x30, seconds), the tail +0x40. After drawing it moves the tail
 * up to the head, less a random 0 to 1/4 of the strip. A strip is therefore as long as the bullet flew since the
 * last frame drawn: at 60 Hz half the 30 Hz strip (records logged at 60 Hz, 2026-12-22: the age grows 1/60 s a draw).
 *
 * The tail is put back to where the bullet was one 30 Hz frame ago. With the overlap r / 4, r averaging 1/2, the
 * mean 30 Hz strip is 1/30 s / (1 - 1/8) of flight.
 */
#ifndef KZ_TRACER_TAIL_H
#define KZ_TRACER_TAIL_H

#define KZ_TRACER_SECONDS (1.0f / 30.0f * 8.0f / 7.0f)

/* The tail to draw from: never ahead of the game's own, never behind the muzzle. */
static inline float kz_tracer_tail(float age, float life, float tail)
{
    if (!(life > 0.0f) || !(age >= 0.0f)) return tail;
    float t = (age - KZ_TRACER_SECONDS) / life;
    if (t < 0.0f) t = 0.0f;
    return t < tail ? t : tail;
}

#endif

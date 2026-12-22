/* The tracer length of port/kz1hd/tracer_tail.h, against the game's own tail update (func_001D39C0) at 30 Hz. */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include "tracer_tail.h"

#define LIFE 1.5f

/* The mean strip, in seconds of flight, of a bullet drawn at hz; r is the game's random number, here its mean. */
static float strip(int hz, int fix)
{
    float tail = 0.0f, sum = 0.0f;
    int n = 0;
    for (int i = 1; i < hz; i++) {
        const float age = (float)i / hz, head = age / LIFE;
        if (fix) tail = kz_tracer_tail(age, LIFE, tail);
        assert(tail >= 0.0f && tail <= head);
        if (age > 0.2f) { sum += (head - tail) * LIFE; n++; }
        tail = head - 0.5f * 0.25f * (head - tail);
    }
    return sum / n;
}

int main(void)
{
    const float want = strip(30, 0);
    assert(fabsf(want - KZ_TRACER_SECONDS) < 1e-4f);
    assert(strip(60, 0) < want * 0.51f);   /* the fault: half as long at 60 Hz */
    static const int rates[] = {60, 120, 144, 165, 240, 1000};
    for (unsigned i = 0; i < sizeof rates / sizeof *rates; i++)
        assert(fabsf(strip(rates[i], 1) - want) < 1e-4f);

    assert(kz_tracer_tail(0.01f, LIFE, 0.0f) == 0.0f);    /* just fired: from the muzzle */
    assert(kz_tracer_tail(0.02f, LIFE, 0.01f) == 0.0f);
    assert(kz_tracer_tail(1.0f, LIFE, 0.1f) == 0.1f);     /* a longer strip stays */
    assert(kz_tracer_tail(1.0f, 0.0f, 0.3f) == 0.3f);     /* no path */
    assert(kz_tracer_tail(NAN, LIFE, 0.3f) == 0.3f);
    puts("test_tracer_tail: ok");
    return 0;
}

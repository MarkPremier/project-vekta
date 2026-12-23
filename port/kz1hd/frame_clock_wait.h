/* KZ_FRAME_CLOCK_WAIT: whether the frame clock waits on the FIFO kick event between ticks (main.cpp, frame_clock).
 * Default on on Windows, where the poll it replaces is Sleep(0) and held a core; off on Linux, where the poll is a
 * 100 us usleep and the wait measured 1.3 % fps less on a route replay (2026-12-23). KZ_FRAME_CLOCK_WAIT=0 or 1
 * overrides either. Plain C; tools/tests/test_frame_clock_wait.c checks it. */
#ifndef KZ_FRAME_CLOCK_WAIT_H
#define KZ_FRAME_CLOCK_WAIT_H
#include <stdlib.h>

/* e: the switch's value (NULL: unset); windows: 1 on a Windows build. */
static inline int kz_frame_clock_wait_on(const char* e, int windows)
{
    return e ? atoi(e) != 0 : windows;
}

#endif

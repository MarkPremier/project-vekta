/* KZ_FRAME_CLOCK_WAIT's default (port/kz1hd/frame_clock_wait.h): unset, the frame clock waits on the FIFO kick event
 * on Windows and polls on Linux; KZ_FRAME_CLOCK_WAIT=0 backs it out on Windows and =1 turns it on on Linux. */
#include <stdio.h>
#include "frame_clock_wait.h"

static int fails;
#define CHECK(c, what) do { if (!(c)) { fprintf(stderr, "FAIL: %s\n", what); fails++; } else printf("ok   %s\n", what); } while (0)

int main(void)
{
    CHECK(kz_frame_clock_wait_on(NULL, 1) == 1, "Windows, unset: waits");
    CHECK(kz_frame_clock_wait_on("0", 1) == 0, "Windows, KZ_FRAME_CLOCK_WAIT=0: polls");
    CHECK(kz_frame_clock_wait_on(NULL, 0) == 0, "Linux, unset: polls");
    CHECK(kz_frame_clock_wait_on("1", 0) == 1, "Linux, KZ_FRAME_CLOCK_WAIT=1: waits");
    return fails ? 1 : 0;
}

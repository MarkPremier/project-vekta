/* PS3_USLEEP_NAP's default (patch 3051): unset, the sub-millisecond nap is on; PS3_USLEEP_NAP=0 backs it out.
 * test_usleep_nap_default.sh also checks that sys_timer.c reads the switch through usleep_nap_wanted() and that
 * upstream's PS3_USLEEP_WAIT_US is gone. */
#include <stdio.h>
#include "usleep_nap.h"

static int fails;
#define CHECK(c, ...) do { printf("%s ", (c) ? "ok  " : "FAIL"); printf(__VA_ARGS__); putchar('\n'); if (!(c)) fails++; } while (0)

int main(void)
{
    CHECK(usleep_nap_wanted(NULL) == 1, "unset: on");
    CHECK(usleep_nap_wanted("1") == 1, "PS3_USLEEP_NAP=1: on");
    CHECK(usleep_nap_wanted("0") == 0, "PS3_USLEEP_NAP=0: off");
    CHECK(usleep_nap_wanted("") == 0, "PS3_USLEEP_NAP= (empty): off");
    printf("[usleep_nap_default] %s (%d failed)\n", fails ? "FAIL" : "PASS", fails);
    return fails ? 1 : 0;
}

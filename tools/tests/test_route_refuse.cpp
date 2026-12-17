/* Builds port/kz1hd/route.cpp against stubs (test_route_refuse.sh) and checks that a route recorded at another tick
 * rate than the game clock's is refused, and that under KZ_ROUTE_EXIT=1 the game then quits with status 4 instead of
 * idling until the script's time limit (seen 2026-12-10: a 144 Hz route at KZ_TICK_HZ=60 idled for 14 minutes). A route
 * file that cannot be opened (a typo in KZ_ROUTE_PLAY) is refused the same way. Also checks KZ_ROUTE_SHOTS: the trigger
 * file for the frame dumps exists on route frames 0, 1 and 2 of every n and on no other (three frames, so that runs
 * whose present lags by one frame still dump a common frame; tools/perf/shots_compare.py). */
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <string>
#include <sys/wait.h>
#include <unistd.h>
#include "route.h"

extern "C" {
volatile int g_kz_tick_hz = 60;
void ppu_register_function(uint64_t, void (*)(ppu_context*)) {}
void kz_quit(const char*) { _exit(99); }
void ps3_audio_set_clock_ms(double) {}
int ps3_audio_clock_caught_up(void) { return 1; }
void kz_perf_begin(void) {}
void kz_perf_report(const char*) {}
void kz_validation_summary(void) {}
void func_003D48F0(ppu_context*) {}
void func_001A5380(ppu_context*) {}
}
uint8_t vm_read8(uint32_t) { return 0; }
uint32_t vm_read32(uint32_t) { return 0; }
void vm_write8(uint32_t, uint8_t) {}
void vm_write32(uint32_t, uint32_t) {}

static int run(const char* exit_env, const char* route)
{
    const pid_t p = fork();
    if (p == 0) {
        if (exit_env) setenv("KZ_ROUTE_EXIT", exit_env, 1); else unsetenv("KZ_ROUTE_EXIT");
        setenv("KZ_ROUTE_PLAY", route, 1);
        kz_route_register();
        kz_route_tick_begin();
        _exit(0);   /* still running: the replay was turned off and the game goes on */
    }
    int st = 0;
    waitpid(p, &st, 0);
    return WIFEXITED(st) ? WEXITSTATUS(st) : 128 + WTERMSIG(st);
}

/* the first 7 frames of a replay on which the KZ_ROUTE_SHOTS trigger exists, as a bit mask (bit i: frame i) */
static int shots(const char* route, const char* trig)
{
    FILE* f = fopen(route, "w");
    fprintf(f, "H tick_hz 60\n");
    for (int i = 0; i < 8; i++) fprintf(f, "F 1 %d %d %d\n", i + 1, i, i * 16);
    fclose(f);
    const pid_t p = fork();
    if (p == 0) {
        setenv("KZ_ROUTE_PLAY", route, 1);
        setenv("KZ_ROUTE_SHOTS", (std::string(trig) + ",5").c_str(), 1);
        kz_route_register();
        kz_route_tick_begin();
        int mask = 0;
        for (int i = 0; i < 7; i++) {
            int32_t n, now, prev;
            if (!kz_route_clock(0, &n, &now, &prev)) _exit(255);
            if (access(trig, F_OK) == 0) mask |= 1 << i;
        }
        _exit(mask & 0x7F);   /* frames 0-6: two periods, in an exit status */
    }
    int st = 0;
    waitpid(p, &st, 0);
    return WIFEXITED(st) ? WEXITSTATUS(st) : -1;
}

int main(int argc, char** argv)
{
    if (argc != 2) return 2;
    FILE* f = fopen(argv[1], "w");
    fprintf(f, "H tick_hz 144\nF 1 1 0 0\n");
    fclose(f);
    int bad = 0;
    int rc = run("1", argv[1]);
    if (rc != 4) { fprintf(stderr, "FAIL: KZ_ROUTE_EXIT=1, refused route: exit status %d, want 4\n", rc); bad = 1; }
    rc = run(nullptr, argv[1]);
    if (rc != 0) { fprintf(stderr, "FAIL: no KZ_ROUTE_EXIT, refused route: exit status %d, want 0 (go on)\n", rc); bad = 1; }
    const char* missing = "/nonexistent/kz-route-missing.route";
    rc = run("1", missing);
    if (rc != 4) { fprintf(stderr, "FAIL: KZ_ROUTE_EXIT=1, missing route: exit status %d, want 4\n", rc); bad = 1; }
    rc = run(nullptr, missing);
    if (rc != 0) { fprintf(stderr, "FAIL: no KZ_ROUTE_EXIT, missing route: exit status %d, want 0 (go on)\n", rc); bad = 1; }
    const std::string shot_route = std::string(argv[1]) + ".60", trig = std::string(argv[1]) + ".trig";
    rc = shots(shot_route.c_str(), trig.c_str());
    if (rc != 0x67) { fprintf(stderr, "FAIL: KZ_ROUTE_SHOTS=<file>,5: trigger on frames mask 0x%x, want 0x67 (0-2, 5-6)\n", rc); bad = 1; }
    if (!bad) puts("ok route refusal and shots");
    return bad;
}

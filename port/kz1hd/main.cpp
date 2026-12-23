/*
 * ps3recomp game project -- entry point template.
 *
 * This is the runner. It boots a lifted title through the toolkit's PPU
 * scaffold: allocate the flat guest VM, load the PPU ELF named on the command
 * line, register the lifted function table and the HLE NID handlers, start a
 * frame clock, and dispatch the entry OPD.
 *
 * The scaffold does the work; nothing below reimplements it. ppu_load_elf,
 * ppu_recomp_register, ppu_hle_init, ppu_sysprx_register, ppu_fs_register,
 * lv2_init_syscalls and ppu_run all come from the toolkit, compiled into this
 * project from PS3RECOMP_DIR (see CMakeLists.txt). What is left here is the
 * part a port owns: which backend to present through, how the frame clock is
 * paced, and whatever diagnostics the title turns out to need.
 *
 * runtime/ppu/tests/boot_main.cpp in the toolkit is the same boot in its
 * fully-instrumented form -- crash filter, hang watchdog, guest-PC sampling
 * profiler. Read it when a boot goes wrong; copy from it what the title
 * needs. It is deliberately not what a fresh project starts with.
 *
 * The one part that IS duplicated from it is the frame clock below, because a
 * port is expected to change its pacing and a shared one would be the wrong
 * shape for that. It was copied faithfully, comments and all. If a pacing bug
 * is fixed in one of the two, look at the other.
 *
 * This builds on Windows, macOS and Linux. CI builds and runs it against the
 * boot smoke title on the last two, and compile-checks it against clang-cl on
 * the first (tools/check_ppu_scaffold.py).
 */

/* The lifter's generated header, which declares ppu_context and the function
 * table. It comes first: everything below is written against that struct. */
#include <signal.h>
#ifndef _WIN32
#include <unistd.h>   /* write, _exit: the second quit signal */
#endif
#include "ppu_recomp.h"

/* The Win32 names -- Sleep, GetTickCount64, CreateThread, InterlockedIncrement,
 * VirtualAlloc, the scalar typedefs -- from one place. On Windows this is a
 * passthrough to <windows.h>; off Windows the toolkit's shim supplies the same
 * names over pthreads and mmap, so the call sites below are written once. */
#include "win32_compat.h"
#include "../ps3_trace.h"   /* runtime/, via the runtime/ppu include directory */
#include "ps3emu/thread_name.h"
#include "debug_god.h"   /* KZ_DEBUG_GOD */
#include "view.h"        /* KZ_POKE xhair, hudsize */
#include "win_dpi.h"     /* Windows display scaling */
#include "pgo_write.h"   /* KZ_PGO_GEN builds: the profile at quit and on the KZ_PGO_DUMP timer */
#include "window_icon.h" /* the window's icon, from installer/art/vekta.ico (tools/icon_header.py) */
#include "tick_rate.h"     /* the game clock's ticks per ms for KZ_TICK_HZ */
#include "flip_phase.h"    /* at the 60 limit: the flip cadence's phase follows the flips */
#include "flip_late.h"     /* at the 60 limit: a flip that missed its tick is shown at once */
#include "flip_lock30.h"   /* at the 30 limit: the flip cadence is twice the game clock */
#include "frame_clock_wait.h" /* KZ_FRAME_CLOCK_WAIT's default: on on Windows */
#include "kz_version.h"  /* KZ_VERSION_LINE, written into the build folder by version.cmake */
#include "eboot_check.h" /* the EBOOT.elf against the one this build was lifted from */
#include "kz_exit.h"
#include "edition.h"     /* KZ_GA: guest addresses in this build's edition */
#include "crash_report.h" /* [kz-crash], [kz-hang], KZ_CRASH_TEST */
#include "fios_cache.h"   /* a cut-short FIOS cache.dat is removed before the game reads it */
#include "sys_info.h"     /* [kz-sys], the session header */
#include "trophies.h"     /* kz_trophies_pump */
#include "klic_pipe.h"    /* KZ_KLIC_PIPE: the install's prepare mode */
#include "../libs/network/sceNp.h"   /* via the include directory: sceNp_set_drm_hook (patch 4024) */
#include "native/skin_sync.h" /* kz_skin_stats: the [kz-stats] line's skin counts */
#if __has_include("eboot_id.h")
#include "eboot_id.h"    /* KZ_EBOOT_SHA256, KZ_EBOOT_SIZE: written into the lift's gen/ by tools/kzbuild.py */
#if defined(KZ_EBOOT_EDITION_EU) != KZ_EDITION_EU
#error "the lift and KZ_EDITION are different editions (tools/kzbuild.py build passes the lift's)"
#endif
#endif
#if defined(__has_feature)
#if __has_feature(address_sanitizer)
#include <sanitizer/lsan_interface.h>
#endif
#endif

#include <chrono>
#include <string>
#include <thread>
#include <vector>
extern "C" uint32_t g_rwatch_dyn_lo, g_rwatch_dyn_len, g_wwatch_dyn_lo, g_wwatch_dyn_len, g_ld_span, g_st_span, g_barrier_sync_watch, g_wval_dyn, g_wval_dyn_n;
extern "C" int vm_inline_ok;
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifndef _WIN32
#include <sys/mman.h>
#include <malloc.h>
#include <sys/prctl.h>
#include <unistd.h>
#endif
#ifdef _WIN32
#include <windows.h>
#include <psapi.h>
#endif

#include "heap_bytes.h"   /* kz_heap_bytes: mallinfo2 from glibc 2.33, mallinfo before (the Linux folder) */
#include "guest_heap.h"   /* kz_guest_stats_read: the game's heap, rumble slots and level for [kz-stats] */

#ifdef _WIN32
/* timeBeginPeriod: <windows.h> arrives with WIN32_LEAN_AND_MEAN set, which
 * excludes the multimedia timer API, so it is asked for by name -- and after
 * windows.h, since timeapi.h uses UINT. No shim exists off Windows because
 * there is nothing to shim: the 15.6 ms default timer granularity this works
 * around is a Windows problem. */
#include <timeapi.h>
#endif

/* ---------------------------------------------------------------------------
 * What the scaffold gives this file
 * -----------------------------------------------------------------------*/
extern "C" void cellGame_init_from_paramsfo(const char* sfo_path);   /* cellGame.c */
extern "C" void kz_pc_settings_env(void);   /* pcoptions.cpp */
extern "C" void kz_players_sync(void);      /* pcoptions.cpp: 1 or 2 local players to cellPad */
extern "C" const kz_skin_stats* kz_skin_stats_get(void) __attribute__((weak));   /* native/jm.c, built with the SPU lift */
extern "C" void kz_pc_settings_line(char* out, unsigned long cap);   /* pcoptions.cpp: [kz-sys] settings */
extern "C" void kz_view_update(void);       /* pcoptions.cpp */
extern "C" {
uint32_t ppu_load_elf(const char* path);      /* ELF -> guest RAM, returns entry OPD */
void     ppu_recomp_register(void);           /* generated: lifted table -> address map */
void     ppu_hle_init(void);                  /* firmware import NID -> HLE handler */
void     ppu_sysprx_register(void);           /* boot-critical CRT (sys_initialize_tls, ...) */
void     ppu_fs_register(void);               /* cellFs over the real game directory */
void     lv2_init_syscalls(void);             /* the lv2 syscall table */
int      ppu_run(uint32_t entry_opd, uint32_t stack_top);

/* This project's own: load whatever real system PRX modules the title needs
 * into guest RAM and register their exports. stubs.cpp has the empty version
 * a game with no lifted PRX wants. */
void     ps3_load_prx_modules(void);

extern const char* ppu_vfs_root;              /* host dir the PS3 mount points map into */
extern "C" void rsx_vulkan_set_window_identity(const char* app_id, const uint32_t* rgba, int w, int h);   /* 2081 */

/* The status the guest handed to sys_process_exit. A title that exits that way
 * never returns through ppu_run, so this is only read on the path where the
 * entry function unwound instead. */
extern int     g_sys_process_exit_called;
extern int32_t g_sys_process_exit_code;

/* Host-provided symbols the runtime and the HLE libraries link against. */
uint8_t* vm_base = nullptr;
extern uint32_t ppu_vm_size;                  /* ppu_loader.cpp: the OOB guard */

/* Guest-callback dispatch. g_ps3_guest_caller is the hook the HLE runtime
 * calls back into recompiled code through -- cellSysutil events and the GCM
 * vblank/flip handlers. ppu_guest_call does the OPD -> dispatch. */
typedef void (*ps3_guest_caller_fn)(uint32_t, uint64_t, uint64_t, uint64_t, uint64_t,
                                    uint64_t, uint64_t, uint64_t, uint64_t);
extern ps3_guest_caller_fn g_ps3_guest_caller;
uint64_t ppu_guest_call(uint32_t, uint64_t, uint64_t, uint64_t, uint64_t,
                        uint64_t, uint64_t, uint64_t, uint64_t);

/* The GCM half of the frame clock. */
void     cellGcmTickVBlank(void);
void     cellGcmTickFlip(void);
int      cellGcm_take_flip_pending(void);
void     cellGcm_rsx_process_fifo(void);      /* drain get -> put */
unsigned cellGcm_flip_request_count(void);
unsigned cellGcm_flip_written_count(void);
void     cellGcm_fifo_kick_wait(unsigned ms); /* waits up to ms on the FIFO walker's kick event */
}

/* ---------------------------------------------------------------------------
 * RSX present backend
 * -----------------------------------------------------------------------*/
/* D3D12 on Windows, Metal on Apple, and the null backend's headless software
 * path anywhere else -- the same selection runtime/host/host_posix.c and the
 * toolkit's boot harness make. All three expose the same three entry points,
 * so the frame clock below is backend-agnostic. */
#if defined(PS3RECOMP_RSX_VULKAN)
/* The project targets Vulkan on every platform (docs/dev/recomp-plan.md). */
extern "C" int  rsx_vulkan_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_vulkan_backend_present(void);
extern "C" int  rsx_vulkan_backend_pump_messages(void);
extern "C" void rsx_vulkan_capture_request(void);   /* F12's capture, and RenderDoc's under RenderDoc (patch 2066) */
extern "C" void rsx_vulkan_validation_summary(void);   /* PS3RECOMP_VK_VALIDATION's counts (patch 2064) */
extern "C" int  rsx_vulkan_temporal_built(void);       /* bit 1: DLSS built in (patch 2049) */
#  define rsx_backend_init    rsx_vulkan_backend_init
#  define rsx_backend_present rsx_vulkan_backend_present
#  define rsx_backend_pump    rsx_vulkan_backend_pump_messages
#  define RSX_BACKEND_NAME    "Vulkan"
#elif defined(_WIN32)
extern "C" int  rsx_d3d12_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_d3d12_backend_present(void);
extern "C" int  rsx_d3d12_backend_pump_messages(void);
#  define rsx_backend_init    rsx_d3d12_backend_init
#  define rsx_backend_present rsx_d3d12_backend_present
#  define rsx_backend_pump    rsx_d3d12_backend_pump_messages
#  define RSX_BACKEND_NAME    "D3D12"
#elif defined(__APPLE__)
extern "C" int  rsx_metal_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_metal_backend_present(void);
extern "C" int  rsx_metal_backend_pump_messages(void);
#  define rsx_backend_init    rsx_metal_backend_init
#  define rsx_backend_present rsx_metal_backend_present
#  define rsx_backend_pump    rsx_metal_backend_pump_messages
#  define RSX_BACKEND_NAME    "Metal"
#else
extern "C" int  rsx_null_backend_init(uint32_t w, uint32_t h, const char* title);
extern "C" void rsx_null_backend_present(void);
extern "C" int  rsx_null_backend_pump_messages(void);
#  define rsx_backend_init    rsx_null_backend_init
#  define rsx_backend_present rsx_null_backend_present
#  define rsx_backend_pump    rsx_null_backend_pump_messages
#  define RSX_BACKEND_NAME    "null (headless software)"
#endif

/* ---------------------------------------------------------------------------
 * Configuration
 * -----------------------------------------------------------------------*/
/* The flat VM must span every region the PS3 memory map uses, not just the
 * game image: sys_ppu_thread_create puts thread stacks at 0xD0000000, so a
 * smaller arena makes every spawned thread's stack access out of bounds. */
#define VM_SIZE       0x100010000ull   /* the full 32-bit guest space + a 64K guard */
#define STACK_TOP     0x0FF00000u      /* main-thread stack, below the 0x10000000 segment */
#define WINDOW_WIDTH  1280
#define WINDOW_HEIGHT 720

/* ---------------------------------------------------------------------------
 * Frame clock
 * -----------------------------------------------------------------------*/
/* On real hardware the RSX raises a vblank interrupt about 60 times a second
 * and that is what drives the game's frame loop. With no RSX it is synthesized
 * here: a host thread calls cellGcmTickVBlank/TickFlip, which invoke the
 * handlers the guest registered, and drains the GCM FIFO. Without this the
 * title initialises, registers its handlers and then waits forever.
 *
 * The ticks are driven off real elapsed time rather than off how long present()
 * took. A hidden or occluded window makes present block hard, and pacing the
 * ticks behind it paces the whole game behind it. */
static volatile LONG g_frames_presented = 0;

/* Frames handed to the backend at a guest FLIP boundary -- one per frame the
 * guest actually finished. The presents made before the guest's first flip, so
 * a fresh window is not left blank through a long boot, carry no guest frame
 * and are deliberately not counted. */
extern "C" unsigned ppu_boot_frames_presented(void)
{
    return (unsigned)g_frames_presented;
}

/* KZ_STATS: presents in the last window, and the longest gap between two. */
static unsigned s_present_n, s_present_gap_max_us;

extern "C" void kz_perf_present(void);
#ifdef KZ_TRACY
#include "tracy/TracyC.h"
#endif

static void present_guest_frame(void)
{
    if (g_ps3_trace_on) { const uint64_t t = ps3_trace_now(); ps3_trace_span("flip", t, t + 1000, 0); }
    { static uint64_t last;
      const uint64_t now = (uint64_t)std::chrono::duration_cast<std::chrono::microseconds>(
          std::chrono::steady_clock::now().time_since_epoch()).count();
      if (last && now - last > s_present_gap_max_us) s_present_gap_max_us = (unsigned)(now - last);
      last = now; s_present_n++; }
    rsx_backend_present();
    kz_perf_present();   /* perf.cpp: the interval between presents */
#ifdef KZ_TRACY
    TracyCFrameMark;     /* Tracy's frames: one per present */
#endif
    /* This thread increments and guest threads read, so interlocked rather
     * than a volatile ++, which on arm64 is neither atomic nor a fence. */
    InterlockedIncrement(&g_frames_presented);
}

extern "C" void kz_prof_arm(void);

/* KZ_TICK_HZ=<n>: the game clock's tick rate (the game's is 30). The main
 * loop (func_0021C0F8) turns ms into ticks with the double at 0x21C0F0 and
 * waits for at least one whole tick, so the frame rate cannot pass the tick
 * rate; func_00219320 sets the seconds per tick at +0x54 of the clock object
 * (pointer at 0x828734). Both change together, so a tick stays the same span
 * of game time in seconds. Called from the frame clock: the clock object only
 * exists once the game has made it, and a later re-init is caught too. */
/* The rates in force, changeable while running (the PC options menu):
 * g_kz_tick_hz the game clock (30 = the game's), g_kz_guest_vblank_hz the
 * vblanks the game sees (0 = KZ_VBLANK_HZ's). -1 = from the environment. */
extern "C" { volatile int g_kz_tick_hz = -1; volatile double g_kz_guest_vblank_hz = -1;
             volatile double g_kz_flip_hz = -1;   /* the flip cadence, KZ_VBLANK_HZ */ }

static void kz_tick_rate(void)
{
    if (g_kz_tick_hz < 0) { const char* e = getenv("KZ_TICK_HZ"); const int v = e ? atoi(e) : 30; g_kz_tick_hz = v > 0 ? v : 30; }
    if (!vm_base) return;
    const int hz = g_kz_tick_hz;
    static int applied = 30;         /* the rate the clock object holds */
    static uint32_t cap30;           /* the game's own tick cap */
    uint32_t p; memcpy(&p, vm_base + 0x828734u, 4); p = __builtin_bswap32(p);
    if (!p || p >= 0xF0000000u) return;
    static int sites = -1;           /* tick_rate.h: all five copies of the factor hold the game's own (read once the game runs) */
    if (sites < 0) {
        sites = kz_tick_sites_ok(vm_base);
        if (!sites && hz != 30) fprintf(stderr, "[kz] KZ_TICK_HZ=%d ignored: the tick factor is not the game's at every site\n", hz);
    }
    if (!sites) return;
    uint32_t v; memcpy(&v, vm_base + p + 0x54, 4); v = __builtin_bswap32(v);
    const float cur = 1.0f / (float)applied; uint32_t cur_bits; memcpy(&cur_bits, &cur, 4);
    if (v == 0x3D088889u) {          /* 1/30: the game's (also after a re-init of the clock) */
        /* the game's own cap, read once: a re-init of the clock resets +0x54
         * but leaves +0x74 as we scaled it */
        if (!cap30) { uint32_t c; memcpy(&c, vm_base + p + 0x74, 4); cap30 = __builtin_bswap32(c); }
        applied = 30;
        if (hz == 30) return;
    } else if (applied == 30 || v != cur_bits || hz == applied) return;   /* not ours, or in force */
    kz_tick_sites_set(vm_base, hz);   /* every copy, or the frame after a menu, flush or reset jumps the cap */
    const float f = 1.0f / (float)hz; memcpy(&v, &f, 4); v = __builtin_bswap32(v);
    memcpy(vm_base + p + 0x54, &v, 4);
    /* +0x74 caps the ticks one frame may advance: the same span of game time
     * is hz/30 times as many ticks. */
    const uint32_t cap2 = cap30 * (uint32_t)hz / 30u;
    if (cap2) { uint32_t c = __builtin_bswap32(cap2); memcpy(vm_base + p + 0x74, &c, 4); }
    static int said;
    if (said++ < 8) fprintf(stderr, "[kz] game clock at %d Hz (clock object 0x%08X, tick cap %u -> %u)\n",
                            hz, p, cap30, cap2);
    applied = hz;
}

/* Quitting: the window closed, or Quit Game in the PC screen. The game
 * itself never exits (a console title), so the process ends here: the save
 * operations in progress finish first (a half-written save is one the game
 * may refuse), the logs are flushed, and nothing else is torn down. */
extern "C" int cellSaveData_quiesce(unsigned max_ms);
void kz_native_report_all(void);   /* native_ppu/native_ppu.cpp */
void kz_user_handler_stats(unsigned* calls, unsigned* waits, unsigned* deferred, unsigned* late, unsigned* max_us);   /* native_ppu/psgl_label_wait.cpp */
/* PS3RECOMP_VK_VALIDATION's counts per message ID (patch 2064), before an _exit. */
extern "C" void kz_validation_summary(void)
{
#if defined(PS3RECOMP_RSX_VULKAN)
    rsx_vulkan_validation_summary();
#endif
}
/* why goes to the log; code is the exit code: 0 for a quit, KZ_EXIT_GPU_LOST for a lost GPU (kz_gpu_lost). */
static void kz_quit_code(const char* why, int code)
{
    static volatile int once;
    if (__atomic_exchange_n(&once, 1, __ATOMIC_ACQ_REL)) return;
    fprintf(stderr, "[kz] quitting (%s)\n", why);
    kz_native_report_all();   /* KZ_NATIVE_VERIFY: the final counts (native_ppu.cpp) */
    kz_validation_summary();   /* _exit below skips the backend's atexit */
    if (!cellSaveData_quiesce(5000)) fprintf(stderr, "[kz] a save was still being written after 5 s\n");
#if defined(__has_feature)
#if __has_feature(address_sanitizer)
    /* KZ_ASAN builds: _exit skips LeakSanitizer's check at exit, so run it here */
    __lsan_do_recoverable_leak_check();
#endif
#endif
    /* an instrumented build (KZ_PGO_GEN): _exit skips the profile runtime's atexit writer (pgo_write.h) */
    if (kz_pgo_write()) fprintf(stderr, "[kz-pgo] profile written at quit\n");
    fflush(NULL);
    _exit(code);
}
extern "C" void kz_quit(const char* why) { kz_quit_code(why, 0); }

#if defined(PS3RECOMP_RSX_VULKAN)
/* The GPU was lost (#129: AMD cards on Windows, the game closing a few seconds into level 1). ps3recomp's Vulkan
 * backend (patch 2085) has logged "device lost in <call>" and the render breadcrumbs, and calls this on the thread
 * that found it: nothing more can be drawn, so the game ends as a quit does (the saves being written finish, the
 * logs are flushed) but with KZ_EXIT_GPU_LOST, whose text tools/release/launch.py and recomplauncher.json give the
 * player. KZ_CRASH_TEST=gpu-lost (main) tries this path on a working GPU. */
extern "C" void rsx_vulkan_set_device_lost_hook(void (*hook)(void));
/* The window closed while the frame loop is stalled (a hang): ps3recomp's window has a thread of its own (patch
 * 2090), which sees the close and, when the frame loop has not quit 2 s later, calls this. The game ends as a quit
 * does. Before, only the stalled loop read the window's events, and on Windows the game could not be closed. */
extern "C" void rsx_vulkan_set_quit_hook(void (*hook)(const char* why));
static void kz_gpu_lost(void)
{
    fprintf(stderr, "[kz] GPU lost: The graphics driver stopped responding (the GPU was lost): update the graphics "
                    "driver, and attach the support package to a bug report.\n");
    kz_quit_code("the GPU was lost", KZ_EXIT_GPU_LOST);
}
#endif

/* SIGTERM, SIGINT (Ctrl+C in the terminal) and SIGHUP quit as closing the
 * window does; the frame clock does the quitting, outside the handler. A
 * second signal ends the process at once (Ctrl+C twice), without the quit's
 * flushes: only write and _exit are safe in a handler. */
static volatile sig_atomic_t s_quit_signal;
static void on_quit_signal(int sig)
{
#ifndef _WIN32
    if (s_quit_signal) {
        static const char m[] = "[kz] quitting (second signal, at once)\n";
        if (write(2, m, sizeof m - 1) < 0) {}
        _exit(128 + sig);
    }
#endif
    s_quit_signal = 1;
}

#ifndef _WIN32
/* The frame clock reads s_quit_signal once a pass. A frame clock stuck in a
 * present or a fence wait (a GPU that stopped answering) never gets there, and
 * SIGTERM then did nothing: only SIGKILL ended the game, with no log flush and
 * no wait for a save being written. This thread gives the frame clock 2 s (it
 * normally takes the quit within one 0.1 ms pass), then quits from here. */
static DWORD WINAPI quit_watch(LPVOID)
{
    ps3_thread_name("quit watch");
    while (!s_quit_signal) Sleep(50);
    Sleep(2000);
    fprintf(stderr, "[kz] the frame loop did not take the quit signal in 2 s\n");
    kz_quit("signal, frame loop stalled");
    return 0;
}
#endif

/* The window minimized (or hidden)? SDL2's flags of the backend's window, the first SDL window there is (SDL2 comes
 * through ps3recomp; looked up at run time, sys_info.c). For the hang watchdog: a minimized window is not a hung
 * game. Asked from this thread, which made the window and pumps its events. */
static int kz_window_minimized(void)
{
    static void* (*from_id)(uint32_t) = (void* (*)(uint32_t))kz_sdl_fn("SDL_GetWindowFromID");
    static uint32_t (*flags)(void*) = (uint32_t (*)(void*))kz_sdl_fn("SDL_GetWindowFlags");
    if (!from_id || !flags) return 0;
    void* w = nullptr;
    for (uint32_t id = 1; id <= 8 && !w; id++) w = from_id(id);
    return w && (flags(w) & (0x40u | 0x08u)) != 0;   /* SDL_WINDOW_MINIMIZED, SDL_WINDOW_HIDDEN */
}

static DWORD WINAPI frame_clock(LPVOID)
{
    ps3_thread_name("frame clock");   /* vblanks, flips, the FIFO drain and the presents */
    const char* title = getenv("PS3_TITLE");
    if (!title || !*title) title = "ps3recomp";

    int rsx_ok = (rsx_backend_init(WINDOW_WIDTH, WINDOW_HEIGHT, title) == 0);
    fprintf(stderr, "[rsx] %s backend init %s\n", RSX_BACKEND_NAME,
            rsx_ok ? "OK -- window open" : "FAILED");
    if (rsx_ok) kz_sys_log_displays();   /* [kz-sys] display: the session header's monitors, now that SDL's video runs */
#if defined(PS3RECOMP_RSX_VULKAN)
    /* No Vulkan while a window was asked for (PS3RECOMP_VK_WINDOW, launch.py sets it): the game would run on with
     * nothing on screen and the player would see nothing at all (#131). Say so and stop with KZ_EXIT_NO_VULKAN, whose
     * line tools/release/launch.py shows. Headless runs (the build's data step) go on: they need no window. */
    const char* want_window = getenv("PS3RECOMP_VK_WINDOW");
    if (!rsx_ok && want_window && want_window[0] && want_window[0] != '0') {
        fprintf(stderr, "[kz] Vulkan check: The game could not start Vulkan on this PC (see the lines above). Install "
                        "or update your graphics card's driver.\n");
        fflush(NULL);
        _exit(KZ_EXIT_NO_VULKAN);
    }
#endif

    /* KZ_VBLANK_HZ: the emulated vblank rate (default 59.94, the PS3's: two
     * vblanks are then one tick of the game's 30 Hz clock, so a frame that fits
     * is shown every 33.4 ms exactly).
     * The guest flips on a vblank, so its frame rate is this divided by a
     * whole number of ticks per frame. At the 30 limit KZ_FLIP_LOCK30 replaces
     * it with 60.000 Hz, two ticks per game frame exactly (flip_lock30.h). */
    if (g_kz_flip_hz < 0) { const char* hz_env = getenv("KZ_VBLANK_HZ");
                            g_kz_flip_hz = hz_env && atof(hz_env) > 0 ? atof(hz_env) : 59.94; }
    uint64_t tick_us = (uint64_t)(1e6 / g_kz_flip_hz);
    double tick_hz = g_kz_flip_hz;
    auto now_us = [] { return (uint64_t)std::chrono::duration_cast<std::chrono::microseconds>(
                           std::chrono::steady_clock::now().time_since_epoch()).count(); };
    uint64_t next_tick = now_us();
    /* KZ_FLIP_PHASE_US=<us> (experimental, default 0 = off): at the 60 limit the flips are shown on the game clock's
     * own 60 Hz ticks, placed about <us> after the flips arrive (flip_phase.h, 2500 measured), instead of on the
     * 59.94 cadence: less input latency, less even pacing. */
    static const double phase_margin = getenv("KZ_FLIP_PHASE_US") ? atof(getenv("KZ_FLIP_PHASE_US")) : 0.0;
    static kz_flip_phase phase;
    int phase_on = 0;
    double flip_seen = g_kz_flip_hz;   /* the cadence asked for, which the phase lock overrides */
    /* KZ_FLIP_LATE (default 1, 0 = wait for the next tick as before): at the 60 limit a flip that missed its tick is
     * shown at once and the ticks go on from there (flip_late.h). */
    static const int late_mode = getenv("KZ_FLIP_LATE") ? atoi(getenv("KZ_FLIP_LATE")) : 1;
    static kz_flip_late late;
    /* KZ_FLIP_LOCK30 (default 1, 0 = the KZ_VBLANK_HZ cadence as before): at the 30 limit the cadence is twice the
     * game clock, 60.000 Hz with no drift, its phase set off the flips' edges (flip_lock30.h). */
    static const int lock30_mode = getenv("KZ_FLIP_LOCK30") ? atoi(getenv("KZ_FLIP_LOCK30")) : 1;
    static kz_flip_lock30 lock30;
    int lock30_on = 0;

    /* KZ_RSX_POLL_US: how often the FIFO drains between vblank ticks
     * (default 100). Every fence the game waits on -- a label a job or the
     * PPU spins on -- costs up to one period. The real RSX writes them in microseconds. */
    const char* poll_env = getenv("KZ_RSX_POLL_US");
    const unsigned poll_us = poll_env ? (unsigned)atoi(poll_env) : 100u;
    /* KZ_FRAME_CLOCK_WAIT (default 1 on Windows, 0 on Linux; 0 or 1 overrides): while the next tick is over 2.5 ms away
     * the pause waits up to 1 ms on the FIFO walker's kick event (cellGcm_fifo_kick_wait: set by a dry fence poll, an
     * SPU put, a new segment, and a PPU put store under upstream's PS3RECOMP_GCM_PPU_PUT_KICK=1) instead of the poll
     * above. On Windows that poll is Sleep(0), which kept the thread at about 99 % of a core (OT4, 2026-12-22); with
     * the wait, 36 % at 60 fps with the same fps and p99 (2026-12-23). frame_clock_wait.h holds the default. */
#ifdef _WIN32
    static const int clock_wait = kz_frame_clock_wait_on(getenv("KZ_FRAME_CLOCK_WAIT"), 1);
#else
    static const int clock_wait = kz_frame_clock_wait_on(getenv("KZ_FRAME_CLOCK_WAIT"), 0);
#endif
    if (clock_wait) fprintf(stderr, "[kz] frame clock waits on the FIFO kick event between ticks (KZ_FRAME_CLOCK_WAIT=0 polls)\n");
    for (;;) {
        if (clock_wait && (long long)(next_tick - now_us()) > 2500) cellGcm_fifo_kick_wait(1);
        else {
#ifdef _WIN32
        Sleep(poll_us / 1000u);
#else
        usleep(poll_us);
#endif
        }
        uint64_t now_t = now_us();
        ULONGLONG now = now_t / 1000;   /* ms, for the stats line */
        kz_tick_rate();
        /* the hang watchdog (crash_report.c): this loop ran, and whether the window is minimized */
        { static ULONGLONG next_tick_note;
          if (now >= next_tick_note) { next_tick_note = now + 100; kz_hang_tick(kz_window_minimized()); kz_players_sync(); } }
        kz_crash_test_hang_point();   /* KZ_CRASH_TEST=hang: this loop stops here for good */
        if (g_kz_flip_hz != flip_seen && g_kz_flip_hz > 0) { flip_seen = tick_hz = g_kz_flip_hz; tick_us = (uint64_t)(1e6 / tick_hz); next_tick = now_t; phase_on = 0; lock30_on = 0; }
        { const int armed = kz_flip_lock30_armed(lock30_mode, g_kz_tick_hz, flip_seen);
          if (lock30_on && !armed) { tick_hz = flip_seen; tick_us = (uint64_t)(1e6 / tick_hz); next_tick = now_t; lock30_on = 0; }
          if (!lock30_on && armed) {
              kz_flip_lock30_start(&lock30, g_kz_tick_hz, now_t);
              tick_hz = 2.0 * g_kz_tick_hz; next_tick = now_t; lock30_on = 1;
              static int said;
              if (!said++) fprintf(stderr, "[kz] flips at 30 fps follow the game clock, 60.000 Hz (KZ_FLIP_LOCK30=0: %g Hz)\n", flip_seen);
          } }
        /* the phase lock: the game clock between 30 and 100 Hz (the 60 limit) */
        const int lock_hz = phase_margin > 0 && g_kz_tick_hz > 30 && g_kz_tick_hz < 100 ? g_kz_tick_hz : 0;
        if (phase_on && (double)lock_hz != tick_hz) { tick_hz = flip_seen; tick_us = (uint64_t)(1e6 / tick_hz); next_tick = now_t; phase_on = 0; }
        if (!phase_on && lock_hz) {
            tick_hz = lock_hz;
            kz_flip_phase_start(&phase, tick_hz, phase_margin, (double)now_t);
            next_tick = now_t;
            phase_on = 1;
            static int said;
            if (said++ < 4) fprintf(stderr, "[kz] flips follow the %d Hz game clock, %.0f us after they arrive (KZ_FLIP_PHASE_US)\n", lock_hz, phase_margin);
        }

        int fired = 0;
        /* One guest flip per refresh: the drain stops at each flip word, and
         * draining again before the next tick would let the title run as fast
         * as the host can decode (thousands of flips a second on KZ1 HD's
         * title screen, where the real RSX holds the flip until vblank). */
        static int flipped_this_tick = 0;
        if ((long long)(now_t - next_tick) >= 0) flipped_this_tick = 0;
        /* KZ_GUEST_VBLANK_HZ: the vblank interrupts the game itself sees, apart
         * from the rate flips are shown at (KZ_VBLANK_HZ). PSGL's flip wait
         * counts them; no game logic does (pc_rates.h). Default: the same as
         * KZ_VBLANK_HZ. */
        { static uint64_t gv_us = 1, next_gv; static double gv_hz = -2;
          if (g_kz_guest_vblank_hz < 0) { const char* e = getenv("KZ_GUEST_VBLANK_HZ"); g_kz_guest_vblank_hz = e && atof(e) > 0 ? atof(e) : 0; }
          if (gv_hz != g_kz_guest_vblank_hz) { gv_hz = g_kz_guest_vblank_hz;
                            gv_us = gv_hz > 0 ? (uint64_t)(1e6 / gv_hz) : 0; next_gv = now_t; }
          if (gv_us) { int n = 0;
                       while ((long long)(now_t - next_gv) >= 0 && n++ < 8) { cellGcmTickVBlank(); next_gv += gv_us; }
                       if (n >= 8) next_gv = now_t + gv_us; } }
        const int s_own_vblank = g_kz_guest_vblank_hz > 0;
        while ((long long)(now_t - next_tick) >= 0 && fired < 240) {
            if (!s_own_vblank) cellGcmTickVBlank();
            cellGcmTickFlip();
            /* Present a pending flip BEFORE draining any further. The flip
             * fires at a get==put frame boundary on the guest thread, so the
             * batch held right now is exactly the completed frame; presenting
             * after the drain races the guest's next-frame writes and shows a
             * mixed one. */
            int presented = 0;
            if (rsx_ok && cellGcm_take_flip_pending()) {
                present_guest_frame();
                presented = 1;
            }
            kz_flip_late_tick(&late, presented);
            /* Drain the FIFO every tick. This is what writes the RSX sync-fence
             * labels the game's per-frame logic blocks on, so it has to keep
             * advancing at 60 Hz even while present() throttles. */
            if (rsx_ok && !flipped_this_tick) {
                unsigned before = cellGcm_flip_request_count();
                cellGcm_rsx_process_fifo();
                flipped_this_tick = cellGcm_flip_request_count() != before;
            }
            if (phase_on) { kz_flip_phase_tick(&phase, presented); next_tick = (uint64_t)phase.next; }
            else if (lock30_on) { kz_flip_lock30_tick(&lock30, presented); next_tick = kz_flip_lock30_next(&lock30); }
            else next_tick += tick_us;
            fired++;
        }
        if (fired >= 240) { next_tick = now_t; phase_on = 0; lock30_on = 0; }   /* fell too far behind -- resync */

        /* KZ_STATS=1: one line every 2 s with the flips the guest asked for. */
        static int stats = -1;
        if (stats < 0) stats = getenv("KZ_STATS") != nullptr;
        static ULONGLONG next_stats = 0;
        /* PS3_TRACE="0,..." and KZ_PROF="0,...": start recording once gameplay is on screen, which
         * here means 10 s in a row at 17-32 guest flips a second, Level 1 now (loading
         * screens and menus run at the vblank rate). */
        { static ULONGLONG next_check; static unsigned last_flips; static int steady;
          if (now >= next_check) {
              const unsigned f = cellGcm_flip_request_count(), d = f - last_flips;
              last_flips = f; next_check = now + 2000;
              steady = (d >= 34 && d <= 64) ? steady + 1 : 0;
              if (steady == 5) { ps3_trace_arm(); kz_prof_arm(); }
          } }
        /* KZ_MEMSNAP=<dir> (reverse engineering): when <dir>/req appears, guest RAM
         * (0x0-0x10000000 and 0x40000000-0x50000000) goes to <dir>/snap<n>.bin. */
        { static const char* snap = getenv("KZ_MEMSNAP"); static int n;
          if (snap) {
              std::string req = std::string(snap) + "/req";
              if (FILE* r = fopen(req.c_str(), "rb")) {
                  fclose(r); remove(req.c_str());
                  std::string out = std::string(snap) + "/snap" + std::to_string(n++) + ".bin";
                  if (FILE* f = fopen(out.c_str(), "wb")) {
                      fwrite(vm_base, 1, 0x10000000, f); fwrite(vm_base + 0x40000000u, 1, 0x10000000, f); fclose(f);
                  }
                  fprintf(stderr, "[kz] memsnap %s\n", out.c_str());
              }
          } }
        kz_view_update();   /* pcoptions.cpp: the cameras follow the window's aspect */
        kz_trophies_pump();   /* trophies.cpp: the unlocks since the last frame */
        /* KZ_DEBUG_GOD=1 (testing; debug_god.h): the game's own God mode, every frame */
        { static const int god = debug_god_on(getenv("KZ_DEBUG_GOD"));
          if (god) if (const uint32_t f = debug_god_flag(vm_read32(DEBUG_GOD_SETTINGS))) vm_write8(f, 1); }
        /* KZ_POKE=<file> (reverse engineering), re-read every second:
         *   <hex addr> <hex u32>   written into guest RAM every frame
         *   rw|ww <hex addr> <hex len>   move the runtime's dynamic read/write watch
         *   wv <hex value> <hex n>   log the next n stores of that value, with guest stacks
         *   capture   the next frames' passes, as F12 (rsx_draw_engine.c)
         *   cam   find the camera blocks (near, far, fov, aspect 16:9) and log them
         *   xhair <size>, hudsize <size>   the crosshair's or the HUD's size for now (not saved) */
        { static const char* pk = getenv("KZ_POKE"); static ULONGLONG next_pk;
          static std::vector<std::pair<uint32_t, uint32_t>> pokes;
          if (pk) {
              if (now >= next_pk) {
                  next_pk = now + 1000; pokes.clear();
                  if (FILE* f = fopen(pk, "rb")) { char w[16]; unsigned a, v; float fv;
                      while (fscanf(f, "%15s", w) == 1) {
                          if (!strcmp(w, "capture")) {   /* as F12: the next frames' passes (and RenderDoc's) */
#if defined(PS3RECOMP_RSX_VULKAN)
                              rsx_vulkan_capture_request();
#else
                              extern volatile int g_rsx_capture_request;
                              g_rsx_capture_request = 1;
#endif
                          } else if (!strcmp(w, "cam")) {
                              for (uint32_t x = 0x40000000u; x < 0x50000000u; x += 4) {
                                  uint32_t t; memcpy(&t, vm_base + x, 4);
                                  if (t != 0x3A8EE33Fu) continue;   /* 0x3FE38E3A byte-swapped */
                                  float nf[3]; for (int k = 0; k < 3; k++) { uint32_t u; memcpy(&u, vm_base + x - 12 + 4 * k, 4); u = __builtin_bswap32(u); memcpy(&nf[k], &u, 4); }
                                  fprintf(stderr, "[kz-cam] aspect at 0x%08X near %g far %g fov %g\n", x, nf[0], nf[1], nf[2]);
                              }
                          } else if ((!strcmp(w, "xhair") || !strcmp(w, "hudsize")) && fscanf(f, "%f", &fv) == 1) {
                              if (w[0] == 'x') { if (kz_view.crosshair_size != fv) fprintf(stderr, "[kz-poke] crosshair size %g\n", fv); kz_view.crosshair_size = fv; }
                              else { if (kz_view.hud_scale != fv) fprintf(stderr, "[kz-poke] HUD size %g\n", fv); kz_view.hud_scale = fv; }
                          } else if (!strcmp(w, "wv") && fscanf(f, "%x %x", &a, &v) == 2) {
                              /* the next <v> stores of the value <a>, with their guest stacks */
                              g_barrier_sync_watch = 0x100; g_st_span = 0; g_wval_dyn = a; g_wval_dyn_n = v;
                          } else if ((!strcmp(w, "rw") || !strcmp(w, "ww")) && fscanf(f, "%x %x", &a, &v) == 2) {
                              /* out-of-line loads (and stores, through the sync-watch arm) from now on */
                              if (w[0] == 'r') { vm_inline_ok = 0; g_ld_span = 0; g_rwatch_dyn_lo = a; g_rwatch_dyn_len = v; }
                              else { g_barrier_sync_watch = 0x100; g_st_span = 0; g_wwatch_dyn_lo = a; g_wwatch_dyn_len = v; }
                          } else if (sscanf(w, "%x", &a) == 1 && fscanf(f, "%x", &v) == 1) pokes.push_back({a, v});
                      }
                      fclose(f); }
              }
              for (auto& [a, v] : pokes) { const uint32_t b = __builtin_bswap32(v); memcpy(vm_base + a, &b, 4); }
          } }
        if (stats && now >= next_stats) {
            /* ticks: the game clock's tick counter (clock object +0x6C), to see game time against real time */
            uint32_t ticks = 0;
            { uint32_t p; memcpy(&p, vm_base + 0x828734u, 4); p = __builtin_bswap32(p);
              if (p && p < 0xF0000000u) { memcpy(&ticks, vm_base + p + 0x6C, 4); ticks = __builtin_bswap32(ticks); } }
            /* skin, since the start (native/skin_sync.h): frames that started with last frame's jm_gfx jobs left
             * (busy), with skinning jobs among them (late), and simulated before those finished (stale); the time
             * waited and the longest wait */
            static const kz_skin_stats none{};
            const kz_skin_stats* sk = kz_skin_stats_get ? kz_skin_stats_get() : &none;
            /* uh: the GCM user handler's calls, fence waits, frames it left to the render thread, PSGL waits that wrote after
             * 20 ms (psgl_label_wait.cpp); uhmax: its longest wait in these 2 s */
            unsigned uh_c, uh_w, uh_d, uh_l, uh_max;
            kz_user_handler_stats(&uh_c, &uh_w, &uh_d, &uh_l, &uh_max);
            /* heap= is the host's allocator (heap_bytes.h); the game's own heap, rumble slots and level name
             * (guest_heap.h) go at the end, level= last, so the parsers of the fields before keep working */
            kz_guest_stats gst;
            kz_guest_stats_read([](void*, uint32_t a) { uint32_t v; memcpy(&v, vm_base + a, 4); return __builtin_bswap32(v); },
                                nullptr, &gst);
            fprintf(stderr, "[kz-stats] t=%llus flips=%u queued=%d gap=%ums heap=%zuMB ticks=%u uh=%u/%u/%u/%u uhmax=%.1fms skin busy=%lu late=%lu stale=%lu wait=%llums maxwait=%uus gheap=%.1fMiB gtop=%.1fMiB rumble=%u/%u level=%s\n",
                    (unsigned long long)(now / 1000),
                    cellGcm_flip_request_count(),
                    (int)(cellGcm_flip_written_count() - cellGcm_flip_request_count()),
                    s_present_gap_max_us / 1000, kz_heap_bytes() >> 20, ticks, uh_c, uh_w, uh_d, uh_l, uh_max / 1e3,
                    sk->busy, sk->late, sk->stale, (unsigned long long)(sk->wait_us_total / 1000), sk->wait_us_max,
                    gst.in_use / 1048576.0, gst.top / 1048576.0, gst.rumble_count, gst.rumble_cap, gst.level);
            s_present_gap_max_us = 0; s_present_n = 0;
            next_stats = now + 2000;
        }

        /* Drain at the outer cadence too, not only on the 16 ms tick: titles
         * fence every render pass on a label the drain writes, and one wave of
         * those at 16 ms apiece paces the guest into single-figure frame rates.
         * The real RSX writes them in microseconds. */
        if (rsx_ok) {
            /* A flip is presented on the next vblank tick, as the RSX shows it:
             * presenting it the moment the drain reached it made the frame
             * interval wander between 27 and 41 ms at a steady 30 fps. */
            if (!flipped_this_tick) {
                unsigned before = cellGcm_flip_request_count();
                cellGcm_rsx_process_fifo();
                flipped_this_tick = cellGcm_flip_request_count() != before;
                if (flipped_this_tick && phase_on) { kz_flip_phase_reach(&phase, (double)now_us(), 0);
                                                     next_tick = (uint64_t)phase.next; }
                if (flipped_this_tick && lock30_on) {
                    kz_flip_lock30_reach(&lock30, now_us());
                    next_tick = kz_flip_lock30_next(&lock30);
                    /* the moves since the cadence started at 30 (flip_lock30.h): one, then none while the game holds 30 */
                    static ULONGLONG next_say; static unsigned long long said_n;
                    if (now >= next_say && lock30.anchors && lock30.anchors != said_n) {
                        fprintf(stderr, "[kz] flip cadence moves at 30 fps: %llu\n", lock30.anchors);
                        said_n = lock30.anchors; next_say = now + 10000;
                    }
                }
            }
            /* A flip reached after a tick that showed nothing (here or in that tick's own drain) missed its tick: at
             * the 60 limit it is shown by a tick fired on the next pass, not a whole tick later (flip_late.h). */
            if (flipped_this_tick &&
                kz_flip_late_reach(&late, kz_flip_late_armed(late_mode, phase_on, s_own_vblank, g_kz_tick_hz, tick_hz))) {
                next_tick = now_us();
                static int said;
                if (!said++) fprintf(stderr, "[kz] a flip that missed its tick is shown at once (KZ_FLIP_LATE=0 waits for the next tick)\n");
                static ULONGLONG next_say; static unsigned long long said_n;
                if (now >= next_say && late.late != said_n) {
                    if (next_say) fprintf(stderr, "[kz] flips shown at once after missing their tick: %llu\n", late.late);
                    said_n = late.late; next_say = now + 60000;
                }
            }

            if (rsx_backend_pump() != 0) kz_quit("window closed");
            if (s_quit_signal) kz_quit("signal");
            /* Before the first flip present once a vblank tick, so the window
             * is not blank during boot. Presenting on every 0.1 ms pass made
             * about 5,000 presents a second (the mailbox mode does not wait),
             * a CPU core and the GPU busy for nothing while the game loads. */
            if (fired && cellGcm_flip_request_count() == 0) rsx_backend_present();
        }
    }
    return 0;
}

/* ---------------------------------------------------------------------------
 * VFS root
 * -----------------------------------------------------------------------*/
/* Derive the directory holding PS3_GAME from the EBOOT path
 * <root>/PS3_GAME/USRDIR/EBOOT.elf -> <root>. $PS3_VFS_ROOT overrides. */
static char s_vfs_root[1024];

static void derive_vfs_root(const char* eboot)
{
    const char* env = getenv("PS3_VFS_ROOT");
    if (env && *env) { ppu_vfs_root = env; return; }

    strncpy(s_vfs_root, eboot, sizeof s_vfs_root - 1);
    for (char* p = s_vfs_root; *p; p++) if (*p == '\\') *p = '/';
    /* strip EBOOT.elf, USRDIR and PS3_GAME */
    for (int i = 0; i < 3; i++) { char* s = strrchr(s_vfs_root, '/'); if (s) *s = 0; }
    if (!s_vfs_root[0]) strcpy(s_vfs_root, ".");
    ppu_vfs_root = s_vfs_root;
}

/* Since 0.9.0 the runtime opens no encrypted file (patch 4023): the game reads the data_ps3.psarc the player's RPCS3
 * made. The EDAT cache folder, its $PS3_EDAT_CACHE and the KZ_PREPARE_DATA step went with the decryption; the name is
 * kept for the Windows cache folder below (tools/tests/test_vk_disk_cache.sh). */
static void set_edat_cache()
{
#ifdef _WIN32
    /* Windows sets no HOME: the Vulkan shader and pipeline caches (patches 2010, 2099) go beside edat-cache, in the
     * port's folder (work/vk-cache), which the uninstaller removes. $PS3RECOMP_VK_CACHE wins; Linux keeps
     * ~/.cache/ps3recomp-vk. */
    setenv("PS3RECOMP_VK_CACHE", (std::string(ppu_vfs_root) + "/../vk-cache").c_str(), 0);
#endif
}

/* The install's prepare mode. KZ_KLIC_PIPE=<n> (default unset: a normal run) is set only by the install's data step
 * (tools/kzbuild.py data), which starts the game once to prepare a disc package's data archive: <n> is the write end
 * of a pipe that step made (a file descriptor on Linux, a HANDLE on Windows). When the game passes the key of its
 * data_ps3.psarc.edat to sceNpDrmIsAvailable2 (patch 4024's hook), the key goes into that pipe, to the step that
 * started this process, which hands it to the player's own RPCS3 to decrypt the archive; then the game stops. The key
 * is written to no file and no log, and a value that is not a pipe (a log file, the console) is refused. The pipe is
 * whatever the process that set the variable passed: the install step, or any program of the same user that sets it
 * (KZ_BIN in the tests). Parsing, the check and the record: klic_pipe.h. */
static intptr_t s_klic_pipe = -1;

static void kz_klic_hook(const char* path, const uint8_t klic[16])
{
    const int r = kz_klic_on_key(s_klic_pipe, path, klic);
    if (r > 0) return;   /* another file's key: not sent */
    fprintf(stderr, r == 0 ? "[kz] prepare: the data archive's key went to the install step\n"
                           : "[kz] prepare: the data archive's key could not be written to the install step\n");
    fflush(stdout); fflush(stderr);
    _exit(r == 0 ? 0 : KZ_EXIT_NO_DATA_KEY);   /* the game's threads are mid-boot: no destructors, no saves */
}

/* ---------------------------------------------------------------------------
 * Guest VM
 * -----------------------------------------------------------------------*/
#ifdef _WIN32
/* Demand-paging for the flat VM: reserve the whole 4 GB guest space, which
 * costs no commit, and commit each 64 KB page on first access. Every 32-bit
 * guest offset is then valid, so a garbage guest pointer reads zero instead of
 * killing the process. Faults outside the arena fall through untouched. */
static LONG WINAPI vm_commit_veh(EXCEPTION_POINTERS* ep)
{
    if (ep->ExceptionRecord->ExceptionCode == EXCEPTION_ACCESS_VIOLATION) {
        ULONG_PTR fault = ep->ExceptionRecord->ExceptionInformation[1];
        uintptr_t base  = (uintptr_t)vm_base;
        if (vm_base && fault >= base && fault < base + VM_SIZE) {
            void* page = (void*)(fault & ~(uintptr_t)0xFFFF);
            if (VirtualAlloc(page, 0x10000, MEM_COMMIT, PAGE_READWRITE))
                return EXCEPTION_CONTINUE_EXECUTION;
        }
    }
    return EXCEPTION_CONTINUE_SEARCH;
}
#endif

static bool alloc_guest_vm(void)
{
#ifdef _WIN32
    AddVectoredExceptionHandler(1, vm_commit_veh);
    vm_base = (uint8_t*)VirtualAlloc(NULL, VM_SIZE, MEM_RESERVE, PAGE_READWRITE);
    ppu_vm_size = 0;              /* the whole space is backed; no OOB guard needed */
#else
    /* No vectored exception handlers off Windows, so the arena is committed up
     * front and lazily backed by the OS: only pages the title touches cost
     * anything. It stops below the 0xE0000000 mark, so ppu_vm_size arms the
     * loader's bounds check for what is left. mmap rather than calloc: glibc's
     * calloc returns the mapping plus a 16-byte header, and vm_commit's
     * mprotect then fails on every guest page (sys_memory_allocate -> ENOMEM). */
    void* m = mmap(NULL, 0xE0000000u, PROT_READ | PROT_WRITE,
                   MAP_PRIVATE | MAP_ANONYMOUS | MAP_NORESERVE, -1, 0);
    vm_base = m == MAP_FAILED ? nullptr : (uint8_t*)m;
    ppu_vm_size = 0xE0000000u;
#endif
    return vm_base != nullptr;
}

/* ---------------------------------------------------------------------------
 * Main
 * -----------------------------------------------------------------------*/
static void harness_guest_caller(uint32_t opd, uint64_t a0, uint64_t a1,
                                 uint64_t a2, uint64_t a3, uint64_t a4,
                                 uint64_t a5, uint64_t a6, uint64_t a7)
{
    ppu_guest_call(opd, a0, a1, a2, a3, a4, a5, a6, a7);
}

extern "C" void kz_prof_start(void);
extern "C" void kz_perf_init(void);

/* KZ_PGO_DUMP=<seconds> (default unset): an instrumented build (KZ_PGO_GEN) writes its profile
 * then (LLVM_PROFILE_FILE names it), for a run that is killed rather than quit. A run that quits
 * (kz_quit) writes it again at the end, with every count (pgo_write.h). */
static void kz_pgo_dump_start(void)
{
    const char* e = getenv("KZ_PGO_DUMP");
    if (!e || !__llvm_profile_write_file) return;
    const int secs = atoi(e);
    std::thread([secs] {
        std::this_thread::sleep_for(std::chrono::seconds(secs));
        if (kz_pgo_write()) fprintf(stderr, "[kz-pgo] profile written\n");
    }).detach();
}

#ifdef _WIN32
/* Where the log goes on Windows. Started from a shell (or Wine from one) it
 * stays on stderr; started without one (Explorer, Steam, Proton, which drops
 * it) it goes to kz1hd.log beside the exe, rewritten every run. KZ_CONSOLE=1
 * opens a console window for it instead, KZ_LOG=<file> names the file. */
static void kz_log_setup(void)
{
    const char* path = getenv("KZ_LOG");
    if (getenv("KZ_CONSOLE") && AllocConsole()) {
        freopen("CONOUT$", "w", stdout);
        freopen("CONOUT$", "w", stderr);
        return;
    }
    HANDLE h = GetStdHandle(STD_ERROR_HANDLE);
    if (!path && h && h != INVALID_HANDLE_VALUE && GetFileType(h) != FILE_TYPE_UNKNOWN) return;
    char file[MAX_PATH];
    if (!path) {
        DWORD n = GetModuleFileNameA(NULL, file, MAX_PATH);
        char* slash = strrchr(file, '\\');
        if (!n || n >= MAX_PATH || !slash || (size_t)(slash - file) + sizeof "\\kz1hd.log" > MAX_PATH) return;
        strcpy(slash, "\\kz1hd.log");
        path = file;
    }
    /* Both streams appending to one file: a GUI process starts without valid
     * stdout and stderr streams, which a dup2 of the descriptors leaves so. */
    FILE* f = fopen(path, "w");
    if (!f) return;
    fclose(f);
    if (freopen(path, "a", stdout)) setvbuf(stdout, NULL, _IONBF, 0);
    if (freopen(path, "a", stderr)) setvbuf(stderr, NULL, _IONBF, 0);
}
#endif

/* Is argv[1] the EBOOT.elf this build was lifted from? eboot_id.h (tools/kzbuild.py lift) names its size and SHA-256;
 * a lift older than 0.6.0 has none, and the check is skipped. On a mismatch: a log line with both hashes' first 16
 * digits and what to do, and KZ_EXIT_EBOOT (kz_exit.h), which tools/release/launch.py turns into a rebuild offer.
 * KZ_EBOOT_CHECK=0 skips it (default: on). A file it cannot read is left to ppu_load_elf, which says so. */
static int kz_eboot_verify(const char* path)
{
    const char* off = getenv("KZ_EBOOT_CHECK");
    if (off && strcmp(off, "0") == 0) {
        fprintf(stderr, "[kz] EBOOT check: skipped (KZ_EBOOT_CHECK=0)\n");
        return 0;
    }
#ifdef KZ_EBOOT_SHA256
    const auto t0 = std::chrono::steady_clock::now();
    long long size = -1;
    char got[65];
    const int r = kz_eboot_check(path, KZ_EBOOT_SHA256, KZ_EBOOT_SIZE, &size, got);
    const double ms = std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t0).count();
    if (r == KZ_EBOOT_EQUAL) {
        fprintf(stderr, "[kz] EBOOT ok (%.0f ms)\n", ms);
        return 0;
    }
    if (r == KZ_EBOOT_UNREADABLE) {
        fprintf(stderr, "[kz] EBOOT check: cannot read %s\n", path);
        return 0;
    }
    std::string dir(path);
    const size_t cut = dir.find_last_of("/\\");
    dir = cut == std::string::npos ? std::string(".") : dir.substr(0, cut);
    if (got[0])
        fprintf(stderr, "[kz] EBOOT check: built from %.16s, this one is %.16s\n", KZ_EBOOT_SHA256, got);
    else
        fprintf(stderr, "[kz] EBOOT check: built from %.16s (%lld bytes), this one has %lld bytes\n", KZ_EBOOT_SHA256,
                (long long)KZ_EBOOT_SIZE, size);
    fprintf(stderr, "[kz] EBOOT check: This build was made from another EBOOT.elf than the one in %s. Run 'Verify and "
                    "rebuild' (Windows) or ./project-vekta --prepare (Linux).\n", dir.c_str());
    return KZ_EXIT_EBOOT;
#else
    (void)path;
    fprintf(stderr, "[kz] EBOOT check: skipped (this lift has no eboot_id.h: lift again)\n");
    return 0;
#endif
}

int main(int argc, char** argv)
{
    /* kz_version.h (version.cmake): VERSION, the patch set and ps3recomp's
     * commit this exe was built from. --version prints it on stdout before
     * the log is set up, so it reaches the shell that asked. */
    if (argc == 2 && strcmp(argv[1], "--version") == 0) {
#ifdef _WIN32
        /* a GUI exe started from cmd or PowerShell has no stdout: write to
         * the console it was started from (a pipe or a file is kept) */
        HANDLE o = GetStdHandle(STD_OUTPUT_HANDLE);
        if ((!o || o == INVALID_HANDLE_VALUE || GetFileType(o) == FILE_TYPE_UNKNOWN) &&
            AttachConsole(ATTACH_PARENT_PROCESS))
            freopen("CONOUT$", "w", stdout);
#endif
        printf("%s\n", KZ_VERSION_LINE);
        return 0;
    }
    const int prepare = kz_klic_pipe_take(&s_klic_pipe);   /* klic_pipe.h */
#ifdef _WIN32
    kz_log_setup();
#endif
    fprintf(stderr, "[kz] %s\n", KZ_VERSION_LINE);   /* the first line of every log */
    if (prepare < 0) {
        fprintf(stderr, "[kz] prepare: KZ_KLIC_PIPE is not a pipe of the install step; nothing was sent\n");
        return KZ_EXIT_USAGE;
    }
    if (prepare) {
#ifndef _WIN32
        signal(SIGPIPE, SIG_IGN);              /* a closed reader: the write fails and the game exits 79 */
        prctl(PR_SET_DUMPABLE, 0, 0, 0, 0);    /* no core dump and no ptrace of the process holding the key */
#endif
        sceNp_set_drm_hook(kz_klic_hook);
        fprintf(stderr, "[kz] prepare: waiting for the game to pass the key of its data archive\n");
    }
    /* The crash reports (crash_report.c): the unhandled-exception filter before ppu_run's ps3_stdio_init, whose own
     * filter goes over this one and calls it between its flushes. */
    kz_crash_install(KZ_VERSION_LINE);
    kz_sys_log();           /* [kz-sys] os, cpu, cores, memory, env (before kz1hd_pc.ini adds its variables), started-by */
    kz_win_dpi_aware();     /* win_dpi.h: real pixels at Windows' 125 %, 150 %... */
    kz_pc_settings_env();   /* pcoptions.cpp: kz1hd_pc.ini */
    { char s[2048]; kz_pc_settings_line(s, sizeof s); kz_sys_log_line("settings", s); }
#if defined(PS3RECOMP_RSX_VULKAN)
    kz_sys_log_line("dlss", (rsx_vulkan_temporal_built() & 2) ? "yes" : "no");
#else
    kz_sys_log_line("dlss", "no");
#endif
    kz_crash_test_start();  /* KZ_CRASH_TEST=<kind> */
    /* The game steps its command buffer through 64 KB segments with its own
     * callback: the runtime's recycling of a title's ring would rewind it
     * mid-step (a frozen level load; cellGcmSys.c, GCM_RING_RECYCLE). */
    setenv("GCM_RING_RECYCLE", "0", 0);
    kz_pgo_dump_start();
    if (argc < 2) {
        printf("usage: %s <PPU ELF>\n", argv[0]);
        return 2;
    }
#ifdef __linux__
    /* KZ_PTRACER=1: any process may attach (gdb -p, eu-stack) despite ptrace_scope 1. */
    if (getenv("KZ_PTRACER")) prctl(PR_SET_PTRACER, PR_SET_PTRACER_ANY, 0, 0, 0);
#endif
    kz_prof_start();   /* KZ_PROF, prof.cpp */
    kz_perf_init();    /* KZ_PERF_EVERY, perf.cpp */

#ifdef _WIN32
#pragma comment(lib, "winmm.lib")
    /* 1 ms timer resolution. The default granularity is about 15.6 ms, which
     * inflates every shorter wait the title makes and throttles the whole
     * thing. POSIX timers are already fine-grained. */
    timeBeginPeriod(1);
    setvbuf(stdout, NULL, _IONBF, 0);   /* unbuffered: do not lose prints on a kill */
#endif

    printf("=== ps3recomp game runner ===\n");

    if (!alloc_guest_vm()) {
        fprintf(stderr, "ERROR: could not allocate the guest address space\n");
        return 1;
    }

    if (int rc = kz_eboot_verify(argv[1])) return rc;   /* before any of the game's code is loaded or a window opens */
    uint32_t entry = ppu_load_elf(argv[1]);
    if (!entry) {
        fprintf(stderr, "ERROR: could not load %s\n", argv[1]);
        return 1;
    }

    derive_vfs_root(argv[1]);
    printf("[boot] VFS root: %s\n", ppu_vfs_root);
    set_edat_cache();
    {   /* the FIOS caches: /dev_hdd1 is $PS3_HDD1_ROOT, else <VFS root>/cache (ps3recomp's ppu_fs.cpp) */
        const char* h1 = getenv("PS3_HDD1_ROOT");
        const std::string root = (h1 && *h1) ? std::string(h1) : std::string(ppu_vfs_root) + "/cache";
        kz_fios_cache_check_all(root.c_str(), [](const char* dir) {
            fprintf(stderr, "[kz] FIOS cache: %s/cache.dat was missing or cut short (an earlier run stopped while "
                            "writing it); removed with cache.idx, the game makes a new one\n", dir); });
    }
    /* The window's icon and application id (ps3recomp patch 2081): "project-vekta" is also the name of the Linux menu
     * entry (tools/release/firstrun.py desktop_entry), where a Wayland desktop takes the icon from. */
    rsx_vulkan_set_window_identity("project-vekta", reinterpret_cast<const uint32_t*>(kz_window_icon),
                                   KZ_WINDOW_ICON_SIZE, KZ_WINDOW_ICON_SIZE);
    /* The title id (NPUA80856, NPEA00418) names the save directory, as on the PS3. */
    { std::string sfo = std::string(ppu_vfs_root) + "/PS3_GAME/PARAM.SFO";
      cellGame_init_from_paramsfo(sfo.c_str()); }

    ppu_recomp_register();   /* lifted function table -> address map */
    ps3_load_prx_modules();  /* this game's lifted system PRX, if it has any */
    ppu_hle_init();          /* firmware import NID -> HLE handlers */
    ppu_sysprx_register();   /* boot-critical CRT */
    ppu_fs_register();       /* cellFs over the game directory */
    lv2_init_syscalls();     /* the lv2 syscall table */

    /* Install the guest-callback hook, then start the frame clock. It no-ops
     * until the title registers its vblank and flip handlers during init. */
    g_ps3_guest_caller = harness_guest_caller;
#ifndef _WIN32
    { struct sigaction sa = {}; sa.sa_handler = on_quit_signal;
      sigaction(SIGTERM, &sa, NULL); sigaction(SIGINT, &sa, NULL); sigaction(SIGHUP, &sa, NULL); }
    CreateThread(NULL, 256u * 1024, quit_watch, NULL, 0, NULL);
#endif
#if defined(PS3RECOMP_RSX_VULKAN)
    rsx_vulkan_set_device_lost_hook(kz_gpu_lost);
    rsx_vulkan_set_quit_hook(kz_quit);
    /* KZ_CRASH_TEST=gpu-lost: the backend reports a lost device once, at its first fence wait after 300 presented
     * frames (about 5 s at 60 Hz; PS3RECOMP_VK_FAKE_DEVICE_LOST, patch 2085), while the GPU is fine, so the log
     * lines, the breadcrumbs and exit code 78 can be tried on any PC. */
    { const char* t = getenv("KZ_CRASH_TEST");
      if (t && !strcmp(t, "gpu-lost")) setenv("PS3RECOMP_VK_FAKE_DEVICE_LOST", "300", 0); }
#endif
    CreateThread(NULL, 4u * 1024 * 1024, frame_clock, NULL, 0, NULL);

    printf("\n[boot] dispatching entry OPD 0x%08X (stack top 0x%08X)\n\n",
           entry, STACK_TOP);

    kz_hang_watch_start(cellGcm_flip_request_count);   /* KZ_HANG_WATCH: armed by the first guest flip */
    kz_crash_test_main_point();   /* KZ_CRASH_TEST's main-thread kinds fire here, before the game's code */

    int rc = ppu_run(entry, STACK_TOP);
    printf("\n[boot] ppu_run returned %d (entry function unwound)\n", rc);

    /* A title that called sys_process_exit never reaches this line: that path
     * ends in the host exit(). Getting here means the entry function returned
     * instead, so hand back the status the guest published if it published
     * one. Returning a hardcoded 0 would report success for a run that never
     * got anywhere. */
    return g_sys_process_exit_called ? (int)g_sys_process_exit_code : 0;
}

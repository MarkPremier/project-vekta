/* ps3recomp patch 4024: sceNpDrmIsAvailable[2] hands each klicensee the guest passes, with the path it names, to the
 * host's hook (sceNp_set_drm_hook), and never calls it without one. The key here is made at run time from the clock:
 * no key value is written in this file. Built and run by test_np_drm_hook.sh against work/ps3recomp-patched. */
#include "sceNp.c"
#include <assert.h>
#include <stdlib.h>
#include <time.h>
uint8_t* vm_base;
uint32_t ppu_vm_size;
int g_resv_store_active;
uint32_t g_ww_lo, g_ww_hi;
void ppu_resv_break_store(uint64_t ea) { (void)ea; }
void ps3_ww_report_inline(uint32_t a, uint64_t v, int w) { (void)a; (void)v; (void)w; }
int spu_coh_is_reserved(uint32_t a) { (void)a; return 0; }
void spu_coh_notify_write(uint32_t a) { (void)a; }
void spu_lockline_lock(void) {}
void spu_lockline_unlock(void) {}
int np_psnr_enabled(void) { return 0; }
const char* np_psnr_online_id(void) { return "PS3Player"; }
s32 cellSysutilQueueGuestCallbackArgs(u32 opd, const u64 args[8]) { (void)opd; (void)args; return 0; }
static int added;
void edat_add_klicensee(const uint8_t klic[16]) { (void)klic; added++; }

static int calls;
static char got_path[256];
static uint8_t got_key[16];
static void hook(const char* path, const u8 k[16])
{
    calls++;
    snprintf(got_path, sizeof got_path, "%s", path);
    memcpy(got_key, k, 16);
}

#define KEY  0x100u
#define PATH 0x200u

int main(void)
{
    vm_base = calloc(1, 65536);
    assert(vm_base);
    srand((unsigned)time(NULL));
    for (int i = 0; i < 16; i++) vm_base[KEY + i] = (uint8_t)(rand() | 1);
    strcpy((char*)vm_base + PATH, "/dev_hdd0/game/TEST00000/USRDIR/data_ps3.psarc.edat");

    /* no hook: the check behaves as before */
    assert(sceNpDrmIsAvailable2((const u8*)(uintptr_t)KEY, (const char*)(uintptr_t)PATH) == CELL_OK);
    assert(added == 1 && calls == 0);

    sceNp_set_drm_hook(hook);
    assert(sceNpDrmIsAvailable2((const u8*)(uintptr_t)KEY, (const char*)(uintptr_t)PATH) == CELL_OK);
    assert(calls == 1);
    assert(strcmp(got_path, "/dev_hdd0/game/TEST00000/USRDIR/data_ps3.psarc.edat") == 0);
    assert(memcmp(got_key, vm_base + KEY, 16) == 0);
    assert(sceNpDrmIsAvailable((const u8*)(uintptr_t)KEY, 0) == CELL_OK);   /* no path: "" */
    assert(calls == 2 && got_path[0] == 0);
    /* no klicensee: nothing to hand over */
    assert(sceNpDrmIsAvailable2(0, (const char*)(uintptr_t)PATH) == CELL_OK);
    assert(calls == 2);
    sceNp_set_drm_hook(NULL);
    assert(sceNpDrmIsAvailable2((const u8*)(uintptr_t)KEY, (const char*)(uintptr_t)PATH) == CELL_OK);
    assert(calls == 2);
    printf("ok: the DRM hook gets each klicensee with its path\n");
    return 0;
}

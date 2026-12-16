/* Patch 2114 (#233): which Vulkan device the backend uses (rsx_vk_device_pick.h). The rank as before (discrete,
 * integrated, virtual, other, CPU; the first of equals), and on Windows on Snapdragon the Dozen device (Microsoft's
 * Vulkan over Direct3D 12) for the same GPU instead of Qualcomm's own driver, which never finishes some frames. */
#include <stdio.h>
#include "rsx_vk_device_pick.h"

static int fails;
#define CHECK(c, ...) do { if (!(c)) { fprintf(stderr, "FAIL: " __VA_ARGS__); fputc('\n', stderr); fails++; } } while (0)

enum { OTHER = 0, INTEGRATED = 1, DISCRETE = 2, VIRTUAL = 3, CPU = 4 };
#define QCOM RSX_VK_DRIVER_ID_QUALCOMM_PROPRIETARY
#define DOZEN RSX_VK_DRIVER_ID_MESA_DOZEN

static void expect(const char* what, const rsx_vk_device_info* d, unsigned n, int keep, int want, int want_swap)
{
    int swapped = -1;
    const int got = rsx_vk_device_pick(d, n, keep, &swapped);
    CHECK(got == want && swapped == want_swap, "%s: device %d swapped %d, want %d swapped %d", what, got, swapped,
          want, want_swap);
}

int main(void)
{
    /* the rank: discrete over integrated over virtual over other over CPU, whatever the order */
    const rsx_vk_device_info mix[] = {
        { CPU, 0x10005, 0, 13, 1 }, { INTEGRATED, 0x8086, 1, 5, 1 }, { DISCRETE, 0x10DE, 2, 4, 1 }, { OTHER, 1, 3, 0, 1 },
    };
    expect("discrete first", mix, 4, 0, 2, 0);
    const rsx_vk_device_info lowtiers[] = { { CPU, 0x10005, 0, 13, 1 }, { OTHER, 1, 3, 0, 1 }, { VIRTUAL, 2, 4, 0, 1 } };
    expect("virtual over other over CPU", lowtiers, 3, 0, 2, 0);
    expect("other over CPU", lowtiers, 2, 0, 1, 0);
    const rsx_vk_device_info cpu_only[] = { { CPU, 0x10005, 0, 13, 1 } };
    expect("a CPU rasteriser when it is all there is", cpu_only, 1, 0, 0, 0);
    /* the first of equals; an unusable device is never picked */
    const rsx_vk_device_info twins[] = { { DISCRETE, 0x10DE, 1, 4, 0 }, { DISCRETE, 0x1002, 2, 1, 1 },
                                         { DISCRETE, 0x10DE, 3, 4, 1 } };
    expect("first usable of equals", twins, 3, 0, 1, 0);
    const rsx_vk_device_info none[] = { { DISCRETE, 0x10DE, 1, 4, 0 } };
    expect("nothing usable", none, 1, 0, -1, 0);
    expect("no devices", none, 0, 0, -1, 0);

    /* #233: the tester's laptop, as its log lists it (both "integrated"; Basic Render Driver is a CPU device) */
    const rsx_vk_device_info snap[] = {
        { INTEGRATED, 0x5143, 0x37314430, QCOM, 1 },
        { INTEGRATED, 0x4D4F4351, 0x37314430, DOZEN, 1 },
        { CPU, 0x1414, 0x8C, DOZEN, 1 },
    };
    /* Dozen reports Microsoft's vendor id, not Qualcomm's: the match is by device id and the vendor check must not
     * stop it; see the note in rsx_vk_device_pick.h. */
    expect("Snapdragon: Dozen for the same GPU", snap, 3, 0, 1, 1);
    expect("PS3RECOMP_VK_QUALCOMM_NATIVE=1 keeps Qualcomm's driver", snap, 3, 1, 0, 0);
    /* Dozen not usable (no swapchain), or for another GPU, or only on the CPU: Qualcomm's driver stays */
    const rsx_vk_device_info snap_nodzn[] = { { INTEGRATED, 0x5143, 0x37314430, QCOM, 1 },
                                              { INTEGRATED, 0x4D4F4351, 0x37314430, DOZEN, 0 } };
    expect("Dozen not usable", snap_nodzn, 2, 0, 0, 0);
    const rsx_vk_device_info snap_other[] = { { INTEGRATED, 0x5143, 0x37314430, QCOM, 1 },
                                              { INTEGRATED, 0x4D4F4351, 0x99, DOZEN, 1 } };
    expect("Dozen for another GPU", snap_other, 2, 0, 0, 0);
    expect("only the Basic Render Driver", (const rsx_vk_device_info[]){ snap[0], snap[2] }, 2, 0, 0, 0);
    /* Dozen over another vendor's driver (NVIDIA on Windows lists both too): the native driver stays */
    const rsx_vk_device_info nv[] = { { DISCRETE, 0x10DE, 0x2482, 4, 1 }, { DISCRETE, 0x4D4F4351, 0x2482, DOZEN, 1 } };
    expect("NVIDIA keeps its own driver", nv, 2, 0, 0, 0);
    /* a NULL swapped is allowed */
    CHECK(rsx_vk_device_pick(snap, 3, 0, NULL) == 1, "NULL swapped");

    if (fails) { fprintf(stderr, "%d failure(s)\n", fails); return 1; }
    puts("test_vk_device_pick: ok");
    return 0;
}

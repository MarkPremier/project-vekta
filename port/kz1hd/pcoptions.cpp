/*
 * Killzone 1 HD -- PC-only behaviour on top of the game: mouse look with its
 * own sensitivity, and the options for it in the game's own Controls menu.
 *
 * Mouse look. func_00291FA8 is the player controller's per-tick update: it
 * reads the right stick, scales it by YawSensitivity/PitchSensitivity
 * (profile +0x140/+0x144), runs it through the game's response curve and turn
 * ramp, and leaves the turn rates at +0xA8 (yaw) and +0xAC (pitch), which the
 * player update turns into angles on different scales per axis (pc_rates.h:
 * about 4.50 rad/s per unit of yaw, 1.22 of pitch). +0x3C is the yaw rate
 * before a 0.93 scale, and a zero there stops the turn. The mouse adds its
 * own rate after all that, so the game's sliders and curve stay the
 * controller's; pitch's is scaled so both axes turn the same per count.
 *
 * Options. The game's Pause > Controls > Advanced Settings menu is Lua
 * (MenuScript.Pause): sliders bound to reflected attributes of the
 * ControllerConfig class ('ControllerConfig.YawSensitivity'). Three attributes
 * are added to that class here (MouseYawSensitivity, MousePitchSensitivity,
 * MouseInvert) with host getters and setters, and a few lines of Lua run in the
 * menu's state put them in the list. The values live in kz1hd_pc.ini in the
 * VFS directory, not in the game's save.
 *
 * PC screen. Options > PC (frontend) and Pause > PC: display mode,
 * resolution, V-Sync, frame-rate limit, controllers and the mouse, as
 * attributes of the game system object ("PC settings.*"), applied at once
 * (window and swapchain through the Vulkan backend, the game clock through
 * main.cpp) and kept in kz1hd_pc.ini. A row that depends on another is
 * greyed out while that one makes it do nothing (pc_deps.h).
 *
 * PAD_MOUSE_STICK=1 keeps the mouse on the right stick instead (cellPad).
 */

#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <cmath>
#include <chrono>
#include <thread>
#include <map>
#include <string>
#include <cctype>
#include <algorithm>
#include <vector>
#include <atomic>

#include "ppu_recomp.h"
#include "view.h"
#include "fov.h"
#include "pc_rates.h"   /* the game clock and flip cadence, the look scale */
#include "tracer_tail.h"
#include "native_ppu/crosshair.h"   /* the crosshair's size */
#include "post.h"     /* the post-processing strengths */
#include "view_flat.h"   /* when the picture goes 16:9 */
#include "view_aspect.h" /* the aspect setting */
#include "lua_states.h"  /* the Lua states given the PC script */
#include "debug_give.h"  /* KZ_DEBUG_GIVE */
#include "flash_view.h"  /* PS2 Style muzzle flashes, glows and fog */
#include "shine.h"       /* PS2 Style reflections */
#include "edition.h"     /* KZ_GA: guest addresses in this build's edition */
#include "menu_box.h"    /* the list box the mouse drives */
#include "menu_hover.h"  /* when the pointer picks a row */
#include "route.h"
#include "pc_deps.h"     /* which rows are in use */
#include "trophies.h"    /* kz_notice_options, the Trophies page */
#include "trophy_list.h" /* the Trophies page's words */
#include "res_list.h"    /* the sizes the Resolution row offers */
#include "debug_switches.h"   /* kz_switch_on: the same "on" as the trophy block */
#include "sys_info.h"    /* kz_sys_pair: the session header's settings line */
#include "display_seq.h" /* KZ_TEST_DISPLAY_SEQ */

extern "C" {
extern uint8_t* vm_base;
extern volatile int g_pad_mouse_direct;
extern volatile int g_pad_mouse_ui;
extern volatile int g_kz_tick_hz;           /* main.cpp: the game clock's rate */
extern volatile double g_kz_guest_vblank_hz;
extern volatile double g_kz_flip_hz;
void pad_mouse_take(int* dx, int* dy);
void pad_mouse_ui_state(int* x, int* y, int* w, int* h, unsigned* buttons, int* wheel);
void pad_inject(unsigned mask, int reads);
void ppu_register_function(uint64_t addr, void (*fn)(ppu_context*));
extern PPU_THREAD_LOCAL void (*g_trampoline_fn)(void*);
extern PPU_THREAD_LOCAL ppu_context* g_active_ctx;
}

static uint32_t rd32(uint32_t ea) { uint32_t v; memcpy(&v, vm_base + ea, 4); return __builtin_bswap32(v); }
static void wr32(uint32_t ea, uint32_t v) { v = __builtin_bswap32(v); memcpy(vm_base + ea, &v, 4); }
static float rdf(uint32_t ea) { uint32_t v = rd32(ea); float f; memcpy(&f, &v, 4); return f; }
static void wrf(uint32_t ea, float f) { uint32_t v; memcpy(&v, &f, 4); wr32(ea, v); }

/* ---- settings ---------------------------------------------------------- */

static const char* kIni = "kz1hd_pc.ini";   /* in the VFS directory (tools/run.sh and play.sh cd there) */
/* Slider positions 0..1, as the game's sliders store them; 0.5 = 1x. */
static float s_yaw = 0.5f, s_pitch = 0.5f;
static int   s_invert;

/* kz1hd_pc.ini holds key=value lines; every key is kept, whoever owns it. */
static std::map<std::string, std::string> s_ini;
static std::atomic<bool> s_ps2_flash{false};   /* the style this session started with; PS3 Style when the flashes failed */
static std::atomic<bool> s_ps2_glow{false};    /* the same for the glow of eyes and lamps */
static std::atomic<bool> s_ps2_fog{false};     /* and for the fog, which goes with Effects Style */
static void ini_read(void)
{
    s_ini.clear();
    if (FILE* f = fopen(kIni, "r")) {
        char line[256];
        while (fgets(line, sizeof line, f)) {
            char* eq = strchr(line, '=');
            if (!eq || line[0] == '#') continue;
            *eq = 0;
            std::string k = line, v = eq + 1;
            while (!k.empty() && isspace((unsigned char)k.back())) k.pop_back();
            while (!k.empty() && isspace((unsigned char)k.front())) k.erase(0, 1);
            while (!v.empty() && isspace((unsigned char)v.back())) v.pop_back();
            while (!v.empty() && isspace((unsigned char)v.front())) v.erase(0, 1);
            if (!k.empty()) s_ini[k] = v;
        }
        fclose(f);
    }
}
static void ini_write(void)
{
    if (FILE* f = fopen(kIni, "w")) {
        for (auto& kv : s_ini) fprintf(f, "%s=%s\n", kv.first.c_str(), kv.second.c_str());
        fclose(f);
    }
}
static void ini_load(void)
{
    ini_read();
    auto num = [](const char* k, float d) { auto it = s_ini.find(k); return it == s_ini.end() ? d : (float)atof(it->second.c_str()); };
    s_yaw = num("mouse_yaw", s_yaw); s_pitch = num("mouse_pitch", s_pitch); s_invert = num("mouse_invert", 0) != 0;
}
static void ini_save(void)
{
    char b[32];
    snprintf(b, sizeof b, "%.4f", s_yaw);   s_ini["mouse_yaw"] = b;
    snprintf(b, sizeof b, "%.4f", s_pitch); s_ini["mouse_pitch"] = b;
    s_ini["mouse_invert"] = s_invert ? "1" : "0";
    ini_write();
}

/* ---- display and frame rate -------------------------------------------- *
 *
 * Read once at start, before the window and the game clock: each becomes the
 * environment the runtime reads (an environment variable already set wins).
 *   display    = window | borderless | fullscreen
 *   resolution = WxH (the window's size, or the fullscreen mode)
 *   refresh    = Hz of the fullscreen mode (0 = the display's)
 *   vsync      = on | off | adaptive | fifo   (on: no tearing; fifo: for a VRR display)
 *   fps_limit  = 30 | 60 | 120 | 144 | 165 | 240 | 0   (the game clock: 30 is the original,
 *                                 0 Unlimited (a 1000 Hz clock, pc_rates.h); from 120 up the
 *                                 frame rate is the PC's below the limit: the PPU's,
 *                                 Level 1 2026-11-26: 144 at 144, ~175-185 at 240 and 0)
 *   controllers = merged | separate   (merged: any controller plays as player 1)
 *   scale      = 50 | 75 | 100 | 150 | 200   (internal resolution, % of the window's; applied at
 *                                             once, rsx_vulkan_set_scale. The frame also follows
 *                                             the display mode and resolution while running,
 *                                             ps3recomp patch 2093)
 *   widescreen = on | off   (on: the picture takes the window's aspect, the 2D in the
 *                            16:9 middle; off: a 16:9 picture with bars)
 *   aspect     = auto | 4:3 | 16:10 | 16:9 | 21:9 | 32:9   (with widescreen on: the picture's
 *                aspect, auto = the window's; another shows that ratio with bars where the
 *                window's differs, menus and movies inside it. Applied at once
 *                (rsx_vulkan_set_aspect, ps3recomp patch 2094; at start PS3RECOMP_VK_ASPECT);
 *                view_aspect.h)
 *   field_of_view = the world's horizontal FOV at 16:9 in degrees, 70-120 (87: the game's;
 *                   a wider window shows more at the sides; fov.h). A wider FOV draws more of
 *                   the map: at 120 the multiplayer maps ran 9-12 % slower than at 87, the game's main
 *                   thread being the limit (docs/KNOWN_ISSUES.md, 2026-11-25)
 *   weapon_fov = the first-person weapon's, the same way (87: the game's, 72 degrees
 *                horizontal at 16:9 on the weapon itself)
 *   hud_size   = 0.5-1.5   (1: the game's)
 *   hud_position = 0-1     (0: the HUD in the 16:9 middle, 1: at the screen's edges)
 *   crosshair_size = CROSSHAIR_MIN-CROSSHAIR_MAX of crosshair.h   (1: the game's; the
 *                    weapon crosshair's pieces only, not where the game puts them;
 *                    HUD Size leaves the crosshair alone)
 *   overlay    = off | mangohud   (MangoHUD's statistics over the game; at the next
 *                                  start: the layer loads with the Vulkan instance)
 *   foliage    = ps3 | ps2   (ps2: distant leaves keep their full texture; at once)
 *   muzzle_flash = ps3 | ps2   (at the next start: the game loads its flashes once;
 *                              flash_view.h)
 *   eye_lamp_glow = ps3 | ps2  (the glow of the Helghast's eyes, lamps and signs; at the
 *                              next start: glow_patches.h)
 *   reflections = ps3 | ps2   (where the shine of metal, plastic and glass is; at once: shine.h)
 *   intro      = on | off   (the opening movie at start-up; off: skipped, KZ_SKIP_INTRO)
 *   anisotropic = game | off | 2 | 4 | 8 | 16   (game: what each texture asks for, as on
 *                                             the PS3; a number raises mipmapped textures
 *                                             to it; applied at once, rsx_vulkan_set_aniso,
 *                                             ps3recomp patch 2095; at start PS3RECOMP_VK_ANISO)
 *   upscaler   = linear | fsr   (the picture to the window: a linear blit, or AMD FSR 1,
 *                                which sharpens with RCAS at the same size too)
 *   sharpness  = 0-2   (FSR's RCAS in stops: 0 the sharpest; AMD's default 0.2)
 *   temporal   = off | fsr3-<mode> | dlss-<mode>, mode quality | balanced | performance |
 *                native   (a temporal upscaler: the scene drawn smaller and rebuilt at the
 *                frame's size with AMD FSR 3.1 or NVIDIA DLSS, native = their AA alone;
 *                applied at once for FSR 3.1 and for the upscaler the game started with,
 *                rsx_vulkan_set_temporal, ps3recomp patch 2096; DLSS otherwise at the next
 *                start; at start PS3RECOMP_TEMPORAL and PS3RECOMP_UPSCALE_MODE.
 *                docs/dev/upscalers.md)
 *   speakers   = 2 | 6 | 8   (stereo, 5.1 or 7.1: the device the sound goes to, and what
 *                             the game is told it plays to, so its own mixer fills the
 *                             surround channels; at the next start, PS3RECOMP_AUDIO_CHANNELS)
 *   language   = system | en | en-gb | fr | es   (voices, subtitles and menus: the console
 *                             language the game is told, PS3_LANG; system = the host's, and
 *                             English for a language the game does not have)
 *   reflex     = off | on | boost   (NVIDIA Reflex, VK_NV_low_latency2: the game's thread
 *                             waits after each flip until the driver wants the next frame;
 *                             boost also keeps the GPU's clocks up. PS3RECOMP_VK_REFLEX,
 *                             always set so the device gets the extension and the row
 *                             applies at once; nothing without an NVIDIA GPU)
 *   antialiasing = mlaa | off   (the game's MLAA, on the GPU; off: none. PS3RECOMP_MLAA_ON,
 *                             applied at once; KZ_MLAA=spu|off at start still wins)
 *   motion_blur = 0-100   (the game's radial blur while sprinting, in steps of 10: 100 the
 *                             game's, 0 none; an older file's on/off is 100/0. post.h,
 *                             applied at once)
 *   film_grain  = 0-100   (the game's film grain, the same way. post.h, applied at once)
 *   trophy_notices = on | off   (ENHANCEMENT: the card shown when a trophy unlocks, trophy_notice.cpp;
 *                             applied at once)
 *   trophy_sound   = on | off   (its sound; greyed out while trophy_notices is off; applied at once)
 *   glow        = 0-100   (the game's glow, on the GPU (ps3recomp patch 2078), the same way:
 *                             rsx_vulkan_set_glow_strength in 256ths, 100 = 256 the game's.
 *                             PS3RECOMP_GLOW_STRENGTH at start, applied at once) */
static const char* present_mode(const std::string& v);   /* below, with the PC screen */
static const struct { const char* key; const char* def; } kVideo[] = {
    { "display", "window" }, { "resolution", "1280x720" }, { "refresh", "0" },
    { "vsync", "on" }, { "fps_limit", "60" }, { "controllers", "merged" }, { "scale", "100" },
    { "foliage", "ps3" },
    { "muzzle_flash", "ps3" },
    { "eye_lamp_glow", "ps3" },
    { "reflections", "ps3" },
    { "overlay", "off" }, { "widescreen", "on" }, { "aspect", "auto" }, { "field_of_view", "87" }, { "weapon_fov", "87" },
    { "hud_size", "1" }, { "hud_position", "1" }, { "crosshair_size", "1" }, { "intro", "on" }, { "anisotropic", "game" },
    { "upscaler", "linear" }, { "sharpness", "0.2" }, { "temporal", "off" }, { "speakers", "2" }, { "language", "system" },
    { "reflex", "off" }, { "antialiasing", "mlaa" }, { "motion_blur", "100" }, { "film_grain", "100" },
    { "glow", "100" }, { "trophy_notices", "on" }, { "trophy_sound", "on" },
};
/* MangoHUD with a preset for recording the game's progress: frame rate and
 * frame time, CPU per core, GPU, memory, resolution and driver. A
 * ~/.config/MangoHud/MangoHud.conf of the user's own (or MANGOHUD_CONFIG)
 * wins over it. */
static void overlay_env(void)
{
#ifdef _WIN32
    return;   /* no MangoHUD on Windows; under Proton the layer is the Linux side's (mangohud %command%) */
#endif
    if (s_ini["overlay"] != "mangohud" && !getenv("KZ_MANGOHUD")) return;
    setenv("MANGOHUD", "1", 0);
    const char* home = getenv("HOME");
    const std::string conf = std::string(home ? home : "") + "/.config/MangoHud/MangoHud.conf";
    if (FILE* f = fopen(conf.c_str(), "r")) { fclose(f); return; }
    setenv("MANGOHUD_CONFIG",
           "fps,frametime,frame_timing,cpu_stats,core_load,cpu_temp,gpu_stats,gpu_temp,vram,ram,"
           "resolution,vulkan_driver,engine_version,position=top-left,font_size=20,background_alpha=0.4", 0);
}
/* ---- the picture: widescreen, FOV and the HUD (view.h) ----------------- */

extern "C" struct KzView kz_view = { 0.0f, 0.0f, 1.0f, 1.0f, 0.0f, 1.0f, 1 };
extern "C" volatile unsigned kz_view_3d = 0, kz_view_menu = 0;
extern "C" unsigned cellGcm_flip_request_count(void);   /* frames the game asked to flip */
extern "C" {
void rsx_vulkan_set_stretch(int on);
void rsx_vulkan_set_fsr(int on, float sharpness);
void rsx_vulkan_set_reflex(int mode);
int  rsx_vulkan_reflex_available(void);
int  rsx_vulkan_temporal_built(void);
int  rsx_vulkan_temporal_active(void);   /* ps3recomp patch 2079 */
int  rsx_vulkan_mlaa_available(void);    /* ps3recomp patch 2086 */
void rsx_draw_engine_set_cutout_mip0(int on);   /* ps3recomp patch 2121 */
struct rsx_dsp_vp_hooks { int (*upload)(uint32_t*); uint32_t (*draw)(const uint32_t*, uint32_t, uint32_t*, uint32_t); };
void rsx_dispatch_set_vp_hooks(const struct rsx_dsp_vp_hooks* hooks);   /* patch 2123 */
void rsx_vulkan_set_motion_blur(int on);
void rsx_vulkan_set_mlaa(int on);
void rsx_vulkan_set_glow_strength(int strength256);
int  rsx_vulkan_output_size(int* w, int* h);
extern volatile int kz_post_pct[KZ_POST_COUNT];   /* native_ppu/post.cpp */
}
static bool s_widescreen = true;
static float s_aspect_forced;   /* the aspect setting (widescreen on), as the frame has it; 0 = the window's */
static void view_load(void)
{
    s_widescreen = s_ini["widescreen"] != "off";
    kz_view.fov_scale = (float)fov_scale(fov_setting(atof(s_ini["field_of_view"].c_str())));
    kz_view.weapon_scale = (float)fov_scale(fov_setting(atof(s_ini["weapon_fov"].c_str())));
    kz_view.hud_scale = std::clamp((float)atof(s_ini["hud_size"].c_str()), 0.5f, 1.5f);
    kz_view.hud_pos = std::clamp((float)atof(s_ini["hud_position"].c_str()), 0.0f, 1.0f);
    kz_view.crosshair_size = (float)crosshair_clamp(atof(s_ini["crosshair_size"].c_str()));
}
/* The post-processing strengths (post.h): the ini's text to kz_post_pct,
 * written back as the step it became (an older file's motion_blur = on/off
 * becomes 100/0). */
static void post_load(void)
{
    static const struct { const char* key; int fx; } k[] = {
        { "motion_blur", KZ_POST_MOTION_BLUR }, { "film_grain", KZ_POST_FILM_GRAIN }, { "glow", KZ_POST_GLOW } };
    bool changed = false;
    for (auto& e : k) {
        const int v = kz_post_parse(s_ini[e.key].c_str(), KZ_POST_FULL);
        kz_post_pct[e.fx] = v;
        const std::string t = std::to_string(v);
        if (s_ini[e.key] != t) { s_ini[e.key] = t; changed = true; }
    }
    if (s_ini["antialiasing"] != "off" && s_ini["antialiasing"] != "mlaa") { s_ini["antialiasing"] = "mlaa"; changed = true; }
    if (changed) ini_write();
}
/* Every frame (main.cpp): the cameras' aspect follows the window's, or the
 * aspect setting's (both followed while running, aspect_apply). Within 0.01 of
 * 16:9 it is the game's own, so a 16:9 picture is the game's exactly. */
static long long now_ms(void);
static void display_seq_tick(long long t);   /* KZ_TEST_DISPLAY_SEQ, below */
static void aspect_apply(void);   /* below, with the aspect row */
static void notice_apply(void) { kz_notice_options(s_ini["trophy_notices"] != "off", s_ini["trophy_sound"] != "off"); }
static void aniso_apply(void);    /* below, with the anisotropic row */
static void temporal_apply(void); /* below, with the temporal row */
extern "C" void kz_view_update(void)
{
    int w, h;
    float a = 0.0f;
    if (s_widescreen && s_aspect_forced > 0.0f) a = s_aspect_forced;
    else if (s_widescreen && rsx_vulkan_output_size(&w, &h)) a = (float)w / (float)h;
    if (fabsf(a - 16.0f / 9.0f) <= 0.01f) a = 0.0f;
    /* A 2D screen or a menu over the game is shown 16:9 with bars; a hitch in
     * gameplay is not one (view_flat.h). */
    static struct view_flat vf;
    const long long t = now_ms();
    display_seq_tick(t);
    static int log = getenv("KZ_CAM_LOG") ? 1 : 0; static long long next_log;
    if (log && t >= next_log) { next_log = t + 5000; fprintf(stderr, "[kz-view] 3d %u menu %u\n", kz_view_3d, kz_view_menu); }
    const bool flat = view_flat_update(&vf, t, kz_view_3d, kz_view_menu, cellGcm_flip_request_count()) != 0;
    if (flat) a = 0.0f;
    if (a != kz_view.aspect) {
        kz_view.aspect = a;
        rsx_vulkan_set_stretch(a > 0.0f);
    }
}

/* ENHANCEMENT: Effects Style sets the PS3 or PS2 Style rows together. Its value is theirs, so it has no key of its own:
 * 1 all PS3 Style, 2 all PS2 Style, 0 Custom: they differ. In PS2 Style level 2's Shaft gets the PS2's fog too
 * (fog_patches.h; at the next start). */
static const char* const kStyleKeys[] = { "foliage", "muzzle_flash", "eye_lamp_glow", "reflections" };
static int effects_style(void)
{
    size_t ps2 = 0;
    for (const char* k : kStyleKeys) ps2 += s_ini[k] == "ps2";
    return ps2 == 0 ? 1 : ps2 == std::size(kStyleKeys) ? 2 : 0;
}

/* The session header's settings line (main.cpp, "[kz-sys] settings: ..."): kz1hd_pc.ini as read at start, with the
 * defaults kz_pc_settings_env filled in, as space-separated name=value pairs. */
extern "C" void kz_pc_settings_line(char* out, unsigned long cap)
{
    if (cap) out[0] = 0;
    for (auto& kv : s_ini) kz_sys_pair(out, cap, kv.first.c_str(), kv.second.c_str());
}

static void shine_apply(void)   /* PS2 Style reflections: at once */
{
    static const rsx_dsp_vp_hooks hooks = { kz_shine_upload, kz_shine_draw };
    rsx_dispatch_set_vp_hooks(s_ini["reflections"] == "ps2" ? &hooks : nullptr);
}

extern "C" void kz_pc_settings_env(void)
{
    ini_read();
    bool added = false;
    /* an older file's `fov`, the vertical FOV at 16:9, becomes field_of_view (fov.h) */
    if (s_ini.count("fov")) {
        if (!s_ini.count("field_of_view")) {
            const double h = fov_from_vertical(atof(s_ini["fov"].c_str()));
            char b[32]; snprintf(b, sizeof b, "%g", h > 0.0 ? h : 87.0);
            s_ini["field_of_view"] = b;
        }
        s_ini.erase("fov");
        added = true;
    }
    for (auto& d : kVideo) if (!s_ini.count(d.key)) { s_ini[d.key] = d.def; added = true; }
    if (added) ini_write();
    setenv("PS3RECOMP_VK_DISPLAY", s_ini["display"].c_str(), 0);
    setenv("PS3RECOMP_VK_RESOLUTION", s_ini["resolution"].c_str(), 0);
    if (atoi(s_ini["refresh"].c_str()) > 0) setenv("PS3RECOMP_VK_REFRESH", s_ini["refresh"].c_str(), 0);
    const std::string& vs = s_ini["vsync"];
    setenv("PS3RECOMP_VK_PRESENT", present_mode(vs), 0);
    const int fps = atoi(s_ini["fps_limit"].c_str());
    /* KZ_VBLANK_HZ, the flip cadence: the FIFO drains one frame per tick of
     * it, so at 144 it held the 144 Hz clock to ~72 fps (a frame over one tick
     * waits for the next two). In play from 120 up menu_mouse raises it to 1000,
     * every frame through at once (~90-115 fps in Level 1). At 60 or 30 it is
     * the PS3's 59.94 in every V-Sync mode (pc_rates.h, #121); at 30 main.cpp
     * runs it at 60.000 instead (KZ_FLIP_LOCK30, flip_lock30.h). */
    { char b[32];
      snprintf(b, sizeof b, "%d", pc_tick_hz(fps)); setenv("KZ_TICK_HZ", b, 0);
      snprintf(b, sizeof b, "%g", pc_guest_vblank_hz(fps)); setenv("KZ_GUEST_VBLANK_HZ", b, 0);
      snprintf(b, sizeof b, "%g", pc_flip_hz(fps)); setenv("KZ_VBLANK_HZ", b, 0); }
    setenv("PAD_MERGE", s_ini["controllers"] == "separate" ? "0" : "1", 0);
    { char b[16]; snprintf(b, sizeof b, "%.2f", atoi(s_ini["scale"].c_str()) / 100.0);
      setenv("PS3RECOMP_VK_SCALE", b, 0); }
    /* the frame at the window's size: anamorphic to its aspect for widescreen */
    setenv("PS3RECOMP_VK_SCALE_FIT", s_ini["widescreen"] == "off" ? "fit" : "fill", 0);
    if (s_ini["widescreen"] != "off" && view_aspect_value(s_ini["aspect"].c_str()) > 0.0f)
        setenv("PS3RECOMP_VK_ASPECT", s_ini["aspect"].c_str(), 0);   /* patch 2068: the frame in that box */
    { const char* fa = getenv("PS3RECOMP_VK_ASPECT");   /* the one the runtime reads, set here or before */
      s_aspect_forced = s_ini["widescreen"] != "off" && fa ? view_aspect_value(fa) : 0.0f; }
    rsx_draw_engine_set_cutout_mip0(s_ini["foliage"] == "ps2");
    shine_apply();
    s_ps2_flash = s_ini["muzzle_flash"] == "ps2";
    s_ps2_glow = s_ini["eye_lamp_glow"] == "ps2";
    s_ps2_fog = effects_style() == 2;
    kz_flash_view_install(s_ps2_flash ? &s_ps2_flash : nullptr, s_ps2_glow ? &s_ps2_glow : nullptr, s_ps2_fog ? &s_ps2_fog : nullptr);
    if (s_ini["intro"] == "off") setenv("KZ_SKIP_INTRO", "1", 0);   /* sail.cpp */
    notice_apply();
    { const std::string& a = s_ini["anisotropic"];
      setenv("PS3RECOMP_VK_ANISO", a == "off" ? "1" : a == "game" ? "0" : a.c_str(), 0); }
    setenv("PS3RECOMP_VK_FSR", s_ini["upscaler"] == "fsr" ? "1" : "0", 0);
    setenv("PS3RECOMP_VK_FSR_SHARPNESS", s_ini["sharpness"].c_str(), 0);
    { const std::string& t = s_ini["temporal"];
      const size_t d = t.find('-');
      if (t != "off" && d != std::string::npos) {
          setenv("PS3RECOMP_TEMPORAL", t.substr(0, d).c_str(), 0);
          setenv("PS3RECOMP_UPSCALE_MODE", t.substr(d + 1).c_str(), 0);
      } }
    setenv("PS3RECOMP_AUDIO_CHANNELS", s_ini["speakers"].c_str(), 0);
    if (s_ini["language"] != "system") setenv("PS3_LANG", s_ini["language"].c_str(), 0);
    setenv("PS3RECOMP_VK_REFLEX", s_ini["reflex"] == "boost" ? "2" : s_ini["reflex"] == "on" ? "1" : "0", 0);
    post_load();
    setenv("PS3RECOMP_MB_ON", kz_post_pct[KZ_POST_MOTION_BLUR] > 0 ? "1" : "0", 0);   /* KZ_MOTION_BLUR=0 (jm.c) wins */
    setenv("PS3RECOMP_MLAA_ON", s_ini["antialiasing"] == "off" ? "0" : "1", 0);
    setenv("PS3RECOMP_GLOW_STRENGTH", std::to_string(kz_post_pct[KZ_POST_GLOW]).c_str(), 0);
    overlay_env();
    view_load();
}

/* Slider position to a multiplier: 0 = 0.1x, 0.5 = 1x, 1 = 10x. */
static float sens(float slider) { return 0.1f * powf(100.0f, slider); }

/* ---- mouse look -------------------------------------------------------- */

static float g_look_k;
static int   g_look_log;
static void kz_pc_inject_attrs(ppu_context* ctx);

static long long now_ms(void)
{
    return std::chrono::duration_cast<std::chrono::milliseconds>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}
static long long s_last_play_ms;   /* the last player tick: the mouse looks while recent */

static void player_look(ppu_context* ctx)
{
    s_last_play_ms = now_ms();
    kz_pc_inject_attrs(ctx);
    const uint32_t obj = (uint32_t)ctx->gpr[3];
    /* One call per local player per tick; +0x1C is the controller's player
     * index. The mouse (and the route recorder) are player 1's: with two
     * players the mouse had turned player 2 as well. */
    if (rd32(obj + 0x1C) != 0) { func_00291FA8(ctx); return; }
    kz_route_tick_begin();
    func_00291FA8(ctx);
    int dx, dy;
    pad_mouse_take(&dx, &dy);
    kz_route_mouse(&dx, &dy);
    kz_route_tick_end(obj);
    static pc_look_carry carry;   /* the clock object (0x828734) counts ticks at +0x6C */
    const uint32_t clk = rd32(0x828734);
    float qx, qy;   /* counts per tick (pc_rates.h) */
    pc_look_frame(&carry, clk && clk < 0xF0000000u ? rd32(clk + 0x6C) : carry.last + 1,
                  g_kz_tick_hz > 0 ? g_kz_tick_hz : 30, dx, dy, &qx, &qy);
    if (qx == 0.0f && qy == 0.0f) return;
    const float k = g_look_k * (float)(g_kz_tick_hz > 0 ? g_kz_tick_hz : 30);   /* per count per tick */
    const float yaw = rdf(obj + 0xA8), pitch = rdf(obj + 0xAC);
    wrf(obj + 0xA8, yaw - qx * k * sens(s_yaw));
    wrf(obj + 0x3C, rdf(obj + 0xA8) / 0.93f);
    wrf(obj + 0xAC, pitch + (s_invert ? qy : -qy) * k * KZ_LOOK_PITCH_SCALE * sens(s_pitch));
    if (g_look_log) { static int n; if (n++ % 30 == 0)
        fprintf(stderr, "[kz-look] dx=%d dy=%d rates %.4f %.4f -> %.4f %.4f\n", dx, dy,
                yaw, pitch, rdf(obj + 0xA8), rdf(obj + 0xAC)); }
}

/* ---- guest calls from a hook ------------------------------------------ */

/* Runs a lifted function on a copy of the caller's context, with the stack
 * pointer 16 KB below the caller's: the hook's own frame stays untouched. */
static uint64_t guest(ppu_context* base, void (*fn)(ppu_context*),
                      uint64_t a0, uint64_t a1 = 0, uint64_t a2 = 0, uint64_t a3 = 0, uint64_t a4 = 0)
{
    ppu_context c = *base;
    c.gpr[1] = (base->gpr[1] - 0x4000) & ~0xFull;
    c.gpr[3] = a0; c.gpr[4] = a1; c.gpr[5] = a2; c.gpr[6] = a3; c.gpr[7] = a4;
    c.lr = 0;
    ppu_context* const active = g_active_ctx;   /* store-conditionals check the active context */
    g_active_ctx = &c;
    fn(&c);
    while (g_trampoline_fn) { void (*t)(void*) = g_trampoline_fn; g_trampoline_fn = 0; t(&c); }
    g_active_ctx = active;
    return c.gpr[3];
}

static uint32_t guest_alloc(ppu_context* ctx, uint32_t n) { return (uint32_t)guest(ctx, func_00063C8C, n); }
static uint32_t guest_str(ppu_context* ctx, const char* s)
{
    const uint32_t n = (uint32_t)strlen(s) + 1, ea = guest_alloc(ctx, n);
    if (ea) memcpy(vm_base + ea, s, n);
    return ea;
}

/* ---- the attributes ---------------------------------------------------- */

/* Getters take (this, out*); setters (this, in*, how) and only store for how == 2,
 * like the game's own (func_00298AD8 / func_00298AF4). */
static void attr_log(const char* w, ppu_context* c)
{
    if (g_look_log) fprintf(stderr, "[kz-attr] %s r3=%08X r4=%08X r5=%d\n", w, (uint32_t)c->gpr[3], (uint32_t)c->gpr[4], (int)c->gpr[5]);
}
static void get_yaw(ppu_context* c) { attr_log("get_yaw", c); wrf((uint32_t)c->gpr[4], s_yaw); }
static void get_pitch(ppu_context* c) { attr_log("get_pitch", c); wrf((uint32_t)c->gpr[4], s_pitch); }
static void get_inv(ppu_context* c) { attr_log("get_inv", c); vm_base[(uint32_t)c->gpr[4]] = (uint8_t)s_invert; }
static void set_yaw(ppu_context* c) { attr_log("set_yaw", c); if ((int32_t)c->gpr[5] == 2) { s_yaw = rdf((uint32_t)c->gpr[4]); ini_save(); } }
static void set_pitch(ppu_context* c) { attr_log("set_pitch", c); if ((int32_t)c->gpr[5] == 2) { s_pitch = rdf((uint32_t)c->gpr[4]); ini_save(); } }
static void set_inv(ppu_context* c) { attr_log("set_inv", c); if ((int32_t)c->gpr[5] == 2) { s_invert = vm_base[(uint32_t)c->gpr[4]] != 0; ini_save(); } }

/* The PC settings (kz1hd_pc.ini), as float attributes whose values are the
 * choices' indices, changed while running. */
extern "C" {
void rsx_vulkan_set_display(const char* mode, int w, int h, int hz);
void rsx_vulkan_set_present(const char* mode);
int  rsx_vulkan_display_sizes(int (*out)[2], int max);
void rsx_vulkan_set_scale(float k);   /* ps3recomp patch 2093 */
void rsx_vulkan_set_aspect(float aspect);   /* ps3recomp patch 2094 */
void rsx_vulkan_set_fit(int fill);
void rsx_vulkan_set_aniso(int n);   /* ps3recomp patch 2095 */
void rsx_vulkan_set_temporal(int want, int quality);   /* ps3recomp patch 2096 */
int  rsx_vulkan_temporal_live(int want);
void pad_set_merge(int on);
void pad_set_players(int n);
void rsx_temporal_hold(int held);   /* ps3recomp patch 2092 */
}

/* The local players the game runs (1, or 2 in split screen) to cellPad,
 * which then gives player 2 a pad of its own (pad_assign.h). gGamePlayInfo
 * is *(game object + 0x78), the game object at *0x828734 (data segment: the
 * same address in the EU edition). It holds the match's players, bots
 * included: their number at +0x218 and a pointer to their records at +0x220,
 * 0x1E0 bytes each, with the controller index at +0x84 (0 or 1 for a local
 * player, -1 for a bot). Read in the menus and in a match on 2026-11-25: a
 * two-player match with 2+2 bots has 6 records, controllers 0, 1, -1 x4;
 * the menus before it had 2 (0, 1). Two players while a record has
 * controller 1; a pause changes nothing. Called from the main loop. */
extern "C" void kz_players_sync(void)
{
    if (!vm_base) return;
    const uint32_t game = rd32(0x00828734u);
    const uint32_t gpi = game && game < 0xF0000000u ? rd32(game + 0x78) : 0;
    const uint32_t count = gpi && gpi < 0xF0000000u ? rd32(gpi + 0x218) : 0;
    const uint32_t recs = count && count <= 16 ? rd32(gpi + 0x220) : 0;
    int n = 1;
    if (recs && recs < 0xF0000000u)
        for (uint32_t i = 0; i < count; i++) if (rd32(recs + i * 0x1E0 + 0x84) == 1) n = 2;
    static int last = 1;
    if (n == last) return;
    last = n;
    kz_view.players = n;   /* the HUD's layout per view (native_ppu/hud.cpp) */
    pad_set_players(n);
    /* one camera's history and jitter cannot describe two views: in split
     * screen the scene takes the plain scaled path (ps3recomp patch 2092) */
    rsx_temporal_hold(n == 2);
    fprintf(stderr, "[kz] %d local player(s)\n", n);
}
/* the menu should look at the rows in use again (get_deps, below) */
static volatile bool s_deps_dirty;
/* A greyed-out row (pc_deps.h) keeps its value whatever input reaches it:
 * the pad skips such a row, but the game still takes left/right on one that
 * is selected another way (the mouse's hover selected one; seen 2026-11-13,
 * Aspect Ratio went to 4:3 with Widescreen off). */
static unsigned deps_mask(void);
static bool dep_on(int bit) { return (deps_mask() >> bit) & 1u; }
static const char* const kDisplays[] = { "window", "borderless", "fullscreen" };
static const char* const kVsyncs[]   = { "on", "off", "adaptive", "fifo" };
/* on: mailbox where the driver has it (no tearing, and a frame that misses a
 * refresh is not held to the next one, which halved the frame rate at 144),
 * else FIFO; fifo: strict FIFO, what a VRR display follows. */
static const char* present_mode(const std::string& v)
{
    return v == "off" ? "immediate" : v == "adaptive" ? "relaxed" : v == "fifo" ? "fifo" : "mailbox";
}
static const int kFps[] = { 30, 60, 120, 144, 165, 240, 0 };   /* 0: Unlimited */
static const int kFpsN = (int)(sizeof kFps / sizeof kFps[0]);
static std::vector<std::pair<int, int>> s_res;   /* the resolutions offered */

static int pick(const std::string& v, const char* const* names, int n) { for (int i = 0; i < n; i++) if (v == names[i]) return i; return 0; }
static void res_list(void)
{
    if (!s_res.empty()) return;
    int sz[32][2], out[16][2], w = 0, h = 0;
    const int n = rsx_vulkan_display_sizes(sz, 32);
    if (sscanf(s_ini["resolution"].c_str(), "%dx%d", &w, &h) != 2) w = h = 0;
    for (int i = 0, c = kz_res_list(sz, n, w, h, out, 16); i < c; i++) s_res.push_back({ out[i][0], out[i][1] });
    fprintf(stderr, "[kz] Resolution row: %d display sizes, %zu offered, setting %dx%d\n", n, s_res.size(), w, h);
}
static int res_index(void)
{
    int w, h;
    if (sscanf(s_ini["resolution"].c_str(), "%dx%d", &w, &h) != 2) return 0;
    for (size_t i = 0; i < s_res.size(); i++) if (s_res[i] == std::make_pair(w, h)) return (int)i;
    return 0;
}
/* When the menu last asked for a display change: the window then changes under
 * the pointer, which menu_mouse must not take as a move (menu_hover.h). */
static std::atomic<long long> s_display_changed_ms{0};
static void apply_display(void)
{
    int w = 1280, h = 720;
    sscanf(s_ini["resolution"].c_str(), "%dx%d", &w, &h);
    s_display_changed_ms.store(now_ms(), std::memory_order_relaxed);
    rsx_vulkan_set_display(s_ini["display"].c_str(), w, h, atoi(s_ini["refresh"].c_str()));
}
static void apply_fps(int fps)
{
    g_kz_tick_hz = pc_tick_hz(fps);
    g_kz_guest_vblank_hz = pc_guest_vblank_hz(fps);
    g_kz_flip_hz = pc_flip_hz(fps);   /* menu_mouse raises it in play from 120 up */
}
static float in_f(ppu_context* c) { return rdf((uint32_t)c->gpr[4]); }
static void get_display(ppu_context* c) { attr_log("get_display", c); wrf((uint32_t)c->gpr[4], (float)pick(s_ini["display"], kDisplays, 3)); }
static void set_display(ppu_context* c) { attr_log("set_display", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["display"] = kDisplays[std::clamp((int)lroundf(in_f(c)), 0, 2)]; ini_write(); apply_display(); s_deps_dirty = true; }
static void get_res(ppu_context* c) { attr_log("get_res", c); res_list(); wrf((uint32_t)c->gpr[4], (float)res_index()); }
static void set_res(ppu_context* c) { attr_log("set_res", c); if ((int32_t)c->gpr[5] != 2 || !dep_on(PC_DEP_RESOLUTION)) return; res_list();
    const int i = std::clamp((int)lroundf(in_f(c)), 0, (int)s_res.size() - 1);
    char b[32]; snprintf(b, sizeof b, "%dx%d", s_res[i].first, s_res[i].second);
    if (s_ini["resolution"] == b) return;
    s_ini["resolution"] = b; ini_write(); apply_display(); }
static void get_vsync(ppu_context* c) { attr_log("get_vsync", c); wrf((uint32_t)c->gpr[4], (float)pick(s_ini["vsync"], kVsyncs, 4)); }
static void set_vsync(ppu_context* c) { attr_log("set_vsync", c); if ((int32_t)c->gpr[5] != 2) return;
    const int i = std::clamp((int)lroundf(in_f(c)), 0, 3);
    s_ini["vsync"] = kVsyncs[i]; ini_write();
    rsx_vulkan_set_present(present_mode(kVsyncs[i]));
    apply_fps(atoi(s_ini["fps_limit"].c_str())); }
static void get_fps(ppu_context* c) { attr_log("get_fps", c);
    const int f = atoi(s_ini["fps_limit"].c_str()); int i = 1;   /* a value not offered: 60's row */
    for (int k = 0; k < kFpsN; k++) if (kFps[k] == f) i = k;
    wrf((uint32_t)c->gpr[4], (float)i); }
static void set_fps(ppu_context* c) { attr_log("set_fps", c); if ((int32_t)c->gpr[5] != 2) return;
    const int f = kFps[std::clamp((int)lroundf(in_f(c)), 0, kFpsN - 1)];
    s_ini["fps_limit"] = std::to_string(f); ini_write(); apply_fps(f); }
static const int kScales[] = { 50, 75, 100, 150, 200 };
static void scale_apply(void) { rsx_vulkan_set_scale((float)atoi(s_ini["scale"].c_str()) / 100.0f); }
static void get_scale(ppu_context* c) { attr_log("get_scale", c);
    const int v = atoi(s_ini["scale"].c_str()); int i = 2;
    for (int k = 0; k < 5; k++) if (kScales[k] == v) i = k;
    wrf((uint32_t)c->gpr[4], (float)i); }
static void set_scale(ppu_context* c) { attr_log("set_scale", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["scale"] = std::to_string(kScales[std::clamp((int)lroundf(in_f(c)), 0, 4)]); ini_write(); scale_apply(); }
/* KZ_TEST_DISPLAY_SEQ (testing, display_seq.h): the steps at their times from the first frame, as the PC page
 * applies them; the ini is not written. */
static void display_seq_tick(long long t)
{
    static struct display_step st[DISPLAY_SEQ_MAX];
    static int n = -2, next;
    static long long t0;
    static int w, h;
    static std::string mode;
    if (n == -2) {
        const char* e = getenv("KZ_TEST_DISPLAY_SEQ");
        n = e ? display_seq_parse(e, st, DISPLAY_SEQ_MAX) : 0;
        if (n < 0) fprintf(stderr, "[kz-test] KZ_TEST_DISPLAY_SEQ=%s not understood, ignored\n", e);
        t0 = t; mode = s_ini["display"];
        if (sscanf(s_ini["resolution"].c_str(), "%dx%d", &w, &h) != 2) { w = 1280; h = 720; }
    }
    for (; next < n && t - t0 >= (long long)(st[next].at * 1000.0); next++) {
        const display_step& d = st[next];
        if (d.mode[0]) mode = d.mode;
        if (d.w) { w = d.w; h = d.h; }
        if (d.mode[0] || d.w) {
            s_display_changed_ms.store(now_ms(), std::memory_order_relaxed);
            rsx_vulkan_set_display(mode.c_str(), w, h, atoi(s_ini["refresh"].c_str()));
        }
        if (d.scale) rsx_vulkan_set_scale((float)d.scale / 100.0f);
        for (const char* p = d.set; *p;) {   /* key=value;... as the rows set them (not written to the ini) */
            const char* eq = strchr(p, '=');
            const char* end = strchr(p, ';');
            if (!end) end = p + strlen(p);
            if (!eq || eq > end) break;
            const std::string k(p, eq), v(eq + 1, end);
            s_ini[k] = v;
            if (k == "aspect" || k == "widescreen") { view_load(); aspect_apply(); }
            if (k == "anisotropic") aniso_apply();
            if (k == "temporal") temporal_apply();
            p = *end ? end + 1 : end;
        }
        fprintf(stderr, "[kz-test] display step %d at %.1f s: %s %dx%d scale %d%% %s\n", next + 1,
                (double)(t - t0) / 1000.0, mode.c_str(), w, h, d.scale, d.set);
    }
}
static void get_overlay(ppu_context* c) { attr_log("get_overlay", c); vm_base[(uint32_t)c->gpr[4]] = s_ini["overlay"] == "mangohud"; }
static void set_overlay(ppu_context* c) { attr_log("set_overlay", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["overlay"] = vm_base[(uint32_t)c->gpr[4]] ? "mangohud" : "off"; ini_write(); }
static const char* const kAniso[] = { "game", "off", "2", "4", "8", "16" };
/* as PS3RECOMP_VK_ANISO: 0 the game's, 1 off, else the value */
static void aniso_apply(void) { const std::string& a = s_ini["anisotropic"]; rsx_vulkan_set_aniso(a == "off" ? 1 : a == "game" ? 0 : atoi(a.c_str())); }
static void get_aniso(ppu_context* c) { attr_log("get_aniso", c); int i = 0;
    for (int k = 0; k < 6; k++) if (s_ini["anisotropic"] == kAniso[k]) i = k;
    wrf((uint32_t)c->gpr[4], (float)i); }
static void set_aniso(ppu_context* c) { attr_log("set_aniso", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["anisotropic"] = kAniso[std::clamp((int)lroundf(in_f(c)), 0, 5)]; ini_write(); aniso_apply(); }
/* The upscaler and RCAS's sharpness apply at once (rsx_vulkan_set_fsr); the
 * slider runs from 2 stops (0) to the sharpest (1). */
static void fsr_apply(void) { rsx_vulkan_set_fsr(s_ini["upscaler"] == "fsr", (float)atof(s_ini["sharpness"].c_str())); }
static void get_upscaler(ppu_context* c) { attr_log("get_upscaler", c); wrf((uint32_t)c->gpr[4], s_ini["upscaler"] == "fsr" ? 1.0f : 0.0f); }
static void set_upscaler(ppu_context* c) { attr_log("set_upscaler", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["upscaler"] = lroundf(in_f(c)) ? "fsr" : "linear"; ini_write(); fsr_apply(); s_deps_dirty = true; }
/* The temporal upscaler: another mode, or off and on again, of the one the game started with at once
 * (rsx_vulkan_set_temporal); another upscaler at the next start (its device features are chosen then). */
static const char* const kTemporal[] = { "off", "fsr3-quality", "fsr3-balanced", "fsr3-performance", "fsr3-native",
                                         "dlss-quality", "dlss-balanced", "dlss-performance", "dlss-native" };
static void temporal_apply(void)
{
    const std::string& t = s_ini["temporal"];
    const int want = !t.compare(0, 4, "dlss") ? 1 : !t.compare(0, 4, "fsr3") ? 2 : 0;
    const size_t d = t.find('-');
    const std::string m = d == std::string::npos ? "" : t.substr(d + 1);
    rsx_vulkan_set_temporal(want, m == "balanced" ? 1 : m == "performance" ? 2 : m == "native" ? 4 : 0);
}
static void get_temporal(ppu_context* c) { attr_log("get_temporal", c); int i = 0;
    for (int k = 0; k < 9; k++) if (s_ini["temporal"] == kTemporal[k]) i = k;
    wrf((uint32_t)c->gpr[4], (float)i); }
static void set_temporal(ppu_context* c) { attr_log("set_temporal", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["temporal"] = kTemporal[std::clamp((int)lroundf(in_f(c)), 0, 8)]; ini_write(); temporal_apply(); s_deps_dirty = true; }
static void get_sharp(ppu_context* c) { attr_log("get_sharp", c);
    wrf((uint32_t)c->gpr[4], 1.0f - std::clamp((float)atof(s_ini["sharpness"].c_str()), 0.0f, 2.0f) / 2.0f); }
static void set_sharp(ppu_context* c) { attr_log("set_sharp", c); if ((int32_t)c->gpr[5] != 2 || !dep_on(PC_DEP_SHARPNESS)) return;
    char b[16]; snprintf(b, sizeof b, "%.2f", 2.0f * (1.0f - std::clamp(in_f(c), 0.0f, 1.0f))); s_ini["sharpness"] = b;
    ini_write(); fsr_apply(); }
static const char* const kSpeakers[] = { "2", "6", "8" };
static void get_speakers(ppu_context* c) { attr_log("get_speakers", c); int i = 0;
    for (int k = 0; k < 3; k++) if (s_ini["speakers"] == kSpeakers[k]) i = k;
    wrf((uint32_t)c->gpr[4], (float)i); }
static void set_speakers(ppu_context* c) { attr_log("set_speakers", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["speakers"] = kSpeakers[std::clamp((int)lroundf(in_f(c)), 0, 2)]; ini_write(); }
static const char* const kLanguages[] = { "system", "en", "en-gb", "fr", "es" };
static void get_language(ppu_context* c) { attr_log("get_language", c); int i = 0;
    for (int k = 0; k < 5; k++) if (s_ini["language"] == kLanguages[k]) i = k;
    wrf((uint32_t)c->gpr[4], (float)i); }
static void set_language(ppu_context* c) { attr_log("set_language", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["language"] = kLanguages[std::clamp((int)lroundf(in_f(c)), 0, 4)]; ini_write(); }
static const char* const kReflex[] = { "off", "on", "boost" };
static void get_reflex(ppu_context* c) { attr_log("get_reflex", c); int i = 0;
    for (int k = 0; k < 3; k++) if (s_ini["reflex"] == kReflex[k]) i = k;
    wrf((uint32_t)c->gpr[4], (float)i); }
static void set_reflex(ppu_context* c) { attr_log("set_reflex", c); if ((int32_t)c->gpr[5] != 2 || !dep_on(PC_DEP_REFLEX)) return;
    const int i = std::clamp((int)lroundf(in_f(c)), 0, 2);
    s_ini["reflex"] = kReflex[i]; ini_write(); rsx_vulkan_set_reflex(i); }
/* Presets: a set of the options above, written at once (the temporal
 * upscaler at the next start, the rest at once;
 * the screen's rows follow at once). Custom: whatever does not match one.
 * Original is the PS3's: 30 fps, 16:9 with bars, its FOV and weapon FOV, HUD
 * and crosshair, its post-processing, foliage, muzzle flashes and glows (the last
 * two at the next start), no upscaler; the others keep the picture widescreen. */
static void post_apply(void);   /* below, with the post rows */
static void foliage_apply(void) { rsx_draw_engine_set_cutout_mip0(s_ini["foliage"] == "ps2"); }
static const int kPresetKeys = 19;
static const struct { const char* name; const char* kv[kPresetKeys][2]; } kPresets[] = {
    { "original",    { { "fps_limit", "30" }, { "widescreen", "off" }, { "field_of_view", "87" }, { "weapon_fov", "87" }, { "hud_size", "1" },
                       { "crosshair_size", "1" }, { "scale", "100" }, { "anisotropic", "game" }, { "upscaler", "linear" }, { "temporal", "off" },
                       { "antialiasing", "mlaa" }, { "motion_blur", "100" }, { "film_grain", "100" }, { "glow", "100" }, { "foliage", "ps3" },
                       { "muzzle_flash", "ps3" }, { "eye_lamp_glow", "ps3" }, { "reflections", "ps3" },
                       { nullptr, nullptr } } },
    { "performance", { { "fps_limit", "60" }, { "widescreen", "on" }, { "scale", "75" }, { "upscaler", "fsr" }, { "sharpness", "0.2" },
                       { "anisotropic", "game" }, { nullptr, nullptr } } },
    { "balanced",    { { "fps_limit", "60" }, { "widescreen", "on" }, { "scale", "100" }, { "upscaler", "fsr" }, { "sharpness", "0.2" },
                       { "anisotropic", "8" }, { nullptr, nullptr } } },
    { "quality",     { { "fps_limit", "144" }, { "widescreen", "on" }, { "scale", "150" }, { "upscaler", "linear" }, { "anisotropic", "16" },
                       { nullptr, nullptr } } },
};
static void get_preset(ppu_context* c) { attr_log("get_preset", c); int idx = 0;
    for (int k = 0; k < 4 && !idx; k++) {
        bool all = true;
        for (int i = 0; i < kPresetKeys && kPresets[k].kv[i][0]; i++) all = all && s_ini[kPresets[k].kv[i][0]] == kPresets[k].kv[i][1];
        if (all) idx = k + 1;
    }
    wrf((uint32_t)c->gpr[4], (float)idx); }
static void set_preset(ppu_context* c) { attr_log("set_preset", c); if ((int32_t)c->gpr[5] != 2) return;
    const int k = std::clamp((int)lroundf(in_f(c)), 0, 4) - 1;
    if (k < 0) return;
    for (int i = 0; i < kPresetKeys && kPresets[k].kv[i][0]; i++) s_ini[kPresets[k].kv[i][0]] = kPresets[k].kv[i][1];
    ini_write();
    apply_fps(atoi(s_ini["fps_limit"].c_str()));
    view_load();
    post_apply();
    fsr_apply();
    scale_apply();
    aspect_apply();
    aniso_apply();
    temporal_apply();
    foliage_apply();
    shine_apply();
    s_deps_dirty = true; }
/* The trophy notice's rows (trophy_notice.cpp): the card, and its sound while the card is on. */
static void get_tnotice(ppu_context* c) { attr_log("get_tnotice", c); vm_base[(uint32_t)c->gpr[4]] = s_ini["trophy_notices"] != "off"; }
static void set_tnotice(ppu_context* c) { attr_log("set_tnotice", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["trophy_notices"] = vm_base[(uint32_t)c->gpr[4]] ? "on" : "off"; ini_write(); notice_apply(); s_deps_dirty = true; }
static void get_tsound(ppu_context* c) { attr_log("get_tsound", c); vm_base[(uint32_t)c->gpr[4]] = s_ini["trophy_sound"] != "off"; }
static void set_tsound(ppu_context* c) { attr_log("set_tsound", c); if ((int32_t)c->gpr[5] != 2 || !dep_on(PC_DEP_TROPHY_SOUND)) return;
    s_ini["trophy_sound"] = vm_base[(uint32_t)c->gpr[4]] ? "on" : "off"; ini_write(); notice_apply(); }
/* ENHANCEMENT: PS2 Style keeps the bushes full. Their alpha test is strict
 * (0xCC) and the smaller mips lose most leaves to it (patch 2121). */
static void get_foliage(ppu_context* c) { attr_log("get_foliage", c); vm_base[(uint32_t)c->gpr[4]] = s_ini["foliage"] == "ps2"; }
static void set_foliage(ppu_context* c) { attr_log("set_foliage", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["foliage"] = vm_base[(uint32_t)c->gpr[4]] ? "ps2" : "ps3"; ini_write(); foliage_apply(); }

/* ENHANCEMENT: PS2 Style shows each picture of a muzzle flash for its 30 Hz
 * time at any frame rate (pc_flash_picture). The game steps to the next one
 * each time it draws the flash; this sets the one due after the flash's own
 * update, func_0027E078, which gets the frame's time at +0x1C of its argument.
 * The game calls that twice a frame, so the clock object's ticks tell a new
 * frame. A MuzzleFlash: +0xA8 the picture, +0xAC on, +0xB4 its light's phase
 * (0 rising, 1 falling, 2 off), +0x108 the pictures (+0x24 their count),
 * +0x10C the phase's time, which a shot sets to 0. */
struct flash_clock { double age; unsigned shown, tick; bool drawn, turned, done; };
static void flash_update(ppu_context* c)
{
    static std::map<uint32_t, flash_clock> clocks;
    const uint32_t flash = (uint32_t)c->gpr[3], phase = rd32(flash + 0xb4);
    const double dt = rdf((uint32_t)c->gpr[4] + 0x1c);
    const uint32_t clk = rd32(0x828734), tick = clk && clk < 0xF0000000u ? rd32(clk + 0x6c) : 0;
    auto it = clocks.find(flash);
    if (s_ps2_flash) {
        const bool on = vm_base[flash + 0xac], first = rd32(flash + 0xa8) == 0;
        const bool timer = rd32(flash + 0x10c) == 0 && phase != 2 && !(it != clocks.end() && it->second.turned);
        if (timer || (it != clocks.end() && it->second.shown && on && first))
            it = clocks.insert_or_assign(flash, flash_clock{ 0.0, 0, tick - 1, false, false, false }).first;
    }
    func_0027E078(c);
    if (it == clocks.end()) return;
    flash_clock& f = it->second;
    f.turned = phase == 0 && rd32(flash + 0xb4) == 1;   /* the light's fall sets the time to 0 too */
    if (f.done) return;
    if (!f.drawn) f.drawn = !vm_base[flash + 0xac] || rd32(flash + 0xa8);   /* the time starts at the first picture */
    if (!f.drawn) return;
    if (tick != f.tick || !tick) {
        f.tick = tick;
        f.age += dt;
        f.shown = pc_flash_picture(f.shown, f.age, dt);
    }
    const uint32_t pictures = rd32(flash + 0x108);
    const bool on = pictures && f.shown < rd32(pictures + 0x24);
    wr32(flash + 0xa8, on ? f.shown : 0);
    vm_base[flash + 0xac] = on;
    f.done = !on;
}

/* ENHANCEMENT: PS2 Style gives the tracers their 30 Hz length at higher
 * rates (tracer_tail.h); width, colour, speed and frequency stay the game's.
 * A bullet is 0xD8 bytes: +0x2C age and +0x30 life in seconds, +0x38 drawn,
 * +0x40 the tail. func_001D44F0 is the entry taking the object at +0x10. */
template<void (*draw)(ppu_context*), uint32_t offset>
static void draw_tracers(ppu_context* c)
{
    const uint32_t owner = (uint32_t)c->gpr[3] - offset;
    if (s_ps2_flash && g_kz_tick_hz > 30 && vm_base[owner + 0x40]) {
        const uint32_t list = rd32(owner + 0x84);
        const uint32_t count = list ? rd32(list) : 0;
        const uint32_t base = count ? rd32(list + 8) : 0;
        for (uint32_t i = 0; base && i < count; ++i) {
            const uint32_t bullet = base + i * 0xd8;
            if (vm_base[bullet + 0x38])
                wrf(bullet + 0x40, kz_tracer_tail(rdf(bullet + 0x2c), rdf(bullet + 0x30), rdf(bullet + 0x40)));
        }
    }
    draw(c);
}

static void get_flash(ppu_context* c) { attr_log("get_flash", c); vm_base[(uint32_t)c->gpr[4]] = s_ini["muzzle_flash"] == "ps2"; }
static void set_flash(ppu_context* c) { attr_log("set_flash", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["muzzle_flash"] = vm_base[(uint32_t)c->gpr[4]] ? "ps2" : "ps3"; ini_write(); }
static void get_eyes(ppu_context* c) { attr_log("get_eyes", c); vm_base[(uint32_t)c->gpr[4]] = s_ini["eye_lamp_glow"] == "ps2"; }
static void set_eyes(ppu_context* c) { attr_log("set_eyes", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["eye_lamp_glow"] = vm_base[(uint32_t)c->gpr[4]] ? "ps2" : "ps3"; ini_write(); }

/* ENHANCEMENT: PS2 Style reflections are where the PS2 game has them (shine.h). */
static void get_shine(ppu_context* c) { attr_log("get_shine", c); vm_base[(uint32_t)c->gpr[4]] = s_ini["reflections"] == "ps2"; }
static void set_shine(ppu_context* c) { attr_log("set_shine", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["reflections"] = vm_base[(uint32_t)c->gpr[4]] ? "ps2" : "ps3"; ini_write(); shine_apply(); }

static void get_style(ppu_context* c) { attr_log("get_style", c); wrf((uint32_t)c->gpr[4], (float)effects_style()); }
static void set_style(ppu_context* c) { attr_log("set_style", c); if ((int32_t)c->gpr[5] != 2) return;
    const int k = std::clamp((int)lroundf(in_f(c)), 0, 2);
    if (k == 0) return;
    for (const char* key : kStyleKeys) s_ini[key] = k == 2 ? "ps2" : "ps3";
    ini_write(); foliage_apply(); shine_apply(); }

static void get_intro(ppu_context* c) { attr_log("get_intro", c); vm_base[(uint32_t)c->gpr[4]] = s_ini["intro"] != "off"; }
static void set_intro(ppu_context* c) { attr_log("set_intro", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["intro"] = vm_base[(uint32_t)c->gpr[4]] ? "on" : "off"; ini_write(); }
/* The post rows (post.h): the strengths as 0-10 (0 % to 100 %), the
 * anti-aliasing as 0 the game's MLAA, 1 off; all applied at once. */
static void post_apply(void)
{
    post_load();
    rsx_vulkan_set_motion_blur(kz_post_pct[KZ_POST_MOTION_BLUR] > 0);
    rsx_vulkan_set_mlaa(s_ini["antialiasing"] != "off");
    rsx_vulkan_set_glow_strength(kz_post_256(kz_post_pct[KZ_POST_GLOW]));
}
static void get_post_key(ppu_context* c, const char* key) { wrf((uint32_t)c->gpr[4], (float)kz_post_row(atoi(s_ini[key].c_str()))); }
static void set_post_key(ppu_context* c, const char* key) { if ((int32_t)c->gpr[5] != 2) return;
    s_ini[key] = std::to_string(kz_post_from_row((int)lroundf(in_f(c)))); ini_write(); post_apply(); }
static void get_mblur(ppu_context* c) { attr_log("get_mblur", c); get_post_key(c, "motion_blur"); }
static void set_mblur(ppu_context* c) { attr_log("set_mblur", c); set_post_key(c, "motion_blur"); }
static void get_grain(ppu_context* c) { attr_log("get_grain", c); get_post_key(c, "film_grain"); }
static void set_grain(ppu_context* c) { attr_log("set_grain", c); set_post_key(c, "film_grain"); }
static void get_glow(ppu_context* c) { attr_log("get_glow", c); get_post_key(c, "glow"); }
static void set_glow(ppu_context* c) { attr_log("set_glow", c); set_post_key(c, "glow"); }
static void get_aa(ppu_context* c) { attr_log("get_aa", c); wrf((uint32_t)c->gpr[4], s_ini["antialiasing"] == "off" ? 1.0f : 0.0f); }
static void set_aa(ppu_context* c) { attr_log("set_aa", c); if ((int32_t)c->gpr[5] != 2 || !dep_on(PC_DEP_ANTIALIASING)) return;
    s_ini["antialiasing"] = lroundf(in_f(c)) == 1 ? "off" : "mlaa"; ini_write(); post_apply(); }
/* Widescreen and Aspect Ratio at once: the frame's fit to the window (fill: anamorphic to its aspect, or the forced
 * aspect's box), the box itself, and the cameras' aspect (kz_view_update) */
static void aspect_apply(void)
{
    const bool wide = s_ini["widescreen"] != "off";
    const float a = view_aspect_value(s_ini["aspect"].c_str());
    s_aspect_forced = wide && a > 0.0f ? a : 0.0f;
    rsx_vulkan_set_fit(wide);
    rsx_vulkan_set_aspect(s_aspect_forced);
}
static void get_aspect(ppu_context* c) { attr_log("get_aspect", c);
    wrf((uint32_t)c->gpr[4], (float)view_aspect_row(s_ini["aspect"].c_str())); }
static void set_aspect(ppu_context* c) { attr_log("set_aspect", c); if ((int32_t)c->gpr[5] != 2 || !dep_on(PC_DEP_ASPECT)) return;
    s_ini["aspect"] = kViewAspect[std::clamp((int)lroundf(in_f(c)), 0, VIEW_ASPECTS - 1)]; ini_write(); aspect_apply(); }
static void get_wide(ppu_context* c) { attr_log("get_wide", c); vm_base[(uint32_t)c->gpr[4]] = s_widescreen; }
static void set_wide(ppu_context* c) { attr_log("set_wide", c); if ((int32_t)c->gpr[5] != 2) return;
    s_ini["widescreen"] = vm_base[(uint32_t)c->gpr[4]] ? "on" : "off"; ini_write(); view_load(); aspect_apply(); s_deps_dirty = true; }
/* The FOV rows (fov.h): 0 the game's 87, then 70 to 120 by 5. The sliders'
 * positions, 0..1: HUD size 0.5-1.5, HUD position as is. */
static void set_num(const char* key, float v) { char b[32]; snprintf(b, sizeof b, "%.4g", v); s_ini[key] = b; ini_write(); view_load(); }
static void get_fov_key(ppu_context* c, const char* key)
{ wrf((uint32_t)c->gpr[4], (float)fov_row_of(fov_setting(atof(s_ini[key].c_str())))); }
static void set_fov_key(ppu_context* c, const char* key)
{ if ((int32_t)c->gpr[5] != 2) return;
  const double v = fov_row_value((int)lroundf(in_f(c)));
  set_num(key, v > 0.0 ? (float)v : 87.0f); }
static void get_fov(ppu_context* c) { attr_log("get_fov", c); get_fov_key(c, "field_of_view"); }
static void set_fov(ppu_context* c) { attr_log("set_fov", c); set_fov_key(c, "field_of_view"); }
static void get_wfov(ppu_context* c) { attr_log("get_wfov", c); get_fov_key(c, "weapon_fov"); }
static void set_wfov(ppu_context* c) { attr_log("set_wfov", c); set_fov_key(c, "weapon_fov"); }
static void get_hud_size(ppu_context* c) { attr_log("get_hud_size", c); wrf((uint32_t)c->gpr[4], kz_view.hud_scale - 0.5f); }
static void set_hud_size(ppu_context* c) { attr_log("set_hud_size", c); if ((int32_t)c->gpr[5] != 2) return;
    set_num("hud_size", 0.5f + std::clamp(in_f(c), 0.0f, 1.0f)); }
/* ENHANCEMENT: the crosshair's size (crosshair.h): the slider's middle is the
 * game's size, its ends CROSSHAIR_MIN and CROSSHAIR_MAX. */
static void get_xhair(ppu_context* c) { attr_log("get_xhair", c); wrf((uint32_t)c->gpr[4], (float)crosshair_to_slider(kz_view.crosshair_size)); }
static void set_xhair(ppu_context* c) { attr_log("set_xhair", c); if ((int32_t)c->gpr[5] != 2) return;
    set_num("crosshair_size", (float)crosshair_from_slider(in_f(c))); }
static void get_hud_pos(ppu_context* c) { attr_log("get_hud_pos", c); wrf((uint32_t)c->gpr[4], kz_view.hud_pos); }
static void set_hud_pos(ppu_context* c) { attr_log("set_hud_pos", c); if ((int32_t)c->gpr[5] != 2 || !dep_on(PC_DEP_HUD_POSITION)) return;
    set_num("hud_position", std::clamp(in_f(c), 0.0f, 1.0f)); }
/* The option rows made (add_option, with the mouse code below): their widgets */
struct OptRow { uint32_t w; bool slider; };
static OptRow s_opts[128];
static unsigned s_nopts;
/* The rows in use (pc_deps.h), for the menu's KZPCDEP: the getter is the
 * mask, a write is the menu saying it has applied it (s_deps_dirty: a setting
 * a row depends on changed, the menu should look again; lua_binding). The PC
 * screen's row of each PC_DEP_* bit: */
static const int kDepRow[PC_DEP_COUNT] = { 2, 4, 7, 17, 19, 12, 30 };   /* Resolution, Aspect, HUD Position, FSR Sharpness, Anti-aliasing, Reflex, Trophy Sound */
static unsigned deps_mask(void)
{
    const pc_deps_in in = { s_ini["display"].c_str(), s_ini["widescreen"].c_str(), s_ini["upscaler"].c_str(),
                            rsx_vulkan_temporal_active(), rsx_vulkan_reflex_available(), !rsx_vulkan_mlaa_available(),
                            s_ini["trophy_notices"].c_str() };
    return pc_deps_mask(&in);
}
static void get_deps(ppu_context* c) { attr_log("get_deps", c); wrf((uint32_t)c->gpr[4], (float)deps_mask()); }
static void set_deps(ppu_context* c) { attr_log("set_deps", c); if ((int32_t)c->gpr[5] == 2) s_deps_dirty = false; }
/* Quit: Options > Quit Game (the frontend) sets it; true ends the process (main.cpp). */
extern "C" void kz_quit(const char* why);
/* Ready: lua_binding's probe sets it when the state still has a menu
 * script to change (the name is from when the script set it itself). */
static bool s_lua_ready;
static void get_ready(ppu_context* c) { vm_base[(uint32_t)c->gpr[4]] = s_lua_ready; }
static void set_ready(ppu_context* c) { if ((int32_t)c->gpr[5] == 2 && vm_base[(uint32_t)c->gpr[4]]) s_lua_ready = true; }
/* Trace: the Lua below marks events with it (KZ_LUA_TRACE=1 logs them). */
static void get_trace(ppu_context* c) { vm_base[(uint32_t)c->gpr[4]] = 0; }
static void set_trace(ppu_context* c) {
    static const bool on = getenv("KZ_LUA_TRACE") != nullptr; static unsigned n;
    if (on && (int32_t)c->gpr[5] == 2) fprintf(stderr, "[kz-lua] trace %u at %lld ms\n", ++n, now_ms()); }
static void get_quit(ppu_context* c) { attr_log("get_quit", c); vm_base[(uint32_t)c->gpr[4]] = 0; }
static void set_quit(ppu_context* c) { attr_log("set_quit", c);
    if ((int32_t)c->gpr[5] == 2 && vm_base[(uint32_t)c->gpr[4]]) kz_quit("Quit Game"); }
static void get_pads(ppu_context* c) { attr_log("get_pads", c); wrf((uint32_t)c->gpr[4], s_ini["controllers"] == "separate" ? 1.0f : 0.0f); }
static void set_pads(ppu_context* c) { attr_log("set_pads", c); if ((int32_t)c->gpr[5] != 2) return;
    const bool sep = lroundf(in_f(c)) == 1;
    s_ini["controllers"] = sep ? "separate" : "merged"; ini_write(); pad_set_merge(!sep); }

static const uint32_t kClass      = 0x0131E4DC;   /* ControllerConfig's class (func_00501A70) */
static const uint32_t kSysClass   = 0x0131ECD0;   /* gGameSystem's class ("Audio settings" and the rest) */
static const uint32_t kCategory   = KZ_GA(0x00548880);   /* "ControllerConfig" */
static const uint32_t kFloatVtbl  = KZ_GA(0x00552FC8), kBoolVtbl = KZ_GA(0x00552728);
static const uint32_t kToc        = 0x005EE4A0;
static const uint32_t kFakeCode   = 0x00000100;   /* host functions, at addresses no code has */

static void kz_pc_inject_attrs(ppu_context* ctx)
{
    static bool done;
    if (done) return;
    done = true;
    /* The mouse on the player's profile (Pause > Controls > Advanced), and
     * everything on the game system object (gGameSystem, class 0x131ECD0,
     * whose attributes the menus read and write directly, like its "Audio
     * settings"): category "PC settings". The profile's attributes go
     * through the profile's own copy of the values instead. */
    static const struct { uint32_t cls; const char* name; uint32_t vtbl; void (*get)(ppu_context*); void (*set)(ppu_context*); } a[] = {
        { kClass,    "MouseYawSensitivity",   kFloatVtbl, get_yaw,     set_yaw },
        { kClass,    "MousePitchSensitivity", kFloatVtbl, get_pitch,   set_pitch },
        { kClass,    "MouseInvert",           kBoolVtbl,  get_inv,     set_inv },
        { kSysClass, "Display",               kFloatVtbl, get_display, set_display },
        { kSysClass, "Resolution",            kFloatVtbl, get_res,     set_res },
        { kSysClass, "VSync",                 kFloatVtbl, get_vsync,   set_vsync },
        { kSysClass, "FrameRate",             kFloatVtbl, get_fps,     set_fps },
        { kSysClass, "Controllers",           kFloatVtbl, get_pads,    set_pads },
        { kSysClass, "Scale",                 kFloatVtbl, get_scale,   set_scale },
        { kSysClass, "MouseYaw",              kFloatVtbl, get_yaw,     set_yaw },
        { kSysClass, "MousePitch",            kFloatVtbl, get_pitch,   set_pitch },
        { kSysClass, "MouseInvert",           kBoolVtbl,  get_inv,     set_inv },
        { kSysClass, "Overlay",               kBoolVtbl,  get_overlay, set_overlay },
        { kSysClass, "Quit",                  kBoolVtbl,  get_quit,    set_quit },
        { kSysClass, "Ready",                 kBoolVtbl,  get_ready,   set_ready },
        { kSysClass, "Trace",                 kBoolVtbl,  get_trace,   set_trace },
        { kSysClass, "Widescreen",            kBoolVtbl,  get_wide,    set_wide },
        { kSysClass, "Aspect",                kFloatVtbl, get_aspect,  set_aspect },
        { kSysClass, "FOV",                   kFloatVtbl, get_fov,     set_fov },
        { kSysClass, "WeaponFOV",             kFloatVtbl, get_wfov,    set_wfov },
        { kSysClass, "HUDSize",               kFloatVtbl, get_hud_size, set_hud_size },
        { kSysClass, "HUDPosition",           kFloatVtbl, get_hud_pos, set_hud_pos },
        { kSysClass, "CrosshairSize",         kFloatVtbl, get_xhair,   set_xhair },
        { kSysClass, "EffectsStyle",          kFloatVtbl, get_style,   set_style },
        { kSysClass, "Foliage",               kBoolVtbl,  get_foliage, set_foliage },
        { kSysClass, "MuzzleFlash",           kBoolVtbl,  get_flash,   set_flash },
        { kSysClass, "EyeLampGlow",           kBoolVtbl,  get_eyes,    set_eyes },
        { kSysClass, "Reflections",           kBoolVtbl,  get_shine,   set_shine },
        { kSysClass, "IntroMovie",            kBoolVtbl,  get_intro,   set_intro },
        { kSysClass, "TrophyNotices",         kBoolVtbl,  get_tnotice, set_tnotice },
        { kSysClass, "TrophySound",           kBoolVtbl,  get_tsound,  set_tsound },
        { kSysClass, "Anisotropic",           kFloatVtbl, get_aniso,   set_aniso },
        { kSysClass, "Upscaler",              kFloatVtbl, get_upscaler, set_upscaler },
        { kSysClass, "Sharpness",             kFloatVtbl, get_sharp,   set_sharp },
        { kSysClass, "Temporal",              kFloatVtbl, get_temporal, set_temporal },
        { kSysClass, "AntiAliasing",          kFloatVtbl, get_aa,      set_aa },
        { kSysClass, "MotionBlur",            kFloatVtbl, get_mblur,   set_mblur },
        { kSysClass, "FilmGrain",             kFloatVtbl, get_grain,   set_grain },
        { kSysClass, "Glow",                  kFloatVtbl, get_glow,    set_glow },
        { kSysClass, "Speakers",              kFloatVtbl, get_speakers, set_speakers },
        { kSysClass, "Language",              kFloatVtbl, get_language, set_language },
        { kSysClass, "Reflex",                kFloatVtbl, get_reflex,  set_reflex },
        { kSysClass, "Preset",                kFloatVtbl, get_preset,  set_preset },
        { kSysClass, "Deps",                  kFloatVtbl, get_deps,    set_deps },
    };
    const uint32_t pc_cat = guest_str(ctx, "PC settings");
    for (unsigned i = 0; i < sizeof a / sizeof a[0]; i++) {
        const uint32_t cat = a[i].cls == kClass ? kCategory : pc_cat;
        const uint32_t getc = kFakeCode + 8 * i, setc = getc + 4;
        ppu_register_function(getc, a[i].get);
        ppu_register_function(setc, a[i].set);
        const uint32_t opd = guest_alloc(ctx, 16);
        wr32(opd, getc); wr32(opd + 4, kToc); wr32(opd + 8, setc); wr32(opd + 12, kToc);
        const uint32_t attr = guest_alloc(ctx, 0x28);
        if (!opd || !attr) return;
        guest(ctx, func_000A0F38, attr, cat, guest_str(ctx, a[i].name), (uint64_t)-1, 0);
        wr32(attr + 0x00, a[i].vtbl);
        wr32(attr + 0x14, 0);
        wr32(attr + 0x18, opd);     wr32(attr + 0x1C, 0);   /* getter {OPD, this adjust} */
        wr32(attr + 0x20, opd + 8); wr32(attr + 0x24, 0);   /* setter */
        guest(ctx, func_000A14C4, a[i].cls, attr);
        if (g_look_log) { fprintf(stderr, "[kz-attr] %s at %08X:", a[i].name, attr);
            for (int k = 0; k < 0x28; k += 4) fprintf(stderr, " %08X", rd32(attr + k)); fprintf(stderr, "\n"); }
    }
    fprintf(stderr, "[kz] PC options: attributes added (ControllerConfig, PC settings)\n");
}

/* ---- the menu ---------------------------------------------------------- */

/* Lua (4.0) run in every state the generic binding (func_00185100) is
 * called from; each part waits, by its guard, for the script it changes:
 *   - Pause > Controls > Advanced Settings: the list made ten rows long, with
 *     the mouse's sensitivity and invert added;
 *   - the pause menu: a "PC" item after Controls, opening the PC screen;
 *   - the frontend's Options: a "PC" item above Audio, the same screen.
 * The PC screen's rows are attributes added to ControllerConfig (above), on
 * the player's profile; the resolutions are the display's. */
static std::string kz_lua(void)
{
    res_list();
    std::string rv, rl;
    for (size_t i = 0; i < s_res.size(); i++) {
        rv += (i ? ";" : "") + std::to_string(i) + ".0";   /* a float attribute reads back as "1.0" */
        rl += (i ? ";" : "") + std::to_string(s_res[i].first) + "x" + std::to_string(s_res[i].second);
    }
    /* the upscalers this build lacks are named so (their rows still store the choice), and one that applies only at
     * the next start (not the one the game started with; DLSS's device extensions are chosen then) */
    const int tb = rsx_vulkan_temporal_built();
    const std::string fs = !(tb & 1) ? "FSR 3.1 (not built) " : rsx_vulkan_temporal_live(2) ? "FSR 3.1 " : "FSR 3.1 (on restart) ";
    const std::string dl = !(tb & 2) ? "DLSS (not built) " : rsx_vulkan_temporal_live(1) ? "DLSS " : "DLSS (on restart) ";
    const std::string tl = fs + "Quality;" + fs + "Balanced;" + fs + "Performance;" + fs + "Native AA;" +
                           dl + "Quality;" + dl + "Balanced;" + dl + "Performance;" + (tb & 2 ? "DLAA" : "DLAA (not built)");
    /* the post strengths' rows (post.h): 0 % to 100 %, 100 the game's */
    std::string kPct, kPctL;
    for (int r = 0; r <= 10; r++) {
        kPct += (r ? ";" : "") + std::to_string(r) + ".0";
        kPctL += (r ? ";" : "") + std::to_string(r * 10) + (r == 10 ? "% (Original)" : "%");
    }
    kPct += "|" + kPctL;
    /* the rows that depend on another (pc_deps.h), by PC_DEP_* bit, highest first */
    std::string dep_bits, dep_rows;
    for (int k = PC_DEP_COUNT - 1; k >= 0; k--) {
        dep_bits += std::to_string(1u << k) + (k ? ", " : "");
        dep_rows += std::to_string(kDepRow[k]) + (k ? ", " : "");
    }
    std::string L =
    "if not KZPCROWS then\n"
    /* each row's widget, kept to grey it out (KZPCDEP) */
    " KZPCR = function(i, w) KZPCW[i] = w KZPCB:SetItem(i, 0, w) end\n"
    /* The dependent rows greyed out while the setting they depend on makes
     * them do nothing (the mask: PC settings.Deps). Runs from KZPCROWS and
     * when the host asks (lua_binding: a setting changed); the Deps write
     * tells the host it ran. The rows' values need nothing: each row reads
     * its attribute as it is drawn (a preset's rows follow at once). */
    " KZPCDEP = function()\n"
    "  if not KZPCB then return end\n"
    "  gGameSystem:SetAttribute('PC settings.Deps', '0')\n"
    "  local m = tonumber(gGameSystem:GetAttribute('PC settings.Deps')) or " + std::to_string((1u << PC_DEP_COUNT) - 1) + "\n"
    "  local bits, rows = { " + dep_bits + " }, { " + dep_rows + " }\n"
    "  for k = 1, " + std::to_string(PC_DEP_COUNT) + " do\n"
    "   local w = KZPCW[rows[k]]\n"
    "   if m >= bits[k] then m = m - bits[k] if w then w:SetEnabled(TRUE) end\n"
    "   elseif w then w:SetEnabled(FALSE) end\n"
    "  end\n"
    " end\n"
    " KZPCROWS = function(b)\n"
    "  KZPCB = b KZPCW = {}\n"
    "  local p = gGameSystem\n"
    "  KZPCR(0, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Preset|0.0;1.0;2.0;3.0;4.0|Custom;Original (PS3);Performance;Balanced;Quality', 'Preset'))\n"
    "  KZPCR(1, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Display|0.0;1.0;2.0|Window;Borderless;Fullscreen', 'Display Mode'))\n"
    "  KZPCR(2, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Resolution|" + rv + "|" + rl + "', 'Resolution'))\n"
    "  KZPCR(3, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Widescreen|true;false|$Conditions.On$;$Conditions.Off$', 'Widescreen'))\n"
    "  KZPCR(4, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Aspect|0.0;1.0;2.0;3.0;4.0;5.0|Auto (Window);4:3;16:10;16:9;21:9;32:9', 'Aspect Ratio'))\n"
    "  KZPCR(5, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.FOV|0.0;1.0;2.0;3.0;4.0;5.0;6.0;7.0;8.0;9.0;10.0;11.0|87 (Original);70;75;80;85;90;95;100;105;110;115;120', 'Field of View'))\n"
    "  KZPCR(6, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.WeaponFOV|0.0;1.0;2.0;3.0;4.0;5.0;6.0;7.0;8.0;9.0;10.0;11.0|87 (Original);70;75;80;85;90;95;100;105;110;115;120', 'Weapon Field of View'))\n"
    "  KZPCR(7, gMenu:AddAttributeSliderHD(0, 0, 0, 0, 5, 0.5, p, 'PC settings.HUDPosition', 'HUD Position'))\n"
    "  KZPCR(8, gMenu:AddAttributeSliderHD(0, 0, 0, 0, 5, 0.5, p, 'PC settings.HUDSize', 'HUD Size'))\n"
    "  KZPCR(9, gMenu:AddAttributeSliderHD(0, 0, 0, 0, 5, 0.5, p, 'PC settings.CrosshairSize', 'Crosshair Size'))\n"
    "  KZPCR(10, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.VSync|0.0;1.0;2.0;3.0|On;Off;Adaptive;FIFO (VRR)', 'V-Sync'))\n"
    "  KZPCR(11, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.FrameRate|0.0;1.0;2.0;3.0;4.0;5.0;6.0|30;60;120;144;165;240;Unlimited', 'Frame Rate Limit'))\n"
    "  KZPCR(12, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Reflex|0.0;1.0;2.0|$Conditions.Off$;$Conditions.On$;On + Boost', '" +
        std::string(rsx_vulkan_reflex_available() ? "NVIDIA Reflex" : "NVIDIA Reflex (not available)") + "'))\n"
    "  KZPCR(13, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Controllers|0.0;1.0|Any is Player 1;One per Player', 'Controllers'))\n"
    "  KZPCR(14, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Scale|0.0;1.0;2.0;3.0;4.0|50%;75%;100%;150%;200%', 'Internal Resolution'))\n"
    "  KZPCR(15, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Anisotropic|0.0;1.0;2.0;3.0;4.0;5.0|Original;Off;2x;4x;8x;16x', 'Anisotropic Filtering'))\n"
    "  KZPCR(16, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Upscaler|0.0;1.0|Bilinear;AMD FSR 1', 'Upscaling'))\n"
    "  KZPCR(17, gMenu:AddAttributeSliderHD(0, 0, 0, 0, 5, 0.5, p, 'PC settings.Sharpness', 'FSR Sharpness'))\n"
    "  KZPCR(18, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Temporal|0.0;1.0;2.0;3.0;4.0;5.0;6.0;7.0;8.0|"
        "$Conditions.Off$;" + tl + "', 'Temporal Upscaler'))\n"
    "  KZPCR(19, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.AntiAliasing|0.0;1.0|Original (MLAA);$Conditions.Off$', 'Anti-aliasing'))\n"
    "  KZPCR(20, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.MotionBlur|" + kPct + "', 'Motion Blur'))\n"
    "  KZPCR(21, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.FilmGrain|" + kPct + "', 'Film Grain'))\n"
    "  KZPCR(22, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Glow|" + kPct + "', 'Glow'))\n"
    "  KZPCR(23, gMenu:AddAttributeSliderHD(0, 0, 0, 0, 5, 0.5, p, 'PC settings.MouseYaw', 'Mouse Left/Right Sensitivity'))\n"
    "  KZPCR(24, gMenu:AddAttributeSliderHD(0, 0, 0, 0, 5, 0.5, p, 'PC settings.MousePitch', 'Mouse Up/Down Sensitivity'))\n"
    "  KZPCR(25, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.MouseInvert|true;false|$Conditions.On$;$Conditions.Off$', 'Mouse Invert Look'))\n"
    "  KZPCR(26, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Speakers|0.0;1.0;2.0|Stereo;5.1;7.1', 'Audio Output (on restart)'))\n"
    "  KZPCR(27, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Language|0.0;1.0;2.0;3.0;4.0|System;English (US);English (UK);French;Spanish', 'Language (on restart)'))\n"
    "  KZPCR(28, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.IntroMovie|true;false|$Conditions.On$;$Conditions.Off$', 'Opening Movie (on restart)'))\n"
    "  KZPCR(29, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.TrophyNotices|true;false|$Conditions.On$;$Conditions.Off$', 'Trophy Notices'))\n"
    "  KZPCR(30, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.TrophySound|true;false|$Conditions.On$;$Conditions.Off$', 'Trophy Sound'))\n"
    "  KZPCR(31, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.EffectsStyle|0.0;1.0;2.0|Custom;PS3 Style;PS2 Style', 'Effects Style (on restart)'))\n"
    "  KZPCR(32, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Foliage|false;true|PS3 Style;PS2 Style', 'Foliage'))\n"
    "  KZPCR(33, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.MuzzleFlash|false;true|PS3 Style;PS2 Style', 'Muzzle Flash (on restart)'))\n"
    "  KZPCR(34, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.EyeLampGlow|false;true|PS3 Style;PS2 Style', 'Eye and Lamp Glow (on restart)'))\n"
    "  KZPCR(35, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Reflections|false;true|PS3 Style;PS2 Style', 'Reflections'))\n"
#ifndef _WIN32   /* MangoHUD is a Linux Vulkan layer (under Proton: mangohud %command%) */
    "  KZPCR(36, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'PC settings.Overlay|false;true|Off;MangoHUD', 'Performance Overlay (on restart)'))\n"
#endif
    "  KZPCDEP()\n"
    " end\n"
    "end\n"
    /* Pause > Controls > Advanced Settings */
    "if ControllerConfigAdvancedEntry and not KZPC then\n"
    " KZPC = 1\n"
    " local e = ControllerConfigAdvancedEntry\n"
    " ControllerConfigAdvancedEntry = function()\n"
    "  %e()\n"
    "  local p = gGamePlayInfo:GetPlayerProfile(CURRENT_SELECTED_PLAYER)\n"
    "  local b = gControllerAdvanced.ListBox\n"
    "  b:SetItem(7, 0, gMenu:AddAttributeSlider(0, 0, 0, 0, 5, 0.5, p, 'ControllerConfig.MouseYawSensitivity', 'Mouse Left/Right Sensitivity'))\n"
    "  b:SetItem(8, 0, gMenu:AddAttributeSlider(0, 0, 0, 0, 5, 0.5, p, 'ControllerConfig.MousePitchSensitivity', 'Mouse Up/Down Sensitivity'))\n"
    "  b:SetItem(9, 0, gMenu:AddAttributeEditHD(0, 0, 0, 0, p, 'ControllerConfig.MouseInvert|true;false|$Conditions.On$;$Conditions.Off$', 'Mouse Invert Look'))\n"
    " end\n"
    " ControllerConfigAdvancedInit = function()\n"
    "  gMenu:SetAdjust(ADJUST_TO_TOP)\n"
    "  MENU:SetTextFormat(FONT_TITLE, CENTER, CENTER)\n"
    "  MENU:AddText(0, 0, 512, 80, '<line align=center>$PauseMenu.PauseTitle')\n"
    "  gMenu:SetTextFormat(gTypefaces.ItemList, LEFT, CENTER)\n"
    "  local y = B.B2.first_item_y\n"
    "  if gGameSystem:IsWideScreen() then y = y - 30 end\n"
    "  gControllerAdvanced.ListBox = gMenu:AddListBox(B.B2.item_x, y, B.B2.item_width, 10 * 30)\n"
    "  gControllerAdvanced.ListBox:SetBackgroundImagesHD('Ingame_background', 'Ingame_background_selected', 'Ingame_background', B.B2.background_x_offset, B.B2.background_y_offset)\n"
    "  gControllerAdvanced.ListBox:SetItemHeight(30)\n"
    " end\n"
    "end\n"
    /* The Trophies page (trophy_list.h), in the pause menu and in the frontend's Extras: KZTRDATA is handed in by the
     * host (lua_binding). Its rows are two columns that only scroll (no value to change, so no arrows): the grade and
     * name, and at the row's right end the day or "Locked"; under the list, centred, the selected trophy's
     * description, or the message that the trophy set was not found. Back returns to the menu that opened it.
     * Cells are SetAlignedTextItem's with align 0 (left) and 2 (right), as the game's Statistics page: an AddTextItem
     * keeps align -1, whose first line is centred in a box of the unscaled text width while the glyphs are scaled to
     * the aspect (func_00106598), so a longer row started further right. A column spans from its offset to the next
     * one's, the last to the list's right end (func_002622A8). No selection indent: every row starts at one x. The
     * list is 20 units right of the game's (its rows' text then starts where the page title's does: the header's
     * x 64 draws at 210 px of 1280, a list's at 160) and its bars 20 units further left, still from the screen's
     * edge; 40 units narrower, the day ends as far from the right edge as the names start from the left. A right
     * cell is made under the RIGHT format: its box is placed by the format at the measured (unscaled) width, so under
     * LEFT a longer day ended further right. Cells wrap at their span by the unscaled width, so they are
     * single-line (SetTextMultilineAllowed, func_00261334): a long name wrapped though it fitted. */
    "if not KZTRMAKE then\n"
    " KZTRMAKE = function(S, h, rows)\n"
    "  gMenu:SetTextFormat(gTypefaces.ItemList, LEFT, CENTER)\n"
    "  gMenu:SetSelectionIndent(0)\n"
    "  S.ListBox = gMenu:AddListBox(B.B2.item_x + 20, B.B2.first_item_y, B.B2.item_width - 40, h * rows)\n"
    "  S.ListBox:SetScrollable(SCROLLING.UPDOWN)\n"
    "  S.ListBox:SetItemHeight(h)\n"
    "  gMenu:SetTextFormat(gTypefaces.ItemList, CENTER, CENTER)\n"
    "  S.Desc = gMenu:AddText(B.B2.item_x + 20, B.B2.first_item_y + h * rows + 12, B.B2.item_width - 40, 60, '')\n"
    " end\n"
    " KZTRDESC = function(S, t) S.Desc:SetText('<line align=center>' .. t) end\n"
    " KZTRFILL = function(S)\n"
    "  S.ListBox:Clear()\n"
    "  gMenu:SetTextFormat(gTypefaces.ItemList, LEFT, CENTER)\n"
    "  gMenu:SetSelectionIndent(0)\n"
    /* after Clear, which drops the columns too; the second is the list's last 100 units */
    "  S.ListBox:SetColumn(0, 0, -1, '', '')\n"
    "  S.ListBox:SetColumn(1, B.B2.item_width - 40 - 100, 1, '', '')\n"
    "  local d, i = KZTRDATA, 1\n"
    "  while d and i <= d.n do\n"
    "   gMenu:SetTextFormat(gTypefaces.ItemList, LEFT, CENTER)\n"
    "   S.ListBox:SetAlignedTextItem(i - 1, 0, d[i].l, 0)\n"
    "   gMenu:SetTextFormat(gTypefaces.ItemList, RIGHT, CENTER)\n"
    "   S.ListBox:SetAlignedTextItem(i - 1, 1, d[i].v, 2)\n"
    "   S.ListBox:SetTextMultilineAllowed(i - 1, 0, FALSE) S.ListBox:SetTextMultilineAllowed(i - 1, 1, FALSE)\n"
    "   i = i + 1\n"
    "  end\n"
    "  S.Sel = -1\n"
    "  KZTRDESC(S, d and d.missing or '')\n"
    " end\n"
    " KZTRUPDATE = function(S)\n"
    "  local d, i = KZTRDATA, S.ListBox:GetSelectedItemIndex()\n"
    "  if d and i ~= S.Sel then S.Sel = i if d[i + 1] then KZTRDESC(S, d[i + 1].d) end end\n"
    "  if gMenu:IsPressed(JOY_CANCEL) then gMenu:PlaySound(SOUND_BACK) gMenu:ReturnToPreviousSafeMenu() end\n"
    " end\n"
    "end\n"
    /* the pause menu */
    "if gPauseMenu and BASE_CLASS and not KZPCP then\n"
    " KZPCP = 1\n"
    " gScreenPC = BASE_CLASS:CreateMenu('ScreenPC')\n"
    " gScreenPC.Init = function(self)\n"
    "  BASE_CLASS.Init(self)\n"
    "  gMenu:SetTextFormat(gTypefaces.ItemList, LEFT, CENTER)\n"
    "  self.ListBox = gMenu:AddListBox(B.B2.item_x, B.B2.first_item_y, B.B2.item_width, 30 * 10)\n"
    "  self.ListBox:SetScrollable(SCROLLING.UPDOWN)\n"
    "  self.ListBox:SetBackgroundImagesHD('Ingame_background', 'Ingame_background_selected', 'Ingame_background', B.B2.background_x_offset, B.B2.background_y_offset)\n"
    "  self.ListBox:SetItemHeight(30)\n"
    "  self.TITLE = 'PC'\n"
    " end\n"
    " gScreenPC.Entry = function(self)\n"
    "  BASE_CLASS.Entry(self)\n"
    "  self.ListBox:Clear()\n"
    "  gMenu:SetTextFormat(gTypefaces.ItemList, LEFT, CENTER)\n"
    "  KZPCROWS(self.ListBox)\n"
    " end\n"
    /* the Trophies page in the pause menu (KZTRMAKE above) */
    " gScreenTrophies = BASE_CLASS:CreateMenu('ScreenTrophies')\n"
    " gScreenTrophies.Init = function(self)\n"
    "  BASE_CLASS.Init(self)\n"
    "  KZTRMAKE(self, 30, 8)\n"
    "  self.ListBox:SetBackgroundImagesHD('Ingame_background', 'Ingame_background_selected', 'Ingame_background', B.B2.background_x_offset - 20, B.B2.background_y_offset)\n"
    "  self.TITLE = " + tl::lua_str(tl::words().page) + "\n"
    "  self.FOOTER = '$FrontEnd.UpDown$  $FrontEnd.Back$'\n"
    " end\n"
    " gScreenTrophies.Entry = function(self)\n"
    "  if KZTRDATA then self.TITLE = KZTRDATA.title end\n"
    "  BASE_CLASS.Entry(self)\n"
    "  KZTRFILL(self)\n"
    " end\n"
    " gScreenTrophies.Update = function(self) KZTRUPDATE(self) end\n"
    " gPauseMenu.InitMenuItems = function(self)\n"
    "  local b = self.ListBox\n"
    /* the text format the game's own menu set once in Init (MenuScript.Pause):
     * remade on Entry, back from a submenu the items took the submenu's and
     * came out empty */
    "  gMenu:SetTextFormat(gTypefaces.ItemList, CENTER, CENTER)\n"
    /* once per list box, whoever calls it and however often: pausing and
     * unpausing fast could make the items twice */
    "  b:Clear()\n"
    "  gGameSystem:SetAttribute('PC settings.Trace', 'True')\n"
    "  b:AddTextItem('$PauseMenu.Resume') b:SetItemCookie(0, 0)\n"
    "  b:AddTextItem('$PauseMenu.Audio') b:SetItemCookie(1, 2)\n"
    "  b:AddTextItem('$PauseMenu.Controls') b:SetItemCookie(2, 3)\n"
    "  b:AddTextItem('PC') b:SetItemCookie(3, 7)\n"
    "  b:AddTextItem(" + tl::lua_str(tl::words().page) + ") b:SetItemCookie(4, 8)\n"
    "  b:AddTextItem('$PauseMenu.Restart') b:SetItemCookie(5, 4)\n"
    "  b:AddTextItem('$PauseMenu.Quit') b:SetItemCookie(6, 5)\n"
    "  if not gGameSystem:IsSubmission() then b:AddTextItem('Debug Options') b:SetItemCookie(7, 6) end\n"
    " end\n"
    /* made again each time the menu opens: a menu opened while the game was
     * still loading (pausing to skip the intro) also got the game's own items
     * after these, twice the list */
    " local entry = gPauseMenu.Entry\n"
    " gPauseMenu.Entry = function(self) %entry(self) if self.ListBox then self:InitMenuItems() end end\n"
    " local sub = gPauseMenu.InitSubMenus\n"
    " gPauseMenu.InitSubMenus = function(self) %sub(self) self.gScreenPC = gScreenPC self.gScreenTrophies = gScreenTrophies end\n"
    " local sel = gPauseMenu.SelectPressed\n"
    " gPauseMenu.SelectPressed = function(self)\n"
    "  if self.ListBox:GetSelectedItemCookie() == 7 then gMenu:PlaySound(SOUND_SELECT) self.gScreenPC:Switch(TRUE)\n"
    "  elseif self.ListBox:GetSelectedItemCookie() == 8 then gMenu:PlaySound(SOUND_SELECT) self.gScreenTrophies:Switch(TRUE)\n"
    "  else %sel(self) end\n"
    " end\n"
    " if gPauseMenu.ListBox then\n"   /* the menu was already made: make its items again */
    "  gPauseMenu.ListBox:Clear()\n"
    "  gPauseMenu:InitMenuItems()\n"
    "  gPauseMenu.gScreenPC = gScreenPC\n"
    "  gPauseMenu.gScreenTrophies = gScreenTrophies\n"
    " end\n"
    "end\n"
    /* the frontend's Options */
    "if ScreenSettingsInit and gScreenSettings and gMainMenu and not KZPCF then\n"
    " KZPCF = 1\n"
    " gScreenPC = {}\n"
    " ScreenPCInit = function()\n"
    "  gMenu:SetTextFormat(gTypefaces.ItemList, LEFT, CENTER)\n"
    "  gMenu:SetSelectionIndent(B.B2.item_indent)\n"
    "  gScreenPC.ListBox = gMenu:AddListBox(B.B2.item_x, B.B2.first_item_y, B.B2.item_width, 7 * B.B2.get_item_height())\n"
    "  gScreenPC.ListBox:SetScrollable(SCROLLING.UPDOWN)\n"
    "  gScreenPC.ListBox:SetBackgroundImagesHD(B.B2.get_background_image(), B.B2.get_background_img_selected(), B.B2.get_background_img_empty(), B.B2.background_x_offset, B.B2.background_y_offset)\n"
    "  gScreenPC.ListBox:SetItemHeight(B.B2.get_item_height())\n"
    " end\n"
    " ScreenPCEntry = function()\n"   /* rows on the profile are made on entry, like Advanced Settings' */
    "  gScreenPC.ListBox:Clear()\n"
    "  gMenu:SetTextFormat(gTypefaces.ItemList, LEFT, CENTER)\n"
    "  KZPCROWS(gScreenPC.ListBox)\n"
    "  gHeaderFooter:Show()\n"
    "  gHeaderFooter:SetTitle('PC', '')\n"
    "  gHeaderFooter:SetTitleLeftAlign(B.B2.headerfooter_title_align_x)\n"
    "  gHeaderFooter:SetControlsText('$FrontEnd.LeftRight$  $FrontEnd.UpDown$  $FrontEnd.Back$')\n"
    " end\n"
    " ScreenPCUpdate = function()\n"
    "  if gMenu:IsPressed(JOY_SELECT) then gMenu:PlaySound(SOUND_SELECT)\n"
    "  elseif gMenu:IsPressed(JOY_CANCEL) then\n"
    "   if gScreenPC.ListBox:HasChangedAttributes(0) then\n"
    "    ScreenSelectProfile.PrepareProfile()\n"
    "    SaveProfile.Begin(gGamePlayInfo:GetPlayerProfile(0), ProfileSaveSuccess, ProfileSaveFailed, TRUE)\n"
    "   end\n"
    "   gMenu:PlaySound(SOUND_BACK) gMenu:ReturnToPreviousSafeMenu()\n"
    "  end\n"
    " end\n"
    " ScreenSettingsInit = function()\n"
    "  gMenu:SetTextFormat(gTypefaces.SubMenuList, LEFT, CENTER)\n"
    "  local y = MAIN_ITEMS_Y\n"
    "  local x = gMainMenu.Settings:GetTextLeft()\n"
    "  local lang = gGameSystem:IsSCEE() or gGameSystem:IsSCEA()\n"
    "  local S = gScreenSettings\n"
    "  S.Quit = gMenu:AddAlignedText(x, y, 512, SUBITEM_VSPACING, 'Quit Game', 0)\n"
    "  y = y - SUBITEM_VSPACING\n"
    "  S.Statistics = gMenu:AddAlignedText(x, y, 512, SUBITEM_VSPACING, '$FrontEnd.ProfileDetailsStatistics', 0)\n"
    "  y = y - SUBITEM_VSPACING\n"
    "  if lang then S.Language = gMenu:AddAlignedText(x, y, 512, SUBITEM_VSPACING, '$FrontEnd.Language', 0) y = y - SUBITEM_VSPACING end\n"
    "  S.Audio = gMenu:AddAlignedText(x, y, 512, SUBITEM_VSPACING, '$FrontEnd.Audio', 0)\n"
    "  y = y - SUBITEM_VSPACING\n"
    "  S.PC = gMenu:AddAlignedText(x, y, 512, SUBITEM_VSPACING, 'PC', 0)\n"
    "  if lang then S.Language:SetHiddenRect(x, MAIN_HEADER_Y, 512, 40) end\n"
    "  S.Audio:SetHiddenRect(x, MAIN_HEADER_Y, 512, 40)\n"
    "  S.PC:SetHiddenRect(x, MAIN_HEADER_Y, 512, 40)\n"
    "  S.Quit:SetHiddenRect(x, MAIN_HEADER_Y, 512, 40)\n"
    "  S.mTextLeft = x\n"
    "  if lang then S.Language:SetBackgroundImageHD('', 'SubMenuList_C', -100, 0) end\n"
    "  S.Audio:SetBackgroundImageHD('', 'SubMenuList_C', -100, 0)\n"
    "  S.PC:SetBackgroundImageHD('', 'SubMenuList_C', -100, 0)\n"
    "  S.Statistics:SetBackgroundImageHD('', 'SubMenuList_C', -100, 0)\n"
    "  S.Quit:SetBackgroundImageHD('', 'SubMenuList_C', -100, 0)\n"
    "  S.Selection = gMenu:CreateSelection()\n"
    "  S.Selection:SetStyle(INVISIBLE, COLOR_SELECTION)\n"
    "  S.Selection:AddSubMenu(S.PC, 'ScreenPC')\n"
    "  S.Selection:AddSubMenu(S.Audio, 'ScreenAudio')\n"
    "  if lang then S.Selection:AddSubMenu(S.Language, 'ScreenLanguage') end\n"
    "  S.Selection:AddSubMenu(S.Statistics, 'ScreenProfileStats')\n"
    "  S.Selection:AddItem(S.Quit)\n"
    "  S.Selection:Select(S.PC)\n"   /* the topmost item, as in every other submenu */
    " end\n"
    " local su = ScreenSettingsUpdate\n"
    " ScreenSettingsUpdate = function()\n"   /* Quit Game: through the PC settings' Quit attribute */
    "  if gMenu:IsPressed(JOY_SELECT) and gScreenSettings.Selection:IsSelected(gScreenSettings.Quit) then\n"
    "   gMenu:PlaySound(SOUND_SELECT) gGameSystem:SetAttribute('PC settings.Quit', 'True')\n"
    "  else %su() end\n"
    " end\n"
    " gScreenSettings.UpdateTextPos = function()\n"
    "  gMainMenu.Settings:LocalizeText()\n"
    "  local x = gMainMenu.Settings:GetTextLeft() + 7\n"
    "  local S = gScreenSettings\n"
    "  if x ~= S.mTextLeft then\n"
    "   local y = MAIN_ITEMS_Y\n"
    "   if S.Quit then S.Quit:MoveTo(x, y, 0) y = y - SUBITEM_VSPACING end\n"
    "   S.Statistics:MoveTo(x, y, 0) y = y - SUBITEM_VSPACING\n"
    "   if S.Language then S.Language:MoveTo(x, y, 0) y = y - SUBITEM_VSPACING end\n"
    "   S.Audio:MoveTo(x, y, 0) y = y - SUBITEM_VSPACING\n"
    "   if S.PC then S.PC:MoveTo(x, y, 0) end\n"
    "  end\n"
    "  S.mTextLeft = x\n"
    " end\n"
    "end\n"
    /* the frontend's Extras: the game's items (MenuScript.FrontEnd's ScreenExtrasInit, made again here) with
     * "Trophies" above Intro, opening the Trophies page (KZTRMAKE); Extras opens on its topmost visible item
     * (Movies 1 and 2 are hidden) */
    "if ScreenExtrasInit and gScreenExtras and gMainMenu and not KZEXT then\n"
    " KZEXT = 1\n"
    " gScreenTrophies = {}\n"
    " ScreenTrophiesInit = function()\n"
    "  KZTRMAKE(gScreenTrophies, B.B2.get_item_height(), 5)\n"
    "  gScreenTrophies.ListBox:SetBackgroundImagesHD(B.B2.get_background_image(), B.B2.get_background_img_selected(), B.B2.get_background_img_empty(), B.B2.background_x_offset - 20, B.B2.background_y_offset)\n"
    " end\n"
    " ScreenTrophiesEntry = function()\n"
    "  KZTRFILL(gScreenTrophies)\n"
    "  gHeaderFooter:Show()\n"
    "  gHeaderFooter:SetTitle(KZTRDATA and KZTRDATA.title or " + tl::lua_str(tl::words().page) + ", '')\n"
    "  gHeaderFooter:SetTitleLeftAlign(B.B2.headerfooter_title_align_x)\n"
    "  gHeaderFooter:SetControlsText('$FrontEnd.UpDown$  $FrontEnd.Back$')\n"
    " end\n"
    " ScreenTrophiesUpdate = function() KZTRUPDATE(gScreenTrophies) end\n"
    " ScreenExtrasInit = function()\n"
    "  gMenu:SetTextFormat(gTypefaces.SubMenuList, RIGHT, CENTER)\n"
    "  local S, w, V = gScreenExtras, 512, SUBITEM_VSPACING\n"
    "  local x, y = gMainMenu.Extras:GetTextRight() - w, MAIN_ITEMS_Y\n"
    "  S.BotBattle = gMenu:AddAlignedText(x, y, w, V, '$FrontEnd.BotBattle', 2) y = y - V\n"
    "  S.Credits = gMenu:AddAlignedText(x, y, w, V, '$FrontEnd.Credits', 2) y = y - V\n"
    "  S.Intro = gMenu:AddAlignedText(x, y, w, V, '$FrontEnd.GameIntro', 2) y = y - V\n"
    "  S.Trophies = gMenu:AddAlignedText(x, y, w, V, " + tl::lua_str(tl::words().page) + ", 2) y = y - V\n"
    "  S.Movies2 = gMenu:AddAlignedText(x, y, w, V, 'Movies 2', 2) y = y - V\n"
    "  S.Movies1 = gMenu:AddAlignedText(x, y, w, V, 'Movies 1', 2)\n"
    "  local t = { S.Movies1, S.Movies2, S.Trophies, S.Intro, S.Credits, S.BotBattle }\n"
    "  S.Selection = gMenu:CreateSelection()\n"
    "  S.Selection:SetStyle(INVISIBLE, COLOR_SELECTION)\n"
    "  for i = 1, 6 do\n"
    "   t[i]:SetHiddenRect(x, MAIN_HEADER_Y, w, 40)\n"
    "   t[i]:SetBackgroundImageHD('', 'SubMenuList_C', 330, 0)\n"
    "   S.Selection:AddItem(t[i])\n"
    "  end\n"
    "  S.Selection:Select(S.Trophies)\n"
    "  for i = 1, 2 do t[i]:SetInactiveColor('00000000') t[i]:SetEnabled(FALSE) t[i]:SetVisibility(0) t[i]:SetActive(FALSE) end\n"
    " end\n"
    " local ee = ScreenExtrasEntry\n"   /* the game's Entry moves its items (by the item's width); Trophies with them */
    " ScreenExtrasEntry = function()\n"
    "  %ee()\n"
    "  gScreenExtras.Trophies:MoveTo(gMainMenu.Extras:GetTextRight() - 512 - 6, MAIN_ITEMS_Y - 3 * SUBITEM_VSPACING, 0)\n"
    " end\n"
    " local eu = ScreenExtrasUpdate\n"
    " ScreenExtrasUpdate = function()\n"
    "  if gMenu:IsPressed(JOY_SELECT) and gScreenExtras.Selection:IsSelected(gScreenExtras.Trophies) then\n"
    "   gMenu:PlaySound(SOUND_SELECT) gMenu:SwitchToMenu('ScreenTrophies', TRUE)\n"
    "  else %eu() end\n"
    " end\n"
    "end\n";
    return L;
}

/* ---- menus with the mouse --------------------------------------------- *
 *
 * The menus pick from list boxes (the pause menu; gMenu:AddListBox, native
 * func_00275978) and selections (the frontend; below). A list box: +0x00
 * vtable 0x567340, +0x38 1.0 while shown, +0x50..+0x5C the rectangle (x0, y0,
 * x1, y1) in the menus' 512x450 layout space, +0x104 item count, +0x128 item
 * height, +0x12C the selected item. With no player tick for a moment (a menu,
 * a movie, a load) the pointer is free: the item under it is stepped to,
 * left click = X, right click = O, the wheel = up/down (or the selection's
 * own keys), and dragging with the left button held steps a slider.
 * ponytail: lists are taken unscrolled; a list longer than its box selects
 * by its visible rows as if the first item were on top. */
static uint32_t s_boxes[64];
static unsigned s_nboxes;

static void add_list_box(ppu_context* ctx)
{
    func_00275978(ctx);
    s_boxes[s_nboxes++ % 64] = (uint32_t)ctx->gpr[3];
}

/* Selections (gMenu:CreateSelection, func_0026D03C) are the frontend's
 * menus: +0x08 group count, +0x10 groups (0x10 each: item count, -, items
 * {widget, name} x8 bytes, selected item), +0x18 the current group. Their
 * items are draw objects with the same +0x38 / +0x50 fields as a list box. */
static uint32_t s_sels[128];
static unsigned s_nsels;

static void create_selection(ppu_context* ctx)
{
    func_0026D03C(ctx);
    s_sels[s_nsels++ % 128] = (uint32_t)ctx->gpr[3];
}

/* Selection:Update(prev key, next key) (func_00276DC0) runs every frame for
 * each selection the menu is driving -- in a submenu both the submenu's
 * (up/down) and the main bar's (left/right) -- and says with which keys
 * each one moves. Hover may steer any of them. */
struct LiveSel { uint32_t sel; int prev, next; long long ms; };
static LiveSel s_live[8];

static void hover_select(ppu_context* ctx, uint32_t sel);   /* below, with hover */
static void selection_update(ppu_context* ctx)
{
    const uint32_t sel = (uint32_t)ctx->gpr[3];
    const long long t = now_ms();
    LiveSel* slot = &s_live[0];
    for (LiveSel& l : s_live) {
        if (l.sel == sel) { slot = &l; break; }
        if (l.ms < slot->ms) slot = &l;   /* else the stalest */
    }
    *slot = { sel, (int)ctx->gpr[4], (int)ctx->gpr[5], t };
    if (ctx->gpr[4] == 2) hover_select(ctx, sel);   /* up/down: a submenu */
    func_00276DC0(ctx);
}
static const LiveSel* live_sel(uint32_t sel)
{
    const long long t = now_ms();
    for (const LiveSel& l : s_live) if (l.sel && l.sel == sel && t - l.ms < 200) return &l;
    return nullptr;
}

/* A disabled item is skipped too: the frontend's Extras keeps its hidden,
 * disabled Movies 2 at the row Trophies is drawn on (+0x38 still 1.0), and
 * hover on it stepped toward an item the selection never lands on. */
static bool shown(uint32_t w) { return w && rdf(w + 0x38) == 1.0f && menu_widget_enabled(vm_base[w + MENU_WIDGET_ENABLED_BYTE]); }
static bool inside(uint32_t w, float vx, float vy)
{
    return vx >= rdf(w + 0x50) && vx < rdf(w + 0x58) && vy >= rdf(w + 0x54) && vy < rdf(w + 0x5C);
}

/* Hover: the item under the pointer becomes the goal, and the game's thread
 * selects it (hover_select). */
struct Goal { uint32_t sel, grp; int target, steps; bool then_x; int at; };   /* then_x: a click, X once there; at: the index a step left */
static Goal s_goal;

/* A submenu's hovered item is selected at once, here on the game's thread
 * just before Selection:Update, as a PC menu does: Update draws the
 * highlight (+0x42) from the index, and the move sound is the one it plays
 * for a key (func_002745A8). Stepped with the d-pad instead, the highlight
 * trailed the pointer by up to a second on a fast sweep: Update takes a key
 * only on its press, and injected presses 30 ms apart merged into one held
 * key. The main bar is still stepped (menu_mouse): its tabs open their
 * submenus on the key, and a written index only moved the bar's highlight. */
static void hover_select(ppu_context* ctx, uint32_t sel)
{
    const Goal g = s_goal;   /* menu_mouse's thread writes it: check all of it */
    const int cg = (int)rd32(sel + 0x18);
    if (g.sel != sel || !g.grp || cg < 0 || cg >= (int)rd32(sel + 0x08) || g.grp != rd32(sel + 0x10) + 0x10u * cg) return;
    if (g.target < 0 || g.target >= (int)rd32(g.grp) || g.target == (int)rd32(g.grp + 0x0C)) return;
    if (!shown(rd32(rd32(g.grp + 8) + 8u * g.target))) return;
    wr32(g.grp + 0x0C, (uint32_t)g.target);
    const uint64_t r3 = ctx->gpr[3], r4 = ctx->gpr[4], r5 = ctx->gpr[5];
    ctx->gpr[3] = rd32(0x012D330C);   /* the menu, as Update passes it */
    func_002745A8(ctx);
    ctx->gpr[3] = r3; ctx->gpr[4] = r4; ctx->gpr[5] = r5;
}

/* JOY_LEFT, JOY_RIGHT, JOY_UP, JOY_DOWN (0..3) as pad buttons. */
static unsigned joy_mask(int k) { static const unsigned m[4] = { 0x0080, 0x0020, 0x0010, 0x0040 }; return k >= 0 && k < 4 ? m[k] : 0; }
/* The selection the wheel moves: one driven with up/down (a submenu) before
 * one driven with left/right (the main bar), or null. */
static const LiveSel* newest_live(void)
{
    const LiveSel* best = nullptr;
    for (const LiveSel& l : s_live) {
        if (!live_sel(l.sel)) continue;
        const bool vert = l.prev == 2, best_vert = best && best->prev == 2;
        if (!best || (vert && !best_vert) || (vert == best_vert && l.ms > best->ms)) best = &l;
    }
    return best;
}

/* The shown item of a driven selection's current group under (vx, vy). */
static bool hover_one(uint32_t sel, float vx, float vy, Goal* g);
static bool hover_selection(float vx, float vy, Goal* g)
{
    /* a submenu (driven up/down) before the main bar it opened from */
    for (int vert = 1; vert >= 0; vert--)
        for (const LiveSel& l : s_live)
            if ((l.prev == 2) == (vert == 1) && live_sel(l.sel) && hover_one(l.sel, vx, vy, g)) return true;
    return false;
}
static bool hover_one(uint32_t sel, float vx, float vy, Goal* g)
{
    const int ng = (int)rd32(sel + 0x08), cg = (int)rd32(sel + 0x18);
    if (ng <= 0 || ng > 64 || cg < 0 || cg >= ng) return false;
    const uint32_t grp = rd32(sel + 0x10) + 0x10u * cg;
    const int n = (int)rd32(grp);
    /* An item's text is narrower than the bar drawn behind it: a column of
     * items (a submenu) takes the whole band of each row across the column,
     * a row of them (the main bar) the whole height of the bar. */
    float x0 = 1e9f, x1 = -1e9f, y0 = 1e9f, y1 = -1e9f;   /* the items' extent */
    float cx0 = 1e9f, cx1 = -1e9f, cy0 = 1e9f, cy1 = -1e9f;   /* and their centres' */
    int shown_n = 0;
    for (int i = 0; i < n && i < 256; i++) {
        const uint32_t w = rd32(rd32(grp + 8) + 8u * i);
        if (!shown(w)) continue;
        shown_n++;
        const float a = rdf(w + 0x50), b = rdf(w + 0x54), c = rdf(w + 0x58), d = rdf(w + 0x5C);
        x0 = std::min(x0, a); x1 = std::max(x1, c); y0 = std::min(y0, b); y1 = std::max(y1, d);
        cx0 = std::min(cx0, (a + c) / 2); cx1 = std::max(cx1, (a + c) / 2);
        cy0 = std::min(cy0, (b + d) / 2); cy1 = std::max(cy1, (b + d) / 2);
    }
    if (!shown_n) return false;
    const bool column = (cy1 - cy0) >= (cx1 - cx0);   /* items stacked, not side by side */
    /* Side by side, items can overlap (each is as wide as the bar drawn
     * behind it: VICTORY's Continue spans x 168..556 and Quit -44..344), so
     * of the items under the pointer the one whose middle is nearest wins. */
    int best = -1; float best_d = 1e9f;
    for (int i = 0; i < n && i < 256; i++) {
        const uint32_t w = rd32(rd32(grp + 8) + 8u * i);
        if (!shown(w)) continue;
        const bool hit = column
            ? vy >= rdf(w + 0x54) && vy < rdf(w + 0x5C) && vx >= x0 - 120 && vx < x1 + 120
            : vx >= rdf(w + 0x50) - 40 && vx < rdf(w + 0x58) + 40 && vy >= y0 && vy < y1 + 15;
        if (!hit) continue;
        if (column) { best = i; break; }
        const float d = std::fabs(vx - (rdf(w + 0x50) + rdf(w + 0x58)) * 0.5f);
        if (d < best_d) { best_d = d; best = i; }
    }
    if (best < 0) return false;
    *g = { sel, grp, best, 0, false, -1 };
    return true;
}

/* List boxes that are longer than their box scroll with the selection, in
 * proportion to it (the list's update, func_00263118): the target scroll is
 * (rows * row height - box height) * selected / (rows - 1), and +0xDC eases
 * toward it. The row on screen under the pointer is the one a click means;
 * hover picks the row that the scroll then leaves under the pointer, so the
 * list settles with the highlighted row where the pointer is. -1: no row. */
static int box_row_at(uint32_t box, float vy, bool hover = false)
{
    const float y0 = rdf(box + 0x54), y1 = rdf(box + 0x5C);
    const int ih = (int)rd32(box + 0x128), n = (int)rd32(box + 0x104);
    if (vy < y0 || vy >= y1 || ih <= 0 || n <= 0) return -1;
    const float over = (float)(n * ih) - (y1 - y0);   /* how far the list scrolls in all */
    int r;
    if (over <= 0 || n < 2) r = (int)((vy - y0) / ih);
    else if (hover) r = std::min((int)((vy - y0) / (ih - over / (n - 1))), n - 1);   /* the box's foot: the last row */
    else r = (int)((vy - y0 + rdf(box + 0xDC)) / ih);
    return r >= 0 && r < n ? r : -1;
}

/* gMenu:DialogBox (native func_00272670) runs its own loop until a button is
 * pressed, so menu_mouse runs on a thread of its own. The dialog is at menu
 * +0x19C: its button labels at +0x128 (count +0x12C, 0x64 each: +0x08 width,
 * +0x58 x, +0x60 the code a click gives: 200, 201...), and +0x58 the answer
 * the loop waits for (-2 until there is one). The row of buttons is at
 * y 300..355. */
static volatile uint32_t s_dialog_menu;

/* Option rows: gMenu:AddAttributeEdit(HD) (a value that cycles) and
 * AddAttributeSlider(HD), natives func_002750D8 / func_00275200 and
 * func_00275330 / func_00275460. A list places them in its rows, so their
 * own rectangle (+0x50) is the row. Click on a cycling value = right; the
 * wheel over either = left/right. */
template <void (*F)(ppu_context*), bool Slider> static void add_option(ppu_context* ctx)
{
    F(ctx);
    s_opts[s_nopts++ % 128] = { (uint32_t)ctx->gpr[3], Slider };
}
static bool option_enabled(const OptRow* o) { return !o || menu_widget_enabled(vm_base[o->w + MENU_WIDGET_ENABLED_BYTE]); }   /* menu_box.h */
static const OptRow* option_at(float vx, float vy)
{
    for (unsigned i = 0; i < 128 && i < s_nopts; i++) {
        const OptRow& o = s_opts[(s_nopts - 1 - i) % 128];
        if (o.w && rdf(o.w + 0x38) == 1.0f && vy >= rdf(o.w + 0x54) && vy < rdf(o.w + 0x5C)) return &o;
    }
    return nullptr;
}

static void dialog_box(ppu_context* ctx)
{
    s_dialog_menu = (uint32_t)ctx->gpr[3];
    func_00272670(ctx);
    s_dialog_menu = 0;
}

static bool dialog_click(float vx, float vy)
{
    const uint32_t menu = s_dialog_menu, dlg = menu ? rd32(menu + 0x19C) : 0;
    if (!dlg || vy < 295 || vy > 355) return false;
    const uint32_t labels = rd32(dlg + 0x128);
    const int n = (int)rd32(dlg + 0x12C);
    for (int i = 0; i < n && i < 8; i++) {
        const uint32_t l = labels + 0x64u * i;
        const float x = rdf(l + 0x58), w = rdf(l + 0x08);
        if (vx >= x - 4 && vx < x + w + 28) { wr32(dlg + 0x58, rd32(l + 0x60)); return true; }
    }
    return false;
}

static void menu_mouse(void)
{
    static long long next, next_step;
    const long long t = now_ms();
    if (t < next) return;
    next = t + 8;
    const bool ui = t - s_last_play_ms > 150;
    g_pad_mouse_ui = ui;
    /* 144 Hz clock: flips go through at once in play; menus, movies and loads
     * keep the 144 Hz cadence (they are not held to the game clock, and ran
     * at ~900 fps with it). KZ_FLIP_PLAY_HZ changes the rate in play. */
    static const double play_hz = getenv("KZ_FLIP_PLAY_HZ") ? atof(getenv("KZ_FLIP_PLAY_HZ")) : 1000.0;
    if (g_kz_tick_hz >= 100) g_kz_flip_hz = ui ? 144.0 : play_hz;
    int x, y, w, h, wheel; unsigned b;
    pad_mouse_ui_state(&x, &y, &w, &h, &b, &wheel);
    static unsigned prev_b; static int drag_x;
    static menu_hover hover = { -1, -1, 0, 0, 0 };
    static bool drag_on;   /* the left button went down where dragging steps a slider */
    const unsigned pressed = b & ~prev_b;
    prev_b = b;
    if (!ui || !w || !h) { menu_hover_reset(&hover); s_goal = {}; return; }
    /* The menus lay out on 512 x 450, over the 16:9 frame: in the middle of a
     * widescreen picture (hud.cpp widens their layout by the window's aspect
     * over 16:9), else the frame as shown, with bars around it. */
    float fx0 = 0.0f, fy0 = 0.0f, fw = (float)w, fh = (float)h;
    if (kz_view.aspect > 0.0f) { fw = (float)w * (16.0f / 9.0f) / kz_view.aspect; fx0 = ((float)w - fw) * 0.5f; }
    else if (w * 9 > h * 16) { fw = h * 16.0f / 9.0f; fx0 = ((float)w - fw) * 0.5f; }
    else { fh = w * 9.0f / 16.0f; fy0 = ((float)h - fh) * 0.5f; }
    const float vx = (x - fx0) * 512.0f / fw, vy = (y - fy0) * 450.0f / fh;
    /* The box shown most recently made is the one in front, if the game
     * drives it (active: menu_box.h); an inactive one (VICTORY's statistics)
     * leaves the pointer to the selections. */
    uint32_t box = 0;
    for (unsigned i = 0; i < 64 && i < s_nboxes; i++) {
        const uint32_t lb = s_boxes[(s_nboxes - 1 - i) % 64];
        if (lb && menu_box_drivable(rd32(lb), rdf(lb + 0x38), vm_base[lb + 0x41])) { box = lb; break; }
    }
    static const bool fake_pos = kz_switch_on(getenv("PAD_MOUSE_POS"));   /* tests: hover every tick */
    /* Moved by hand: not the window changing under a pointer standing still (menu_hover.h). */
    const bool moved = menu_hover_moved(&hover, x, y, w, h, t, s_display_changed_ms.load(std::memory_order_relaxed)) != 0;
    if (moved || fake_pos) {
        Goal g = {};
        if (box) {
            if (!moved) goto hovered;   /* a list re-scrolls to its selection: only a move picks a row */
            /* Rows are drawn the full width of the screen: only y counts. The
             * row under the pointer is selected at once, as a PC menu does;
             * the list draws its highlight from the selected index. */
            const int r = box_row_at(box, vy, true);
            if (r >= 0 && r != (int)rd32(box + 0x12C) && option_enabled(option_at(vx, vy)) && menu_box_row_enabled(vm_base, box, r))
                wr32(box + 0x12C, (uint32_t)r);   /* not onto a greyed row (menu_box.h) */
        } else hover_selection(vx, vy, &g);
        if (g.grp && (g.grp != s_goal.grp || g.target != s_goal.target)) {
            if (g.grp == s_goal.grp) g.at = s_goal.at;   /* a step on its way still counts */
            s_goal = g;
        }
    }
hovered:
    const OptRow* opt = nullptr;
    /* Dragging steps the selected row only from a press that was not on a
     * cycling value or a greyed-out row: from a stale drag_x, holding the
     * button after such a click stepped the selected row once more (seen
     * 2026-11-13: a click on the greyed Aspect Ratio row turned Widescreen). */
    if (pressed & 1) { drag_x = x; drag_on = false; }
    if ((pressed & 1) && s_dialog_menu) { dialog_click(vx, vy); s_goal = {}; }  /* a dialog's button, or nothing */
    else if ((pressed & 1) && (opt = option_at(vx, vy)) && !option_enabled(opt)) s_goal = {};   /* greyed out: nothing */
    else if ((pressed & 1) && box && box_row_at(box, vy) >= 0 && !menu_box_row_enabled(vm_base, box, box_row_at(box, vy))) s_goal = {};   /* a greyed list row: nothing */
    else if ((pressed & 1) && opt && !opt->slider) {
        /* the row first, at once: the press goes to the selected row */
        if (box) { const int r = box_row_at(box, vy); if (r >= 0) wr32(box + 0x12C, (uint32_t)r); }
        pad_inject(0x0020, 2); s_goal = {};
    }
    else if (pressed & 1) {   /* SDL_BUTTON_LMASK: X -- on an item, where there are items */
        Goal over = {};
        const bool menu = box || newest_live();
        if (!menu || (box && box_row_at(box, vy) >= 0) || (!box && hover_selection(vx, vy, &over))) {
            if (over.grp && (int)rd32(over.grp + 0x0C) != over.target) { s_goal = over; s_goal.then_x = true; }   /* go first */
            else { pad_inject(0x4000, 2); s_goal = {}; }
        }
        drag_on = true;
    }
    else if (pressed & 4)   { pad_inject(0x2000, 2); s_goal = {}; }               /* SDL_BUTTON_RMASK: O */
    else if (wheel && (opt = option_at(vx, vy)) && !option_enabled(opt)) {}   /* greyed out: nothing */
    else if (wheel && opt) {   /* over an option: change it */
        if (box) { const int r = box_row_at(box, vy); if (r >= 0) wr32(box + 0x12C, (uint32_t)r); }
        pad_inject(wheel > 0 ? 0x0020 : 0x0080, 2);
    }
    else if (wheel)         /* the live selection's own keys, else up/down */
        pad_inject(!box && newest_live() ? joy_mask(wheel > 0 ? newest_live()->prev : newest_live()->next)
                                            : (wheel > 0 ? 0x0010 : 0x0040), 2);
    else if ((b & 1) && drag_on) {   /* dragging: a step every 20 virtual units */
        const float d = (x - drag_x) * 512.0f / fw;
        if (d >= 20 || d <= -20) { pad_inject(d > 0 ? 0x0020 : 0x0080, 2); drag_x = x; }
    } else if (s_goal.grp) {   /* a click's X once it is there */
        const int cur = (int)rd32(s_goal.grp + 0x0C);
        const LiveSel* l = live_sel(s_goal.sel);
        if (cur == s_goal.target) { if (s_goal.then_x) pad_inject(0x4000, 2); s_goal = {}; }
        else if (!l || ++s_goal.steps > 64) s_goal = {};   /* the game did not take it (~0.5 s) */
        else if (l->prev != 2) {   /* the main bar: a d-pad step, the next once the bar moved and the key was let go */
            if (s_goal.at >= 0 && cur != s_goal.at) { s_goal.at = -1; next_step = t + 50; }
            if (t >= next_step) { pad_inject(joy_mask(s_goal.target > cur ? l->next : l->prev), 2); s_goal.at = cur; next_step = t + 150; }
        }   /* else a submenu: hover_select moves it */
    }
}

/* Runs `src` in Lua state L, from a hook (see guest()). */
static void lua_run(ppu_context* ctx, uint32_t L, const std::string& src, const char* name)
{
    const uint32_t sp = (uint32_t)((ctx->gpr[1] - 0x4000) & ~0xFull);   /* the callee's stack (guest()) */
    if (src.size() + strlen(name) + 2 > 0x4000 - 0x400 - 0x100) {   /* it would reach the hook's own frame */
        fprintf(stderr, "[kz-lua] %s: %zu bytes do not fit on the stack: not run\n", name, src.size());
        return;
    }
    const uint32_t buf = sp + 0x400;   /* above the callee's frames */
    const size_t nl = strlen(name) + 1;
    memcpy(vm_base + buf, src.c_str(), src.size() + 1);
    memcpy(vm_base + buf + src.size() + 1, name, nl);
    guest(ctx, func_0007043C, L, buf, src.size(), buf + src.size() + 1);
}

/* The Trophies page's data (KZTRDATA, trophy_list.h) for state L: once, and again after a trophy unlocked
 * (kz_trophy_gen). In pieces: lua_run copies its text to the guest's stack. */
static void trophy_data(ppu_context* ctx, uint32_t L, bool new_state)
{
    static std::vector<std::pair<uint32_t, unsigned>> have;   /* state, the generation it has */
    const unsigned gen = kz_trophy_gen();
    auto it = std::find_if(have.begin(), have.end(), [&](const auto& e) { return e.first == L; });
    if (it != have.end() && !new_state && it->second == gen) return;
    if (it == have.end()) {
        if (have.size() >= 64) have.clear();   /* shortcut: states come and go with levels; a cleared one is sent again */
        have.push_back({ L, gen });
        it = have.end() - 1;
    }
    it->second = gen;
    for (const std::string& c : kz_trophy_page_lua(4096)) lua_run(ctx, L, c, "=kztr");
}

static void lua_binding(ppu_context* ctx)
{
    static struct lua_states tried; static bool busy;   /* lua_states.h */
    const uint32_t L = (uint32_t)ctx->gpr[3];
    /* a setting a row depends on changed: the PC screen greys its rows again,
     * in whichever state has it open; its Deps write ends this (set_deps) */
    if (!busy && s_deps_dirty) {
        busy = true;
        lua_run(ctx, L, "if KZPCDEP then KZPCDEP() end", "=kzpcd");
        busy = false;
    }
    if (!busy) {
        const bool seen = lua_states_seen(&tried, L) != 0;
        /* Each new state gets the script; after that, every 50th call, a
         * one-line probe asks whether a menu script it changes has loaded
         * and is still unchanged (the pause menu is made with the level:
         * its PC item should be there when it first opens), and only then
         * the script again. Compiling the whole script every 50th call was
         * ~4% of the game's thread in play. */
        static unsigned calls;
        if (!seen || ++calls % 50 == 0) {
            if (!seen) lua_states_add(&tried, L);
            busy = true;
            kz_pc_inject_attrs(ctx);
            static const std::string probe =
                "if not KZPCROWS or (gPauseMenu and BASE_CLASS and not KZPCP)"
                " or (ControllerConfigAdvancedEntry and not KZPC)"
                " or (ScreenSettingsInit and gScreenSettings and gMainMenu and not KZPCF) then"
                " gGameSystem:SetAttribute('PC settings.Ready', 'True') end";
            s_lua_ready = false;
            if (seen) lua_run(ctx, L, probe, "=kzpcq");
            if (!seen || s_lua_ready) {
                /* in pieces of whole blocks (trophy_list.h): lua_run's room on the guest's stack is 15 KB */
                static const std::vector<std::string> lua = tl::lua_blocks(kz_lua(), 12 * 1024);
                for (const std::string& piece : lua) lua_run(ctx, L, piece, "=kzpc");
                static const bool tr = getenv("KZ_LUA_TRACE") != nullptr; static unsigned runs;
                if (tr) fprintf(stderr, "[kz-lua] script %u in state %08X (%zu pieces)\n", ++runs, L, lua.size());
            }
            trophy_data(ctx, L, !seen);
            /* KZ_DEBUG_GIVE (testing; debug_give.h): weapons for the player, once a state has one */
            static const std::string give = debug_give_lua(getenv("KZ_DEBUG_GIVE"));
            if (!give.empty()) lua_run(ctx, L, give, "=kzgive");
            busy = false;
        }
    }
    func_00185100(ctx);
}

/* ---- keyboard and mouse layout ---------------------------------------- *
 *
 * kz1hd_keys.ini (VFS directory) is the key map cellPad reads (PAD_KEYMAP):
 * written with this layout the first time, then the player's to edit. The
 * targets are the PS3 pad's buttons, so the game's own button layout (Pause >
 * Controls) still applies on top. */
static const char kKeysIni[] = "kz1hd_keys.ini";
static const char kKeysDefault[] =
    "# Killzone HD keyboard and mouse. TARGET = input, input\n"
    "# Targets: the PS3 pad (CROSS CIRCLE SQUARE TRIANGLE L1 R1 L2 R2 L3 R3 START SELECT\n"
    "#   UP DOWN LEFT RIGHT, LS_/RS_ UP DOWN LEFT RIGHT for the sticks).\n"
    "# Inputs: key names (E, Space, Return, Escape, Tab, Backspace, Left Ctrl, Ctrl, Shift, Alt,\n"
    "#   F1...), MouseLeft, MouseRight, MouseMiddle, Mouse4, Mouse5, WheelUp, WheelDown.\n"
    "# Delete this file to get the defaults back. The mouse turns the view (options in\n"
    "# Pause > Controls > Advanced Settings); in menus it points and clicks.\n"
    "LS_UP    = W            # move\n"
    "LS_DOWN  = S\n"
    "LS_LEFT  = A\n"
    "LS_RIGHT = D\n"
    "CROSS    = E, Space, Return   # action: climb, melee, vault (menus: select)\n"
    "TRIANGLE = Q            # cycle weapons; hold to pick up a weapon\n"
    "CIRCLE   = X, Backspace # heat vision (Luger) (menus: back)\n"
    "SQUARE   = R            # reload\n"
    "L2       = Ctrl         # crouch\n"
    "L1       = MouseMiddle  # secondary fire\n"
    "R2       = G            # throw grenade, hold to cook\n"
    "R1       = MouseLeft    # primary fire\n"
    "L3       = Shift        # sprint\n"
    "R3       = MouseRight   # zoom\n"
    "UP       = WheelUp, Up      # zoom in (sniper rifle); menus\n"
    "DOWN     = WheelDown, Down  # zoom out (sniper rifle); menus\n"
    "LEFT     = Left\n"
    "RIGHT    = Right\n"
    "SELECT   = Tab          # objectives\n"
    "START    = Escape       # pause\n"
    "RS_UP    = I            # look with keys\n"
    "RS_DOWN  = K\n"
    "RS_LEFT  = J\n"
    "RS_RIGHT = L\n";

void kz_glyphs_register(void);

void kz_pc_options_register(void)
{
    kz_glyphs_register();
    if (FILE* f = fopen(kKeysIni, "r")) fclose(f);
    else if (FILE* w = fopen(kKeysIni, "w")) { fputs(kKeysDefault, w); fclose(w); }
    setenv("PAD_KEYMAP", kKeysIni, 0);
    setenv("PS3RECOMP_ESC_QUITS", "0", 0);   /* Esc pauses; closing the window quits */
    if (getenv("PAD_MOUSE_STICK")) return;
    ini_load();
    const char* e = getenv("PAD_MOUSE_SENS");
    g_look_k   = (e ? (float)atof(e) : 1.0f) * KZ_LOOK_K;
    g_look_log = getenv("KZ_LOOKLOG") != nullptr;
    g_pad_mouse_direct = 1;
    ppu_register_function(KZ_GA(0x001D39C0), draw_tracers<func_001D39C0, 0>);
    ppu_register_function(KZ_GA(0x001D44F0), draw_tracers<func_001D44F0, 0x10>);
    ppu_register_function(KZ_GA(0x0027E078), flash_update);
    ppu_register_function(KZ_GA(0x00291FA8), player_look);
    ppu_register_function(KZ_GA(0x00185100), lua_binding);
    ppu_register_function(KZ_GA(0x00272670), dialog_box);
    ppu_register_function(KZ_GA(0x002750D8), add_option<func_002750D8, false>);
    ppu_register_function(KZ_GA(0x00275200), add_option<func_00275200, false>);
    ppu_register_function(KZ_GA(0x00275330), add_option<func_00275330, true>);
    ppu_register_function(KZ_GA(0x00275460), add_option<func_00275460, true>);
    std::thread([] { for (;;) { menu_mouse(); std::this_thread::sleep_for(std::chrono::milliseconds(8)); } }).detach();
    ppu_register_function(KZ_GA(0x00275978), add_list_box);
    ppu_register_function(KZ_GA(0x0026D03C), create_selection);
    ppu_register_function(KZ_GA(0x00276DC0), selection_update);
}

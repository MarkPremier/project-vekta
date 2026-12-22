/*
 * The rates behind two PC settings (pcoptions.cpp): the game clock and flip
 * cadence for a frame-rate limit, and the mouse look's per-axis scale.
 * Header-only, plain C, so a host test can check them
 * (tools/tests/test_pc_rates.c).
 *
 * Frame-rate limit. The game clock (KZ_TICK_HZ, main.cpp) runs at the limit;
 * the game sees the PS3's 59.94 vblanks below 100 (PSGL's flip wait counts
 * them); the flip cadence (KZ_VBLANK_HZ) is the rate the FIFO drains one
 * frame per tick of. Below 100 the cadence is the PS3's 59.94 in every V-Sync
 * mode, a whole number of ticks per game frame: on a 144 Hz cadence a 60 Hz
 * game came out as frames 2 and 3 ticks apart, 13.9 and 20.8 ms (#121,
 * measured 2026-11-24 with V-Sync off: 1% low 47.6 fps at the 60 limit), and
 * on a VRR display the monitor swung between 72 and 144 Hz. At the 30 limit
 * main.cpp runs the cadence at twice the game clock instead, 60.000 Hz
 * (KZ_FLIP_LOCK30, flip_lock30.h); the game's vblanks stay at 59.94. From 100 up (120,
 * 144, 165, 240) the clock and the game's vblanks run at the limit, the
 * cadence is 144 in menus and menu_mouse raises it in play (pcoptions.cpp).
 * 0 is Unlimited: the clock at 1000 Hz, one tick per millisecond of the
 * game's own timer (func_0021C0F8 counts whole ms), its finest; the frame rate
 * is then the PC's. No game logic counts vblanks, so 1000 a second does to it
 * what 144 does (read in the EBOOT and the lift, 2026-12-11; in play since
 * 0.7.0): game time is the time base (func_0021C0F8 through the ms timer
 * func_0001D1D0), and the one vblank handler, PSGL's func_00360DC4 (given to
 * cellGcmSetVBlankHandler at 0x3643D4), only steps PSGL's wait for a flip
 * (the word at *0x1321EA8 + 4) and calls a hook at *0x1321EA4 + 0x23C, which
 * is 0 in the camp1, ghost2, mp1 and mp2x snapshots (work/re-kb runtime).
 *
 * Mouse look. player_look adds the counts times one constant to the
 * controller's turn rates, +0xA8 (yaw) and +0xAC (pitch), after the game's
 * func_00291FA8. func_002E1548 turns both rates into radians alike (x pi/180,
 * the double at 0x2E1540), but the turn that follows is not the same per axis:
 * measured 2026-11-24 at slider 0.5 (1x), in Level 1, the same at 60 and 144
 * Hz (#121, wave 1), the one constant gave
 *     yaw   0.04365 deg/count
 *     pitch 0.01184 deg/count (0.271 of yaw)
 * The factor between the axes is in the code (work/re-kb note 31, 1.1 and
 * 1.4): yaw turns the heading by +0x84 / 0.93 x MaxTurnSpeed (120 deg/s)
 * twice, in FirstPerson::FrameUpdate func_001FA698 and a frame later in
 * HumanoidActor::v58 func_00229ED0, 4.50 rad/s per unit; pitch moves the view
 * pitch, FirstPerson +0x14C (func_001F9B30, SetPitch func_001F6538), once, by
 * +0x88 x the weapon's aim pitch speed (weapon +0x28, its MaxAimPitchSpeed:
 * 1.22 rad/s for the M82). 4.50 / 1.22 = 3.69, the measured 3.687 to 0.1 %.
 * The yaw constant stays as in 0.7.0; pitch gets it times KZ_LOOK_PITCH_SCALE,
 * so both axes turn the same degrees per count with that weapon; a weapon with
 * another pitch speed pitches faster or slower, with the stick as well.
 */
#ifndef KZ_PC_RATES_H
#define KZ_PC_RATES_H

/* the game clock for a limit: 30 is the game's own, 0 Unlimited */
static inline int pc_tick_hz(int fps_limit)
{
    return fps_limit == 0 ? 1000 : fps_limit >= 100 ? (fps_limit > 1000 ? 1000 : fps_limit) : fps_limit <= 30 ? 30 : 60;
}
/* the vblanks the game sees (KZ_GUEST_VBLANK_HZ): its clock's from 100 up */
static inline double pc_guest_vblank_hz(int fps_limit) { return pc_tick_hz(fps_limit) >= 100 ? (double)pc_tick_hz(fps_limit) : 59.94; }
/* the flip cadence (KZ_VBLANK_HZ), whatever the V-Sync mode: 144 in menus from 100 up (raised in play) */
static inline double pc_flip_hz(int fps_limit) { return pc_tick_hz(fps_limit) >= 100 ? 144.0 : 59.94; }

/* The PS2 Style flash for a frame rate (tools/muzzle_flash.py, REPEATS). The game shows a flash's next picture each
 * frame it draws, made for 30 Hz; the variants show each one so many times. The nearest to fps / 30 is taken, of the
 * frames drawn, not of the limit: a PC that draws 100 at the 240 limit would show an M82's flashes as one. */
#define PC_FLASH_VARIANTS 7
static const int pc_flash_repeats[PC_FLASH_VARIANTS] = { 1, 2, 3, 4, 5, 6, 8 };
static inline int pc_flash_variant(double fps)
{
    int i = 0;
    while (i < PC_FLASH_VARIANTS - 1 && fps / 30.0 > (pc_flash_repeats[i] + pc_flash_repeats[i + 1]) / 2.0) i++;
    return i;
}

/* The look constant in rate units per count per second (times the tick rate
 * per tick, times the slider's multiplier). The number is 0.7.0's, written as
 * 0.022 deg/count at an assumed 2.27 rad/s per unit; the game turns yaw at
 * about 4.50 rad/s per unit and pitch at 1.22, hence the measured rates above. */
#define KZ_LOOK_K (0.022f * 3.14159265f / 180.0f / 2.27f)
#define KZ_LOOK_YAW_DEG_PER_COUNT 0.04365     /* measured with KZ_LOOK_K */
#define KZ_LOOK_PITCH_DEG_PER_COUNT 0.01184   /* measured with KZ_LOOK_K, before the scale */
#define KZ_LOOK_PITCH_SCALE 3.687f            /* 0.04365 / 0.01184 */

/* The game applies one frame's turn rates once per tick of the game clock the
 * frame advances: func_0021C0F8 (run at 0x10810, before the frame's logic,
 * func_0021AB28 at 0x10820, which calls the look, func_00291FA8) stores the
 * tick count in clock +0x6C, the last frame's in +0x70 and their difference,
 * capped by +0x74 and at least 1 (it waits for a tick), in +0x68. A frame of 2
 * ticks (a dip below the clock's rate, often at 144) therefore turned the
 * mouse's counts twice (#121: a 400-count pitch burst turned 34.92 deg instead
 * of 17.46 on a 2-tick step, 2026-11-25), hence 1/ticks of the rate per tick.
 *
 * Yaw's turn of a frame's rate is also shared with the next frame: the player
 * turns at the mean of this frame's rate and the last one's, so a rate r set
 * on a frame of n1 ticks, followed by one of n2, turns r x (n1 + n2) / 2.
 * Measured, and in the code the two turners above: at Unlimited (2026-11-26, 20 bursts of
 * +-1000 counts, the look's own +0x68 and the player's matrix logged at every
 * call) every burst turned 21.826 deg (half of 43.652) on its frame and
 * 21.826 x n2 / n1 on the next, to 0.01 deg; +0x68 equalled +0x6C - +0x70 on
 * all 5332 frames but one. With 1/n1 alone a burst came out n2/n1 off, up to
 * 14 % at 1000 Hz (frames of 7 to 11 ticks); at 60 and 144 frames are mostly
 * 1 tick and it hardly showed. Pitch has no such mean (it is integrated on
 * its own, into FirstPerson +0x14C in func_001F9B30): its bursts and sweeps
 * turned 0.04366 deg/count at every rate with 1/n alone, and the yaw scheme
 * below on pitch lost up to 60 % of a burst at 144 (both measured 2026-11-26).
 *
 * So for yaw the counts still owed (`owe`, half of the last frame's, whose
 * second half lands on this frame) are settled here: of what is owed after
 * the last rate's second half, n x q / 2, this frame's rate q = owed / n pays
 * half now and half on the next frame, if that has n ticks too; a
 * difference is what the next frame then owes. Equal frames give q = counts /
 * n, as before; a burst's error shrinks by about |n2 - n1| / 2n a frame.
 * A frame that advances no tick (the look called twice in one frame) keeps
 * the counts for the next. `now` is the clock's tick count; a jump of more
 * than pc_look_max_jump(hz) ticks (a new clock, a load) counts as one tick
 * and drops what was owed: 8 up to 144 Hz, as before; above, 1/8 s of ticks,
 * since at 240 or Unlimited (1000) an ordinary frame advances 2 to 15 ticks
 * and must still be divided. Gives the rates in counts per tick (*qx yaw,
 * *qy pitch, which is counts / n) and returns the frame's ticks, 0 when the
 * counts were kept. */
struct pc_look_carry { int x, y; unsigned last; int primed; double owe_x, q_x; };
static inline unsigned pc_look_max_jump(int hz) { return hz <= 144 ? 8u : (unsigned)hz / 8u; }
static inline double pc_look_yaw(double* owe, double* q, int counts, unsigned n)
{
    double owed = *owe + counts - n * *q / 2.0;
    if (owed > -1e-9 && owed < 1e-9) owed = 0.0;   /* rounding left over */
    *q = owed / n;
    *owe = owed / 2.0;
    return *q;
}
static inline unsigned pc_look_frame(struct pc_look_carry* c, unsigned now, int hz, int dx, int dy, float* qx, float* qy)
{
    unsigned n = c->primed ? now - c->last : 1;
    if (n > pc_look_max_jump(hz)) { n = 1; c->owe_x = c->q_x = 0.0; }
    c->last = now; c->primed = 1;
    dx += c->x; dy += c->y; c->x = c->y = 0;
    if (!n) { c->x = dx; c->y = dy; *qx = *qy = 0.0f; return 0; }
    *qx = (float)pc_look_yaw(&c->owe_x, &c->q_x, dx, n);
    *qy = (float)dy / (float)n;
    return n;
}

#endif

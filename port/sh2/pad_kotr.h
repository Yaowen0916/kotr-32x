/* KotR 32X M10A — MD pad (COMM0) -> CPS1 arcade inputs (io_shadow).
 * Private research only, not for distribution.
 *
 * Mechanism follows WoF_32X p1/sh2/ui.c (MANA, CC BY-NC-SA 4.0; read-only
 * reference, WoF tree unmodified): MD boot.s already reads pad 1 every
 * vblank into COMM0 (1 = pressed: 0 U 1 D 2 L 3 R 4 A 5 B 6 C 7 START
 * 8 X 9 Y 10 Z 11 MODE, 15 = 6-button pad); this header is the SH-2 side
 * that M9 lacked. Call pad_frame(io_shadow) once per logic frame, before
 * cpu_run(), so the arcade IRQ2 handler (0xB24 -> input decode 0xCF2 /
 * 0xD58) samples the new state that same frame (0/1-frame latency vs the
 * MD vblank write, same race WoF accepts outside its DETPAD builds).
 *
 * Arcade side (active-low, CPS1 standard; coin/start bits proven by the
 * host harness run_coin: coin 0x800018 bit0 + start bit4 -> character
 * select; direction/button bits are WoF's ui.c mapping for the same
 * CPS1 IN1 layout, KotR reads the word at 0x800000, P1 = low byte =
 * io_shadow[1], P2 = high byte = io_shadow[0]):
 *   io_shadow[1] (IN1 P1): ~0x01 R, ~0x02 L, ~0x04 D, ~0x08 U,
 *                          ~0x10 button1 (attack), ~0x20 button2 (jump)
 *   io_shadow[0] (IN1 P2): 0xFF (no second pad wired yet)
 *   io_shadow[0x18] (IN0): ~0x01 coin 1, ~0x10 start 1
 *   io_shadow[0x1A/0x1C/0x1E] DIP bytes and 0x177 (P3): left 0xFF.
 *
 * MD mapping (WoF ui.c playing-state mapping, unchanged):
 *   D-pad -> directions; A or C -> button1; B or C -> button2
 *   (so C alone = attack+jump = KotR special attack, as on the cabinet).
 *   START edge -> coin/start sequence (below). MODE edge -> coin only.
 *   X/Y/Z unused (WoF EX moves have no KotR equivalent yet).
 *
 * Coin/start: WoF writes credits directly because it knows WoF's credit
 * variable; KotR's is not identified yet, so this sends the real arcade
 * pulses instead, with WoF's timing (ui.c coin_t/start_t): coin pressed
 * frames 0-5 after the START edge, start pressed frames 30-35 and again
 * 80-85 ("the game needs a moment after the coin"; the second pulse
 * covers a title/attract transition eating the first). MODE gives a
 * 6-frame coin pulse only (add credit / continue without starting).
 * Pressing START during play therefore adds a credit and pulses start 1
 * (continue if dead; harmless otherwise) — there is no pause menu yet.
 *
 * Debug/statistics (read by the MAME probe, no COMM use): pad_raw =
 * last COMM0 sample, pad_in1/pad_in0 = bytes written, pad_coin_pulses /
 * pad_start_pulses = sequence triggers, pad_frames = pad_frame calls.
 */
#ifndef PAD_KOTR_H
#define PAD_KOTR_H

#define PAD_U     0x001
#define PAD_D     0x002
#define PAD_L     0x004
#define PAD_R     0x008
#define PAD_A     0x010
#define PAD_B     0x020
#define PAD_C     0x040
#define PAD_START 0x080
#define PAD_X     0x100
#define PAD_Y     0x200
#define PAD_Z     0x400
#define PAD_MODE  0x800

volatile u32 pad_raw, pad_in1 = 0xFF, pad_in0 = 0xFF;
volatile u32 pad_coin_pulses, pad_start_pulses, pad_frames;
static u16 pad_prev;
static u32 pad_seq_t = 0xFFFF;   /* frames since START edge (coin+start) */
static u32 pad_coin_t = 0xFFFF;  /* frames since MODE edge (coin only) */

__attribute__((optimize("Os"), noinline)) static void pad_frame(u8 *io_shadow)
{
    u16 p = MARS_SYS_COMM0 & 0x0FFF;
    u16 e = p & ~pad_prev;
    pad_prev = p;
    pad_raw = p;
    pad_frames++;

    u8 in1 = 0xFF, in0 = 0xFF;
    if (p & PAD_R) in1 &= ~0x01;
    if (p & PAD_L) in1 &= ~0x02;
    if (p & PAD_D) in1 &= ~0x04;
    if (p & PAD_U) in1 &= ~0x08;
    if (p & (PAD_A | PAD_C)) in1 &= ~0x10;   /* button1: attack */
    if (p & (PAD_B | PAD_C)) in1 &= ~0x20;   /* button2: jump; C = both */

    if (e & PAD_START) { pad_seq_t = 0; pad_start_pulses++; }
    if (e & PAD_MODE)  { pad_coin_t = 0; pad_coin_pulses++; }
    if (pad_seq_t < 6) in0 &= ~0x01;                             /* coin 1 */
    if ((pad_seq_t >= 30 && pad_seq_t < 36) ||
        (pad_seq_t >= 80 && pad_seq_t < 86)) in0 &= ~0x10;       /* start 1 */
    if (pad_coin_t < 6) in0 &= ~0x01;                            /* coin 1 */
    if (pad_seq_t < 0xFFFF) pad_seq_t++;
    if (pad_coin_t < 0xFFFF) pad_coin_t++;

    /* WoF mirrors IN1 across io_shadow[0..7]; KotR reads only the word
     * at 0x800000, mirroring is harmless and keeps any aliased read
     * consistent. P2 (even bytes) stays released until pad 2 is wired. */
    for (int i = 0; i < 8; i += 2) { io_shadow[i] = 0xFF; io_shadow[i + 1] = in1; }
    io_shadow[0x18] = in0;
    pad_in1 = in1;
    pad_in0 = in0;
}
#endif

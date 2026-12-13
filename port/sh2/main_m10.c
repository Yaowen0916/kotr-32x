/* KotR 32X M11D integration (M11A render + M11B HUD/scene + M11C OKI) — SH-2 runtime (master = translated 68000 program).
 *
 * M9A fix for the M8E logic-boot halt cpu_bad(0x876): 0x876 is not a code
 * entry, it is `bra.s *` — the arcade boot RAM-test failure halt. The test
 * routine at 0x840 pattern-tests WRAM, scroll1/2/3 and obj RAM
 * (0x920000-0x927FFE); M7/M8 gfx_ok() dropped obj writes outside
 * 0x0000-07FF/0x8000-87FF, so the 0x5555 pass mismatched at 0x920800,
 * drew "OBJ RAM NO GOOD" and jumped to the 0x876 halt. M9 gives pages
 * 0x90/0x92 full measured backing (0xE000 each, no overlap; layout.h)
 * and links the M8A formal IDLE_PC=0xDC8 split objects (recompiled from
 * work/gen_exec with the M9 headers, since WRAM_BASE moved).
 *
 * Frame contract: boot cpu_run() no IRQ to idle 0xDC8 (C.pc=0xDC8);
 * then per 32X vblank C.irq=2; cpu_run() to idle again.
 * M10D integration of the three M10 lines:
 *  - M10A pad: COMM0 -> io_shadow (pad_kotr.h); MD boot jump table has
 *    md_vblank at vector 30 (the M8-M9 off-by-one fix is the baseline).
 *  - M11A/M12B gfx: MD VDP planes carry the WBG1 background
 *    (bg_plane.s streamer); slave SH-2 FB-blits sprites and requests
 *    the flip when done; master at vint entry (vblank, before logic)
 *    completes the flip, uploads CRAM in blank, frees the FB,
 *    snapshots the next packet, publishes the bg camera.
 *  - M11B gfx: scroll1 HUD + scene selection (combined seg0/seg1
 *    scene image at cart 0x300000, bg_mode heuristic below; MD
 *    streamer follows mode/scene via COMM14 packing).
 *  - M10C/M11C sound: BGM latch queue -> COMM2 -> MD -> Z80 YM2612
 *    player (streams at cart 0x20000); SFX 0x20-0x74 intercepted to
 *    the PWM OKI mixer (slave IRQ), drums return MD -> COMM4.
 * COMM arbitration (M11D): 0 pad, 2 BGM cmd, 4 OKI drum event
 * (0x8000|phrase<<7|chanmask<<3|vol, master clears = ack; cpu_bad
 * overwrites COMM4 with the bad PC and COMM6=0xBAD0 on halt, so
 * the drum channel and the halt report share the word safely),
 * 6 cpu_bad marker, 8/10/12 bg camera cam2x/cam2y/cam3x px,
 * 14 packed (bg_mode*2+scene)<<11 | (cam3y+256). SSF still TODO.
 */
#include "rt.h"
#include "mars.h"
#include "layout.h"
#include "render_gfx.h"
#include "pad_kotr.h"   /* M10A: COMM0 pad -> io_shadow */
#include "pwm_oki.h"    /* M11C: OKI drums/SFX -> PWM */

Cpu C;
u32 nret;                          /* nested-call return address (rt.h extern) */
u8 *m68_page[256];
volatile u32 vcount, lframes, logic_on, dbg_bad, gfx_bad, gfx_bad_a, io_bad;
volatile u32 snd_count; volatile u8 snd_last, snd_prev;
/* M10C sound latch queue: non-FF latch values queued, drained one per
 * vblank to COMM2 (seq<<8|cmd); MD consumes and clears COMM2 (ack). */
volatile u32 snd_q_drop;
static u8 snd_q[32]; static volatile u8 snd_q_head, snd_q_tail, snd_seq;
volatile u32 render_count, obj_count, logic_missed_g;
volatile u32 warn_skip_frames, warn_skip_done;   /* M13C warning fast-forward */
static u8 io_shadow[0x200];        /* page 0x80 read shadow: inputs/CPS regs, 0xFF = released */
static u16 io_cpsa[0x20], io_cpsb[0x20];
static volatile u32 hot_ready;
static volatile u8 in_logic; static volatile u32 logic_missed;

void *memset(void *d, int c, unsigned n) { u8 *p = d; while (n--) *p++ = c; return d; }
void *memcpy(void *d, const void *s, unsigned n) { u8 *p = d; const u8 *q = s; while (n--) *p++ = *q++; return d; }
static void fill32(u8 *d, u32 v, u32 n) { u32 *dd = (u32 *)d; for (n >>= 2; n; n--) *dd++ = v; }
static void cpy32(u8 *d, const u8 *s, u32 n) { u32 *dd = (u32 *)d; const u32 *ss = (const u32 *)s; for (n >>= 2; n; n--) *dd++ = *ss++; }

void cpu_bad(u32 pc) { dbg_bad = pc | 0x80000000u; MARS_SYS_COMM6 = 0xBAD0; MARS_SYS_COMM4 = (u16)pc; for (;;) ; }
u32 nat_sw(u32 pc) { (void)pc; return 0xFFFFFFFEu; }   /* no native routines in kotr output */
u8 *spanw(u32 a, u32 n) { (void)a; (void)n; return 0; }        /* perf span path unused */
const u8 *spanr(u32 a, u32 n) { (void)a; (void)n; return 0; }

/* ---- slow-path writes: everything outside work RAM (page 0xFF) ---- */
/* CPS-B multiply (harness-inferred, INTERFACE.md): result word at 0x800142
 * = reg146 byte x reg144; keep the shadow updated so plain reads work. */
static void cpsb_mul(void)
{
    /* M8 fix: M7 indexed io_cpsb[0x42/2..0x46/2] (33..35, out of the
     * 32-entry array; -Wall array-bounds). CPS-B block base is a=0x140, so
     * result 0x142 / operands 0x144,0x146 are entries 1,2,3 (harness.c
     * cpsb_144/cpsb_146 semantics: word-written operands). */
    u32 r = (io_cpsb[(0x146 - 0x140) / 2] & 0xFF) * io_cpsb[(0x144 - 0x140) / 2];
    io_cpsb[(0x142 - 0x140) / 2] = (u16)r;
    io_shadow[0x142] = (u8)(r >> 8); io_shadow[0x143] = (u8)r;
}
static void io_wb(u32 a, u32 v)   /* a = offset in page 0x80 */
{
    v &= 0xFF;
    if (a < 0x200) io_shadow[a] = (u8)v;
    if (a >= 0x100 && a < 0x140) { u16 *r = &io_cpsa[(a - 0x100) >> 1]; *r = (a & 1) ? (*r & 0xFF00) | v : (*r & 0xFF) | (v << 8); return; }
    if (a >= 0x140 && a < 0x180) { u16 *r = &io_cpsb[(a - 0x140) >> 1]; *r = (a & 1) ? (*r & 0xFF00) | v : (*r & 0xFF) | (v << 8); cpsb_mul(); return; }
    if (a == 0x181) { snd_prev = snd_last; snd_last = (u8)v; snd_count++;
        if (v != 0xFF) { u8 nh = (u8)((snd_q_head + 1) & 31);
            if (nh == snd_q_tail) snd_q_drop++;
            else { snd_q[snd_q_head] = (u8)v; snd_q_head = nh; } }
        return; }  /* sound latch -> queue -> COMM2 -> MD -> Z80 mailbox */
    if (a == 0x189) { snd_count++; return; }                                        /* sound latch pair, record only */
    if (a == 0x030) return;                                                          /* CPS-A control byte, shadowed above */
    io_bad++;
}
static void io_ww(u32 a, u32 v)
{
    v &= 0xFFFF;
    if (a >= 0x100 && a < 0x140) { io_cpsa[(a - 0x100) >> 1] = (u16)v; io_shadow[a] = v >> 8; io_shadow[a + 1] = v; return; }
    if (a >= 0x140 && a < 0x180) { io_cpsb[(a - 0x140) >> 1] = (u16)v; io_shadow[a] = v >> 8; io_shadow[a + 1] = v; cpsb_mul(); return; }
    io_wb(a, v >> 8); io_wb(a + 1, v);
}
/* gfx RAM write guard (M9 layout v1): pages 0x90/0x92 each have 0xE000
 * backing (measured write maxima 0xD7FF / 0xC7FF, boot+6000 attract).
 * Writes past the backing are dropped and counted, never scribbled into
 * another region. The boot RAM test range (obj to 0x7FFE) is fully backed. */
static int gfx_ok(u32 a)
{
    u32 p = (a >> 16) & 0xFF, o = a & 0xFFFF;
    if ((p == 0x90 || p == 0x92) && o < GFX_BACKING) return 1;
    gfx_bad++; gfx_bad_a = a; return 0;
}
void slow_wb(u32 a, u32 v)
{
    u32 p = (a >> 16) & 0xFF;
    if (p == 0x80) { io_wb(a & 0xFFFF, v); return; }
    if (gfx_ok(a)) m68_page[p][a & 0xFFFF] = (u8)v;
}
void slow_ww(u32 a, u32 v)
{
    u32 p = (a >> 16) & 0xFF;
    if (p == 0x80) { io_ww(a & 0xFFFF, v); return; }
    if (gfx_ok(a)) *(u16 *)(m68_page[p] + (a & 0xFFFF)) = (u16)v;
}
void slow_wl(u32 a, u32 v)
{
    u32 p = (a >> 16) & 0xFF;
    if ((p == 0x90 || p == 0x92) && gfx_ok(a) && gfx_ok(a + 2)) {
        u16 *q = (u16 *)(m68_page[p] + (a & 0xFFFF)); q[0] = v >> 16; q[1] = v; return;
    }
    slow_ww(a, v >> 16); slow_ww(a + 2, v & 0xFFFF);
}


/* ---- 32X VDP static screen (M8 card, kept as boot proof) + M9 live layer ----
 * Packed-pixel 320x224, 32X priority over the (black) MD planes. Draws the
 * same test card into both framebuffers (draw, flip, draw, flip back) so
 * the visible buffer holds it regardless of initial FS. Flip waits are
 * bounded: a stuck FEN/FS must not hang boot before the logic frame runs.
 * Status channel for emulator/debugger observation (MD side ignores):
 *   COMM8 = 0x4B39 ("K9") once master_main is reached,
 *   COMM10 = lframes low 16 bits, COMM12 = snd_count low 16 bits,
 *   COMM14 = vcount low 16 bits. cpu_bad still reports on COMM6/COMM4. */
#define FB_W 320
#define FB_H 224
static void fb_pixel(int x, int y, u8 c)
{
    volatile u16 *f = &MARS_FRAMEBUFFER;
    volatile u16 *row = f + f[y] + (x >> 1);   /* line table entry = word offset */
    u16 w = *row;
    *row = (x & 1) ? (u16)((w & 0xFF00) | c) : (u16)((w & 0x00FF) | (c << 8));
}
static void fb_rect(int x, int y, int w, int h, u8 c)
{
    if (x < 0) { w += x; x = 0; }
    if (y < 0) { h += y; y = 0; }
    if (x + w > FB_W) w = FB_W - x;
    if (y + h > FB_H) h = FB_H - y;
    for (int j = y; j < y + h; j++)
        for (int i = x; i < x + w; i++) fb_pixel(i, j, c);
}
/* 3x5 glyphs, rows top..bottom, 3 bits each (MSB = left); map order below */
static const char glyph_map[] = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ :/-";
static const u8 glyph[][5] = {
    {7,5,5,5,7},{2,6,2,2,7},{7,1,7,4,7},{7,1,3,1,7},{5,5,7,1,1}, /* 0-4 */
    {7,4,7,1,7},{7,4,7,5,7},{7,1,2,2,2},{7,5,7,5,7},{7,5,7,1,7}, /* 5-9 */
    {2,5,7,5,5},{6,5,6,5,6},{3,4,4,4,3},{6,5,5,5,6},{7,4,6,4,7}, /* A-E */
    {7,4,6,4,4},{3,4,5,5,3},{5,5,7,5,5},{7,2,2,2,7},{1,1,1,5,2}, /* F-J */
    {5,5,6,5,5},{4,4,4,4,7},{5,7,7,5,5},{5,7,7,7,5},{2,5,5,5,2}, /* K-O */
    {7,5,7,4,4},{2,5,5,6,3},{6,5,6,5,5},{3,4,2,1,6},{7,2,2,2,2}, /* P-T */
    {5,5,5,5,7},{5,5,5,5,2},{5,5,7,7,5},{5,5,2,5,5},{5,5,2,2,2}, /* U-Y */
    {7,1,2,4,7},{0,0,0,0,0},{0,2,0,2,0},{1,1,2,4,4},{0,0,7,0,0}, /* Z space : / - */
};
static void fb_text(int x, int y, const char *t, int scale, u8 c)
{
    for (; *t; t++, x += 4 * scale) {
        int gi = 36;
        for (int i = 0; glyph_map[i]; i++) if (glyph_map[i] == *t) { gi = i; break; }
        for (int r = 0; r < 5; r++)
            for (int col = 0; col < 3; col++)
                if (glyph[gi][r] & (4 >> col))
                    fb_rect(x + col * scale, y + r * scale, scale, scale, c);
    }
}
/* word-wide rect: x/w even, one packed index pair per word */
static void fb_draw_card(void)
{
    volatile u16 *f = &MARS_FRAMEBUFFER;
    for (int i = 0; i < 256; i++)
        f[i] = (u16)(0x100 + (i < FB_H ? i : FB_H - 1) * (FB_W / 2));
    volatile u32 *p = (volatile u32 *)(0x24000200u);   /* pixels past line table */
    for (int i = 0; i < FB_W * FB_H / 4; i++) p[i] = 0x01010101u; /* CRAM[1] bg */
    fb_rect(0, 0, FB_W, 4, 2); fb_rect(0, FB_H - 4, FB_W, 4, 2);
    fb_rect(0, 0, 4, FB_H, 2); fb_rect(FB_W - 4, 0, 4, FB_H, 2);
    static const u8 bars[8] = {3, 4, 5, 6, 7, 8, 9, 10};
    for (int i = 0; i < 8; i++) fb_rect(16 + i * 36, 150, 32, 40, bars[i]);
    fb_text(52, 40, "KOTR 32X", 6, 11);
    fb_text(100, 92, "M16D", 6, 11);
}
/* M12B: FS writes during display swap only at the next vblank, so
 * the wait must span a full frame; FEN=1 while the swap is pending
 * and FB access is denied then. Bounds are generous (>>1 frame) so
 * a stuck register cannot hang boot, but normally FS changes at the
 * next vblank and FEN clears with it. */
static void fb_wait_fen_clear(void)
{
    for (volatile int i = 0; i < 4000000; i++)
        if (!(MARS_VDP_FBCTL & MARS_VDP_FEN)) break;
}
static void fb_flip_bounded(void)
{
    u16 cur = MARS_VDP_FBCTL & MARS_VDP_FS;
    MARS_VDP_FBCTL = (u16)(cur ^ 1);
    for (volatile int i = 0; i < 4000000; i++)
        if ((MARS_VDP_FBCTL & MARS_VDP_FS) != cur) break;
    fb_wait_fen_clear();
}
static void fb_wait_vblk(void)
{
    for (volatile int i = 0; i < 4000000; i++)
        if (MARS_VDP_FBCTL & MARS_VDP_VBLK) break;
}
static void vdp_init_static(void)
{
    volatile u16 *c = &MARS_CRAM;
    /* 15-bit BGR: 0 transparent, 1 dark blue bg, 2 white border, 3-10 bars, 11 yellow */
    static const u16 pal[12] = {0x0000, 0x2000, 0x7FFF, 0x001F, 0x03E0, 0x7C00,
                                0x03FF, 0x7FE0, 0x7C1F, 0x021F, 0x4210, 0x03FF};
    fb_wait_vblk();   /* CRAM writes below need blank (PEN) */
    /* M11A: MD planes have priority over the 32X FB by default;
     * sprite colours carry CRAM priority bit15 to come in front
     * (render_gfx.c), FB slot 0 stays transparent over the planes.
     * With PRIO_32X the opaque-black slot 0 hid the MD background
     * entirely (measured, smoke4).
     * M12D merge: DISPMODE stays last (M12C: the front buffer is
     * uninitialised on real HW and must not be revealed during the
     * draw+flip window; FB/CRAM are writable while the 32X layer
     * is blanked), while the M12B waits (VBLK for CRAM/PEN, FS
     * change + FEN clear for FB access) and the in-vblank palette
     * re-upload are kept. Reveal only once both buffers hold the
     * card and the palette is uploaded inside blank. */
    for (int i = 0; i < 256; i++) c[i] = 0;
    for (int i = 1; i < 12; i++) c[i] = (u16)(pal[i] | 0x8000u); /* priority over MD planes */
    fb_wait_fen_clear();
    fb_draw_card();
    fb_flip_bounded();          /* waits for the vblank swap + FEN=0 */
    fb_draw_card();
    fb_flip_bounded();
    /* re-upload the card palette inside vblank: the first upload may
     * have run past blank, and the card must be visible (not black)
     * until the first rendered frame flips in. */
    fb_wait_vblk();
    for (int i = 0; i < 256; i++) c[i] = 0;
    for (int i = 1; i < 12; i++) c[i] = (u16)(pal[i] | 0x8000u);
    MARS_VDP_DISPMODE = MARS_VDP_MODE_256;
}

/* ---- frame rhythm ---- */
static void logic_frame(void)
{
    pad_frame(io_shadow);      /* M10A: sample COMM0 before IRQ2 decode */
    C.irq = 2;                 /* arcade IRQ2, once per vblank */
    cpu_run();                 /* returns at scheduler idle 0xDC8 (C.pc = 0xDC8) */
    lframes++;
}
static void gfx_vint_early(void)
{
    /* M12B early-vint gfx (flip completion/CRAM/snapshot in
     * render_gfx.c) + M11B scene selection.
     * Empirical (probe_regs/state on M10D): gameplay (incl. attract
     * demo) has s3y=1776, s2y=768; warning/title/char-select/stage
     * intro have s3y=1792. Char-select/intro portraits are
     * scroll2/scroll3 tilemaps (probe_dump: s2 187 codes, s3 56,
     * CPS-B reg 0x164 == 0 there vs 0x1F on warning/title/
     * gameplay), so bg_mode = 1 WBG1 when s3y==1776, 2 tilemap
     * when s3y!=1776 and io_cpsb[18]==0, else 0 off. (M12C
     * correction: title is NOT scroll1-only -- scroll3 scenery +
     * scroll2 sword/hand/stone + obj sword, now packed; warning
     * is scroll1 on black.) Stage byte
     * 0 = Stage 1; a
     * non-gameplay screen with stage!=0 invalidates the scene
     * (Stage 2+ has no image yet: sprites+HUD on black rather
     * than the wrong village). seg0->seg1 is the camera reset
     * after the seg0 gate (s2x 452 -> -64 in the 1P god run;
     * 3P arcade camlog shows an auto-scroll ramp to 832 first,
     * and s3y leaves 1776 during the transition, so detection
     * must not require s3y==1776 nor reset seg on every
     * non-gameplay screen -- the first version did both and
     * never switched). Detect prev s2x>=400 -> s2x<0 in
     * Stage 1 regardless of s3y; reset seg=0 only on
     * char-select/intro (mode 2) entry. Stage 2 gameplay has
     * s3y=1792 (measured), so s3y==1776 is a Stage-1-specific
     * gameplay signal, not general. Unverified: death-respawn
     * in seg0 dropping s2x from >=400 to <0 (false switch),
     * continue-in-seg1, attract demo reaching seg1. */
    static u8 scene_seg, scene_valid = 1;
    static s16 prev_s2x;
    s16 s2x = (s16)io_cpsa[8], s3y = (s16)io_cpsa[11];
    u8 stage = SD_WRAM[0xA4C4];
    u8 bg_mode;
    if (stage == 0) scene_valid = 1;
    if (!scene_seg && stage == 0 && prev_s2x >= 400 && s2x < 0)
        scene_seg = 1;
    /* M12C boot/title fix: the title screen has stage==8 and
     * io_cpsb[18]==0, so M11's scene_valid gate forced bg_mode 0
     * and the (unpacked) title was pure black for ~10 s after
     * the warning. Tilemap mode is now allowed regardless of
     * scene_valid (MD planes stay blank in mode 2, missing codes
     * just miss -- no wrong village), and WBG1 mode additionally
     * requires the gameplay signal io_cpsb[18]==0x1F so the
     * title pan (s3y 1792 -> 1552) cannot false-trigger seg0
     * if it passes through 1776. */
    if (s3y == 1776 && io_cpsb[18] == 0x1F) {
        bg_mode = scene_valid ? 1 : 0;
    } else {
        if (stage != 0) scene_valid = 0;
        bg_mode = (io_cpsb[18] == 0) ? 2 : 0;
        if (bg_mode == 2) scene_seg = 0;
    }
    prev_s2x = s2x;
    /* M13B window follow input: player structs 0xFFAB9C + 0x120*p
     * (M5B), active bit0 of +0, world X word +0x10. Arcade-screen
     * x = worldX - s2x - 64 (measured M13B baseline probe: player
     * centre range vs obj-buffer sprite x). Implausible values
     * (transitions) are ignored. */
    u8 have_player = 0; s16 pmin_ax = 0, pmax_ax = 0, lead_wx = 0;
    for (int p = 0; p < 3; p++) {
        const u8 *pl = SD_WRAM + 0xAB9C + p * 0x120;
        if (!(pl[0] & 1)) continue;
        s16 wx = (s16)((pl[0x10] << 8) | pl[0x11]);
        s16 ax = (s16)(wx - s2x - 64);
        if (ax < -64 || ax > 448) continue;
        if (!have_player) { pmin_ax = pmax_ax = ax; lead_wx = wx; }
        if (ax < pmin_ax) pmin_ax = ax;
        if (ax > pmax_ax) pmax_ax = ax;
        have_player = 1;
    }
    u32 obj_off = ((u32)(io_cpsa[0] & 0xFF) << 8);
    gfx_master_vint((const u16 *)(SD_G92 + obj_off),
                    (const u16 *)(SD_G90 + 0xC000),
                    s2x, (s16)io_cpsa[9],
                    (s16)io_cpsa[10], s3y,
                    SD_G90,
                    (s16)io_cpsa[6], (s16)io_cpsa[7],
                    scene_seg, bg_mode,
                    have_player, pmin_ax, pmax_ax, lead_wx);
    render_count = gfx_render_count;
    obj_count = gfx_obj_count;
}
void master_vint(void)
{
    vcount++;
    if (!logic_on) return;
    if (in_logic) { logic_missed++; logic_missed_g = logic_missed; return; }
    in_logic = 1;
    /* M12B: gfx first, while still in vblank and before logic: flip
     * completion + CRAM upload need blank, and the packet snapshot
     * takes the state the previous logic frame left (obj buffer
     * selection and regs are consistent with the obj contents).
     * The logic frame and sound drain follow; total vint work is
     * unchanged, only reordered. */
    gfx_vint_early();
    logic_frame();
    /* M13C: skip the regional-sale WARNING screen (no need to
     * keep it). Arcade boot message task = entry 0x92B4 param 4 ->
     * 0x94D8, spawned by the credit task (0x19B4) in task slot 14
     * (table $FF804C + 0xE0 = $FF812C, state byte / timer byte +1).
     * Its sequence: print version msg 0x1A, sleep 180 (jsr 0xEB8,
     * D0 = frames -> state 1, timer = D0, IRQ 0xC30 counts down),
     * erase with msg 0x18/F020, typewriter-print WARNING msg 0x1D
     * at sleep 1 per char (332 chars, 0x3088), sleep 60, clear
     * scroll1, spawn the main tasks, kill itself (state -> 0).
     * Total 572 logic frames (~9.5 s). Zeroing the timer cannot cut
     * the typewriter (sleep 1/char; timer 0 would wrap to 0xFF in
     * the IRQ and hang the task), so instead run extra logic frames
     * per vblank while slot 14 is alive: the exact same logic
     * sequence executes, only compressed in wall time -- version,
     * warning, clear and main-task spawn all happen, title/attract
     * then run at normal speed. One-shot: once slot 14 has been
     * seen alive and then dead, never fast-forward again (the slot
     * may be reused later). Failsafes cap the extra frames so a
     * stuck/reused slot can never fast-forward gameplay. Pad is
     * sampled per logic frame as usual, so a START press during
     * the skip still queues its coin/start pulses (compressed).
     * 32 logic frames/vblank: warning-phase logic is ~0.3 ms/frame
     * (M12A), so ~10 ms worst case inside the 16.7 ms frame. */
    if (!warn_skip_done) {
        static u8 warn_seen;
        if (SD_WRAM[0x812C]) warn_seen = 1;
        else if (warn_seen) warn_skip_done = 1;
        if (warn_seen && !warn_skip_done) {
            for (int i = 0; i < 31 && SD_WRAM[0x812C] &&
                            warn_skip_frames < 600; i++) {
                logic_frame();
                warn_skip_frames++;
            }
            if (!SD_WRAM[0x812C] || warn_skip_frames >= 600)
                warn_skip_done = 1;
        }
    }
    /* M11C cmd routing: SFX 0x20-0x74 -> PWM queue (all drained now);
     * BGM 0x00-0x1F -> COMM2/Z80 (one per vblank, MD acks);
     * 0xF0 = all-stop (PWM voices/loops + BGM stop via 0x1F);
     * other 0xF1-0xFE control (pause etc.) counted and dropped,
     * as in M10. Aliases >=0x75 wrap modulo 0x75 (m5 scan). */
    while (snd_q_tail != snd_q_head) {
        u8 cmd = snd_q[snd_q_tail];
        if (cmd == 0xF0) {
            if (MARS_SYS_COMM2 != 0) break;
            pwm_queue_stop_all();
            snd_seq = (u8)(snd_seq + 1); if (!snd_seq) snd_seq = 1;
            MARS_SYS_COMM2 = (u16)((snd_seq << 8) | 0x1F);
            snd_q_tail = (u8)((snd_q_tail + 1) & 31);
            break;
        }
        if (cmd >= 0xF1) { snd_q_tail = (u8)((snd_q_tail + 1) & 31); continue; }
        while (cmd >= 0x75) cmd = (u8)(cmd - 0x75);
        if (cmd >= 0x20) {
            pwm_queue_sfx(cmd);
            snd_q_tail = (u8)((snd_q_tail + 1) & 31);
            continue;
        }
        if (MARS_SYS_COMM2 != 0) break;
        snd_seq = (u8)(snd_seq + 1); if (!snd_seq) snd_seq = 1;
        MARS_SYS_COMM2 = (u16)((snd_seq << 8) | cmd);
        snd_q_tail = (u8)((snd_q_tail + 1) & 31);
        break;
    }
    in_logic = 0;
    /* COMM8/10/12/14 carry the bg camera + mode/scene packing
     * (gfx_master_vint); COMM4 drum events are drained by
     * pwm_service in the master main loop. */
}
void master_hint(void) {} void master_pwm(void) {} void master_cmd(void) {}
void slave_vint(void) {} void slave_pwm(void) { pwm_irq(); } void slave_dma(void) {} void slave_cmd(void) {}

static void map_pages(void)
{
    /* Unmapped pages (incl. 0x91, never touched in harness runs) point at
     * the obj backing so speculative reads stay inside SDRAM; writes to
     * them are dropped+counted by the slow path. */
    for (int i = 0; i < 256; i++) m68_page[i] = SD_G92;
    for (int i = 0; i < 16; i++) m68_page[i] = (u8 *)(CART + C_PRG + (i << 16));  /* program ROM 1 MB */
    m68_page[0x80] = io_shadow;
    m68_page[0x90] = SD_G90;
    m68_page[0x92] = SD_G92;
    m68_page[0xFF] = SD_WRAM;
}

extern u8 __hot_vma[], __hot_lma[], __hot_end[];
void master_main(void)
{
    MARS_SYS_COMM8 = 0x4D44;            /* "MD": M10D master reached main */
    vdp_init_static();                  /* static card even if logic boot hangs */
    /* cache-through dest: the slave executes render_gfx from .hot, so
     * the copy must reach SDRAM, not just the master's cache (M10B).
     * gfx_init_master itself lives in .hot: call it only after the copy. */
    cpy32((u8 *)((u32)__hot_vma | 0x20000000u), __hot_lma,
          (u32)(__hot_end - __hot_vma + 3) & ~3u);
    *(volatile u32 *)((u32)&hot_ready | 0x20000000u) = 0x484F5421u;
    gfx_init_master();                  /* M10B packet/flip pipeline */
    map_pages();
    fill32(SD_WRAM, 0, 0x10000);
    fill32(SD_G90, 0, GFX_BACKING);
    fill32(SD_G92, 0, GFX_BACKING);
    for (int i = 0; i < 0x200; i++) io_shadow[i] = 0xFF;        /* inputs released, DIP 0xFF (stub) */
    for (int i = 0; i < 0x20; i++) io_cpsa[i] = io_cpsb[i] = 0;
    /* 68000 reset from program ROM vectors */
    C.s = 1; C.ipl = 7; C.a[7] = RL(0); C.ssp = C.a[7]; C.pc = RL(4); C.irq = 0; C.ran = 0;
    pwm_init();                                                 /* M11C: PWM regs + FIFO prime */
    cpu_run();                                                  /* boot (RAM tests) to first idle, no IRQ */
    lframes++;
    *(volatile u32 *)((u32)&logic_on | 0x20000000u) = 1;        /* vblank IRQ2 frames from here */
    pwm_service();                                              /* M11C: OKI mixer, never returns */
}
void slave_main(void)
{
    while (*(volatile u32 *)((u32)&hot_ready | 0x20000000u) != 0x484F5421u) ;
    /* M11C: allow PWM timer IRQ (level 6) to preempt the renderer */
    __asm__ volatile("mov #0x50,r0\n\tldc r0,sr" ::: "r0");
    gfx_slave_main();                   /* M10B tile renderer, never returns */
}

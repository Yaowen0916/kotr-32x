/* KotR 32X M15D integration (M15A DEMO + M15B char-select +
 * M15C ghost, on M14D; analysis/M15D_INTEGRATION.md).
 * M15A demo-intro fix on M14D (analysis/M15A_DEMO.md):
 * attract knight-intro screens (s2x=s3x=-72) had an empty portrait
 * frame and missing text letters. Portrait scroll2/scroll3 codes
 * were already packed (char-select union) but the tilemap window
 * origin c0=(s2x+64)>>4 = -1 was stored in a packet byte and read
 * back unsigned (255), so blit_tilemaps clipped every tile. Packet
 * bytes 15-18 are now signed window origins. Text/stat-bar/frame
 * scroll1 codes and the title-logo tile codes are packed via
 * demo_codes.txt (tools/pack_combined.py, spill to cart 0x074000).
 *
 * M15B (on M14D): char-select prompt fix -- cursor frame
 * sprite 0x1C80 + PERCEVAL name codes were unpacked (no selection
 * indicator, blank name); cursor x now follows HUD squeeze geometry.
 * See analysis/M15B_CHARSELECT.md.
 *
 * M15C ghost fix (PicoDrive M14: Lancelot moving
 * ghost, enemy fragments/sword left on the ground, HUD Lancelot
 * glyph abnormal; see analysis/M15C_GHOST.md). Quantified in MAME:
 * fb_clear covers the pixel area exactly and no old sprite pixels
 * survive a render, but the MD-plane background step and the FB
 * sprite/HUD step land on consecutive displayed frames while
 * scrolling (camera step 9-12 px per flip at 13-16 render fps):
 * publish_cam ran in the master vint inside the same vblank in
 * which the MD 68000 vblank IRQ latches COMM8/10/12/14 into its
 * scroll registers, so BG vs sprite order depends on which IRQ
 * runs first (PicoDrive quantum scheduling differs from MAME).
 * Fixes: (1) slave pre-publishes the packet camera to COMM
 * immediately before the FS write (display period), so the MD
 * latch and the FB swap coincide at the next blank start
 * regardless of IRQ order, and the MD streamer sees the new
 * camera during the preceding display period; master publish at
 * flip completion is kept (idempotent, updates its globals).
 * (2) CRAM slot reset threshold 205 -> 248: a reset remaps every
 * slot, and if that flip's upload is blank-gate deferred the new
 * FB shows one frame with the old palette (missing priority bits
 * = fragments, wrong HUD glyph colours); overflow now falls back
 * to nearest colour with priority kept instead of remapping.
 * (3) FEN timeout no longer renders into a denied/displayed
 * buffer: the packet is not consumed and the slave retries.
 * (Static-skip gating on flip completion was tried and reverted:
 * it shifted title/char-select packet timing, diverged the
 * god-bot path and exposed a cpu_bad(0x1EB60) hang in MAME.)
 *
 * KotR 32X M14D integration (M14A CRAM + M14B window/HUD fixes
 * on M13D; see analysis/M14A_CRAM.md, M14B_WINDOW_HUD.md,
 * M14C_STRICT_TIMING.md). M14A CRAM regression fix: (PicoDrive 2.05:
 * moving character disappears, HUD U-glyph repeats, sprite left with
 * sword+feet only). Two M13A mechanisms are reverted to the M12
 * PicoDrive-proven discipline, everything else (persistent slots,
 * camera coherence, static skip, compact packet, sliding window,
 * HUD squeeze, warning skip) is kept:
 * (1) Incremental CRAM upload is gone. Its SH_CRAM_UP_N/EP marking
 *     assumed every marked slot had landed in hardware CRAM and
 *     stayed valid; a denied/late/partial upload, a stale epoch, or
 *     the slave-vblank upload racing the master vint upload left
 *     slots permanently un-uploaded (priority bit 0 = sprite hidden
 *     behind the MD planes) with no retry, because later uploads
 *     started at UP_N. Now the master uploads the full 256-slot
 *     shadow at every flip completion, after FS has changed and
 *     inside vblank (M12 order), so any missed upload self-heals at
 *     the next flip and stale slots beyond `used` are cleared.
 * (2) Slave no longer uploads CRAM / flips inside vblank (M12
 *     explicitly never wrote FS in vblank: swap timing ambiguous,
 *     frame can show with the old CRAM; PicoDrive swaps DRAM
 *     immediately on a vblank FS write and DrawSyncs on CRAM
 *     writes, so upload-then-flip could expose the old FB to the
 *     new palette after a slot reset). A render finishing in
 *     vblank defers the FS write to the display period; the swap
 *     lands at the next blank start, then the master uploads.
 * (3) HUD index cache moved out of the PWM HIST area: M13A put
 *     HUD_IDX_CACHE at GFX_RAM+0xA200 = 0x0603E200..0x0603E9FF,
 *     overlapping pwm_oki HIST (0x0603E800, 128 x u16). Every SFX
 *     HIST[cmd]++ corrupted a cache entry (even cmd: body idx+1),
 *     so HUD codes hashing to entries 384..447 drifted to wrong
 *     glyph bodies -- the repeated U. Cache now lives in the free
 *     gap between GRP_SLOTS and SPR_LUT.
 * M14B window/HUD regression fix: (1) win_update holds xo while gameplay has
 * no plausible player instead of snapping xo to centre (32 px
 * BG+sprite jump + MD streamer refill lag = stale/repeated plane
 * columns on PicoDrive); snap/edge xo steps rate-limited so the
 * published camera never jumps more than the streamer margin.
 * (2) blit_hud allocates CRAM slots only for pens present in the
 * cell body (BODY_SEEN), not all 15 pens of the group: fewer
 * persistent slots burned per frame, so the M13A slot-epoch reset
 * (which zeroes the shadow the displayed FB still references)
 * fires far less often. (3) snapshot drops HUD codes >=0x9FFF
 * explicitly: code13 0x1FFF is the F020 sentinel and collided
 * with code 0x9FFF / any >=0xA000 code. Blit coordinate math
 * (odd/even sprite tile, HUD 5/6 word merge) host-simulated
 * against naive per-pixel: no overflow/pollution found.
 *
 * KotR 32X M13D integration (see analysis/M13D_INTEGRATION.md):
 * M13A flicker/ghost fix + M13B sliding window/F020 skip (HUD 5/6
 * kept from M13A, not double-squeezed) + M13C warning skip (main).
 * Window xo rides in packet byte 14; publish_cam applies the same
 * packet's xo to both MD plane cameras at flip completion, so BG,
 * sprites and window step in the same vblank (M13A coherence
 * generalises M13B's displayed-xo sync). Sound untouched.
 *
 * KotR 32X M13A flicker/ghost fix on M12D (see analysis/M13A_FLICKER.md):
 * PicoDrive 2.05: characters flicker while moving, residual
 * ghost when moving+attacking. Root cause is temporal incoherence,
 * not FB residue (fb_clear still clears the whole back buffer):
 * the MD-plane background camera was published/applied at 60 Hz
 * while the sprite FB flips at ~16-20 fps, so the background moved
 * under a frozen sprite layer for 118/399 measured frames and the
 * sprite then snapped to a 4-8-logic-frame-old packet. Fixes:
 * (1) camera is published only when a sprite frame flip completes,
 *     using that packet's own camera (mode/scene changes publish
 *     immediately), so BG and sprites step together;
 * (2) CRAM slots are allocated persistently (colour->slot stable
 *     across frames) so a frame displayed before its CRAM upload
 *     lands still has (nearly) the right palette/priority;
 * (3) master uploads CRAM at vint entry without waiting for FS to
 *     change first, only the used slots; slave finishing a render
 *     inside vblank uploads CRAM itself and flips immediately
 *     instead of deferring the flip a whole frame;
 * (4) slave reads packets via the cache-through alias the master
 *     writes through (stale cached packet = old sprite position on
 *     real hardware); (5) HUD colour pre-scan dropped (stable slots
 *     make allocation order non-critical), TILE_LUT cleared only in
 *     tilemap mode. Sound untouched.
 *
 * KotR 32X M12B sprite/FB timing fix on the M11D integration — MD VDP
 * planes carry the WBG1 background
 * (M11A md/bg_plane.s streamer, seg0/seg1 blobs in the M11B combined
 * scene image); slave SH-2 FB-blits sprites (M11A optimised path) +
 * scroll1 HUD + char-select tilemaps (M11B, KHUD pack) with exact CPS
 * colours, all CRAM priority bit15 over the MD planes, slot 0
 * transparent. Master publishes the bg camera on COMM8/10/12
 * (cam2x/cam2y/cam3x signed px) + COMM14 packed: bits 12-11 =
 * bg_mode*2+scene, bits 10-0 = cam3y+256 (M11D arbitration: COMM4,
 * idle except cpu_bad, carries M11C OKI drum events; see main_m10.c).
 *
 * M12B FB/CRAM timing (32X hardware manual, FBCTL register): writing
 * FS during display only swaps the frame buffers at the NEXT vblank,
 * and while the swap is pending FEN=1 (frame buffer access denied);
 * palette (CRAM) access is approved only during H/V blank (PEN).
 * M11 violated both: it freed the FB the moment it wrote FS (slave
 * fb_clear/blit writes were denied until the swap, only the tail of
 * a render crossing vblank landed) and uploaded CRAM after the logic
 * frame, i.e. in active display (writes denied, slots kept 0 = no
 * priority bit, sprites hidden behind the MD planes; FB-only
 * warning/title screens black). MAME enforces neither, so it passed
 * there and failed on's M11 test (bg present, sprites
 * occasional, black opening). Correct sequence now:
 *   slave: render into back buffer (FEN must be 0) -> if still in
 *          vblank wait for display period -> request flip (FS write,
 *          flip_pending/from/seq published first) -> idle.
 *   master vint entry (vblank, BEFORE the logic frame): if a flip is
 *          pending, wait for FS to change inside this vblank, then
 *          upload that frame's CRAM shadow (PEN approved), mark it
 *          displayed and only then free the FB for the next render.
 *          Snapshot the next packet (state left by the previous logic
 *          frame) in the same early phase so the slave can start the
 *          moment the FB is freed. If FS has not changed by vblank
 *          end the flip completes next vblank; CRAM/FB release wait
 *          with it, so an unfinished or palette-less frame is never
 *          shown and the displayed buffer is never written.
 * Private research only; scene data is's, not for distribution. */
#include "render_gfx.h"
#include "mars.h"
#include "layout.h"

#define FB_W 320
#define FB_H 224
#define XOFS 32            /* centre crop: arcade x 32..351 of 384 (WoF) */
/* M13B sliding window (gameplay only): xo = arcade x of the 320
 * window's left edge, 0..64, default XOFS. See win_update(). */
#define WIN_MARGIN 24      /* hard player margin from window edges */
#define WIN_LOOK_FRAMES 90 /* sustained same-direction frames -> lookahead */
/* M13D: master-only helpers live in lo SDRAM (.text.lo, sh2.ld),
 * not .hot: A+B code growth pushed .hot+rom.bin 624 B into the OKI
 * slot (A alone had 72 B margin). lo and hot are both SDRAM, so
 * master vint speed is unchanged and the slave render path stays
 * entirely in .hot. */
#define MASTER_LO __attribute__((section(".text.lo"), noinline))
/* M15D integration: A+B+C .hot growth (13,428 -> 13,960 B) pushed
 * .hot+rom.bin 188 B into the OKI slot (rom..OKI gap was 344 B).
 * Cold code/constants move to lo SDRAM (same speed, sh2.bin cart
 * gap has room; lo .bss free was 372 B): scene_init only (slave,
 * once at start, 268 B), balancing rom..OKI and lo margins at
 * ~100 B each. No function removed. */
#define COLD_LO __attribute__((section(".text.lo"), noinline))

/* scene image in cart (SH-2 view); sprtab addr field = cart offset */
#define SCENE      ((const u8 *)0x02300000u)
#define SCENE_BG   (SCENE + 0xC0000)          /* WBG1 blob */
#define SPRTAB     ((const u32 *)SCENE)       /* u32[0x8000], big-endian */
#ifdef GFX_TEST_FRAME
#define TEST_PKT   ((const u8 *)0x023FB000u)  /* scene spare +0xFB000 (M11D: 0x2F0000 is OKI pack) */
#endif

/* s1seg0 descriptor (M8B recipe): plane origins relative to segment-
 * start camera base8, blob x0=y0=0. Camera px, same formula as the
 * M10B FB blit: camx=sXx+96-base8x*8, camy=sXy+16-base8y*8.
 * scroll2 base8=(0,98), scroll3 base8=(0,224). Scene selection will
 * replace these constants with a per-scene descriptor. */
#define CAM2X(s2x) ((s16)((s2x) + 96))
#define CAM2Y(s2y) ((s16)((s2y) + 16 - 98 * 8))
#define CAM3X(s3x) ((s16)((s3x) + 96))
#define CAM3Y(s3y) ((s16)((s3y) + 16 - 224 * 8))

/* SDRAM spare map (M11B GFX_RAM 0x06034000: .hot may use 16 KB;
 * spare map ends +0x9A00 = 0x0603DA00, below the M11C PWM queues at
 * 0x0603E000). GRP_* reuses the old EXPAND/BMASK area (FB bg blit
 * retired in M11A). */
#define GFX_RAM    0x06034000u
#define PKT(i)     ((u8 *)(GFX_RAM + (i) * 0x1000u))        /* 2 packets */
#define PKT_HDR    64u
#define PKT_OBJ    PKT_HDR                                  /* 2048 B */
#define PKT_PAL    (PKT_HDR + 2048u)                        /* 1024 B */
#define CRAM_SH(i) ((u16 *)(GFX_RAM + 0x2000u + (i) * 512u))
#define GRP_DONE   ((u8 *)(GFX_RAM + 0x2400u))   /* group slot cache valid[32] */
#define GRP_SLOTS  ((u8 *)(GFX_RAM + 0x2420u))   /* slots[32][16] per frame */
#define SPR_LUT    ((u8 *)(GFX_RAM + 0x3400u))   /* lut[512] group/pen */
#define COL_HASH   ((u32 *)(GFX_RAM + 0x3800u))  /* hash[512] colour->slot */
#define HUD_COLS   48
#define HUD_ROWS   28
#define HUD_CELLS  (HUD_COLS * HUD_ROWS)
#define HUD_PAL    (HUD_CELLS * 4u)
#define HUDPKT(i)  ((u8 *)(GFX_RAM + 0x4000u + (i) * 0x1A00u))
#define HUD_LUT    ((u8 *)(GFX_RAM + 0x7400u))
#define TM_S2_COLS 25
#define TM_S2_ROWS 15
#define TM_S3_COLS 13
#define TM_S3_ROWS 8
#define TM_S3_OFF  (TM_S2_COLS * TM_S2_ROWS * 4u)
#define TM_PAL2    (TM_S3_OFF + TM_S3_COLS * TM_S3_ROWS * 4u)
#define TM_PAL3    (TM_PAL2 + 1024u)
#define TILEPKT(i) ((u8 *)(GFX_RAM + 0x7600u + (i) * 0x1000u))
#define TILE_LUT   ((u8 *)(GFX_RAM + 0x9600u))
#define S3TAB      ((const u32 *)(SCENE + 0x20000))
#define BODY_SEEN  ((u16 *)(GFX_RAM + 0x9A00u))  /* u16[768] pen masks, M11D */
/* M13A HUD caches: code->body-index hash (cart index reads are
 * wait-stated and were a major HUD cost) + per-group slot cache.
 * M14A: these live in the free gap between GRP_SLOTS (ends +0x2620)
 * and SPR_LUT (+0x3400). M13A placed them at +0xA200.. past the PWM
 * queues, but HUD_IDX_CACHE (0x0603E200..0x0603E9FF) overlapped the
 * PWM HIST counters at 0x0603E800 (pwm_oki.c), so SFX queueing
 * corrupted cached HUD body indices. Nothing else uses +0x2800..
 * +0x323F (CRAM_SH(1) at +0x2200 is unused since M13A). */
#define HUD_IDX_CACHE ((u32 *)(GFX_RAM + 0x2800u))  /* u32[512] */
#define HUD_GRP_SLOTS ((u8 *)(GFX_RAM + 0x3000u))   /* slots[32][16] */
#define HUD_GRP_DONE  ((u16 *)(GFX_RAM + 0x3200u))  /* pen mask[32] M14B; ends +0x3240 < SPR_LUT +0x3400 */
#define SCENE_DESC (SCENE + 0xFF000)                 /* KS11 descriptor */
#define CT(p)      ((volatile __typeof__(*(p)) *)((u32)(p) | 0x20000000u))

/* shared pipeline state (cache-through) */
/* flags sit in the gap between SPR_LUT (ends +0x3600) and COL_HASH
 * (+0x3800); an earlier map put them at +0x3C00, inside COL_HASH, and
 * clearing the hash zeroed the pipeline state every frame */
#define SH_PKT_SEQ   CT((u32 *)(GFX_RAM + 0x3600u))
#define SH_RENDERED  CT((u32 *)(GFX_RAM + 0x3604u))
#define SH_READY     CT((u32 *)(GFX_RAM + 0x3608u))
#define SH_FB_FREE   CT((u32 *)(GFX_RAM + 0x360Cu))
#define SH_ENABLE    CT((u32 *)(GFX_RAM + 0x3610u))
#define SH_FLIP_PEND CT((u32 *)(GFX_RAM + 0x3614u))  /* slave -> master */
#define SH_FLIP_FROM CT((u32 *)(GFX_RAM + 0x3618u))  /* FS before request */
#define SH_FLIP_SEQ  CT((u32 *)(GFX_RAM + 0x361Cu))  /* packet being flipped */
#define SH_FLIP_USED CT((u32 *)(GFX_RAM + 0x3620u))  /* CRAM slots to upload */
#define SH_FLIP_EPOCH CT((u32 *)(GFX_RAM + 0x3624u)) /* slot allocator epoch */
/* M14A: +0x3628/+0x362C were the incremental-upload UP_N/UP_EP
 * marks; removed with incremental upload (full upload each flip). */

volatile u32 gfx_render_count, gfx_flip_count, gfx_obj_count;
volatile u32 gfx_spr_hit, gfx_spr_miss, gfx_cram_used, gfx_cram_overflow;
volatile u32 gfx_scene_ok;
volatile s32 gfx_cam2x, gfx_cam2y, gfx_cam3x, gfx_cam3y;
volatile u32 gfx_hud_ok, gfx_hud_cells, gfx_hud_miss;
volatile u32 gfx_scene_id, gfx_bg_mode, gfx_tile_miss;
/* M12B timing instrumentation (probe): flip requests by slave, CRAM
 * uploads done inside vblank vs late (must stay 0), slave FEN waits
 * before touching the FB, flip requests deferred out of vblank. */
volatile u32 gfx_flip_req, gfx_cram_vblk, gfx_cram_late;
/* M14D (M14C strict timing): flip completions deferred a vint
 * because the master vint arrived after vblank ended (late VINT);
 * the CRAM upload / camera publish / FB release then happen in
 * the next vblank instead of active display. gfx_cram_late now
 * counts only uploads actually started outside vblank (must be 0;
 * the gate below makes it unreachable). */
volatile u32 gfx_cram_defer;
volatile u32 gfx_fen_wait, gfx_fen_timeout, gfx_flip_defer, gfx_snap_count;
volatile u32 gfx_displayed_seq;   /* packet seq currently on screen */
/* M13A: persistent-slot resets, slave vblank CRAM uploads, vints the
 * camera was held for sprite coherence, flips whose FS had not yet
 * changed at master vint entry. */
volatile u32 gfx_cram_reset, gfx_cram_slave, gfx_cam_hold, gfx_flip_wait_fs;
volatile u32 gfx_skip_static;
volatile u32 gfx_cam_prepub;   /* M15C slave camera pre-publishes */
/* M13B window-follow counters (probe): current/target xo, frames xo
 * moved, frames the hard edge constraint forced a catch-up, instant
 * snaps (teleport/respawn/scene entry), frames a player centre was
 * still outside the window after correction (must stay 0 in 1P). */
volatile u32 gfx_win_xo = XOFS, gfx_win_tgt = XOFS, gfx_win_moves;
volatile u32 gfx_win_edge, gfx_win_snap, gfx_win_out;
volatile s32 gfx_pmin_ax, gfx_pmax_ax;
static int win_xo = XOFS, win_tgt = XOFS;
static int win_dir, win_run, win_still, win_lead_wx;
static u8 win_have_lead, win_was_gameplay;
static const u8 *hud_pack;                 /* KHUD pack or 0 */
static int cram_nslots = 1;    /* M13A persistent slot allocator state */
static int cram_prev_mode = -1, cram_prev_scene = -1;
static u32 cram_epoch;   /* increments on persistent-slot reset */

static u32 rd32be(const u8 *p)
{
    return ((u32)p[0] << 24) | ((u32)p[1] << 16) | ((u32)p[2] << 8) | p[3];
}
static u16 rd16be(const u8 *p) { return (u16)((p[0] << 8) | p[1]); }
static void cpy32(volatile u32 *d, const u32 *s, u32 n)
{
    for (n >>= 2; n; n--) *d++ = *s++;
}

COLD_LO static void scene_init(void)
{
    gfx_scene_ok = (rd32be(SCENE_BG) == 0x57424731u);   /* 'WBG1' seg0 */
    hud_pack = 0; gfx_hud_ok = 0;
    for (int i = 0; i < 512; i++) HUD_IDX_CACHE[i] = 0;
    if (gfx_scene_ok && rd32be(SCENE_DESC) == 0x4B533131u) {  /* 'KS11' */
        const u8 *hud = SCENE + rd32be(SCENE_DESC + 12);
        if (rd32be(hud) == 0x4B485544u) {                 /* 'KHUD' */
            hud_pack = hud; gfx_hud_ok = 1;
            /* M11D: cache each body's pen mask once (slave init) so
             * hud_alloc/blit_hud don't rescan 32 cart bytes per cell
             * per frame (cart reads are wait-stated). */
            int nb = rd16be(hud + 4);
            if (nb > 768) nb = 768;
            for (int i = 0; i < nb; i++) {
                const u8 *body = hud + 8 + 16384 + i * 32;
                u32 seen = 0;
                for (int b = 0; b < 32; b++) {
                    seen |= 1u << (body[b] >> 4);
                    seen |= 1u << (body[b] & 15);
                }
                BODY_SEEN[i] = (u16)seen;
            }
        }
    }
}

/* ---------------- FB helpers ---------------- */
/* Back buffer at 0x24000000 (draw, flip, draw again at same address).
 * Slot 0 is transparent: MD planes show through where no sprite is.
 * M15A: outside gameplay (bg_mode != 1) the MD planes are off by
 * design, but their name-table clear in md/bg_plane.s bg_switch is
 * not reliable in practice (Arthur/Perceval intros, ranking and
 * Stage 2 demo all showed the stale Stage 1 forest under the FB;
 * COMM14/BG_APPLIED read back mode 4, so the clear writes are
 * being lost, suspect VDP FIFO overflow on the tight clr.l loop).
 * Fill those frames with reserved opaque-black slot 254 instead of
 * transparent slot 0, so the intended black background does not
 * depend on the MD clear. Gameplay keeps slot 0 (MD bg shows). */
#define FB ((volatile u16 *)0x24000000u)
#define FB_BLACK_SLOT 254
static void fb_clear(u8 opaque_black)
{
    /* M16D: line table is identical in both DRAM banks; writing it
     * every render is 256 FB writes for nothing after both banks
     * have been initialised once. */
    static u8 lt_done;
    if (lt_done < 2) {
        lt_done++;
        for (int i = 0; i < 256; i++)
            FB[i] = (u16)(0x100 + (i < FB_H ? i : FB_H - 1) * (FB_W / 2));
    }
    volatile u32 *p = (volatile u32 *)0x24000200u;
    u32 fill = opaque_black ? 0xFEFEFEFEu : 0;
    for (int i = 0; i < FB_W * FB_H / 4; i++) p[i] = fill;
}
static inline volatile u16 *fb_row(int y)
{
    return FB + 0x100 + y * (FB_W / 2);
}

/* ---------------- sprite blit + CRAM allocation ---------------- */
/* M13A: one persistent CRAM shadow (CRAM_SH(0)) + persistent
 * colour->slot hash. Master uploads it only while the slave is idle
 * (flip pending/completing), slave only at its own vblank flip, so
 * a single shadow cannot be torn. nslots persists across frames. */
static u16 *cram_sh;               /* persistent shadow (cache-through) */
static int nslots;                 /* next free sprite slot, 1..254 */

static u16 cps_colour(u16 v)       /* 0xF+RGB nibbles -> BGR555 */
{
    u32 r = (v >> 8) & 15, g = (v >> 4) & 15, b = v & 15;
    r = (r << 1) | (r >> 3); g = (g << 1) | (g >> 3); b = (b << 1) | (b >> 3);
    return (u16)((b << 10) | (g << 5) | r);
}

static u8 slot_of(u8 *lut_base, const u16 *pal, int group, int pen)
{
    u8 *lut = lut_base + group * 16 + pen;
    if (*lut) return *lut;
    /* bit15 = 32X pixel priority over MD planes (DISPMODE MD-prio) */
    u16 col = (u16)(cps_colour(pal[group * 16 + pen]) | 0x8000u);
    u32 h = (col * 2654435761u) >> 23;                   /* 512 buckets */
    for (int i = 0; i < 512; i++) {
        u32 e = COL_HASH[(h + i) & 511];
        if (!e) break;
        if ((e >> 8) == col) { *lut = (u8)e; return (u8)e; }
    }
    u8 slot;
    if (nslots <= 253) {   /* 254 reserved opaque black (M15A), 255 white */
        slot = (u8)nslots++;
        cram_sh[slot] = col;
        for (int i = 0; i < 512; i++) {
            u32 *e = &COL_HASH[(h + i) & 511];
            if (!*e) { *e = ((u32)col << 8) | slot; break; }
        }
    } else {                                             /* nearest colour */
        gfx_cram_overflow++;
        int best = 1, bd = 1 << 30;
        int r = col & 31, g = (col >> 5) & 31, b = (col >> 10) & 31;
        for (int s = 1; s < nslots; s++) {
            u16 c = cram_sh[s];
            int dr = r - (c & 31), dg = g - ((c >> 5) & 31),
                db = b - ((c >> 10) & 31);
            int d = dr * dr + dg * dg + db * db;
            if (d < bd) { bd = d; best = s; }
        }
        slot = (u8)best;
    }
    *lut = slot;
    return slot;
}

/* one 16px sprite tile; body rows r0..r1 (pen 15 transparent).
 * M11A optimisation pass (test frame was ~3 vblanks/render in MAME,
 * FB writes and per-pen-pair computation dominating): group slot
 * cache (15 slot_of lookups once per group per frame, not per tile),
 * body rows read as two longwords (cart byte reads are wait-stated;
 * sprtab bodies are 4-aligned), pen pairs computed and written in
 * one pass (no ex/mk stack arrays), full-mask words written without
 * an FB read, zero-mask words skipped. */
static void blit_sprite_tile(u8 *lut, const u16 *pal, int group,
                             const u8 *body,
                             int r0, int r1, int x, int y, int hf, int vf)
{
    /* group slot cache is keyed by group only, so it is valid only
     * for the sprite palette (SPR_LUT); tilemap palettes allocate
     * per tile through their own LUT (M11B behaviour). */
    u8 local_slots[16];
    u8 *slots = local_slots;
    if (lut == SPR_LUT) {
        slots = GRP_SLOTS + group * 16;
        if (!GRP_DONE[group]) {
            for (int pen = 0; pen < 15; pen++)
                slots[pen] = slot_of(lut, pal, group, pen);
            slots[15] = 0;
            GRP_DONE[group] = 1;
        }
    } else {
        for (int pen = 0; pen < 15; pen++)
            slots[pen] = slot_of(lut, pal, group, pen);
        slots[15] = 0;
    }
    for (int dy = 0; dy < 16; dy++) {
        int sy = y + dy;
        if (sy < 0 || sy >= FB_H) continue;
        int src_r = vf ? 15 - dy : dy;
        if (src_r < r0 || src_r > r1) continue;
        const u32 *src = (const u32 *)(body + (src_r - r0) * 8);
        u32 w0 = src[0], w1 = src[1];
        u8 b[8];
        b[0] = w0 >> 24; b[1] = w0 >> 16; b[2] = w0 >> 8; b[3] = w0;
        b[4] = w1 >> 24; b[5] = w1 >> 16; b[6] = w1 >> 8; b[7] = w1;
        volatile u16 *row = fb_row(sy);
        if (x >= 0 && x <= FB_W - 16) {
            volatile u16 *d = row + (x >> 1);
            if (!(x & 1)) {
                for (int i = 0; i < 8; i++) {
                    u8 byte = hf ? (u8)((b[7 - i] << 4) | (b[7 - i] >> 4))
                                 : b[i];
                    int hi = byte >> 4, lo = byte & 15;
                    u16 mk = (u16)((hi != 15 ? 0xFF00 : 0) |
                                   (lo != 15 ? 0x00FF : 0));
                    if (!mk) continue;
                    u16 ex = (u16)((slots[hi] << 8) | slots[lo]);
                    d[i] = mk == 0xFFFF ? ex
                                        : (u16)((d[i] & ~mk) | ex);
                }
            } else {
                u16 pe = 0, pm = 0;
                for (int i = 0; i < 9; i++) {
                    u16 ce = 0, cm = 0;
                    if (i < 8) {
                        u8 byte = hf ? (u8)((b[7 - i] << 4) |
                                            (b[7 - i] >> 4)) : b[i];
                        int hi = byte >> 4, lo = byte & 15;
                        ce = (u16)((slots[hi] << 8) | slots[lo]);
                        cm = (u16)((hi != 15 ? 0xFF00 : 0) |
                                   (lo != 15 ? 0x00FF : 0));
                    }
                    u16 w = (u16)(((pe & 0xFF) << 8) | (ce >> 8));
                    u16 m = (u16)(((pm & 0xFF) << 8) | (cm >> 8));
                    if (m == 0xFFFF) d[i] = w;
                    else if (m) d[i] = (u16)((d[i] & ~m) | w);
                    pe = ce; pm = cm;
                }
            }
        } else {                        /* edge tile: per-pixel clip */
            for (int i = 0; i < 16; i++) {
                int sx = x + i;
                if (sx < 0 || sx >= FB_W) continue;
                int sp = hf ? 15 - i : i;
                u8 byte = b[sp >> 1];
                int pen = (sp & 1) ? byte & 15 : byte >> 4;
                if (pen == 15) continue;
                volatile u16 *d = row + (sx >> 1);
                *d = (sx & 1) ? (u16)((*d & 0xFF00) | slots[pen])
                              : (u16)((*d & 0x00FF) | (slots[pen] << 8));
            }
        }
    }
}

/* bg_mode 3 = char-select cursor pass only (drawn after blit_hud);
 * bg_mode 2 = all sprites except that cursor. See M15B note below. */
static void blit_sprites(const u8 *pkt, int xo, u8 bg_mode)
{
    const u16 *obj = (const u16 *)(pkt + PKT_OBJ);
    const u16 *pal = (const u16 *)(pkt + PKT_PAL);
    u32 nobj = 0;
    /* M13A compact list: master snapshot pre-filtered active entries
     * in reverse entry order (entry 0 ends up on top, M6B), so the
     * slave cache-through reads only active entries, not all 256. */
    int nent = pkt[20] | (pkt[21] << 8);
    for (int i = 0; i < nent; i++) {
        u16 x = obj[i * 4], y = obj[i * 4 + 1];
        u16 code = obj[i * 4 + 2], at = obj[i * 4 + 3];
        if ((at & 0xFF00) == 0xFF00) continue;
        if (y == 0x180 && at == 0 && code == 0) continue;
        if (!x && !y && !code && !at) continue;
        /* M15B: cursor frame is above scroll1 in the arcade (it
         * frames the selected icon); our HUD layer is drawn after
         * sprites and its opaque green/icon cells covered the frame
         * completely, so it gets its own pass after blit_hud. */
        if (bg_mode >= 2 && (code == 0x1C80) != (bg_mode == 3))
            continue;
        nobj++;
        int nx = (at & 0xFF00) ? ((at >> 8) & 15) + 1 : 1;
        int ny = (at & 0xFF00) ? ((at >> 12) & 15) + 1 : 1;
        int hf = (at >> 5) & 1, vf = (at >> 6) & 1;
        int sx = ((x & 0x1FF) - 64) - xo;   /* M13B window */
        int sy = (y & 0x1FF) - 16;
        /* M15B: char-select cursor frame (obj code 0x1C80, 2x2 tiles)
         * overlays the scroll1 icons, which blit_hud squeezes 5/6;
         * centre-crop sprite geometry would put the frame over the
         * previous icon (Lancelot mostly off-screen). Map this one
         * sprite through the HUD geometry instead, centred on the
         * squeezed icon (frame 32 px vs icon ~27 px, -3 margin).
         * Tilemap mode only; gameplay/title sprites untouched. */
        if (bg_mode == 3)
            sx = (((x & 0x1FF) - 64) * 5) / 6 - 3;
        if (sx + nx * 16 <= 0 || sx >= FB_W ||
            sy + ny * 16 <= 0 || sy >= FB_H) continue;
        for (int tys = 0; tys < ny; tys++)
            for (int txs = 0; txs < nx; txs++) {
                u32 tcode = code;
                if (at & 0xFF00) {
                    int cx = hf ? ((code + (nx - 1 - txs)) & 0xF)
                                : ((code + txs) & 0xF);
                    int cy = vf ? 0x10 * (ny - 1 - tys) : 0x10 * tys;
                    tcode = (code & ~0xFu) + cx + cy;
                }
                if (sx + txs * 16 + 16 <= 0 || sx + txs * 16 >= FB_W ||
                    sy + tys * 16 + 16 <= 0 || sy + tys * 16 >= FB_H)
                    continue;
                /* M16D sprtab cache: cart reads are wait-stated and
                 * codes repeat heavily; 256-entry direct cache
                 * (tag,ent pairs) in hot-region spare SDRAM at
                 * 0x06033800 (past .hot end, before GFX_RAM). */
                u32 *sc = (u32 *)(0x06033800u + ((tcode & 255) << 3));
                u32 ent;
                if (sc[0] == (tcode | 0x8000u)) ent = sc[1];
                else {
                    ent = SPRTAB[tcode & 0x7FFF];
                    sc[0] = tcode | 0x8000u;
                    sc[1] = ent;
                }
                if (!ent) { gfx_spr_miss++; continue; }
                gfx_spr_hit++;
                const u8 *body =
                    (const u8 *)(0x02000000u | (ent & 0xFFFFFFu));
                blit_sprite_tile(SPR_LUT, pal, at & 31, body,
                                 ent >> 28, (ent >> 24) & 15,
                                 sx + txs * 16, sy + tys * 16, hf, vf);
            }
    }
    if (bg_mode != 3) gfx_obj_count = nobj;
}

/* ---------------- scroll1 HUD blit (M11B) ---------------- */
/* KHUD pack: header 8 B, s16 BE index[8192] for codes 0x8000..0x9FFF
 * (>=0 body, -1 transparent tile, -2 not packed), 32 B bodies.
 * Geometry matches the host renderer (M6B): cell (col,row) of the
 * 48x28 snapshot window sits at arcade ((col)*8, row*8), centre
 * M13A: HUD layer scaled 5/6 in x (384->320, see blit_hud);
 * s1x/s1y scroll applied (observed always 0). */
static const u8 *hud_body(u16 code, int *miss, int *idx_out)
{
    *miss = 0; *idx_out = -1;
    if (!hud_pack) { *miss = 1; return 0; }
    u32 *cache = &HUD_IDX_CACHE[(code * 2654435761u) >> 23 & 511];
    if ((*cache >> 16) == code) {
        s16 idx = (s16)(*cache & 0xFFFF) - 2;
        if (idx == -1) return 0;
        if (idx < 0) { *miss = 1; return 0; }
        *idx_out = idx;
        return hud_pack + 8 + 16384 + idx * 32;
    }
    s16 idx;
    if (code >= 0x8000 && code < 0xA000) {
        idx = (s16)rd16be(hud_pack + 8 + (code - 0x8000) * 2);
    } else {            /* exception table after the bodies (0xF020) */
        const u8 *exc = hud_pack + 8 + 16384 +
                        rd16be(hud_pack + 4) * 32;
        idx = -2;
        for (int i = 0, n = rd16be(exc); i < n; i++)
            if (rd16be(exc + 2 + i * 4) == code)
                idx = (s16)rd16be(exc + 4 + i * 4);
    }
    *cache = ((u32)code << 16) | (u16)(idx + 2);
    if (idx == -1) return 0;                    /* transparent tile */
    if (idx < 0) { *miss = 1; return 0; }
    *idx_out = idx;
    return hud_pack + 8 + 16384 + idx * 32;
}

/* M13A: HUD colours allocate on demand inside blit_hud; the old
 * hud_alloc pre-scan (1344 cells) is gone -- persistent slots make
 * allocation order non-critical. */
static void blit_hud(const u8 *pkt, const u8 *hpkt, s16 s1x, s16 s1y)
{
    /* M13A HUD rearrangement: scroll1 is 384 px wide, FB is 320.
     * Centre-cropping (x-32) cut the P1 portrait/name on the left
     * and the P3 block on the right (PicoDrive screenshot:
     * Lancelot/Arthur/Perceval names cropped/overlapping at the
     * edges). The HUD layer is therefore scaled 5/6 horizontally
     * (384 -> 320): every name/bar is complete, blocks cannot
     * overlap, glyphs are squeezed by 1-2 px. (M13D: this M13A HUD
 * squeeze is the one kept; M13B's pixel-drop squeeze is NOT also
     * applied -- no double scaling. Scroll1 does not follow the M13B
     * gameplay window.) s1x is observed always 0; the mapping
     * uses arcade x = col*8 - s1x. */
    const u32 *cells = (const u32 *)hpkt;   /* M13A compact entries */
    const u16 *pal1 = (const u16 *)(hpkt + HUD_PAL);
    u32 ncell = 0;
    int nent = pkt[22] | (pkt[23] << 8);
    for (int ei = 0; ei < nent; ei++) {
        u32 e = cells[ei];
        int row = e >> 27, col = (e >> 21) & 63;
        u16 code13 = e & 0x1FFF;
        u16 code = code13 == 0x1FFF ? 0xF020 : (u16)(0x8000 + code13);
        /* M13B: 0xF020 warning fill cells decode as tile 0x1020 and
         * render as pink bar strips under the text; the arcade
         * warning screen has no strips, so treat as blank. */
        if (code == 0xF020) continue;
        u16 at = (u16)(((e >> 16) & 31) | (((e >> 15) & 1) << 5) |
                       (((e >> 14) & 1) << 6));
        {
            int y = row * 8 - s1y;
            if (y + 8 <= 0 || y >= FB_H) continue;
            int ax = col * 8 - s1x;              /* arcade x 0..383 */
            /* no division in the blit loop (SH-2 has no divider):
             * x0 = ax*5/6 via table for s1x=0, src px via table. */
            static const u16 hud_x0[49] = {
                0,6,13,20,26,33,40,46,53,60,66,73,80,86,93,100,
                106,113,120,126,133,140,146,153,160,166,173,180,186,193,
                200,206,213,220,226,233,240,246,253,260,266,273,280,286,
                293,300,306,313,320 };
            int x0 = s1x == 0 ? hud_x0[col] : ax * 5 / 6;
            int x1 = s1x == 0 ? hud_x0[col + 1] : (ax + 8) * 5 / 6;
            if (x1 <= 0 || x0 >= FB_W) continue;
            int w = x1 - x0;                     /* 6 or 7 px */
            ncell++;
            int miss, idx; const u8 *body = hud_body(code, &miss, &idx);
            if (!body) { if (miss) gfx_hud_miss++; continue; }
            /* per-group slot cache: cells share few palette groups,
             * slot_of per pen per cell was pure overhead. Pens not
             * allocated for this group stay 0 but are never drawn
             * (body pen mask check via BODY_SEEN on first use). */
            u8 *slots = HUD_GRP_SLOTS + (at & 31) * 16;
            /* M14B: allocate only pens this body actually uses
             * (BODY_SEEN mask from scene_init); allocating all 15
             * pens of every HUD group burned persistent CRAM slots
             * on colours never drawn and hastened slot-epoch resets. */
            u16 seen = (idx >= 0 && idx < 768) ? BODY_SEEN[idx]
                                               : (u16)0x7FFF;
            if (seen == 0x8000) continue;   /* all-transparent body */
            u16 *done = &HUD_GRP_DONE[at & 31];
            if (!*done) slots[15] = 0;
            for (int pen = 0; (seen & ~*done) && pen < 15; pen++) {
                if (!(seen & (1u << pen)) || (*done & (1u << pen)))
                    continue;
                slots[pen] = slot_of(HUD_LUT, pal1, at & 31, pen);
                *done |= (u16)(1u << pen);
            }
            int hf = (at >> 5) & 1, vf = (at >> 6) & 1;
            /* M16D word-wise row blit (ablation: HUD was the top
             * render cost, NO_HUD +63% renders). Pens extracted by
             * shifts, squeeze/flip via select table, FB written as
             * up to 4 masked words per row. */
            static const u8 sel[2][2][7] = {
                { {0,1,2,4,5,6,0}, {7,6,5,3,2,1,0} },   /* w6 */
                { {0,1,2,3,4,5,6}, {7,6,5,4,3,2,1} } }; /* w7 */
            const u8 *sp = sel[w == 7][hf];
            int wi0 = x0 >> 1, off = x0 & 1;
            for (int dy = 0; dy < 8; dy++) {
                int sy = y + dy;
                if (sy < 0 || sy >= FB_H) continue;
                const u8 *src = body + (vf ? 7 - dy : dy) * 4;
                u32 rw = *(const u32 *)src;   /* one cart longword/row */
                if (rw == 0xFFFFFFFFu) continue;  /* all transparent */
                u8 pen[8];
                pen[0] = rw >> 28; pen[1] = (rw >> 24) & 15;
                pen[2] = (rw >> 20) & 15; pen[3] = (rw >> 16) & 15;
                pen[4] = (rw >> 12) & 15; pen[5] = (rw >> 8) & 15;
                pen[6] = (rw >> 4) & 15; pen[7] = rw & 15;
                u8 sv[7]; u8 sm[7];
                for (int dx = 0; dx < w; dx++) {
                    int pn = pen[sp[dx]];
                    sv[dx] = slots[pn];
                    sm[dx] = pn != 15;
                }
                volatile u16 *fbrow = fb_row(sy);
                for (int j = 0; j < 4 && wi0 + j < FB_W / 2; j++) {
                    int a = j * 2 - off, b = a + 1;
                    u16 m = 0, v = 0;
                    if (a >= 0 && a < w && sm[a]) {
                        m |= 0xFF00; v |= (u16)(sv[a] << 8);
                    }
                    if (b >= 0 && b < w && sm[b]) {
                        m |= 0x00FF; v |= sv[b];
                    }
                    if (m == 0xFFFF) fbrow[wi0 + j] = v;
                    else if (m)
                        fbrow[wi0 + j] =
                            (u16)((fbrow[wi0 + j] & ~m) | v);
                }
            }
        }
    }
    gfx_hud_cells = ncell;
}


/* ---------------- char-select tilemaps (M11B) ---------------- */
/* Portraits are scroll3 (32x32, palette page 3) behind scroll2
 * (16x16, page 2); codes live in the combined scene sprtab/s3tab.
 * Snapshot windows + origins come from the master (packet header). */
static void blit_s3_tile(const u16 *pal, int group, const u8 *body,
                         int q0, int q1, int x, int y, int hf, int vf)
{
    u8 slots[16] = {0};
    for (int pen = 0; pen < 15; pen++)
        slots[pen] = slot_of(TILE_LUT + 512, pal, group, pen);
    for (int dy = 0; dy < 32; dy++) {
        int sy = y + dy;
        if (sy < 0 || sy >= FB_H) continue;
        int src_r = vf ? 31 - dy : dy;
        if (src_r < q0 || src_r > q1) continue;
        const u8 *src = body + (src_r - q0) * 16;
        volatile u16 *row = fb_row(sy);
        for (int i = 0; i < 32; i++) {
            int sx = x + i;
            if (sx < 0 || sx >= FB_W) continue;
            int px = hf ? 31 - i : i;
            u8 b = src[px >> 1];
            int pen = (px & 1) ? b & 15 : b >> 4;
            if (pen == 15) continue;
            volatile u16 *d = row + (sx >> 1);
            *d = (sx & 1) ? (u16)((*d & 0xFF00) | slots[pen])
                          : (u16)((*d & 0x00FF) | (slots[pen] << 8));
        }
    }
}

static void blit_tilemaps(const u8 *pkt, const u8 *tpkt,
                          s16 s2x, s16 s2y, s16 s3x, s16 s3y)
{
    const u32 *s3cells = (const u32 *)(tpkt + TM_S3_OFF);
    const u16 *pal3 = (const u16 *)(tpkt + TM_PAL3);
    /* M15A: window origins are signed bytes. Knight-intro screens
     * scroll to s2x=s3x=-72, so c0=-1; reading it unsigned (255)
     * clipped the whole tilemap (empty portrait frame). */
    int c0 = (s8)pkt[17], r0 = (s8)pkt[18];
    for (int ei = 0, n = pkt[26]; ei < n; ei++) {
        u32 e = s3cells[ei];
        int row = e >> 28, col = (e >> 23) & 31;
        u16 code = e & 0xFFFF;
        u16 at = (u16)(((e >> 18) & 31) | (((e >> 17) & 1) << 5) |
                       (((e >> 16) & 1) << 6));
        {
            int x = (c0 + col) * 32 - (s3x + 64) - XOFS;
            int y = (r0 + row) * 32 - (s3y + 16);
            if (x + 32 <= 0 || x >= FB_W || y + 32 <= 0 || y >= FB_H)
                continue;
            u32 ent = code < 0x2000 ? S3TAB[code] : 0;
            if (!ent) { gfx_tile_miss++; continue; }
            const u8 *body =
                (const u8 *)(0x02000000u | (ent & 0x3FFFFFu));
            blit_s3_tile(pal3, at & 31, body, ent >> 27,
                         (ent >> 22) & 31, x, y,
                         (at >> 5) & 1, (at >> 6) & 1);
        }
    }
    const u32 *s2cells = (const u32 *)tpkt;
    const u16 *pal2 = (const u16 *)(tpkt + TM_PAL2);
    c0 = (s8)pkt[15]; r0 = (s8)pkt[16];   /* signed, see above */
    for (int ei = 0, n = pkt[24] | (pkt[25] << 8); ei < n; ei++) {
        u32 e = s2cells[ei];
        int row = e >> 28, col = (e >> 23) & 31;
        u16 code = e & 0xFFFF;
        u16 at = (u16)(((e >> 18) & 31) | (((e >> 17) & 1) << 5) |
                       (((e >> 16) & 1) << 6));
        {
            int x = (c0 + col) * 16 - (s2x + 64) - XOFS;
            int y = (r0 + row) * 16 - (s2y + 16);
            if (x + 16 <= 0 || x >= FB_W || y + 16 <= 0 || y >= FB_H)
                continue;
            u32 ent = SPRTAB[code & 0x7FFF];
            if (!ent) { gfx_tile_miss++; continue; }
            const u8 *body =
                (const u8 *)(0x02000000u | (ent & 0xFFFFFFu));
            blit_sprite_tile(TILE_LUT, pal2, at & 31, body,
                             ent >> 28, (ent >> 24) & 15, x, y,
                             (at >> 5) & 1, (at >> 6) & 1);
        }
    }
}

/* ---------------- packet render (slave) ---------------- */
static void render_packet(u32 seq)
{
    /* M13A: cache-through reads -- the master snapshot writes through
     * the CT alias; reading the cached alias could return the packet
     * from two renders ago (old sprite positions = ghost) on HW. */
    const u8 *pkt = (const u8 *)CT(PKT(seq & 1));
    const u8 *hpkt = (const u8 *)CT(HUDPKT(seq & 1));
    u8 scene = pkt[8] & 1, bg_mode = pkt[9];  /* 0 off 1 WBG1 2 tilemap */
    s16 s1x = (s16)((pkt[10] << 8) | pkt[11]);
    s16 s1y = (s16)((pkt[12] << 8) | pkt[13]);
    s16 s2x = (s16)((pkt[0] << 8) | pkt[1]), s2y = (s16)((pkt[2] << 8) | pkt[3]);
    s16 s3x = (s16)((pkt[4] << 8) | pkt[5]), s3y = (s16)((pkt[6] << 8) | pkt[7]);
    gfx_scene_id = scene; gfx_bg_mode = bg_mode;
    cram_sh = (u16 *)CT(CRAM_SH(0));
    /* M13A persistent slots: reset only on mode/scene change or when
     * accumulated colours approach the slot limit (headroom for a
     * frame's new colours, so allocation never resets mid-blit). */
    /* M16D: reset only on bg_mode change. M15C raised the count
     * threshold to 248, but any epoch reset inside gameplay remaps
     * every slot; if that flip's CRAM upload is blank-gate deferred
     * on strict timing, the new FB shows with the old palette for
     * a frame -- slots that were unused read priority=0 and the
     * hero/item bodies vanish behind the MD planes (M15:
     * disappearance instants, broken item residue). Scene change
     * seg0->seg1 inside gameplay had the same hazard. Now slot
     * meanings are stable for the whole gameplay session; colours
     * beyond slot 253 take slot_of's nearest-colour path, which
     * keeps the priority bit. Entering gameplay still resets, so
     * the full 253 slots serve gameplay colours. */
    if (bg_mode != cram_prev_mode) {
        for (int i = 0; i < 256; i++) cram_sh[i] = 0;
        cram_sh[FB_BLACK_SLOT] = 0x8000;  /* black + priority (M15A) */
        cram_sh[255] = 0xFFFF;   /* white + priority */
        for (int i = 0; i < 512; i++) COL_HASH[i] = 0;
        cram_nslots = 1;
        cram_epoch++;
        gfx_cram_reset++;
        cram_prev_mode = bg_mode; cram_prev_scene = scene; (void)cram_prev_scene;
    }
    nslots = cram_nslots;
    for (int i = 0; i < 512; i++) { SPR_LUT[i] = 0; HUD_LUT[i] = 0; }
    if (bg_mode == 2)
        for (int i = 0; i < 1024; i++) TILE_LUT[i] = 0;
    for (int i = 0; i < 32; i++) { GRP_DONE[i] = 0; HUD_GRP_DONE[i] = 0; } /* u16 mask */
    fb_clear(bg_mode != 1);  /* full clear; opaque black off-gameplay */
    if (gfx_scene_ok) {
        if (bg_mode == 2)
            blit_tilemaps(pkt, (const u8 *)CT(TILEPKT(seq & 1)),
                          s2x, s2y, s3x, s3y);
        blit_sprites(pkt, bg_mode == 1 ? pkt[14] : XOFS, bg_mode);
        blit_hud(pkt, hpkt, s1x, s1y);  /* scroll1 is the top layer */
        if (bg_mode == 2)   /* M15B: char-select cursor over HUD */
            blit_sprites(pkt, XOFS, 3);
    }
    cram_nslots = nslots;
    gfx_cram_used = nslots - 1;   /* persistent slots allocated */
    gfx_render_count++;
}

/* M14A: upload the full 256-slot shadow at every flip completion
 * (M12 discipline). Persistent allocation keeps slot meanings stable
 * across frames, but the upload itself is unconditional: no UP_N/EP
 * marking that can strand slots if an upload is denied (PEN), late,
 * partial, or raced by the other CPU. Slots past the allocator's
 * used count are zero in the shadow (reset zeroes it, allocation
 * only fills upward), so stale colours from a previous epoch are
 * cleared instead of lingering. Master-only, inside vblank, after
 * FS has changed (see gfx_master_vint). */
static void cram_upload(void)
{
    /* M16D: upload only the allocator's used slots plus reserved
     * 254/255. The full-256 upload spent blank time writing zero
     * slots; on strict timing a late vint then risks PEN denying
     * the tail (the newest colours = hero/item fragments). Used
     * count rides in SH_FLIP_USED from the slave. Slots past used
     * keep whatever CRAM held, but no FB pixel references them
     * (allocator only hands out < used, epoch reset zeroes the
     * shadow and the first upload after reset has used>=1 with
     * 254/255 written; stale slots stay unreferenced). */
    u16 *sh = (u16 *)CT(CRAM_SH(0));
    volatile u16 *cram = &MARS_CRAM;
    int used = (int)*SH_FLIP_USED;
    if (used < 1) used = 1;
    if (used > 254) used = 254;
    for (int i = 0; i < used; i++) cram[i] = sh[i];
    cram[FB_BLACK_SLOT] = sh[FB_BLACK_SLOT];
    cram[255] = sh[255];
}

void gfx_slave_main(void)
{
    scene_init();
    while (!*SH_ENABLE) ;
    for (;;) {
        u32 seq = *SH_PKT_SEQ;
        /* M13A static-frame skip: identical packet hash to the frame
         * on screen (title/char-select/warning) -- keep displaying
         * it instead of re-rendering; hash covers obj/HUD/tilemap
         * entries, palettes and scroll/scene regs (snapshot). */
        if (seq != *SH_RENDERED) {
            const u8 *pkt = (const u8 *)CT(PKT(seq & 1));
            u32 hash = (pkt[27] << 24) | (pkt[28] << 16) |
                       (pkt[29] << 8) | pkt[30];
            static u32 last_hash;
            static u32 fen_timeout_seq;
            if (hash && hash == last_hash) {
                *SH_RENDERED = seq;
                gfx_skip_static++;
                continue;
            }
            if (*SH_FB_FREE && !*SH_FLIP_PEND) {
            /* FB access is denied while FEN=1 (flip swap pending).
             * The master only frees the FB after FS changed, so FEN
             * should already be 0; wait anyway (bounded, counted).
             * M15C: on timeout do NOT render into the denied (or
             * still displayed) buffer -- that is exactly how old
             * sprite fragments survive a clear on strict timing.
             * The packet stays unconsumed and is retried. */
            {
                int w = 0;
                while ((MARS_VDP_FBCTL & MARS_VDP_FEN) && w < 200000) w++;
                if (w) gfx_fen_wait++;
                if (MARS_VDP_FBCTL & MARS_VDP_FEN) {
                    if (fen_timeout_seq != seq) {
                        gfx_fen_timeout++;
                        fen_timeout_seq = seq;
                    }
                    for (volatile int i = 0; i < 200; i++) ;
                    continue;
                }
            }
            last_hash = hash;
            *SH_FB_FREE = 0;
            render_packet(seq);
            /* Request the flip ourselves, as soon as the frame is
             * complete (M14A: M12 discipline restored). Never write
             * FS during vblank and never upload CRAM from the slave:
             * M13A's slave vblank upload+immediate flip exposed the
             * displayed FB to the new palette after a slot reset
             * (PicoDrive swaps DRAM at once on a vblank FS write and
             * DrawSyncs scanlines on CRAM writes), and its
             * incremental-upload marking could strand slots. A
             * render finishing in vblank defers the FS write to the
             * display period (PWM IRQ still preempts this spin);
             * the swap then lands at the next blank start and the
             * master uploads the full CRAM shadow in that vblank,
             * after FS changed, before the display period.
             * READY/RENDERED are published before the FS write so
             * the master can snapshot the next packet while the flip
             * is pending (the slave still waits for FB_FREE). */
            {
                u16 from = (u16)(MARS_VDP_FBCTL & MARS_VDP_FS);
                *SH_FLIP_FROM = from;
                *SH_FLIP_SEQ = seq;
                *SH_FLIP_USED = (u32)nslots;
                *SH_FLIP_EPOCH = cram_epoch;
                *SH_FLIP_PEND = 1;
                *SH_READY = seq;
                *SH_RENDERED = seq;
                if (MARS_VDP_FBCTL & MARS_VDP_VBLK) {
                    gfx_flip_defer++;
                    while (MARS_VDP_FBCTL & MARS_VDP_VBLK) ;
                }
                /* M15C camera pre-publish (gameplay only): write
                 * this packet's camera to COMM now, in the display
                 * period just before the FS write, so the MD
                 * vblank IRQ latches it at the same blank start at
                 * which the FB swaps -- BG and sprite/HUD step in
                 * the same displayed frame whichever IRQ runs
                 * first. Same formula as publish_cam(); the master
                 * re-publishes identical values at flip completion.
                 * Mode/scene transitions keep the master path. */
                if (pkt[9] == 1) {
                    s16 s2x = (s16)((pkt[0] << 8) | pkt[1]);
                    s16 s2y = (s16)((pkt[2] << 8) | pkt[3]);
                    s16 s3x = (s16)((pkt[4] << 8) | pkt[5]);
                    s16 s3y = (s16)((pkt[6] << 8) | pkt[7]);
                    int dxo = (int)pkt[14] - XOFS;
                    s32 cy = CAM3Y(s3y);
                    if (cy < -256) cy = -256;
                    if (cy > 1791) cy = 1791;
                    MARS_SYS_COMM8 = (u16)(CAM2X(s2x) + dxo);
                    MARS_SYS_COMM10 = (u16)CAM2Y(s2y);
                    MARS_SYS_COMM12 = (u16)(CAM3X(s3x) + dxo);
                    MARS_SYS_COMM14 =
                        (u16)(((u32)(2 + (pkt[8] & 1)) << 11) |
                              (u32)(cy + 256));
                    gfx_cam_prepub++;
                }
                MARS_VDP_FBCTL = (u16)(from ^ 1);
                gfx_flip_req++;
            }
            }
        } else {
            for (volatile int i = 0; i < 200; i++) ;  /* bus-friendly poll */
        }
    }
}

/* ---------------- master side ---------------- */

MASTER_LO void gfx_init_master(void)
{
    *SH_PKT_SEQ = 0; *SH_RENDERED = 0; *SH_READY = 0;
    *SH_FLIP_PEND = 0; *SH_FLIP_FROM = 0; *SH_FLIP_SEQ = 0;
    *SH_FB_FREE = 1; *SH_ENABLE = 1;
    gfx_displayed_seq = 0;
}

__attribute__((optimize("Os"))) static void snapshot(u32 seq, const u16 *obj, const u16 *pal,
                     s16 s2x, s16 s2y, s16 s3x, s16 s3y,
                     const u8 *gfxram,
                     s16 s1x, s16 s1y, u8 scene, u8 bg_mode, u8 xo)
{
    volatile u8 *pkt = CT(PKT(seq & 1));
    u32 hash = 2166136261u;   /* M13A static-frame packet hash */
#define HMIX(v) do { hash ^= (u32)(v) + (hash << 6) + (hash >> 2); } while (0)
    HMIX(s2x); HMIX(s2y); HMIX(s3x); HMIX(s3y);
    HMIX(s1x); HMIX(s1y); HMIX(scene); HMIX(bg_mode); HMIX(xo);
#ifdef GFX_TEST_FRAME
    (void)gfxram; (void)s1x; (void)s1y; (void)scene; (void)bg_mode;
    /* test packet in cart: 'K10T', s2x s2y s3x s3y (BE s16), obj, pal */
    obj = (const u16 *)(TEST_PKT + 12);
    pal = (const u16 *)(TEST_PKT + 12 + 2048);
    cpy32((volatile u32 *)pkt, (const u32 *)(TEST_PKT + 4), 8);
    pkt[8] = 0; pkt[9] = 1; pkt[10] = pkt[11] = pkt[12] = pkt[13] = 0;
    pkt[14] = XOFS;
    pkt[22] = pkt[23] = pkt[24] = pkt[25] = pkt[26] = 0;  /* no HUD/tilemap */
#else
    pkt[0] = s2x >> 8; pkt[1] = s2x; pkt[2] = s2y >> 8; pkt[3] = s2y;
    pkt[4] = s3x >> 8; pkt[5] = s3x; pkt[6] = s3y >> 8; pkt[7] = s3y;
    pkt[8] = scene; pkt[9] = bg_mode;
    pkt[10] = s1x >> 8; pkt[11] = s1x; pkt[12] = s1y >> 8; pkt[13] = s1y;
    pkt[14] = xo;                    /* M13B window left (gameplay) */
#endif
    /* M13A compact obj list: active entries only, reverse order.
     * The slave reads the packet cache-through (master writes CT);
     * compacting keeps those uncached reads to active entries and
     * cuts master CT writes. Filters mirror blit_sprites. */
    {
        volatile u16 *d = (volatile u16 *)(pkt + PKT_OBJ);
        int n = 0;
        for (int i = 255; i >= 0; i--) {
            u16 x = obj[i * 4], y = obj[i * 4 + 1];
            u16 code = obj[i * 4 + 2], at = obj[i * 4 + 3];
            if ((at & 0xFF00) == 0xFF00) continue;
            if (y == 0x180 && at == 0 && code == 0) continue;
            if (!x && !y && !code && !at) continue;
            d[n * 4] = x; d[n * 4 + 1] = y;
            d[n * 4 + 2] = code; d[n * 4 + 3] = at;
            HMIX(x); HMIX(y); HMIX(code); HMIX(at);
            n++;
        }
        pkt[20] = n; pkt[21] = n >> 8;
    }
    { const u32 *pw = (const u32 *)pal;
      u32 ph = 2166136261u;
      for (int i = 0; i < 256; i++) { ph ^= pw[i]; ph *= 16777619u; }
      HMIX(ph);
      /* M16D: skip the 1 KB cache-through palette copy when this
       * packet parity already holds the identical palette (the
       * common case; flashing effects change the hash and copy). */
      static u32 pal_hash[2];
      if (ph != pal_hash[seq & 1]) {
          pal_hash[seq & 1] = ph;
          cpy32((volatile u32 *)(pkt + PKT_PAL), pw, 1024);
      } }
#ifndef GFX_TEST_FRAME
    {   /* M11B scroll1 window (cols 8..55, rows 2..29) compacted to
         * visible cells (M13A entry: row5|col6|group5|hf|vf|code13,
         * code13 = code-0x8000, 0x1FFF = exception code 0xF020) +
         * palette page 1 at the fixed HUD_PAL offset. */
        volatile u32 *h = CT((u32 *)HUDPKT(seq & 1));
        int n = 0;
        for (int row = 0; row < HUD_ROWS; row++) {
            int r = row + 2;
            for (int col = 0; col < HUD_COLS; col++) {
                int c = col + 8;
                int idx = (r & 0x1F) + (c << 5) + ((r & 0x20) << 6);
                const u16 *e = (const u16 *)(gfxram + idx * 4);
                u16 code = e[0], at = e[1];
                /* M14B: 0xF020 fill + any code >=0x9FFF dropped here;
                 * code13 0x1FFF was the F020 sentinel and collided
                 * with code 0x9FFF itself (and all >=0xA000 codes,
                 * which blit_hud then silently skipped as F020). */
                if (code == 0x8820 || code < 0x8000 || code >= 0x9FFF)
                    continue;
                u32 code13 = code - 0x8000;   /* 0..0x1FFE, no sentinel */
                u32 ent = ((u32)row << 27) | ((u32)col << 21) |
                          ((u32)(at & 31) << 16) |
                          ((u32)((at >> 5) & 1) << 15) |
                          ((u32)((at >> 6) & 1) << 14) | code13;
                h[n++] = ent; HMIX(ent);
            }
        }
        pkt[22] = n; pkt[23] = n >> 8;
        { const u32 *p1 = (const u32 *)(gfxram + 0xC400);
          u32 ph = 2166136261u;
          for (int i = 0; i < 256; i++) { ph ^= p1[i]; ph *= 16777619u; }
          HMIX(ph);
          static u32 hud_pal_hash[2];
          if (ph != hud_pal_hash[seq & 1]) {
              hud_pal_hash[seq & 1] = ph;
              cpy32(h + HUD_CELLS, p1, 1024);
          } }
    }
    pkt[24] = pkt[25] = pkt[26] = 0;
    if (bg_mode == 2) {   /* char-select/intro tilemap windows compacted
                           * (entry row4|col5|group5|hf|vf|code16);
                           * pkt[15..18] window origins are SIGNED bytes
                           * (M15A: intro s2x=s3x=-72 gives c0=-1; the
                           * c&63/r&mask idx math below already wraps) */
        volatile u32 *t = CT((u32 *)TILEPKT(seq & 1));
        int c0 = (s2x + 64) >> 4, r0 = (s2y + 16) >> 4, n = 0;
        pkt[15] = c0; pkt[16] = r0;
        for (int row = 0; row < TM_S2_ROWS; row++)
            for (int col = 0; col < TM_S2_COLS; col++) {
                int r = r0 + row, c = c0 + col;
                int idx = (r & 15) + ((c & 63) << 4) + ((r & 0x30) << 6);
                const u16 *e = (const u16 *)(gfxram + 0x4000 + idx * 4);
                if (e[0] == 0x4C00) continue;
                u32 ent = ((u32)row << 28) | ((u32)col << 23) |
                          ((u32)(e[1] & 31) << 18) |
                          ((u32)((e[1] >> 5) & 1) << 17) |
                          ((u32)((e[1] >> 6) & 1) << 16) | e[0];
                t[n++] = ent; HMIX(ent);
            }
        pkt[24] = n; pkt[25] = n >> 8;
        c0 = (s3x + 64) >> 5; r0 = (s3y + 16) >> 5; n = 0;
        pkt[17] = c0; pkt[18] = r0;
        volatile u32 *t3 = t + TM_S3_OFF / 4;
        for (int row = 0; row < TM_S3_ROWS; row++)
            for (int col = 0; col < TM_S3_COLS; col++) {
                int r = r0 + row, c = c0 + col;
                int idx = (r & 7) + ((c & 63) << 3) + ((r & 0x38) << 6);
                const u16 *e = (const u16 *)(gfxram + 0x8000 + idx * 4);
                if (e[0] == 0x1A00) continue;
                u32 ent = ((u32)row << 28) | ((u32)col << 23) |
                          ((u32)(e[1] & 31) << 18) |
                          ((u32)((e[1] >> 5) & 1) << 17) |
                          ((u32)((e[1] >> 6) & 1) << 16) | e[0];
                t3[n++] = ent; HMIX(ent);
            }
        pkt[26] = n;
        cpy32(t + TM_PAL2 / 4, (const u32 *)(gfxram + 0xC800), 1024);
        cpy32(t + TM_PAL3 / 4, (const u32 *)(gfxram + 0xCC00), 1024);
        { const u32 *p2 = (const u32 *)(gfxram + 0xC800);
          const u32 *p3 = (const u32 *)(gfxram + 0xCC00);
          for (int i = 0; i < 256; i++) { HMIX(p2[i]); HMIX(p3[i]); } }
    }
#endif
    if (!hash) hash = 1;
    pkt[27] = hash >> 24; pkt[28] = hash >> 16;
    pkt[29] = hash >> 8; pkt[30] = hash;
#undef HMIX
}


/* M13B sliding-window follow, adapted from WoF_32X cam_follow
 * (p1/sh2/render.c V3.13/V3.15, read-only reference; logic rewritten
 * for KotR coordinates: xo 0..64 here = WoF 64..128 in obj coords).
 * Differences: lookahead after 90 sustained frames (WoF 180: KotR
 * fight locks let the player cross the arena faster than WoF's
 * scroll-following stages), instant snap when a player centre is
 * outside the window (teleport/respawn/scene entry only -- normal
 * movement cannot jump the 24 px margin in one frame). M13D sync:
 * xo is stored in the packet (byte 14) and publish_cam() applies
 * the flipped packet's xo to both MD cameras, so background,
 * sprites and window shift in the same vblank -- this replaces
 * M13B's separate win_disp/win_xo_seq tracking. Enemies are not
 * tracked: with enemies on both edges any window crops one side,
 * and WoF shipped player-only follow; an enemy approaching the
 * player enters the window with the player margin as warning. */
MASTER_LO static void win_update(u8 bg_mode, u8 have_player,
                       s16 pmin_ax, s16 pmax_ax, s16 lead_wx)
{
    if (bg_mode != 1) {
        win_xo = win_tgt = XOFS;
        win_dir = win_run = win_still = 0; win_have_lead = 0;
        win_was_gameplay = 0;
        gfx_win_xo = gfx_win_tgt = XOFS;
        return;
    }
    if (!have_player) {
        /* M14B: gameplay but no plausible player this vint (death,
         * respawn, seg transition ax filtered in main, demo gap).
         * HOLD xo: the old code reset xo to centre here, a 32 px
         * BG+sprite jump in one published packet; the MD streamer
         * (one column op per bg_step, VDP FIFO-throttled on
         * PicoDrive/HW) then showed stale wrap-around name-table
         * columns (repeated glyphs) while refilling. Holding keeps
         * sprite xo and plane dxo consistent; lookahead state is
         * kept, only the lead-x delta baseline is dropped. */
        win_have_lead = 0;
        gfx_win_xo = win_xo; gfx_win_tgt = win_tgt;
        return;
    }
    gfx_pmin_ax = pmin_ax; gfx_pmax_ax = pmax_ax;
    /* direction of the lead player (world x, so camera scroll alone
     * does not count as walking) */
    if (win_have_lead) {
        int dx = lead_wx - win_lead_wx;
        int dir = dx > 0 ? 1 : dx < 0 ? -1 : 0;
        if (dir && dir == win_dir) { win_run++; win_still = 0; }
        else if (dir) { win_dir = dir; win_run = 1; win_still = 0; }
        else if (++win_still > 30) win_run = 0;
        if (win_run >= WIN_LOOK_FRAMES)
            win_tgt = win_dir > 0 ? 64 : 0;
    }
    win_lead_wx = lead_wx; win_have_lead = 1;
    /* hard constraint: every active player >= WIN_MARGIN inside */
    int lo = pmax_ax + WIN_MARGIN - FB_W;
    int hi = pmin_ax - WIN_MARGIN;
    /* player at arcade edge (ax 16/368): 24 px margin infeasible,
     * window pins to xo 0/64, centre + most of sprite visible */
    if (lo < 0) lo = 0;
    if (lo > 64) lo = 64;
    if (hi < 0) hi = 0;
    if (hi > 64) hi = 64;
    if (lo > hi) {                        /* span too wide: centre */
        lo = hi = ((pmin_ax + pmax_ax) >> 1) - FB_W / 2;
        if (lo < 0) lo = hi = 0;
        if (lo > 64) lo = hi = 64;
    }
    int t = win_tgt;
    if (t < lo) t = lo;
    if (t > hi) t = hi;
    if (!win_was_gameplay) {              /* scene entry: no glide-in */
        if (win_xo < lo || win_xo > hi) gfx_win_snap++;
        win_xo = t < XOFS ? t : (XOFS > hi ? hi : XOFS);
        if (win_xo < lo) win_xo = lo;
    } else if (pmin_ax < win_xo || pmax_ax >= win_xo + FB_W) {
        /* M14B: player centre outside (teleport/respawn): catch up
         * at 8 px/vint, not instantly -- a 32 px camera jump in one
         * packet outruns the MD streamer window margin (1 cell)
         * and exposes stale columns; 8 px/vint re-centres in
         * <=4 vints (~67 ms). Scene entry above still snaps (the
         * streamer is refilling from blank there anyway). */
        gfx_win_snap++;
        if (win_xo < t) win_xo += t - win_xo > 8 ? 8 : t - win_xo;
        else win_xo -= win_xo - t > 8 ? 8 : win_xo - t;
    } else if (win_xo < lo || win_xo > hi) {
        gfx_win_edge++;                   /* catch up at 2 px/frame */
        int step = 2;
        if (win_xo < t) win_xo += t - win_xo > step ? step : t - win_xo;
        else win_xo -= win_xo - t > step ? step : win_xo - t;
    } else if (win_xo != t) {             /* lookahead glide 1 px/f */
        win_xo += win_xo < t ? 1 : -1;
    }
    win_was_gameplay = 1;
    if (pmin_ax < win_xo || pmax_ax >= win_xo + FB_W) gfx_win_out++;
    gfx_win_xo = win_xo; gfx_win_tgt = win_tgt;
}

/* M13A: publish one camera+mode/scene to the MD streamer.
 * COMM14 packs cam3y (offset binary, 11 bits) with bg_mode*2+scene
 * in bits 12-11; COMM4 is reserved for OKI drum events. */
static int cam_published_mode = -1;
MASTER_LO static void publish_cam(s16 s2x, s16 s2y, s16 s3x, s16 s3y,
                        u8 scene, u8 bg_mode, u8 xo)
{
    /* M13B/D: both plane cameras shift by the window offset
     * (xo-XOFS) -- window right = background left on screen, both
     * layers (parallax already in s3x itself). Gameplay only. */
    int dxo = bg_mode == 1 ? (int)xo - XOFS : 0;
    gfx_cam2x = CAM2X(s2x) + dxo; gfx_cam2y = CAM2Y(s2y);
    gfx_cam3x = CAM3X(s3x) + dxo; gfx_cam3y = CAM3Y(s3y);
    MARS_SYS_COMM8 = (u16)gfx_cam2x;
    MARS_SYS_COMM10 = (u16)gfx_cam2y;
    MARS_SYS_COMM12 = (u16)gfx_cam3x;
    {
        s32 cy = gfx_cam3y;
        if (cy < -256) cy = -256;
        if (cy > 1791) cy = 1791;
        MARS_SYS_COMM14 = (u16)(((u32)(bg_mode * 2 + (scene & 1)) << 11) |
                                (u32)(cy + 256));
    }
    cam_published_mode = bg_mode * 2 + (scene & 1);
}

__attribute__((optimize("Os"))) void gfx_master_vint(const u16 *obj, const u16 *pal,
                     s16 s2x, s16 s2y, s16 s3x, s16 s3y,
                     const u8 *gfxram,
                     s16 s1x, s16 s1y, u8 scene, u8 bg_mode,
                     u8 have_player, s16 pmin_ax, s16 pmax_ax,
                     s16 lead_wx)
{
#ifdef GFX_TEST_FRAME
    s2x = (s16)((TEST_PKT[4] << 8) | TEST_PKT[5]);
    s2y = (s16)((TEST_PKT[6] << 8) | TEST_PKT[7]);
    s3x = (s16)((TEST_PKT[8] << 8) | TEST_PKT[9]);
    s3y = (s16)((TEST_PKT[10] << 8) | TEST_PKT[11]);
    scene = 0; bg_mode = 1; have_player = 0;
    (void)pmin_ax; (void)pmax_ax; (void)lead_wx;
#endif
    {
        int xo_before = win_xo;
        win_update(bg_mode, have_player, pmin_ax, pmax_ax, lead_wx);
        if (win_xo != xo_before) gfx_win_moves++;
    }
    /* M12B/M14A: this runs at vint entry, inside vblank, before the
     * logic frame (main_m10.c). Complete a pending flip:
     *  - wait for FS to change inside this vblank (the slave defers
     *    its FS write to the display period, so the swap lands at
     *    blank start, before this vint; the wait only spins if the
     *    flip was published during this vblank);
     *  - only then upload the full CRAM shadow, still in blank/PEN,
     *    so the newly displayed FB gets its palette before the
     *    display period and the previously displayed FB is never
     *    shown with the new palette (M13A uploaded before FS
     *    changed and incrementally; both are reverted);
     *  - publish the flipped packet's own camera at that moment
     *    (M13A coherence: BG steps with the sprite layer instead
     *    of scrolling at 60 Hz under a ~17 fps sprite layer), then
     *    free the FB (displayed buffer is never written).
     * If FS does not change in this vblank, flip/CRAM/FB release
     * stay pending and are retried next vint (full re-upload is
     * idempotent; the slave is idle until FB_FREE). */
    int flip_done = 0;
    /* M14D blank gate (M14C): a late VINT can deliver this handler
     * in active display (measured cram_late=4 in the M14D god run
     * before the gate; M13C f4098, M12 f708 same path). Uploading
     * CRAM / publishing COMM14 there is denied by PEN on hardware
     * and DrawSyncs on PicoDrive, so when not in vblank the whole
     * flip completion (upload, camera, FB release) is deferred to
     * the next vint: the swapped FB shows one frame with the old
     * palette and self-heals in the next blank, instead of a
     * partial/denied burst. Full re-upload makes this idempotent. */
    int in_vblk = (MARS_VDP_FBCTL & MARS_VDP_VBLK) != 0;
    if (*SH_FLIP_PEND && !in_vblk) gfx_cram_defer++;
    if (*SH_FLIP_PEND && in_vblk) {
        u16 from = (u16)*SH_FLIP_FROM;
        u32 seq = *SH_FLIP_SEQ;
        if ((MARS_VDP_FBCTL & MARS_VDP_FS) == from)
            gfx_flip_wait_fs++;
        while ((MARS_VDP_FBCTL & MARS_VDP_FS) == from &&
               (MARS_VDP_FBCTL & MARS_VDP_VBLK)) ;
        if ((MARS_VDP_FBCTL & MARS_VDP_FS) != from &&
            (MARS_VDP_FBCTL & MARS_VDP_VBLK)) {
            gfx_cram_vblk++;
            cram_upload();
            const u8 *pkt = (const u8 *)CT(PKT(seq & 1));
            publish_cam((s16)((pkt[0] << 8) | pkt[1]),
                        (s16)((pkt[2] << 8) | pkt[3]),
                        (s16)((pkt[4] << 8) | pkt[5]),
                        (s16)((pkt[6] << 8) | pkt[7]),
                        pkt[8] & 1, pkt[9], pkt[14]);
            gfx_displayed_seq = seq;
            *SH_FLIP_PEND = 0;
            *SH_FB_FREE = 1;
            gfx_flip_count++;
            flip_done = 1;
        }
    }
    if (!flip_done) {
        /* Hold the camera between sprite flips; publish immediately
         * only on mode/scene change (planes must blank/switch for
         * title/char-select/seg transitions without waiting for a
         * render) or before the first flip. */
        /* M14D: same blank gate for COMM14 (M14C comm14_disp):
         * a mode change seen by a late vint publishes next vint. */
        if (bg_mode * 2 + (scene & 1) != cam_published_mode &&
            (MARS_VDP_FBCTL & MARS_VDP_VBLK))
            publish_cam(s2x, s2y, s3x, s3y, scene, bg_mode, (u8)win_xo);
        else
            gfx_cam_hold++;
    }
    /* M16D one-ahead pipeline: snapshot seq+1 while the slave is
     * still rendering seq (or its flip is pending), so the slave
     * starts the next render the moment the FB is freed instead of
     * idling through the snapshot. Parity safety: the new packet
     * overwrites the seq-1 buffers, which the slave finished
     * reading before seq was snapshotted, and the flip-pending
     * packet (seq) is never overwritten because we allow at most
     * one packet ahead of RENDERED. */
    if (*SH_PKT_SEQ - *SH_RENDERED <= 1) {
        u32 seq = *SH_PKT_SEQ + 1;
        snapshot(seq, obj, pal, s2x, s2y, s3x, s3y,
                 gfxram, s1x, s1y, scene, bg_mode, (u8)win_xo);
        *SH_PKT_SEQ = seq;
        gfx_snap_count++;
    }
}

/* KotR 32X M13D integration (M13A flicker + M13B window/F020) on M12B — MD-plane background + sprite/HUD/tilemap FB layer
 * (M11D + FB flip/CRAM timing fix, see render_gfx.c header).
 *
 * Division of labour:
 *   MD 68000: streams WBG1 scroll2/scroll3 into VDP planes A/B
 *             (md/bg_plane.s, tile cache + wrap name tables), applies
 *             h/v scroll in vblank, pad + sound as before.
 *   master SH-2: at vint entry (vblank, before logic) completes a
 *                pending flip (FS changed -> CRAM upload in blank ->
 *                free FB), snapshots the next packet from the state
 *                the previous logic frame left, publishes background
 *                camera px on COMM8/10/12/14; then runs logic.
 *   slave  SH-2: clears FB to transparent slot 0 and blits real
 *                sprite tiles + scroll1 HUD + char-select tilemaps
 *                (combined scene sprtab/s3tab/KHUD, exact CPS colours,
 *                CRAM priority bit15 over the MD planes).
 *
 * Scene data: M11B combined Stage 1 image (seg0+seg1+HUD+portraits,
 * 1 MB) at cart 0x300000; WBG1 seg0 at +0xC0000, seg1/KHUD offsets
 * in the KS11 descriptor at +0xFF000; MD reads blobs via the
 * 0x900000 bank window, bank 3. Non-commercial research; see LICENSE.
 *
 * 32X CRAM (packed-pixel 256): 0 transparent, 1..254 FB colours
 * deduped per frame (HUD colours reserved first), 255 white; all
 * with priority bit15. MD CRAM holds the 4x15 background palette
 * from the active WBG1 header. COMM14 packs bg_mode/scene with
 * cam3y (render_gfx.c); COMM4 carries OKI drum events.
 *
 * M13D: in gameplay (bg_mode 1) the 320 window slides inside the
 * 384 arcade screen (xo 0..64, default 32 = centre crop) following
 * the players, WoF cam_follow style: hard 24 px edge margin for
 * every active player, lookahead glide after sustained movement.
 * Sprites use the packet xo (byte 14); MD plane cameras apply the
 * flipped packet's xo at flip completion (M13A coherence), so BG,
 * sprites and window step together. Tilemap scenes stay
 * centre-cropped. Scroll1 (HUD/font) uses M13A's 5/6 squeeze only
 * (all three player blocks/wide text complete, never overlaps,
 * does not follow the window); M13B's squeeze is not also applied.
 * Not yet: priority/dynamic cells, Stage 2+ scene images. */
#ifndef KOTR_RENDER_GFX_H
#define KOTR_RENDER_GFX_H
#include "rt.h"

/* counters for probe/debugger observation (slave-written, master reads) */
extern volatile u32 gfx_render_count;   /* packets rendered by slave */
extern volatile u32 gfx_flip_count;     /* FB flips completed by master */
extern volatile u32 gfx_obj_count;      /* active obj entries last packet */
extern volatile u32 gfx_spr_hit;        /* sprite tiles drawn (cumulative) */
extern volatile u32 gfx_spr_miss;       /* sprite tiles absent from scene */
extern volatile u32 gfx_cram_used;      /* sprite colour slots last frame */
extern volatile u32 gfx_cram_overflow;  /* colours that hit nearest-match */
extern volatile u32 gfx_scene_ok;       /* WBG1 magic sanity */
extern volatile s32 gfx_cam2x, gfx_cam2y, gfx_cam3x, gfx_cam3y;
extern volatile u32 gfx_hud_ok, gfx_hud_cells, gfx_hud_miss;
extern volatile u32 gfx_scene_id, gfx_bg_mode, gfx_tile_miss;
extern volatile u32 gfx_flip_req, gfx_cram_vblk, gfx_cram_late;
extern volatile u32 gfx_fen_wait, gfx_fen_timeout, gfx_flip_defer;
extern volatile u32 gfx_snap_count, gfx_displayed_seq;
extern volatile u32 gfx_cram_reset, gfx_cram_slave, gfx_cam_hold, gfx_flip_wait_fs;
extern volatile u32 gfx_skip_static;
extern volatile u32 gfx_cam_prepub;
extern volatile u32 gfx_win_xo, gfx_win_tgt, gfx_win_moves;
extern volatile u32 gfx_win_edge, gfx_win_snap, gfx_win_out;
extern volatile s32 gfx_pmin_ax, gfx_pmax_ax;

/* master: call once after VDP init (packed-pixel mode set, both FBs
 * holding the boot card), before logic frames start. */
void gfx_init_master(void);
/* master: call at vint entry, inside vblank BEFORE the logic frame.
 * obj = selected obj buffer (256 entries x 4 words), pal = palette
 * page 0 (512 words), all as left by the previous logic frame.
 * Completes the slave's pending flip (CRAM upload in blank, FB
 * release) and snapshots the next packet when the slave is idle.
 * In GFX_TEST_FRAME builds the
 * packet comes from the fixed test frame in cart instead of live state
 * (obj/pal/regs ignored). */
/* M11B signature: gfxram = page 0x90 base, scene 0 seg0 / 1 seg1,
 * bg_mode 0 off / 1 WBG1 planes / 2 char-select tilemaps.
 * pmin_ax/pmax_ax: active players' arcade-screen x (0..383) this
 * frame, lead_wx: first active player's world x (direction track);
 * have_player=0 when none/invalid. M13B window follow input. */
void gfx_master_vint(const u16 *obj, const u16 *pal,
                     s16 s2x, s16 s2y, s16 s3x, s16 s3y,
                     const u8 *gfxram,
                     s16 s1x, s16 s1y, u8 scene, u8 bg_mode,
                     u8 have_player, s16 pmin_ax, s16 pmax_ax,
                     s16 lead_wx);
/* slave: never returns. Call after the hot-region handshake. */
void gfx_slave_main(void);

#endif

| KotR 32X M11A/M11D - MD VDP plane background streamer.
| Streams the active WBG1 blob (combined scene image at cart
| 0x300000, read via the 0x900000 1MB bank window with bank=3;
| seg0 at +0xC0000, seg1 offset in the KS11 descriptor at +0xFF000)
| into MD plane A (scroll2) and plane B (scroll3): 64x32 wrap name
| tables, a refcounted tile cache in VRAM, h/v scroll in vblank.
| The 32X framebuffer carries sprites+HUD (slot 0 transparent) on top.
|
| Camera px arrive on COMM8/10/12 (cam2x, cam2y, cam3x, signed) and
| COMM14 packed (M11D): bits 12-11 = bg_mode*2+scene (0/1 off,
| 2 seg0, 3 seg1, 4/5 char-select tilemap = planes off), bits 10-0
| = cam3y+256. Written by master SH-2 every vblank (render_gfx.c).
| Mode/scene changes flush the tile cache, clear both name tables
| and re-parse the blob + palette (bg_switch); planes stay blank
| while bg_mode != 1 (warning/title/char-select/Stage 2+).
| Each plane keeps a loaded window of 42x30 cells (visible 41x29 at
| worst sub-cell offset, plus margin) in its name table: cell (cx,cy)
| maps to name column cx&63, row cy&31. bg_step() runs in the MD main
| loop and performs at most one column/row fill or release per plane
| per call, so sound-command forwarding is never blocked for long;
| shrink (release) is done before grow (fill) to bound tile-cache
| peak. A disjoint camera jump releases the old window column by
| column, then refills - no special scene-change path needed.
|
| VRAM layout (64 KB):
|   0x0000 tile 0 (blank, reserved)
|   tiles 1..1535, 1664..1791 (0xD000 gap), 1928..1983 (0xF100),
|         2008..2047 (0xFB00)  = 1759-slot cache pool (free stack)
|   0xC000 plane A name table 64x32 (scroll2)
|   0xE000 plane B name table 64x32 (scroll3)
|   0xF000 hscroll table (full-screen mode, first pair used)
|   0xF800 sprite table (disabled: first sprite y=0, link=0)
| Worst 42-column window distinct tiles measured on s1seg0 data:
| scroll2 811 + scroll3 778, combined along the camera path ~1510,
| so the pool fits with margin. Pool exhaustion degrades to blank
| cells + BG_OVERFLOW count, never corruption (refcount counts every
| filled cell whether its entry got a tile or not).
|
| VDP write races: bg_scroll_apply runs in the vblank IRQ and writes
| VDP control/data; bg_step cell writes therefore mask interrupts
| around each VDP address+data sequence (a few dozen cycles, plus
| any FIFO stall on real hardware). The pad handler's status read
| does not disturb a latched VRAM address.
|
| MD work RAM used: SLOT_OF 0xFF0000 (8192 words), REFCT 0xFF4000
| (8192 words), FREE_STACK 0xFF8000 (2048 words), plane structs
| 0xFF9000, vars/counters 0xFF9100 (probe-visible, offsets below).
| Sound counters (0xFFFC00) and stack (0xFFFE00) untouched.
| Private research only, not for distribution. Written from the
| WBG1 format + MD VDP documentation; no WoF code copied.

        .equ BG_BLOB,       0x9C0000    | WBG1 via bank window (bank 3)
        .equ BG_SLOT_OF,    0xFF0000    | word[8192] tid -> VRAM slot
        .equ BG_REFCT,      0xFF4000    | word[8192] tid refcount
        .equ BG_FREE_STACK, 0xFF8000    | word[2048] free slot stack
        .equ BG_PLANES,     0xFF9000    | 2 plane structs, 64 B each
        .equ BG_VARS,       0xFF9100
        .equ BG_MAGIC_OK,   BG_VARS+0   | long
        .equ BG_TILES,      BG_VARS+4   | long ptr
        .equ BG_TLINE,      BG_VARS+8   | long ptr
        .equ BG_NTILES,     BG_VARS+12  | word
        .equ BG_POOL_FREE,  BG_VARS+14  | word
        .equ BG_POOL_MIN,   BG_VARS+16  | word (watermark)
        .equ BG_SCROLL_OK,  BG_VARS+18  | word
        .equ BG_UPLOADS,    BG_VARS+20  | long tile uploads
        .equ BG_OVERFLOW,   BG_VARS+24  | long pool-exhausted cells
        .equ BG_REFILLS,    BG_VARS+28  | long window resets
        .equ BG_OPS,        BG_VARS+32  | long column/row ops
        .equ BG_FRAME,      BG_VARS+36  | long vblank count
        .equ BG_CAM2X,      BG_VARS+40  | word accepted cameras
        .equ BG_CAM2Y,      BG_VARS+42
        .equ BG_CAM3X,      BG_VARS+44
        .equ BG_CAM3Y,      BG_VARS+46
        .equ BG_FREE_SP,    BG_VARS+48  | long free-stack pointer
        .equ BG_DONE_FRAME, BG_VARS+52  | long first frame both done
        .equ BG_CELLS,      BG_VARS+56  | long cells filled
        .equ BG_APPLIED,    BG_VARS+60  | word applied mode*2+scene
        .equ BG_SEG,        BG_VARS+62  | word loaded segment 0/1
        .equ BG_SWITCHES,   BG_VARS+64  | long mode/scene switches

| plane struct offsets
        .equ P_NAME,  0                 | word VRAM name-table base
        .equ P_W,     2                 | word plane width cells
        .equ P_H,     4                 | word plane height cells
        .equ P_BS,    6                 | word block shift
        .equ P_NBY,   8                 | word blocks per column
        .equ P_X0,    10
        .equ P_Y0,    12
        .equ P_BMAP,  16                | long ptr
        .equ P_BLK,   20                | long ptr
        .equ P_LX,    24                | word loaded rect [lx,rx)x[ty,by)
        .equ P_TY,    26
        .equ P_RX,    28
        .equ P_BY,    30
        .equ P_VALID, 32                | word
        .equ P_TLX,   36                | word target rect
        .equ P_TTY,   38
        .equ P_TRX,   40
        .equ P_TBY,   42
        .equ P_CAMX,  44                | word last accepted camera
        .equ P_CAMY,  46
        .equ P_DONE,  48                | word loaded == target

        .equ BG_WIN_W, 42               | loaded window cells
        .equ BG_WIN_H, 30

| ---- vdp_vram_addr: d0.w = VRAM address -> control port.
| Clobbers d1,d2. Preserves d0. ----
vdp_vram_addr:
        moveq   #0,d1
        move.w  d0,d1
        andi.w  #0x3FFF,d1
        swap    d1
        ori.l   #0x40000000,d1
        move.w  d0,d2
        lsr.w   #8,d2
        lsr.w   #6,d2
        andi.w  #3,d2
        or.w    d2,d1
        move.l  d1,0xC00004
        rts

| ---- bg_vram_clear: d0.w addr, d1.w longwords to zero ----
bg_vram_clear:
        bsr     vdp_vram_addr
        lea     0xC00000,a0
1:      clr.l   (a0)
        dbra    d1,1b
        rts

| ---- parse_plane: a0 = WBG1 plane descriptor, a2 = struct,
| a3 = blob base. Preserves a2,a3. ----
parse_plane:
        move.w  0(a0),P_X0(a2)
        move.w  2(a0),P_Y0(a2)
        move.w  4(a0),P_W(a2)
        move.w  6(a0),P_H(a2)
        move.w  8(a0),P_BS(a2)
        move.w  12(a0),P_NBY(a2)
        move.l  16(a0),d0
        add.l   a3,d0
        move.l  d0,P_BMAP(a2)
        move.l  20(a0),d0
        add.l   a3,d0
        move.l  d0,P_BLK(a2)
        rts

| ---- bg_init: boot, display off.
bg_init:
        movem.l d0-d7/a0-a6,-(sp)
        move.w  #3,0xA15104             | bank window -> cart 0x300000
        lea     BG_PLANES,a0            | clear structs + vars (512 B)
        move.w  #127,d0
1:      clr.l   (a0)+
        dbra    d0,1b
        bsr     bg_cache_reset
| VDP registers
        lea     bg_vdp_regs,a1
7:      move.w  (a1)+,d0
        beq   8f
        move.w  d0,0xC00004
        bra   7b
8:      moveq   #0,d0                   | tile 0 blank
        moveq   #7,d1
        bsr     bg_vram_clear
        move.w  #0xC000,d0              | plane A name table
        move.w  #1023,d1
        bsr     bg_vram_clear
        move.w  #0xE000,d0              | plane B name table
        move.w  #1023,d1
        bsr     bg_vram_clear
        move.w  #0xF000,d0              | hscroll table
        moveq   #15,d1
        bsr     bg_vram_clear
        move.w  #0xF800,d0              | sprite table (disabled)
        move.w  #159,d1
        bsr     bg_vram_clear
| blob parse + palette (seg0; planes stay blank until bg_mode=1)
        lea     BG_BLOB,a3
        cmpi.l  #0x57424731,(a3)        | 'WBG1'
        bne   bg_init_done            | planes stay black/blank
        move.l  #1,BG_MAGIC_OK
        bsr     bg_load_blob
bg_init_done:
        movem.l (sp)+,d0-d7/a0-a6
        rts

| ---- bg_cache_reset: clear SLOT_OF/REFCT, rebuild free stack,
| invalidate both plane windows. Clobbers d0-d3/a0-a1. ----
bg_cache_reset:
        lea     BG_SLOT_OF,a0
        move.w  #4095,d0
2:      clr.l   (a0)+
        dbra    d0,2b
        lea     BG_REFCT,a0
        move.w  #4095,d0
3:      clr.l   (a0)+
        dbra    d0,3b
        lea     BG_FREE_STACK,a0
        lea     bg_pool_ranges,a1
        moveq   #0,d1                   | count
4:      move.w  (a1)+,d2
        beq   6f
        move.w  (a1)+,d3
5:      move.w  d2,(a0)+
        addq.w  #1,d1
        addq.w  #1,d2
        cmp.w   d3,d2
        bls   5b
        bra   4b
6:      move.l  a0,BG_FREE_SP
        move.w  d1,BG_POOL_FREE
        move.w  d1,BG_POOL_MIN
        clr.w   BG_PLANES+P_VALID
        clr.w   BG_PLANES+P_DONE
        clr.w   BG_PLANES+64+P_VALID
        clr.w   BG_PLANES+64+P_DONE
        rts

| ---- bg_load_blob: a3 = WBG1 blob (magic already checked).
| Sets tiles/tline/ntiles, MD palette, plane structs.
| Caller masks IRQ if VDP writes could race bg_scroll_apply.
| Clobbers d0/a0-a2. Preserves a3. ----
bg_load_blob:
        move.l  4(a3),d0
        move.w  d0,BG_NTILES
        move.l  8(a3),d0
        add.l   a3,d0
        move.l  d0,BG_TILES
        move.l  12(a3),d0
        add.l   a3,d0
        move.l  d0,BG_TLINE
        move.l  #0xC0000000,0xC00004    | CRAM write addr 0
        lea     0x18(a3),a0             | 4x16 MD palette words
        lea     0xC00000,a1
        moveq   #63,d0
9:      move.w  (a0)+,(a1)
        dbra    d0,9b
        lea     BG_PLANES,a2            | plane A = scroll2
        move.w  #0xC000,P_NAME(a2)
        move.l  16(a3),d0
        add.l   a3,d0
        movea.l d0,a0
        bsr     parse_plane
        lea     BG_PLANES+64,a2         | plane B = scroll3
        move.w  #0xE000,P_NAME(a2)
        move.l  20(a3),d0
        add.l   a3,d0
        movea.l d0,a0
        bsr     parse_plane
        rts

| ---- bg_switch: d1.w = target mode*2+scene (!= BG_APPLIED).
| Flush cache, clear name tables; if target is 2/3 (bg_mode=1)
| load that segment's blob. Clobbers d0-d7/a0-a3/a6. ----
bg_switch:
        move.w  d1,BG_APPLIED
        addq.l  #1,BG_SWITCHES
        move.w  d1,-(sp)                | save target
        bsr     bg_cache_reset
        move.w  sr,-(sp)                | mask IRQ around VDP clears
        ori.w   #0x0700,sr
        move.w  #0xC000,d0
        move.w  #1023,d1
        bsr     bg_vram_clear
        move.w  #0xE000,d0
        move.w  #1023,d1
        bsr     bg_vram_clear
        move.w  (sp)+,sr
        move.w  (sp)+,d1
        cmpi.w  #2,d1
        beq     bsw_seg0
        cmpi.w  #3,d1
        bne     bsw_done                | planes off: stay blank
        move.w  #1,BG_SEG
        lea     0x9FF000,a3             | KS11 descriptor via bank win
        cmpi.l  #0x4B533131,(a3)        | 'KS11'
        bne     bsw_done
        move.l  8(a3),d0               | bg1_off
        addi.l  #0x900000,d0
        movea.l d0,a3
        bra     bsw_load
bsw_seg0:
        clr.w   BG_SEG
        lea     BG_BLOB,a3
bsw_load:
        cmpi.l  #0x57424731,(a3)        | 'WBG1'
        bne     bsw_done
        move.w  sr,-(sp)                | palette VDP writes vs IRQ
        ori.w   #0x0700,sr
        bsr     bg_load_blob
        move.w  (sp)+,sr
bsw_done:
        rts

bg_pool_ranges:
        .word   1,1535                  | 0x0020-0xBFFF
        .word   1664,1791               | 0xD000-0xDFFF gap
        .word   1928,1983               | 0xF100-0xF7FF
        .word   2008,2047               | 0xFB00-0xFFFF
        .word   0
bg_vdp_regs:
        .word   0x8004                  | reg0 H-int off
        .word   0x8134                  | reg1 display off, V-int, DMA
        .word   0x8230                  | reg2 plane A @0xC000
        .word   0x833C                  | reg3 window @0xF000 (disabled)
        .word   0x8407                  | reg4 plane B @0xE000
        .word   0x857C                  | reg5 sprites @0xF800
        .word   0x8600
        .word   0x8700                  | reg7 backdrop pal0 col0
        .word   0x8800,0x8900
        .word   0x8AFF                  | reg10 H-int counter
        .word   0x8B00                  | reg11 full h/v scroll
        .word   0x8C81                  | reg12 H40
        .word   0x8D3C                  | reg13 hscroll @0xF000
        .word   0x8E00
        .word   0x8F02                  | reg15 auto-increment 2
        .word   0x9011                  | reg16 planes 64x32
        .word   0x9100                  | reg17 window H off
        .word   0x9200                  | reg18 window V off
        .word   0

| ---- plane_cell: a2 struct, d0.w cx, d1.w cy -> d0.w cell entry
| (0 outside plane). Clobbers d2-d4,a0. Preserves d1,d5-d7,a2. ----
plane_cell:
        move.w  d5,-(sp)
        tst.w   d0
        bmi   pc_zero
        cmp.w   P_W(a2),d0
        bhs   pc_zero
        tst.w   d1
        bmi   pc_zero
        cmp.w   P_H(a2),d1
        bhs   pc_zero
        move.w  P_BS(a2),d4             | bs
        move.w  d0,d2
        lsr.w   d4,d2                   | bx
        move.w  d1,d3
        lsr.w   d4,d3                   | by
        mulu.w  P_NBY(a2),d2            | bx*nby
        add.w   d3,d2
        add.l   d2,d2                   | byte index
        movea.l P_BMAP(a2),a0
        move.w  (a0,d2.l),d3            | block id
        moveq   #0,d2
        move.w  d3,d2
        move.w  d4,d3
        add.w   d3,d3
        lsl.l   d3,d2                   | b << (2*bs)
        moveq   #1,d3
        lsl.w   d4,d3
        subq.w  #1,d3                   | mask
        move.w  d1,d5
        and.w   d3,d5
        lsl.w   d4,d5                   | (cy&mask)<<bs
        add.w   d5,d2
        move.w  d0,d5
        and.w   d3,d5                   | cx&mask
        add.w   d5,d2                   | blk index
        add.l   d2,d2
        movea.l P_BLK(a2),a0
        move.w  (a0,d2.l),d0
        move.w  (sp)+,d5
        rts
pc_zero:
        moveq   #0,d0
        move.w  (sp)+,d5
        rts

| ---- fill_cell: a2 struct, d0.w cx, d1.w cy. Writes the name-table
| entry, uploading the tile on first reference. Preserves d5-d7,a2.
| Stack frame locals: -2 cx, -4 cy, -6 entry_e, -8 tid, -10 slot,
| -12 name entry, -16 tile src ptr. ----
fill_cell:
        link    a6,#-16
        move.w  d0,-2(a6)
        move.w  d1,-4(a6)
        bsr     plane_cell
        move.w  d0,-6(a6)
        andi.w  #0x1FFF,d0
        move.w  d0,-8(a6)               | tid
        clr.w   -12(a6)                 | name entry (blank default)
        tst.w   d0
        beq   fc_write
        lea     BG_REFCT,a0             | refcount++ (every filled cell)
        move.w  d0,d1
        add.w   d1,d1
        addq.w  #1,(a0,d1.w)
        lea     BG_SLOT_OF,a0
        move.w  (a0,d1.w),d0
        move.w  d0,-10(a6)
        bne   fc_entry                | already resident
        movea.l BG_FREE_SP,a0           | pop free slot
        cmpa.l  #BG_FREE_STACK,a0
        bne   fc_alloc
        addq.l  #1,BG_OVERFLOW          | pool exhausted: blank cell
        bra   fc_write
fc_alloc:
        move.w  -(a0),d0
        move.l  a0,BG_FREE_SP
        move.w  d0,-10(a6)
        subq.w  #1,BG_POOL_FREE
        move.w  BG_POOL_FREE,d0
        cmp.w   BG_POOL_MIN,d0
        bhs   fc_store
        move.w  d0,BG_POOL_MIN
fc_store:
        lea     BG_SLOT_OF,a0
        move.w  -8(a6),d1
        add.w   d1,d1
        move.w  -10(a6),(a0,d1.w)
        addq.l  #1,BG_UPLOADS
        moveq   #0,d0                   | src = tiles + (tid-1)*32
        move.w  -8(a6),d0
        subq.l  #1,d0
        lsl.l   #5,d0
        add.l   BG_TILES,d0
        move.l  d0,-16(a6)
        move.w  sr,-(sp)                | mask IRQ around VDP writes
        ori.w   #0x0700,sr
        move.w  -10(a6),d0
        lsl.w   #5,d0                   | slot*32 VRAM addr
        bsr     vdp_vram_addr
        movea.l -16(a6),a0
        lea     0xC00000,a1
        move.l  (a0)+,(a1)
        move.l  (a0)+,(a1)
        move.l  (a0)+,(a1)
        move.l  (a0)+,(a1)
        move.l  (a0)+,(a1)
        move.l  (a0)+,(a1)
        move.l  (a0)+,(a1)
        move.l  (a0)+,(a1)
        move.w  (sp)+,sr
fc_entry:
        moveq   #0,d0                   | palette line from tline
        move.w  -8(a6),d0
        subq.l  #1,d0
        movea.l BG_TLINE,a0
        move.b  (a0,d0.l),d0
        andi.w  #3,d0
        lsl.w   #8,d0
        lsl.w   #5,d0                   | pal<<13
        move.w  -6(a6),d1               | flips: cell hf bit13 -> name
        lsr.w   #2,d1                   | bit11, vf bit14 -> bit12
        andi.w  #0x1800,d1
        or.w    d1,d0
        or.w    -10(a6),d0              | slot (priority bit15 = 0)
        move.w  d0,-12(a6)
fc_write:
        move.w  -4(a6),d0               | name addr = base +
        andi.w  #31,d0                  | ((cy&31)<<7) + ((cx&63)<<1)
        lsl.w   #7,d0
        move.w  -2(a6),d1
        andi.w  #63,d1
        add.w   d1,d1
        add.w   d1,d0
        add.w   P_NAME(a2),d0
        move.w  sr,-(sp)
        ori.w   #0x0700,sr
        bsr     vdp_vram_addr
        move.w  -12(a6),0xC00000
        move.w  (sp)+,sr
        addq.l  #1,BG_CELLS
        unlk    a6
        rts

| ---- release_cell: a2, d0.w cx, d1.w cy. Refcount--, free slot at 0.
| Preserves d5-d7,a2. ----
release_cell:
        link    a6,#-4
        bsr     plane_cell
        andi.w  #0x1FFF,d0
        beq   rc_done
        move.w  d0,-2(a6)
        lea     BG_REFCT,a0
        move.w  d0,d1
        add.w   d1,d1
        subq.w  #1,(a0,d1.w)
        bne   rc_done                 | still referenced
        lea     BG_SLOT_OF,a0
        move.w  (a0,d1.w),d0
        beq   rc_done                 | was overflow-blank
        clr.w   (a0,d1.w)
        movea.l BG_FREE_SP,a0
        move.w  d0,(a0)+
        move.l  a0,BG_FREE_SP
        addq.w  #1,BG_POOL_FREE
rc_done:
        unlk    a6
        rts

| ---- column/row fill+release: a2 struct, d0.w = column or row.
| Loops over the currently loaded perpendicular range. ----
fill_col:
        move.w  d0,d5
        move.w  P_TY(a2),d6
        move.w  P_BY(a2),d7
1:      cmp.w   d7,d6
        bge   2f
        move.w  d5,d0
        move.w  d6,d1
        bsr     fill_cell
        addq.w  #1,d6
        bra   1b
2:      rts
fill_row:
        move.w  d0,d6
        move.w  P_LX(a2),d5
        move.w  P_RX(a2),d7
1:      cmp.w   d7,d5
        bge   2f
        move.w  d5,d0
        move.w  d6,d1
        bsr     fill_cell
        addq.w  #1,d5
        bra   1b
2:      rts
release_col:
        move.w  d0,d5
        move.w  P_TY(a2),d6
        move.w  P_BY(a2),d7
1:      cmp.w   d7,d6
        bge   2f
        move.w  d5,d0
        move.w  d6,d1
        bsr     release_cell
        addq.w  #1,d6
        bra   1b
2:      rts
release_row:
        move.w  d0,d6
        move.w  P_LX(a2),d5
        move.w  P_RX(a2),d7
1:      cmp.w   d7,d5
        bge   2f
        move.w  d5,d0
        move.w  d6,d1
        bsr     release_cell
        addq.w  #1,d5
        bra   1b
2:      rts

| ---- plane_step: a2 struct, d0.w camx, d1.w camy. At most one
| column/row operation toward the target window. ----
plane_step:
        tst.w   P_DONE(a2)              | fast path: done + same camera
        beq   ps_go
        cmp.w   P_CAMX(a2),d0
        bne   ps_go
        cmp.w   P_CAMY(a2),d1
        bne   ps_go
        rts
ps_go:
        cmpi.w  #-256,d0                | reject implausible cameras
        blt   ps_ret                  | (boot markers, title regs)
        cmpi.w  #8192,d0
        bgt   ps_ret
        cmpi.w  #-256,d1
        blt   ps_ret
        cmpi.w  #1024,d1
        bgt   ps_ret
        move.w  d0,P_CAMX(a2)
        move.w  d1,P_CAMY(a2)
        asr.w   #3,d0
        subq.w  #1,d0
        move.w  d0,P_TLX(a2)
        addi.w  #BG_WIN_W,d0
        move.w  d0,P_TRX(a2)
        asr.w   #3,d1
        subq.w  #1,d1
        move.w  d1,P_TTY(a2)
        addi.w  #BG_WIN_H,d1
        move.w  d1,P_TBY(a2)
        clr.w   P_DONE(a2)
        tst.w   P_VALID(a2)
        beq   ps_reset
        move.w  P_LX(a2),d0             | empty rect: grow only if it
        cmp.w   P_RX(a2),d0             | sits at the target origin
        blt   ps_nonempty_x             | (just reset); an empty rect
        move.w  P_LX(a2),d0             | elsewhere means a disjoint
        cmp.w   P_TLX(a2),d0            | release finished -> reset
        bne   ps_reset
        move.w  P_TY(a2),d0
        cmp.w   P_TTY(a2),d0
        bne   ps_reset
        bra   ps_grow_left
ps_nonempty_x:
        move.w  P_TY(a2),d0
        cmp.w   P_BY(a2),d0
        blt   ps_shrink_left
        move.w  P_LX(a2),d0
        cmp.w   P_TLX(a2),d0
        bne   ps_reset
        move.w  P_TY(a2),d0
        cmp.w   P_TTY(a2),d0
        bne   ps_reset
        bra   ps_grow_left
| shrink before grow (bounds tile-cache peak)
ps_shrink_left:
        move.w  P_LX(a2),d0             | lx < tlx: release left col
        cmp.w   P_TLX(a2),d0
        bge   ps_shrink_right
        bsr     release_col
        addq.w  #1,P_LX(a2)
        bra   ps_check
ps_shrink_right:
        move.w  P_RX(a2),d0             | rx > trx: release right col
        cmp.w   P_TRX(a2),d0
        ble   ps_shrink_top
        subq.w  #1,d0
        bsr     release_col
        subq.w  #1,P_RX(a2)
        bra   ps_check
ps_shrink_top:
        move.w  P_TY(a2),d0             | ty < tty: release top row
        cmp.w   P_TTY(a2),d0
        bge   ps_shrink_bottom
        bsr     release_row
        addq.w  #1,P_TY(a2)
        bra   ps_check
ps_shrink_bottom:
        move.w  P_BY(a2),d0             | by > tby: release bottom row
        cmp.w   P_TBY(a2),d0
        ble   ps_grow_left
        subq.w  #1,d0
        bsr     release_row
        subq.w  #1,P_BY(a2)
        bra   ps_check
ps_grow_left:
        move.w  P_LX(a2),d0             | lx > tlx: fill col lx-1
        cmp.w   P_TLX(a2),d0
        ble   ps_grow_right
        subq.w  #1,d0
        bsr     fill_col
        subq.w  #1,P_LX(a2)
        bra   ps_check
ps_grow_right:
        move.w  P_RX(a2),d0             | rx < trx: fill col rx
        cmp.w   P_TRX(a2),d0
        bge   ps_grow_top
        bsr     fill_col
        addq.w  #1,P_RX(a2)
        bra   ps_check
ps_grow_top:
        move.w  P_TY(a2),d0             | ty > tty: fill row ty-1
        cmp.w   P_TTY(a2),d0
        ble   ps_grow_bottom
        subq.w  #1,d0
        bsr     fill_row
        subq.w  #1,P_TY(a2)
        bra   ps_check
ps_grow_bottom:
        move.w  P_BY(a2),d0             | by < tby: fill row by
        cmp.w   P_TBY(a2),d0
        bge   ps_check
        bsr     fill_row
        addq.w  #1,P_BY(a2)
ps_check:
        addq.l  #1,BG_OPS
        move.w  P_LX(a2),d0
        cmp.w   P_TLX(a2),d0
        bne   ps_ret
        move.w  P_RX(a2),d0
        cmp.w   P_TRX(a2),d0
        bne   ps_ret
        move.w  P_TY(a2),d0
        cmp.w   P_TTY(a2),d0
        bne   ps_ret
        move.w  P_BY(a2),d0
        cmp.w   P_TBY(a2),d0
        bne   ps_ret
        move.w  #1,P_DONE(a2)
ps_ret:
        rts
ps_reset:
        move.w  P_TLX(a2),d0
        move.w  d0,P_LX(a2)
        move.w  d0,P_RX(a2)
        move.w  P_TTY(a2),d0
        move.w  d0,P_TY(a2)
        move.w  d0,P_BY(a2)
        move.w  #1,P_VALID(a2)
        addq.l  #1,BG_REFILLS
        rts

| ---- bg_step: MD main loop.
bg_step:
        tst.l   BG_MAGIC_OK
        beq     1f
        move.w  0xA1512E,d1             | COMM14 packed mode/scene
        lsr.w   #8,d1
        lsr.w   #3,d1                   | d1 = bg_mode*2+scene
        cmp.w   BG_APPLIED,d1
        beq     bgs_stream
        bsr     bg_switch
bgs_stream:
        move.w  BG_APPLIED,d0
        cmpi.w  #2,d0
        beq     bgs_go
        cmpi.w  #3,d0
        bne     1f                      | planes off
bgs_go:
        lea     BG_PLANES,a2
        move.w  0xA15128,d0             | COMM8 cam2x
        move.w  0xA1512A,d1             | COMM10 cam2y
        bsr     plane_step
        lea     BG_PLANES+64,a2
        move.w  0xA1512C,d0             | COMM12 cam3x
        move.w  0xA1512E,d1             | COMM14: cam3y+256 in low 11
        andi.w  #0x07FF,d1
        subi.w  #256,d1
        bsr     plane_step
        tst.l   BG_DONE_FRAME
        bne     1f
        cmpi.w  #1,BG_PLANES+P_DONE
        bne     1f
        cmpi.w  #1,BG_PLANES+64+P_DONE
        bne     1f
        move.l  BG_FRAME,BG_DONE_FRAME
1:      rts

| ---- bg_scroll_apply: vblank IRQ. Latches accepted cameras and
| writes hscroll table + VSRAM. Preserves all registers it uses. ----
        .macro accept_cam commx,commy,destx,desty
        move.w  \commx,d0
        cmpi.w  #-256,d0
        blt   9f
        cmpi.w  #8192,d0
        bgt   9f
        move.w  \commy,d1
        cmpi.w  #-256,d1
        blt   9f
        cmpi.w  #1024,d1
        bgt   9f
        move.w  d0,\destx
        move.w  d1,\desty
9:
        .endm
bg_scroll_apply:
        movem.l d0-d2/a0,-(sp)
        addq.l  #1,BG_FRAME
        tst.l   BG_MAGIC_OK
        beq   bsa_done
        accept_cam 0xA15128,0xA1512A,BG_CAM2X,BG_CAM2Y
        move.w  0xA1512E,d0             | COMM14 packed: only accept
        move.w  d0,d1                   | cam3 while bg_mode=1
        lsr.w   #8,d1
        lsr.w   #3,d1
        cmpi.w  #2,d1
        beq     bsa_cam3
        cmpi.w  #3,d1
        bne     bsa_scroll
bsa_cam3:
        move.w  0xA1512C,d1             | COMM12 cam3x
        cmpi.w  #-256,d1
        blt     bsa_scroll
        cmpi.w  #8192,d1
        bgt     bsa_scroll
        andi.w  #0x07FF,d0
        subi.w  #256,d0                 | cam3y
        cmpi.w  #1024,d0
        bgt     bsa_scroll
        move.w  d1,BG_CAM3X
        move.w  d0,BG_CAM3Y
bsa_scroll:
        move.w  #0xF000,d0              | hscroll table: A then B
        bsr     vdp_vram_addr
        move.w  BG_CAM2X,d0
        neg.w   d0
        andi.w  #511,d0
        move.w  d0,0xC00000
        move.w  BG_CAM3X,d0
        neg.w   d0
        andi.w  #511,d0
        move.w  d0,0xC00000
        move.l  #0x40000010,0xC00004    | VSRAM write addr 0
        move.w  BG_CAM2Y,d0
        andi.w  #511,d0
        move.w  d0,0xC00000
        move.w  BG_CAM3Y,d0
        andi.w  #511,d0
        move.w  d0,0xC00000
        move.w  #1,BG_SCROLL_OK
bsa_done:
        movem.l (sp)+,d0-d2/a0
        rts

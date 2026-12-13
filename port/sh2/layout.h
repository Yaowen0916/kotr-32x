/* KotR 32X M9 — SDRAM layout v1 (no overlaps; ranges measured host-side,
 * boot + 6000 attract frames, work/m9emu/measure_6000.log):
 *   page 0x90 read 0000-CFFF write 0000-D7FF -> backing 0xE000
 *   page 0x92 read 0000-7FFF write 0000-C7FF -> backing 0xE000
 *   page 0xFF read/write 0000-FFFF          -> backing 0x10000
 *   page 0x80 read 0000-0177 write 0030-0189 -> io_shadow[0x200] in .bss
 * M7/M8 v0 overlapped G92 onto the G90 tail and gfx_ok() dropped obj writes
 * outside 0x0000-07FF/0x8000-87FF; the arcade boot RAM test (0x840) then
 * failed at 0x920800 and halted at 0x876 (bra.s *). See M9A report.
 *
 * SDRAM 256 KB at 0x06000000:
 *   0x06000000-0x06000FFF  master/slave stacks (tops 0x800 / 0x1000)
 *   0x06001000-0x06003FFF  lo: vectors/crt0/runtime (link length 0x3000)
 *   0x06004000-0x06011FFF  page 0x90 gfx backing (0xE000: scroll1/2/3+palette)
 *   0x06012000-0x0601FFFF  page 0x92 obj backing (0xE000)
 *   0x06020000-0x0602FFFF  arcade work RAM page 0xFF (64 KB)
 *   0x06030000-0x0603FFFF  hot region (run.o copied here; rest spare for
 *                          future hot/render buffers)
 * Speculative reads past a backing land in the next SDRAM region (bounded);
 * writes past a backing are dropped+counted in slow_wb/ww/wl.
 * Cartridge: prg.bin at CART+0x80000, translated code .rom at 0x021816FC.
 */
#ifndef KOTR_LAYOUT_H
#define KOTR_LAYOUT_H
#define SD_G90   ((u8 *)0x06004000)
#define SD_G92   ((u8 *)0x06012000)
#define SD_WRAM  ((u8 *)0x06020000)
#define GFX_BACKING 0xE000u
#define CART     0x02000000u
#define C_PRG    0x080000u
#endif
/* M10B/M11B: SDRAM hot-region spare 0x06034000-0x0603FFFF holds the
 * render packets / CRAM shadows / blit tables (render_gfx.c GFX_RAM
 * map; M11B moved it up from 0x06033000 for .hot growth).
 * run.o+render.o (.hot) must stay below 0x06034000; build.sh checks. */

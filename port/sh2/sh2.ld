OUTPUT_ARCH(sh)
ENTRY(_master_start)
/* KotR M9 layout v1 — see layout.h. run.o + render.o (M10B) in SDRAM .hot
   (M13D/M15D: render.o .text.lo cold helpers in lo, see render_gfx.c);
   hot.o+cold execute from cartridge .rom (hot.o 102 KB does not fit
   beside full gfx/WRAM backing; HOTMIN retune is future work). */
MEMORY
{
  lo  (rwx) : ORIGIN = 0x06001000, LENGTH = 0x3000
  hot (rwx) : ORIGIN = 0x06030000, LENGTH = 0x10000
  rom (rx)  : ORIGIN = 0x02180000, LENGTH = 0x180000
}
SECTIONS
{
  .vectors : { KEEP(*(.vectors)) } > lo
  .text : { *crt0.o(.text) *main.o(.text .text.*) *pwm.o(.text .text.*) *render.o(.text.lo) *libgcc.a:*(.text .text.*) } > lo
  .rodata : { *main.o(.rodata .rodata.*) *pwm.o(.rodata .rodata.*) *libgcc.a:*(.rodata .rodata.*) } > lo
  .data : { *(.data) *(.data.*) . = ALIGN(4); } > lo
  .bss (NOLOAD) : { __bss_start = .; *(.bss) *(.bss.*) *(COMMON) . = ALIGN(4); __bss_end = .; } > lo
  .hot : { ___hot_vma = .; *run.o(.text .text.* .rodata .rodata.*) *render.o(.text .text.* .rodata .rodata.*) . = ALIGN(4); ___hot_end = .; } > hot AT > rom
  ___hot_lma = LOADADDR(.hot);
  .rom : { *(.text) *(.text.*) *(.rodata) *(.rodata.*) } > rom
}

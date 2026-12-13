#!/bin/bash
# KotR 32X M16D integration: M15A DEMO + M15B char-select + M15C ghost on M14D
# (analysis/M16D_INTEGRATION.md).
# M11A MD-plane render + M11B HUD/scene + M11C OKI PWM. Title bodies overflow at cart
# 0x00C000, so sh2.bin must end by 0xC000 (size <= 0x4000, mkrom assert).
# Non-commercial research; see LICENSE.
# Base tree = work/m10rom (gfx); pad_kotr.h from m10pad, MD boot + latch
# queue from m10snd, BGM repacked to cart 0x20000 (scene owns 0x300000).
# Output: kotr32x_m16d.32x (4 MB) + build/syms_m16d.txt for the probe.
# Usage: build.sh [live|test]  (test = fixed frame-2400 packet ROM
# kotr32x_m16d_test.32x for exact-compare screenshots, verify skipped)
set -e
cd "$(dirname "$0")"
K="<repo>"
B=build
mkdir -p $B/obj $B/logs
SH=${SH2_TC_BIN:-$HOME/workspace/tools/sh-elf-ubuntu/root/usr/bin}
M68K=${M68K_TC_BIN:-$HOME/workspace/tools/m68k-ubuntu/root/usr/bin}
export LD_LIBRARY_PATH=$HOME/workspace/tools/m68k-ubuntu/root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}
echo "== toolchains =="
$SH/sh-elf-gcc --version | head -1
$M68K/m68k-linux-gnu-as --version | head -1

echo "== pack Z80 player + BGM streams @0x20000 (cmd09 alt bundle) =="
python3 sndpack/pack.py > sndpack/pack.log
tail -3 sndpack/pack.log

echo "== SH-2 translated split (gen_exec, M8A IDLE_PC) =="
SHC="-m2 -mb -fomit-frame-pointer -ffreestanding -nostdlib -Ish2"
fresh() { [ -f "$1" ] && [ "$1" -nt "$2" ] && [ "$1" -nt sh2/rt.h ] && \
          [ "$1" -nt sh2/mem_sh2.h ] && [ "$1" -nt sh2/layout.h ]; }
for f in "$K/work/gen_exec/hot.c" "$K/work/gen_exec/run.c"; do
    b=$(basename "$f" .c)
    fresh $B/obj/$b.o "$f" || \
    $SH/sh-elf-gcc $SHC -O2 -c "$f" -o "$B/obj/$b.o" 2> "$B/logs/$b.warn"
done
for f in "$K"/work/gen_exec/p*.c; do
    b=$(basename "$f" .c)
    fresh $B/obj/$b.o "$f" || \
    $SH/sh-elf-gcc $SHC -Os -DCOLD -c "$f" -o "$B/obj/$b.o" 2> "$B/logs/$b.warn"
done
echo "split warnings: $(cat $B/logs/*.warn 2>/dev/null | grep -c 'warning:' || true)"

echo "== SH-2 runtime + render + pad + sound queue, link =="
MODE=${1:-live}
OUT=kotr32x_m16d.32x
GFXDEF=
if [ "$MODE" = test ]; then OUT=kotr32x_m16d_test.32x; GFXDEF=-DGFX_TEST_FRAME; fi
$SH/sh-elf-as --big --isa=sh2 -o $B/crt0.o sh2/crt0.s
$SH/sh-elf-gcc $SHC -O2 -Wall -c sh2/main_m10.c -o $B/main.o 2> $B/main_m10.warn
cat $B/main_m10.warn
$SH/sh-elf-gcc $SHC -O2 -Wall -c sh2/pwm_oki.c -o $B/pwm.o 2> $B/pwm.warn
cat $B/pwm.warn
$SH/sh-elf-gcc $SHC -O2 -Wall $GFXDEF ${M16DEF:-} -c sh2/render_gfx.c -o $B/render.o 2> $B/render.warn
cat $B/render.warn
$SH/sh-elf-gcc -m2 -mb -nostdlib -T sh2/sh2.ld -o $B/kotr_sh2_m16d.elf \
    $B/crt0.o $B/main.o $B/pwm.o $B/render.o $B/obj/hot.o $B/obj/run.o $B/obj/p*.o \
    -lgcc -Wl,-Map=$B/kotr_sh2_m16d.map
$SH/sh-elf-size -A $B/kotr_sh2_m16d.elf | tee $B/sizes-elf.txt
$SH/sh-elf-objcopy -O binary -j .vectors -j .text -j .rodata -j .data $B/kotr_sh2_m16d.elf $B/sh2.bin
$SH/sh-elf-objcopy -O binary -j .hot $B/kotr_sh2_m16d.elf $B/hot.bin
$SH/sh-elf-objcopy -O binary -j .rom $B/kotr_sh2_m16d.elf $B/rom.bin
sym() { $SH/sh-elf-nm $B/kotr_sh2_m16d.elf | awk -v s=$1 '$3==s{print $1}'; }
[ "$(sym ___hot_lma)" = "02180000" ] || { echo "hot LMA moved: $(sym ___hot_lma)"; exit 1; }
HOT_SIZE=$(stat -c %s $B/hot.bin)
ROMVMA=$($SH/sh-elf-readelf -S $B/kotr_sh2_m16d.elf | awk '$3==".rom"{print $5}')
WANT=$(printf "%08x" $((0x02180000 + HOT_SIZE)))
[ "$ROMVMA" = "$WANT" ] || { echo ".rom VMA $ROMVMA != hot end $WANT"; exit 1; }
[ "$HOT_SIZE" -lt 16384 ] || { echo "hot.bin $HOT_SIZE overruns GFX_RAM (0x06034000)"; exit 1; }
BSS_END=$(sym __bss_end)
echo "lo .bss end 0x$BSS_END, lo limit 0x06004000, free $((0x06004000 - 0x$BSS_END)) B"
: > $B/syms_m16d.txt
for s in dbg_bad gfx_bad lframes vcount snd_count snd_last snd_q_drop \
         logic_on render_count obj_count logic_missed_g \
         gfx_render_count gfx_flip_count gfx_obj_count gfx_spr_hit \
         gfx_spr_miss gfx_cram_used gfx_cram_overflow gfx_scene_ok gfx_cam2x gfx_cam2y gfx_cam3x gfx_cam3y \
         gfx_hud_ok gfx_hud_cells gfx_hud_miss gfx_scene_id gfx_bg_mode gfx_tile_miss \
         gfx_flip_req gfx_cram_vblk gfx_cram_late gfx_cram_defer gfx_fen_wait gfx_fen_timeout \
         gfx_flip_defer gfx_snap_count gfx_displayed_seq \
         gfx_cram_reset gfx_cram_slave gfx_cam_hold gfx_flip_wait_fs gfx_skip_static gfx_cam_prepub \
         gfx_win_xo gfx_win_tgt gfx_win_moves gfx_win_edge gfx_win_snap gfx_win_out gfx_pmin_ax gfx_pmax_ax \
         warn_skip_frames warn_skip_done \
         io_cpsa io_cpsb pad_raw pad_in1 pad_in0 pad_start_pulses pad_coin_pulses pad_frames \
         pwm_trig pwm_busy_ignore pwm_sfx pwm_loop_retrig pwm_irqs \
         pwm_underrun pwm_stop pwm_q_drop pwm_voice_mask; do
    echo "$s=$(sym _$s)" >> $B/syms_m16d.txt
done
printf "C_pc=%08x\n" $((0x$(sym _C) + 0x64)) >> $B/syms_m16d.txt
cat $B/syms_m16d.txt
SH2_SIZE=$(stat -c %s $B/sh2.bin)
cat > $B/sh2syms.inc <<EOT
        .equ SH2_ROM_OFS, 0x8000
        .equ SH2_SIZE, $(( (SH2_SIZE+3)/4*4 ))
        .equ SH2_MSTART, 0x$(sym _master_start)
        .equ SH2_SSTART, 0x$(sym _slave_start)
        .equ SH2_MVBR, 0x$(sym _master_vbr)
        .equ SH2_SVBR, 0x$(sym _slave_vbr)
EOT
cat $B/sh2syms.inc

echo "== MD 68000 boot (pad jump fix + sound forwarding) =="
$M68K/m68k-linux-gnu-as -m68000 --register-prefix-optional -I md -I $B -o $B/boot.o md/boot.s
$M68K/m68k-linux-gnu-ld -T md/md.ld -o $B/md.elf $B/boot.o
$M68K/m68k-linux-gnu-objcopy -O binary $B/md.elf $B/md.bin
$M68K/m68k-linux-gnu-nm $B/md.elf | awk '$3=="md_vblank"||$3=="md_rte"||$3=="bg_init"||$3=="bg_step"||$3=="bg_scroll_apply"{print $3"="$1}' > $B/md_syms.txt
cat $B/md_syms.txt
ls -l $B/md.bin $B/sh2.bin $B/hot.bin $B/rom.bin

echo "== pack combined Stage 1 scene (seg0+seg1+HUD, 1 MB) =="
python3 tools/pack_combined.py > packed/pack_combined.log
tail -5 packed/pack_combined.log
echo "== OKI pack (phrase table + ADPCM + YM SFX phrases) =="
[ -f oki_pack.bin ] || python3 tools/mkoki.py ../../mame/roms/knights.zip oki_pack.bin
echo "== mkrom =="
if [ "$MODE" = test ]; then
python3 tools/mkrom.py $B ../prg.bin packed/s1_combined_scene.img \
    sndpack/z80_player.bin sndpack/bgm_streams.bin oki_pack.bin $OUT packed/title_bodies.bin packed/demo_bodies.bin packed/m16_bodies.bin test/test_packet.bin
echo "== verify skipped (test ROM) =="
else
python3 tools/mkrom.py $B ../prg.bin packed/s1_combined_scene.img \
    sndpack/z80_player.bin sndpack/bgm_streams.bin oki_pack.bin $OUT packed/title_bodies.bin packed/demo_bodies.bin packed/m16_bodies.bin
echo "== verify =="
python3 tools/verify.py $OUT
fi
echo "BUILD_OK $OUT"

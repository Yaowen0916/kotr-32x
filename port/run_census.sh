#!/bin/bash
set -u
cd "$(dirname "$0")"
CHAR=${1:-1}; ENDF=${2:-3600}; SECS=$(( ENDF / 60 + 10 ))
MAME=${MAME_BIN:-/usr/games/mame}
if [ ! -x "$MAME" ]; then
  MAME="$HOME/workspace/tools/mame-root/usr/games/mame"
  export LD_LIBRARY_PATH="$HOME/workspace/tools/mame-root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
mkdir -p runtime/cfg runtime/nvram snap_m16census
M16_LOG="$PWD/m16_census_char${CHAR}.log" M16_SYMS="${SYMS:-$PWD/build/syms_m16d.txt}" \
M16_END="$ENDF" M16_CHAR="$CHAR" M16_SCENE="$PWD/packed/s1_combined_scene.img" \
SDL_AUDIODRIVER=dummy timeout $(( SECS * 12 + 180 )) xvfb-run -a "$MAME" 32x \
  -rompath ../m8emu/roms -cart "${CART:-kotr32x_m16d.32x}" \
  -video soft -sound sdl -nothrottle -skip_gameinfo \
  -cfg_directory runtime/cfg -nvram_directory runtime/nvram \
  -snapshot_directory snap_m16census -autoboot_script probe_m16census.lua \
  -seconds_to_run "$SECS" > "m16_census_char${CHAR}_stdout.log" 2>&1
echo "exit=$? char=$CHAR"
cat "m16_census_char${CHAR}.log"

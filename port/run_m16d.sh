#!/bin/bash
# usage: run_m16d.sh [CART] [SECONDS] [LOG] [SNAPDIR] [ENDFRAME] [CENSUS] [SNAP_EVERY] [SYMS] [ACCUM]
set -u
cd "$(dirname "$0")"
CART=${1:-kotr32x_m16d.32x}; SECS=${2:-180}; LOG=${3:-m16d_attract.log}
SNAP=${4:-snap_m16d_attract}; ENDF=${5:-10800}; CENSUS=${6:-}; SNAPE=${7:-60}
SYMS=${8:-build/syms_m16d.txt}; ACCUM=${9:-}
mkdir -p "$SNAP" runtime/cfg runtime/nvram
MAME=${MAME_BIN:-/usr/games/mame}
if [ ! -x "$MAME" ]; then
  MAME="$HOME/workspace/tools/mame-root/usr/games/mame"
  export LD_LIBRARY_PATH="$HOME/workspace/tools/mame-root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
M15_LOG="$PWD/$LOG" M15_SYMS="$PWD/$SYMS" M15_END="$ENDF" \
M15_CENSUS="$CENSUS" M15_SNAP_EVERY="$SNAPE" M15_ACCUM="$ACCUM" \
SDL_AUDIODRIVER=dummy timeout $(( SECS * 12 + 180 )) xvfb-run -a "$MAME" 32x \
  -rompath ../m8emu/roms -cart "$CART" \
  -video soft -sound sdl -nothrottle -skip_gameinfo \
  -cfg_directory runtime/cfg -nvram_directory runtime/nvram \
  -snapshot_directory "$SNAP" -autoboot_script probe_m15a.lua \
  -seconds_to_run "$SECS" 2>&1 | tail -5
echo "mame_exit=$?"
ls "$SNAP" | head -3; ls "$SNAP" | wc -l

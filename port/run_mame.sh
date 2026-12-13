#!/bin/bash
# usage: run_mame.sh [SECONDS] [LOG] [WAV] [SNAPDIR] [BOT] [ENDFRAME]
# M15D scripted run + WAV. BOT=god/edge (probe_m13b) for long runs.
# Non-commercial research; see LICENSE.
set -u
cd "$(dirname "$0")"
SECS=${1:-80}; LOG=${2:-m16d_run.log}; WAV=${3:-m16d_run.wav}; SNAP=${4:-snap_m16d}
BOT=${5:-}; ENDF=${6:-4800}
mkdir -p "$SNAP" runtime/cfg runtime/nvram
# MAME binary: system install if present, else the locally extracted
# 0.264 deb tree (VM rootfs resets drop /usr/games/mame).
MAME=${MAME_BIN:-/usr/games/mame}
if [ ! -x "$MAME" ]; then
  MAME="$HOME/workspace/tools/mame-root/usr/games/mame"
  export LD_LIBRARY_PATH="$HOME/workspace/tools/mame-root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
fi
M12_LOG="$PWD/$LOG" M12_SYMS="$PWD/build/syms_m16d.txt" \
M12_BOT="$BOT" M12_END="$ENDF" M12_OFF="${OFF:-0}" \
M13_LOG="$PWD/$LOG" M13_SYMS="$PWD/build/syms_m16d.txt" \
M13_BOT="$BOT" M13_END="$ENDF" M13_OFF="${OFF:-0}" \
M15_LOG="${M15_LOG:-$PWD/$LOG}" M15_SYMS="${M15_SYMS:-$PWD/build/syms_m16d.txt}" M15_END="${M15_END:-$ENDF}" \
M13_WIN0="${WIN0:-2000}" M13_WIN1="${WIN1:-2399}" M13_PRESS="${PRESS:-0}" \
SDL_AUDIODRIVER=dummy timeout $(( SECS * 12 + 180 )) xvfb-run -a "$MAME" 32x \
  -rompath ../m8emu/roms -cart "${CART:-kotr32x_m16d.32x}" \
  -video soft -sound sdl -nothrottle -skip_gameinfo \
  -cfg_directory runtime/cfg -nvram_directory runtime/nvram \
  -snapshot_directory "$SNAP" -autoboot_script "${PROBE:-probe_m16d.lua}" \
  -wavwrite "$WAV" \
  -seconds_to_run "$SECS" 2>&1 | tail -5
echo "mame_exit=$?"
cat "$LOG"
ls -l "$WAV" "$SNAP" 2>/dev/null

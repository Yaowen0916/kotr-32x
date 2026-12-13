-- M13C warning-task probe: per-frame task slot 14 (WRAM 0x812C state/timer),
-- all task states, lframes, hud cells; snapshot at selected frames.
-- Env: M12_LOG, M12_SYMS, M12_END, M13_PRESS (START press frame or 0)
local log = io.open(os.getenv("M12_LOG"), "w")
local ENDF = tonumber(os.getenv("M12_END") or "900") or 900
local PRESS = tonumber(os.getenv("M13_PRESS") or "0") or 0
local frame = 0
local SYM = {}
for line in io.lines(os.getenv("M12_SYMS")) do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
local snaps = {}
for _,f in ipairs({30,60,90,120,140,160,180,200,220,240,260,300,400,600,800,1000,1200,1500,1800,2000,2400,3000,4799}) do snaps[f]=true end
local fields = nil
local function set_start(v)
  if not fields then
    local p = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"].fields
    fields = p["P1 Start"]
  end
  if fields then fields:set_value(v) end
end
log:write(string.format("m13c warn probe end=%d press=%d\n", ENDF, PRESS)); log:flush()
emu.register_frame_done(function()
  frame = frame + 1
  if PRESS > 0 then set_start((frame >= PRESS and frame < PRESS + 16) and 1 or 0) end
  local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
  local WRAM = 0x06020000
  local states = {}
  for t = 0, 15 do states[#states+1] = string.format("%02X", sh:read_u8(WRAM + 0x804C + t * 0x10)) end
  local function rd(k) return SYM[k] and sh:read_u32(SYM[k]) or -1 end
  if frame <= 900 or frame % 60 == 0 or snaps[frame] or frame == ENDF then
    log:write(string.format(
      "f=%d lframes=%d logic_on=%d missed=%d dbg=%X task14=%02X/%02X tasks=%s hudcells=%d bgmode=%d obj=%d render=%d flip=%d sndqdrop=%d stage=%02X skipframes=%d skipdone=%d\n",
      frame, rd("lframes"), rd("logic_on"), rd("logic_missed_g"), rd("dbg_bad"),
      sh:read_u8(WRAM + 0x812C), sh:read_u8(WRAM + 0x812D),
      table.concat(states), rd("gfx_hud_cells"), rd("gfx_bg_mode"),
      rd("gfx_obj_count"), rd("gfx_render_count"), rd("gfx_flip_count"),
      rd("snd_q_drop"), sh:read_u8(WRAM + 0xA4C4),
      rd("warn_skip_frames"), rd("warn_skip_done")))
    log:flush()
  end
  if snaps[frame] then manager.machine.video:snapshot() end
end)

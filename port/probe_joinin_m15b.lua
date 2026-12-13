-- M15B join-in probe: let attract demo run, press START mid-demo
-- (join-in character select path), snapshots + counters.
local log = io.open(os.getenv("M15_LOG") or "m15b_joinin.log", "w")
local frame = 0
local fields = nil
local SYM = {}
for line in io.lines(os.getenv("M15_SYMS") or "build/syms_m14d.txt") do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
local WRAM = 0x06020000
local function get_fields()
  if not fields then
    local p = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"].fields
    fields = { start=p["P1 Start"], right=p["P1 Right"], a=p["P1 A"] }
  end
  return fields
end
local function set(name, v) local f = get_fields()[name]; if f then f:set_value(v) end end
emu.register_frame_done(function()
  frame = frame + 1
  set("start", frame >= 3000 and frame < 3016 and 1 or 0)
  set("right", frame >= 3600 and frame < 3660 and 1 or 0)
  set("a", frame >= 3900 and frame < 3930 and 1 or 0)
  local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
  if frame % 120 == 0 then
    log:write(string.format("f=%d bg=%d stage=%d hud_cells=%d hud_miss=%d tile_miss=%d render=%d flip=%d missed=%d dbg=%d gfxbad=%d\n",
      frame, sh:read_u32(SYM.gfx_bg_mode), sh:read_u8(WRAM+0xA4C4),
      sh:read_u32(SYM.gfx_hud_cells), sh:read_u32(SYM.gfx_hud_miss),
      sh:read_u32(SYM.gfx_tile_miss), sh:read_u32(SYM.gfx_render_count),
      sh:read_u32(SYM.gfx_flip_count), sh:read_u32(SYM.logic_missed_g),
      sh:read_u32(SYM.dbg_bad), sh:read_u32(SYM.gfx_bad)))
    log:flush()
  end
  if frame >= 2880 and frame <= 4320 and frame % 60 == 0 then
    manager.machine.video:snapshot()
  end
end)

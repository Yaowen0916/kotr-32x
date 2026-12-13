-- M13A flicker probe: natural schedule (same as M12D), per-frame CSV
-- in the movement window + consecutive snapshots for presence analysis.
-- Env: M13_LOG, M13_SYMS, M13_END, M13_WIN0, M13_WIN1 (snap window)
local log = io.open(os.getenv("M13_LOG"), "w")
local ENDF = tonumber(os.getenv("M13_END") or "2700") or 2700
local WIN0 = tonumber(os.getenv("M13_WIN0") or "2000") or 2000
local WIN1 = tonumber(os.getenv("M13_WIN1") or "2399") or 2399
local frame = 0
local fields = nil
local SYM = {}
for line in io.lines(os.getenv("M13_SYMS")) do
  local n, a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a, 16) end
end
local function get_fields()
  if not fields then
    local p = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"].fields
    fields = { start=p["P1 Start"], right=p["P1 Right"], left=p["P1 Left"],
      up=p["P1 Up"], down=p["P1 Down"], a=p["P1 A"], b=p["P1 B"], c=p["P1 C"] }
  end
  return fields
end
local function set(name, v) local f = get_fields()[name]; if f then f:set_value(v) end end
local function s16(v) return v >= 0x8000 and v - 0x10000 or v end
log:write("frame,render,flip,flip_req,displayed,snap,cram_vblk,cram_late,fen_to,defer,cam2x_pub,cam2x_md,cam3x_md,s2x,obj,cram_used,logic_missed,dbg_bad,gfx_bad,cram_reset,cram_slave,cam_hold,flip_wait_fs\n")
emu.register_frame_done(function()
  frame = frame + 1
  local start, right, left, up, down, a, b = 0, 0, 0, 0, 0, 0, 0
  if frame >= 600 and frame < 616 then start = 1 end
  if frame >= 900 and frame < 960 then right = 1 end
  if frame >= 1000 and frame < 1030 then a = 1 end
  if frame >= 1200 then
    local g = frame - 1200
    if g % 500 < 420 then right = 1 end
    if g % 500 >= 200 and g % 500 < 260 then down = 1 end
    if g % 45 < 8 then a = 1 end
    if g % 180 >= 90 and g % 180 < 98 then b = 1 end
  end
  set("start", start); set("right", right); set("left", left); set("up", up)
  set("down", down); set("a", a); set("b", b); set("c", 0)
  if frame >= WIN0 - 200 and frame <= ENDF then
    local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
    local prog = manager.machine.devices[":maincpu"].spaces["program"]
    local function u32(n) return SYM[n] and sh:read_u32(SYM[n]) or 0 end
    log:write(string.format("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",
      frame, u32("gfx_render_count"), u32("gfx_flip_count"), u32("gfx_flip_req"),
      u32("gfx_displayed_seq"), u32("gfx_snap_count"), u32("gfx_cram_vblk"),
      u32("gfx_cram_late"), u32("gfx_fen_timeout"), u32("gfx_flip_defer"),
      s16(prog:read_u16(0xA15128)), s16(prog:read_u16(0xFF9128)),
      s16(prog:read_u16(0xFF912C)), s16(sh:read_u16(SYM.io_cpsa + 16)),
      u32("gfx_obj_count"), u32("gfx_cram_used"), u32("logic_missed_g"),
      u32("dbg_bad"), u32("gfx_bad"),
      u32("gfx_cram_reset"), u32("gfx_cram_slave"), u32("gfx_cam_hold"),
      u32("gfx_flip_wait_fs")))
    if frame % 60 == 0 then log:flush() end
  end
  if frame >= WIN0 and frame <= WIN1 then manager.machine.video:snapshot() end
  if frame == ENDF then log:flush() end
end)

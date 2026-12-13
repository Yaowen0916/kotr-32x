-- M12D boot/title per-frame probe (M12C probe + M12B flip counters): per-frame counters + snapshot every frame
-- Env: M12_LOG, M12_SYMS, M12_END (frame), M12_STARTPRESS (frame or 0)
local log = io.open(os.getenv("M12_LOG"), "w")
local ENDF = tonumber(os.getenv("M12_END") or "900") or 900
local PRESS = tonumber(os.getenv("M12_STARTPRESS") or "0") or 0
local frame = 0
local SYM = {}
for line in io.lines(os.getenv("M12_SYMS")) do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
local fields = nil
local function set_start(v)
  if not fields then
    local p = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"].fields
    fields = p["P1 Start"]
  end
  if fields then fields:set_value(v) end
end
local function s16(v) return v >= 0x8000 and v - 0x10000 or v end
log:write(string.format("m12d boot probe end=%d press=%d\n", ENDF, PRESS)); log:flush()
emu.register_frame_done(function()
  frame = frame + 1
  if PRESS > 0 then set_start((frame >= PRESS and frame < PRESS + 16) and 1 or 0) end
  local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
  local prog = manager.machine.devices[":maincpu"].spaces["program"]
  -- scroll1 nonzero cells in snapshot window (G90 s1, cols8..55 rows2..29)
  local G90 = 0x06010000
  local s1nz = 0
  if frame % 5 == 0 or frame < 30 then
    for row = 0, 27 do
      local r = row + 2
      for col = 0, 47 do
        local c = col + 8
        local idx = (r % 32) + c * 32 + ((r >= 32) and 4096 or 0)
        local code = sh:read_u16(G90 + idx * 4)
        if code ~= 0 and code ~= 0x8820 and code >= 0x8000 then s1nz = s1nz + 1 end
      end
    end
  end
  log:write(string.format(
    "f=%d lframes=%d vcount=%d logic_on=%d render=%d flip=%d hudcells=%d hudmiss=%d bgmode=%d scene=%d obj=%d cram=%d flipreq=%d cramvblk=%d cramlate=%d fentimeout=%d defer=%d s1nz=%d s2x=%d s3y=%d cpsb18=%04X COMM8=%04X COMM14=%04X dbg=%X\n",
    frame, sh:read_u32(SYM.lframes), sh:read_u32(SYM.vcount),
    sh:read_u32(SYM.logic_on), sh:read_u32(SYM.gfx_render_count),
    sh:read_u32(SYM.gfx_flip_count), sh:read_u32(SYM.gfx_hud_cells),
    sh:read_u32(SYM.gfx_hud_miss), sh:read_u32(SYM.gfx_bg_mode),
    sh:read_u32(SYM.gfx_scene_id), sh:read_u32(SYM.gfx_obj_count),
    sh:read_u32(SYM.gfx_cram_used),
    sh:read_u32(SYM.gfx_flip_req), sh:read_u32(SYM.gfx_cram_vblk),
    sh:read_u32(SYM.gfx_cram_late), sh:read_u32(SYM.gfx_fen_timeout),
    sh:read_u32(SYM.gfx_flip_defer), s1nz,
    s16(sh:read_u16(SYM.io_cpsa + 16)), s16(sh:read_u16(SYM.io_cpsa + 22)),
    sh:read_u16(SYM.io_cpsb + 36),
    prog:read_u16(0xA15128), prog:read_u16(0xA1512E),
    sh:read_u32(SYM.dbg_bad)))
  log:flush()
  manager.machine.video:snapshot()
end)

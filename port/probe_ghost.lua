-- M15C ghost probe: per-frame displayed packet seq, published camera
-- (gfx_cam2x, master) vs MD-latched camera (BG_CAM2X 0xFF9128, written
-- by bg_scroll_apply in MD vblank IRQ), COMM8, flip pipeline state.
-- God bot identical to probe_m14d. Env: M15_LOG M15_SYMS M15_END
-- M15_SNAP0 M15_SNAP1 (snapshot every frame in window)
local log = io.open(os.getenv("M15_LOG"), "w")
local ENDF = tonumber(os.getenv("M15_END") or "3600") or 3600
local SNAP0 = tonumber(os.getenv("M15_SNAP0") or "2000") or 2000
local SNAP1 = tonumber(os.getenv("M15_SNAP1") or "2399") or 2399
local frame = 0
local fields = nil
local SYM = {}
for line in io.lines(os.getenv("M15_SYMS")) do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
local WRAM = 0x06020000
local CPSA = SYM.io_cpsa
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
local function s32(v) return v >= 0x80000000 and v - 0x100000000 or v end
log:write("f,disp,render,flip,pktseq,flippend,fbfree,cam2x_pub,cam2x_md,cam3x_pub,cam3x_md,comm8,s2x_logic,xo,bgmode,obj,cram_reset,cram_defer,flip_defer,skip_static\n")
emu.register_frame_done(function()
  frame = frame + 1
  local start, right, left, up, down, a, b = 0,0,0,0,0,0,0
  if frame >= 600 and frame < 616 then start = 1 end
  if frame >= 900 and frame < 960 then right = 1 end
  if frame >= 1000 and frame < 1030 then a = 1 end
  if frame >= 1200 then
    local g = frame - 1200
    if g % 480 >= 420 then left = 1 else right = 1 end
    if (g % 240) < 70 then up = 1 elseif (g % 240) >= 140 and (g % 240) < 210 then down = 1 end
    if g % 9 == 0 then a = 1 end
    if g % 71 == 0 then b = 1 end
  end
  set("start",start); set("right",right); set("left",left); set("up",up)
  set("down",down); set("a",a); set("b",b); set("c",0)
  local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
  local md = manager.machine.devices[":maincpu"].spaces["program"]
  if frame >= 1200 and frame % 30 == 0 then
    local base = WRAM + 0xABA5
    sh:write_u8(base, 0x50); sh:write_u8(base + 0xD1, 3)
    sh:write_u8(base + 0xD5, 0x78); sh:write_u8(base + 0xA9, 0x0F)
    for j = 0, 3 do sh:write_u8(base + 0xE7 + j, 0x99) end
    sh:write_u8(WRAM + 0xE7DA, 0x59)
  end
  if frame >= 1200 then
    local function u32(n) return SYM[n] and sh:read_u32(SYM[n]) or -1 end
    log:write(string.format("%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",
      frame, u32("gfx_displayed_seq"), u32("gfx_render_count"), u32("gfx_flip_count"),
      sh:read_u32(0x06037600), sh:read_u32(0x06037614), sh:read_u32(0x0603760C),
      s32(u32("gfx_cam2x")), s16(md:read_u16(0xFF9128)),
      s32(u32("gfx_cam3x")), s16(md:read_u16(0xFF912C)),
      s16(sh:read_u16(0x20004028)), s16(sh:read_u16(CPSA + 16)),
      u32("gfx_win_xo"), u32("gfx_bg_mode"), u32("gfx_obj_count"),
      u32("gfx_cram_reset"), u32("gfx_cram_defer"), u32("gfx_flip_defer"),
      u32("gfx_skip_static")))
  end
  if frame >= SNAP0 and frame <= SNAP1 then manager.machine.video:snapshot() end
  if frame == ENDF then
    local function u32(n) return SYM[n] and sh:read_u32(SYM[n]) or -1 end
    log:write(string.format("#FINAL f=%d stage=%d render=%d flip=%d missed=%d dbg=%d gfxbad=%d cram_late=%d cram_defer=%d cram_reset=%d flip_defer=%d fen_wait=%d fen_timeout=%d skip_static=%d hud_miss=%d cam_prepub=%d cram_used=%d cram_overflow=%d\n",
      frame, sh:read_u8(WRAM + 0xA4C4), u32("gfx_render_count"), u32("gfx_flip_count"),
      u32("logic_missed_g"), u32("dbg_bad"), u32("gfx_bad"), u32("gfx_cram_late"),
      u32("gfx_cram_defer"), u32("gfx_cram_reset"), u32("gfx_flip_defer"),
      u32("gfx_fen_wait"), u32("gfx_fen_timeout"), u32("gfx_skip_static"), u32("gfx_hud_miss"), u32("gfx_cam_prepub"), u32("gfx_cram_used"), u32("gfx_cram_overflow")))
    log:flush()
  end
end)

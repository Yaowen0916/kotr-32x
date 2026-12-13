-- M15B 32X char-select probe: start, linger on select, RIGHT, confirm.
-- Dumps scroll1 window grid (code:attr), obj list, s2/s3 code hists and
-- counters at key frames. Env: M15_LOG, M15_SYMS, M15_END.
local log = io.open(os.getenv("M15_LOG") or "m15b_charselect.log", "w")
local ENDF = tonumber(os.getenv("M15_END") or "2400") or 2400
local frame = 0
local fields = nil
local SYM = {}
for line in io.lines(os.getenv("M15_SYMS") or "build/syms_m14d.txt") do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
local G90 = 0x06004000
local WRAM = 0x06020000
local G92 = 0x06012000
local function get_fields()
  if not fields then
    local p = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"].fields
    fields = { start=p["P1 Start"], right=p["P1 Right"], left=p["P1 Left"],
      up=p["P1 Up"], down=p["P1 Down"], a=p["P1 A"], b=p["P1 B"] }
  end
  return fields
end
local function set(name, v) local f = get_fields()[name]; if f then f:set_value(v) end end
local function s16(v) return v >= 0x8000 and v - 0x10000 or v end
local snaps = {}
for _,f in ipairs({590,660,720,780,840,900,960,1020,1080,1140,1200,
  1260,1320,1380,1440,1500,1560,1620,1680,1800,2100,2399}) do snaps[f]=true end
local dumps = { [900]=true, [1250]=true, [1450]=true }
local function dump(tag, sh)
  log:write(string.format("== DUMP %s bg=%d hud_cells=%d hud_miss=%d tile_miss=%d spr_miss=%d cram_used=%d render=%d flip=%d missed=%d dbg=%d gfxbad=%d\n",
    tag, sh:read_u32(SYM.gfx_bg_mode), sh:read_u32(SYM.gfx_hud_cells),
    sh:read_u32(SYM.gfx_hud_miss), sh:read_u32(SYM.gfx_tile_miss),
    sh:read_u32(SYM.gfx_spr_miss), sh:read_u32(SYM.gfx_cram_used),
    sh:read_u32(SYM.gfx_render_count), sh:read_u32(SYM.gfx_flip_count),
    sh:read_u32(SYM.logic_missed_g), sh:read_u32(SYM.dbg_bad),
    sh:read_u32(SYM.gfx_bad)))
  -- scroll regs
  local cpsa = SYM.io_cpsa
  local regs = {}
  for i=0,15 do regs[#regs+1]=string.format("%d:%04X", i, sh:read_u16(cpsa+i*2)) end
  log:write("cpsa "..table.concat(regs," ").."\n")
  log:write(string.format("cpsb18=%04X stage=%d\n", sh:read_u16(SYM.io_cpsb+36),
    sh:read_u8(WRAM+0xA4C4)))
  -- scroll1 full window grid rows 0..31 (snapshot takes rows 2..29),
  -- cols 0..63 (snapshot takes 8..55): print non-blank cells per row
  for row=0,31 do
    local cells = {}
    for col=0,63 do
      local idx = (row & 0x1f) + (col << 5) + ((row & 0x20) << 6)
      local code = sh:read_u16(G90 + idx*4)
      local at = sh:read_u16(G90 + idx*4 + 2)
      if code ~= 0x8820 then
        cells[#cells+1] = string.format("c%d:%04X/%04X", col, code, at)
      end
    end
    if #cells > 0 then
      log:write(string.format("s1 r%d %s\n", row, table.concat(cells," ")))
    end
  end
  -- obj list (active entries)
  local objoff = (sh:read_u16(cpsa) & 0xFF) << 8
  local nobj = 0
  for i=0,255 do
    local e = G92 + objoff + i*8
    local x = sh:read_u16(e); local y = sh:read_u16(e+2)
    local code = sh:read_u16(e+4); local at = sh:read_u16(e+6)
    if (at & 0xFF00) ~= 0xFF00 and not (y==0x180 and at==0 and code==0)
       and not (x==0 and y==0 and code==0 and at==0) then
      nobj = nobj + 1
      log:write(string.format("obj %d x=%04X y=%04X code=%04X at=%04X\n", i, x, y, code, at))
    end
  end
  log:write(string.format("obj_active=%d objoff=%04X\n", nobj, objoff))
  -- s2/s3 code hists (full maps)
  local function hist(name, base, blank)
    local codes = {}
    for i=0,4095 do
      local code = sh:read_u16(G90 + base + i*4)
      if code ~= blank then codes[code] = (codes[code] or 0) + 1 end
    end
    local list = {}
    for c,k in pairs(codes) do list[#list+1]=string.format("%04X:%d",c,k) end
    table.sort(list)
    log:write(string.format("%s %s\n", name, table.concat(list," ")))
  end
  hist("s2map", 0x4000, 0x4C00)
  hist("s3map", 0x8000, 0x1A00)
  log:flush()
end
log:write("m15b charselect probe\n"); log:flush()
emu.register_frame_done(function()
  frame = frame + 1
  set("start", frame >= 600 and frame < 616 and 1 or 0)
  set("right", ((frame >= 820 and frame < 830) or (frame >= 1020 and frame < 1030)) and 1 or 0)
  set("left", 0); set("up", 0); set("down", 0)
  set("a", frame >= 1500 and frame < 1530 and 1 or 0)
  set("b", 0)
  local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
  if frame % 120 == 0 or frame == ENDF then
    log:write(string.format("f=%d bg=%d stage=%d hud_cells=%d hud_miss=%d tile_miss=%d spr_miss=%d render=%d flip=%d missed=%d dbg=%d gfxbad=%d cram_used=%d skip_static=%d\n",
      frame, sh:read_u32(SYM.gfx_bg_mode), sh:read_u8(WRAM+0xA4C4),
      sh:read_u32(SYM.gfx_hud_cells), sh:read_u32(SYM.gfx_hud_miss),
      sh:read_u32(SYM.gfx_tile_miss), sh:read_u32(SYM.gfx_spr_miss),
      sh:read_u32(SYM.gfx_render_count), sh:read_u32(SYM.gfx_flip_count),
      sh:read_u32(SYM.logic_missed_g), sh:read_u32(SYM.dbg_bad),
      sh:read_u32(SYM.gfx_bad), sh:read_u32(SYM.gfx_cram_used),
      sh:read_u32(SYM.gfx_skip_static)))
    log:flush()
  end
  if dumps[frame] then dump("f"..frame, sh) end
  if snaps[frame] then manager.machine.video:snapshot() end
end)

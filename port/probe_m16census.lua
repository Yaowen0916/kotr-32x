-- M16 census: god bot, record expanded obj tile codes, compare sprtab.
local log = io.open(os.getenv("M16_LOG"), "w")
local ENDF = tonumber(os.getenv("M16_END") or "3600") or 3600
local CHAR = tonumber(os.getenv("M16_CHAR") or "1") or 1
local SYM = {}
for line in io.lines(os.getenv("M16_SYMS")) do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
-- sprtab zero entries = not packed
local packed = {}
do
  local f = assert(io.open(os.getenv("M16_SCENE"), "rb"))
  local data = f:read(0x20000); f:close()
  for code = 0, 0x7FFF do
    local o = code * 4
    local v = data:byte(o+1)*16777216 + data:byte(o+2)*65536 + data:byte(o+3)*256 + data:byte(o+4)
    if v ~= 0 then packed[code] = true end
  end
end
local WRAM = 0x06020000
local G92 = 0x06012000
local CPSA = SYM.io_cpsa
local fields = nil
local function set(name, v)
  if not fields then
    local p = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"].fields
    fields = { start=p["P1 Start"], right=p["P1 Right"], left=p["P1 Left"],
      up=p["P1 Up"], down=p["P1 Down"], a=p["P1 A"], b=p["P1 B"], c=p["P1 C"] }
  end
  local f = fields[name]; if f then f:set_value(v) end
end
local seen, miss = {}, {}
local frame = 0
log:write(string.format("m16 census char=%d end=%d (god = WRAM manipulation)\n", CHAR, ENDF)); log:flush()
emu.register_frame_done(function()
  frame = frame + 1
  local start, right, left, up, down, a, b = 0,0,0,0,0,0,0
  if frame >= 600 and frame < 616 then start = 1 end
  -- char select: CHAR 0 = default, 1 = one right tap, 2 = two right taps
  if CHAR == 1 and frame >= 900 and frame < 915 then right = 1 end
  if CHAR == 2 and ((frame >= 860 and frame < 875) or (frame >= 920 and frame < 935)) then right = 1 end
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
  if frame >= 1200 and frame % 30 == 0 then
    local base = WRAM + 0xABA5
    sh:write_u8(base, 0x50); sh:write_u8(base + 0xD1, 3)
    sh:write_u8(base + 0xD5, 0x78); sh:write_u8(base + 0xA9, 0x0F)
    for j = 0, 3 do sh:write_u8(base + 0xE7 + j, 0x99) end
    sh:write_u8(WRAM + 0xE7DA, 0x59)
  end
  if frame >= 1200 and frame % 2 == 0 then
    local objoff = (sh:read_u16(CPSA) & 0xFF) << 8
    for i = 0, 255 do
      local e = G92 + objoff + i * 8
      local x = sh:read_u16(e); local y = sh:read_u16(e + 2)
      local code = sh:read_u16(e + 4); local at = sh:read_u16(e + 6)
      if (at & 0xFF00) ~= 0xFF00 and not (y == 0x180 and at == 0 and code == 0)
         and not (x == 0 and y == 0 and code == 0 and at == 0) then
        local nx = (at & 0xFF00) ~= 0 and (((at >> 8) & 15) + 1) or 1
        local ny = (at & 0xFF00) ~= 0 and (((at >> 12) & 15) + 1) or 1
        local hf = (at >> 5) & 1; local vf = (at >> 6) & 1
        for tys = 0, ny - 1 do for txs = 0, nx - 1 do
          local tcode = code
          if (at & 0xFF00) ~= 0 then
            local cx = hf == 1 and ((code + (nx - 1 - txs)) & 0xF) or ((code + txs) & 0xF)
            local cy = vf == 1 and 0x10 * (ny - 1 - tys) or 0x10 * tys
            tcode = (code & ~0xF) + cx + cy
          end
          tcode = tcode & 0x7FFF
          seen[tcode] = (seen[tcode] or 0) + 1
          if not packed[tcode] then miss[tcode] = (miss[tcode] or 0) + 1 end
        end end
      end
    end
  end
  if frame % 600 == 0 or frame == ENDF then
    local function u32(n) return SYM[n] and sh:read_u32(SYM[n]) or -1 end
    log:write(string.format("f=%d stage=%d render=%d flip=%d spr_miss=%d spr_hit=%d cram_used=%d cram_reset=%d cram_defer=%d hud_cells=%d obj=%d dbg=%X missed=%d\n",
      frame, sh:read_u8(WRAM + 0xA4C4), u32("gfx_render_count"), u32("gfx_flip_count"),
      u32("gfx_spr_miss"), u32("gfx_spr_hit"), u32("gfx_cram_used"), u32("gfx_cram_reset"),
      u32("gfx_cram_defer"), u32("gfx_hud_cells"), u32("gfx_obj_count"), u32("dbg_bad"), u32("logic_missed_g"))); log:flush()
  end
  if frame == ENDF then
    local ns, nm = 0, 0
    for _ in pairs(seen) do ns = ns + 1 end
    local list = {}
    for c, n in pairs(miss) do nm = nm + 1; list[#list+1] = {c, n} end
    table.sort(list, function(a,b) return a[1] < b[1] end)
    log:write(string.format("CENSUS char=%d seen_codes=%d missing_codes=%d\n", CHAR, ns, nm))
    for _, e in ipairs(list) do log:write(string.format("MISS %04X %d\n", e[1], e[2])) end
    log:flush()
  end
end)

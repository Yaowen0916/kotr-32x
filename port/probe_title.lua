-- M12C title-state dump: counters + layer code census at intervals
local log = io.open(os.getenv("M12_LOG"), "w")
local ENDF = tonumber(os.getenv("M12_END") or "2400") or 2400
local frame = 0
local SYM = {}
for line in io.lines(os.getenv("M12_SYMS")) do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
local function s16(v) return v >= 0x8000 and v - 0x10000 or v end
emu.register_frame_done(function()
  frame = frame + 1
  local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
  local prog = manager.machine.devices[":maincpu"].spaces["program"]
  if frame <= 140 or frame % 20 == 0 then
    local mdpc = manager.machine.devices[":maincpu"].state["CURPC"].value
    local mpc = manager.machine.devices[":sega32x:32x_master_sh2"].state["CURPC"].value
    local spc = manager.machine.devices[":sega32x:32x_slave_sh2"].state["CURPC"].value
    log:write(string.format(
      "f=%d mdpc=%06X mpc=%08X spc=%08X COMM0=%04X COMM4=%04X DISPMODE=%04X FBCTL=%04X lframes=%d logic_on=%d render=%d flip=%d hud=%d bgmode=%d obj=%d cram=%d sprhit=%d sprmiss=%d tilemiss=%d stage=%02X s2=%d,%d s3=%d,%d cpsb18=%04X\n",
      frame, mdpc, mpc, spc, prog:read_u16(0xA15120), prog:read_u16(0xA15124),
      prog:read_u16(0xA15180), prog:read_u16(0xA1518A),
      sh:read_u32(SYM.lframes), sh:read_u32(SYM.logic_on),
      sh:read_u32(SYM.gfx_render_count), sh:read_u32(SYM.gfx_flip_count),
      sh:read_u32(SYM.gfx_hud_cells), sh:read_u32(SYM.gfx_bg_mode),
      sh:read_u32(SYM.gfx_obj_count), sh:read_u32(SYM.gfx_cram_used),
      sh:read_u32(SYM.gfx_spr_hit), sh:read_u32(SYM.gfx_spr_miss),
      sh:read_u32(SYM.gfx_tile_miss), sh:read_u8(0x06020000 + 0xA4C4),
      s16(sh:read_u16(SYM.io_cpsa + 16)), s16(sh:read_u16(SYM.io_cpsa + 18)),
      s16(sh:read_u16(SYM.io_cpsa + 20)), s16(sh:read_u16(SYM.io_cpsa + 22)),
      sh:read_u16(SYM.io_cpsb + 36)))
    log:flush()
  end
  if frame == 800 or frame == 1000 or frame == 1400 or frame == 1800 or frame == 2200 then
    -- layer census: G90 s1 0x0000, s2 0x4000, s3 0x8000, palette 0xC000; G92 obj
    local G90, G92 = 0x06004000, 0x06012000
    local function census(base, n, skip)
      local seen, nz = {}, 0
      for i = 0, n - 1 do
        local code = sh:read_u16(base + i * 4)
        local at = sh:read_u16(base + i * 4 + 2)
        if code ~= skip and code ~= 0 then
          nz = nz + 1; seen[code] = (seen[code] or 0) + 1
        end
      end
      local codes = {}
      for c in pairs(seen) do codes[#codes+1] = c end
      table.sort(codes)
      local parts = {}
      for _, c in ipairs(codes) do parts[#parts+1] = string.format("%04X:%d", c, seen[c]) end
      return nz, #codes, table.concat(parts, " ")
    end
    local n1, u1, c1 = census(G90, 0x1000, 0x8820)
    local n2, u2, c2 = census(G90 + 0x4000, 0x1000, 0x4C00)
    local n3, u3, c3 = census(G90 + 0x8000, 0x800, 0x1A00)
    log:write(string.format("CENSUS f=%d s1 nz=%d uniq=%d codes=%s\n", frame, n1, u1, c1))
    log:write(string.format("CENSUS f=%d s2 nz=%d uniq=%d codes=%s\n", frame, n2, u2, c2))
    log:write(string.format("CENSUS f=%d s3 nz=%d uniq=%d codes=%s\n", frame, n3, u3, c3))
    -- obj entries (buffer selected by io_cpsa[0] low byte <<8, as master)
    local objoff = (sh:read_u16(SYM.io_cpsa) % 256) * 256
    local parts = {}
    for i = 0, 255 do
      local x = sh:read_u16(G92 + objoff + i * 8)
      local y = sh:read_u16(G92 + objoff + i * 8 + 2)
      local code = sh:read_u16(G92 + objoff + i * 8 + 4)
      local at = sh:read_u16(G92 + objoff + i * 8 + 6)
      if not ((at >= 0xFF00) or (x == 0 and y == 0 and code == 0 and at == 0)) then
        parts[#parts+1] = string.format("i%d x=%04X y=%04X code=%04X at=%04X", i, x, y, code, at)
      end
    end
    log:write(string.format("OBJ f=%d off=%04X n=%d %s\n", frame, objoff, #parts, table.concat(parts, " | ")))
    -- palette pages nonzero
    for page = 0, 3 do
      local nz = 0
      for i = 0, 511 do if sh:read_u16(G90 + 0xC000 + page * 0x400 + i * 2) ~= 0 then nz = nz + 1 end end
      log:write(string.format("PAL f=%d page%d nz=%d\n", frame, page, nz))
    end
    log:flush()
    manager.machine.video:snapshot()
  end
end)

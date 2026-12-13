-- M15A demo-intro probe: no input, log state + snapshot periodically.
-- Env: M15_LOG, M15_SYMS, M15_END, M15_SNAP_EVERY (default 60),
--      M15_CENSUS="f1,f2,..." frames for full layer census (codes only)
local log = io.open(os.getenv("M15_LOG"), "w")
local ENDF = tonumber(os.getenv("M15_END") or "10800") or 10800
local SNAPE = tonumber(os.getenv("M15_SNAP_EVERY") or "60") or 60
local census_at = {}
for f in (os.getenv("M15_CENSUS") or ""):gmatch("%d+") do census_at[tonumber(f)] = true end
-- M15_ACCUM="start-end,start-end": accumulate obj + visible-window
-- s1/s2/s3 codes over each window (animated intro sprite poses,
-- LEVEL digits), dump union at window end. Codes only.
local accum_windows = {}
for a, b in (os.getenv("M15_ACCUM") or ""):gmatch("(%d+)-(%d+)") do
  accum_windows[#accum_windows + 1] = { tonumber(a), tonumber(b), {}, {}, {}, {} }
end
local frame = 0
local SYM = {}
for line in io.lines(os.getenv("M15_SYMS")) do
  local n, a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a, 16) end
end
local function s16(v) return v >= 0x8000 and v - 0x10000 or v end
emu.register_frame_done(function()
  frame = frame + 1
  local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
  local md = manager.machine.devices[":maincpu"].spaces["program"]
  local function u32(n) return SYM[n] and sh:read_u32(SYM[n]) or 0 end
  if frame % 60 == 0 or census_at[frame] then
    log:write(string.format(
      "f=%d stage=%02X bgmode=%d cpsb18=%04X s1=%d,%d s2=%d,%d s3=%d,%d render=%d flip=%d obj=%d sprhit=%d sprmiss=%d tilemiss=%d hudcells=%d hudmiss=%d cramused=%d cramreset=%d skipstatic=%d logicmissed=%d dbgbad=%d gfxbad=%d comm14=%04X bgapplied=%d bgswitches=%d\n",
      frame, sh:read_u8(0x06020000 + 0xA4C4), u32("gfx_bg_mode"),
      sh:read_u16(SYM.io_cpsb + 36),
      s16(sh:read_u16(SYM.io_cpsa + 12)), s16(sh:read_u16(SYM.io_cpsa + 14)),
      s16(sh:read_u16(SYM.io_cpsa + 16)), s16(sh:read_u16(SYM.io_cpsa + 18)),
      s16(sh:read_u16(SYM.io_cpsa + 20)), s16(sh:read_u16(SYM.io_cpsa + 22)),
      u32("gfx_render_count"), u32("gfx_flip_count"), u32("gfx_obj_count"),
      u32("gfx_spr_hit"), u32("gfx_spr_miss"), u32("gfx_tile_miss"),
      u32("gfx_hud_cells"), u32("gfx_hud_miss"), u32("gfx_cram_used"),
      u32("gfx_cram_reset"), u32("gfx_skip_static"),
      u32("logic_missed_g"), u32("dbg_bad"), u32("gfx_bad"),
      md:read_u16(0xA1512E), md:read_u16(0xFF913C), md:read_u32(0xFF9140)))
    log:flush()
  end
  if census_at[frame] then
    local G90, G92 = 0x06004000, 0x06012000
    local function census(name, base, n, skip)
      local seen, nz = {}, 0
      for i = 0, n - 1 do
        local code = sh:read_u16(base + i * 4)
        if code ~= skip and code ~= 0 then
          nz = nz + 1; seen[code] = (seen[code] or 0) + 1
        end
      end
      local codes = {}
      for c in pairs(seen) do codes[#codes + 1] = c end
      table.sort(codes)
      local parts = {}
      for _, c in ipairs(codes) do parts[#parts + 1] = string.format("%04X:%d", c, seen[c]) end
      log:write(string.format("CENSUS f=%d %s nz=%d uniq=%d codes=%s\n",
        frame, name, nz, #codes, table.concat(parts, " ")))
    end
    census("s1", G90, 0x1000, 0x8820)
    census("s2", G90 + 0x4000, 0x1000, 0x4C00)
    census("s3", G90 + 0x8000, 0x800, 0x1A00)
    -- visible-window cell dumps (geometry mirrors render_gfx snapshot)
    local s2x = s16(sh:read_u16(SYM.io_cpsa + 16))
    local s2y = s16(sh:read_u16(SYM.io_cpsa + 18))
    local s3x = s16(sh:read_u16(SYM.io_cpsa + 20))
    local s3y = s16(sh:read_u16(SYM.io_cpsa + 22))
    for row = 0, 27 do
      local parts = {}
      for col = 0, 47 do
        local r, c = row + 2, col + 8
        local idx = (r % 32) + c * 32 + (math.floor(r / 32) % 2) * 2048
        local code = sh:read_u16(G90 + idx * 4)
        local at = sh:read_u16(G90 + idx * 4 + 2)
        if code ~= 0x8820 then parts[#parts + 1] = string.format("%d:%04X.%02X", col, code, at % 128) end
      end
      if #parts > 0 then log:write(string.format("WIN f=%d s1 row=%d %s\n", frame, row, table.concat(parts, " "))) end
    end
    local c0 = math.floor((s2x + 64) / 16)
    local r0 = math.floor((s2y + 16) / 16)
    log:write(string.format("WIN f=%d s2 c0=%d r0=%d s3 c0=%d r0=%d\n", frame, c0, r0,
      math.floor((s3x + 64) / 32), math.floor((s3y + 16) / 32)))
    for row = 0, 14 do
      local parts = {}
      for col = 0, 24 do
        local r, c = r0 + row, c0 + col
        local idx = (r % 16) + (c % 64) * 16 + (math.floor(r / 16) % 4) * 1024
        local code = sh:read_u16(G90 + 0x4000 + idx * 4)
        local at = sh:read_u16(G90 + 0x4000 + idx * 4 + 2)
        if code ~= 0x4C00 then parts[#parts + 1] = string.format("%d:%04X.%02X", col, code, at % 128) end
      end
      if #parts > 0 then log:write(string.format("WIN f=%d s2 row=%d %s\n", frame, row, table.concat(parts, " "))) end
    end
    c0 = math.floor((s3x + 64) / 32)
    r0 = math.floor((s3y + 16) / 32)
    for row = 0, 7 do
      local parts = {}
      for col = 0, 12 do
        local r, c = r0 + row, c0 + col
        local idx = (r % 8) + (c % 64) * 8 + (math.floor(r / 8) % 8) * 512
        local code = sh:read_u16(G90 + 0x8000 + idx * 4)
        local at = sh:read_u16(G90 + 0x8000 + idx * 4 + 2)
        if code ~= 0x1A00 then parts[#parts + 1] = string.format("%d:%04X.%02X", col, code, at % 128) end
      end
      if #parts > 0 then log:write(string.format("WIN f=%d s3 row=%d %s\n", frame, row, table.concat(parts, " "))) end
    end
    local objoff = (sh:read_u16(SYM.io_cpsa) % 256) * 256
    local seen, parts = {}, {}
    for i = 0, 255 do
      local x = sh:read_u16(G92 + objoff + i * 8)
      local y = sh:read_u16(G92 + objoff + i * 8 + 2)
      local code = sh:read_u16(G92 + objoff + i * 8 + 4)
      local at = sh:read_u16(G92 + objoff + i * 8 + 6)
      if not ((at >= 0xFF00) or (x == 0 and y == 0 and code == 0 and at == 0)) then
        seen[code] = (seen[code] or 0) + 1
        parts[#parts + 1] = string.format("i%d x=%04X y=%04X code=%04X at=%04X", i, x, y, code, at)
      end
    end
    local codes = {}
    for c in pairs(seen) do codes[#codes + 1] = c end
    table.sort(codes)
    local cp = {}
    for _, c in ipairs(codes) do cp[#cp + 1] = string.format("%04X:%d", c, seen[c]) end
    log:write(string.format("CENSUS f=%d obj nz=%d uniq=%d codes=%s\n",
      frame, #parts, #codes, table.concat(cp, " ")))
    log:write(string.format("OBJ f=%d off=%04X %s\n", frame, objoff, table.concat(parts, " | ")))
    log:flush()
  end
  for _, w in ipairs(accum_windows) do
    if frame >= w[1] and frame <= w[2] then
      local G90, G92 = 0x06004000, 0x06012000
      local objoff = (sh:read_u16(SYM.io_cpsa) % 256) * 256
      for i = 0, 255 do
        local x = sh:read_u16(G92 + objoff + i * 8)
        local y = sh:read_u16(G92 + objoff + i * 8 + 2)
        local code = sh:read_u16(G92 + objoff + i * 8 + 4)
        local at = sh:read_u16(G92 + objoff + i * 8 + 6)
        if not ((at >= 0xFF00) or (x == 0 and y == 0 and code == 0 and at == 0)) then
          -- expand multi-tile sprites like blit_sprites
          local nx = (at >= 0x100) and (math.floor(at / 256) % 16) + 1 or 1
          local ny = (at >= 0x100) and (math.floor(at / 4096) % 16) + 1 or 1
          local hf = math.floor(at / 32) % 2
          local vf = math.floor(at / 64) % 2
          for tys = 0, ny - 1 do
            for txs = 0, nx - 1 do
              local tcode = code
              if at >= 0x100 then
                local cx = hf == 1 and ((code + (nx - 1 - txs)) % 16) or ((code + txs) % 16)
                local cy = vf == 1 and 16 * (ny - 1 - tys) or 16 * tys
                tcode = (code - code % 16) + cx + cy
              end
              w[3][tcode] = true
            end
          end
        end
      end
      if frame % 6 == 0 then
        for row = 0, 27 do
          for col = 0, 47 do
            local r, c = row + 2, col + 8
            local idx = (r % 32) + c * 32
            local code = sh:read_u16(G90 + idx * 4)
            if code ~= 0x8820 then w[4][code] = true end
          end
        end
        local s2x = s16(sh:read_u16(SYM.io_cpsa + 16))
        local s2y = s16(sh:read_u16(SYM.io_cpsa + 18))
        local s3x = s16(sh:read_u16(SYM.io_cpsa + 20))
        local s3y = s16(sh:read_u16(SYM.io_cpsa + 22))
        local c0 = math.floor((s2x + 64) / 16)
        local r0 = math.floor((s2y + 16) / 16)
        for row = 0, 14 do
          for col = 0, 24 do
            local r, c = r0 + row, c0 + col
            local idx = (r % 16) + (c % 64) * 16 + (math.floor(r / 16) % 4) * 1024
            local code = sh:read_u16(G90 + 0x4000 + idx * 4)
            if code ~= 0x4C00 then w[5][code] = true end
          end
        end
        c0 = math.floor((s3x + 64) / 32)
        r0 = math.floor((s3y + 16) / 32)
        for row = 0, 7 do
          for col = 0, 12 do
            local r, c = r0 + row, c0 + col
            local idx = (r % 8) + (c % 64) * 8 + (math.floor(r / 8) % 8) * 512
            local code = sh:read_u16(G90 + 0x8000 + idx * 4)
            if code ~= 0x1A00 then w[6][code] = true end
          end
        end
      end
    end
    if frame == w[2] then
      local names = { "obj", "s1", "s2", "s3" }
      for k = 3, 6 do
        local codes = {}
        for c in pairs(w[k]) do codes[#codes + 1] = c end
        table.sort(codes)
        local parts = {}
        for _, c in ipairs(codes) do parts[#parts + 1] = string.format("%04X", c) end
        log:write(string.format("ACCUM %d-%d %s n=%d codes=%s\n",
          w[1], w[2], names[k - 2], #codes, table.concat(parts, " ")))
      end
      log:flush()
    end
  end
  if SNAPE > 0 and frame % SNAPE == 0 then manager.machine.video:snapshot() end
end)

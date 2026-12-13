local log = io.open(os.getenv("M12_LOG"), "w")
local frame = 0
emu.register_frame_done(function()
  frame = frame + 1
  if frame == 800 then
    local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
    local G90 = 0x06004000
    for blk = 0, 13 do
      local nz, seen = 0, {}
      for i = 0, 0x3FF do
        local v = sh:read_u32(G90 + blk * 0x1000 + i * 4)
        if v ~= 0 then nz = nz + 1; seen[v] = true end
      end
      local uniq = 0; for _ in pairs(seen) do uniq = uniq + 1 end
      log:write(string.format("G90 blk %X000 nz=%d uniq=%d\n", blk, nz, uniq))
    end
    -- dump s3 full range entries non-1A00
    for i = 0, 0xFFF do
      local code = sh:read_u16(G90 + 0x8000 + i * 4)
      local at = sh:read_u16(G90 + 0x8000 + i * 4 + 2)
      if code ~= 0x1A00 and code ~= 0 then
        log:write(string.format("s3full idx=%04X code=%04X at=%04X\n", i, code, at))
      end
    end
    log:flush()
  end
end)

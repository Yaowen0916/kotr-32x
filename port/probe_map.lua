local log = io.open(os.getenv("M12_LOG"), "w")
local frame = 0
emu.register_frame_done(function()
  frame = frame + 1
  if frame == 800 or frame == 990 then
    local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
    local G90 = 0x06004000
    for layer, base, n in pairs({s1=G90, s2=G90+0x4000, s3=G90+0x8000}) do
      local cnt = (layer == "s3") and 0x800 or 0x1000
      for i = 0, cnt - 1 do
        local code = sh:read_u16(base + i * 4)
        local at = sh:read_u16(base + i * 4 + 2)
        if code ~= 0 then
          log:write(string.format("%d %s idx=%04X code=%04X at=%04X\n", frame, layer, i, code, at))
        end
      end
    end
    for page = 0, 3 do
      for i = 0, 511 do
        local v = sh:read_u16(G90 + 0xC000 + page * 0x400 + i * 2)
        if v ~= 0 then log:write(string.format("%d pal%d %d %04X\n", frame, page, i, v)) end
      end
    end
    log:flush()
  end
end)

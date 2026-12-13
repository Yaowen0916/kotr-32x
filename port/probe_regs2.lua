local log = io.open(os.getenv("M12_LOG"), "w")
local SYM = {}
for line in io.lines(os.getenv("M12_SYMS")) do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
local frame = 0
local fields = nil
emu.register_frame_done(function()
  frame = frame + 1
  if not fields then fields = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"].fields["P1 Start"] end
  if fields then fields:set_value((frame >= 600 and frame < 616) and 1 or 0) end
  if frame == 590 or frame == 800 or frame == 990 or frame == 1400 or frame == 2400 then
    local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
    local a, b = {}, {}
    for i = 0, 31 do
      a[#a+1] = string.format("%04X", sh:read_u16(SYM.io_cpsa + i * 2))
      b[#b+1] = string.format("%04X", sh:read_u16(SYM.io_cpsb + i * 2))
    end
    log:write(string.format("f=%d cpsa %s\nf=%d cpsb %s\n", frame, table.concat(a," "), frame, table.concat(b," ")))
    log:flush()
  end
end)

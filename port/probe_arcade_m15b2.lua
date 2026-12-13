-- M15B arcade ref 2: coin, settle, start, RIGHT taps, confirm.
local frame = 0
local fields = nil
local function get_fields()
  if not fields then
    local p = manager.machine.ioport.ports
    fields = { coin=p[":IN0"].fields["Coin 1"],
      start=p[":IN0"].fields["1 Player Start"],
      right=p[":IN1"].fields["P1 Right"],
      left=p[":IN1"].fields["P1 Left"],
      b1=p[":IN1"].fields["P1 Button 1"] }
  end
  return fields
end
local snaps = {}
for _,f in ipairs({840,1020,1140,1260,1380,1500,1620,1800,2100}) do snaps[f]=true end
emu.register_frame_done(function()
  frame = frame + 1
  local f = get_fields()
  f.coin:set_value(frame >= 600 and frame < 615 and 1 or 0)
  f.start:set_value(frame >= 900 and frame < 915 and 1 or 0)
  f.right:set_value(((frame >= 1100 and frame < 1110) or
                     (frame >= 1300 and frame < 1310)) and 1 or 0)
  f.left:set_value(0)
  f.b1:set_value(frame >= 1700 and frame < 1715 and 1 or 0)
  if snaps[frame] then manager.machine.video:snapshot() end
end)

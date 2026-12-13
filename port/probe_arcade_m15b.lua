-- M15B arcade reference: coin+start, linger on char-select (no confirm
-- until f1700), snapshots through the select window + after RIGHT.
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
for _,f in ipairs({590,660,720,780,840,900,960,1020,1080,1140,1200,
  1260,1320,1380,1440,1500,1560,1620,1680,1800,2100}) do snaps[f]=true end
emu.register_frame_done(function()
  frame = frame + 1
  local f = get_fields()
  f.coin:set_value(frame >= 600 and frame < 615 and 1 or 0)
  f.start:set_value(frame >= 660 and frame < 675 and 1 or 0)
  f.right:set_value(frame >= 1300 and frame < 1360 and 1 or 0)
  f.left:set_value(0)
  f.b1:set_value(frame >= 1700 and frame < 1730 and 1 or 0)
  if snaps[frame] then manager.machine.video:snapshot() end
end)

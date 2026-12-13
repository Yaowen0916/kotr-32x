local frame=0
emu.register_frame_done(function()
  frame=frame+1
  manager.machine.video:snapshot()
end)

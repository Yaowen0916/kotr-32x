-- M13A attract probe: no input, snapshots through title->attract demo
-- (3-knight HUD check). Env: M13_LOG, M13_SYMS, M13_END
local log = io.open(os.getenv("M13_LOG"), "w")
local ENDF = tonumber(os.getenv("M13_END") or "3600") or 3600
local frame = 0
local SYM = {}
for line in io.lines(os.getenv("M13_SYMS")) do
  local n, a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a, 16) end
end
emu.register_frame_done(function()
  frame = frame + 1
  if frame % 100 == 0 or frame == ENDF then
    local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
    local function u32(n) return SYM[n] and sh:read_u32(SYM[n]) or 0 end
    log:write(string.format(
      "frame %d render=%d displayed=%d bg_mode=%d obj=%d hud_cells=%d hud_miss=%d cram_used=%d cram_reset=%d logic_missed=%d dbg_bad=%d gfx_bad=%d\n",
      frame, u32("gfx_render_count"), u32("gfx_displayed_seq"),
      u32("gfx_bg_mode"), u32("gfx_obj_count"), u32("gfx_hud_cells"),
      u32("gfx_hud_miss"), u32("gfx_cram_used"), u32("gfx_cram_reset"),
      u32("logic_missed_g"), u32("dbg_bad"), u32("gfx_bad")))
    log:flush()
    if frame >= 600 then manager.machine.video:snapshot() end
  end
end)

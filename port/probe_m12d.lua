-- M12D probe (M12B counters/schedule + M12_OFF delayed-start for title): M10D pad schedule, or M12_BOT=god (coverage movement +
-- explicit WRAM god/maxlevel manipulation, labelled) for the Stage 1
-- Boss long run. Counters: logic/gfx/HUD/scene/PWM + MD bg/sound + Z80.
-- Env: M12_LOG, M12_SYMS, M12_BOT ("" | "god"), M12_END (frame), M12_OFF (schedule shift)
local log = io.open(os.getenv("M12_LOG"), "w")
local BOT = os.getenv("M12_BOT") or ""
local ENDF = tonumber(os.getenv("M12_END") or "4800") or 4800
local OFF = tonumber(os.getenv("M12_OFF") or "0") or 0
local frame = 0
local fields = nil
local SYM = {}
for line in io.lines(os.getenv("M12_SYMS")) do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
local WRAM = 0x06020000
local CPSA = SYM.io_cpsa
local snaps = { [30]=true, [60]=true, [90]=true, [120]=true, [180]=true,
  [300]=true, [590]=true, [720]=true, [800]=true, [1000]=true, [1100]=true,
  [990]=true, [1200]=true, [1300]=true, [1500]=true, [1700]=true,
  [1800]=true, [2000]=true, [3600]=true, [4200]=true, [4799]=true }
-- M12B sprite-every-frame check: consecutive gameplay snapshots
for f = 2400, 2439 do snaps[f] = true end
for f = 3000, 3039 do snaps[f] = true end
local seg_snap_done = false
local stage1_done = false
local function get_fields()
  if not fields then
    local p = manager.machine.ioport.ports[":ctrl1:mdpad:PAD"].fields
    fields = { start=p["P1 Start"], right=p["P1 Right"], left=p["P1 Left"],
      up=p["P1 Up"], down=p["P1 Down"], a=p["P1 A"], b=p["P1 B"], c=p["P1 C"] }
  end
  return fields
end
local function set(name, v) local f = get_fields()[name]; if f then f:set_value(v) end end
local function s16(v) return v >= 0x8000 and v - 0x10000 or v end
log:write(string.format("m12d probe bot=%s end=%d off=%d (god = WRAM state manipulation)\n",
  BOT, ENDF, OFF)); log:flush()
emu.register_frame_done(function()
  frame = frame + 1
  local start, right, left, up, down, a, b = 0, 0, 0, 0, 0, 0, 0
  if frame >= 600+OFF and frame < 616+OFF then start = 1 end
  if frame >= 900+OFF and frame < 960+OFF then right = 1 end
  if frame >= 1000+OFF and frame < 1030+OFF then a = 1 end
  if frame >= 1200+OFF then
    local g = frame - 1200 - OFF
    if BOT == "god" then
      if g % 480 >= 420 then left = 1 else right = 1 end
      if (g % 240) < 70 then up = 1 elseif (g % 240) >= 140 and (g % 240) < 210 then down = 1 end
      if g % 9 == 0 then a = 1 end
      if g % 71 == 0 then b = 1 end
    else
      if g % 500 < 420 then right = 1 end
      if g % 500 >= 200 and g % 500 < 260 then down = 1 end
      if g % 45 < 8 then a = 1 end
      if g % 180 >= 90 and g % 180 < 98 then b = 1 end
    end
  end
  set("start", start); set("right", right); set("left", left); set("up", up)
  set("down", down); set("a", a); set("b", b); set("c", 0)
  local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
  if BOT == "god" and frame >= 1200+OFF and frame % 30 == 0 then
    local base = WRAM + 0xABA5
    sh:write_u8(base, 0x50)            -- energy
    sh:write_u8(base + 0xD1, 3)        -- lives
    sh:write_u8(base + 0xD5, 0x78)     -- invincibility
    sh:write_u8(base + 0xA9, 0x0F)     -- level 16
    for j = 0, 3 do sh:write_u8(base + 0xE7 + j, 0x99) end
    sh:write_u8(WRAM + 0xE7DA, 0x59)   -- timer
  end
  local scene = sh:read_u32(SYM.gfx_scene_id)
  if BOT == "god" and scene == 1 and not seg_snap_done then
    seg_snap_done = true
    log:write(string.format("SEG1 first rendered frame=%d s2x=%d\n",
      frame, s16(sh:read_u16(CPSA + 16)))); log:flush()
    manager.machine.video:snapshot()
    snaps[frame + 600] = true; snaps[frame + 1800] = true
    snaps[frame + 3600] = true
  end
  local stage = sh:read_u8(WRAM + 0xA4C4)
  if BOT == "god" and stage == 1 and not stage1_done then
    stage1_done = true
    log:write(string.format("STAGE1_CLEAR stage 00->01 frame=%d (Scorn defeated, god bot)\n",
      frame)); log:flush()
    manager.machine.video:snapshot()
    snaps[frame + 300] = true; snaps[frame + 900] = true
  end
  if frame % 300 == 0 or snaps[frame] or frame == ENDF then
    local vals = {}
    for _, k in ipairs({"lframes","vcount","logic_missed_g","dbg_bad","gfx_bad",
                        "gfx_render_count","gfx_flip_count","gfx_obj_count",
                        "gfx_spr_hit","gfx_spr_miss","gfx_cram_used",
                        "gfx_cram_overflow","gfx_scene_ok","gfx_hud_ok",
                        "gfx_hud_cells","gfx_hud_miss","gfx_scene_id",
                        "gfx_flip_req","gfx_cram_vblk","gfx_cram_late",
                        "gfx_fen_wait","gfx_fen_timeout","gfx_flip_defer",
                        "gfx_snap_count","gfx_displayed_seq",
                        "gfx_bg_mode","gfx_tile_miss","snd_count","snd_last",
                        "snd_q_drop","pwm_trig","pwm_busy_ignore","pwm_sfx",
                        "pwm_loop_retrig","pwm_irqs","pwm_q_drop","pwm_stop"}) do
      vals[#vals+1] = string.format("%s=%X", k, sh:read_u32(SYM[k]))
    end
    local prog = manager.machine.devices[":maincpu"].spaces["program"]
    local md = string.format("rx=%d fwd=%d drop=%d oki=%d okifwd=%d okidrop=%d",
      prog:read_u32(0xFFFC00), prog:read_u32(0xFFFC04), prog:read_u32(0xFFFC08),
      prog:read_u32(0xFFFC0C), prog:read_u32(0xFFFC30), prog:read_u32(0xFFFC34))
    local comm = {}
    for i = 0, 7 do comm[#comm+1] = string.format("COMM%d=%04X", i*2, prog:read_u16(0xA15120 + i*2)) end
    local z80 = manager.machine.devices[":genesis_snd_z80"].spaces["program"]
    local vars = string.format("playing=%d bank=%d ovf=%d",
      z80:read_u8(0x1002), z80:read_u8(0x1003), z80:read_u8(0x1010))
    local bg = string.format(
      "bgmagic=%d applied=%d seg=%d switches=%d pool=%d poolmin=%d uploads=%d bgovf=%d refills=%d ops=%d cells=%d cam=%d,%d,%d,%d planeA=%d,%d,%d,%d,done%d planeB=%d,%d,%d,%d,done%d",
      prog:read_u32(0xFF9100), prog:read_u16(0xFF913C), prog:read_u16(0xFF913E),
      prog:read_u32(0xFF9140), prog:read_u16(0xFF910E), prog:read_u16(0xFF9110),
      prog:read_u32(0xFF9114), prog:read_u32(0xFF9118), prog:read_u32(0xFF911C),
      prog:read_u32(0xFF9120), prog:read_u32(0xFF9138),
      s16(prog:read_u16(0xFF9128)), s16(prog:read_u16(0xFF912A)),
      s16(prog:read_u16(0xFF912C)), s16(prog:read_u16(0xFF912E)),
      s16(prog:read_u16(0xFF9018)), s16(prog:read_u16(0xFF901A)),
      s16(prog:read_u16(0xFF901C)), s16(prog:read_u16(0xFF901E)),
      prog:read_u16(0xFF9030),
      s16(prog:read_u16(0xFF9058)), s16(prog:read_u16(0xFF905A)),
      s16(prog:read_u16(0xFF905C)), s16(prog:read_u16(0xFF905E)),
      prog:read_u16(0xFF9070))
    log:write(string.format("frame %d %s stage=%02X s2x=%d s3y=%d energy=%d | MD %s | %s | Z80 %s | %s\n",
      frame, table.concat(vals, " "), stage,
      s16(sh:read_u16(CPSA + 16)), s16(sh:read_u16(CPSA + 22)),
      sh:read_u8(WRAM + 0xABA5), md, table.concat(comm, " "), vars, bg))
    log:flush()
  end
  if snaps[frame] then manager.machine.video:snapshot() end
end)

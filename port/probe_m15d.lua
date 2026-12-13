-- M13D (from M13B probe, + visbad event log + final counters)
-- M13B crop probe: player world/screen x distribution + cropped obj
-- counts, on either the M12D baseline ROM or the M13B window-follow ROM.
-- Env: M13_LOG, M13_SYMS, M13_END, M13_BOT (god|edge), M13_SNAP (dir ok)
-- god bot = WRAM god/maxlevel manipulation (labelled, as M12D).
-- edge bot = same god refresh + deliberate long LEFT/RIGHT holds to
-- drive the player to both arcade edges during fight locks.
local log = io.open(os.getenv("M13_LOG"), "w")
local BOT = os.getenv("M13_BOT") or "edge"
local ENDF = tonumber(os.getenv("M13_END") or "7200") or 7200
local frame = 0
local fields = nil
local SYM = {}
for line in io.lines(os.getenv("M13_SYMS")) do
  local n,a = line:match("^([%w_]+)=([0-9a-fA-F]+)$")
  if n then SYM[n] = tonumber(a,16) end
end
local WRAM = 0x06020000
local G92 = 0x06012000
local CPSA = SYM.io_cpsa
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
-- stats over gameplay frames (bg_mode==1)
local st = { n=0, pxmin=1e9, pxmax=-1e9, relmin=1e9, relmax=-1e9,
  cropL=0, cropR=0, nearL=0, nearR=0, objcrop=0, objcropmax=0,
  objn=0, xomin=1e9, xomax=-1e9, visbad=0, margbad=0 }
local snaps = {}
for _,f in ipairs({590,800,1500,2100,2550,2700,3300,3450,4050,4200,4800,5400,6000,6600,7199}) do snaps[f]=true end
log:write(string.format("m13d probe bot=%s end=%d (god = WRAM state manipulation)\n", BOT, ENDF)); log:flush()
emu.register_frame_done(function()
  frame = frame + 1
  local start, right, left, up, down, a, b = 0,0,0,0,0,0,0
  if frame >= 600 and frame < 616 then start = 1 end
  if frame >= 900 and frame < 960 then right = 1 end
  if frame >= 1000 and frame < 1030 then a = 1 end
  if frame >= 1200 then
    local g = frame - 1200
    if BOT == "edge" then
      -- advance, then long edge holds alternating, attack only while advancing
      local ph = g % 2400
      if ph < 600 then right = 1; if g % 9 == 0 then a = 1 end
      elseif ph < 1200 then left = 1
      elseif ph < 1800 then right = 1  -- no attack: scroll stays locked, player reaches right edge
      else left = 1 end
      if (g % 240) < 40 then up = 1 elseif (g % 240) >= 140 and (g % 240) < 180 then down = 1 end
    else
      if g % 480 >= 420 then left = 1 else right = 1 end
      if (g % 240) < 70 then up = 1 elseif (g % 240) >= 140 and (g % 240) < 210 then down = 1 end
      if g % 9 == 0 then a = 1 end
      if g % 71 == 0 then b = 1 end
    end
  end
  set("start",start); set("right",right); set("left",left); set("up",up)
  set("down",down); set("a",a); set("b",b); set("c",0)
  local sh = manager.machine.devices[":sega32x:32x_master_sh2"].spaces["program"]
  if frame >= 1200 and frame % 30 == 0 then
    local base = WRAM + 0xABA5
    sh:write_u8(base, 0x50); sh:write_u8(base + 0xD1, 3)
    sh:write_u8(base + 0xD5, 0x78); sh:write_u8(base + 0xA9, 0x0F)
    for j = 0, 3 do sh:write_u8(base + 0xE7 + j, 0x99) end
    sh:write_u8(WRAM + 0xE7DA, 0x59)
  end
  local bgmode = SYM.gfx_bg_mode and sh:read_u32(SYM.gfx_bg_mode) or -1
  local s2x = s16(sh:read_u16(CPSA + 16))
  local pbase = WRAM + 0xAB9C
  local pact = sh:read_u8(pbase)
  local px = s16(sh:read_u16(pbase + 0x10))
  local py = s16(sh:read_u16(pbase + 0x18))
  local rel = px - s2x          -- candidate: arcade x + const
  local xo = SYM.gfx_win_xo and sh:read_u32(SYM.gfx_win_xo) or 32
  if frame >= 1200 and bgmode == 1 and pact ~= 0 then
    st.n = st.n + 1
    if px < st.pxmin then st.pxmin = px end
    if px > st.pxmax then st.pxmax = px end
    if rel < st.relmin then st.relmin = rel end
    if rel > st.relmax then st.relmax = rel end
    if xo < st.xomin then st.xomin = xo end
    if xo > st.xomax then st.xomax = xo end
    -- arcade x = rel - 64 (hypothesis, checked vs samples/obj below)
    local ax = rel - 64
    if ax < 32 then st.cropL = st.cropL + 1 end
    if ax > 351 then st.cropR = st.cropR + 1 end
    if ax < 56 then st.nearL = st.nearL + 1 end
    if ax > 327 then st.nearR = st.nearR + 1 end
    -- visibility under the actual window xo: centre must be inside,
    -- and >=24px from edges for the margin guarantee
    local sx = ax - xo
    if sx < 0 or sx >= 320 then
      st.visbad = st.visbad + 1
      if st.visbad <= 10 then
        log:write(string.format("VISBAD f=%d ax=%d xo=%d sx=%d px=%d s2x=%d stage=%d\n",
          frame, ax, xo, sx, px, s2x, sh:read_u8(WRAM + 0xA4C4))); log:flush()
      end
    end
    if sx < 24 or sx > 295 then st.margbad = st.margbad + 1 end
    -- cropped active obj entries, sampled every 10 frames (probe cost)
    local objoff = (sh:read_u16(CPSA) & 0xFF) << 8
    local crop, tot = 0, 0
    if frame % 10 == 0 then for i = 0, 255 do
      local e = G92 + objoff + i * 8
      local x = sh:read_u16(e); local y = sh:read_u16(e + 2)
      local code = sh:read_u16(e + 4); local at = sh:read_u16(e + 6)
      if (at & 0xFF00) ~= 0xFF00 and not (y == 0x180 and at == 0 and code == 0)
         and not (x == 0 and y == 0 and code == 0 and at == 0) then
        tot = tot + 1
        local oax = (x & 0x1FF) - 64
        local oy = (y & 0x1FF) - 16
        if oy >= 40 and (oax < xo or oax >= xo + 320) then crop = crop + 1 end
      end
    end
    end
    st.objcrop = st.objcrop + crop; st.objn = st.objn + tot; st.objsamp = (st.objsamp or 0) + (frame % 10 == 0 and 1 or 0)
    if crop > st.objcropmax then st.objcropmax = crop end
  end
  if frame % 300 == 0 or frame == ENDF then
    local extra = ""
    if SYM.gfx_win_xo then
      extra = string.format(" xo=%d xo_tgt=%d win_moves=%d win_edge=%d",
        sh:read_u32(SYM.gfx_win_xo), sh:read_u32(SYM.gfx_win_tgt),
        sh:read_u32(SYM.gfx_win_moves), sh:read_u32(SYM.gfx_win_edge))
    end
    log:write(string.format(
      "f=%d bg=%d stage=%d s2x=%d pact=%02X px=%d py=%d rel=%d ax=%d energy=%d lframes=%X missed=%d dbg=%X gfxbad=%X render=%d flip=%d cramlate=%d%s\n",
      frame, bgmode, sh:read_u8(WRAM + 0xA4C4), s2x, pact, px, py, rel, rel - 64,
      sh:read_u8(WRAM + 0xABA5), sh:read_u32(SYM.lframes),
      sh:read_u32(SYM.logic_missed_g), sh:read_u32(SYM.dbg_bad),
      sh:read_u32(SYM.gfx_bad), sh:read_u32(SYM.gfx_render_count),
      sh:read_u32(SYM.gfx_flip_count), sh:read_u32(SYM.gfx_cram_late), extra))
    log:flush()
  end
  if frame % 600 == 0 or frame == ENDF then
    log:write(string.format(
      "STATS n=%d px=[%d,%d] rel=[%d,%d] ax=[%d,%d] cropL=%d cropR=%d nearL(<56)=%d nearR(>327)=%d xo=[%d,%d] visbad=%d margbad=%d objcrop_avg=%.2f objcropmax=%d obj_avg=%.1f\n",
      st.n, st.pxmin, st.pxmax, st.relmin, st.relmax, st.relmin - 64, st.relmax - 64,
      st.cropL, st.cropR, st.nearL, st.nearR, st.xomin, st.xomax,
      st.visbad, st.margbad, (st.objsamp or 0) > 0 and st.objcrop / st.objsamp or 0, st.objcropmax,
      (st.objsamp or 0) > 0 and st.objn / st.objsamp or 0))
    log:flush()
  end
  if frame == ENDF then
    local function u32(n) return SYM[n] and sh:read_u32(SYM[n]) or -1 end
    log:write(string.format(
      "FINAL f=%d stage=%d render=%d flip=%d missed=%d dbg=%d gfxbad=%d cram_late=%d cram_defer=%d cram_reset=%d cram_slave=%d flip_defer=%d flip_wait_fs=%d cam_hold=%d skip_static=%d win_xo=%d win_moves=%d win_edge=%d win_snap=%d win_out=%d warn_skip=%d warn_done=%d sndqdrop=%d hud_miss=%d tile_miss=%d spr_miss=%d spr_hit=%d cram_used=%d cram_overflow=%d fen_wait=%d fen_timeout=%d cam_prepub=%d obj_count=%d hud_cells=%d\n",
      frame, sh:read_u8(WRAM + 0xA4C4), u32("gfx_render_count"), u32("gfx_flip_count"),
      u32("logic_missed_g"), u32("dbg_bad"), u32("gfx_bad"), u32("gfx_cram_late"), u32("gfx_cram_defer"),
      u32("gfx_cram_reset"), u32("gfx_cram_slave"), u32("gfx_flip_defer"), u32("gfx_flip_wait_fs"), u32("gfx_cam_hold"),
      u32("gfx_skip_static"), u32("gfx_win_xo"), u32("gfx_win_moves"),
      u32("gfx_win_edge"), u32("gfx_win_snap"), u32("gfx_win_out"),
      u32("warn_skip_frames"), u32("warn_skip_done"), u32("snd_q_drop"),
      u32("gfx_hud_miss"), u32("gfx_tile_miss"), u32("gfx_spr_miss"), u32("gfx_spr_hit"), u32("gfx_cram_used"), u32("gfx_cram_overflow"), u32("gfx_fen_wait"), u32("gfx_fen_timeout"), u32("gfx_cam_prepub"), u32("gfx_obj_count"), u32("gfx_hud_cells"))); log:flush()
  end
  if snaps[frame] then manager.machine.video:snapshot() end
end)

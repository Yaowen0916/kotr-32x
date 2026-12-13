# Known issues (Milestone 16 snapshot, 2026-12-13)

Development paused at M16 and handed over. Verified in MAME (attract /
god-bot / edge runs, strict-timing probe PASS, 59 structural checks) and
play-tested in PicoDrive; PicoDrive is stricter than MAME and found
regressions MAME missed (M13, M15), so treat MAME-only results with care.

## Open

- **Render rate / afterimages:** renderer runs ≈14–17 fps against 60 Hz
  logic; movement shows stepping/afterimage trails in PicoDrive. M16
  (one-ahead snapshot pipeline, HUD word-wise blit, sprtab cache) cut
  spr_miss 63% and raised render ≈11%, but did not eliminate stepping.
  Next lever: HUD template cache / strip merging. See
  `docs/analysis/M16_RENDER.md`.
- **Missing sprite tiles:** census union was 575 missing obj codes; 236
  packed by frequency into demo gap + third spill (cart 0xA800–0xC000).
  Remaining low-frequency/blank codes (char1 missing 453→243) need cart
  space rearrangement or SSF banking. Ranking/story/credits tiles are
  black placeholders.
- **Coverage hole:** `cpu_bad(0x1EB60)` — an untranslated entry reached
  on a timing-sensitive baseline god-bot path; needs a targeted trace.
- **Unfinished areas:** Stage 2+ graphics packs (Stage 2 tilerec exists),
  PAL timing, full 2P/3P pad verification, continue/ranking polish.
- **Sound:** 6 YM2612 channels (2 echo channels dropped by design);
  cmd09 octave-doubling alternative bundle included but sounds noisy —
  kept reversible for full-game context. Pure cartridge, no Mega-CD.
- **Build automation:** not one-command from a clean clone. Coverage
  code.json generation, MAME capture packs, and offline YM SFX rendering
  are documented in `docs/MILESTONE*.md` / `docs/analysis/` but not fully
  scripted; `port/md/icd_block.inc` (Sega MARS block) must be supplied
  from WoF_32X.

## Fixed along the way (see milestone docs)

Boot RAM-test halt (obj RAM backing), framebuffer flip semantics,
CRAM upload races and epoch-reset disappearance, camera coherence /
sliding window, HUD index-cache overlap, DEMO/character-select tile
packing, regional WARNING screen skip, OKI PWM drums/SFX, Z80 BGM
player timer assumptions.

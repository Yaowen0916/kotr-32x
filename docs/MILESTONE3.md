# Milestone 3 — Gameplay trace (MAME Lua) + translator re-run

Date: 2026-12-11. Goal: real gameplay trace to resolve the 5 remaining OVERLAPs
from Milestone 2 and discover character-select / combat / stage-1 code.
Authorized by 2026-12-11 ~22:31 ("好，跑實機遊玩紀錄").

## 1. The input-injection problem (v1–v5)

The hard-won lesson of this milestone: getting inputs into the game at all.

| Version | Method | Result |
|---|---|---|
| v1 | `emu.keypost` single taps, 50 s | 40,666,408 insns, 7,434 unique PCs, **0 new vs attract**, 0/5 OVERLAPs, 0/86 stubs |
| v2 | `emu.keypost` holds, 50 s | Byte-identical trace to v1 (same 1,040,935,821-byte file) — inputs had zero effect |
| v3 | keypost with physical key names | Never run (v1/v2 already proved keypost dead) |
| v4 | ioport `set_value` holds, 50 s | 40,666,388 insns, 7,442 unique PCs, **8 new PCs** (0x1bc2–0x1be2, the per-player credit/timer routine at 0x1baa, called from 0x1b1e; 0x1b48 is the coin edge detector reading ($2491,A5) vs ($2490,A5), `btst #3`, incrementing credits ($2450/$2451/$2452), capped at 9). **The coin registered**, but the game never reached character select. 0/5 OVERLAPs, 0/86 stubs |
| v5 | ioport `set_value` **pulses**, 60 s validation | 49,629,810 insns, 7,469 unique PCs, **1,505 new vs attract**, 8/86 stubs, 0/5 OVERLAPs |
| v5 | ioport `set_value` **pulses**, 150 s full run | 123,361,051 insns, 11,791 unique PCs, **5,079 new vs attract**, 18/86 stubs, 0/5 OVERLAPs |

- **`emu.keypost` does NOT work for this driver.** It posts to the natural
  keyboard, which the knights driver has no use for. v1 and v2 produced
  identical traces — the game never saw any input.
- **The working method is the ioport field API:**
  `manager.machine.ioport.ports[":IN0"].fields["Coin 1"]:set_value(1)`.
  Field `.value = 1` FAILS ("sol: cannot set (new_index)"); `.value` reads nil;
  `set_value()` exists and runs without error.
  Ports: `:IN0` = Coin 1, Coin 2, Service 1, 1 Player Start, Service Mode,
  2 Players Start; `:IN1` = P1/P2 joystick + Button 1/2; `:IN2` = P3 controls;
  `:DSWA/:DSWB/:DSWC` = DIP switches.
- **Why v4 (holds) stalled and v5 (pulses) worked:** the game reads input
  edges. A hold that starts while the game is in the attract demo produces no
  new edge when the title reappears, so the start press is missed. Pulses
  create a fresh edge every second, so whenever the game becomes ready, the
  next pulse registers.

### The v5 script (`mame/gameplay_v5.lua`)

- Transition phase (0–40 s): repeating 60-frame cycle — frames 0–9 coin,
  15–24 start, 30–39 attack (Button 1), 45–54 right.
- Gameplay phase (40 s onward): walk right (left 50 frames per 400-frame
  cycle), attack every 10 frames, jump (Button 2) every 75 frames, special
  (Button 1+2) every 300 frames, safety-net coin every 900 frames, start
  every 600 frames.
- **Character:** not deliberately selected. The pulses drove the game through
  coin → start → character select → stage 1; the character played was the
  game's default (or wherever the right/attack pulses landed the cursor).
  What matters is that character-select code AND stage-1 code both executed
  (5,079 new PCs), so the trace covers those systems regardless of which
  knight was chosen.

## 2. Trace results

### v5 60 s validation run
- Trace `mame/traces/gameplay60.log`: 1,273,212,822 bytes.
- 49,629,810 instructions, 7,469 unique PCs, 1,756 jump targets.
- 1,505 new PCs vs attract; 8/86 goto-targeted stubs; 0/5 OVERLAPs.
- 11.28% real-time, 537 s wall. Progress log `mame/gameplay_progress.txt`.

### v5 150 s full run
- Trace `mame/traces/gameplay150.log`: 3,171,398,179 bytes.
- **123,361,051 instructions, 11,791 unique PCs, 2,942 jump targets, 0 non-ROM PCs.**
- 12.54% real-time, ~1,200 s wall (150 emulated s).
- Headless flags (same as M2): Xvfb on :99, `-video none -sound none
  -nothrottle -seconds_to_run 150 -debug -debugscript <cmd>
  -autoboot_script <lua>`, trace `,,noloop` (noloop is critical).
- Parsed with `mame/parse_trace.py` → `work/gameplay150_exec_pcs.txt` /
  `_hot.txt` / `_disp.txt` / `_stats.txt`.

### Merged (attract + gameplay150)
- `mame/merge_exec.py work/attract work/gameplay150 work/merged`
  → `work/merged_exec_pcs.txt` / `merged_hot.txt` / `merged_disp.txt` /
  `merged_diff.txt`.
- **Merged unique PCs: 15,935** (attract 10,856 + gameplay 11,791).
- **New PCs in gameplay (not in attract): 5,079**, in 351 contiguous runs.
  - 196 of the 5,079 are inside the 38 M1 baseline gaps (>1 KB);
    4,883 are in known code regions (decoded by M1 but never executed in
    attract, or in smaller gaps).
- Largest newly-executed runs (character-select / combat / stage-1 code):
  - 0xE5C6–0xE7C2 (508 bytes), 0xD5E0–0xD7BA (474 bytes),
    0x2485A–0x249A0 (326 bytes), 0x14974–0x14AB8 (324 bytes),
    0x25BC4–0x25CFA (310 bytes), 0xC964–0xCA96 (306 bytes),
    0x64AB8–0x64BE8 (304 bytes), 0xA6BC–0xA7E2 (294 bytes),
    0xC5CC–0xC6E4 (280 bytes), 0xA3E6–0xA4FC (278 bytes),
    0xC6F2–0xC7FA (264 bytes), 0x25F0A–0x26010 (262 bytes),
    0xE498–0xE58C (244 bytes), 0x52AA–0x539A (240 bytes),
    0x242E0–0x243C0 (224 bytes), 0x3166–0x3244 (222 bytes),
    0xE8AA–0xE97A (208 bytes), 0x13436–0x134EA (180 bytes).

### The 38 M1 gaps
- **9/38 gaps contain executed code in the merged set — the same 9 attract
  already found.** Gameplay added PCs inside them but opened no new gap:
  - 0x14C2–0x1ACA: attract 41 PCs, gameplay 56 PCs
  - 0x8EE2–0x9800: attract 205, gameplay 129
  - 0xF4D0–0xFD20: attract 303, gameplay 25
  - 0x1C05A–0x1DE9A: attract 105, gameplay 105
  - 0x1EDAE–0x1F720: attract 323, gameplay 220
  - 0x1FADC–0x206A8: attract 40, gameplay 40
  - 0x27D76–0x28234: attract 62, gameplay 58
  - 0x28A2E–0x28EFE: attract 150, gameplay 186
  - 0x29386–0x2AB24: attract 3, gameplay 6
- The other 29 gaps remain pure data tables (largest: 0x3D532–0x3FFA4,
  10,866 bytes; 0x48D66–0x4B676, 10,512 bytes; 0x31296–0x32E10, 7,034 bytes).
  No executed code in either attract or gameplay.

## 3. The 5 OVERLAPs — NOT resolved by execution, resolved structurally

**0/5 executed in the 60 s validation AND in the 150 s full run.**

| PC | Decode | Alternative |
|---|---|---|
| 0x2126c | `bsr $214d8` | — |
| 0x2b0e2 | `move.w #$90, D1` | 0x2b0e0 |
| 0x2b0e4 | `ori.l #$4eb8479e, (A0)` | 0x2b0e0 |
| 0x2b0e6 | `jsr $479e.w` | 0x2b0e0 |
| 0x471da | `move.w #$80, D1` | — |

Structural analysis shows all five are **jump-table data misdecoded as
instructions**, not real code:

- Each sits immediately after a computed jump:
  - 0x2126c follows `jmp ($22,PC,D1.w)` at 0x21242.
  - 0x2b0e2/0x2b0e4/0x2b0e6 follow `jmp ($2,PC,D1.w)` at 0x2b0d2, itself
    preceded by a two-level table lookup (`move.b (A1,D0.w), D1` then
    `move.w ($6,PC,D1.w), D1` — a state-machine dispatch).
  - 0x471da follows `jmp ($2,PC,D1.w)` at 0x471c6.
- The bytes at these addresses are 16-bit jump-table entries. E.g. the
  0x2b0d8 table entries read as offsets give sane targets (0x2b448,
  0x2b4fc, 0x2b506, 0x2b296, 0x2b2b0, 0x2b31a, 0x2b168, 0x2b0ea), while
  the same bytes decoded as opcodes give the OVERLAP "instructions"
  (`andi.w #$323c`, `move.w #$90`, `ori.l #$4eb8479e`, `jsr $479e`).
- **None of the three computed jumps (0x21242, 0x2b0d2, 0x471c6) executed
  in attract OR in gameplay150, and none of their table targets executed
  either.** These are cold dispatch paths (enemy-AI state machines /
  specific move handlers) that neither attract nor 150 s of stage-1 play
  reached.
- Conclusion: these five will **never** execute as code, because they are
  data. The correct handling is to treat them as jump-table data and delete
  the misdecodes from the translation (or leave them as unreachable dead
  code — they are never dispatched to, so they are harmless but confusing).
  A later targeted trace (stages 2–7, boss fights, 2-player, game
  over/continue) could confirm by executing the dispatching jumps, but it
  cannot make the table entries themselves execute as instructions.

## 4. Stub rediscovery: 18/86

18 of the 86 goto-targeted M2 stubs are now confirmed as real code
(executed in gameplay150; 8/86 in the 60 s validation):

```
0x1a66  0x1ac2  (coin/credit handling)
0x107bc
0x13a40 0x13a6c 0x13aaa 0x13b66 0x13ca0 0x13cd2  (character-select / stage-intro region)
0x14f2e 0x14fb2
0x1aee8
0x28a76 0x28d56 0x2915e  (combat / enemy code)
0x59a66 0x5a87e 0x63c34  (stage-1 / later code)
```

68/86 stubs remain undiscovered — they need later stages, different
characters, 2-player, boss fights, or game-over/continue paths.

## 5. Translator re-run (merged exec_pcs)

`mame/rerun_translator.sh work/merged_exec_pcs.txt work/merged_hot.txt
work/merged_disp.txt 1000` (M2 outputs preserved first as
`work/prog_exec_m2.c`, `work/code_pcs_exec_m2.txt`, `work/gen_exec_m2/`).

### Single-file mode — SUCCESS
- Discovered 15,445 new insns from 370 seeds; executed PCs 15,935, added
  10,505, removed overlapping 25.
- Pointer tables: 5,194 candidate targets → 2,303 insns. Jump tables:
  +1,477 / +670 / +201 / +74 targets.
- **insns 54,599, labels 16,383, dispatch 14,665.**
- `work/prog_exec.c`: 6,631,845 bytes / 85,281 lines.
- **gcc `-DHOST -fsyntax-only`: rc=0, errors=0.**
- OVERLAP remains 5 (the same sites, §3).
- PC-set diff vs baseline (53,992): **new 3,239, removed 2,632** → 54,599.
- vs M2 (55,363): **−764**. M3-vs-M2: **+409 newly translated, −1,173
  dropped.** The dropped 1,173 are misdecodes that the additional gameplay
  execution evidence let `force_decode` remove (an executed PC falling
  inside a decoded instruction proves that decode wrong). The translation
  got smaller AND more accurate.

### Split mode — FAILED at RMIN=500, FIXED at RMIN=700
- First run (script default RMIN=500): **REGIONS 280 (>=256, increase RMIN)**
  → `AssertionError` at `x68w_kotr.py:921` (`assert len(regs) < 256`; the
  region index is a u8). The merged data has more code regions than the
  attract-only data (M2: 237 regions at RMIN=500). The script's "split:
  all files syntax OK" after the crash was vacuous (gen_exec had only the
  partial p00–p15 written before the assert).
- Re-ran split manually with **RMIN=700** (log
  `work/run_exec_split_m3_rmin700.log`; failed RMIN=500 log saved as
  `work/run_exec_split_m3_rmin500_fail.log`):
  **regions 253, files 16, entries 14,254; insns 54,599, labels 16,461,
  dispatch 14,665.**
- `work/gen_exec/` now has 18 files: `hot.c`, `p00.c`–`p15.c`,
  `regions.txt`, `run.c`.
- **gcc `-DHOST -fsyntax-only` on all 18 files: all syntax OK.**
- Note: split mode has 16,461 labels vs single-file's 16,383 (+78,
  region-boundary labels); instruction count identical (54,599).
- **Action for the next re-run: `rerun_translator.sh` hardcodes RMIN=500;
  with merged exec data it must be raised (700 worked; re-check if the
  exec set grows again).**

## 6. Updated hot / dispatch profile

Merged hot PCs (HOTMIN=1000): **2,606** (M2: 1,884, +722).
Hot regions 1, hot insns 2,885. Hot hash: 853 entries, 2048 slots.

Top merged hot (attract + gameplay counts summed):

| PC | Count | Note |
|---|---|---|
| 0xDA8–0xDC4 | ~14.4M each | Main loop — still the hottest, and the IDLE_PC candidate |
| 0xDCA–0xDD2 | ~954K each | Main-loop continuation |
| 0x84E–0x85C | 294,912 each | Same count in the 50 s v4 and 60 s v5 runs — a fixed-iteration boot-time routine, not per-frame |

Gameplay-only hot (in gameplay150_hot, not attract_hot; HOTMIN=1000):
**260 PCs.** Top: 0x923C/0x9242/0x9250/0x9254 (7,840 each),
0x99F2/0x99F4 (7,680 each), 0x64AA2/0x64AA4/0x64AA8/0x64AAC (4,928 each).
These are stage-1/combat routines that are hot during real play but silent
in attract mode — the first gameplay-specific hot set.

## 7. Files produced / changed

- `mame/gameplay_v5.lua` — the pulse-based input driver (current, working).
- `mame/trace_gameplay60.cmd`, `mame/trace_gameplay150.cmd` — trace commands.
- `mame/traces/gameplay60.log` (1,273,212,822 bytes), `mame/traces/gameplay150.log`
  (3,171,398,179 bytes) — raw traces.
- `mame/gameplay_progress.txt` — frame log of the 150 s run (last: frame 8400,
  sec 140.9).
- `work/gameplay60_exec_pcs.txt` / `_hot.txt` / `_disp.txt` / `_stats.txt`
  (validation run).
- `work/gameplay150_exec_pcs.txt` / `_hot.txt` / `_disp.txt` / `_stats.txt`
  (full run).
- `work/merged_exec_pcs.txt` / `merged_hot.txt` / `merged_disp.txt` /
  `merged_diff.txt` (attract + gameplay150 union).
- `work/prog_exec.c` — **M3 translation** (6,631,845 bytes / 85,281 lines).
  M2 preserved as `work/prog_exec_m2.c` (6,708,760 bytes / 86,162 lines),
  `work/code_pcs_exec_m2.txt`, `work/gen_exec_m2/`.
- `work/gen_exec/` — M3 split output, RMIN=700 (18 files, all syntax OK).
- `work/run_exec.log`, `work/run_exec_split_m3_rmin700.log`,
  `work/run_exec_split_m3_rmin500_fail.log`, `work/syntax_exec_m3.log`.
- `mame/merge_exec.py` — unchanged (prefix-based CLI:
  `merge_exec.py <attract_prefix> <gameplay_prefix> <merged_prefix>`).
- Unchanged: `~/workspace/user/files/knights.zip`,
  `~/workspace/rusty-port/WoF_32X/`.
  **knights.zip SHA-1 verified at end: `06fa095f6098ea1cc3976c4da96d1d2453366b99`**
  (identical to Milestone 1/2).

## 8. Next steps

1. **OVERLAP cleanup (small):** delete the 5 jump-table-data misdecodes
   (0x2126c, 0x2b0e2, 0x2b0e4, 0x2b0e6, 0x471da) from the translation, or
   mark the three table regions as data in the translator so they are never
   decoded as instructions. Do not wait for execution evidence — it will
   never come, because they are data.
2. **More coverage (optional, before freezing the code set):** a longer /
   varied gameplay trace — different character (explicit character-select
   navigation in the Lua), 2-player, stages 2–7, boss fights, game
   over/continue — to discover the remaining 68/86 stubs and the cold
   dispatch paths (0x21242, 0x2b0d2, 0x471c6). The v5 pulse pattern is the
   proven input method; extend it with deliberate character-select moves
   and stage progression.
3. **Sound:** YM2151→YM2612 route (DynastyWars-style) vs CD (MANA used CD
   even for Dynasty Wars 1 — BGM as CD tracks, SFX via YM2612 — for
   fidelity and dev time). Decision still open. Z80 program is `kr_09.11a`
   ("Version 4"); samples `kr_18.11c`/`kr_19.12c`.
4. **Graphics:** assemble `gfx.bin` from `kr-1m`…`kr-8m` (de-interleave
   order to re-derive), then `meta/bg` + `meta/use` for kotr's 7 stages.
5. **Runtime/boot:** CPS-B-21 video layer, input, and `IDLE_PC` — main loop
   0xDA8–0xDC4 remains the candidate (hottest in both attract and
   gameplay, ~14.4M merged executions).
6. **SH-2 toolchain:** `sh-elf-*` / `m68k-elf-*` (WoF's Docker image);
   host gcc only so far.
7. **Translator maintenance:** `rerun_translator.sh` hardcodes RMIN=500;
   raise it (700 worked for the merged set) or make it adaptive, before
   the next re-run with a larger exec set.
8. **Open from M1 (unchanged):** 4 scaled-index instructions — real 68000
   ignores scale bits, translator emits the scale multiply; verify against
   MAME behaviour.

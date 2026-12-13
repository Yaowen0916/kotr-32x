# Knights of the Round 32X — Milestone 2: MAME execution traces (exec_pcs)

Date: 2026-12-11 (Taipei). Base framework: MANA's WoF_32X (V3.34, commit `a351c29`).
ROM:'s own `~/workspace/user/files/knights.zip` (MAME "knights" parent set,
World 911127, merged). Work dir: `~/workspace/rusty-port/kotr-32x/`.
Milestone 1 left three open items that this milestone closes (partly): the 11
`OVERLAP` sites, the 38 gaps >1 KB, and the missing hot/dispatch profile. All of
them needed real execution data — this milestone captures it from MAME.

## Verdict

**MAME ran kotr and produced a real execution trace; the translator re-run
incorporates it and still compiles cleanly.** 90 emulated seconds (boot + title
+ attract demo) yielded 73,021,405 traced instructions and 10,856 unique PCs.
6 of the 11 OVERLAP sites are resolved by execution evidence; 2,070 executed
PCs were not in the static translation (computed-jump-only code, including code
hiding in 9 of the 38 gaps); a hot profile now exists (1,884 hot PCs,
HOTMIN=1000). Single-file C: 55,363 instructions, gcc syntax 0 errors. Split
build: 237 regions, all 18 files 0 errors. 5 OVERLAPs remain — they need real
gameplay (coin/start/character select), which attract mode never reaches.

## 1. MAME setup

MAME was not installed. `apt-get install mame` (Ubuntu noble/universe) gives
**0.264+dfsg.1-1**; the binary is `/usr/games/mame` (412 MB) — `/usr/games` is
not in the default PATH, which is why the first `which mame` failed even though
the install had succeeded. `mame -version` → `0.264 (unknown)`.

**Blocker 1 — missing PLD.** MAME 0.264's `knights` driver requires
`ioc1.ic7` (260 bytes, CRC `a399772d`, SHA1
`55471189db573dd61e3087d12c55564291672c77`), a board PLD dump that is absent
from's set (all 24 other files match MAME's checksums exactly). MAME
refused to run: `Fatal error: Required files are missing, the machine cannot
be run.` Workaround: a 260-byte **zero placeholder** at
`mame/roms_extra/knights/ioc1.ic7` (SHA1
`f8c4f6058b251325bd0b2ac674c91b98a2a206dc`, intentionally NOT the real PLD),
on a second rompath entry so's `knights.zip` stays untouched. MAME warns
`ioc1.ic7 WRONG CHECKSUMS` but runs. The PLD is board glue logic that MAME
does not simulate, so its contents cannot affect 68000 execution or the trace.
The placeholder is documented in `mame/run_trace.sh`; it is not part of the
game and must not be mistaken for a ROM dump.

**ROM handling.** `mame/roms/knights.zip` is a byte copy of's file (SHA-1
verified identical, `06fa095f6098ea1cc3976c4da96d1d2453366b99`). `knights.zip`
itself was not modified.

**Headless run.** No DISPLAY in the VM, so `run_trace.sh` starts Xvfb on :99
(the debugger window may need one). Invocation:
`mame knights -rompath <roms>;<roms_extra> -video none -sound none -nothrottle
-seconds_to_run <N> -debug -debugscript <cmd>`. No audio device in the VM;
irrelevant for tracing.

**Trace command (critical detail).** Both debug scripts use
`trace <file>,,noloop`. MAME's `trace` by default detects loops and condenses
them to a single line — `noloop` disables that, so every executed instruction
is logged and the hot counts are accurate. Format per line: `000606: nop`
(PC, colon, disassembly — no opcode-bytes column).

**Speed.** Trace I/O is the bottleneck: ~12–13% of real time (≈100k trace
lines/sec). The 90 s attract run took ~704 s wall time.

## 2. Trace capture

| run | emulated | traced insns | unique PCs | jump targets | file |
|---|---|---|---|---|---|
| smoke | 5 s | 4,685,280 | 875 (all ROM) | 166 | `mame/traces/smoke.log` (111 MB) |
| attract | 90 s (89 s reported) | 73,021,405 | **10,856** (all ROM, 0 non-ROM) | 2,714 | `mame/traces/attract.log` (1.87 GB, 73,037,164 lines) |

The attract run covers boot → Capcom logo → title screen → attract demo
(stage 1 demo) → back to title. It exercises the boot/init code, the title
and menu code, and the stage engine in demo mode. It does **not** cover
character select, player-controlled play, stages 2–7, most moves, or endings.

**Parser.** `mame/parse_trace.py` (streaming, no regex in the hot loop; ~1.5M
lines/sec) outputs WoF-compatible files: `exec_pcs.txt` (`PC flag`, flag 1 =
ever entered via a non-fall-through/jump), `hot.txt` (`PC count`),
`disp.txt` (`PC count` of jump-target entries), `stats.txt`. Instruction
length comes from the kotr disassembler cache for ROM PCs (the trace has no
byte column); non-ROM PCs never occurred, so the length-2 fallback was unused.

## 3. Coverage vs the Milestone 1 translation

| measure | value |
|---|---|
| baseline PCs executed in attract mode | 8,786 / 53,992 (**16.3%**) |
| executed PCs **not** in baseline | **2,070** (in 130 contiguous runs) |
| of the 38 gaps >1 KB, gaps containing executed code | **9 / 38** |
| executed PCs in the 5 s smoke not in baseline | 161 |

The 2,070 new PCs are code the static discovery missed — mostly reached via
the `lea ($6,PC),A4; bra` trampoline idiom and computed jumps with no
pointer-table entry. Largest new-code runs: 0x6AA–0x7FC (340 B, boot/init),
0xFB40–0xFCA8 (362 B), 0xF762–0xF8B2 (338 B), 0xF820–0xF96E (336 B),
0x1D068–0x1D136 (208 B), 0x9010–0x90DA (204 B). The 9 gaps that turned out to
contain real code (not just data tables): 0x14C2–0x1ACA, 0x8EE2–0x9800,
0xF4D0–0xFD20, 0x1C05A–0x1DE9A, 0x1EDAE–0x1F720, 0x1FADC–0x206A8,
0x27D76–0x28234, 0x28A2E–0x28EFE, 0x29386–0x2AB24. The other 29 gaps had no
executed PC in attract mode — still most likely data, but unproven until
gameplay traces exist.

## 4. OVERLAP resolution: 6 of 11

The 11 Milestone 1 OVERLAPs are interior bytes of one decoded instruction that
are also the start of another decoded instruction. Execution decides which is
real: the executed side is code, the other side is a mis-decode.

| address | executed? | alternative | verdict |
|---|---|---|---|
| `0x104c` | **yes** | `0x104a` not executed | **resolved** — `0x104c` is real; `0x104a` (and `0x104e`, interior to `0x104c`'s insn) deleted |
| `0x104e` | no | — | **resolved** (as interior of `0x104c`'s instruction) |
| `0x2ab0` | **yes** | `0x2aae` not executed | **resolved** — `0x2ab0` is real; `0x2aae` (and `0x2ab2`, interior) deleted |
| `0x2ab2` | no | — | **resolved** (as interior of `0x2ab0`'s instruction) |
| `0x4e94` | **yes** | `0x4e92` not executed | **resolved** — `0x4e94` is real |
| `0x30476` | **yes** | `0x30472` not executed | **resolved** — `0x30476` is real |
| `0x2126c` | no | `0x21268` not executed | **unresolved** — `bsr $214d8`; needs gameplay |
| `0x2b0e2` | no | `0x2b0e0` not executed | **unresolved** — `move.w #$90, D1`; needs gameplay |
| `0x2b0e4` | no | `0x2b0e0` not executed | **unresolved** — `ori.l #$4eb8479e, (A0)`; needs gameplay |
| `0x2b0e6` | no | `0x2b0e0` not executed | **unresolved** — `jsr $479e.w`; needs gameplay |
| `0x471da` | no | `0x471d8`/`0x471d4` not executed | **unresolved** — `move.w #$80, D1`; needs gameplay |

The remaining 5 are all in game logic that attract mode never executes (the
0x2B0E0 cluster is the `andi.w` / `move.w` / `ori.l` / `jsr` four-way
ambiguity from M1). They can only be resolved by a trace that plays the game:
insert coin, start, character select, stage 1 combat. See §7.

## 5. Hot / dispatch profile

From `work/attract_hot.txt` (10,856 PCs with counts; total 73,021,405):

| threshold | PCs |
|---|---|
| count ≥ 100 | 3,469 |
| count ≥ 1,000 | **1,884** (= `work/hotset_kotr.txt`, HOTMIN=1000) |
| count ≥ 5,000 | 704 |
| count ≥ 10,000 | 252 |
| count ≥ 20,000 | 169 |
| count ≥ 50,000 | 92 |
| count ≥ 100,000 | 63 |
| count ≥ 1,000,000 | 8 |

The hottest code is the main loop at 0xDA8–0xDC4 (~5.58M executions each in
90 s — the VBlank/main-loop wait), then 0xDCA–0xDF8 (371,803 each). The split
build puts the hot code in one region: `r_000 0007A2 06844E hot` (2,080 hot
instructions after HOTGAP=6 filling). `work/attract_disp.txt` has 2,714
jump-target entries (DISPW/HASHW weights for the split hash dispatch).

## 6. Translator re-run with exec_pcs

`mame/rerun_translator.sh <exec_pcs> <hot> <disp> [hotmin]` (now with
absolute paths and `RMIN=500`; see §6.1) re-runs single-file and SPLIT mode
with `EXECPCS`, `EXTRASEEDS=work/extra_seeds_all2.txt`,
`HOTLIST/HOTMIN=1000`, `NESTW/NESTMIN=20000`, `DISPW/HASHW`:

```
discovered 15445 new insns from 370 seeds
executed pcs: 10856, added 6428, removed overlapping 19
pointer tables: 5206 candidate targets, discovered 2507 insns
jump tables: +1325 / +735 / +270 / +87 targets → 13176 / 12047 / 4978 / 801 insns
OVERLAP 5: 2126c 2b0e2 2b0e4 2b0e6 471da
insns 55363  labels 16616  dispatch 14637        (single-file)
hot regions 1, hot insns 2080
insns 55363  labels 16673  dispatch 14637        (split)
```

| item | baseline (M1) | exec re-run | delta |
|---|---|---|---|
| instructions | 53,992 | **55,363** | +1,371 net |
| new PCs (in exec, not baseline) | — | 3,073 | — |
| removed PCs (in baseline, not exec) | — | 1,702 | — |
| labels / dispatch | 15,744 / 13,421 | 16,616 / 14,637 | +872 / +1,216 |
| OVERLAP | 11 | **5** | −6 |
| `prog_exec.c` | — | 6,708,760 bytes, 86,162 lines | — |
| host gcc `-DHOST -fsyntax-only` (single-file) | 0 errors | **0 errors** | — |
| SPLIT mode | 195 regions, 17 files | **237 regions, 18 files** (`hot.c` + `p00.c`–`p15.c` + `run.c`) | — |
| SPLIT gcc syntax check | 0 errors | **0 errors, all 18 files** | — |

Note on the 1,702 "removed" PCs: most are mis-decodes that overlap executed
code (deleted by `force_decode`), but some are real instructions whose seeds
`discover_safe` rejected after `force_decode` changed `interior()` — the
discovery is order-dependent and `code0.json`'s `code` is empty, so the code
set is rebuilt from seeds on every run. See §6.2 for the consequence (stub
labels) and the caveat in §7.

### 6.1 Translator fixes (`tools/x68w_kotr.py`)

Four fixes were needed to make the exec_pcs re-run work at all. All are in
the kotr translator only; WoF_32X was not touched.

1. **`force_decode` skipped PCs already in code.** It had
   `if pc in code: continue`, so for the 4 executed OVERLAP addresses (which
   were already decoded) it never deleted the overlapping alternative decode
   — the OVERLAP count stayed 11. Now it still purges overlaps when the
   executed PC is already decoded (using `code[pc][0]` for its length). This
   alone resolved 6 OVERLAPs (4 executed + 2 interior to them) and raised
   `removed overlapping` from 13 to 19.
2. **Stub labels (single-file mode).** `force_decode`'s deletions left 86
   `goto L_XXXXXX` referencing branch targets that are no longer in the code
   set → 86 `label used but not defined` errors. The translator now emits a
   stub for every label not in code:
   `L_XXXXXX: pc = 0xXXXXXX; goto dispatch;` (676 stubs total; 86 are actually
   goto-targeted, the other 590 are dispatch-only entries never referenced by
   a goto). Reaching a stub at runtime falls through dispatch to `cpu_bad()`
   — a safe trap, not a silent wrong jump.
3. **Split-mode `rep()` KeyError.** A `goto` to a stub target (a PC in no
   region) crashed the split writer with `KeyError: 6758` at `entries[rof[a]]`.
   Now `rep()` only adds the target to a region's entries `if a in rof`, and
   otherwise just returns the PC to `cpu_run` (whose dispatch sends it to
   `bad`).
4. **Region-count overflow.** With the exec data, the default `RMIN=300`
   produced **298 regions**, over the 256 limit (`assert len(regs) < 256`,
   region index is a u8 in `creg`). `RMIN=500` gives 237 regions.
   `rerun_translator.sh` now passes `RMIN=500`, and the translator prints
   `REGIONS N (>=256, increase RMIN)` before asserting.

### 6.2 WoF-compatible meta/xlat output

The attract-derived files are in WoF's `meta/xlat` shape, so a future build
can consume them the way WoF's build consumes its own:

- `work/attract_exec_pcs.txt` — 10,856 lines, `PC flag` (flag 1 = jump target)
- `work/attract_hot.txt` — 10,856 lines, `PC count` (NESTW weights)
- `work/attract_disp.txt` — 2,714 lines, `PC count` (DISPW/HASHW weights)
- `work/hotset_kotr.txt` — 1,884 lines, hot PCs (count ≥ 1000)
- `work/regions_exec.txt` — 237 lines, `r_NNN START END hot|cold` (copy of
  `work/gen_exec/regions.txt`)

## 7. Known gaps / next steps

1. **Gameplay trace (the remaining 5 OVERLAPs + more code).** Attract mode
   covers only 16.3% of the translated code. The next trace should inject
   inputs — MAME Lua `emu.keypost` (coin on key 5, P1 start on key 1, then
   direction/buttons for character select and stage 1) — and run ~120–180 s
   through character select and the start of stage 1. That should resolve
   0x2126c / 0x2b0e2 / 0x2b0e4 / 0x2b0e6 / 0x471da and discover the
   character-select, combat, and stage-1 code. Timing is blind (no screen in
   the VM), so verify by comparing the new exec_pcs against the attract set
   rather than by watching. Merge the new trace with the attract exec_pcs and
   re-run.
2. **The 86 goto-targeted stubs.** They are branch targets never decoded in
   the exec run (mostly real instructions whose seeds were rejected after
   `force_decode` changed `interior()`). They are dead in attract mode, but if
   gameplay reaches one the port will hit `cpu_bad` instead of the real code.
   The gameplay trace in (1) should discover most of them as real
   instructions; if any remain, a "rediscover branch targets" pass
   (`discover_safe` seeded from the branch targets of the current code) would
   be the principled fix.
3. **Sound.** Unchanged from M1: kotr is YM2151 + OKI6295 (Z80 program
   `kr_09.11a`, samples `kr_18.11c`/`kr_19.12c`). Follow the DynastyWars_32X
   YM2151→YM2612 route, not WoF's QSound route.
4. **Graphics.** Unchanged from M1: assemble `gfx.bin` from `kr-1m`…`kr-8m`
   (de-interleave order to re-derive), then `meta/bg` + `meta/use` for kotr's
   7 stages.
5. **Runtime / boot.** Unchanged from M1: CPS-B-21 video layer, input,
   `IDLE_PC` still `0xFFFFFF` (not yet identified). The hottest loop
   (0xDA8–0xDC4, ~5.58M/90 s) is a candidate idle/wait site — verify whether
   it is the VBlank wait before using it as `IDLE_PC`.
6. **SH-2 toolchain.** Unchanged from M1: needs `sh-elf-*` / `m68k-elf-*`
   (WoF's Docker image); host gcc only so far.
7. **Scaled-index semantics (open, from M1).** The 4 `(d,An,Dn.size*scale)`
   instructions: real 68000 ignores the scale bits; the translator emits the
   scale multiply. Verify against MAME behaviour before trusting them.

## Files

```
kotr-32x/
  MILESTONE2.md                  this report
  MILESTONE1.md                  milestone 1 (53,992 insns, static only)
  tools/
    x68w_kotr.py                 kotr translator (4 fixes in §6.1)
    bogus.txt                    40e8a (unchanged)
  mame/
    roms/knights.zip             copy of's file (SHA-1 verified)
    roms_extra/knights/ioc1.ic7 260-byte zero placeholder (NOT a ROM dump)
    traces/smoke.log             5 s trace (111 MB, 4,685,280 insns)
    traces/attract.log           90 s trace (1.87 GB, 73,037,164 lines)
    trace_smoke.cmd              trace <file>,,noloop (5 s)
    trace_attract.cmd            trace <file>,,noloop (90 s)
    run_trace.sh                 MAME headless wrapper (Xvfb, rompaths)
    parse_trace.py               trace → exec_pcs/hot/disp (WoF format)
    rerun_translator.sh          translator re-run + PC diff + gcc checks
  work/
    attract_exec_pcs.txt         10,856 lines (PC flag)
    attract_hot.txt              10,856 lines (PC count)
    attract_disp.txt             2,714 lines (PC count)
    attract_stats.txt            trace summary
    hotset_kotr.txt              1,884 hot PCs (count ≥ 1000)
    regions_exec.txt             237 regions (1 hot + 236 cold)
    prog_exec.c                  single-file C, 6,708,760 bytes, 86,162 lines
    gen_exec/                    SPLIT output: hot.c, p00.c–p15.c, run.c,
                                 regions.txt (237 regions)
    code_pcs_exec.txt            55,363 PCs in the exec re-run
    run_exec.log  run_exec_split.log  syntax_exec.log   re-run logs
    smoke_exec_pcs.txt  smoke_hot.txt  smoke_stats.txt  smoke-trace outputs
```

`~/workspace/rusty-port/WoF_32X/` and `~/workspace/user/files/knights.zip` were
not modified. No ROM or derived game code was uploaded, shared or published.
The only fabricated file is the 260-byte zero `ioc1.ic7` placeholder, which
sits outside the user's ROM set and is not game data.

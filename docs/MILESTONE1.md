# Knights of the Round 32X — Milestone 1: 68000 → C translation

Date: 2026-12-11 (Taipei). Base framework: MANA's WoF_32X (V3.34, commit `a351c29`).
ROM:'s own `~/workspace/user/files/knights.zip` (MAME "knights" parent set,
World 911127, merged). Work dir: `~/workspace/rusty-port/kotr-32x/`.
The WoF_32X clone was NOT modified; a kotr-adapted copy of its translator lives in
`kotr-32x/tools/`. No sound steps, no Docker build in this milestone.

## Verdict

**The translator runs on kotr code and produces compilable C.**
53,992 instructions translated, 0 errors, 0 `goto bad` sites. Host gcc compiles the
generated C cleanly (syntax 0 errors, -O2 object 5.7 MB). The split build the real
pipeline uses (16 region files + run.c) also compiles cleanly, all 17 files.

## 1. kotr program ROM assembly

MAME "knights" is a merged set; the World (parent) files are the top-level ones.
By analogy with WoF's `rom.py` (`swap(tk2j_23c.8f) + swap(tk2j_22c.7f)`), the kotr
program ROM is the two "22/23" files at board locations 7f/8f:

```
prg.bin (1,048,576 bytes) = byteswap(kr_23e.8f) + byteswap(kr_22.7f)
```

Six candidate assemblies were tried (swap/interleave/plain, both orders). Only
`swap(23e)+swap(22)` gives a sane vector table — the same order WoF uses:

| vector | value | meaning |
|---|---|---|
| 0 | `00FF81D6` | initial SSP (top of CPS1 work RAM) |
| 1 | `000005FE` | reset PC |
| 2–11 | `00000400`–`0000047E` | bus/address/illegal/etc handlers, clean ascending |
| 24–31 | `0000048C` (×6), `00000B24` | IRQ handlers |
| 32–39 | `00000E76`–`00000F38` | trap handlers, clean ascending |

Vectors 12–23 and 48–63 are uninitialised (garbage) — normal for CPS1.
Disassembly from the reset PC is clean CPS1 code (`move.b #$80, $800030.l`,
CPS-A register writes, `lea ($6,PC), A4; bra $974` trampolines).

Full ROM layout (confirmed, not just assumed):

| files | size | role |
|---|---|---|
| `kr_23e.8f`, `kr_22.7f` | 2 × 512 KB | 68000 program → `prg.bin` (1 MB) |
| `kr-1m.4a` … `kr-8m.9a` | 8 × 512 KB | graphics (4 MB) — not used yet |
| `kr_09.11a` | 64 KB | Z80 sound program (starts `F3 ED56 C36A00` = DI, IM 1, JP $006A, then ASCII "Version 4") |
| `kr_18.11c`, `kr_19.12c` | 2 × 128 KB | OKI6295 samples |
| `buf1 ioa1 prg1 rom1 sou1 iob1.12d c632.ic1 bprg1.11d kr63b.1a` | 279 B each | board PLDs — not needed |

Script: `work/assemble_prg.py`. Output: `work/prg.bin`.

## 2. Translator adaptation (`tools/x68w_kotr.py`)

Copy of WoF's `x68/x68w.py` (+ `m68k.py`, `dasmlib.c`, Musashi sources) with:

**WoF-specific hacks removed** (they would corrupt kotr code at the same addresses):
- `IDLE_PC = 0x746` → `0xFFFFFF` (disabled; kotr's idle loop not yet identified)
- forced labels `{0x708, 0x786, 0x72B2, 0x72D8}` removed (QSound RAM-test skip)
- `insn_lines` special cases for 0x708 / 0x72B2 / 0x786 removed
- code-address range widened `0x70000` → `0x100000` (full 1 MB program ROM)

**kotr fixes added** (all verified by re-running; each was an `ERR` before, gone after):
- `movem` to an absolute address (`movem.l D0-D7/A0-A7, $ff800c.l`, the crash
  handler's register save — 2 sites). WoF's direction test only recognised
  parenthesised EAs.
- Scaled-index EA `(d,An,Dn.size*1/2/4/8)` and `(d,PC,Dn.size*scale)` — 4 sites.
- `negx` (negate with extend; Z sticky, V if operand is most-negative and X=0) — 9 sites.
- `addx` / `subx` (add/sub with extend; Z sticky; carry via X, computed in
  `uint64_t`) — 1 site, but it is the inner step of a 64-bit divide loop at
  0x38D0 (`add.l D3,D3; addx.l D0,D0; cmp.l D2,D0; bcs; sub.l D2,D0; dbra`),
  so it is load-bearing, not cosmetic.
- `btst`-family guard: an immediate tested operand (`btst D5, #$0`) is invalid
  68000; it now raises instead of emitting `u32 ea = None;` (a Python None
  leaked into the C once before this guard).
- Flag liveness (`fx()`): `negx`/`addx`/`subx` read X (and Z, sticky) and define
  all flags.

**A5 handling transfers unchanged.** kotr sets A5 the same way WoF does:
`lea $8000.w, A5` (VBlank handler, 0xB24) → A5 = 0xFFFF8000 (0xFF8000 after the
24-bit mask). The translator's `A5C(0xFFFF8000+d)` form is therefore correct for
kotr. 3,309 `A5C(` uses in the generated C.

## 3. Discovery: seeds, pointer tables, jump tables

No `exec_pcs.txt` exists for kotr (that needs a MAME execution trace — see §6).
Discovery is purely static:

- **Seed set (370):** the 21 valid exception vectors from the vector table
  (reset 0x5FE, handlers 0x400–0x48C, 0xB24, 0xE76–0xF38) + 0x40E86 (a function
  entry found by hand, see §4) + 348 found by `work/find_seeds.py`.
- **`find_seeds.py`** (new tool): takes the generated C, finds every PC that
  immediately follows an unconditional end (`bra`/`jmp`/`rts`/`rte`) and is not
  yet in the code set, and keeps the ones that linear-disassemble into a clean
  run (≥4 insns) ending in `ret`/`jmp`/`bra`. This catches functions entered
  via jump tables / computed jumps / the `lea ($6,PC),A4; bra` trampoline idiom,
  which the translator's linear `discover()` cannot follow. It also rejects
  any run containing a 68020+-only form (`pmove`, memory-indirect `[...]`,
  `btst` with an immediate operand, index-only scaled EA, absolute+index) —
  kotr is a 68000 game, so those prove mis-decoded data.
- Final run (`work/run_single5.log`):

```
discovered 15445 new insns from 370 seeds
pointer tables: 5221 candidate targets, discovered 3757 insns (4696 rejected)
jump tables: +1022 / +788 / +400 / +98 targets → 14697 / 12266 / 6832 / 995 insns
insns 53992  labels 15744  dispatch 13421
```

The seed-hunt mattered: the 21 vector seeds alone give 41,074 insns; the hunted
seeds add 12,918 (+31%), including the whole startup/init region (0x624, 0x690,
0x8DE, 0x910, …) that linear discovery from the reset vector misses because of
the A4 trampolines.

## 4. The one bogus decode (`tools/bogus.txt`)

`0x40E8A` decoded as `ori.l #$217c0009, ([A1],$4c)` — a 68020 memory-indirect
form, i.e. data, not code. It entered via the pointer-table heuristic: the
object-definition table at ROM 0xDA044 has records whose fields
(`00040E89`, `00040000`, …, `00000F60`, `00000E82`, `00040E8A`, …) happen to
form 3 consecutive longs in the code range, so `ptr_tables()` treated them as
a pointer run. (Note `00040E89` is odd — proof these are data, not pointers.)
The real instruction there is `move.b #$31, ($b1,A0)` at 0x40E86, which had no
pointer to it. Fix: `0x40E8A` in `bogus.txt` (translator deletes it from code)
+ `0x40E86` added as a seed. This is the same mechanism WoF uses for its own
bogus decodes.

## 5. Results

| item | value |
|---|---|
| instructions translated | **53,992** (PC range 0x400–0x696BC) |
| labels / dispatch entries | 15,744 / 13,421 |
| translator errors (`ERR`) | **0** (was 17 before the kotr fixes) |
| `goto bad` sites in C | **0** |
| `prog_single.c` | 6,489,473 bytes, 82,072 lines |
| host gcc `-DHOST -fsyntax-only` | 0 errors |
| host gcc `-DHOST -fsyntax-only -Wall` | 0 errors, 620 warnings (all benign unused-variable `r`/`z0` from dead-flag codegen — same class WoF's output has) |
| host gcc `-DHOST -O2 -c` | 0 errors → `prog_single.o` 5,724,488 bytes |
| SPLIT mode (as the real build uses) | 195 regions, 16 files `p00.c`–`p15.c` + `run.c`, 13,142 entries; **all 17 files 0 errors** (`-DHOST -I. -fsyntax-only`) |
| hot regions | 0 (no profiling data yet — expected; everything is "cold") |

Code is dense in 0x400–0x696BC with 38 gaps >1 KB between instructions
(136 KB total) — mostly data tables/text, but some may hide undiscovered code
(see §6).

## 6. Known gaps / next steps

1. **`exec_pcs.txt` (MAME execution trace) — the biggest missing piece.**
   WoF's `meta/xlat/exec_pcs.txt` (274 KB) comes from running the game in MAME
   and recording executed PCs. It does three things static discovery cannot:
   (a) resolves the 11 `OVERLAP` addresses in the log
   (`104c 104e 2ab0 2ab2 4e94 2126c 2b0e2 2b0e4 2b0e6 30476 471da` — two
   instructions overlapping the same bytes, e.g. `andi.w #$323c,D2` vs
   `move.w #$90,D1` vs `ori.l #$4eb8479e,(A0)` vs `jsr $479e.w` at 0x2B0E0–6;
   only the executed one is real);
   (b) finds code reachable only via computed jumps with no pointer-table entry;
   (c) gives the hot/dispatch profiles (`hot_wof.txt`, `disp_wof.txt`) that make
   the split build fast (hot region + hash dispatch). Without it, everything is
   cold and the split is unprofiled. Needs a MAME run with tracing — not done here.
2. **Sound.** kotr is YM2151 + OKI6295, NOT QSound — WoF's QSound/Kabuki steps
   do not apply. The Z80 program is `kr_09.11a`, samples are `kr_18.11c` /
   `kr_19.12c`. The sound approach should follow DynastyWars_32X (YM2151→YM2612
   synthesis, Z80 program reuse) or the record-to-CD route. Not started.
3. **Graphics.** `gfx.bin` assembly from `kr-1m.4a`…`kr-8m.9a` (4 MB) — the
   WoF `rom.py` gfx de-interleave order (`1m,3m,2m,4m` + `05–08`) must be
   re-derived for kotr's 8 files. Then `meta/bg` + `meta/use` for kotr's 7 stages
   (WoF's `pixrec.py` recipes are game-specific). Not started.
4. **Runtime / boot.** The 32X runtime (CPS-B-21 video layer, input, `IDLE_PC`)
   is WoF's to reuse, but kotr's idle/vblank-wait loop must be found to set a
   real `IDLE_PC` (currently disabled). A host test harness (run the translated
   `cpu_run` against stubbed memory/IO, step the reset vector) is the next
   cheap verification before any SH-2 cross-compile.
5. **SH-2 toolchain.** The real build needs `sh-elf-*` / `m68k-elf-*` (binutils
   2.42 + gcc 13.5.0, WoF's Docker image) — not attempted here; host gcc only.
6. **Scaled-index semantics (open question).** The 4 `(d,An,Dn.size*scale)`
   instructions: on a real 68000, extension-word bits 10–9 (scale) are ignored,
   so they execute as scale 1 — but the translator emits the scale multiply.
   If kotr's code was assembled for the 68000, the scale bits should be 0 and
   these 4 may be mis-decodes; if the 68000 ignores them, the emitted code is
   wrong for those 4 sites. Verify against MAME behaviour before trusting them.

## Files

```
kotr-32x/
  MILESTONE1.md                  this report
  tools/
    x68w_kotr.py                 kotr-adapted translator (from WoF x68w.py)
    x68w.py                      pristine WoF copy (reference only)
    m68k.py  dasmlib.c  libdasm.so   Musashi disassembler host library
    musashi/                     m68kdasm.c + headers
    bogus.txt                    40e8a
  work/
    prg.bin                      kotr 68000 program ROM, 1 MB (assembled)
    assemble_prg.py              ROM assembly + vector-table check
    code0.json                   empty code seed (as build_all.sh does)
    extra_seeds_vec.txt          22 seeds (21 vectors + 40e86)
    extra_seeds_all2.txt         370 seeds (22 + 348 hunted)
    find_seeds.py                strict seed hunter
    prog_single.c                generated C, single-file (53,992 insns)
    prog_clean.c                 generated C from the 22 vector seeds only (41,074)
    prog_single.o                host -O2 object (5.7 MB)
    gen/                         SPLIT output: p00.c–p15.c + run.c + regions.txt
    rt.h                         WoF p1/gen/rt.h (host syntax-check only)
    run_*.log  syntax*.log  compile*.log   translator + compiler logs
```

`~/workspace/rusty-port/WoF_32X/` and `~/workspace/user/files/knights.zip` were
not modified. No ROM or derived game code was uploaded, shared or published.

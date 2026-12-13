# KotR host harness — runtime interface inventory + IDLE_PC analysis

Private research, non-commercial. Inputs:'s `knights.zip`
(SHA-1 `06fa095f6098ea1cc3976c4da96d1d2453366b99`, unmodified),
`work/prg.bin` (SHA-1 `539740ad93fff87dc2e29f04ed2fb50d66fec5e4`),
`work/prog_exec.c` (54,500 insns / 16,594 labels; SHA-1 at harness build time
recorded in the run log). `WoF_32X/` read-only reference, unmodified.
Host pass ≠ 32X hardware.

## 1. What the translated C needs from the runtime

From `work/rt.h` (WoF `p1/gen/rt.h` copy) + `work/prog_exec.c` (single) /
`work/gen_exec/` (split, 18 files):

| Interface | Form | Notes |
|---|---|---|
| `Cpu C` | global struct | d[8]/a[8]/usp/ssp/flags x,n,z,v,c/s/ipl/pc/irq/ran |
| `cpu_run(void)` | entry | Samples `C.irq` **only on entry**: `if (C.irq > ipl) pc = exc(24+C.irq, pc)`. With `IDLE_PC` disabled it **never returns** except via `cpu_bad`. This is the central harness problem (see §3). |
| `cpu_bad(u32 pc)` | must provide | dispatch miss / stub fall-through. Single: 1 call site (`bad:`). Split: region dispatch miss path. |
| `host_rb/rw/rl`, `host_wb/ww/wl` | must provide (HOST) | `RB/RW/RL/WB/WW/WL` mask address to 24 bit. Call-site counts in single file: RB 7,410 / RW 4,820 / RL 2,918 / WB 8,804 / WW 3,550 / WL 8,688 (includes rt.h `exc()`). |
| `host_wram()` + `WRP/MVW/MVR/ISWRAM` | must provide | movem fast path, 17 `WRP(` sites. **Must alias the same backing as page 0xFF** or stack save/restore corrupts. |
| `A5C(x)` | macro = identity | 3,522 sites. A5 is baked as `0xFFFF8000` (`lea $8000.w,A5` at 0x7A6/0xB0A/0xB28); A5C values are `0xFFFF8xxx–0xFFFFExxx`, masked to `0xFFxxxx` by RB/WB. One exception: `0xFD20 move.l (A4)+,($30000,A5)` emitted as `WL(A5C(0x28000),v)` — displacement wraps out of WRAM into ROM space; that PC is in **no** exec set (speculative decode), flagged, not fixed here (translator is subtask B's). |
| `dlog(pc)` / `DLOG` | must provide (HOST) | called at every dispatch entry (single-file `dispatch:`). |
| `tr_hook(pc)` / `TR` | only with `-DTRACE` | one call per translated instruction (54,500 sites). The harness's control lever: counting, PC set, idle exit, budgets. |
| `nat_sw(pc)` | declared, 1 mention | no native routines in kotr output; stub provided, never expected to fire. |
| `host_spanw/host_spanr` | declared in rt.h | 0 call sites in single-file output; NULL stubs provided. |
| `ncd`, `nret`, `rcalls[1024]` | split only | `ncd` defined by split `run.c`; `rcalls` counted by `RCOUNT` (HOST); nested-call macros `NEST/NESTD`. |
| `sr_get/sr_set/ccr_set/exc/fl_*/sh_*/bcd_*/divu/divs/mulu/muls` | rt.h inline | no harness work. `divs` 14 sites; `exc` 8 (trap/irq paths). |

Dispatch: single-file `switch (pc & 0xFFFFFF)` has 14,415 cases;
711 stub labels (`L_XXXXXX: pc = 0xXXXXXX; goto dispatch;`) exist for
branch targets with no decoded instruction — reaching one falls to
`cpu_bad`. Split: 239 regions, `run.c` loops region functions until one
returns `0xFFFFFFFF` (idle) — with IDLE_PC disabled that never happens either.

## 2. Memory / I/O map the harness implements

Static absolute-address literals in generated C are almost all page 0x80
(75 sites) and 0xFF (16); everything else is computed (A0/A4/A5-relative),
so the dynamic page counts in the run log are the real evidence.

| Range | Meaning | Harness behaviour |
|---|---|---|
| `0x000000–0x0FFFFF` | program ROM (`prg.bin`) | read-only backing; writes dropped+counted |
| `0x800000–0x80001F` | inputs (active-low): `800000` word (P1/P2, read at 0xD58), `800018/1A/1C/1E` system/player bytes (0xB30/0xCF2/0xD78…) | **stub**: all `0xFF` (released); optional coin/start pulse on `800018` bits 0/4 — bit assignment is a guess, labelled stub |
| `0x800030` | CPS-A control byte (write 0x80/0x00 at reset 0x5FE/0x614; per-frame from `$FFA4A0` at 0xB8E) | shadow store + record |
| `0x800100–0x80013F` | CPS-A regs: scroll bases `800100/102/104/106/108/10A`, palette base `80010C/10E` (written in IRQ at 0xC68), scroll offsets `800110–116`, `800120`, `800122` | shadow store (readback = last write) |
| `0x800140–0x80017F` | CPS-B regs: `800142` multiply result, `800144/146/15E` multiply operands, `80015A/15C`, `800160–168` (IRQ writes 0xCC6–0xCD6), `800170`, `800174`, `800177` read (DIP-like, 0xD06/0xD26/0xD6A) | shadow store; `800177` reads `0xFF` (**stub**); multiply: see below |
| `0x800181` / `0x800189` | sound latch pair (queue drained in IRQ-side 0x2364: `800189` then `800181`, `0xFF` = stop/idle at 0x239A; boot writes `0xF0` to `800181`) | **stub**: record count/last only, no Z80/YM2151 |
| `0x900000–0x92FFFF` | gfx RAM: scroll1 `900000`, scroll2 `904000`, scroll3 `908000`, palette `90C000`, sprite/object `920000/924000/928000/92C000` (boot clear/test at 0x6C2–0x972) | real 192 KB backing, zero-init. **Must be real RAM**: boot RAM test (0x840) writes/reads patterns here and in WRAM |
| `0xFF0000–0xFFFFFF` | work RAM; A5 base `FF8000`, task table `FF804C`, VBlank flag `FF814C`, stage byte `FFA4C4` | real 64 KB backing, zero-init (WoF `master_main` does the same); aliases `WRP` |
| anything else | — | read `0xFF`, write ignored, counted + first 16 addresses logged |

CPS-B multiply (**inferred stub**): every use is
`80015E=0; 800146=byte; 800144∈{4,8,10,16,32}; D0=read 800142` then D0 is a
table offset (`(A4,D0.w)`), e.g. 0x3AC8–0x3ADE, 0x3DC0, 0x4492, 0x6224E.
Harness returns `(reg146 * reg144) & 0xFFFF`. Returning `0xFFFF` (WoF's
shadow behaviour — WoF never updates its CPS-B shadow on read) would index
tables at −1 and corrupt movement; the multiply form fits all 6 call sites
but is not verified against MAME/hardware.

No EEPROM port (`0xF1xxxx`, QSound) accesses exist in kotr output — that
whole WoF path is absent, as expected for CPS1 YM2151+OKI.

## 3. IDLE_PC: the scheduler, not a simple wait loop

`0xDA8–0xDC4` is the top of a cooperative task scheduler (16 tasks,
table at `$FF804C`, stride `0x10`, state byte at `+0`):

```
0xD9E  clr.b  ($14C,A5)        ; clear VBlank flag $FF814C
0xDA2  lea    ($4C,A5),A0      ; task table
0xDA6  moveq  #$F,D0          ; 16 tasks
0xDA8  move   #$2600,SR       ; supervisor, IPL6 (IRQ2 masked)
0xDAC  tst.b  ($14C,A5)       ; VBlank flag set?
0xDB0  bne    $D9E            ; yes -> new frame, restart scan
0xDB2  cmpi.b #$4,(A0)        ; task state >= 4 = ready?
0xDB8  bcc    $DCA            ; yes -> dispatch task
0xDBC  move   #$2000,SR       ; IPL0 (IRQ2 enabled) -- the only IRQ window in the scan
0xDC0  lea    ($10,A0),A0
0xDC4  dbra   D0,$DA8
0xDC8  bra    $D9E            ; full scan, nothing ready -> spin
0xDCA  ... save scheduler SP/A0 ($FF814E/$FF8152), D1=state,
       A1 = table[state] (0xDE6..), jmp (A1)
       state 8-ish -> 0xDFC resume via rte; 0xE12 start in user mode (SR=0)
```

IRQ2 handler (vector 26 → `0xB24`): reads inputs into `$FFA49C..`,
writes CPS-A/B shadow regs, sound queue drain (0x2364), task timers
(0xC30: state-1 tasks count down, on expiry state→4 = ready), then
`0xC24 st ($14C,A5)` sets the VBlank flag, `0xC66 rte`.

Attract hot counts confirm the shape (90 s, 5,253 IRQ2s):
`DA8/DAC/DB0` 5,586,074 each (~1,063/frame = spin), `D9E` 350,572
(~67 scans/frame), `DC8` 346,584, `DCA` 371,803 task dispatches,
`B24/C24/C66` 5,253 = exactly one per frame.

### Conclusion

- **True idle point: `0xDC8`** (scan complete, no ready task, about to
  spin waiting for `$FF814C`). It fires once per completed empty scan.
  `0xDA8` is **not** a usable IDLE_PC as-is: it fires 16× per scan plus
  every spin iteration, so a WoF-style `if (!C.ran) return` there needs
  `ran` set/cleared hooks kotr doesn't have yet (WoF's are hardcoded to
  WoF addresses 0x708/0x786 and were removed for kotr).
- Runtime contract that works (and what the harness does): boot
  `cpu_run()` with no IRQ until idle; then per frame set `C.irq=2`,
  `cpu_run()` until idle. At `0xDC8` IPL is 0 (last SR write 0xDBC
  `#$2000`), so the next entry's IRQ2 is always accepted; `exc()` pushes
  `0xDC8`, handler `rte`s back to it, `bra $D9E` restarts the scan with
  the flag already consumed by the handler's timer work.
- For the translator (subtask B / coordinator): set `IDLE_PC = 0xDC8`
  with **unconditional** return (no `C.ran` gate needed), or keep
  `0xDA8` only if `ran` is set at `0xDCA` (task dispatched) / `0xB24`
  and cleared at `0xD9E`. The `0xDC8` form is simpler and matches the
  harness evidence. Caveat: a frame where IRQ2 lands in the
  `0xDBC–0xDC8` window sets the flag after the last `DA8` check; returning
  at `DC8` then delays that frame's newly-ready tasks by one host frame —
  pacing-only, no state corruption (flag is cleared at `D9E` next scan,
  timers already applied in the handler).
- Boot reaches idle without any IRQ: reset `0x5FE` → init/RAM tests →
  `0x7A6` A5 set → `0x83C jmp $B06` → main task created via trap
  (`0xB12 A0=$F4A; jsr $E72`) → `0xB1C SR=#$2000` → `0xB20 bra $D9E`.

## 4. Harness

`harness.c` + `Makefile` + `compare_pcs.py`. Build (split default):
`make` → `./harness --frames 3600 --pcs-out pcs.txt`.
Control is via `-DTRACE` `tr_hook`: instruction/frame budgets
(default 4M insns/frame), wall-clock limit, `cpu_bad` capture, PC
first-visit order, milestone log, per-60-frame task-state/flag/stage/
sound-latch dump, I/O page counts, unmapped-address log.
Exit is `longjmp` from the hook at `0xDC8` / budget / bad — necessary
because `cpu_run` itself never returns (see §1); resume is safe because
`0xDC8` is a dispatch entry in both single and split output.

Stubs, explicitly: inputs (all released; coin/start pulse bits guessed),
`800177` DIP read `0xFF`, sound latch record-only, CPS-B multiply
inferred, CPS-A/B shadow readback, unmapped read `0xFF`.
Not stubbed: ROM, WRAM, gfx RAM (real backing, boot RAM test passes
through them), scheduler/IRQ/task execution (real translated code).

Resume-address trap (found by running it): the TRACE hook fires *before*
the `bra $D9E` at `0xDC8` executes, so the harness resumes at `0xD9E`.
Resuming at `0xDC8` re-triggers idle immediately after the IRQ `rte` and
the scheduler never scans again (symptom: `d9e_hits` stuck at 1, tasks
never dispatch). The translator's `IDLE_PC` mechanism avoids this via
its `R_` resume label in dispatch — keep that property if `IDLE_PC`
becomes `0xDC8`.

## 5. Run evidence (split build, clang -O0, `run_5400_split.log`)

Boot (no IRQ): reset → RAM tests → scheduler → main task `0xF4A` →
first idle at `0xDC8` after 2,249,265 insns, 612 unique PCs, IPL 0.
Then IRQ2/frame: handler `0xB24` first at frame 1, task resume `0xDFC`
same frame. Attract progression by unique PCs: 818 @f60, 1,106 @f600,
1,802 @f1200, 6,021 @f2400, 10,162 @f3600, 10,864 @f5270.
Per-frame insns ~600–1,400 (title) to ~5,940 (demo combat) — idle spin
removed, vs MAME attract ~13.9k/frame including spin.

**Stop point: `cpu_bad 0x00F972` at frame 5270** (MAME attract trace
covered 5,253 IRQ2s in 90 s, so this is just past its window).
`0xF972` is a stub label: bytes `74 62 32 3C 00 00 20 7C 00 00 9A AE`
(`moveq #$62,D2; move.w #0,D1; movea.l #$9AAE,A0; …`) — real code the
translator never decoded because no trace executed it (return address
after `bsr $101DA` at `0xF96E`). Not bypassed (skipping would corrupt
state); fix is a seed/discovery change in the translator. Until then
the harness proves boot + ~88 s of attract, not an endless attract loop.

PC-set comparison (`compare_pcs.py pcs_5400_split.txt …`):
harness 10,864 unique; **10,855/10,864 (99.92%) inside MAME attract**
(10,856), and the only attract PC not reached is `0x7810`;
**10,861/10,864 (99.97%) inside merged M4** (19,274).
Outside attract: `0005FE` (reset insn, absent from MAME traces which
start at `000606`), `0023AC/0023B0` (sound-command gate at `0x23A4`:
harness took the `$FFA4AC!=0` branch once; first divergence, first-visit
index 1678) and `0077FC–00780C` (the mutually exclusive sound-table
path at `0x77EA`, in merged M4 but not attract — harness took it where
MAME attract took `0x7810` rts). No other divergence in 15.76M insns.
Single-file and split builds produce byte-identical first-visit PC
order and identical insn counts.

Dynamic I/O pages (5,270 frames): reads ROM `00–0F`, `80`, `90`, `92`,
`FF`; writes `80`, `90`, `92`, `FF`; **zero unmapped accesses**.
Page `91` (`0x910000`) is never touched — scroll2/3 bases live in page
`90` (`904000/908000`), palette `90C000`, sprites page `92`.
Sound latch: `800181` written 2,645× (mostly `0xFF` stop, every other
frame), `800189` 8×. CPS-B multiply read 2,776 byte-reads (1,388 word
reads) with the inferred stub; demo combat ran with it.

Coin/start (`--coin 900 --start 960`, `run_coin.log`): pulse bits on
`800018` work — unique PCs 1,726 @f900 → 2,425 @f1200, stage byte
`FFA4C4` 08→00, then stable character-select wait (constant
2,531 insns/frame, no new PCs f1200–1800; no direction/button stub
input provided). 99.88% of those PCs are inside merged M4.

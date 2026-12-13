# Knights of the Round 32X — conversion tools

Static-recompilation conversion tools that turn **your own** arcade ROM set of
Capcom's *Knights of the Round* (CPS-1, 1991) into a Sega 32X cartridge image:
the 68000 program is translated to C and runs on the master SH-2, graphics are
repacked for the MD VDP plane + 32X framebuffer, and sound is pure cartridge
(YM2151 music re-synthesised for YM2612 by a Z80 stream player, OKI ADPCM
drums/SFX on the SH-2 PWM) — no Mega-CD audio tracks.

**This repository contains no game assets, no ROM, and no BIOS.** Everything
game-derived (translated code, tile packs, BGM streams, OKI pack, final
`.32x`) is regenerated locally from a ROM set you supply yourself.

## Thanks first

This work stands entirely on **Mana's** [WoF_32X](https://github.com/ihamana/WoF_32X)
(*Warriors of Fate* 32X): the 68000→C static recompiler (`tools/x68w_kotr.py`
is adapted from Mana's `x68/x68w.py`), the CPS-B-21 rendering approach, and
the overall conversion-tool model. Thank you, Mana. Knights of the Round was
chosen as the next CPS-1 title precisely because WoF_32X had already solved
the hard parts for the same video chip and 3-player support.

Also: Karl Stenerud's Musashi disassembler (`third_party/musashi/`),
MAME (traces, coverage, verification), and PicoDrive (strict-timing truth —
several regressions only showed there, not in MAME).

## License

CC BY-NC-SA 4.0, same as WoF_32X (this is a derivative work; ShareAlike
applies). Non-commercial only. See `LICENSE` for scope and exclusions
(Musashi, the Sega MARS security block which is **not** included, and
Capcom's game itself).

## ROM set you must supply

The conversion was developed and verified against exactly one set:

- **File:** `knights.zip` — the MAME **parent set** `knights`,
  *Knights of the Round (World 911127)*, in **merged format**
  (parent + clone files in one zip; 74 entries, 5,903,622 bytes,
  SHA-1 `06fa095f6098ea1cc3976c4da96d1d2453366b99` for the reference copy).
- You must provide this file yourself from your own legally obtained copy.
  It is not included, linked, or downloadable from here.
- Only the World parent files are consumed by the pipeline; the merged
  clone subdirectories (`knightsb/`, `knightsj/`, `knightsja/`,
  `knightsu/`, `knightsb2/`, `knightsb3/`) are ignored.

Parent-set files in the reference zip (name, bytes):

| File | Bytes | Role |
|---|---|---|
| `kr_23e.8f` | 524288 | 68000 program (with `kr_22.7f`) |
| `kr_22.7f` | 524288 | 68000 program |
| `kr-1m.4a` `kr-2m.8a` `kr-3m.6a` `kr-4m.10a` | 524288 each | graphics |
| `kr-5m.3a` `kr-6m.7a` `kr-7m.5a` `kr-8m.9a` | 524288 each | graphics |
| `kr_09.11a` | 65536 | Z80 sound program |
| `kr_18.11c` | 131072 | OKI ADPCM samples |
| `kr_19.12c` | 131072 | OKI ADPCM samples |
| `buf1` `ioa1` `prg1` `rom1` `sou1` | 279 each | PLD dumps |
| `iob1.12d` `c632.ic1` `bprg1.11d` `kr63b.1a` | 279 each | PLD dumps |

**Missing PLD:** the reference set lacks `ioc1.ic7`. For MAME verification
runs a 260-byte zero-filled placeholder file of that name was placed on a
second rompath; it is not needed by the conversion pipeline itself and no
PLD content ends up in the cartridge image.

You also need, separately: the 32X MARS security block
(`port/md/icd_block.inc`, Sega — take it from WoF_32X `p1/md/icd_block.inc`),
an SH-2 toolchain (`sh-elf-gcc`), a 68000 assembler, Python 3, and MAME if
you want to run the coverage/probe steps.

## Pipeline overview

1. **Program assembly** — `tools/assemble_prg.py knights.zip` interleaves
   `kr_23e.8f`/`kr_22.7f` into the flat 68000 program image.
2. **Coverage** — MAME traces (attract, gameplay, 3P, stage bosses,
   continue/ranking) merged into the executed-PC set; `tools/find_seeds*.py`
   hunts additional entry points. `docs/MILESTONE2.md`–`MILESTONE5.md`
   describe the trace campaign (merged coverage ≈ 35k PCs).
3. **Translation** — `tools/x68w_kotr.py` (Musashi disassembly via
   `tools/m68k.py` + `tools/dasmlib.c`) emits split C (`hot.c`, `run.c`,
   `p*.c`). Scheduler idle point `IDLE_PC = 0xDC8` returns to the runtime
   once per frame; IRQ2 drives each frame. `harness/` runs the translated
   code on the host for logic verification before any SH-2 build.
4. **Graphics** — `gfx/` (CPS tile decode, tile-record packing, capture
   packers) plus `port/tools/pack_combined.py` build the combined
   Stage 1 + title scene image; tile-code lists in `port/*_codes.txt` are
   the census results (indices only, no pixels).
5. **Sound** — `sound/` converts the YM2151 BGM to 6-channel YM2612 streams
   (the 2 echo channels are dropped; an alternative cmd09 bundle keeps an
   octave doubling — see `sound/README_CMD09_ALT.md`), `port/sndpack/`
   packs streams + the Z80 player (`kotr_z80_player_m10.asm`), and
   `port/tools/mkoki.py` builds the OKI pack from your ROM's sample ROMs.
6. **Cartridge assembly** — `port/build.sh` compiles the SH-2 runtime /
   renderer / PWM mixer (`port/sh2/`), the MD 68000 boot + pad + background
   streamer (`port/md/`), and `port/tools/mkrom.py` lays out the 4 MB cart;
   `port/tools/verify.py` structurally verifies the image (59 checks).

Honest status: this is a research snapshot at Milestone 16, not a
one-command release build. Some intermediate steps (coverage code.json,
MAME capture packs, offline SFX rendering) are documented in
`docs/MILESTONE*.md` and `docs/analysis/` rather than fully automated;
expect to read the milestone notes. That documentation is deliberately
detailed — it is the main thing being shared.

## Status at M16 / known issues

Playable through Stage 1 (attract, DEMO intro, character select, gameplay,
HUD, BGM + SFX) in MAME and PicoDrive, with open issues — see
`KNOWN_ISSUES.md`. Headlines: render rate ≈14–17 fps causes visible
stepping/afterimages in PicoDrive; low-frequency missing sprite tiles
remain; Stage 2+, PAL, and full 2P/3P verification are unfinished.
Development is paused here and handed over: forks and continuations are
welcome under the same license.

## 中文說明

《圓桌武士》32X 轉換工具：把你自己合法持有的大型電玩 ROM
（MAME parent set `knights`，World 911127，merged format，`knights.zip`）
靜態重編譯成 32X 卡帶影像。68000 程式轉譯為 C 在主 SH-2 執行，圖形
重新打包，聲音為純卡帶（YM2151 音樂轉 YM2612 六聲道、OKI 鼓聲與
音效走 PWM），不使用 Mega-CD 音軌。

本 repo 不含任何遊戲資產、ROM 或 BIOS；所有遊戲衍生資料都在本機
由你自備的 ROM 重新產生。參考 ROM 缺 `ioc1.ic7` PLD，MAME 驗證時
以 260 bytes 全零佔位檔放在第二 rompath，轉換管線本身不需要。

特別感謝 **Mana** 的 WoF_32X——轉譯器與 CPS-B-21 渲染路線都源自
該專案；本專案為衍生作品，授權同為 CC BY-NC-SA 4.0，僅限非商業。
目前停在 Milestone 16：Stage 1 可玩，殘影與更新率等已知問題見
`KNOWN_ISSUES.md`，歡迎接續創作。

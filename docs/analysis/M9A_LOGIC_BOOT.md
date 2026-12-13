# KotR 32X Milestone 9A — logic boot cpu_bad 0x876 修復 + MAME 驗證

日期：2026-12-12。私人研究、非商業、不可散布；BIOS 由 提供
（`work/m8emu/roms/32x.zip`），僅本機驗證。`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨
（HEAD `a351c29`，未修改）。未碰 cmd09 串流、TMix、PEVIL、otvdm、EPUB。

## 結論先行

- **根因找到且不是未解碼入口、也不是 IDLE_PC 版本差**：`0x876` 是
  `bra.s *`（`60FE`），街機開機 RAM 測試失敗的停機點。測試常式 `0x840`
  依序 pattern-test WRAM、scroll1/2/3、obj RAM（`0x920000–0x927FFE`）；
  M7/M8 的 `gfx_ok()` 只放行 obj offset `0x0000–07FF / 0x8000–87FF`，
  其餘寫入丟棄，`0x5555` pass 在 `0x920800` readback mismatch →
  畫「OBJ RAM NO GOOD」→ `jmp (A5=0x876)` 停機 → dispatch stub →
  `cpu_bad(0x876)`。
- **修復**：SDRAM layout v1 無重疊、gfx 兩頁各給實測 backing `0xE000`；
  SH-2 物件換 M8A 正式 `IDLE_PC=0xDC8` 版（因 WRAM_BASE 移動，由
  `work/gen_exec` 以 M9 header 重編，旗標同 M8A）。新 ROM
  `work/m9rom/kotr32x_m9.32x`（4MB，SHA-1
  `87482a0eac1866b3f00601f41cbde44950fd8e0c`，結構驗證 23/23 PASS）。
- **MAME 驗證通過**：logic boot 完成、attract 2,400 幀，
  `lframes=0x8DE` 與 vcount 1:1 推進、`logic_missed=0`、
  `gfx_bad=0`、`dbg_bad=0`，sound latch 計數推進，截圖有 live render 層。
- **Render 原型一層已實作**（`render_live`，每 4 vblank）：live palette
  swatches（90C000 → CRAM 分頁輪替）、sprite boxes（obj buffer 依
  CPS-A reg 800100 選 buffer）、HUD（lframes/snd/stage/obj/miss、
  task states、s2/s3 scroll regs）。Tile 圖形層未接（§5 評估）。

## 1. 0x876 前一跳：host 軌跡對照

生成碼（`work/prog_exec.c`）開機段：

- `0x5FE` reset → CPS-A control、palette 複製（`0x974`，到 `90D4FF`）、
  obj/scroll clear（`0x910/0x8C8/0x8DE/0x8F4`）→ `0x684` 畫測試標題 →
  RAM test 依序：WRAM `FF0000+0xFFFE`（`0x690`）、scroll1
  `900000+0x3FFE`、scroll2 `904000+0x3FFE`、scroll3 `908000+0x3FFE`、
  obj `920000+0x7FFE`（`0x768`，error msg 指標 `A2=0xAEE`、成功續行
  `A6=0x782`）。
- Test 常式 `0x840`：pattern 表在 `0x878`（`0000/5555/AAAA/FFFF`），
  每字 save 原值 → 寫 pattern → `cmp.w (A0),D0; bne $868` → 還原。
  `0x868`：nop×3、`lea ($6,PC),A5`（A5=`0x876`）、`bra $880` 畫
  A2 指向的訊息、`jmp (A5)`。prg.bin `0x876` bytes = `60FE` = `bra.s *`
  停機。訊息表 `0xA48` 起依序 WORK RAM / SCROLL 1/2/3 / OBJ RAM 的
  「NO GOOD / OK」。
- Host harness（192KB gfx 全 backing）同段全過：boot 2,249,264 insns
  到 idle `0xDC8`（M8A 數字，本次量測版重現一致）。

舊 ROM 在 MAME 的直接證據（`work/m9emu/old_rom.log`，frame 120/360）：

```
dbg_bad=80000876 gfx_bad=00008201 gfx_bad_a=00920800 io_bad=0
lframes=0 logic_on=0 snd_count=1 C_a2=00000AEE C_a5=00000876 C_a6=00000782
```

`gfx_bad_a=0x920800` 正是 obj test 第一個被丟棄寫入的位址（`0x0000`
pass 因 backing 恰為 0 而矇混過關，`0x5555` pass 在此 mismatch）；
`gfx_bad=0x8201` 含先前 clear 常式對 `924000/928000/92C000` 的丟棄寫入。
`C_a2=0xAEE` = OBJ RAM 訊息、`C_a6=0x782` = 未達到的成功續行。
`harness/INTERFACE.md` 其實早已寫明「gfx RAM must be real RAM: boot
RAM test writes/reads patterns here」——M7 layout v0 的 guard 違反了它。

## 2. 修復：SDRAM layout v1 + M8 IDLE_PC 物件

先量測 used-range（host harness 加 per-page min/max，boot+6,000 attract
幀，`work/m9emu/measure_6000.log`）：

| page | read | write | backing |
|---|---|---|---|
| 0x80 | 0000–0177 | 0030–0189 | io_shadow[0x200]（.bss） |
| 0x90 | 0000–CFFF | 0000–D7FF | 0xE000 |
| 0x92 | 0000–7FFF | 0000–C7FF | 0xE000 |
| 0xFF | 0000–FFFF | 0000–FFFF | 0x10000 |

page 0x91 與其他頁零存取、unmapped 0。新佈局（`work/m9rom/sh2/layout.h`，
無重疊；舊 v0 的 G92 疊 G90 尾巴作廢）：

```
0x06000000 stacks / 0x06001000 lo (0x3000) / 0x06004000 G90 (0xE000)
0x06012000 G92 (0xE000) / 0x06020000 WRAM (64K) / 0x06030000 hot run.o+spare
```

- `gfx_ok()` 改為兩頁 offset < `0xE000` 全放行，超出仍丟棄+計數。
- 未映射頁指向 G92 backing（speculative read 不出 SDRAM；write 丟棄計數），
  取代舊版指向 0x200-byte io_shadow 的越界讀。
- `WRAM_BASE` 移到 `0x06020000`（`mem_sh2.h`），故 M8A 物件不能原樣重用：
  `work/m9rom/build.sh` 由 `work/gen_exec`（M8A 正式 IDLE_PC 生成碼）以
  M9 header 重編 18 檔（hot/run `-O2`、cold `-Os -DCOLD`，0 warnings），
  連結新 `sh2.ld`（lo 0x3000、hot origin 0x06030000）+ M8 的 MD boot
  （標題改 M9）+ mkrom。`.rom` VMA `0x021816FC`、hot LMA 不變量維持；
  rom.bin 1,296,820 B（M8 +120 = IDLE_PC hot.o 增量，吻合 M8A 數字）；
  sh2.bin 8,704 B（render 層進 lo，.bss end `0x06003934` < lo 上限）。
- `main_m9.c` 另修：`fb_rect` clipping（sprite box 負座標曾越界寫 FB）、
  obj 空項（全零）跳過、COMM8 改 `0x4B39`（"K9"）。

## 3. MAME 驗證（0.264，Xvfb，soft video，Lua probe）

Probe：`work/m9emu/probe.lua` + `run_mame.sh`（COMM regs + SDRAM 符號 +
截圖）。第一次跑（render v1，900 幀，`m9_run1.log`）即通；修正版長跑
2,400 幀（`m9_long.log`，平均速度 33% 為 host 負載，非 ROM 問題）：

| frame | lframes | vcount | snd_count | render | obj | missed | gfx_bad |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 600 | 0x1DB | 0x227 | 0xEE | 0x76 | 0 | 0 | 0 |
| 1200 | 0x432 | 0x47E | 0x21E | 0x10C | 15 | 0 | 0 |
| 1800 | 0x688 | 0x6D4 | 0x34B | 0x1A1 | 22 | 0 | 0 |
| 2400 | 0x8DE | 0x92B | 0x479 | 0x237 | 66 | 0 | 0 |

- Boot 約 76 vblank 完成 RAM test + 初始化（vcount−lframes 恆定 ≈0x4C），
  之後 logic 與 vblank 嚴格 1:1，`logic_missed=0`：hot.o 卡帶執行 +
  run.o SDRAM 在 MAME 時序下每幀 logic 都趕得上（實機 wait state 未驗）。
- `C_pc=0xDC8`（idle）、`dbg_bad=0`、COMM5=lframes、COMM6=snd、
  COMM7=vcount 皆推進；master PC 截圖時在卡帶 hot code 內（`0x02187AF4`）。
- Obj buffer 探針（frame 600，`obj_probe.log`）：兩 buffer 全零
  （title 期未用 sprite，obj_count=0 正確）；demo 進行後 obj 15→66，
  sprite boxes 在截圖中成群出現在角色位置。
- 截圖：`work/m9emu/m9_frame1200.png`、`m9_frame2400.png`
  （HUD LFRAMES/SND/STAGE/OBJ/MISS、task states、palette page 輪替、
  S2/S3 scroll regs、OBJREG=9280、sprite boxes）。Stage byte 在
  lframes 0x8DE 仍 00（host 6,000 幀時為 08，demo 較後段才切換）。

## 4. Render 原型（已實作一層）

`render_live()`（master vint、logic 後、每 4 vblank、flip 不等待）：

- Palette：90C000 page0 512 entries（`0xF`+RGB nibble，M6B 格式）轉
  32X CRAM BGR555；packed-pixel CRAM 只有 256 格，HUD 保留 0–15，
  palette 以 15 groups/頁輪替 3 頁顯示 swatch grid。
- Sprites：依 CPS-A reg `800100`（9200/9280）選 obj buffer，entry
  x/y/code/attr，384×224 座標縮到 320 寬畫 box（含 nx/ny 多 tile 尺寸）。
- HUD：lframes/snd/stage/obj/missed hex、16 task states、s2/s3 scroll
  regs、obj reg。全部讀 live gfx/WRAM，不依賴打包資料。

## 5. Stage 1 打包資料 render 可行性（評估，未實作 tile 層）

- 空間夠：ROM tail padding 1,318,736 B；Stage 1 seg0 打包
  （`work/m8gfx/packed/`：scene.img 1MB + bg wbg1 100KB + s1 pack 6KB）
  放得進 4MB 卡帶免 SSF，但 seg0+seg1 兩段（2MB+）放不下，需 SSF
  banking 或分段載入設計（M8C 已預告）。
- 接線點已就緒：s2/s3 scroll regs 與 obj buffer 都在 live 讀取中，
  camera/scene 切換可由 scroll reg 值驅動；palette 已 live 轉 CRAM。
  下一步 tile 層兩條路：(a) WoF 式 MD VDP plane 上傳 wbg1 blob +
  32X FB 畫 sprite tile（scene.img）；(b) 全 FB 軟體 blit。MD 側目前
  只有 boot/pad，(a) 需 MD VDP 上傳通道（COMM cmd），工作量較大但
  是正規路線；(b) 可先在 master 驗證 scene 資料正確性。
- 注意：attract demo 不是 Stage 1 gameplay，scene 資料與 live 狀態
  對齊需 coin/start 輸入接線（pad COMM0 → io_shadow，coin/start bit
  仍是 harness 猜測）或狀態操控，才能驗證 tile 層與邏輯同步。

## 6. 產物

- `work/m9rom/`：build.sh、sh2/{main_m9.c,layout.h,mem_sh2.h,rt.h,
  mars.h,crt0.s,sh2.ld}、md/、tools/{mkrom,verify}.py、
  kotr32x_m9.32x（私人研究不散布）、build/（elf/map/syms/objects）。
- `work/m9emu/`：probe.lua、run_mame.sh、syms_*.txt、old_rom.log、
  m9_run1.log、m9_long.log、obj_probe.log、measure_6000.log、
  harness_measure.c、m9_frame{900_v1,1200,2400}.png、snap_*/。
- 本報告：`analysis/M9A_LOGIC_BOOT.md`。

## 7. 未驗證與下一步

未驗證：實機（hot.o 卡帶執行 wait state、flip/CRAM 時序）、pad 輸入
接線、tile 圖形層、聲音（latch 只計數）、SSF banking、slave 運用、
gameplay（coin/start 後）長跑、palette drift/換色時機。

下一步建議：(1) pad COMM0 → io_shadow 接線 + coin/start 驗證，
進 gameplay；(2) Stage 1 seg0 打包資料進 ROM，先 FB blit 驗證再做
MD plane 上傳；(3) Z80 播放器接 sound latch（M8D 原型）；
(4) HOTMIN 重調評估 hot.o 進 SDRAM（spare 0x32000 起約 56KB，
仍不足 102KB，需 region 重切或 gfx backing 再壓縮）。

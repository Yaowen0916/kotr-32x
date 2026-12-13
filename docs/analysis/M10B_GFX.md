# KotR 32X Milestone 10B — 圖形層：Stage 1 背景 tile + 真 sprite（FB blit）

日期：2026-12-12。私人研究、非商業、不可散布；BIOS/ROM/打包資料僅本機驗證。
`knights.zip` 結束 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`；
WoF_32X 只唯讀參考 `p1/md/bg.c`、`p1/sh2/render.c`，未修改。未碰 pad 與聲音
（MD boot 只改標題字串 M9→M10，pad 程式未動）。

## 結論先行

- **FB blit 圖形層完成並上機（MAME）驗證**：slave SH-2 畫 Stage 1 seg0
  WBG1 背景（scroll3 在 scroll2 後、MD 量化 4×15 色）+ scene.img sprtab
  真 sprite tile（CPS page0 精確色進 32X CRAM 動態分配），master 快照
  packet、vblank 寫 CRAM + flip。M9 的 palette swatch / sprite boxes 退役。
- **像素正確性 100%**：test-frame ROM（capture frame 2400 固定 packet）
  MAME 截圖對獨立 Python expected render（同演算法、DAC `v*255/31`）
  全畫面 71,680 px **exact 100.00%**（s3/s2/sprite 分層皆 100%）。
  對 host 原版：非 HUD 區 exact 0.64% 但 RMSE 11.65——exact 低是背景
  MD 量化 + 5-bit DAC 使每像素 RGB 都微移（M7A 已量化：背景 ΔE ~10.3），
  不是位置/解碼錯誤；sprite 區 RMSE 2.40（純 DAC 色階）。
- **live ROM 驗證**：attract 1,200 幀 logic 與 vblank 1:1、
  `logic_missed=0`、`dbg_bad=gfx_bad=0`，背景村莊正確顯示；title 期
  obj tile 不在 seg0 scene 內（hit=0、miss 累積 264），符合預期——
  scene 選擇（title/attract/各關切換）未做，seg0 背景目前強制顯示。
- **速率是 FB 路線的硬限制**：MAME 下 test frame 23 renders/300 vblank
  （≈4.6 fps）、live 純背景 81/600（≈8.1 fps）。logic 不掉幀（slave
  非同步），但畫面更新率不可接受為最終版——MD plane 上傳（§6）是
  正規下一步；本里程碑的 packet/scene/CRAM 格式即為其輸入，不浪費。

## 1. 架構與格式

```
master SH-2 (vint): logic -> gfx_master_vint()
    flip 完成偵測 / CRAM shadow 上傳 / FB flip
    每 2 vblank 快照 packet[seq&1]: obj buffer 2KB + palette page0 1KB
    + s2/s3 scroll regs -> SDRAM spare (cache-through)
slave SH-2: gfx_slave_main()  (render_gfx.c, .hot SDRAM 執行)
    等 packet + FB free -> fb_clear -> blit plane B (s3) -> plane A (s2)
    -> sprites (obj 逆序, entry0 最上) -> CRAM shadow -> ready
```

- **卡帶佈局**（4MB，免 SSF）：md 0x0、sh2 lo 0x8000、prg 0x80000、
  hot 0x180000（9,920 B：run.o+render.o）、rom 0x1826C0（1,296,820 B，
  結束 0x2BF074）、test packet 0x2F0000（僅 test build）、
  **s1seg0 scene.img 0x300000**（1MB，正好填滿；sprtab entry 本就編碼
  `0x300000+pos`，WBG1 blob 在 +0xC0000）。seg1 進來需 SSF banking。
- **CRAM**（packed-pixel 256）：0 backdrop、1–60 背景
  （`1+line*15+(pen-1)`，色由 WBG1 header MD 9-bit 展 5-bit）、
  61–242 sprite 精確色（hash 去重、滿槽最近色 + 計數）、243–255 保留。
  test frame 用 102 槽、overflow 0；M7A census sprites+HUD 143–171，
  HUD 進來仍在 182 槽內。
- **座標**：中心裁切 384→320（arcade x 32..351，同 WoF）；
  camera `s2x+96-base8x*8-x0*8`（M8B tilerec 公式，seg0 base8
  s2=(0,98) s3=(0,224) 寫死在 scene descriptor，之後各 scene 一筆）。
- **blit**：背景 pen-pair expand/mask 表（4 line × 256，slave 開機建）、
  word 合併含奇數 x 移位路徑、邊緣 cell per-pixel clip、flipX/Y；
  sprite 同法 word-pair、pen15 透明、r0/r1 裁列、多 tile code 步進
  同 host renderer（M6B）。SDRAM spare map 在 `render_gfx.c` 檔頭
  （packet×2 / CRAM shadow×2 / expand+mask 4KB / lut / hash / flags，
  0x06033000 起共 16KB，hot 上限 build 檢查 <0x3000）。
- **整合點**（給 coordinator 合併 pad/聲音分支）：新增
  `sh2/render_gfx.{c,h}`；`main_m10.c` 改動僅：include、master_vint
  logic 後呼叫 `gfx_master_vint(obj,pal,s2x,s2y,s3x,s3y)`、slave_main
  改呼叫 `gfx_slave_main()`、hot copy 改 cache-through 目的址且
  `gfx_init_master()` 必須在 copy 之後（其程式在 .hot）、COMM8=0x4B10；
  `sh2.ld` .hot 加 `*render.o(...)`；mkrom/verify 加 scene slot 且
  rom offset 依 hot.bin 大小動態計算。COMM 通道未新增佔用
  （pad COMM0、狀態 COMM8/10/12/14 同 M9），與 pad/聲音分支無衝突，
  唯 slave 已被 renderer 佔用（聲音 PWM/CMD 中斷 handler 仍空，可共存）。

## 2. 產物與建置

- `work/m10rom/`（M9 副本演進，m9rom 未動）：`build.sh [live|test]`、
  `sh2/{main_m10.c,render_gfx.c,render_gfx.h,...}`、`tools/{mkrom,verify}.py`、
  `test/test_packet.bin`（frame 2400 obj+palette+regs，私人）。
  split 物件有快取檢查，重建約 10 秒（首次全編約 6 分鐘，含平行負載）。
- ROM：`kotr32x_m10.32x` SHA-1 `cac492db6b7845ef372ce7b6560391f49cee09ef`、
  `kotr32x_m10_test.32x` SHA-1 `1824eb6805ebc71c40efb495f566f02f6fea0012`，
  結構驗證皆 26/26 PASS。lo text 4,092 B、bss 2,076 B、sh2.bin 4,928 B
  （render_live 移除後 lo 反而寬裕）、hot 9,920 B。
- `work/m10gfx/`：`compare_m10.py`（expected/host/MAME 三方對照）、
  `compare_m10_test2400.png`（MAME/host/expected/32X/diff 五聯）、
  `m10_test2400_shot.png`、`m10_live_frame1200.png`、capture2400
  （regs/bot log；raw gfxram 已依慣例刪除，重擷取指令見 §3）。
- `work/m10emu/`：probe/run_mame（M9 版路徑調整）、live/test log 與截圖、
  syms。MAME 執行中途 VM 重啟使 `/usr/games/mame` 消失，已以 apt cache
  .deb 還原（含缺失的 Qt5/SDL2-ttf 等 library），版本仍 0.264。

## 3. 驗證方法與數字

test frame 來源：以 M8B 同參數（3P god/maxlevel、狀態操控）重擷取
frame 2400，regs 與 M8B 逐字相同、arcade snapshot 與 M8B 100% 相同，
證明確定性。重擷取：`mame/run_coverage.sh 42 work/m8gfx/m8_use_capture.lua`
加 env `M6_SNAP_FRAMES=2400 KOTR_PLAYERS=3 KOTR_GOD=1 KOTR_MAXLEVEL=1
KOTR_STAGE=0 KOTR_START_FRAME=360 KOTR_SELECT_FRAME=900 KOTR_GAME_FRAME=2100`
（rompath 需含 roms_extra placeholder，run_coverage.sh 已處理）。

test ROM MAME（frame 600）：`lframes=0x1DB vcount=0x227`（1:1）、
`logic_missed=0 dbg_bad=gfx_bad=0 scene_ok=1`、obj 130、
sprite hit 111/render、miss 3/render（皆空白 tile code 0x808，
sprtab entry=0 正確跳過）、CRAM sprite 槽 102、overflow 0——
與 host expected 逐項相同。

像素對照（中心裁切 320×224，`compare_m10.py`）：

| 對照 | exact | RMSE | 判讀 |
|---|---:|---:|---|
| 32X shot vs expected（同演算法） | **100.00%** | 0.00 | blit/CRAM/flip 全對 |
| shot vs host 原版：背景可見區 | 0.00% | 12.38 | MD 量化+DAC（M7A ΔE 10.27） |
| shot vs host 原版：sprite 區 | 5.39% | 2.40 | 純 5-bit DAC 色階 |
| shot vs host 原版：非 HUD | 0.64% | 11.65 | HUD 未畫已排除 |
| shot vs MAME arcade（非 HUD、除白閃） | 0.00% | 16.79 | 含 god 白閃與量化 |
| host vs MAME（M8B 參考，中心裁切） | 94.16% | 33.25 | 白閃剪影為主 |

live ROM MAME（frame 1200）：`lframes=0x432 vcount=0x47E`、
missed/bad 皆 0、obj 15（title 期，tile 全 miss 如預期）、
render/flip 124/123、截圖村莊背景正確（camera s2x=-64）。

## 4. 踩到的兩個 bug（已修，整合時勿回退）

1. **SDRAM spare map 重疊**：COL_HASH（+0x3800..0x4000）蓋住 shared
   flags（原 +0x3C00），每幀清 hash 把 pipeline state 清零——背景對、
   sprite 大多消失、counters 異常。flags 移至 +0x3600 空隙。
2. **.hot 內函式在 copy 前被呼叫**：render 移入 .hot 後
   `gfx_init_master()` 仍在 hot copy 前呼叫，執行未初始化 SDRAM →
   DREQ write、MAME segfault、master 卡 vcount=3。init 移到 copy 後
   即正常；hot copy 目的址同時改 cache-through（slave 執行該區）。
   修正後 hot 版與 cart 版 counters/像素完全相同、速率相同——
   瓶頸在 FB/cart 資料 bus，不在 code 位置；保留 hot 版（WoF 式）。

## 5. 未驗證與已知缺口

- 實機：FB flip/CRAM 時序、cart wait state 下的 render 率、slave
  cache 行為（packet/flags/CRAM shadow 已全 cache-through，counters
  為一般 bss，probe 讀值可能落後一幀量級）。
- scroll1 HUD 未畫（s1 pack + code→body 索引在 recipe，待接）；
  scene 選擇未做（seg0 強制，title/選角/結局會錯背景，attract demo
  進 Stage 1 後才對齊；需 mode/stage 偵測 + bgon 概念，同 WoF）；
  seg1 與其餘關卡未進 ROM（SSF banking 或分段載入）；
  priority cell（s2 attr 高 bit，seg0 174 cell）未做前景重畫；
  dynamic cell（seg0 s2 53/s3 48）未做覆寫；palette drift 本關為 0。
- render 率 4.6–8.1 fps（MAME）為 FB 路線量測值；未做 master/slave
  分半繪製或背景快取優化，因為 MD plane 路線直接消除背景成本。

## 6. 下一步：MD plane 上傳（正規路線）設計要點

- 分工不變：MD plane A=s2、B=s3（WBG1 blob 已在 scene+0xC0000，
  MD 側經 1MB window 0x900000 看 cart 0x300000，同 WoF
  `0xA15104=3`）；32X FB 只畫 sprite+HUD（slot0 透明露出 MD plane，
  CRAM 背景 60 槽釋放給 sprite/HUD）。packet 格式可沿用，slave
  render 去掉 blit_plane 兩行即是 sprite-only 版，預估回到 WoF 量級。
- MD 側需 WBG1 window streamer（WoF bg.c：42×29 cell 視窗、VRAM
  tile cache 1,712 refcount、64×32 name table wrap、h/v scroll
  vblank 寫入）。本機只有 m68k binutils、無 m68k gcc：選項
  (a) 以 asm 寫簡化版 streamer（cache/refcount 是主要複雜度）、
  (b) 建 m68k gcc 工具鏈移植 bg.c 邏輯（自寫，不複製 WoF 碼）、
  (c) SH-2 預算 window 並經 COMM 串流給 MD 寫 VRAM（MD 只做搬運，
  但 COMM 頻寬與 vblank 預算需量測）。建議先評估 (b) 工具鏈成本，
  其餘里程碑 MD 側（聲音 Z80 播放器接線）也會受益。
- COMM 協定建議（屆時需與 pad/聲音分支協調）：比照 WoF
  COMM2=bgon+seq+s3y、COMM4=s2x、COMM6=s2y+seq、COMM14=s3x，
  現行狀態通道 COMM10/12/14 退回 probe symbol 讀取；camera 以
  flip seq 對齊（MD 在對應 vblank 寫 scroll，避免背景/sprite 錯幀）。

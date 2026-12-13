# KotR 32X Milestone 10D — 三線整合（pad + gfx + sound 單一 ROM）

日期：2026-12-12。私人研究、非商業、不可散布；BIOS 由 提供
（`work/m8emu/roms/32x.zip`），僅本機驗證。結束時 `knights.zip`
SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git
乾淨（HEAD `a351c29`，未修改）。

## 結論先行

- **三線整合為單一 ROM 並通過 gameplay 長跑**：`work/m10int/`
  （基底 m10rom gfx 樹 + m10pad 的 `pad_kotr.h` + m10snd 的 MD boot/
  latch queue），ROM `kotr32x_m10d.32x` 4,194,304 B，SHA-1
  `a8491a04d9aa8777feddc98f4a523fc5b9a7a2c6`，結構驗證 **36/36 PASS**，
  重建可重現（同 SHA-1）。
- **cart 衝突仲裁**：scene.img 保留 0x300000（sprtab entry 編碼該位址，
  不可搬）；BGM blob 搬到 sh2.bin 與 prg.bin 之間的空隙 **0x20000**
  （343,928 B，結束 0x73F78 < 0x80000），Z80 bank 4–14。blob 本體與
  M10C 版逐字節相同（SHA-1 `d87508fe…`），只有 player index 的 bank
  欄位重算。免 SSF、免分段載入。
- **長跑（MAME 0.264，scripted pad，4,799 幀 / 80 秒，WAV 同步錄製）**：
  coin/start→選角→Stage 1 gameplay 全程 `logic_missed=0`、`dbg_bad=0`、
  `gfx_bad=0`，logic 與 vblank 1:1（差恆定 77–78），obj 最高 134，
  真 tile 背景+sprite 截圖證據（§4）。
- **BGM 隨 gameplay 切換出聲**：attract 靜音 → coin/start 後 cmd00 →
  選角後 cmd1A → Stage 1 cmd01 主題 → gameplay 中段 cmd1D 事件曲 →
  回 cmd01。WAV 12 秒起 AC RMS 約 170–300 連續無空隙（電平仍低，
  見已知限制）。
- render 率 gameplay 區間 **4.46 fps**（223 renders / 2,999 vblank），
  與 M10B 的 4.6 fps 量級一致；logic 不掉幀。FB 路線硬限制不變，
  MD plane 上傳仍是正規下一步。

## 1. 衝突仲裁

| 資源 | M10A pad | M10B gfx | M10C sound | M10D 仲裁 |
|---|---|---|---|---|
| cart 0x300000 | — | scene.img 1MB（sprtab 硬編碼） | BGM blob 344KB | scene 保留；**BGM → 0x20000**（sh2/prg 空隙，bank 4–14） |
| cart 0x6000 | — | — | Z80 player 8KB | 不變（md.bin 2,834 B < 0x6000） |
| COMM0 | pad（MD vblank 寫） | 未用 | 未用 | pad |
| COMM2 | 未用 | 未用 | sound cmd seq<<8\|cmd | sound |
| COMM4/6 | cpu_bad | cpu_bad | cpu_bad | cpu_bad |
| COMM8 | 狀態 "MA" | 狀態 0x4B10 | 狀態 "K:" | **0x4D44 "MD"** |
| COMM10/12/14 | 狀態 | 狀態 | 狀態 | 狀態（lframes/snd_count/vcount） |
| slave SH-2 | idle | renderer 佔用 | idle（PWM 未做） | renderer；sound 走 MD Z80，不搶 slave |
| master SH-2 | pad_frame | packet 快照/flip | latch queue drain | 三者同在 vint：logic（含 pad）→ snd drain → gfx 快照 |
| lo 空間 | 只剩 368 B 警告 | render_live 退役，寬裕 | .bss 距上限 708 B | **.bss 結束 0x06002D9C，剩 4,708 B**（gfx 基底使 pad 警告消失） |
| MD boot.s | jump table 修正 | 標題字 | snd_init + 主迴圈轉發 | 以 snd 版為底 + **pad jump 修正** + 標題 M10D |
| MD vblank | pad 讀取（修正後才跑） | 無 MD 工作 | pad 段未改 | pad 讀取；sound 轉發在 MD 主迴圈，不佔 vblank |

關鍵判斷：

- **BGM 搬家而非 scene**：scene sprtab entry 編碼 `0x300000+pos`、
  WBG1 在 +0xC0000，搬 scene 要重打包且未來 MD plane streamer 也預期
  該位址；BGM pack 本就把 `SND_BASE` 設計為參數（M10C §1），且
  0x20000 空隙（sh2.bin 結束 0x9544、prg 起 0x80000）有 384KB，
  blob 344KB 放得下還剩約 41KB。Z80 bank window 讀 MD direct map
  （M10C probe_map 已證），bank 4–14 無特殊問題——長跑實測
  playing 時 bank 4→5 跨 bank 正常、cmd1A/1D 在 bank 14 正常。
- **lo 空間不需搬移**：pad 的 368 B 警告是因為其基底含 M9
  render_live；gfx 基底把 render 移入 .hot 後 lo 只剩
  crt0/main/libgcc，加 pad_frame + snd queue 後仍剩 4,708 B。
- **slave 共存無衝突**：sound 的 Z80 播放器在 MD 側，SH-2 只做
  latch queue（master vint 每幀最多送一筆 COMM2）；OKI PWM 未做，
  未來若上 slave PWM 中斷需再與 renderer 仲裁（M10B 已註記
  PWM/CMD handler 仍空）。

## 2. Cart 佈局表（最終）

| 位址 | 內容 | 大小 | 結束 |
|---|---|---:|---|
| 0x000000 | md.bin（header+boot，含 pad jump 修正+snd 轉發） | 2,834 | 0x000B12 |
| 0x006000 | Z80 player image（index bank 已重算 4–14） | 8,192 | 0x008000 |
| 0x008000 | sh2.bin（lo → SDRAM 0x06001000） | 5,444 | 0x009544 |
| 0x009544–0x01FFFF | 0xFF padding（92,860 B） | — | — |
| **0x020000** | **BGM spread streams（cmd09 替代版）** | **343,928** | **0x073F78** |
| 0x073F78–0x07FFFF | 0xFF padding（約 41KB） | — | — |
| 0x080000 | prg.bin（街機程式） | 1,048,576 | 0x180000 |
| 0x180000 | hot.bin（run.o+render.o → SDRAM 0x06030000） | 10,012 | 0x18271C |
| 0x18271C | rom.bin（翻譯碼，cart 執行） | 1,296,820 | 0x2BF0D0 |
| 0x2BF0D0–0x2FFFFF | 0xFF padding（266,032 B；未來 seg1/SSF 或 HUD pack 可用） | — | — |
| 0x300000 | s1seg0 scene.img（sprtab + WBG1 @+0xC0000） | 1,048,576 | 0x400000 |

SDRAM 佈局不變（layout.h）：lo 0x06001000–0x06003FFF（.bss 結束
0x06002D9C）、G90 0x06004000、G92 0x06012000、WRAM 0x06020000、
hot 0x06030000（render packet/CRAM shadow 在 0x06033000 起 spare）。

## 3. 產物與建置

`work/m10int/`：

- `build.sh`：pack（sndpack，SND_BASE=0x20000）→ split 物件（快取）→
  main+render 連結（lo/hot 上限檢查、.bss 餘量報告、syms 產出）→
  MD boot（md_vblank 符號產出供 verify）→ mkrom → verify。
  SH-2/MD 編譯 0 warnings（僅既有 RWX LOAD segment 警告）。
- `sh2/main_m10.c`：gfx 版 + pad include/呼叫 + snd queue/drain +
  COMM8=0x4D44 + 標題 M10D；`sh2/pad_kotr.h`、`sh2/render_gfx.{c,h}`
  原樣沿用。
- `md/boot.s`：snd 版 + jump table 修正（md_vblank 前加一 `md_rte`、
  表尾加一，46 項；註解標明不可移除）+ 標題/BGM 位址註解更新。
- `sndpack/`：M10C pack.py + player asm，`SND_BASE=0x20000`、
  結束斷言改 `<0x80000`；產出 `bgm_streams.bin`（與 M10C 逐字節
  相同）、`z80_player.bin`（SHA-1 `75f443f4…`，index bank 不同）、
  `pack_manifest.json`。
- `tools/mkrom.py` / `tools/verify.py`：整合佈局 + 重疊防護；
  verify 36 項含 jump[29]→md_vblank 精確檢查（舊 verify 只查
  jump 存在，錯位時也會 PASS）、z80 index bank 範圍、兩段 padding。
- `probe_int.lua` / `run_mame.sh` / `analyze_run.py`：長跑注入+統計+
  WAV 分析。ROM/WAV 僅供 本人研究，不散布。

## 4. Gameplay 長跑（MAME 0.264，Xvfb，soft video，SDL dummy + wavwrite）

排程同 M10A 並延長：START 幀 600–615 → Right 900–959 → A 1000–1029
（選角）→ 1200 起 gameplay（Right 為主、周期 A 攻擊/B 跳/Down+Right），
`seconds_to_run 80`，實際跑至幀 4,799（log 每 300 幀一筆至 4500，
截圖含 4799）。統計：SH2 符號（`build/syms_m10d.txt`）+ MD 計數器
0xFFFC00 + Z80 mailbox/vars + WRAM tasks/stage。原始 log
`m10int/m10d_run.log`、WAV `m10int/m10d_run.wav`（80.0s/48kHz 立體聲）、
截圖 `snap_int/32x/`，精選 `m10d_charselect_f720.png`、
`m10d_stage1_f2400.png`、`m10d_stage1_f3600.png`、`m10d_stage1_f4799.png`。

| 幀 | lframes | vcount | missed/dbg/gfx | renders | obj | MD fwd/drop/oki | Z80 |
|---:|---:|---:|---|---:|---:|---|---|
| 300 | 174 | 251 | 0/0/0 | 15 | 0 | 0/1/0 | idle（attract F0 被丟棄） |
| 720 | 592 | 669 | 0/0/0 | 53 | 0 | 1/3/6 | cmd00 playing bank4（選角） |
| 1200 | 1072 | 1149 | 0/0/0 | 97 | 1 | 2/4/155 | cmd1A playing bank14 |
| 1500 | 1369 | 1447 | 0/0/0 | 160 | 50 | 4/6/260 | cmd01 playing bank4（Stage 1） |
| 2400 | 2269 | 2347 | 0/0/0 | 229 | 134 | 4/83/700 | cmd01 bank5 |
| 3300 | 3170 | 3247 | 0/0/0 | 296 | 116 | 5/168/1097 | cmd1D bank14（事件曲） |
| 3600 | 3468 | 3546 | 0/0/0 | 321 | 39 | 6/181/1226 | cmd01 bank5（主題回歸） |
| 4500 | 4368 | 4446 | 0/0/0 | 383 | 109 | 6/240/1686 | cmd01 bank5，ovf=1（見下） |

- **logic**：全程 `logic_missed_g=dbg_bad=gfx_bad=0`；vcount−lframes
  恆定 77–78（1:1，差為開機偏移）；pad_frames 與 lframes 同步，
  coin 脈衝觀測 9 幀（3 為載入期雜訊，淨 6）、start 15 幀（淨 12，
  兩段脈衝），與 M10A 設計逐幀吻合；stage 全程 00（Stage 1），
  tasks 呈戰鬥型態持續變化，p1 解碼 Right 於按住期間出現。
- **gfx**：render/flip 同步（4500 幀皆 383）；gameplay 區間
  （1500–4500）223 renders / 2,999 vblank = **4.46 fps**；
  spr hit/miss 累計增量 15,630 / 1,080（hit 率 93.5%，miss 含
  空白 tile 與非 seg0 tile）；CRAM sprite 槽最高 78、overflow 0；
  scene_ok=1。截圖：村莊背景隨 camera 捲動、玩家與敵兵真 sprite
  交戰（f2400 劍兵圍攻、f4799 已推進至下一段場景）；選角期
  （f720）仍顯示 seg0 村莊背景（scene 選擇未做，預期內）。
- **sound**：MD rx/fwd/drop = 246/6/240（SFX/語音 cmd 如 0x42/0x2B/
  0x57 計數丟棄，待 PWM/YM 借槽）；snd_q_drop=0（SH-2 queue 未溢位）；
  OKI ring drain 累計 1,686 事件，Z80 ovf 於幀 4200–4500 間變 1
  （ring 曾溢位一次，MD drain 約 20ms 節流在重負載下偶爾跟不上；
  不影響 FM 播放，PWM 接上後需重估 drain 頻率）。
  BGM 序列（probe 每 300 幀取樣，轉換點為區間）：
  attract F0 丟棄 → 幀 600–720 間 cmd00（coin/start，選角音樂）→
  990–1200 間 cmd1A（選角決定後）→ 1200–1500 間經一筆未取樣到的
  轉發後 cmd01（Stage 1 主題，bank 4→5 跨 bank）→ 3000–3300 間
  cmd1D（gameplay 事件）→ 3300–3600 間回 cmd01。
  WAV：0–11s 除首秒 DC step 外 AC RMS=0（attract 靜音）；12s 起
  （cmd00）每秒 AC RMS 168–302、peak AC 約 600–1,100，連續至 79s
  無空隙/爆音；DC 約 −13,100（32X PWM DAC idle，同 M10C）。
  Stage 1 主題段（約 25–54s）RMS 約 186–276，與 M10C test ROM
  cmd01 錄音（RMS 約 242）同量級——電平低 21dB 的待定問題不變，
  本次未做 gain staging。

## 5. 已知限制（整合後仍在）

- **render 率 4.46 fps**（MAME，gameplay）：FB blit 路線硬限制，
  logic 不掉幀但畫面更新不可接受為最終版。下一步 MD plane 上傳
  （M10B §6 設計）；屆時 COMM 協定需再仲裁（bgon/scroll 通道與
  現行 COMM2 sound、COMM10/12/14 狀態的取捨）。
- **電平低約 21dB 待定**（M10C）：TL boost / PWM 混音 gain staging
  未做；cmd09 替代版（drop ch6+ch3）試聽定案未定，換 bundle 重打包
  即可切換（可逆）。
- **OKI 無鼓**：ring 事件已 drain 計數（長跑 1,686 筆，ovf 一次），
  SH-2 PWM 混音未接；SFX/語音 cmd（長跑丟棄 240 筆）未發聲。
- **HUD/scene 選擇未做**：scroll1 HUD 未畫；seg0 背景強制顯示，
  title/選角/結局背景錯誤（f720 截圖即證）；seg1 以後關卡未進 ROM
  （需 SSF banking 或分段載入；cart 只剩 rom 後 266KB + BGM 後
  41KB 空隙）；priority/dynamic cell 未做（截圖地面偶見深色塊）。
- 未驗證：實機（pad TH 時序、cart wait state 下 render 率、Z80
  busreq 延遲、YM busy、PAL tempo）、pad 2/Team Player、continue
  流程、pause 選單、credit 變數定位、fade/tempo 指令語意
  （F0/F2 目前丟棄；長跑中 F0 出現在 cmd1D 前後，未誤觸 stop）。

## 6. 下一步建議

1. 試聽 `m10d_run.wav`（gameplay 實錄）定電平與 cmd09 版本；
   同時確認 cmd00/1A/1D 的曲目對應是否符合街機經驗。
2. MD plane 上傳（render 率正規解）：先評估 m68k gcc 工具鏈
   （M10B §6 選項 b），COMM 協定與本報告 §1 表一起仲裁。
3. OKI PWM 混音接 ring（slave 中斷與 renderer 共存設計 + drain
   頻率重估，ovf=1 為依據）。
4. scene 選擇（mode/stage 偵測 + bgon）與 HUD pack 接入；
   seg1 進 ROM 前先定 SSF 策略（BGM 搬家後 cart 空隙只剩約 307KB）。

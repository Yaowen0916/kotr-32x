# Knights of the Round 32X — Milestone 11 子任務 C：OKI 鼓 + SFX（PWM）

日期：2026-12-12。授權繼續、BGM 已確認 OK。私人研究、非商業、
不可散布；`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨未修改。
未碰 render/HUD 平行任務、PEVIL、SWD2、TMix。以 M10 整合 ROM
（`work/m10int/`）為基準，產出在 `work/m11snd/`。

## 結論先行

- **OKI 鼓 + SFX 全部出聲，與 BGM 混音不破音**：MAME 80 秒 gameplay
  長跑（同 M10D 排程）logic_missed=dbg_bad=gfx_bad=0；gameplay
  25–75s AC RMS **1292**（M10D BGM-only 240）、peak **4402**
  （無削波，crest 10.7 dB）、<200 Hz 能量佔比 49.5%（BGM-only
  27.8%，鼓的低頻）。ROM `work/m11snd/kotr32x_m11c.32x` SHA-1
  `cd5ad683…`，結構驗證 **39/39 PASS**，重建可重現（同 SHA-1）。
- **SFX 不需 YM 借槽**：sndref 逐 cmd 掃描（0x20–0x74，4 秒/cmd）
  證明絕大多數 SFX 是單一 OKI phrase 觸發；僅 9 個 YM2151 合成
  SFX（0x44/48/56/57/59/63/67/68/69），離線渲染 + ADPCM 編碼成
  pack 內 phrase 79–87，同一 PWM 路徑播放（force-steal voice 2）。
  長跑 SFX 235 筆全數路由（M10D 丟棄 240 筆），含 YM 類
  0x48/57/68/69 實測觸發；MD drop=0、OKI 事件轉發 1680/1680、
  ack timeout drop=0。
- **電平保守配平**：說音樂 OK，FM 側不動（不做 TL boost）；
  PWM 增益按街機參考混音比例配平後再 -2.5 dB（見 §4），
  soft-knee 防瞬態削波。
- **代價**：slave PWM IRQ 使 render 率 4.46 → ~3.3 fps（MAME 量測，
  變異大）；MD plane 整合後 slave 負載改變需重估。Z80 ring ovf=3
  （M10D ovf=1，3 筆鼓事件遺失，不影響播放）。

## 1. SFX 查證（sndref 掃描）

DynastyWars `dw/ref/sndref`（CPS1 Z80 + YM2151 ymfm + OKI6295，
唯讀參考，/tmp 建置）逐 cmd 錄 OKI 事件：

- 0x20–0x74 共 85 cmd：70 個單一 OKI 觸發（phrase + chan/vol，
  驅動送兩次、busy-ignore 吸收第二次）、5 個 loop retrigger
  （0x45 週期 2639 ms、0x46 673 ms、0x64 429 ms、0x6E 344 ms、
  0x71 52 ms；SEQ 實測只有 0xF0 能停，BGM cmd/空 cmd 不能）、
  9 個 YM 合成（上列）、6 個無聲（0x38/4F/53/54/5B/72）。
- 表格產出 `work/m11snd/sh2/sfx_tab.h`（phrase/chanvol/loop_ms）。
  SFX chanvol 分佈 voice 0–3 皆有、vol 0–2；BGM 鼓主要 voice 0/1，
  共用 4 voice、MSM6295 busy-ignore 語意（M7C 定案）。

## 2. OKI pack（`tools/mkoki.py`）

- 佈局 = 街機 OKI ROM 原樣至最後 phrase（表 128×8 B + ADPCM
  0x400–0x3A916，M7C 量測），尾加 9 個 YM SFX phrase 79–87
  （sndref 以 OKI 率 7576 Hz 渲染、MSM6295 ADPCM 貪婪編碼；
  sig = wav/14.4 使 vol-0 播放還原參考電平；表 entry byte6=1
  標 force-steal）。總計 **261,381 B**，放 cart **0x2C0000**
  （rom.bin 結束 0x2BF0D0 與 scene 0x300000 之間的空隙，
  結束 0x2FFD05，餘 757 B；mkrom 有重疊斷言）。
- 重建需 sndref（`SNDREF` 環境變數，預設 /tmp/m11ref/sndref）；
  build.sh 在 oki_pack.bin 存在時跳過重產。

## 3. 播放路徑

```
BGM 鼓: Z80 ring -> MD drain (~2.5ms, staging 後 busrel)
        -> COMM12 packed event -> master main -> drum queue
SFX:    SH-2 latch queue (vint 路由) -> sfx queue
        -> slave SH-2 PWM timer IRQ (TM=4, 22.0kHz/4) 混音
        4 voice ADPCM 解碼 + 線性內插升採樣 -> PWM mono FIFO
```

- **指令路由**（master vint）：SFX 0x20–0x74 全數即時入 PWM 佇列；
  BGM 0x00–0x1F 照舊 COMM2/Z80（每 vblank 一筆）；0xF0 = 全停
  （PWM voice/loop 停 + 以 0x1F 轉發 BGM stop，街機語意）；
  0xF1–0xFE（pause 等）計數丟棄同 M10；≥0x75 alias 以 mod 0x75
  正規化（m5 掃描）。長跑 MD rx/fwd/drop = 17/17/0。
- **COMM12 改作鼓事件**（原 snd_count 狀態，整合需知）：
  `0x8000 | phrase<<7 | chanmask<<3 | vol`（vol cap 7；stop 用
  phrase 0x7F + chanmask=停的 voice）。MD 等 COMM12 清除 ack，
  有界等待、timeout drop+計數；事件先 staging 到 MD RAM 再
  busrel 後轉發，Z80 不被 ack 等待卡住。COMM10/14 狀態不變。
- **餵 FIFO 方式**：先試 Doom 32X 的 DMA/DREQ（CHCR 0x18D1/0x1811
  兩版）：MAME 0.264 的 SH-2 DMA 不受 DREQ 節流、瞬間傳完
  （量測 8374 buffers/12s vs 預期 688，樣本在 1-deep FIFO 被丟，
  靜音期 649 Hz 方波），無法產生 MAME 證據，棄用。改 slave PWM
  timer IRQ（TM=4，每 IRQ 填 4 樣本，CTRL=0x0485、CYCLE=1045
  NTSC 22.0 kHz、center 522）：preempt renderer，master logic/
  vint 不阻塞。crt0 slave intmsk CMD→PWM（0x02→0x01），
  slave_main 設 SR I=5。TM 為單一常數可調（TM=3/8 皆試過，
  render 率差異在量測變異內；TM=4 取 FIFO 深度保守值）。
- **跨 CPU 佇列**在 SDRAM spare cache-through 區
  （0x2603E000 起：sfx/drum queue + head/tail，0x2603E800 cmd
  histogram；render GFX_RAM 用至 0x0603A000，無重疊——整合時
  HUD/render 勿佔 0x0603E000–0x0603E900）。counter 以
  cache-through 寫入供 probe 讀。
- loop SFX 由 IRQ sample-count deadline retrigger，0xF0 取消。
- lo .bss 結束 0x06003868，剩 **1,944 B**。

## 4. 電平 gain staging（保守，記錄）

- FM 側不動：已確認音樂 OK，不做 TL boost；M10 的「低
  21 dB」是相對離線參考的絕對值，實際聽感以 為準。
- 街機參考（sndref cmd01）：OKI 鼓 RMS 2801 vs 8ch FM 490
  （gain OKI 0.9/FM 0.35）；6ch FM（M7 gain 0.493）約 598，
  鼓/FM 比 4.7 倍。MAME BGM-only RMS 240 → 鼓目標 RMS 約 1150。
- MAME PWM DAC 斜率實測 6.4 WAV 單位/pulse 單位（center 522 →
  DC -9640、pulse 0 → -12980；靜音 RMS=0 無 buzz）。
  gain 1/32 實測 gameplay RMS 1506/peak 4548（略熱 +2.2 dB）；
  定案 **3/128**（-2.5 dB 保守）+ dev>384 soft-knee 壓縮，
  最終 RMS 1292/peak 4402。SFX 單 voice peak 亦受 soft-knee
  限制，不破音。實機 DAC/FM 相對電平未驗證。

## 5. MAME 證據（0.264，80 秒長跑，同 M10D 排程）

`work/m11snd/m11c_run.wav/.log`、`analyze_m11.py`：

| 幀 | lframes | missed/dbg/gfx | renders | pwm trig/busy/sfx | MD fwd/drop/oki | Z80 |
|---:|---:|---|---:|---|---|---|
| 300 | 174 | 0/0/0 | 13 | 0/0/0 | attract 靜音 | idle |
| 720 | 592 | 0/0/0 | 45 | 2/2/0 | cmd00 選角+鼓 | playing bank4 |
| 1500 | 1369 | 0/0/0 | 134 | 108/106/2 | 8/0/260 | cmd01 bank4 |
| 2400 | 2269 | 0/0/0 | 184 | 336/331/79 | — | playing |
| 4500 | 4368 | 0/0/0 | 297 | 815/822/235 | 17/0/1680 | cmd01 bank5 ovf=3 |

- SFX histogram（4500 幀）：42:46（打擊）、51:110、5E:16、
  2D:13、50:12、69:12（YM）、2B:6、61:4、3C:4、68:2（YM）、
  34:2、20/41/47/48/4C/52/57 各 1（48/57 為 YM）。
- WAV 每 10 秒 RMS：t10 靜音 0 → t20 691 → t30 1333 → t40 1686
  → t50 1166 → t60 1513 → t70 1020；DC 約 -9363（PWM center
  偏移，M10D 為 -13106）。BGM 切換序列同 M10D（cmd00→1A→01→
  1D→01，MD fwd 17 筆含 F0 轉發的 stop）。
- busy-ignore 822 ≈ trig 815：鼓事件多為雙 voice 觸發且一聲道
  忙碌（街機原版同語意，M6 量測每鼓點驅動兩 voice）。
- pwm_underrun 計數器語意為「IRQ 入口 FIFO empty flag」
  （MAME FIFO 深度=TM，IRQ 時剛好排空，幾乎恆真），
  不是真 underrun 證據，僅供診斷。

## 6. 差異清單（供整合，對 `work/m10int/`）

新增：
- `sh2/pwm_oki.c/.h`（268+21 行：混音/IRQ/佇列/路由介面）
- `sh2/sfx_tab.h`（85 cmd 表）、`tools/mkoki.py`（pack 產出）
- `probe_m11.lua`、`analyze_m11.py`（probe 欄位 + WAV 分析）

修改：
- `sh2/main_m10.c`：vint 指令路由、COMM12 不再寫 snd_count、
  slave_pwm 接 pwm_irq、slave_main SR I=5、pwm_init/service、
  標題 M11C
- `sh2/crt0.s`：slave intmsk 0x02（CMD）→ 0x01（PWM）**（一行，
  整合時若 slave 需 CMD 中斷要合併）**
- `sh2/sh2.ld`：pwm.o text/rodata 入 lo
- `md/boot.s`：oki_drain 轉發 COMM12（staging+ack+計數）、
  drain 節流 20ms→2.5ms、標題 M11C（pad vblank 未動）
- `tools/mkrom.py`：OKI pack @0x2C0000 + 重疊斷言
- `tools/verify.py`：OKI region/gap 檢查（36→39 項）
- `build.sh`：pwm.o、mkoki、syms 加 pwm_*、OUT 改 m11c
- cart 佈局新增：0x2C0000 OKI pack 261,381 B（其餘同 M10D）
- COMM 仲裁變更：COMM12 = 鼓事件（原 snd_count 狀態）
- SDRAM spare 新增佔用：0x0603E000–0x0603E900（佇列/histogram）

未改：sndpack（Z80 player/BGM 串流逐字節相同）、render_gfx、
pad_kotr.h、scene/prg/hot/rom 佈局。

## 7. 未驗證與下一步

未驗證：實機（PWM IRQ/FIFO 深度 vs TM=4、DAC/FM 電平、PAL
cycle 未切換、slave IRQ 對實機 render 的影響）、loop SFX 實機
長鳴（長跑未觸發 loop cmd，retrigger 路徑未在 gameplay 驗證）、
0xF2 pause 語意（仍丟棄）、fade/tempo、鼓同步延遲（ring drain
2.5 ms + queue/IRQ 約 1–2 ms，量級 4 ms，未精密量測）、
cmd09 替代版（不變）、YM SFX 離線渲染與街機即時合成的音色差
（ADPCM 7.6 kHz 頻寬限制）。

下一步建議：(1) 試聽 m11c_run.wav 定鼓/SFX 電平（gain
單一常數 3/128 可調）；(2) 整合時與 MD plane render 一起重估
slave IRQ 成本/TM；(3) 實機驗證 PWM IRQ 路徑（若實機 FIFO
深度不足，TM 降至 3 或改 DMA/DREQ——DMA 版參數已記錄於
pwm_oki.c 註解）；(4) Z80 ring ovf=3 可再縮 drain 間隔或擴 ring。

# KotR 32X Milestone 11D — 三線整合（MD plane render + HUD/scene + OKI PWM）

日期：2026-12-12。授權繼續，音樂 OK。私人研究、非商業、
不可散布；BIOS/ROM/資產未散布。`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨
（HEAD `a351c29`，未修改）。未碰 PEVIL、SWD2、TMix、otvdm、EPUB。
整合樹 `work/m11int/`（以 m11a 為基底疊 m11hud + m11snd）。

## 結論先行

- **單一 ROM 整合完成**：`work/m11int/kotr32x_m11d.32x` SHA-1
  `9c7ebf707bcf219e7ce2738c1316df416fcac845`，結構驗證 **42/42 PASS**，
  重建可重現（同 SHA-1）。MD plane 背景（seg0/seg1 自動切換）、
  scroll1 HUD、選角 tilemap、sprite、Z80 BGM、OKI 鼓+SFX PWM
  全部同時運作。
- **cpu_bad `0x010CF6` 已修**：translator 補覆蓋（見 §3），自然排程
  長跑越過 M11A halt 點（frame 3600–3900 / lframes 3551）不 halt，
  進 seg1，`logic_missed=dbg_bad=gfx_bad=0` 全程。
- **Stage 1 Boss 長跑通過（god bot，WRAM 操控標明）**：9,000 幀，
  seg1 frame 3804 切換、Scorn 擊敗 frame 8058（stage 00→01，
  「STAGE 1 CLEAR / ARTHUR HAS DEFEATED SCORN」截圖），
  logic_missed=0、dbg_bad=0。
- **render 率（MAME）**：gameplay 輕載 ~20–24 fps、重載交戰
  ~15–17 fps（M11A sprite-only 37.2/30.0；HUD blit + slave PWM IRQ
  成本，見 §5）。logic 全程 1:1 不掉幀，背景 scroll 60 Hz。
- **聲音**：gameplay WAV AC RMS ~1200–1500、peak ~4500 無削波
  （同 M11C 量級）；鼓事件 MD 轉發 1805/1805（自然跑）、
  3506/3506（god 跑），drop=0；SFX 260/858 筆路由。

## 1. COMM 仲裁（核心衝突解法）

M11A camera 佔 COMM8/10/12/14，M11C 鼓事件佔 COMM12，HUD/scene
另需 mode/scene 通道給 MD streamer。仲裁如下，**不犧牲任何一線**：

| COMM | 用途 |
|---|---|
| 0 | pad（不變） |
| 2 | BGM cmd（不變） |
| **4** | **OKI 鼓事件** `0x8000\|phrase<<7\|chanmask<<3\|vol`，master 清除=ack。COMM4 正常運行時閒置（boot release slave 後為 0），只有 cpu_bad 會寫（bad PC 低字 + COMM6=0xBAD0）；halt 時覆寫待處理鼓事件無妨，probe 以 COMM6/dbg_bad 判 halt |
| 6 | cpu_bad marker 0xBAD0 |
| 8/10/12 | bg camera cam2x/cam2y/cam3x px（signed） |
| **14** | **packed**：bits 12–11 = `bg_mode*2+scene`（0/1 off、2 seg0、3 seg1、4/5 選角 tilemap=planes off），bits 10–0 = cam3y+256（cam3y 範圍 −256..1024，11 bits 足夠）。boot 清 0 = mode0，planes 開機即 blank |

MD 端（bg_plane.s 新增 `bg_switch`）：mode/scene 變化時 flush
tile cache（SLOT_OF/REFCT 清除、free stack 重建）、清兩張 name
table；target=2/3 時依 KS11 descriptor 載 seg0/seg1 WBG1 blob
（bank window 0x900000+offset）+ palette 重 parse。mode≠1 時
planes 保持 blank（warning/title 黑底、選角肖像在 FB、Stage 2+
黑底，同 M11B 語意）。VDP 寫入以 mask IRQ 包住，避免與 vblank
scroll 交錯。實測 switches：自然跑 4 次（off→tilemap→seg0→seg1），
god 跑 5 次（+Stage 2 off），poolmin seg0 275、bgovf=0。

## 2. Cart / SDRAM / .bss 佈局仲裁

- **Cart（4 MB，免 SSF）**：M11B combined scene（seg0+seg1+HUD+
  肖像 union 1MB）@0x300000，WBG1 seg0 offset +0xC0000 不變；
  M11C OKI pack 261,381 B @0x2C0000（rom.bin 結束 0x2BF810，
  gap 2,032 B；OKI 結束 0x2FFD05，gap 763 B，mkrom 有斷言）；
  BGM @0x20000 不變。test packet 由 0x2F0000（已被 OKI pack 佔）
  移到 scene spare +0xFB000（cart 0x3FB000，descriptor 前 19 KB
  全 0xFF 空隙），`build.sh test` 仍可用。
- **SDRAM spare**：採 M11B `GFX_RAM=0x06034000`（.hot 上限 16 KB；
  實測 hot.bin 11,788 B，margin 至 GFX_RAM 4,644 B）。spare map
  結束 +0x9A00，新增 BODY_SEEN pen-mask 快取 +0x9A00..0xA000，
  M11C PWM 佇列 @0x0603E000（=GFX_RAM+0xA000）不重疊。
  GRP group slot cache 重用已退役的 EXPAND/BMASK 區（+0x2400）。
- **lo .bss**：結束 0x06003874，剩 **1,932 B**（M11C 1,944，
  HUD counters 佔 12 B）。md.bin 5,222 B（上限 0x6000）。
- **CRAM**：FB 顏色全帶 priority bit15（sprite+HUD+tilemap），
  slot 1–254 全給 FB（背景在 MD plane，不再預留 1–60）；
  HUD 顏色先預留（hud_alloc）。實測 cram_used 最高 ~134（選角）、
  gameplay 63–79，overflow=0。
- **slave 分工**：slave 同時做 FB blit（sprite 快路徑 + HUD +
  tilemap）與 PWM timer IRQ 混音（TM=4，crt0 intmsk PWM-only，
  SR I=5 preempt renderer）；master logic + snapshot/flip +
  COMM4 鼓轉發（pwm_service）；MD pad/sound/bg streamer。
  PWM IRQ 實測 ~5,500 IRQ/s，成本反映在 render 率（§5）。

## 3. cpu_bad 0x010CF6 覆蓋缺口（已修）

根因：`0x10C40` jump table（`move.b ($4,A0),D0` state 分派）三個
entry 為 state0→0x10C54、**state2→0x10CF6**、state4→0x10D4A。
state2 handler 未被翻譯：其路徑 `0x10D2E move.l #$0,($14,A0)`
（8 B）與 `0x10D36 jsr` 內含既有 bogus decode
（0x10D30/0x10D34/0x10D38），`discover_safe` 因 overlap 拒絕
整個 seed，jump-table 掃描也因此沒補上。

修法（正規 translator 流程，非手 patch 生成碼）：

- `work/extra_seeds_all2.txt` 加 seed `10cf6`；
- 新 exec 清單 `work/m11_exec_pcs.txt` = m5 merged + 12 個
  0x10CF6 路徑 PC（0x10CF6/0x10D2A 標 jump target）；
  `force_decode` 以此清除 bogus overlap；
- `bash mame/rerun_translator.sh work/m11_exec_pcs.txt
  work/m5_merged_hot.txt work/m5_merged_disp.txt`
  （log `work/m11int/rerun_translator_m11d.log`，備份
  `analysis/m11d_backup/`）。

結果：insns 62,810→**62,819**（+12 新 −3 bogus）、labels/dispatch
各 +2、regions 175 不變、OVERLAP 0、syntax 全過；split 生成檔
**只有 p07.c 改變**。之後重跑 translator 請用 m11_exec_pcs.txt，
用舊 m5 清單會讓 OVERLAP 檢查抓到 bogus 而失敗（刻意的安全網）。

驗證：自然排程（同 M10D/M11A pad）4,800 幀，lframes 4,666
（越過 halt 點 3,551）、dbg_bad=0、進 seg1；god 9,000 幀同樣
無 halt。長跑不 halt 成立。

## 4. 驗證（MAME 0.264，scripted）

自然排程 82 秒（`m11d_run.log/.wav`，snap_m11d/）：

| 區間 | renders/vblank | fps |
|---|---:|---:|
| 300–1200 title/選角 | 176/898 | 11.8 |
| 1200–1800 進 Stage 1 | 200/598 | 20.1 |
| 1500–2400 | 310/900 | 20.7 |
| 2400–3600 重載 | 335/1200 | 16.8 |
| 3600–4800（含 seg1） | 377/1199 | 18.9 |

logic_missed=dbg_bad=gfx_bad=0；hud_miss=0、tile_miss=34（選角
轉場）、cram overflow=0；鼓 1805/1805、SFX 260、Z80 ovf=1；
WAV gameplay RMS 1199–1455、peak ≤4519。

God bot 155 秒（`m11d_god.log/.wav`，snap_god/；**WRAM 操控：
energy/lives/invincible/level16/timer，每 30 幀寫入，coverage
移動型態**）：seg1 frame 3804、Scorn 擊敗 frame 8058、Stage 2
黑底+HUD 繼續至 9,000 幀；missed/bad 全 0；鼓 3506/3506、
SFX 858；hud_miss 累計 444（Stage 2 無 scene，預期）；
render 輕載 24.1、重載 15.0–16.0 fps；WAV RMS 1123–1589。

截圖（`work/m11int/`，私人）：`m11d_warning.png`（黑底+HUD）、
`m11d_charselect.png`（三肖像）、`m11d_stage1_f2400.png`
（MD plane 背景+HUD 血條/分數）、`m11d_seg1_f4799.png`（seg1 城鎮）、
`m11d_scorn_boss.png`（Scorn + boss 血條）、
`m11d_stage1_clear.png`（STAGE 1 CLEAR）。

## 5. Render 率成本分析與下一步

整合後 gameplay 15–24 fps，對 M11A sprite-only 37.2、M10D FB
全屏 4.46。增量成本：HUD alloc+blit（每幀掃 1,344 cell、
~190 可見 cell FB RMW）+ slave PWM IRQ。已做一項優化：
BODY_SEEN pen-mask 快取（scene_init 預算 691 body），
title 8.0→11.8、重載 13.7→16.8 fps。再往上：HUD cell 增量
更新（只重畫變化 cell，需 FB 雙緩衝一致性處理）、master/slave
分半畫面、PWM TM 調整或 DMA（實機語意待驗）。logic 與背景
scroll 不受影響（60 Hz），屬畫面更新率問題非正確性問題。

## 6. 差異檔案清單（work/m11int/，基準 m11a）

- `sh2/render_gfx.c/.h`：HUD/tilemap blit + KS11/KHUD parse +
  COMM14 packing + BODY_SEEN；sprite 快路徑不變
- `sh2/main_m10.c`：scene 狀態機（M11B）+ SFX 路由/PWM（M11C）
- `sh2/pwm_oki.c/.h`、`sfx_tab.h`：M11C，COMM12→COMM4
- `sh2/crt0.s`（slave PWM intmsk）、`sh2/sh2.ld`（pwm.o 入 lo）、
  `sh2/layout.h`（GFX_RAM 註解）
- `md/boot.s`：OKI drain COMM4 + 2.5 ms poll + 標題 M11D
- `md/bg_plane.s`：bg_switch/bg_cache_reset/bg_load_blob +
  COMM14 解碼（mode/scene/seg 切換）
- `tools/mkrom.py`（OKI pack + combined scene + test pkt 移位）、
  `tools/verify.py`（42 項）、`tools/pack_combined.py`、
  `tools/mkoki.py`、`packed/s1_combined_scene.img`、`oki_pack.bin`
- `build.sh`（OUT m11d、pwm.o、pack_combined、hot 上限 16384、
  syms 全集）、`probe_m11d.lua`、`run_mame.sh`（BOT/END/WAV）、
  `analyze_m11d.py`
- translator 輸入：`work/extra_seeds_all2.txt` +seed、
  `work/m11_exec_pcs.txt` 新增；生成碼僅 `work/gen_exec/p07.c` 變

重建：`cd work/m11int && bash build.sh`（live）/ `bash build.sh test`；
長跑：`bash run_mame.sh 82`（自然）/
`bash run_mame.sh 155 m11d_god.log m11d_god.wav snap_god god 9000`。

## 7. 未驗證

- 實機：FB flip FEN/FS 語意、MD VDP FIFO stall 下 bg_switch/
  column fill 對 sound 轉發延遲、PWM IRQ/FIFO 深度與 DAC/FM
  相對電平、pad TH 時序、PAL（同 M11A/B/C 清單，未因整合改變）。
- scene 偵測啟發式同 M11B（Stage 1 專屬；seg0 死亡重生誤切
  seg1、continue-in-seg1、attract demo 進 seg1 未驗證）。
- Stage 2+ 無 scene image（黑底+HUD+sprite，sprite/HUD miss
  累積屬預期）；SSF banking 或分段載入仍是 Stage 2+ 前提。
- HUD 邊緣 centre-crop（P1 肖像左半/P3 右側被切）未重排。
- loop SFX retrigger 路徑未在 gameplay 觸發（同 M11C）；
  cmd09 替代版、鼓/SFX 電平（gain 3/128）待 試聽定案。

# KotR 32X M12A — 實機畫面不完整重現與診斷（flip 語意）

日期：2026-12-12。實測 M11 ROM：音樂正常、音效有魄力，但開頭黑畫面、
後面只有背景、人物偶而現身；MAME 截圖看似完整。本任務只診斷、未改整合
ROM。私人研究、非商業、不可散布；`knights.zip` SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨
（HEAD `a351c29`，未修改），整合 ROM `work/m11int/kotr32x_m11d.32x`
SHA-1 仍 `9c7ebf707bcf219e7ce2738c1316df416fcac845`。

## 結論先行

- **根因是 flip 流程違反 32X FB 交換語意，不是 render 內容錯誤。**
  KotR 在 master vblank 中先跑完整 logic frame、再上傳 CRAM、最後寫
  FS 請求 flip，並**寫入當下立即釋放 FB**（`*SH_FB_FREE = 1`，
  `sh2/render_gfx.c:662-671`，M11A 為突破 30 fps 上限的優化，當時已註記
  「實機 FEN/FS 語意未驗證」）。slave 隨即對 `0x24000000` 做
  `fb_clear` + blit。
- **Stage 1 重載時 flip 請求 100% 落在 display 期間**（MAME tap 量測，
  見 §3）：手冊規定 display 期間寫 FS，交換要等下一個 VBlank。於是
  slave 清除並重畫的是**尚未交換、即將被顯示的那個 buffer**，完成幀
  在被顯示前就被擦掉；交換發生時顯示的是只畫了前段的 partial frame
  （fb_clear + 最早 blit 的少數 sprite，HUD 最後畫所以永遠不在），
  其餘 blit 在交換後寫進另一個 buffer，一幀被劈成兩半、兩邊都不完整。
  MD plane 背景由 68000 streamer 以 60 Hz 獨立更新，所以「只有背景、
  人物偶而現身（obj 順序靠前、恰好在交換前畫完的 sprite 被凍結顯示
  約一個 render 週期）」與 實測完全吻合。
- **MAME 無法重現**：MAME 對 FS 寫入即時交換 display/access mapping
  （含 display 期間），slave 永遠畫真正的 back buffer。逐幀截圖量化
  （§2）：Stage 1 HUD/sprite 層 99.9% 幀完整、選角 100%。這正是
  M11 截圖看似完整、實機不完整的原因。
- WoF 參考實作的紀律正好相反：flip 只「請求」，`flip_pending` 期間
  禁止碰 FB；下一個 vblank 確認 FS 已改變後才上傳 CRAM、釋放繪製
  （§4）。修法方向見 §6（本任務未實作）。

## 1. 方法

- MAME 0.264，ROM 同上，BIOS 在 `work/m8emu/roms` rompath，pad 排程
  與 M11D 自然跑相同（start 600、右 900、A 1000、1200 起 gameplay
  pattern），61 秒模擬、逐幀截圖 3,656 幀（`work/m12a/shots/32x/`，
  `0000.png` = frame 1，另有 1 張結束時多出的截圖），每幀 counters
  （`work/m12a/frames.csv`）。
- Register write tap（`work/m12a/probe_m12a.lua`、`taps.log`）：
  FBCTL 寫入（flip 請求時刻）、COMM8 寫入（gfx 入口，CRAM 上傳前）、
  MD COMM0 pad 寫入（MD vblank handler 內，作 vblank 參考點）。
  踩坑紀錄：tap 必須用 canonical 位址（SH-2 `0x00004100` 區，
  cache-through alias `0x20004100` 區永不觸發）、tap 物件必須保留
  全域參考否則被 Lua GC 回收（約 frame 99 後停止）、COMM read tap
  會在 crt0 polling loop 把 MAME segfault。FBCTL 寫入在 tap 中 offset
  報 `0x4108`（32-bit 對齊基底），data 低半字即 FS 值。
- 相位定義：frame 週期中位數 16.688 ms；NTSC blank 38H / display
  224H（手冊 Fig. 3.16），VBlank 長 2.42 ms，位於相位
  14.27–16.69 ms（frame_done ≈ display 起點）。驗證：MD pad 寫入
  相位中位數 14.35 ms，即 VBlank 起點後 0.08 ms（handler 讀 pad
  序列耗時），與定義一致。

## 2. MAME 逐幀截圖量化（不重現）

| 區間 | 幀 | 黑畫面幀（nonblack<0.5%） | HUD 白字（上 32 列）幀比例 | flip 間隔 / render 率 |
|---|---|---:|---:|---|
| boot | 1–130 | 1–55 全黑（0.92 s）；56–130 boot card | card 75 幀 | card flip 2 次 |
| warning/title（bg_mode 0） | 131–713 | 10/583（1.7%）；中位 nonblack 5.7%（本來就黑底） | 66.7% | 1–5 幀，平均 32.0 fps |
| 選角（bg_mode 2） | 714–1364 | 0/651 | **100%** | **18–20 幀，3.2 fps** |
| Stage intro（bg_mode 0） | 1365–1468 | 1/104 | 1.0%（中位 nonblack 2.8%） | 2 幀，30.0 fps |
| Stage 1（bg_mode 1） | 1469–3656 | 3/2188（0.1%，轉場） | **99.9%** | 2–5 幀，平均 18.6 fps |

- MAME 中 sprite/HUD 層幾乎每幀完整，黑畫面只有 boot 前 0.92 s 與
  轉場數幀。**的症狀在 MAME 完全不出現**，與「MAME 即時交換」
  的解釋一致。
- 附帶發現：選角 render 只有 3.2 fps（tilemap 逐像素 blit），M11D
  把 title+選角平均成 11.8 fps 掩蓋了這點；即使 flip 修好，選角
  仍是投影片，值得另行優化（不在本任務範圍）。
- 代表截圖：`work/m12a/boot_black_f1.png`、`boot_card_f56.png`、
  `warning_f590.png`、`charselect_f990.png`、`stage1_f2400.png`。

## 3. flip 寫入相位量測（核心證據）

master_vint 順序（`sh2/main_m10.c:232-320`）：`logic_frame()` →
sound 路由 → `gfx_master_vint()`（camera COMM、CRAM 上傳 256 字、
FS 寫入、立即釋放 FB、snapshot）。logic 耗時把 flip 推離 VBlank：

| 區間 | logic+sound（pad→gfx 入口，中位） | pad→flip 寫入（中位） | flip 相位中位 | flip 落在 VBlank 比例 |
|---|---:|---:|---:|---:|
| warning/title | 0.31 ms | 0.37 ms | 14.72 ms | 318/320（99.4%） |
| 選角 | 2.02 ms | 2.23 ms | 16.49 ms | 32/35（91.4%，餘裕僅 0.20 ms） |
| Stage 1 輕載（1469–2099） | — | — | — | 130/245（53.1%） |
| Stage 1 重載（2100–2999） | 約 3.23 ms | 3.34 ms | 1.00 ms（display 中） | **0/240（0%）** |
| Stage 1 後段（3000–3656） | 約 2.85 ms | 2.94 ms | 0.60 ms（display 中） | **0/193（0%）** |
| Stage 1 全段 | 2.91 ms | 2.96 ms | 0.82 ms | 130/678（19.2%） |

CRAM 上傳本身 0.11 ms（gfx 入口→flip），不是瓶頸；瓶頸是 logic
在 flip 之前執行。選角餘裕 0.20 ms、輕載約一半 flip 已落入
display；實機 bus contention（slave render + PWM IRQ）只會更慢，
MAME 數字應視為樂觀下限。

## 4. 手冊語意與 WoF 對照

32X Hardware Manual（1994）FBCTL（SH-2 `0x2000410A`，MD
`0xA1518A`）：bit15 VBLK、bit14 HBLK、bit13 PEN、bit1 FEN、
bit0 FS（無 FR 位；任務所述 FR 應即 FS）。要點：

- **FS**：0 = DRAM0 送 VDP 顯示、1 = DRAM1。交換只在 VBlank
  （或 Blank mode）發生；display 期間寫 FS 要等下一個 VBlank；
  讀 FS 回傳目前顯示側。交換後存取 FB 前應確認 VBLK=1 或 FS
  已改變。
- **FEN**：DRAM refresh（寬 40 Sclk）/ auto-fill 完成狀態；
  FEN=1 時 DRAM 仍可存取。不是本案元兇；WoF 與 KotR 都不 poll
  FEN，寫入值同為 0（唯讀狀態位）。
- **PEN**：palette 存取只在 H/V blank；PEN=0 時存取被 wait 保持，
  PEN 1→0 邊緣寫入值不保證。KotR 重載時 CRAM 上傳在 display
  期間（相位約 0.7–0.8 ms 起）進行，屬次要污染源；且 CRAM 在
  flip 前上傳，deferral 期間舊顯示幀先被套上新幀 palette
  （slot 每幀重分配，未用 slot 為 0 → 該像素 MD plane 勝出消失）。
- VDP register 在 HBlank latch（Fig. 3.17）：VBlank 內寫 FS 的
  mapping 切換時刻（立即 / 下一 line / display 起點）手冊未明言，
  MAME 為立即切換。

WoF_32X（`p1/sh2/render.c:1378-1428`、`p1/sh2/main.c:265-285`）
flip 流程與 KotR 對照：

| | WoF | KotR M11 |
|---|---|---|
| flip 請求時機 | render_loop 畫完即請求（任意相位） | master_vint 內，logic 之後 |
| 請求後 FB | `flip_pending` 期間禁止繪製，只做不碰畫面的 prep/snapshot | 立即 `SH_FB_FREE=1`，slave 馬上 fb_clear+blit |
| 交換確認 | 下一 vblank `render_vint()`（vint 第一件事）spin 等 FS 改變 | 從不確認 |
| CRAM 上傳 | FS 改變確認後、同一 VBlank 內 | flip 請求前（重載時在 display 期間） |
| vint 順序 | render_vint → sound → logic | logic → sound → gfx/flip |
| boot | 等 VBLK、畫、flip、spin 等 FS 改變、畫另一面 | bounded spin（200k）等 FS 改變 |

## 5. 實機推演（與 症狀對照）

Stage 1 重載穩態（render 週期約 3.75 幀 / 16.0 fps）：

1. vint 後約 3.3 ms（display 相位約 1.0 ms）寫 FS 請求 flip，
   立即釋放 FB；slave 開始 fb_clear + blit 新幀，寫入的是
   **尚未交換的 buffer**——剛完成的上一幀在被顯示前被清除。
2. 下一個 VBlank 起點（約 13.3 ms 後，render 進度約兩成）硬體
   交換：顯示 partial frame（clear + 最早的少數 sprite，無 HUD），
   access mapping 切到另一面，slave 後續 blit 寫進另一面。
3. render 完成、下一 vint 再請求 flip，循環。完整 sprite 層
   顯示比例約 0%；可見的是每週期被凍結約 3–4 幀的 partial
   sprite（「人物偶而現身」），HUD 永遠缺席，MD 背景正常捲動。

開頭黑畫面：boot 前 0.92 s 本來全黑（MD boot + handshake + card
繪製）；warning/title 是黑底 + FB 文字，flip 在 MAME 量測雖有
99.4% 落在 VBlank，但 slave 在 flip 寫入後立即 fb_clear，若實機
mapping latch 晚於寫入（至 display 起點），剩餘約 2.0 ms 內
slave 已清除並重畫大半 warning 幀、HUD blit 跨交換被劈開，
文字消失只剩黑底。選角餘裕僅 0.20 ms、render 19 幀，實機
logic 稍慢即落入 display，partial 肖像凍結 19 幀。此段屬
「與證據相容的推演」：latch 時刻無法由 MAME 判定（見 §7），
但 Stage 1 重載的 display 期間 flip 已由量測直接證明，不依賴
latch 細節。

音樂/音效不受影響（Z80 BGM + slave PWM 與 FB 交換無關），與
實測回報音樂正常、音效有魄力；logic 60 Hz 不掉幀
（logic_missed=0）也與畫面症狀並存，因為壞的只有 FB 交換紀律。

## 6. 修法建議（未實作，待 coordinator 決定）

1. **最小正確修法**：flip_pending 閘門——FS 寫入後不釋放 FB，
   下一 master_vint 開頭先確認 FS 已改變才上傳 CRAM 並釋放
   slave 繪製（WoF `render_vint` 模式，vint 順序改為
   gfx → sound → logic）。代價：render 週期多等至多 1 幀，
   title 回到 30 fps 上限（M11A 舊 pipeline 實測）。
2. **較佳架構**：slave 完成即由 master 主迴圈（pwm_service
   poll READY）立即請求 flip（不等 vint、不等 logic），交換在
   下一 VBlank 發生，vint 確認後 slave 從 VBlank 起點開始畫，
   取得完整一幀繪製時間；CRAM 上傳移至確認後。等同 WoF 架構。
3. 附帶：選角 tilemap blit 3.2 fps 需優化，否則修好 flip 後
   選角仍是投影片；boot card 的 bounded spin 改為等 FS 改變
   （WoF boot 模式）以免 card 畫進錯誤 buffer。

## 7. 未驗證與產物

未驗證：實機 VBlank 內寫 FS 的 mapping latch 時刻（決定
warning/title 是否也受害，及開頭黑畫面的確切組成）；實機
logic/render 耗時（bus contention 下應慢於 MAME 量測）；PAL
（blank 73H、240 行，相位結論需重測）；修法實作與實機回歸
（不在本任務範圍）。

產物（`work/m12a/`，私人研究不散布）：逐幀截圖 `shots/32x/`
（3,657 張）、`frames.csv`、`taps.log`、`probe_m12a.lua`、
`analyze_m12a.py` / `analyze_m12a.txt`、代表截圖 5 張（§2）。
分析腳本重跑：`cd work/m12a && python3 analyze_m12a.py`。

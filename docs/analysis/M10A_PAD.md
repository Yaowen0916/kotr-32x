# KotR 32X Milestone 10A — MD pad 輸入接通（coin/start/方向/按鈕）

日期：2026-12-12。私人研究、非商業、不可散布；BIOS 由 提供
（`work/m8emu/roms/32x.zip`），僅本機驗證。`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨
（HEAD `a351c29`，未修改）。未碰圖形層與聲音（平行子任務）；
render/HUD 沿用 M9 原型，僅標題字改 M10A。

## 結論先行

- **pad 全鏈路接通並在 MAME 驗證**：MD pad 1 → COMM0 → SH-2
  `pad_frame()` → `io_shadow`（CPS1 IN0/IN1）→ 遊戲 IRQ2 輸入解碼。
  MAME 注入 START 一次即投幣+開始進選角，方向+A 選角後進 Stage 1
  gameplay，2,400 幀 `logic_missed=0`、`dbg_bad=0`、`gfx_bad=0`，
  sprite boxes 隨 gameplay 增至 83（截圖證據 §4）。
- **順手修掉 M8 起就存在的 MD vblank 向量錯位 bug**（§2）：jump table
  少一個 `md_rte`，`md_vblank` 落在 vector 29 而非 level-6 的
  vector 30，MD vblank 從未觸發、COMM0 恆 0。這是 M8/M9 pad 從未
  測通的根因，與 SH-2 側未讀 COMM0 是兩個獨立缺口，本次都補上。
- 產物在 `work/m10pad/`（M9 ROM 樹副本 + pad 層），可整合方式見 §5：
  本質是新增 `sh2/pad_kotr.h`、main 一行呼叫、boot.s 一行 jump 修正。

## 1. 設計（比照 WoF_32X 框架，原始檔未修改）

WoF 做法（`p1/md/boot.s` + `p1/sh2/ui.c`，唯讀參考）：MD vblank 讀
pad 1 寫 COMM0（1=按下：0 U 1 D 2 L 3 R 4 A 5 B 6 C 7 START 8 X 9 Y
10 Z 11 MODE，15=6 鈕 pad）；SH-2 每 logic frame 讀 COMM0，映射成
CPS1 active-low 輸入 byte 寫入 io shadow。KotR 的 MD 側自 M8 已有
同一段 pad 讀取碼，缺的是 SH-2 側（M9 `logic_frame` 的 TODO）與
§2 的向量修正。

`work/m10pad/sh2/pad_kotr.h` 的 `pad_frame(io_shadow)`，在
`logic_frame()` 內、`cpu_run()` 前呼叫，遊戲 IRQ2 handler（0xB24 →
0xCF2 讀 `800018`、0xD58 讀 `800000` word）同幀取樣（與 MD vblank
寫入的競態同 WoF 非 DETPAD 版，延遲 0/1 幀）：

| MD pad | 街機輸入 | io_shadow |
|---|---|---|
| 方向鍵 | IN1 P1：R `~01` L `~02` D `~04` U `~08` | `[1]`（`800000` word 低 byte，P1；高 byte P2=`FF`） |
| A 或 C | button1 攻擊 `~10` | `[1]` |
| B 或 C | button2 跳躍 `~20`（C 單按＝攻擊+跳＝特殊攻擊） | `[1]` |
| START（邊緣） | coin 1 `~01` 幀 0–5，start 1 `~10` 幀 30–35 與 80–85 | `[0x18]`（IN0） |
| MODE（邊緣） | coin 1 幀 0–5（只投幣/續關） | `[0x18]` |
| X/Y/Z | 未用（WoF EX 招式 KotR 無對應） | — |

- 方向/按鈕位元與 A/C、B/C 組合直接沿用 WoF `ui.c` playing-state
  映射；coin/start 位元（`800018` bit0/bit4）由 host harness
  `run_coin` 先行證明（投幣+開始→選角），本次在真 ROM 鏈路再證。
- coin/start 時序沿用 WoF `coin_t/start_t`（投幣 6 幀、等 30 幀、
  start 6 幀、80 幀再補一次防 title/attract 轉場吃掉邊緣）。
  差異：WoF 直接寫 credit 變數（它知道 WoF 的位址），KotR 的 credit
  變數未定位，故送真實街機脈衝。遊戲中按 START＝投幣+start1
  （死亡時續關、平時無害）；尚無 pause 選單。
- DIP byte `80001A/1C/1E` 與 P3 `800177` 維持 `FF`；IN1 鏡射
  `io_shadow[0..7]`（WoF 做法，KotR 只讀 `800000` word，鏡射無害）。
- 統計變數（probe 讀 SDRAM，不佔 COMM）：`pad_raw/pad_in1/pad_in0/
  pad_start_pulses/pad_coin_pulses/pad_frames`。
- 成本：main text +約 0.5 KB（`pad_frame` 加 `optimize("Os")` 後
  sh2.bin 9,888 B，M9 為 8,704 B）；`.bss` 結尾 `0x06003E90`，
  距 lo 上限 `0x06004000`（G90 起點）剩 368 B——**整合警告**：
  圖形/聲音平行層若也往 lo 加東西，很快溢出，需先談 lo 空間分配
  或把 render/pad 移出 lo。

## 2. 根因 bug：MD vblank jump table 錯位（M8 起）

第一次 MAME 注入（START+Right+A 全程按住）結果：pad 埠口
`A10003=0x77`（Right 已按下，注入有效）但 COMM0 恆 `0000`、
`pad_raw=0`。對照 WoF `boot.s` jump table：WoF 共 46 項，
`md_vblank` 在 index 29（= vector 30，level 6 autovector）；KotR
M8/M9 版共 44 項，`md_vblank` 在 index 28（vector 29），level-6
實際 dispatch 到 index 29 的 `md_rte`——MD vblank 從未執行，pad
從未被讀，COMM0 保持 handshake 清除後的 0。M8/M9 未測 pad 故未爆。

修正（`work/m10pad/md/boot.s`，已註明）：`md_vblank` 前加一個
`jump md_rte`，表尾再加一個湊 46 項同 WoF。修正後同注入：
COMM0=`0098`（R `08` + A `10` + START `80`）✓、`pad_raw=98`、
`pad_in1=EE`（`~11`＝R+button1）✓（`work/m10pad/diag2.log`；
修正前 `diag1.log`）。

注意：此修正會讓 MD vblank 真正開始跑——整合時若圖形層在 MD 側
加了自己的 vblank 工作（plane 上傳等），要以修正後版本為基準，
且 MD vblank 執行時間從此計入每幀預算（目前 pad 讀取很短）。

## 3. 建置

`work/m10pad/` 為 M9 `work/m9rom/` 樹的副本，差異僅：
`sh2/pad_kotr.h`（新增）、`sh2/main_m10.c`（include + 一行呼叫 +
標題/COMM8=`4D41` "MA"）、`md/boot.s`（§2 修正 + 標題）、
`build.sh`（改名 + 產 `syms.txt` 供 probe）。`relink.sh` 為重用
split 物件的快速重連（迭代用；正式建置用 `build.sh`）。

- ROM `work/m10pad/kotr32x_m10pad.32x`，4,194,304 B，
  SHA-1 `6cc2209118a9cbaa45a17d3a24b670ee34e359c9`
  （`build.sh` 全量重建與 `relink.sh` 產出一致），
  結構驗證 23/23 PASS，SH-2/MD 編譯 0 warnings
  （僅既有 RWX LOAD segment 警告，同 M7–M9）。
- 私人研究不散布（內含 的 prg 資產與 BIOS 驗證環境）。

## 4. MAME 驗證（0.264，Xvfb，soft video，Lua ioport 注入）

注入排程（`work/m10pad/probe_pad.lua`，MD pad 1 欄位
`:ctrl1:mdpad:PAD` 的 P1 Start/Right/Down/A/B，`set_value`）：
START 幀 600–615 → Right 900–959（選角游標）→ A 1000–1029
（選角決定）→ 1200 起 gameplay（Right 為主、周期 A 攻擊/B 跳/
Down+Right）。統計由 `syms.txt` 符號讀 SDRAM + WRAM 輸入解碼位址
（`FFA496`=P1 解碼 byte、`FFA4C4`=stage）。

關鍵證據（`m10_pad_run3.log` + `m10_pad_run2.log` 兩輪一致；
run2 符號位址位移故 pad 統計欄作廢，WRAM/截圖欄有效）：

- 幀 590（注入前）：attract，`pad_start_pulses=0`、tasks
  `…0104`、stage `00`。
- START 後幀 720：`pad_start_pulses=1`；probe 逐幀觀測
  `pad_in0` coin 位元低電位 +6 幀（3→9，起始 3 為 SDRAM 載入期
  雜訊）、start 位元 +12 幀（0→12，30–35 與 80–85 兩段）
  ——脈衝序列與設計逐幀吻合。
  tasks 轉 `00000000000000010101000000000804`（選角狀態，
  對照 harness coin/start 後的選角 task 型態）。
- A 選角後幀 1200 起 gameplay：tasks 轉
  `00000101000000010101000000000804`，之後持續變化
  （2100 幀 `000008040000000404…` 等戰鬥 task 型態）；
  `FFA496=01`（Right 解碼）於 Right 按住期間出現，
  `raw_seen` 全程計數 R 1099 / A 249 / B 56 / D 123 / START 16 幀
  （run2 的 3,600 幀版為 R 2139 / A 466 / B 105 / D 303）。
- 幀 2400：`lframes=0x8DE`、`vcount=0x92B`（差恆定、1:1）、
  `logic_missed=0`、`dbg_bad=0`、`gfx_bad=0`、stage `00`
  （Stage 1）、obj 83、snd `0x51D`、`pad_raw=8`（Right）、
  `pad_in1=FE`。截圖 `work/m10pad/m10_stage1_f2399.png`
  （HUD STAGE 00 / OBJ 083 / MISS 0000，sprite boxes 密布戰鬥
  位置）；選角期截圖 `work/m10pad/m10_charselect_f720.png`
  （OBJ 000、palette 頁）。原始截圖序列在 `snap_pad3/32x/`。圖形仍為 M9 原型層（boxes/palette/HUD），
  tile 圖形不在本子任務範圍。

結論：coin/start/方向/攻擊/跳躍全鏈路在真 ROM 上工作，
進選角與 Stage 1 gameplay 均有統計+截圖證據；logic 幀率在
gameplay 負載下維持 1:1（MAME 時序，實機 wait state 未驗，同 M9）。

## 5. 整合方式（給主線/平行子任務）

最小整合（任一基底樹，如圖形層或聲音層的 ROM 樹）：

1. 複製 `work/m10pad/sh2/pad_kotr.h` 到該樹 `sh2/`。
2. main 檔 `#include "pad_kotr.h"`（在 rt.h/mars.h 之後），
   `logic_frame()` 開頭加 `pad_frame(io_shadow);`。
3. `md/boot.s` jump table 修正（§2，**必要**，否則 pad 永遠是 0；
   若基底已修，勿重複加）。
4. 若 probe 需要統計，build 加 `syms.txt` 產出（`build.sh` 內
   awk 段）。

衝突面：不佔 COMM（COMM0 只讀；COMM8 標題值各樹自行決定）、
不碰 render/sound 程式碼、不碰 SDRAM layout。唯一資源競爭是
lo 空間（§1 整合警告，剩 368 B）。

## 6. 未驗證與下一步

未驗證：實機 pad（3 鈕/6 鈕 TH 時序、MODE/X/Y/Z 需 6 鈕 pad，
MAME 預設 3 鈕故 MODE 投幣僅程式碼層級）、pad 2 / Team Player
（WoF 有 `md/bg.c pads_ext` + COMM10 路線可比照，P2 byte 已留位）、
continue 流程實測（死亡後 START）、pause 選單、credit 變數定位
（定位後可比照 WoF 直接給 credit、省脈衝序列）、實機 wait state。

下一步建議：(1) 整合時先決 lo 空間；(2) pad 2 比照 WoF
Team Player/ port2 路線；(3) 圖形層到位後以本排程重跑，
截圖即可對照真 tile 與邏輯同步。

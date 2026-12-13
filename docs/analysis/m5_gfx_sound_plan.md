# Knights of the Round 32X — Milestone 5 子任務 C：圖形 / 聲音查證計畫

日期：2026-12-12。私人研究、非商業；只使用 的 `knights.zip`
（SHA-1 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，未修改）。
WoF_32X / DynastyWars_32X 唯讀參考，未修改。
聲音路線已由 拍板（2026-12-12 13:14）：純 32X 卡帶內聲音
（YM2151→YM2612 即時合成 BGM + OKI6295 樣本 PCM），不用 Mega-CD CD 音軌。

Boss 覆蓋結果見 `analysis/m5_boss_coverage.md`（同目錄）。

## 1. 圖形：gfx.bin 組裝順序（已證明，不只是推導）

8 個圖形 ROM 各 512 KB（`kr-1m.4a` … `kr-8m.9a`，共 4 MB）。
MAME 0.264 `mame -listxml knights` 的 gfx region 載入偏移：

| base | k=0 | k=1 | k=2 | k=3 |
|---|---|---|---|---|
| `0x000000` | `kr-5m.3a` @0 | `kr-7m.5a` @2 | `kr-1m.4a` @4 | `kr-3m.6a` @6 |
| `0x200000` | `kr-6m.7a` @0 | `kr-8m.9a` @2 | `kr-2m.8a` @4 | `kr-4m.10a` @6 |

組裝公式與 WoF `scripts/rom.py` / DynastyWars `scripts/rom.py` 相同
（word 交錯）：`gfx[base + word_index*8 + k*2 : +2] = file_k[word]`。

**驗證**（`analysis/m5_gfx_order.py` + `mame/m5_region_hash.lua`）：
用上表順序組裝的 4 MB 影像 SHA-1 =
`177ff31533009adc7a5196776bed36caf7385a0f`，與 MAME 執行時
`:gfx` memory region dump 的 SHA-1 **byte-identical**。
同法驗證：`:oki` region = `kr_18.11c + kr_19.12c` 直接串接；
`:maincpu` region 前 1 MB = `work/prg.bin`。
（region dump 只在 /tmp 做 hash 比對，已刪除，未保留資產。）
注意天真順序 `1,2,3,4/5,6,7,8` 是錯的；板上插槽序（3a→10a）是
5,1,7,3,6,2,8,4。像素平滑度指標（鄰像素同 pen 率）只能弱區分
（正確順序 heq=0.686/veq=0.617，天真順序 0.589/0.529），
因為交錯槽位置換多半只是 pen 重標籤＋左右半交換；hash 比對才是證明。

gfx.bin 內容統計（CPS1 16×16 tile = 128 bytes，4 bitplane，
pen 解碼同 WoF `scripts/pixrec.py:gfx_pens`）：0x8000 個 tile，
全 pen15（空白/透明）佔 2.3%。本子任務未保留 gfx.bin 本體，
`m5_gfx_order.py` 可重現組裝與驗證。

### CPS1 圖形格式要點（沿用 WoF/DW 工具鏈的前提）

- Sprite / scroll2：16×16 tile，code 15-bit（0x8000 個）；
  scroll3：32×32 tile（0x2000 個）；scroll1：8×8。
  WoF `p1/tools/mkgfx_ssf.py` 即以此尺寸打包（S/S2 bool[16][0x8000]、
  S3 bool[16][0x2000]）。
- 畫面 384×224（MAME display），MD/32X 需壓到 320 寬：
  WoF/DW 都是背景 MD 繪製、角色/HUD 32X 繪製、HUD 重排。
  kotr 同為 384 寬，同一套取捨適用，但 HUD 版面要重做。
- 背景色階：街機每 tile 一組 16 色 palette；MD 背景只有
  4 組 15 色，WoF/DW 每關把背景量化到 4×15 色（色階略減）。
  kotr 每關同樣要做 palette 量化，品質需逐關人工檢查。

## 2. meta/bg 與 meta/use：WoF 規模與 kotr 工作量

### WoF 現況（唯讀量測）

- `meta/bg/`：11 個 `.wfpx`（bg0,1,3,4,5,6,7,8,10,11,12；
  缺 2,9 兩個宮殿場景，改走 sprite image），共 672,858 bytes。
  每檔 header（`pixrec.py` 格式）：MD 背景 blob 25–248 KB、
  MD 8×8 tile 數 649–6,562。`.wfpx` 只存 map/palette +
  每 tile 的 recipe（arcade layer/code/sub-block/flips + 16 色 LUT），
  像素在 build 時由 gfx.bin 還原，不含街機像素。
- `meta/use/`：23 檔共 2.5 MB。核心是 tile 使用圖
  `S.npy/S1/S2/S4/S5`（sprite+scroll2，bool[16][0x8000]）、
  `S3/S3X`（scroll3 bool[16][0x2000]）、`C.npy`（5 角色專屬 tile）、
  `E*`（結局）、`CT*`（continue 畫面）、`A13`（attract）、
  `P2/P9`（全員同場場景）等。`mkgfx_ssf.py`（164 行）依此把
  每場景用到的 tile 打包成 1 MB SSF image（WoF 共 20 個 image、
  30 MB 卡帶），填不滿處以「其他場景用過的 tile（依使用頻度）→
  其餘 sprite ROM」補齊，降低 bot 沒看過的 tile 缺圖風險。
- **關鍵缺口**：產生 `.wfpx` 的 dev 工具（`bg/tilerec.py`，
  pixrec.py 註解提及）**不在 WoF repo 內**；`meta/use` 的擷取工具
  也不在 repo（註解顯示來自 bot 實跑 + 移植版實跑逐步補齊，
  V1.5/V2.5/V3.7/V3.13/V3.18/V3.20/V3.21 多個版本累積）。
  即：bg 擷取/量化與 use 擷取都要為 kotr 新寫，不能直接套用。

### kotr 7 關工作量估計（圖形）

| 項目 | 內容 | 估計 | 風險 |
|---|---|---|---|
| gfx.bin 組裝 | 已證明（本文件 §1） | 完成 | 低 |
| CPS-B RAM 佈局識別 | sprite/scroll1/2/3 tilemap、palette、scroll 暫存器在 WRAM/IO 的位置；MAME Lua 逐幀擷取 | 1 個 milestone 的前置 | 中：需對照 CPS1 硬體文件與實測，kotr 與 WoF 同板但 RAM 佈局是遊戲自己的 |
| use 擷取 | bot 跑完整 7 關（本子任務的 Boss probe 已證明 bot 可推進；需全角色/全敵人/道具/continue/attract/結局各跑）逐幀記錄 tile code → S/S2/S3/C 等使用圖 | 擷取工具 0.5–1 milestone；跑次本身便宜（無 trace 約 500% 速度） | 中：bot 沒觸發的敵人/動畫 tile 會缺；靠 mkgfx 式補齊 + 移植版實跑回補（WoF 經驗：多版本才補齊） |
| bg 擷取+量化 | 逐關捲動擷取 scroll2/3 tilemap+palette，拼成寬 map，量化 4×15 色，8×8 tile 去重，輸出 WBG1 相容 blob（WoF `p1/md/bg.c` 394 行可參考格式） | 工具 1–2 milestone；之後每關擷取+QA 約 0.5 天級 | 高：動態 tile（水面/火焰）、雙層視差、Boss 房間、過場大圖、palette 量化破圖需逐關人工修；場景切分（kotr 7 關可能切成 >7 個 scene，WoF 8 關切 13 scene）未知 |
| mkgfx 打包 | 移植 `mkgfx_ssf.py` 概念：scene image 大小/數量、角色 bank、common tile 規則需依 kotr tile 分佈重調 | 0.5 milestone | 中：1 MB/scene 是否夠裝 kotr 每關 tile 未知，要等 use 擷取後量測；卡帶總容量（SSF 映射上限）與程式/聲音爭用 |
| HUD/文字重排 | 384→320、HUD 版面、字型 | 0.5–1 milestone | 中 |

DynastyWars 對照：`meta/bg/` 56 檔 1.0 MB（7 關 × 6–9 檔：
mapA/mapB/tiles/pal/dyn2/dyn3/wanim/bgpri），顯示每關背景
還包含動態層與優先序資料，kotr 預期同級。

## 3. 聲音：純卡帶定案下的查證

CD 音軌路線已由 排除，以下只評估卡帶內合成。
（WoF/DW 都是 Tower of Power：CD BGM + Mega-CD PCM；
kotr 純卡帶是偏離兩者先例的新路線，SFX 合成部分有 DW 先例，
BGM 合成沒有。）

### 3.1 硬體與 ROM 規模（實測）

- YM2151（OPM）@3.579545 MHz，8 聲道 × 4 operator；
  OKI MSM6295 ADPCM @1 MHz（DW sndref 採樣率 1,000,000/132
  ≈7,576 Hz）；Z80 @3.579545 MHz（MAME `-listxml`）。
- Z80 程式 `kr_09.11a` 64 KB，開頭 `F3 ED56 C36A00` +
  ASCII ` version 4.25 `（Capcom 聲音驅動）；非 0xFF 內容到
  0x885A（約 34 KB 使用，含音樂/SFX 序列與音色資料）。
- OKI 樣本 `kr_18.11c + kr_19.12c` = 256 KB；
  phrase 表（128 項 × 8 bytes，start/end 24-bit BE）解析：
  **78 個有效 phrase**，樣本總量 **238,793 bytes** ADPCM
  （4-bit，約 477,586 samples，7,576 Hz 下合計約 63 秒），
  最大 end 0x3A916。卡帶內原樣存放需 239 KB（或只存到
  0x3A916）；解碼播放見 §3.4。

### 3.2 指令枚舉（實測，`analysis/m5_sound_enum.py`）

用 DynastyWars `dw/ref/sndref.cpp`（CPS1 Z80+YM2151(ymfm)+OKI
離線渲染器）在 /tmp 建置，餵 kotr Z80/OKI ROM（/tmp 暫存，
WAV 量測後刪除），逐一渲染 latch 指令 0x00–0xFF 各 8 秒，
量測 RMS、尾段 RMS、YM key-on 聲道、OKI phrase 觸發。
完整表：`work/m5_sound_cmds.csv`。

- **音樂指令 0x00–0x1E（0x15 無聲）共 30 首**：全部 8 聲道
  key-on + OKI 鼓組 phrase（1–11 號 phrase 依節奏觸發）。
  8 秒時仍持續 26 首（0x0C 尾段衰減、6.3 秒結束）；
  短 jingle 4 首：0x19（3.5s）、0x1B（4.8s）、0x1D（4.3s）、
  0x1E（3.3s）。
- **SFX 指令 0x20–0x74**：70 個為 OKI-only（語音/打擊/敵人聲，
  對應 78 phrase 中的多數）；9 個為 YM 合成 SFX
  （0x44,0x48,0x56,0x57,0x59,0x63,0x67,0x68,0x69，
  key-on 聲道含 0,3,4,5,6,7 不等，不是 DW 的固定 6/7 聲道）；
  5 個 OKI 循環音（0x45,0x46,0x64,0x6E,0x71，8 秒仍持續，
  疑似環境/群眾/火焰類循環）。
- 0x75 起與 0x00 起重複（驅動對指令取模/鏡像），
  0xF0–0xFF 無聲（控制類：coin/stop/fade 類，未逐一確認）。
- 未確認：30 首音樂與 7 關/Boss/標題/結局的對應關係
  （需在 MAME 實跑時記錄 68000 寫 sound latch 的值；
  latch 位址未在本子任務確認）；每首 loop 長度未量測
  （8 秒渲染只證明持續/結束）。

### 3.3 YM2151 8 聲道 → YM2612 6 聲道取捨

實測音樂聲道使用（60 秒渲染，7 首抽樣）：**8 聲道全部重度使用**，
key-on 次數每聲道 36–548/60s，常見成對型態
（如 0x02：ch2=535,ch3=535,ch6=532 成組；ch0=61,ch5=61 成對；
0x1C：六聲道各 440、ch3/ch7 各 148）——顯示有立體聲成對/
齊奏（unison）聲道，但沒有「幾乎不用」的聲道可無痛丟棄。

取捨選項（需 聽感決策，本文件不代決）：
1. **丟一對齊奏/立體聲聲道**（8→6）：每首人工或依 key-on
   相似度自動挑最冗餘的一對。損失：立體聲寬度/厚度。
   YM2612 本身有 L/R pan，可部分補償。
2. **動態聲道竊取**：6 聲道池，音符優先序（主旋律>低音>
   和聲>裝飾）分配，超額時竊取最舊/最弱聲道。
   實作複雜，音色/包絡需逐音符重設，MD Z80 負荷高。
3. **SFX 專用聲道預留**：音樂用 5 聲道 + 1 聲道給 YM SFX
   （9 個）/DAC 鼓組，則音樂實際 8→5，損失更大；
   或 SFX 觸發時暫借音樂聲道（街機原版 SFX 與音樂
   共用 YM2151，驅動已有優先序邏輯可參考）。

其他晶片差異（DW `docs/PLAN.md` V3.5 已驗證的轉換知識）：
- Operator 順序 M1 M2 C1 C2 = YM2612 S1 S3 S2 S4，格式相同；
  KEY ON bit 左移 1。
- 音高 KC/KF → 半音×64+KF 查 F-number 表（768 項 + 每 operator 偏移）。
- YM2151 DT2（+600/781/950 cents）YM2612 無對應：
  DW 以「共同偏移 + 最近 MUL」近似，影響明顯者用
  YM2612 ch3 特殊模式（每 operator 獨立頻率）——但 kotr
  音樂 8 聲道已超額，ch3 特殊模式還要佔用一個聲道槽，
  衝突更嚴重。
- 時鐘：YM2151 @3.579545 MHz vs YM2612 @7.670454 MHz（NTSC MD，
  53.693175/7；此為 MD 硬體常識，未在本次實測驗證）。
  包絡/ LFO 速率以時鐘比例換算，DW fmsfx 以 4.005 ms tick
  （YM2612 Timer A=811）重播暫存器串流，證明 tick 換算可行。
- YM2151 有 noise（ch7）與 LFO 波形差異；kotr 音樂是否
  使用 noise 未查證（需掃 ymlog 的 reg 0x0F/0x18-0x1B 寫入）。

### 3.4 BGM 合成實作路線（卡帶內）

兩條子路線，成本差異大：

**A. 離線錄製暫存器串流 → MD Z80 重播（DW fmsfx 模式放大）**
- DW 先例：`x32/p1/tools/fm/fmsfx.py`（278 行）用 sndref 錄
  每個 SFX 的 YM2151 寫入（4.005 ms tick），轉 YM2612 串流，
  40 個 SFX 共 12.5 KB + Z80 播放器/表 2.3 KB。
- kotr 音樂：60 秒渲染 YM 寫入 59,022–75,349 次/首
  （約 1,000–1,250 次/秒）。以 DW 串流格式（reg+val 2 bytes、
  wait 壓縮）估計，loop 60–120 秒的單首串流約 40–120 KB
  （未實作壓縮量測，屬估計）；30 首合計可能 1–3 MB 卡帶空間，
  與圖形 SSF image 爭用。只錄實際用到的曲目
  （7 關 + Boss + 標題 + jingle，估計 12–16 首）可減半。
- 優點：不需理解 Z80 驅動內部；8→6 聲道取捨在離線轉換時
  以規則處理，可逐首試聽調整。缺點：串流體積、loop 點
  需偵測（DW `mkmus.py` 有頻譜 loop 偵測可參考）、
  音樂與 SFX 聲道衝突要在 Z80 播放器仲裁。

**B. 原 Z80 驅動移植到 MD Z80 + 暫存器轉換層**
- MD Z80 @3.579545 MHz 與街機 Z80 同時鐘（NTSC），
  驅動時序天然吻合；34 KB 程式+資料放卡帶，MD 68K 載入。
- 但驅動寫 YM2151 暫存器的程式碼需 patch 成轉換寫入
  YM2612（8→6 聲道映射、KC/KF 換算、DT2 近似都在
  即時路徑），且 OKI 觸發需改道到 PCM 播放（§3.5）。
  前提是反組譯理解驅動的 YM/OKI 寫入常式與聲道分配——
  未查證，風險最高，但體積最小、行為最接近原版
  （含 SFX 優先序、fade、tempo 控制）。
- DW 沒有走這條（DW 音樂走 CD、SFX 走 A 路線）；
  WoF QSound 更不適用。無先例可抄。

建議順序（供 coordinator/決策）：先以 A 路線做
1 首音樂的原型（錄串流→轉 6 聲道→MD Z80 重播→試聽），
量測串流體積與聽感損失，再決定 A/B 與聲道取捨策略。

### 3.5 OKI 樣本 PCM 播放路徑（卡帶內）

- 資料：239 KB ADPCM 原樣放卡帶（phrase 表 + 樣本），
  或離線解碼成 PCM 再壓縮（體積變大，不建議）。
- 播放硬體選項：
  1. **32X PWM**（SH-2 驅動）：可混音多聲道
     （街機 OKI 4 聲道 + 音樂鼓組 phrase 1–11 頻繁觸發），
     取樣率可升至 22 kHz 級；代價是 SH-2 CPU 與
     與繪圖/邏輯爭用，PWM 音質（噪音/濾波）需實測。
  2. **YM2612 ch6 DAC**（MD Z80 驅動）：單聲道，
     與音樂第 6 聲道衝突（音樂變 5 聲道），
     多個 OKI 同時觸發需混音後送 DAC，Z80 負荷高。
  3. **MD Z80 軟體混音 → DAC/PWM**：同上負荷問題。
- 音樂鼓組是關鍵：BGM 進行中 OKI 鼓 phrase 以節奏觸發
  （8 秒渲染每首 24–196 次觸發計數，含重複計數），
  PCM 路徑必須與 BGM 同步低延遲，否則鼓點漂移。
  若 BGM 走 A 路線串流，鼓觸發事件可一併錄進串流時間軸。
- SFX/語音 70 個 OKI 指令 + 5 個循環音：需優先序/
  同時發聲數規則（街機 OKI 4 聲道，驅動分配；
  DW 以 `sfx_pri.json` 實測優先序矩陣的做法可參考）。

### 3.6 聲音工作量估計

| 項目 | 估計 | 風險 |
|---|---|---|
| 指令/曲目對應確認（latch 記錄實跑） | 0.5 milestone | 低 |
| A 路線原型（1 首串流轉換 + Z80 重播 + 試聽） | 1 milestone | 中：聲道取捨聽感 |
| A 路線全曲目（loop 偵測、逐首 QA） | 1–2 milestone | 中：體積 |
| B 路線（驅動反組譯 + patch） | 2–4 milestone | 高：無先例 |
| OKI PCM（PWM 混音 + 優先序） | 1 milestone | 中：SH-2 負荷/音質 |
| YM SFX（9 個，fmsfx 模式） | 0.5 milestone | 低 |

## 4. 未證明事項

- kotr 場景切分數（>7？）、每 scene tile 量、1 MB image 是否足夠。
- CPS-B RAM 佈局（tilemap/palette/OBJ 位置）未識別。
- 30 首音樂的用途對應、loop 長度、noise/LFO 使用。
- 串流體積估計未實作量測；MD 時鐘數值為硬體常識未實測。
- OKI 循環音 5 個的實際用途。

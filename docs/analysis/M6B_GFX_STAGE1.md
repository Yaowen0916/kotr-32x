# Knights of the Round 32X — Milestone 6 子任務 B：圖形 Stage 1 一關原型

日期：2026-12-12。私人研究、非商業；只使用 的 `knights.zip`
（SHA-1 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，結束時驗證未修改）。
WoF_32X / DynastyWars_32X 唯讀參考，未修改。未碰 harness/translator（子任務 A）與聲音。
截圖僅供 本人對照（`work/m6gfx/`），不散布。

## 結論先行

- **CPS-B RAM 佈局與 tile bank 映射已全部解出並以像素對照證明**：host 渲染器
  重建 Stage 1 三個畫面，與 MAME snapshot 像素一致率 **93.5% / 92.5% / 94.4%**
  （frame 2400/6000/7800）；剩餘差異幾乎全是 god mode 無敵白閃剪影
  （狀態操控造成，見下）與少量優先序/影子，不是背景/HUD 解碼錯誤。
- **新寫擷取工具** `work/m6gfx/m6_use_capture.lua`（tilerec/use 等價路徑）：
  MAME 執行時 tap CPS-A/B 暫存器、逐幀累積各層可見 tile 使用集合、
  背景 cell 以世界座標拼圖、自動偵測 scene 分段（camera 重置）。
  Stage 1 全程跑通：3P bot（**狀態操控：god/maxlevel**，輸入 ioport pulse，
  同 M4 參數）frame 2100–8190 共累積 6,090 幀，Scorn 擊敗後 stage byte 0→1。
- **Stage 1 是 2 個 scene**（不是 1 個）：seg0 村莊→大樹（s2x −64→453，
  之後 ramp 到 832 轉場），frame 4982 camera 重置，seg1 水車→城鎮→Boss 門
  （s2x −64→576）。場景切分約 2/關，7 關估計約 14 scene（WoF 8 關 13 scene 同級）。
- **每 scene tile 量測（Stage 1 全關，兩 scene 合計）**：sprite 4,449 code
  （packed 414 KB）、scroll2 802 code（98 KB）、scroll3 114 code（57 KB）、
  scroll1 363 code。合計 packed 約 **570 KB < WoF 的 1 MB/scene image**，
  且這是全關（兩 scene + 3 玩家全角色）合計，單 scene 只會更小——
  1 MB/scene 對 Stage 1 足夠（其餘關未量測）。
- 產出原型資料：`meta/use/{S,S1,S2,S3}.npy`（WoF 相同 shape，row0 = Stage 1）、
  `meta/bg/bg0_proto.npz`（兩 segment 的 bg2/bg3 世界座標 code/attr grid + palette；
  **還不是** MD 量化後的 `.wfpx`）。

## 1. 解出的 CPS1 圖形佈局（kotr 專屬值，方法可重用於其他關）

GFX RAM `0x900000–0x92FFFF`（192 KB），CPS-A 暫存器 `0x800100` 起
（write tap 實測；tap 物件必須保留全域參照，否則被 Lua GC 回收而靜默失效——
這是本子任務踩到的坑，工具已修）：

| 項目 | 值 |
|---|---|
| obj base | `0x920000`/`0x928000` 雙緩衝逐幀交替（顯示的是前一幀 latch 的那份） |
| scroll1 base | `0x900000`，8×8，idx=`(r&0x1f)+(c<<5)+((r&0x20)<<6)` |
| scroll2 base | `0x904000`，16×16，idx=`(r&15)+((c&63)<<4)+((r&0x30)<<6)` |
| scroll3 base | `0x908000`，32×32，idx=`(r&7)+((c&63)<<3)+((r&0x38)<<6)` |
| palette base | `0x90C000`，page = 512 entries（32 組 × 16 色），值 `0xF`+RGB nibble |
| scroll regs | s1x/s1y `0x80010C/E`（Stage 1 為 0）、s2x/s2y `0x800110/112`、s3x/s3y `0x800114/116` |
| 螢幕座標 | s2: `x=c*16−(s2x+64)`, `y=r*16−(s2y+16)`；s3 同理 32；sprite `sx=(x&0x1ff)−64`, `sy=(y&0x1ff)−16` |

Tile code → gfx.bin（M5 已證明的組裝順序，SHA-1 `177ff315…`）映射，
以 snapshot 像素搜尋逐層證明（不是套 DW/WoF 的 bank 表——那是各自 CPS-B ID 專屬）：

- **sprite / scroll2**：16×16 tile index = code 直接索引（`code & 0x7fff`）。
  sprite palette page 0，scroll2 page 2。空白 code s2 = `0x4C00`。
- **scroll3**：32×32 tile index = code 直接索引（Stage 1 code `0x1A00–0x1A7A`），
  palette page 3，空白 `0x1A00`。
- **scroll1**：code `0x88xx–0x96xx`（HUD 字型/頭像/名字）；tile 資料在
  gfx byte `0x200000 + (code & 0x1fff) * 64`，每 code 64 bytes 是 16×8 單位，
  取左半（group stride 2）為 8×8 tile。palette page 1（page 4/5 是其副本）。
  空白 `0x8820`。
- attr：palette = `attr & 31`，flipX `0x20`，flipY `0x40`；
  sprite 多 tile 尺寸在 attr 高 nibble（`nx=((attr>>8)&15)+1` 等，
  子 tile code 步進 +1/+16），未用物件 attr 高 byte `0xFF`。
- CPS-B 暫存器（`0x800160` 起）每幀寫入值已記錄在
  `work/m6gfx/stage1f/capture_summary.txt`（如 `0x800168=0x12F2`、
  `0x800170=0x003F`、`0x800174=0x0002`），語意（優先序/layer/palette ctrl）
  尚未逐一解碼——原型渲染用固定順序 s3→s2→sprite→s1 已達 92–94%。

## 2. 擷取工具與 Stage 1 資料

工具鏈（`work/m6gfx/`）：

- `m6_use_capture.lua`：包 m5 bot（env 驅動）；tap 暫存器；逐幀累積
  可見窗（+1 cell margin）s1/s2/s3 code+attr 計數、雙 bank 物件 code
  （多 tile 展開）、bg cell 世界座標（first-seen 保留，初見後 120 幀內
  允許 margin 預填覆寫，之後變更計數 = dynamic tile 證據）；
  s2x 跳變 >200 判定新 segment；指定幀 dump gfxram + snapshot + regs 供渲染驗證。
- `cpsgfx.py` / `render.py`：gfx 組裝（記憶體內，不保留本體）+ host 渲染器。
- `make_meta.py`：capture txt → `meta/use/*.npy` + `meta/bg/bg0_proto.npz`
  + packed 體積估計 + 寬背景拼圖。
- `m6_capture.lua` / `m6_camlog.lua`：早期探測（指定幀 dump、camera 時間序列）。

Stage 1 量測（3P god/maxlevel，**狀態操控**；自然遊玩的敵人/動畫 tile
覆蓋可能不同，bot 沒觸發的 tile 會缺，靠之後補齊流程）：

| 層 | unique code | (code,attr) 對 | palette 組 | packed 估計* |
|---|---|---|---|---|
| sprite | 4,449 | 12,358 | 20 | 414 KB（unique body 4,374，blank 46） |
| scroll2 | 802 | 995 | 31 | 98 KB |
| scroll3 | 114 | 127 | 17 | 57 KB |
| scroll1 | 363 | 528 | 20 | —（8×8 半格，未估） |

\* WoF mkgfx 式：4bpp packed、裁掉全透明列、相同 tile body 去重。
sprite code 全部至少出現 2 幀（seen once = 0），3264 個出現 ≥60 幀，
垃圾物件污染低；但含 3 玩家全角色 + 全部敵人，單 scene/單角色會少很多。

背景拼圖：seg0 bg2 grid 83×17 cell（449 code）、bg3 35×10（78 code）；
seg1 bg2 67×17（521 code）、bg3 28×10（40 code）。
寬圖 `stage1_bg_wide_seg0.png`（村莊→大樹）、`stage1_bg_wide_seg1.png`
（水車→城鎮→Boss 門）目視正確；magenta 破洞在 seg0 右側轉場 ramp 區外與
大樹/Boss 門後 s3 未擷取處（first-seen 空白），是原型缺陷、已量化記錄，
不是解碼錯誤。palette 在 seg0/seg1 之間有 119 entries 不同（分段換色）。

Dynamic tile 證據：seg0 bg2 僅 53 cell 在定版後變更（max 3 次）；
seg1 bg2 397 cell 變更（max 2,197 次，水車水流動畫一帶）。
即動態背景存在但集中，WoF/DW 的 dyn 覆寫做法適用，量級不大。

## 3. 渲染驗證

`render.py` 以擷取當幀 gfxram + 記錄的 scroll regs 重建，
與同幀 MAME snapshot 逐像素比對（`sidebyside_{2400,6000,7800}.png`，
上 = MAME、下 = host 重建；7800 是「STAGE 1 CLEAR / SCORN 擊敗」畫面）：

| frame | 像素一致率 | 主要差異 |
|---|---|---|
| 2400 | 93.46% | 無敵白閃剪影（2 名玩家）、影子 |
| 6000 | 92.48% | 同上 |
| 7800 | 94.42% | 同上（白閃 + 過關文字下角色） |

差異圖 `diff_2400.png` 顯示差異區正是白閃剪影形狀；背景、HUD
（頭像/名字/血條/數字）、敵人、木桶全部像素一致。
白閃是 palette latch 時機/副本 page 的效果，原型未建模；
自然遊玩（無 god）時此差異只在受擊無敵幀出現。

## 4. 原型範圍與未做部分

已做：CPS-B 佈局/bank 解碼、use 擷取工具、Stage 1 兩 scene bg 拼圖、
meta/use + meta/bg 原型格式、host 渲染驗證、每 scene tile 量測（全關合計）。

未做（明確標示）：

- **MD 背景量化**：bg 還沒轉成 MD 4×15 色 + 8×8 tile 去重的 `.wfpx`/WBG1 blob；
  s2 用了 31 組 palette、s3 17 組，量化品質需逐 scene 人工檢查（M5 已列高風險）。
- **HUD 重排**：384→320 寬、3 玩家 HUD 版面未做（s1 code 已擷取 363 個）。
- **優先序**：s2 priority cell（attr 高 bit，如 `0x400`）壓 sprite、
  sprite priority group、CPS-B 暫存器語意未解碼；草叢遮腳類效果會錯。
- **動態 tile/視差**：dynamic cell 已量測（seg1 水流），覆寫機制未做；
  s3 視差比約 0.66（s3x/s2x 實測），MD plane 捲動比未定。
- **palette 量化/換色**：分段 palette 差異已記錄，cycle 動畫未查。
- **use 分 scene**：目前 use 是全關合計（row0），未依 segment 拆分；
  工具加 segment 維度即可，下一關擷取時做。
- 其餘 6 關、attract/continue/結局/選人畫面的 use 與 bg 全部未擷取；
  bot 未觸發的敵人/動畫 tile 缺漏風險同 WoF 經驗，需多跑次補齊。

## 5. 剩餘工作量估計更新（圖形管線）

M5 估計 4–5.5 milestone；本原型把「CPS-B RAM 識別（1）+ use 擷取工具（0.5–1）」
大部分做完並證明 1 MB/scene 對 Stage 1 足夠，修訂為 **約 3–4 milestone**：

| 項目 | 修訂估計 | 備註 |
|---|---|---|
| 其餘 6 關擷取 + QA | 0.5–1 | 工具已備；每關 bot 跑 ~2.5 分鐘，人工 QA 是主要成本；含 attract/continue/結局補跑 |
| bg MD 量化工具（tilerec 等價） | 1–1.5 | 最大未知：palette 量化品質、動態 cell、優先序 cell |
| mkgfx 打包移植 | 0.5 | Stage 1 packed 570 KB/關，1 MB/scene 有餘裕；角色 bank 切分待定 |
| HUD/文字重排 384→320 | 0.5 | s1 code 已擷取；3P 版面是 kotr 專屬問題 |
| 優先序/dynamic 覆寫 | 0.5 | CPS-B 暫存器語意 + dyn cell 機制（DW 有先例） |

## 6. 產物與清理

- 報告：本檔 `analysis/M6B_GFX_STAGE1.md`。
- 資料：`meta/use/{S,S1,S2,S3}.npy`（WoF shape，row0=Stage 1，其餘 row 空）、
  `meta/bg/bg0_proto.npz`（seg0/seg1 bg2/bg3 grid+origin+changes、palette；
  只存 code/attr/色值，不存街機像素）。
- 工具與證據：`work/m6gfx/`（lua 擷取工具、render.py、make_meta.py、
  stage1f capture txt、sidebyside/diff/寬圖截圖、camlog.txt）。
- Raw dump 清理：歷次 gfxram/wram/regs raw bin 與中間 stage1a–e 目錄已刪除
  （12 MB → 1.2 MB），只保留 capture txt 與截圖證據；gfx.bin 本體未保留，
  `cpsgfx.py` 可由 的 knights.zip 重現組裝。
- `knights.zip` SHA-1 結束驗證未變；WoF_32X 未修改。

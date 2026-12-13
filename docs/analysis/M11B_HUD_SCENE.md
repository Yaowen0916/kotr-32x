# KotR 32X Milestone 11B — HUD（scroll1）+ scene 選擇

日期：2026-12-12。授權繼續。私人研究、非商業、不可散布；
`knights.zip` 結束 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`；
WoF_32X 未寫入、未修改。未碰 OKI、PEVIL、SWD2、TMix。
以 M10 整合 ROM（`work/m10int/`）為基準，工作副本 `work/m11hud/`；
未改 FB blit 效能路徑（bg/sprite blit 迴圈不動，僅新增 HUD/tilemap
層與 packet 欄位），整合由 coordinator 處理（差異清單 §6）。

## 結論先行

- **HUD 完成**：scroll1 層正確渲染（血條/名字/分數/NEXT/INSERT COIN/
  START!/SOLDIER/SCORN boss 血條），palette page 1 精確色，畫在
  sprite 之上（host 順序 s3→s2→sprite→s1）。Stage 1 全程
  `gfx_hud_miss=0`、CRAM overflow=0。
- **scene 選擇完成（Stage 1 範圍）**：warning/title 黑底 scroll1、
  選角 scroll2/scroll3 肖像 tilemap、Stage 1 seg0→seg1 背景自動
  切換（god bot 實測 frame 3598 切換，Scorn boss 區背景正確）、
  Stage 2 起黑底 + sprite/HUD（無 scene image，不再顯示錯誤村莊）。
- **關鍵佈局發現：seg0+seg1+HUD+選角肖像塞得進同一個 1MB scene
  槽**（used 1,025,440 / 1,048,576，spare 23,136 B），免 SSF
  banking、免搬 BGM。ROM 仍 4MB，`kotr32x_m11b.32x`
  SHA-1 `956cfc4a298eefc331ecc0efb0905a1b5c78ec48`，結構驗證 39/39。
- **代價**：gameplay render 率 4.46 → 約 4.0–4.1 fps（HUD 層成本）；
  選角 tilemap 約 2.9 fps（s3 per-pixel blit）。logic 全程不掉幀
  （`logic_missed=dbg_bad=gfx_bad=0`，9,000 幀 god 長跑）。

## 1. 實測依據（先探測、後實作）

三個探測（M10D ROM 唯讀 + 街機原版截圖對照）：

- `probe_state.lua`：attract/warning s1 306 cell、s2/s3 map 全空、
  obj=0；選角 s1 746 cell + s2 map 203 cell + s3 map 91 cell、
  obj=0（肖像是 s2/s3，不是 sprite）；gameplay HUD 180–232 cell。
  累積可見 s1 code 626 個（attract 32 / select 418 / game 551）。
- `probe_regs.lua`：s1x=s1y=0 全程；gameplay s3y=1776、s2y=768；
  warning/title/選角/intro s3y=1792；CPS-B reg 0x164
  （`io_cpsb[18]`）選角/intro=0、其餘=0x1F；Stage 2 gameplay
  s3y=1792（god 長跑實測）——s3y==1776 是 Stage 1 專屬 gameplay
  訊號，不是通用旗標。
- `probe_dump.lua`：選角 s2 code 187 個（0x6120–0x67F6）、s3 code
  56 個（0x1C44–0x1DF1）；warning 畫面有 58 cell 用 code 0xF020
  （attr group 26，填充 tile，index 範圍外，需例外表）。

## 2. 合併 scene image（`tools/pack_combined.py`）

`packed/s1_combined_scene.img`（1MB，私人、含 tile 像素不散布），
cart 佈局不變（scene 仍 0x300000，sprtab 編碼不變）：

| offset | 內容 | 大小 |
|---|---|---:|
| 0x00000 | sprtab（seg0+seg1 sprite/s2 + 選角 s2 union，5,417 code） | 128KB |
| 0x20000 | s3tab（170 code） | 32KB |
| 0x28000 | tile bodies 去重 5,503 個 | 630,040 B（結束 0xC1D38） |
| 0xC0000 | WBG1 seg0（offset 不變，MD plane 路線輸入） | 100,230 B |
| 0xD8790 | WBG1 seg1 | 92,572 B |
| 0xEF130 | KHUD scroll1 pack | 38,510 B |
| 0xF8770 | relocated bodies（15 個） | 7,680 B |
| 0xFF000 | KS11 descriptor（bg0/bg1/hud offset） | 24 B |

- bodies 結束 793,880 > 0xC0000 超出 7,448 B：溢出的 15 個 body
  （7,680 B）搬到 HUD pack 後，sprtab/s3tab entry 重寫指向新址；
  host 驗證 5,538 個 tab body 與未搬移 pack 逐字節相同（bad=0）。
- KHUD 格式：`KHUD` + u16 n_bodies + u16 n_codes + s16 BE
  index[8192]（code 0x8000–0x9FFF，≥0 body / −1 透明 / −2 未打包）
  + 691 個 32B body + 例外表（0xF020）。HUD code 770 個 =
  seg0/seg1 recipe ∪ 全 Stage 1 capture（含過關畫面）∪ 實測
  attract/選角/game code。直接 index 用 16KB 換 slave O(1) 查詢。
- 無 KS11 descriptor 時 runtime 退回 seg0-only + HUD off（舊
  scene.img 相容，不讀垃圾）。

**seg0/seg1 佈局限制（如實記錄）**：合併只對 Stage 1 成立。
Stage 2 兩 scene 必需量 868KB+593KB（M8B），union 必然超過 1MB；
其餘關卡 + 角色 bank 策略未定前，SSF banking 或分段載入仍是
Stage 2+ 的前提。本版 Stage 2+ 顯示黑底 + sprite + HUD
（sprite tile 多數 miss，`gfx_spr_miss` 累積，屬預期）。

## 3. Runtime 變更

- **packet 擴充**（既有 map 不動，新增於 spare）：HUD packet
  （48×28 s1 window u32 entry + palette page1）、tilemap packet
  （s2 25×15 + s3 13×8 window + palette page2/3）、packet header
  byte 8–18（scene / bg_mode / s1x / s1y / tilemap origin）。
  `GFX_RAM` 由 0x06033000 移至 0x06034000（.hot 長到 13,476 B，
  原 margin 只剩 344 B；新 margin 2,908 B，spare map 結束
  +0x9A00 仍在 0x06040000 內）。**coordinator 注意：Render 子任務
  若也動 GFX_RAM/hot 上限，此處需仲裁。**
- **HUD blit**（slave）：centre-crop 幾何與其他層一致（x−32）；
  先 `hud_alloc` 預留實際用到的精確色（文字/肖像不被擠到
  nearest-colour），再 bg→sprite→HUD。bg 非 WBG1 時 CRAM
  slot 1–60 釋放給 sprite+HUD（選角 cram_used 134、intro 152，
  overflow 0；gameplay 最高見 116）。
- **選角 tilemap blit**：s3 32×32（page3）→ s2 16×16（page2，
  共用 sprite tile blit）→ sprite → s1。`gfx_tile_miss` 累計
  32（選角轉場期），穩定後不增。
- **scene 狀態機**（master，`main_m10.c`）：bg_mode 0=off
  （warning/title）、1=WBG1（s3y==1776 且 scene_valid）、
  2=tilemap（s3y≠1776 且 `io_cpsb[18]==0` 且 scene_valid）；
  seg0→seg1 = Stage 1 內 prev s2x≥400 → s2x<0（不論 s3y）；
  seg 重置只在 mode 2（選角/intro）進入時；stage≠0 且非
  gameplay 時 scene_valid=0（Stage 2+ 黑底）。
  - 第一版偵測（prev≥700 且要求 s3y==1776、非 gameplay 就重置
    seg）**從未切換**：1P god 實測 seg0 gate s2x=452 直接重置
    −64，且轉場期 s3y 離開 1776。修正後 frame 3598 切換成功。
  - 未驗證：seg0 死亡重生 s2x 由 ≥400 掉到 <0 會誤切 seg1；
    seg1 內 continue；attract demo 進 seg1 後重啟。

## 4. MAME scripted 驗證

| 跑次 | 幀數 | 結果 |
|---|---:|---|
| 自然 pad（M10D 排程） | 4,800 | warning/選角/Stage1 HUD 正確；hud_miss 0（F020 例外表修正前 6,148）；logic 1:1 |
| god bot（WRAM 狀態操控：energy/lives/invincible/level16/timer，1P coverage 移動型態） | 9,000 | seg1 frame 3598 切換；Scorn 擊敗、stage 00→01；Stage 2 黑底+HUD；missed/bad 全 0 |

截圖（`work/m11hud/`，私人）：`m11b_warning_f590.png`、
`m11b_charselect_f990.png`（三肖像 + PLAYER SELECT）、
`m11b_stage1_f2400.png`（Arthur 血條/分數 180/NEXT 12000/SOLDIER）、
`m11b_seg1_f4799.png`（seg1 城鎮）、`m11b_scorn_f7198.png`
（Scorn boss + 血條）。選角第一幀肖像仍黑（flip lag，約
200 幀內補上，render 率低所致）。

render 率：gameplay 約 4.0–4.1 fps（M10 4.46）、選角約 2.9 fps。
未做 HUD 384→320 重排：P1 肖像左半與 P3 右側被 centre-crop 切掉
（與 bg/sprite 幾何一致，M6B 已列的專屬問題，未在本任務範圍
假裝解決）。

## 5. 已知限制 / 未驗證

- HUD 邊緣裁切（上）；3P HUD 版面未重排。
- scene 偵測是 Stage 1 專屬啟發式（s3y/cpsb164/s2x 門檻），
  Stage 2+ scene descriptor 需逐關量測；死亡誤切未驗證（§3）。
- Stage 2+ 無 scene image（黑底）；其 HUD code 有 miss
  （god 跑 stage2 期 hud_miss 累計 236，含過關/ intro code）。
- priority/dynamic cell、palette drift 處理不變（M10B §5）。
- 實機未驗證（同 M10D 清單）；render 率仍是 FB 路線硬限制，
  MD plane 上傳仍是正規下一步——屆時 WBG1 seg0 offset 不變，
  seg1 offset 在 KS11 descriptor，HUD/tilemap packet 可沿用。

## 6. 差異檔案清單（供 coordinator 整合，基準 work/m10int/）

修改：
- `sh2/render_gfx.c`（+396 行 diff：HUD/tilemap blit、雙 scene
  parse、packet 擴充、GFX_RAM 移位、slot_lo）
- `sh2/render_gfx.h`（counters、gfx_master_vint 簽名改
  `gfxram` + `bg_mode`）
- `sh2/main_m10.c`（scene 狀態機 + 新呼叫簽名）
- `sh2/layout.h`（GFX_RAM 註解）
- `md/boot.s`（標題 M10D→M11B，僅字串）
- `build.sh`（OUT=m11b、pack_combined 步驟、scene 路徑、
  hot 上限 12288→16384、syms 增 HUD/scene/io_cpsa/io_cpsb）
- `tools/mkrom.py`（hot 上限 0x3000→0x4000）
- `tools/verify.py`（標題、combined scene、KS11/KHUD 檢查，
  36→39 項）
- `run_mame.sh`（M11 probe 介面，M11_VIDEO/BOT/END）

新增：
- `tools/pack_combined.py`（合併打包器，確定性重生 scene image）
- `hud_extra_codes.txt`、`charselect_codes.txt`（code 清單，無像素）
- `probe_m11.lua`、`probe_state.lua`、`probe_regs.lua`、
  `probe_dump.lua`、`arcade_ref.lua` + 各 log
- `packed/s1_combined_scene.img` + `manifest.json`（私人，不散布）
- 截圖 5 張（§4）

整合衝突點預警：`gfx_master_vint` 簽名、GFX_RAM 位址、.hot
margin 2,908 B、scene.img 換成合併版（bg0 offset 不變）。

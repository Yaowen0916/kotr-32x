# Knights of the Round 32X — Milestone 8 子任務 B：tilerec 等價打包器 + Stage 2 圖形泛化

日期：2026-12-12。私人研究、非商業；只使用 的 `knights.zip`
（SHA-1 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，結束時驗證未修改）。
WoF_32X 唯讀查證，未修改。截圖與打包成品僅供 本人
（`work/m8gfx/`），不散布。擷取為**狀態操控**（3P god/maxlevel bot，
M6 參數，輸入 ioport pulse，非自然遊玩）；截圖中 god mode 白閃剪影
在 host 渲染與 MAME 的差異中占大宗，與打包/量化無關。

## 結論先行

- **tilerec 等價打包器完成**（`work/m8gfx/tilerec.py` +
  `pack_capture.py`）：capture grid → M7A 量化（per-scene 4×15 shared
  池）→ WoF `bg.c` 相容的 WBG1 MD 背景 blob + WoF `mkgfx_ssf` 版式
  1 MB scene image（sprite/scroll2/scroll3 tile）+ scroll1 pack +
  無像素 recipe（`meta/bg/*.kpx.npz`，給 ROM 可確定性重生 blob）。
  Stage 1 兩 scene 重現 M7 數字逐項相同（ΔE 10.46/8.70、MD tile
  2,775/2,517），blob 回讀寬圖與直接量化渲染 **100% 像素一致**，
  四個 scene 皆然。
- **Stage 2 泛化成功**：同 bot 參數全程擷取（frame 2100–18864，
  16,764 幀累積，stage byte 1→2 過關），**2 個 scene**，但 seg0
  極長（s2x −64→2880，12,638 幀；Stage 1 seg0 只有 832/2,882 幀）。
  量化 ΔE seg0 **9.07**（原色 161）/ seg1 **5.98**（原色 62），
  都只比 MD 色深下限高 0.53/0.06——M7 結論在 Stage 2 成立，
  seg1（Boss 區）甚至幾乎免費。
- **體積在 WoF 經驗範圍內、1 MB/scene 夠用**：四 scene 必需量
  （表 + tile body + bg blob）585–868 KB，最大的 s2seg0 還剩
  180 KB 可填其他 scene tile；MD tile 1,156–3,925（WoF 649–6,562），
  bg blob 42–145 KB（WoF 上限 256 KB 才需移位）。
- **host 對 MAME 像素一致**：Stage 2 七幀中六幀 88.2–95.9%
  （目標 ≥92% 者三幀 92.1/91.7/95.9，餘者差異幾乎全是 god 白閃
  與 sprite 區，背景/HUD 差異 ≤1.8%）；第七幀是過關 fade 的
  palette latch 時機差（13.3%，見 §4）。打包 blob 回讀渲染對
  量化 host 背景 86.0–100%，低者是 dynamic cell（可破壞柵欄）。

## 1. 打包器設計（WoF 格式查證後自寫）

WoF 的 `conv.py`/`tilerec.py` 不在 repo（M7A 已查證），本打包器依
WoF runtime 實際讀的格式自寫，目標是產出物能被 WoF 式 runtime
直接消費：

- **MD 背景 blob（WBG1，`p1/md/bg.c` 相容）**：magic `WBG1`、
  tiles/tline/planeA/planeB offset（+8/+12/+16/+20，+4 放 tile 數，
  bg.c 不讀）、+0x18 起 64 個 MD CRAM palette word（4 line × 16，
  index0=0）、plane header（x0,y0,w,h,bs,nby,bmap/blk offset）、
  32B MD 4bpp tile、每 tile 1 byte 的 `tline`、block map
  （cell u16：tile id bit0–12、hflip bit13、vflip bit14）。
  scroll2→plane A、scroll3→plane B，共用 tile 池與 4 條 line 池。
  CPS attr flip 同時鏡射 subtile 在 16/32 cell 內的位置並 XOR 進
  MD flip bit；tile 去重折疊四種 flip variant。block shift 在
  2/3/4 中選 map 總量最小者（四 scene 皆選 2）。
  plane origin 以 segment 起始 camera 為基準正規化
  （base8 = ((sx+64)/8,(sy+16)/8)，recipe 有存），y0 不再帶
  CPS 的 768/1792 常數偏移；runtime camera 公式寫在
  `tilerec.py` docstring。
- **32X sprite image（`mkgfx_ssf.py` 版式）**：1 MB，
  `sprtab` u32[0x8000]（r0<<28|r1<<24|位址）+ `s3tab` u32[0x2000]
  於 +0x20000，4bpp tile（pen15 透明、裁透明列、相同 body 去重）
  自 +0x28000，bg blob 放 +0xC0000（>256 KB 時 +0xB0000，同 WoF），
  放不下的 tile 接在 bg 之後。sprtab 收 sprite + scroll2 code
  （bg 關閉畫面/priority punch 時 32X 要畫 s2，同 WoF 的 S|S2），
  s3tab 收 scroll3 code。與 WoF 差異一處：body 去重鍵不含 r0
  （entry 各自帶 r0/r1，指向同一 body 合法），只會更小。
- **scroll1 pack**：用到的 8×8 HUD tile 去重後 32B/body，
  code→body 索引存 recipe（WoF 是整塊 s1 區，kotr code 範圍
  0x88xx–0x96xx 不同，之後接 slot5 佈局時再定）。
- **recipe**（`meta/bg/{s1seg0,s1seg1,s2seg0,s2seg1}.kpx.npz`）：
  grid code/attr/changes/origin、scene palette、量化 lines、
  subtile→line 指派、四層 code 清單、base8。無街機像素；
  打包 blob/image 含 tile 像素，只放 `work/m8gfx/packed/`，
  僅供，不散布。
- **驗證內建**：`parse_wbg1()` 以 bg.c 語意回讀 blob（block map
  展開、tline、flip），寬圖與不經 blob 的直接量化渲染逐像素
  比對；另以 blob 採樣 snap 幀背景與量化 host 渲染比對（§4）。

擷取工具亦升級（`work/m8gfx/m8_use_capture.lua`，M6 工具的超集）：
use 依 segment 分開累積（per-scene 打包需要，M6 只有全關合計）、
每 segment palette dump + 每 600 幀 palette drift 檢查、camlog。
Stage 1 以新工具重擷取，幀數/segment/過關幀與 M6 逐項相同
（6,090 幀、seg 2882/3134/74、frame 8190 過關），證明確定性，
且補齊 M7 缺的 seg1 palette 與 per-scene use。

實務發現：MAME 加 `-video none`（`KOTR_VIDEO=none`）後擷取速度
52–117% → 82–241%，且 snapshot 仍正常；Xvfb window 路徑在系統
高負載時 autoboot script 會長時間不啟動（bot.log 不產生），
之後擷取一律用 video none。

## 2. 四個 scene 打包統計

| scene | 幀數 | s2x 範圍 | 原色 s2/s3 | ΔE（色深下限） | MD tile | bg blob | sprite/s2/s3 code | 必需量* | 1MB 剩餘可填 |
|---|---|---|---|---|---|---|---|---|---|
| s1seg0 | 2,882 | −64→832 | 109/52 | 10.46（9.90） | 2,775 | 100,230 B | 2393/501/78 | 584,646 B | 463,920 B |
| s1seg1 | 3,134 | −64→576 | 137/36 | 8.70（8.19） | 2,517 | 92,572 B | 2950/541/40 | 627,564 B | 421,008 B |
| s2seg0 | 12,638 | −64→2880 | 100/86 | 9.07（8.54） | 3,925 | 145,452 B | 4502/623/116 | 868,092 B | 180,480 B |
| s2seg1 | 4,040 | −64→320 | 46/23 | 5.98（5.92） | 1,156 | 42,462 B | 3613/157/43 | 592,782 B | 455,792 B |

\* 必需量 = sprtab+s3tab（163,840 B）+ 去重 tile body + bg blob；
scroll1 pack 另計 6,272–8,832 B/scene。剩餘可填 = bg 前空隙 +
image 尾端（WoF 會填其他 scene 的 tile 提高命中率）。

判讀：

- **與 WoF 經驗對照**：MD tile 1,156–3,925 在 WoF 每 scene
  649–6,562 內；bg blob 最大 145 KB < 256 KB，不需 WoF 的
  +0xB0000 移位路徑；1 MB/scene image 四 scene 皆有餘裕。
  最緊的是 s2seg0（長 scene、敵人種類多，sprite code 4,502），
  仍剩 180 KB。且這是 3 玩家全角色 tile 都算進 scene image；
  若比照 WoF 把角色 tile 移到 character bank，scene image
  還會再小一截——目前不需要。
- Stage 2 seg0 的長度是新資訊：單 scene 地圖寬 420 個 8px cell
  （s2 plane），約 Stage 1 seg 的 3.6 倍。scene 切分不是
  「每關 2 個等長 scene」，之後各關擷取時間與 tile 預算要
  以最長 scene 為準；但體積證明最長者仍裝得下。
- `meta/use/{S,S1,S2,S3}.npy` 已加 row1 = Stage 2 全關 code
  （6744/393/699/147，row0 Stage 1 不變）。

## 3. Stage 2 量化與 palette

- seg0 原色 161、ΔE 9.07、p95 15.17、max 56.1（稀有色）；
  seg1 原色 62、ΔE 5.98、p95 11.74、max 33.0。條數代價
  （ΔE − 色深下限）0.53/0.06，與 Stage 1 的 0.56/0.51 同級
  或更小。寬圖對照 `wide_s2seg{0,1}_compare.png` 目視接近，
  無 banding；seg0 右段 s3 magenta 是視差層地圖較短的未擷取區
  （同 M6 原型缺陷性質），不是解碼錯誤。
- **palette drift（新量測）**：Stage 1 兩 seg 全程 drift 0；
  Stage 2 seg0 中段起 s3 page 有 24–31 個 entry 變色
  （group 9/18/22/23/25/26/27，顏色略變亮，frame 6000 尚無、
  9000 已有），seg1 只有 sprite page 一組 15 entry。
  量化以 segment 起始 palette 擬合，後段幀背景 ΔE 仍
  8.8–9.9（§4），未崩壞；但這表示「per-scene 一組 palette」
  在 Stage 2 seg0 是近似——之後 runtime 可在 palette 變化點
  更新 MD CRAM line（tile index 不變、只換 line 顏色需重新
  擬合該段），或把長 scene 在 palette 變化處切 sub-scene。
  列為後續 QA 項目，不推翻分工結論。
- CRAM 壓力（sprites+HUD 同屏色）：Stage 2 七幀 118–184 色，
  距 WoF 242 可用槽餘裕 58–124 槽，與 Stage 1（143–171）同級。

## 4. 幀對照（host vs MAME，狀態操控）

Stage 1 三幀重現 M6/M7：93.5%/92.5%/94.4%，blob 回讀背景
對量化 host **100%**（三幀皆然）。

Stage 2 七幀（`compare_s2_<frame>.png`：MAME/host 原版/量化/diff）：

| frame | seg | s2x | host 對 MAME | 排除 MAME 白閃後 | 差異中 sprite 區占比 | blob 對量化背景 | 背景 ΔE |
|---|---|---|---|---|---|---|---|
| 2700 | 0 | 138 | 92.1% | 97.4% | 6.8%（總差 7.9%） | 99.4% | 10.25 |
| 6000 | 0 | 707 | 88.7% | 92.6% | 9.4%（11.3%） | 100% | 9.08 |
| 9000 | 0 | 1670 | 91.7% | 96.9% | 8.0%（8.3%） | 98.5% | 8.82 |
| 12000 | 0 | 2162 | 88.2% | 93.8% | 11.0%（11.8%） | 86.0% | 9.94 |
| 15000 | 1 | 2 | 89.6% | 89.8% | 9.5%（10.4%） | 100% | 5.99 |
| 18000 | 1 | 320 | 95.9% | 95.9% | 3.8%（4.1%） | 100% | 6.95 |
| 18750 | 1 | 320 | 13.3% | 12.2% | —（fade） | 100% | 7.00 |

- 未達 92% 的幀，差異幾乎全在 sprite 區（god 白閃剪影 +
  影子/優先序，M6 已知未建模），背景區差異 0.3–2.0%、HUD 0%。
  這是擷取方式（god mode）的產物，不是打包或解碼錯誤；
  自然遊玩只在受擊無敵幀出現。
- **tilemap wrap bug 發現並修復**：M6/M7 host renderer 迭代
  tilemap col 0–63 不 wrap，scene 捲過 64-cell 邊界
  （s2x > ~960）後背景整片消失（frame 9000 初版一致率 36.7%）。
  Stage 1 snap 從未跨界所以沒暴露。`pack_capture.py` 的
  `WrapQRenderer` 改以世界座標迭代、tilemap 索引 mod 64，
  修後 9000 回到 91.7%。之後 runtime 的 MD plane 串流本來
  就是 wrap 設計（WoF 42×29 視窗），此 bug 只在 host 驗證工具。
- blob 對量化背景低於 100% 的三幀：12000 的 86.0% 主要是
  s2 dynamic cell（可破壞柵欄：grid 存 first-seen 完整版、
  該幀已破壞）占背景可見區 10.6%，s3 占 3.3%（palette drift）；
  9000 的 98.5% 是 s3 palette drift；2700 的 99.4% 是 s2
  dynamic 0.6%。即打包本身無損，差異來自 settled grid 與
  該幀實際 tilemap 的已知落差（dynamic 覆寫機制未做，M6 已列）。
- 18750 是「STAGE 2 CLEAR」fade 中：gfxram palette 已整頁
  換色、MAME snapshot 還停在前一階，host 與 MAME 全畫面色階
  差一階（13.3%），但 blob 對量化 host 仍 100%——是
  palette latch 時機，不是打包問題。此幀不計入一致率判讀。

## 5. 未驗證與下一步

未驗證：32X/MD 實機或模擬器讀 blob（格式依 bg.c 語意回讀驗證，
未上機）、dynamic cell 覆寫（s2seg0 324 cell、s2seg1 254 cell
有變更紀錄）、priority cell（s2 attr 高 bit：s2seg0 761 cell、
s1 兩 seg 174/210 cell，未解碼，之後走 32X 前景重畫）、
palette drift 的 runtime 處理、HUD 384→320、其餘 5 關與
attract/選角/結局擷取、bot 未觸發 tile 的缺漏補齊（同 WoF 經驗
需多跑次/角色 bank 策略）。

下一步建議：其餘 5 關以同一工具鏈逐關擷取+打包+QA
（每關約 1–7 分鐘擷取，video none 後更快）；MD 側 bg.c 移植
讀 WBG1 blob 做第一個模擬器可驗的背景；dynamic/priority cell
機制；palette drift 變化點偵測（drift 檢查已在擷取工具內，
可加變化幀記錄）。

## 6. 產物

- 報告：本檔 `analysis/M8B_TILEREC_STAGE2.md`。
- 工具：`work/m8gfx/tilerec.py`（打包器）、`pack_capture.py`
  （driver + wrap renderer + 幀對照）、`m8_use_capture.lua`
  （per-segment 擷取）。
- 資料：`meta/bg/{s1seg0,s1seg1,s2seg0,s2seg1}.kpx.npz`
  （recipe，無像素）、`meta/use/*.npy` row1 = Stage 2。
- 證據（僅供）：`work/m8gfx/` 下 `compare_{s1,s2}_*.png`、
  `wide_*_compare.png`、`pack_stats_{s1,s2}.json`、
  `capture_{s1,s2}/`（use/bg/camlog/regs/palette，raw gfxram
  已清理）、`snaps_{s1,s2}/`、`packed/`（WBG1 blob、scene
  image、s1 pack，含 tile 像素，不散布）。
- `knights.zip` SHA-1 結束驗證未變；WoF_32X 未修改；
  未碰 TMix/PEVIL/otvdm/EPUB。

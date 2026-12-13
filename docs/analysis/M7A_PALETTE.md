# Knights of the Round 32X — Milestone 7 子任務 A：palette 量化原型

日期：2026-12-12。私人研究、非商業；只使用 的 `knights.zip`
（SHA-1 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，結束時驗證未修改）。
WoF_32X 唯讀查證，未修改（git 乾淨）。截圖僅供 本人對照
（`work/m7pal/`），不散布。擷取為**狀態操控**（3P god/maxlevel bot，
同 M6 參數，非自然遊玩）；截圖中 god mode 白閃剪影在原版 host 渲染與
量化渲染都存在、與量化無關，沿用 M6 標示。

## 結論先行

- **走 WoF 的分工，palette 不是瓶頸**：sprites + scroll1（HUD/文字）走
  32X 256 色 CRAM 精確色；scroll2/scroll3 背景走 MD 雙 plane、每 scene
  4 組 × 15 色。Stage 1 兩 scene 量化原型完成，目視與原版非常接近
  （`compare_{2400,6000,7800}.png`、`wide_seg{0,1}_compare.png`），
  無明顯 banding 或色塊崩壞，水流藍、草地、石牆色相都保留。
- **誤差主要來自 MD 9-bit 色深本身，不是 4×15 條數**：152/155 個背景
  原色壓到 60 色槽，平均 ΔE 只比「無條數限制、只 snap 到 MD 色階」
  的下限高 0.5–0.6。換句話說 M6 列的最大未知（s2 用 31 組 palette）
  在 Stage 1 已解除：原色本來就高度聚集，60 槽夠用；真正的代價是
  CPS 12-bit → MD 9-bit 的系統性色階位移（略增對比/飽和），WoF 的
  「色階略減」就是這個，且無法靠任何 MD 路徑避免。
- **32X 直接色 / 全層 32X 不值得**：packed-256 全層同屏可見色
  226–247（320 裁切後），已貼/超 WoF 的 242 可用槽，且 SH-2 要每幀
  重畫雙層全屏背景（WoF 現在只畫 sprites+HUD+遮擋就已是 30 FPS、
  重場景 18–25 FPS）。direct-color（32K）模式色深精確，但
  320×224×2B = 140KB > 32X 單一 framebuffer 128KB，雙緩衝全高
  做不到，且同樣有全屏重畫成本。**建議：MD 背景量化路徑定案**，
  32X 只負責 sprites/HUD/前景遮擋（同 WoF）。

## 1. WoF 實際怎麼做（repo 查證，非推測）

- README 明示分工：副 SH-2 繪角色/文字/HUD/前景遮擋；MD 68000+VDP
  雙層卷軸背景；「角色、文字與 HUD 由 32X 繪製，發色與街機一致；
  背景由 MD 處理，每關壓縮為 4 組 15 色（色階略減）」。
- 32X 端是 **packed-pixel 256 色模式**，不是 direct color：
  `p1/sh2/render.c` `render_init` 設
  `MARS_VDP_DISPMODE = MARS_VDP_MODE_256 | MARS_VDP_PRIO_32X`
  （`mars.h` 另有 `MARS_VDP_MODE_32K` 但未使用）。
- CRAM 動態分配（`build_palette`/`slot_of`）：slot 0 = 透明（露出 MD
  plane）、1–242 = 本幀 CPS 顏色的精確去重（亮度 nibble 經 `t5` 表
  轉 5-bit）、243–254 = UI 色、255 = 白。背景開啟（bgon）時只把
  page 0（sprites）+ page 1（scroll1）顏色放進 CRAM；背景關閉的畫面
  （標題/劇情/選角等）才連 scroll2/3 一起由 32X 畫。槽滿時退化為
  最近色（`slot_full`），並有整表重建的修正路徑。
- MD 端（`p1/md/bg.c`）：scroll2 → plane A、scroll3 → plane B；
  每 scene 一份 WBG1 blob（4 條 palette line 在 header 0x18 起、
  每 tile 一 byte 的 line 編號 `bg_tline`、block map），VRAM tile
  cache 1,712 個（refcount 串流進 64×32 name table 的 42×29 視窗）。
  兩 plane **共用** 4 條 line 的池（tile 去重跨層），不是各分 2 條。
  查證 11 個 `meta/bg/*.wfpx`：每 scene 649–6,562 個 MD tile，
  line 使用分布不均（有的 scene 一條 line 幾乎只放空 tile）。
- **量化工具本身不在 repo**：`bg/conv.py`、`bg/tilerec.py` 只在註解
  被引用，repo 只存 `.wfpx` 配方（tile 參照 + 顏色 LUT + map +
  palette，無像素）。所以 kotr 的量化器必須自己寫——本子任務已寫
  原型（見 §2），之後的 tilerec 等價打包器也要自己接。

## 2. 量化原型方法

工具 `work/m7pal/quantize.py`（+ `render_compare.py`、`wide_bg.py`、
`experiments.py`）：

- 資料：M6B `meta/bg/bg0_proto.npz` 兩 segment 的 bg2/bg3 世界座標
  grid；palette 用本次重擷取的 frame 2400（seg0）/ 6000（seg1）
  gfxram（兩 segment palette 差 119 entries，必須分 scene 量化）。
  重擷取以 M6 相同參數跑 `m6_use_capture.lua`，結果與 M6 逐項相同
  （use 檔大小、capture_summary、snapshot 大小、host 對 MAME 一致率
  93.5%/92.5%/94.4% 全數重現），證明確定性。raw gfxram dump 用後
  已清理（同 M6 慣例）；重跑需先重擷取。
- 單位：8×8 subtile（MD tile 大小）。每個 unique subtile
  （layer, code, CPS palette 組, 子塊）帶顏色直方圖，權重 = 在
  scene grid 的出現次數 × 像素數。pen 15 = 透明，不占色槽。
- 最佳化：交替最佳化——subtile 指派到誤差最小的 palette line，
  每條 line 以加權 k-means（k=15）重擬合，中心 snap 到 MD 9-bit
  色階（線性模型 0,36,73,…,255）；多 restart 取最佳。誤差以
  ΔE76（Lab）與 RGB RMSE 報告，權重為像素數。
- 變體對照：shared 4 條（WoF 式共用池）；分層專用（s3 占 1 條/
  s2 占 3 條、2/2）；全域 60 色無 tile 約束（下限）；只 snap 色深
  無條數限制（下限）；全關共用一組（不分 scene）；Lab 空間最佳化。

Stage 1 背景原色統計：seg0 unique subtile 3,040（s2 1,808 +
s3 1,232）、背景原色 152（s2 109、s3 52）；seg1 subtile 2,808
（s2 2,152 + s3 656）、原色 155（s2 137、s3 36）。
（M6 的「s2 31 組 palette」是 CPS 組數；實際用到的顏色只有約
110–140 個，這是量化可行的根本原因。）

## 3. 量化結果（scene grid 全部背景像素加權）

| seg | 方案 | 平均 ΔE | p95 ΔE | 最大 ΔE | RGB RMSE | MD tile 數 |
|---|---|---|---|---|---|---|
| 0 | **shared 4×15（採用）** | **10.46** | 13.85 | 50.9 | 19.48 | 2,775 |
| 0 | s3=1 / s2=3 專用 | 10.89 | 18.13 | 37.5 | 19.97 | 2,769 |
| 0 | s3=2 / s2=2 專用 | 10.62 | 16.07 | 45.4 | 19.53 | 2,777 |
| 0 | 全域 60 色（無 tile 約束，下限） | 10.07 | — | 41.2 | 18.64 | — |
| 0 | 只 snap MD 色深（無條數限制，下限） | 9.90 | — | 14.2 | 18.31 | — |
| 0 | 全關共用一組 palette | 10.54 | 16.27 | 56.3 | 19.96 | — |
| 1 | **shared 4×15（採用）** | **8.70** | 15.54 | 43.9 | 18.20 | 2,517 |
| 1 | s3=1 / s2=3 專用 | 8.62 | 14.39 | 37.5 | 18.37 | 2,516 |
| 1 | s3=2 / s2=2 專用 | 8.63 | 14.19 | 35.3 | 18.59 | 2,517 |
| 1 | 全域 60 色（下限） | 8.33 | — | 23.2 | 17.55 | — |
| 1 | 只 snap MD 色深（下限） | 8.19 | — | 14.2 | 17.26 | — |
| 1 | 全關共用一組 palette | 8.94 | 15.92 | 65.7 | 18.80 | — |

（原始數據 `quant_results.json`、`experiments.json`；palette line
內容 `quant_seg{0,1}.npz`。）

判讀：

- **條數代價很小**：shared 4×15 只比色深下限高 ΔE 0.56 / 0.51，
  比無 tile 約束的 60 色高 0.39 / 0.37。tile 約束（一個 8×8 只能
  用一條 line）幾乎免費。
- **ΔE 絕對值看似大、目視卻接近**：CPS 色階（nibble×17）與 MD
  色階（步距約 36）幾乎不重合，所以 100% 背景像素的 RGB 值都
  變了、平均 ΔE 8.7–10.5；但位移是系統性的（全體略增對比），
  相對明暗與色相保留，截圖對照下差異主要是「稍微鮮豔一點」。
  這正是 WoF README 說的「色階略減」，不是量化崩壞。
- **分層專用不值得**：s3 專用 1–2 條只在 seg1 微幅改善平均、
  seg0 反而變差；shared 池（WoF 做法）整體最穩，且 tile 跨層
  去重。結論：不預分，4 條全共用。
- **per-scene 值得**：全關共用平均只差 +0.08/+0.24 ΔE，但最大
  ΔE 惡化到 56/66（稀有色被犧牲）；scene 切換時重載 palette
  本來就免費（WoF 每 scene 一份 blob），維持 per-scene。
- **最大 ΔE 43–51 是稀有色**（權重極低的像素，如小面積鮮豔
  點綴）；p99 只有 21.6。之後打包器可加「鮮豔色保護」權重
  壓最大誤差，代價是平均微升——屬調味，非必要。
- Lab 空間最佳化試過，平均 ΔE 反而較差（10.69/9.47，snap 後
  局部最佳），不採用；RGB 空間 + 多 restart 已夠。
- MD tile 數 seg0 2,775 / seg1 2,517（tile 本體約 87/79 KB），
  在 WoF 每 scene 649–6,562 的範圍內；VRAM cache 1,712 是串流
  視窗、不是總量上限。blob 體積對 1 MB/scene 預算無壓力。
- 敏感度：若 MD DAC 以非線性實測色階（0,52,87,116,144,172,
  206,255）顯示，同一組 CRAM 選擇的平均 ΔE 變為 7.98 / 9.46
  （一好一壞）。色階模型影響約 ±1–2.5 ΔE，屬顯示端差異
  （實機/模擬器 palette 設定），不改變路徑結論；之後可在打包器
  選定目標顯示模型再微調 snap。

## 4. 三幀截圖對照（M6 幀 2400/6000/7800）

`compare_<frame>.png`：MAME / host 原版 / 量化版（背景 4×15、
sprites+HUD 精確）/ diff×4。7800 為 Scorn 擊敗過關畫面。
三幀皆含 god 白閃（狀態操控），原版與量化版相同。

| frame | seg | host 對 MAME 一致 | 量化改變像素（全畫面） | 背景可見區平均 ΔE | 全畫面平均 ΔE | 最大 ΔE |
|---|---|---|---|---|---|---|
| 2400 | 0 | 93.5% | 79.7%（=背景可見區全數） | 10.27 | 8.19 | 31.9 |
| 6000 | 1 | 92.5% | 72.1% | 10.41 | 7.50 | 25.8 |
| 7800 | 1 | 94.4% | 71.8% | 10.63 | 7.63 | 31.5 |

量化只動背景像素（sprites/HUD 逐像素不變，diff 圖黑剪影即
角色/HUD 區）；背景像素 RGB 全數改變的原因見 §3（色階不重合），
不是每像素都「變色」——目視差異遠小於數字暗示。

## 5. 32X 路徑評估：palette 壓力實際落在哪層

同三幀顏色普查（可見像素 unique 色，`census.json`）：

| frame | sprites+HUD（s1） | 背景（s2+s3） | 全層 384 寬 | 全層 320 裁切 |
|---|---|---|---|---|
| 2400 | 143 | 110 | 246 | 226 |
| 6000 | 168 | 112 | 262 | 247 |
| 7800 | 163 | 106 | 252 | 237 |

- **WoF 分工下壓力很輕**：32X CRAM 只裝 sprites+HUD 的 143–168 色，
  距 242 可用槽還有 74–99 槽餘裕（3P 同屏 + 敵人 + 木桶的場面）。
  MD 背景 60 槽裝約 110–155 原色，§3 證明代價小。兩邊都不緊。
- **全層 packed-256**：320 裁切後 226–247 色，一幀已超 242、
  另兩幀貼線；這還是沒算 HUD 重排、受擊白閃幀、更多敵人、
  palette 動畫的幀。超槽時 WoF 的做法是最近色退化（角色色被
  換掉，比背景色階位移更顯眼）。加上 SH-2 每幀重畫雙層全屏
  背景（320×224 兩層、含透明判斷）——WoF 現在不畫背景已是
  30 FPS 主流、遮擋重場景 18–25 FPS，全屏背景重畫必然再砍
  幀率，且失去 MD plane 的硬體捲動/視差。**不可行（或代價
  遠高於收益）**。
- **direct-color 32K**：色深精確（15-bit ⊃ CPS 12-bit），無 CRAM
  壓力；但每像素 2 bytes，320×224 = 140 KB > 32X framebuffer
  單緩衝 128 KB，雙緩衝全高 224 做不到（320 寬上限約 204 行），
  要嘛裁高度、要嘛單緩衝撕裂；寫入量又是 packed 的兩倍，全屏
  重畫成本最高。WoF 沒用它（`MODE_32K` 只定義未使用）不是
  偶然。**不建議**。
- **混合補強（WoF 已有先例）**：MD 背景為主，少數需要壓過
  sprites 的前景 cell（草叢遮腳、柵欄、瀑布前緣）由 32X 以
  精確色重畫（WoF 的 foreground occlusion / priority punch）。
  kotr 的 s2 priority cell（attr 高 bit，M6 已記錄未解碼）之後
  走這條，不影響 palette 結論。

## 6. 結論與給 coordinator 的整合建議

1. **圖形分工定案（同 WoF）**：MD plane A/B = s2/s3 量化背景
   （per-scene 4×15 shared 池）；32X packed-256 = sprites + s1
   HUD/文字 + 前景遮擋，CRAM 動態去重（slot 0 透明、UI 保留
   區比照 WoF）。不需要 direct color，不需要全層 32X。
2. **M6 最大未知解除**：Stage 1 證明 4×15 量化品質可接受且
   tile 數/體積在 WoF 經驗範圍內。圖形管線剩餘工作（M6 估
   3–4 milestone）中「bg MD 量化工具 1–1.5」的風險部分已
   退場，剩下的是工程部分：tilerec 等價打包器（subtile 指派
   → MD tile 去重 → WBG1 式 blob + 配方）、dynamic cell
   （seg1 水流 397 cell）覆寫、priority cell、其餘 6 關擷取
   後逐 scene 跑同一量化器做 QA（每 scene 看平均/最大 ΔE 與
   寬圖，異常 scene 再人工調權重）。
3. **量化器可直接沿用**：`work/m7pal/quantize.py` 的 Scene +
   交替最佳化就是打包器的前半；輸入換成各 scene 的 grid +
   palette 即可。建議打包時加兩個選項：鮮豔/稀有色保護權重
   （壓最大 ΔE）、目標顯示色階模型（線性 vs 非線性 DAC）。
4. **未驗證/風險**：其餘 6 關與 attract/選角/結局的原色數
   （背景關閉畫面由 32X 畫 s2/s3，CRAM 壓力未量）；palette
   cycle 動畫（水流等是否靠換色，未查）；dynamic cell 的
   量化歸屬（本原型用 settled grid，水流動畫 tile 未納入）；
   HUD 384→320 重排後的 s1 色數；MD 實機色階。這些都不推翻
   路徑結論，但逐 scene QA 時要量。

## 7. 產物

- 報告：本檔 `analysis/M7A_PALETTE.md`。
- `work/m7pal/`：`quantize.py`（量化器）、`render_compare.py`
  （三幀對照+普查）、`wide_bg.py`（寬圖對照）、`experiments.py`
  （Lab/全關共用/非線性色階）、`quant_results.json`、
  `experiments.json`、`frame_report.json`、`census.json`、
  `quant_seg{0,1}.npz`（採用 palette lines）、
  `compare_{2400,6000,7800}.png`、`wide_seg{0,1}_compare.png`、
  `capture/`（重擷取 use/regs/summary，raw gfxram 已清理）、
  `snaps/`（MAME snapshot）。
- `knights.zip` SHA-1 結束驗證未變；WoF_32X 未修改；未碰
  TMix/PEVIL/otvdm/EPUB。

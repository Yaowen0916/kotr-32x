# KotR 32X M12C — 開頭黑畫面與 VDP 設定

日期：2026-12-12/13。實測 M11 一開始黑畫面。私人研究、非商業、
不可散布；`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨
（HEAD `a351c29`，未修改）。工作樹 `work/m12c/`（m11int 複製後修改），
修復 ROM `work/m12c/kotr32x_m12c.32x` SHA-1
`9f24b4f91fc60e5bf4f68127cebbe0f9379287fc`，verify **47/47 PASS**，
重建同 SHA-1。

## 結論先行

黑畫面是**三段不同性質**，只有一段是真 bug，但那段很長：

| 區間（MAME 幀） | 畫面 | 性質 |
|---|---|---|
| f1–55（0.92 s） | 全黑 | 32X boot ROM/ICD 安全檢查（49 幀）+ MD boot/handshake（~6 幀）。設計/硬體行為，非 bug |
| f56–132 | KOTR 32X boot card | arcade RAM test 在 SH-2 上跑（logic boot 75 幀），card 是 proof-of-life，設計 |
| f133–703 | 版本字 → WARNING 黑底白字 | 街機設計（scroll1 文字、黑底） |
| **f704–~1360（約 11 s）** | **全黑** | **BUG：title 畫面（風景+劍+石）完全沒渲染。已修** |
| f1364 起 | attract 選角/角色介紹/demo | 部分 tile 未打包（既有限制，非本任務） |

M11 的 probe 排程在 f600 就按 START 進選角，從未看過 warning 之後的
title，所以 M11B「warning/title 黑底 scroll1」的假設只驗證了 warning。
不按鍵時 title 應在 warning 後出現（街機 f727 起全屏風景），M11D 卻是
全黑到 attract demo 自己進 Stage 1（約 f2200）才有畫面。若開機
後沒立刻按 START，看到的就是這段長黑。

修復後（逐幀截圖實測）：黑 f1–56、boot card f57（部分）/f58（全屏）
–132、版本字/WARNING f133–703、轉場黑 f704–754（51 幀，街機轉場
39 幀 + title 首幀 tilemap render 約 10 幀）、**title 風景+劍 f755
起全屏（49 色，與街機 title 同色數）**、劍下降/手/石全程可見，
f1365 起 attract 版權字。自然排程回歸（START@600→選角→Stage 1→
seg1，4,800 幀）與 M11D 同級：logic_missed/dbg_bad/gfx_bad/
hud_miss 全 0、tile_miss 34（同 M11D）、seg1 切換、OKI 1805/1805。

## 1. 逐幀實測（M11D baseline vs 街機 vs M12C）

方法：`work/m12c/probe_boot.lua` 每幀 snapshot + counter
（lframes/logic_on/render/flip/hud/bgmode/obj/cram/s3y/cpsb18），
PNG 非黑像素統計。街機原版同法（knights，唯讀）。

- 街機：f3 起 RAM test 文字、WARNING 至 f687、黑轉場 f688–726
  （39 幀）、title f727–1341 全屏、黑 6 幀、attract 角色介紹。
- M11D：黑 f1–55、card f56–132、版本字 f133–310、WARNING
  f311–703、**黑 f704–900+（量到 2,400 幀仍多段黑）**。
  title 期 counter：`hud=0 obj=16 cram=0 bgmode=0 sprmiss 累積、
  sprhit=0`——有在 render，但畫出來全是透明 slot 0 蓋黑底。
- M12C：見結論表。title 首幀 render 354→355 跨 f743–754
  （tilemap blit 重 + PWM IRQ），cram_used=70、overflow=0。

## 2. Boot 時序歸因（f1–55 黑）

`probe_title.lua` 逐幀 MD/SH-2 PC + COMM + DISPMODE/FBCTL：

- f1–49：MD PC 在 ICD block（0x8807C2 迴圈）、雙 SH-2 在 boot ROM
  （0x278/0x1C4）、COMM0/4 未出現 M_OK/S_OK、DISPMODE=0x8000
  （32X layer blank）。這是 32X boot ROM 安全檢查 + SH-2 程式複製，
  cart 程式碼還沒跑，無法也不應縮短（改 checksum/安全區塊會在實機
  被擋）。32X 本來就沒有開機 logo，黑約 0.8 s 是硬體行為。
- f50–53：M_OK/S_OK 出現，MD `_start` 跑 bg_init（VDP regs、清
  name table、載 seg0 MD palette）+ snd_init（Z80 player 上傳）。
  MD display 全程 off（reg1=0x8134），CRAM 先清黑、palette 在
  display-on 前載好——時序正確，不會閃垃圾色。
- f54：MD release 雙 SH-2 後寫 reg1=0x8174 開 MD display
  （M11A 修過的 a0 clobber bug 仍在位），master 設
  DISPMODE=MODE_256（0x8001：packed pixel、MD priority，
  PRIO_32X 關閉正確，sprite/HUD 靠 CRAM bit15 在 MD plane 前）。
- f56：FBCTL FS 翻轉，boot card 全屏。card palette 全帶 bit15，
  slot1 深藍底不透明——priority 設定正確，MAME 實測可見。
- f131 logic_on（RAM test 完成）、f132 首個 gfx flip，
  WARNING/版本字接手 card。palette 載入前黑畫面只有上述
  boot ROM 段，沒有「display 開了但 palette 沒載」的空窗。

**唯一 boot 順序瑕疵（已修）**：M11 的 `vdp_init_static` 先設
DISPMODE=MODE_256，再清 CRAM、畫 card、flip。front buffer 在實機
是未初始化內容，會在畫 card 的空窗被顯示（MAME FB 清零所以看起來
只是黑）。M12C 改為 palette+雙 buffer 畫完 flip 完才設 DISPMODE，
代價是 card 晚 1 幀且 f57 部分畫面、f58 全屏（DISPMODE 在 active
display 中段寫入）。實機未驗證此取捨，coordinator 可議。

## 3. Title 黑畫面根因（三層全缺）

title 期（f800 census，`probe_title.lua`/`probe_map.lua`/
`probe_g90.lua`）的街機圖層組成：

- **scroll3 風景**：192 cell（12×16 個 32×32 tile，map idx
  0xC00–0xE5F，86 個 code 0x1A01–0x1F67），palette page 3。
  M11B census 只掃 s3 idx <0x800，整片風景被漏掉，s3tab 命中
  1/86。
- **scroll2 劍/手/石**：360 cell（292 個 code 0x6172–0x66FF），
  palette page 2。sprtab 命中 0/292。
- **obj 石中劍**：16 個 code 0x43CC–0x43FF，sprtab 命中 0/16。
- **scene 選擇又擋一層**：title 時 stage byte=8、
  `io_cpsb[18]==0`、s3y=1792→1552（垂直 pan）。M11 邏輯
  stage≠0 → `scene_valid=0` → bg_mode 強制 0，連 tilemap 路徑
  都不走。即使 tile 打包了也會黑。

host 端用 map dump + palette page2/3 重渲染驗證幾何與色盤正確
（`host_title_sheet.png`/`host_s3_sheet.png`）後才實作。

## 4. 修復（work/m12c/）

1. **title tile 打包**（`title_codes.txt` 新增，codes only；
   `tools/pack_combined.py`）：s2 292 + obj 16 + s3 86 code 加入
   union。增量 body 79,224 B，scene 槽 spare 只剩約 19 KB，
   spill relocation 先填 scene spare，overflow 60,384 B 寫
   `packed/title_bodies.bin` 放 cart **0x00C000**（sh2.bin 結束
   0x00A03C 與 BGM @0x020000 之間的空隙 81,920 B；sprtab/s3tab
   entry 編碼絕對 cart offset，body 可在 scene image 外）。
   BGM 後空隙（0x074000）不動。**coordinator 注意：0x00C000–
   0x01ABE0 已佔用，sh2.bin 上限變 0x4000（mkrom 有 assert），
   其他子任務勿再用這段空隙。**
2. **scene 邏輯**（`sh2/main_m10.c`）：tilemap mode（bg_mode 2）
   不再受 scene_valid 擋（MD plane 在 mode 2 本就 blank，缺 code
   只 miss，不會顯示錯誤村莊；Stage 2+ intro 同理只是黑+HUD，
   與修前相同）；WBG1 mode（bg_mode 1）加 `io_cpsb[18]==0x1F`
   gameplay 訊號 guard，避免 title pan s3y 經過 1776 時誤觸
   seg0 村莊。seg 重置行為不變。
3. **DISPMODE 最後設定**（§2）。
4. ROM 標題/card 文字 M11D→M12C；mkrom/verify/build/run 腳本
   同步（verify 新增 title bodies 區間 + 308/86 code 全在
   sprtab/s3tab 檢查，42→47 項）。

未改：MD boot/display 時序、bg_plane streamer、render blit 路徑、
COMM 仲裁、聲音、翻譯碼。差異檔案：`md/boot.s`（僅標題字串）、
`sh2/main_m10.c`、`tools/pack_combined.py`、`tools/mkrom.py`、
`tools/verify.py`、`build.sh`、`run_mame.sh`，新增
`title_codes.txt`、`probe_*.lua`（boot/title/map/g90/regs2）、
`packed/title_bodies.bin`（私人，不散布）、截圖
`m12c_bootcard/warning/title_f800/title_f1100/charselect/
stage1_f2400/seg1_f4799.png` 與 log（boot_base/boot_fix2/
title_base/m12c_run）。

## 5. 驗證

- 結構：verify 47/47、重建同 SHA-1、title body 逐字節對
  cpsgfx pens 檢查 308/308（s3 由 verify tab 檢查 + 實機畫面）。
- 逐幀：M12C 黑區間只剩 f1–56（boot ROM+card 前）與
  f704–754（warning→title 轉場，街機 39 幀 + 首幀 render）。
  title f800/f1100 截圖風景/劍/手正確，49 色。
- 回歸：自然排程 4,800 幀（`bash run_mame.sh 82`）選角
  bg_mode 2、Stage 1 bg_mode 1、seg1 切換、switches=4、
  missed/bad/hud_miss=0、tile_miss=34、OKI 1805/1805，與 M11D
  同級。god bot 長跑未跑（scene 邏輯只加 guard，建議整合時跑）。

## 6. 已知限制 / 未驗證

- attract 後段（f1364 起選角肖像/角色介紹）仍有未打包 tile
  （f1400 s2 80 code 全 miss 等），畫面部分缺失——既有限制，
  非 boot/title 範圍；要修需 attract 全程 census + 更多 cart
  空間（0x00C000 空隙剩 21,536 B，BGM 後空隙 49,288 B 未用）。
- title 首幀 render 約 10 幀，轉場黑比街機長約 12 幀；
  title 期 render 率低（tilemap 全屏重畫），pan 會有頓感。
- 實機未驗證：DISPMODE 延後設定的部分幀、FB flip 語意、
  PAL、pad TH（同 M11 清單）。實測環境（實機/模擬器）
  未知；若他在該環境連 boot card/WARNING 都看不到，那是
  priority/palette 在該環境的相容問題，MAME 無法重現，需他
  提供環境資訊再查——本報告的 title 長黑是 MAME 可重現且
  已修的確定 bug。
- boot card 仍是測試卡（色條+M12C 字樣）佔 77 幀；是否改成
  正式 splash 由 coordinator/決定。

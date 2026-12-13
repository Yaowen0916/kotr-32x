# KotR 32X M13B — 左右邊界裁切：滑動視窗 + HUD 字型層完整顯示

日期：2026-12-13。PicoDrive 實測 M12 ROM 回報：左右邊界裁切、
人物走出顯示範圍、遇敵看不到主角位置；三人 HUD 字型裁切重疊、
中央橫向殘影條。私人研究、非商業；BIOS/ROM/資產未散布（ROM 僅給
本人）；`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X /
DynastyWars_32X 只唯讀參考、git 乾淨未修改。
工作副本 `work/m13b/`（由 m12int 複製），ROM
`work/m13b/kotr32x_m13b.32x` SHA-1
`0f86c432f2804404a1656d1e16b5555faeee29ac`，verify 47/47 PASS。

## 結論先行

- **現況是固定置中裁切**：`render_gfx.c` XOFS=32，arcade 384 寬只
  顯示 x 32..351，sprite/HUD/tilemap 一律 -32，MD plane camera
  `cam=sXx+96` 固定對應。玩家中心實測可達 arcade x=16（左）與
  368（右），即中心本身在裁切區外 16px——不是邊緣切一點，是整個人
  看不到（§1 量測：edge bot 41% 幀中心在左裁切區、18% 在右）。
- **修法比照 WoF 已出貨的 cam_follow**（V3.13/V3.15）：320 視窗在
  384 內滑動（xo 0..64，預設 32），玩家硬邊界 24px 保證可見，
  持續同向移動後 lookahead 滑向該側多看 32px。KotR 調整：
  lookahead 觸發 90 幀（WoF 180）、傳送/重生/進場瞬間 snap、
  MD plane camera 用「已顯示幀」的 xo 與 sprite 同 vblank 移動。
- **HUD/字型層改 5/6 擠壓**（384→320，scroll1 全層）：三人 HUD
  三個玩家區塊、warning 全文、INSERT COIN 全部完整顯示、不重疊，
  不隨 gameplay 視窗滑動。比照 WoF draw_cell8_sq / Dynasty Wars
  選單縮放。代價：字寬 8→6.67px、render 率約 -17%（§5）。
- **中央橫向殘影條 = 0xF020 fill cell 誤繪**：warning 畫面 58 個
  F020 cell 解成 tile 0x1020 + 粉色 palette，渲染成文字下方粉色
  血條狀橫條；街機原版 warning 截圖無此條。改為視同空白
  （0x8820）後消失（截圖對照 §4）。
- 驗證：MAME edge bot 6,000 幀主角中心全程可見（visbad=0）、
  god bot 9,300 幀 Stage 1 通關（stage 00→01）、
  logic_missed/dbg_bad/gfx_bad 全 0。PicoDrive/實機待 重測
  （MAME 不強制 flip 時序，M12 教訓）。

## 1. Baseline 量測（M12D ROM，edge bot）

probe `work/m13b/probe_m13b.lua`：玩家結構 0xFFAB9C+0x120*p（M5B），
active=byte0 bit0（實測 pact 01/03），world X=+0x10 word；
arcade-screen x = worldX - s2x - 64。edge bot = god refresh
（WRAM 狀態操控，明示）+ 交替長按左/右（右段不攻擊使捲軸鎖定、
走到右緣）。

- 玩家中心 ax 範圍 **[16, 368]** 對稱，sprite 約 32 寬正好貼
  arcade 兩緣。同一 bot 在 m13b ROM 的 ax 分布（遊戲邏輯不受
  視窗影響）：gameplay 4,559 幀中中心在左裁切區（ax<32）
  1,863 幀（41%）、右裁切區（ax>351）808 幀（18%）——置中裁切
  下這些幀主角中心不可見，正是 回報的現象。
- 全畫面 5/6 縮放可全看，但 sprite 逐像素縮放成本高且 MD plane
  背景無法縮放，不採。敵人不追蹤：敵人分居兩緣時任何 320 視窗
  必裁一側，WoF 出貨版同樣只追玩家；敵人接近玩家時隨玩家
  margin 進入視窗，有預警距離。

## 2. 滑動視窗設計（render_gfx.c win_update）

- xo ∈ [0,64]，只在 bg_mode=1（gameplay WBG1）；title/選角/
  warning 維持置中。sprite 用 packet 內 xo（pkt[14]，原自由
  header byte），MD plane A/B camera 同加 (xo_disp-32)：視窗右移
  = 背景左移，兩層同量（視差已含在 s3x 本身）。MD streamer
  42-cell 載入窗隨 camera 欄位串流，±32px 偏移在其設計內。
- **硬邊界**：所有 active 玩家距視窗邊 >=24px（lo/hi clamp 到
  [0,64]；玩家在 arcade 邊緣 ax=16/368 時 24px 不可行，視窗
  釘 xo=0/64，中心 sx=16/304 仍可見）。玩家跨幅 >272（多人
  分居兩端）置中於中點。邊界外 3px/幀追趕。
  （第一版漏 clamp hi<0，xo 衝到 -144，edge run 當場抓到修正。）
- **Lookahead**：lead 玩家（第一個 active）world X 持續同向
  90 幀（停頓 <=30 幀不重置）→ 目標 xo=0/64，1px/幀滑行；
  反向同樣需 90 幀。WoF 用 180 幀，KotR 戰鬥鎖定時玩家橫越
  競技場較快，90 幀較跟得上（edge run win_edge 僅 12 幀，
  幾乎全靠 lookahead 先到位）。
- **Snap**：玩家中心在視窗外（傳送/重生/進場才可能，正常移動
  一幀跳不過 margin）或 gameplay 進場第一幀 → 直接定位。
  seg0→seg1 轉場 ax 短暫為不合理值（-756，s2x 跳變）時
  main 忽略該玩家、視窗回置中，轉場後 snap 到位。
- **同步**：MD camera 用已顯示幀的 xo（flip 完成時更新
  win_disp），背景與 sprite 同一 vblank 換位；舊制 camera 每幀
  發布、sprite packet 約 17-20fps 本就有捲動相位差，xo 不額外
  放大。HUD 不隨 xo 移動（血條不晃）。
- counters：gfx_win_xo/tgt/moves/edge/snap/out、
  gfx_pmin/pmax_ax（probe 可讀，build syms 已加）。

## 3. HUD 字型層 5/6 擠壓（blit_hud）

- scroll1 全層（48 cell 寬）x' = x*5/6，像素欄均勻丟棄
  （col%3 phase offset 表，碰撞時後寫 opaque 勝、透明保留），
  s1x=0 時啟用（實測恆 0）；s1x!=0 保留舊置中裁切路徑。
  hud_alloc 本就配置全部 cell 顏色，CRAM 用量不增。
- 效果（截圖 `work/m13b/m13b_*.png`）：三人 HUD 每區塊
  128→106px，三區塊完整並排不重疊（P1 肖像/名字/分數/NEXT/
  血條 + P2/P3 INSERT COIN 同框，boss 截圖）；warning 全文
  完整；選角 INSERT COIN/CREDIT/PUSH START BUTTON 完整。
  選角肖像 tilemap 仍置中裁切，文字區塊（106）與肖像區塊
  （128）寬度不一致為已知取捨。
- 成本：HUD blit 逐像素 byte RMW（word-packing 版實測更慢，
  已 revert）。edge bot gameplay render 13.6 fps vs baseline
  同 bot 16.4 fps，約 -17%。logic 不掉幀。

## 4. 中央橫向殘影條（0xF020）

- M11B 已知 warning 畫面 58 cell 用 code 0xF020（attr group 26），
  當時視為 fill tile 並加例外表打包。實際渲染：tile 0x1020
  （code & 0x1FFF）是血條狀圖案 + 粉色 palette，成文字下方
  橫條（m11b_warning_f590.png）。
- 街機原版同幀截圖（`m13b_arcade_warning_ref.png`，MAME knights
  frame 590）無橫條，證明是我們的解碼/顯示問題，不是原版內容。
- 修法：blit_hud/hud_alloc 視 0xF020 同空白 0x8820 跳過。
  m13b warning 截圖橫條消失、全文完整。F020 若在其他畫面作
  黑色填充，跳過後露出背景——目前僅 warning 觀察到此 code，
  風險低；Stage 2+ 接入時再確認。

## 5. 驗證（MAME，私人研究）

| 跑次 | 幀數 | 結果 |
|---|---:|---|
| baseline M12D edge | ~5,940 | ax 左緣 16 / 右緣 368 實測；missed/bad 0 |
| m13b edge | 6,000 | **visbad=0**（中心全程可見）、xo 全程 [0,64]、win_moves=431、win_edge=12、missed/dbg/gfxbad=0、cram_late=1（同 M12 量級） |
| m13b god（WRAM 操控） | 9,300 | seg1 進入、Scorn 擊敗 stage 00→01（f8400-8700 間）、visbad=3 全為 seg 轉場 ax 不合理值幀、missed/bad=0 |

截圖：`work/m13b/m13b_warning.png`（全文完整、無橫條）、
`m13b_charselect.png`、`m13b_left_edge.png`（xo=0 主角左緣可見）、
`m13b_right_edge.png`（xo=64 主角右緣 + 敵人 + 三區塊 HUD）、
`m13b_boss.png`（Scorn 血條完整）。log：`m13b_edge.log`、
`m13b_god.log`、`m13b_base_edge.log`。god 跑用的是 word-packing
中間版（邏輯/畫面與最終版相同，僅 HUD blit 內部寫法）；edge 跑
與最終 ROM byte-identical（SHA-1 上）。

## 6. 改動檔案（work/m13b/，基準 m12int）

- `sh2/render_gfx.c`：win_update 滑動視窗、sprite xo、MD camera
  xo_disp 同步、HUD 5/6 擠壓、F020 跳過、win counters。
- `sh2/render_gfx.h`：gfx_master_vint 簽名加玩家 ax 輸入、counters。
- `sh2/main_m10.c`：玩家結構讀取（0xAB9C+0x120p）→ pmin/pmax/
  lead_wx；boot card 字串 M12D→M13B。
- `md/boot.s`、`tools/verify.py`：標題 M13B（同長度）。
- `build.sh` / `run_mame.sh`：輸出 kotr32x_m13b.32x、
  syms_m13b.txt（含 win counters）。
- 新增 `probe_m13b.lua`（edge/god bot + ax/xo/visbad 統計）。

## 7. 未驗證與下一步

- PicoDrive/實機：flip/CRAM 時序、視窗滑行手感、HUD 擠壓字體
  可讀性——待 重測 m13b ROM（與 M12D 同環境對照）。
- 多人（2P/3P pad 未接）：硬邊界邏輯已含三玩家，待 pad 支援
  後實測跨幅置中行為。
- Stage 2+ 無 scene image 時 bg_mode!=1，視窗不滑、HUD 擠壓
  照常；Stage 2 scene 接入後自動生效。
- 敵人邊緣指示（off-window marker）未做：先看滑動視窗實測
  手感，需要再加（obj pool type 判讀需另行量測，避免誤標
  道具/投射物）。
- render 率 -17%（HUD 擠壓）：若實機覺得卡，可做 HUD cell
  擠壓結果快取（靜態 cell 不重算）或僅 top/bottom HUD 列擠壓、
  中間文字列置中裁切。

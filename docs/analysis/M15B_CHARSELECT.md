# KotR 32X M15B — 入場人物選擇無提示（選角游標 + PERCEVAL 名未打包）

日期：2026-12-13。PicoDrive 實測 M14：選角畫面無提示文字，
只能看名字確定。基底 `work/m14int/`，工作副本 `work/m15b/`。
私人研究、非商業、不可散布；`knights.zip` SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X 未修改，
未碰 DEMO 介紹與殘影（A/C 線）。

## 結論先行

原版選角提示有三件（arcade 截圖證據，§1）：頂部
`PLAYER SELECT` + `TIME` 倒數、底部選中角色大名 + 三小肖像、
**框住選中肖像的游標框 sprite**。M14 在 MAME 頂部/底部文字
都在，但兩件是壞的（MAME 即可重現，與 PicoDrive 時序無關）：

1. **游標框 sprite 未打包**：obj code `0x1C80`（2×2 tile
   `1C80/1C81/1C90/1C91`，隨左右鍵在三肖像間移動，
   x=`0x48/0x70/0x98`）不在 sprtab union 內，每 render
   `spr_miss += 4`，選角完全沒有選中指示——只能看底部名字
   確定，正是 的描述。
2. **PERCEVAL 底部大名未打包**：scroll1 code
   `9560–956F/9570–957F` 不在 KHUD pack（LANCELOT
   `9540/9550`、ARTHUR `9520/9530` 都有），選到 Perceval
   時底部名字整片空白，每 render `hud_miss += 32`。

修復（`work/m15b/`）：打包上述 code；游標改走 HUD 擠壓幾何
（x*5/6−3，否則置中裁切會框到前一個肖像、Lancelot 多半
出畫面）並在 HUD 之後繪製（HUD 不透明綠框/肖像 cell 原本
把框完全蓋掉——第一版只打包+對齊時截圖與修前 byte-identical，
實測抓到）。ROM `kotr32x_m15b.32x` SHA-1
`71af42013b153dce6a61cd7e33e06f43dccda5c8`，verify ALL PASS。
截圖三角色游標框 + 名字齊全；tap probe `hud_miss=spr_miss=0`；
god/edge 長跑 missed/dbg/gfxbad=0（§4）。PicoDrive 待 重測。

## 1. 原版證據（MAME knights，probe_arcade_m15b2.lua）

coin f600、start f900、RIGHT tap f1100/f1300、Button1 f1700，
截圖 `work/m15b/snap_arcade2/`（384×224）：

- 投幣後（start 前）：三肖像 + 名字 + POWER/SPEED +
  `PUSH START BUTTON` / `INSERT COIN` / `CREDIT`。
  **沒有** SELECT YOUR CHARACTER 之類標題（不臆測）。
- start 後：頂部 `PLAYER SELECT TIME 14` 倒數；底部左框
  三小肖像 + 選中大名（LANCELOT→ARTHUR→PERCEVAL 隨 RIGHT
  tap 切換）；選中小肖像有黑綠角框（游標 sprite）。
- join-in 路徑（demo 中按 start，`probe_joinin_m15b.lua`）
  進同一個選角畫面，M14 MAME 頂部/底部文字同樣存在。

## 2. M14 重現（MAME，probe_charselect_m15b.lua / tap 版）

START f600（coin+start 脈衝）、RIGHT tap f820/f1020、A f1500；
dump scroll1 全窗 code/attr、obj、s2/s3 code hist、counters：

- `PLAYER SELECT/TIME`（s1 r2/r3，code `8Cxx` attr `0x10`、
  數字 `8Axx` attr `0x11`）與 LANCELOT/ARTHUR 大名在 MAME
  正常顯示，`hud_cells=822`。即頂部提示不是打包/裁切/
  scene guard 問題；在 PicoDrive 若連頂部也不見，
  屬另一條時序路徑，本線未重現、列未驗證（§5）。
- obj 只有一筆：`code=1C80 at=0x111F/0x1101`（2×2、group
  31→1 閃爍），x 隨選擇 `0x48→0x70→0x98`（arcade x
  8/48/88，正對三肖像，y=160 肖像列）。sprtab 四 tile
  entry 全 0（host 查 pack），tile 本身每 tile 78 opaque px
  （cpsgfx），非空白 tile。`spr_miss` 選角期每 render +4。
- PERCEVAL 名 32 cell（r26/r27 c8–23）KHUD index 全 −2
  （未打包）；截圖底部綠框空白
  （`m15b_before_perceval.png`）。`hud_miss` 選 Perceval 後
  每 render +32（tap 跑累計 768）。
- s2 tilemap 唯一 miss `67B5` 是全透明 tile（host 查證），
  `tile_miss` 約 1/render 屬良性，未動。
- 成因：M11B 打包清單來自單次 dump（f720，預設 Lancelot）
  + probe_state 採樣；游標 obj code 與 Perceval 名 code
  從未被採樣進清單。不是 HUD pen/scene guard 丟棄。

## 3. 修復（work/m15b/，基準 m14int）

打包：
- `hud_extra_codes.txt` += `9560–956F 9570–957F`（32 code）。
- `charselect_codes.txt` += `obj 1C80 1C81 1C90 1C91`；
  `tools/pack_combined.py` charselect 解析新增 obj →
  sprtab union（同 title obj 路徑），manifest 新增
  `charselect_obj`。scene spare 4,224 B，KHUD bodies
  691→714、codes 769→801。

Runtime（`sh2/render_gfx.c`）：
- `blit_sprites` 新增 bg_mode 3 = 游標專用 pass：tilemap
  mode（2）一般 sprite pass 跳過 `0x1C80`，HUD 之後以
  mode 3 只畫游標（arcade 游標在 scroll1 之上；gameplay/
  title sprite 順序不動）。
- 游標 x 改 HUD 幾何：`sx = arcade_x*5/6 − 3`（框 32px
  對擠壓後肖像 ~27px，置中留 3px 邊）。y 不變（160）。
- .hot 13,428→13,728 B，rom..OKI gap 剩 44 B（第一版
  pass 參數版 .hot 13,780 使 rom.bin 超出 OKI 槽 8 B，
  build assert 抓到，改 bg_mode 編碼收回）。

改名（同長度）：`build.sh`/`run_mame.sh`/`tools/verify.py`/
`md/boot.s`/`sh2/main_m10.c` boot card M14D→M15B，
輸出 `kotr32x_m15b.32x` + `build/syms_m15b.txt`，
新增 `probe_m15b.lua`（god/edge 長跑，probe_m14d 改名）。

新增 probe（皆在 work/m15b/）：`probe_arcade_m15b.lua`、
`probe_arcade_m15b2.lua`（原版）、`probe_charselect_m15b.lua`、
`probe_charselect_tap_m15b.lua`、`probe_joinin_m15b.lua`。

## 4. 驗證（MAME，私人研究）

| 跑次 | 幀數 | 結果 |
|---|---:|---|
| tap 選角（修後） | 1,800 | 三角色截圖游標框+大名齊全（下）；`hud_miss=spr_miss=0` 全程、missed/dbg/gfxbad=0、cram_used 165 |
| god bot | 9,900 | Stage 1 通關（stage=1）；render=flip=2,160、missed/dbg/gfxbad/sndqdrop=0、cram_late=0、cram_defer=2 |
| edge bot | 6,600 | render=flip=1,435、missed/dbg/gfxbad/sndqdrop=0、cram_late=0、cram_defer=1、hud_miss=0 |

截圖：原版 PERCEVAL、
修前 PERCEVAL 名空白+無游標、
修後 LANCELOT /
ARTHUR /
PERCEVAL。
log：`m15b_base.log`（修前）、`m15b_tap.log`（修前 tap）、
`m15b_fix.log`（修後 tap）、`m15b_joinin.log`、
`m15b_god.log`、`m15b_edge.log`、`build_m15b.log`。

重跑（work/m15b/）：
`bash build.sh`；
`M15_LOG=$PWD/m15b_fix.log M15_SYMS=$PWD/build/syms_m15b.txt M15_END=1800 PROBE=probe_charselect_tap_m15b.lua bash run_mame.sh 32 m15b_fix_run.log m15b_fix.wav snap_m15b_fix "" 1800`；
`BOT=god PROBE=probe_m15b.lua bash run_mame.sh 170 m15b_god.log m15b_god.wav snap_m15b_god god 9900`；
`BOT=edge PROBE=probe_m15b.lua bash run_mame.sh 115 m15b_edge.log m15b_edge.wav snap_m15b_edge edge 6600`；
原版：`mame knights -rompath "../../mame/roms;../../mame/roms_extra" -autoboot_script probe_arcade_m15b2.lua -seconds_to_run 38`（snapshot_directory 自訂）。

## 5. 未驗證

- PicoDrive/實機待 重測 m15b：游標框/三名字是否出現、
  框位對齊手感。MAME 證明打包與繪製路徑正確，不證明 Pico
  時序（M11–M14 教訓）。
- 若 在 Pico 連 `PLAYER SELECT/TIME` 頂部文字也不見，
  那是 MAME 未重現的另一症狀（頂部 code 已打包、MAME 正常）；
  需 Pico 截圖分辨是整層 scroll1、頂列、或僅游標/名字，
  再決定是否屬 CRAM/static-skip 自癒路徑。本線未做推測性
  時序改動（避免碰 A/C 線）。
- 2P/3P 加入選角（pad 未接）：底部中/右框的游標 x 變換
  公式通用、名字 code 已打包，但未實測。
- .hot 餘裕 rom..OKI gap 僅 44 B，後續整合加 code 需留意。

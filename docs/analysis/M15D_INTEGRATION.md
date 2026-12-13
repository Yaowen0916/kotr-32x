# KotR 32X M15D — M15A DEMO + M15B 選角 + M15C 殘影整合

日期：2026-12-13。基底 `work/m14int/`，整合樹 `work/m15int/`
（複製時排除 `*.wav` 與 `snap_*` 大檔，保留目錄結構與 build/obj）。
ROM `work/m15int/kotr32x_m15d.32x`（4 MB），SHA-1
`d9bd07dc71b054aa5c577fc3cca8a7cb098ca04e`，verify **ALL PASS**
（54 項 PASS、0 FAIL，`work/m15int/build_m15d.log`）。
私人研究、非商業、不可散布資產；`knights.zip` SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`（未修改），WoF_32X
未修改，聲音/PWM/OKI 未動。**PicoDrive 本機無，未驗證**——
需 重測（見文末）。

三線來源：`analysis/M15A_DEMO.md`（signed tilemap window origin
packet bytes 15–18、`demo_codes.txt`、spill 第二溢出區
`demo_bodies` @ cart 0x074000、opaque-black CRAM slot 254、
title logo / 小騎士 pose codes）、`M15B_CHARSELECT.md`
（PERCEVAL 名 `9560–957F` 入 hud_extra、游標 obj `1C80–1C91`
入 charselect obj、游標 x*5/6−3 + bg_mode 3 pass 在 HUD 之後）、
`M15C_GHOST.md`（slave prepublish camera COMM8/10/12/14 於 FS
之前、CRAM reset 門檻 205→248、FEN timeout 不畫不消耗重試、
counter `gfx_cam_prepub`）。

## 1. 合併方式與衝突

逐檔 `git merge-file`（current=m15int、base=m14int、other=各線），
順序 A → B → C，檔案集合為三線 diff 的聯集：
`build.sh`、`run_mame.sh`、`md/boot.s`、`sh2/main_m10.c`、
`sh2/render_gfx.c/.h`、`tools/{mkrom,pack_combined,verify}.py`、
`charselect_codes.txt`、`hud_extra_codes.txt`；新檔直接複製
（`demo_codes.txt`、`probe_m15a.lua`、B 線五支 probe、
`probe_ghost.lua`）。

| 線 | 結果 |
|---|---|
| A (m15a) | 8 檔全 clean（render_gfx.c、pack_combined、mkrom、verify、build、run、boot.s、main） |
| B (m15b) | pack_combined / charselect / hud_extra clean；衝突 build.sh×5、verify×3、boot.s×2、run_mame×1、main×1、render_gfx.c×1 |
| C (m15c) | render_gfx.h clean；衝突（巢狀於 B 衝突上）build.sh×6、verify×3、run_mame×2、boot.s×2、main×1、render_gfx.c×1 |

衝突性質：除 render_gfx.c 檔頭外，全是三線各自的改名
（ROM 名、syms 名、boot card、MD title、verify title）。
人工解法：

- 改名衝突統一 M15D：`kotr32x_m15d.32x`、`build/syms_m15d.txt`、
  `kotr_sh2_m15d.elf/.map`、boot card `M15D`（main_m10.c）、
  MD header title `KNIGHTS OF THE ROUND 32X M15D`（boot.s）、
  verify title/預設 ROM 名。verify 的 demo code 檢查標籤保留
  `(M15A)` 出處。
- render_gfx.c 檔頭：A/B/C 三段說明全保留，合併為 M15D 檔頭
  後接原 M14D 說明；程式碼部分三線 clean merge，語意逐項核對
  在位（signed origin `(s8)pkt[15..18]`、slot 254 黑 +
  allocator ≤253、游標 bg_mode 2/3 分流與 x*5/6−3、CRAM
  threshold 248、FEN timeout retry、prepublish COMM8/10/12/14
  於 FS 前、`gfx_cam_prepub`）。
- `pack_combined.py` A+B clean merge：demo_codes union 與
  charselect obj union 並存，spill 依序 scene spare → title
  gap → demo_bodies @0x074000。B 的游標 tile 多數因此落入
  demo gap（見 §2），符合「demo gap 優先」。
- `run_mame.sh` 解衝突時 B/C 改 probe 預設的 chunk 曾吞掉
  `-video/-cfg/-snapshot/-autoboot_script` 三行，人工補回並改
  預設 `probe_m15d.lua`（= probe_m14d 改名複製）；另加
  `M15_LOG/M15_SYMS/M15_END` 環境傳遞（保留外部預設值，供
  tap/ghost probe）。A 的 attract runner 改名 `run_m15d.sh`
  （預設 cart/syms/log/snap 改 M15D，probe 仍 probe_m15a.lua）。
- build.sh syms 清單含 C 的 `gfx_cam_prepub`（clean merge）；
  mkrom 參數含 A 的 `packed/demo_bodies.bin`。

整合樹相對 m14int 的 source diff：上述 11 檔 + `sh2/sh2.ld`
（僅註解，見 §2）+ 新檔 `demo_codes.txt`、`probe_m15a.lua`、
`probe_arcade_m15b{,2}.lua`、`probe_charselect{,_tap}_m15b.lua`、
`probe_joinin_m15b.lua`、`probe_ghost.lua`、`probe_m15d.lua`、
`run_m15d.sh`。產物：`kotr32x_m15d.32x`、
`packed/{s1_combined_scene.img,title_bodies.bin,demo_bodies.bin,
manifest.json}`、build/、各 log 與截圖（下）。

## 2. 空間：.hot/rom..OKI 溢出與縮減

三線 .hot：基底 13,428 → A 13,444（+16）、B 13,728（+300）、
C 13,612（+184）。合併實測 **13,960 B**（+532，含交互對齊），
rom..OKI gap 基底 344 B → **溢出 188 B**，mkrom assert 抓到
（`rom.bin overruns OKI pack slot: ends 0x2C00BC`），未刪任何
功能。

縮減（M13D 先例，冷碼移 lo SDRAM，同速）：`scene_init`
（slave、啟動時跑一次、268 B）加 `COLD_LO`
（`.text.lo` + noinline）移出 .hot。曾試再移 hud_x0 表
（98 B）使 lo 只剩 8 B，改為只移 scene_init，兩邊餘裕平衡：

| 項目 | 合併前（溢出） | 最終 |
|---|---:|---:|
| .hot | 13,960 B | **13,676 B** |
| rom..OKI gap | −188 B | **96 B** |
| lo .bss free | 372 B | **104 B**（end 0x06003F98） |
| sh2.bin / sh2..title gap | 9,652 / 6,732 B | 9,920 / 6,464 B |

Cart tile 空間（pack 後，`packed/manifest.json`）：scene image
用滿至 descriptor（used_end=0xFF000、spare 4,096 B）；
title_bodies 81,744 B（gap 剩 **176 B**）；demo_bodies
33,280 B @0x074000–0x07C200（gap 剩 **15,872 B**，後續加
tile/code 優先用此）；KHUD codes 850、unique bodies **760**
（BODY_SEEN 上限 768，剩 8）；union spr 4,642 / s2 1,408 /
s3 315 / s1_hud 849，charselect_obj 4、demo s1 231 / s2 306 /
obj 607 / s3 108。注意 lo（104 B）與 rom..OKI（96 B）餘裕
都已很薄，後續加 counter/code 需先再移冷碼。

## 3. 驗證（MAME，私人研究）

| 跑次 | 幀數 | 結果 |
|---|---:|---|
| attract 長跑（probe_m15a，census 900/1260/6060/9960） | 10,320 | logo f900 + 三介紹 f1260/6060/9960 截圖完整（肖像、文字、能力菱形條、底部名字/LEVEL、小騎士、黑底）；logic_missed/dbg_bad/gfx_bad 全程 0；介紹窗 hudmiss 增量 0（下表） |
| 選角 tap（probe_charselect_tap_m15b） | 1,800 | 三角色截圖游標框 + 大名齊全；dump f900/1250/1450 `hud_miss=spr_miss=0`、missed/dbg/gfxbad=0、cram_used 165 |
| god bot（probe_m15d） | 9,900 | Stage 1 通關（stage=1）；render=flip=2,175、missed/dbg/gfxbad/sndqdrop=0、cram_late=0、cram_defer=2、cram_reset=8、hud_miss=476、tile_miss=21、visbad=8 |
| edge bot（probe_m15d） | 6,600 | render=flip=1,416、missed/dbg/gfxbad/sndqdrop=0、cram_late=0、cram_defer=0、hud_miss=0、tile_miss=21、visbad=7、xo [0,64] |
| ghost probe（probe_ghost，連拍 f2000–2399） | 3,600 | render=flip=732、missed/dbg/gfxbad/cram_late=0、cam_prepub=641、cram_reset=7、cram_defer=0、cram_overflow=0、fen_timeout=0、hud_miss=0；序列截圖無舊 sprite 殘留/碎片 |
| 嚴格時序探針 attract（work/m14c） | 3,600 | **PASS**：cram_disp/burst_spill/rejected/cram_late/fb_latch/comm14_disp 全 0、fs_vblk=0、render=flip=732、burst 最大 267 slot/78µs |
| 嚴格時序探針 god（work/m14c） | 6,600 | **PASS**：同判準全 0、fs_vblk=0、render=flip=1,298、burst 最大 267 slot/78µs |

attract 介紹窗計數器增量（與 M15A 同法；spr/tile 增量為全
透明 blank tile，blit 畫空白、與原版相同）：

| 窗口 | render | tilemiss | hudmiss | sprmiss |
|---|---:|---:|---:|---:|
| logo f840–1140 | +11 | 0 | 0 | 0 |
| Lancelot f1200–1560 | +38 | 0 | 0 | +65 |
| Arthur f6000–6360 | +40 | 0 | 0 | +74 |
| Perceval f9840–10260 | +46 | +46 | 0 | +39 |

截圖：介紹拼圖
logo+Lancelot+Arthur+Perceval
（單張 `m15d_intro_{logo_f900,lancelot_f1260,arthur_f6060,perceval_f9960}.png`，
logo 與 M15A 逐像素相同，其餘差 181–1,773 px 為小騎士 pose
相位）、選角拼圖
Lancelot/Arthur/Perceval、
ghost 序列
f2020–2029。
log：`m15d_attract.log`、`m15d_tap.log`、`m15d_god.log`、
`m15d_edge.log`、`ghost_m15d.csv`、`build_m15d.log`（皆在
work/m15int/）；嚴格探針 `work/m14c/strict_m15d_{attract,god}.log`。
截圖目錄 `snap_m15d_{attract,tap,god,edge,ghost}/`。

誠實註記：

- attract 全程累計 sprmiss/tilemiss/hudmiss 很大（f10260 時
  31,439 / 76,013 / 20,091），來自 ranking/story/credits 等
  仍未打包畫面（M15A 已知、非本整合引入）；介紹/logo 窗口
  本身如上表，hudmiss 增量 0。
- god hud_miss=476 與 M15C 單線 461 同量級；edge/ghost 的
  render 數與路徑較單線分歧（edge render 1,416 vs C 1,453、
  visbad 7 vs 1；ghost render 732 vs C 651、fen_wait=682），
  屬三線合併後 packet 時序位移的 bot 路徑分歧，判準計數器
  （missed/dbg/gfxbad/cram_late）仍全 0，未見 hang。
- MAME 無法證明 PicoDrive 上的 flip/CRAM/IRQ 順序（M11–M15
  教訓）；prepublish 的正確性來自時序構造，FB opaque black
  與 signed origin 為確定性邏輯。

## 4. 重跑指令

```
cd work/m15int && bash build.sh
# attract 全程（logo + 三介紹）
bash run_m15d.sh kotr32x_m15d.32x 172 m15d_attract.log \
  snap_m15d_attract 10320 "900,1260,6060,9960" 60 \
  build/syms_m15d.txt "1200-1560,6000-6360,9840-10200"
# 選角 tap 三角色
M15_LOG=$PWD/m15d_tap.log M15_SYMS=$PWD/build/syms_m15d.txt \
  M15_END=1800 PROBE=probe_charselect_tap_m15b.lua \
  bash run_mame.sh 32 m15d_tap_run.log /tmp/m15d_tap.wav \
  snap_m15d_tap "" 1800
# god / edge 長跑
BOT=god  PROBE=probe_m15d.lua bash run_mame.sh 170 m15d_god.log  /tmp/m15d_god.wav  snap_m15d_god  god  9900
BOT=edge PROBE=probe_m15d.lua bash run_mame.sh 115 m15d_edge.log /tmp/m15d_edge.wav snap_m15d_edge edge 6600
# ghost probe
M15_LOG=$PWD/ghost_m15d.csv M15_SYMS=$PWD/build/syms_m15d.txt \
  M15_END=3600 PROBE=probe_ghost.lua CART=kotr32x_m15d.32x \
  bash run_mame.sh 65 ghost_m15d_run.log /tmp/m15d_ghost.wav \
  snap_m15d_ghost god 3600
# 嚴格時序探針（work/m14c/）
bash run_mame.sh ../m15int/kotr32x_m15d.32x probe_strict.lua \
  strict_m15d_attract.log 65 3600 ../m15int/build/syms_m15d.txt ""
bash run_mame.sh ../m15int/kotr32x_m15d.32x probe_strict.lua \
  strict_m15d_god.log 115 6600 ../m15int/build/syms_m15d.txt god
python3 analyze_strict.py strict_m15d_attract.log strict_m15d_god.log
```

## 5. 未驗證 / 已知未修

- **PicoDrive/實機待 重測 M15D**（一次驗三症狀）：
  DEMO 介紹肖像/文字/能力條完整與 Arthur/Perceval 黑底、
  logo 出現；選角游標框/三名字出現與框位手感（若連
  `PLAYER SELECT/TIME` 頂部也不見，屬 MAME 未重現的另一
  症狀，需 Pico 截圖分辨，見 M15B §5）；移動殘影/碎片/
  HUD 字形是否消除（若仍見殘影，下一嫌疑是 render 率本身
  的視覺拖影，見 M15C）。本機無 PicoDrive。
- attract 其他畫面未打包 tile（ranking 背景/名字、story
  插圖、credits 捲動；FB 黑底佔位）；MD name-table clear
  丟寫根因（疑 FIFO）未在 MD 側修，以 FB 黑填繞過。
- `cpu_bad(0x1EB60)` coverage 洞（M15C 記錄）：本整合
  attract/tap/god/edge/ghost/strict 長跑皆未觸發，正常路徑
  是否可達未知，建議另線補 seed。
- 2P/3P pad 未接（選角中/右框未實測）；Stage 2+ scene
  未接入；PAL 未驗證（既有）。
- 空間餘裕薄：lo 104 B、rom..OKI 96 B、title gap 176 B、
  KHUD bodies 760/768；demo gap 15,872 B 為主要剩餘空間。

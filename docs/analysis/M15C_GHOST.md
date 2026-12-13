# KotR 32X M15C — 人物移動殘影（敵我皆然）量化與修復

日期：2026-12-13。PicoDrive 實測 M14：Stage 1 Lancelot 移動
殘影、敵人碎片／劍殘留地面、HUD Lancelot 字形異常。基底
`work/m14int/`，修復在 `work/m15c/` 副本；未碰 DEMO／選角線。
私人研究、非商業、不散布；`knights.zip` SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X 未修改，
聲音未動。

整合 ROM `work/m15c/kotr32x_m15c.32x`，SHA-1
`86ac533eb7ef77ce788183e13918dd1d8c3b47a3`，verify ALL PASS。
**PicoDrive 本機無，未驗證**——需 重測（見文末）。

## 結論先行

- **不是 framebuffer 未清**：`fb_clear()` 清除範圍與像素區逐位元組
  相等（host 核算），MAME 逐幀截圖無舊 sprite 像素跨 render 殘留。
- **量化到的殘影是「兩層錯位一幀」**：捲動時 MD 背景步進與 FB
  sprite/HUD 步進落在相鄰兩個顯示幀，錯位量 = 一次 flip 的
  camera 步進 9–12 px，每約 4 幀重演一次，敵我 sprite 相對地面
  同時漂移 snap——與 描述相容。根源是發佈時序 race：
  `publish_cam()` 在 master vint（vblank 內）寫 COMM8/10/12/14，
  MD 68000 也在同一個 vblank 的 IRQ 把 COMM latch 進 scroll
  暫存器；誰先跑決定 BG 與 sprite 同幀或錯一幀，PicoDrive 的
  SH-2/68k quantum 排程與 MAME 不同（M11–M14 教訓同型）。
- 修復：slave 在寫 FS 前（display period）**預發佈**該 packet 的
  camera 到 COMM，MD latch 與 FB swap 在下一個 blank 起點必然
  同幀，與 IRQ 順序無關；MD streamer 也提早一個 display period
  看到新 camera 預填邊欄。master flip 完成時的發佈保留（冪等）。
- 附帶封堵兩條碎片路徑：CRAM slot reset 門檻 205→248（reset
  全重映射 + blank 閘門延後上傳 = 一幀舊 palette、priority bit
  缺失成碎片／HUD 字色異常；overflow 改最近色、保留 priority）；
  FEN timeout 不再硬畫進被拒／顯示中的 buffer（packet 不消耗、
  重試）。

## 1. 量化（M14D 基線，work/m15c/probe_ghost.lua）

God bot（同 probe_m14d 輸入），逐幀記錄 displayed_seq、render/flip、
已發佈 camera（`gfx_cam2x`）vs MD 已 latch camera（BG_CAM2X
0xFF9128，`bg_scroll_apply` 在 MD vblank IRQ 寫入）、flip 管線狀態；
f2000–2399 連拍 400 張逐幀截圖（`snap_base_ghost/32x/`）。

| 指標 | M14D 基線 |
|---|---|
| render fps（f2000–2399 / gameplay f1200–3600） | 13.2 / 16.0（displayed 間隔多為 4–5 幀） |
| camera 步進（捲動段） | 9–12 px/flip（462→471→480→489→498→510） |
| 已發佈 vs MD latch camera 不一致幀 | 0/2348（MAME 順序下 master 先發佈） |
| 像素大變化幀（>5000 px，f2000–2399） | 52，其中與 displayed_seq 變化同幀 31、**晚一幀 21** |
| 捲動步進型態 | BG 先步（HUD 區 diff≈0）→ 次幀 FB sprite/HUD 步（diff≈41k px）→ 次幀小 diff（streamer 邊欄）→ 靜止 |
| 同 displayed_seq 且像素全同 | 239/311；其餘為 BG 步進／streamer 欄位，非舊 sprite |
| pktseq − displayed_seq | 恆 1（窗內 400/400）：snapshot 年齡 = render 時長 |
| cram_reset / cram_defer（f3600） | 7 / 1；fen_timeout 0；skip_static 246 |

靜態審計（host 核算，全部通過、非殘影來源）：

- `fb_clear` 清除 `[0x200,0x11A00)` = 224 列像素區
  `[0x200,0x11A00)` 逐位元組相等；line table 256 項，y≥224 指
  最後一列。slave 清除範圍完整，無 dirty-rect 遺漏（本來就全清）。
- compact packet 邊界：obj 256×8B = PKT_OBJ→PKT_PAL 恰滿；
  HUD 1344×4B + palette 1024B < stride 0x1A00；tilemap 同理。
  SDRAM spare map 各區無重疊（BODY_SEEN 結束恰在 PWM queues）。
- static skip hash 含 entries/palette/scroll/scene/xo；identical
  hash = identical image。曾試「flip pending 時不 skip」的閘門，
  會位移 title／選角 packet 時序、god bot 路徑分歧並暴露
  `cpu_bad(0x1EB60)` hang（f2018），已回退並記錄於程式註解——
  該 PC 為既有 coverage 洞，非本次修復引入，但閘門不值得。
- HUD 字形：index cache 碰撞淘汰正確（key 比對 code）、
  BODY_SEEN pen mask 精確（691 bodies < 768）、group slot 只配
  實際 pen。字形異常與 CRAM reset+defer 的一幀舊 palette 相容
  （見下），另 5/6 擠壓本身使筆畫窄 1–2px（M13A 設計取捨）。

碎片路徑量化：CRAM reset 每跑 6–7 次（多為 mode/scene 切換，
門檻型 reset 較少），blank 閘門 defer 每跑 1–4 次；兩者相撞時
新 FB 以舊 palette 顯示一幀——slot 重映射後部分像素 priority
bit=0 被 MD 背景蓋掉（身體碎片、只剩劍），HUD 字色錯亂。
機率低但症狀吻合，故一併封堵。

## 2. 修復（work/m15c/sh2/render_gfx.c 為主）

1. **Camera 預發佈**（slave，gameplay only）：render 完成、
   flip defer spin 結束（display period）後、寫 FS 前，把 packet
   自帶 camera 以 `publish_cam()` 相同公式寫 COMM8/10/12/14
   （含 xo 位移與 cam3y clamp），新 counter `gfx_cam_prepub`。
   MD 在下個 blank 起點 latch 的同時 FB swap，BG/sprite/HUD
   同幀步進與 IRQ 順序無關；streamer 提早預填。mode/scene
   轉換仍走 master 路徑。注意：COMM 預發佈是刻意的 display
   period 寫入（MD latch 仍在 vblank）；M14C 嚴格探針的 COMM
   tap 只 tap master，故判準不受影響（見 §3 註）。
2. **CRAM reset 門檻 205→248**：overflow 走 `slot_of` 最近色
   fallback（priority bit 保留），不再為累積色數全重映射；
   mode/scene 切換仍 reset。`cram_overflow` counter 監看。
3. **FEN timeout 重試**：200k spin 後 FEN 仍 1 時不消耗 packet、
   不畫進被拒／顯示中 buffer，計數後重試（每 packet 計一次）。
   MAME fen_timeout 恆 0，此路徑為嚴格時序保險。

`.hot` 13,428→13,612 B，rom..OKI gap 344→160 B，lo .bss free
372 B。改動檔案：`sh2/render_gfx.c`、`sh2/render_gfx.h`
（counter extern）、`build.sh`（syms + 改名 m15c）、
`run_mame.sh`／`tools/verify.py`／`md/boot.s`／`sh2/main_m10.c`
（僅 M14D→M15C 改名）、新增 `probe_ghost.lua`。聲音未動。

## 3. MAME 驗證

| 跑次 | 幀數 | 結果 |
|---|---:|---|
| ghost 逐幀（god，連拍 f2000–2399） | 3,600 | render=flip=651、missed/dbg/gfxbad/cram_late=0、cam_prepub=558、cram_reset=6、cram_defer=2、cram_overflow=0、fen_timeout=0；截圖序列 `snap_fix_ghost/32x/` 400 張無舊 sprite 殘留、無碎片 |
| god bot 長跑 | 9,900 | Stage 1 通關（stage=1）；render=flip=2,187、missed/dbg/gfxbad/sndqdrop=0、cram_late=0、cram_defer=3、cram_reset=7、flip_defer=271、win_moves=132、xo [0,64]、visbad=8（同 M14D 量級） |
| edge bot 長跑 | 6,600 | render=flip=1,453、missed/dbg/gfxbad/sndqdrop=0、cram_late=0、cram_defer=1、cram_reset=5、flip_defer=207、win_moves=516、xo [0,64]、visbad=1（進場轉場，同 M13D/M14D） |
| 嚴格時序探針（work/m14c，god） | 6,600 | **PASS**（analyzer exit 0）：cram_disp/burst_spill/rejected_final/rejected_at_fs_max/cram_late/fb_latch/comm14_disp 全 0、fs_vblk=0、render=flip=1,321、CRAM 338,710 寫入全在 vblank、burst 最大 267 slot/78µs；fb_pending=328 全在 f55 boot card（M14C 已豁免的 MAME artifact） |

誠實註記：MAME 連拍中 BG 步與 FB 步仍呈相鄰幀兩段式
（fix 窗：camera 步 17 次，FB 大變化次幀跟隨）——MAME 的
32X FB 合成／snapshot 時點與 PicoDrive 不同（FS 即時交換、
frame_done 截圖偏移），MAME 無法證明或推翻 Pico 上的同幀性；
預發佈的正確性來自時序構造（latch 與 swap 同一 blank 起點），
不是 MAME 像素證據。截圖序列證明的是：無舊像素殘留、無碎片、
HUD 完整、長跑通關。

截圖：移動段序列 f2020–2029

log：work/m15c/ghost_{base,fix}.csv、m15c_{god,edge}.log、
build_m15c.log；work/m14c/strict_m15c_god.log。

重跑：`bash build.sh`（work/m15c/）、
`M15_LOG=$PWD/ghost_fix.csv M15_SYMS=$PWD/build/syms_m15c.txt M15_END=3600 PROBE=probe_ghost.lua CART=kotr32x_m15c.32x bash run_mame.sh 65 ghost_fix_run.log ghost_fix.wav snap_fix_ghost god 3600`、
`BOT=god PROBE=probe_m14d.lua bash run_mame.sh 170 m15c_god.log m15c_god.wav snap_m15c_god god 9900`、
`BOT=edge PROBE=probe_m14d.lua bash run_mame.sh 115 m15c_edge.log m15c_edge.wav snap_m15c_edge edge 6600`；
嚴格探針在 work/m14c/：
`bash run_mame.sh ../m15c/kotr32x_m15c.32x probe_strict.lua strict_m15c_god.log 115 6600 ../m15c/build/syms_m15c.txt god`，
`python3 analyze_strict.py strict_m15c_god.log`。

## 未驗證

- **PicoDrive／實機需 重測 m15c**：移動殘影與碎片是否
  消除、HUD Lancelot 字形。本機無 PicoDrive，MAME 掩蓋
  flip/CRAM/IRQ 順序（M11–M15 教訓）；預發佈修的是 race 構造，
  若 Pico 上仍見殘影，下一嫌疑是 render 率本身（13–16 fps，
  步進 9–12px）的視覺拖影，需 render 效能（HUD blit 為主成本）
  而非時序修復。
- `cpu_bad(0x1EB60)` coverage 洞：static-skip 閘門實驗的
  分歧路徑曾觸發；現行 ROM god/edge/ghost/strict 長跑未觸發，
  但該 PC 未翻譯，正常遊玩路徑是否可達未知，建議另線補 seed。
- 多人 pad 未接；Stage 2+ scene 未接入；PAL 未驗證（同前）。

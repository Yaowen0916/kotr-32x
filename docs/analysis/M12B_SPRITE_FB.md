# KotR 32X M12B — sprite 上傳與 framebuffer 時序修復

日期：2026-12-12。實測 M11：背景有、人物偶現、開頭黑畫面。
私人研究、非商業、不可散布；BIOS/ROM/資產未散布。
`knights.zip` 結束 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，
WoF_32X git 乾淨未修改（僅唯讀對照其 flip 序列），M11 整合 ROM
`work/m11int/kotr32x_m11d.32x` 未覆蓋（SHA-1 仍
`9c7ebf707bcf219e7ce2738c1316df416fcac845`）。修復在副本
`work/m12b/`，ROM `kotr32x_m12b.32x` SHA-1
`2ac7e7066982b63631650231c1b735d9fc3c16a2`，verify **42/42 PASS**。

## 結論先行

- **根源是兩個 32X 硬體時序違規，MAME 都不強制，所以 MAME 全過、
  實測才爆**（M11A 報告已自註「實機 FEN/FS 語意未驗證」）：
  1. **FEN**：FS 寫入後 frame buffer swap 只在下一個 VBlank 發生，
     等待期間 FEN=1 = FB 存取拒絕。M11 flip 寫入即釋放 FB，
     slave 的 fb_clear+blit 大半被硬體丟棄，只有 render 跨過
     vblank 的尾段寫進新 buffer → 人物偶現/殘影。
  2. **PEN**：CRAM（palette）只能在 H/V blank 寫。M11 在 vint
     跑完 logic frame 後才上傳 CRAM，多半已進 active display →
     寫入被拒，slot 留 0（無 priority bit15）→ sprite 被 MD
     plane 背景蓋掉；開頭 warning/title 只有 FB scroll1 HUD、
     MD 黑底 → 黑畫面。背景是 MD plane，不受影響 → 「背景有」。
- **修復**（`work/m12b/`，未覆蓋 M11）：slave render 完成才請求
  flip（vblank 中完成則等 display period 才寫 FS）；master 在
  vint 開頭、logic 之前（仍在 vblank）等 FS 變化後上傳該幀
  CRAM shadow、才釋放 FB；packet snapshot 同步提前到 vint 開頭
  （取上一 logic frame 留下的狀態）。boot card 同步改為等 swap
  完成+FEN 清除、CRAM 在 vblank 上傳。
- **MAME 驗證**：80 秒排程 4,800 幀，render=flip=flip_req
  （frame 4500 時 1,366 三者相等）、CRAM 在 vblank 上傳
  1,364 次（late 2 次，見 §4）、fen_timeout=0、
  logic_missed/dbg_bad/gfx_bad/cram_overflow/hud_miss 全 0，
  seg1 正常切換。連續 gameplay 截圖 2400–2439、3000–3039
  每幀色彩數 ≥77（MD plane palette 上限 60 色，超出即 FB
  sprite/HUD 層在場）→ **sprite 每幀可見**。render 率與 M11
  幾乎相同（gameplay ~17–20 fps，render-bound，正確時序
  零成本）。實機/嚴格模擬器仍待 驗證。

## 1. 程式碼檢查（逐項回答）

基底 `work/m11int/sh2/render_gfx.c` + `main_m10.c`：

| 檢查項 | M11 現況 | 判定 |
|---|---|---|
| sprite blit 進 FB 時機 | slave 收到 packet 且 `SH_FB_FREE` 即 fb_clear+blit；FB_FREE 在 master 寫 FS 的同一刻設 1 | **錯**：swap 要到下個 vblank，期間 FEN=1 存取拒絕，blit 大半丟棄 |
| flip 是否每 render 幀執行 | master vint 中 `SH_READY != displayed` 才 flip；slave render 完成才 READY | 每完成一幀 flip 一次，頻率本身沒錯；錯在 flip 後立即釋放 FB 給下一幀 render |
| 未完成幀是否被顯示 | flip 的是已完成幀，但 slave 隨即在 swap 前覆寫同一 FB 位址（寫入被拒或尾段落入新 buffer，且 fb_clear 也被拒） | **是**：顯示的是「尾段 blit + 未清除的舊幀」合成殘影；輕載 render 全程在 FEN 拒絕窗內，FB 根本沒被寫 |
| CRAM palette 更新時序 | master vint：logic_frame → sound drain → CRAM 上傳 256 word → flip | **錯**：上傳時多半 active display，PEN 拒絕；且 palette 先於 swap 生效一幀，顏色與 FB index 不配 |
| sprite tile 資料上傳完整性 | sprtab/KHUD/s3tab 完整性由 M11 驗證（hit/miss、cram_used ≤~100、overflow 0、hud_miss 0）；本輪長跑同量級 | 資料完整，非本次病因；miss 為 scene 外 tile 的既有已知項 |

32X 硬體手冊（FBCTL register，SH 側 0x2000410A）原文要點：
FEN 0=存取核准、1=拒絕；PEN 同理為 palette 存取核准；
「Swapping the Frame Buffer is allowed during V Blank or Blank
mode. However, writing to FS is always allowed, and when written
during display, swapping is done at the next VBlank. With respect
to read, the value which indicates DRAM during display until the
next VBlank is returned.」「When having swapped the Frame Buffer,
be sure to access the Frame Buffer after confirming that VBLK=1
or FS bit has changed.」「Palette access is possible only during
H and V blank.」WoF_32X（唯讀對照）的序列與此一致：
draw 完成請求 flip、vint 中等 FS 變化後在同一 vblank 上傳
CRAM、flip 完成前不畫下一幀。M11A 為衝 render 率把
「等 FS 變化才釋放」改成「flip 寫入即釋放」，在 MAME 從
30 fps 上限解到 60，但那是 MAME 不強制 FEN 的假象。

症狀對照：背景 MD plane 每 vblank scroll、不經 FB/CRAM →
正常；sprite/HUD 經 FB+CRAM 雙重被拒 → 偶現（render 跨
vblank 的尾段、CRAM 寫入偶落 blank 窗、slot 殘留前幀
priority 色時可見）；warning/title 為 FB-only → 黑畫面。

## 2. 修復設計（work/m12b/）

```
slave:  等 FEN=0（有界、計數）-> fb_clear + blit（back buffer）
        -> 若在 vblank，等 display period（避免 swap 時機含糊、
           幀以舊 CRAM 顯示一幀）
        -> 公佈 flip_from/flip_seq/flip_pending -> 寫 FS 請求 flip
        -> idle（FB 不釋放前不畫下一幀）
master vint 開頭（vblank 內、logic 前）:
        發佈 camera COMM -> 若 flip pending：等 FS 變化（限 vblank 內）
        -> 上傳該 seq 的 CRAM shadow（PEN 核准窗）-> displayed=seq
        -> 釋放 FB -> snapshot 下一 packet（上一 logic frame 狀態）
        -> logic frame -> sound drain（原順序，總工作量不變）
```

要點：
- **未完成幀永不顯示、顯示中 buffer 永不被寫**：FB 釋放嚴格
  在 FS 變化（swap 完成）之後；CRAM shadow 在上傳前不會被
  slave 覆寫（slave 等 FB_FREE 才 render，雙 shadow 天然安全）。
- **輕載仍可 60 Hz 顯示**：slave 完成即請求 flip，不等 vint；
  swap 在下個 vblank、CRAM+釋放+snapshot 在同一 vint 開頭，
  slave 立刻開畫下一幀。snapshot 提前同時讓 obj buffer 選擇
  與 obj 內容一致（都取上一 logic frame 結尾狀態）。
- **FS 未在 vblank 內變化**（如請求落在 vblank 邊界）：pending
  保留到下個 vblank，CRAM 與 FB 釋放跟著等，不搶跑。
- **boot card**（開頭黑畫面另一半）：等 VBLK 上傳 CRAM、畫卡、
  flip 等 FS 變化+FEN 清除、畫另一 buffer、再 flip、vblank
  內重上傳 card palette。等待上限拉到 >>1 幀（原 200k loop
  在實機可能等不到下個 vblank），卡片在第一幀 render flip
  進來前保持可見。
- 儀表計數器（probe 可讀）：`gfx_flip_req`、`gfx_cram_vblk`、
  `gfx_cram_late`、`gfx_fen_wait`、`gfx_fen_timeout`、
  `gfx_flip_defer`、`gfx_snap_count`、`gfx_displayed_seq`。
  PEN bit 位置未查實，程式不依賴它，以 VBLK bit 保證上傳窗。

變更檔案（相對 m11int）：`sh2/render_gfx.c/.h`（flip 狀態機+
計數器）、`sh2/main_m10.c`（gfx 提前到 vint 開頭
`gfx_vint_early()`、boot card 時序、標題 M12B）、
`md/boot.s`/`tools/verify.py`（標題 M12B）、`build.sh`
（OUT/syms 改 m12b、新增計數器 symbol）、`run_mame.sh`+
`probe_m12b.lua`（連續幀截圖 2400–2439/3000–3039、早期幀
60/120/180、新增計數器）。未改：bg_plane.s、scene/HUD/OKI
資料、翻譯 split、pad、PWM。

## 3. MAME 驗證（80 秒排程，同 M11D pad 排程）

`bash build.sh` → verify 42/42；`bash run_mame.sh 80`，
log `work/m12b/m12b_run.log`，截圖 `work/m12b/snap_m12b/32x/`
（93 張）+ 精選 `m12b_bootcard_f60.png`、
`m12b_warning_f300.png`、`m12b_stage1_f2400.png`、
`m12b_seg1_f4799.png`。

- frame 4500 計數器：render=flip=flip_req=1,366，
  cram_vblk=1,364、cram_late=2、fen_wait=1,365、
  fen_timeout=0、flip_defer=110、snap=1,367；
  logic_missed/dbg_bad/gfx_bad/cram_overflow/hud_miss=0；
  scene 切到 seg1（scene_id=1），bg poolmin 正常。
- **sprite 每幀可見**：連續截圖 2400–2439 與 3000–3039
  共 80 幀，每幀色彩數 77–119、非黑像素 ~98.8%。MD plane
  palette 上限 4×15=60 色，超出部分只能來自 FB sprite/HUD
  層 → 每幀都在場，無偶現/消失幀。f2400 截圖目視：人物、
  HUD 血條/INSERT COIN、背景層次正確。
- **開頭不黑**：f60/f120 boot card 全畫面（10 色）、
  f180/f300 warning 文字、f590 title、f720 選角、
  f990 起 gameplay，皆非黑。
- **render 率不退步**（renders 增量，M12B vs M11D 同排程）：
  600–1200 選角 5.3 vs 5.4 fps（tilemap blit 既有成本）、
  1200–1800 20.0 vs 20.0、1800–2400 18.7 vs 18.8、
  2400–3000 16.9 vs 15.9、3000–3600 17.4 vs 17.6、
  3600–4200 16.7 vs 17.5。gameplay render-bound，
  正確 flip/CRAM 時序零成本。

## 4. 未驗證與整合注意

- **實機/嚴格模擬器未驗證**：MAME 不強制 FEN/PEN，本輪證明
  的是序列符合手冊 + MAME 無回歸；「人物偶現/黑畫面消失」
  需 在原實測環境重測 `kotr32x_m12b.32x` 定案。
- `gfx_cram_late=2`（4,500 幀中 2 次，約 frame 720 前與
  seg 切換期）：vint 入口已過 vblank 時完成 flip 上傳，
  實機該幀 CRAM 寫入會被拒、顏色沿用前幀一幀，下一幀
  自動修正。成因疑 vint 入口被延遲（logic_missed=0，
  非 handler 重入）；若實測仍偶見一幀錯色，可再做
  「late 時延後 CRAM 到下個 vblank 先釋放 FB」的補強，
  本輪不先加複雜度。
- FEN 等待有界（200k loop）：實機 FEN 應在 swap 時清除；
  若 fen_timeout 在實測環境非 0（需 probe/除錯讀取），
  表示 swap 未如預期發生，先查該計數器。
- 整合：本修復應併入下一整合版取代 M11 的 flip/CRAM 段，
  勿回退「flip 即釋放」與「logic 後上傳 CRAM」；snapshot
  提前一幀的語意（顯示上一 logic frame 狀態）與 camera
  發佈提前需與 HUD/scene、MD streamer 一起回歸（本輪
  長跑 scene/seg/HUD 皆正常）。
- 選角 5.3 fps 為既有 tilemap per-pixel blit 成本，與本次
  時序無關，未在本任務處理。

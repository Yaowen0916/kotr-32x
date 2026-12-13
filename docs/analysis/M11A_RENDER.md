# KotR 32X Milestone 11A — Render 效能：MD plane 背景取代 FB blit

日期：2026-12-12。授權繼續，音樂已確認 OK。私人研究、非商業、
不可散布；BIOS/ROM/資產未散布。`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨
（HEAD `a351c29`，未修改、未複製其碼；streamer 依 WBG1 格式與
MD VDP 規格自寫）。未碰 HUD/scene、OKI、PEVIL、SWD2、TMix。

## 結論先行

- **MD plane 背景完成並上機（MAME）驗證**：MD 68000 streamer 把
  WBG1 scroll2/scroll3 串流進 VDP plane A/B（64×32 wrap name
  table + refcount tile cache，4×15 MD 量化色），32X FB 只畫
  sprite（slot0 透明、CRAM priority bit15 在 MD plane 前）。
  整合 ROM 候選 `work/m11a/kotr32x_m11a.32x` SHA-1
  `ea5ef9c41f7307615b4b706f3a86dcd96d63ac75`，結構驗證 **36/36 PASS**。
- **render 率（MAME，同 M10D pad 排程長跑）**：title/選角 **60 fps**，
  gameplay 輕載（frame 1500–2100）**55.3 fps**，重載交戰
  （2100–3600，obj 116–135）**30.0 fps**，gameplay 全段
  1500–3600 **37.2 fps**（1303 renders / 2100 vblank），對 M10D
  FB blit 的 4.46 fps 為 **8.3 倍**。固定 test frame（111 sprite
  tile）29.9 fps，對 M10B 的 4.6 fps 為 6.5 倍。logic 全程
  `logic_missed=0`（至下方 halt 為止）、logic:vblank 1:1，
  背景 scroll 由 MD vblank 每幀套用（60 Hz，不受 sprite render
  率影響）。
- **像素正確性 100%**：test-frame ROM 截圖對獨立 expected render
  （test packet + WBG1 + sprtab 自算）在 MD DAC mapping 下
  **全畫面 exact 100.00%**（s3/s2/sprite 分層皆 100%）；sprite
  對 M10B exact-render 截圖 raw exact 100%，背景 raw RMSE 12.27
  純為 MD DAC 色階（0,52,87,116,144,172,206,255）與 M10B
  3→5-bit 展開的差異，非位置/解碼錯誤。
- **長跑新發現（非 render 造成，需 coordinator 注意）**：gameplay
  在 frame 3600–3900 間 deterministic halt（兩次長跑逐字相同），
  `cpu_bad` PC=`0x010CF6`（未翻譯 dispatch），lframes 凍結於
  3551。M10D 同排程未 halt；M11A 因 logic 起跑偏移 3 幀、
  pad 取樣時序微移，gameplay 路徑不同（camera 推進至 seg0
  末段 cam2x=546 後停滯），走到先前未覆蓋的 PC。屬翻譯覆蓋
  缺口，非 streamer 錯誤（halt 前 bg counters 全部正常、
  poolmin 397、overflow 0）；整合後建議以此排程回歸追蹤。

## 1. 架構與仲裁（給 coordinator 整合）

```
master SH-2 vint: logic -> snd drain -> gfx_master_vint()
    camera px -> COMM8/10/12/14 (cam2x,cam2y,cam3x,cam3y, signed)
    flip ready frame (CRAM upload) -> snapshot packet (每 vblank,
    slave 完成才 snapshot)
slave SH-2: fb_clear (slot0 透明) -> sprite blit (真 tile, CPS 精確色)
MD 68000:
    bg_init (boot, display off): VDP regs/palette/name table 清除/
        blob parse/tile cache free stack; bank window 0xA15104=3
    bg_step (main loop 每迭代): 每 plane 至多一個 column/row
        fill 或 release (42x30 cell window, shrink 先於 grow)
    bg_scroll_apply (vblank IRQ, pad 之後): latch camera,
        寫 hscroll table + VSRAM
```

- **COMM 仲裁變更**：COMM0=pad、COMM2=sound、COMM4/6=cpu_bad
  不變；**COMM8/10/12/14 由 M10 狀態字改為 bg camera px**
  （probe 改讀 SH-2 symbol + MD counters）。HUD/scene 子任務若
  需要 bgon/scene 通道，須另行仲裁（目前無空 COMM；camera
  合法性以範圍檢查 -256..8192 / -256..1024 把關，boot marker
  與 title regs 會被拒絕、保留舊 window）。
- **優先權**：`DISPMODE` 移除 `PRIO_32X`（MD plane 優先），
  sprite 顏色加 CRAM bit15 取得前景；FB slot0 透明露出 plane。
  實測 `PRIO_32X` 時不透明黑 slot0 把 MD 背景整片蓋掉。
  HUD 若畫在 FB，顏色同樣需 bit15；若畫 MD window/plane，
  需注意 plane cell priority bit 目前全 0。
- **VRAM 佈局**：tile0 保留空白；tile cache pool 1,759 slot
  （1–1535、1664–1791 的 0xD000 空隙、1928–1983、2008–2047）；
  plane A name 0xC000、plane B 0xE000（各 64×32）、hscroll
  0xF000、sprite table 0xF800（停用）。s1seg0 最壞 42 欄
  window distinct tile：s2 811 + s3 778，沿 camera 路徑合併
  約 1510，pool 有餘裕；長跑 poolmin=397、overflow=0。
  pool 耗盡時降級為空白 cell + `BG_OVERFLOW` 計數，不損壞
  （refcount 計所有 filled cell，含 overflow 空白者）。
- **MD work RAM 佔用**：`0xFF0000` SLOT_OF（8192 word）、
  `0xFF4000` REFCT（8192 word）、`0xFF8000` free stack、
  `0xFF9000` plane structs、`0xFF9100` vars/counters
  （probe 位址見 `md/bg_plane.s` 檔頭）。sound counters
  `0xFFFC00` 與 stack 未碰。OKI 子任務若用 MD RAM 需避開。
- **MD main loop / vblank 插入點**（與 OKI 平行整合注意）：
  `md_main` 頂端 `bsr bg_step`（fast path 約數十 cycle；
  column fill 約 30 cell、含 tile upload 時較長，sound 轉發
  在其後 poll，長跑 BGM 切換與 WAV 電平與 M10D 同量級）；
  `md_vblank` pad 寫 COMM0 後 `bsr bg_scroll_apply`。
  bg_step 的 VDP 寫入以 mask IRQ 包住每 cell 的 address+data
  序列，避免與 vblank scroll 的 VDP 寫入交錯。OKI drain
  throttle 計數未改；bg busy 時 main loop 迭代變慢，drain
  間隔略拉長（長跑 OKI drain 1,689 筆、ovf 情形同 M10D
  量級，未惡化到可觀測程度）。
- **cart 佈局不變**（scene 0x300000、WBG1 +0xC0000、免 SSF）；
  MD 經 0x900000 bank window（bank=3）讀 blob，與 Z80 BGM
  bank window 無衝突（長跑 BGM cmd00→1A→01 正常出聲，
  WAV RMS 與 M10D 同量級）。md.bin 2,834→4,822 B（上限
  0x6000 內），hot.bin 10,012→8,540 B，lo .bss 剩 4,972 B。

## 2. 與整合基準（work/m10int）的差異檔案清單

基底為 m10int 完整複製至 `work/m11a/`（基準 ROM 在該樹重建
SHA-1 與 M10D 相同 `a8491a04…`，確認起點一致）。差異：

| 檔案 | 變更 |
|---|---|
| `md/bg_plane.s` | **新增**：MD plane streamer（init/step/scroll、tile cache、window 增量調整） |
| `md/boot.s` | 標題 M11A；`bg_init` 呼叫；display-on 前重載 a0（見 §4 bug 2）；清 camera COMM；main loop `bg_step`；vblank `bg_scroll_apply`；尾端 include bg_plane.s |
| `sh2/render_gfx.c` | sprite-only（移除 plane blit/expand 表）；CRAM sprite 槽 1–254 + priority bit15；camera 計算與 COMM 發佈；snapshot 每 vblank；flip 即釋放 FB（見 §3）；sprite blit 優化（group slot cache、body longword 讀、full-mask 直接寫、zero-mask 跳過） |
| `sh2/render_gfx.h` | 架構說明更新；`gfx_cam*` 宣告 |
| `sh2/main_m10.c` | DISPMODE 移除 PRIO_32X；boot card palette 加 priority bit；移除 COMM10/12/14 狀態寫入；標題 M11A |
| `build.sh` | OUT `kotr32x_m11a.32x`；`build.sh test` 產 test-frame ROM；syms 改名並加 `gfx_cam*`；md_syms 加 bg 符號 |
| `tools/mkrom.py` | 可選 test packet 參數（放 0x2F0000） |
| `tools/verify.py` | 標題/預設 ROM 名 M11A（36 項不變） |
| `probe_m11a.lua` / `run_mame.sh` | M10D 排程 + BG counters 讀出；CART/PROBE 可覆寫 |
| `compare_m11a.py` / `analyze_m11a.py` | **新增**：exact 對照與長跑統計 |

未修改：`sndpack/`、`sh2/pad_kotr.h`、`sh2/layout.h`、
`sh2/mars.h`、`md/md.ld`、翻譯 split 物件、scene/BGM 資料。

## 3. Render 率：量測與瓶頸分析（MAME 0.264）

長跑（80 秒排程、scripted pad 同 M10D，`m11a_run.log`，
`analyze_m11a.py` 統計；兩次長跑逐字相同）：

| 區間 | obj | renders/vblank | fps |
|---|---:|---:|---:|
| 300–1200 title/選角 | 0–1 | 897/898 | **60.0** |
| 1200–1800 進 Stage 1 | ≤48 | 597/598 | **59.9** |
| 1800–2100 | ≤102 | 253/300 | 50.6 |
| 2100–3600 重載交戰 | 116–135 | 750/1500 | **30.0** |
| 1500–3600 gameplay 全段 | — | 1303/2100 | **37.2** |
| test frame 固定（111 tile） | 130 | 209/420 | **29.9** |

對照 M10D gameplay 4.46 fps、M10B test frame 4.6 fps。
logic_missed/dbg_bad/gfx_bad 全程 0（halt 前），flip 與 render
同步（差 ≤1），CRAM sprite 槽最高 78、overflow 0，
spr hit/miss 累計 89,246/13,980（miss 含非 seg0 tile）。

瓶頸診斷（test frame，逐項拿掉量測）：
- 舊 pipeline（等下一 vblank 偵測 FS 才釋放 FB）上限即
  30 fps，與 render 成本無關；改為 flip 寫入即釋放後
  title 達 60 fps。實機 FEN/FS 語意未驗證（見 §5）。
- FB word RMW 是 sprite blit 主成本：拿掉 FB 寫入
  30→60 fps；拿掉 fb_clear 無變化（longword 寫入便宜）。
- 試過且更慢（已還原）：FB longword 合併寫入（20 fps）、
  SDRAM strip buffer + longword copy（20 fps）——MAME 的
  memory wait state 下皆不如直接 word 寫入優化版。
- 採用優化（20→29.9 fps）：group slot cache、body
  longword 讀、full-mask 直接寫、zero-mask 跳過。
- 再往 60 的路徑（未做）：master/slave 分半畫面平行
  blit（需 CRAM 分配協調 + master logic 餘裕量測），或
  實機 wait state 下重新量測（MAME 數字可能悲觀）。

## 4. 踩到的 bug（已修，整合時勿回退）

1. **window empty rect 每步 reset**：streamer 初版把
   「剛 reset 的 empty point」與「disjoint release 完的
   empty rect」混為一談，永遠不 grow（uploads=0、
   refills 爆增）。修正：empty 且位於 target origin 才
   grow，否則 reset。
2. **MD display 從未開啟**：boot 的 display-on 寫入
   `move.w #0x8174,(a0)` 中 a0 已被 `snd_init` 改掉，
   寫到 cart mirror 而非 VDP。M10 黑平面看不出來，MD
   plane 上線才暴露。修正：寫入前 `lea 0xC00004,a0`。
3. **PRIO_32X 蓋掉背景**：見 §1 優先權。改 MD 優先 +
   sprite CRAM bit15 後 sprite/背景層次正確（截圖驗證）。

## 5. 驗證產物與未驗證

產物（`work/m11a/`，私人研究不散布）：
- `kotr32x_m11a.32x`（SHA-1 `ea5ef9c4…`，verify 36/36）、
  `kotr32x_m11a_test.32x`（SHA-1 `9c892567…`，test packet 版）
- `m11a_run.log/.wav`、`snap_m11a/`、`m11a_stage1_f2400/
  f3000/f3600.png`、`analyze_m11a.txt`
- `m11a_test2400_shot.png`、`compare_m11a_test2400.png`
  （M10B shot / expected / M11A shot / diff 四聯）
- 重建：`bash build.sh`（live）/ `bash build.sh test`；
  長跑：`bash run_mame.sh 80`；對照：
  `python3 compare_m11a.py <shot.png>`

未驗證：
- 實機：FB flip FEN/FS 語意（flip 即釋放是否安全）、
  MD VDP FIFO stall 下 column fill 對 sound 轉發延遲、
  cart/FB wait state 下 render 率、pad TH 時序、PAL。
- sprite 與背景的幀同步：camera 每 vblank 發佈、scroll
  在 MD vblank 套用、sprite flip 在 master vint，極端
  情形可能差一幀（截圖未見錯位，長跑捲動正常）。
- scene 選擇/HUD 未做（seg0 背景強制，title/選角仍是
  村莊背景，同 M10 已知限制）；priority/dynamic cell
  未做；seg1 以後關卡未進 ROM。
- cpu_bad `0x010CF6` 覆蓋缺口（§結論）待追蹤；在此
  之前長跑回歸以 frame 3600 前區間為準。

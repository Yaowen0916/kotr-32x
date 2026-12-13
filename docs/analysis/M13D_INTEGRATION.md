# KotR 32X M13D — M13A/B/C 整合

日期：2026-12-13。整合樹 `work/m13int/`（以 `work/m13a/` 為基底，
合入 M13B 滑動視窗/F020 與 M13C warning fast-forward）。
ROM `work/m13int/kotr32x_m13d.32x`，SHA-1
`69d5d790ac695560acea01dce5320a66ff7e6621`，重建同 SHA-1，
verify ALL PASS（46 項檢查 + RESULT，與 A/B 樹同計數方式）。
私人研究、非商業、不可散布；`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨
（HEAD `a351c29`，未修改），聲音/PWM/OKI 未動
（`sh2/pwm_oki.c/.h`、`sndpack/` 與 m12int byte-identical，
drop-echo 維持 定案）。

## 結論先行

- 三線全部合入單一 ROM：A 的 camera coherence、CRAM 持久分配
  增量上傳、slave vblank flip、packet cache-through、compact
  packet、static skip；B 的滑動視窗 xo（0..64、24px 硬邊界、
  90 幀 lookahead、snap）、F020 殘影條跳過；C 的 warning
  fast-forward（boot→title f756→約 f202，省 554 幀）。
- **HUD 5/6 只保留 A 版，不雙重縮放**（取捨見 §2）。
- 整合時撞到 .hot 溢出（A+B 程式碼使 .hot+rom.bin 超出 OKI
  slot 624 B；A 單獨只剩 72 B margin），以 master-only 函式
  移 lo SDRAM 解決，slave render 路徑與聲音基址皆未動（§3）。
- MAME 五跑全過：boot 提前、edge 主角可見、自然段 sprite
  在場且 BG/sprite 凍結差 0、god bot Stage 1 通關
  （stage 00→01）、attract 三人 HUD 完整；
  logic_missed/dbg_bad/gfx_bad 全程 0。
- PicoDrive/實機仍待 重測（MAME 不強制 flip/CRAM 時序，
  M11/M12 教訓）；本整合未在 PicoDrive 實跑。

## 1. 合併方式（衝突檔案）

基底選 m13a：其 render_gfx.c 改動最大（compact packet、持久
CRAM、coherence），B/C 的改動以 hunk 方式移植，避免三方
整檔覆蓋。

### render_gfx.c / render_gfx.h（A 基底 + B 移植）

- B `win_update()` 原邏輯移植（硬邊界/lookahead/snap/edge
  catch-up 不變），counters `gfx_win_*`、`gfx_pmin/pmax_ax`
  進 header 與 build syms。
- xo 存 packet byte 14（A 的 compact packet 中該 byte 正好
  空著：0–13 regs、15–18 tilemap 原點、20–26 各 compact
  count、27–30 hash），與 B 原設計同位。
- 同步方式改用 A 的 coherence 機制取代 B 的
  `win_disp`/`win_xo_seq`：`publish_cam()` 新增 xo 參數，
  flip 完成時以該 packet 自帶的 camera + xo 同時發佈兩層
  MD plane camera（`dxo = xo-32`，僅 bg_mode=1）；mode/scene
  變化即時發佈時用當前 `win_xo`。BG、sprite、視窗在同一
  vblank step，比 B 版（camera 每 vint 發佈、僅 xo 用
  displayed 值）更一致。
- `blit_sprites(pkt, xo)`：gameplay 用 packet xo，其餘
  XOFS=32 置中（title/選角/tilemap 不滑動，HUD 不隨 xo）。
- static-skip hash 加入 xo：視窗移動本身也會使 packet
  視為新幀，不會被 static skip 凍住。
- F020：snapshot compact 階段直接丟棄 code 0xF020（省
  render），blit_hud 再擋一次（code13 0x1FFF 例外路徑
  防禦）。warning 閃過幀截圖確認無粉色橫條（§4）。
- `gfx_master_vint` 簽名加 B 的玩家輸入
  （have_player/pmin_ax/pmax_ax/lead_wx）；vint 開頭先
  `win_update`，再 flip 完成發佈舊 packet camera+xo，
  最後 snapshot 新 packet 帶當前 xo。

### main_m10.c（A 基底 + B 輸入 + C fast-forward）

- B：玩家結構 0xFFAB9C+0x120p 讀取原樣移植，傳入
  `gfx_master_vint`。
- C：`logic_frame()` 後的 warning fast-forward 區塊與
  `warn_skip_frames/done` counters 原樣移植（slot 14
  $FF812C、32 logic 幀/vblank、one-shot guard、600 上限）。
- 與 A 的交互：FF 期間 bg_mode≠1，視窗維持置中；每 vint
  snapshot 捕捉 warning 中間狀態（hash 逐幀變，照常
  render 閃過，與 C 單獨版相同）；title 後 static skip
  接手，render 次數明顯下降（f220 時 render=12）。
- boot card 字串 M13D；build.sh/run_mame.sh/tools/verify.py/
  md/boot.s 改名 M13D，syms 為三線 counters 聯集，
  run_mame.sh 同時輸出 M12_*/M13_* 環境變數（三線 probe
  皆可直接跑）。新增 `probe_m13d.lua`（B probe + VISBAD
  事件記錄 + FINAL counters 行）、`analyze_m13d.py`。

## 2. HUD 擠壓取捨：保留 A，捨 B

A/B 都做 scroll1 384→320 的 5/6 擠壓，整合只留一套：

| | A（保留） | B（捨棄） |
|---|---|---|
| 映射 | cell x 查表（寬 6/7px）、src px 查表 | 逐像素欄丟棄（col%3 phase 表） |
| 寫入 | word 合併 RMW、cart longword row、全透明 row 跳過 | byte RMW |
| 附帶最佳化 | index hash cache、per-group slot cache、compact entries、hud_alloc 預掃移除 | 無（保留 hud_alloc） |
| 量測成本 | gameplay render 約 -6% | edge bot render 約 -17% |

兩者顯示結果等價（三區塊/warning/INSERT COIN 完整不
重疊），A 明顯較快且與 compact packet/持久 CRAM 是一套
設計，故保留 A。B 的 F020 修復與視窗不受影響，照常合入。
已知代價同 A：字寬擠壓 1–2px；選角肖像 tilemap 仍置中
裁切（B 亦同）。

## 3. .hot 溢出與解法（整合新問題）

首次建置失敗：`rom.bin overruns OKI pack slot: ends
0x2C0270`（超 624 B）。成因：.hot（run.o+render.o）+
rom.bin（翻譯碼，固定 1,296,948 B）必須結束於 OKI slot
0x2C0000 前；A 單獨 margin 僅 72 B，B 的 win_update 等
使 .hot 由 13,700 → 14,396 B。

排除的方案：render 整檔 -Os（省 940 B 但 slave render
效能未知）、master 側函式 Os/noinline（只省約 280–328 B，
不夠）、OKI pack 後移（slot 後只剩 763 B 且動聲音基址
`OKI_BASE`，違反聲音不動）。

採用：master-only 的 `win_update`/`publish_cam`/
`gfx_init_master` 以 `MASTER_LO` 屬性
（`section(".text.lo")`）移入 lo SDRAM，`sh2/sh2.ld`
的 .text 規則加 `*render.o(.text.lo)`。lo 與 hot 同為
SDRAM，master vint 速度不變；slave render 路徑全留 .hot。
結果 .hot 13,504 B，rom.bin 結束 0x2BFEF4（gap 268 B），
lo .bss free 404 B，sh2.bin 9,632 B（title bodies gap
6,752 B）。後續再長程式碼需留意 lo 只剩 404 B。

## 4. MAME 驗證（私人研究）

| 跑次 | 幀數 | 結果 |
|---|---:|---|
| warn（無按鍵） | 900 | FF f133–150、`warn_skip_frames=554`、f150 lframes=574、stage=08 f190、f220 title 全屏 49 色（與 C 一致）；missed/dbg/sndqdrop=0 |
| edge bot | 6,600 | gameplay 5,348 幀、xo 全程 [0,64]、win_moves=541/win_edge=26/win_snap=2；visbad=1 僅進場幀 f1253（ax=-1 轉場值）；cram_late=0、missed/dbg/gfxbad=0 |
| god bot（WRAM 操控，明示） | 9,900 | seg1 進入、Scorn 擊敗（bg 1→0 於 f8100–8400、stage 00→01 f9000 前）、render=flip=2026；visbad=4 全為進場/seg 轉場（px 0/-1）；missed/dbg/gfxbad/sndqdrop=0、cram_late=3 |
| 自然排程（A probe） | 2,700 | 窗 2000–2399：sprite 在場 401/401（色彩 >60）、BG 捲動而 sprite 凍結 0、cram_late/defer 0；1800–2199 cam 變動 50 幀、凍結仍 0 |
| attract（無按鍵） | 3,500 | title→介紹→demo Stage 1；三人 HUD Lancelot/Arthur/Perceval 名字/肖像/血條/INSERT COIN 完整；missed/dbg/gfxbad=0 |

補充數字：edge FINAL cram_reset=6、cram_slave=225、
cam_hold=5017、skip_static=268、hud_miss=32、
tile_miss=21；god cram_reset=9、cram_slave=290、
skip_static=362、hud_miss=380（軌跡含 seg1/Stage 2
開頭，未打包 code 屬既有現象）。attract hud_miss 大量
累積為 A 已知 mode2 轉場現象，非整合引入。自然段
render 約 12.9–14.0 fps（obj 60–148 的重負載段；排程
因 warning 跳過而前移，與 A 數字不可直接對比）。
WAV 三跑皆有聲（peak 非零），snd_q_drop=0。

截圖（`work/m13int/`）：`m13d_bootcard_f60.png`、
`m13d_skip_f140.png`（warning 閃過、無 F020 橫條）、
`m13d_title_f220.png`、`m13d_left_edge.png`（xo=0 主角
左緣可見）、`m13d_right_edge.png`（xo=64 主角右緣可見）、
`m13d_boss.png`（Scorn 血條 + 三區塊 HUD 完整）、
`m13d_stage1_f2399.png`、`m13d_attract_3p_f2400.png`。
log：`m13d_{warn,edge,god,attract}.log`、`m13d.csv`、
`build_m13d.log`、`build_m13d_rebuild.log`。

重跑：
`bash build.sh`、
`PROBE=probe_warn.lua bash run_mame.sh 20 m13d_warn.log m13d_warn.wav snap_m13d_warn "" 900`、
`BOT=edge PROBE=probe_m13d.lua bash run_mame.sh 115 m13d_edge.log m13d_edge.wav snap_m13d_edge edge 6600`、
`BOT=god PROBE=probe_m13d.lua bash run_mame.sh 170 m13d_god.log m13d_god.wav snap_m13d_god god 9900`、
`WIN0=2000 WIN1=2399 PROBE=probe_m13a.lua bash run_mame.sh 50 m13d.csv m13d_nat.wav snap_m13d_nat "" 2700`。

## 5. 改動檔案（work/m13int/，基準 m12int）

- `sh2/render_gfx.c`（A 主改動 + B 視窗/F020 + MASTER_LO）、
  `sh2/render_gfx.h`（counters 聯集 + 簽名）
- `sh2/main_m10.c`（B 玩家輸入 + C fast-forward + M13D 標題）
- `sh2/sh2.ld`（.text.lo 進 lo）、`md/boot.s`（標題 M13D）
- `build.sh`（輸出 kotr32x_m13d.32x、syms 聯集）、
  `run_mame.sh`（M12_*/M13_* 雙環境）、`tools/verify.py`
- 新增 `probe_m13d.lua`、`analyze_m13d.py`；三線 probe
  （probe_m13a/m13b/m13c、probe_warn、probe_attract_m13a）
  一併保留。
- 聲音相關（`sh2/pwm_oki.c/.h`、`sndpack/`）未動。

## 6. 未驗證 / 限制

- **PicoDrive/實機需 重測**：閃爍/殘影、視窗滑行
  手感、HUD 擠壓可讀性、warning FF 的 master 負載
  （32 logic 幀/vblank）、slave vblank flip 與 CRAM
  增量上傳時序——MAME 皆會掩蓋，整合未在 PicoDrive 實跑。
- god 跑 cram_late=3（edge/自然段 0；C 自然排程亦有
  cram_late=2 的已知量級），非整合新引入，但實機
  PEN 窗口需一併觀察。
- 進場/seg 轉場 1–3 幀玩家中心可在視窗外（ax 0/-1
  轉場值，win_out 累計 edge=1/god=2），snap 後即回正；
  正常 gameplay 中心全程可見。
- 多人（2P/3P pad 未接）：硬邊界含三玩家，跨幅置中
  待 pad 支援後實測（同 B）。
- Stage 2+ 無 scene image 時 bg_mode≠1，視窗不滑；
  HUD 擠壓與 F020 跳過照常（同 B）。F020 若在其他畫面
  作黑色填充，跳過後露出背景——目前僅 warning 觀察到。
- lo SDRAM 只剩 404 B、rom..OKI gap 268 B：後續功能
  需先騰空間（HUD pattern cache 等 A/B 建議皆受此限）。
- warning 仍在 f133–150 快速閃過約 0.3 秒（C 取捨）；
  boot card f58–132 不變。PAL、pad TH 同 M11/M12 清單。

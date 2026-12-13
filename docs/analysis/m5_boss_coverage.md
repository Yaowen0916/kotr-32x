# Knights of the Round 32X — Milestone 5 子任務 C：各關 Boss 覆蓋

日期：2026-12-12。私人研究、非商業；只使用 的 `knights.zip`
（SHA-1 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，未修改、未散布）。
圖形/聲音計畫見 `analysis/m5_gfx_sound_plan.md`。

## 方法與狀態操控標示

- **不是自然遊玩**：全部 run 為 3P + god mode（energy/lives/
  invincibility/timer 每 30 幀回寫）+ max level（level 15）+
  stage byte（`0xFFA4C4`）寫入直達該關，皆 Lua 狀態操控。
  移動/攻擊為正常 ioport field pulse（未用 `emu.keypost`），
  bot 為 M4 圖案（Stage 3 用 m5 bot v2：少後退、攻擊每 6 幀、
  全幅垂直掃描；v2 在 Stage 2 校準未比 M4 bot 快，
  過關 frame 19003 vs 18864）。
- **Boss 段 trace 用 savestate 傳送**：先無 trace probe
  （video none，約 430–1175% 速度）打完整關，記錄 Boss 出現與
  過關 frame；重跑同一 probe（確定性，過關 frame 完全重現）
  在 Boss 前存 savestate；traced run 載入 savestate 後只跑
  Boss 段（約 75–110 遊戲秒）。理由：全關 trace 每關
  220–590 遊戲秒，trace 速度單跑 30.6%、3 平行約 13%/條，
  全關 6 條估計 >1 小時 wall + 每條 1–3 GB raw；
  段 trace 每條 raw 約 0.7–0.9 GB。
  代價：**每關中段（M4 已覆蓋的前約 15 秒 gameplay 之後、
  Boss 段之前）的 PC 未被本子任務 trace**，見未證明事項。
- MAME 0.264 由 apt cache .deb 還原（含補裝
  `libxkbcommon-x11-0` 等 Qt 依賴，否則 debugger Qt plugin
  無法啟動）；VM 重啟後 `/usr/games/mame` 消失是已知問題。
  平行 soft-video run 曾整批卡住（9 分鐘無 Lua log），
  改 `KOTR_VIDEO=none` 後正常，snapshot 不受影響。
- Raw trace parse 後刪除（逐條記錄於下表），保留
  `work/m5_*_{exec_pcs,hot,disp,stats}.txt`、log、snapshot。
- 工具：`mame/m5_coverage.lua`（M4 driver + bot v2 +
  savestate save/load + RAM dump）、`mame/m5_probe.sh`、
  `mame/m5_segment_trace.sh`、`mame/m5_trace.sh`（全關版，未用）、
  `mame/m5_analyze.py`。

## Probe 結果（無 trace，Boss 到達/過關證據）

Gameplay 約 frame 1761 開始（stage byte 寫入後）。

| Stage | Bot | Boss（snapshot 血條） | Boss 首見 snapshot frame | 過關 frame（stage byte 變化） | 備註 |
|---|---|---|---|---|---|
| 1 | M4（M4 里程碑） | Scorn | 6600（M4） | 未打完（M4） | 本子任務未重跑 |
| 2 | M4 | **Braford** | 16800 | 18864（1→2） | snapshot `m5_probe_s2_360/frame0028.png` 血條、`frame0030.png` STAGE 2 CLEAR |
| 3 | v2 | **Arlon** | 28200 | 30175（2→3） | M4 bot 360s、v2 480s 都未過關；900s probe 過關，之後連 Stage 4 也打通（39001） |
| 4 | M4 | **Phantom** | 10800 | 12369（3→4） | 最短的一關 |
| 5 | M4 | **Balbars** | 18000 | 19855（4→5） | |
| 6 | M4 | **Muramasa** | 26400 | 27861（5→6） | 360s 未過關，900s 過關 |
| 7 | M4 | **Garibaldi** | 32400 | 34223（6→0，結局） | `frame0056.png` FINAL STAGE CLEAR，之後結局/attract 循環 |

即：**Stage 2–7 Boss 全部到達並打通**（狀態操控輔助下）。
每關中途還有中 Boss/精英（如 Stage 7 的 Phantom、巨人像；
Stage 6 的 Mad Tiger），snapshot 在各 `mame/snapshots/m5_probe_*/`。

## Boss 段 trace 結果

全部 rc=0、parse rc=0。Traced lines 為 loop-condensed 計數，
不是真實執行次數；unique PCs 是確實執行集合。
「增量」依 Stage 2→7 順序併入 M4 merged 後的新增。
段尾包含下一關開頭（Stage 7 段含結局開頭），增量不全是 Boss 本身。

| 段 | Savestate frame | 段長(遊戲秒) | Traced | Unique PCs | New vs M4 | 增量 | Stub 命中（M4 剩餘 54） | 段內過關證據 | Raw（parse 後刪除） |
|---|---|---|---|---|---|---|---|---|---|
| Stage 2 Braford | 15000 | 85 | 28,368,927 | 13,443 | 3,352 | 3,352 | `0127fe 0175ac` | stage 1→2 @段frame3540；STAGE 3 地圖 snapshot | 716 MB 已刪 |
| Stage 3 Arlon（bot v2） | 26400 | 83 | 28,747,133 | 11,894 | 2,396 | 1,871 | `0115be 0127fe 0175ac` | stage 2→3 @3374；STAGE 3 CLEAR / ARLON snapshot | 725 MB 已刪 |
| Stage 4 Phantom | 8400 | 109 | 36,090,026 | 14,703 | 5,256 | 4,299 | `0127fe 0175ac` | stage 3→4 @5058；PHANTOM 血條 snapshot | 912 MB 已刪 |
| Stage 5 Balbars | 16200 | 82 | 27,471,230 | 10,904 | 3,098 | 2,151 | `005072 01be5c` | STAGE 5 CLEAR / BALBARS snapshot @4800（stage byte 段結束前未變） | 694 MB 已刪 |
| Stage 6 Muramasa | 24600 | 75 | 26,871,987 | 12,260 | 2,536 | 1,286 | `0127fe 0175ac` | stage 5→6 @3103；MURAMASA 血條 snapshot | 677 MB 已刪 |
| Stage 7 Garibaldi | 30600 | 95 | 30,744,768 | 12,184 | 4,868 | 3,037 | `0115be 0127fe 012dd2 0175ac 017ba8 01be5c 02ee22` | stage 6→0 @3624；FINAL STAGE CLEAR snapshot | 778 MB 已刪 |

Trace 速度：單跑 30.6%（Stage 4），3 平行 12.8–13.5%/條，
2 平行 18.1–18.5%/條。

### 冷 dispatch 全部命中

M4 三個冷 dispatch 與 handler 在本子任務全部執行過
（merge 後 hot count）：

- `021242` count=16（Stage 2、6 段）、handler `02126c` count=45
- `02b0d2` count=1（Stage 2 段）、handler `02b0e2` count=17
- `0471c6` count=2（Stage 7 段）、handler `0471da` count=2

即 M4 判定的「尚未觸發的狀態機分支」在 Boss/過關流程中觸發，
三組跳表邊界與 handler 保留的正確性得到執行證據。

## Merge

`mame/merge_many.py work/m5_merged work/merged_m4 work/m5_s2_boss
work/m5_s3_boss work/m5_s4_boss work/m5_s5_boss work/m5_s6_boss
work/m5_s7_boss`（未覆蓋 `merged_m4`，未重跑轉譯器）：

- **Merged unique PCs：35,270**（M4 19,274，**+15,996**）
- Hot PCs 35,270；dispatch PCs 9,895（M4 5,274）
- M2 goto stub 已證實 **40/86**（M4 32/86；本子任務新證實
  M4 剩餘 54 中的 8 個：`005072 0115be 0127fe 012dd2 0175ac
  017ba8 01be5c 02ee22`），剩 **46** 個未證實
  （清單在 `work/m5_merged_diff.txt` 尾）
- 產物：`work/m5_merged_{exec_pcs,hot,disp,diff}.txt`、
  每段 `work/m5_s{2..7}_boss_{exec_pcs,hot,disp,stats}.txt`

## 未證明事項

- 每關中段 PC 覆蓋（見方法）：Boss 段 + M4 前段之間有缺口，
  中段敵人/物件/事件 code 可能仍有未執行 PC 與 stub。
  全關 trace 或中段 savestate 段 trace 可補，成本見上。
- Stage 1 Boss Scorn 未在本子任務打通（M4 已有到達證據）。
- 結局完整流程：Stage 7 段 trace 含 FINAL STAGE CLEAR 後
  約 20 秒，完整結局/排名未證明。
- scroll/進度 RAM 位址未確認：RAM dump
  （`mame/m5_ram_s3|s6|s7/`，每 600 幀 32 KB）單調 word
  候選有 411–524 個（分數/EP 等計數器混雜），未逐一驗證，
  不宣稱找到進度位址；savestate 路線已繞過此需求。
- 1P/2P、不同角色組合的 Boss 行為未覆蓋（3P 三人同時在場）。

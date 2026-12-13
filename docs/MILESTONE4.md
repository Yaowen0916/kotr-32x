# Knights of the Round 32X — Milestone 4

日期：2026-12-12。私人研究、非商業；只使用 提供的 `~/workspace/user/files/knights.zip`，未散布 ROM／遊戲資產／成品，未修改 `knights.zip` 或 `~/workspace/rusty-port/WoF_32X/`（WoF_32X `git status` 乾淨；knights.zip SHA-1 結束時仍為 `06fa095f6098ea1cc3976c4da96d1d2453366b99`）。

## 結論先行

- **OVERLAP 清零**：single-file 與 split 兩種模式都輸出 `OVERLAP 0`，且 `gcc -DHOST -fsyntax-only` 0 errors（single 1 檔、split 18 檔全過）。
- **重要更正**：Milestone 3 把 5 個 OVERLAP 位址全判為跳表資料誤解碼，邊界分析證明其中 3 個是真 handler code。正確清理是把 handler 之前的表標為資料、保留 handler，而不是刪掉 5 個位址（詳見下）。
- **覆蓋大幅擴展**：8 條正式 loop-condensed trace（3P 自然推進到 Stage 1 Boss、Stage 2–7、2P、continue→GAME OVER→ranking），merged unique PCs 由 M3 的 15,935 增至 **19,274**（+3,339）；68 個 M3 剩餘 stub 中新證實 **14 個**，剩 54 個。
- **冷 dispatch 仍未命中**：`0x21242`、`0x2b0d2`、`0x471c6` 與三個 handler 起點在全部 M4 trace 中都沒有執行。它們屬於尚未觸發的狀態機分支，不是資料誤判。
- 未開始圖形、聲音或 SH-2 runtime 整合。

## 1. OVERLAP cleanup（與 M3 結論的更正）

M3 的 5 個 OVERLAP：`0x2126c`、`0x2b0e2`、`0x2b0e4`、`0x2b0e6`、`0x471da`。逐一檢查 dispatch 前後的位元組後，實際結構是「跳表在前、handler code 緊接在後」：

| Dispatch | 資料表 | Handler（真 code） |
|---|---|---|
| `0x21242` | `0x21246–0x21265` 32-byte 狀態表（值只有 0/2/4）+ `0x21266–0x2126b` 三個 word offset，目標 `0x2126c/0x212c0/0x212d8` | `0x2126c: bsr $214d8` |
| `0x2b0d2` | `0x2b0d6–0x2b0e1` 六個 word offset | `0x2b0e2: move.w #$90,D1; jsr $479e.w` |
| `0x471c6` | `0x471ca–0x471d9` 八個 word offset（狀態值 0/2/…/14） | `0x471da: move.w #$80,D1; jsr $479e.w` |

`0x2b0e4`、`0x2b0e6` 是 handler 指令的內部 byte，不是獨立指令。誤解碼的成因是 extra-seed discovery 把表起點 `0x21246`、`0x2b0d6`、`0x471ca` 當成 code seed。

### 改了哪些檔案

- `tools/bogus.txt`：支援註解、單一位址與 inclusive range。內容為原 `40e8a` 加三段表範圍 `21246-2126b`、`2b0d6-2b0e1`、`471ca-471d9`，註解記錄邊界與 handler 起點。
- `tools/x68w_kotr.py`：載入 data ranges，並在 extra-seed discovery、`force_decode`、`trial`、`discover_safe`、pointer-table scan 與 final purge 全面強制執行。單 byte 條目只禁止該 decode 起點（保留內含 `0x40e8a` 的真指令 `0x40e86`）；多 byte range 禁止指令在表內開始或跨入表。若已執行 PC 落在宣告的資料範圍內，轉譯直接以 boundary-conflict 錯誤停止，不會默默刪掉已執行 code。永遠印出 `OVERLAP N`（含 0）。另新增 `RGAP` 環境變數（split region 的 gap 切分門檻，預設 `0x400` 不變）。
- `mame/rerun_translator.sh`：修 RMIN 問題並自適應。M4 exec set 變大後，單靠提高 RMIN 有 262 regions 的地板（hot 指令把 cold 區切碎 + gap 切分），所以改為 (RMIN, RGAP) 配對依序嘗試 `(700,1024) → (1100,4096) → (2600,16384) → (8000,65536)`，驗證 rc、regions < 256、`run.c` 存在、兩模式 OVERLAP 0、gcc 結果。最終以 `RMIN=2600 RGAP=16384` 成功（239 regions）。
- M3 產物先備份到 `work/m3_backup/`（30 檔、約 14 MB，`prog_exec.c` SHA-1 與 M3 原檔一致 `54d264f5…`）；cleanup-only 產物備份在 `work/m4_cleanup_backup/`。

### Cleanup-only 驗證（用 M3 merged 資料重跑）

- OVERLAP 0（兩模式）。Single：54,624 insns / 16,395 labels / 14,674 dispatch（M3 為 54,599 / 16,383 / 14,665；淨 +25，因為保留 handler 並發現跳表目標，超過移除的誤解碼）。
- Split：RMIN=700、253 regions、18 個 C 檔，gcc 全過。
- PC 差異：新增 45（`work/m4_cleanup_added_pcs.txt`）、移除 20 個表 byte 誤解碼（`work/m4_cleanup_removed_pcs.txt`）；三個 handler 起點保留為 code。

## 2. Expanded gameplay coverage

### 方法

- 沿用 M3 證明的 ioport field API pulse，未用 `emu.keypost`。新工具：`mame/coverage_m4.lua`（1P/2P/3P、god mode、max level、stage byte 寫入、death draining、state log、snapshots）、`mame/run_coverage.sh`（Xvfb、隔離 runtime/display 供平行 trace）、`mame/merge_many.py`、`mame/analyze_m4.py`。
- 角色由機台 slot 固定：**P1 Lancelot、P2 Arthur、P3 Perceval**，start 流程沒有游標選角；「不同角色」以加入不同 player slot 覆蓋（3P trace 三人同時在場，snapshot 可見）。
- RAM 位址（公開 MAME cheat 資料，並以 state log/snapshot 驗證）：stage byte `0xFFA4C4`（zero-based）、timer `0xFFE7DA`、continues `0xFFE84D`；player stride `0x120`，P1 energy `0xFFABA5`、lives `0xFFAC76`、invincibility `0xFFAC7A`、level `0xFFAC4E`。
- **狀態操控標示**：stage byte 寫入、god mode（energy/lives/invincibility/timer 持續回寫）、max level（level 15）、death draining（energy/lives/invincibility 歸零）都是 Lua 狀態操控，不是正常遊玩。移動/攻擊輸入本身是正常 ioport pulse。`m4_3p_natural120` 沒有 stage 寫入，是自然推進（但仍有 god/maxlevel 輔助）。
- 全部正式 trace 為 loop-condensed（無 `noloop`）：traced lines 與 hot/disp counts 不是真實執行次數，unique PCs 則是確實執行過的集合。Merge 時 hot/disp 以記錄值相加，僅供 hot-region 權重參考。

### 校準（正式 trace 前）

- Warning screen frame 300、player-select frame 600；`START_FRAME=360 / SELECT_FRAME=900 / GAME_FRAME=2100` 時 gameplay 約 frame 1800–2100 建立。
- Select 期間寫 `KOTR_STAGE=6` 正確以 Stage 7 開局；god/maxlevel 回寫值正確。
- 3P god/maxlevel bot 自然打完 Stage 1 進 Stage 2（maxlevel frame 8190、無 maxlevel frame 8463），stage byte 與 snapshot 驗證。
- Death draining 產生 continue 畫面、continue/player-select、再次死亡與 GAME OVER（120 秒校準 run frame 6900 前可見）。
- Stage 7 45 秒校準 trace（`test_loop45`）找到 772 個新 PC、命中 8 個 stub；正式 Stage 7 trace 取代它，校準 trace 未併入 merge。

### 正式 trace（8 條，全部 rc=0、parse rc=0）

| Run | 秒數 | 設定 | Unique PCs | New vs M3 | 增量* | Stub 命中 | 實際到達證據 |
|---|---|---|---|---|---|---|---|
| `m4_3p_natural120` | 120 | 3P god/maxlevel，自然推進 | 11,932 | 1,170 | 1,170 | 12 | stage byte 全程 0；frame 6600 snapshot 為 Stage 1 Boss **Scorn**（Boss 血條），未打完 Stage 1 |
| `m4_stage3_45` | 45 | 3P，stage=2 | 9,491 | 1,793 | 1,045 | 8 | stage byte 2 保持至結束，frame 2400 三人 energy=80/lives=3/level=15 |
| `m4_stage4_45` | 45 | 3P，stage=3 | 8,376 | 813 | 162 | 9 | stage byte 3；額外命中 stub `05dcda` |
| `m4_stage5_45` | 45 | 3P，stage=4 | 7,806 | 767 | 122 | 8 | stage byte 4 |
| `m4_stage6_45` | 45 | 3P，stage=5 | 6,253 | 638 | 0 | 8 | stage byte 5；新 PC 全被前幾條涵蓋 |
| `m4_stage7_45` | 45 | 3P，stage=6 | 7,593 | 772 | 44 | 8 | stage byte 6；snapshot 為 Stage 7 場景（三人、酒桶、寶箱） |
| `m4_2p_stage2_60` | 60 | 2P，stage=1 | 6,050 | 524 | 53 | 4 | stage byte 1；snapshot 只有 Lancelot+Arthur，P3 全程 0 |
| `m4_gameover105` | 105 | 1P death draining | 6,212 | 750 | 743 | 1（`00f73c`） | continues=1；snapshot 依序 continue 畫面 → **GAME OVER** → ranking 表 |

\* 增量依上表順序併入 M3 merged 後的新增 unique PCs。Traced lines（condensed）：36,784,492 / 12,316,676 / 12,118,232 / 12,011,975 / 11,826,603 / 12,168,183 / 16,461,160 / 26,483,265。Raw trace 大小合計約 3.74 GB（單條 316–977 MB）；MAME average speed 10.5–15%（平行競爭）、gameover105 單跑 37.36%。

Stage 3–7 每條只有約 15 秒 gameplay（45 秒含開機/select/intro），只證明進入該關並進行戰鬥，**未證明到達各關 Boss**；唯一有 Boss 證據的是自然推進的 Stage 1 Scorn。Stage 2 由 2P trace 覆蓋（stage 寫入），Stage 1→2 自然過關只在無 trace 的校準 run 證明。

### Stub 與冷 dispatch

- 68 個 M3 剩餘 stub 中新證實 **14 個**：`00f73c 011370 0115d0 0115d8 01164c 013964 013a60 01602a 01604a 016192 0162f6 01631e 01bfd4 05dcda`。連同 M3 的 18 個，M2 的 86 個 goto stub 已證實 32 個，剩 54 個（清單在 `work/merged_m4_diff.txt`）。
- 冷 dispatch `0x21242`、`0x2b0d2`、`0x471c6` 及 handler `0x2126c`、`0x2b0e2`、`0x471da`：**全部未執行**。這些狀態機分支需要特定敵人/事件狀態，現有 bot 輸入與 stage 寫入都沒觸發；handler code 已正確保留在轉譯中，dispatch 入口也存在，缺的只是執行證據。

## 3. Merge 與轉譯結果

Merge 輸入：M3 `work/merged` + 上表 8 條，輸出 `work/merged_m4_{exec_pcs,hot,disp,diff}.txt`。

- Merged unique PCs：**19,274**（M3 15,935，+3,339）；hot PCs 19,274；dispatch PCs 5,274。
- Single-file：**54,500 insns / 16,594 labels / 15,006 dispatch，OVERLAP 0**，gcc 0 errors。相對 M3（54,599 / 16,383 / 14,665）：insns −99、labels +211、dispatch +341。Insns 不增反減是 discovery heuristic 的非單調性：exec set 變大後 extra-seed/pointer-table 發現的推測 code 變少（`discover_safe` 拒絕的 seed 變多），但已執行 PC 全部保留、dispatch 入口增加——覆蓋品質以 exec PCs 與 dispatch 為準。
- Split：`RMIN=2600 RGAP=16384`，**239 regions**、16 個 region 檔、18 個 C 檔總計、14,536 entries、16,660 labels、hot region 1 個 / hot insns 4,146，OVERLAP 0，18 檔 gcc 全過。Log：`work/m4_rerun_translator_final.log`。
- 與 baseline（M1）PC 差異：baseline 53,992、exec 版 54,500、新 3,570、移除 3,062。

## 4. 失敗嘗試與環境問題

- 服務重啟殺掉第一批平行 MAME trace，partial trace 不作數、全部重跑；重啟後 `/usr/games/mame` 消失，以 apt cache 的 .deb 用 `dpkg -i` 還原 MAME 0.264。
- 平行 3 條 trace + 其他工作造成 CPU 競爭（average speed 10–15%），正式 trace 由 180/90 秒縮短為 120/45/60/105 秒；`m4_3p_natural120` 因此只到 Stage 1 Boss、未自然進 Stage 2。
- 第一版 game-over trace（90 秒）只到 continue 畫面，未到 GAME OVER；改早 death/continue 時序（`KOTR_DIE_FRAME=1500`、`KOTR_CONTINUE_FRAME=2700`）後 105 秒版完整覆蓋 continue→GAME OVER→ranking。90 秒版 parsed 資料保留但未併入 merge（被 105 秒版取代）。
- Split regions 地板 262：提高 RMIN 到 8000 仍 ≥256，原因是 hot 指令切碎 cold 區與 gap 切分；新增 `RGAP` 並以 (RMIN, RGAP) 配對自適應解決。

## 5. 產物檔案

- 報告：`MILESTONE4.md`（本檔）。
- 工具：`tools/bogus.txt`、`tools/x68w_kotr.py`、`mame/coverage_m4.lua`、`mame/run_coverage.sh`、`mame/merge_many.py`、`mame/analyze_m4.py`、`mame/rerun_translator.sh`。
- 資料：`work/merged_m4_{exec_pcs,hot,disp,diff}.txt`、每條 trace 的 `work/m4_*_{exec_pcs,hot,disp,stats}.txt`、`work/m2_goto_stubs.txt`、`work/m3_remaining_stubs.txt`、`work/m4_cleanup_{added,removed}_pcs.txt`。
- 轉譯產物：`work/prog_exec.c`、`work/gen_exec/`（18 個 C 檔 + regions.txt）、`work/run_exec.log`、`work/run_exec_split.log`、`work/m4_rerun_translator_final.log`。
- State/MAME log 與 snapshots：`mame/m4_*.log`、`mame/snapshots/m4_*/`（含 Scorn Boss、Stage 7、2P、GAME OVER、ranking 證據）。
- 備份：`work/m3_backup/`、`work/m4_cleanup_backup/`。
- **Raw trace 已刪除**：8 條正式 trace、校準 `test_loop45`、被取代的 `m4_gameover90` 與重啟 partial 合計約 4.6 GB，在 parse/merge/轉譯驗證完成後刪除；parsed exec/hot/disp、stats、state log 與 snapshots 全部保留，可重現 merge 與轉譯。M2/M3 的舊 raw trace 未動。

## 6. 下一步（未在本 milestone 開始）

1. 冷 dispatch 三分支的觸發條件分析（哪種敵人/狀態會走到 `0x21242` 等），或以 breakpoint/watchpoint 針對性覆蓋；剩餘 54 個 stub 同理分批處理。
2. 各關 Boss 覆蓋：延長 stage trace 或用更強 bot/狀態操控直達 Boss，取得 Boss code 執行證據。
3. 聲音路線決策（YM2151→YM2612 卡帶內合成 vs CD 音軌）、圖形 `gfx.bin` 與 `meta/bg`、`meta/use`（7 關）、runtime/boot、真實 `IDLE_PC`、host harness、SH-2 交叉編譯。
4. 4 個 scaled-index 指令的語意確認（真 68000 忽略 scale bits，轉譯器目前乘上 scale），進 runtime 前須對照 MAME 行為驗證。

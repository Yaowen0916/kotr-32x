# Knights of the Round 32X — Milestone 5

日期：2026-12-12。私人研究、非商業；只使用 提供的 `~/workspace/user/files/knights.zip`，未散布 ROM／遊戲資產／成品，未修改 `knights.zip`（SHA-1 結束時仍為 `06fa095f6098ea1cc3976c4da96d1d2453366b99`）或 `~/workspace/rusty-port/WoF_32X/`（git 乾淨）。

聲音路線已由 於 2026-12-12 13:14 拍板：**純 32X 卡帶內聲音（YM2151→YM2612 即時合成 + OKI6295 樣本 PCM），不走 Mega-CD CD 音軌、不用 Tower of Power。**

## 結論先行

- **Host harness 跑通**：轉譯碼在 host 從 reset vector 跑完 boot + 約 88 秒 attract（5,270 frames），執行 PC 集合與 MAME attract **99.92% 重合**。唯一卡點是未解碼 stub `0xF972`（見 §1）。
- **真 IDLE_PC = `0xDC8`**，不是先前候選的 `0xDA8`。`0xDA8–0xDC4` 是協作式排程器掃描，`0xDC8` 才是全掃無就緒的 spin 點。
- **Scaled-index 已修正**：實際 9 處（更正 M1「4 處」），全是資料誤解碼、無一在已執行路徑；轉譯器已改為忽略 scale bits，diff 恰好 9 行，OVERLAP 0、gcc 0 errors。
- **三個冷 dispatch 全部取得執行證據**：狀態操控命中（599/599/601 次），且 Boss 段 trace 中自然命中（count 16/1/2）。它們是 type1/type5/type14 敵人的 think 分支。
- **Stage 2–7 Boss 全部到達並打通**（3P god/maxlevel + stage 寫入 + savestate 傳送，非自然遊玩；輸入為 ioport pulse）。Merged unique PCs **19,274 → 35,270（+15,996）**；stub 已證實 40/86，剩 46 個。
- **轉譯重跑**（M5 merged）：single **57,673 insns / 17,988 labels / 16,732 dispatch，OVERLAP 0**；split 92 regions、18 C 檔、gcc 全過（HOTMIN 需提高，見 §5）。
- **gfx.bin 組裝順序已證明**，與 MAME `:gfx` region dump byte-identical。圖形/聲音只做查證與計畫，未大規模實作。

## 1. Host harness 與 boot 證據

檔案在 `harness/`（`INTERFACE.md` 為主文件，含 runtime 介面盤點、I/O map、IDLE 分析與 run 證據；`harness.c`、`Makefile`、`compare_pcs.py`、run log 與 PC 清單）。

- Build/run：`cd harness && make && ./harness --frames 5400 --pcs-out pcs.txt ../work/prg.bin`（split gen_exec + clang -O0 約 16 秒；gcc 對 single-file 巨型函數 >3 分鐘未完成。Single 與 split 產出 byte-identical PC 順序與 insn 數）。
- Runtime 介面：必須提供 `Cpu C`、`cpu_bad`、`host_rb/rw/rl/wb/ww/wl`、`host_wram/WRP`（必須與 page 0xFF 同一 backing）、`dlog`；`-DTRACE` 的 `tr_hook` 是 harness 控制槓桿。關鍵限制：`cpu_run` 只在入口檢查 `C.irq`，harness 用 TRACE hook + longjmp 在 idle 點跳出。
- I/O stub（5,270 frames 動態證據）：讀 ROM/`80`/`90`/`92`/`FF`、寫 `80/90/92/FF`，**unmapped 0 次**；page `91` 從未被碰。ROM/WRAM/gfx RAM（900000–92FFFF）為真 backing。Stub 明標：輸入全放開、DIP 讀 FF、sound latch 只記錄（2,645/8 次寫入）、CPS-B 乘法推測 stub（`800142 = reg146 × reg144`，demo 戰鬥以此跑了 1,388 次 word read）。無 F1/EEPROM/QSound 存取。
- Boot 里程碑：`5FE` reset → `624` init → RAM tests → `7A6` A5=FFFF8000 → `B06/B1C` SR=2000 → `D9E/DA8/DCA/E12` 排程器 → `F4A` main task → 首個 idle（2,249,265 insns、612 unique PCs）。Unique PCs：818@f60、1,106@f600、6,021@f2400、10,162@f3600、**10,864@f5270**。
- MAME 對照：harness 10,864 unique 中 **10,855（99.92%）在 attract（10,856）內**，attract 唯一未達 `0x7810`；**10,861（99.97%）在 merged M4（19,274）內**。第一分歧 `0x23AC`（sound-command gate 分支差異），連同互斥 sound table 路徑共 9 個 attract 外 PC，其餘 15.76M insns 無分歧。
- Coin/start（`--coin 900 --start 960`）：有效，unique 1,726→2,425、stage byte 08→00，之後穩定停在選角等待（未提供方向/按鈕 stub）。
- **卡點 `cpu_bad 0x00F972` @frame 5270**：stub label，bytes 為真 code（`moveq #$62,D2; …`），`bsr $101DA`（0xF96E）的 return address 因無 trace 執行過而未解碼。未繞過；修法是 translator 加 seed/rediscovery。在此之前 harness 證明的是 boot + 約 88 秒 attract，不是無限 attract loop。圖形正確性未驗（只驗 PC/狀態推進）；host 通過不等於 32X 實機。

## 2. IDLE_PC 結論

`0xDA8–0xDC4` 是協作式排程器掃描（16 tasks，表 `$FF804C` stride 0x10，state≥4 就緒）：`D9E` 清 VBlank 旗標 `$FF814C`，`DA8` SR=2600 測旗標與 task 就緒（→`DCA` dispatch），`DBC` SR=2000 是掃描中唯一 IRQ 窗口，**`DC8 bra D9E` 是全掃無就緒的 spin 點**。IRQ2 handler `B24` 做輸入/CPS 暫存器/sound queue/task timer，`C24` 設旗標。

- **真 idle = `0xDC8`，無條件 return 即可**；`0xDA8` 每掃描觸發 16+ 次，不適合當 idle 點。
- Runtime 契約：boot `cpu_run()` 無 IRQ 跑到 idle；之後每 frame `C.irq=2; cpu_run()` 到 idle。DC8 處 IPL=0，下次 IRQ 必被接受。
- Resume 陷阱（實跑發現）：resume 必須是 `0xD9E`；resume DC8 會在 rte 後立刻再觸發 idle、排程器永不再掃。Translator 的 R_ resume label 天然避開，設 IDLE_PC=0xDC8 時須保留。
- Caveat：IRQ 落在 DBC–DC8 窗口時，該 frame 新就緒 task 延一 host frame，僅 pacing、無狀態損壞。

## 3. Scaled-index 語意

完整報告：`analysis/M5B_SCALED_COLD_DISPATCH.md`。

- M4 產物有 **9 處** scaled-index 解碼（更正 M1「4 處」；歷史數量 single 12 → m2 11 → M4 9），**無一在 M4 已執行 PC 集**，逐一查證全是 jump/word table 資料誤解碼：`004E7A/004E82/004E8A`（*4）、`022CCA`（*8）、`027D1C`（*4）、`03C204`（*4）、`053998`（*8）、`0586A0`（*8）、`05FF80`（*2）。
- 語意：真 68000 忽略 brief extension scale bits（68020+ 功能），CPS-1/MAME 以 scale=1 執行。已改 `tools/x68w_kotr.py` `parse_ea` 兩處移除乘法（備份在 `analysis/m5b_backup/`）。
- 回歸：single/split 皆 OVERLAP 0、insns/labels/dispatch 不變、gcc 0 errors；前後 diff（`analysis/m5b_prog_exec_diff.txt`）**恰好 9 行**，僅移除 EA 乘法。未用 bogus.txt 刪誤解碼——鄰近 table 誤解碼尚存，屬另一件事。

## 4. 冷 dispatch 觸發條件與 Boss 覆蓋

### 冷 dispatch（靜態 + 執行證據）

共用：物件池 FFB37C/16 slots/stride 0xC0，type +0x0F，routine 表 0xF1FA；`0x32FE`=RNG byte；`0x3F94`=找玩家並轉向；**`0x479E`=同 3F94 但不轉向**；**`0x214D8`=type1 動畫/script setter**。

- **`0x21242`（type1 think）**：type1 敵人有出現，只是 think 狀態 `($3)=2` 從未進入（計時器從未歸零）。索引=RNG&0x0F + `($C)`<<4 查 byte 表，D1∈{0,2,4}。狀態操控命中 **599 次**，三 handler 306/150/150。
- **`0x2B0D2`（type5 think）**：type5 只由冷 type9 生成、無 stage spawn，routine 全冷。狀態操控命中 **599 次**。表後 handler `2B0E2` 非表目標。
- **`0x471C6`（type14 think）**：type14 spawn caller 全在後段 script/boss 區，init 有 scroll≥0x710 出場 gate。狀態操控命中 **601 次**。表後 handler `471DA` 非表目標。
- 觸發方式明示狀態操控（`analysis/m5b_cold.lua` 分 phase 跑、物件生成進空 slot、每幀強制 think 狀態/計時器/位置 + god refresh；breakpoint log 證據在 `analysis/m5b_*.log`），非自然遊玩。
- **Boss 段 trace 中三者自然命中**：`021242` count 16（Stage 2/6 段）、`02b0d2` count 1（Stage 2 段）、`0471c6` count 2（Stage 7 段），三 handler 亦全執行——M4 跳表邊界判定得到執行證據。
- 54 個 M4 stub 無一在 type1/5/14 區間（`analysis/m5b_stub_audit.txt`），觸發冷 dispatch 不會直接解 stub。

### Boss 覆蓋（狀態操控：3P god/maxlevel + stage byte 寫入 + savestate 傳送；輸入 ioport pulse）

方法：無 trace probe 打完整關記錄 Boss/過關 frame → 確定性重跑在 Boss 前存 savestate → 只 trace Boss 段（75–109 遊戲秒）。代價是每關中段 PC 未 trace。完整文件：`analysis/m5_boss_coverage.md`。

| Stage | Boss | Probe 過關 frame | 段 trace unique / new vs M4 / 增量 | Stub 命中 |
|---|---|---|---|---|
| 2 | Braford | 18864 | 13,443 / 3,352 / 3,352 | `0127fe 0175ac` |
| 3 | Arlon | 30175 | 11,894 / 2,396 / 1,871 | `0115be 0127fe 0175ac` |
| 4 | Phantom | 12369 | 14,703 / 5,256 / 4,299 | `0127fe 0175ac` |
| 5 | Balbars | 19855 | 10,904 / 3,098 / 2,151 | `005072 01be5c` |
| 6 | Muramasa | 27861 | 12,260 / 2,536 / 1,286 | `0127fe 0175ac` |
| 7 | Garibaldi | 34223（結局） | 12,184 / 4,868 / 3,037 | 7 個（見文件） |

證據含 STAGE CLEAR / Boss 血條 snapshot 與 stage byte 轉換；段尾含下一關開頭，增量不全是 Boss 本身。Raw trace 6 條共約 4.5 GB，parse 後全數刪除（逐條記錄在文件）。

Merge（`work/m5_merged_{exec_pcs,hot,disp,diff}.txt`，未覆蓋 merged_m4）：**merged unique PCs 35,270（M4 19,274，+15,996）**；dispatch PCs 9,895（M4 5,274）；stub 已證實 40/86（新證實 8 個：`005072 0115be 0127fe 012dd2 0175ac 017ba8 01be5c 02ee22`），剩 **46 個**。

## 5. 轉譯重跑（M5 merged）

Coordinator 以 M5 merged 資料重跑（M4 產物備份在 `work/m5_backup/`）：

- Single：**57,673 insns / 17,988 labels / 16,732 dispatch，OVERLAP 0**，gcc `-DHOST -fsyntax-only` 0 errors。相對 M4（54,500 / 16,594 / 15,006）：insns +3,173、labels +1,394、dispatch +1,726。
- Split：HOTMIN=1000 時 regions 地板 **388**（RMIN/RGAP 加大無效——cold region 在每個 hot 指令處切分，M5 condensed hot counts 膨脹使 hot 集合過大）。改 **HOTMIN=50000**（hot insns 1,215）+ RMIN=2600 RGAP=16384 → **92 regions、18 C 檔、57,673 / 18,012 / 16,732，OVERLAP 0，gcc 全過**。Log：`work/m5_rerun_translator.log`、`work/m5_split_try2.log`。`rerun_translator.sh` 尚未內建 HOTMIN 自適應，下次重跑須手動帶 HOTMIN 或先修腳本。

## 6. 圖形與聲音查證（純卡帶定案）

完整文件：`analysis/m5_gfx_sound_plan.md`；腳本 `analysis/m5_gfx_order.py`、`analysis/m5_sound_enum.py`；聲音指令 CSV 在 `work/m5_sound_cmds.csv`。

### 圖形

- **gfx.bin 順序已證明**：base0 `[5m,7m,1m,3m]`、base 0x200000 `[6m,8m,2m,4m]` word 交錯（同 WoF/DW rom.py 公式），組裝影像 SHA-1 `177ff315…` 與 MAME `:gfx` region dump **byte-identical**。天真順序 1–8 是錯的。未保留 gfx.bin 本體，腳本可重現。
- WoF 規模：`meta/bg` 11 檔 673KB、`meta/use` 23 檔 2.5MB；**產生 .wfpx 的 tilerec.py 與 use 擷取工具不在 WoF repo**，kotr 須新寫。估計：CPS-B RAM 識別 1 milestone、use 擷取工具 0.5–1、bg 擷取+量化工具 1–2 + 每關 QA、mkgfx 移植 0.5、HUD 重排 0.5–1。風險：場景切分數未知（WoF 8 關→13 scene）、動態 tile/視差、palette 量化、1MB/scene 是否足夠未知。

### 聲音（CD 路線已排除，僅此一句）

實測（枚舉指令 0x00–0xFF，WAV 量測）：

- 音樂指令 0x00–0x1E 共 **30 首**（0x15 無聲），全 8 聲道 + OKI 鼓組 phrase 1–11；26 首持續、4 首短 jingle。8 聲道全重度使用，成對齊奏型態明顯，沒有可無痛丟棄的聲道——8→6 需丟一對齊奏/立體聲、動態竊取、或 SFX 預留聲道（變 8→5）三選一，**需 聽感決策**。
- SFX 0x20–0x74：70 個 OKI-only、9 個 YM 合成（聲道不固定）、5 個 OKI 循環音。OKI 共 **78 phrase、238,793 bytes** ADPCM，卡帶原樣存 239KB。
- Z80 程式 64KB（使用約 34KB，驅動 version 4.25）。路線 A 離線錄暫存器串流→MD Z80 重播（音樂寫入約 1,000–1,250 次/秒，串流體積估計 30 首 1–3MB，未實作量測）vs 路線 B 原驅動移植 MD Z80 + 轉換層（無先例、風險最高）。建議先做 A 路線 1 首原型量測體積/聽感。OKI PCM 路徑：32X PWM 混音 vs YM2612 DAC（單聲道、與音樂第 6 聲道衝突）；音樂鼓組同步是關鍵。
- 工作量估計：指令對應確認 0.5、A 原型 1、A 全曲目 1–2、B 路線 2–4、OKI PCM 1、YM SFX 0.5 milestone。

## 7. 產物檔案

- 報告：`MILESTONE5.md`（本檔）。
- Harness：`harness/INTERFACE.md`、`harness/harness.c`、`harness/Makefile`、`harness/compare_pcs.py`、run log/PC 清單。
- 分析：`analysis/M5B_SCALED_COLD_DISPATCH.md`、`analysis/m5_boss_coverage.md`、`analysis/m5_gfx_sound_plan.md`、`analysis/m5b_cold.lua`、`analysis/m5_gfx_order.py`、`analysis/m5_sound_enum.py` 等。
- 資料：`work/m5_merged_{exec_pcs,hot,disp,diff}.txt`、`work/m5_s{2..7}_boss_*`、`work/m5_sound_cmds.csv`、`work/prog_exec.c`、`work/gen_exec/`（18 C 檔 + regions.txt）、`work/m5_rerun_translator.log`、`work/m5_split_try2.log`。
- MAME：`mame/m5_coverage.lua`、`mame/m5_probe.sh`、`mame/m5_segment_trace.sh`、`mame/m5_analyze.py`、log/snapshot 在 `mame/m5_*.log`、`mame/snapshots/m5_*/`。
- 備份：`work/m5_backup/`（M4 prog_exec.c + gen_exec）、`analysis/m5b_backup/`（修正前轉譯器與 prog_exec.c）。
- Raw trace 已刪除：Boss 段 6 條約 4.5 GB，parse/merge 後刪除；parsed 資料、state log、snapshots 保留。

## 8. 未驗證事項與下一步

未驗證：harness 無限 attract loop（卡 `0xF972` stub）；圖形正確性與 32X 實機；每關中段 PC（M4 前段與 Boss 段之間缺口）；Stage 1 Scorn 打通（M4 有到達證據）；完整結局/排名；1P/2P Boss 行為；剩 46 個 stub；kotr 場景切分與每 scene tile 量；30 首音樂用途對應/loop 長度；聲音串流體積未實測；8→6 聲道取捨待 聽感決策。

下一步建議（未在本 milestone 開始）：

1. 修 `0xF972` seed/rediscovery，讓 harness 跑過 attract loop 並延伸到 gameplay 輸入 stub（方向/按鈕），作為 SH-2 runtime 的 host 對照基準。
2. 圖形：CPS-B RAM 識別 + use/bg 擷取工具（kotr 須新寫），先一關原型。
3. 聲音：A 路線 1 首原型量測串流體積/聽感，8→6 取捨請 試聽決策。
4. SH-2 交叉編譯與 runtime 整合（IDLE_PC=0xDC8、resume 0xD9E 契約已定）。
5. `rerun_translator.sh` 內建 HOTMIN 自適應。

# M5-B: scaled-index 語意 + 冷 dispatch 觸發條件

日期 2026-12-12。私人研究。knights.zip SHA-1 前後皆
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，未改 WoF_32X，未寫 MILESTONE5.md。
MAME 0.264 以 apt cache .deb 還原（dpkg 因 libqt5gui5t64/libqt5widgets5t64
相依未 configure，但 binary 可跑；需 `QT_QPA_PLATFORM=offscreen`）。

## 1. Scaled-index：9 處（更正 M1 的「4 處」），全是資料誤解碼，已修正語意

現行 M4 產物 `work/prog_exec.c`（split `work/gen_exec/*.c` 相同）有 **9 處**
scaled-index 解碼，**無一在 M4 merged 已執行 PC 集（19,274）內**，逐一查證
全是 jump/word table 資料被誤解碼：

| PC | 解碼 | scale | 誤解碼證據 |
|---|---|---:|---|
| 004E7A | sub.b ($40,A0,A1.w*4),D2 | 4 | word 表 4E74–4E93（9400,9410,9420…），真函式入口 4E94（已執行） |
| 004E82 | sub.w ($4,A0,A1.w*4),D2 | 4 | 同上 |
| 004E8A | sub.b ($44,A4,A1.w*4),D2 | 4 | 同上 |
| 022CCA | ori.l #$6700000A,(-$48,A4,D4.l*8) | 8 | byte 表 22CA0–22CBF 後接 handler 22CC0；extension word 是 4EB8（jsr opcode） |
| 027D1C | bset D1,(-$7C,A2,D0.w*4) | 4 | dispatch 表 27D0A–27D1F 最後兩項；handler 27D20 |
| 03C204 | bset D0,($28,A0,D5.w*4) | 4 | 表 3C200–3C205 最後一項 + handler opcode 5428 |
| 053998 | bchg D0,(-$48,A0,D4.l*8) | 8 | 表 53990–53995；跨 handler 的 bsr 位移與 jsr opcode |
| 0586A0 | ori.l #$6600000A,(-$48,A1,D4.l*8) | 8 | dispatch 表 5868C–5869D；handler 5869E |
| 05FF80 | btst D0,(A2,D0.w*2) | 2 | dispatch 表 5FF80–5FF99；handler 5FF9A |

歷史數量：`prog_single.c` 12 處、`prog_exec_m2.c` 11 處、M4 產物 9 處；
M1 的「4 處」已過時。

語意結論：真 68000 brief extension word 的 scale bits 10–9 被忽略
（scale 是 68020+ 功能）；Musashi 反組譯會印 scale，但 CPS-1 68000/MAME
以 scale=1 執行。轉譯器舊碼乘上 scale，若這些 PC 真被 dispatch 到，
有效位址會與實機不同。已做最小修正：`tools/x68w_kotr.py` `parse_ea`
兩處（An-indexed、PC-indexed）移除乘法並加註解。未用 bogus.txt 刪這些
誤解碼（鄰近 table 誤解碼尚存，定義完整表範圍是另一件事）。

備份：`analysis/m5b_backup/`（x68w_kotr.py.pre_scaled_fix SHA-1
eb4ed9e3…、prog_exec.c.pre_scaled_fix f5e8a2b6…、修正前 run logs、
split hash 清單、scaled lines）。

回歸（`mame/rerun_translator.sh work/merged_m4_exec_pcs.txt
work/merged_m4_hot.txt work/merged_m4_disp.txt`，log
`analysis/m5b_rerun_translator.log`，rc=0）：

- single：OVERLAP 0，54,500 insns / 16,594 labels / 15,006 dispatch（不變）
- split：RMIN=700→294 regions、1100→262 皆 ≥256 被拒，
  RMIN=2600 RGAP=16384 → OVERLAP 0，239 regions，16 region files
  （共 18 個 C 檔），14,536 entries，54,500 insns / 16,660 labels /
  15,006 dispatch（不變）
- gcc -DHOST -fsyntax-only：single errors=0；split 18 檔全 OK
- `diff` 修正前後 prog_exec.c（`analysis/m5b_prog_exec_diff.txt`）：
  **恰好 9 行**，僅移除 EA 乘法，其餘 byte-identical；
  split 產物 9 處亦確認無乘法。

## 2. 物件系統（共用背景）

- 物件池 0xFFB37C，16 slots，stride 0xC0；type byte +0x0F；
  routine 表 0xF1FA 以 type*4 索引。
- Dispatcher 0xF19A（($7C)!=0）/ 0xF1CA（($7C)==0），皆要求 ($0)!=0。
- 玩家 P1 0xFFAB9C（P2/P3 stride 0x120），X +0x10，Y/lane +0x18。
- 0x32FE：RNG/table byte 來源（遞增 ($9D6,A5) 索引 byte 表），三個
  冷決策的隨機成分。
- 0x3F94：找範圍內玩家並轉向面對（|dy|<8、|dx|<D1），成功設 A6、
  ($A0)=目標指標、($A7)=玩家索引。
- 0x479E：同 3F94 但**不轉向**；M4 從未執行，6 個 caller 全冷
  （2B0E6、2B16A、36D38、36DA8、471DE、47278）。
- 0x214D8：type1 動畫/script setter；($28,A0)==0x22 則 return，
  否則 A4=0x21A66 tail-call 0x3910。M4 從未執行。

## 3. 冷 dispatch 0x21242（type 1 think 決策）

- 呼叫鏈：type1 routine 206A8（M4 已執行）→ ($2)=2 → 20810 →
  ($2D)=0 時以 ($3) dispatch（表 208A2）→ ($3)=2 → think 20D10（冷）。
  Type1 本身在 M4 有出現（spawn 路徑 6046 已執行，variant ($C)=0/1/2），
  只是 ($3)=2 think 狀態從未進入：唯一已執行入口是 ($3)=0x0A handler
  2139C 的計時器 ($B2) 歸零→($3)=2，但 213A4/20D54 冷，計時器在
  trace 內從未歸零（敵人被 god/max-level bot 快速擊殺或 trace 結束，
  未證實是哪個）。
- 路徑：20D10 計時器 ($B1) 歸零 → 20D54 算 dx/dy；|dx|≥0x90 直接
  跳 handler 2126C（繞過 dispatch）；|dy|≥0x18（不同 lane）→ 21208
  呼叫 3F94（D1=0x50，|dy|<8 才成功）失敗後落入 RNG 決策。
- 索引來源：32FE & 0x0F，加上 ($C,A0)<<4 選 byte 表 21246 的列
  （表共 32 bytes，兩列；($C)=2 的 spawn helper 存在，但 offset 32
  會進 word 表，不主張第三列有效）。結果 D1 ∈ {0,2,4}，
  `21242: jmp ($22,PC,D1.w)`，word 表 21266。
- 目標：0→2126C（bsr 214D8、動畫指標 0x9AC52、($B1)=7、3ED0、
  角度調整）；2→212C0（($B2)=0x32、($3)=0x0A、script 21B74）；
  4→212D8（動畫指標、跳 2117C）。三者 M4 皆冷。

## 4. 冷 dispatch 0x2B0D2（type 5 think 決策）

- 身分：type5 routine 2AB24，M4 從未執行；約 2A000–2D000 區間
  1,322 個 code PC 執行數 0。Type5 只由冷 type9 routine 生成
  （spawn loop 3CAC0 ← 3C412，一次至多 5 隻，($C)=4..0），
  無直接 stage spawn helper；M4 中 parent type9 未出現/未到 spawn。
- 狀態流：2AB24 → ($5C)=1 走 2DC10，否則 ($2) dispatch（表 2AB44）：
  0→2AB4C init（HP 0xC8、($A8)=0、($A9)=2）→ 2AE70（($3)=0）→
  ($3)=2；2→2ACF4 主更新 → ($3) dispatch（表 2AE54）→ ($3)=2 →
  think 2AEB4。
- 路徑：think 計時器 ($2E) 歸零 → 2AF66 近距檢查（目標 ($E,A6)=3、
  ($28,A6)=0x13、470E 畫面外檢查皆可 divert）→ 2B05C：
  dx+0x50 ≥ 0xA1（約 dx≥0x51 或 dx<-0x50）→ 2B0A6 冷決策入口；
  否則 sibling RNG 決策 2B068/2B094。
- 索引來源：32FE & 0x1F，加上 ($A8,A0)<<5（init 設 0）選列；
  byte 表基底 2C426（目標 ($5C,A6)=0）或 2C526（≠0），每表三列
  32 bytes。結果 D1 ∈ {0,2,4,6,8,10}，`2B0D2: jmp ($2,PC,D1.w)`，
  word 表 2B0D6。
- 目標：0→2B446（($3)=0x0E）；2→2B4FA（($3)=0x10）；
  4→2B504（($3)=0x12）；6→2B294、8→2B2AE（動畫 0x9AC52 +
  460E 動作設定）；10→2B318（($3)=4、script 2C5EE）。全冷。
- 表後 fallthrough handler 2B0E2（move.w #$90,D1; jsr 479E）**不是**
  表目標，由 2AFDE/2B024 直接跳入；479E 找到玩家則動作設定，
  否則另一 RNG 決策 2B0FE。

## 5. 冷 dispatch 0x471C6（type 14 think 決策）

- 身分：type14 routine 4696A，M4 從未執行；約 46000–49000 區間
  860 個 code PC 執行數 0。Spawn helper 4342 的 5 個 caller
  （5B31C、5B466、5BB74、5BDDA、5BF4A）全冷，屬後段
  stage/script/boss 區，M4 短 trace 未到。
- 狀態流：4696A → ($5C)=1 走 4B676，否則 ($2) dispatch（表 4698A）：
  0→46992 init（HP 0xF0、($A8)=1、($A9)=3）→ 46F68（($3)=0，
  有 scroll ≥0x710 的出場 gate）→ think；2→46DC0 → ($3) dispatch
  （表 46F46）→ ($3)=2 → think 46FB8。
- 路徑：think 計時器 ($2E) 歸零 → 4706C 近距檢查（|dx|>0x80 或
  |dy|>0x18 divert 4725E；dx 近距 divert；dy lane 偏移大直接跳
  handler 471DA）→ 47126：dx+0x58 ≥ 0xA9（約 dx≥0x51 或 dx<-0x58，
  且 |dx|≤0x80）→ 471A6 冷決策入口；否則 sibling RNG 47136/47176。
- 索引來源：32FE & 0x1F，加上 ($A8,A0)<<5（init 設 1，第二列）；
  byte 表 48EC4 三列 32 bytes。結果 D1 ∈ {0,2,4,6,8,10,12,14}，
  `471C6: jmp ($2,PC,D1.w)`，word 表 471CA。
- 目標：0→474E4（($3)=8）；2→474F4（($3)=0x0A）；4→47514（($3)=0x0C）；
  6→47524（($3)=0x0E）；8→4770A（動畫 0x9AD52）；10→475E0（($3)=0x16）；
  12→4772E（動畫 0x9AB52）；14→47464。全冷。
- 表後 handler 471DA（move.w #$80,D1; jsr 479E）同樣非表目標，
  由 470CC/47112 直接跳入。

## 6. MAME 觸發證據（狀態操控，明示）

驅動：`analysis/m5b_cold.lua`（KOTR_PHASE=1/2/3 分開跑）+
`analysis/m5b_bps.cmd`（bpset + logerror，MAME `-log` 寫 error.log；
printf 不會出現在 stdout）。輸入僅 coin/start/confirm ioport pulses，
之後玩家靜止。**狀態操控**：god refresh；每 phase 將物件生成進空
pool slot（清 0xC0 bytes 後設 ($0)=3、type、位置、面向、目標 P1），
init 跑完後每幀強制 think 狀態/計時器/位置/HP：

- Phase1 type1：($2)=($3)=2、($B1)=($B0)=1、HP 0x50、
  物件 X=玩家 X、Y=玩家 Y−0x20（dy=0x20）、清 FFECD4/FFECD5。
- Phase2 type5：($3)=2、($2E)=1、HP 0xC8、X=玩家 X−0x70（dx=0x70）、Y 同 lane。
- Phase3 type14：($3)=2（繞 scroll gate）、($2E)=1、($BA)=0、
  HP 0xF0、dx=0x70、dy=0。

結果（breakpoint 命中數，log 見 m5b_error_phase{1,2,3}.log 與
m5b_phase{1,2,3}.log）：

| Phase | 冷 dispatch | 命中 | 其他 |
|---|---|---:|---|
| 1 | 21242 | **599** | handler 2126C×306、212C0×150、212D8×150；type1 entry×894 |
| 2 | 2B0D2 | **599** | type5 entry×890 |
| 3 | 471C6 | **601** | type14 entry×886 |

三個冷 dispatch 與 type1 三個 handler 皆取得執行證據；這是
**狀態操控下的執行**，非自然遊玩路徑。未用 raw trace，無 trace 檔需刪。

觀察（未深究）：三 phase 合併同一次跑時，phase1 後物件更新全停
（type5 只 init 一次、type14 從未 init，原因不明）；分開跑皆正常。
另外 ($A8) 會隨時間遞增（0→1→2），非 init 後恆定。

## 7. 54 個 stub 與冷 dispatch 的關係：無直接關係

`analysis/m5b_stub_audit.py` / `.txt`：54 個 stub（work/merged_m4_diff.txt）
無一落在 type1/type5/type14 routine 區間內。粗分：無 type routine/
type0 之前 36、type25-ish/stage-script 區 7、type0 區 6、type21/6 區 3、
type4 區 2。Stub PC 是 branch target 以 `goto dispatch` 呈現，
未必是現行 prog_exec.c 的指令起點。最接近冷區者：01F9D0（距 21242
0x1872）、028DC2/028E58（距 2B0D2 約 0x2310/0x227A）。
觸發三個冷 dispatch 不會直接解掉任何 stub（但生成 type5/14 會執行
許多其他冷 PC，若日後收 coverage 可併入）。

## 8. 檔案清單（analysis/）

- M5B_SCALED_COLD_DISPATCH.md（本檔）
- m5b_scaled_audit.py、m5b_stub_audit.py、m5b_stub_audit.txt
- m5b_cold.lua、m5b_bps.cmd
- m5b_phase{1,2,3}.log、m5b_error_phase{1,2,3}.log、m5b_mame_p{1,2,3}.log
- m5b_rerun_translator.log、m5b_prog_exec_diff.txt
- m5b_backup/（修正前轉譯器、prog_exec.c、run logs、split hash、scaled lines）
- m5b_runtime/、m5b_snaps/（MAME 隔離目錄）；m5b_cold.log /
  m5b_mame_stdout*.log 為早期合併跑紀錄

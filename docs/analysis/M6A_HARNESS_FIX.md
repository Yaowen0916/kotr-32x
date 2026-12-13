# Knights of the Round 32X — Milestone 6 子任務 A：harness 卡點修復

日期：2026-12-12。私人研究、非商業；只使用 的 `knights.zip`
（SHA-1 結束時仍為 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，未修改），
未修改 `WoF_32X/`（git 乾淨），未碰圖形／聲音子任務檔案
（`analysis/m6_gfx*`、`m6_sound*`、`work/m6gfx*`、`work/m6snd*`）。
Host harness 通過不等於 32X 實機；圖形正確性未驗（只驗 PC／狀態推進）。

## 結論先行

- **卡點已修，harness 跑滿 40,000 frames 無 `cpu_bad`**（M5 卡在 frame 5270
  的 `0xF972`）。116,346,026 insns、unique PCs 14,671、unmapped I/O 0 次。
- 修法不是單點 seed，而是 translator 新增 **successor rediscovery**：
  executed 指令的全部靜態後繼（branch/call target、條件 fall-through、
  word jump-table entry）＋有守門的 jsr/bsr return address，一律經
  `discover_safe` 解碼。過程中 harness 依序撞出同類卡點
  `0x1B5AC`（frame 5510）、`0xFCAA`（6398）、`0x3A38E`（7945），
  每一類都以泛化規則修掉，而非逐點加 seed，之後一路跑到 40,000。
- **Attract loop 已證明週期性**：unique PCs 在 frame ~13,140 後 plateau
  在 14,671 直到 40,000（26,860 frames 無新 PC）；stage byte
  （`$FFA4C4`）以約 12,510 frames 為週期循環
  （stage 01 出現於 sample frame 6840／19380／31860，stage 02 於
  10680／23220／35700），即 plateau 區間涵蓋 2 個以上完整 loop。
- **PC 重合率不退步**：新 harness 前 10,864 個 first-visit PC 與 M5
  `pcs_5400_split.txt` **byte-identical**，對 MAME attract 99.92%
  （10,855/10,864）、對 M5 merged 99.97%（10,861/10,864），與 M5 相同。
  40,000 frames 全程對 merged 92.88%（13,627/14,671）；merged 外的
  1,044 個 PC 是 trace 窗口外的新覆蓋（attract demo 後段＋successor
  區塊），不是分歧——第一分歧仍是 M5 已知的 `0x23AC` sound gate。
- **Translator**：single 62,810 insns／19,352 labels／17,821 dispatch，
  OVERLAP 0（M5：57,673／17,988／16,732；+5,137／+1,364／+1,089）。
  Split 175 regions／18 C 檔／19,410 labels，OVERLAP 0。
  gcc 與 clang 皆 0 errors（見 §3）。
- **`rerun_translator.sh` 已內建 HOTMIN 自適應**，一鍵重跑成功，
  自動選出 HOTMIN=10000（regions 175），不再需要手動帶 HOTMIN=50000。

## 1. 根因與修法選擇

### 根因：force_decode 只加單指令，靜態後繼從未被 seed

Translator 的解碼來源有三：extra seeds 的 `discover()`（跟 fall-through
與 branch target）、executed PCs 的 `force_decode()`（**只加該指令本身**）、
pointer/jump-table 的 `discover_safe()`。因此一條 executed 指令的靜態
後繼——return address、未被 trace 走過的 branch target、永遠 taken 的
條件 branch 的 fall-through、未被選中的 jump-table entry——只要沒有
discovery chain 經過，就停留在未解碼 stub，runtime 一到就 `cpu_bad`。
M5 的 `0xF972`（`bsr $101DA` @`0xF96E` 的 return address）只是第一個
被 attract 走到的例子。

全程式盤點（M5 產物）：jsr/bsr return address 未解碼者只有 **4 個**
（`0xBE92`、`0xBF7E`、`0xC0D2`、`0xF972`）；executed 指令的 branch
target 未解碼 221 個、條件 fall-through 未解碼 381 個。逐點加 seed
（例如只加 `0xF972` 到 `extra_seeds_all2.txt`）只能修第一個，
harness 實跑證明後面還有同類卡點排隊。

### 修法：successor rediscovery（`tools/x68w_kotr.py`）

在 jump-table pass 之後新增 successor pass，與 jump-table pass 交替
迭代（successor 區塊可含新 jump table，jump-table 區塊可含新 return
address），直到無新增：

1. **Executed 後繼**：對每條 executed 指令，收集未解碼的
   bra/bcc/dbcc target、條件 fall-through、jsr/jmp 絕對 target、
   以及 word jump-table entry（與 `scan_jtabs` 相同 pattern：
   `move.w (d,PC,Dn.w),Dn; jmp (d2,PC,Dn.w)` 與 A-register 變體；
   entry walk 以第一個 forward target 為界）。這些地址由真指令編碼
   或是 not-taken 路徑，依構造是 code，經 `discover_safe` 解碼
   （整組 reachable set 查 overlap／data range／illegal，任一不過
   整個 seed 拒絕）。
2. **Return address（唯一歧義類）**：call 到 non-returning routine
   後面可以是 data——`0xBE8E jsr $E96`（trap #1，kill task）之後的
   `0xBE92` 是 byte table `0d 0e 0f 05 10 11 12 13`，盲目 seed 會
   解出 plausible 垃圾並併入 `0xBE9A`。因此 return address 只在
   fall-through chain 乾淨解碼並在併入已知 code **之前**到達
   無條件 terminator（bra/jmp/rts/rte）時才接受。結果：接受
   `0xBF7E`（`bra $BF76` loop）、`0xC0D2`（`rts`）、`0xF972`
   （25-insn 區塊以 `rts` @`0xF9E6` 結尾），拒絕 `0xBE92`。
   合法但只是 fall-through 併入已知 code 的 return 區塊會被拒絕、
   留下可見的 `cpu_bad` stub——fail-safe，永不靜默解垃圾。
3. **投機誤解碼讓位**：seed 被 `discover_safe` 拒絕時，若 trial walk
   乾淨、且阻擋者只是與 reachable set 重疊的非 executed 投機解碼
   （典型：`jmp ($2,PC,D1.w)` 後的 jump-table bytes 被解成
   `ori.*`/`btst`/`bchg` 串，如 `0x11D0A` 後擋住真 code `0x11D18`），
   則 purge 那些投機解碼再重試——與 `force_decode` 對 executed PC
   的既有原則一致（executed 後繼 > 投機解碼；executed 解碼永不 purge，
   有 executed 重疊即放棄該 seed）。本輪共 purge 29 處（見 log；
   新增 5,166 insns − purge 29 = 淨 +5,137，與 §2 一致）。
4. **Jump-table entry walk 不因 table bytes 被誤解碼而截斷**：
   `scan_jtabs` 的 linear `trial()` 會在第一個不能線性解到
   terminator/merge 的 entry 處截斷整表（`0xFCAA`，表 `0xFBE4`
   entry 1）；且 table bytes 被誤解碼成 code 時 walk 一開始就 break
   （`0x3A38E`，表 `0x3A1C4`，26 張 executed 表有此情形）。
   Successor 版 walk 只停在 executed PC／data range，target 落在
   表內部視為 overrun 停止；表尾垃圾 entry 由 `discover_safe` 拒絕
   （最終 17 個垃圾 entry 被拒，如 `0x2B8C0` 的 `dc.w $FFD0` 串，
   屬正確 fail-safe）。

附帶等價加速：`discover_safe` 原本對每個 seed 重算全 code 的
`interior()`（translator 熱點）；改為算一次＋接受 seed 時增量更新，
語意相同——驗證：加速前後 single `prog_exec.c` byte-identical
（SHA-1 `60ebaaef…`），single translator 約 10 秒。

### 迭代證據（harness 逐類撞牆、逐類泛化）

| 階段 | harness 停止點 | 類別 | 泛化修法 |
|---|---|---|---|
| M5 | frame 5270 `0xF972` | return address | return-address rediscovery（terminator 守門） |
| +return | frame 5510 `0x1B5AC` | branch target（`bne` @`0x1B552`） | executed 後繼（target＋條件 fall-through） |
| +successor | frame 6398 `0xFCAA` | jump-table entry（表 `0xFBE4`） | executed jmp 的表 entry seeding |
| +jtab | frame 7945 `0x3A38E` | 表 bytes 被誤解碼（表 `0x3A1C4`） | entry walk 不因投機解碼截斷 |
| 最終 | **40,000 frames 無 cpu_bad** | — | — |

## 2. Translator 重跑結果

輸入：M5 merged（`work/m5_merged_{exec_pcs,hot,disp}.txt`，35,270 exec PCs）。

| | M5 | M6A | 變化 |
|---|---|---|---|
| single insns | 57,673 | **62,810** | +5,137 |
| single labels | 17,988 | **19,352** | +1,364 |
| single dispatch | 16,732 | **17,821** | +1,089 |
| single OVERLAP | 0 | **0** | — |
| split regions | 92（HOTMIN=50000 手動） | **175**（HOTMIN=10000 自適應） | hot insns 1,215→2,613 |
| split labels | 18,012 | **19,410** | +1,398 |
| split OVERLAP | 0 | **0** | — |

Successor pass 明細（single log `work/m6a_single_succ4.log`）：
首輪 663 個 missing exec successors＋4 個 return address（接受 3、
拒絕 `0xBE92`），`discover_safe` 解出 3,968 insns；purge 投機重疊後
再解 66 insns；交替 jump-table pass 再解 911+221 insns。最終仍缺：
17 個表尾垃圾 jtab entry（正確拒絕）＋`0xBE92`（正確拒絕）；
executed 指令的 branch target 與條件 fall-through **全部**已解碼。

編譯檢查（0 errors）：

- gcc `-DHOST -fsyntax-only` single：rc 0、errors 0（`rerun_translator.sh` 內建）。
- gcc `-DHOST -fsyntax-only` split 18 檔：全部 OK（同上）。
- clang `-DHOST -fsyntax-only` single：rc 0、0 errors、0 warnings。
- clang `-O0 -DHOST -DTRACE` split harness build：rc 0、0 errors
  （194 warnings，皆 unused `bad:` label 等既有警告）。

## 3. HOTMIN 自適應（`mame/rerun_translator.sh`）

原本 RMIN/RGAP 階梯在 M5 merged＋HOTMIN=1000 時 regions 地板 388，
永遠到不了 <256，必須手動帶 HOTMIN=50000。現在：

- HOTMIN 階梯：起始值（參數或 `$HOTMIN`，預設 1000，永不下修）
  → 3000 → 10000 → 30000 → 50000 → 100000 → 300000 → 1000000；
  每個 HOTMIN 內含 RMIN/RGAP 階梯 2600:16384 → 8000:65536 → 20000:262144。
- Regions 地板偵測：提高 RMIN 不再降低 regions 時立即升級 HOTMIN，
  不浪費 split 重跑。
- 選取原則：最小 HOTMIN（最多 hot coverage）優先，其次最小 RMIN；
  regions 必須 <256（u8 index，即 ≤255）。

一鍵驗證：`bash mame/rerun_translator.sh work/m5_merged_exec_pcs.txt
work/m5_merged_hot.txt work/m5_merged_disp.txt`（不帶 HOTMIN）成功，
log `work/m6a_rerun_translator_final.log`，耗時 2 分 19 秒）：
HOTMIN=1000 地板 403、3000 地板 278、**10000 成功 regions=175**（hot insns 2,613，
比 M5 手動 HOTMIN=50000 的 1,215 多一倍 hot coverage）；
OVERLAP 0、gcc single/split syntax 全過。已知參數時可帶 `10000` 跳過搜尋。

## 4. Harness 40,000 frames 證據

Build：`cd harness && make CC=clang`（split gen_exec）。
Run：`./harness --frames 40000 --wall 300 --pcs-out pcs_m6a_40000.txt ../work/prg.bin`
（log `harness/run_m6a_40000.log`，PC 清單 `harness/pcs_m6a_40000.txt`）。

```
BOOT stop=1 frame_insns=2249265 unique_pcs=612 resume_pc=000D9E
SUMMARY frames_run=40000 stops idle=40001 bad=0 budget=0 wall=0
  insns=116346026 unique_pcs=14671 idle_hits=40001 irq_handler=40000 wall_s=5.28
unmapped_count=0
```

- Boot 與 M5 相同（2,249,265 insns、612 unique PCs、idle `0xDC8`／resume `0xD9E`）。
- Unique PCs：10,864 @frame 5270（M5 停止點）→ 14,671 @~13,140 → plateau 至 40,000。
- Stage byte 週期約 12,510 frames（60-frame sample 粒度）；
  snd189（音樂指令 latch）寫入累計 61 次並持續增加，attract 持續推進非死鎖。
- I/O：unmapped 0；sound latch 只記錄、CPS-B 乘法推測 stub 等既有
  stub 不變（見 `harness/INTERFACE.md` §2，未在本子任務更動 harness 本體）。

PC 重合（`harness/compare_pcs.py`）：

| 對照 | 範圍 | inside | 比率 |
|---|---|---|---|
| MAME attract（10,856） | 前 10,864 PC（=M5 窗口） | 10,855 | **99.92%** |
| M5 merged（35,270） | 前 10,864 PC | 10,861 | **99.97%** |
| M5 merged（35,270） | 40,000 frames 全程 14,671 | 13,627 | 92.88% |
| MAME attract（10,856） | 40,000 frames 全程 | 10,855 | 73.99%（窗口外新覆蓋，非分歧） |

## 5. 產物與未驗證事項

產物：

- `tools/x68w_kotr.py`（successor rediscovery＋`discover_safe` 加速；
  修改前備份 `analysis/m6a_backup/x68w_kotr.py.pre_m6a`）。
- `mame/rerun_translator.sh`（HOTMIN 自適應；備份同目錄）。
- `work/prog_exec.c`、`work/gen_exec/`（18 C 檔，175 regions）、
  `work/code_pcs_exec.txt`（腳本更新）、`work/m6a_*.log`。
- `harness/run_m6a_40000.log`、`harness/pcs_m6a_40000.txt`、
  `harness/build_m6a_clang.log`。
- 本報告 `analysis/M6A_HARNESS_FIX.md`。

未驗證／保留：

- 17 個被拒 jtab entry 與 `0xBE92` 若真被 runtime 走到仍會 `cpu_bad`；
  目前證據顯示皆為表尾垃圾／data（illegal opcode、ori 串），
  且 40,000 frames attract 未走到。Gameplay 路徑（coin/start 後）
  未在本子任務驗證，方向／按鈕 stub 仍缺。
- Successor 解碼新增 5,137 insns 未逐一人工審核；信任基礎是
  executed 來源＋`discover_safe` 整組檢查＋OVERLAP 0＋harness
  40,000 frames 行為（prefix 與 M5 byte-identical、loop 週期穩定）。
  投機解碼 purge 共約 29 處，被 purge 者若其實是真 code，
  走到時會以 `cpu_bad` 可見失敗，不會靜默錯跑。
- 圖形正確性、聲音、SH-2 runtime、32X 實機皆未驗（其他子任務／後續 milestone）。
- `rerun_translator.sh` 一鍵耗時 2 分 19 秒（7 次 split 搜尋＋
  gcc syntax checks）；translator 本體 single/split 各約 10–13 秒
  （`discover_safe` 加速前同腳本為 16 分 57 秒）。

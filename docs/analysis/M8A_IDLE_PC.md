# KotR 32X Milestone 8 子任務 A — Translator 正式啟用 IDLE_PC + harness 迴歸

日期：2026-12-12。私人研究、非商業、不可散布；只使用 的
`~/workspace/user/files/knights.zip`（結束查核 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，未修改），`WoF_32X/` 唯讀參考
（git 乾淨），未散布 ROM／資產／成品。Host／編譯證據不等於 32X 實機或模擬器執行。

## 結論先行

- **IDLE_PC 已在 translator 正式啟用**：`tools/x68w_kotr.py` 改
  `IDLE_PC = 0xDC8` 並移除 `C.ran` 閘門（M7B 建議的正式修法）。M7 的
  `patch_idle.py` 一行 patch 副本就此退役，不再需要。
- **Translator 重跑數字幾乎不變**：single／split 皆 OVERLAP 0、insns
  62,810 不變；labels 與 dispatch 各 −1（移除舊 `0xFFFFFF` 停用哨兵的
  stub／disp 項，見 §2）。`rerun_translator.sh` 不帶 HOTMIN 自動選出
  HOTMIN=10000、175 regions，與 M6 相同。生成檔中只有 `work/prog_exec.c`
  與 `work/gen_exec/hot.c` 改變，其餘 17 個 split 檔 byte-identical。
- **Harness 40,000 frames 迴歸通過**：boot 無 IRQ 到 idle、之後每幀
  `C.irq=2; cpu_run()` 皆由 `cpu_run()` 本身返回（不再靠 TRACE hook
  longjmp），`idle_returns=40001`（boot＋40,000 幀）、bad／budget／wall
  皆 0、unmapped 0。Unique PCs **14,671 與 M6 集合完全相同**；總 insns
  116,346,025（M6 116,346,026，−1，原因見 §3）；逐幀狀態、I/O 計數、
  CPS shadow 與 M6 log 完全一致。
- **SH-2 編譯新 split 成功**：18 檔 0 errors／0 warnings，text 合計
  **1,302,704 B**（M7 原版 1,302,620，+84；M7 idle-patched 副本
  1,302,584，+120）。增量全在 hot.o；run／cold 逐檔大小與 M7 相同。

## 1. Translator 修改與 idle 語意

修改前備份：`analysis/m8a_backup/x68w_kotr.py.pre_m8a`、
`analysis/m8a_backup/harness.c.pre_m8a`。Translator 只改兩處：

```python
IDLE_PC = 0xDC8  # scheduler full scan, no ready task (bra $d9e)
...
L.append('L_%06X: { C.pc = 0x%X; IDLE_RET; }\nR_%06X:' % (pc, pc, pc))
# 原: 'L_%06X: if (!C.ran) { C.pc = 0x%X; IDLE_RET; }\nR_%06X:'
```

`C.ran` 是 WoF 專屬旗標，kotr 從不寫入；留著閘門只是靠「永遠 0」僥倖
成立（M7B §4），故一併移除，idle return 無條件。

生成碼（single 與 split hot 相同形狀）：

```c
L_000DC8: { C.pc = 0xDC8; IDLE_RET; }
R_000DC8:
  { /* 000DC8 bra     $d9e */ TR(0xDC8); goto L_000D9E; }
```

語意分工（與 M5 契約、M7 patch 的差異在此講清）：

- **Flow entry（`L_`）**：排程器全掃無就緒、由 `0xDC4 dbra` fall-through
  到 `0xDC8` 時，`cpu_run()` 返回且 `C.pc=0xDC8`。此時 IPL=0
  （`0xDBC move #$2000,SR` 之後），下次 entry 的 IRQ2 必被接受。
- **Dispatch entry（`R_`）**：下幀 `C.irq=2; cpu_run()` 在入口做
  `exc(26, 0xDC8)`，IRQ handler `rte` 回 `0xDC8`，dispatch（single 的
  switch case／split hot 的 hash）進 `R_000DC8`，執行原本的 `bra $d9e`
  重掃排程器。Resume 因此**不會**在未掃描的情況下重觸發 idle——這正是
  M5 警告「resume DC8 會立刻再觸發 idle」的解法，靠的是 R_ label 跳過
  idle return，而不是把 `C.pc` 改寫成 `0xD9E`。
- 與 M7 patch 的差異：patch 直接 `C.pc = 0xD9E; return`，跳過 `bra`
  本身；正式版 `C.pc=0xDC8`，resume 時把 `bra $d9e` 真的執行一次。
  兩者狀態等價（handler 設的 VBlank 旗標都在 `0xD9E clr.b` 被清掉後
  重掃），差別只在 `TR(0xDC8)` 的計數時點（§3）與 hot.o 大小（§4）。
  Runtime 骨架（M7 `main.c`）只做 `C.irq=2; cpu_run()`、不檢查 `C.pc`，
  不受影響；M7 `host_idle_test.c` 斷言 `C.pc==0xD9E` 是 patch 語意，
  對正式版不再適用（應為 `0xDC8`），該測試隨 patch 一併退役。
- 邊界：若有動態跳躍經 dispatch 落到 `0xDC8`，走 R_ 執行 `bra` 多掃
  一次，掃完仍無就緒就由 fall-through 的 L_ 返回，不會自旋。程式中
  無任何 `goto L_000DC8`（查核生成碼），DC8 只由 fall-through 與
  dispatch 進入。

## 2. Translator 重跑對照

指令（不帶 HOTMIN，驗證自動選擇；log `work/m8a/rerun_translator.log`，
耗時 3 分 42 秒，含並行負載）：

```sh
bash mame/rerun_translator.sh work/m5_merged_exec_pcs.txt \
  work/m5_merged_hot.txt work/m5_merged_disp.txt
```

| 項目 | M6（final log） | M8A | 變化 |
|---|---:|---:|---|
| single insns | 62,810 | **62,810** | 0 |
| single labels | 19,352 | **19,351** | −1 |
| single dispatch（translator 印出） | 18,117 | **18,116** | −1 |
| split labels | 19,410 | **19,409** | −1 |
| split dispatch（translator 印出） | 18,117 | **18,116** | −1 |
| OVERLAP（single／split） | 0／0 | **0／0** | — |
| HOTMIN（自動） | 10000 | **10000** | 地板 403@1000、278@3000，同 M6 |
| regions／hot insns | 175／2,613 | **175／2,613** | 0 |
| hot hash entries／slots | 975／2048 | **975／2048** | 0 |
| split entries | 17,552 | **17,552** | 0 |
| gcc syntax（single＋split 18 檔） | 0 errors | **0 errors** | — |

−1 的來源：舊 `IDLE_PC=0xFFFFFF` 被 `disp.add(IDLE_PC)` 塞進 dispatch
集合並產生一個 `L_FFFFFF` stub label；改為 `0xDC8` 後，DC8 本來就在
dispatch 集合內（排程器入口），淨減一項。Insns 集合未變。

註：MILESTONE6／M6A 報告文字寫 dispatch 17,821，與其 final log 印出的
18,117 不一致；本表用 log 同口徑對照（18,117→18,116），17,821 的口徑
未在 M6 文件中說明，不在此臆測。

生成檔差異（SHA-1 前後對照，`work/m8a/{pre,post}_m8a_sha1.txt`）：
只有 `work/prog_exec.c` 與 `work/gen_exec/hot.c` 改變（idle 兩行＋
dispatch case 改指 `R_000DC8`／hot hash offset），`run.c` 與
`p00.c`–`p15.c` 共 17 檔 byte-identical。

## 3. Host harness 迴歸（40,000 frames）

Harness 同步改為新契約（`harness/harness.c`）：TRACE hook 在 DC8 只計數
不再 longjmp；`run_once()` 以 `cpu_run()` 正常返回為 idle，並斷言
`C.pc==0xDC8`（否則記 bad）；新增 `idle_returns` 計數。Build：
`make CC=clang`（split，0 errors；177 warnings：175 個既有 unused
`bad:` label、1 個既有 `cpsb_15e`、1 個新增 unused `L_000DC8`——
fall-through 入口本來就無 goto 指向它，屬預期）。

Run：`./harness --frames 40000 --wall 300 --pcs-out pcs_m8a_40000.txt
../work/prg.bin`（log `harness/run_m8a_40000.log`）。

```
BOOT stop=1 frame_insns=2249264 total=2249264 unique_pcs=611 resume_pc=000DC8 ipl=0 s=1
SUMMARY frames_run=40000 stops idle=40001 bad=0 budget=0 wall=0
  insns=116346025 unique_pcs=14671 idle_hits=40000 idle_returns=40001
  da8=640016 d9e=40001 dca_dispatch=249389 irq_handler=40000 wall_s=6.26
unmapped_count=0
```

| 項目 | M6 | M8A | 說明 |
|---|---:|---:|---|
| boot insns／unique | 2,249,265／612 | **2,249,264／611** | −1／−1，見下 |
| boot resume_pc | 000D9E | **000DC8** | 新契約（§1） |
| frames／idle stops | 40,000／40,001 | **40,000／40,001** | boot＋每幀皆 idle 返回 |
| bad／budget／wall | 0／0／0 | **0／0／0** | 無 cpu_bad |
| 總 insns | 116,346,026 | **116,346,025** | −1，見下 |
| unique PCs | 14,671 | **14,671** | **集合完全相同** |
| idle_hits（TR 計數） | 40,001 | **40,000** | 語意改變，見下 |
| da8／d9e／dca／irq_handler | 640016／40001／249389／40000 | **同左** | 逐項相同 |
| unmapped | 0 | **0** | — |

−1 的原因（計數時點，非行為差異）：M6 harness 的 hook 在 `bra $d9e`
執行**前** longjmp，`TR(0xDC8)` 在 boot idle 就計一次；正式版 flow
entry 直接 return 不執行 TR，TR 只在每幀 resume（R_）時計一次。
因此 boot 少 1 insn、boot unique 少 DC8 一個、全程總 insns 少 1，
但 40,000 幀後 PC 集合補齊且與 M6 完全相同。First-visit 順序僅 DC8
位置不同（M6 第 612 個、M8A 第 799 個，即第一次 IRQ handler 之後）；
移除 DC8 後兩份順序逐項相同（`harness/pcs_m{6a,8a}_40000.txt` 對照）。

逐幀狀態對照：FRAME 行（task_states／flag814C／stage／snd181／snd189／
mul）與 IO pages、CPSA／CPSB shadow 行，M8A 與 M6 log 完全一致
（僅 resume／insns／unique 欄位如上表差異）。Attract loop 週期與
plateau 行為不變。

附帶 smoke（非本任務要求，log `work/m8a/run_coin_smoke.log`）：
`--frames 1800 --coin 900 --start 960` 與 M5 coin 測試對照，
unique 2,425 相同、insns 5,384,766（M5 5,384,767，−1 同因）、
stage 08→00、unmapped 0、無 cpu_bad。方向／按鈕 stub 仍缺，選角之後
的 gameplay 未驗。

## 4. SH-2 編譯新 split

腳本 `work/m8a/build_sh2.sh`（旗標與工具鏈同 M7B：Ubuntu gcc-sh-elf
13.2.0＋binutils 2.40，`~/workspace/tools/sh-elf-ubuntu/`；hot/run
`-O2`、cold `-Os -DCOLD`，警告不抑制以便計數）。直接編譯
`work/gen_exec/`，不再經 patch 副本。Log `work/m8a/build_sh2.log`，
sizes `work/m8a/sizes.txt`。

| 檔 | M7 原版 text | M7 idle-patched text | M8A text |
|---|---:|---:|---:|
| hot.o (-O2) | 102,056 | 102,020 | **102,140** |
| run.o (-O2) | 5,884 | 5,884 | **5,884** |
| cold p00–p15 小計 | 1,194,680 | 1,194,680 | **1,194,680** |
| **合計** | **1,302,620** | **1,302,584** | **1,302,704** |

18/18 檔成功，**0 errors／0 warnings**；data 皆 0、bss 僅 run.o 的
1 byte（`ncd`），同 M7。合計 +84（對原版）／+120（對 patched）全在
hot.o：正式版保留 `bra` 本體＋L_/R_ 兩 label 與 return 路徑，patch 版
則以一行 return 取代。SDRAM 預算問題（M7B）因此微幅惡化：hot+run
108,024 B 對預算 77,824 B，超出 30,200 B（M7 超出 30,116 B），
仍待 HOTMIN／region 重調或卡帶執行評估。

本子任務只做編譯，未重做連結：`work/m7sh2/kotr_sh2.elf` 仍是 M7
patched 副本的連結證據；以正式版 hot.o 重連（含 runtime 骨架）留待
後續 milestone。注意 `work/m7sh2/build.sh` 若原樣重跑會對新 gen_exec
再套 patch_idle.py 並因預期行不存在而 assert 失敗，且會覆寫 M7 產物
——不要原樣重跑，應改為直接編譯 gen_exec（如本腳本）。

## 5. 產物

- 修改：`tools/x68w_kotr.py`（IDLE_PC＋移除 C.ran 閘門）、
  `harness/harness.c`（新 idle 契約）、`work/prog_exec.c`、
  `work/gen_exec/`（僅 hot.c 實質改變）。
- 備份：`analysis/m8a_backup/{x68w_kotr.py,harness.c}.pre_m8a`。
- 證據：`work/m8a/rerun_translator.log`、`work/m8a/harness_build.log`、
  `harness/run_m8a_40000.log`、`harness/pcs_m8a_40000.txt`、
  `work/m8a/run_coin_smoke.log`、`work/m8a/build_sh2.{sh,log}`、
  `work/m8a/sizes.txt`、`work/m8a/{pre,post}_m8a_sha1.txt`、
  `work/m8a/obj/`＋`logs/`（SH-2 編譯證據，不散布）。
- 本報告：`analysis/M8A_IDLE_PC.md`。

## 6. 未驗證事項

- SH-2 連結（正式版 hot.o＋runtime 骨架）、32X 實機／模擬器執行、
  MD boot／handshake、mkrom／SSF——皆未在本子任務驗證，不宣稱可跑。
- Gameplay：coin/start smoke 只到選角等待；方向／按鈕輸入 stub、
  每關中段 PC、剩餘 stub 與被拒 jtab entry（M5/M6 既有未驗項）不變。
- 圖形／聲音正確性未驗（harness 只驗 PC 與狀態推進）。
- WoF 精確版工具鏈（gcc 13.5／binutils 2.42）仍未建立完成；本報告
  SH-2 數字為 Ubuntu 13.2／2.40，codegen 不保證與 WoF 版逐位元相同。
- hot code SDRAM 佈局（超出預算 30,200 B）未解，見 §4。
- `harness/INTERFACE.md` 仍描述舊 longjmp idle 方式，未在本子任務更新；
  新契約以本報告 §1／§3 與 harness.c 檔頭註解為準，建議後續同步修訂。

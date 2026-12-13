# KotR 32X Milestone 7B — SH-2 交叉編譯與 runtime 骨架

日期：2026-12-12。16:42 批准繼續。私人研究、非商業、不可散布；只用 的
`knights.zip`（結束查核 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，未修改），
`WoF_32X/` 唯讀參考（git 乾淨，HEAD `a351c29`），未下載 ROM/遊戲資產，
連結產物僅作編譯證據留在 workspace，未製作或散布含資產 ROM/成品。
**未驗證實機/模擬器執行，不宣稱可跑。**

## 結論先行

- **轉譯 split 產物在 SH-2 目標編譯成功**：原版 `work/gen_exec/`（18 檔，175 regions）
  與 idle-patched 副本皆 **0 errors / 0 warnings**。Translated text 總計 **1,302,620 bytes**
  （hot 102,056 + run 5,884 + cold p00–p15 1,194,680）。
- **Runtime 骨架連結成功**：`work/m7sh2/kotr_sh2.elf`（1,317,716 bytes，ELF32 SH big-endian，
  無 undefined symbol），boot→idle、每 frame `C.irq=2; cpu_run()` 契約接上 WoF 對應介面
  （crt0 向量/雙 CPU 啟動、master_vint、page table、slow-path I/O）。
- **Idle 契約在 host 驗證**：translator 目前 `IDLE_PC = 0xFFFFFF`（停用），M7 以一行 patch
  副本啟用 `0xDC8` 無條件 return、resume `0xD9E`；host 測試 boot + 3,600 frames 每幀
  皆以 `C.pc=0xD9E` 返回，unmapped 0、無 cpu_bad。正式修法應回 translator（見 §4）。
- **Hot code 放不進 v0 SDRAM**：hot.o+run.o（-O2）107,940 B > SDRAM hot 預算 77,824 B，
  超出 30,116 B（-Os hot 94,432 B 仍超）。v0 骨架只把 run.o 放 SDRAM，hot.o 與 cold
  一樣從卡帶執行；要塞進 SDRAM 需 HOTMIN/region 重調 + gfx used-range 量測（M8）。
- **工具鏈**：WoF 預編映像 `ghcr.io/ihamana/wof32x-toolchain:gcc13.5-1` 匿名 pull 被拒
  （403 DENIED，見 §1）；先以 Ubuntu `gcc-sh-elf` 13.2.0 + `binutils-sh-elf` 2.40 解壓到
  workspace 完成上述證據；WoF 精確版本（gcc 13.5.0 + binutils 2.42）原始碼建置
  推進到 binutils 階段後因並行負載主動停止，腳本可續跑（§1）。

## 1. 工具鏈查證與取得

WoF 路線（`WoF_32X/README.md`、`Dockerfile`、`docker/toolchain.Dockerfile`、
`docker/toolchain.sh`、`p1/build.sh` 查證）：

- binutils **2.42** + gcc **13.5.0**（C only + libgcc），target `sh-elf`（`--with-cpu=m2`）
  與 `m68k-elf`（`--with-cpu=68000`）；預編映像
  `ghcr.io/ihamana/wof32x-toolchain:gcc13.5-1`，下載不到時本機編譯（約 20–40 分鐘）。
- 編譯旗標（`p1/build.sh`）：`SHC="-m2 -mb -fomit-frame-pointer -ffreestanding -nostdlib -w -I…"`，
  hot/run `-O2`、cold `-Os -DCOLD`，`sh-elf-as --big --isa=sh2`，
  連結 `sh-elf-gcc -m2 -mb -nostdlib -T sh2.ld … -lgcc`。
- Runtime 介面：`p1/gen/rt.h`（kotr `work/rt.h` 與其 byte-identical）、
  `p1/gen/mem_sh2.h`（256-entry page table、WRAM_BASE `0x0601D000`、slow_wb/ww/wl）、
  `p1/sh2/{crt0.s,main.c,layout.h,mars.h,sh2.ld.in}`。

取得過程：

1. GHCR 匿名 token 請求回 **403 `DENIED: requested access to the resource is denied`**
   （`ghcr.io/token?service=ghcr.io&scope=repository:ihamana/wof32x-toolchain:pull`），
   本機亦無 docker/podman。預編映像路線受阻，記錄在此，不假裝成功。
2. 替代（已完成證據）：Ubuntu noble `gcc-sh-elf 13.2.0-3ubuntu1+8ubuntu1` +
   `binutils-sh-elf 2.40+2`，`apt-get download` 後 `dpkg-deb -x` 解壓至
   `~/workspace/tools/sh-elf-ubuntu/root/`（不裝系統路徑，VM 重啟保留）。
   `.deb` SHA-256：gcc `64ea3fca…aadcd8`、binutils `d697628e…381f2`（完整值在建置紀錄）。
   `sh-elf-gcc --version` = 13.2.0，target `sh-elf`、`--with-newlib`；與 WoF 差異為
   gcc 13.2 vs 13.5、binutils 2.40 vs 2.42，codegen 不保證與 WoF 發佈版逐位元相同
   （kotr 無發佈版可對，影響僅在最佳化細節）。
3. WoF 精確版本原始碼建置：`~/workspace/tools/wof32x-toolchain/build-sh2-toolchain.sh`
   （改編自 WoF `docker/toolchain.sh`，只建 sh-elf、prefix 在 workspace、
   `download_prerequisites` 補 gmp/mpfr/mpc/isl、tar 加 `--no-same-owner`）。
   第一次嘗試因 tar ownership 錯誤中止（已修 `--no-same-owner`）；重跑後在與其他
   M7 工作並行搶 CPU（load 5–9）下推進到 binutils make 階段，但本 milestone 內
   未完成，已主動停止以釋放 CPU。腳本可續跑（tarball/解壓/configure 皆跳過已完成步，
   make 增量）：`~/workspace/tools/wof32x-toolchain/build-sh2-toolchain.sh`，
   完成後以 `SH2_TC_BIN=~/workspace/tools/wof32x-toolchain/tc/bin` 重跑 build.sh 對照。
   **故本報告證據工具鏈為 Ubuntu 13.2/2.40，WoF 精確版尚未建立完成，不宣稱已取得。**

m68k-elf（MD 68000 側）本 milestone 未建，骨架的 MD handshake 對端亦未做（見 §5）。

## 2. Split 產物 SH-2 編譯

指令（`work/m7sh2/build.sh`，旗標同 WoF 但拿掉 `-w` 以計警告）：

```sh
SHC="-m2 -mb -fomit-frame-pointer -ffreestanding -nostdlib -Iinclude"
sh-elf-gcc $SHC -O2        -c gen_exec/hot.c gen_exec/run.c
sh-elf-gcc $SHC -Os -DCOLD -c gen_exec/p00.c … p15.c
```

`include/rt.h` 為 kotr `work/rt.h` 副本，`include/mem_sh2.h` 為 kotr 版（§3）。
結果（原版與 idle-patched 副本相同）：**18/18 檔成功，0 errors，0 warnings**
（per-file log 在 `work/m7sh2/logs/`）。`sh-elf-size`（text bytes）：

| 檔 | text | 檔 | text |
|---|---:|---|---:|
| hot.o (-O2) | 102,056 | p08.o | 122,336 |
| run.o (-O2) | 5,884 | p09.o | 5,308 |
| p00.o | 12,256 | p10.o | 28,648 |
| p01.o | 28,140 | p11.o | 336,880 |
| p02.o | 25,440 | p12.o | 262,924 |
| p03.o | 34,856 | p13.o | 39,884 |
| p04.o | 25,264 | p14.o | 53,424 |
| p05.o | 91,764 | p15.o | 45,228 |
| p06.o | 29,272 | **合計** | **1,302,620** |
| p07.o | 53,056 | cold 小計 | 1,194,680 |

data/bss 皆 0（run.o bss 1 = `ncd`）。對照：卡帶 cold 區 v0 預留 1.5 MB
（`0x02180000` 起），translated code 1.24 MiB + program ROM 1 MB + 圖形/聲音，
SSF bank 規劃是後續工作，未在此宣稱塞得下最終卡帶佈局。

首次連結失敗三項，皆已處理並記錄：

1. `.hot` overflow 30,080 B → §3 的 SDRAM/卡帶分工調整（結構問題，非旗標問題）。
2. `___hot_vma/_end/_lma` undefined → SH-2 C 符號加底線，linker script 須定義三底線名
   （WoF `sh2.ld.in` 亦然）。
3. `_nret` undefined → runtime 須定義 `u32 nret;`（rt.h 只 extern；harness 亦自備）。

## 3. Runtime 骨架（work/m7sh2/）

```
include/rt.h        kotr work/rt.h 副本（與 WoF p1/gen/rt.h 相同）
include/mem_sh2.h   kotr 版 page-table 記憶體介面（無 WoF 的 page 0xF1 QSound/EEPROM）
include/layout.h    SDRAM 佈局 v0（暫定，見下）
include/mars.h      骨架用到的 32X 暫存器
runtime/crt0.s     雙 CPU 向量表/啟動/FRT/cache/bss/IRQ entry（改編自 WoF crt0.s，註明出處）
runtime/main.c     master/slave、map_pages、slow-path I/O、frame 節奏、cpu_bad/nat_sw/span stub
runtime/sh2.ld      lo/hot/rom 三區連結
patch_idle.py       gen_exec → gen_idle 一行 idle patch（§4）
host_idle_test.c    host 驗 idle 契約（§4）
build.sh            編譯+連結（SH2_TC_BIN 可切工具鏈；SKIP_COMPILE=1 只重連）
```

SDRAM 佈局 v0（`layout.h`，**暫定、未量測**）：stacks 4 KB、lo（runtime）24 KB
`0x06001000`、page 0x90 gfx 全 64 KB `0x06007000`、page 0x92 obj base `0x06014800`
（雙緩衝 `0x920000/0x928000` 落 `0x06014800/0x0601C800`，與 page 0x90 offset
`0xD800–0xFFFF` 重疊——palette 頁之後，暫定重疊，未量測 used-range 前不可信）、
WRAM 64 KB `0x0601D000`、hot 區 `0x0602D000` 長 `0x13000`。
Page 0x91 不映射（harness 從未碰，M5/M6）；page 0x80 shadow 在 .bss（512 B）。

I/O 語意依 `harness/INTERFACE.md`：CPS-A/B 暫存器 shadow、CPS-B 乘法
（`0x800142 = reg146 × reg144`，寫入時更新 shadow 使一般讀取成立）、
sound latch `0x800181/0x800189` 只記錄（TODO 聲音串流）、輸入全放開 `0xFF`（stub）、
gfx 寫入守門（page 0x92 只 backing 兩 obj 緩衝，其餘 drop+計數，絕不寫進 WRAM）。

Frame 節奏（`main.c`，對應 WoF `master_main/master_vint/logic_frame`）：

```c
/* boot */  C.s=1; C.ipl=7; C.a[7]=RL(0); C.pc=RL(4); C.irq=0; cpu_run();  /* 到 idle */
            logic_on = 1;
/* vint  */ if (!logic_on || in_logic) return;  C.irq = 2; cpu_run(); lframes++;
```

連結結果：`kotr_sh2.elf` 1,317,716 B，ELF32 / big-endian / Renesas SH，
entry `_master_start` `0x06001240`，無 undefined symbol；section：
`.vectors` 576 @`0x06001000`、`.text` 2,892、`.bss` 1,832、`.hot`（run.o）5,884
@`0x0602D000`（LMA `0x02180000`，boot 時 copy）、`.rom` 1,296,700 @`0x021816FC` 起。
唯一 linker warning：LOAD segment RWX（SDRAM lo/hot 區 rwx，32X 常態，WoF 亦然）。
**這只是連結證據**：無 MD boot、無 mkrom、無 SSF banking、無 render/input/sound，
未在模擬器或實機執行。

## 4. IDLE_PC 契約落地

現況查證：`tools/x68w_kotr.py:13` 仍 `IDLE_PC = 0xFFFFFF  # no idle-PC special case yet`，
故 `gen_exec/hot.c:237` 是 `L_000DC8: bra $d9e` 自旋，`cpu_run()` 永不返回
（harness 靠 TRACE hook + longjmp 跳出）。M5 結論：真 idle `0xDC8`、無條件 return、
resume `0xD9E`（resume DC8 會在 IRQ rte 後立刻再觸發 idle，排程器永不再掃）。

M7 處理（不動 `tools/`，避免與並行工作衝突）：`patch_idle.py` 複製 `gen_exec/` 到
`gen_idle/` 並只改一行（diff 查核：僅此一行，另 regions.txt 未複製）：

```c
L_000DC8: C.pc = 0xD9E; return 0xFFFFFFFF; /* M7 IDLE_PC=0xDC8, resume 0xD9E */
```

`0xFFFFFFFF` 是 split region 的 idle 返回值，`run.c cpu_run()` 收到即 return；
下次 entry 以 `C.irq=2` 做 `exc(26, 0xD9E)`，handler rte 回 `0xD9E` 重掃，
與 harness 的 longjmp resume 語意一致（差別僅跳過 `bra $d9e` 本身）。

Host 驗證（`host_idle_test.c`，clang -O1 -DHOST，記憶體模型同 harness）：

```
boot returned: C.pc=000D9E (expect 000D9E)
IDLE_TEST_OK frames=3600 snd181=1808 unmapped=0 stage=00
```

即 boot 無 IRQ 到 idle、之後 3,600 幀每幀 `irq=2 → cpu_run()` 皆正常返回
`C.pc=0xD9E`，無 cpu_bad、無 unmapped。這驗的是 patch 語意，不是 SH-2 執行。

正式修法建議（下個 milestone 回 translator）：`IDLE_PC = 0xDC8` 且拿掉 `C.ran` 閘門
（WoF 的 `if (!C.ran)` 靠 WoF 專屬地址 set/clear，kotr 從不寫 `ran`，留著只是靠
「永遠 0」僥倖成立）；translator 的 `R_` resume label 天然處理 resume 語意，
屆時 `patch_idle.py` 即可退役，並重跑 harness 40,000 frames 回歸。

## 5. 未驗證與下一步

未驗證：實機/模擬器執行、MD 68000 boot 與 COMM handshake 對端、mkrom/SSF banking、
render（scroll/obj/palette→MD VDP+32X FB）、pad 輸入、聲音（YM2151→YM2612 串流 +
OKI PWM）、gfx used-range 與 SDRAM 重疊安全性、hot code 效能（卡帶執行 vs SDRAM）、
m68k-elf 工具鏈、剩餘 stub 與每關中段 PC（M5/M6 既有未驗項不變）。

下一步建議：

1. Translator 正式啟用 IDLE_PC=0xDC8（無條件）+ harness 回歸，退役 patch。
2. 量測 gfx used-ranges（WoF gfx_used 法）+ HOTMIN/region 重調，讓 hot 進 SDRAM；
   或評估卡帶執行 hot 的效能是否可接受。
3. MD boot 最小版（M_OK/S_OK handshake、SSF bank、pad→COMM）+ mkrom，
   先在模擬器看到 boot 到 attract（不含 render 亦可先驗 logic frame 計數）。
4. WoF 精確工具鏈建好後以 `SH2_TC_BIN=~/workspace/tools/wof32x-toolchain/tc/bin`
   重跑 `build.sh` 對照大小；m68k-elf 同法補建。

## 6. 產物

- 報告：本檔 `analysis/M7B_SH2_RUNTIME.md`
- 骨架/腳本/產物：`work/m7sh2/`（include/、runtime/、gen_idle/、obj-orig/、obj/、
  logs/、sizes-*.txt、build-ubuntu.log、build-ubuntu-link.log、kotr_sh2.elf/.map、
  host_idle_test.c/.warn；elf 僅編譯證據，不散布）
- 工具鏈：`~/workspace/tools/sh-elf-ubuntu/`（Ubuntu 13.2/2.40 解壓 + debs）、
  `~/workspace/tools/wof32x-toolchain/`（WoF 精確版建置腳本與狀態，§1）

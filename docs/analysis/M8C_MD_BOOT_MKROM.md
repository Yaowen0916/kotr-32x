# KotR 32X Milestone 8C — MD 開機 / mkrom ROM 骨架

日期：2026-12-12。私人研究、非商業、不可散布；只用 的
`~/workspace/user/files/knights.zip`（結束查核 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，未修改），`WoF_32X/` 唯讀參考
（git 乾淨，HEAD `a351c29`，原始檔未修改），ROM 骨架僅存
`work/m8rom/` 供 本人研究，未散布。

## 結論先行

- **ROM 骨架產出**：`work/m8rom/kotr32x_m8.32x`，4,194,304 B（4 MB），
  SHA-1 `3c669e9171b693f7ef5e5bce13eccf988b60df64`，header checksum
  `0x7F83`。MD boot/handshake、SH-2 lo 載入描述（0x3C0 module block）、
  ICD block、prg/hot/cold 佈局皆比照 WoF 流程接上；SH-2 側加了 32X VDP
  靜態測試卡（packed-pixel 320×224、CRAM、雙 framebuffer flip），
  logic boot 前先畫，handshake 通了就看得到畫面、不必等遊戲邏輯。
- **驗證程度：僅連結 + 結構驗證，未在模擬器/實機跑過，不宣稱可開機。**
  `tools/verify.py` 23 項全 PASS（§4）。模擬器三條路都受阻（§5）：
  MAME 有 32x 系統但需 32X BIOS ROM（本機無、不下載）；BlastEm
  0.6.3.4 不支援 32X；PicoDrive 原始碼建置因下載內容未通過執行風險
  檢查而主動中止並刪除，**需 明確同意才會續做**（§5）。
- **m68k 工具鏈結論**：MD 側 asm-only，Ubuntu `binutils-m68k-linux-gnu`
  2.42（as/ld/objcopy）解壓到 `~/workspace/tools/m68k-ubuntu/` 即足夠，
  **不需要建 m68k-elf gcc**。SH-2 沿用 M7 的 Ubuntu sh-elf 13.2/2.40。
- **順手修掉 M7 一個真 bug**：`cpsb_mul()` 索引 `io_cpsb[0x42/2..0x46/2]`
  （33–35，超出 32-entry 陣列，`-Wall` array-bounds 警告；M7 未開 -Wall
  所以沒看到）。CPS-B block base 是 a=0x140，result 0x142 / operands
  0x144、0x146 應為 entries 1、2、3（對照 harness.c `cpsb_144/cpsb_146`
  語意）。M8 版 `sh2/main_m8.c` 已修並註明；M7 原檔未動。

## 1. WoF 流程查證（唯讀參考）

- `p1/md/boot.s`：header 0x100「SEGA SSF」、0x200 jump table（reset →
  `0x880800`，level 6 → `md_vblank`，其餘 rte）、0x3C0 module block
  （module name 16 B、version、SH2_ROM_OFS、SDRAM dest offset 0x1000、
  SH2_SIZE、MSTART/SSTART/MVBR/SVBR）、0x3F0 起 ICD block
  （`icd_block.inc`，SEGA MARS initial/security）。向量表除 SSP 外全指
  0x3F0（ICD 入口）。
- Handshake：32X boot ROM 依 0x3C0 把 SH-2 程式從卡帶複製到 SDRAM
  `0x06001000`、啟動雙 SH-2 並留 COMM0=`M_OK`、COMM4=`S_OK`；
  SH-2 crt0 自旋等 MD 清除；MD boot 等到 M_OK/S_OK 後清 COMM0/COMM4
  高字放行，之後 vblank 把 pad bits 寫 COMM0。
- `p1/build.sh`：sh2.bin（.vectors/.text/.rodata/.data）放卡帶 0x8000，
  `sh2syms.inc` 由 nm 符號生成給 boot.s；MD 側 m68k as/ld/objcopy，
  `.text` VMA `0x880800` AT 0x800（`md.ld`）。
- `p1/tools/mkrom.py`：SSF 512 KB bank 佈局（WoF 需 >4 MB）。KotR v0
  內容 2.75 MB，**≤4 MB 不需 SSF**，故 header 改「SEGA 32X」、拿掉
  bank switch / bg.c / snd.c / Team Player，佈局簡化為線性（§3）。
  圖形/聲音資產進來後若超 4 MB，再回頭做 SSF（WoF 的 bank_sw 需
  COMM CMD interrupt 配合，slave/master cmd handler 目前是 stub）。

## 2. 產出檔案（work/m8rom/）

```
build.sh            一鍵建置（SH-2 + MD + mkrom，含佈局不變量檢查）
md/boot.s           MD boot/handshake/pad（改編 WoF boot.s，註明出處）
md/md.ld            同 WoF 形狀
md/icd_block.inc    複製自 WoF（SEGA ICD block 資料）
sh2/main_m8.c       M7 main.c + VDP 靜態卡 + COMM 狀態 + cpsb_mul 修正
sh2/mars.h          M7 mars.h 擴充（CRAM/FB/COMM8-14，值同 WoF mars.h）
tools/mkrom.py      ROM 組裝（佈局 §3，填 checksum/ROM end）
tools/verify.py     結構驗證 23 項
frontend/lr_front.c 最小 libretro frontend（headless 跑幀 + PPM 截圖，未用上，§5）
kotr32x_m8.32x      ROM 骨架（私人研究，不散布）
build/              md.bin/sh2.bin/hot.bin/rom.bin/elf/map/syms
```

SH-2 轉譯物件直接重用 M7 `work/m7sh2/obj/`（hot/run/p00–p15，
idle-patched），crt0/sh2.ld/rt.h/layout.h 重用 M7 runtime；只有
main.c 是 M8 版。注意 sh2.ld 的 `.text` 只收 `*main.o`，故物件必須
命名 `main.o`（build.sh 已處理；命名 main_m8.o 會落進 .rom 從卡帶跑，
第一次建置就踩到並修正）。

VDP 靜態卡（`vdp_init_static`，master_main 最先執行）：
等 VBLK（有界）→ DISPMODE = MODE_256 | PRIO_32X → CRAM 12 色 →
line table + 畫卡（深藍底、白框、8 色條、「KOTR 32X / M8」3×5 字）
→ flip（有界等 FS）→ 再畫一次 → flip 回，兩 buffer 都有圖。
狀態通道（MD 側不讀，供模擬器/debugger 觀察）：COMM8=`0x4B38`
（master 進 main）、COMM10=lframes、COMM12=snd_count、COMM14=vcount
（每 logic frame 更新）；cpu_bad 仍報 COMM6/COMM4。

## 3. ROM 結構

| 卡帶 offset | 內容 | 大小 |
|---|---|---:|
| 0x000000 | md.bin（header 0x000–0x3FF、ICD、boot code @0x800） | 2,406 B |
| 0x008000 | sh2.bin（.vectors/.text/.rodata/.data → SDRAM 0x06001000） | 4,752 B |
| 0x080000 | prg.bin（街機 program ROM 1 MB，SH-2 CART+0x80000） | 1,048,576 B |
| 0x180000 | hot.bin（run.o load image，master 複製到 SDRAM 0x0602D000） | 5,884 B |
| 0x1816FC | rom.bin（hot.o 卡帶執行 + cold p00–p15） | 1,296,700 B |
| 0x2BE038–0x3FFFFF | 0xFF padding | 1,318,856 B |

- Header：`SEGA 32X`、title「KNIGHTS OF THE ROUND 32X M8 SKELETON」、
  serial `GM KOTR32X-01`、ROM end 0x3FFFFF、checksum 0x7F83（mkrom 填）。
- Module block 0x3C0：`KOTR32X`、SH2 offset 0x8000、dest offset 0x1000、
  size 4,752、MSTART 0x06001240、SSTART 0x06001296、MVBR 0x06001000、
  SVBR 0x06001120（build.sh 由 nm 生成 sh2syms.inc，並 assert
  `___hot_lma=0x02180000`、`.rom` VMA `0x021816FC`，佈局漂移就停）。
- SH-2 elf sections：.vectors 576、.text 4,088、.rodata 86、.data 2、
  .bss 1,832、.hot 5,884、.rom 1,296,700；唯一 linker warning 是
  LOAD segment RWX（32X 常態，WoF/M7 亦然）。main_m8.c `-Wall` 0 警告。
- MD boot 行為：VDP reg 設定、CRAM 全黑、pad TH、等 M_OK/S_OK、
  清 COMM 放行、display on + VINT on、SR 0x2000、idle loop；
  vblank 讀 pad（3/6 鈕，WoF bit mapping）寫 COMM0。SH-2 尚未讀 pad
  （io_shadow stub 全放開），輸入路徑只通到 COMM0。

## 4. 驗證（結構層級）

`python3 tools/verify.py kotr32x_m8.32x` → **23/23 PASS**：大小、SSP、
向量→ICD、console/title、ROM end、checksum 重算、reset/vblank jump、
module name、SH2 offset/dest/size、master/slave start/VBR 範圍、ICD
「MARS」字串、各 region 與 build 產物 byte-identical（md.bin 除 mkrom
填的 checksum/ROM end 兩欄）、prg reset vectors（SSP 0x00FF81D6、
PC 0x000005FE）、tail padding 全 0xFF。

這只證明 ROM 映像結構與 WoF/M7 契約一致，**不證明能開機**：
handshake 時序、ICD block 在各模擬器/實機的接受度、VDP flip 語意、
translated code 在 SH-2 上 boot→idle、每 vblank IRQ2 推進，全部未驗。

## 5. 模擬器驗證：未完成（受阻原因如實記錄）

1. **MAME 0.264**（/usr/games/mame）：有 `32x` 系統（Genesis with 32X
   USA NTSC，含雙 SH-2），但 `-listroms` 要求 32X BIOS
   （32x_g_bios.bin / 32x_m_bios.bin / 32x_s_bios.bin），本機無此檔；
   不下載 BIOS，故未跑。
2. **BlastEm 0.6.3.4**（Ubuntu noble）：套件描述僅 Genesis/MD、SMS、
   GG；解壓後 binary strings 查無 32X/MARS/SH2 字串——不支援 32X，未跑。
3. **PicoDrive**（libretro core，HLE boot、不需 BIOS，本為首選）：
   原始碼下載後建置途中，下載內容未通過執行風險檢查，依安全規則
   主動中止建置、未載入/執行任何產物、已刪除下載樹。headless
   frontend（`frontend/lr_front.c`）已寫好待用。**續做需 明確
   同意處理該下載原始碼**，或改由 提供已信任的 PicoDrive/
   RetroArch core、或 32X BIOS 給 MAME、或實機/燒錄卡驗證。

因此本 milestone **無截圖、無模擬器執行證據**，不宣稱 ROM 可跑。

## 6. 未驗證與下一步

未驗證：模擬器/實機開機、M_OK/S_OK handshake 實跑、VDP 靜態卡實際
顯示、logic boot→idle 與 vblank 幀推進（COMM10 計數）、pad→遊戲
輸入接線、render/sound、SSF banking（超 4 MB 時）、hot.o 卡帶執行
效能、gfx used-range/SDRAM 重疊（M7 既有）、WoF 精確版工具鏈。

下一步建議（依序）：

1. 決定模擬器路線（同意 PicoDrive 原始碼 / 提供 core 或 BIOS /
   實機），跑 ROM 截圖驗 handshake + 靜態卡 + COMM10 幀計數。
2. 若 boot 卡住，用 COMM8/COMM6 區分卡在 handshake、VDP、還是
   cpu_run boot；cpu_bad 的 PC 在 COMM4。
3. 通了之後接 render（M7 palette 定案）與 pad→io_shadow，聲音走
   M7C 串流 + Z80/PWM 原型。

# Knights of the Round 32X — Milestone 8

日期：2026-12-12。18:57 批准「請繼續」。私人研究、非商業；只使用 的 `knights.zip`，結束時 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨，未散布 ROM／資產／成品；ROM 骨架、截圖與音檔僅供 本人研究。

## 結論先行

- **IDLE_PC 正式啟用**：translator 內建 `IDLE_PC=0xDC8`，patch 副本退役；40,000 幀 harness 迴歸 PC 集合與 M6 完全相同，OVERLAP 0。
- **tilerec 打包器 + Stage 2 泛化完成**：自寫打包器產出 WoF 相容格式；Stage 2 兩 scene 量化 ΔE 9.07/5.98，1MB/scene 夠用，M7 調色盤結論在第二關成立。
- **第一個 32X ROM 骨架產出**：4MB `kotr32x_m8.32x`，MD boot/handshake 比照 WoF，結構驗證 23/23 PASS；**模擬器驗證受阻**（MAME 需 32X BIOS 本機無、BlastEm 不支援 32X、PicoDrive 原始碼建置未通過執行風險檢查已中止），不宣稱可跑，需 決定驗證路線。
- **Z80 播放器原型完成**：cmd01 模擬驗證逐筆一致，flush burst 離線 spread 壓到 ≤56 寫入/tick。cmd09 替代版串流未產出（需重錄約 85 秒），已標示可逆待 確認。

## 1. Translator IDLE_PC 正式啟用（analysis/M8A_IDLE_PC.md）

- `tools/x68w_kotr.py` 正式 `IDLE_PC = 0xDC8`，移除 WoF 專屬 `C.ran` 閘門。flow entry 無條件 return、dispatch entry 執行原 `bra $d9e` 重掃，與 M7 patch 狀態等價。`patch_idle.py` 退役；`work/m7sh2/build.sh` 不可原樣重跑。
- 重跑 translator：HOTMIN=10000、175 regions、single/split OVERLAP 0、insns 62,810 不變；labels/dispatch 各 −1（移除舊哨兵項）。生成檔僅 `prog_exec.c` 與 `gen_exec/hot.c` 改變。
- Harness 40,000 幀：boot 無 IRQ 到 idle（2,249,264 insns），每幀 `C.irq=2; cpu_run()` 正常返回，idle_returns=40001、bad/unmapped=0；unique PCs **14,671 與 M6 集合完全相同**。
- SH-2 新 split 編譯 18 檔 0 errors/warnings，text 1,302,704 B（M7 +84）；hot+run 超 SDRAM 預算 30,200 B，佈局問題仍在。只編譯未重連，`kotr_sh2.elf` 仍 M7 證據。

## 2. tilerec 打包器 + Stage 2（analysis/M8B_TILEREC_STAGE2.md）

- 自寫 `work/m8gfx/tilerec.py`：capture → M7A 量化 → WoF `bg.c` 相容 WBG1 MD 背景 blob + 1MB scene image + scroll1 pack + 無像素 recipe。Stage 1 重擷取確定性與 M6 逐項相同，blob 回讀 100% 一致。
- Stage 2 全程擷取（狀態操控 3P god/maxlevel，16,764 幀過關）：2 scene，量化 ΔE 9.07/5.98，只比 MD 色深下限高 0.53/0.06。
- 四 scene 必需量 585–868KB，最大仍剩 180KB；MD tile 1156–3925 在 WoF 經驗範圍內，bg blob 42–145KB。1MB/scene 夠用。
- Stage 2 host 對 MAME 七幀：六幀 88.2–95.9%（差異幾乎全是 god 白閃/sprite 區，背景差 ≤2%、HUD 0%），一幀過關 fade latch 時機差 13.3%。
- 修復 host renderer tilemap wrap bug（Stage 2 長 scene 才觸發）。新量測：Stage 2 seg0 中段 s3 palette drift 24–31 entry，per-scene palette 是近似，列後續 QA；CRAM 壓力 118–184 色餘裕充足。

## 3. MD 開機/mkrom ROM 骨架（analysis/M8C_MD_BOOT_MKROM.md）

- ROM 骨架 `work/m8rom/kotr32x_m8.32x` 4,194,304 B，SHA-1 `3c669e9171b693f7ef5e5bce13eccf988b60df64`，僅私人研究。佈局：md.bin（header/ICD/boot）、sh2.bin（→SDRAM）、prg.bin 1MB、hot.bin（run.o）、rom.bin（hot.o 卡帶執行+cold）。≤4MB 不需 SSF，header「SEGA 32X」。
- MD boot/handshake 比照 WoF：module block + ICD、等 M_OK/S_OK、vblank pad→COMM0。SH-2 main_m8.c 加 32X VDP 靜態卡（packed 320×224、CRAM、雙 buffer flip）+ COMM 狀態通道。順手修 M7 `cpsb_mul()` 索引越界真 bug（M7 原檔未動）。
- MD 側 asm-only，Ubuntu binutils-m68k 解壓即足夠，不需建 m68k-elf gcc。
- **驗證程度：僅連結+結構**，`verify.py` 23/23 PASS。模擬器三路受阻：MAME 需 32X BIOS（本機無、不下載）、BlastEm 0.6.3.4 不支援 32X、PicoDrive 原始碼未通過執行風險檢查已中止建置並刪除下載樹。headless libretro frontend 已寫好待用，無截圖。
- **需 決定**：同意續用 PicoDrive 原始碼建置、提供已信任的 PicoDrive/RetroArch core、提供 32X BIOS 給 MAME、或實機驗證。

## 4. Z80 YM2612 播放器原型（analysis/M8D_Z80_PLAYER.md）

- 設計：YM2612 Timer B IRQ tick（Bresenham 校正誤差 <15ppm）、wait-debt 追趕、DI/EI 保護寫入對、串流放 ROM bank window、命令通道比照 WoF（SH-2→COMM→68000→Z80 mailbox，stop/pause/resume 已實作）、OKI 事件 ring 由 SH-2 PWM 排程。
- Flush burst 解法：離線 spread 轉換，30 首全部壓到 ≤56 寫入/tick（原 135–182），等價驗證全過。
- 原型驗證（Z80 模擬器 + mock，cmd01 intro+loop+10s）：YM 8,329 筆逐筆一致、OKI 2,024 筆一致、最大遲延 0.74 tick；bank 跨界、jingle、pause/resume/stop 全過。最壞 tick 約佔預算 73%。抓到並修正兩個真 bug（bank RRCA 污染、opcode 跨 bank fetch）。
- WAV 為自寫近似 FM 合成，僅 sanity check，不宣稱音色準確。
- **未完成**：cmd09 替代版（保留八度 ch5、丟 ch3）串流未產出，bundle 仍現行版；M7 錄製已刪除無 ch5 資料可反推。切換需重錄 cmd09 約 85 秒後改 OVERRIDES 重跑 + spread，播放器對兩版無差別。標示可逆、待 聽後確認。

## 5. 未驗證與下一步

未驗證：32X 模擬器/實機執行（ROM 骨架僅結構驗證）、MD handshake 實跑、render/input/sound 實機路徑、Stage 3–7 圖形、palette drift 處理、dynamic/priority cell、hot SDRAM 佈局、WoF 精確版工具鏈、剩餘 stub、cmd09 替代版串流、PWM 混音實測、fade/tempo、YM SFX 借槽。

下一步建議：決定模擬器驗證路線（PicoDrive 建置同意/core/BIOS/實機）後跑 ROM 骨架；cmd09 重錄產出替代版；Stage 3–7 擷取打包；SH-2 正式版重連進 ROM 骨架；render 路徑接上 Stage 1 打包資料。

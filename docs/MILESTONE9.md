# Knights of the Round 32X — Milestone 9

日期：2026-12-12。20:47 批准「請開始吧」。私人研究、非商業；BIOS 由 提供，BIOS/ROM/資產未散布；`knights.zip` 結束 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨未修改。

## 結論先行

- **logic boot 修通**：cpu_bad 0x876 根因是街機開機 RAM 測試失敗停機（`bra.s *`），非未解碼入口、非 IDLE_PC 版本差。MAME attract 2,400 幀 lframes/vcount 嚴格 1:1 推進，logic_missed=0。
- **render 原型一層實作**：live palette、sprite boxes、HUD 在 32X VDP 上隨 attract 即時更新。Stage 1 打包資料 seg0 放得進 ROM tail，下一步 FB blit / MD plane 上傳，需先接 pad coin/start 對齊 gameplay。
- **cmd09 替代版串流產出**：保留 ch5 八度、丟 ch6+ch3，spread ≤56 寫入/tick，bundle 可逆切換，試聽 MP3 三版齊備，待 聽後確認。

## 1. Logic boot 修復（analysis/M9A_LOGIC_BOOT.md）

- 根因：測試常式 0x840 測 WRAM/scroll/obj RAM；舊 `gfx_ok()` 只放行 obj offset 部分範圍，寫入被丟棄，0x920800 mismatch →「OBJ RAM NO GOOD」→ jmp 0x876 停機。舊 ROM MAME 直接證據齊全。
- 修復：host 量測 used-range，SDRAM layout v1 無重疊，gfx 兩頁各 0xE000 backing，WRAM 移 0x06020000；SH-2 物件換 M8A 正式 IDLE_PC=0xDC8 版重編 0 warnings。
- 新 ROM `work/m9rom/kotr32x_m9.32x` SHA-1 `87482a0eac1866b3f00601f41cbde44950fd8e0c`，結構驗證 23/23 PASS。
- MAME 0.264 驗證：boot 約 76 vblank 完成，frame 2400 時 lframes=0x8DE、snd_count=0x479、obj=66、gfx_bad=0、dbg_bad=0、C_pc=0xDC8。截圖 `work/m9emu/m9_frame2400.png`、`m9_frame1200.png`。

## 2. cmd09 替代版（analysis/M9B_CMD09_ALT.md）

- MAME 重錄 154 秒，loop period 64.720s 與 M7 一致；替代版串流 26,771B，spread 版 max 56 寫入/tick、等價驗證全過。
- Bundle `work/m9snd/kotr_bgm6_cmd09alt.bin` 其餘 29 首 byte-identical，換 bundle 即切換，現行版未動完全可逆。
- 試聽 MP3：替代版/現行版/原版在 `work/m9snd/`；替代版 RMS 2,285/peak 20,010，現行版 2,259/20,715，無削波。

## 3. 未驗證與下一步

未驗證：實機 wait state、pad 輸入、tile 圖形層、聲音整機播放、gameplay 長跑、cmd09 替代版實聽定案。

下一步建議：接 pad coin/start 進 gameplay；Stage 1 seg0 FB blit 驗證或 MD plane 上傳；聲音播放接 Z80 原型進 ROM；Stage 3–7 圖形擷取。

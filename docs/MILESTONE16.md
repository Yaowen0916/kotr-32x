# Knights of the Round 32X — Milestone 16

日期：2026-12-13。PicoDrive 實測 M15：畫面更新率有問題、許多殘影、用掉的道具破碎圖案殘留、主角有消失瞬間。分析 analysis/M16_RENDER.md。私人研究、非商業；BIOS/ROM/資產未散布（ROM 僅）；`knights.zip` SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X 未修改，聲音未動。

## 結論先行

整合 ROM kotr32x_m16d.32x，SHA-1 `0fe9eae384e196c4f161cce291910e338d445a28`，verify ALL PASS（59 PASS）。三大根因量化並修復：缺失 sprite tile 打包（spr_miss −63%）、CRAM epoch reset 消失瞬間封堵、render pipeline + HUD 效能（同窗 render 約 +11%）。PicoDrive 待 重測，不宣稱 Pico 已修好。

## 1. 道具殘留／主角碎片：缺失 tile census

三角色 god bot census（`work/m16int/probe_m16census.lua`，各 3,600 幀）：missing obj codes char0/1/2 = 464/453/307，union 575（25 blank 無害），spr_miss 累計約 2,500–3,000。Recipe union 漏掉大量 gameplay 姿勢／道具／敵人 tile，未打包 tile 不畫 = 破碎圖案、只剩腳。

修：依 census 頻率優先打包 236 codes（`m16_codes.txt`），spill 用滿 demo gap + 新增第三 spill 區 cart 0xA800–0xC000（`packed/m16_bodies.bin` 6,144 B）。char1 重測 spr_miss 3,008→1,109（−63%），missing codes 453→243（剩餘低頻／blank，cart 無大塊空隙，待 SSF 或空間重排）。

## 2. 主角消失瞬間：CRAM epoch reset

Gameplay 中 slot 累積／seg 切換觸發 epoch reset 全重映射；上傳被 blank gate defer 時新 FB 以舊 palette 顯示一幀，未用 slot priority=0，身體被 MD 背景蓋掉。

修：reset 只在 bg_mode 變更（進 gameplay 一次），gameplay 內 slot 全程穩定，超 253 色 nearest-colour 保留 priority（實測 cram_overflow=15，cram_used≈196）。上傳改 used slots + 254/255（嚴格探針 burst n≈210–246，原 256）。

## 3. 更新率／殘影步進：pipeline + HUD 效能

消融量測（char1 f1200–2400）：NO_HUD +63%、NO_SPR +34%、NO_CLEAR +8% renders，HUD blit 第一成本（hud_cells≈238）。

修：one-ahead snapshot pipeline（parity 安全超前一包）、palette per-parity hash 跳過未變更複製、HUD word-wise row blit + 全透明跳過 + pen fast path、sprite per-tile clip + 256-entry sprtab SDRAM cache、fb_clear line table 只寫前兩次、slave gate 加 FLIP_PEND==0、master snapshot/vint `-Os`（rom..OKI gap 12 B）。

同窗 render：char1 f1200–2400 366→390（HUD/cache 後），census 3,600 幀 render 627→658。Render 仍約 14–17 fps，步進拖影減輕未消除；HUD template cache／strip 合併為下一槓桿。

## 4. MAME 驗證

| 跑次 | 結果 |
|---|---|
| census char1 3,600 | spr_miss 1,109、render=flip=658、missed/dbg=0 |
| god 2,400 | render=flip=431、missed/dbg/gfxbad/cram_late/cram_defer=0、hud_miss=0 |
| edge 4,800 | render=flip=1,043、missed/dbg/gfxbad/cram_late/cram_defer=0、hud_miss=0、win_out=1（進場轉場） |
| attract 4,800 | render=flip、logicmissed/dbgbad/gfxbad=0（ranking/story 缺 tile 為既知） |
| 嚴格探針 god 6,600 | **PASS**：cram_disp/burst_spill/rejected/cram_late/fb_latch/comm14_disp 全 0、fs_vblk=0、render=flip=1,356 |

截圖：god f2400（INSERT COIN HUD 完整、主角完整）。log 在 `work/m16int/m16_*.log`，嚴格探針 `work/m14c/strict_m16d_god.log`。

重跑：`bash build.sh`（work/m16int/）、`bash run_census.sh 1 3600`、`BOT=god PROBE=probe_m15d.lua CART=kotr32x_m16d.32x bash run_mame.sh 85 m16_edge.log m16_edge.wav snap_m16_edge edge 4800`；嚴格探針在 work/m14c/：`bash run_mame.sh ../m16int/kotr32x_m16d.32x probe_strict.lua strict_m16d_god.log 115 6600 ../m16int/build/syms_m16d.txt god`，`python3 analyze_strict.py strict_m16d_god.log`。

## 未驗證

PicoDrive／實機待 重測四症狀。剩餘低頻 missing tile、render 率步進、`cpu_bad(0x1EB60)` coverage 洞（基線 god 路徑曾觸發凍結，時序敏感）、Stage 2+、PAL、多人 pad 同前。

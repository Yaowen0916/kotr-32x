# KotR 32X M16 — 更新率／殘影／道具殘留／主角消失

日期：2026-12-13。PicoDrive 實測 M15：畫面更新率有問題、許多殘影、用掉的道具破碎圖案殘留、主角有消失瞬間。基底 `work/m15int/`，修復在 `work/m16int/`。私人研究、非商業、不散布；`knights.zip` SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X 未修改，聲音未動。

## 量化（先量測，後修復）

### 缺失 tile 是碎片主因（census）

新 probe `probe_m16census.lua`：god bot 三角色（char 0/1/2）各跑 3,600 幀，記錄展開後 obj tile codes，比對 scene sprtab（0 = 未打包）。

| 跑次 | seen codes | missing codes | spr_miss（累計 tile） | render f1200–3600 |
|---|---:|---:|---:|---:|
| char0 | 1,648 | 464 | 2,949 | 578（14.5 fps） |
| char1 | 1,837 | 453 | 3,008 | 555（13.9 fps） |
| char2 | 1,585 | 307 | 2,548 | 653（16.3 fps） |

三角色 missing union 575 codes（25 個全透明 blank，無害），unique bodies 547、52,712 B。recipe union（seg0/seg1 捕捉）漏掉大量 gameplay 姿勢／道具／敵人 tile：未打包 tile 直接不畫，正是道具破碎、主角只剩腳的機制。M15B 選角游標同型問題在 gameplay 規模更大。

### Render 成本消融（char1，f1200–2400 renders）

| 變體 | renders | vs full |
|---|---:|---:|
| full（M16 pipeline 後） | 366 | — |
| NO_HUD | 596 | +63% |
| NO_SPR | 489 | +34%（路徑分歧，僅供量級） |
| NO_CLEAR | 394 | +8% |

HUD blit 是第一成本（gameplay hud_cells≈238），sprites 第二，fb_clear 最小。

### CRAM epoch reset 消失瞬間

M15C 門檻 248：gameplay 中 slot 累積或 seg 切換觸發 epoch reset，全 slot 重映射；該 flip 的 CRAM 上傳若被 blank gate defer（嚴格時序），新 FB 以舊 palette 顯示一幀，原未用 slot priority=0，主角／道具身體被 MD 背景蓋掉，只剩劍腳——與 描述相容。cram_used 實測 175–196，overflow 已發生（god f2400 cram_overflow=15）。

## 修復

1. **打包 census 缺失 codes**：依三角色 census 頻率優先，236 codes 加入 sprtab union（`m16_codes.txt`，codes only）。Spill 空間：demo gap 剩餘 + 新增第三 spill 區 cart 0xA800–0xC000（sh2.bin tail gap，`packed/m16_bodies.bin` 6,144 B 填滿），demo bodies 填至 prg 前 256 B。Cart 已無大塊空隙，剩餘低頻 missing codes（char1 重測 243 codes，多為低頻／blank）待 SSF 或更大重排，誠實記錄。
2. **CRAM 穩定化**：epoch reset 只在 bg_mode 變更（進 gameplay 時重置一次）；gameplay 內 slot 意義全程穩定，超過 253 色走 nearest-colour（保留 priority bit）。上傳改 used slots + 254/255（嚴格探針 burst n≈210，原 256），縮短 blank 佔用、降低 PEN 截尾風險。
3. **One-ahead snapshot pipeline**：master 在 slave render seq／flip pending 時預先 snapshot seq+1（parity 安全：只超前一包，flip-pending 包不被覆寫），slave 在 FB 釋放瞬間立即開工，不再閒置等 snapshot。Palette copy 以 per-parity hash 跳過未變更的 1 KB cache-through 複製（page0 + HUD page1）。
4. **HUD word-wise blit**：pens shift 抽取、squeeze/flip select table、每 row 最多 4 masked FB words；全透明 body 跳過、pen 分配 fast path。
5. **Sprite 雜項**：per-tile clip、256-entry sprtab SDRAM cache（cart wait-state 讀取）、fb_clear line table 只寫前兩次（雙 DRAM bank）、slave render gate 加 FLIP_PEND==0 確認。
6. Master snapshot/vint `-Os` 騰 cart gap（.hot 13,676→13,544 B，rom..OKI gap 228 B；最終 gap 見 MILESTONE16）。

## 量測結果（同窗比較）

- char1 census 重測 3,600 幀：spr_miss 3,008→1,109（−63%），missing codes 453→243，render 627→658。
- char1 f1200–2400：render 366（pipeline 後）→390（HUD word-wise + sprtab cache 後），+6.5%；對 M15 同窗約 +11%（路徑分歧，量級參考）。
- god f2400：render=flip=431、missed/dbg/gfxbad/cram_late/cram_defer=0、hud_miss=0、cram_overflow=15（nearest，priority 保留）。

## 未驗證

PicoDrive／實機待 重測：更新率體感、殘影、道具殘留、主角消失。Render 仍約 14–17 fps（MAME 量測），步進拖影只能減輕不能消除；HUD template cache／strip 合併是下一效能槓桿。剩餘低頻 missing tile 需 cart 空間重排或 SSF。`cpu_bad(0x1EB60)` coverage 洞仍在（基線 god 路徑曾觸發凍結，時序敏感）。

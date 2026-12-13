# Knights of the Round 32X — Milestone 13

日期：2026-12-13。PicoDrive 2.05 實測 M12 ROM：人物移動閃爍、移動搭配攻擊殘影、左右邊界裁切人物走出顯示範圍、三人 HUD 字型裁切重疊、中央橫向殘影條；開頭動畫清楚，區域販售版權宣告沒必要保留。音樂反應正確、震撼，drop-echo 定案不調。私人研究、非商業；BIOS/ROM/資產未散布（ROM 僅）；`knights.zip` SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X 未修改，聲音未動。

## 結論先行

整合 ROM kotr32x_m13d.32x，SHA-1 `69d5d790ac695560acea01dce5320a66ff7e6621`，verify ALL PASS。MAME 五跑全過，PicoDrive/實機待 重測（MAME 掩蓋 flip/CRAM 時序，M11/M12 教訓）。

## 1. 閃爍/殘影（analysis/M13A_FLICKER.md）

根因：MD 背景 60Hz 捲動而 sprite render 13–21fps，400 幀中 118 幀背景捲而 sprite 凍結，人物漂移 snap、攻擊特效延遲殘留；CRAM slot 每幀重分配、flip defer 一幀加重。修復：camera coherence（flip 時同步發佈背景+sprite）、CRAM 持久分配增量上傳、slave vblank 即時 flip、packet cache-through、static skip。量測：凍結差 118→0，cram_late/defer 0。

## 2. 左右裁切/HUD/殘影條（analysis/M13B_CROP.md）

固定置中裁切下玩家中心 41% 幀在左裁切區、18% 在右。改 WoF 式滑動視窗 xo 0..64、24px 硬邊界、90 幀 lookahead，主角中心全程可見（edge 6600 幀 visbad 僅進場轉場 1 幀）。HUD 字型層 5/6 擠壓三區塊完整不重疊。中央殘影條是 0xF020 fill cell 誤繪，跳過後消失。

## 3. 版權宣告跳過（analysis/M13C_WARNING_SKIP.md）

WARNING 逐字列印 572 logic 幀，fast-forward 壓縮牆鐘，boot→title 省 554 幀約 9.2 秒，閃過約 0.3 秒，attract/gameplay 不破。

## 4. 整合（analysis/M13D_INTEGRATION.md）

A 基底合入 B 視窗/F020 與 C fast-forward，HUD 擠壓只留 A 版避免雙重縮放，.hot 溢出以 master-only 函式移 lo SDRAM 解決。god bot Stage 1 通關，attract 三人 HUD 完整，missed/bad 全 0。

截圖：左緣、右緣、Boss、三人 HUD。

## 未驗證

PicoDrive 閃爍/殘影/視窗手感/HUD 可讀性待 重測；多人 pad 未接；Stage 2+ scene 未接入；lo SDRAM 只剩 404B。

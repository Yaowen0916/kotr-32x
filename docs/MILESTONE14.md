# Knights of the Round 32X — Milestone 14

日期：2026-12-13。PicoDrive 2.05 實測 M13 ROM：人物移動消失、HUD 區奇妙字 U 重複、sprite 只剩劍和腳。三線調查（analysis/M14A_CRAM.md、M14B_WINDOW_HUD.md、M14C_STRICT_TIMING.md）結論整合於本里程碑。私人研究、非商業；BIOS/ROM/資產未散布（ROM 僅）；`knights.zip` SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X 未修改，聲音/PWM/OKI 未動（drop-echo 維持 定案）。

## 結論先行

整合 ROM kotr32x_m14d.32x，SHA-1 `04dee176c6a6b1f316c1700a1bd8124d20ddd60c`，verify ALL PASS。MAME god/edge/attract 長跑全過，M14C 嚴格時序探針三跑判準全 PASS（analyzer exit 0）。PicoDrive/實機待 重測——本次三個根因皆屬 MAME 掩蓋、PicoDrive 才爆的類型（cache 別名、VDP FIFO、flip/CRAM 時序）。

## 1. 根因與修復（A 線，analysis/M14A_CRAM.md）

- **U 字形重複（確定）**：M13A 的 HUD index cache（GFX_RAM+0xA200）與 PWM HIST 計數器（0x0603E800）位址重疊，每次 SFX 入列改寫一個 cache entry，約 1/8 HUD code 字形隨 SFX 次數漂移成同一錯誤字形。修復：HUD cache 移到 GRP_SLOTS 與 SPR_LUT 之間空隙 +0x2800..+0x323F。
- **人物消失/只剩劍腳**：M13A 增量 CRAM 上傳標記可永久擱置 slot（上傳被 PEN 拒絕、slave/master 競態、epoch 過期皆無重試），未上傳 slot 無 priority bit 被 MD 背景蓋掉；slave 在 vblank 內上傳後立即 flip 亦違反 M12 紀律。修復：回退全量 256-slot CRAM 上傳（master、flip 完成後、vblank 內），slave flip defer 到 display period、slave 不再上傳 CRAM。持久 slot 分配保留。

## 2. 視窗/HUD（B 線，analysis/M14B_WINDOW_HUD.md）

- `win_update` 在 gameplay 無玩家時把 xo 瞬間重置置中，32px 跳變使 MD streamer 落後露出舊 wrap 欄位重複字形。修復：xo hold、傳送/重生 8px/vint 限速追趕、hard-edge 3→2px/vint。
- HUD 只配置 body 實際用到的 pen（`HUD_GRP_DONE` 改 u16 pen-mask），不再白燒 persistent slot 加速 epoch reset；F020 sentinel 撞號封堵（snapshot 明確丟棄 code>=0x9FFF）。
- 座標溢位/tile 索引污染經 host 模擬各 20,000 組對照 naive per-pixel bad=0，未找到。

## 3. 整合（work/m14int/）

以 m14a 為基底，三方合併（git merge-file，base=m13int）合入 B 的 render_gfx.c 修改。兩處衝突皆如預期：檔頭註解（A+B 併列）與 HUD defines（採 A 位址 +0x2800/+0x3000/+0x3200、採 B 的 u16 pen-mask 型別，mask 結束 +0x3240 < SPR_LUT +0x3400，不衝突）。ROM/標題改名 M14D（build.sh、run_mame.sh、tools/verify.py、boot card、md/boot.s、probe_m14d.lua）。

整合時新增一項 C 線處方：**blank 閘門**。合併後 god 跑 cram_late=4（late VINT 使 master 在 active display 上傳 CRAM/發佈 COMM14，M14C 已證明此路徑存在），嚴格判準必 FAIL。依 M14C 修法方向，`gfx_master_vint` 非 vblank 時把整個 flip 完成（CRAM 上傳、camera 發佈、FB 釋放）延後到下個 vint，mode-change camera 發佈同閘門；新增 `gfx_cram_defer` 計數延後次數，`gfx_cram_late` 改為只計實際在 blank 外開始的上傳（閘門後不可達）。代價：late 事件時新 FB 以舊 palette 顯示一幀、下個 blank 自癒（全量重傳冪等），取代實機 PEN 拒絕/PicoDrive DrawSync 的部分 burst。

.hot 13,428 B（M13D 13,504 → M14A 13,328 → +B 64 → +閘門 36），rom..OKI gap 344 B，lo .bss free 380 B。

## 4. MAME 驗證

| 跑次 | 幀數 | 結果 |
|---|---:|---|
| god bot | 9,900 | Stage 1 通關（stage=1）；render=flip=2,198、missed/dbg/gfxbad/sndqdrop=0、cram_late=0、cram_defer=4（即閘門前 cram_late 的 4 次 late VINT 全被延後）、cram_slave=0、flip_defer=269、cram_reset=9、win_moves=132、xo [0,64]、visbad=8、warn_skip=554 |
| edge bot | 6,600 | render=flip=1,433、missed/dbg/gfxbad/sndqdrop=0、cram_late=0、cram_defer=0、cram_slave=0、flip_defer=238、cram_reset=6、hud_miss=32、xo [0,64]、visbad=1（進場轉場，同 M13D/M14A/M14B） |
| attract（無按鍵） | 3,600 | render=623、logic_missed/dbg_bad/gfx_bad 全程 0；title→demo Stage 1，三人 HUD 完整 |

嚴格時序探針（work/m14c/probe_strict.lua + analyze_strict.py，判準 cram_disp/burst_spill/rejected_final/rejected_at_fs_max/cram_late/fb_latch/comm14_disp 全 0）：

| 跑次 | 幀數 | render/flip | CRAM 寫入 | FS vblk | 判準 |
|---|---:|---:|---:|---:|---|
| strict god | 6,600 | 1,359/1,359 | 348,438 全在 vblank、disp=0、burst 最大 267 slot/78µs、spill=0 | 0 | PASS |
| strict edge | 6,600 | 1,433/1,433 | 367,382 全在 vblank、disp=0、spill=0 | 0 | PASS |
| strict attract | 3,600 | 623/623 | 160,022 全在 vblank、disp=0、spill=0 | 0 | PASS |

三跑 fb_pending=328 全在 f=55 boot card（MAME FS 即時交換 artifact，M14C 已豁免；DISPMODE blanked）。fs_vblk=0 證明 slave flip 已恢復 M12 紀律（M13 為 175/1,260）。

截圖：edge 末幀、god f6000 Boss 戰、attract 三人 HUD：人物身體完整、HUD 名字/INSERT COIN 完整無重複字形（分數數字與名字重疊為 M13D 既有現象）。

log：work/m14int/m14d_{god,edge,attract}.log、build_m14d.log；work/m14c/strict_m14d_{god,edge,attract}.log。

重跑：`bash build.sh`（work/m14int/）、
`BOT=god PROBE=probe_m14d.lua bash run_mame.sh 170 m14d_god.log m14d_god.wav snap_m14d_god god 9900`、
`BOT=edge PROBE=probe_m14d.lua bash run_mame.sh 115 m14d_edge.log m14d_edge.wav snap_m14d_edge edge 6600`、
`PROBE=probe_attract_m13a.lua bash run_mame.sh 65 m14d_attract.log m14d_attract.wav snap_m14d_attract "" 3600`；
嚴格探針在 work/m14c/：
`bash run_mame.sh ../m14int/kotr32x_m14d.32x probe_strict.lua strict_m14d_god.log 115 6600 ../m14int/build/syms_m14d.txt god`（edge 同、attract 65 3600），
`python3 analyze_strict.py strict_m14d_*.log`。

## 未驗證

PicoDrive/實機需 重測 m14d：人物消失與 U 重複是否消除、blank 閘門延後一幀是否可感、xo hold/限速手感。本機無 PicoDrive，MAME 掩蓋 flip/CRAM/cache 時序（M11–M14 教訓）。若 PicoDrive 仍見身體消失而 U 重複消失，下一嫌疑是 compact packet/static skip 與 Pico SH-2 poll 同步的交互（M14A 註記），需 Pico 實測 counters 分辨。多人 pad 未接；Stage 2+ scene 未接入（HUD code >=0x9FFF 需先擴 compact entry 編碼）；PAL 未驗證。

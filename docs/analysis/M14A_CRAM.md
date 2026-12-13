# KotR 32X M14A — CRAM 增量上傳回歸調查與修復

日期：2026-12-13。整合樹副本 `work/m14a/`（由 `work/m13int/` 複製）。
ROM `work/m14a/kotr32x_m14a.32x`，SHA-1
`1ba3528d6d45b64b09a12d0211e8e987e0cd2416`，verify ALL PASS。
私人研究、非商業、不可散布；`knights.zip` SHA-1 不變
（`06fa095f6098ea1cc3976c4da96d1d2453366b99`），WoF_32X 未修改，
聲音/PWM/OKI 未動（drop-echo 維持 定案）。

## 症狀（PicoDrive 2.05 實測 M13）

人物移動消失、HUD 區 U 字形重複、sprite 只剩劍和腳。

## 根因證據

### 1. HUD U 字形重複：HUD index cache 與 PWM HIST 位址重疊（確定）

M13A 新增的 `HUD_IDX_CACHE` 在 `GFX_RAM+0xA200`
= `0x0603E200..0x0603E9FF`（u32[512]），與 `sh2/pwm_oki.c` 的
`HIST`（`0x2603E800`，128 x u16 SFX cmd 計數）重疊。M13A 註解以為
PWM queues 只佔 `+0xA000..0xA104`，漏了 HIST 在 `+0xA800`。
每次 `pwm_queue_sfx()` 的 `HIST[cmd]++` 都改寫一個 cache entry：
偶數 cmd 改低半字（body idx+1 漂移）、奇數 cmd 改高半字（code
不符、重新查表）。hash 落在 entry 384..447 的 HUD code（約 1/8）
字形 body 隨 SFX 次數漂移成錯誤字形；同 code 的多個 cell 一起
變成同一個錯誤字形，即「U 字形重複」。PicoDrive 不模擬 SH-2
cache，master 的 cache-through HIST 寫入 slave 立即可見；MAME
截圖未見是 cache/時機掩蓋（M11/M12 教訓同型）。

### 2. 人物消失/只剩劍和腳：增量上傳標記可永久擱置 slot（機制）

M13A `cram_upload(used, epoch)` 只上傳 `[UP_N, used)`，並無條件
把 `UP_N/UP_EP` 標記為已上傳。它假設被標記的 slot 必定已進硬體
CRAM 且永遠有效。以下任一情況都會讓 slot 永久未上傳、之後永不
重試（後續上傳從 UP_N 開始）：上傳落在 display/PEN 拒絕區
（實機；god 跑 cram_late=3 已有量級）、slave vblank 上傳與 master
vint 上傳競態讀到舊 UP_N/EPOCH、epoch 過期。未上傳 slot 的
CRAM 值為 0（無 priority bit15），sprite 被 MD 背景 plane 蓋掉
= 身體消失；較早/較晚分配且成功上傳的劍、腳等物件仍可見，
與症狀吻合。另 slave 在 vblank 內先上傳 CRAM 再寫 FS 立即 flip，
違反 M12 明文紀律（「Never write FS during vblank: frame could
show for a frame with the old CRAM」）：PicoDrive 在 vblank 寫 FS
立即 SwapDRAM、CRAM 寫入觸發 DrawSync，slot reset 後舊 FB 會
以新 palette 顯示；master 又在 FS 變化前先上傳，同樣暴露舊 FB。

## 修復（work/m14a/sh2/render_gfx.c 為主）

保留 M13 全部其他修復（CRAM 持久分配、camera coherence、static
skip、compact packet、滑動視窗、HUD 5/6、F020 跳過、warning
fast-forward），只回退兩個 M13A 機制到 M12 PicoDrive 實證紀律：

1. **全量 CRAM 上傳**：master 在 flip 完成、FS 已變化、仍在
   vblank 時上傳完整 256-slot shadow；刪除 UP_N/UP_EP 標記。
   任何漏上傳在下一次 flip 自癒，used 之外的舊 epoch 殘色一併
   清除。持久分配保留，slot 意義跨幀穩定不變。
2. **Slave flip defer**：render 在 vblank 完成時等到 display
   period 才寫 FS（`gfx_flip_defer` 計數），slave 不再上傳 CRAM；
   swap 在下個 blank 起點落地，master 隨後在同一 vblank 上傳。
   代價：約 15% render（M13D edge cram_slave=225/1442）多一幀
   sprite 年齡；camera coherence 不受影響（camera 仍在 flip
   完成時以該 packet 發佈）。
3. **HUD cache 移位**：`HUD_IDX_CACHE/HUD_GRP_SLOTS/HUD_GRP_DONE`
   移到 GRP_SLOTS（結束 +0x2620）與 SPR_LUT（+0x3400）之間的
   空隙 +0x2800..+0x321F，不再與 PWM queues/HIST 重疊。
4. ROM/標題改名 M14A（build.sh、run_mame.sh、tools/verify.py、
   sh2/main_m10.c boot card、md/boot.s）；新增 probe_m14a.lua
   （probe_m13d + flip_defer/flip_wait_fs FINAL 欄位）。

.hot 13,504 -> 13,328 B（-176），rom..OKI gap 268 -> 444 B。

## MAME 驗證

| 跑次 | 幀數 | 結果 |
|---|---:|---|
| edge bot | 6,600 | render=flip=1,457（M13D 1,442，defer 未降 render 率）、cram_slave=0、flip_defer=216、flip_wait_fs=2、cram_reset=6、cram_late=1、visbad=1（進場轉場，同 M13D）、hud_miss=32、warn_skip=554；missed/dbg/gfxbad/sndqdrop=0 |
| 自然排程（probe_m13a） | 2,700 | render=flip=479（M13D 480）；窗 2000–2399 camera 變動 16 幀、BG 捲而 sprite 凍結 0、cram_late/defer 外溢 0（defer 33→48 為正常 defer 計數）、cram_used=162、missed/dbg/gfxbad=0 |

cram_late=1（edge）：一次 flip 完成時 vblank 已結束才上傳。
全量上傳下此為自癒型事件（下一次 flip 必重傳全部 slot），
不像增量標記會永久擱置；PicoDrive CRAM 寫入不拒絕、只
DrawSync，實機 PEN 拒絕也由下一次 flip 修正。
截圖 `work/m14a/m14a_nat_mid.png`、`m14a_edge_last.png`：
人物身體完整、HUD 名字/INSERT COIN 完整無重複字形。
log：`work/m14a/m14a_edge.log`、`m14a_nat.csv`、`build_m14a.log`。

重跑：`bash build.sh`、
`BOT=edge PROBE=probe_m14a.lua bash run_mame.sh 115 m14a_edge.log m14a_edge.wav snap_m14a_edge edge 6600`、
`WIN0=2000 WIN1=2399 PROBE=probe_m13a.lua bash run_mame.sh 50 m14a_nat.csv m14a_nat.wav snap_m14a_nat "" 2700`。

## 未驗證

PicoDrive/實機需 重測：本機無 PicoDrive，MAME 掩蓋
flip/CRAM 時序與 cache 別名（本次兩根因皆屬此類）。若 M14A 在
PicoDrive 仍有身體消失，下一嫌疑是 compact packet/static skip
與 Pico SH-2 poll 同步的交互，需 Pico 實測 counters 才能分辨。

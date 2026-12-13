# Knights of the Round 32X — Milestone 8 子任務 D：Z80 YM2612 播放器原型

日期：2026-12-12。私人研究、非商業、不可散布；只用 的
`knights.zip`（結束 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，
未修改）。WoF_32X 原始檔未修改（僅讀 `p1/md/snd.c`、`boot.s` 文字對照
命令通道，未建置/執行其程式）。產出在 `work/m8snd/`，WAV 僅供。

## 結論先行

- **Z80 播放器原型完成並在 Z80 模擬器驗證**：cmd01 Stage 1 主題
  intro+loop+10 秒重複，YM 寫入序列與串流解碼**逐筆完全一致**
  （8,329 筆，spread 版）、OKI ring 事件 2,024 筆完全一致（含 tick
  時間戳）、bank 跨界放置、jingle 結束、pause/resume/stop 皆通過。
- **flush burst 有解且已實作**：離線 spread 轉換把每 tick YM 寫入壓到
  ≤56（原 135–182），30 首全數通過 key-on 暫存器 snapshot + OKI
  序列等價驗證；播放器本身不需改，wait-debt 追趕作第二道防線。
  spread 版最大寫入遲延 0.74 tick（raw 版 2.18 tick）。
- **時序預算充足**：實測 173 Z80 cycles/YM 寫入；最壞 tick
  56 寫入 ≈9,688 cycles + IRQ/OKI/mailbox ≈10,500 / 14,336
  （73%）。平均寫入率最高 194/s，遠低於上限。
- **cmd09 替代版串流未能產出**（見 §7）：bundle 目前是現行版
  （丟 ch5/ch6），替代版（保留八度 ch5、丟 ch3）需重錄重跑
  OVERRIDES，M7 錄製已刪除。切換方法與可逆性已寫明，播放器與
  spread 工具對兩版無差別，換版只需換一首串流 + index。

## 1. 架構設計

```
CPS latch 寫入 (SH-2 translated code, 0x800181/189)
  -> SH-2 runtime 記錄 -> COMM 暫存器 -> MD 68000 snd_cmd 等價層
  -> Z80 mailbox (busreq 寫 cmd+seq) -> Z80 播放器 (YM2612 6ch)
  -> OKI 事件 ring (Z80 RAM) -> 68000 轉送 -> SH-2 PWM 混音 (OKI ADPCM)
```

分工理由：YM2612 只能由 Z80（或 68000）存取，32X SH-2 碰不到；
OKI 樣本播放走 32X PWM（M7 定案，約 240KB 打包），SH-2 混音。
Z80 只做串流解碼 + YM 寫入 + OKI 事件轉發，負載低（§5）。

### Tick 來源：YM2612 Timer B IRQ

串流 tick = 4.00498ms（YM2151 Timer B：1024×14/3.579545MHz）。
MD YM2612 Timer B 單位 = 288/YM clock：

| | YM clock | 單位 | 目標比 | base count | Bresenham frac | 平均誤差 |
|---|---|---|---|---|---|---|
| NTSC | 7.670453MHz | 37.547µs | 106.667 | 106 (TB=150) | +171/256 | +12ppm |
| PAL | 7.600489MHz | 37.892µs | 105.694 | 105 (TB=151) | +178/256 | +15ppm |

IRQ handler 每 tick 以 Bresenham 相位累加決定下個 TB 值（base 或
base+1），寫 0x26 + 0x27（RST B|EN B|LOAD B = 0x2A，保留串流的
CH3 mode bits）。Tempo 誤差 <0.002%，61.6 秒 loop 漂移約 0.8ms。
Region 由 68000 在釋放 Z80 reset 前寫入 mailbox（PAL 機器維持
絕對 tempo，不跟著變慢）。Z80 每 tick 預算：NTSC 14,336 cycles
（3.579545MHz）、PAL 14,205 cycles。

IRQ 與主迴圈的 YM 存取衝突：handler 也寫 YM（0x26/0x27），主迴圈
每組 addr+data 寫入以 DI/EI 包住保持原子；handler 延遲 ≤ 一組
寫入（約 40 cycles）。VBlank IRQ 與 Timer B 共用 Z80 INT 線：
handler 先讀 YM status bit1（Timer B flag），非 timer 則計 frame
counter 後離開。串流的 0x27 寫入（flush 時值恆 0x00）由播放器
攔截 OR 上 timer bits，不會停掉 tick。

### Wait-debt 追趕（burst 第二道防線）

IRQ 只遞增 `pending_ticks`；主迴圈解碼事件、遇 wait opcode 才
消耗 pending。若 burst 處理跨 tick，pending 累積，後續 wait 被
立即消耗直到追上——tempo 不累積漂移，只有 burst 當下 key-on
最多遲延 burst 長度。raw 串流實測最大遲延 2.18 tick、p50 0.10
tick；spread 串流最大 0.74 tick（§4）。

### Z80 RAM 佈局（8KB，68000 開機上傳）

| 位址 | 用途 |
|---|---|
| 0x0000 | entry；0x0038 IRQ handler |
| 0x0100 | 播放器程式（898 bytes 含 padding） |
| 0x0D00 | REGTAB page（code→YM reg，page-aligned 查表） |
| 0x0E00 | PORTTAB page（code→port offset 0x00/0x02） |
| 0x0F00 | 歌曲 index 30×8B |
| 0x1000 | vars（pending/wait/bank/loop/tick/phase…） |
| 0x1E00 | OKI ring 64×4B；stack top 0x1E00 |
| 0x1F00 | mailbox（68000 可見 0xA01F00） |

歌曲 index entry（8B，ROM 打包時產生）：start_bank、start_ptr
（0x8000–0xFFFF window 內）、loop_bank、loop_ptr、flags
（bit0 loop、bit7 invalid，如 cmd 0x15 無聲）。串流放卡帶 ROM，
Z80 以 32KB bank window（0x8000–0xFFFF，bank reg 0x6000，
9 bits LSB-first、RRA 寫入）讀取；指標跨 bank 自動切換，
opcode/value 跨邊界亦正確（host 驗證 §6，含此 bug 的發現與修正）。
**整合約束**：BGM bundle（348KB）+ OKI（240KB）須放在 Z80
window 可達且不被 SSF bank 切換換掉的區域（建議前 4MB 固定區
或 pin 住的 bank）；bank 欄位 8 bits 對應 68k 位址 ≤8MB。

### 命令通道（比照 WoF sound latch）

WoF 路線（讀 `p1/md/snd.c`）：SH-2 經 COMM8（0xA15128）送
`0x4000 | pan<<9 | code`，MD 68000 `snd_cmd()` 分派到 Mega-CD。
KotR 比照：CPS latch 寫入由 SH-2 runtime 轉 COMM 給 68000，
68000 分派：

- BGM 指令 0x00–0x1E → 寫 Z80 mailbox（busreq → cmd+seq → busrel），
  Z80 每 tick 在 wait/idle 迴圈 poll seq，ack 後執行。指令延遲
  ≤1 tick（4ms）+ busreq 停頓。cmd 0x15（無聲）index 標 invalid，
  播放器當 stop 處理。
- OKI SFX/語音（指令 0x20+ 的 phrase 類）→ 68000 直接轉 SH-2
  PWM，不經 Z80（與 BGM 鼓共用 4 voice，busy-ignore 仲裁同 M7 §4）。
- YM 合成 SFX（借槽）→ 未來經 mailbox 擴充指令，Z80 需 shadow
  暫存器還原被借聲道；本原型未實作，介面預留（0x20–0xEF ack-only）。
- 控制指令：0xF0 stop、0xF2 pause（tick 凍結，OKI 時間戳連貫）、
  0xF3 resume 已實作；0xF1 fade 為預留（需 TL shadow 逐 tick
  衰減，串流格式 0xCC+ 保留區配合）。

Mailbox 欄位：+0 cmd、+1 seq、+2 ack、+3 region、+4 oki_head
（Z80 寫）、+5 oki_tail（68000 寫）、+6 status（現行 cmd 或
0xFF stopped）、+7 ring overflow flag。

### OKI / PWM 介面

串流 0x1D（trigger phrase+chan/vol）、0x1E（stop mask）由 Z80
寫入 ring entry（4B：phrase（bit7=stop）、chan/vol、tick_lo/hi，
tick 為歌曲開始起算）。68000 在 idle/vblank 迴圈 drain ring
（最壞 6 事件/frame，64 entry ring 可容忍約 10 frame 延遲；
overflow 時覆寫最舊並設 flag+計數），經 COMM 轉 SH-2。
SH-2 以 tick 時間戳排程 PWM 觸發：歌曲 epoch = 68000 送出
BGM 指令時刻 + 固定偏移（建議 2 frame 緩衝），鼓點相對 BGM
的同步由 tick 時間戳保證，不受轉送 jitter 影響；Z80 tick 與
SH-2 時鐘同源 master clock，比例固定、無長期漂移。PWM 混音
規格沿 M7 §4（ADPCM 7,576Hz、4 voice、busy-ignore、≥22kHz
升採樣）。本原型只驗證 ring 事件序列與時間戳，PWM 混音未做。

## 2. 串流解碼

格式 v1 不變（M7C 定案）。YM 寫入路徑：code 查 REGTAB/PORTTAB
兩張 page-aligned 表得 reg 與 port，DE=0x4000/0x4002 直接寫
addr/data。0x27 攔截、0x1F reserved 跳過、END 依 flags 跳
loop_ptr 或 stop（key-off 全聲道 + DAC/LFO off）。新歌開始先
key-off 全聲道再播 flush，避免殘響。YM busy：addr→data 間隔
加 1 NOP、寫入間隔由解碼路徑自然拉開（173 cycles/寫入）；
**未驗證**實機 busy 時序，整合時以模擬器/實機確認，必要時
改 poll busy flag（約 +20 cycles/寫入，預算仍足）。

## 3. Flush burst 量測（30 首）

- start flush 恆 135 寫入/tick；loop flush 152–182/tick
  （含 loop 點同 tick 音樂事件）；flush 外最壞 tick 45 寫入，
  p99 約 7–18。平均寫入率最高 194/s（cmd1c）。
- shadow dedup 單獨不夠：loop flush 去重後仍剩 11–126 寫入。
- 純 forward 攤開不夠：多數聲道在 loop 點 ±2 tick 內 key-on，
  deadline 太緊（cap 48 時 overflow 大量）。

## 4. Spread 轉換（v1 → v1p，離線、播放器不變）

`m8_spread.py`，規則：

1. Loop flush 寫入若 loop-end 與 intro-end 狀態都已正確 → 刪除
   （first entry 狀態 = flush 值，repeat 只需修 loop-end 漂移）。
2. 其餘 loop-tick timbre 寫入可向後移到 loop tail（聲道 idle
   ≤12 tick、sounding ≤3 tick，尾音擾動 ≤12ms；且須在該 reg
   最後寫入與該聲道最後 key-on 之後）或向前移到 deadline
   （該聲道下個 key-on / 同 reg 下個寫入，較早者）之前。
   向後移僅限 first entry 值已正確者（tail 在 first entry 前
   未執行）。
3. Start flush 可移到 3-tick pre-roll（歌曲延遲 12ms 開始）
   或向前到 deadline（上限 tick 12）。
4. Key-on/off、OKI、global 寫入永不移動；greedy
   earliest-deadline 排程，cap 56 寫入/tick。

結果（`m8_spread_all.txt`）：30 首全部 max_load ≤56、overflow 0、
key-on snapshot 等價（intro+3 圈，含 globals）、OKI 序列等價。
附帶發現：cmd0a 原串流 flush 排序在 loop-tick key-on 之後
（tick rounding），raw repeat 時該音以 loop-end 音色 key-on；
spread 版修回 flush 音色（snapshot 驗證以 first-entry 為期望值）。
體積變化小（cmd01 20,659→20,582B）。建議 M8 打包時 30 首全
轉 spread 版，bundle index loop_offset/loop_tick 同步更新。

## 5. 時序預算

實測（模擬器，cmd01）：173 cycles/YM 寫入（write-to-write
中位數，n=5,711）。IRQ handler 約 280 cycles/tick（2%）。
OKI 事件約 180 cycles/筆（最壞 6/tick）。

| 情境 | 寫入/tick | cycles | 佔 tick |
|---|---|---|---|
| 平均（最高寫入率歌曲） | ~0.8 | ~140 | 1% |
| p99 tick | 7–18 | 1,200–3,100 | 8–22% |
| flush 外最壞 tick | 45 | 7,785 | 54% |
| spread cap 最壞 tick | 56 | 9,688（+IRQ/OKI ≈10,500） | 73% |
| raw loop flush（cmd10） | 182 | 31,486 | 220%（wait-debt 追趕） |

上限估計：(14,336−800 保留)/173 ≈ 78 寫入/tick 可持續；
cap 56 留 28% 餘裕給 SFX 借槽與 fade 未來擴充。

## 6. Host 驗證（`m8_host.py`，Z80 模擬器 + mock YM/bank/mailbox）

| 測試 | 結果 |
|---|---|
| cmd01 raw，intro+loop+2,500 tick | YM 8,458/8,458 逐筆一致；遲延 p50 0.10、p99 1.67、max 2.18 tick；OKI 2,024 筆齊（burst 期間時間戳遲 1–2 tick） |
| cmd01 spread，同上 | YM 8,329/8,329 一致；遲延 p50 0.10、p99 0.56、max 0.74 tick；OKI 2,024 筆含時間戳完全一致；ring overflow 0 |
| cmd01 spread 放在 bank3 尾跨 bank4 | 序列/OKI 完全一致（6000 tick） |
| cmd1e jingle 播完 | status=0xFF、playing=0 |
| pause 200 tick / resume / stop | tick 凍結（999→1000，指令生效延遲 1 tick）、pause 期間無串流寫入、resume 後續播、stop 後 status=0xFF |

驗證過程抓到兩個真 bug（已修正）：(1) bank 設定 RRCA 使 bit8
被 bit0 污染（bank 3→259），改 RRA+carry 清零；(2) opcode 在
bank 最後一 byte 時 value fetch 讀錯 bank，decode fetch 加
wrap 檢查（+10 cycles/寫入，預算已含）。

WAV 對照（`m8_synth.py`，自寫近似 FM 合成，非 ymfm；FM-only
無 OKI 鼓）：`cmd01_player_synth.wav` 62.0s RMS 5,386 peak
18,021；M6 參考（ymfm 含鼓）62.13s RMS 2,815 peak 16,138。
頻譜圖 frame 相關性 lag0 = 0.467（中位數 0.413），音高/時間
對齊；envelope 相關性低（0.12）因參考含鼓點且近似包絡較
持續。結論僅作「播放器輸出可聽、音符正確」sanity check，
不宣稱音色準確；正式試聽應以 spread 串流經 ymfm 或實機為準。

## 7. cmd09 兩種丟法（待 選，M8 採用替代版標示可逆）

現況：bundle `kotr_bgm6.bin` 的 cmd09 是**現行版**（丟 ch6 echo
+ ch5 部分八度，kept mask 0b10011111，串流 26,101B）。M8 採用
**替代版**（保留八度疊音 ch5、丟 ch3，kept 0,1,2,4,5,7）為
預設，**可逆、待 試聽確認**（M7 已產 alt 試聽 WAV/MP3：
`cmd09_c_6ch_alt_ym2612.wav`）。

替代版串流本次**未產出**：M7 錄製（/tmp/m7snd/rec）已刪除，
現行串流不含 ch5 資料、無法反推。切換方法（任一版皆同）：
`m7_final.py` 的 `OVERRIDES[0x09]` 改為 `([6, 3], 'echo ch6 +
drop ch3, keep octave ch5')` 後重跑——需先重錄 cmd09（sndref
300 秒，或用已知 intro 15.299s/loop 64.72s 只錄約 85 秒並
繞過 loop 偵測）。產出後以 spread 轉換、換 bundle 內 cmd09
串流與 index entry（kept/drop mask 標明版本）即可，播放器與
index 格式不變。cmd10/0x16 的第二 drop 判斷題同理可換。

## 8. 未驗證與下一步

未驗證：32X/MD 實機與模擬器整機執行、YM2612 busy/timer 語意
（LOAD 重寫行為、flag 清除）、bank reg bit 順序實機確認、
68000 busreq/mailbox 整合與 COMM 通道仲裁、SSF bank pinning、
SH-2 PWM OKI 混音與 epoch 同步實測、LFO 逐曲校準（串流恆
0x22=0x0B）、fade/tempo、YM SFX 借槽與 shadow 還原、
PAL 實機 tempo。

下一步建議：(1) 30 首 spread 轉換 + 新 bundle/index 產生器
（含 cmd09 替代版，待重錄）；(2) MD 68000 側：Z80 上傳、
mailbox 送指令、ring drain 轉 COMM；(3) SH-2 PWM OKI 混音
原型以 ring 時間戳排程；(4) 模擬器整機驗證 cmd01 聲音。

## 9. 產出檔案（`work/m8snd/`）

- `kotr_z80_player.asm` / `.bin`（8KB RAM image，index 待打包填入）
- `m8_build.py`（組譯 + REGTAB/PORTTAB 產生；Z80 工具在
  `~/workspace/tools/pylibs`，pip `z80` 套件）
- `m8_spread.py` / `m8_spread_all.txt` / `cmd01_spread.bin`
- `m8_host.py` / `m8_host_report.json` / `cmd01_player_ym.txt`
- `m8_synth.py` / `cmd01_player_synth.wav`（僅供 試聽）

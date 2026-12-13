# Knights of the Round 32X — Milestone 6 子任務 C：聲音一首原型

日期：2026-12-12。私人研究、非商業；只使用 的 `knights.zip`
（SHA-1 結束時仍為 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，未修改），
WoF_32X 未修改（git 乾淨）。聲音定案純 32X 卡帶（2026-12-12 13:14），不走 CD。
WAV 僅供 試聽，不散布。未碰 harness / translator / 圖形檔案。

## 結論先行

- **代表曲 = Stage 1 主題，指令 0x01，loop 61.6 秒**（MAME latch 實測確認，
  見 §1；無 intro，loop 從開頭重複，音符序列 exact repeat 驗證）。
- **串流體積遠小於 M5 估計**：M5 的 1,000–1,250 寫入/秒中約 750/秒是
  timer reload housekeeping（reg 0x10/11/14 每 tick），音樂寫入只有
  **271/秒**，再扣重複寫入後更少。Stage 1 一個 loop 的 6 聲道串流
  **raw 18.6 KB / zlib 3.6 KB**；29 首音樂全錄量測推估總量
  **6 聲道 raw 約 263–423 KB、zlib 約 48–63 KB**（範圍來自 5 首
  loop 未 exact 確認的曲目，見 §3）——卡帶空間不是問題，不需壓縮也放得下。
- **Stage 1 的 8 聲道結構是「6 核心 + 2 echo」**：旋律+八度+旋律 echo、
  琶音+琶音 echo、和聲×2、低音。丟 echo 對（策略 1）不丟任何音高，
  只丟延遲殘響；動態竊取（策略 2）可救回 58% 的 echo 音符，
  代價是播放器複雜度與 181 次 echo 被截斷。**取捨待 試聽決定**（§5）。
- 三版 WAV（62.13 秒，含 0.5 秒尾巴，音量已 loudness-match）在
  `work/m6snd/`，檔名見 §5。

## 1. 選曲與指令確認

方法：MAME write tap 記錄 68000 對 sound latch 的寫入
（`work/m6snd/m6_latch2.lua`，重用 M5 bot，1P god/maxlevel 為狀態操控，
輸入為 ioport pulse）。Tap 實測位址為 **0x800180 / 0x800188**
（harness 文件寫的 0x800181/0x800189 是 byte 位址，tap 以 word 對齊呈現）。

實測序列（frame）：0xF0（coin）→ **0x00 標題** → **0x1A 選角** →
0x48（SFX）→ **0x1B 開始 jingle** → **0x01 Stage 1 BGM**（frame 1362）。
對照組：stage byte 寫 1（Stage 2）時該位置變 **0x02**，寫 2（Stage 3）變
**0x03**——即 Stage N 主題 = 指令 0x0N（至少 Stage 1–3 驗證）。
選 Stage 1 的理由：玩家第一首聽到的關卡曲、結構完整（8 聲道+OKI 鼓）、
loop 長度中上（61.6s），是體積與聽感的保守代表。

錄製：DynastyWars `dw/ref/sndref`（CPS1 Z80 + YM2151 ymfm + OKI6295
離線渲染器，/tmp 建置，ROM 只解到 /tmp）錄 240 秒 YM2151 暫存器串流
+ OKI 觸發。Loop 偵測：音符序列（聲道,KC）自第 9 個音符起與
61.63 秒處 exact repeat（5,148 個音符全同），OKI 鼓型同週期
（717 個觸發/loop 去重後）→ **loop = 61.60 秒，無 intro**。

## 2. Stage 1 聲道結構（一個 loop 實測）

| ch | 角色 | key-on | KC 範圍 | 關係 |
|---|---|---|---|---|
| 0 | 主旋律 | 114 | 0x44–0x58 | — |
| 5 | 旋律八度上 | 114 | ch0+0x10 | 與 ch0 同節奏（Δt≈8ms） |
| 7 | 旋律 echo | 114 | = ch0 | 同音高序列延遲約 0.31s、同音色（TL 略小） |
| 2 | 琶音/伴奏 | 491 | 0x44–0x5D | — |
| 6 | 琶音 echo | 491 | = ch2 | 同序列延遲約 0.21s、TL +5（較小聲） |
| 3,4 | 和聲對 | 68/67 | 互差 3–5 半音 | 同音色、同時發聲 |
| 1 | 低音 | 301 | 0x1E–0x2E | CON=0 |

- 全部聲道 RL=左右皆開（reg 0x20 高位元全 11）：**這首沒有立體聲
  寬度可丟**，echo 是單聲道延遲。M5「丟立體聲對」的損失在此曲不成立，
  損失的是延遲空間感。
- 同時發聲（key-on→key-off 區間，1ms 取樣）：8 聲道全開佔 40% 時間，
  ≥7 聲道佔 60%。核心 6 聲道全開佔 54%。
- OKI 鼓：phrase 1/2/3/4/5/6/7，觸發 1,436 次/loop（每鼓點驅動
  發兩個 OKI voice，含 stop 指令共 1,735 個 OKI 事件）。
  **stop 指令（0x08/0x10…）必須錄**：漏掉會使重觸發被「voice 忙碌」
  吞掉，鼓音量 RMS 差 37%（實測踩過，已修）。

## 3. 串流體積（實測，非估計）

編碼假設（DW fmsfx 式）：4.005ms tick 量化、wait byte（1–28 ticks）、
reg/val 各 1 byte、OKI 觸發 2 byte / stop 1 byte、同 reg 同值去重。
YM2612 bank bit 需在格式中占 1 bit（本估計以 2 byte/寫入計，不另加）。

Stage 1 一個 loop（61.6s）：

| 串流 | 事件數 | raw | zlib -9 | lzma -9 |
|---|---|---|---|---|
| 原版 8 聲道（邏輯串流） | 18,528 | 27.7 KB | 5.3 KB | 4.8 KB |
| 策略 1 丟 echo（6ch 烘焙） | 9,458 | **18.6 KB** | **3.6 KB** | 3.4 KB |
| 策略 2 竊取（6ch 烘焙） | 14,929 | 29.9 KB | 5.5 KB | 5.0 KB |

- 原始 YM 寫入 1,020/秒 = timer reload 750/秒（0x10/11/14，播放器
  自有 tick，不入串流）+ 音樂 271/秒；音樂寫入中 5,999/16,793 是
  同值重複寫入，去重後有效寫入約 175/秒。
- 策略 2 若改「存 8 聲道邏輯串流 + Z80 即時分配器」，體積回到
  27.7 KB raw / 5.3 KB zlib，烘焙版較大是因為音色 flush 事件入串流
  （4,611 次/loop，約 75/秒，Z80 即時做毫無負荷問題）。
  播放器總寫入率三策略皆 <250/秒，MD Z80（3.58MHz）綽綽有餘。

全曲目：29 首音樂指令（0x00–0x1E 除 0x15）各錄 170 秒，
音符序列 loop 偵測（`work/m6snd/m6_all.py`，表在
`work/m6snd/m6_all_cmds.csv`）：

- 18 首 exact loop 確認（match ≥0.97），loop 10.0–119.1 秒
  （標題 0x00 = 114.2s、Stage 2 0x02 = 115.1s 最長）；
  6 首短曲/jingle（0x0B/0x0C/0x14/0x1B/0x1D/0x1E，2.8–12.5s）；
  0x19 是 3.5s jingle 後 ch6 無聲 retrigger（KC=0/9），已修正計入。
- 5 首（0x09/0x0A/0x12/0x16/0x17）170 秒內無 exact loop：
  最佳候選週期 12.3–64.7s、match 0.70–0.94，顯示每圈有變化
  （或 intro+loop >170s）。以「存 1 圈 / 2 圈 / 全 170s」三種假設：
  6 聲道總量 raw **263 / 299 / 423 KB**，zlib **48 / 53 / 63 KB**。
  即使最悲觀（全存 170s）也不到 M5 估計下限（1MB）的一半。
- 附帶發現：0x0E 只用 6 聲道（ch6/7 全程無 key-on），原版即 6ch；
  各曲 key-on 分佈顯示 echo/齊奏配對型態普遍（見 CSV），
  但每首的「哪對是 echo」需逐首分析，不能假設固定丟 ch6/7
  （CSV 的 6ch 體積以固定丟 ch6/7 為 proxy，僅供體積估計）。

## 4. YM2151 → YM2612 映射（原型實作，`work/m6snd/m6_convert.py`）

沿用 DynastyWars fmsfx 已驗證規則，擴到 6 聲道：

| 項目 | 規則 |
|---|---|
| Operator 順序 | OPM M1 M2 C1 C2 = OPN S1 S3 S2 S4，reg stride 8→4 |
| FB/CON（0x20） | → 0xB0，RL → 0xB4 pan 位元 |
| PMS/AMS（0x38） | → 0xB4 AMS/FMS（AMS 直接對應，PMS→FMS，近似） |
| KC/KF（0x28/0x30） | pitch p = 半音×64+KF，768 項 F-number 表（OPN clock 7.670MHz）→ block/F-num 寫 0xA4/0xA0 |
| DT1/MUL、TL、KS/AR、D1R、D2R、D1L/RR | 格式相同直接搬（D1R mask 0x9F、TL mask 0x7F） |
| DT2（+600/781/950 cents） | OPN 無對應：共同偏移 + 最近 MUL 近似（fmsfx 法）。全曲目 DT2 非零寫入僅 67 次（170s×29 首），影響極小；Stage 1 僅 ch2/ch6 op0 DT2=1 |
| Key-on（0x08） | → 0x28，opmask 左移 1，聲道碼 0,1,2,4,5,6 |
| LFO（0x18/19/1B） | → OPN 0x22 enable+freq idx 3（近似，未逐曲校準速率/深度） |
| Noise（0x0F） | 全曲目從未啟用（0 次），不需處理 |
| 包絡速率 | 同值搬移；OPM/OPN 時鐘比造成的速率差未校正（DW 先例同法，聽感待 確認） |
| OKI 鼓 | 觸發+stop 事件入同一時間軸串流；PCM 路徑（PWM vs DAC）不在本原型範圍，WAV 以 sndref 同法 ADPCM 解碼混音 |

渲染：`work/m6snd/m6_render.cpp`，ymfm YM2151（原版）/ YM2612（策略版）
+ OKI 解碼，44.1kHz 立體聲。驗證：原版重播 RMS 2814 vs sndref 直錄
2825（差 0.4%），FM-only RMS 489 vs 490——串流重播忠實。
策略版 FM gain 以 loudness-match 校準（drop 版 FM RMS 對齊原版，
gain 0.493 vs 原版 0.35，兩策略同 gain，OKI gain 三版相同），
避免「大聲者勝」的試聽偏誤；peak 三版皆 <16,800，無削波。

近似程度明示：策略版是真 YM2612 合成（非 YM2151 mute），但
LFO 速率/深度、包絡時鐘比、DT2、AMS 深度為近似；MD 實機
YM2612 DAC 階梯失真與類比濾波不在 ymfm 模型內。

## 5. 策略比較與試聽檔

| | (a) 原版 8ch | (b) 策略 1 丟 echo | (c) 策略 2 動態竊取 |
|---|---|---|---|
| 檔案 | `cmd01_stage1_a_orig8_ym2151.wav` | `cmd01_stage1_b_6ch_drop_echo_ym2612.wav` | `cmd01_stage1_c_6ch_dynamic_steal_ym2612.wav` |
| 音符播放 | 1,769/1,769 | 1,162（核心全保留） | 1,512（核心全保留 + echo 350/607） |
| echo 保留 | 607 | 0 | ch6 琶音 echo 290/492、ch7 旋律 echo 60/115；其中 181 個中途被核心截斷（ch6 174、ch7 7） |
| 串流 raw/zlib | 27.7K / 5.3K | 18.6K / 3.6K | 29.9K / 5.5K（烘焙）或 27.7K/5.3K（即時分配） |
| 播放器複雜度 | — | 最低（固定映射） | 中（分配器+音色 flush diff，約 75 額外寫入/秒） |

策略 2 分配規則：核心 ch0–5 有 home slot；echo 音符借用當下
idle 的核心 slot（優先已載入該 echo 音色的 slot）；核心 key-on
搶回自己的 slot 並截斷 echo。Echo 救回率 58% 的原因是核心
duty cycle 高（旋律/八度/echo 各約 90%、琶音 76–78%）。

給 的試聽建議（不代決）：
- 先聽 (a) 對 (b)：差異應集中在「空間感/厚度」而非旋律完整性；
  若 (b) 聽起來只是略乾，策略 1 的簡單與體積優勢很划算，
  且可用 YM2612 pan 把旋律/八度微分左右補寬度（原版全置中，
  這是免費的補償空間，本原型未做以免混淆比較）。
- 再聽 (c) 對 (b)：注意 echo 進出是否造成「忽有忽無」的
  不穩定感（181 次截斷多在琶音 echo，短音符截斷可能不易察覺；
  旋律 echo 只救回 52% 且 7 次截斷）。
- 混合選項（未做 WAV）：只丟琶音 echo ch6、旋律 echo ch7 走竊取；
  或核心改「旋律+八度合併」省一槽給 echo 常駐。聽完三版若
  覺得 echo 重要但竊取不穩，再做混合版對照。
- 提醒：音樂占滿 6 聲道時，9 個 YM 合成 SFX 需借槽（街機原版
  SFX 與音樂共用 YM2151、驅動有優先序）；策略 2 的分配器可
  順便仲裁 SFX，策略 1 則需另加借槽邏輯——這是策略 2 的
  隱藏收益，決策時請一併考慮。

## 6. 產物與未驗證事項

產物（`work/m6snd/`）：三版 WAV（上表）、`m6_convert.py`（轉換+策略）、
`m6_render.cpp`（渲染器）、`m6_all.py` + `m6_all_cmds.csv`（全曲目量測）、
`m6_latch2.lua` + `m6_latch.log`（latch 確認）。ROM 解壓與中間串流
只在 /tmp，未保留遊戲資產。

未驗證：5 首無 exact loop 曲目的真 loop 點；每首 echo 對身分
（逐首分析）；LFO/包絡速率校準；MD Z80 播放器實作與實機聽感；
OKI PCM 路徑（PWM/DAC）與鼓同步；YM SFX 借槽；fade/tempo 控制
指令（0xF0–0xFF）對應。下一步建議：試聽定策略後，
逐首做 echo 對分析 + 6ch 串流產生，再寫 MD Z80 播放器。

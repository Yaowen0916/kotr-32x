# Knights of the Round 32X — Milestone 7 子任務 C：聲音串流全量產出

日期：2026-12-12。已試聽拍板：丟 2 個 echo 聲道、保留 6 核心聲道
YM2612 合成、純卡帶不走 CD。私人研究、非商業；只使用 的
`knights.zip`（結束時 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，
未修改），WoF_32X 未修改，未散布 ROM／樣本／成品。WAV 僅供 試聽。
原始錄製（/tmp，30 首 × 300 秒 YM2151/OKI log）parse 後已刪除。

## 結論先行

- **30 首全量產出完成**（指令 0x00–0x1E 除無聲的 0x15；M6 報告寫「29 首」
  是筆誤，CSV 實際 30 列，本次 30 首全做）。串流在 `work/m7snd/`：
  `kotr_bgm6.bin`（bundle+索引，347,728 bytes）、`streams/cmdXX.bin` ×30、
  `m7_streams.csv/json`（逐首表）、工具 `m7_lib.py`/`m7_build.py`/`m7_final.py`。
- **5 首「無 exact loop」全部解開**：都是 intro+loop，M6 的 170 秒＋
  無 intro 假設漏掉。300 秒錄製＋intro 搜尋後 match ≥0.999：
  0x09 intro 15.3s/loop 64.72s、0x0A 8.27/33.16、0x12 9.88/30.76、
  0x16 41.99/27.68、0x17 12.03/12.30。串流存 intro＋1 圈，loop 點在索引。
- **echo 身分逐首辨識，不能固定丟 ch6/7**：序列對齊（音高含 KF detune）
  證明多數歌曲有 2–3 個 echo 聲道（延遲 0.13–0.42s、同音色、TL 較大），
  位置遍布 ch4–ch7；部分歌曲是 1 echo＋1 八度/齊奏。逐首 drop 見下表。
  被丟音符 6,656 個中 98.3% 的 pitch-class 在保留聲道 ±0.6s 內有對應
  （同音高 91.1%，差額主要是八度聲道）；核心音符保留率 100%（round-trip
  解碼 key-on 計數逐首與原曲 kept 聲道完全一致，OKI 觸發數亦然）。
- **體積**：raw 總計 **346,760 bytes**；逐首 zlib 合計 78,509；
  bundle 整體 zlib **65,928** / lzma **53,088**。對照 M6 推估
  raw 263–423KB（落在範圍內）、zlib 48–63KB（bundle zlib 略高於上限，
  lzma 在範圍內）。差異來源：5 首 intro 全存、串流自帶 start/loop
  timbre flush、OKI 觸發含 chan/vol byte（M6 proxy 只算 2 bytes）、
  port bit 正式編碼、30 首非 29 首。raw 347KB 直接放卡帶亦可，
  壓縮非必需。
- **OKI 打包定案**：78 phrase 在 ROM 內無重疊、無間隙、依 id 連續鋪滿
  0x400–0x3A916，打包資料 **238,871 bytes**（M5 的 238,793 差在 end
  是否含入；sndref 播放含 end byte）。格式與索引見 §4，未產出樣本檔。

## 1. 方法

錄製：DynastyWars `dw/ref/sndref`（CPS1 Z80＋YM2151 ymfm＋OKI6295，
/tmp 建置，ROM 只解到 /tmp）逐首錄 300 秒 YM2151 暫存器＋OKI 事件。
Loop 偵測：音符序列（聲道,KC）window-hash 候選週期＋intro 搜尋，
要求 match ≥0.999、intro <1.5 週期、錄製含 intro＋2 圈以上；
取最小週期。Echo 辨識：逐對聲道 index 對齊序列比對音高
（半音×64+KF，detune <0.25 半音視為同音——實測 echo detune
−5/64～+9/64 半音，KC code 差 ±1 是 detune 的假象），
輔以延遲方向、TL（echo 較小聲）、音色差。Drop 規則：echo >
齊奏 > 八度 > pitch-shift echo；同級丟較小聲者；來源聲道永不丟；
3 個 echo 時保留最響的一個。轉換沿用 M6 §4 映射規則
（`work/m6snd/m6_convert.py`），泛化為任意 kept 聲道集合。

串流格式 v1（`m7_build.py` docstring）：tick 4.005ms；
0x00 END（loop 跳索引 loop_offset）、0x01–0x1C wait、
0x1D OKI 觸發（phrase＋chan/vol）、0x1E OKI stop mask、
0x20–0xC7 YM2612 寫入（code=0x20+slot×28+rtype，port 由 slot 推導，
2 bytes/寫入）、0xC8–0xCB 全域暫存器（LFO/mode/key-on/DAC）、
0xCC+ 保留（fade/tempo）。串流開頭與 loop 點各有全聲道
timbre+pitch flush，loop 自足、不依賴前段狀態（flush burst
最多 182 寫入/tick，Z80 播放器需在 4ms 內消化或預先攤開，
見 §5）。Bundle：`K7BG` header＋30×32-byte 索引
（cmd/kept mask/drop mask/offset/length/loop_offset/loop_tick/
total_ticks）＋串流；索引 offset 已驗證與逐首檔 byte-identical。

## 2. 逐首結果

| cmd | 型態 | intro s | loop s | drop（理由） | raw | zlib |
|---|---|---|---|---|---|---|
| 00 標題 | loop | 0.24 | 114.22 | ch7 echo of ch3 (0.159s)、ch0 八度 of ch5 | 30,888 | 4,807 |
| 01 Stage1 | loop | 0.03 | 61.61 | ch6 echo of ch2 (0.207)、ch7 echo of ch0 (0.306) | 20,659 | 3,877 |
| 02 Stage2 | loop | 0.04 | 115.06 | ch6 echo of ch3 (0.339)、ch5 echo of ch0 (0.370) | 40,505 | 6,194 |
| 03 Stage3 | loop | 0.03 | 63.39 | ch7 echo of ch2 (0.314)、ch6 八度 of ch0 | 13,419 | 3,763 |
| 04 | loop | 0.04 | 35.95 | ch5 echo of ch0、ch6 echo of ch4 | 9,462 | 2,688 |
| 05 | loop | 1.89 | 22.33 | ch4 echo of ch2、ch5 echo of ch0（保留 echo ch6） | 6,329 | 1,889 |
| 06 | loop | 0.03 | 51.99 | ch5 echo of ch0、ch6 八度 of ch0 | 20,240 | 3,915 |
| 07 | loop | 0.03 | 89.98 | ch6 echo of ch3、ch7 echo of ch0 | 26,416 | 4,577 |
| 08 | loop | 0.90 | 35.48 | ch7 echo of ch3、ch6 echo of ch4 | 13,306 | 2,648 |
| 09 | intro+loop | 15.30 | 64.72 | ch6 echo of ch0（loop match .989）、ch5 部分八度 * | 26,101 | 7,215 |
| 0A | intro+loop | 8.27 | 33.16 | ch5 echo of ch3、ch7 echo of ch1（保留 echo ch6） | 8,345 | 3,113 |
| 0B | jingle 13.3s | — | — | ch4 echo of ch0、ch5 echo of ch1 | 2,739 | 1,401 |
| 0C | jingle 6.6s | — | — | ch5 echo of ch0、ch7 齊奏 of ch2 | 1,753 | 1,073 |
| 0D | loop | 0.90 | 13.84 | ch7 echo of ch2、ch0 八度 of ch6 | 6,120 | 1,625 |
| 0E | loop | 0.03 | 10.01 | ch6/ch7 無聲（原版即 6 聲道，全保留） | 4,517 | 1,601 |
| 0F | loop | 0.03 | 15.91 | ch7 echo of ch0、ch6 琶音 echo（TL30<ch2 的 27）† | 4,933 | 1,347 |
| 10 | loop | 0.50 | 119.14 | ch6 echo of ch5、ch2 和弦五音 * | 33,335 | 4,254 |
| 11 | intro+loop | 3.21 | 26.66 | ch4 echo of ch0、ch5 八度 of ch0 | 12,217 | 3,192 |
| 12 | intro+loop | 9.88 | 30.76 | ch6 echo of ch3、ch7 echo of ch0 | 11,291 | 2,088 |
| 13 | loop | 0.03 | 16.40 | ch5 echo of ch3、ch6 echo of ch0 | 7,124 | 1,455 |
| 14 | jingle 13.3s | — | — | ch5 echo of ch0、ch7 齊奏 of ch2 | 3,367 | 1,545 |
| 16 | intro+loop | 41.99 | 27.68 | ch7 echo of ch0、ch1 和弦五音 * | 16,876 | 4,259 |
| 17 | intro+loop | 12.03 | 12.30 | ch5 echo of ch2、ch4 echo of ch0 | 10,586 | 2,046 |
| 18 | loop | 0.03 | 30.81 | ch5 echo of ch1、ch6 echo of ch2（保留 echo ch7+八度） | 5,165 | 1,728 |
| 19 | jingle 3.2s | — | — | ch6 無聲 retrigger（TL87）、ch2 無聲；6 可聞全保留 | 1,723 | 1,142 |
| 1A 選角 | loop | 0.03 | 7.95 | ch5 echo of ch0、ch6 八度 of ch1 | 2,831 | 1,279 |
| 1B 開始 | jingle 4.8s | — | — | ch6 echo of ch2、ch4 echo of ch0（保留 echo ch5） | 1,256 | 909 |
| 1C | loop | 0.03 | 6.54 | ch4 echo of ch0、ch5 echo of ch1（保留 echo ch6+齊奏 ch7） | 2,877 | 1,061 |
| 1D | jingle 4.4s | — | — | ch5 echo of ch1、ch4 echo of ch0 | 1,261 | 1,006 |
| 1E | jingle 3.5s | — | — | ch6 echo of ch0、ch4 齊奏 of ch1 | 1,119 | 812 |

\* 只有 1 個純 echo、第二個 drop 是判斷題：0x09 的 ch5 是部分八度
（loop 段 match .54）、0x10/0x16 丟和弦五音（唯一音高會消失，
是全部歌曲中損失最實在的兩首，建議 試聽後可改丟其他聲道，
重跑 `m7_final.py` 改 OVERRIDES 即可）。
† 0x0F 琶音 3 音 pattern 使 echo 方向以音高序列無法判定，
以 TL 較小（echo 慣例）判定 ch6 為 echo；音色差實測 0（同音色）。

附帶發現：0x02 的 ch5、0x03 的 ch7、0x18 的 ch5/6/7 等
「KC 差 ±1」聲道，含 KF 後是 detune echo（−3～−5/64 半音），
不是和聲——M6 的 KC-only 分析低估了 echo 數量。0x19 是
3.2 秒 jingle 後 ch2/ch6 無聲 retrigger（M6 的「15.88s loop」
是假象）。DT2 非零寫入全段僅 41 次、noise 從未啟用；
LFO 寫入 768 次（30 種值）目前仍以 M6 固定近似 0x22=0x0B，
逐曲校準未做。

## 3. 抽查驗證（WAV，僅供）

真 YM2612 合成（ymfm）、由產出的串流檔解碼重播（非中間事件），
含 OKI 鼓；原版為 YM2151 重播。Gain 沿用 M6 校準
（原版 FM 0.35、6ch FM 0.493、OKI 0.9 兩版相同）。

| 檔案 | 長度 | RMS | peak |
|---|---|---|---|
| `work/m7snd/cmd02_a_orig8_ym2151.wav`（Stage2 原版） | 115.6s | 2349 | 16,850 |
| `work/m7snd/cmd02_b_6ch_ym2612.wav`（丟 echo ch5/6） | 115.6s | 2166 | 17,874 |
| `work/m7snd/cmd09_a_orig8_ym2151.wav`（原無-loop 首） | 80.5s | 2525 | 22,106 |
| `work/m7snd/cmd09_b_6ch_ym2612.wav`（intro+loop） | 80.5s | 2259 | 20,715 |
| `work/m7snd/cmd12_a_orig8_ym2151.wav`（原無-loop 首） | 41.1s | 2137 | 17,367 |
| `work/m7snd/cmd12_b_6ch_ym2612.wav`（含 loop 跳回後 12s） | 52.6s | 2083 | 17,820 |

無削波；6ch RMS 略低（echo 能量移除）。cmd12 loop 邊界
（40.6s）前後 0.5s RMS 2111→2603，連續無空隙/爆音。
核心音符完整性另以計數驗證：30 首解碼 key-on 逐聲道與原曲
kept 聲道完全一致、OKI 觸發數一致（`m7_streams.csv` 的
`keyon_roundtrip_ok`/`oki_roundtrip_ok` 全 True）。

## 4. OKI phrase 打包格式（定案，僅格式與量測）

實測（的 ROM，/tmp 解析）：phrase 表 128 項、78 個有效
（id 1–78 連續），樣本依 id 順序無重疊、無間隙連續鋪滿，
總長 **238,871 bytes** ADPCM（477,742 samples，7,576Hz 下
合計 63.1 秒；單 phrase 23–12,335 bytes / 0.01–3.26 秒）。
BGM 串流只用到 phrase 1–11（鼓組，觸發 19,117 次）；
其餘 67 個是 SFX/語音。逐 phrase 長度表：
`work/m7snd/oki_phrase_index.csv`（僅 metadata，無樣本）。

打包佈局（建議）：
- 資料區：78 phrase 依 id 連續存放，**不需重排**（ROM 內已連續），
  每 phrase 對齊 2 bytes 成本 +19 bytes、對齊 16 bytes +537 bytes；
  SH-2 PWM 混音逐 nibble 讀取，建議對齊 4（+89 bytes）兼顧
  cache/DMA。打包後約 **238,960 bytes**。
- 索引：128 項 × 8 bytes（u32 offset＋u32 length_bytes，
  無效 id length=0）= 1,024 bytes，O(1) 查表；或緊湊版
  78 項 × 8＋128-byte id map = 752 bytes。建議前者，簡單。
- 總計約 **240 KB**。壓縮參考：zlib 206,522 / lzma 199,644
  （ADPCM 本身已壓縮，收益 ~13%，且串流解壓需 RAM 緩衝，
  不建議）。
- 播放介面（32X PWM，SH-2 混音）：`oki_trigger(phrase, chanvol)`、
  `oki_stop(mask)`，與串流 0x1D/0x1E 事件一一對應；4 voice，
  語意須複刻 MSM6295：voice 忙碌時重觸發被忽略（鼓組靠 stop
  事件釋放，串流已含 stop：mask 0x10×3048、0x08×2014 等）、
  chan/vol byte 高 nibble 選 voice、低 nibble 音量
  （okivol 表，BGM 實際組合 16 種，最常見 0x22/0x12/0x11）。
  ADPCM 解碼率 7,576Hz（1MHz/132），PWM 輸出建議 ≥22kHz
  線性內插升採樣、4 voice 混音後單聲道置中（原版 OKI 單聲道）；
  鼓同步由串流 tick 觸發保證（觸發解析度 4.005ms）。
  SFX 觸發（指令 0x20+）走同一介面，與 BGM 鼓共用 4 voice，
  仲裁沿用原版 busy-ignore 語意即可。

## 5. 未驗證與下一步

未驗證：MD Z80 播放器實作（寫入率中位數 ~105/s、最高 194/s，
遠低於 Z80 能力；但 start/loop flush burst 182 寫入/tick 需
攤開或預載）、32X 實機聽感、PWM 混音品質與鼓同步實測、
LFO 逐曲校準（目前固定近似）、包絡時鐘比（沿用 M6/DW 先例）、
fade/tempo 控制指令（0xF0–0xFF）對應、YM SFX 借槽仲裁
（音樂占滿 6 聲道，9 個 YM 合成 SFX 需借槽）、
0x09/0x10/0x16 第二 drop 的聽感（判斷題，見 §2 註）。

下一步建議：寫 MD Z80 串流播放器（格式已定案）＋ SH-2 PWM
OKI 混音原型，用 cmd01/02 串流在模擬器/實機驗證；
試聽 §3 三組 WAV，特別是 0x09（第二 drop 判斷）；
SFX 串流（0x20–0x74）比照本管線產出。

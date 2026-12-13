# Knights of the Round 32X — Milestone 9 子任務 B：cmd09 替代版聲音串流

日期：2026-12-12。私人研究、非商業；只使用 的 `knights.zip`
（結束 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，未修改），
未修改 WoF_32X/DynastyWars，未碰 logic boot/ROM、TMix、PEVIL、otvdm、EPUB。
產出在 `work/m9snd/`，串流與音檔僅供 本人試聽研究、不散布。
**替代版標示可逆、待 聽後確認**，現行版 bundle 未動。

## 結論先行

- **cmd09 替代版串流產出完成**：保留 ch5 部分八度疊音、丟 ch6 echo +
  ch3（TL 32，全聲道最安靜的低音/和聲墊）。`cmd09_alt.bin` 26,771B
  （zlib 7,279），kept 0/1/2/4/5/7，loop_offset 5,987、
  loop_tick 3,820、total_ticks 19,980（與現行版 tick 參數相同）。
- **spread 轉換通過**：`cmd09_alt_spread.bin` 26,438B，max 56 寫入/tick
  （raw 171），overflow 0，key-on snapshot + OKI 序列等價驗證全過
  （4,370 snapshots / 5,610 OKI 事件，intro+3 圈）。播放器對兩版無差別。
- **替代版 bundle 產出**：`kotr_bgm6_cmd09alt.bin` 348,398B，同 K7BG
  格式，除 cmd09 外 29 首與 M7 bundle byte-identical，index cmd09
  kept/drop mask = 0xB7/0x48。切換 = 打包時換 bundle 檔，完全可逆
  （`work/m9snd/README_CMD09_ALT.md`）。
- **試聽量測**（M7 ymfm 真音色渲染、含 OKI 鼓、80.52s）：替代版
  RMS 2,285 / peak 20,010，現行版 RMS 2,259 / peak 20,715，
  原版 8ch RMS 2,525 / peak 22,106。替代版 RMS 高 +0.10 dB、
  peak 較低、無削波——保留八度疊音的能量略高於保留 ch3 墊，
  但差異很小，取捨仍是聽感判斷題。

## 1. 重錄方法（MAME，非 sndref）

M7 錄製已刪除且現行串流不含 ch5，依 M8D §7 重錄。DynastyWars
來源樹在本 session 觸發執行風險檢查，未建置其中 `sndref`；
改走任務指定的 MAME 路線（`work/m9snd/m9_record.lua`）：

- MAME 0.264 跑 的 `knights.zip`（rompath 同既有管線），
  正常開機後 frame 360 經 sound latch（0x800181）注入 cmd 0x09，
  之後 tap 攔截 maincpu latch 寫入強制 0xFF，attract mode 無法換歌
  （實測被攔寫入本身即 0xFFFF 清除寫入，無干擾）。
- Tap audiocpu（Z80）：0xF000 YM2151 addr、0xF001 YM data、
  0xF002 OKI6295 byte，含注入前 pre-roll 狀態（負時間，
  與 sndref 慣例一致，串流開頭 flush 才完整）。錄 160 秒
  （注入後 154 秒，含 intro + 2 圈以上供 loop 偵測）：
  YM 寫入 157,410、OKI 事件 4,068、音符 3,689。
  原始錄製在 /tmp，parse 後已刪除。
- Loop 偵測獨立確認：period **64.720s**、match 0.9994，
  與 M7 完全一致。偵測 intro 索引時間 15.413s 與 M7 15.299s 的差異
  是 loop 邊界音符簇（15.296–15.415）排序 jitter；切段採 M7 已知
  intro 15.299 / period 64.720（M8D 預定做法），兩版 tick 參數一致。
- 聲道證據（loop 區間）：carrier TL 中位數
  ch0–7 = [21, 23, 22, **32**, 22, 25, 17, 26]，ch3 最安靜；
  key-on（intro+2 圈）= [178, 384, 502, 131, 836, 178, 178, 566]。
  序列對齊複驗：ch6 = ch0 echo（match 0.989、延遲 0.289s）、
  ch5 = ch0 部分八度（+12 半音、match 0.539、dt 0.006s），
  與 M7 判斷一致。

## 2. 串流產出與驗證（`work/m9snd/m9_build.py`）

沿用 M7 `convert()`/`encode()` 與 M8 `m8_spread.py` 不改，
唯一變更即 OVERRIDES 等價的 drop 集 [6,5] → [6,3]。
同時以同一錄製重建現行版作對照組。

| | 現行版重建（drop 6,5） | 替代版（drop 6,3） |
|---|---|---|
| kept | 0 1 2 3 4 7 | 0 1 2 4 5 7 |
| raw / zlib | 26,684 / 7,298 B | 26,771 / 7,279 B |
| loop_offset / loop_tick / total | 6,244 / 3,820 / 19,980 | 5,987 / 3,820 / 19,980 |
| key-on（kept） | 1,729 | 1,726（ch5 150 vs ch3 153） |
| OKI 觸發 | 1,664 | 1,664 |
| round-trip key-on/OKI | ✓ / ✓ | ✓ / ✓ |
| spread | 26,393B、max 56、ovf 0、等價 ✓ | 26,438B、max 56、ovf 0、等價 ✓ |

替代版 SHA-1：raw `518f162338226c143a336f48ce41843ac6b6d011`、
spread `9f936671ea6a9d33bb6bbd80707083b86a504df5`、
bundle `4b111b4f7db3fd4c667f541e013ea5d0001a074f`。
明細在 `work/m9snd/m9_cmd09_alt.json`。

## 3. 與 M7 現行串流的對照（重建保真度）

重建現行版與 M7 `streams/cmd09.bin`（26,101B）**不 byte-identical**，
差異已查明、非音樂內容差異：

- 解碼事件 10,486 vs 10,481；(reg,val) multiset 比較：M7 事件
  **全部**存在於重建版，重建版僅多 5 個事件，其中 1 個是段尾
  loop 下拍 ch4 音符（t=80.017，tick 19,979）——M7 錄製時間原點
  差約 3ms 使該音落在段外。替代版與重建現行版同邊界、互相一致；
  此音在 loop 重複時即下拍，保留屬正確樂句，僅與 M7 邊界慣例不同。
- 體積 +583B 主因是時間戳慣例：sndref 時間戳為 driver tick 量化，
  MAME 為連續時間，encode 逐事件 round 到 tick 後 wait byte 較多。
  試驗 tick 相位量化可回到 ~26,097B 但使事件整體早 1 tick，
  故保留忠實 MAME 時間（round-to-nearest），tempo/loop tick 不受影響。

## 4. 試聽檔（`work/m9snd/`，僅供）

真音色組為 M7 已產 ymfm 渲染（原版 FM gain 0.35、6ch 0.493、
OKI 0.9 兩版相同），複製並改名，MP3 192kbps 重新編碼；
它們早於 M9 串流，但 drop 集與 convert 規則與 M9 串流相同。
新串流另以 M8 近似 FM 合成（無 OKI 鼓、固定共同 gain）解碼
spread 版作 sanity check，音色不宣稱準確。

| 檔案 | 長度 | RMS | peak |
|---|---|---|---|
| `cmd09_orig8_ymfm.wav`（原版 8ch） | 80.52s | 2,525 | 22,106 |
| `cmd09_cur_drop65_ymfm.wav`（現行） | 80.52s | 2,259 | 20,715 |
| `cmd09_alt_drop63_ymfm.wav`（替代） | 80.52s | 2,285 | 20,010 |
| `cmd09_cur_stream_synth.wav`（近似、無鼓） | 80.52s | 4,547 | 20,267 |
| `cmd09_alt_stream_synth.wav`（近似、無鼓） | 80.52s | 4,498 | 21,298 |

三版 ymfm 均有 `.mp3` 對應檔。近似合成 RMS 方向與 ymfm 相反
（包絡近似 + 無鼓），僅證明新串流可解碼發聲，不作音量結論。

## 5. 切換與未驗證

切換方式見 `work/m9snd/README_CMD09_ALT.md`：打包選 alt bundle
即替代版、選回 M7 bundle 即現行版；單曲/spread 層級參數亦已列明。
**待 試聽確認後再定預設**，本任務未改任何既有預設。

未驗證：32X/MD 實機與模擬器整機播放替代版、PWM OKI 混音、
LFO 逐曲校準（沿 M7 固定近似）、cmd10/0x16 第二 drop 判斷題
（同法可重錄，未在本任務範圍）。

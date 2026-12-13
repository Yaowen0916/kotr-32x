# cmd09 替代版切換說明（M9B，可逆、待 試聽確認）

私人研究、僅供 本人，音檔/串流不散布。

## 兩版差異

| | 現行版（M7 預設） | 替代版（M9B） |
|---|---|---|
| drop | ch6 echo + ch5 部分八度疊音 | ch6 echo + ch3 最安靜低音/和聲墊（TL 32，全聲道最安靜） |
| kept | 0 1 2 3 4 7（mask 0x9F） | 0 1 2 4 5 7（mask 0xB7，drop mask 0x48） |
| 單曲串流 | `work/m7snd/streams/cmd09.bin`（26,101B） | `cmd09_alt.bin`（26,771B） |
| bundle | `work/m7snd/kotr_bgm6.bin`（347,728B） | `kotr_bgm6_cmd09alt.bin`（348,398B） |
| spread 單曲 | `cmd09_cur_spread.bin`（26,393B） | `cmd09_alt_spread.bin`（26,438B） |

## 切換方式

- **Bundle 層級（推薦）**：打包時選用 `kotr_bgm6_cmd09alt.bin` 即替代版，
  選回 `work/m7snd/kotr_bgm6.bin` 即現行版。兩者同為 K7BG 格式，
  除 cmd09 外 29 首串流 byte-identical，index 的 cmd09 kept/drop mask
  已標明版本（0xB7/0x48 vs 0x9F/0x60）。播放器與 index 格式不變。
- **單曲層級**：以 `cmd09_alt.bin` 取代 bundle 內 cmd09 串流並更新該
  index entry（offset/length/loop_offset=5987/loop_tick=3820/
  total_ticks=19980/masks 同上）；還原時換回 M7 `streams/cmd09.bin`
  （loop_offset=6039，其餘 tick 相同）。
- **Spread 版**（Z80 播放器 ≤56 寫入/tick）：`cmd09_alt_spread.bin`
  loop_offset=5990、loop_tick=3823、total_ticks=19983（含 3-tick
  pre-roll）；現行版對照 `cmd09_cur_spread.bin` 同參數格式。
  注意 spread 單曲是從 M9 重錄串流轉換，與 M7 原串流事件等價但
  時間戳慣例略異（見 analysis/M9B_CMD09_ALT.md §3）。

## 試聽

- 真音色（M7 ymfm 渲染，含 OKI 鼓）：`cmd09_alt_drop63_ymfm.wav/.mp3`
  對 `cmd09_cur_drop65_ymfm.wav/.mp3`，原版對照 `cmd09_orig8_ymfm.*`。
- 新串流解碼 sanity（近似 FM 合成、無鼓）：`cmd09_alt_stream_synth.wav`
  對 `cmd09_cur_stream_synth.wav`。

聽後若選替代版，後續打包預設改用 alt bundle 即可；
若選現行版，刪除本目錄 alt 檔不影響任何既有產出（完全可逆）。

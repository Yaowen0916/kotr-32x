# Knights of the Round 32X — Milestone 10 子任務 C：Z80 播放器接進 ROM

日期：2026-12-12。私人研究、非商業、不可散布；BIOS 由 提供，
僅本機驗證。`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨未修改。
未碰 pad（vblank pad 段與 M9 逐字節相同）與圖形（render 層未改）。
產出在 `work/m10snd/`，ROM/WAV 僅供 本人研究。

## 結論先行

- **Z80 播放器已接進 ROM，cmd01 Stage 1 主題在 MAME 出聲**（FM 六聲道；
  OKI 鼓仍待 SH-2 PWM，ring 事件已由 MD drain 計數）。30 首 drop-echo
  spread 串流（cmd09 用 M9B 替代版 drop ch6+ch3，可逆）打包進 ROM
  0x300000，player image 在 0x6000。
- **完整指令鏈接通**：SH-2 latch 佇列（濾 0xFF 清除寫入）→ COMM2
  （seq<<8|cmd，MD 清除 = ack）→ MD 主迴圈 → busreq 寫 Z80 mailbox。
  BGM 0x00–0x1E 轉發、0x1F 譯為 stop、其餘 arcade cmd（SFX/語音）
  計數後丟棄待 PWM/YM 借槽。Attract 實測 latch 送 F0/F2 被正確丟棄；
  cmd01 證據用 test ROM（注入 cmd01、忽略 latch BGM）隔離錄製。
- **抓到並修正 M8D 播放器兩個真 bug**（host mock 未能發現，整機才暴露）：
  Timer B 單位假設錯誤（2304 非 288/YM clock，tempo 慢 8 倍），且
  YM2612 IRQ 在 MD 上未接 Z80（Z80 INT 只有 VBlank）。改 Timer A
  flag polling + auto-reload + Bresenham，tick 實測 249.7/s 正確。
- **電平待定**：MAME 錄音共同段 AC RMS 246，較 M6 ymfm 6ch 渲染
  （含鼓、gain 已配）低 21.1 dB；頻譜幀相關中位數 0.684、FM-only
  包絡相關 0.676 證明音樂正確。TL boost / PWM 混音 gain staging
  留待整機定案（與 cmd09 替代版試聽一起）。

## 1. 打包（`work/m10snd/pack.py`）

- 輸入：M9B 替代版 bundle `kotr_bgm6_cmd09alt.bin`（cmd09 drop ch6+ch3
  保留八度 ch5，試聽未定案、換 bundle 即切換完全可逆；其餘 29 首
  與 M7 相同）。30 首全部 spread 轉換（M8 工具不改）：max ≤56 寫入/tick、
  overflow 0、key-on snapshot + OKI 序列等價全過；cmd09 spread 與 M9B
  產出逐字節相同。
- Blob 343,928 B 放 cart 0x300000–0x353F78（M9 tail padding 區；
  rom.bin 結束 0x2BE0B0，間隔 270,160 B）。Z80 bank = cart>>15（96–106），
  window ptr = 0x8000|(cart&0x7FFF)；cmd01 起於 bank96 ptr 0xF85B，
  播放中跨 bank97，實機驗證 next_bank 路徑。Host bank-window 讀回
  30 首與 blob 切片逐字節相同。`SND_BASE` 為 pack 參數，圖形若需 tail
  可搬（32KB 對齊、index 自動重算）。
- Player image 8 KB 放 cart 0x6000（MD 經 fixed mirror 0x886000 上傳），
  index 在 image 0x0F00（30 首 + cmd0x15 invalid=silence entry）。
- ROM 佈局其餘同 M9。兩版 ROM 結構驗證各 24/24 PASS（`rom/tools/verify.py`）：
  integrated `kotr32x_m10.32x`、test `kotr32x_m10_test.32x`（SND_TEST=1）。
  建置 `rom/build.sh`（translated split 物件預設重用 M9，REBUILD_SPLIT=1
  可全重編；SH-2 lo .bss 結束 0x06003D3C，距 G90 尚 708 B）。

## 2. 指令鏈（SH-2 → COMM2 → MD → Z80 mailbox）

- SH-2（`main_m10.c`，對 M9 diff 30 行）：latch 0x800181 非 0xFF 值入
  32 格佇列（0xFF 是遊戲每約 2 幀的清除寫入，harness attract 實測）；
  vblank 後若 COMM2=0 送一筆 seq<<8|cmd。COMM2 為 M9 未用通道
  （COMM0 pad、4/6 cpu_bad、8 狀態、10/12/14 狀態），整合時需與
  pad/圖形子任務確認無衝突。
- MD（`rom/md/boot.s`，對 M9 diff 183 行，pad vblank 段逐字節未改）：
  開機 `snd_init` 上傳 player（見 §3 三個坑）、靜音 PSG、region 由
  version reg bit6 寫入 mailbox；主迴圈 poll COMM2，消費後清除 ack，
  BGM 0x00–0x1E 轉發 mailbox、0x1F 譯 player stop 0xF0、其餘計數丟棄
  （arcade F0/F2 因此不會誤觸 player 的 F0 stop/F2 pause 控制碼）。
  OKI ring 每約 20ms throttled drain（計數+last phrase，轉 SH-2 PWM
  待後續），64 格 ring 不溢位（長錄 ovf=0）。
- MD 計數器在 work RAM 0xFFFC00 起（rx/fwd/drop/oki/last/mbseq/region），
  probe 可讀，整合後可保留作 debug。

## 3. 整機才暴露的三個坑（依序）

1. **busack 等待**：Z80 reset asserted 時等 busack 永遠等不到（MD 卡在
   SH-2 handshake 前，COMM 停在 M_OK/S_OK）。先 release reset 再 busreq。
   且 MAME 32X 下 A11100 讀回 open-bus 垃圾值（實測 1CB4/0085），
   busack bit 不可信；改 busreq 後固定延遲 0x100 dbra（約 0.33ms）
   等 Z80 halt，實機亦無害（指令延遲 +0.33ms）。
2. **reset 下 copy 不落地**：busreq halt 下、reset asserted 時 byte copy
   到 Z80 RAM 完全不生效（RAM 仍是 32X BIOS 的 Z80 driver，
   E9 01 D9…；mailbox 寫入卻正常）。改 copy 時 reset 保持 released，
   copy 後才 pulse reset 讓 player 從 0 啟動。Debug 讀回證據：
   src=F331、copy 後 dst=F331、busrel 後 dst2=F331。
3. **Timer tick**：M8D 用 Timer B IRQ，單位假設 288/YM clock。
   實測 tick 313/600 frames（慢 8 倍）→ Timer B 單位實為 2304/YM clock
   （約 300µs）。改 Timer A 後 tick 293/300 frames（約 1/frame）→
   YM2612 IRQ 在 MD 未接 Z80，handler 只被 VBlank 觸發。最終版
   （`kotr_z80_player_m10.asm`，M8D 原檔未改）：Timer A flag polling，
   auto-reload 保相位，poll 時 Bresenham 調下周期 TA（NTSC count
   213.34、PAL 211.38，單位 144/YM clock），wait/idle busy-poll，
   IRQ handler 只計 VBlank。Stream 0x27 寫入 OR 0x05（不含 RST，
   不誤清 tick flag）。實測 tick delta 1250/300 frames = 249.7/s，
   與串流 tick 4.005ms 精確吻合。Player code 0x38–0xBA + 0x100–0x3A6，
   無 org 重疊（pack 有 assert）。

## 4. MAME 驗證（0.264，Xvfb，soft video，SDL dummy + wavwrite）

Probe `work/m10snd/probe.lua`：COMM、MD 計數器、Z80 mailbox/vars/RAM、
SH-2 符號。注意 MAME wavwrite 帶恆定 DC 約 -13068（32X PWM DAC idle），
以下 RMS 皆去 DC 後 AC 值，L=R（pan 全置中，與街機原版一致）。

### 4.1 cmd01 全 loop 錄音（test ROM，70 秒，`m10_cmd01_test.wav/.log`）

- Probe 每 600 frames：playing=1、bank 96→97（跨 bank）、tick 每
  600 frames 精確 +2500（249.7/s）、pending=0、ovf=0、OKI drain
  累計至 1658（frame 3600）、MB status=01、logic lframes 正常推進、
  dbg_bad/gfx_bad/logic_missed=0。Latch 期間送 F0/F2 共 7 筆，
  test build 計數丟棄，cmd01 不受干擾。
- WAV 70.0s/48kHz 立體聲，DC -13113，AC RMS 242.5；音樂約 2.1s 起
  （開機+注入延遲），每秒 RMS 185–274 穩定，無爆音/空隙。
- 對照離線渲染（`analyze_wav.py`，結果 `compare.json`，共同段 62.13s）：

| 對照 | lag | 包絡相關 | 頻譜相關 | 頻譜幀相關中位數 | RMS 比 |
|---|---:|---:|---:|---:|---:|
| M6 ymfm 6ch（含 OKI 鼓） | 2.11s | 0.179 | 0.580 | 0.684 | -21.1 dB（246 vs 2776） |
| M8 近似 FM synth（無鼓） | 2.09s | 0.676 | 0.598 | 0.639 | -26.8 dB（246 vs 5381） |

  包絡對 ymfm 低是因為參考包絡由 OKI 鼓主導（本版無鼓）；FM-only
  synth 包絡相關 0.676、兩參考頻譜幀相關皆 >0.63，音高/節奏/音色
  結構對齊。頻帶能量：本版 300Hz–3kHz 佔 61%，ymfm 參考低頻
  （鼓）佔 80% 在 100Hz 以下，差異即缺鼓，與預期一致。
- Loop 重啟：period 61.613s 後 5 秒段 RMS 212.1 vs 開頭 5 秒 212.5，
  包絡相關 0.874，loop 無縫重複。

### 4.2 Integrated ROM attract（30 秒，`m10_attract.wav/.log`）

- Latch 送 F0、F2、F2（rx=3）全被 MD 計數丟棄（fwd=0），player idle
  （MB status=FF、tick 在 idle 正常推進、pending 封頂 200），logic
  正常，WAV 除首秒 DC step 外 AC RMS/sec 全 0。Attract 30 秒內不送
  BGM（demo 無音樂），故 BGM 端到端證據以 test ROM 注入 + attract
  丟棄路徑組合成立；進 gameplay 後的 BGM 轉發待 pad 接通後驗證。

## 5. 產物

- `work/m10snd/pack.py`、`pack_manifest.json`、`bgm_streams.bin`、
  `z80_player.bin`、`kotr_z80_player_m10.asm`（M8D 變體，原檔未改）
- `work/m10snd/rom/`：build.sh、md/boot.s、sh2/main_m10.c（其餘同 M9）、
  tools/{mkrom,verify}.py、兩版 ROM（integrated SHA-1
  `bfce123d8e9c7fc1d3be0b2f4390facca4d956fb`、test
  `5ef7aeea85551126486efdaeedfcb2063e724062`，重建可重現）
- `work/m10snd/probe.lua`、`probe_map.lua/.log`（MD 位址映射實測）、
  `run_mame.sh`、`m10_cmd01_test.wav/.log`、`m10_attract.wav/.log`、
  `analyze_wav.py`、`compare.json`（WAV/ROM 僅供，不散布）

## 6. 未驗證與下一步

未驗證：實機（busreq 延遲、reset 下 copy 行為、YM busy 時序、PAL
tempo、32X PWM DC/混音電平）、gameplay 中 BGM 切換（待 pad）、
OKI PWM 混音與鼓同步（ring drain 已就緒，epoch 排程待 SH-2 側）、
YM SFX 借槽、fade/tempo 指令（arcade F0/F2 語意未定，目前丟棄）、
cmd09 替代版整機試聽定案、電平 gain staging（-21 dB 待 TL boost
或 PWM 端配平）、COMM2 通道與 pad/圖形子任務的整合仲裁、
BGM blob 0x300000 與圖形 tail 空間的最終佈局。

下一步建議：(1) pad 接通後驗 gameplay BGM 切換（coin→標題→選角→
Stage 1 序列）；(2) SH-2 PWM OKI 混音接 ring 時間戳；(3) 試聽
cmd01 錄音定電平與 cmd09 版本；(4) YM SFX 借槽設計。

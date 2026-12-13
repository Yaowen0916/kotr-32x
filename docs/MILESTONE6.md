# Knights of the Round 32X — Milestone 6

日期：2026-12-12。14:16 批准「修 harness 卡點＋圖形一關原型＋聲音一首原型」。私人研究、非商業；只使用 的 `knights.zip`，結束時 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨，未散布 ROM／資產／成品；試聽 WAV 與截圖僅供 本人。

## 結論先行

- **Harness 卡點已修並泛化**：40,000 frames 無 `cpu_bad`，涵蓋 2 個以上完整 attract loop。Translator single 62,810 insns，OVERLAP 0；HOTMIN 自適應已內建，一鍵重跑成功。
- **圖形 Stage 1 原型全鏈打通**：CPS-B 佈局/bank 逐層證明、新寫擷取工具、meta/use+bg 原型資料、host 渲染與 MAME snapshot 像素一致率 92.5–94.4%（差異幾乎全是 god mode 白閃）。Stage 1 = 2 scene，tile packed 約 570KB < 1MB/scene。圖形管線剩餘估計修訂為約 3–4 milestone。
- **聲音一首原型完成，體積遠小於估計**：Stage 1 主題 = 指令 0x01，loop 61.6 秒。聲道結構是「6 核心 + 2 echo」，丟 echo 不丟音高。29 首推估 6 聲道串流 raw 263–423KB / zlib 48–63KB，卡帶空間不是問題。三版試聽 WAV 已備，供 聽感決策，未代決。

## 1. Harness 修復（analysis/M6A_HARNESS_FIX.md）

根因：`force_decode` 只加 executed 指令本身，靜態後繼未 seed。`tools/x68w_kotr.py` 新增 successor rediscovery 與 jump-table pass 交替迭代：branch/call target、條件 fall-through、word jump-table entry 經 `discover_safe` 解碼；jsr/bsr return address 加 terminator 守門（接受 0xF972/0xBF7E/0xC0D2，正確拒絕 data 表 0xBE92）；投機誤解碼擋真 code 時 purge 讓位 29 處（executed 永不 purge）。

迭代證據：修 return 後依序撞 0x1B5AC（frame 5510）、0xFCAA（6398）、0x3A38E（7945）同類卡點，逐類泛化後跑到 40,000 frames。

- Translator：single **62,810 / 19,352 / 17,821**（M5 57,673/17,988/16,732），OVERLAP 0；split 175 regions/18 檔，gcc+clang 0 errors。
- `mame/rerun_translator.sh` 內建 HOTMIN 階梯 + regions 地板偵測，一鍵重跑 2 分 19 秒，自動選 HOTMIN=10000、regions=175、hot 2,613。
- Harness：40,000 frames、116,346,026 insns、unique 14,671、unmapped 0；unique frame ~13,140 後 plateau，stage byte 週期約 12,510 frames。前 10,864 first-visit PC 與 M5 byte-identical，重合率不退步（attract 99.92%、merged 99.97%）；merged 外 1,044 PC 為 trace 窗口外新覆蓋。
- 未驗：圖形正確性、gameplay 輸入 stub、32X 實機。17 個表尾垃圾 jtab entry 與 0xBE92 正確被拒（走到可見 cpu_bad，不靜默錯跑）。

## 2. 圖形 Stage 1 原型（analysis/M6B_GFX_STAGE1.md）

- 佈局/bank 逐層以 snapshot 像素搜尋證明（非套 DW/WoF 表）：s1 0x900000（8×8，gfx 0x200000+(code&0x1fff)*64 左半，palette page1）、s2 0x904000（16×16 直索引 page2）、s3 0x908000（32×32 直索引 page3）、obj 雙緩衝 0x920000/0x928000（page0）、palette 0x90C000。踩坑：MAME Lua write tap 物件須保留全域參照，否則 GC 靜默失效。
- 擷取工具 `work/m6gfx/m6_use_capture.lua`：tap CPS-A/B 暫存器、逐幀累積可見 tile use、bg 世界座標拼圖、camera 重置切 segment。Stage 1 全程 6,090 幀（狀態操控 3P god/maxlevel，輸入 ioport pulse，非自然遊玩）。
- 產物：`meta/use/{S,S1,S2,S3}.npy`（WoF shape，row0=Stage1）、`meta/bg/bg0_proto.npz`（兩 segment bg grid+palette，非 MD 量化 .wfpx）、`work/m6gfx/` 工具與 side-by-side/diff 截圖。
- 渲染驗證三幀（2400/6000/7800，7800 為 Scorn 擊敗過關）像素一致 **93.5%/92.5%/94.4%**，差異幾乎全是 god 白閃剪影，背景/HUD/敵人一致。
- Stage 1 = **2 scene**（frame 4982 camera 重置切分），7 關估約 14 scene。Tile 全關：sprite 4,449 code/414KB、s2 802/98KB、s3 114/57KB、s1 363，packed 約 **570KB**；dynamic cell 集中 seg1 水車水流 397 cell。
- 未做：MD palette 量化（s2 用 31 組 palette，最大未知）、HUD 384→320、優先序/CPS-B 暫存器語意、dynamic 覆寫、use 分 scene、其餘 6 關+attract/continue/結局。剩餘估計約 **3–4 milestone**（M5 為 4–5.5）。

## 3. 聲音一首原型（analysis/M6C_SOUND_PROTOTYPE.md）

- 選曲：sound latch write tap 確認 Stage 1 主題 = **0x01**（Stage2=0x02、Stage3=0x03、標題 0x00、選角 0x1A、開始 jingle 0x1B）。Loop **61.6 秒無 intro**（exact repeat 驗證）。
- 體積：1,020 寫入/秒中約 750 是 timer housekeeping，音樂寫入 271/秒。Stage1 loop 原版 raw 27.7KB/zlib 5.3KB，6 聲道 raw **18.6KB**/zlib **3.6KB**。29 首全錄推估 6 聲道 raw **263–423KB**、zlib **48–63KB**（5 首無 exact loop，範圍為存 1/2 圈/全長假設），不到 M5 估計下限一半。
- 聲道結構「6 核心 + 2 echo」：旋律+八度+旋律 echo（0.31s）、琶音+琶音 echo（0.21s）、和聲×2、低音；全 RL 置中，無立體聲寬度可丟，丟 echo 不丟音高。
- 試聽 WAV（62.13s，loudness-match，真 YM2612 合成；原版重播 RMS 2814 vs 直錄 2825）：
  - `work/m6snd/cmd01_stage1_a_orig8_ym2151.wav` 原版 8ch
  - `work/m6snd/cmd01_stage1_b_6ch_drop_echo_ym2612.wav` 策略1 丟 echo 對（核心 1,162 音符全保留）
  - `work/m6snd/cmd01_stage1_c_6ch_dynamic_steal_ym2612.wav` 策略2 動態竊取（救回 350/607 echo，181 次截斷；分配器可仲裁 YM SFX 借槽）
- 建議試聽順序 a/b 再 c/b；混合選項（只丟琶音 echo、旋律 echo 竊取）在報告，未代決。附帶：DT2 僅 67 次非零寫入、noise 未啟用、0x0E 原版即 6 聲道；OKI stop 必須入串流。映射規則 §4（沿用 DW fmsfx，LFO/包絡速率明示近似）。

## 4. 未驗證與下一步

未驗證：32X 實機、harness gameplay 輸入、圖形 palette 量化/HUD/其餘 6 關、聲音 8→6 聽感決策（待 試聽）、OKI PWM 混音與鼓同步、SH-2 交叉編譯、剩 46 stub（M5 數，M6 rediscovery 後待重算）、每關中段 PC。

下一步建議：試聽三版 WAV 拍板聲道策略；圖形推進 palette 量化原型 + Stage 2 擷取驗證工具泛化；SH-2 交叉編譯與 runtime 整合（IDLE_PC=0xDC8 契約）；harness 加方向/按鈕 stub 進 gameplay。

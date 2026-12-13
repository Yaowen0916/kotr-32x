# Knights of the Round 32X — Milestone 7

日期：2026-12-12。16:42 批准「圓桌武士 請繼續」；聲音策略已試聽拍板：丟 2 個 echo 聲道，保留 6 核心聲道 YM2612 合成，純卡帶不走 CD。私人研究、非商業；只使用 的 `knights.zip`，結束時 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨，未散布 ROM／資產／成品；截圖與試聽 WAV 僅供 本人。

## 結論先行

- **Palette 不是瓶頸**：走 WoF 分工定案——sprites+HUD 走 32X 256 色 CRAM 精確色，s2/s3 背景走 MD 雙 plane、per-scene 4×15 shared 池量化。M6 列的最大未知（s2 用 31 組 palette）在 Stage 1 解除。
- **SH-2 編譯與連結成功**：split 18 檔 SH-2 編譯 0 errors / 0 warnings，runtime 骨架連結出 `kotr_sh2.elf`（1,317,716 B），無 undefined symbol。僅編譯證據，未驗實機/模擬器，不宣稱可跑。
- **聲音串流全量產出**：30 首 BGM 依丟 echo 策略產出（M6「29 首」為筆誤），bundle raw 347,728B / zlib 65,928B；5 首無 exact loop 全部解開為 intro+loop；OKI 打包格式定案約 240KB。

## 1. Palette 量化原型（analysis/M7A_PALETTE.md）

- Stage 1 背景原色只有 seg0 152 色 / seg1 155 色（CPS 組數多、實際顏色聚集），壓到 60 槽平均 ΔE 10.46 / 8.70，只比「無條數限制、只 snap MD 9-bit 色深」下限（9.90 / 8.19）高約 0.5。誤差主要來自 MD 色深本身的系統性色階位移（略增對比），不是 4×15 條數；目視與原版非常接近、無 banding。
- 分層專用（s3 占 1–2 條）不值得，shared 池最好；per-scene 值得（全關共用最大 ΔE 惡化到 56/66）。MD tile 數 2,775 / 2,517，在 WoF 每 scene 經驗範圍內。
- 三幀對照（2400/6000/7800，含 god 白閃標示，狀態操控非自然遊玩）在 `work/m7pal/`；量化只動背景像素，sprites/HUD 逐像素不變；重擷取與 M6 一致率逐項重現。
- WoF 查證（repo，非推測）：32X 用 packed-256（非 direct color），CRAM 1–242 動態精確去重、243–254 UI；MD 兩 plane 共用 4 條 line 池。量化工具 conv.py/tilerec.py 不在 repo，kotr 必須自寫——本原型 `quantize.py` 可作打包器前半。
- 32X 替代路徑否決：全層 packed-256 同屏可見色已貼/超可用槽且 SH-2 全屏背景重畫砍幀率；direct-color 雙緩衝全高做不到。WoF 分工下 CRAM 只裝 143–168 色，餘裕 74–99 槽。
- 圖形管線「bg 量化」風險退場，剩下工程部分：tilerec 等價打包器、dynamic 水流 cell、priority cell、其餘 6 關逐 scene 量化 QA。

## 2. SH-2 runtime 整合（analysis/M7B_SH2_RUNTIME.md）

- 工具鏈：WoF 路線查證為 binutils 2.42 + gcc 13.5.0 `sh-elf`（`--with-cpu=m2`）；預編映像匿名 pull 被拒（403，本機無 docker）。改以 Ubuntu gcc-sh-elf 13.2.0 + binutils 2.40 解壓至 `~/workspace/tools/sh-elf-ubuntu/` 完成證據；WoF 精確版原始碼建置腳本已備、推進到 binutils 階段後主動停止可續跑，**精確版尚未建立完成，不宣稱已取得**。m68k-elf 未建。
- 編譯：原版 split `gen_exec/` 18 檔（175 regions）與 idle-patched 副本皆 SH-2 編譯 0 errors / 0 warnings；translated text 合計 1,302,620 B（hot 102,056 + run 5,884 + cold 1,194,680）。
- Runtime 骨架連結成功：`work/m7sh2/kotr_sh2.elf`，ELF32 SH big-endian。crt0 雙 CPU 向量/啟動、page-table 記憶體（無 QSound page）、CPS 暫存器 shadow + CPS-B 乘法、sound latch 只記錄、boot 無 IRQ 到 idle、之後每 vblank `C.irq=2; cpu_run()`。
- 關鍵發現一：translator 仍 `IDLE_PC=0xFFFFFF`（停用），`cpu_run()` 永不返回。M7 以一行 patch 副本啟用 0xDC8 return、resume 0xD9E；host 測試 boot + 3,600 frames 每幀皆正確返回。建議下個 milestone 回 translator 正式啟用並重跑 harness 回歸。
- 關鍵發現二：hot+run 107,940 B 超過 SDRAM 預算 77,824 B。v0 只把 run.o 放 SDRAM，hot.o 從卡帶執行；塞進 SDRAM 需 HOTMIN/region 重調 + gfx used-range 量測。

## 3. 聲音串流全量產出（analysis/M7C_SOUND_STREAMS.md）

- 30 首全產出（0x00–0x1E 除無聲 0x15）：`work/m7snd/kotr_bgm6.bin`（bundle＋32-byte/首索引，347,728B）、逐首串流與 CSV 表。串流格式 v1 定案（tick 4.005ms、wait/OKI 觸發+stop/YM 寫入、start 與 loop 點 timbre flush 使 loop 自足）。
- 5 首無 exact loop 全部解開為 intro+loop（match ≥0.999）；另修正 0x19 為 3.2s jingle＋無聲 retrigger。
- echo 逐首辨識：位置遍布 ch4–ch7、每首 2–3 個，不能固定丟 ch6/7。被丟音符 98.3% pitch-class 在保留聲道有對應；核心音符 100% 保留（30 首 round-trip 計數逐首完全一致）。
- 體積：raw 346,760B（M6 推估範圍內）；bundle zlib 65,928B / lzma 53,088B。raw 直接上卡帶亦可。
- OKI 打包定案：78 phrase 連續鋪滿 238,871B，對齊後＋索引約 240KB；播放介面與 PWM ≥22kHz 混音需求註明。僅格式與量測，未產出樣本檔。
- 抽查 WAV（cmd02/09/12 原版/6ch，僅供）在 `work/m7snd/`，無削波。
- 待 注意：3 首第二個 drop 是判斷題（0x09 丟部分八度、0x10/0x16 丟和弦五音，唯一音高消失）。建議試聽 cmd09 WAV 後定案；改法為改 OVERRIDES 重跑。

## 4. 未驗證與下一步

未驗證：32X 實機/模擬器執行、MD boot/handshake、mkrom/SSF、render/input/sound 實機路徑、其餘 6 關 palette 原色數與量化 QA、palette cycle、dynamic tile 量化歸屬、Z80 播放器（loop flush burst 需攤開）、PWM 混音實測、LFO 逐曲校準、fade/tempo 指令、YM SFX 借槽、hot code SDRAM 佈局、WoF 精確版工具鏈、剩餘 stub 與每關中段 PC。

下一步建議：translator 正式啟用 IDLE_PC 並 harness 回歸；圖形 tilerec 等價打包器 + Stage 2 擷取驗證工具泛化；MD 側 boot/handshake 與 mkrom 打包出第一個可在模擬器驗證的 ROM 骨架（僅私人研究）；Z80 聲音播放器原型；試聽 cmd09 定案 3 首判斷題。

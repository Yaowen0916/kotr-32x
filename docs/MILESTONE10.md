# Knights of the Round 32X — Milestone 10

日期：2026-12-12。21:13 批准「32x請繼續吧」。cmd09 先用替代版（聽了覺得吵、可能是打王音樂，整機情境再定案，串流可逆）。私人研究、非商業；BIOS/ROM/資產未散布；`knights.zip` 結束 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨未修改。

## 結論先行

- **三線整合單一 ROM，gameplay 長跑通過**：pad coin/start、Stage 1 真 tile 圖形、Z80 BGM 全部接通。MAME scripted 輸入 4,799 幀（START→選角→Stage 1 交戰），logic_missed=0、dbg_bad=0、gfx_bad=0，logic:vblank 嚴格 1:1。整合 ROM `work/m10int/kotr32x_m10d.32x` SHA-1 `a8491a04…`，結構驗證 36/36 PASS。
- **BGM 隨 gameplay 切換出聲**：attract 靜音 → cmd00 選角 → cmd01 Stage 1 主題 → cmd1D 事件曲 → 回 cmd01，WAV 連續無空隙。
- **主要限制**：render 率 gameplay 4.46 fps（FB 全屏背景成本，logic 不掉幀），MD plane 上傳是正規下一步；電平低 21dB 待試聽定案；OKI 無鼓、SFX 未發聲、HUD/scene 選擇未做。

## 1. Pad 輸入（analysis/M10A_PAD.md）

- MD pad 全鏈路：pad1 → COMM0 → SH-2 pad_frame() → io_shadow（CPS1 IN0/IN1）→ IRQ2 解碼。START 一次投幣+開始進選角，Right+A 選角進 Stage 1。
- 重要根因 bug（M8 起）：MD boot.s jump table 少一個 md_rte，md_vblank 落在 vector 29 而非 level-6 的 vector 30，MD vblank 從未觸發。已修正，為整合基準。
- 映射比照 WoF：方向→IN1 P1，A/C 攻擊，B/C 跳躍（C 單按特殊攻擊），START 邊緣 coin+start 脈衝，MODE 只投幣。

## 2. 圖形層（analysis/M10B_GFX.md）

- FB blit 實作：slave SH-2 blit Stage 1 seg0 WBG1 背景（s3/s2 MD 量化 4×15 色）+ 真 sprite tile（CPS 精確色、32X CRAM 動態分配），M9 boxes 退役。
- Test-frame MAME 截圖對獨立 expected render exact 100.00%，分層皆 100%。
- Render 率 test frame ≈4.6 fps、純背景 ≈8.1 fps；MD plane 設計要點已寫入報告 §6。

## 3. 聲音（analysis/M10C_SOUND.md）

- Z80 播放器接進 ROM，30 首 drop-echo spread 串流（cmd09 替代版），指令鏈 SH-2 latch → COMM2 → MD → Z80 mailbox。
- 修正 M8D 兩個整機 bug：Timer B 單位 2304/YM clock（tempo 慢 8 倍）、YM2612 IRQ 未接 Z80；最終 Timer A polling + Bresenham，tick 精確 249.7/s。
- cmd01 全 loop WAV：loop 61.613s 無縫，電平低 21dB 為 gain staging 待定事項。OKI ring drain 正常，PWM 混音未做，本版無 OKI 鼓。

## 4. 整合與長跑（analysis/M10D_INTEGRATION.md）

- Cart 仲裁：scene.img 留 0x300000，BGM 搬 0x20000 空隙，免 SSF；COMM 0=pad、2=sound 無衝突；lo .bss 剩 4,708 B。
- 長跑 4,799 幀截圖 `work/m10int/m10d_stage1_f2400/f3600/f4799.png`，真 tile 背景捲動 + sprite 交戰；WAV `m10d_run.wav`。
- SFX cmd 丟棄 240 筆、OKI drain 1,686 筆（ovf 一次已記錄）。

## 5. 未驗證與下一步

未驗證：實機 pad/6 鈕 TH 時序、pad2/Team Player、實機 wait state、PAL tempo、OKI PWM 混音、YM SFX 借槽、cmd09 整機試聽定案、電平定案。

下一步建議：MD plane 上傳解決 render 率；HUD（scroll1）與 scene 選擇；OKI PWM 鼓 + SFX；Stage 2–7 圖形擷取（seg1 需 SSF 佈局）；電平/cmd09 試聽定案。

# Knights of the Round 32X — Milestone 11

日期：2026-12-12。22:41 批准「圓桌武士想請你繼續，因為看到那個成果實在太有期待了」。音樂已確認 OK。私人研究、非商業；BIOS/ROM/資產未散布（ROM 僅）；`knights.zip` 結束 SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨未修改。

## 結論先行

- **三線整合單一 ROM**：MD plane render、HUD/scene、OKI 鼓/SFX 全部接通。整合 ROM `work/m11int/kotr32x_m11d.32x` SHA-1 `9c7ebf707bcf219e7ce2738c1316df416fcac845`，verify 42/42 PASS，重建可重現。
- **Stage 1 Boss 擊敗**：god bot 9,000 幀（WRAM 狀態操控，已標明）Scorn 於 frame 8058 擊敗，stage 00→01；自然 pad 4,800 幀進 seg1。logic_missed/dbg_bad/gfx_bad 全 0。
- **Render**：gameplay 16.8–20.7 fps（M10 4.46 的約 4 倍；M11A sprite-only 37.2，HUD+PWM IRQ 成本），logic/scroll 60Hz 不掉幀。

## 1. Render 效能（analysis/M11A_RENDER.md）

- MD 68000 streamer 把 WBG1 s2/s3 串流進 VDP plane A/B，32X FB 只畫 sprite。test-frame 像素 exact 100%。
- Sprite-only 量測：title/選角 60 fps、gameplay 全段 37.2 fps（M10D 8.3 倍）。
- 新發現 cpu_bad 0x010CF6 覆蓋缺口，整合階段已修（seed +12 PC，insns 62,819，OVERLAP 0）。

## 2. HUD 與 scene（analysis/M11B_HUD_SCENE.md）

- HUD scroll1 正確渲染（血條/名字/分數/NEXT/INSERT COIN/START!/boss 血條），hud_miss=0。
- Scene 選擇：warning/title 黑底、選角肖像、seg0→seg1 自動切換、Stage 2+ 黑底不顯示錯誤村莊。
- seg0+seg1+HUD+肖像 union 塞進 1MB scene 槽免 SSF；Stage 2+ union 超 1MB，SSF 仍是前提。

## 3. OKI 鼓/SFX（analysis/M11C_OKI_SFX.md）

- SFX 絕大多數單一 OKI phrase 不需 YM 借槽；9 個 YM 合成 SFX 離線渲染成 pack phrase 同路徑播放。
- Slave SH-2 PWM timer IRQ 4-voice ADPCM 混音；FM 電平不動（確認 OK），PWM gain 配平後 -2.5dB，peak 無削波。
- 整合長跑鼓 3506/3506 drop 0、SFX 858 筆全路由。

## 4. 整合（analysis/M11D_INTEGRATION.md）

- COMM 仲裁：0 pad、2 BGM、4 OKI 鼓、6 cpu_bad、8/10/12 camera、14 packed bg_mode/scene/cam3y。
- Cart 免 SSF：combined scene 1MB @0x300000、OKI pack @0x2C0000；lo .bss 剩 1,932B。
- 截圖/WAV 在 `work/m11int/`（m11d_scorn_boss.png、m11d_stage1_clear.png、m11d_god.wav 等）。

## 5. 未驗證與下一步

未驗證：實機 flip 語意/PWM FIFO 與電平/pad TH/PAL、Stage 2+ scene（SSF 前提）、HUD 邊緣裁切、scene 偵測邊界、cmd09/鼓電平試聽定案。

下一步建議：render 再優化（master/slave 分半 blit）、Stage 2 圖形與 SSF 佈局、實機驗證、電平試聽定案。

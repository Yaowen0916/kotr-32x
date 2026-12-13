# KotR 32X M15A — DEMO 介紹破碎畫面調查與修復

日期：2026-12-13。工作樹 `work/m15a/`（由 `work/m14int/` 複製）。
ROM `work/m15a/kotr32x_m15a.32x`，SHA-1
`14c24c21683aa7fa9de37d75e30cbe30a52fa5df`，verify ALL PASS。
私人研究、非商業、不可散布資產；`knights.zip` 未修改，WoF_32X
未修改，聲音/PWM/OKI 未動。選角提示與殘影不在本線（另線處理），
整合由 coordinator 做。

## 症狀（PicoDrive 2.05 實測 M14，2026-12-13）

Lancelot 介紹畫面：文字缺字（"He is a talented..." 多字母缺失）、
肖像框金邊框但框內空黑、OFFENSIVE/DEFENSIVE POWER 重疊。
MAME 在 M14D ROM 上完整重現（非 PicoDrive 專屬）：attract 無按鍵
長跑，介紹每輪一位騎士輪替——Lancelot f1200–1560、Arthur
f6000–6360、Perceval f9840–10200（中間夾 demo gameplay、ranking、
credits、story、title）。Arthur/Perceval 介紹另有 Stage 1 森林
背景殘留（第一輪 Lancelot 背景為黑）。

## 根因（四個，皆有 census 證據）

探針 `work/m15a/probe_m15a.lua`：逐 60 幀狀態 log + 指定幀
s1/s2/s3/obj visible-window 逐格 census（codes only）+ 窗口累積
census。M14D census：`work/m15a/m15a_census.log`
（f900 logo、f1260 Lancelot、f3540 ranking、f4620 story、
f6060 Arthur、f9960 Perceval）。

### 1. 空肖像：tilemap window 原點負值被 byte 截斷（主因）

肖像是 scroll2（16x16，Lancelot 675A–67AF）+ scroll3（32x32，
1DA0–1DE1）tilemap，codes 大多已由 char-select union 打包
（僅尾端 s2 15–17 個、s3 1DA6 未打包）。但介紹畫面
s2x=s3x=-72，snapshot 的 window 原點 `c0=(s2x+64)>>4=-1`
存入 packet byte 後，slave `blit_tilemaps` 以 unsigned 讀回
（255），x 座標全部 ≥4056 被裁切，整層 tilemap 不畫。
金框可見是因為框是 scroll1 HUD（8E00–8E7F），不走 tilemap。
修復：packet bytes 15–18 定義為 signed window origin，slave 以
`(s8)` 解碼（snapshot 的 `c&63` idx wrap 本來就正確）。

### 2. 缺字/缺框/缺能力條：scroll1 codes 未打包

介紹文字是 scroll1 小寫字母（8860–8876 等），既有 KHUD 只含
gameplay HUD 用過的字母；金框下緣/右內側（8E15–8E7F 多個）、
能力菱形條（9280/9281/9290/9291）、底部名字尾段亦未打包。
每位介紹缺 s1 uniq 38–44 個。OFFENSIVE/DEFENSIVE POWER
「重疊」是原版排版（POWER 縮排在下一列、菱形條在右側兩列高），
條缺失時看起來像重疊；打包後與原版一致。
修復：`demo_codes.txt`（三介紹 + logo census union，s1 231 /
s2 306 / s3 108 / obj 607 codes）加入 pack union；s1 進 KHUD
（817 codes、737 bodies < BODY_SEEN 768 上限）。

### 3. Arthur/Perceval 背景殘留森林：MD plane blank 不可靠

介紹時 COMM14=0x2110、MD `BG_APPLIED=4`（planes off）讀回
正確，但畫面仍有 Stage 1 森林——`md/bg_plane.s` bg_switch 的
name-table clear（緊密 clr.l 迴圈）寫入被丟棄，疑 VDP FIFO
overflow。ranking、Stage 2 demo（mode 0）同樣殘留。
修復（不依賴 MD clear）：非 gameplay（bg_mode != 1）時 FB 以
保留的 opaque-black CRAM slot 254 填滿（原 slot 0 透明），
allocator 上限改 253。mode 0/2 本來就設計 planes off、黑底，
此舉只是強制設計意圖；gameplay 維持透明 slot 0，MD 背景照常
透出。MD clear 本身未動（coordinator 若修 DMA fill clear，
此 FB 黑填仍正確、只是冗餘）。

### 4. 附帶發現：title logo 黑屏期 + 小騎士 pose 缺 tile

title 風景 pan 後（f840–1140）原版是石劍 logo 畫面，s2 80 +
s3 59 codes 全未打包，整段黑底只剩版權字（M12C 只打包風景）。
介紹右下小騎士 level-up 動畫 pose/effect obj codes 亦多未
打包（窗口累積 union 缺 207 個，含 20 個全透明 tile）。
兩者一併打包進 demo_codes（logo census f900 + 三介紹窗口
累積 obj）。Spill 超出 title gap，新增第二溢出區
`packed/demo_bodies.bin` @ cart 0x074000（BGM streams 結束
0x073F78 後、prg @0x80000 前的未用 gap；Z80 index banks
4..14 與 loop point 全在 BGM blob 內，不讀此 gap）。

## Cart 空間（整合注意）

pack 後：scene image 用滿至 descriptor（used_end=0xFF000）；
title_bodies 81,520 B（gap 剩 400 B）；demo_bodies 32,256 B
（0x74000–0x7BE00，gap 剩 16,896 B）；sh2.bin 結束 0xA5B4
（title 前 gap 6,732 B）；.hot 13,444 B；lo .bss free 380 B。
其他線若再加 tile/code，優先用 demo gap 剩餘 16.9 KB。

## Diff 檔案清單（相對 work/m14int/，僅 source）

- `sh2/render_gfx.c`：signed tilemap window origin；FB opaque
  black（slot 254 保留、allocator ≤253、fb_clear(bg_mode!=1)）。
- `demo_codes.txt`（新）：介紹/logo codes（codes only）。
- `tools/pack_combined.py`：demo_codes 加入 union；spill 第二
  溢出區 demo_bodies @0x074000；manifest 計數。
- `tools/mkrom.py`：DEMO_BODIES 參數、放置與碰撞斷言。
- `tools/verify.py`：M15A title、demo region/gap/code 檢查
  （全透明 tile allowlist 20 個）。
- `build.sh` / `run_mame.sh` / `md/boot.s` / `sh2/main_m10.c`：
  ROM/boot card/title 改名 M15A（syms_m15a.txt）。
- `probe_m15a.lua` / `run_m15a.sh`（新）：本線探針與跑次 script。
- 產物：`kotr32x_m15a.32x`、`packed/{s1_combined_scene.img,
  title_bodies.bin,demo_bodies.bin,manifest.json}`、build/。

未動：選角提示、殘影、聲音、MD streamer、gameplay render 路徑
（fb_clear 僅 bg_mode!=1 行為改變；slot 上限 254→253 對
gameplay 影響為少一個 CRAM slot，reset 門檻 205 不變）。

## 驗證

最終 ROM attract 長跑 10,320 幀（`m15a_final_attract.log`，
截圖 `snap_m15a_final/`，拼圖 `m15a_intros_montage.png`）：
logo f900、Lancelot f1260、Arthur f6060、Perceval f9960
四畫面完整（肖像、文字、能力菱形條、底部名字/LEVEL、小騎士
sprite、黑底）。計數器（介紹窗口內增量）：

| 窗口 | render | tilemiss | hudmiss | sprmiss |
|---|---:|---:|---:|---:|
| logo f840–1140 | +10 | 0 | 0 | 0 |
| Lancelot f1200–1560 | +37 | 0 | 0 | +57 |
| Arthur f6000–6360 | +39 | 0 | 0 | +67 |
| Perceval f9840–10260 | +43 | +43 | 0 | +40 |

sprmiss/tilemiss 增量全為全透明 tile（67B5 每 render 一次、
obj blank allowlist），blit 畫出空白、與原版相同；窗口累積
census s1/s2/s3/obj 無 entry 者僅該 20 個 blank code。
全程 logic_missed/dbg_bad/gfx_bad=0。對照 M14D 同窗口：
tilemiss 每 render 約 +107–129、hudmiss 每 render 約 +110。

嚴格時序探針（work/m14c/probe_strict.lua + analyze_strict.py）：
attract 3,600 幀 PASS（cram_disp/burst_spill/rejected/cram_late/
fb_latch/comm14_disp 全 0，fs_vblk=0，render=flip=676；
`work/m14c/strict_m15a_attract.log`）；god bot 6,600 幀 PASS
（同判準全 0，fs_vblk=0，render=flip=1,206；
`work/m14c/strict_m15a_god.log`），gameplay 無回歸。

## 重跑指令

```
cd work/m15a && bash build.sh
# attract 全程（三介紹，約 172 秒模擬時間）
bash run_m15a.sh kotr32x_m15a.32x 172 m15a_final_attract.log \
  snap_m15a_final 10320 "900,1260,6060,9960" 60 \
  build/syms_m15a.txt "1200-1560,6000-6360,9840-10200"
# 快速版（logo + Lancelot）
bash run_m15a.sh kotr32x_m15a.32x 28 m15a_fix1.log \
  snap_m15a_fix1 1680 "900,1260" 60 build/syms_m15a.txt \
  "840-1140,1140-1620"
# 嚴格時序探針（work/m14c/）
bash run_mame.sh ../m15a/kotr32x_m15a.32x probe_strict.lua \
  strict_m15a_attract.log 65 3600 ../m15a/build/syms_m15a.txt ""
bash run_mame.sh ../m15a/kotr32x_m15a.32x probe_strict.lua \
  strict_m15a_god.log 115 6600 ../m15a/build/syms_m15a.txt god
python3 analyze_strict.py strict_m15a_attract.log strict_m15a_god.log
```

## 未驗證 / 已知未修（非本線範圍）

- PicoDrive/實機待 重測：肖像/文字/能力條完整、Arthur/
  Perceval 黑底、logo 出現。本機無 PicoDrive；MAME 已重現並
  修復原症狀，但 flip/CRAM 時序類問題 MAME 會掩蓋（M11–M14
  教訓）。FB opaque black 與 signed origin 為確定性邏輯，
  預期 PicoDrive 同結果，仍需實測確認。
- attract 其他畫面仍有未打包 tile（census 量測，FB 黑底佔位
  取代錯誤森林）：ranking 背景 s2 53 codes + 名字 s1 缺字、
  story 插圖 s2 137 + s3 38 codes、credits s1 捲動
  （snapshot window 固定列、s1y 捲動未跟隨）。Stage 2+ scene
  未接入（既有限制），demo 進 Stage 2/3 時 sprites+HUD 黑底。
- MD name-table clear 丟寫根因（疑 FIFO）未在 MD 側修復，
  以 FB 黑填繞過；若其他線需要 MD plane 在 mode 0/2 顯示
  內容，須先修 clear（建議 DMA fill）。
- 多人 pad、PAL 未驗證（既有）。

# KotR 32X M12D — M12B flip/CRAM 時序 + M12C title/boot 整合

日期：2026-12-13。整合 ROM `work/m12int/kotr32x_m12d.32x` SHA-1
`fa3f5b64a033488e41a62d8f692df0ec1fb73f58`，verify **47/47 PASS**，
重建同 SHA-1。私人研究、非商業、不可散布；BIOS/ROM/資產未散布。
`knights.zip`（user/files 與 mame/roms 兩份）結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨
（HEAD `a351c29`，未修改），M11D/M12B/M12C ROM 未覆蓋
（SHA-1 分別 `9c7ebf70…`、`2ac7e706…`、`9f24b4f9…`，與各報告一致）。

## 結論先行

- M12B（WoF 式 flip_pending：slave 完成才請求 flip、master vint
  開頭等 FS 變化後在 blank 內上傳 CRAM 才釋放 FB、snapshot 提前）
  與 M12C（title tile 打包 overflow 放 cart 0x00C000、scene 邏輯
  guard、DISPMODE 最後設定）已合併為單一 ROM，四條 MAME 驗證
  全過：逐幀 boot→title、自然排程 4,800 幀、god 長跑 9,000 幀、
  延遲排程序列 boot→title→選角→Stage 1→Boss→Stage 1 Clear
  （11,500 幀）。
- flip/CRAM 儀表四跑一致正常：render=flip=flip_req（自然
  1,360、god 2,367、序列 3,072）、fen_timeout=0、
  cram_late 2–4 次（同 M12B 已知項，約千分之一幀）、
  logic_missed/dbg_bad/gfx_bad/cram_overflow/snd_q_drop/
  pwm_q_drop/oki drop 全 0。
- title 長黑已消失且與正確 flip 時序共存：逐幀量測黑只剩
  f1–57（boot ROM）與 f706–755（warning→title 轉場），
  title f756 起全屏（f800 49 色、f1100 46 色）。
- render 率在可比區間（600–2,400）與 M12B/M12C 相同；
  重載戰鬥區間三跑軌跡分歧（見 §4），數字不可直接歸因於
  整合退步，但也不宣稱已證明零成本——實機仍待 重測。

## 1. 合併方式（work/m12int/，以 m12c 為底疊 m12b）

| 檔案 | 來源 | 處理 |
|---|---|---|
| `sh2/render_gfx.c/.h` | M12B 原樣 | flip 狀態機 + 儀表計數器，未改 |
| `tools/pack_combined.py`、`tools/mkrom.py`、`title_codes.txt`、`packed/title_bodies.bin` | M12C 原樣 | title 打包與 0x00C000 overflow，未改 |
| `sh2/main_m10.c` | M12B 為底 + M12C 兩處 | 見下衝突處理 |
| `build.sh` | M12C 為底 | 改名 m12d + M12B 儀表 symbol 清單；mkrom 的 title_bodies 參數保留 |
| `tools/verify.py` | M12C 為底 | 標題改 M12D；title 區間/308+86 code 檢查保留（47 項） |
| `md/boot.s` | 兩線皆僅標題 | M12D |
| `run_mame.sh`、`probe_m12d.lua` | M12B 為底 | 改名 m12d；probe 新增 `M12_OFF` 排程平移（title 序列用）與 title 截圖點 |
| `probe_boot_m12d.lua` | M12C probe_boot | 加 M12B flip/CRAM 計數器欄位 |
| `analyze_m12d.py` | 新增 | log counter/render 率/截圖色彩統計 |

main_m10.c 兩個真衝突的處理：

1. **boot card / DISPMODE**：M12B 在 DISPMODE 已設定下做
   VBLK 等待、CRAM 上傳、FEN 等待、雙 buffer 畫卡、vblank 內
   palette 重上傳；M12C 要求 DISPMODE 最後才設（front buffer
   未初始化內容不可露出）。合併版保留 M12B 全部等待與重上傳，
   DISPMODE 移到重上傳之後才設——雙 buffer 都有卡、palette
   在 blank 內上傳完才露出 32X layer。代價是 boot card 比
   M12C 晚約 1–2 幀（f58 全屏，M12C f58 全屏、黑至 f56；
   合併版黑至 f57），warning→title 轉場黑 f706–755
   （M12C f704–754）。實機上 DISPMODE 在 vblank 內設定
   應無部分幀問題，MAME 截圖 f58 起完整。
2. **scene 邏輯位置**：M12B 把 scene 選擇搬進 vint 開頭的
   `gfx_vint_early()`（舊邏輯）；M12C 改的是舊位置的邏輯
   （tilemap mode 不受 scene_valid 擋、WBG1 加
   `io_cpsb[18]==0x1F` guard）。合併版把 M12C 邏輯寫進
   `gfx_vint_early()`，註解同步更正「title 非 scroll1-only」。

**0x00C000 佔用**：title_bodies 60,384 B 佔 cart
0x00C000–0x01ABE0（後接 BGM @0x020000，剩 21,536 B 空隙）；
sh2.bin 合併後 8,400 B（M12B 8,352 / M12C 8,252），結束於
0x00A0D0，距 0xC000 還有 7,984 B——上限 0x4000 的 assert
（mkrom）餘裕充足，本次合併新增程式碼沒有逼近上限。
verify 的 gap 檢查（sh2..title、title..bgm 皆 0xFF padding）
全 PASS。

## 2. 逐幀 boot→title（不按鍵，probe_boot_m12d，1,559 張截圖）

`snap_boot/32x/`（0000.png = frame 1），log `m12d_boot.log`：

| 區間 | 畫面 |
|---|---|
| f1–57 全黑 | 32X boot ROM/ICD + MD handshake + card 繪製（DISPMODE 未設） |
| f58–132 | KOTR 32X M12D boot card 全屏（10 色） |
| f133–705 | 版本字 → WARNING 黑底白字 |
| f706–755 全黑（50 幀） | warning→title 轉場（街機 39 幀 + title 首幀 tilemap render） |
| f756–~1364 | **title 風景+劍全屏**（f800 49 色、f1000/f1100 46 色、100% 非黑） |
| f1400 起 | attract 版權/角色介紹，部分 tile 未打包（既有限制） |

counter（f800）：render=flip=flip_req=359、bgmode=2、obj=16、
cram_used=70、cram_vblk=357、cram_late=2、fen_timeout=0、
hud_miss=0、dbg_bad=0。代表截圖 `m12d_title_f800.png`、
`m12d_bootcard_f60.png`。

## 3. 自然排程 4,800 幀（M11D 排程，START@600）

`bash run_mame.sh 82 m12d_run.log m12d_run.wav snap_m12d "" 4800`

- final：render=flip=flip_req=1,360、cram_vblk=1,358、
  cram_late=2、fen_wait=1,359、fen_timeout=0、flip_defer=104、
  snap=1,361、displayed_seq=1,360；logic_missed/dbg_bad/
  gfx_bad/cram_overflow 全 0；scene 切 seg1（switches=6，
  poolmin=591、bgovf=0）；tile_miss=34（同 M11D/M12C）；
  OKI 1802/1802、drop 0；snd_q_drop/pwm_q_drop=0。
- hud_miss=47（f4500 後、seg1 區間累積；M12B/M12C 同排程
  為 0，但本跑 seg1 到達較早、軌跡不同，見 §4；god 跑
  hud_miss 本就非 0，M11D god 為 444）。
- **sprite 每幀可見**：連續截圖 2400–2439 色彩數 96–121、
  3000–3039 為 80–88，皆遠超 MD plane 上限 60 色 →
  FB sprite/HUD 層每幀在場。f2400 目視人物/HUD/背景正確
  （`m12d_stage1_f2400.png`），選角 f800 104 色
  （`m12d_charselect_f800.png`）。

## 4. render 率（renders/600 幀）

| 區間 | M12B | M12C | M12D |
|---|---:|---:|---:|
| 600–1200（選角） | 5.3 | 5.4 | 5.4 |
| 1200–1800 | 20.0 | 20.0 | 20.0 |
| 1800–2400 | 18.7 | 18.8 | 18.7 |
| 2400–3000 | 16.9 | 16.0 | 12.7 |
| 3000–3600 | 17.4 | 17.7 | 13.6 |
| 3600–4200 | 16.7 | 17.6 | 20.7 |
| 4200–4800 | —（跑至 4500） | 20.3 | 15.9 |

600–2,400 三版幾乎逐幀相同（render 數 2,400 幀時
B 729 / C 733 / D 731），整合本身在此區間零成本。2,400 後
戰鬥軌跡分歧：同在 gate（s2x≈450），但 energy（f3000：
B/C 8、D 20）、obj 組成、seg1 到達時間（D f4200 已 seg1、
C f4800 才切）都不同，render 數差異與場景內容綁在一起，
無法單獨歸因於 flip/title 合併。flip_defer 比例
（D 104/1360=7.6% vs B 110/1366=8.0%）沒有惡化。
選角 5.4 fps 為既有 tilemap blit 成本，未處理。

## 5. god 長跑 9,000 幀 + 延遲排程序列 11,500 幀

god bot 為 WRAM 操控（energy/lives/invincibility/level/timer，
probe 內標明），非自然遊玩。

- **god 9,000**（標準排程）：SEG1 f4507（M11D f3804），
  Boss 競技場（s2x=576）戰鬥至 f9000 轉場（bg_mode 0），
  Stage 1 Clear 未在 9,000 幀內觸發（M11D f8058；軌跡差異，
  非卡死——logic/render 持續推進）。final render=flip=
  flip_req=2,367、cram_vblk=2,364、cram_late=3、
  fen_timeout=0、flip_defer=245、logic_missed/dbg_bad/
  gfx_bad 全 0、OKI 3740/3740。Boss 截圖 `m12d_god_boss.png`
  （Scorn + 血條 + HUD 完整）。
- **序列跑**（`OFF=550` 延遲 START 至 f1150 看完 title，
  god，11,500 幀）：boot card f60 → warning f590 →
  title f800/f1100 → 選角 f1300 → Stage 1 f2000 →
  seg1 f4332 → Boss（Scorn）f6132 → STAGE 1 CLEAR 畫面
  f7932 → stage byte 00→01 f8150。截圖
  `m12d_seq_f{60,590,800,1100,1300,2000,4332,6132,7932,8150}.png`，
  全程畫面完整。final render=flip=flip_req=3,072、
  cram_vblk=3,068、cram_late=4、fen_timeout=0、
  logic_missed/dbg_bad/gfx_bad 全 0、OKI 4145/4145、
  stage=1（Stage 2 區間 hud_miss/tile_miss 為既有未打包項）。

## 6. 未驗證與下一步

- **實機/嚴格模擬器未驗證**（同 M12B/M12C）：MAME 不強制
  FEN/PEN，本報告證明的是序列符合手冊 + MAME 無回歸 +
  title 可見。原實測環境（開頭黑、人物偶現）需以
  `kotr32x_m12d.32x` 重測：預期 boot card 約 1 秒後出現、
  warning 後 title 風景、人物/HUD 每幀在場。
- cram_late 2–4 次/跑（vint 入口已過 vblank）：實機該幀
  palette 沿用前幀一幀，下一幀自動修正；若實測偶見一幀
  錯色，再做 M12B 報告所述延後上傳補強。
- attract 後段與 Stage 2+ 未打包 tile、選角 5.4 fps、
  boot card 仍是測試卡（M12D 字樣）——既有限制，未在本任務
  處理。PAL、pad TH 同 M11 清單。
- 環境備註：VM rootfs 重置後 `/usr/games/mame` 不存在，
  本次以 apt cache 的 mame 0.264 deb 解壓至
  `~/workspace/tools/mame-root/` 執行；`run_mame.sh` 已加
  fallback 偵測（系統 mame 優先）。

產物（`work/m12int/`，私人研究不散布）：ROM、build/verify log、
`m12d_{boot,run,god,seq}.log/.wav`、`snap_{boot,m12d,god,seq}/`、
代表截圖 `m12d_*.png`、`probe_m12d.lua`、`probe_boot_m12d.lua`、
`analyze_m12d.py`。重跑：`bash build.sh`、
`bash run_mame.sh 82`（自然）、
`bash run_mame.sh 155 m12d_god.log m12d_god.wav snap_god god 9000`、
`OFF=550 bash run_mame.sh 195 m12d_seq.log m12d_seq.wav snap_seq god 11500`。

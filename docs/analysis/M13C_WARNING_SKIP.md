# KotR 32X M13C — 區域販售 WARNING 畫面跳過

日期：2026-12-13。區域販售版權宣告不保留。私人研究、非商業、
不可散布；`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨
（HEAD `a351c29`，未修改），M12D 樹/ROM 未覆蓋。工作樹 `work/m13c/`
（m12int 複製後修改），ROM `work/m13c/kotr32x_m13c.32x` SHA-1
`b4d9bc71f55d0587c6fa7af60583dace47c80c71`，verify **47/47 PASS**，
重建同 SHA-1。

## 結論先行

- **boot→title 由 f756 提前到約 f202（截圖確認 f220 全屏 title，
  49 色），省 554 幀 ≈ 9.2 秒。** boot card（f58–132）與
  warning→title 轉場黑（約 50 幀）不變；版本字/WARNING 原本佔
  f133–703，現在壓縮在 f133–150 的 18 個 vblank 內閃過。
- 做法不是改 timer 值，而是**該任務存活期間每 vblank 跑 32 個
  logic 幀**（fast-forward）：街機邏輯序列完全相同地執行，只是
  牆鐘時間壓縮——版本字、WARNING 逐字、清除、主任務 spawn 全部
  照常發生，title/attract 之後恢復正常速度。一次性 guard，任務
  死後永不再加速（slot 後續被重用已實測不會誤觸）。
- 四條 MAME 驗證全過：無按鍵 boot→title→attract demo、跳過期間
  按 START 直接進選角、原自然排程 4,800 幀進 Stage 1、
  baseline 對照逐幀 task 狀態。logic_missed/dbg_bad/gfx_bad/
  snd_q_drop 全程 0。

## 1. WARNING 等待邏輯定位（反組譯 prg.bin + baseline 實測）

街機 boot 訊息任務：credit task（0x19B4）spawn entry 0x92B4、
參數 4、slot 偏移 0xE0 → 跳表 0x92C2+0x216 = **0x94D8**，任務表
`$FF804C` + 0xE0 = **slot 14，`$FF812C`**（state byte，timer 在 +1）。
序列（0x94D8 起）：

| 步驟 | 內容 | 等待 |
|---|---|---|
| `jsr 0x26F8` | 清 scroll1 | — |
| `moveq #0x1A; jsr 0x2E90` | 即時印版本字（KNIGHTS OF THE ROUND / 911127 / ETC，訊息表 0x74004 idx 0x1A） | — |
| `move #180; jsr 0xEB8` | sleep 原語：trap3 handler 0xEC4 寫 state=1、timer=D0，IRQ 0xC30 每幀倒數、歸零 state→4 | **180 幀** |
| `move #0x30; jsr 0x2F3C` | 以 code 0xF020 重印同版面（idx 0x18，JAPAN 版）= 擦除版本字 | — |
| `move #0x1D; jsr 0x3088` | **WARNING 逐字列印**（idx 0x1D，ETC 版區域販售宣告，11 行共 332 字），每字 `sleep 1` | **332 幀** |
| `moveq #60; jsr 0xEB8` | 停留 | **60 幀** |
| `jsr 0x26F8` + spawn 0xF680/0x6838E/0x1C58 + `jsr 0xE96` | 清畫面、spawn 主任務、自殺（state→0） | — |

合計 572 logic 幀。baseline 實測（`probe_warn.lua` 跑 M12D ROM，
`m13c_base_warn.log`）逐項吻合：f131 task14 state=08（spawn）、
f132 state=01/timer=0xB3（180 倒數中）、f310 timer=01 後
state/timer 恆 01/01（逐字 sleep 1，hudcells 26→335）、
f700 timer=03（尾段 sleep 60）、f703 state=08、f704 state=00
且主任務群 spawn、f756 title（stage=08）。

**為何不改 timer**：sleep 180/60 可用 timer=1 砍掉，但逐字列印
是 332 次 sleep 1，外部改 timer 砍不掉；且 timer 改 0 會在 IRQ
`subq #1` 變 0xFF 永不歸零、任務掛死。改 state=4 也只是一幀
一字。故採 fast-forward 整段任務。

## 2. 實作（work/m13c/sh2/main_m10.c，master_vint）

`logic_frame()` 後加一次性 fast-forward 區塊（約 15 行 + 註解）：

- slot 14（`SD_WRAM[0x812C]`）state 非 0 → `warn_seen=1`，每
  vblank 額外跑最多 31 個 `logic_frame()`（連同正常 1 個共 32），
  slot 變 0 立刻停（不 overshoot 進 title 動畫）。
- slot 見過存活後變 0 → `warn_skip_done=1`，永不再加速；
  `warn_skip_frames` 上限 600 作 failsafe，slot 卡死/重用也
  不會加速 gameplay。
- 新計數器 `warn_skip_frames`/`warn_skip_done` 進 syms 供 probe。
- pad 每 logic 幀照常取樣：跳過期間按 START，coin/start 脈衝
  序列（pad_kotr.h 的 0/30/80 幀排程）跟著壓縮，實測直接進
  選角（見 §3），不需在 title 再按一次。
- 32 幀/vblank 的預算：warning 期 logic 約 0.3 ms/幀（M12A
  量測），約 10 ms < 16.7 ms 幀長；實測 logic_missed=0。
- 其餘僅改名：ROM/card/標題 M12D→M13C（build.sh、run_mame.sh、
  tools/verify.py、md/boot.s、fb_text），新增 `probe_warn.lua`、
  `probe_m13c.lua`（probe_m12d 複製）。sh2.bin 8,400→8,576 B，
  距 title_bodies @0xC000 仍有 7,808 B gap（verify 檢查 PASS）。
  翻譯碼、prg.bin、聲音、render 路徑未動。

## 3. MAME 驗證

1. **無按鍵 boot→title**（`probe_warn.lua`，900 幀，
   `m13c_warn.log`）：FF 在 f133–150，`warn_skip_frames=554`、
   f150 lframes=574（= baseline f704 的值，序列等價證明）、
   task14 死亡、主任務 spawn；stage=08 於 f190、title 首幀
   flip 約 f201、**f220 截圖全屏風景+劍 49 色**
   （`m13c_title_f220.png`，baseline f756）。missed/dbg/
   sndqdrop 全 0。boot card f60、跳過中段 f140（擦除後殘影）
   截圖 `m13c_bootcard_f60.png`、`m13c_skip_f140.png`。
2. **attract 不破**（無按鍵 2,000 幀，`m13c_attract.log`）：
   title 至約 f800 → attract 介紹 f900 → 角色介紹 f1200–1500
   → **demo Stage 1 f1800–2000**（bg_mode=1、obj 52→79，
   `m13c_attract_demo_f1800.png`），整體比 baseline 提前 554 幀，
   流程形狀不變。
3. **跳過期間按 START**（f140 按，1,200 幀，`m13c_press.log`）：
   coin/start 壓縮後在主任務 spawn 後生效，**f180 已進選角**
   （hudcells=610，f220 截圖 104 色 =
   `m13c_press_charselect_f220.png`，與 M12D 選角同色數）；
   且 slot 14 之後被選角任務重用（state=01）而
   `warn_skip_frames` 停在 554 不再增加——one-shot guard 實測有效。
4. **自然排程回歸**（原 M12D 排程 START@600，4,800 幀，
   `m13c_run.log`）：START 現在落在 title 期，選角 f720–900、
   Stage 1 bg_mode=1 自 f1800、final render=flip=flip_req=977、
   logic_missed/dbg_bad/gfx_bad/cram_overflow/snd_q_drop/
   fen_timeout 全 0、cram_late=2（同 M12D 已知項）、
   tile_miss=29、hud_miss=24（軌跡與 M12D 不同：進遊戲早
   554 幀，數字不可直接對比）、OKI 1927/1927。

## 4. 已知取捨 / 未驗證

- 版本字與 WARNING 仍會在 f133–150 快速閃過（約 0.3 秒，
  每 vblank 顯示一個中間狀態），不是完全不顯示——這是
  「序列照常執行」的代價，換取零副作用。若 想連閃爍
  都不要，可在 FF 期間凍結 flip（代價：boot card 多停 18 幀），
  本任務未做。
- boot card 仍佔 f58–132（RAM test + card，M12C 已知項）；
  本任務只砍 WARNING 段，boot→title 約 3.4 秒的主要剩餘是
  32X boot ROM 黑（f1–57）+ card + 轉場黑，皆非 WARNING。
- 實機未驗證：32 logic 幀擠在一個 vblank 內的 master 負載
  （MAME logic_missed=0、估算約 10 ms；實機 SH-2 速度與
  MAME 的差異同 M12 清單，待 實測環境確認）。
  PWM 服務在 FF 的 18 個 vblank 內被推遲到 vint 結束，
  該段無聲音指令（snd_q_drop=0），title 音樂在 FF 後才開始。
- PAL、pad TH 同 M11/M12 清單，未處理。

產物（`work/m13c/`，私人研究不散布）：ROM、build/rebuild log、
`m13c_{base_warn,warn,attract,press,run}.log/.wav`、
`snap_{base,m13c,attract,press,run}/`、代表截圖 `m13c_*.png`、
`probe_warn.lua`。重跑：`bash build.sh`、
`PROBE=probe_warn.lua bash run_mame.sh 20 m13c_warn.log m13c_warn.wav snap_m13c "" 900`、
`bash run_mame.sh 82`（自然排程）。

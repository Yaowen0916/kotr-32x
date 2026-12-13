# M13A — 人物移動閃爍／攻擊殘影／HUD 裁切修復

日期：2026-12-13。整合樹：`work/m13a/`（由 `work/m12int/` 複製）。
ROM：`work/m13a/kotr32x_m13a.32x`，SHA-1 `a757eef601514c3d63e01ecd805743197206aa72`，
verify 47/47 PASS。`knights.zip` SHA-1 不變
（`06fa095f6098ea1cc3976c4da96d1d2453366b99`），WoF_32X 未修改，
聲音／PWM／OKI 未動（drop-echo 維持 定案）。

## 症狀（PicoDrive 2.05 實測 M12）

1. 人物移動閃爍。
2. 移動搭配攻擊有殘影。
3. 三人畫面 HUD 字型裁切重疊（Lancelot／Arthur／Perceval）、
   畫面中央橫向殘影條、左右邊界裁切。

## 根因

### 1. 背景與 sprite 層時間不一致（主因）

MD 68000 以 60Hz 套用 camera scroll，slave sprite/HUD render 只有
約 13–21fps。M12D baseline 逐幀量測（移動段 frame 2000–2399，
400 幀）：camera 變動 164 幀，其中 **118 幀背景在捲動而 sprite
層凍結**。人物相對背景漂移 3–4 幀後 snap，攻擊特效（短命
sprite）被延遲顯示並 удерживаться 數幀——即移動閃爍與攻擊殘影。
FB 每 render 全清（`fb_clear()`），不是舊 sprite 未清除。

### 2. CRAM slot 每幀重分配

M12 每幀依 HUD→sprite 順序重新分配 colour→slot。移動時 slot
對應改變；若新幀先以舊 CRAM 顯示一幀（flip defer、vint 延遲、
swap 時機），顏色錯位、priority bit 缺失而被 MD 背景蓋掉，表現
為閃爍。靜止時分配不變，故不明顯。

### 3. Flip defer 一整幀

Slave 在 vblank 完成 render 時，M12 仍 defer flip 到下個 vint，
packet 狀態齡再加一幀，攻擊殘影加重。

### 4. Packet cache 一致性（實機）

Master 以 cache-through alias 寫 packet，slave 原本以 cached
alias 讀（crt0 CCR `0x11` 啟用 cache）。PicoDrive 不模擬 SH-2
cache（其 `pico/32x/memory.c` 註解明言），故非 PicoDrive 機制；
但實機會讀到舊 packet（舊 sprite 位置＝殘影），一併修正。

### 5. HUD 384→320 centre crop

M11B 已知限制：HUD 未重排，P1 肖像左半、P3 右側被切。三人
attract demo 畫面即 截圖來源（本機僅 P1 pad 接線，
attract probe 已證實三人 HUD 出現於 demo gameplay）。

### PicoDrive 時序查證（notaz 原始碼）

- `pico/32x/32x.c` `p32x_start_blank()`：vblank 起點設
  VBLK｜PEN、執行 pending FB swap，之後才觸發 VINT。
- `pico/32x/memory.c`：FS 寫入在 display 期間只設 pending，
  vblank 才 swap；vblank 期間寫 FS 立即 swap。CRAM 寫入無 PEN
  強制拒絕，但值改變時 `Pico32xDrawSync` 同步已繪 scanlines——
  CRAM 上傳落入 display 會造成橫向色帶（中央殘影條的可能
  疊加來源）。

## 修復（`work/m13a/sh2/render_gfx.c` 為主）

1. **Camera coherence**：master 不再每 vint 發佈 camera。Flip
   完成（FS 確認變化）時發佈該 packet 自帶的 camera，使 MD
   背景與 sprite 層同步 step。Mode／scene 變化或首次發佈時
   立即發佈（title／選角／seg 轉換需即時切換）。
2. **CRAM slot 持久分配**：colour→slot hash 與 shadow 跨幀
   保留；僅 mode／scene 變化或 slot 數 >205 時在 render 開頭
   reset。**增量上傳**：只上傳尚未進硬體 CRAM 的新 slot
   （epoch 追蹤），vblank/PEN 窗口大幅縮短。
3. **Slave vblank 即時 flip**：render 在 vblank 完成時，slave
   先上傳增量 CRAM 再寫 FS 立即 flip，不再 defer 一整幀；
   master vint 若 flip pending，先上傳 CRAM 再等 FS 變化才
   釋放 FB。
4. **Packet cache-through 讀取**：slave pkt／hpkt／tpkt 改
   `CT()` alias，與 master 寫入一致。
5. **Compact packet**：master snapshot 預先過濾並 compact
   obj／HUD／tilemap entries（抵銷 CT 讀取成本）。
6. **HUD 5/6 水平縮放重排**：arcade x→screen x=x*5/6，每
   cell 寬 6 或 7px（查表，無除法）。名字／血條／肖像完整、
   區塊不重疊；字型擠壓 1–2px。Sprite／BG 維持 centre crop。
7. **Static-frame skip**：master snapshot 計算 packet hash
   （entries＋palette＋scroll/scene regs），與上幀相同則 slave
   跳過 render／flip。靜止畫面（title／選角／warning）不重
   render。
8. HUD 效能：index hash cache、per-group slot cache、cart
   longword row 讀取、全透明 row 跳過（HUD blit 是 render
   主成本，停用診斷顯示約佔一半）。

新 counters：`gfx_cram_reset`、`gfx_cram_slave`、`gfx_cam_hold`、
`gfx_flip_wait_fs`、`gfx_skip_static`。

## MAME 量化（自然排程，frame 2000–2399 連續 400 幀）

| 指標 | M12D baseline | M13A |
|---|---|---|
| Sprite/HUD 在場（色彩數 >60） | 401/401 | 405/405 |
| 背景捲動而 sprite 凍結幀 | **118** | **0** |
| Camera 變動幀 | 164 | 50（僅 flip 幀） |
| Displayed 幀間隔 | 2–5 幀（3:47, 4:53） | 3–6 幀（4:60, 5:20） |
| cram_late / flip_defer | 1 / 35 | 0 / 0 |
| logic_missed / dbg_bad / gfx_bad | 0/0/0 | 0/0/0 |

Render 率（同排程）：

| 區間 | M12D | M13A |
|---|---|---|
| 1800–2100 | 21.2 fps | 18.8 fps |
| 2100–2400 | 16.0 fps | 14.2 fps |
| 2400–2700 | 13.2 fps | 14.0 fps |

Gameplay 整體約低 6%：HUD 全寬縮放（每 cell 多寫像素）與
camera coherence 的取捨；重負載區間反而提升。靜止畫面因
static skip 不再 render（attract/title 顯示幀保留，packet
序號照常推進）。診斷確認 HUD blit 為主成本；word-pack 合併
版因 .hot 區超出 208B（rom.bin 侵入 OKI slot）已放棄，
保留本版。

Attract probe（3600 幀，無輸入）：三人 demo HUD
Lancelot／Arthur／Perceval 名字、肖像、血條、INSERT COIN
完整不裁切不重疊（`work/m13a/m13a_attract_3p_f3000.png`）；
1P gameplay Arthur 與底部 SWORD MAN boss bar 完整
（`work/m13a/m13a_stage1_f2399.png`）。logic_missed／dbg_bad／
gfx_bad 全程 0。Attract 1800–2200 mode2 轉場 hud_miss 大量
累積（未打包 code），為既有現象，非本次引入。

## 未驗證／限制

- **PicoDrive／實機需 重測**：MAME 即時交換會掩蓋時序
  問題（M11 教訓）。本次修復針對 PicoDrive 原始碼語意設計，
  但未在 PicoDrive 實跑。
- Sprite／BG centre crop（384→320）仍為固有限制，左右邊緣
  sprite 會被切；僅 HUD 已重排完整。
- HUD 字型 5/6 擠壓，筆畫較 arcade 原版窄 1–2px。
- Static skip hash collision 理論上可凍結一幀至 hash 改變
  （32-bit FNV 類混合，機率極低）。
- CRAM reset 幀（slot >205 或 mode/scene 變化）全量上傳，
  該幀 slot 對應改變，靠增量上傳時機控制在 vblank 內；
  attract 重負載（obj 200+）reset 較頻繁（3600 幀 36 次）。
- Render 率 gameplay 約低 6%（見上），未達「不退步」全區間
  目標；後續可做 HUD pattern cache（需先騰 .hot 空間）。

## 改動檔案

- `work/m13a/sh2/render_gfx.c`（主改動）、`sh2/render_gfx.h`
- `work/m13a/sh2/main_m10.c`、`md/boot.s`（僅 M13A 標題字串）
- `work/m13a/build.sh`、`tools/verify.py`、`run_mame.sh`（改名
  ＋新 counter syms）
- 新增：`work/m13a/probe_m13a.lua`、`probe_attract_m13a.lua`、
  `analyze_m13a.py`、`base.csv`、`m13a.csv`、`attract.log`、
  `snap_base/`、`snap_m13a/`、`snap_attract/`、
  `m13a_stage1_f2399.png`、`m13a_attract_3p_f3000.png`
- 聲音相關檔案（`sh2/pwm_oki.c/.h`、`sndpack/`）未動。

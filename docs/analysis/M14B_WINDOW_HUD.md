# KotR 32X M14B — 滑動視窗/HUD 擠壓回歸調查（M13 PicoDrive：人物消失、奇妙字 U 重複、sprite 只剩劍腳）

日期：2026-12-13。工作副本 `work/m14b/`（由 m13int 複製），ROM
`work/m14b/kotr32x_m14b.32x` SHA-1
`8247a42df8c83d4a94c0f79efa0652ff0fe74888`，verify ALL PASS。
私人研究、非商業、不可散布；`knights.zip` SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X 未修改，
聲音未動。

## 結論先行

- **座標溢位/tile 索引污染：未找到。** sprite tile blit（偶/奇 x
  快路徑 + 邊緣 per-pixel clip）與 HUD 5/6 擠壓 word-merge 以
  host 模擬對照 naive per-pixel 各 20,000 組隨機（slots/body/x/
  hf/col 全隨機）**bad=0**；`hud_x0[49]` 寬度恆 6/7、col 0..47
  不越界；`win_update` xo 以 clamp 證明恆在 [0,64]（fuzz 20 萬
  幀 assert 全過）；packet byte14 xo 無其他寫入者；GFX_RAM
  記憶體映射逐段核對無重疊（HUD_IDX_CACHE 0x0603E200 在 PWM
  佇列 0x0603E000..0x0603E103 之後，BODY_SEEN 恰結束於
  0x0603E000）；MASTER_LO `.text.lo` 連結於 0x06002C10、0x378 B，
  在 lo 內、sh2.bin 有包含。
- **找到 B 側真缺陷（字形重複機制）：** `win_update` 在
  `bg_mode==1 && !have_player` 時把 xo **瞬間重置回置中 32**。
  have_player 為假不只在 title——死亡/重生/seg 轉場 ax 被 main
  過濾（ax<-64 或 >448）/demo 空檔都會發生。xo 64→32 是
  BG+sprite 同步 32px 跳變進單一 published packet；MD streamer
  每 `bg_step` 只補一欄、name table 64 欄 wrap，hscroll 在
  vblank 立即套用新 camera（`bg_scroll_apply` 不等 streamer
  補完），PicoDrive/HW 上 VDP FIFO 節流使 streamer 落後 →
  露出舊 wrap 欄位 = **重複的奇妙字形欄（U 重複）**。MAME VDP
  寫入即時、streamer 同幀補完，所以 MAME 全過、PicoDrive 才爆。
  佐證：edge bot 同軌跡 win_moves M13D 541 → M14B 417，差的
  124 次移動正是被消除的「重置回置中再滑回」。
- **人物消失/只剩劍腳不是 B 座標問題，是 CRAM slot epoch
  重置的顯示期污染（A 機制，B 加速觸發）：** MD plane name
  entry priority bit15=0，FB sprite 靠 CRAM bit15 蓋過 plane；
  sprite 消失必然是 FB slot 的 CRAM 值被清成 0（無 priority、
  黑）或 FB 未寫完。M13A persistent slot 累積 >205 時
  `render_packet` 清空 CRAM shadow+hash、epoch++，而 master
  在 vint **先** `cram_upload` 新 epoch、**後**等 FS 改變；
  PicoDrive flip 時序下 FS 未在該 vblank 改變時，正在顯示的
  FB 就配上新 palette（低 slot 已重配、高 slot 為 0）一整幀
  以上——身體色（高 slot）消失、劍/腳（先重配的低 slot）
  殘留，與症狀吻合。B 的加速因子：`blit_hud` 對每個 HUD
  palette group 配置**全部 15 pen**（含字形根本沒用的 pen），
  白燒 persistent slot、更快撞 205 重置。修復主體（重置時
  不得污染顯示中 FB / 上傳時序）屬 A 線；B 線先降觸發率。
- **F020 sentinel 碰撞（潛伏）：** snapshot
  `code13 = code<0xA000 ? code-0x8000 : 0x1FFF`，而
  code 0x9FFF 本身也映射到 0x1FFF——與 F020 sentinel 撞號；
  所有 >=0xA000 的非 F020 code 也被 blit_hud 當 F020 靜默丟棄
  （exception table 路徑已死）。目前觀察到的 HUD code 全
  <0x9FFF（hud_extra_codes.txt），未造成本次症狀，但 Stage 2+
  接入前必須封堵。

## 修復（work/m14b/sh2/render_gfx.c，僅此檔 + 標題字串）

1. **xo hold**：`bg_mode==1 && !have_player` 時保持 xo/tgt/
   lookahead 狀態，只丟 lead-x delta 基準；`bg_mode!=1` 才
   重置置中（此時 publish dxo=0、sprite 用 XOFS，無視覺跳變）。
2. **xo 限速**：玩家中心在視窗外（傳送/重生）由瞬間 snap 改
   8px/vint 追趕（≤4 vint 回正）；hard-edge catch-up 3→2px/
   vint。場景進場第一幀仍 snap（streamer 本就從空白 refill）。
   `gfx_win_snap` 語意改為「追趕中的 vint 數」。
3. **HUD 只配置實際 pen**：`blit_hud` 用 `BODY_SEEN[idx]`
   mask，只對 body 真正用到的 pen `slot_of`；`HUD_GRP_DONE`
   由 u8 valid[32] 改 u16 pen-mask[32]（0x0603EC00 起，空間
   足夠）。idx 越界 fallback 全 pen。
4. **F020 sentinel 封堵**：snapshot 明確丟棄 `code>=0x9FFF`
   （含 F020），code13 恆 0..0x1FFE 無 sentinel；blit_hud 的
   F020 檢查保留作防禦。行為與舊版等價（舊版這些 code 本就
   被丟），只是不再撞號/靜默。

未採：xo 量化偶數（奇 x blit 與奇 hscroll 在 M13 前已存在，
模擬證明正確，量化是迷信）；回退滑動視窗/HUD 擠壓（缺陷在
重置/限速，不在功能本身；回退會重現 M12 的裁切回報）。

## 驗證

- host 模擬：sprite tile / HUD squeeze vs naive 各 20,000 組
  bad=0；win_update 新舊 fuzz 20 萬幀（5% no-player、傳送
  跳變）：舊 maxjump 55px、置中重置 5,177 次；新 maxjump
  32px（僅場景進場 snap）、置中重置 276 次（僅 bg_mode
  切換），xo 恆 [0,64]。
- build：verify ALL PASS；.hot 13,556 B（+52），rom..OKI gap
  216 B，lo .bss free 376 B。
- MAME edge bot 6,600 幀：visbad=1（進場轉場，同 M13D）、
  xo [0,64]、win_moves 417（M13D 541）、win_edge 32、
  win_snap 2、win_out 1、missed/dbg/gfxbad/cram_late 全 0、
  hud_miss 32（同 M13D）、cram_reset 6（同 M13D——edge 段
  slot 累積由 sprite group 主導，HUD pen 節省未改變重置
  次數，僅降 HUD 佔比）、render=flip=1212。
- MAME god bot 部分跑至 f2700（多個 MAME 程序競爭 CPU，主動中止）：
  missed/dbg/gfxbad/cram_late 全 0、visbad=1（進場）、xo 到 64
  後穩定 win_moves=65。Stage 1 通關未重跑（edge 全程 + 模擬為
  本線主要驗證；整合線應補 god 全程）。attract 未重跑，edge
  截圖 HUD 三區塊/INSERT COIN 完整（左區塊文字重疊與白色受擊
  剪影在 M13D 截圖同樣存在，非 M14B 回歸）。
- **PicoDrive/實機未驗**：xo hold/限速是否消除 U 重複、CRAM
  epoch 污染（A 線主修）是否消除人物消失，待 重測
  m14b ROM；MAME 掩蓋 flip/CRAM/VDP FIFO 時序（M11–M13 教訓）。

## 給整合線的注意

- 本修復只動 render_gfx.c 的 win_update/blit_hud/snapshot
  三處，與 A 線 CRAM/flip 修復無文字衝突預期；若 A 線改
  slot 配置策略，HUD pen-mask 可保留（純減少配置）。
- 若 PicoDrive 重測仍見人物消失而 U 重複消失，即證實兩症狀
  分屬 A（CRAM epoch）/B（xo 重置）兩機制。
- Stage 2+ HUD 若出現 >=0x9FFF code，需先擴 compact entry
  編碼（目前 31 bit 全滿），不可直接放行。

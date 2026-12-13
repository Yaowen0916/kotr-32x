# KotR 32X Milestone 8E — ROM 骨架模擬器驗證（MAME + 的 32X BIOS）

日期：2026-12-12。私人研究、非商業、不可散布；BIOS 由 本人提供
（2026-12-12 19:33 Asia/Taipei 上傳），僅存本機 rompath 供驗證，
未散布。`knights.zip` 結束 SHA-1 仍
`06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨未修改。

## 結論先行

- **ROM 骨架在 MAME 0.264 真實開機成功到靜態卡**：MD boot、ICD、
  M_OK/S_OK handshake、雙 SH-2 啟動、master 進 main、32X VDP
  packed-pixel 靜態卡正確顯示（截圖 `work/m8emu/m8_static_card.png`：
  深藍底、「KOTR 32X / M8」黃字、8 色條，與設計一致）。
  M8C「僅結構驗證、不宣稱可開機」的保留解除到這一層。
- **logic boot 卡住**：master 在 `cpu_run()` 開機段觸發
  `cpu_bad(pc=0x000876)` 後自旋，`lframes=0`，遊戲邏輯未進第一幀。
  卡點精確、單一，下一步修它（見 §4）。

## 1. BIOS 識別與組裝

上傳三檔，與 MAME 0.264 `-listroms 32x` 需求逐項吻合：

| 檔案 | 大小 | CRC32 | MAME 名稱 | 角色 |
|---|---:|---|---|---|
| 32X_G_BIOS.BIN | 256 | 5c12eae8 | 32x_g_bios.bin | 68000 |
| 32X_M_BIOS.BIN | 2048 | dd9c46b8 | 32x_m_bios.bin | master SH2 |
| 32X_S_BIOS.BIN | 1024 | bfda1fe5 | 32x_s_bios.bin | slave SH2 |

SHA-1 亦與 MAME 清單一致。組入 `work/m8emu/roms/32x.zip`（小寫檔名）。
`-verifyroms 32x` 僅缺 `32x_m_bios_sdk.bin`（BAD_DUMP 的 SDK 替代版，
非開機必需），實跑證明不影響啟動。

## 2. 執行方式

MAME 0.264（/usr/games/mame），Xvfb headless，soft video，
`-cart work/m8rom/kotr32x_m8.32x`（SHA-1
`3c669e9171b693f7ef5e5bce13eccf988b60df64`，與 M8C 一致），
Lua probe（`work/m8emu/probe.lua` / `probe2.lua`）在指定幀截圖並讀
COMM 暫存器（68000 側 0xA15120 起）與 SH2 記憶體 `dbg_bad`
（SDRAM 0x060022a4）。平均速度約 73%（host 效能，非 ROM 問題）。

## 3. 觀測結果

| 幀 | maincpu PC | COMM4(word) | COMM2/3(word) | COMM5(word) | 畫面 |
|---:|---|---|---|---|---|
| 60 | 0x880884 | 0x4B38 | 0000/0000 | 0 | 靜態卡 |
| 180 | 0x880884 | 0x4B38 | 0876/BAD0 | 0 | 靜態卡 |
| 360 | 0x880884 | 0x4B38 | 0876/BAD0 | 0 | 靜態卡 |
| 600 | 0x880884 | 0x4B38 | 0876/BAD0 | 0 | 靜態卡 |

（COMM word 索引 = M8C 報告 byte offset /2：word4=COMM8「K8」
master 進 main；word2/3=COMM4/COMM6 cpu_bad 報告；word5=COMM10
lframes。）

判讀：

- MD 68000 停在 0x880884 = boot idle loop，handshake 已完成放行。
- master 進 main（0x4B38）、VDP 靜態卡雙 buffer flip 正常顯示，
  證明 DISPMODE/CRAM/line table/flip 語意在 MAME 正確。
- 第 60–180 幀之間 `cpu_bad(0x876)`：`dbg_bad=0x80000876`，
  master SH2 PC 停在 cpu_bad 自旋（0x06001A46），slave 等
  hot_ready 後自旋（0x06001F3A），符合設計。
- `lframes=0`：logic boot 未完成，vblank IRQ2 幀推進未開始。

## 4. 卡點定位與下一步

PC 0x876 在街機 program ROM 早期區（code range 0x400–0x696BC 內），
是轉譯 dispatch 未解碼/未覆蓋的入口。Host harness（M5/M6）同段
boot 可跑到 idle，差異在 SH-2 版記憶體映射（map_pages、io_shadow
stub、prg 佈局）或 M7 物件與 M8 IDLE_PC 版不一致（M8C 沿用 M7
idle-patched 物件）。下一步：

1. 對照 host harness boot 軌跡找 0x876 的前一跳，確認是真入口
   未解碼還是映射錯誤跳錯。
2. SH-2 物件換 M8 正式 IDLE_PC 版重連（M8A 已備），排除版本差。
3. 修通後驗 lframes 推進與 COMM14 vcount，再接 render/pad。

## 5. 未驗證

實機、logic 幀推進、render/input/sound 實跑、hot.o 卡帶執行效能、
SSF banking、cmd09 替代版。BIOS 與 ROM 骨架均未散布。

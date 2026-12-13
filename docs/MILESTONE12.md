# Knights of the Round 32X — Milestone 12

日期：2026-12-12/13。實測 M11 ROM：音樂正常舒服、音效有魄力，但畫面不完整，開頭黑畫面、後面只有背景、人物偶而現身。私人研究、非商業；BIOS/ROM/資產未散布（ROM 僅）；`knights.zip` SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X git 乾淨未修改。

## 結論先行

- **根因：flip 流程違反 32X framebuffer 交換語意，MAME 即時交換掩蓋。** M11 在 display 期間寫 FS 並立即釋放 FB 給 slave 清除重畫，完成幀顯示前被擦掉，人物偶現；CRAM 在 active display 上傳被拒，sprite 被背景蓋掉。重載時 flip 100% 落在 display 期間（M12A 量化）。
- **Title 長黑是真 bug**：warning 後 title 圖形未打包，黑約 11 秒（M12C）。
- **整合 ROM** `work/m12int/kotr32x_m12d.32x` SHA-1 `fa3f5b64a033488e41a62d8f692df0ec1fb73f58`，verify 47/47 PASS。需 以原實測環境重測確認（MAME 不強制 FEN/PEN 時序）。

## 1. 重現量化（analysis/M12A_REPRO.md）

MAME 逐幀 3,656 張：MAME 不重現（sprite 99.9% 完整），flip 相位量測證明重載 0/240 在 VBlank 內。WoF 對照：flip 只請求、確認 FS 改變才釋放 FB 與上傳 CRAM，KotR 順序全反。

## 2. Sprite/FB 時序修復（analysis/M12B_SPRITE_FB.md）

WoF 式 flip_pending 架構：slave 完成才請求 flip，master 在 vblank 內上傳 CRAM 後釋放 FB。render 率幾乎不變（gameplay ~17–20 fps）。

## 3. 開頭黑畫面（analysis/M12C_BOOT_BLACK.md）

boot 前 55 幀與 warning 黑底是設計；title 風景/劍/手 394 code 未打包是 bug，已加入 pack union（overflow 放 cart 0x00C000），scene guard 與 DISPMODE 時序修正。

## 4. 整合驗證（analysis/M12D_INTEGRATION.md）

逐幀 boot→title 黑只剩 boot ROM 與轉場；自然 4,800 幀 sprite/HUD 每幀在場、missed/bad 全 0、OKI 1802/1802；延遲排程 11,500 幀 boot→title→選角→Stage1→Boss→STAGE 1 CLEAR 截圖序列完整。

## 未驗證與下一步

未驗證：實機/嚴格模擬器 flip/CRAM 時序（待 重測 m12d）、cram_late 2–4 次/跑、attract/Stage2 未打包 tile、選角 5.4 fps。下一步：重測回報後，render 分半 blit、Stage 2+SSF。

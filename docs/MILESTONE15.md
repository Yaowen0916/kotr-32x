# Knights of the Round 32X — Milestone 15

日期：2026-12-13。PicoDrive 2.05 實測 M14：DEMO 介紹破碎（Lancelot 文字缺字、肖像框空）、選角無提示只能看名確定、人物移動殘影敵我皆然。三線調查（analysis/M15A_DEMO.md、M15B_CHARSELECT.md、M15C_GHOST.md）+ 整合（analysis/M15D_INTEGRATION.md）。私人研究、非商業；BIOS/ROM/資產未散布（ROM 僅）；`knights.zip` SHA-1 仍 `06fa095f6098ea1cc3976c4da96d1d2453366b99`，WoF_32X 未修改，聲音未動。

## 結論先行

整合 ROM kotr32x_m15d.32x，SHA-1 `d9bd07dc71b054aa5c577fc3cca8a7cb098ca04e`，verify ALL PASS（54/0）。MAME attract/選角/god/edge/ghost/嚴格探針全過。PicoDrive/實機待 重測三症狀——本機無 PicoDrive，不宣稱已在 Pico 修好。

## 1. DEMO 介紹（A 線）

根因四個，M14D 在 MAME 完整重現 畫面：
- 空肖像：介紹 s2x=s3x=-72 使 tilemap window 原點 c0=-1，packet byte 被 slave 以 unsigned 讀回 255，整層裁切（金框是 scroll1 HUD 故可見）。修 packet bytes 15–18 signed origin。
- 缺字/框下緣/能力條：scroll1 小寫、框、菱形條 codes 未打包（每介紹缺 38–44）。OFFENSIVE/DEFENSIVE POWER 重疊為原版縮排，條補上後正常。新增 `demo_codes.txt`（s1 231/s2 306/s3 108/obj 607），spill 第二溢出區 demo_bodies @cart 0x074000。
- Arthur/Perceval 森林殘留：MD name-table clear 寫入被丟（疑 VDP FIFO overflow）。修 bg_mode!=1 時 FB 以 opaque-black slot 254 填滿（allocator ≤253），gameplay 維持透明。
- 附帶 title logo s2/s3 未打包黑屏、小騎士 level-up pose 缺 207 obj codes，一併打包。

## 2. 選角提示（B 線）

原版證據：無 SELECT YOUR CHARACTER 標題；提示 = 頂部 `PLAYER SELECT`+`TIME`、底部大名+三小肖像、框住選中肖像的游標框 sprite。
- 游標框 obj `0x1C80` 未打包（spr_miss+=4/render）→ 無選中指示，正是 描述。打包並以 HUD 擠壓幾何 x*5/6−3 對齊，bg_mode 3 專用 pass 在 HUD 後繪製（否則被不透明綠框蓋掉）。
- PERCEVAL 底部大名 codes 9560–957F 未打包（hud_miss+=32/render），補齊。成因：M11B 清單來自單次 dump（預設 Lancelot），兩者從未採樣。

## 3. 移動殘影（C 線）

量化：不是 FB 未清（fb_clear 逐位元組相等、packet/hash 審計全過）。殘影是 MD 背景步與 FB sprite/HUD 步落相鄰顯示幀，錯位 9–12px/flip，敵我相對地面同時漂移。根源 race：`publish_cam()` 在 master vint 寫 COMM，MD 68000 同一 vblank latch scroll，順序決定同幀或錯一幀，Pico 排程與 MAME 不同。
修：slave 寫 FS 前預發佈 packet camera 到 COMM8/10/12/14，latch 與 FB swap 同一 blank 起點；CRAM reset 門檻 205→248（overflow 保留 priority，治碎片路徑）；FEN timeout 不畫進被拒 buffer、packet 重試。static-skip flip 閘門試過會暴露 cpu_bad(0x1EB60) hang，已回退記錄。

## 4. 整合與空間

m14int 複製 m15int，逐檔 merge-file A→B→C，衝突除 render 檔頭外皆改名，統一 M15D。合併 .hot 13,960B 使 rom..OKI 溢出 188B（mkrom assert 抓到）；未刪功能，冷碼 `scene_init` 268B 移 lo SDRAM。最終 .hot 13,676B、rom..OKI gap 96B、lo free 104B、demo gap 15,872B。

## 5. MAME 驗證（missed/dbg/gfxbad/cram_late 全程 0）

| 跑次 | 幀數 | 結果 |
|---|---:|---|
| attract | 10,320 | logo f900 + 三介紹 f1260/6060/9960 完整（肖像/文字/能力條/黑底），介紹窗 hudmiss 增量 0 |
| 選角 tap | 1,800 | 三角色游標框+大名齊全，hud_miss=spr_miss=0 |
| god bot | 9,900 | Stage 1 通關，render=flip=2,175，cram_defer=2 |
| edge bot | 6,600 | render=flip=1,416，hud_miss=0（visbad=7 路徑分歧，誠實記錄） |
| ghost probe | 3,600 | render=flip=732，cam_prepub=641，序列無殘影碎片 |
| 嚴格探針 attract+god | 3,600+6,600 | 皆 PASS，判準全 0，fs_vblk=0 |

截圖：介紹拼圖、選角拼圖、ghost 序列。重跑指令見 analysis/M15D_INTEGRATION.md。

## 未驗證

PicoDrive/實機待 重測 m15d 三症狀：DEMO 完整/黑底、選角游標框、移動殘影（預發佈同幀性來自時序構造，MAME 無法證明 Pico 同幀；若仍殘影，下一嫌疑 render 率步進拖影需 HUD blit 效能）。attract ranking/story/credits 仍缺 tile（黑底佔位）、MD clear 根因未修以 FB 黑填繞過、cpu_bad(0x1EB60) coverage 洞、2P/3P 選角、Stage 2+、PAL 未驗。

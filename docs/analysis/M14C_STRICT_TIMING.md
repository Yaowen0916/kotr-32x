# KotR 32X M14C — 嚴格時序重現（PicoDrive 人物消失/奇妙字）

日期：2026-12-13。PicoDrive 實測 M13 人物消失、奇妙字，
MAME 未重現。本任務在 MAME 加嚴格檢查模擬 PicoDrive/手冊語意，
並靜態審查 M13 對 M12 diff。未改整合 ROM。私人研究、非商業、
不散布。M13D ROM SHA-1 `69d5d790ac695560acea01dce5320a66ff7e6621`
（與 MILESTONE13 一致），M12D `fa3f5b64a033488e41a62d8f692df0ec1fb73f58`。

## 結論先行

- **嚴格模型在 MAME 內重現了違規路徑，M13 與 M12 都 FAIL，但
  後果不同**：late VINT 使 master 在 active display 上傳 CRAM
  （M13 god f4098、M12 god f708 各一次，`cram_late=1`）。
  M12 每 flip 全量上傳 256 slot，下一幀自癒（rejected 219→0）；
  **M13 增量上傳把被拒 slot 記為已上傳（`SH_CRAM_UP_N=used`
  無條件寫入，render_gfx.c:712），永不重傳**——若該 burst 含
  新色/reset 後重映射的 slot，錯誤顏色/遺失 priority bit
  （人物被 MD 背景蓋掉消失、HUD 字色錯亂）會持續到下次
  CRAM reset。本次 M13 事件只傷 slot 0/255（值本來就對），
  所以 MAME 畫面正常；PicoDrive 時序不同（SH-2 量子、bus
  contention、VINT 遞送）使事件更頻繁或落在新色 burst 上，
  與症狀相容。
- 第二條 TOCTOU：slave vblank 上傳先查 VBLK 再寫 CRAM，
  中間被 PWM IRQ（slave level 6）搶占即可溢出到 display
  （f6645 slave display burst 實測，FINAL 後）。M13 新增的
  slave vblank flip 佔 175/1260 flip（13.9%）；M12 紀律是
  等 display 才寫 FS（fs_vblk=0）。
- `cram_upload()` 即使增量 no-op 也無條件寫 cram[0]/cram[255]，
  兩次 M13 display 寫入正是這兩個。所有 CRAM 寫入都必須
  以 blank 為閘門，且記帳只能在整 burst 確認落在 blank 後。

## 1. 嚴格檢查方法（work/m14c/）

`probe_strict.lua`：master+slave SH-2 write tap（canonical
位址，cache-through alias tap 不觸發，M12A 已測）——
FBCTL（0x4108）、CRAM（0x4200–0x43FF，slot 由 offset/mask
還原）、FB line table+中段頁（render 活動標記，全 FB tap
約 30M callback 不可行）、COMM14（camera 發佈）。
tap 內讀 MD FBCTL（0xA1518A）取 VBLK/HBLK/PEN/FEN/FS。
嚴格模型：

- CRAM 寫入在 active display（VBLK=0 且 HBLK=0）＝拒絕
  （手冊 PEN 只在 H/V blank 核准、邊緣值不保證；PicoDrive
  實際是 DrawSync 色帶，拒絕是更嚴格的保守模型）。
  被拒 slot 記 dirty，直到同 slot 在 blank 重寫才清除；
  `rejected_at_fs_max`/`rejected_final` 量測永久遺失。
- FS 在 display 寫＝swap pending 到下個 vblank（PicoDrive
  `p32x_start_blank`）；pending 期間 FB 寫入計 `fb_pending`。
- FS 在 vblank 寫＝PicoDrive 立即 swap、實機 latch 時刻
  不明；其後 0.5 ms 內 FB 寫入計 `fb_latch`。
- CRAM burst 分組（同 CPU、間隔 ≤0.2 ms）：長度、slot 範圍、
  vblk/hblk/disp 分布、跨 vblank→display 的 spill。
- PEN bit 在 MAME vblank 內多為 0（M13 blank 寫入 4310 次中
  4154 次 PEN=0），與 PicoDrive start_blank 設 VBLK|PEN 不符，
  故判準用 VBLK/HBLK，不用 PEN。FEN 在 vblank 讀為 1
  （FBCTL=8002），同屬 MAME 模型差異，只記錄不判準。

`analyze_strict.py` 輸出 PASS/FAIL 判準表，exit code 非 0 為
FAIL。tap 使 MAME 速度降至 10–21%（emulated time 不受影響）。

## 2. 量測結果

| 指標 | M13D god 6600f | M12D god 3600f |
|---|---|---|
| render/flip | 1260/1260 | 1037/1037 |
| FS vblk/hblk/disp | 175/136/951 | **0**/98/941 |
| CRAM 寫入 vblk/hblk/disp | 4310/0/**2** | 265750/37/**219** |
| CRAM burst 數 / 最大 | 1437 / 267 slot, 62 µs | 1039 / 267, 111 µs |
| burst_spill | 0 | 0 |
| cram_late（ROM counter） | 1 | 1 |
| rejected_max → final | 2 → 0 | 219 → 0（自癒） |
| fb_pending / fb_latch | 328 / 0 | 328 / 0 |
| comm14_disp | 1 | 1 |
| cram_reset / cram_slave / skip_static | 7 / 175 / 243 | — |

事件細節：

- M13 f4098（phase 7.33 ms，display 中段）：master CRAM
  burst n=2（slot 0/255，增量 no-op 的無條件寫入）。
  master_vint 本應在 vblank 入口執行（gfx_vint_early），
  此時已在 display＝VINT 遞送遲到（前一 vint overrun 或
  中斷遮罩）；程式不查 blank 就上傳、發佈 camera
  （comm14_disp=1 同事件）、釋放 FB。
- M13 f6645（FINAL 後、run 續跑段）：slave display burst
  n=2。slave 路徑先查 VBLK（render_gfx.c:770）才上傳，
  故必是檢查後被 PWM IRQ 搶占跨過 vblank 末端（TOCTOU），
  或 VBLK 讀值與實際 blank 不一致；兩者都表示檢查-使用
  之間無保護。
- M12 f708（phase 4.12 ms）：同類 late VINT，master 全量
  上傳 219 slot 全在 display 被拒；下一 flip 全量重傳
  自癒，rejected 回 0。**這證明 late VINT 是既有現象，
  M13 的增量記帳把它從一幀 glitch 升級為永久遺失。**
- fb_pending=328 兩版相同、全在 f55 boot card：MAME FS
  寫入即時交換使 `fb_flip_bounded()` 等待立即返回、隨即
  畫第二面；PicoDrive/實機 FS 要等 vblank 才變，等待會
  跨到 vblank，畫的是真正的 back buffer，且當時 DISPMODE
  仍 blanked、兩面同 card。屬 MAME artifact，非 ROM bug，
  判準中以「僅 f<60」豁免。
- burst_spill=0：reset 全量 burst（128–267 slot，24–62 µs）
  在 MAME 都完整落在 vblank（vblank 2.42 ms，餘裕大）。
  溢出需要 render 恰在 vblank 末端 ~60 µs 內完成或被
  IRQ 搶占，MAME god 跑未發生；PicoDrive 機率更高。

## 3. 靜態審查 M13 對 M12（時序違規面）

| M13 改動 | 時序風險 |
|---|---|
| 增量 CRAM 上傳+持久 slot（A） | **主嫌疑**：被拒/溢出 slot 被記為已上傳，永不重傳；reset 後 slot 全重映射，一次壞 burst 傷整幀顏色/priority |
| slave vblank CRAM+FS（A） | TOCTOU（PWM IRQ 搶占）；FS-in-vblank latch 不明；175 次/run |
| master 上傳在 FS 確認前（A） | swap 未發生時新 palette 套舊 FB；reset 幀舊像素 slot 在新映射下顏色錯/無 priority＝消失一幀起 |
| 單一 CRAM shadow（A，M12 雙 shadow） | reset 在 render 開頭清 shadow；硬體 CRAM 未動故顯示幀安全，但與上一條疊加即出事；master/slave 同時上傳同 slot（記帳 race，值相同但加倍 vblank bus 流量） |
| static skip（A） | hash 在 render 開始就記（:737）非 flip 確認後；壞 palette 的靜止畫面（title/選角/warning）永不重 render 自癒；hash 不含 CRAM epoch/上傳狀態 |
| camera coherence（A） | late VINT 時 COMM14 在 display 發佈（實測 1 次），BG 與 sprite 差一幀 step，非 garble 主因 |
| compact packet / CT 讀取（A） | 邊界核對通過（obj 256×8B、HUD 1344×4B+pal、tilemap 皆在 stride 內）；CT 寫入順序以 PKT_SEQ 最後發佈，無撕裂 |
| HUD 5/6 擠壓（A） | 字寬窄 1–2px 是設計取捨；snapshot 把 code≥0xA000（F020 除外）映射為 F020 sentinel 跳過，已知 code 皆 <0xA000，僅防禦性註記 |
| 滑動視窗 xo（B） | xo 隨 packet、flip 時同發佈，hash 含 xo；無新時序面 |
| F020 跳過（B） | 無時序面 |
| warning FF 32 logic/vblank（C） | vint 負載上升；`in_logic` guard（main_m10.c:355）使 overrun 時整段 gfx_vint_early 被跳過，flip 完成延後一幀；late VINT 路徑在 gameplay 亦存在（f4098），非 FF 獨有 |
| MASTER_LO .text.lo（D） | map 核對：.text.lo 0x06002c10、render .rodata 在 .hot 內結束 0x060334c0 < GFX_RAM；無時序面 |

## 4. 整合驗證判準（可重現）

修法方向（供整合，非本任務實作）：CRAM 上傳以 blank 為
閘門——master 非 blank 時延後 flip 完成（不上傳/不發佈/
不釋放）到下個 vint；`SH_CRAM_UP_N` 只在整 burst 確認
blank 內完成後更新，溢出則作廢記帳下次全量重傳；
slave 恢復 M12 紀律（等 display 才寫 FS）或上傳後複查
VBLK 並作廢記帳；static skip 不得跳過 CRAM dirty 幀；
可加週期性全量重傳作自癒保險。

判準（每跑皆須 PASS，analyzer exit 0）：

1. `cram_disp==0`、`burst_spill==0`
2. `rejected_at_fs_max==0`、`rejected_final==0`
3. `cram_late==0`（ROM counter，必要非充分：只查起點）
4. `fb_latch==0`；`fb_pending` 僅允許 f<60 boot card
5. `comm14_disp==0`
6. 若恢復 M12 紀律：`fs_vblk==0`（slave 部分）

重跑（work/m14c/，每跑約 5–10 分鐘 wall，tap 降速）：

```
bash run_mame.sh ../m13int/kotr32x_m13d.32x probe_strict.lua \
  strict_m13_god.log 115 6600 ../m13int/build/syms_m13d.txt god
bash run_mame.sh ../m13int/kotr32x_m13d.32x probe_strict.lua \
  strict_m13_edge.log 115 6600 ../m13int/build/syms_m13d.txt edge
bash run_mame.sh ../m13int/kotr32x_m13d.32x probe_strict.lua \
  strict_m13_attract.log 65 3600 ../m13int/build/syms_m13d.txt attract
python3 analyze_strict.py strict_m13_*.log
```

本次已跑 god（M13 6600f、M12 3600f A/B）；edge/attract
未跑，整合修復後應三跑全過再交 PicoDrive 重測。

## 5. 未驗證

- PicoDrive 實際 CRAM display 寫入語意（DrawSync 色帶 vs
  拒絕）與 症狀的確切場景/時刻未知；本模型是保守
  嚴格版，證明違規路徑存在且 M13 後果升級，不證明
  PicoDrive 每次都以拒絕方式呈現。
- FB tap 只覆蓋 line table+中段頁，render 中段跨 pending
  swap 的寫入可能漏計（M13 render 以 FB_FREE 閘門，
  靜態上不應發生）。
- late VINT 的確切成因（overrun vs 中斷遮罩）未追；
  PicoDrive 頻率未知，需修復後實測。
- PAL、實機未驗證（同 M11–M13 清單）。

產物（work/m14c/，私人研究不散布）：`probe_strict.lua`、
`analyze_strict.py`、`run_mame.sh`、`strict_m13_god.log`、
`strict_m12_god.log`、`probe_taptest.lua`/`taptest.log`。

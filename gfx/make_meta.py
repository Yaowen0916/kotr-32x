#!/usr/bin/env python3
"""M6B: stage1d capture txt -> meta/use/*.npy (WoF shapes, row0=stage1)
+ meta/bg/bg0_proto.npz (world grids + palette; NOT yet MD-quantized .wfpx)
+ measurements printed. Private research; no arcade pixels stored in meta
(use = code numbers only; bg = code/attr grids + palette values)."""
import numpy as np, os, collections
from PIL import Image
from cpsgfx import load_gfx, pens, pal_rgb
HERE = os.path.dirname(os.path.abspath(__file__))
CAP = os.path.join(HERE, 'stage1f')
META = os.path.join(HERE, '..', '..', 'meta')
os.makedirs(os.path.join(META, 'use'), exist_ok=True)
os.makedirs(os.path.join(META, 'bg'), exist_ok=True)
def load_use(name):
    rows = [l.split() for l in open(os.path.join(CAP, name))]
    return [(int(r[0], 16), int(r[1], 16), int(r[2])) for r in rows]
use = {k: load_use(f'use_{k}.txt') for k in ('spr', 's1', 's2', 's3')}
def save_use(fn, codes, width):
    a = np.zeros((16, width), bool)
    for c in codes:
        if c < width: a[0, c] = True
    np.save(os.path.join(META, 'use', fn), a)
    return int(a[0].sum())
print('S.npy  sprite codes', save_use('S.npy', {c for c, _, _ in use['spr']}, 0x8000))
print('S2.npy scroll2 codes', save_use('S2.npy', {c & 0x7fff for c, _, _ in use['s2']}, 0x8000))
print('S3.npy scroll3 codes', save_use('S3.npy', {c for c, _, _ in use['s3']}, 0x2000))
print('S1.npy scroll1 codes', save_use('S1.npy', {c for c, _, _ in use['s1']}, 0x10000))
def load_bg(name, seg=0):
    rows = [l.split() for l in open(os.path.join(CAP, name))]
    cells = [(int(r[1]), int(r[2]), int(r[3], 16), int(r[4], 16), int(r[5]))
             for r in rows if int(r[0]) == seg]
    wc = [c[0] for c in cells]; wr = [c[1] for c in cells]
    W, H = max(wc) - min(wc) + 1, max(wr) - min(wr) + 1
    codes = np.zeros((H, W), np.uint16); attrs = np.zeros((H, W), np.uint16)
    changes = np.zeros((H, W), np.uint16)
    for x, y, code, attr, ch in cells:
        codes[y - min(wr), x - min(wc)] = code
        attrs[y - min(wr), x - min(wc)] = attr
        changes[y - min(wr), x - min(wc)] = min(ch, 65535)
    return codes, attrs, changes, min(wc), min(wr)
segs = {}
for sg in (0, 1):
    segs[sg] = (load_bg('bg2_cells.txt', sg), load_bg('bg3_cells.txt', sg))
bg2, bg3 = segs[0]
gfxram = open(os.path.join(CAP, 'gfxram_002400.bin'), 'rb').read()
pal = np.frombuffer(gfxram[0xC000:0xE000], '>u2').copy()
np.savez_compressed(os.path.join(META, 'bg', 'bg0_proto.npz'),
    **{f'seg{sg}_{nm}_{k}': v for sg, (b2, b3) in segs.items()
       for nm, b in (('bg2', b2), ('bg3', b3))
       for k, v in (('codes', b[0]), ('attrs', b[1]), ('changes', b[2]),
                    ('origin', np.array(b[3:])))},
    palette=pal)
for name, bg in ((f'seg{sg}_{nm}', b) for sg, (b2, b3) in segs.items()
                 for nm, b in (('bg2', b2), ('bg3', b3))):
    codes, attrs, changes, ox, oy = bg
    print(name, 'grid', codes.shape, 'origin', ox, oy, 'uniq codes', len(np.unique(codes)),
          'cells changed>0', int((changes > 0).sum()), 'max changes', int(changes.max()))
# packed-size estimate, WoF mkgfx style: 4bpp, trimmed rows, dedup identical
gfx = load_gfx(); P16 = pens(gfx, 16); P32 = pens(gfx, 32)
def packed(codes, P, ts):
    seen = {}; total = 0; blank = 0
    for c in sorted(set(codes)):
        if c >= len(P): continue
        t = P[c]
        rows = [r for r in range(ts) if (t[r] != 15).any()]
        if not rows: blank += 1; continue
        body = t[rows[0]:rows[-1]+1].tobytes()
        if body not in seen:
            seen[body] = (rows[-1] - rows[0] + 1) * (ts // 2)
            total += seen[body]
    return total, len(seen), blank
for name, codes, P, ts in (('spr', [c for c, _, _ in use['spr']], P16, 16),
                           ('s2', [c & 0x7fff for c, _, _ in use['s2']], P16, 16),
                           ('s3', [c for c, _, _ in use['s3']], P32, 32)):
    tot, uniq, blank = packed(codes, P, ts)
    print(f'{name}: uniq codes {len(set(codes))} packed {tot} B ({tot/1024:.1f} KB) '
          f'unique bodies {uniq} blank {blank}')
# sprite code count distribution (garbage check)
cnt = collections.Counter()
for c, a, n in use['spr']: cnt[c] += n
print('spr codes seen once:', sum(1 for v in cnt.values() if v == 1),
      'seen >=60 frames:', sum(1 for v in cnt.values() if v >= 60))
# palette stability across captures
for fr in (6000, 7800):
    g2 = open(os.path.join(CAP, f'gfxram_{fr:06d}.bin'), 'rb').read()
    p2 = np.frombuffer(g2[0xC000:0xE000], '>u2')
    print(f'palette diff 2400 vs {fr}:', int((pal != p2).sum()), 'entries')
# wide bg render (s3 behind s2, first-seen cells, palette page2/3)
PAL = pal_rgb(pal)
for SG in (0, 1):
 codes3, attrs3, _, ox3, oy3 = segs[SG][1]; codes2, attrs2, _, ox2, oy2 = segs[SG][0]
 W = max((ox3 + codes3.shape[1]) * 32, (ox2 + codes2.shape[1]) * 16)
 img = np.zeros((256, W, 3), np.uint8); img[:] = (255, 0, 255)
 def blit(t, at, page, x, y):
     if at & 0x20: t = t[:, ::-1]
     if at & 0x40: t = t[::-1]
     px = PAL[page*512 + (at & 31)*16 + t]; h, wd = t.shape
     x0, y0 = max(x, 0), max(y, 0); x1, y1 = min(x+wd, W), min(y+h, 256)
     if x0 >= x1 or y0 >= y1: return
     sub = img[y0:y1, x0:x1]; tt = t[y0-y:y1-y, x0-x:x1-x]
     mm = tt != 15; sub[mm] = px[y0-y:y1-y, x0-x:x1-x][mm]
 for r in range(codes3.shape[0]):
     for c in range(codes3.shape[1]):
         if codes3[r, c]: blit(P32[codes3[r, c]], int(attrs3[r, c]), 3,
                               (ox3+c)*32, (oy3+r)*32 - 56*32)
 for r in range(codes2.shape[0]):
     for c in range(codes2.shape[1]):
         if codes2[r, c] and codes2[r, c] != 0x4c00:
             blit(P16[codes2[r, c] & 0x7fff], int(attrs2[r, c]), 2,
                  (ox2+c)*16, (oy2+r)*16 - 49*16)
 Image.fromarray(img).save(os.path.join(HERE, f'stage1_bg_wide_seg{SG}.png'))
 print('wide bg image seg', SG, img.shape, 'magenta', int((img==[255,0,255]).all(-1).sum()))

#!/usr/bin/env python3
"""M6B host renderer: CPS1 gfxram dump + gfx ROM -> 384x224 image.
Decoded layout (verified vs MAME snapshot, see analysis/M6B_GFX_STAGE1.md):
 s1 base 0x0000, 8x8, idx=(r&0x1f)+(c<<5)+((r&0x20)<<6),
    tile = gfx byte 0x200000+(code&0x1fff)*64, left half (groups stride2), pal page1
 s2 base 0x4000, 16x16, idx=(r&15)+((c&63)<<4)+((r&0x30)<<6),
    tile = P16[code&0x7fff], pal page2
 s3 base 0x8000, 32x32, idx=(r&7)+((c&63)<<3)+((r&0x38)<<6),
    tile = P32[code], pal page3
 obj base 0x20000/0x28000, 256x8B (x,y,code,attr), sx=(x&0x1ff)-64, sy=(y&0x1ff)-16,
    tile=P16[code], pal page0; attr pal&31, flipX 0x20, flipY 0x40,
    size nx/ny in attr high nibbles when attr&0xff00
 palette RAM gfxram 0xC000, page=512 entries, value 0xF RGB nibbles.
Order: s3, s2, sprites (reverse table order), s1. Priority bits not yet modelled.
"""
import numpy as np
from cpsgfx import load_gfx, pens, pal_rgb

class Renderer:
    def __init__(self, gfx=None):
        gfx = gfx or load_gfx()
        self.P16 = pens(gfx, 16); self.P32 = pens(gfx, 32)
        a = np.frombuffer(gfx, np.uint8).reshape(-1, 4)
        bits = np.unpackbits(a, axis=1).reshape(-1, 4, 8)
        self.G = ((bits[:,3]<<3)|(bits[:,2]<<2)|(bits[:,1]<<1)|bits[:,0]).astype(np.uint8)
    def s1_tile(self, code):
        gi = 0x80000 + (code & 0x1fff) * 16
        return self.G[gi:gi+16:2]
    def render(self, gfxram, s2_ox=190, s2_oy=784, s3_ox=95, s3_oy=0,
               obj_base=0x20000, layers=('s3','s2','obj','s1')):
        w = np.frombuffer(gfxram, '>u2').reshape(-1, 2)
        pal = np.frombuffer(gfxram[0xC000:0xE000], '>u2')
        PAL = pal_rgb(pal)
        img = np.zeros((224, 384, 3), np.uint8)
        def blit(t, at, page, x, y):
            if at & 0x20: t = t[:, ::-1]
            if at & 0x40: t = t[::-1]
            px = PAL[page*512 + (at & 31)*16 + t]
            h, wd = t.shape
            x0, y0 = max(x, 0), max(y, 0); x1, y1 = min(x+wd, 384), min(y+h, 224)
            if x0 >= x1 or y0 >= y1: return
            sub = img[y0:y1, x0:x1]; tt = t[y0-y:y1-y, x0-x:x1-x]
            mm = tt != 15; sub[mm] = px[y0-y:y1-y, x0-x:x1-x][mm]
        if 's3' in layers:
            ent = w[0x8000//4:0xC000//4]
            for r in range(64):
                for c in range(64):
                    code, at = map(int, ent[(r&7)+((c&63)<<3)+((r&0x38)<<6)])
                    if code == 0x1a00: continue
                    blit(self.P32[code], at, 3, c*32-s3_ox, r*32-56*32-s3_oy)
        if 's2' in layers:
            ent = w[0x4000//4:0x8000//4]
            for r in range(64):
                for c in range(64):
                    code, at = map(int, ent[(r&15)+((c&63)<<4)+((r&0x30)<<6)])
                    if code == 0x4c00: continue
                    blit(self.P16[code & 0x7fff], at, 2, c*16-s2_ox, r*16-s2_oy)
        if 'obj' in layers:
            o = np.frombuffer(gfxram[obj_base:obj_base+0x800], '>u2').reshape(-1, 4)
            for e in o[::-1]:
                x, y, code, at = map(int, e)
                if (at & 0xff00) == 0xff00 or (y == 0x180 and at == 0 and code == 0):
                    continue
                nx = ((at >> 8) & 15) + 1 if at & 0xff00 else 1
                ny = ((at >> 12) & 15) + 1 if at & 0xff00 else 1
                for nys in range(ny):
                    for nxs in range(nx):
                        if at & 0xff00:
                            cx = ((code + (nx-1-nxs)) & 0xf) if at & 0x20 else ((code+nxs) & 0xf)
                            cy = 0x10*(ny-1-nys) if at & 0x40 else 0x10*nys
                            tcode = (code & ~0xf) + cx + cy
                        else:
                            tcode = code
                        sx = ((x + nxs*16) & 0x1ff) - 64
                        sy = ((y + nys*16) & 0x1ff) - 16
                        blit(self.P16[tcode & 0x7fff], at, 0, sx, sy)
        if 's1' in layers:
            ent = w[0:0x1000]
            for r in range(64):
                for c in range(64):
                    code, at = map(int, ent[(r&0x1f)+(c<<5)+((r&0x20)<<6)])
                    if code == 0x8820 or code < 0x8000: continue
                    blit(self.s1_tile(code), at, 1, (c-8)*8, (r-2)*8)
        return img

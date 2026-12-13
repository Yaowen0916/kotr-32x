#!/usr/bin/env python3
"""M8B driver: pack every segment of a capture dir with tilerec.py, render
wide backgrounds + snap-frame comparisons vs MAME, write stats JSON.

Private research; screenshots in this dir are for only, do not
distribute. Capture is state-manipulated (3P god/maxlevel bot, M6 params);
god-mode white-flash silhouettes differ from MAME in host renders and are
not a packing/quantization effect.
Usage: pack_capture.py --capture DIR --snaps DIR --prefix s2 \
         --snap-frames 2700,6000,... [--stage 2]
"""
import os, sys, json, argparse
import numpy as np
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
KOTR = os.path.join(HERE, '..', '..')
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(KOTR, 'work', 'm6gfx'))
sys.path.insert(0, os.path.join(KOTR, 'work', 'm7pal'))
import tilerec as T                                    # noqa: E402
from cpsgfx import load_gfx, pens, pal_rgb             # noqa: E402
from quantize import delta_e                           # noqa: E402
from render_compare import QRenderer, label            # noqa: E402


class WrapQRenderer(QRenderer):
    """QRenderer with tilemap wrap: M6/M7 renderer iterates tilemap cols
    0..63 without wrap, which breaks when a scene scrolls past the 64-cell
    tilemap boundary (Stage 2 seg0 s2x reaches 2880; Stage 1 snaps never
    crossed it). Iterate world cells and index the tilemap modulo 64."""
    def render_layers(self, gfxram, s2_ox, s2_oy, s3_ox, s3_oy,
                      obj_base=0x20000, qmap=None, lines=None, raw=None):
        # s2_ox=s2x+64, s2_oy=s2y+16, s3_ox=s3x+64, s3_oy=s3y+16-56*32
        s3_oy_full = s3_oy + 56 * 32
        w = np.frombuffer(gfxram, '>u2').reshape(-1, 2)
        pal = np.frombuffer(gfxram[0xC000:0xE000], '>u2')
        PAL = pal_rgb(pal)
        img = np.zeros((224, 384, 3), np.uint8)
        owner = np.zeros((224, 384), np.uint8)
        census = {'obj_s1': set(), 'bg': set(), 'all': set()}
        def blit(t, at, page, x, y, own, layer=None, code=None):
            if at & 0x20: t = t[:, ::-1]
            if at & 0x40: t = t[::-1]
            px = PAL[page * 512 + (at & 31) * 16 + t].astype(float)
            if qmap is not None and layer in ('s2', 's3'):
                ts = t.shape[0]; nb = ts // 8
                tu = t
                if at & 0x40: tu = tu[::-1]
                if at & 0x20: tu = tu[:, ::-1]
                pxu = PAL[page * 512 + (at & 31) * 16 + tu].astype(float)
                for sy in range(nb):
                    for sx in range(nb):
                        L = qmap.get((layer, code, at & 31, sy * nb + sx))
                        sub = pxu[sy*8:(sy+1)*8, sx*8:(sx+1)*8]
                        cand = lines.reshape(-1, 3) if L is None else lines[L]
                        d = ((sub[:, :, None, :] - cand[None, None]) ** 2).sum(-1)
                        pxu[sy*8:(sy+1)*8, sx*8:(sx+1)*8] = cand[d.argmin(-1)]
                px = pxu
                if at & 0x20: px = px[:, ::-1]
                if at & 0x40: px = px[::-1]
            h, wd = t.shape
            x0, y0 = max(x, 0), max(y, 0); x1, y1 = min(x+wd, 384), min(y+h, 224)
            if x0 >= x1 or y0 >= y1: return
            tt = t[y0-y:y1-y, x0-x:x1-x]
            mm = tt != 15
            sub = img[y0:y1, x0:x1]; sub[mm] = px[y0-y:y1-y, x0-x:x1-x][mm]
            ownm = owner[y0:y1, x0:x1]; ownm[mm] = own
            exact = PAL[page * 512 + (at & 31) * 16 + tt][mm]
            cols = {tuple(c) for c in exact.tolist()}
            census['all'] |= cols
            census['bg' if own in (1, 2) else 'obj_s1'] |= cols
        # scroll3 world cells
        ent = w[0x8000//4:0xC000//4]
        wc0 = (s3_ox // 32) - 1; wr0 = (s3_oy_full // 32) - 1
        for wr in range(wr0, wr0 + 10):
            for wc in range(wc0, wc0 + 15):
                r, c = wr % 64, wc % 64
                code, at = map(int, ent[(r&7)+((c&63)<<3)+((r&0x38)<<6)])
                if code == 0x1a00: continue
                blit(self.P32[code], at, 3, wc*32 - s3_ox, wr*32 - s3_oy_full,
                     1, 's3', code)
        ent = w[0x4000//4:0x8000//4]
        wc0 = (s2_ox // 16) - 1; wr0 = (s2_oy // 16) - 1
        for wr in range(wr0, wr0 + 17):
            for wc in range(wc0, wc0 + 27):
                r, c = wr % 64, wc % 64
                code, at = map(int, ent[(r&15)+((c&63)<<4)+((r&0x30)<<6)])
                if code == 0x4c00: continue
                blit(self.P16[code & 0x7fff], at, 2, wc*16 - s2_ox, wr*16 - s2_oy,
                     2, 's2', code)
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
                    blit(self.P16[tcode & 0x7fff], at, 0,
                         ((x + nxs*16) & 0x1ff) - 64, ((y + nys*16) & 0x1ff) - 16, 3)
        ent = w[0:0x1000]
        for r in range(64):
            for c in range(64):
                code, at = map(int, ent[(r & 0x1f) + (c << 5) + ((r & 0x20) << 6)])
                if code == 0x8820 or code < 0x8000: continue
                blit(self.s1_tile(code), at, 1, (c-8)*8, (r-2)*8, 4)
        return img, owner, census


def parse_regs(cap, fr):
    regs = {}
    for line in open(os.path.join(cap, f'regs_{fr:06d}.txt')):
        a, v = line.split(); regs[int(a, 16)] = int(v, 16)
    def s16(v):
        return v - 65536 if v >= 32768 else v
    return regs, (s16(regs[0x800110]) + 64, s16(regs[0x800112]) + 16,
                  s16(regs[0x800114]) + 64, s16(regs[0x800116]) + 16 - 56 * 32), \
        (s16(regs[0x800110]), s16(regs[0x800112]),
         s16(regs[0x800114]), s16(regs[0x800116]))


def camlog_rows(cap):
    rows = []
    p = os.path.join(cap, 'camlog.txt')
    if os.path.exists(p):
        for l in open(p):
            v = [int(x) for x in l.split()]
            rows.append(v)   # frame seg s2x s2y s3x s3y stage
    return rows


def base8_for_seg(rows, seg):
    for r in rows:
        if r[1] == seg:
            _, _, s2x, s2y, s3x, s3y, _ = r
            return {'s2': ((s2x + 64) // 8, (s2y + 16) // 8),
                    's3': ((s3x + 64) // 8, (s3y + 16) // 8)}, \
                   {'s2': ((s2x + 64) % 8, (s2y + 16) % 8),
                    's3': ((s3x + 64) % 8, (s3y + 16) % 8)}
    return {'s2': (0, 98), 's3': (0, 224)}, {}


def seg_for_frame(rows, fr):
    seg = 0
    for r in rows:
        if r[0] <= fr:
            seg = r[1]
    return seg


def render_original_wide(grids, palette, P16, P32, base8):
    PAL = pal_rgb(palette)
    ext = {}
    for layer in ('s2', 's3'):
        codes, attrs, changes, ox, oy = grids[layer]
        nb = T.TS[layer] // 8
        bx, by = base8[layer]
        ext[layer] = (ox * nb - bx, oy * nb - by,
                      codes.shape[1] * nb, codes.shape[0] * nb)
    minx = min(v[0] for v in ext.values()); miny = min(v[1] for v in ext.values())
    W = max((v[0] - minx + v[2]) * 8 for v in ext.values())
    H = max((v[1] - miny + v[3]) * 8 for v in ext.values())
    img = np.zeros((H, W, 3), np.uint8); img[:] = (255, 0, 255)
    for layer in ('s3', 's2'):
        codes, attrs, changes, ox, oy = grids[layer]
        nb = T.TS[layer] // 8; bx, by = base8[layer]
        ts = T.TS[layer]
        for r in range(codes.shape[0]):
            for c in range(codes.shape[1]):
                code, attr = int(codes[r, c]), int(attrs[r, c])
                if code == 0 or code == T.BLANK[layer]:
                    continue
                t = P16[code & 0x7fff] if layer == 's2' else P32[code]
                if attr & 0x20:
                    t = t[:, ::-1]
                if attr & 0x40:
                    t = t[::-1]
                px = PAL[T.PAGE[layer] * 512 + (attr & 31) * 16 + t]
                x = (ox * nb - bx - minx + c * nb) * 8
                y = (oy * nb - by - miny + r * nb) * 8
                sub = img[y:y + ts, x:x + ts]; mm = t != 15
                sub[mm] = px[mm]
    return img


def render_blob_frame(parsed, raw_regs, base8):
    """384x224 bg-only frame sampled from the packed WBG1 blob at the
    frame's scroll regs. Returns img + covered mask."""
    s2x, s2y, s3x, s3y = raw_regs
    cam = {'s2': (s2x + 64, s2y + 16), 's3': (s3x + 64, s3y + 16)}
    img = np.zeros((224, 384, 3), np.uint8)
    covered = np.zeros((224, 384), bool)
    for layer in ('s3', 's2'):
        p = parsed['planes'][layer]; cells = p['cells']
        bx, by = base8[layer]
        cx, cy = cam[layer]
        for sy in range(224):
            my = (sy + cy) // 8 - by - p['y0']
            if my < 0 or my >= cells.shape[0]:
                continue
            py = (sy + cy) % 8
            for sx in range(384):
                mx = (sx + cx) // 8 - bx - p['x0']
                if mx < 0 or mx >= cells.shape[1]:
                    continue
                e = int(cells[my, mx]); tid = e & 0x1FFF
                if not tid:
                    continue
                pat = parsed['tiles'][tid - 1]
                px = (sx + cx) % 8
                if e & 0x2000:
                    px = 7 - px
                py2 = 7 - py if e & 0x4000 else py
                idx = pat[py2, px]
                if idx:
                    L = int(parsed['tline'][tid - 1])
                    img[sy, sx] = parsed['lines'][L][idx]
                    covered[sy, sx] = True
    return img, covered


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--capture', required=True)
    ap.add_argument('--snaps', default=None)
    ap.add_argument('--prefix', required=True)
    ap.add_argument('--snap-frames', default='')
    ap.add_argument('--stage', type=int, default=-1)
    args = ap.parse_args()
    cap = args.capture
    gfx = load_gfx(T.ROM); P16, P32 = pens(gfx, 16), pens(gfx, 32)
    rows = camlog_rows(cap)
    segs = T.segments_in_capture(cap)
    print('segments', segs)
    all_stats = {'prefix': args.prefix, 'stage': args.stage, 'scenes': [],
                 'frames': []}
    arts = {}
    for seg in segs:
        grids = {l: T.load_bg_cells(os.path.join(cap, f'bg{l[-1]}_cells.txt'), seg)
                 for l in ('s2', 's3')}
        if grids['s2'] is None or grids['s3'] is None:
            print(f'seg{seg}: missing grid, skip'); continue
        palette = T.palette_for_seg(cap, seg)
        if palette is None:
            print(f'seg{seg}: no pal_seg{seg}.bin, skip'); continue
        use = {}
        for l in ('spr', 's1', 's2', 's3'):
            p = os.path.join(cap, f'use_seg{seg}_{l}.txt')
            if not os.path.exists(p):
                p = os.path.join(cap, f'use_{l}.txt')
            use[l] = T.load_use_file(p)
        base8, resid = base8_for_seg(rows, seg)
        label_ = f'{args.prefix}seg{seg}'
        stats, art = T.pack_scene(label_, seg, grids, palette, use, gfx, P16, P32,
                                  os.path.join(HERE, 'packed'),
                                  os.path.join(KOTR, 'meta', 'bg'), base8)
        stats['base8_residual_px'] = resid
        stats['grid_shapes'] = {l: list(grids[l][0].shape) for l in grids}
        stats['grid_origins'] = {l: [grids[l][3], grids[l][4]] for l in grids}
        all_stats['scenes'].append(stats)
        arts[seg] = (art, grids, palette, base8)
        print(label_, 'md_tiles', stats['bg']['md_tiles'],
              'blob', stats['bg']['blob_bytes'],
              'mean_de', round(stats['quantize']['mean_de'], 2),
              'img_used', stats['image']['image_used_bytes'],
              'spare', stats['image']['image_spare_bytes'],
              'roundtrip', stats['bg']['roundtrip_wide_match_frac'])
        # wide compare: original exact vs packed-blob quantized
        orig = render_original_wide(grids, palette, P16, P32, base8)
        blob_img = T.render_blob_bg(art['parsed'], height_px=None)
        # align blob (trimmed) onto orig geometry
        bminx = min(p['x0'] for p in art['parsed']['planes'].values())
        bminy = min(p['y0'] for p in art['parsed']['planes'].values())
        ext = {}
        for layer in ('s2', 's3'):
            codes, attrs, changes, ox, oy = grids[layer]
            nb = T.TS[layer] // 8; bx, by = base8[layer]
            ext[layer] = (ox * nb - bx, oy * nb - by)
        ominx = min(v[0] for v in ext.values()); ominy = min(v[1] for v in ext.values())
        dx, dy = (bminx - ominx) * 8, (bminy - ominy) * 8
        canvas = np.zeros_like(orig); canvas[:] = (255, 0, 255)
        hh = min(blob_img.shape[0], orig.shape[0] - dy)
        ww = min(blob_img.shape[1], orig.shape[1] - dx)
        if hh > 0 and ww > 0:
            canvas[dy:dy + hh, dx:dx + ww] = blob_img[:hh, :ww]
        both = np.vstack([orig, canvas])
        Image.fromarray(both).save(os.path.join(
            HERE, f'wide_{label_}_compare.png'))
        print(' wide', orig.shape, '->', f'wide_{label_}_compare.png')
    # snap frames
    snap_frames = [int(x) for x in args.snap_frames.split(',') if x]
    snaps = []
    if args.snaps and os.path.isdir(args.snaps):
        snaps = sorted(f for f in os.listdir(args.snaps) if f.endswith('.png'))
    print('snaps', snaps, 'frames', snap_frames)
    R = WrapQRenderer(gfx)
    for i, fr in enumerate(snap_frames):
        gpath = os.path.join(cap, f'gfxram_{fr:06d}.bin')
        if not os.path.exists(gpath) or i >= len(snaps):
            print(f'frame {fr}: missing gfxram/snap, skip'); continue
        seg = seg_for_frame(rows, fr)
        if seg not in arts:
            print(f'frame {fr}: seg{seg} not packed, skip'); continue
        art, grids, palette, base8 = arts[seg]
        gfxram = open(gpath, 'rb').read()
        regs, (s2_ox, s2_oy, s3_ox, s3_oy), raw = parse_regs(cap, fr)
        mame = np.array(Image.open(os.path.join(args.snaps, snaps[i])).convert('RGB'))
        best = None
        for ob in (0x20000, 0x28000):
            img, owner, census = R.render_layers(gfxram, s2_ox, s2_oy, s3_ox, s3_oy, ob)
            match = float((np.abs(img.astype(int) - mame.astype(int)).max(-1) == 0).mean()) \
                if mame.shape[:2] == img.shape[:2] else -1
            if best is None or match > best[0]:
                best = (match, ob, img, owner, census)
        match, ob, img, owner, census = best
        qimg, _, _ = R.render_layers(gfxram, s2_ox, s2_oy, s3_ox, s3_oy, ob,
                                     qmap=art['assign_map'], lines=art['lines'])
        de = delta_e(img.astype(float), qimg.astype(float))
        changed = (img != qimg).any(-1)
        bgvis = (owner == 1) | (owner == 2)
        blob_frame, covered = render_blob_frame(art['parsed'], raw, base8)
        blob_match_bgvis = float((blob_frame[bgvis] == qimg[bgvis]).all(-1).mean()) \
            if bgvis.any() else -1
        # 320-wide crop census (WoF screen): centre crop x 32..352
        crop = img[:, 32:352].reshape(-1, 3)
        census320 = len({tuple(c) for c in crop.tolist()})
        diffm = (np.abs(img.astype(int) - mame.astype(int)).max(-1) != 0)
        mame_white = (mame == 255).all(-1)
        blob_diff = bgvis & ~(blob_frame == qimg).all(-1)
        rec = {'frame': fr, 'seg': seg, 'obj_base': hex(ob), 'snap': snaps[i],
               'host_vs_mame_exact_frac': match,
               'mame_white_frac': float(mame_white.mean()),
               'host_match_excl_mame_white_frac':
                   float((~diffm[~mame_white]).mean()) if (~mame_white).any() else -1,
               'diff_frac_by_owner': {str(o): float((diffm & (owner == o)).mean())
                                      for o in range(5)},
               'blob_mismatch_frac_by_owner': {
                   str(o): float((blob_diff & (owner == o)).sum() / max(bgvis.sum(), 1))
                   for o in (1, 2)},
               'quant_changed_frac_all': float(changed.mean()),
               'quant_changed_frac_bgvisible': float(changed[bgvis].mean()),
               'bg_visible_frac': float(bgvis.mean()),
               'mean_de_all': float(de.mean()),
               'mean_de_bgvisible': float(de[bgvis].mean()),
               'max_de': float(de.max()),
               'blob_frame_vs_quant_bgvisible_exact_frac': blob_match_bgvis,
               'blob_frame_covered_frac': float(covered.mean()),
               'census_obj_s1_colours': len(census['obj_s1']),
               'census_bg_colours': len(census['bg']),
               'census_all_colours': len(census['all']),
               'census_all_320crop': census320,
               'scroll_regs': {'s2x': raw[0], 's2y': raw[1],
                               's3x': raw[2], 's3y': raw[3]}}
        all_stats['frames'].append(rec)
        print(fr, json.dumps(rec))
        diff = np.clip(np.abs(img.astype(int) - qimg.astype(int)) * 4, 0, 255).astype(np.uint8)
        parts = [label(mame, f'MAME {args.prefix} frame {fr} seg{seg} (god bot, state-manipulated)'),
                 label(img, 'host original (exact CPS colours)'),
                 label(qimg, f'MD-quantized bg 4x15 (seg{seg}), sprites/HUD exact'),
                 label(diff, 'diff original vs quantized x4')]
        strip = Image.new('RGB', (384, sum(p.height for p in parts)))
        y = 0
        for p in parts:
            strip.paste(p, (0, y)); y += p.height
        strip.save(os.path.join(HERE, f'compare_{args.prefix}_{fr}.png'))
    out = os.path.join(HERE, f'pack_stats_{args.prefix}.json')
    json.dump(all_stats, open(out, 'w'), indent=1, default=str)
    print('wrote', out)


if __name__ == '__main__':
    main()

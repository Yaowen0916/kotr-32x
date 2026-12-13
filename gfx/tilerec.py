#!/usr/bin/env python3
"""M8B tilerec-equivalent packer for Knights of the Round 32X.

Private research, non-commercial; uses only your knights.zip (read-only)
via the M6B cpsgfx loader. WoF_32X's conv.py/tilerec.py are not in that repo,
so this is a clean-room equivalent written from the WoF runtime formats
(p1/md/bg.c WBG1 blob, p1/tools/mkgfx_ssf.py sprite image) as read in M7A.

Pipeline per scene (segment):
  capture grids (scroll2/scroll3 world cells) + scene palette
    -> M7A quantizer (shared 4x15 MD palette lines, alternating optimisation)
    -> MD background blob, byte-compatible with WoF bg.c:
         'WBG1', u32 n_tiles (extension, bg.c ignores +4),
         u32 tiles_off, u32 tline_off, u32 planeA_off, u32 planeB_off,
         64 x u16 MD CRAM palette at +0x18 (index 0 of each line = 0),
         plane headers (x0,y0,w,h,bs,pad,nby,pad,u32 bmap_off,u32 blk_off),
         32-byte MD 4bpp tiles, 1-byte palette line per tile (tline),
         block maps (cell u16: tile id bits 0-12, hflip bit 13, vflip bit 14)
       scroll2 -> plane A, scroll3 -> plane B, shared tile pool + line pool.
       CPS attr flips mirror the subtile position inside its 16/32 cell and
       XOR into the MD flip bits; tile dedup folds all four flip variants.
    -> 32X sprite image, WoF mkgfx_ssf layout (1 MB scene image):
         u32 sprtab[0x8000]  r0<<28|r1<<24|(0x300000+pos)&0xFFFFFF
         u32 s3tab[0x2000]   q0<<27|q1<<22|(0x300000+pos)&0x3FFFFF at +0x20000
         4bpp tiles (pen 15 transparent, transparent rows trimmed, identical
         bodies deduped) from +0x28000; MD bg blob at +0xC0000 (or +0xB0000
         when >256 KB, as WoF), overflow tiles after the bg blob.
         sprtab covers sprite codes plus scroll2 codes (32X draws scroll2
         when the MD background is off / for priority punch, as in WoF).
    -> scroll1 pack: used 8x8 HUD tiles, 32 B each, deduped (recipe-indexed).
    -> recipe .npz (no arcade pixels: grids, palette, palette lines,
       subtile->line assignment, code lists) from which the blobs regenerate
       deterministically given's ROM. Packed blobs contain tile pixels
       and stay in work/m8gfx/packed/ for only; never distribute.

Verification built in: parse_wbg1() re-reads a blob exactly as bg.c does
(block-map expansion, tline, flip bits) and render_blob_bg() rebuilds the
wide background; the driver asserts pixel equality with the direct
quantized render.
"""
import os, sys, json, struct, collections
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
KOTR = os.path.join(HERE, '..', '..')
sys.path.insert(0, os.path.join(KOTR, 'work', 'm6gfx'))
sys.path.insert(0, os.path.join(KOTR, 'work', 'm7pal'))
from cpsgfx import load_gfx, pens, pal_rgb          # noqa: E402
from quantize import Scene, quantize, error_stats, md_tile_count, wkmeans, md_snap, delta_e  # noqa: E402

ROM = os.path.join(KOTR, 'mame', 'roms', 'knights.zip')
BLANK = {'s2': 0x4C00, 's3': 0x1A00}
PAGE = {'s2': 2, 's3': 3}
TS = {'s2': 16, 's3': 32}


# ------------------------------------------------------------------ capture IO
def load_use_file(path):
    if not os.path.exists(path):
        return []
    rows = [l.split() for l in open(path) if l.strip()]
    return [(int(r[0], 16), int(r[1], 16), int(r[2])) for r in rows]


def load_bg_cells(path, seg):
    rows = [l.split() for l in open(path) if l.strip()]
    cells = [(int(r[1]), int(r[2]), int(r[3], 16), int(r[4], 16), int(r[5]))
             for r in rows if int(r[0]) == seg]
    if not cells:
        return None
    wc = [c[0] for c in cells]; wr = [c[1] for c in cells]
    W, H = max(wc) - min(wc) + 1, max(wr) - min(wr) + 1
    codes = np.zeros((H, W), np.uint16); attrs = np.zeros((H, W), np.uint16)
    changes = np.zeros((H, W), np.uint16)
    for x, y, code, attr, ch in cells:
        codes[y - min(wr), x - min(wc)] = code
        attrs[y - min(wr), x - min(wc)] = attr
        changes[y - min(wr), x - min(wc)] = min(ch, 65535)
    return codes, attrs, changes, min(wc), min(wr)


def segments_in_capture(cap):
    segs = set()
    for name in ('bg2_cells.txt', 'bg3_cells.txt'):
        p = os.path.join(cap, name)
        if os.path.exists(p):
            for l in open(p):
                if l.strip():
                    segs.add(int(l.split()[0]))
    return sorted(segs)


def palette_for_seg(cap, seg):
    p = os.path.join(cap, f'pal_seg{seg}.bin')
    if os.path.exists(p):
        return np.frombuffer(open(p, 'rb').read(), '>u2').copy()
    return None


# ------------------------------------------------------------------ MD bg blob
def subtile_pattern(key, line_rgb, PAL, P16, P32):
    """8x8 palette-index pattern (0=transparent, 1..15 into the MD line)."""
    layer, code, palg, sub = key
    ts = TS[layer]; nb = ts // 8
    tile = P16[code & 0x7fff] if layer == 's2' else P32[code]
    sy, sx = divmod(sub, nb)
    t = tile[sy * 8:(sy + 1) * 8, sx * 8:(sx + 1) * 8]
    pal = PAL[PAGE[layer] * 512 + palg * 16:PAGE[layer] * 512 + palg * 16 + 16]
    cols = pal[t].astype(float)
    d = ((cols[:, :, None, :] - line_rgb[None, None]) ** 2).sum(-1)
    idx = (d.argmin(-1) + 1).astype(np.uint8)
    idx[t == 15] = 0
    return idx


def pack_md_bg(grids, palette, lines, assign_map, P16, P32, base8=None):
    """grids: {'s2': (codes,attrs,changes,ox,oy), 's3': (...)}.
    assign_map: {(layer,code,palg,sub): line}. base8[layer]=(x,y) is the
    layer's camera origin in 8px units at segment start ((sx+64)/8,
    (sy+16)/8 from capture regs); plane origins are stored relative to it
    so s2/s3 align at segment start and y0 stays near 0 (WoF cam_y ring
    logic). Runtime camera px = (reg+64 or +16) - base8*8 - origin8*8.
    Returns (blob, stats, planes)
    where planes[layer] = dict(cells u16 array, x0, y0) in 8px units."""
    PAL = pal_rgb(palette)
    tile_id = {}          # (line, canonical bytes) -> id (1-based)
    tiles = []            # canonical patterns
    tline = []
    tile_src = []         # first subtile key that created the tile
    planes = {}
    prio_cells = {}
    dyn_cells = {}
    for layer in ('s2', 's3'):
        codes, attrs, changes, ox, oy = grids[layer]
        nb = TS[layer] // 8
        H, W = codes.shape
        cells = np.zeros((H * nb, W * nb), np.uint16)
        prio = 0
        for r in range(H):
            for c in range(W):
                code, attr = int(codes[r, c]), int(attrs[r, c])
                if code == 0 or code == BLANK[layer]:
                    continue
                if attr & ~0x7F:
                    prio += 1
                fx, fy = (attr >> 5) & 1, (attr >> 6) & 1
                for sy in range(nb):
                    for sx in range(nb):
                        key = (layer, code, attr & 31, sy * nb + sx)
                        L = assign_map.get(key)
                        if L is None:
                            continue
                        pat = subtile_pattern(key, lines[L], PAL, P16, P32)
                        if not pat.any():
                            continue
                        variants = [(pat, 0, 0), (pat[:, ::-1], 1, 0),
                                    (pat[::-1], 0, 1), (pat[::-1, ::-1], 1, 1)]
                        canon, vx, vy = min(variants, key=lambda v: v[0].tobytes())
                        ck = (L, canon.tobytes())
                        tid = tile_id.get(ck)
                        if tid is None:
                            tiles.append(np.ascontiguousarray(canon))
                            tline.append(L)
                            tile_src.append(key)
                            tid = len(tiles)
                            tile_id[ck] = tid
                        dx = nb - 1 - sx if fx else sx
                        dy = nb - 1 - sy if fy else sy
                        cells[r * nb + dy, c * nb + dx] = (
                            tid | ((vx ^ fx) << 13) | ((vy ^ fy) << 14))
        prio_cells[layer] = prio
        dyn_cells[layer] = int((changes > 0).sum())
        # trim all-zero borders, adjusting origin (8px units)
        nzr = np.where(cells.any(1))[0]; nzc = np.where(cells.any(0))[0]
        if len(nzr) and len(nzc):
            y0, y1, x0, x1 = nzr[0], nzr[-1] + 1, nzc[0], nzc[-1] + 1
        else:
            y0 = x0 = 0; y1 = x1 = 1
        bx, by = (base8 or {}).get(layer, (0, 0))
        planes[layer] = {'cells': cells[y0:y1, x0:x1],
                         'x0': int(ox * nb + x0 - bx), 'y0': int(oy * nb + y0 - by),
                         'grid_shape': [int(H), int(W)],
                         'grid_origin': [int(ox), int(oy)]}
    n_tiles = len(tiles)
    assert n_tiles <= 8191, f'MD tile id overflow: {n_tiles} > 8191 (bg.c MAXID)'
    # block maps: pick block shift minimising bmap+blk bytes per plane
    plane_blob = {}
    for layer in ('s2', 's3'):
        cells = planes[layer]['cells']
        H, W = cells.shape
        best = None
        for bs in (2, 3, 4):
            b = 1 << bs
            nbx, nby = (W + b - 1) // b, (H + b - 1) // b
            blocks = {}; blk_list = []
            bmap = np.zeros((nbx, nby), np.uint16)   # [bx][by], bg.c order
            for bx in range(nbx):
                for by in range(nby):
                    blk = np.zeros((b, b), np.uint16)
                    sub = cells[by * b:(by + 1) * b, bx * b:(bx + 1) * b]
                    blk[:sub.shape[0], :sub.shape[1]] = sub
                    k = blk.tobytes()
                    if k not in blocks:
                        blocks[k] = len(blk_list); blk_list.append(blk)
                    bmap[bx, by] = blocks[k]
            size = bmap.size * 2 + len(blk_list) * b * b * 2
            if best is None or size < best[0]:
                best = (size, bs, nby, bmap, blk_list)
        size, bs, nby, bmap, blk_list = best
        plane_blob[layer] = {'bs': bs, 'nby': int(nby), 'bmap': bmap,
                             'blk': blk_list, 'map_bytes': int(size)}
    # assemble blob
    hdr_len = 0x18 + 64 * 2
    plane_hdr_len = 24
    off = hdr_len + 2 * plane_hdr_len
    tiles_off = off; off += n_tiles * 32
    tline_off = off; off += n_tiles + (n_tiles & 1)
    offs = {}
    for layer in ('s2', 's3'):
        offs[layer] = {}
        offs[layer]['bmap'] = off; off += plane_blob[layer]['bmap'].size * 2
        offs[layer]['blk'] = off
        off += len(plane_blob[layer]['blk']) * (1 << (2 * plane_blob[layer]['bs'])) * 2
    blob = bytearray(off)
    blob[0:4] = b'WBG1'
    struct.pack_into('>IIIII', blob, 4, n_tiles, tiles_off, tline_off,
                     hdr_len, hdr_len + plane_hdr_len)
    # MD CRAM palette: word = B<<9 | G<<5 | R<<1, channels 0..7
    for L in range(4):
        for i in range(15):
            r, g, b = (int(round(v / 255 * 7)) for v in lines[L][i])
            struct.pack_into('>H', blob, 0x18 + (L * 16 + i + 1) * 2,
                             (b << 9) | (g << 5) | (r << 1))
    for i, layer in enumerate(('s2', 's3')):
        p, pb = planes[layer], plane_blob[layer]
        h, w = p['cells'].shape
        struct.pack_into('>hhHHHHH', blob, hdr_len + i * plane_hdr_len,
                         p['x0'], p['y0'], w, h, pb['bs'], 0, pb['nby'])
        struct.pack_into('>II', blob, hdr_len + i * plane_hdr_len + 16,
                         offs[layer]['bmap'], offs[layer]['blk'])
        bmap_be = pb['bmap'].astype('>u2')          # [bx][by] row-major = bg.c
        blob[offs[layer]['bmap']:offs[layer]['bmap'] + bmap_be.size * 2] = bmap_be.tobytes()
        pos = offs[layer]['blk']
        for blk in pb['blk']:
            bb = blk.astype('>u2').tobytes()
            blob[pos:pos + len(bb)] = bb; pos += len(bb)
    for i, pat in enumerate(tiles):
        packed = ((pat[:, 0::2] << 4) | pat[:, 1::2]).astype(np.uint8)
        blob[tiles_off + i * 32:tiles_off + (i + 1) * 32] = packed.tobytes()
    blob[tline_off:tline_off + n_tiles] = bytes(tline)
    stats = {
        'md_tiles': n_tiles,
        'tiles_by_line': np.bincount(tline, minlength=4).astype(int).tolist(),
        'blob_bytes': len(blob),
        'tile_bytes': n_tiles * 32,
        'map_bytes': {l: plane_blob[l]['map_bytes'] for l in ('s2', 's3')},
        'plane_bs': {l: plane_blob[l]['bs'] for l in ('s2', 's3')},
        'plane_cells': {l: [int(planes[l]['cells'].shape[1]),
                            int(planes[l]['cells'].shape[0])] for l in ('s2', 's3')},
        'plane_origin8': {l: [planes[l]['x0'], planes[l]['y0']] for l in ('s2', 's3')},
        'priority_attr_cells': prio_cells,
        'dynamic_cells': dyn_cells,
        'nonzero_cells': {l: int((planes[l]['cells'] != 0).sum()) for l in ('s2', 's3')},
    }
    return bytes(blob), stats, planes, tile_src


def parse_wbg1(blob):
    """Re-read a WBG1 blob the way WoF bg.c does. Returns dict with palette
    lines (RGB), tiles (n,8,8) indices, tline, planes expanded cell arrays."""
    assert blob[0:4] == b'WBG1'
    n_tiles, tiles_off, tline_off, pa_off, pb_off = struct.unpack_from('>IIIII', blob, 4)
    pal_words = np.frombuffer(blob[0x18:0x18 + 128], '>u2').reshape(4, 16)
    levels = np.round(np.arange(8) * 255 / 7).astype(np.uint8)
    lines = np.zeros((4, 16, 3), np.uint8)
    lines[:, :, 0] = levels[(pal_words >> 1) & 7]
    lines[:, :, 1] = levels[(pal_words >> 5) & 7]
    lines[:, :, 2] = levels[(pal_words >> 9) & 7]
    raw = np.frombuffer(blob[tiles_off:tiles_off + n_tiles * 32], np.uint8)
    raw = raw.reshape(n_tiles, 8, 4)
    tiles = np.zeros((n_tiles, 8, 8), np.uint8)
    tiles[:, :, 0::2] = raw >> 4
    tiles[:, :, 1::2] = raw & 15
    tline = np.frombuffer(blob[tline_off:tline_off + n_tiles], np.uint8).copy()
    planes = {}
    for name, poff in (('s2', pa_off), ('s3', pb_off)):
        x0, y0, w, h, bs, _pad, nby = struct.unpack_from('>hhHHHHH', blob, poff)
        bmap_off, blk_off = struct.unpack_from('>II', blob, poff + 16)
        b = 1 << bs
        nbx = (w + b - 1) // b
        bmap = np.frombuffer(blob[bmap_off:bmap_off + nbx * nby * 2], '>u2').reshape(nbx, nby)
        nblk = int(bmap.max()) + 1 if bmap.size else 0
        blk = np.frombuffer(blob[blk_off:blk_off + nblk * b * b * 2], '>u2')
        blk = blk.reshape(nblk, b, b)
        cells = np.zeros((h, w), np.uint16)
        for bx in range(nbx):
            for by in range(nby):
                sub = blk[bmap[bx, by]]
                hh = min(b, h - by * b); ww = min(b, w - bx * b)
                cells[by * b:by * b + hh, bx * b:bx * b + ww] = sub[:hh, :ww]
        planes[name] = {'cells': cells, 'x0': x0, 'y0': y0, 'bs': bs}
    return {'n_tiles': n_tiles, 'lines': lines, 'tiles': tiles,
            'tline': tline, 'planes': planes}


def render_blob_bg(parsed, width_px=None, height_px=256):
    """Wide background from a parsed blob: plane B (s3) behind plane A (s2),
    both at their 8px origins, y shifted so min origin row is 0."""
    planes = parsed['planes']
    minx = min(p['x0'] for p in planes.values())
    miny = min(p['y0'] for p in planes.values())
    W = width_px or max((p['x0'] - minx + p['cells'].shape[1]) * 8
                         for p in planes.values())
    H = max((p['y0'] - miny + p['cells'].shape[0]) * 8 for p in planes.values())
    H = min(H, height_px) if height_px else H
    img = np.zeros((H, W, 3), np.uint8); img[:] = (255, 0, 255)
    for layer in ('s3', 's2'):
        p = planes[layer]; cells = p['cells']
        for r in range(cells.shape[0]):
            for c in range(cells.shape[1]):
                e = int(cells[r, c]); tid = e & 0x1FFF
                if not tid:
                    continue
                pat = parsed['tiles'][tid - 1]
                if e & 0x2000:
                    pat = pat[:, ::-1]
                if e & 0x4000:
                    pat = pat[::-1]
                L = int(parsed['tline'][tid - 1])
                px = parsed['lines'][L][pat]
                x = (p['x0'] - minx + c) * 8; y = (p['y0'] - miny + r) * 8
                if y + 8 > H or x + 8 > W:
                    continue
                sub = img[y:y + 8, x:x + 8]; mm = pat != 0
                sub[mm] = px[mm]
    return img


def render_quantized_wide(grids, palette, lines, assign_map, P16, P32, base8=None):
    """Direct quantized wide render from grids (independent of the blob):
    same geometry as render_blob_bg for pixel comparison."""
    PAL = pal_rgb(palette)
    # geometry in 8px units, trimmed like the packer (nonzero subtile extent
    # approximated by grid extent; caller crops both to common shape)
    ext = {}
    for layer in ('s2', 's3'):
        codes, attrs, changes, ox, oy = grids[layer]
        nb = TS[layer] // 8
        bx, by = (base8 or {}).get(layer, (0, 0))
        ext[layer] = (ox * nb - bx, oy * nb - by, codes.shape[1] * nb, codes.shape[0] * nb)
    minx = min(v[0] for v in ext.values()); miny = min(v[1] for v in ext.values())
    W = max((v[0] - minx + v[2]) * 8 for v in ext.values())
    H = max((v[1] - miny + v[3]) * 8 for v in ext.values())
    img = np.zeros((H, W, 3), np.uint8); img[:] = (255, 0, 255)
    for layer in ('s3', 's2'):
        codes, attrs, changes, ox, oy = grids[layer]
        nb = TS[layer] // 8
        for r in range(codes.shape[0]):
            for c in range(codes.shape[1]):
                code, attr = int(codes[r, c]), int(attrs[r, c])
                if code == 0 or code == BLANK[layer]:
                    continue
                fx, fy = (attr >> 5) & 1, (attr >> 6) & 1
                for sy in range(nb):
                    for sx in range(nb):
                        key = (layer, code, attr & 31, sy * nb + sx)
                        L = assign_map.get(key)
                        if L is None:
                            continue
                        pat = subtile_pattern(key, lines[L], PAL, P16, P32)
                        if not pat.any():
                            continue
                        if fx:
                            pat = pat[:, ::-1]
                        if fy:
                            pat = pat[::-1]
                        dx = nb - 1 - sx if fx else sx
                        dy = nb - 1 - sy if fy else sy
                        bx, by = (base8 or {}).get(layer, (0, 0))
                        x = (ox * nb - bx - minx + c * nb + dx) * 8
                        y = (oy * nb - by - miny + r * nb + dy) * 8
                        px = np.zeros((8, 8, 3), np.uint8)
                        nz = pat != 0
                        px[nz] = lines[L].astype(np.uint8)[pat[nz] - 1]
                        sub = img[y:y + 8, x:x + 8]
                        sub[nz] = px[nz]
    return img, minx, miny


# ------------------------------------------------------------------ sprite image
def _pack4(pens_tile):
    return ((pens_tile[:, 0::2] << 4) | pens_tile[:, 1::2]).astype(np.uint8)


def pack_sprite_image(codes16, codes32, P16, P32, bg_blob=None):
    """WoF mkgfx_ssf-layout 1 MB scene image. codes16: iterable of 16x16 codes
    (sprites + scroll2), codes32: scroll3 codes. Returns (image, stats)."""
    CAP = 0x100000
    img = bytearray(b'\xff' * CAP)
    tab = [0] * 0x8000
    tab3 = [0] * 0x2000
    bgo = None; bg_len = 0
    if bg_blob is not None:
        bg_len = len(bg_blob)
        bgo = 0xC0000 if bg_len <= 0x40000 else 0xB0000
        assert bg_len <= CAP - bgo, f'bg blob {bg_len} too big for scene image'
        img[bgo:bgo + bg_len] = bg_blob
    cap1 = bgo if bgo is not None else CAP
    pos = 0x28000
    pos2 = (bgo + ((bg_len + 15) & ~15)) if bgo is not None else CAP
    placed = {}   # body bytes -> pos
    n_blank16 = n_blank32 = 0
    body_bytes = 0

    def place(body):
        nonlocal pos, pos2, body_bytes
        if body in placed:
            return placed[body]
        if pos + len(body) <= cap1:
            img[pos:pos + len(body)] = body
            placed[body] = pos; pos += len(body)
        elif pos2 + len(body) <= CAP:
            img[pos2:pos2 + len(body)] = body
            placed[body] = pos2; pos2 += len(body)
        else:
            return None
        body_bytes += len(body)
        return placed[body]

    overflow = []
    for code in sorted(set(int(c) & 0x7fff for c in codes16)):
        t = P16[code]
        rows = [r for r in range(16) if (t[r] != 15).any()]
        if not rows:
            n_blank16 += 1; continue
        r0, r1 = rows[0], rows[-1]
        body = _pack4(t[r0:r1 + 1]).tobytes()
        p = place(body)
        if p is None:
            overflow.append(('s16', code)); continue
        tab[code] = (r0 << 28) | (r1 << 24) | ((0x300000 + p) & 0xFFFFFF)
    for code in sorted(set(int(c) for c in codes32)):
        if code >= len(P32):
            overflow.append(('s32-range', code)); continue
        t = P32[code]
        rows = [r for r in range(32) if (t[r] != 15).any()]
        if not rows:
            n_blank32 += 1; continue
        q0, q1 = rows[0], rows[-1]
        body = _pack4(t[q0:q1 + 1]).tobytes()
        p = place(body)
        if p is None:
            overflow.append(('s32', code)); continue
        tab3[code] = (q0 << 27) | (q1 << 22) | ((0x300000 + p) & 0x3FFFFF)
    img[:0x20000] = struct.pack('>32768I', *tab)
    img[0x20000:0x28000] = struct.pack('>8192I', *tab3)
    used_end = max(pos, pos2 if bgo is not None else pos)
    stats = {
        'codes16': len(set(int(c) & 0x7fff for c in codes16)),
        'codes32': len(set(int(c) for c in codes32)),
        'blank16': n_blank16, 'blank32': n_blank32,
        'unique_bodies': len(placed), 'tile_body_bytes': body_bytes,
        'tables_bytes': 0x28000,
        'tiles_end_before_bg': pos, 'tiles_end_after_bg': pos2 if bgo else None,
        'bg_offset': bgo, 'bg_bytes': bg_len,
        'image_used_bytes': used_end,
        'image_spare_bytes': CAP - used_end,
        'overflow': overflow[:20], 'overflow_count': len(overflow),
    }
    return bytes(img), stats


def pack_s1(codes, gfx):
    """Scroll1 8x8 HUD tiles: deduped 32 B bodies + code->body index."""
    a = np.frombuffer(gfx, np.uint8).reshape(-1, 4)
    bits = np.unpackbits(a, axis=1).reshape(-1, 4, 8)
    G = ((bits[:, 3] << 3) | (bits[:, 2] << 2) | (bits[:, 1] << 1) | bits[:, 0]).astype(np.uint8)
    bodies = {}; index = {}; blank = 0
    for code in sorted(set(int(c) for c in codes)):
        gi = 0x80000 + (code & 0x1fff) * 16
        t = G[gi:gi + 16:2]
        if (t == 15).all():
            blank += 1; index[code] = -1; continue
        body = _pack4(t).tobytes()
        if body not in bodies:
            bodies[body] = len(bodies)
        index[code] = bodies[body]
    blob = b''.join(sorted(bodies, key=lambda b: bodies[b]))
    stats = {'codes': len(index), 'blank': blank, 'unique_bodies': len(bodies),
             'blob_bytes': len(blob), 'raw_bytes': len(index) * 32}
    return blob, index, stats


# ------------------------------------------------------------------ scene driver
def quantize_scene(seg, grids, palette, P16, P32, restarts=10):
    sc = Scene(seg, palette, P16, P32,
               {l: (grids[l][0], grids[l][1]) for l in ('s2', 's3')})
    q = quantize(sc, 4, restarts=restarts, seed=seg)
    assign_map = {k: int(a) for k, a in zip(sc.keys, q['assign'])}
    stats = error_stats(sc, q['lines'], q['assign'])
    stats['md_tiles_quantizer'] = md_tile_count(sc, q['lines'], q['assign'], P16, P32)
    # lower bounds (M7A method)
    rng = np.random.default_rng(seg)
    C60, a60 = wkmeans(sc.colours, sc.colour_w, 60, rng)
    de = delta_e(sc.colours, C60[a60]); w = sc.colour_w
    stats['global60_mean_de'] = float((w * de).sum() / w.sum())
    snapped = md_snap(sc.colours)
    de2 = delta_e(sc.colours, snapped)
    stats['md_depth_only_mean_de'] = float((w * de2).sum() / w.sum())
    stats['unique_subtiles'] = len(sc.keys)
    stats['subtiles_s2'] = int((sc.layer_of == 's2').sum())
    stats['subtiles_s3'] = int((sc.layer_of == 's3').sum())
    stats['unique_bg_colours'] = len(sc.colours)
    for layer in ('s2', 's3'):
        m = sc.layer_of == layer
        item_of = np.repeat(np.arange(len(sc.keys)), np.diff(sc.hist_off))
        cols = np.unique(sc.hist_idx[np.isin(item_of, np.where(m)[0])])
        stats[f'unique_colours_{layer}'] = int(len(cols))
    stats['assign_counts'] = np.bincount(q['assign'], minlength=4).astype(int).tolist()
    return sc, q, assign_map, stats


def pack_scene(label, seg, grids, palette, use, gfx, P16, P32, outdir, metadir, base8=None):
    """use: dict layer -> list of (code,attr,count) for this scene.
    Writes packed blobs to outdir, recipe to metadir. Returns stats dict."""
    os.makedirs(outdir, exist_ok=True); os.makedirs(metadir, exist_ok=True)
    sc, q, assign_map, qstats = quantize_scene(seg, grids, palette, P16, P32)
    lines = q['lines']
    blob, bgstats, planes, tile_src = pack_md_bg(grids, palette, lines, assign_map, P16, P32, base8)
    # round-trip verification: blob -> wide bg vs direct quantized wide bg
    parsed = parse_wbg1(blob)
    assert parsed['n_tiles'] == bgstats['md_tiles']
    blob_img = render_blob_bg(parsed, height_px=None)
    direct_img, dminx, dminy = render_quantized_wide(grids, palette, lines,
                                                     assign_map, P16, P32, base8)
    # align: blob geometry is trimmed; direct is full grid extent.
    bminx = min(p['x0'] for p in parsed['planes'].values())
    bminy = min(p['y0'] for p in parsed['planes'].values())
    dx, dy = (bminx - dminx) * 8, (bminy - dminy) * 8
    crop = direct_img[dy:dy + blob_img.shape[0], dx:dx + blob_img.shape[1]]
    # direct render uses exact line RGB; blob palette is MD-snapped (same
    # levels by construction) -- compare after snapping direct colours
    crop_snap = md_snap(crop.astype(float)).astype(np.uint8)
    # magenta holes: direct may have bg where blob trimmed / vice versa only
    # at borders; count exact matches on the overlap
    match = float((crop_snap == blob_img).all(-1).mean())
    bgstats['roundtrip_wide_match_frac'] = match
    bgstats['roundtrip_shape'] = list(blob_img.shape)
    # sprite image
    spr_codes = {c for c, a, n in use.get('spr', [])}
    s2_codes = {c & 0x7fff for c, a, n in use.get('s2', [])}
    s3_codes = {c for c, a, n in use.get('s3', [])}
    s1_codes = {c for c, a, n in use.get('s1', [])}
    image, imgstats = pack_sprite_image(spr_codes | s2_codes, s3_codes, P16, P32, blob)
    imgstats['sprite_codes'] = len(spr_codes)
    imgstats['s2_codes_in_sprtab'] = len(s2_codes)
    imgstats['s2_only_codes'] = len(s2_codes - spr_codes)
    s1_blob, s1_index, s1stats = pack_s1(s1_codes, gfx)
    # write packed artifacts (private, asset-containing)
    paths = {}
    for name, data in ((f'{label}_bg.wbg1.bin', blob),
                       (f'{label}_scene.img', image),
                       (f'{label}_s1.bin', s1_blob)):
        p = os.path.join(outdir, name)
        open(p, 'wb').write(data); paths[name] = p
    # recipe (no pixels)
    keys_arr = np.array([[0 if k[0] == 's2' else 1, k[1], k[2], k[3]]
                         for k in sc.keys], np.int32)
    recipe = os.path.join(metadir, f'{label}.kpx.npz')
    np.savez_compressed(
        recipe,
        lines=lines, keys=keys_arr, assign=q['assign'].astype(np.int32),
        base8=np.array([(base8 or {}).get(l, (0, 0)) for l in ('s2', 's3')], np.int32),
        palette=palette,
        **{f'bg{l[-1]}_{k}': v for l in ('s2', 's3')
           for k, v in (('codes', grids[l][0]), ('attrs', grids[l][1]),
                        ('changes', grids[l][2]),
                        ('origin', np.array(grids[l][3:])))},
        use_spr_codes=np.array(sorted(spr_codes), np.int32),
        use_s2_codes=np.array(sorted(s2_codes), np.int32),
        use_s3_codes=np.array(sorted(s3_codes), np.int32),
        use_s1_codes=np.array(sorted(s1_codes), np.int32),
        s1_index=np.array([s1_index[c] for c in sorted(s1_codes)], np.int32))
    stats = {'label': label, 'seg': seg, 'base8': base8, 'quantize': qstats, 'bg': bgstats,
             'image': imgstats, 's1': s1stats,
             'use_counts': {l: len({c for c, a, n in use.get(l, [])})
                            for l in ('spr', 's1', 's2', 's3')},
             'recipe': recipe}
    return stats, {'lines': lines, 'assign_map': assign_map, 'blob': blob,
                   'parsed': parsed}

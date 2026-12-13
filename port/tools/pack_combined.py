#!/usr/bin/env python3
"""M11B/M12C combined Stage 1 + title scene image packer .

One 1 MB scene image for the existing cart slot 0x300000 containing BOTH
Stage 1 segments, so seg0->seg1 switching needs no SSF banking:

  0x00000  sprtab u32[0x8000]   (union of seg0+seg1 sprite+scroll2 codes)
  0x20000  s3tab  u32[0x2000]   (union scroll3 codes)
  0x28000  tile bodies, deduped (must end <= 0xC0000, asserted)
  0xC0000  WBG1 seg0 blob       (unchanged offset: MD-plane route input)
  align16  WBG1 seg1 blob
  align16  KHUD scroll1 pack    (see below)
  align16  relocated tile bodies that would spill past 0xC0000
           (char-select portrait tiles pushed the union over;
           sprtab/s3tab entries are rewritten to point here)
  0xFF000  KS11 descriptor: magic, bg0_off, bg1_off, hud_off,
           hud_bytes, scene_bytes_used (all u32 BE)

KHUD scroll1 pack: 'KHUD', u16 n_bodies, u16 n_codes_in_pack,
  s16 index[8192] BE for codes 0x8000..0x9FFF
    (>=0 body index, -1 all-transparent tile, -2 not in pack),
  then n_bodies x 32 B 4bpp bodies (pen pairs, hi=left, pen15 transparent).
HUD codes = seg0+seg1 recipe use_s1 + capture_s1/use_s1.txt (whole
Stage 1 incl. clear screen) + hud_extra_codes.txt (attract/char-select
codes observed on the 32X ROM, codes only). Direct index trades 16 KB
for O(1) slave lookup; bodies are deduped. After the bodies, a small
exception table (u16 n, then code/body-idx pairs) covers s1 codes
outside 0x8000..0x9FFF (observed: 0xF020 warning-screen fill).
Char-select portrait tiles are scroll2/scroll3 codes from
charselect_codes.txt, added to the sprtab/s3tab union.
M12C: title-screen scroll2+obj codes from title_codes.txt join the
union too (M11 never packed them: warning -> title was pure black,
stage byte 8 + 292/292 s2 codes missing from sprtab). Title bodies
add 35,960 B, more than the scene spare, so spill relocation fills
the scene spare first and puts the rest in packed/title_bodies.bin
for cart 0x00C000 (the free gap between sh2.bin, ends ~0x00A03C, and
the BGM blob @0x020000; sprtab/s3tab entries encode absolute cart
offsets, so bodies may live outside the scene image). Title scroll3
landscape codes (86) join too: total title increment 79,224 B,
scene spare absorbs ~19 KB, overflow ~60 KB fits the 81,920 B gap.
M15A: demo_codes.txt (attract knight-intro text/frame/bar scroll1
codes, portrait scroll2/scroll3 tails, title-logo scroll2/scroll3
codes from a full attract census) joins the same unions; spill
beyond the title gap goes to packed/demo_bodies.bin at cart
0x074000 (unused gap after the BGM streams, before prg @0x80000).

Inputs are your knights.zip (read-only, via cpsgfx), the M8B recipes
(meta/bg/*.kpx.npz, no pixels) and the M8B packed WBG1 blobs.
Output packed/s1_combined_scene.img contains game-derived tile pixels:
private research only, do not distribute.
"""
import hashlib
import json
import os
import struct
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
M11 = os.path.join(HERE, "..")
KOTR = os.path.join(M11, "..", "..")
sys.path.insert(0, os.path.join(KOTR, "work", "m8gfx"))
sys.path.insert(0, os.path.join(KOTR, "work", "m6gfx"))
from cpsgfx import load_gfx, pens          # noqa: E402
from tilerec import pack_sprite_image, pack_s1  # noqa: E402

CAP = 0x100000
TITLE_BASE = 0x00C000   # cart gap after sh2.bin, before BGM @0x20000
# M15A: second spill area, the unused gap after the BGM streams blob
# (ends 0x073F78) before prg.bin @0x80000. Z80 player index banks are
# 4..14 and streams/loop points all lie inside the blob, so nothing
# reads this gap; sprtab/s3tab entries encode absolute cart offsets.
DEMO_BASE = 0x074000
# M16D: third spill area, sh2.bin tail gap before title bodies
M16_BASE = 0x00A800
BG0_OFF = 0xC0000
DESC_OFF = 0xFF000


def align16(n):
    return (n + 15) & ~15


def main():
    gfx = load_gfx()
    P16, P32 = pens(gfx, 16), pens(gfx, 32)
    spr, s2, s3, s1 = set(), set(), set(), set()
    for name in ("s1seg0", "s1seg1"):
        z = np.load(os.path.join(KOTR, "meta", "bg", name + ".kpx.npz"))
        spr |= set(map(int, z["use_spr_codes"]))
        s2 |= {c & 0x7FFF for c in map(int, z["use_s2_codes"])}
        s3 |= set(map(int, z["use_s3_codes"]))
        s1 |= set(map(int, z["use_s1_codes"]))
    # whole-Stage-1 s1 use (adds stage-clear screen codes)
    use_path = os.path.join(KOTR, "work", "m8gfx", "capture_s1", "use_s1.txt")
    for line in open(use_path):
        if line.strip():
            s1.add(int(line.split()[0], 16))
    # attract / char-select codes observed live (probe_state.lua)
    extra_path = os.path.join(M11, "hud_extra_codes.txt")
    extra = []
    if os.path.exists(extra_path):
        for line in open(extra_path):
            if line.startswith("#"):
                continue
            extra += [int(tok, 16) for tok in line.split()]
        s1 |= set(extra)
    s1 = {c for c in s1 if 0x8000 <= c < 0xA000}
    cs_path = os.path.join(M11, "charselect_codes.txt")
    n_cs = {"s2": 0, "s3": 0, "obj": 0}
    if os.path.exists(cs_path):
        for line in open(cs_path):
            parts = line.split()
            if len(parts) > 1 and parts[0] in ("s2", "s3", "obj"):
                codes = {int(t, 16) for t in parts[1:]}
                n_cs[parts[0]] += len(codes)
                if parts[0] == "s3":
                    s3.update(codes)
                else:
                    # M15B: obj = char-select cursor sprite tiles,
                    # same sprtab union as title obj codes.
                    (s2 if parts[0] == "s2" else spr).update(
                        c & 0x7FFF for c in codes)

    n_title = {"s2": 0, "obj": 0, "s3": 0}
    title_path = os.path.join(M11, "title_codes.txt")
    if os.path.exists(title_path):
        for line in open(title_path):
            parts = line.split()
            if len(parts) > 1 and parts[0] in ("s2", "obj", "s3"):
                codes = {int(t, 16) for t in parts[1:]}
                n_title[parts[0]] += len(codes)
                if parts[0] == "s3":
                    s3.update(codes)
                else:
                    (s2 if parts[0] == "s2" else spr).update(
                        c & 0x7FFF for c in codes)

    # M15A demo-intro + title-logo codes (demo_codes.txt, census of
    # the three attract knight intros + logo screen, codes only):
    # s1 joins the KHUD set, s2/obj the sprtab union, s3 the s3tab.
    n_demo = {"s1": 0, "s2": 0, "obj": 0, "s3": 0}
    demo_path = os.path.join(M11, "demo_codes.txt")
    if os.path.exists(demo_path):
        for line in open(demo_path):
            parts = line.split()
            if len(parts) > 1 and parts[0] in n_demo:
                codes = {int(t, 16) for t in parts[1:]}
                n_demo[parts[0]] += len(codes)
                if parts[0] == "s1":
                    s1.update(c for c in codes if 0x8000 <= c < 0xA000)
                elif parts[0] == "s3":
                    s3.update(codes)
                else:
                    (s2 if parts[0] == "s2" else spr).update(
                        c & 0x7FFF for c in codes)

    # M16D census codes (Stage 1 gameplay obj tiles missing from the
    # recipe union; prioritised by census frequency, codes only)
    n_m16 = 0
    m16_path = os.path.join(M11, "m16_codes.txt")
    if os.path.exists(m16_path):
        for line in open(m16_path):
            parts = line.split()
            if len(parts) > 1 and parts[0] == "obj":
                codes = {int(t, 16) for t in parts[1:]}
                n_m16 += len(codes)
                spr.update(c & 0x7FFF for c in codes)

    bg0 = open(os.path.join(KOTR, "work", "m8gfx", "packed",
                            "s1seg0_bg.wbg1.bin"), "rb").read()
    bg1 = open(os.path.join(KOTR, "work", "m8gfx", "packed",
                            "s1seg1_bg.wbg1.bin"), "rb").read()
    assert bg0[:4] == bg1[:4] == b"WBG1"

    img, stats = pack_sprite_image(spr | s2, s3, P16, P32, bg_blob=None)
    assert not stats["overflow"], stats["overflow"]
    img = bytearray(img)
    # Bodies are contiguous from 0x28000 and may spill past BG0_OFF;
    # collect those (distinct pos -> length from tab row spans) for
    # relocation after the HUD pack, then lay bg0 over their old home.
    spill = {}
    for i in range(0x8000):
        ent = struct.unpack_from(">I", img, i * 4)[0]
        if ent:
            pos = (ent & 0xFFFFFF) - 0x300000
            ln = ((ent >> 24) & 15) - (ent >> 28) + 1
            if pos + ln * 8 > BG0_OFF:
                spill[pos] = ln * 8
    for i in range(0x2000):
        ent = struct.unpack_from(">I", img, 0x20000 + i * 4)[0]
        if ent:
            pos = (ent & 0x3FFFFF) - 0x300000
            ln = ((ent >> 22) & 31) - (ent >> 27) + 1
            if pos + ln * 16 > BG0_OFF:
                spill[pos] = ln * 16
    spill_bytes = {pos: bytes(img[pos:pos + ln])
                   for pos, ln in spill.items()}
    img[BG0_OFF:BG0_OFF + len(bg0)] = bg0

    bg1_off = BG0_OFF + align16(len(bg0))
    img[bg1_off:bg1_off + len(bg1)] = bg1

    # exception codes outside the direct-index range (0xF020 fill)
    exc_codes = [0xF020]
    bodies_blob, index, s1stats = pack_s1(sorted(s1) + exc_codes, gfx)
    hud_off = bg1_off + align16(len(bg1))
    hud = bytearray()
    hud += b"KHUD" + struct.pack(">HH", s1stats["unique_bodies"], len(s1))
    for code in range(0x8000, 0xA000):
        hud += struct.pack(">h", index.get(code, -2))
    hud += bodies_blob
    hud += struct.pack(">H", len(exc_codes))
    for code in exc_codes:
        hud += struct.pack(">Hh", code, index[code])
    assert hud_off + len(hud) <= DESC_OFF, (hex(hud_off), len(hud))
    img[hud_off:hud_off + len(hud)] = hud

    # relocate spilled bodies after the HUD pack (scene spare first),
    # overflow into title_bodies.bin @ cart TITLE_BASE (M12C), then
    # demo_bodies.bin @ cart DEMO_BASE (M15A, BGM-tail gap);
    # reloc_map values are absolute cart offsets
    reloc_off = hud_off + align16(len(hud))
    reloc_map = {}
    cur = reloc_off
    title_blob = bytearray()
    demo_blob = bytearray()
    m16_blob = bytearray()
    for pos in sorted(spill_bytes):
        body = spill_bytes[pos]
        if cur + len(body) <= DESC_OFF:
            reloc_map[pos] = 0x300000 + cur
            img[cur:cur + len(body)] = body
            cur += len(body)
        elif TITLE_BASE + len(title_blob) + len(body) <= 0x20000:
            reloc_map[pos] = TITLE_BASE + len(title_blob)
            title_blob += body
        elif DEMO_BASE + len(demo_blob) + len(body) <= 0x80000:
            reloc_map[pos] = DEMO_BASE + len(demo_blob)
            demo_blob += body
        else:
            reloc_map[pos] = M16_BASE + len(m16_blob)
            m16_blob += body
    assert DEMO_BASE + len(demo_blob) <= 0x80000, \
        (hex(DEMO_BASE), len(demo_blob))
    assert M16_BASE + len(m16_blob) <= TITLE_BASE, \
        (hex(M16_BASE), len(m16_blob))
    for i in range(0x8000):
        ent = struct.unpack_from(">I", img, i * 4)[0]
        if ent and (ent & 0xFFFFFF) - 0x300000 in reloc_map:
            new = (ent & ~0xFFFFFF) | reloc_map[(ent & 0xFFFFFF) - 0x300000]
            struct.pack_into(">I", img, i * 4, new)
    for i in range(0x2000):
        ent = struct.unpack_from(">I", img, 0x20000 + i * 4)[0]
        if ent and (ent & 0x3FFFFF) - 0x300000 in reloc_map:
            new = (ent & ~0x3FFFFF) | (reloc_map[(ent & 0x3FFFFF) - 0x300000] & 0x3FFFFF)
            struct.pack_into(">I", img, 0x20000 + i * 4, new)

    used = cur
    desc = b"KS11" + struct.pack(">IIIII", BG0_OFF, bg1_off, hud_off,
                                 len(hud), used)
    img[DESC_OFF:DESC_OFF + len(desc)] = desc
    assert len(img) == CAP

    out = os.path.join(M11, "packed", "s1_combined_scene.img")
    open(out, "wb").write(img)
    open(os.path.join(M11, "packed", "title_bodies.bin"), "wb").write(title_blob)
    open(os.path.join(M11, "packed", "demo_bodies.bin"), "wb").write(demo_blob)
    open(os.path.join(M11, "packed", "m16_bodies.bin"), "wb").write(m16_blob)
    manifest = {
        "image": "packed/s1_combined_scene.img",
        "image_bytes": CAP,
        "image_sha1": hashlib.sha1(img).hexdigest(),
        "union_codes": {"spr": len(spr), "s2": len(s2), "s3": len(s3),
                        "s1_hud": len(s1), "s1_extra_observed": len(extra),
                        "charselect_s2": n_cs["s2"],
                        "charselect_s3": n_cs["s3"],
                        "charselect_obj": n_cs["obj"],
                        "title_s2": n_title["s2"], "title_obj": n_title["obj"],
                        "title_s3": n_title["s3"],
                        "demo_s1": n_demo["s1"], "demo_s2": n_demo["s2"],
                        "demo_obj": n_demo["obj"], "demo_s3": n_demo["s3"], "m16_obj": n_m16},
        "sprite_image_stats": stats,
        "layout": {
            "sprtab": 0, "s3tab": 0x20000, "bodies": 0x28000,
            "bodies_end": stats["tiles_end_before_bg"],
            "bg0_wbg1": BG0_OFF, "bg0_bytes": len(bg0),
            "bg1_wbg1": bg1_off, "bg1_bytes": len(bg1),
            "hud_khud": hud_off, "hud_bytes": len(hud),
            "relocated_bodies": len(spill_bytes),
            "relocated_bytes": sum(len(b) for b in spill_bytes.values()),
            "relocated_at": reloc_off,
            "title_bodies_cart": TITLE_BASE,
            "title_bodies_bytes": len(title_blob),
            "demo_bodies_cart": DEMO_BASE,
            "demo_bodies_bytes": len(demo_blob),
            "m16_bodies_cart": M16_BASE,
            "m16_bodies_bytes": len(m16_blob),
            "descriptor_ks11": DESC_OFF, "used_end": used,
            "spare_bytes": CAP - used,
        },
        "hud_stats": s1stats,
    }
    with open(os.path.join(M11, "packed", "manifest.json"), "w") as f:
        json.dump(manifest, f, indent=1)
    print(json.dumps(manifest, indent=1))


if __name__ == "__main__":
    main()

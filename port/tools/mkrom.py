#!/usr/bin/env python3
"""KotR 32X M12C mkrom — M11A render + M11B HUD/scene + M11C OKI.

Cart layout arbitration (4 MB, no SSF):
  0x000000  MD header + boot (md.bin, < 0x6000)
  0x006000  Z80 player RAM image, 8 KB (MD copies via mirror 0x886000)
  0x008000  SH-2 lo program (sh2.bin -> SDRAM 0x06001000, ends < 0x20000)
  0x020000  BGM spread streams blob, 343,928 B -> 0x073F78
            (M10C had it at 0x300000; moved here because the gfx scene
            image owns 0x300000 and sprtab entries encode that address.
            The sh2/prg gap 0x20000-0x80000 was free; Z80 bank window
            reads it as banks 4-14, MD direct map, sndpack/pack.py.)
  0x080000  arcade program ROM prg.bin, 1 MB
  0x180000  .hot load image (run.o + render.o -> SDRAM 0x06030000)
  0x180000+hot  .rom translated code (cart execution)
  0x2C0000  OKI pack (phrase table + ADPCM + YM SFX, tools/mkoki.py)
  ..0x2FFFFF  0xFF padding
  0x00C000  title tile bodies overflow (M12C, packed/title_bodies.bin;
            sh2.bin must end <= 0x00C000, sprtab/s3tab entries point
            here)
  0x074000  demo tile bodies overflow (M15A, packed/demo_bodies.bin;
            gap after BGM streams end 0x073F78, before prg @0x80000;
            Z80 index banks 4..14 / loop points stay inside the BGM
            blob, so nothing reads this gap as audio)
  0x300000  combined Stage 1 scene.img, 1 MB (sprtab/s3tab, WBG1
            seg0 @+0xC0000, seg1+KHUD via KS11 descriptor @+0xFF000;
            test packet, if any, in the scene spare @+0xFB000)

usage: mkrom.py BUILD_DIR PRG_BIN SCENE_IMG Z80_IMG BGM_BLOB OKI_PACK OUT_32X TITLE_BODIES DEMO_BODIES [TEST_PKT]
Private research only, do not distribute (contains game-derived data).
"""
import hashlib
import struct
import sys

B, PRG, SCENE, Z80IMG, BGM, OKI, OUT, TITLE, DEMO, M16 = sys.argv[1:11]
TEST_PKT = sys.argv[11] if len(sys.argv) > 11 else None
CART_SIZE = 0x400000
BGM_BASE = 0x20000
cart = bytearray(b"\xff" * CART_SIZE)


def put(off, data, lim, what):
    assert len(data) <= lim, "%s too big: 0x%X > 0x%X" % (what, len(data), lim)
    assert off + len(data) <= CART_SIZE, "%s overflows cart" % what
    assert cart[off:off + len(data)] == b"\xff" * len(data), \
        "%s overlaps an earlier region at 0x%06X" % (what, off)
    cart[off:off + len(data)] = data
    print("  0x%06X  %-28s %8d B  (ends 0x%06X)"
          % (off, what, len(data), off + len(data)))


md = open(B + "/md.bin", "rb").read()
sh2 = open(B + "/sh2.bin", "rb").read()
hot = open(B + "/hot.bin", "rb").read()
rom = open(B + "/rom.bin", "rb").read()
prg = open(PRG, "rb").read()
scene = open(SCENE, "rb").read()
z80 = open(Z80IMG, "rb").read()
bgm = open(BGM, "rb").read()
oki = open(OKI, "rb").read()
title = open(TITLE, "rb").read()
demo = open(DEMO, "rb").read()
m16 = open(M16, "rb").read()
assert len(prg) == 0x100000, "prg.bin must be 1 MB, got %d" % len(prg)
assert len(scene) == 0x100000, "scene image must be 1 MB, got %d" % len(scene)
assert scene[0xC0000:0xC0004] == b"WBG1", "scene bg blob magic missing"
assert scene[0xFF000:0xFF004] == b"KS11", "KS11 descriptor missing (combined scene?)"
assert len(z80) == 0x2000, "z80 image must be 8 KB, got %d" % len(z80)
assert 0x8000 + len(sh2) <= BGM_BASE, \
    "sh2.bin ends 0x%X, collides with BGM at 0x%X" % (0x8000 + len(sh2), BGM_BASE)
assert BGM_BASE + len(bgm) <= 0x80000, \
    "bgm ends 0x%X, collides with prg at 0x80000" % (BGM_BASE + len(bgm))
assert 0x8000 + len(sh2) <= 0xA800, \
    "sh2.bin ends 0x%X, collides with m16 bodies at 0xA800" % (0x8000 + len(sh2))
assert 0xA800 + len(m16) <= 0xC000, \
    "m16 bodies end 0x%X, collide with title bodies at 0xC000" % (0xA800 + len(m16))
assert 0xC000 + len(title) <= 0x20000, \
    "title bodies end 0x%X, collide with BGM at 0x20000" % (0xC000 + len(title))
assert 0x20000 + len(bgm) <= 0x74000, \
    "bgm ends 0x%X, collides with demo bodies at 0x74000" % (0x20000 + len(bgm))
assert 0x74000 + len(demo) <= 0x80000, \
    "demo bodies end 0x%X, collide with prg at 0x80000" % (0x74000 + len(demo))
ROM_OFF = 0x180000 + len(hot)
assert ROM_OFF + len(rom) <= 0x2C0000, \
    "rom.bin overruns OKI pack slot: ends 0x%X" % (ROM_OFF + len(rom))
assert 0x2C0000 + len(oki) <= 0x300000, \
    "oki pack overruns scene slot: ends 0x%X" % (0x2C0000 + len(oki))

put(0x000000, md, 0x6000, "md.bin (header+boot)")
put(0x006000, z80, 0x2000, "z80 player image")
put(0x008000, sh2, BGM_BASE - 0x8000, "sh2.bin (lo, ->SDRAM)")
put(0xA800, m16, 0xC000 - 0xA800, "m16 tile bodies (M16D)")
put(0xC000, title, 0x20000 - 0xC000, "title tile bodies (M12C)")
put(BGM_BASE, bgm, 0x74000 - BGM_BASE, "bgm streams (spread, cmd09 alt)")
put(0x74000, demo, 0x80000 - 0x74000, "demo tile bodies (M15A)")
put(0x080000, prg, 0x100000, "prg.bin (arcade program)")
put(0x180000, hot, 0x4000, "hot.bin (run.o+render.o load image)")
put(ROM_OFF, rom, 0x2C0000 - ROM_OFF, "rom.bin (translated code)")
put(0x2C0000, oki, 0x40000, "OKI pack (drums+SFX)")
put(0x300000, scene, 0x100000, "combined scene.img")
if TEST_PKT:
    put(0x3FB000, open(TEST_PKT, "rb").read(), 0x4000,
        "test packet (GFX_TEST_FRAME)")

struct.pack_into(">I", cart, 0x1A4, CART_SIZE - 1)
ck = 0
for i in range(0x200, CART_SIZE, 2):
    ck = (ck + struct.unpack_from(">H", cart, i)[0]) & 0xFFFF
struct.pack_into(">H", cart, 0x18E, ck)

open(OUT, "wb").write(cart)
print("cart %d B (%.2f MB)  checksum 0x%04X  sha1 %s"
      % (len(cart), len(cart) / 1048576, ck, hashlib.sha1(cart).hexdigest()))
print("wrote %s (private research only, do not distribute)" % OUT)

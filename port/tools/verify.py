#!/usr/bin/env python3
"""Structural verification of the M16D ROM (no emulator):
header fields, 32X module block, region placement vs build artifacts,
M10A jump-table fix (vector 30 -> md_vblank), checksum.
usage: verify.py [ROM]   (run from work/m12int)"""
import struct
import sys

rom = open(sys.argv[1] if len(sys.argv) > 1 else "kotr32x_m16d.32x", "rb").read()
B = "build"
fails = []


def chk(name, cond, detail=""):
    print("%-52s %s %s" % (name, "PASS" if cond else "FAIL", detail))
    if not cond:
        fails.append(name)


def u32(o):
    return struct.unpack_from(">I", rom, o)[0]


def u16(o):
    return struct.unpack_from(">H", rom, o)[0]


chk("size == 4 MB", len(rom) == 0x400000, "%d B" % len(rom))
chk("initial SSP", u32(0) == 0x01000000, hex(u32(0)))
chk("vectors -> ICD 0x3F0", all(u32(i * 4) == 0x3F0 for i in range(1, 64)))
chk("console 'SEGA 32X'", rom[0x100:0x108] == b"SEGA 32X", repr(rom[0x100:0x110]))
chk("title M16D", rom[0x120:0x140].startswith(b"KNIGHTS OF THE ROUND 32X M16D"),
    repr(rom[0x120:0x150]))
chk("ROM end field", u32(0x1A4) == len(rom) - 1, hex(u32(0x1A4)))
ck = 0
for i in range(0x200, len(rom), 2):
    ck = (ck + u16(i)) & 0xFFFF
chk("header checksum", u16(0x18E) == ck, "stored 0x%04X calc 0x%04X" % (u16(0x18E), ck))
chk("reset jump -> 0x880800", u16(0x200) == 0x4EF9 and u32(0x202) == 0x880800)
# M10A fix: jump table index 29 (vector 30, level 6) must target md_vblank,
# and index 28 must be a plain md_rte (different target).
md_syms = {}
try:
    for line in open(B + "/md_syms.txt"):
        n, a = line.strip().split("=")
        md_syms[n] = int(a, 16)
except OSError:
    pass
vb = md_syms.get("md_vblank")
t29 = u32(0x200 + 29 * 6 + 2)
t28 = u32(0x200 + 28 * 6 + 2)
chk("jump[29] is jmp", u16(0x200 + 29 * 6) == 0x4EF9, hex(t29))
chk("jump[29] -> md_vblank (vector 30, M10A fix)",
    vb is not None and t29 == vb, "target %06X md_vblank %s" % (t29, hex(vb) if vb else "?"))
chk("jump[28] -> md_rte (not vblank)", t28 != t29, hex(t28))
chk("module name", rom[0x3C0:0x3C8] == b"KOTR32X ", repr(rom[0x3C0:0x3D0]))
chk("SH2 rom offset", u32(0x3D4) == 0x8000, hex(u32(0x3D4)))
chk("SH2 SDRAM dest offset", u32(0x3D8) == 0x1000, hex(u32(0x3D8)))
sh2 = open(B + "/sh2.bin", "rb").read()
chk("SH2 size field", u32(0x3DC) == (len(sh2) + 3) & ~3,
    "field %d sh2.bin %d" % (u32(0x3DC), len(sh2)))
chk("sh2.bin ends before BGM @0x20000", 0x8000 + len(sh2) <= 0x20000,
    "ends 0x%06X" % (0x8000 + len(sh2)))
chk("master start/VBR in SDRAM lo",
    0x06001000 <= u32(0x3E0) < 0x06004000 and u32(0x3E8) == 0x06001000,
    "mstart %08X mvbr %08X" % (u32(0x3E0), u32(0x3E8)))
chk("slave start/VBR", 0x06001000 <= u32(0x3E4) < 0x06004000 and u32(0x3EC) == 0x06001120,
    "sstart %08X svbr %08X" % (u32(0x3E4), u32(0x3EC)))
chk("ICD block 'MARS' strings", b"MARS" in rom[0x3F0:0x800])
md = bytearray(open(B + "/md.bin", "rb").read())
chk("md.bin fits before z80 image @0x6000", len(md) <= 0x6000, "%d B" % len(md))
md[0x18E:0x190] = rom[0x18E:0x190]
md[0x1A4:0x1A8] = rom[0x1A4:0x1A8]
chk("region md.bin @0x000000 (modulo mkrom header fields)",
    rom[:len(md)] == bytes(md), "%d B" % len(md))
ROM_OFF = 0x180000 + len(open(B + "/hot.bin", "rb").read())
for off, name, path in [(0x6000, "z80_player.bin", "sndpack/z80_player.bin"),
                        (0x8000, "sh2.bin", B + "/sh2.bin"),
                        (0x20000, "bgm_streams.bin", "sndpack/bgm_streams.bin"),
                        (0x180000, "hot.bin", B + "/hot.bin"),
                        (ROM_OFF, "rom.bin", B + "/rom.bin"),
                        (0x2C0000, "oki_pack.bin", "oki_pack.bin")]:
    data = open(path, "rb").read()
    chk("region %s @0x%06X byte-identical" % (name, off),
        rom[off:off + len(data)] == data, "%d B" % len(data))
bgm = open("sndpack/bgm_streams.bin", "rb").read()
chk("bgm ends before prg @0x80000", 0x20000 + len(bgm) <= 0x80000,
    "ends 0x%06X" % (0x20000 + len(bgm)))
# Z80 index banks must point into the relocated blob (bank 4..14)
z80 = open("sndpack/z80_player.bin", "rb").read()
banks = [z80[0x0F00 + c * 8] for c in range(0x1F) if c != 0x15]
chk("z80 index banks in 4..14 (BGM @0x20000)", all(4 <= b <= 14 for b in banks),
    "min %d max %d" % (min(banks), max(banks)))
prg = open("../prg.bin", "rb").read()
chk("prg.bin @0x080000 byte-identical", rom[0x80000:0x180000] == prg)
chk("prg reset vectors sane", u32(0x80000) == 0x00FF81D6 and u32(0x80004) == 0x000005FE,
    "ssp %08X pc %08X" % (u32(0x80000), u32(0x80004)))
rombin = open(B + "/rom.bin", "rb").read()
chk("rom.bin ends before OKI pack @0x2C0000", ROM_OFF + len(rombin) <= 0x2C0000,
    "ends 0x%06X" % (ROM_OFF + len(rombin)))
scene = open("packed/s1_combined_scene.img", "rb").read()
chk("combined scene.img @0x300000 byte-identical", rom[0x300000:] == scene,
    "%d B" % len(scene))
chk("WBG1 seg0 blob @0x3C0000", rom[0x3C0000:0x3C0004] == b"WBG1")
chk("KS11 descriptor @0x3FF000", rom[0x3FF000:0x3FF004] == b"KS11")
_bg1 = u32(0x3FF008); _hud = u32(0x3FF00C)
chk("WBG1 seg1 blob via descriptor", rom[0x300000+_bg1:0x300000+_bg1+4] == b"WBG1",
    "off 0x%X" % _bg1)
chk("KHUD pack via descriptor", rom[0x300000+_hud:0x300000+_hud+4] == b"KHUD",
    "off 0x%X" % _hud)
oki = open("oki_pack.bin", "rb").read()
chk("oki pack ends before scene @0x300000", 0x2C0000 + len(oki) <= 0x300000,
    "ends 0x%06X" % (0x2C0000 + len(oki)))
gap = rom[ROM_OFF + len(rombin):0x2C0000]
chk("gap rom..oki padding 0xFF", gap == b"\xff" * len(gap), "%d B gap" % len(gap))
gap3 = rom[0x2C0000 + len(oki):0x300000]
chk("gap oki..scene padding 0xFF", gap3 == b"\xff" * len(gap3), "%d B gap" % len(gap3))
title = open("packed/title_bodies.bin", "rb").read()
chk("region title_bodies.bin @0x00C000 byte-identical",
    rom[0xC000:0xC000 + len(title)] == title, "%d B" % len(title))
chk("title bodies end before BGM @0x20000", 0xC000 + len(title) <= 0x20000,
    "ends 0x%06X" % (0xC000 + len(title)))
_tcodes, _ts3 = [], []
for _line in open("title_codes.txt"):
    _parts = _line.split()
    if len(_parts) > 1 and _parts[0] in ("s2", "obj"):
        _tcodes += [int(t, 16) & 0x7FFF for t in _parts[1:]]
    if len(_parts) > 1 and _parts[0] == "s3":
        _ts3 += [int(t, 16) for t in _parts[1:]]
chk("title s2/obj codes all in sprtab (M12C)",
    all(u32(0x300000 + c * 4) != 0 for c in _tcodes),
    "%d codes" % len(_tcodes))
chk("title s3 codes all in s3tab (M12C)",
    all(u32(0x320000 + c * 4) != 0 for c in _ts3),
    "%d codes" % len(_ts3))
demo = open("packed/demo_bodies.bin", "rb").read()
chk("region demo_bodies.bin @0x074000 byte-identical",
    rom[0x74000:0x74000 + len(demo)] == demo, "%d B" % len(demo))
chk("demo bodies end before prg @0x80000", 0x74000 + len(demo) <= 0x80000,
    "ends 0x%06X" % (0x74000 + len(demo)))
chk("bgm ends before demo bodies @0x74000", 0x20000 + len(bgm) <= 0x74000,
    "ends 0x%06X" % (0x20000 + len(bgm)))
_dcodes, _ds3, _ds1 = [], [], []
for _line in open("demo_codes.txt"):
    _parts = _line.split()
    if len(_parts) > 1 and _parts[0] in ("s2", "obj"):
        _dcodes += [int(t, 16) & 0x7FFF for t in _parts[1:]]
    if len(_parts) > 1 and _parts[0] == "s3":
        _ds3 += [int(t, 16) for t in _parts[1:]]
    if len(_parts) > 1 and _parts[0] == "s1":
        _ds1 += [int(t, 16) for t in _parts[1:]]
# These demo codes are all-transparent tiles: packer leaves sprtab 0
# (blit counts them as miss but draws nothing, as in the arcade).
_blank16 = {0x67B5, 0x0808, 0x16BD, 0x16ED, 0x2000, 0x2010, 0x2020,
            0x2023, 0x202C, 0x202F, 0x2030, 0x2034, 0x2039, 0x216B,
            0x2179, 0x24AB, 0x3DCB, 0x3DD8, 0x3DFB, 0x3E25}
chk("demo s2/obj codes all in sprtab (M15A)",
    all(u32(0x300000 + c * 4) != 0 or c in _blank16 for c in _dcodes),
    "%d codes" % len(_dcodes))
chk("demo s3 codes all in s3tab (M15A)",
    all(u32(0x320000 + c * 4) != 0 for c in _ds3),
    "%d codes" % len(_ds3))
_hud = u32(0x3FF00C)
chk("demo s1 codes all in KHUD index (M15A)",
    all(struct.unpack_from(">h", rom, 0x300000 + _hud + 8 +
                           (c - 0x8000) * 2)[0] >= -1 for c in _ds1),
    "%d codes" % len(_ds1))
gap5 = rom[0x20000 + len(bgm):0x74000]
chk("gap bgm..demo padding 0xFF", gap5 == b"\xff" * len(gap5),
    "%d B gap" % len(gap5))
gap6 = rom[0x74000 + len(demo):0x80000]
chk("gap demo..prg padding 0xFF", gap6 == b"\xff" * len(gap6),
    "%d B gap" % len(gap6))
m16 = open("packed/m16_bodies.bin", "rb").read()
chk("region m16_bodies.bin @0x00A800 byte-identical",
    rom[0xA800:0xA800 + len(m16)] == m16, "%d B" % len(m16))
chk("m16 bodies end before title @0xC000", 0xA800 + len(m16) <= 0xC000,
    "ends 0x%06X" % (0xA800 + len(m16)))
_mcodes = []
for _line in open("m16_codes.txt"):
    _parts = _line.split()
    if len(_parts) > 1 and _parts[0] == "obj":
        _mcodes += [int(t, 16) & 0x7FFF for t in _parts[1:]]
chk("m16 census obj codes all in sprtab (M16D)",
    all(u32(0x300000 + c * 4) != 0 for c in _mcodes),
    "%d codes" % len(_mcodes))
gap2 = rom[0x8000 + len(sh2):0xA800]
chk("gap sh2..m16 padding 0xFF", gap2 == b"\xff" * len(gap2), "%d B gap" % len(gap2))
gap7 = rom[0xA800 + len(m16):0xC000]
chk("gap m16..title padding 0xFF", gap7 == b"\xff" * len(gap7), "%d B gap" % len(gap7))
gap4 = rom[0xC000 + len(title):0x20000]
chk("gap title..bgm padding 0xFF", gap4 == b"\xff" * len(gap4), "%d B gap" % len(gap4))
print("RESULT:", "ALL PASS" if not fails else "FAILURES: %s" % fails)
sys.exit(1 if fails else 0)

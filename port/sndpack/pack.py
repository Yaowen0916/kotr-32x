#!/usr/bin/env python3
"""M10C: pack Z80 player + spread BGM streams for ROM integration.

Private research only, not for distribution. Inputs (unchanged):
  work/m9snd/kotr_bgm6_cmd09alt.bin  (30 drop-echo streams, cmd09 = alt
                                      drop ch6+ch3, reversible per M9B)
  kotr_z80_player_m10.asm            (M8D player, Timer A tick variant)
Outputs (work/m10snd/):
  z80_player.bin   8 KB Z80 RAM image with song index filled in
  bgm_streams.bin  spread streams concatenated, to sit at ROM SND_BASE
  pack_manifest.json

Stream placement: SND_BASE = 0x20000  # M10D: scene.img owns 0x300000; BGM in sh2/prg gap in the 4 MB cart (tail padding in
M9; rom.bin ends 0x2BE0B0). Z80 bank window maps bank N to MD address
N<<15; MAME probe (probe_map.log) shows MD 0x000000-0x3FFFFF reads the
cart directly, so bank = cart_addr >> 15 (96..), window ptr =
0x8000 | (cart_addr & 0x7FFF). Player index bank field is one byte,
which covers cart <= 0x7F8000; SND_BASE is a parameter if the graphics
work later claims the tail (keep it 32 KB aligned, <= 0x380000 so the
blob stays inside 4 MB).
"""
import collections, hashlib, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__))
KOTR = os.path.dirname(os.path.dirname(os.path.dirname(HERE)))  # work/m10int/sndpack
sys.path.insert(0, os.path.join(KOTR, 'work', 'm8snd'))
import m8_spread
import m8_build
sys.path.insert(0, os.path.expanduser('~/workspace/tools/pylibs'))
import z80

SND_BASE = 0x20000  # M10D: scene.img owns 0x300000; BGM in sh2/prg gap
BUNDLE = os.path.join(KOTR, 'work', 'm9snd', 'kotr_bgm6_cmd09alt.bin')

def sha1(b):
    return hashlib.sha1(b).hexdigest()

def bank_ptr(cart_addr):
    return cart_addr >> 15, 0x8000 | (cart_addr & 0x7FFF)

def main():
    bundle = open(BUNDLE, 'rb').read()
    assert bundle[:4] == b'K7BG', bundle[:4]
    ver, count = struct.unpack_from('<HH', bundle, 4)
    entries = []
    for i in range(count):
        e = struct.unpack_from('<BBHIIIIIII', bundle, 8 + 32 * i)
        # cmd, kept_mask, drop_mask, off, len, loop_off, loop_tick, total, 0, 0
        entries.append(e)
    assert count == 30, count

    blob = bytearray()
    index = {}          # cmd -> 8-byte player index entry
    rows = []
    for (cmd, kept, drop, off, ln, loop_off, loop_tick, total, _z1, _z2) in entries:
        raw = bundle[off:off + ln]
        lt = None if loop_off == 0xFFFFFFFF else loop_tick
        ev, tot = m8_spread.parse(raw)
        assert tot == total, (cmd, tot, total)
        nev, ntotal, nlt, st = m8_spread.spread([list(e) for e in ev], tot, lt)
        sdata, sloff = m8_spread.encode(nev, ntotal, nlt)
        sok, ook, ns, no = m8_spread.verify(raw, sdata, lt, nlt)
        assert sok and ook and st['overflow'] == 0 and st['max_load'] <= 56, \
            (hex(cmd), sok, ook, st)
        # cmd09 spread must match the M9B-produced spread stream byte for byte
        if cmd == 0x09:
            m9 = open(os.path.join(KOTR, 'work', 'm9snd',
                                   'cmd09_alt_spread.bin'), 'rb').read()
            assert sdata == m9, 'cmd09 spread differs from M9B artifact'

        start_addr = SND_BASE + len(blob)
        sbank, sptr = bank_ptr(start_addr)
        assert sbank <= 0xFF
        if lt is None:                      # jingle: no loop
            lbank, lptr, flags = sbank, sptr, 0
        else:
            lbank, lptr = bank_ptr(start_addr + sloff)
            flags = 1
        index[cmd] = [sbank, sptr & 0xFF, sptr >> 8,
                      lbank, lptr & 0xFF, lptr >> 8, flags, 0]
        blob += sdata
        rows.append(dict(cmd=f'{cmd:02x}', kept_mask=kept, drop_mask=drop,
                         raw_bytes=ln, spread_bytes=len(sdata),
                         cart_addr=start_addr, start_bank=sbank,
                         start_ptr=sptr, loop_bank=lbank, loop_ptr=lptr,
                         flags=flags, loop_tick=nlt, total_ticks=ntotal,
                         max_load=st['max_load'], overflow=st['overflow'],
                         snapshot_ok=sok, oki_ok=ook, snapshots=ns,
                         oki_events=no, sha1=sha1(sdata)))
        print(f"cmd{cmd:02x} kept={kept:08b} drop={drop:08b} raw={ln} "
              f"spread={len(sdata)} @{start_addr:#08x} bank={sbank} "
              f"ptr={sptr:#06x} loop_bank={lbank} loop_ptr={lptr:#06x} "
              f"maxload={st['max_load']}")

    # cmd 0x15 = silence in the arcade command set: invalid entry -> stop
    assert 0x15 not in index
    index[0x15] = [0, 0x00, 0x80, 0, 0x00, 0x80, 0x80, 0]

    # assemble the M10C player variant (Timer A tick; see asm header)
    code = z80.Asm().assemble(z80.SourceFile(
        os.path.join(HERE, 'kotr_z80_player_m10.asm')))
    code.resolve()
    img = bytearray(0x2000)
    code_end = 0
    segs = sorted(code.encode())
    for (a1, d1), (a2, d2) in zip(segs, segs[1:]):
        assert a1 + len(d1) <= a2, (hex(a1), hex(a2))  # no org overlap
    for addr, data in segs:
        img[addr:addr + len(data)] = data
        code_end = max(code_end, addr + len(data))
    for c in range(256):
        if 0x20 <= c <= 0xCB:
            reg, port = m8_build.code_reg_port(c)
            img[0x0D00 + c] = reg
            img[0x0E00 + c] = port
    for cmd, e in index.items():
        img[0x0F00 + cmd * 8:0x0F00 + cmd * 8 + 8] = bytes(e)
    img = bytes(img)
    assert len(img) == 0x2000
    # sanity: index landed where the player expects it (0x0F00, cmd*8)
    for cmd, e in index.items():
        assert list(img[0x0F00 + cmd * 8:0x0F00 + cmd * 8 + 8]) == e

    assert SND_BASE + len(blob) <= 0x80000, hex(SND_BASE + len(blob))
    open(os.path.join(HERE, 'z80_player.bin'), 'wb').write(img)
    open(os.path.join(HERE, 'bgm_streams.bin'), 'wb').write(bytes(blob))
    manifest = dict(
        snd_base=SND_BASE, bundle=os.path.relpath(BUNDLE, KOTR),
        bundle_sha1=sha1(bundle), songs=len(rows),
        blob_bytes=len(blob), blob_end=SND_BASE + len(blob),
        blob_sha1=sha1(bytes(blob)),
        z80_image_bytes=len(img), z80_image_sha1=sha1(img),
        player_code_end=code_end, rows=rows)
    json.dump(manifest, open(os.path.join(HERE, 'pack_manifest.json'), 'w'),
              indent=1)
    print(f"blob {len(blob)} B @ {SND_BASE:#x}..{SND_BASE + len(blob):#x} "
          f"sha1 {sha1(bytes(blob))}")
    print(f"z80 image {len(img)} B sha1 {sha1(img)} code_end {code_end:#x}")
    print('PACK_OK')

if __name__ == '__main__':
    main()

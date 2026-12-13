#!/usr/bin/env python3
"""M9B: cmd09 alternative drop (keep octave ch5, drop echo ch6 + quiet
bass/harmony pad ch3) stream production from a fresh MAME recording.

Private research only; recording in /tmp/m9snd/rec (deleted after parse),
outputs in work/m9snd/ for only, not for distribution.
Reuses M7 convert/encode (work/m7snd) and M8 spread (work/m8snd) unchanged;
the only change vs M7 is OVERRIDES[0x09] drops [6,5] -> [6,3].
"""
import collections, hashlib, json, os, struct, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__))
KOTR = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(KOTR, 'work', 'm7snd'))
sys.path.insert(0, os.path.join(KOTR, 'work', 'm8snd'))
import m7_lib
m7_lib.REC = '/tmp/m9snd/rec'
from m7_lib import load, notes_of, notes_pitch, channel_tl, find_loop_strict
from m7_build import convert, encode, decode
import m8_spread

CMD = 0x09
DROPS_ALT = [6, 3]        # echo ch6 + ch3 pad; keep octave ch5
DROPS_CUR = [6, 5]        # M7 current: echo ch6 + partial-octave ch5
KEPT_ALT = [c for c in range(8) if c not in DROPS_ALT]   # 0 1 2 4 5 7
KEPT_CUR = [c for c in range(8) if c not in DROPS_CUR]   # 0 1 2 3 4 7

def sha1(b): return hashlib.sha1(b).hexdigest()

def build(ym, oki, kept, seg_end, loop_t):
    events, stats = convert(ym, oki, kept, 0.0, seg_end, loop_t)
    data, loop_off, loop_tick, total_ticks = encode(events, seg_end)
    return data, loop_off, loop_tick, total_ticks, stats

def roundtrip(data, ym, oki, kept, seg_end):
    dec, dec_total = decode(data)
    ko_dec = collections.Counter(val & 7 for tk, reg, val in dec
                                 if reg == 0x28 and val & 0xF0)
    notes = notes_of(ym)
    ko_orig = collections.Counter(c for t, c, _, _ in notes
                                  if 0 <= t < seg_end and c in kept)
    slot_code = [0, 1, 2, 4, 5, 6]
    ko_ok = all(ko_dec[slot_code[i]] == ko_orig[c] for i, c in enumerate(kept))
    oki_trig = sum(1 for t, p, v in oki if 0 <= t < seg_end and p < 0x1000)
    oki_dec = sum(1 for tk, reg, val in dec if 0x1000 <= reg < 0x2000)
    return dict(keyon_ok=ko_ok, keyon_kept=sum(ko_orig.values()),
                keyon_per_ch={str(c): ko_orig[c] for c in kept},
                oki_triggers=oki_trig, oki_ok=(oki_trig == oki_dec),
                dec_total_ticks=dec_total)

def spread_of(data, loop_tick):
    ev, total = m8_spread.parse(data)
    raw_max = max(collections.Counter(t for t, k, a, v in ev if k == 'ym').values())
    nev, ntotal, nlt, st = m8_spread.spread([list(e) for e in ev], total, loop_tick)
    ndata, loff = m8_spread.encode(nev, ntotal, nlt)
    sok, ook, ns, no = m8_spread.verify(data, ndata, loop_tick, nlt)
    return ndata, dict(raw_max_writes_per_tick=raw_max, spread_bytes=len(ndata),
                       loop_offset=loff, loop_tick=nlt, total_ticks=ntotal,
                       stats=st, snapshot_ok=sok, oki_ok=ook,
                       snapshots=ns, oki_events=no)

def main():
    ym, oki = load(CMD)
    # recording logs absolute machine time; injection at t=6.036480 (meta.log)
    # becomes t=0, pre-injection writes are negative-time pre-roll state,
    # matching the sndref convention M7 convert() expects.
    T0 = 6.036480
    ym = [(t - T0, r, v) for t, r, v in ym]
    oki = [(t - T0, p, v) for t, p, v in oki]
    notes = notes_of(ym, t0=0.0)
    loop = find_loop_strict(notes)
    assert loop, 'loop detection failed on MAME recording'
    # Segment boundaries: M7-known intro/period (M8D prescribed bypassing
    # loop detection with these); detection above independently confirms
    # period 64.720s. Detected intro_t differs by boundary note ordering
    # jitter in the 15.30-15.41 cluster, so M7 values keep streams comparable.
    intro_t, period = 15.299, 64.720
    seg_end, loop_t = intro_t + period, intro_t
    print(f"recording: ym={len(ym)} oki_events={len(oki)} notes={len(notes)} "
          f"last_note={notes[-1][0]:.3f}s")
    print(f"loop detected: intro_idx_t={loop['intro_t']:.3f}s period={loop['period_s']:.3f}s "
          f"match={loop['match']:.4f} dt_spread={loop['dt_spread']:.4f}; "
          f"segment uses M7 intro={intro_t:.3f}s period={period:.3f}s")
    # channel diagnostics over intro+2 loops (echo/octave/TL evidence)
    ana_t1 = intro_t + 2 * period
    tl = channel_tl(ym, intro_t, ana_t1)
    ko = collections.Counter(c for t, c, _, _ in notes if intro_t <= t < ana_t1)
    print(f"channel TL (median carrier, loop region): {tl}")
    print(f"keyons per ch (intro+2 loops): {[ko[c] for c in range(8)]}")

    out = {}
    for name, kept, drops in [('alt', KEPT_ALT, DROPS_ALT), ('cur', KEPT_CUR, DROPS_CUR)]:
        data, loop_off, loop_tick, total_ticks, stats = build(ym, oki, kept, seg_end, loop_t)
        rt = roundtrip(data, ym, oki, kept, seg_end)
        assert rt['keyon_ok'] and rt['oki_ok'], (name, rt)
        sdata, sp = spread_of(data, loop_tick)
        assert sp['snapshot_ok'] and sp['oki_ok'] and sp['stats']['overflow'] == 0 \
            and sp['stats']['max_load'] <= 56, (name, sp)
        out[name] = dict(kept=kept, drops=drops, data=data, sdata=sdata,
                         loop_off=loop_off, loop_tick=loop_tick,
                         total_ticks=total_ticks, rt=rt, spread=sp)
        print(f"{name}: kept={kept} drops={drops} raw={len(data)}B zlib={len(zlib.compress(data,9))} "
              f"loop_off={loop_off} loop_tick={loop_tick} total_ticks={total_ticks} "
              f"keyon={rt['keyon_kept']} oki={rt['oki_triggers']} "
              f"spread={len(sdata)}B maxload={sp['stats']['max_load']} "
              f"(raw max {sp['raw_max_writes_per_tick']}) ovf={sp['stats']['overflow']} "
              f"snap_ok={sp['snapshot_ok']} oki_ok={sp['oki_ok']} sha1={sha1(data)}")

    # cross-check: rebuilt current version vs M7 shipped stream
    m7 = open(os.path.join(KOTR, 'work', 'm7snd', 'streams', 'cmd09.bin'), 'rb').read()
    cur = out['cur']['data']
    print(f"M7 cmd09.bin: {len(m7)}B sha1={sha1(m7)}")
    print(f"rebuilt cur : {len(cur)}B sha1={sha1(cur)} identical={cur == m7}")
    if cur != m7:
        d1, t1 = decode(m7); d2, t2 = decode(cur)
        print(f"  decoded events m7={len(d1)} rebuilt={len(d2)} total_ticks {t1} vs {t2}")
        # event multiset ignoring tick (timing origin/rounding differences)
        c1 = collections.Counter((r, v) for _, r, v in d1)
        c2 = collections.Counter((r, v) for _, r, v in d2)
        print(f"  (reg,val) multiset diff: only_m7={sum((c1-c2).values())} "
              f"only_rebuilt={sum((c2-c1).values())}")
        same_tick = sum(1 for a, b in zip(d1, d2) if a == b)
        print(f"  position-wise identical events: {same_tick}/{min(len(d1),len(d2))}")
        dt = [b[0]-a[0] for a, b in zip(d1, d2) if a[1:] == b[1:]]
        if dt:
            print(f"  tick delta (rebuilt-m7) for matched events: "
                  f"min={min(dt)} max={max(dt)} median={sorted(dt)[len(dt)//2]}")

    # write streams
    files = {}
    for name, fn in [('alt', 'cmd09_alt.bin'), ('cur', 'cmd09_cur_rebuilt.bin')]:
        open(os.path.join(HERE, fn), 'wb').write(out[name]['data']); files[fn] = out[name]['data']
    for name, fn in [('alt', 'cmd09_alt_spread.bin'), ('cur', 'cmd09_cur_spread.bin')]:
        open(os.path.join(HERE, fn), 'wb').write(out[name]['sdata']); files[fn] = out[name]['sdata']

    # alternative bundle: K7BG, 29 streams byte-identical to M7 bundle,
    # cmd09 replaced by alt raw stream; index entry masks updated.
    bundle = open(os.path.join(KOTR, 'work', 'm7snd', 'kotr_bgm6.bin'), 'rb').read()
    assert bundle[:4] == b'K7BG'
    ver, count = struct.unpack_from('<HH', bundle, 4)
    entries = []
    for i in range(count):
        e = struct.unpack_from('<BBHIIIIIII', bundle, 8 + 32 * i)
        entries.append(list(e))  # cmd,kept,drop,off,len,loop_off,loop_tick,total,0,0
    streams = {e[0]: bundle[e[3]:e[3]+e[4]] for e in entries}
    alt = out['alt']
    streams[CMD] = alt['data']
    newb = bytearray(b'K7BG' + struct.pack('<HH', ver, count))
    offset = 8 + 32 * count
    for e in entries:
        cmd = e[0]; data = streams[cmd]
        if cmd == CMD:
            e[1] = sum(1 << c for c in KEPT_ALT)
            e[2] = sum(1 << c for c in DROPS_ALT)
            e[5], e[6], e[7] = alt['loop_off'], alt['loop_tick'], alt['total_ticks']
        e[3], e[4] = offset, len(data)
        offset += len(data)
        newb += struct.pack('<BBHIIIIIII', *e)
    for e in entries:
        newb += streams[e[0]]
    open(os.path.join(HERE, 'kotr_bgm6_cmd09alt.bin'), 'wb').write(bytes(newb))
    files['kotr_bgm6_cmd09alt.bin'] = bytes(newb)
    # verify bundle round-trip
    vb = bytes(newb)
    ok29 = True
    for i in range(count):
        e = struct.unpack_from('<BBHIIIIIII', vb, 8 + 32 * i)
        seg = vb[e[3]:e[3]+e[4]]
        if e[0] == CMD:
            assert seg == alt['data'] and e[1] == 0xB7 and e[2] == 0x48, e
        else:
            oe = struct.unpack_from('<BBHIIIIIII', bundle, 8 + 32 * i)
            ok29 &= (seg == bundle[oe[3]:oe[3]+oe[4]])
    print(f"bundle alt: {len(vb)}B sha1={sha1(vb)} (M7 bundle {len(bundle)}B sha1={sha1(bundle)}); "
          f"cmd09 kept_mask=0xB7 drop_mask=0x48; other29_from_m7={ok29}")

    meta = dict(
        recording=dict(ym_writes=len(ym), oki_events=len(oki), notes=len(notes),
                       last_note_s=round(notes[-1][0], 3)),
        loop=dict(detected_intro_idx_s=round(loop['intro_t'], 3),
                  detected_period_s=round(loop['period_s'], 3),
                  segment_intro_s=intro_t, segment_period_s=period,
                  match=round(loop['match'], 4), dt_spread_s=round(loop['dt_spread'], 4),
                  m7_intro_s=15.299, m7_period_s=64.720),
        channel_tl_loop=tl,
        keyons_per_ch_intro_2loops=[ko[c] for c in range(8)],
        versions={n: dict(kept=o['kept'], drops=o['drops'], raw_bytes=len(o['data']),
                          zlib_bytes=len(zlib.compress(o['data'], 9)),
                          loop_offset=o['loop_off'], loop_tick=o['loop_tick'],
                          total_ticks=o['total_ticks'], sha1=sha1(o['data']),
                          roundtrip=o['rt'], spread=o['spread'])
                  for n, o in out.items()},
        m7_cmd09=dict(bytes=len(m7), sha1=sha1(m7),
                      rebuilt_cur_identical=(cur == m7)),
        files={fn: dict(bytes=len(b), sha1=sha1(b)) for fn, b in files.items()},
    )
    json.dump(meta, open(os.path.join(HERE, 'm9_cmd09_alt.json'), 'w'), indent=1)
    print('wrote m9_cmd09_alt.json')

if __name__ == '__main__':
    main()

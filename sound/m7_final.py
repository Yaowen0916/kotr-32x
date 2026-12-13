#!/usr/bin/env python3
"""M7C final: 30 music cmds -> 6ch YM2612 streams (drop echo strategy),
bundle + index + validation. Private research; recordings in /tmp only."""
import collections, csv, json, lzma, os, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m7_lib import *
from m7_build import convert, encode, decode
import m6_convert as m6

OUT = os.path.dirname(os.path.abspath(__file__))
# manual overrides: cmd -> (drops, reason) where algorithm alone is not enough
OVERRIDES = {
    0x09: ([6, 5], 'echo ch6 (loop match .989) + partial-octave ch5; no 2nd pure echo'),
    0x10: ([6, 2], 'echo ch6 + chord fifth ch2 (only 1 echo; 4-voice pad)'),
    0x16: ([7, 1], 'echo ch7 + chord fifth ch1 (only 1 echo)'),
    0x19: ([6, 2], 'ch6 silent retrigger (TL87) + ch2 silent; 6 audible kept incl echoes'),
    0x1e: ([6, 4], 'echo ch6 + unison ch4 (9-note jingle)'),
    0x0f: ([6, 7], 'echo ch7 of ch0 + arp echo ch6 (TL30 quieter than ch2 TL27; '
                    '3-note arp pattern makes direction pitch-ambiguous)'),
}

def propose_drops(notes_p, tl):
    cand = []
    for dst in range(8):
        n_dst = sum(1 for _, c, _ in notes_p if c == dst)
        if n_dst == 0:
            cand.append(dict(ch=dst, kind='silent', score=2.0, src=None, n=0, tl=99)); continue
        best = None
        for src in range(8):
            if src == dst: continue
            r = seq_relation_p(notes_p, src, dst)
            if r['score'] < 0.6: continue
            dt, dk, mf = r['dt_med'], r['semi_diff'], r['match_frac']
            if dk == 0 and dt >= 0.05: kind, score = 'echo', mf
            elif dk == 0 and abs(dt) < 0.03: kind, score = 'unison', mf * 0.98
            elif abs(dk) == 12 and abs(dt) < 0.03: kind, score = 'octave', mf * 0.95
            elif dt >= 0.05: kind, score = 'echo-shift', mf * 0.92
            elif dt <= -0.05: kind, score = 'source', 0.0  # never drop the source
            else: kind, score = 'partial', mf * 0.8
            if kind in ('unison', 'octave') and tl[dst] is not None and tl[src] is not None \
               and tl[dst] < tl[src]:
                score *= 0.85
            c = dict(ch=dst, kind=kind, score=round(score, 3), src=src, match=mf,
                     semi=dk, dt=dt, n=n_dst, tl=tl[dst])
            if best is None or c['score'] > best['score']: best = c
        if best: cand.append(best)
    # drop quieter first among equal redundancy: sort by score, then TL desc
    cand.sort(key=lambda c: (-c['score'], -(c['tl'] or 0)))
    drops = []
    for c in cand:
        if len(drops) >= 2: break
        if c['src'] is not None and c['src'] in [d['ch'] for d in drops]: continue
        if any(d['src'] == c['ch'] for d in drops): continue
        drops.append(c)
    return cand, drops

rows = []; streams = {}
for cmd in CMDS:
    ym, oki = load(cmd)
    notes = notes_of(ym)
    loop = find_loop_strict(notes)
    if cmd == 0x19: loop = None  # jingle + silent retrigger
    if loop:
        intro_t, period = loop['intro_t'], loop['period_s']
        seg_start, seg_end, loop_t = 0.0, intro_t + period, intro_t
        kind = 'intro+loop' if intro_t > 2.0 else 'loop'
        ana_t0, ana_t1 = intro_t, intro_t + 2 * period
    else:
        # short/jingle: end = last keyoff (audible channels) + 0.3s tail
        last_note = max(t for t, c, _, _ in notes if cmd != 0x19 or c not in (2, 6))
        koff = [t for t, r, v in ym if r == 8 and not v & 0x78
                and 0 < t < last_note + 2.0]
        seg_start, seg_end, loop_t = 0.0, max(koff) + 0.3, None
        kind = 'jingle'
        ana_t0, ana_t1 = 0.0, seg_end
    notes_p = notes_pitch(ym, ana_t0, ana_t1)
    tl = channel_tl(ym, ana_t0, ana_t1)
    cand, drops = propose_drops(notes_p, tl)
    drop_ch = [d['ch'] for d in drops]
    reason = ''
    if cmd in OVERRIDES:
        drop_ch, reason = OVERRIDES[cmd]
    assert len(drop_ch) == 2, (hex(cmd), drop_ch, cand)
    kept = [c for c in range(8) if c not in drop_ch]
    events, stats = convert(ym, oki, kept, seg_start, seg_end, loop_t)
    data, loop_off, loop_tick, total_ticks = encode(events, seg_end - seg_start)
    streams[cmd] = data
    # validation: decode round-trip keyon counts per slot
    dec, dec_total = decode(data)
    assert dec_total == total_ticks
    ko_dec = collections.Counter()
    for tk, reg, val in dec:
        if reg == 0x28 and val & 0xF0:
            ko_dec[val & 7] += 1
    # original keyons in segment for kept channels
    ko_orig = collections.Counter(c for t, c, _, _ in notes
                                  if seg_start <= t < seg_end and c in kept)
    slot_code = [0, 1, 2, 4, 5, 6]
    ko_ok = all(ko_dec[slot_code[i]] == ko_orig[c] for i, c in enumerate(kept))
    oki_trig = sum(1 for t, p, v in oki if seg_start <= t < seg_end and p < 0x1000)
    oki_dec = sum(1 for tk, reg, val in dec if 0x1000 <= reg < 0x2000)
    row = dict(cmd=f'{cmd:02x}', kind=kind,
               intro_s=round(intro_t, 3) if loop else 0,
               period_s=round(period, 3) if loop else '',
               duration_s=round(seg_end - seg_start, 3),
               loop_match=round(loop['match'], 4) if loop else '',
               drops=' '.join(str(d) for d in sorted(drop_ch)),
               drop_detail='; '.join(
                   f"ch{d['ch']} {d['kind']} of ch{d['src']} match={d.get('match')} dt={d.get('dt')}"
                   if d['kind'] != 'silent' else f"ch{d['ch']} silent"
                   for d in drops) if cmd not in OVERRIDES else reason,
               kept=' '.join(str(c) for c in kept),
               raw=len(data), zlib=len(zlib.compress(data, 9)),
               lzma=len(lzma.compress(data, preset=9)),
               loop_offset=loop_off if loop_off is not None else '',
               loop_tick=loop_tick if loop_tick is not None else '',
               total_ticks=total_ticks,
               keyon_kept=sum(ko_orig.values()),
               keyon_dropped=sum(1 for t, c, _, _ in notes
                                 if seg_start <= t < seg_end and c in drop_ch),
               keyon_roundtrip_ok=ko_ok,
               oki_triggers=oki_trig, oki_roundtrip_ok=(oki_trig == oki_dec))
    rows.append(row)
    print(row)

# bundle: header + index + streams
os.makedirs(os.path.join(OUT, 'streams'), exist_ok=True)
for cmd, data in streams.items():
    open(os.path.join(OUT, 'streams', f'cmd{cmd:02x}.bin'), 'wb').write(data)
index = []
offset = 8 + 32 * len(rows)
bundle = bytearray(b'K7BG' + struct.pack('<HH', 1, len(rows)))
for row in rows:
    cmd = int(row['cmd'], 16); data = streams[cmd]
    kept_mask = sum(1 << int(c) for c in row['kept'].split())
    drop_mask = sum(1 << int(c) for c in row['drops'].split())
    index.append(struct.pack('<BBHIIIIIII', cmd, kept_mask, drop_mask,
                             offset, len(data),
                             row['loop_offset'] if row['loop_offset'] != '' else 0xFFFFFFFF,
                             row['loop_tick'] if row['loop_tick'] != '' else 0,
                             row['total_ticks'], 0, 0))
    offset += len(data)
for e in index: bundle += e
for row in rows: bundle += streams[int(row['cmd'], 16)]
open(os.path.join(OUT, 'kotr_bgm6.bin'), 'wb').write(bytes(bundle))

with open(os.path.join(OUT, 'm7_streams.csv'), 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); w.writerows(rows)
summary = dict(
    songs=len(rows),
    raw_total=sum(r['raw'] for r in rows),
    zlib_per_song_total=sum(r['zlib'] for r in rows),
    lzma_per_song_total=sum(r['lzma'] for r in rows),
    bundle_raw=len(bundle),
    bundle_zlib=len(zlib.compress(bytes(bundle), 9)),
    bundle_lzma=len(lzma.compress(bytes(bundle), preset=9)),
    all_keyon_ok=all(r['keyon_roundtrip_ok'] for r in rows),
    all_oki_ok=all(r['oki_roundtrip_ok'] for r in rows))
json.dump(dict(summary=summary, rows=rows),
          open(os.path.join(OUT, 'm7_streams.json'), 'w'), indent=1)
print('SUMMARY', summary)

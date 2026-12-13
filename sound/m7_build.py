#!/usr/bin/env python3
"""M7C: convert YM2151 recordings -> 6ch YM2612 streams (drop echo pair),
encode to K7 stream format, bundle + index. Non-commercial research; see LICENSE.

Stream format v1 (tick = 4.005ms, DW fmsfx tick):
  0x00            END (jump to loop_offset if looping, else stop)
  0x01-0x1C       wait n ticks
  0x1D pp vv      OKI trigger phrase pp, chan/vol byte vv
  0x1E mm         OKI stop mask mm
  0x1F            reserved
  0x20-0xC7       YM2612 write: code=0x20+slot*28+rtype, next byte=value
                  slot 0-5 (port=slot//3, lc=slot%3);
                  rtype bases: 30 34 38 3C 40..8C (op regs), A0 A4 B0 B4 (+lc)
  0xC8/ C9/ CA/ CB  global regs 0x22 LFO / 0x27 mode / 0x28 keyon / 0x2B DAC
  0xCC-0xFF       reserved (fade/tempo future)
Loop point is in the bundle index (byte offset + tick); a full timbre+pitch
flush is emitted at stream start and at the loop point so the loop is
self-contained regardless of preceding state.
"""
import collections, json, lzma, os, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from m7_lib import *
import m6_convert as m6

RTYPE_BASES = [0x30+4*i for i in range(24)] + [0xA0, 0xA4, 0xB0, 0xB4]
GLOBAL_CODE = {0x22: 0xC8, 0x27: 0xC9, 0x28: 0xCA, 0x2B: 0xCB}

def reg_code(reg):
    """OPN reg (port in bit8) -> stream code byte."""
    if reg in GLOBAL_CODE: return GLOBAL_CODE[reg]
    port = (reg >> 8) & 1; addr = reg & 0xFF; lc = addr % 4
    assert lc < 3, hex(reg)
    base = addr - lc
    slot = port * 3 + lc
    return 0x20 + slot * 28 + RTYPE_BASES.index(base)

def code_reg(code):
    if code in GLOBAL_CODE.values():
        return [k for k, v in GLOBAL_CODE.items() if v == code][0]
    slot, rtype = divmod(code - 0x20, 28)
    return ((slot // 3) << 8) | (RTYPE_BASES[rtype] + slot % 3)

def flush_events(lchs, slot_of, t):
    out = [(t, 0x22, 0x0B), (t, 0x27, 0x00), (t, 0x2B, 0x00)]
    for c, s in sorted(slot_of.items(), key=lambda kv: kv[1]):
        B, muls = lchs[c].dt2_approx()
        for base in sorted(k for k in lchs[c].regs if isinstance(k, int)):
            if base in (0x28, 0x30): continue
            v = lchs[c].regs[base]
            if 0x40 <= base < 0x60:
                k = (base - 0x40) >> 3; v = (v & 0x70) | muls[k]
            out += [(t, reg, val) for reg, val in m6.convert_reg(lchs[c], base + c, v, s)]
        out += [(t, reg, val) for reg, val in
                m6.pitch_regs(lchs[c].pitch_number() + B, s)]
    return out

def convert(ym, oki, kept, seg_start, seg_end, loop_t=None):
    """YM2151 events -> YM2612 events [(t_rel, reg, val)]; reg>=0x1000 OKI.
    Special marker (t_rel, 'LOOP', None) at loop point (before flush)."""
    slot_of = {c: i for i, c in enumerate(kept)}
    lchs = [m6.LogicalCh(c) for c in range(8)]
    out = []; stats = collections.Counter(); active = {}; kc_seen = set()
    # pre-roll state tracking
    for t, r, v in ym:
        if t >= seg_start: break
        if r >= 0x20:
            lchs[r & 7].regs[r & 0xF8] = v
            if (r & 0xF8) == 0x28: kc_seen.add(r & 7)
        elif r == 8:
            if v & 0x78: active[v & 7] = (v >> 3) & 15
            else: active.pop(v & 7, None)
    out += flush_events(lchs, slot_of, 0.0)
    loop_done = loop_t is None
    for t, r, v in ym:
        if t < seg_start: continue
        if t >= seg_end: break
        if not loop_done and t >= loop_t:
            out.append((loop_t - seg_start, 'LOOP', None))
            out += flush_events(lchs, slot_of, loop_t - seg_start)
            loop_done = True
        tr = t - seg_start
        if r < 0x20:
            if r != 0x08: continue
            c = v & 7; opmask = (v >> 3) & 15
            if opmask and c not in kc_seen:
                stats['init_keyon_skipped'] += 1; continue
            if opmask:
                stats['keyon_total'] += 1; stats[f'keyon_ch{c}'] += 1
                if c in slot_of:
                    B, _ = lchs[c].dt2_approx()
                    out += [(tr, reg, val) for reg, val in
                            m6.pitch_regs(lchs[c].pitch_number() + B, slot_of[c])]
                    out.append((tr, 0x28, m6.keyon_val(opmask, slot_of[c])))
                    stats['keyon_played'] += 1; stats[f'played_ch{c}'] += 1
                active[c] = opmask
            else:
                if c in slot_of:
                    out.append((tr, 0x28, m6.keyon_val(0, slot_of[c])))
                active.pop(c, None)
            continue
        c = r & 7; base = r & 0xF8
        if base == 0x28: kc_seen.add(c)
        if lchs[c].regs.get(base) == v:
            stats['redundant'] += 1; continue
        lchs[c].regs[base] = v
        if c not in slot_of: continue
        s = slot_of[c]
        if base in (0x28, 0x30):
            if c in active:
                B, _ = lchs[c].dt2_approx()
                out += [(tr, reg, val) for reg, val in
                        m6.pitch_regs(lchs[c].pitch_number() + B, s)]
            continue
        if 0x40 <= base < 0x60 or 0xC0 <= base < 0xE0:
            B, muls = lchs[c].dt2_approx()
            for k in range(4):
                mv = (lchs[c].regs.get(0x40 + 8 * k, 0) & 0x70) | muls[k]
                out.append((tr, (0x100 if s >= 3 else 0) + 0x30 + k * 4 + (s % 3), mv))
            if 0xC0 <= base < 0xE0:
                out += [(tr, reg, val) for reg, val in m6.convert_reg(lchs[c], r, v, s)]
            continue
        out += [(tr, reg, val) for reg, val in m6.convert_reg(lchs[c], r, v, s)]
    if not loop_done:
        out.append((loop_t - seg_start, 'LOOP', None))
        out += flush_events(lchs, slot_of, loop_t - seg_start)
    for t, phrase, vol in oki:
        if seg_start <= t < seg_end:
            out.append((t - seg_start,
                        0x2000 + (phrase - 0x1000) if phrase >= 0x1000 else 0x1000 + phrase,
                        vol))
    # stable sort by time; LOOP marker before flush/events at same t
    out.sort(key=lambda e: (e[0], 0 if e[1] == 'LOOP' else 1))
    return out, stats

def encode(events, duration_s):
    """Events -> (stream bytes, loop_offset or None, loop_tick, total_ticks)."""
    enc = bytearray(); prev_tick = 0; last = {}
    loop_offset = None; loop_tick = None
    def wait_to(tk):
        nonlocal prev_tick
        w = tk - prev_tick
        while w > 0:
            k = min(w, 0x1C); enc.append(k); w -= k
        prev_tick = max(prev_tick, tk)
    for t, reg, val in events:
        tk = int(round(t / m6.TICK))
        if reg == 'LOOP':
            wait_to(tk)
            loop_offset = len(enc); loop_tick = tk; last = {}
            continue
        wait_to(tk)
        if reg >= 0x2000:
            enc += bytes([0x1E, reg - 0x2000]); continue
        if reg >= 0x1000:
            enc += bytes([0x1D, reg - 0x1000, val & 0xFF]); continue
        code = reg_code(reg)
        if code != 0xCA and last.get(code) == val:
            continue
        last[code] = val
        enc += bytes([code, val & 0xFF])
    total_ticks = int(round(duration_s / m6.TICK))
    wait_to(total_ticks)
    enc.append(0x00)
    return bytes(enc), loop_offset, loop_tick, total_ticks

def decode(data):
    """Stream -> (events [(tick,reg,val)], loop_offset, total_ticks)."""
    ev = []; tk = 0; i = 0; total = None
    while i < len(data):
        b = data[i]; i += 1
        if b == 0x00:
            total = tk; break
        elif b <= 0x1C:
            tk += b
        elif b == 0x1D:
            ev.append((tk, 0x1000 + data[i], data[i + 1])); i += 2
        elif b == 0x1E:
            ev.append((tk, 0x2000 + data[i], 0)); i += 1
        elif 0x20 <= b <= 0xCB:
            ev.append((tk, code_reg(b), data[i])); i += 1
        else:
            raise ValueError(f'bad opcode {b:#x} at {i-1}')
    return ev, total

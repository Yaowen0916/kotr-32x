#!/usr/bin/env python3
"""KotR 32X M11C OKI pack builder (non-commercial research; see LICENSE).

Pack layout = the arcade OKI ROM image verbatim up to the last phrase
(phrase table 128x8 B at +0, ADPCM data 0x400..0x3A916, M7C measured),
plus 9 appended phrases 79-87: the YM2151-synthesised SFX cmds
0x44/48/56/57/59/63/67/68/69 rendered offline with sndref (CPS1 Z80
driver + ymfm, DynastyWars dw/ref) at the OKI rate 7576 Hz and
MSM6295-ADPCM-encoded, so the SH-2 PWM mixer plays every SFX through
one path (no YM voice borrowing). Their table entries (bytes 6 = 1)
mark force-steal. Gain: sndref mixes OKI as sig*vol/2*0.9 and YM at
0.35; encoding sig = wav/14.4 makes a vol-0 playback reproduce the
reference level exactly.

usage: SNDREF=/path/sndref mkoki.py KNIGHTS_ZIP OUT_BIN
  (sndref needs ROMDIR with z80.bin/oki.bin; extracted here to /tmp)
"""
import os
import struct
import subprocess
import sys
import tempfile
import wave
import zipfile

YM_CMDS = [0x44, 0x48, 0x56, 0x57, 0x59, 0x63, 0x67, 0x68, 0x69]
STEPS = [16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66,
         73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253,
         279, 307, 337, 371, 408, 449, 494, 544, 598, 658, 724, 796, 876,
         963, 1060, 1166, 1282, 1411, 1552]
IDXADJ = [-1, -1, -1, -1, 2, 4, 6, 8]
OKI_END = 0x3A917          # last phrase end (inclusive) + 1, M7C


def adpcm_encode(samples):
    """Greedy MSM6295 encode; returns nibble-packed bytes."""
    sig = step = 0
    nib = []
    for target in samples:
        best, best_err = 0, None
        for code in range(16):
            diff = ((2 * (code & 7) + 1) * STEPS[step]) // 8
            if code & 8:
                diff = -diff
            cand = max(-2048, min(2047, sig + diff))
            err = abs(cand - target)
            if best_err is None or err < best_err:
                best, best_err, best_sig = code, err, cand
        nib.append(best)
        sig = best_sig
        step = max(0, min(48, step + IDXADJ[best & 7]))
    if len(nib) & 1:
        nib.append(0)
    return bytes((nib[i] << 4) | nib[i + 1] for i in range(0, len(nib), 2))


def main():
    zpath, out = sys.argv[1], sys.argv[2]
    sndref = os.environ.get("SNDREF", "/tmp/m11ref/sndref")
    z = zipfile.ZipFile(zpath)
    oki = z.read("kr_18.11c") + z.read("kr_19.12c")
    assert len(oki) == 0x40000
    pack = bytearray(oki[:OKI_END])
    # sanity: phrase 1..78 entries are sane and contiguous (M7C)
    for ph in range(1, 79):
        e = pack[ph * 8:ph * 8 + 8]
        s = ((e[0] << 16) | (e[1] << 8) | e[2]) & 0x3FFFF
        t = ((e[3] << 16) | (e[4] << 8) | e[5]) & 0x3FFFF
        assert 0x400 <= s < t < OKI_END, (ph, s, t)
    with tempfile.TemporaryDirectory() as td:
        romdir = os.path.join(td, "rom")
        os.mkdir(romdir)
        open(os.path.join(romdir, "z80.bin"), "wb").write(z.read("kr_09.11a"))
        open(os.path.join(romdir, "oki.bin"), "wb").write(oki)
        env = dict(os.environ, ROMDIR=romdir, RATE="7576")
        for i, cmd in enumerate(YM_CMDS):
            wav = os.path.join(td, "s.wav")
            subprocess.run([sndref, "%x" % cmd, "2.5", wav],
                           env=env, check=True, capture_output=True)
            w = wave.open(wav)
            n = w.getnframes()
            raw = struct.unpack("<%dh" % (n * 2), w.readframes(n))
            mono = [raw[j] / 14.4 for j in range(0, len(raw), 2)]
            # trim trailing near-silence, keep 30 ms tail
            last = max((j for j, v in enumerate(mono) if abs(v) > 12),
                       default=0)
            mono = mono[:last + 228]
            data = adpcm_encode([max(-2048, min(2047, round(v)))
                                 for v in mono])
            start = len(pack)
            pack += data
            end = len(pack) - 1
            ph = 79 + i
            pack[ph * 8:ph * 8 + 8] = bytes([
                (start >> 16) & 3, (start >> 8) & 0xFF, start & 0xFF,
                (end >> 16) & 3, (end >> 8) & 0xFF, end & 0xFF, 1, 0])
            print("cmd %02X -> phrase %d: %d samples, %d B @0x%X"
                  % (cmd, ph, len(mono), len(data), start))
    assert len(pack) < 0x40000, hex(len(pack))
    open(out, "wb").write(pack)
    print("oki_pack %d B (0x%X) -> %s" % (len(pack), len(pack), out))


if __name__ == "__main__":
    main()

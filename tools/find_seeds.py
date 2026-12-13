#!/usr/bin/env python3
"""Find undiscovered function entries in a translated program.
Reads the instruction PCs from a generated C file, finds every PC that
immediately follows an unconditional end (bra/jmp/rts/rte), and keeps the
ones that linear-disassemble into a clean run (>=4 insns) ending in a
ret/jmp/bra.  Those are almost certainly real function entries the static
discovery missed (entered via jump tables / computed jumps / the A4
trampoline idiom).  Prints the seed PCs, one hex address per line.
usage: find_seeds.py PRG_BIN GEN_C [MINLEN]"""
import sys, re
sys.path.insert(0, 'tools')
import m68k

def bad(t):
    """True if the disassembly uses a 68020+-only form: kotr is a 68000 game,
    so such an instruction proves the bytes are data, not code."""
    m0 = t.split()[0].split('.')[0]
    if m0 == 'pmove': return True
    if '[' in t: return True                        # memory-indirect
    if m0 in ('btst', 'bset', 'bclr', 'bchg'):
        ops = t.split(None, 1)[1] if ' ' in t else ''
        parts = [p.strip() for p in ops.split(',')]
        if len(parts) == 2 and parts[1].startswith('#'): return True   # immediate tested operand
    if re.search(r'\([DA][0-7]\.[wl]\*[1248]\)', t): return True   # index-only scaled
    if re.search(r'\(\$[0-9a-f]+,[DA][0-7]\.[wl]\)', t): return True  # absolute+index
    return False

prg = open(sys.argv[1], 'rb').read()
img = m68k.Image(prg)
txt = open(sys.argv[2]).read()
pcs = sorted({int(m.group(1), 16) for m in re.finditer(r'/\* ([0-9A-F]{6}) ', txt)})
pset = set(pcs)
minlen = int(sys.argv[3]) if len(sys.argv) > 3 else 4
cands = set()
for pc in pcs:
    n, t = img.dasm(pc)
    if t.split()[0].split('.')[0] in ('bra', 'jmp', 'rts', 'rte'):
        nx = pc + n
        if nx not in pset and 0x100 <= nx < 0x100000:
            cands.add(nx)
good = []
for sd in sorted(cands):
    pc = sd; cnt = 0; ok = True
    for _ in range(64):
        if pc in pset: break
        n, t = img.dasm(pc)
        if t.startswith('dc.') or 'ILLEGAL' in t.upper() or bad(t):
            ok = False; break
        cnt += 1
        m0 = t.split()[0].split('.')[0]
        pc += n
        if m0 in ('bra', 'jmp', 'rts', 'rte'): break
    else:
        ok = False
    if ok and cnt >= minlen:
        good.append(sd)
for sd in good:
    print('%x' % sd)
sys.stderr.write('candidates %d, clean functions %d\n' % (len(cands), len(good)))

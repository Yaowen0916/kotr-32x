#!/usr/bin/env python3
"""Compare harness first-visit PC order vs MAME exec sets (attract / merged M4)."""
import sys
harness = [int(l.split()[0], 16) for l in open(sys.argv[1]) if l.strip()]
for path in sys.argv[2:]:
    ref = {int(l.split()[0], 16) for l in open(path) if l.strip()}
    inside = [p for p in harness if p in ref]
    outside = [p for p in harness if p not in ref]
    print(f"{path}: ref={len(ref)} harness_unique={len(harness)} "
          f"inside={len(inside)} ({100*len(inside)/max(1,len(harness)):.2f}%) outside={len(outside)}")
    print("  first outside in execution order:", " ".join(f"{p:06X}" for p in outside[:20]))
    # first divergence ignoring the reset insn 0x5FE (absent from MAME traces:
    # trace starts at 0x606, the reset move.b itself was not recorded)
    div = [p for p in outside if p != 0x5FE]
    if div:
        i = harness.index(div[0])
        print(f"  first divergence (excl 0005FE): {div[0]:06X} at first-visit index {i}, "
              f"context: " + " ".join(f"{p:06X}" for p in harness[max(0,i-5):i+6]))

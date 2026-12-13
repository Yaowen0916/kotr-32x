#!/usr/bin/env python3
"""M13A flicker analysis: per-frame CSV + consecutive snapshots.
Usage: analyze_m13a.py base.csv snap_base m13a.csv snap_m13a
Sprite presence proxy: frame colour count > 60 (MD plane palette
ceiling 4x15) means the FB sprite/HUD layer is on screen."""
import csv, collections, os, sys
from PIL import Image

def load(path):
    rows = list(csv.DictReader(open(path)))
    for r in rows:
        for k in r:
            r[k] = int(r[k])
    return rows

def report(name, csv_path, snap_dir):
    rows = load(csv_path)
    win = [r for r in rows if 2000 <= r['frame'] <= 2399]
    chg = [r['frame'] for i, r in enumerate(win)
           if i and r['displayed'] != win[i-1]['displayed']]
    iv = collections.Counter(b-a for a, b in zip(chg, chg[1:]))
    camchg = sum(1 for i in range(1, len(win))
                 if win[i]['cam2x_md'] != win[i-1]['cam2x_md'])
    frozen = sum(1 for i in range(1, len(win))
                 if win[i]['displayed'] == win[i-1]['displayed']
                 and win[i]['cam2x_md'] != win[i-1]['cam2x_md'])
    print(f"== {name} window 2000-2399")
    print(f"render fps {(win[-1]['render']-win[0]['render'])/400*60:.1f} "
          f"displayed changes {len(chg)} intervals {dict(sorted(iv.items()))}")
    print(f"cam2x_md changes {camchg}/399, bg-moved-while-sprite-frozen {frozen}")
    print(f"cram_late {win[0]['cram_late']}->{win[-1]['cram_late']} "
          f"defer {win[0]['defer']}->{win[-1]['defer']} "
          f"cram_used {min(r['cram_used'] for r in win)}.."
          f"{max(r['cram_used'] for r in win)} "
          f"obj {min(r['obj'] for r in win)}..{max(r['obj'] for r in win)}")
    if 'cram_reset' in win[0]:
        print(f"cram_reset {win[0]['cram_reset']}->{win[-1]['cram_reset']} "
              f"cram_slave {win[0]['cram_slave']}->{win[-1]['cram_slave']} "
              f"cam_hold {win[0]['cam_hold']}->{win[-1]['cam_hold']} "
              f"flip_wait_fs {win[0]['flip_wait_fs']}->{win[-1]['flip_wait_fs']}")
    for a, b in [(1800, 2100), (2100, 2400), (2400, 2700)]:
        w = [r for r in rows if a <= r['frame'] < b]
        if w:
            print(f"  {a}-{b} render fps "
                  f"{(w[-1]['render']-w[0]['render'])/(b-a)*60:.1f}")
    d = os.path.join(snap_dir, '32x')
    if os.path.isdir(d):
        cols = []
        for f in sorted(os.listdir(d)):
            im = Image.open(os.path.join(d, f)).convert('RGB')
            cols.append(len(im.getcolors(1 << 24)))
        present = sum(c > 60 for c in cols)
        print(f"snapshots {len(cols)} colours {min(cols)}..{max(cols)} "
              f"sprite-layer present {present}/{len(cols)} "
              f"({present/len(cols)*100:.1f}%)")

for i in range(0, len(sys.argv) - 1, 2):
    report(sys.argv[i+1], sys.argv[i+1], sys.argv[i+2])

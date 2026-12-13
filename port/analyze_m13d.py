import csv, collections, os, sys
from PIL import Image
csv_path, snap_dir, w0, w1 = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
rows=[{k:int(v) for k,v in r.items()} for r in csv.DictReader(open(csv_path))]
win=[r for r in rows if w0<=r['frame']<=w1]
print(f"window {w0}-{w1} rows={len(win)}")
chg=[r['frame'] for i,r in enumerate(win) if i and r['displayed']!=win[i-1]['displayed']]
iv=collections.Counter(b-a for a,b in zip(chg,chg[1:]))
camchg=sum(1 for i in range(1,len(win)) if win[i]['cam2x_md']!=win[i-1]['cam2x_md'])
frozen=sum(1 for i in range(1,len(win)) if win[i]['displayed']==win[i-1]['displayed'] and win[i]['cam2x_md']!=win[i-1]['cam2x_md'])
print(f"render fps {(win[-1]['render']-win[0]['render'])/(w1-w0)*60:.1f} displayed changes {len(chg)} intervals {dict(sorted(iv.items()))}")
print(f"cam2x_md changes {camchg}, bg-moved-while-sprite-frozen {frozen}")
for k in ['cram_late','defer','cram_reset','cram_slave','cam_hold','flip_wait_fs','logic_missed','dbg_bad','gfx_bad']:
    print(k, win[0][k],'->',win[-1][k])
print('obj',min(r['obj'] for r in win),'..',max(r['obj'] for r in win),'cram_used',min(r['cram_used'] for r in win),'..',max(r['cram_used'] for r in win))
d=os.path.join(snap_dir,'32x')
if os.path.isdir(d):
    cols=[]
    for f in sorted(os.listdir(d)):
        cols.append(len(Image.open(os.path.join(d,f)).convert('RGB').getcolors(1<<24)))
    print(f"snapshots {len(cols)} colours {min(cols)}..{max(cols)} present>60 {sum(c>60 for c in cols)}/{len(cols)}")

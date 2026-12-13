#!/usr/bin/env python3
"""M12D log/screenshot analysis. Non-commercial research; see LICENSE.
usage: analyze_m12d.py LOG [SNAPDIR]   -- counter summary + render rates
       analyze_m12d.py --boot LOG SNAPDIR -- per-frame boot/title stats
Counters in probe logs are hex (except MD/Z80/bg sections)."""
import re, sys, os
from PIL import Image

def parse_log(path):
    rows = {}
    events = []
    for line in open(path):
        m = re.match(r"frame (\d+) (.*)", line)
        if m:
            d = {"frame": int(m.group(1))}
            for k, v in re.findall(r"(\w+)=([0-9A-Fa-f]+)", m.group(2).split("|")[0]):
                d[k] = int(v, 16)
            for k, v in re.findall(r"(stage)=([0-9A-Fa-f]+)", m.group(2)):
                d[k] = int(v, 16)
            md = re.search(r"\| MD (.*?) \|", line)
            if md:
                for k, v in re.findall(r"(\w+)=(\d+)", md.group(1)):
                    d["md_" + k] = int(v)
            bg = re.search(r"switches=(\d+) pool=(\d+) poolmin=(\d+).*?bgovf=(\d+)", line)
            if bg:
                d["switches"], d["pool"], d["poolmin"], d["bgovf"] = map(int, bg.groups())
            rows[d["frame"]] = d
        elif "SEG1" in line or "STAGE1_CLEAR" in line or "probe bot" in line:
            events.append(line.strip())
    return rows, events

def png_stats(path):
    import numpy as np
    a = np.asarray(Image.open(path).convert("RGB"), dtype=np.uint32)
    packed = (a[:, :, 0] << 16) | (a[:, :, 1] << 8) | a[:, :, 2]
    colors = np.unique(packed)
    black = int((packed == 0).sum())
    return len(colors), 100.0 * (packed.size - black) / packed.size

SNAPS = sorted({30,60,90,120,180,300,590,720,800,1000,1100,990,1200,1300,
                1500,1700,1800,2000,3600,4200,4799} |
               set(range(2400,2440)) | set(range(3000,3040)))

if len(sys.argv)>1 and sys.argv[1] == "--boot":
    log, snapdir = sys.argv[2], sys.argv[3]
    files = sorted(os.listdir(os.path.join(snapdir, "32x")))
    print(f"boot per-frame: {len(files)} snapshots")
    stats = []
    for i, f in enumerate(files):
        c, nb = png_stats(os.path.join(snapdir, "32x", f))
        stats.append((i + 1, c, nb))  # 0000.png = frame 1
    # black runs (nonblack < 0.5%)
    runs, start = [], None
    for fr, c, nb in stats + [(None, 0, 99)]:
        if nb < 0.5 and start is None: start = fr
        if nb >= 0.5 and start is not None:
            runs.append((start, fr - 1)); start = None
    print("black runs (nonblack<0.5%):", runs)
    for fr in (30, 56, 57, 58, 60, 90, 120, 180, 300, 590, 720, 754, 755,
               800, 1000, 1100, 1300, 1365, 1400):
        if fr <= len(stats):
            _, c, nb = stats[fr - 1]
            print(f"  f{fr}: colors={c} nonblack={nb:.1f}%")
    rows = {}
    for line in open(log):
        m = re.match(r"f=(\d+) (.*)", line)
        if m:
            rows[int(m.group(1))] = {k: int(v) for k, v in
                                     re.findall(r"(\w+)=(-?\d+)", m.group(2))}
    for fr in (60, 132, 300, 800, 1100, 1400):
        if fr in rows: print(f"  counters f{fr}:", rows[fr])
    sys.exit(0)

rows, events = parse_log(sys.argv[1]) if len(sys.argv)>1 else ({},[])
for e in events: print(e)
frames = sorted(rows)
print("logged frames:", frames[0], "..", frames[-1], f"({len(frames)} lines)")
last = rows[frames[-1]]
keys = ["lframes","logic_missed_g","dbg_bad","gfx_bad","gfx_render_count",
        "gfx_flip_count","gfx_flip_req","gfx_cram_vblk","gfx_cram_late",
        "gfx_fen_wait","gfx_fen_timeout","gfx_flip_defer","gfx_snap_count",
        "gfx_displayed_seq","gfx_cram_overflow","gfx_hud_miss","gfx_tile_miss",
        "gfx_scene_id","gfx_bg_mode","stage","snd_count","snd_q_drop",
        "pwm_trig","pwm_q_drop","md_oki","md_okifwd","md_okidrop",
        "switches","poolmin","bgovf"]
print("final:", {k: last.get(k) for k in keys})
print("render rates (renders/600f = fps):")
prev = None
for fr in range(600, frames[-1] + 1, 600):
    if fr in rows:
        r = rows[fr]["gfx_render_count"]
        if prev is not None:
            print(f"  {fr-600}-{fr}: {r-prev} renders = {(r-prev)/10:.1f} fps")
        prev = r
if len(sys.argv) > 2:
    snapdir = os.path.join(sys.argv[2], "32x")
    files = sorted(os.listdir(snapdir))
    expect = [f for f in SNAPS if f <= frames[-1]]
    print(f"snapshots: {len(files)} files, expected {len(expect)} scheduled"
          " (+god seg/clear event snaps if god)")
    # map only when counts match (natural run); god adds event snaps
    if len(files) in (len(expect), len(expect)+1):  # +1 = MAME exit snapshot
        for fr, f in zip(expect, files):
            if fr < 2400 or fr in (2400, 3000, 3600, 4200, 4799):
                c, nb = png_stats(os.path.join(snapdir, f))
                print(f"  snap f{fr} {f}: colors={c} nonblack={nb:.1f}%")
        for lo in (2400, 3000):
            cs = [png_stats(os.path.join(snapdir, files[expect.index(f)]))[0]
                  for f in range(lo, lo + 40)]
            print(f"  consecutive {lo}-{lo+39}: colors min={min(cs)} max={max(cs)}")

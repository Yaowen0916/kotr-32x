#!/usr/bin/env python3
"""M7C sound streams: shared parsing / echo analysis / loop detection.
Non-commercial research; see LICENSE. Recordings live in /tmp/m7snd/rec (deleted after parse).
Reuses M6 conversion rules via work/m6snd/m6_convert.py.
"""
import collections, math, os, re, statistics, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'm6snd'))
import m6_convert as m6

REC = '/tmp/m7snd/rec'
CMDS = [c for c in range(0x1F) if c != 0x15]

def load(cmd, tmax=1e9):
    ym = []
    for l in open(f'{REC}/cmd{cmd:02x}.ymlog'):
        t, r, v = l.split(); t = float(t)
        if t < tmax:
            ym.append((t, int(r, 16), int(v, 16)))
    oki = []
    pending = None
    for l in open(f'{REC}/cmd{cmd:02x}.oki.log'):
        mm = re.match(r'oki ([\d.]+) ([0-9A-F]{2})', l)
        if not mm: continue
        t = float(mm.group(1)); b = int(mm.group(2), 16)
        if t >= tmax: continue
        if b & 0x80:
            pending = (t, b & 0x7f)
        elif pending is not None:
            oki.append((pending[0], pending[1], b)); pending = None
        else:
            oki.append((t, 0x1000 + b, 0))  # stop mask marker
    return ym, oki

def notes_of(ym, t0=0.0):
    """key-on notes [(t,ch,kc,opmask)] with kc tracked; t>=t0."""
    kc = {}; notes = []
    for t, r, v in ym:
        if 0x28 <= r < 0x30: kc[r - 0x28] = v
        if r == 8 and v & 0x78 and t >= t0 and (v & 7) in kc:
            notes.append((t, v & 7, kc[v & 7], (v >> 3) & 15))
    return notes

def pair_relation(notes, src, dst, t_end=None):
    """How dst notes relate to src notes.
    Returns dict with best echo delay (same KC, 0.03<dt<1.2), unison frac
    (|dt|<0.03 same KC), octave frac (dt~0, KC+0x10), harmony info."""
    S = [(t, k) for t, c, k, _ in notes if c == src and (t_end is None or t < t_end)]
    D = [(t, k) for t, c, k, _ in notes if c == dst and (t_end is None or t < t_end)]
    if not S or not D:
        return dict(src=src, dst=dst, n_src=len(S), n_dst=len(D))
    import bisect
    st = [t for t, _ in S]
    echo_bins = collections.Counter(); echo_hit = collections.defaultdict(set)
    uni = octv = harm = 0; harm_int = collections.Counter()
    for di, (t, k) in enumerate(D):
        lo = bisect.bisect_left(st, t - 1.2); hi = bisect.bisect_right(st, t + 0.03)
        for si in range(lo, hi):
            dt = t - S[si][0]; dk = k - S[si][1]
            if dk == 0 and dt > 0.03:
                b = round(dt / 0.004)
                echo_bins[b] += 1; echo_hit[b].add(di)
            elif abs(dt) <= 0.03:
                if dk == 0: uni += 1
                elif dk == 0x10: octv += 1
                else: harm += 1; harm_int[dk] += 1
    best = None
    if echo_bins:
        b, _ = max(echo_bins.items(), key=lambda kv: len(echo_hit[kv[0]]))
        best = (b * 0.004, len(echo_hit[b]) / len(D))
    return dict(src=src, dst=dst, n_src=len(S), n_dst=len(D),
                echo_dt=round(best[0], 3) if best else None,
                echo_frac=round(best[1], 3) if best else 0.0,
                unison_frac=round(min(uni, len(D)) / len(D), 3),
                octave_frac=round(min(octv, len(D)) / len(D), 3),
                harm_frac=round(min(harm, len(D)) / len(D), 3),
                harm_int=harm_int.most_common(2))

def channel_state_at(ym, t_end):
    """YM2151 per-channel reg state (base->val) just before t_end, from t=-inf."""
    st = [dict() for _ in range(8)]
    for t, r, v in ym:
        if t >= t_end: break
        if r >= 0x20:
            st[r & 7][r & 0xF8] = v
    return st

def timbre_diff(ym, a, b, t_sample=30.0):
    """Median |reg diff| between channels a,b sampled at dst key-ons (timbre similarity)."""
    st = [dict() for _ in range(8)]; diffs = []
    for t, r, v in ym:
        if t > t_sample: break
        if r >= 0x20:
            st[r & 7][r & 0xF8] = v
        elif r == 8 and (v & 7) == b and v & 0x78 and t > 1:
            keys = [k for k in st[a] if k not in (0x28, 0x30) and k in st[b]]
            if keys:
                # TL regs (0x60-0x78) may differ by echo attenuation; count separately
                d = [abs(st[a][k] - st[b][k]) for k in keys if not (0x60 <= k < 0x80)]
                tl = [st[b][k] - st[a][k] for k in keys if 0x60 <= k < 0x80]
                diffs.append((statistics.median(d) if d else 0,
                              statistics.median(tl) if tl else 0))
    if not diffs: return None
    return (round(statistics.median(d[0] for d in diffs), 1),
            round(statistics.median(d[1] for d in diffs), 1), len(diffs))

def find_loop(notes, min_match=0.99):
    """Find (intro_idx, period_idx, period_s, match_frac) for note seq (ch,kc).
    Candidate periods via window hashing; intro = earliest index from which
    seq[i]==seq[i+P] holds at >=min_match to the end, with >=1.2 periods left."""
    seq = [(c, k) for _, c, k, _ in notes]
    n = len(seq)
    if n < 400: return None
    W = 120; pos = {}; cand = collections.Counter()
    for i in range(n - W):
        h = hash(tuple(seq[i:i + W]))
        if h in pos:
            for j in pos[h][:2]:
                if i - j > 200: cand[i - j] += 1
            pos[h].append(i)
        else:
            pos[h] = [i]
    results = []
    for P, _ in cand.most_common(60):
        if n - P < 400: continue
        match = [1 if seq[i] == seq[i + P] else 0 for i in range(n - P)]
        # suffix match fraction from i
        suf = [0] * (len(match) + 1)
        for i in range(len(match) - 1, -1, -1): suf[i] = suf[i + 1] + match[i]
        intro = None
        for i in range(len(match)):
            rem = len(match) - i
            if rem < max(400, int(P * 0.2)): break
            if suf[i] / rem >= min_match:
                intro = i; break
        if intro is None: continue
        # require at least ~1.5 periods of material after intro start in recording
        if notes[-1][0] - notes[intro][0] < 0: continue
        dts = [notes[i + P][0] - notes[i][0] for i in range(intro, n - P, 13)
               if seq[i] == seq[i + P]]
        if not dts: continue
        period = statistics.median(dts)
        spread = max(dts) - min(dts)
        frac = suf[intro] / (len(match) - intro)
        results.append((P, intro, period, frac, spread))
    if not results: return None
    # smallest period with good match (avoid multiples), prefer earlier intro
    results.sort(key=lambda r: (r[0], r[1]))
    P, intro, period, frac, spread = results[0]
    return dict(period_notes=P, intro_idx=intro, period_s=period,
                match=frac, dt_spread=spread,
                intro_t=notes[intro][0] if intro < n else None,
                candidates=[(r[0], r[1], round(r[2], 2), round(r[3], 3)) for r in results[:6]])

def best_approx_loop(notes):
    """For no-exact-loop songs: best (P, match) over candidate periods, any intro."""
    seq = [(c, k) for _, c, k, _ in notes]; n = len(seq)
    if n < 400: return None
    W = 60; pos = {}; cand = collections.Counter()
    for i in range(n - W):
        h = hash(tuple(seq[i:i + W]))
        if h in pos:
            for j in pos[h][:2]:
                if i - j > 200: cand[i - j] += 1
            pos[h].append(i)
        else:
            pos[h] = [i]
    out = []
    for P, _ in cand.most_common(80):
        if n - P < 400: continue
        frac = sum(1 for i in range(n - P) if seq[i] == seq[i + P]) / (n - P)
        dts = [notes[i + P][0] - notes[i][0] for i in range(0, n - P, 13)]
        out.append((round(frac, 3), P, round(statistics.median(dts), 2)))
    out.sort(reverse=True)
    return out[:8]

def seq_relation(notes, src, dst, t_end=None):
    """Index-aligned sequence relation dst vs src: best shift in -3..3,
    KC equality / constant KC offset, dt median. Robust to scheduling jitter."""
    A = [(t, k) for t, c, k, _ in notes if c == src and (t_end is None or t < t_end)]
    B = [(t, k) for t, c, k, _ in notes if c == dst and (t_end is None or t < t_end)]
    if len(A) < 10 or len(B) < 10:
        return dict(src=src, dst=dst, n_src=len(A), n_dst=len(B), score=0)
    best = None
    for shift in range(-3, 4):
        pairs = [(A[i], B[i + shift]) for i in range(len(A)) if 0 <= i + shift < len(B)]
        if len(pairs) < 10: continue
        diffs = collections.Counter(kb - ka for (_, ka), (_, kb) in pairs)
        dk, cnt = diffs.most_common(1)[0]
        frac = cnt / len(pairs)
        dts = [tb - ta for (ta, ka), (tb, kb) in pairs if kb - ka == dk]
        cand = dict(src=src, dst=dst, n_src=len(A), n_dst=len(B), shift=shift,
                    kc_diff=dk, match_frac=round(frac, 3),
                    dt_med=round(statistics.median(dts), 3) if dts else None,
                    dt_iqr=round(statistics.quantiles(dts, n=4)[2] -
                                 statistics.quantiles(dts, n=4)[0], 3) if len(dts) > 4 else None,
                    score=frac)
        if best is None or cand['score'] > best['score']:
            best = cand
    return best

NOTE_MAP = {0:0,1:1,2:2,3:2,4:3,5:4,6:5,7:5,8:6,9:7,10:8,11:8,12:9,13:10,14:11,15:11}
def notes_pitch(ym, t0=0.0, t1=1e9):
    """[(t,ch,pitch64)] pitch64 = semitone*64+KF."""
    kc = {}; kf = {}; out = []
    for t, r, v in ym:
        if 0x28 <= r < 0x30: kc[r - 0x28] = v
        if 0x30 <= r < 0x38: kf[r - 0x30] = v >> 2
        if r == 8 and v & 0x78 and t0 <= t < t1 and (v & 7) in kc:
            c = v & 7
            p = (((kc[c] >> 4) & 7) * 12 + NOTE_MAP[kc[c] & 15]) * 64 + kf.get(c, 0)
            out.append((t, c, p))
    return out

def seq_relation_p(notes, src, dst):
    """Pitch-based index-aligned relation. notes=[(t,ch,pitch64)]."""
    A = [(t, p) for t, c, p in notes if c == src]
    B = [(t, p) for t, c, p in notes if c == dst]
    if len(A) < 5 or len(B) < 5:
        return dict(src=src, dst=dst, n_src=len(A), n_dst=len(B), score=0)
    best = None
    for shift in range(-3, 4):
        pairs = [(A[i], B[i + shift]) for i in range(len(A)) if 0 <= i + shift < len(B)]
        if len(pairs) < 5: continue
        # pitch diff in semitones, rounded (detune <0.25 semi counts as same)
        diffs = collections.Counter(round((pb - pa) / 64) for (_, pa), (_, pb) in pairs)
        dk, cnt = diffs.most_common(1)[0]
        frac = cnt / len(pairs)
        dts = [tb - ta for (ta, pa), (tb, pb) in pairs if round((pb - pa) / 64) == dk]
        cand = dict(src=src, dst=dst, n_src=len(A), n_dst=len(B), shift=shift,
                    semi_diff=dk, match_frac=round(frac, 3),
                    dt_med=round(statistics.median(dts), 3) if dts else None,
                    score=frac)
        if best is None or cand['score'] > best['score']:
            best = cand
    return best

def channel_tl(ym, t0=0.0, t1=130.0):
    st = [dict() for _ in range(8)]; tls = [[] for _ in range(8)]
    CAR = {0:(3,),1:(3,),2:(3,),3:(3,),4:(2,3),5:(1,2,3),6:(1,2,3),7:(0,1,2,3)}
    for t, r, v in ym:
        if t > t1: break
        if r >= 0x20: st[r & 7][r & 0xF8] = v
        elif r == 8 and v & 0x78 and t >= max(t0, 0.5):
            c = v & 7; con = st[c].get(0x20, 0) & 7
            tls[c].append(min(st[c].get(0x60 + 8 * k, 0x7F) & 0x7F for k in CAR[con]))
    return [round(statistics.median(x), 1) if x else None for x in tls]

def find_loop_strict(notes):
    """notes=[(t,ch,kc,opmask)] -> dict or None. Smallest period, match>=0.999,
    intro before 1.5 periods, at least intro+2 periods recorded."""
    seq = [(c, k) for _, c, k, _ in notes]; n = len(seq)
    if n < 400 or notes[-1][0] < 30: return None
    W = 120; pos = {}; cand = collections.Counter()
    for i in range(n - W):
        h = hash(tuple(seq[i:i + W]))
        if h in pos:
            for j in pos[h][:2]:
                if i - j > 200: cand[i - j] += 1
            pos[h].append(i)
        else:
            pos[h] = [i]
    results = []
    for P, _ in cand.most_common(80):
        if n - P < 400: continue
        match = [1 if seq[i] == seq[i + P] else 0 for i in range(n - P)]
        suf = [0] * (len(match) + 1)
        for i in range(len(match) - 1, -1, -1): suf[i] = suf[i + 1] + match[i]
        intro = None
        for i in range(len(match)):
            rem = len(match) - i
            if rem < max(400, P): break
            if suf[i] / rem >= 0.999: intro = i; break
        if intro is None: continue
        dts = [notes[i + P][0] - notes[i][0] for i in range(intro, n - P, 7)
               if seq[i] == seq[i + P]]
        period = statistics.median(dts); intro_t = notes[intro][0]
        if intro_t > max(60.0, 1.5 * period): continue
        if intro_t + 2 * period > notes[-1][0] + period: continue
        results.append(dict(period_notes=P, intro_idx=intro, intro_t=intro_t,
                            period_s=period, match=suf[intro] / (len(match) - intro),
                            dt_spread=max(dts) - min(dts)))
    if not results: return None
    results.sort(key=lambda r: r['period_s'])
    return results[0]

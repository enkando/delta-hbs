#!/usr/bin/env python3
"""Energy per verification from the IoT-LAB consumption traces (control-node INA226, one sample every ~4.7 ms).

Inputs: a folder holding the serial logs of the energy images (m3/<image>.log, node-a8-*/e_<set>.log; each
line prefixed with the frontend's Unix time) and the traces (consumption/<node>.oml, or .oml.xz). For each round the log line
'EN round=r std_us=.. delta_us=.. k=K' is printed right after the Delta-HBS phase, so, counting back from its
arrival time T: Delta-HBS phase [T-ud, T], idle [T-ud-2 s, T-ud], the full packet that sets the base, and the
standard phase before it. The trace's clock is not the frontend's (the offset found here is about 113 s), so each
log is aligned with its trace first: the offset that maximises the contrast between the busy phases and the idle
gaps of that log's template, searched in 10 ms steps over +-300 s. The mean power inside each phase (20 ms trimmed
at both ends) times the phase's own duration, measured by the node, divided by K, is the energy per verification.
usage: parse_energy.py DIR [DIR ...] > results_energy.csv"""
import lzma, csv, glob, os, re, statistics as st, sys
import numpy as np

def trace(path):
    ts, pw = [], []
    for l in (lzma.open(path, "rt") if path.endswith(".xz") else open(path)):
        p = l.rstrip("\n").split("\t")
        if len(p) == 8 and p[1] == "1":
            ts.append(int(p[3]) + int(p[4]) / 1e6); pw.append(float(p[5]))
    ts, pw = np.array(ts), np.array(pw)
    return ts, np.concatenate(([0.0], np.cumsum(pw)))

def mean_power(tr, a, b, trim=0.02):
    """Mean power (W) of the samples in [a+trim, b-trim]; vectorised over arrays a, b. NaN if < 5 samples."""
    ts, cs = tr
    i = np.searchsorted(ts, np.asarray(a) + trim, "left"); j = np.searchsorted(ts, np.asarray(b) - trim, "right")
    n = j - i
    return np.where(n >= 5, (cs[j] - cs[i]) / np.maximum(n, 1), np.nan)

RX = re.compile(r"EN round=(\d+) std_us=(\d+) delta_us=(\d+) k=(\d+) bad=(\d+)")
def rounds(log):
    head, out = None, []
    for l in open(log, errors="replace"):
        t, _, msg = l.strip().partition(" ")
        if msg.startswith("EN begin"):
            head = dict(x.split("=", 1) for x in re.findall(r"(\w+=\S+)", msg))
            head["set"] = re.search(r"set=(.*?) init=", msg).group(1)
        m = RX.search(msg)
        if m:
            out.append((float(t),) + tuple(int(x) for x in m.groups()))
    return head, out

def phases(rs):
    """[(std window, delta window, idle window, us_s, ud_s, K, bad)] in log time."""
    out = []
    for T, r, ust, udl, K, b in rs:
        ud_s, us_s = udl / 1e6, ust / 1e6
        t_d0 = T - ud_s; t_i0 = t_d0 - 2.0; t_s1 = t_i0 - us_s / K; t_s0 = t_s1 - us_s
        out.append(((t_s0, t_s1), (t_d0, T), (t_i0, t_d0), us_s, ud_s, K, b))
    return out

def align(tr, ph, span=300.0):
    """Offset (s) that maximises mean(busy phase power) - mean(idle power); coarse 0.5 s grid, then 0.01 s."""
    W = np.array([[w0, w1] for (s_, d_, i_, *_) in ph for (w0, w1) in (s_, d_, i_)])   # rows: std, delta, idle, ...
    busy = np.array([k % 3 != 2 for k in range(len(W))])
    def score(offs):
        m = mean_power(tr, W[None, :, 0] + offs[:, None], W[None, :, 1] + offs[:, None])
        c = m[:, busy].mean(axis=1) - m[:, ~busy].mean(axis=1)
        return np.where(np.isnan(m).any(axis=1), -np.inf, c)
    o = np.arange(-span, span, 0.5); c = score(o); o0 = o[np.argmax(c)]
    o = np.arange(o0 - 1, o0 + 1, 0.01); c = score(o); k = int(np.argmax(c))
    return (float(o[k]), float(c[k])) if np.isfinite(c[k]) else (None, None)

w = csv.writer(sys.stdout)
w.writerow(["board", "set", "k", "rounds", "bad", "std_ms", "delta_ms", "power_std_mW", "power_delta_mW", "power_idle_mW",
            "energy_std_mJ", "energy_delta_mJ", "energy_ratio"])
for d in sys.argv[1:]:
    traces = {os.path.basename(f).split(".")[0]: trace(f) for f in glob.glob(os.path.join(d, "consumption", "*.oml*"))}
    logs = [(f, "m3") for f in sorted(glob.glob(os.path.join(d, "m3", "*.log")))] + \
           [(f, "a8") for f in sorted(glob.glob(os.path.join(d, "node-a8-*", "e_*.log")))]
    for f, kind in logs:
        head, rs = rounds(f)
        tr = next((v for k, v in traces.items() if k.startswith(kind + "_")), None)
        if not rs or tr is None:
            continue
        ph = phases(rs)
        off, contrast = align(tr, ph)
        if off is None:
            continue
        ps, pd, pi, es, ed, us, ud, bad = [], [], [], [], [], [], [], 0
        for (s0, s1), (d0, d1), (i0, i1), us_s, ud_s, K, b in ph:
            p_s, p_d, p_i = (float(mean_power(tr, x + off, y + off)) for x, y in ((s0, s1), (d0, d1), (i0, i1)))
            ps.append(p_s); pd.append(p_d); pi.append(p_i); bad += b
            es.append(p_s * us_s / K * 1e3); ed.append(p_d * ud_s / K * 1e3)   # W * s = J -> mJ
            us.append(us_s / K * 1e3); ud.append(ud_s / K * 1e3)
        print(f"# {os.path.basename(f)}: offset {off:.2f} s, busy-idle contrast {contrast*1e3:.1f} mW", file=sys.stderr)
        if not es:
            continue
        board = "iotlab-m3" if kind == "m3" else "a8"
        w.writerow([board, head["set"], rs[0][4], len(es), bad, round(st.mean(us), 2), round(st.mean(ud), 2),
                    round(st.mean(ps) * 1e3, 2), round(st.mean(pd) * 1e3, 2), round(st.mean(pi) * 1e3, 2),
                    round(st.mean(es), 3), round(st.mean(ed), 3), round(st.mean(es) / st.mean(ed), 2)])

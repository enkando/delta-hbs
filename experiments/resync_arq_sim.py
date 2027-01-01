"""Frame retransmission, spaced ACKs, LMS/HSS sizes and stateless baselines.

Independent frame loss p; each frame is tried up to 1+R times (link ACK = one frame
overhead per delivered try). Same coverage rule as resync_sim.py. LMS/HSS sizes are
computed from RFC 8554 / SP 800-208 formats (delta_hbs.FORMATS; checked against hash-sigs in exp_real.py).
Message bytes are not included.
"""
import csv, math, random, sys
from multiprocessing import Pool
from resync_sim import need
from delta_hbs import FORMATS

PROFILES = {"LoRaWAN": (218, 17), "UDP/IPv6": (1200, 48)}
# name: (bytes always sent, bytes per node, tree height, layers, extra bytes per upper layer, signatures per run, runs)
V = {"XMSS 10 n32": (4 + 32 + 2144, 32, 10, 1, 0, 1022, 60),
     "XMSS^MT 20/2 n32": (3 + 32 + 2144, 32, 10, 2, 2144, 16384, 6),
     "XMSS^MT 40/4 n32": (5 + 32 + 2144, 32, 10, 4, 2144, 16384, 6),
     "XMSS^MT 60/12 n32": (8 + 32 + 2144, 32, 5, 12, 2144, 16384, 6),
     "LMS H10 W8 n32": (4 + 1124 + 4, 32, 10, 1, 0, 1022, 60),
     "HSS 2xH10 W8 n32": (4 + 1132, 32, 10, 2, 1132 + 56, 16384, 6),
     "HSS 4xH15 W8 n24": (4 + 660, 24, 15, 4, 660 + 48, 16384, 6)}
FMAP = {"XMSS 10 n32": "XMSS 10", "XMSS^MT 20/2 n32": "XMSSMT 20/2", "XMSS^MT 40/4 n32": "XMSSMT 40/4",
        "XMSS^MT 60/12 n32": "XMSSMT 60/12", "LMS H10 W8 n32": "LMS H10", "HSS 2xH10 W8 n32": "HSS 2xH10",
        "HSS 4xH15 W8 n24": "HSS 4xH15 n24"}
BASE = {"ML-DSA-44": 2420, "Falcon-512": 666, "SLH-DSA-128s": 7856}
SCHEMES = [("full",), ("delta",), ("ruler", 2), ("nack", 1), ("ack", 1), ("ack", 4), ("ack", 16), ("ack", 64)]
FB = 24

def wire(size, prof, p, R):
    """(delivery probability, expected bytes on air) of one signature, no truncation when a frame fails."""
    use, ovh = PROFILES[prof]; f = math.ceil(size / use); tries = (1 - p ** (R + 1)) / (1 - p)
    air = (size + f * ovh) * tries + (f * ovh * (1 - p ** (R + 1)) if R else 0)
    return (1 - p ** (R + 1)) ** f, air

def run(t):
    v, sch, prof, p, R = t; base0, nb, hp, d, up, n, runs = V[v]
    H, kind, arg = hp * d, sch[0], sch[1] if len(sch) > 1 else 0
    F = FORMATS[FMAP[v]]   # sizes from the common format definitions (delta_hbs.py)
    tab = [wire(F.std if kind == "full" else F.size(c), prof, p, R) for c in range(H + 1)]
    pf, af = wire(FB, prof, p, R); sent = fb = ok = 0
    for r in range(runs):
        rng = random.Random(f"{v}{prof}{p}{R}{r}"); s = 0 if d == 1 else rng.randrange((1 << H) - n - 1)
        b = base = s; req = None; last = s; rnd = rng.random
        for i in range(s + 1, s + 1 + n):
            if kind == "full": c = H
            elif kind == "ruler": c = need(max(s, i - arg * (i & -i)), i)
            elif kind == "ack": c = need(base, i)
            else:
                c = need(i - 1, i)
                if req is not None: c = max(c, need(req, i)); req = None
            q, a = tab[c]; sent += a
            if rnd() >= q: continue
            good = c == H or need(b, i) <= c
            if good: ok += 1; b = i
            if kind == "ack" and good and i - last >= arg:
                last = i; fb += af
                if rnd() < pf: base = b          # used from the next signature on
            elif kind == "nack" and not good:
                fb += af
                if rnd() < pf: req = b
    tot = n * runs
    return [v, " ".join(map(str, sch)), prof, p, R, 100 * ok / tot, sent / tot, fb / tot, (sent + fb) / ok if ok else float("inf")]

if __name__ == "__main__":
    P = (0.01, 0.05, 0.10)
    tasks = [(v, s, q, p, R) for v in V for s in SCHEMES for q in PROFILES for p in P for R in (0, 3)]
    with Pool(5) as pool: rows = pool.map(run, tasks, chunksize=4)
    for k, size in BASE.items():
        for q in PROFILES:
            for p in P:
                for R in (0, 3): g, a = wire(size, q, p, R); rows.append([k, "full", q, p, R, 100 * g, a, 0, a / g])
    with open(sys.argv[1], "w", newline="") as f:
        w = csv.writer(f); w.writerow("variant scheme profile frame_loss retries verified_pct air_bytes feedback_bytes air_bytes_per_verified".split()); w.writerows(rows)
    G = {tuple(r[:5]): r for r in rows}
    for q in PROFILES:
        print(f"\n{q} | bytes on air per verified signature (verified %)\n{'':<19}{'scheme':<9}{'p=1% R=0':>18}{'p=1% R=3':>18}{'p=10% R=3':>18}")
        for v in list(V) + list(BASE):
            for s in (SCHEMES if v in V else [("full",)]):
                k = " ".join(map(str, s)); print(f"{v:<19}{k:<9}" + "".join(f"{G[v,k,q,p,R][8]:>10.0f} ({G[v,k,q,p,R][5]:4.1f})" for p, R in ((0.01, 0), (0.01, 3), (0.10, 3))))

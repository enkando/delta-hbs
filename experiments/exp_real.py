"""Experiments on real signatures (XMSS/XMSS^MT via the XMSS reference code, LMS/HSS via hash-sigs).

For each parameter set:
  1. formats: every standard signature round-trips; every Delta-HBS packet has the size of the model
  2. coverage: random ordered pairs (b, i), both directions: packet i with coverage mu(b, i) is accepted
     by a Compact receiver that verified b
  3. sessions with loss, reordering, tampering and forged packets, Compact and Pool receivers, with
     every accepted packet audited by rebuilding the standard signature and running the standard verifier
  4. cross-validation: the same sessions (no tampering) on the symbolic backend give identical decisions
     (the OTS counter may differ for the HSS pool: without the tree identifier I the real receiver cannot
     compute the candidate leaf of a buffered packet, the symbolic one can)
Writes results_real.csv and results_crossval.csv."""
import csv, random, sys, time
from multiprocessing import Pool as MPool
import delta_hbs as D

SETS = [("XMSS 10", "x", "XMSS-SHA2_10_256", 1023), ("XMSSMT 20/2", "x", "XMSSMT-SHA2_20/2_256", 2100),
        ("XMSSMT 40/4", "x", "XMSSMT-SHA2_40/4_256", 2100), ("XMSSMT 60/12", "x", "XMSSMT-SHA2_60/12_256", 1100),
        ("LMS H10", "h", "build/lms_h10_w8.bin", 0), ("HSS 2xH10", "h", "build/hss_2xh10_w8.bin", 0),
        ("HSS 4xH5", "h", "build/hss_4xh5_w8.bin", 0)]

SESSIONS = [  # name, receiver, strategy, arg, feedback, channel
    ("ACK/4", "compact", "ack", None, "ack", dict(loss=0.05, tamper=0.02)),
    ("ACK/4", "pool", "ack", None, "ack", dict(loss=0.05, tamper=0.02, poison=0.02)),
    ("ruler 2", "compact", "ruler", 2, None, dict(loss=0.10, burst=3, reorder=0.05, tamper=0.02)),
    ("ruler 2", "pool", "ruler", 2, None, dict(loss=0.10, burst=3, reorder=0.05, tamper=0.02, poison=0.02)),
]
CROSS = [("delta", "pool", "delta", None, None, dict(loss=0.10, burst=3, reorder=0.05)),
         ("ruler 2", "compact", "ruler", 2, None, dict(loss=0.10, burst=3)),
         ("ACK/4", "compact", "ack", None, "ack", dict(loss=0.05, fb_loss=0.05)),
         ("adaptive", "pool", "adaptive", None, "adaptive", dict(loss=0.10, burst=3, reorder=0.05))]
KEYS = ("verified", "acc_arrival", "acc_late", "bytes", "fb_bytes", "rejected_honest", "ots")


def load(kind, arg, n):
    return D.Xmss(arg, n) if kind == "x" else D.Hss(arg)


def rx_of(be, kind, audit=True):
    return D.Compact(be, audit=audit) if kind == "compact" else D.Pool(be, audit=audit)


def run_set(spec):
    name, kind, arg, n = spec
    t0 = time.time()
    be = load(kind, arg, n)
    N, f, out, cross = len(be.sigs), be.fmt, [], []
    # 1. formats
    fmt_bad = 0
    for i in range(N):
        p = be.parsed(i)
        if be.join(i, p["r"], p["layers"]) != be.sigs[i]:
            fmt_bad += 1
        for c in {0, 1, f.hp - 1, f.hp, min(f.H, f.hp + 1), f.H}:
            data = be.encode(p, c)
            q = be.decode(data)
            fmt_bad += len(data) != f.size(c) or q is None or q.idx != i or q.c != c
    # 2. coverage on random pairs, both directions
    rng, pairs, pair_bad = random.Random(5), 0, 0
    for _ in range(600):
        b, i = rng.randrange(N), rng.randrange(N)
        if b == i:
            continue
        rx = D.Compact(be)
        r0 = rx.receive(be.decode(be.encode(be.parsed(b), f.H)), be.msg(b))
        r1 = rx.receive(be.decode(be.encode(be.parsed(i), D.mu(b, i))), be.msg(i))
        pairs += 1
        pair_bad += r0 != "accept" or r1 != "accept"
    # 3. sessions with audit
    for sname, rk, strat, a, fb, ch in SESSIONS:
        rx = rx_of(be, rk)
        st = D.simulate(be, rx, strat, a, N=N, fb_mode=fb, seed=11, **ch)
        st.update(scheme=name, session=sname, receiver=rk, N=N, std_size=f.std, fmt_bad=fmt_bad, pairs=pairs,
                  pair_bad=pair_bad, d=be.d)
        out.append(st)
    # 4. cross-validation against the symbolic backend
    for sname, rk, strat, a, fb, ch in CROSS:
        r1 = D.simulate(be, rx_of(be, rk, audit=False), strat, a, N=N, fb_mode=fb, seed=23, **ch)
        sy = D.Sym(f)
        r2 = D.simulate(sy, rx_of(sy, rk, audit=False), strat, a, N=N, fb_mode=fb, seed=23, **ch)
        cross.append(dict(scheme=name, session=sname, receiver=rk, identical=all(r1[k] == r2[k] for k in KEYS),
                          **{k: r1[k] for k in KEYS}, ots_sym=r2["ots"],
                          identical_decisions=all(r1[k] == r2[k] for k in KEYS if k != "ots")))
    print(f"{name}: done in {time.time() - t0:.0f}s", flush=True)
    return out, cross


if __name__ == "__main__":
    with MPool(7) as mp:
        res = mp.map(run_set, SETS)
    rows = [r for o, _ in res for r in o]
    crs = [r for _, c in res for r in c]
    with open("results_real.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    with open("results_crossval.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(crs[0].keys()))
        w.writeheader()
        w.writerows(crs)
    for r in rows:
        print(f"{r['scheme']:13s} {r['session']:8s} {r['receiver']:8s} fmt_bad={r['fmt_bad']} pairs={r['pairs']} bad={r['pair_bad']} "
              f"honest={r['honest']} ver={r['verified']} late={r['acc_late']} rej_hon={r['rejected_honest']} "
              f"tam={r['tampered']} harmless={r['tam_accepted_harmless']} forg={r['forgeries']} poison={r['poison']}/{r['poison_acc']} "
              f"audit_fail={r['audit_fail']} B/pkt={r['bytes'] / r['sent']:.0f} std={r['std_size']} ots/ver={r['ots'] / max(1, r['verified']):.2f}")
    for c in crs:
        print("cross", c["scheme"], c["session"], c["receiver"], "identical" if c["identical"] else "DIFFERENT")

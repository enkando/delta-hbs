"""Large simulations on the symbolic backend (same receiver code as the real runs, see exp_real.py).
  grid     : strategies x receivers x channels for the seven parameter sets -> results_grid.csv
  attacks  : forged feedback and pool poisoning                            -> results_attacks.csv
  adaptive : channel that changes over time                                -> results_adaptive.csv
  seeds    : four more seeds of the main channel                          -> results_seeds.csv
usage: python exp_sym.py grid|attacks|adaptive|seeds"""
import csv, sys, time
from multiprocessing import Pool as MPool
import delta_hbs as D

SETS = ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH15 n24"]
STRATS = [("delta", "delta", None, None), ("key 16", "key", 16, None), ("window 4", "window", 4, None),
          ("ruler 2", "ruler", 2, None), ("ruler 4", "ruler", 4, None), ("NACK", "nack", None, "nack"),
          ("ACK/1", "ack", None, "ack1"), ("ACK/4", "ack", None, "ack"), ("adaptive", "adaptive", None, "adaptive")]
CHANNELS = [("1% ind.", dict(loss=0.01)), ("10% ind.", dict(loss=0.10)), ("10% bursts", dict(loss=0.10, burst=5)),
            ("10% bursts + reorder", dict(loss=0.10, burst=5, reorder=0.05))]
N = 10000


def one(job):
    fmt_name, sname, strat, arg, fb, rk, cname, ch, extra = job
    be = D.Sym(D.FORMATS[fmt_name])
    rx = D.Compact(be) if rk == "compact" else D.Pool(be)
    k = 1 if fb == "ack1" else 4
    fbm = "ack" if fb == "ack1" else fb
    kw = dict(ch)
    kw.update(extra)
    n_total, seed = kw.pop("N", N), kw.pop("seed", 1)
    per = min(n_total, (1 << be.H) - 1)          # a single tree of height 10 has only 1024 leaves
    st = None
    for r in range((n_total + per - 1) // per):  # independent sessions (fresh key, fresh receiver)
        if r:
            be = D.Sym(D.FORMATS[fmt_name])
            rx = D.Compact(be) if rk == "compact" else D.Pool(be)
        if "regimes" in kw:
            kw["reg_offset"] = r * per
        s1 = D.simulate(be, rx, strat, arg, N=per, fb_mode=fbm, fb_k=k, seed=seed + 1000 * r, **kw)
        if st is None:
            st = s1
        else:
            for key, v in s1.items():
                st[key] = max(st[key], v) if key == "state" else st[key] + v
    f = be.fmt
    tot = st["bytes"] + st["fb_bytes"]
    dl = st["delivered"] or 1
    return dict(scheme=fmt_name, strategy=sname, receiver=rk, channel=cname, std=f.std,
                saving_pct=100 * (1 - tot / st["std"]), verified_pct=100 * st["verified"] / dl,
                arrival_pct=100 * st["acc_arrival"] / dl, bytes_per_verified=tot / max(1, st["verified"]),
                std_per_verified=st["std"] / max(1, st["verified"]), late=st["acc_late"],
                forgeries=st["forgeries"], state=st["state"], fb_rejected=st["forged_fb_rejected"],
                poison=st["poison"], poison_acc=st["poison_acc"], verified=st["verified"], delivered=st["delivered"],
                sent=st["sent"])


def run(jobs, out):
    t = time.time()
    with MPool(7) as mp:
        rows = mp.map(one, jobs, chunksize=1)
    with open(out, "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(out, len(rows), "runs", f"{time.time() - t:.0f}s")
    return rows


if __name__ == "__main__":
    what = sys.argv[1]
    if what == "grid":
        jobs = [(f, s, st, a, fb, rk, cn, ch, {}) for f in SETS for (s, st, a, fb) in STRATS
                for rk in ("compact", "pool") for cn, ch in CHANNELS]
        run(jobs, "results_grid.csv")
    elif what == "attacks":
        jobs = []
        for f in SETS:
            base = dict(loss=0.05)
            jobs.append((f, "ACK/4", "ack", None, "ack", "compact", "no attack", base, dict(tags=True, policy="latest")))
            for tags in (False, True):
                for pol in ("max", "latest"):
                    lab = f"off-path, {'tags' if tags else 'no tags'}, {pol}"
                    jobs.append((f, "ACK/4", "ack", None, "ack", "compact", lab, base,
                                 dict(tags=tags, policy=pol, attack="offpath", attack_rate=0.2)))
                    lab = f"on-path, {'tags' if tags else 'no tags'}, {pol}"
                    jobs.append((f, "ACK/4", "ack", None, "ack", "compact", lab, base,
                                 dict(tags=tags, policy=pol, attack="onpath", attack_rate=0.05)))
            for tags in (False, True):
                lab = f"off-path NACK, {'tags' if tags else 'no tags'}, latest"
                jobs.append((f, "ACK/4", "ack", None, "ack", "compact", lab, base,
                             dict(tags=tags, policy="latest", attack="offpath_nack", attack_rate=0.2)))
            jobs.append((f, "ACK/4", "ack", None, "ack", "compact", "drops only (10%)", dict(loss=0.10),
                         dict(tags=True, policy="latest")))
            for pz in (0.0, 0.05, 0.2):
                jobs.append((f, "ruler 2", "ruler", 2, None, "pool", f"poison {int(pz * 100)}%",
                             dict(loss=0.10, burst=3, reorder=0.05), dict(poison=pz)))
        run(jobs, "results_attacks.csv")
    elif what == "seeds":
        # four more seeds of the channel used in the paper's main table (seed 1 is in results_grid.csv)
        cn, ch = CHANNELS[3]
        jobs = [(f, s, st, a, fb, rk, f"{cn} seed {sd}", ch, dict(seed=sd)) for sd in (2, 3, 4, 5)
                for f in SETS for (s, st, a, fb) in STRATS for rk in ("compact", "pool")]
        run(jobs, "results_seeds.csv")
    elif what == "adaptive":
        regimes = [(4000, 0.001, 1), (4000, 0.05, 1), (4000, 0.20, 8)]
        strats = [s for s in STRATS if s[0] != "key 16"] + [("window 16", "window", 16, None)]
        jobs = [(f, s, st, a, fb, rk, "changing", {}, dict(regimes=regimes, N=24000))
                for f in SETS for (s, st, a, fb) in strats for rk in ("compact", "pool")]
        run(jobs, "results_adaptive.csv")

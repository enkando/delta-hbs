"""Closed-form cost model.
For a base b = i - g and i uniform, P(mu(i-g, i) >= m) = min(1, g / 2^m), hence
   E[size | g] = base + L + n * sum_{m=1}^{H-1} min(1, g/2^m) + (L + pub) * sum_{l=1}^{d-1} min(1, g/2^(l h'))
(1) checks the formula against exact averages over i;
(2) predicts the mean packet size of every strategy in results_grid.csv from the distribution of the
    gap i - base alone, which depends on the strategy and the channel but not on the scheme: the gap
    process is run once, without any cryptography, and combined with E[size | g] of each scheme.
-> results_model.csv (table of E[size|g]) and printed errors."""
import csv, random
from collections import Counter, defaultdict
import delta_hbs as D

SETS = ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH15 n24"]
GAPS = [1, 2, 4, 16, 64, 256]


def expected(f, g):
    base = 1 + f.ib + (f.n if f.fam == "xmss" else 0)
    nodes = sum(min(1.0, g / 2 ** m) for m in range(1, f.H))
    layers = sum(min(1.0, g / 2 ** (l * f.hp)) for l in range(1, f.d))
    return base + f.L + f.n * nodes + (f.L + f.pub) * layers


def exact(f, g, lo=1 << 12, cnt=1 << 14):
    lo = max(lo, g) if f.H > 14 else g
    hi = min(lo + cnt, 1 << f.H)
    return sum(f.size(D.mu(i - g, i)) for i in range(lo, hi)) / (hi - lo)


def gap_process(strat, arg, fb, loss, burst, N=200000, seed=3, k=4, D_=2):
    """Distribution of c-relevant gaps. For window/ruler the coverage is a function of i; for ACK we run
    the feedback loop: the receiver ACKs every k-th delivered packet, ACKs are lost like packets and
    arrive D_ later; every delivered packet is assumed decodable (true for ACK with the compact receiver)."""
    rng = random.Random(seed)
    if strat in ("window", "delta"):
        return {"gap": Counter({arg or 1: N})}
    if strat == "ruler":
        return {"ruler": arg}
    bad, base, cnt, q, gaps = False, 0, 0, defaultdict(list), Counter()
    for i in range(1, N):
        for b in q.pop(i, []):
            base = b
        gaps[i - base] += 1
        if burst <= 1:
            lost = rng.random() < loss
        else:
            bad = rng.random() >= 1 / burst if bad else rng.random() < loss / (burst * (1 - loss))
            lost = bad
        if not lost:
            cnt += 1
            if cnt % k == 0 and rng.random() >= loss:
                q[i + D_].append(i)
    return {"gap": gaps}


def predict(f, proc):
    if "ruler" in proc:
        a = proc["ruler"]
        lo, hi = 1 << 12, min((1 << 12) + (1 << 14), 1 << f.H)
        if f.H <= 14:
            lo, hi = 1, 1 << f.H
        return sum(f.size(D.mu(max(0, i - a * (i & -i)), i)) for i in range(lo, hi)) / (hi - lo)
    g = proc["gap"]
    tot = sum(g.values())
    return sum(v * expected(f, x) for x, v in g.items()) / tot


if __name__ == "__main__":
    worst = 0
    rows = []
    for k in SETS:
        f = D.FORMATS[k]
        r = dict(scheme=k, std=f.std)
        for g in GAPS:
            e, x = expected(f, g), exact(f, g)
            worst = max(worst, abs(e - x) / x)
            r[f"g{g}"] = round(e)
        rows.append(r)
        print(k, f.std, [r[f"g{g}"] for g in GAPS])
    print("formula vs exact average: max rel. error", f"{100 * worst:.2f}%")
    with open("results_model.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    # (2) against the simulations
    grid = [r for r in csv.DictReader(open("results_grid.csv")) if r["receiver"] == "compact"]
    CH = {"1% ind.": (0.01, 1), "10% ind.": (0.10, 1), "10% bursts": (0.10, 5)}
    ST = {"delta": ("delta", None, None), "window 4": ("window", 4, None), "ruler 2": ("ruler", 2, None),
          "ruler 4": ("ruler", 4, None), "ACK/1": ("ack", None, 1), "ACK/4": ("ack", None, 4)}
    errs, out = [], []
    procs = {}
    for r in grid:
        if r["channel"] not in CH or r["strategy"] not in ST:
            continue
        st, a, kk = ST[r["strategy"]]
        key = (r["strategy"], r["channel"])
        if key not in procs:
            procs[key] = gap_process(st, a, "ack", *CH[r["channel"]], k=kk or 4)
        f = D.FORMATS[r["scheme"]]
        sim = float(r["bytes_per_verified"]) * int(r["verified"]) / int(r["sent"])   # packet + feedback bytes
        fbm = D.FB_BYTES["ack"] * (1 - CH[r["channel"]][0]) / kk if st == "ack" else 0.0   # ACK messages per packet
        out.append((r["scheme"], r["strategy"], r["channel"], sim, predict(f, procs[key]) + fbm))
    for s_, strat, ch, sim, pred in out:
        errs.append((abs(pred - sim) / sim, s_, strat, ch, sim, pred))
    errs.sort(reverse=True)
    print("model vs simulation (packet + feedback bytes per sent packet):")
    for e in errs[:8]:
        print(f"  {100 * e[0]:5.2f}%  {e[1]:14s} {e[2]:9s} {e[3]:12s} sim {e[4]:8.1f} model {e[5]:8.1f}")
    print("median", f"{100 * sorted(x[0] for x in errs)[len(errs) // 2]:.2f}%", "n", len(errs))
    with open("results_model_validation.csv", "w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["rel_error", "scheme", "strategy", "channel", "sim_bytes_per_packet", "model_bytes_per_packet"])
        w.writerows(errs)

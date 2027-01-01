"""95% confidence intervals over the five seeds of the main channel (10% bursts + reorder):
seed 1 from results_grid.csv, seeds 2-5 from results_seeds.csv -> results_seeds_ci.csv.
cost = bytes per verified signature relative to the standard signature, in percent (as in gen_tables.rel)."""
import csv, math, statistics as st
from collections import defaultdict
CH = "10% bursts + reorder"
T4 = 2.776                                          # t quantile, 4 degrees of freedom
def rel(r):
    return 100 * float(r["bytes_per_verified"]) / (float(r["std"]) * int(r["sent"]) / int(r["delivered"]))
acc = defaultdict(list)
for f, test in (("results_grid.csv", lambda c: c == CH), ("results_seeds.csv", lambda c: c.startswith(CH + " seed"))):
    for r in csv.DictReader(open(f, encoding="utf8")):
        if test(r["channel"]):
            acc[(r["scheme"], r["strategy"], r["receiver"])].append(r)
with open("results_seeds_ci.csv", "w", newline="") as fo:
    w = csv.writer(fo); w.writerow(["scheme", "strategy", "receiver", "n_seeds", "verified_mean", "verified_ci95", "cost_mean", "cost_ci95"])
    for (sc, stg, rk), rs in sorted(acc.items()):
        v = [float(x["verified_pct"]) for x in rs]; c = [rel(x) for x in rs]; n = len(rs)
        h = lambda xs: T4 * st.stdev(xs) / math.sqrt(n) if n == 5 else float("nan")
        w.writerow([sc, stg, rk, n, f"{st.mean(v):.2f}", f"{h(v):.2f}", f"{st.mean(c):.2f}", f"{h(c):.2f}"])
print("ok", len(acc))

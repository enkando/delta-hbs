"""Adds to results_crossval.csv the symbolic OTS count and a flag for identical decisions
(everything except the OTS counter). The symbolic pool computes the candidate leaf of every buffered
packet; the real HSS pool can do so only when it already knows the tree identifier I."""
import csv
import delta_hbs as D
from exp_real import CROSS, KEYS, SETS, load
rows = list(csv.DictReader(open("results_crossval.csv")))
dec = [k for k in KEYS if k != "ots"]
for name, kind, arg, n in SETS:
    todo = [r for r in rows if r["scheme"] == name]
    if all(r["identical"] == "True" for r in todo):
        for r in todo:
            r["ots_sym"], r["identical_decisions"] = r["ots"], "True"
        continue
    be = load(kind, arg, n)
    for (sname, rk, strat, a, fb, ch), r in zip(CROSS, todo):
        mk = (lambda b: D.Compact(b)) if rk == "compact" else (lambda b: D.Pool(b))
        r1 = D.simulate(be, mk(be), strat, a, N=len(be.sigs), fb_mode=fb, seed=23, **ch)
        sy = D.Sym(be.fmt)
        r2 = D.simulate(sy, mk(sy), strat, a, N=len(be.sigs), fb_mode=fb, seed=23, **ch)
        r["ots_sym"] = r2["ots"]
        r["identical_decisions"] = str(all(r1[k] == r2[k] for k in dec))
        print(name, sname, rk, r["identical_decisions"], r1["ots"], r2["ots"])
with open("results_crossval.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)
print(sum(r["identical_decisions"] == "True" for r in rows), "of", len(rows), "identical decisions")

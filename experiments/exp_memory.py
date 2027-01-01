"""Memory of the two receivers (maximum over a session), symbolic backend, channel with 10% burst
loss and 5% reordering, adaptive strategy. Pool: window W = 64, buffer B = 32. -> results_memory.csv
Also checks, on real HSS 2xH10 signatures with audit, that the pool's decisions are unchanged."""
import csv
from multiprocessing import Pool as MPool
import delta_hbs as D
SETS = ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH15 n24"]


def one(k):
    be = D.Sym(D.FORMATS[k])
    N = min(10000, (1 << be.H) - 1)
    rx = D.Pool(be)
    st = D.simulate(be, rx, "adaptive", None, N=N, loss=0.10, burst=5, reorder=0.05, fb_mode="adaptive", seed=1)
    return dict(scheme=k, compact=D.Compact(be).state_bytes(), pool_max=rx.max_state,
                std=be.fmt.std, verified=st["verified"])


if __name__ == "__main__":
    with MPool(7) as mp:
        R = mp.map(one, SETS)
    with open("results_memory.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(R[0].keys()))
        w.writeheader()
        w.writerows(R)
    for r in R:
        print(r)
    real = D.Hss("build/hss_2xh10_w8.bin")
    st = D.simulate(real, D.Pool(real, audit=True), "ruler", 2, N=len(real.sigs), loss=0.10, burst=3, reorder=0.05,
                    tamper=0.02, poison=0.02, seed=11)
    print("real HSS 2xH10 pool (audit):", {k: st[k] for k in ("verified", "acc_late", "forgeries", "audit_fail", "poison_acc")})

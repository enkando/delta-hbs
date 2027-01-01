"""One sender, R receivers (multicast): each packet is sent once and must serve every receiver.
Each receiver has its own Gilbert channel and its own compact receiver (symbolic backend).
Coverage rules: ruler a (no feedback); ACK every k: c = max over receivers of mu(base_r, i);
NACK from any receiver raises c; adaptive: window from the pooled reports, capped by the ACK rule.
Also unicast: R separate ACK/4 streams (R packets per signature).   -> results_multi.csv"""
import csv, random, sys, time
from collections import defaultdict
from multiprocessing import Pool as MPool
import delta_hbs as D

SETS = ["XMSS 10", "XMSSMT 60/12", "HSS 2xH10", "HSS 4xH15 n24"]
RS = [1, 4, 16, 64]
STRATS = [("full", "full", None, None), ("ruler 2", "ruler", 2, None), ("ruler 4", "ruler", 4, None),
          ("NACK", "nack", None, "nack"), ("ACK/4", "ack", None, "ack"), ("adaptive", "adaptive", None, "adaptive"),
          ("unicast ACK/4", "unicast", None, "ack")]
CHANNELS = [("5% ind.", dict(loss=0.05, burst=1)), ("10% bursts", dict(loss=0.10, burst=5))]


class MultiSender(D.Sender):
    def __init__(self, be, strat, arg, R):
        super().__init__(be, "adaptive" if strat == "adaptive" else strat, arg)
        self.bases, self.nacks = [None] * R, []

    def coverage(self, i):
        H = self.be.H
        if i == 0 or self.strat == "full":
            return H
        if self.strat in ("ruler",):
            return super().coverage(i)
        acked = max((H if b is None else D.mu(b, i)) for b in self.bases)
        if self.strat == "ack":
            c = acked
        elif self.strat == "nack":
            c = D.mu(i - 1, i)
        else:                                   # adaptive
            c = min(D.mu(max(0, i - self.w), i), acked)
        for b in self.nacks:
            c = max(c, D.mu(b, i))
        self.nacks = []
        return c

    def on_fb(self, r, fb, now):
        kind, b, tag, extra = fb
        if b < 0 or b >= now or tag != D._tag(b, self.leaf(b)):
            self.forged_rejected += 1
            return
        self.bases[r] = b
        if kind == "nack":
            self.nacks.append(b)
        if kind == "report":
            self.reports = (self.reports + [extra])[-8 * len(self.bases):]
            self._adapt(now)


def channel(rng, state, loss, burst):
    if burst <= 1:
        return rng.random() < loss, state
    if state:
        state = rng.random() >= 1 / burst
    else:
        state = rng.random() < loss / (burst * (1 - loss))
    return state, state


def run_multi(fmt_name, R, strat, arg, fb, loss, burst, N, seed):
    be = D.Sym(D.FORMATS[fmt_name])
    N = min(N, (1 << be.H) - 1)
    rng = random.Random(seed)
    rxs = [D.Compact(be) for _ in range(R)]
    agents = [D.RxAgent(rx, fb, 4, 32) for rx in rxs]
    bad = [False] * R
    fbq = defaultdict(list)
    sent_bytes = fb_bytes = delivered = verified = 0
    if strat == "unicast":
        snds = [D.Sender(be, "ack") for _ in range(R)]
    else:
        snd = MultiSender(be, strat, arg, R)
    for now in range(N + 4):
        for r, m in fbq.pop(now, []):
            if strat == "unicast":
                snds[r].on_feedback(m, now)
            else:
                snd.on_fb(r, m, now)
        if now >= N:
            continue
        i = now
        p = be.parsed(i)
        if strat == "unicast":
            cov = [s.coverage(i) for s in snds]
            sent_bytes += sum(be.fmt.size(c) for c in cov)
        else:
            c = snd.coverage(i)
            cov = [c] * R
            sent_bytes += be.fmt.size(c)
        for r in range(R):
            lost, bad[r] = channel(rng, bad[r], loss, burst)
            if i == 0:
                lost = False
            if lost:
                continue
            delivered += 1
            res = rxs[r].receive(be.encode(p, cov[r]), be.msg(i))
            verified += res == "accept"
            for m in agents[r].on_result(i, res, now):
                fb_bytes += D.FB_BYTES[m[0]]
                if rng.random() >= loss:
                    fbq[now + 2].append((r, m))
    std_cost = be.fmt.std * N * R / delivered   # standard multicast, per delivered signature and receiver
    return dict(scheme=fmt_name, R=R, verified_pct=100 * verified / delivered,
                rel_cost=100 * (sent_bytes + fb_bytes) * R / max(verified, 1) / std_cost,
                fb_share=100 * fb_bytes / (sent_bytes + fb_bytes), N=N, sent_bytes=sent_bytes, fb_bytes=fb_bytes,
                delivered=delivered, verified=verified)


def job(a):
    fmt_name, R, (sname, strat, arg, fb), (cname, ch) = a
    out = run_multi(fmt_name, R, strat, arg, fb, ch["loss"], ch["burst"], 10000, 7)
    out.update(strategy=sname, channel=cname)
    return out


if __name__ == "__main__":
    t = time.time()
    jobs = [(f, R, s, c) for f in SETS for R in RS for s in STRATS for c in CHANNELS]
    with MPool(7) as mp:
        rows = mp.map(job, jobs, chunksize=1)
    with open("results_multi.csv", "w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(len(rows), "runs", f"{time.time() - t:.0f}s")

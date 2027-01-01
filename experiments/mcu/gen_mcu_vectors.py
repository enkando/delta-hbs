"""C source with a packet stream for the on-board benchmark (dhbs_bench firmware).
Stream: ideal-ACK bases, no loss, 5% bit-flipped packets; expected decisions from delta_hbs.Compact.
Paired design: every accepted stream packet (after the first) also appears as a full packet of the same
signature (c = H), verified on its own from an empty state, so standard and Delta-HBS verification are
timed on the same signatures.
usage: python gen_mcu_vectors.py SET budget_bytes out.c"""
import os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_vectors as G
D = G.D


def carr(name, b):
    body = ",".join(str(x) for x in b)
    return f"static const uint8_t {name}[{len(b)}] = {{{body}}};\n"


def main():
    name, budget, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    N = 1000 if name == "XMSS 10" else 1200          # an XMSS-10 key has 1024 signatures
    be, arg = G.backend(name, N)
    recs = G.stream(be, N, seed=5, loss=0.0, flip=0.05, under=0.0)
    used, keep, full = 0, [], []
    for k, (m, p, e) in enumerate(recs):
        idx = int.from_bytes(p[1:1 + be.ib], "big")
        extra = len(p) + (be.fmt.size(be.H) if (e == 0 and k > 0) else 0)
        if used + extra > budget:
            break
        keep.append((m, p, e, idx)); used += extra
        if e == 0 and k > 0:
            full.append((be.msg(idx), be.encode(be.parsed(idx), be.H), 0, idx))
    src = ['#include "vectors.h"\n', f'const char dv_set[] = "{name}";\nconst int dv_fam = {0 if arg else 1};\n',
           f'const char dv_name[] = "{arg}";\n', carr("pk", be.pk), f"const uint8_t *const dv_pk = pk;\nconst unsigned dv_pklen = {len(be.pk)};\n"]
    rows = []
    for tag, lst in (("s", full), ("t", keep)):
        r = []
        for k, (m, p, e, idx) in enumerate(lst):
            src.append(carr(f"{tag}p{k}", p)); src.append(carr(f"{tag}m{k}", m))
            r.append(f"{{{tag}p{k}, {len(p)}, {tag}m{k}, {len(m)}, {e}, {idx}u}}")
        rows.append(r)
    src.append(f"const dv_pkt dv_std[] = {{{', '.join(rows[0])}}};\nconst unsigned dv_nstd = {len(rows[0])};\n")
    src.append(f"const dv_pkt dv_stream[] = {{{', '.join(rows[1])}}};\nconst unsigned dv_nstream = {len(rows[1])};\n")
    open(out, "w").write("".join(src))
    print(f"{name}: {len(keep)} stream packets ({sum(1 for r in keep if r[2] == 0)} accept), {len(full)} paired full packets, {used} bytes")


if __name__ == "__main__":
    main()

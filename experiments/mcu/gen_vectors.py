"""Test streams for the C receiver: real signatures, ideal-ACK bases, random loss, bit flips and
under-covered packets. The expected decision of every packet comes from Compact in delta_hbs.py.
usage: python gen_vectors.py SET N seed out.bin      (SET as in exp_real: 'XMSS 10', 'LMS H10', ...)
File: 'DHBS' | u8 fam | 32B name | u32 pklen | pk | u32 K | K x (u32 mlen | m | u32 slen | std sig)
      | u32 R | R x (u32 mlen | m | u32 plen | pkt | u8 expected: 0 accept, 1 reject, 2 missing)"""
import os, random, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import delta_hbs as D

SETS = {"XMSS 10": ("xmss", "XMSS-SHA2_10_256"), "XMSSMT 20/2": ("xmss", "XMSSMT-SHA2_20/2_256"),
        "XMSSMT 40/4": ("xmss", "XMSSMT-SHA2_40/4_256"), "XMSSMT 60/12": ("xmss", "XMSSMT-SHA2_60/12_256"),
        "LMS H10": ("hss", "lms_h10_w8.bin"), "HSS 2xH10": ("hss", "hss_2xh10_w8.bin"), "HSS 4xH5": ("hss", "hss_4xh5_w8.bin")}
CODE = {"accept": 0, "reject": 1, "missing": 2}


def backend(name, N):
    fam, arg = SETS[name]
    return (D.Xmss(arg, N), arg) if fam == "xmss" else (D.Hss(os.path.join(D.BUILD, arg)), "")


def stream(be, N, seed, loss=0.10, flip=0.05, under=0.03):
    rng, rx, recs = random.Random(seed), D.Compact(be), []
    for i in range(min(N, len(be.msgs))):
        if rng.random() < loss:
            continue
        b = rx.base()
        c = be.H if b is None else D.mu(b, i)
        u = rng.random()
        if b is not None and c > 0 and u < under:
            c -= 1                                             # too little coverage: must be 'missing'
        data = be.encode(be.parsed(i), c)
        if flip + under > u >= under:
            data = be.tamper(data, rng)
        dec = rx.receive(be.decode(data), be.msg(i))
        recs.append((be.msg(i), data, CODE[dec]))
    return recs


def write(path, be, arg, recs, K=4):
    fam = 0 if isinstance(be, D.Xmss) else 1
    with open(path, "wb") as f:
        f.write(b"DHBS" + bytes([fam]) + arg.encode().ljust(32, b"\0") + struct.pack("<I", len(be.pk)) + be.pk)
        f.write(struct.pack("<I", K))
        for i in range(K):
            f.write(struct.pack("<I", len(be.msg(i))) + be.msg(i) + struct.pack("<I", len(be.sigs[i])) + be.sigs[i])
        f.write(struct.pack("<I", len(recs)))
        for m, p, e in recs:
            f.write(struct.pack("<I", len(m)) + m + struct.pack("<I", len(p)) + p + bytes([e]))


if __name__ == "__main__":
    name, N, seed, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    be, arg = backend(name, N)
    recs = stream(be, N, seed)
    write(out, be, arg, recs)
    cnt = [sum(1 for r in recs if r[2] == k) for k in range(3)]
    print(f"{name}: {len(recs)} packets, accept {cnt[0]}, reject {cnt[1]}, missing {cnt[2]}")

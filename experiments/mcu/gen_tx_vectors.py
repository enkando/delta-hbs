"""Test file for the C sender (c/tests/test_tx.c): real standard signatures of consecutive indices, and
for each one the coverage used, the packet encoded by the Python reference (delta_hbs.py) and the
feedback tag of the Python reference.
usage: python gen_tx_vectors.py SET N seed out.bin
File: 'DHTX' | u8 fam | 32B name | u32 pklen | pk | u32 N | N x (u32 mlen | m | u32 slen | sig | u8 c
      | u32 plen | pkt | 16B tag)"""
import random, struct, sys
import gen_vectors as G
D = G.D


def main():
    name, N, seed, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), sys.argv[4]
    be, arg = G.backend(name, N)
    rng = random.Random(seed)
    N = min(N, len(be.sigs))
    with open(out, "wb") as f:
        fam = 0 if isinstance(be, D.Xmss) else 1
        f.write(b"DHTX" + bytes([fam]) + arg.encode().ljust(32, b"\0") + struct.pack("<I", len(be.pk)) + be.pk)
        f.write(struct.pack("<I", N))
        for i in range(N):
            m, s = be.msg(i), be.sigs[i]
            base = D.mu(i - 1, i) if i else be.H                 # a receiver that accepted i - 1
            c = min(be.H, base + rng.choice((0, 0, 0, 1, 3))) if rng.random() > 0.05 else be.H
            pkt = be.encode(be.parsed(i), c)
            tag = D._tag(i, be.sender_leaf(i))
            f.write(struct.pack("<I", len(m)) + m + struct.pack("<I", len(s)) + s + bytes([c])
                    + struct.pack("<I", len(pkt)) + pkt + tag)
    print(f"{name}: {N} signatures")


if __name__ == "__main__":
    main()

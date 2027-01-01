"""Runs the binding over the sender test vectors of c/tests/vectors: packets equal to the reference,
a full ACK session through the receiver, feedback tags, and forged feedback rejected.
usage: python test_dhbs.py [vector files]"""
import glob, os, struct, sys
import dhbs


def run(path):
    b = open(path, "rb").read()
    assert b[:4] == b"DHTX"
    fam, name = b[4], b[5:37].rstrip(b"\0").decode()
    pos = 37
    def take(k):
        nonlocal pos
        pos += k
        return b[pos - k:pos]
    def u32():
        return struct.unpack("<I", take(4))[0]
    pk = take(u32())
    P = dhbs.Params.xmss(name, pk) if fam == 0 else dhbs.Params.hss(pk)
    rx, tx = dhbs.Receiver(P), dhbs.Sender(P, dhbs.ACK)
    N, bad, tags = u32(), 0, {}
    for i in range(N):
        m = take(u32()); s = take(u32()); c = take(1)[0]; ref = take(u32()); tag = take(16)
        bad += P.index(s) != i or P.encode(s, c) != ref or P.sig_tag(s, m) != tag
        tags[i] = tag
        pkt = P.encode(s, tx.coverage(i))                  # the sender's own choice (ACK strategy)
        bad += rx.receive(pkt, m) != dhbs.ACCEPT
        fb = rx.feedback("A")
        bad += not tx.feedback(fb, i + 1, tags[dhbs.feedback_base(fb)])
        forged = fb[:9] + bytes(16)
        bad += tx.feedback(forged, i + 1, tags[dhbs.feedback_base(fb)])
    print(f"{os.path.basename(path):24s} {N} signatures, failures {bad}")
    return bad


if __name__ == "__main__":
    files = sys.argv[1:] or sorted(glob.glob(os.path.join(os.path.dirname(__file__), "..", "c", "tests", "vectors", "tx_*.bin")))
    fails = 0
    for f in files:
        fails += run(f)
    sys.exit(1 if fails else 0)

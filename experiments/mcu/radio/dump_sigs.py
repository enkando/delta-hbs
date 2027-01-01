"""Dumps real XMSS / XMSS^MT signatures in the hss_dump.exe file format, for the radio driver on the
IoT-LAB frontend. usage: python dump_sigs.py NAME N out.bin   (NAME e.g. XMSS-SHA2_10_256)"""
import os, struct, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import delta_hbs as D
name, N, out = sys.argv[1], int(sys.argv[2]), sys.argv[3]
be = D.Xmss(name, N)
with open(out, "wb") as f:
    f.write(struct.pack(">I", len(be.pk)) + be.pk + struct.pack(">II", len(be.sigs[0]), N))
    for m, s in zip(be.msgs, be.sigs):
        f.write(struct.pack(">I", len(m)) + m + s)
print(name, N, "signatures,", len(be.sigs[0]), "bytes each")

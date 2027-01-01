"""Signature files -> the backend interface that delta_hbs.Sender needs (parse and encode only).
Pure Python: runs on the IoT-LAB frontend without the verification libraries."""
import os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # delta_hbs.py in the repository
import delta_hbs as D


def _read(path):
    raw = open(path, "rb").read()
    lpk = struct.unpack(">I", raw[:4])[0]; pk = raw[4:4 + lpk]; off = 4 + lpk
    ls, N = struct.unpack(">II", raw[off:off + 8]); off += 8
    msgs, sigs = [], []
    for _ in range(N):
        ml = struct.unpack(">I", raw[off:off + 4])[0]; off += 4
        msgs.append(raw[off:off + ml]); off += ml; sigs.append(raw[off:off + ls]); off += ls
    return pk, msgs, sigs


class LightXmss:
    parsed, join, encode, msg = D.Xmss.parsed, D.Xmss.join, D.Xmss.encode, D.Xmss.msg
    def __init__(self, name, path):
        self.pk, self.msgs, self.sigs = _read(path)
        P = {"XMSS-SHA2_10_256": (1, 10, 4), "XMSSMT-SHA2_20/2_256": (2, 10, 3),
             "XMSSMT-SHA2_40/4_256": (4, 10, 5), "XMSSMT-SHA2_60/12_256": (12, 5, 8)}
        self.d, self.hp, self.ib = P[name]; self.n, self.W, self.H = 32, 2144, self.d * self.hp
        self.fmt = D.Format("xmss", self.d, self.hp, 32, 2144, ib=self.ib); self._cache = {}
        assert self.fmt.std == len(self.sigs[0]); self.fam, self.name = 0, name


class LightHss:
    parsed, join, encode, msg, _lms = D.Hss.parsed, D.Hss.join, D.Hss.encode, D.Hss.msg, D.Hss._lms
    def __init__(self, path):
        self.pk, self.msgs, self.sigs = _read(path)
        self.d = struct.unpack(">I", self.pk[:4])[0]; self.lmstype, self.otstype = self.pk[4:8], self.pk[8:12]
        lt, ot = struct.unpack(">I", self.lmstype)[0], struct.unpack(">I", self.otstype)[0]
        self.hp = {5: 5, 6: 10, 7: 15, 8: 20, 9: 25}[lt]; self.n = 32
        self.O = D.lmots_len(32, {1: 1, 2: 2, 3: 4, 4: 8}[ot]); self.H = self.d * self.hp
        self.fmt = D.Format("lms" if self.d == 1 else "hss", self.d, self.hp, 32, self.O, pub=56 if self.d > 1 else 0)
        self.ib = self.fmt.ib; self.lms_len = 8 + self.O + self.hp * 32; self._cache = {}
        assert len(self.sigs[0]) == 4 + self.d * self.lms_len + (self.d - 1) * 56; self.fam, self.name = 1, ""


def load(setname, d):
    table = {"XMSS 10": ("XMSS-SHA2_10_256", "xmss10.bin"), "XMSSMT 20/2": ("XMSSMT-SHA2_20/2_256", "xmssmt20_2.bin"),
             "XMSSMT 40/4": ("XMSSMT-SHA2_40/4_256", "xmssmt40_4.bin"), "XMSSMT 60/12": ("XMSSMT-SHA2_60/12_256", "xmssmt60_12.bin"),
             "LMS H10": (None, "lms_h10_w8.bin"), "HSS 2xH10": (None, "hss_2xh10_w8.bin"), "HSS 4xH5": (None, "hss_4xh5_w8.bin")}
    name, f = table[setname]
    return LightXmss(name, os.path.join(d, f)) if name else LightHss(os.path.join(d, f))

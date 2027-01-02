"""Delta-HBS reference code: packet formats, receivers, sender strategies and a channel simulator.

Backends (same receiver code for all three):
  Xmss  real XMSS / XMSS^MT signatures, through the xmss_prims shared library (XMSS reference implementation)
  Hss   real LMS / HSS signatures from hss_dump files, through the hss_prims shared library (Cisco hash-sigs)
  Sym   ideal-hash model: values are symbols, any wrong input yields a fresh symbol. Used for large
        simulations; cross-checked against the real backends (exp_real.py).

Receivers:
  Compact  Algorithm 1 of the paper: per-layer path + ancestors, verify-then-commit.
  Pool     candidate-pool receiver: keeps every verified node, buffers packets it cannot decode yet and
           uses their (unverified) nodes as candidates; a node is committed only as part of a
           computation that ends in an already verified node. Verified data is always tried first.
"""
import ctypes, hashlib, os, random, struct
from collections import defaultdict

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(HERE, "build")
BUILD = os.environ.get("DHBS_BUILD", BUILD)
if hasattr(os, "add_dll_directory"):                      # Windows: the library and its MinGW runtime
    for _d in [BUILD] + os.environ.get("DHBS_DLL_PATH", "C:/msys64/ucrt64/bin").split(os.pathsep):
        if os.path.isdir(_d):
            os.add_dll_directory(_d)


def _lib(name):
    """Loads build/<name>.dll (Windows) or build/lib<name>.so / .dylib."""
    for f in (name + ".dll", "lib" + name + ".so", "lib" + name + ".dylib"):
        p = os.path.join(BUILD, f)
        if os.path.exists(p):
            return ctypes.CDLL(p)
    raise FileNotFoundError(f"{name}: build the native libraries first (make -C c libs)")


def mu(b, i):
    """Highest bit in which leaf indices b and i differ (-1 if equal)."""
    return (b ^ i).bit_length() - 1


def u32(x):
    return struct.pack(">I", x)


class Pkt:
    __slots__ = ("c", "idx", "r", "layers")

    def __init__(self, c, idx, r, layers):
        self.c, self.idx, self.r, self.layers = c, idx, r, layers   # layers[l] = [ots, nodes, pub]


# ------------------------------------------------------------------ formats (sizes in bytes)
class Format:
    """Sizes of standard signatures and Delta-HBS packets.
    fam 'xmss': idx(ib) | r(n) | d x (WOTS+ | path)              packet: c | idx | r | layers 0..G
    fam 'hss' : Nspk | d x (q | LM-OTS | type | path) + pubs     packet: c | idx | layers G..0 (+pubs)
    fam 'lms' : q | LM-OTS | type | path                          packet: c | idx | layer 0"""

    def __init__(self, fam, d, hp, n, ots, ib=None, pub=0, label=""):
        self.fam, self.d, self.hp, self.n, self.ots, self.pub, self.label = fam, d, hp, n, ots, pub, label
        self.H = d * hp
        self.ib = ib if ib is not None else (self.H + 7) // 8
        self.L = ots if fam == "xmss" else 8 + ots          # per-layer signature part without path
        if fam == "xmss":
            self.std = self.ib + n + d * (self.L + hp * n)
        elif fam == "lms":
            self.std = self.L + hp * n
        else:
            self.std = 4 + d * (self.L + hp * n) + (d - 1) * pub

    def G(self, c):
        return min(c // self.hp, self.d - 1)

    def size(self, c):
        G = self.G(c)
        base = 1 + self.ib + (self.n if self.fam == "xmss" else 0)
        return base + (G + 1) * self.L + c * self.n + G * self.pub

    def layout(self, c):
        """Field map of a packet, for symbolic tampering: list of (name, layer, j, nbytes)."""
        G = self.G(c)
        f = [("c", -1, 0, 1), ("idx", -1, 0, self.ib)]
        if self.fam == "xmss":
            f.append(("r", -1, 0, self.n))
        for l in range(G + 1):
            f.append(("ots", l, 0, self.L))
            nn = self.hp if (l < G or c == self.H) else c - G * self.hp
            f += [("node", l, j, self.n) for j in range(nn)]
            if l >= 1 and self.pub:
                f.append(("pub", l, 0, self.pub))
        return f


def lmots_len(n, w):
    import math
    u = math.ceil(8 * n / w)
    v = math.ceil((math.floor(math.log2(u * (2 ** w - 1))) + 1) / w)
    return 4 + n + (u + v) * n


FORMATS = {   # the seven parameter sets of the paper
    "XMSS 10":       Format("xmss", 1, 10, 32, 2144, ib=4, label="XMSS-SHA2\\_10\\_256"),
    "XMSSMT 20/2":   Format("xmss", 2, 10, 32, 2144, ib=3, label="XMSSMT-SHA2\\_20/2\\_256"),
    "XMSSMT 40/4":   Format("xmss", 4, 10, 32, 2144, ib=5, label="XMSSMT-SHA2\\_40/4\\_256"),
    "XMSSMT 60/12":  Format("xmss", 12, 5, 32, 2144, ib=8, label="XMSSMT-SHA2\\_60/12\\_256"),
    "LMS H10":       Format("lms", 1, 10, 32, lmots_len(32, 8), label="LMS H10, W8, $n=32$"),
    "HSS 2xH10":     Format("hss", 2, 10, 32, lmots_len(32, 8), pub=56, label="HSS $2\\times$H10, W8, $n=32$"),
    "HSS 4xH5":      Format("hss", 4, 5, 32, lmots_len(32, 8), pub=56, label="HSS $4\\times$H5, W8, $n=32$"),
    "HSS 4xH15 n24": Format("hss", 4, 15, 24, lmots_len(24, 8), pub=48, label="HSS $4\\times$H15, W8, $n=24$"),
}


# ------------------------------------------------------------------ backends
class Backend:
    has_ctx = False

    def tamper(self, data, rng):
        """Flip one random bit of a serialized packet."""
        b = bytearray(data)
        pos = rng.randrange(len(b))
        b[pos] ^= 1 << rng.randrange(8)
        return bytes(b)

    def bogus(self, i, c, rng):
        """A forged packet for index i: genuine header, random OTS signatures, nodes and pubs."""
        p = self.parsed(i)
        G = self.fmt.G(c)
        layers = []
        for l in range(G + 1):
            ots, path, pub = p["layers"][l]
            fake = ots[:4] + self._rand(len(ots) - 4) if isinstance(ots, bytes) else self._rand(0)
            layers.append([fake, [self._rand(self.fmt.n) for _ in path], pub])
        return self.encode({"idx": i, "r": p["r"], "layers": layers}, c)


class Xmss(Backend):
    def __init__(self, name, N, seed=1):
        L = _lib("xmss_prims")
        assert L.xp_init(name.encode()) == 0, name
        o = (ctypes.c_int * 9)()
        L.xp_sizes(o)
        n, d, hp, H, W, ib, sb, pkb, _ = list(o)
        self.lib, self.name, self.n, self.d, self.hp, self.H, self.W, self.ib = L, name, n, d, hp, H, W, ib
        self.fmt = Format("xmss", d, hp, n, W, ib=ib)
        assert self.fmt.std == sb
        L.xp_leaf.argtypes = [ctypes.c_char_p, ctypes.c_uint, ctypes.c_ulonglong, ctypes.c_uint,
                              ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
        L.xp_parent.argtypes = [ctypes.c_char_p, ctypes.c_uint, ctypes.c_ulonglong, ctypes.c_uint, ctypes.c_uint,
                                ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p]
        L.xp_digest.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulonglong,
                                ctypes.c_char_p, ctypes.c_ulonglong]
        L.xp_sign.argtypes = [ctypes.c_char_p, ctypes.c_ulonglong, ctypes.c_char_p]
        L.xp_verify.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_ulonglong, ctypes.c_char_p]
        L.xp_keypair.argtypes = [ctypes.c_ulonglong, ctypes.c_char_p]
        pk = ctypes.create_string_buffer(pkb)
        assert L.xp_keypair(seed, pk) == 0
        self.pk = pk.raw
        self.top_root, self.seed = self.pk[4:4 + n], self.pk[4 + n:4 + 2 * n]
        self.top_ctx = None
        self.out = ctypes.create_string_buffer(n)
        buf = ctypes.create_string_buffer(sb)
        self.msgs, self.sigs = [], []
        for i in range(N):
            m = b"telemetry record %d" % i
            assert L.xp_sign(m, len(m), buf) == 0
            self.msgs.append(m)
            self.sigs.append(buf.raw)
        self._cache = {}

    def _rand(self, k):
        return os.urandom(k)

    def msg(self, i):
        return self.msgs[i]

    def parsed(self, i):
        if i in self._cache:
            return self._cache[i]
        s, n, ib, W, hp = self.sigs[i], self.n, self.ib, self.W, self.hp
        idx = int.from_bytes(s[:ib], "big")
        assert idx == i
        r, off, layers = s[ib:ib + n], ib + n, []
        for l in range(self.d):
            ots = s[off:off + W]
            path = [s[off + W + j * n: off + W + (j + 1) * n] for j in range(hp)]
            layers.append([ots, path, None])
            off += W + hp * n
        p = {"idx": idx, "r": r, "layers": layers}
        if len(self._cache) < 4096:
            self._cache[i] = p
        return p

    def join(self, idx, r, layers):
        return idx.to_bytes(self.ib, "big") + r + b"".join(o + b"".join(p) for o, p, _ in layers)

    def encode(self, p, c):
        G, out = self.fmt.G(c), [bytes([c]), p["idx"].to_bytes(self.ib, "big"), p["r"]]
        for l in range(G + 1):
            ots, path, _ = p["layers"][l]
            nn = self.hp if (l < G or c == self.H) else c - G * self.hp
            out.append(ots)
            out += path[:nn]
        return b"".join(out)

    def decode(self, b):
        if not b:
            return None
        c = b[0]
        if c > self.H or len(b) != self.fmt.size(c):
            return None
        ib, n, W, hp, G = self.ib, self.n, self.W, self.hp, self.fmt.G(c)
        idx = int.from_bytes(b[1:1 + ib], "big")
        if idx >= 1 << self.H:
            return None
        r, off, layers = b[1 + ib:1 + ib + n], 1 + ib + n, []
        for l in range(G + 1):
            nn = hp if (l < G or c == self.H) else c - G * hp
            ots = b[off:off + W]
            off += W
            layers.append([ots, [b[off + j * n:off + (j + 1) * n] for j in range(nn)], None])
            off += nn * n
        return Pkt(c, idx, r, layers)

    def msg0(self, pkt, M):
        self.lib.xp_digest(self.out, pkt.r, self.top_root, pkt.idx, M, len(M))
        return self.out.raw

    def leaf(self, l, t, pos, ots, msg, ctx):
        self.lib.xp_leaf(self.out, l, t, pos, ots, msg, self.seed)
        return self.out.raw

    def parent(self, l, t, j, k, left, right, ctx):
        self.lib.xp_parent(self.out, l, t, j, k, left, right, self.seed)
        return self.out.raw

    def upper_msg(self, root, ctx):
        return root

    def pub_ok(self, pub, root):
        return True

    def pub_ctx(self, pub):
        return None

    def pub_bytes(self, ctx, root):
        return None

    def verify_std(self, sig, M):
        return self.lib.xp_verify(sig, M, len(M), self.pk) == 0

    def sender_leaf(self, i):
        p = self.parsed(i)
        pk = Pkt(self.H, i, p["r"], p["layers"])
        return self.leaf(0, i >> self.hp, i & ((1 << self.hp) - 1), p["layers"][0][0], self.msg0(pk, self.msgs[i]), None)


class Hss(Backend):
    has_ctx = True

    def __init__(self, path):
        L = _lib("hss_prims")
        L.hp_lmots_kc.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_uint, ctypes.c_char_p, ctypes.c_size_t,
                                  ctypes.c_char_p, ctypes.c_size_t, ctypes.c_uint]
        L.hp_verify.argtypes = [ctypes.c_char_p, ctypes.c_char_p, ctypes.c_size_t, ctypes.c_char_p, ctypes.c_size_t]
        self.lib = L
        raw = open(path, "rb").read()
        lpk = struct.unpack(">I", raw[:4])[0]
        self.pk = raw[4:4 + lpk]
        off = 4 + lpk
        self.hsslen, N = struct.unpack(">II", raw[off:off + 8])
        off += 8
        self.d = struct.unpack(">I", self.pk[:4])[0]
        self.lmstype, self.otstype = self.pk[4:8], self.pk[8:12]
        lt, ot = struct.unpack(">I", self.lmstype)[0], struct.unpack(">I", self.otstype)[0]
        self.hp = {5: 5, 6: 10, 7: 15, 8: 20, 9: 25}[lt]
        self.ot = ot
        self.n = 32
        self.O = lmots_len(32, {1: 1, 2: 2, 3: 4, 4: 8}[ot])
        self.H = self.d * self.hp
        fam = "lms" if self.d == 1 else "hss"
        self.fmt = Format(fam, self.d, self.hp, 32, self.O, pub=56 if self.d > 1 else 0)
        self.ib = self.fmt.ib
        self.lms_len = 8 + self.O + self.hp * 32
        assert self.hsslen == 4 + self.d * self.lms_len + (self.d - 1) * 56
        self.top_ctx, self.top_root = self.pk[12:28], self.pk[28:60]
        self.msgs, self.sigs = [], []
        for _ in range(N):
            ml = struct.unpack(">I", raw[off:off + 4])[0]
            off += 4
            self.msgs.append(raw[off:off + ml])
            off += ml
            self.sigs.append(raw[off:off + self.hsslen])
            off += self.hsslen
        self.kc = ctypes.create_string_buffer(32)
        self._cache = {}

    def _rand(self, k):
        return os.urandom(k)

    def msg(self, i):
        return self.msgs[i]

    def parsed(self, i):
        if i in self._cache:
            return self._cache[i]
        s, hp, d, O = self.sigs[i], self.hp, self.d, self.O
        off, layers, idx = 4, [None] * d, 0
        for v in range(d):
            l = d - 1 - v
            q = struct.unpack(">I", s[off:off + 4])[0]
            ots = s[off + 4:off + 4 + O]
            po = off + 8 + O
            path = [s[po + j * 32:po + (j + 1) * 32] for j in range(hp)]
            off += self.lms_len
            pub = None
            if v < d - 1:
                pub = s[off:off + 56]
                off += 56
            layers[l] = [ots, path, None]
            if l >= 1:
                layers[l][2] = pub
            idx |= q << (l * hp)
        assert idx == i, (idx, i)
        p = {"idx": idx, "r": None, "layers": layers}
        if len(self._cache) < 4096:
            self._cache[i] = p
        return p

    def _lms(self, l, idx, ots, path):
        q = (idx >> (l * self.hp)) & ((1 << self.hp) - 1)
        return u32(q) + ots + self.lmstype + b"".join(path)

    def join(self, idx, r, layers):
        out = [u32(self.d - 1)]
        for l in range(self.d - 1, -1, -1):
            ots, path, pub = layers[l]
            out.append(self._lms(l, idx, ots, path))
            if l >= 1:
                out.append(pub)
        return b"".join(out)

    def encode(self, p, c):
        G, out = self.fmt.G(c), [bytes([c]), p["idx"].to_bytes(self.ib, "big")]
        for l in range(G, -1, -1):
            ots, path, pub = p["layers"][l]
            nn = self.hp if (l < G or c == self.H) else c - G * self.hp
            out.append(self._lms(l, p["idx"], ots, path[:nn]))
            if l >= 1:
                out.append(pub)
        return b"".join(out)

    def decode(self, b):
        if not b:
            return None
        c = b[0]
        if c > self.H or len(b) != self.fmt.size(c):
            return None
        hp, O, G, ib = self.hp, self.O, self.fmt.G(c), self.ib
        idx = int.from_bytes(b[1:1 + ib], "big")
        if idx >= 1 << self.H:
            return None
        off, layers = 1 + ib, [None] * (G + 1)
        for l in range(G, -1, -1):
            nn = hp if (l < G or c == self.H) else c - G * hp
            q = struct.unpack(">I", b[off:off + 4])[0]
            ots = b[off + 4:off + 4 + O]
            if q != (idx >> (l * hp)) & ((1 << hp) - 1) or b[off + 4 + O:off + 8 + O] != self.lmstype \
                    or ots[:4] != self.otstype:
                return None
            po = off + 8 + O
            nodes = [b[po + j * 32:po + (j + 1) * 32] for j in range(nn)]
            off = po + nn * 32
            pub = None
            if l >= 1:
                pub = b[off:off + 56]
                off += 56
                if pub[:4] != self.lmstype or pub[4:8] != self.otstype:
                    return None
            layers[l] = [ots, nodes, pub]
        return Pkt(c, idx, None, layers)

    def msg0(self, pkt, M):
        return M

    def leaf(self, l, t, pos, ots, msg, I):
        if self.lib.hp_lmots_kc(self.kc, I, pos, msg, len(msg), ots, len(ots), self.ot) != 0:
            return hashlib.sha256(b"invalid" + ots).digest()
        return hashlib.sha256(I + u32((1 << self.hp) + pos) + b"\x82\x82" + self.kc.raw).digest()

    def parent(self, l, t, j, k, left, right, I):
        return hashlib.sha256(I + u32((1 << (self.hp - j - 1)) + k) + b"\x83\x83" + left + right).digest()

    def upper_msg(self, root, I):
        return self.lmstype + self.otstype + I + root

    def pub_ok(self, pub, root):
        return pub is not None and pub[24:56] == root

    def pub_ctx(self, pub):
        return pub[8:24]

    def pub_bytes(self, ctx, root):
        return self.lmstype + self.otstype + ctx + root

    def verify_std(self, sig, M):
        return self.lib.hp_verify(self.pk, M, len(M), sig, len(sig)) == 0

    def sender_leaf(self, i):
        p = self.parsed(i)
        I = self.top_ctx if self.d == 1 else self.pub_ctx(p["layers"][1][2])
        return self.leaf(0, i >> self.hp, i & ((1 << self.hp) - 1), p["layers"][0][0], self.msgs[i], I)


class Sym(Backend):
    """Ideal-hash model of any format: symbols instead of hash values."""
    has_ctx = False

    def __init__(self, fmt):
        self.fmt, self.d, self.hp, self.H, self.n = fmt, fmt.d, fmt.hp, fmt.H, fmt.n
        self.top_root, self.top_ctx = ("n", fmt.d - 1, fmt.hp, 0), None
        self.cnt = 0

    def _bad(self):
        self.cnt += 1
        return ("x", self.cnt)

    def _rand(self, k):
        return self._bad()

    def msg(self, i):
        return ("M", i)

    def parsed(self, i):
        hp = self.hp
        layers = []
        for l in range(self.d):
            gp = i >> (l * hp)
            layers.append([("o", l, gp), [("n", l, j, (gp >> j) ^ 1) for j in range(hp)], ("p", l) if l else None])
        return {"idx": i, "r": ("r", i), "layers": layers}

    def encode(self, p, c):
        G = self.fmt.G(c)
        layers = []
        for l in range(G + 1):
            ots, path, pub = p["layers"][l]
            nn = self.hp if (l < G or c == self.H) else c - G * self.hp
            layers.append([ots, list(path[:nn]), pub])
        return Pkt(c, p["idx"], p["r"], layers)

    def decode(self, pkt):
        return pkt

    def tamper(self, pkt, rng):
        """Corrupt the field that contains a uniformly chosen byte of the serialized packet."""
        lay = self.fmt.layout(pkt.c)
        tot = sum(f[3] for f in lay)
        x = rng.randrange(tot)
        for name, l, j, nb in lay:
            if x < nb:
                break
            x -= nb
        q = Pkt(pkt.c, pkt.idx, pkt.r, [[o, list(nd), pb] for o, nd, pb in pkt.layers])
        if name == "c":
            return None                                   # length no longer matches: parse fails
        if name == "idx":
            q.idx ^= 1 << rng.randrange(8 * self.fmt.ib)
            return None if q.idx >= 1 << self.H else q
        if name == "r":
            q.r = self._bad()
        elif name == "ots":
            q.layers[l][0] = self._bad()
        elif name == "node":
            q.layers[l][1][j] = self._bad()
        else:
            q.layers[l][2] = self._bad()
        return q

    def msg0(self, pkt, M):
        return ("d", pkt.idx, pkt.r, M)

    def leaf(self, l, t, pos, ots, msg, ctx):
        gp = (t << self.hp) | pos
        want = ("d", gp, ("r", gp), ("M", gp)) if l == 0 else ("n", l - 1, self.hp, gp)
        return ("n", l, 0, gp) if ots == ("o", l, gp) and msg == want else self._bad()

    def parent(self, l, t, j, k, left, right, ctx):
        K = (t << (self.hp - j - 1)) | k
        if left == ("n", l, j, 2 * K) and right == ("n", l, j, 2 * K + 1):
            return ("n", l, j + 1, K)
        return self._bad()

    def upper_msg(self, root, ctx):
        return root

    def pub_ok(self, pub, root):
        return pub is None or pub[0] == "p"

    def pub_ctx(self, pub):
        return None

    def pub_bytes(self, ctx, root):
        return None

    def join(self, idx, r, layers):
        return (idx, r, layers)

    def verify_std(self, sig, M):
        idx, r, layers = sig
        if M != ("M", idx) or r != ("r", idx):
            return False
        g = self.parsed(idx)["layers"]
        return all(layers[l][0] == g[l][0] and list(layers[l][1]) == g[l][1] for l in range(self.d))

    def sender_leaf(self, i):
        return ("n", 0, 0, i)


# ------------------------------------------------------------------ receivers
def _tag(b, leaf):
    """Proof-carrying feedback tag: only a party that verified signature b knows its leaf."""
    v = leaf if isinstance(leaf, bytes) else repr(leaf).encode()
    return hashlib.sha256(b"DHBS-ACK" + b.to_bytes(8, "big") + v).digest()[:16]


class Compact:
    """Algorithm 1: compact per-layer state, verify-then-commit."""

    def __init__(self, be, audit=False):
        d = be.d
        self.be, self.b, self.P, self.Q, self.C = be, None, [None] * d, [None] * d, [None] * d
        self.ots_count, self.audit, self.full, self.audit_fail = 0, audit, None, 0
        self.on_late = None

    def base(self):
        return self.b

    def leaf_of_base(self):
        return self.Q[0][0] if self.b is not None else None

    def state_bytes(self):
        be = self.be
        return be.d * (2 * be.hp + 1) * be.fmt.n + (16 * be.d if be.has_ctx else 0)

    def receive(self, pkt, M, pid=None):
        if pkt is None:
            return "reject"
        be, hp, d, H = self.be, self.be.hp, self.be.d, self.be.H
        c, i = pkt.c, pkt.idx
        full = c == H
        if not full and (self.b is None or i == self.b or mu(self.b, i) > c):
            return "missing"
        G = be.fmt.G(c)
        m = mu(self.b, i) if (self.b is not None and self.b != i) else -1
        msg = be.msg0(pkt, M)
        nP, nQ, nC = {}, {}, {}
        root = prev_root = prev_ctx = None
        for l in range(G + 1):
            gp = i >> (l * hp)
            t, pos = gp >> hp, gp & ((1 << hp) - 1)
            ots, nodes, pub = pkt.layers[l]
            if be.has_ctx:
                if l == d - 1:
                    ctx = be.top_ctx
                elif l < G or full:
                    ctx = be.pub_ctx(pkt.layers[l + 1][2])
                else:
                    ctx = self.C[l]
            else:
                ctx = None
            if l >= 1:
                if not be.pub_ok(pub, prev_root):
                    return "reject"
                msg = be.upper_msg(prev_root, prev_ctx)
            y = be.leaf(l, t, pos, ots, msg, ctx)
            self.ots_count += 1
            path = []
            for j in range(hp):
                if j < len(nodes):
                    path.append(nodes[j])
                elif l * hp + j == m:
                    path.append(self.Q[l][j])
                else:
                    path.append(self.P[l][j])
            anc = [y]
            for j in range(hp):
                k = pos >> j
                a, s = anc[j], path[j]
                anc.append(be.parent(l, t, j, k >> 1, a, s, ctx) if k & 1 == 0 else be.parent(l, t, j, k >> 1, s, a, ctx))
            root = anc[hp]
            nP[l], nQ[l], nC[l] = path, anc, ctx
            prev_root, prev_ctx = root, ctx
        if root != (be.top_root if full else self.Q[G][hp]):
            return "reject"
        if self.audit:
            layers = []
            for l in range(d):
                if l <= G:
                    pub = pkt.layers[l][2] if l >= 1 else None
                    layers.append([pkt.layers[l][0], nP[l], pub])
                else:
                    layers.append(self.full[l])
            if not be.verify_std(be.join(i, pkt.r, layers), M):
                self.audit_fail += 1
            self.full = layers
        for l in range(G + 1):
            self.P[l], self.Q[l], self.C[l] = nP[l], nQ[l], nC[l]
        self.b = i
        return "accept"


class Pool:
    """Candidate-pool receiver (see module docstring)."""

    def __init__(self, be, bufmax=32, window=64, audit=False, budget=None, prune=True):
        self.be, self.bufmax, self.window, self.audit, self.prune = be, bufmax, window, audit, prune and not audit
        d, hp = be.d, be.hp
        self.ver = {("n", d - 1, hp, 0): be.top_root}
        if be.has_ctx:
            self.ver[("I", d - 1, 0)] = be.top_ctx
        self.cand, self.bysrc = {}, defaultdict(list)
        self.buf = []                      # (pid, pkt, M)
        self.vmax, self.ots_count, self.audit_fail, self.max_state = None, 0, 0, 0
        self.budget = budget if budget is not None else 4 * hp
        self.on_late = None                # callback(pid) for packets accepted from the buffer
        self.n_commit, self.last_used = 0, set()
        self._leaves = {}                  # cache of leaf computations (OTS verifications)

    def _leaf(self, l, t, pos, ots, msg, ctx):
        key = (l, t, pos, ots, msg, ctx)
        v = self._leaves.get(key)
        if v is None:
            if len(self._leaves) > 4 * self.bufmax + 64:
                self._leaves.clear()
            v = self._leaves[key] = self.be.leaf(l, t, pos, ots, msg, ctx)
            self.ots_count += 1
        return v

    def base(self):
        return self.vmax

    def leaf_of_base(self):
        return self.ver.get(("n", 0, 0, self.vmax)) if self.vmax is not None else None

    def state_bytes(self):
        be, s = self.be, 0
        for k in self.ver:
            s += be.fmt.n if k[0] == "n" else (be.fmt.L if k[0] == "o" else 16)
        return s

    # -- one verification attempt; returns (result, commit dict, used candidate sources)
    def _attempt(self, pkt, M, use_cand):
        be, hp, d = self.be, self.be.hp, self.be.d
        i, c = pkt.idx, pkt.c
        G = be.fmt.G(c)
        local, claims = {}, {}
        for l in range(G + 1):
            gp = i >> (l * hp)
            ots, nodes, pub = pkt.layers[l]
            local[("o", l, gp)] = ots
            for j, v in enumerate(nodes):
                local[("n", l, j, (gp >> j) ^ 1)] = v
            if l >= 1:
                claims[("n", l - 1, hp, gp)] = pub
                if be.has_ctx and pub is not None:
                    local[("I", l - 1, gp)] = be.pub_ctx(pub)
        ver, cand, used = self.ver, self.cand, set()
        if be.has_ctx:   # a tree keeps the identifier it was verified with (Theorem 2): a packet may not replace it
            for k, v in local.items():
                if k[0] == "I" and k in ver and ver[k] != v:
                    return "reject", None, used
        budget = [self.budget]

        def get(key):
            v = local.get(key)
            if v is not None:
                return v, {key: v}
            v = ver.get(key)
            if v is not None:
                return v, {}
            if use_cand:
                e = cand.get(key)
                if e is not None:
                    used.add(e[1])
                    return e[0], {key: e[0]}
            if key[0] == "n" and key[2] > 0 and budget[0] > 0:
                budget[0] -= 1
                _, l, j, K = key
                a, ia = get(("n", l, j - 1, 2 * K))
                if a is None:
                    return None, None
                b, ibb = get(("n", l, j - 1, 2 * K + 1))
                if b is None:
                    return None, None
                t = K >> (hp - j)
                ctx, ic = (get(("I", l, t)) if be.has_ctx else (None, {}))
                if be.has_ctx and ctx is None:
                    return None, None
                v = be.parent(l, t, j - 1, K & ((1 << (hp - j)) - 1), a, b, ctx)
                # only the computed node is committed (it is a sibling on the accepted chain);
                # its children stay as they were (verified or candidates), so every committed value
                # lies on the authentication chain of an accepted signature (Theorem 2)
                return v, {key: v}
            return None, None

        commit = {}
        msg = be.msg0(pkt, M)
        prev_root = prev_ctx = None
        for l in range(d):
            gp = i >> (l * hp)
            t, pos = gp >> hp, gp & ((1 << hp) - 1)
            if be.has_ctx:
                ctx, it = get(("I", l, t))
                if ctx is None:
                    return "missing", None, used
                commit.update(it)
            else:
                ctx = None
            if l == 0:
                ots = local[("o", 0, i)]           # every packet carries its own layer-0 OTS: not stored
            else:
                cl = claims.get(("n", l - 1, hp, gp), None)
                if ("n", l - 1, hp, gp) in claims and not be.pub_ok(cl, prev_root):
                    return "reject", None, used
                msg = be.upper_msg(prev_root, prev_ctx)
                ots, it = get(("o", l, gp))
                if ots is None:
                    return "missing", None, used
                commit.update(it)
                commit[("o", l, gp)] = ots
            cur = self._leaf(l, t, pos, ots, msg, ctx)
            key = ("n", l, 0, gp)
            vv = ver.get(key)
            if vv is not None:
                return ("accept", commit, used) if vv == cur else ("reject", None, used)
            commit[key] = cur
            for j in range(hp):
                K = gp >> j
                sib, it = get(("n", l, j, K ^ 1))
                if sib is None:
                    return "missing", None, used
                commit.update(it)
                if K & 1 == 0:
                    cur = be.parent(l, t, j, (K >> 1) & ((1 << (hp - j - 1)) - 1), cur, sib, ctx)
                else:
                    cur = be.parent(l, t, j, (K >> 1) & ((1 << (hp - j - 1)) - 1), sib, cur, ctx)
                key = ("n", l, j + 1, K >> 1)
                vv = ver.get(key)
                if vv is not None:
                    return ("accept", commit, used) if vv == cur else ("reject", None, used)
                commit[key] = cur
            prev_root, prev_ctx = cur, ctx
        return "reject", None, used

    def _try(self, pkt, M):
        r, com, _ = self._attempt(pkt, M, False)
        if r != "missing":
            return r, com
        r, com, used = self._attempt(pkt, M, True)
        if r == "reject":                  # an unverified candidate is inconsistent: drop its sources
            for src in used:
                self._drop_src(src)
            return "missing", None
        return r, com

    def _drop_src(self, src):
        for key in self.bysrc.pop(src, []):
            e = self.cand.get(key)
            if e is not None and e[1] == src:
                del self.cand[key]
        self.buf = [e for e in self.buf if e[0] != src]

    def _commit(self, com, pkt, M):
        self.ver.update(com)
        i = pkt.idx
        if self.vmax is None or i > self.vmax:
            self.vmax = i
        if self.audit:
            be, hp = self.be, self.be.hp
            layers = []
            for l in range(be.d):
                gp = i >> (l * hp)
                ots = pkt.layers[0][0] if l == 0 else self.ver.get(("o", l, gp))
                path = [self.ver.get(("n", l, j, (gp >> j) ^ 1)) for j in range(hp)]
                pub = None
                if l >= 1 and be.has_ctx:
                    pub = be.pub_bytes(self.ver.get(("I", l - 1, gp)), self.ver.get(("n", l - 1, hp, gp)))
                elif l >= 1:
                    pub = ("p", l)
                layers.append([ots, path, pub])
            ok = all(x[0] is not None and None not in x[1] for x in layers) and \
                be.verify_std(be.join(i, pkt.r, layers), M)
            self.audit_fail += not ok
        self.n_commit += 1
        if self.prune and self.n_commit % 16 == 0:
            self._prune()
        if self.prune:
            self.max_state = max(self.max_state, self.state_bytes())

    def _prune(self):
        be, hp, v, lo_keep = self.be, self.be.hp, self.vmax, self.vmax - self.window
        keep = {}
        for k, val in self.ver.items():
            if k[0] == "n":
                _, l, j, K = k
                sh = l * hp + j
                vk = v >> sh
                if K == vk or K == vk ^ 1 or ((K + 1) << sh) - 1 >= lo_keep:
                    keep[k] = val
            elif k[0] == "o":
                _, l, gp = k
                sh = l * hp
                if gp == v >> sh or ((gp + 1) << sh) - 1 >= lo_keep:
                    keep[k] = val
            else:
                _, l, t = k
                sh = (l + 1) * hp
                if t == v >> sh or ((t + 1) << sh) - 1 >= lo_keep:
                    keep[k] = val
        if be.has_ctx:   # the identifier of a tree stays while any of its nodes stays
            for k in list(keep):
                if k[0] == "n":
                    _, l, j, K = k
                    ik = ("I", l, K >> (hp - j))
                    if ik in self.ver:
                        keep[ik] = self.ver[ik]
        self.ver = keep

    def _buffer(self, pid, pkt, M):
        if len(self.buf) >= self.bufmax:
            self._drop_src(self.buf[0][0])
        self.buf.append((pid, pkt, M))
        be, hp = self.be, self.be.hp
        i, G = pkt.idx, be.fmt.G(pkt.c)
        items = {}
        for l in range(G + 1):
            gp = i >> (l * hp)
            ots, nodes, pub = pkt.layers[l]
            if l >= 1:
                items[("o", l, gp)] = ots
            for j, v in enumerate(nodes):
                items[("n", l, j, (gp >> j) ^ 1)] = v
            if l >= 1 and be.has_ctx and pub is not None:
                items[("I", l - 1, gp)] = be.pub_ctx(pub)
        ctx = None
        if be.has_ctx:
            ctx = items.get(("I", 0, i >> hp)) or self.ver.get(("I", 0, i >> hp))
            e = self.cand.get(("I", 0, i >> hp))
            if ctx is None and e is not None:
                ctx = e[0]
        if ctx is not None or not be.has_ctx:
            items[("n", 0, 0, i)] = self._leaf(0, i >> hp, i & ((1 << hp) - 1), pkt.layers[0][0], be.msg0(pkt, M), ctx)
        for k, v in items.items():
            if k not in self.ver:
                self.cand[k] = (v, pid)
                self.bysrc[pid].append(k)

    def _drain(self):
        progress = True
        while progress and self.buf:
            progress = False
            for e in list(self.buf):
                if e not in self.buf:
                    continue
                pid, pkt, M = e
                r, com = self._try(pkt, M)
                if r == "accept":
                    self._drop_src(pid)
                    self._commit(com, pkt, M)
                    if self.on_late:
                        self.on_late(pid)
                    progress = True
                elif r == "reject":
                    self._drop_src(pid)

    def receive(self, pkt, M, pid=None):
        if pkt is None or not (0 <= pkt.idx < 1 << self.be.H):
            return "reject"
        r, com = self._try(pkt, M)
        if r == "accept":
            self._commit(com, pkt, M)
            self._drain()
            return "accept"
        if r == "missing":
            self._buffer(pid, pkt, M)
            return "missing"
        return "reject"


# ------------------------------------------------------------------ sender
class Sender:
    """Chooses the coverage of each packet. Strategies: full, delta, window w, ruler a, key K,
    nack, ack k, adaptive R (receiver reports every R packets + NACK; window chosen from the reports)."""

    def __init__(self, be, strat, arg=None, policy="latest", tags=True, fb_delay=2):
        self.be, self.strat, self.arg, self.policy, self.tags = be, strat, arg, policy, tags
        self.base, self.nack, self.w, self.fb_delay = None, None, 1, fb_delay
        self.forged_rejected, self.reports = 0, []
        self._leaf = {}
        self._avg = {}

    def coverage(self, i):
        H, st = self.be.H, self.strat
        if i == 0 or st == "full":
            return H
        if st == "delta":
            return mu(i - 1, i)
        if st == "window":
            return mu(max(0, i - self.arg), i)
        if st == "ruler":
            return mu(max(0, i - self.arg * (i & -i)), i)
        if st == "key":
            return H if i % self.arg == 0 else mu(i - 1, i)
        c = mu(i - 1, i)
        if st == "ack":
            c = mu(self.base if self.base is not None else 0, i)
        if st == "adaptive":
            c = mu(max(0, i - self.w), i)
            if self.base is not None:
                c = min(c, mu(self.base, i))
        if self.nack is not None:
            c = max(c, mu(self.nack, i))
            self.nack = None
        return c

    def leaf(self, b):
        if b not in self._leaf:
            self._leaf[b] = self.be.sender_leaf(b)
        return self._leaf[b]

    def on_feedback(self, fb, now):
        kind, b, tag, extra = fb
        if b < 0 or b >= now:
            self.forged_rejected += 1
            return
        if self.tags and tag != _tag(b, self.leaf(b)):
            self.forged_rejected += 1
            return
        if self.policy == "latest" or self.base is None:
            self.base = b
        else:
            self.base = max(self.base, b)
        if kind == "nack":
            self.nack = b
        if kind == "report":
            self.reports = (self.reports + [extra])[-8:]
            self._adapt(now)

    def _avg_size(self, w, at):
        key = (w, at >> 12)
        if key not in self._avg:
            s = at - at % 4096 or 4096
            self._avg[key] = sum(self.be.fmt.size(mu(max(0, i - w), i)) for i in range(s, s + 1024)) / 1024
        return self._avg[key]

    def _adapt(self, now):
        span = sum(r[0] for r in self.reports)
        gaps = [g for r in self.reports for g in r[1]]
        best = None
        for w in (1, 2, 4, 8, 16, 32, 64):
            f = sum(1 for g in gaps if g >= w) / max(span, 1)
            fail = min(0.9, f * (self.fb_delay + 2))
            cost = self._avg_size(w, now) / (1 - fail)
            if best is None or cost < best[0]:
                best = (cost, w)
        self.w = best[1]


class RxAgent:
    """Feedback generation on the receiver side."""

    def __init__(self, rx, mode, k=4, report=32):
        self.rx, self.mode, self.k, self.report = rx, mode, k, report
        self.acc, self.last_nack, self.seen, self.prev, self.gaps, self.span0 = 0, -99, 0, None, [], None

    def _msg(self, kind, extra=None):
        b = self.rx.base()
        if b is None:
            return None
        return (kind, b, _tag(b, self.rx.leaf_of_base()), extra)

    def on_result(self, idx, res, now):
        out = []
        if self.mode is None:
            return out
        if self.prev is not None and idx > self.prev + 1:
            self.gaps.append(idx - self.prev - 1)
        if self.prev is None or idx > self.prev:
            if self.span0 is None:
                self.span0 = idx
            self.prev = idx
        self.seen += 1
        if res == "accept" and self.mode == "ack":
            self.acc += 1
            if self.acc % self.k == 0:
                out.append(self._msg("ack"))
        if res == "missing" and self.mode in ("nack", "adaptive", "ack") and now - self.last_nack > 1:
            self.last_nack = now
            out.append(self._msg("nack"))
        if self.mode == "adaptive" and self.seen % self.report == 0:
            out.append(self._msg("report", (self.prev - self.span0 + 1, self.gaps)))
            self.gaps, self.span0 = [], None
        return [m for m in out if m is not None]


FB_BYTES = {"ack": 24, "nack": 24, "report": 32}


# ------------------------------------------------------------------ channel simulation
def simulate(be, rx, strat, arg=None, N=None, loss=0.0, burst=1.0, regimes=None, reorder=0.0, dmax=8,
             tamper=0.0, poison=0.0, fb_mode=None, fb_k=4, fb_report=32, fb_delay=2, fb_loss=None,
             policy="latest", tags=True, attack=None, attack_rate=0.0, seed=1, reg_offset=0):
    """Runs one session. loss/burst: Gilbert model (burst = mean burst length; 1 = independent).
    regimes: list of (length, loss, burst) overriding loss/burst over time; reg_offset starts the
    schedule that many packets in (used to chain sessions of single-tree keys).
    attack: None | 'offpath' (forged ACKs claiming the packet just sent) | 'onpath' (drops packet i and
    sends a valid ACK for it) | 'offpath_nack' (forged NACKs for old indices, to inflate coverage).
    Index 0 is delivered reliably (session setup)."""
    rng = random.Random(seed)
    N = N or len(be.sigs)
    snd = Sender(be, strat, arg, policy, tags, fb_delay)
    agent = RxAgent(rx, fb_mode, fb_k, fb_report)
    fb_loss = loss if fb_loss is None else fb_loss
    sched, fbq = defaultdict(list), defaultdict(list)
    st = dict(sent=0, bytes=0, std=0, fb_bytes=0, delivered=0, honest=0, acc_arrival=0, acc_late=0, late_delay=0,
              tampered=0, tam_accepted_harmless=0, forgeries=0, rejected_honest=0, lost=0, poison=0, poison_acc=0)
    info, verified = {}, set()

    def late(pid):
        i, tam, t0, kind = info[pid]
        if kind == "honest" and not tam:
            if i not in verified:
                verified.add(i)
                st["acc_late"] += 1
                st["late_delay"] += now - t0
        elif kind == "poison":
            st["poison_acc"] += 1
    rx.on_late = late

    bad, pid = False, 0
    reg = list(regimes) if regimes else None
    cur_loss, cur_burst, reg_left = loss, burst, (reg[0][0] if reg else None)
    if reg:
        off = reg_offset % sum(x[0] for x in reg)   # continue the channel of a previous session
        while off >= reg[0][0]:
            off -= reg[0][0]
            reg.append(reg.pop(0))
        reg_left = reg[0][0] - off
        _, cur_loss, cur_burst = reg[0]
    now = 0
    for now in range(N + dmax + fb_delay + 2):
        for fb in fbq.pop(now, []):
            snd.on_feedback(fb, now)
        if now < N:
            if reg:
                if reg_left == 0:
                    reg.append(reg.pop(0))
                    reg_left, cur_loss, cur_burst = reg[0]
                reg_left -= 1
            i = now
            c = snd.coverage(i)
            p = be.parsed(i)
            data = be.encode(p, c)
            st["sent"] += 1
            st["bytes"] += be.fmt.size(c)
            st["std"] += be.fmt.std
            if cur_burst <= 1:
                lost = rng.random() < cur_loss
            else:
                if bad:
                    bad = rng.random() >= 1 / cur_burst
                else:
                    bad = rng.random() < cur_loss / (cur_burst * (1 - cur_loss))
                lost = bad
            if i == 0:
                lost = False
            if attack == "onpath" and i > 0 and rng.random() < attack_rate:
                lost = True
                fbq[now + fb_delay].append(("ack", i, _tag(i, snd.leaf(i)), None))
            if attack == "offpath" and i > 1 and rng.random() < attack_rate:
                fbq[now + 1].append(("ack", i, os.urandom(16), None))
            if attack == "offpath_nack" and i > 1 and rng.random() < attack_rate:
                fbq[now + 1].append(("nack", rng.randrange(0, i), os.urandom(16), None))
            if lost:
                st["lost"] += 1
            else:
                tam = i > 0 and rng.random() < tamper
                if tam:
                    data = be.tamper(data, rng)
                delay = rng.randint(1, dmax) if (reorder and rng.random() < reorder) else 0
                pid += 1
                info[pid] = (i, tam, now, "honest")
                sched[now + delay].append((pid, data, be.msg(i)))
            if poison and i > 0 and rng.random() < poison:
                j = max(1, i + rng.randint(-2, 2))
                j = min(j, N - 1)
                pid += 1
                info[pid] = (j, True, now, "poison")
                sched[now].append((pid, be.bogus(j, rng.randint(0, min(be.H, 2 * be.hp)), rng), be.msg(j)))
        for (q, data, M) in sched.pop(now, []):
            i, tam, t0, kind = info[q]
            pkt = be.decode(data)
            res = rx.receive(pkt, M, q)
            if kind == "poison":
                st["poison"] += 1
                st["poison_acc"] += res == "accept"
                continue
            st["delivered"] += 1
            if tam:
                st["tampered"] += 1
                if res == "accept":
                    if pkt.idx == i:
                        st["tam_accepted_harmless"] += 1
                        verified.add(i)
                    else:
                        st["forgeries"] += 1
            else:
                st["honest"] += 1
                if res == "accept":
                    if i not in verified:
                        verified.add(i)
                        st["acc_arrival"] += 1
                elif res == "reject":
                    st["rejected_honest"] += 1
            for m in agent.on_result(i if pkt is None else pkt.idx, res, now):
                st["fb_bytes"] += FB_BYTES[m[0]]
                if rng.random() >= fb_loss:
                    fbq[now + fb_delay].append(m)
    st["verified"] = len(verified)
    st["ots"] = rx.ots_count
    st["audit_fail"] = rx.audit_fail
    st["forged_fb_rejected"] = snd.forged_rejected
    st["state"] = getattr(rx, "max_state", 0) or rx.state_bytes()
    return st

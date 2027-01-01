"""Python binding of the Delta-HBS C library (c/, built with `make -C c shared`).

    import dhbs
    params = dhbs.Params.hss(public_key)                 # or dhbs.Params.xmss("XMSSMT-SHA2_20/2_256", pk)
    # sender (signer side)
    tx = dhbs.Sender(params, dhbs.ACK)
    c = tx.coverage(i)                                   # coverage of the packet for signature i
    packet = params.encode(signature, c)                 # standard signature -> Delta-HBS packet
    tx.feedback(frame, next_index, params.sig_tag(sig_b, msg_b))   # ACK / NACK frame from the receiver
    # receiver (verifier side)
    rx = dhbs.Receiver(params)
    result = rx.receive(packet, message)                 # dhbs.ACCEPT, dhbs.REJECT or dhbs.MISSING
    frame = rx.feedback("A")                             # 25-byte ACK frame for the sender

The library keeps one XMSS parameter set per process (LMS / HSS sets can be mixed freely).
Set DHBS_LIB to the path of the shared library if it is not in ../c/build/."""
import ctypes
import os

ACCEPT, REJECT, MISSING = 0, 1, 2
FULL, DELTA, RULER, WINDOW, NACK, ACK = range(6)
FB_BYTES = 25


def _load():
    here = os.path.dirname(os.path.abspath(__file__))
    cands = [os.environ.get("DHBS_LIB", "")] + [os.path.join(here, "..", "c", "build", f)
                                                 for f in ("libdhbs.so", "dhbs.dll", "libdhbs.dylib")]
    for p in cands:
        if p and os.path.exists(p):
            return ctypes.CDLL(os.path.abspath(p))
    raise OSError("Delta-HBS shared library not found: run `make -C c shared` or set DHBS_LIB")


_L = _load()
_u64, _sz, _p, _c = ctypes.c_uint64, ctypes.c_size_t, ctypes.c_void_p, ctypes.c_char_p
for name, res, args in (
        ("dhbs_init_xmss", ctypes.c_int, [_p, _c, _c]), ("dhbs_init_hss", ctypes.c_int, [_p, _c, _sz]),
        ("dhbs_rx_init", None, [_p, _p]), ("dhbs_size", _sz, [_p, ctypes.c_uint]),
        ("dhbs_state_bytes", _sz, [_p]), ("dhbs_receive", ctypes.c_int, [_p, _c, _sz, _c, _sz]),
        ("dhbs_mu", ctypes.c_int, [_u64, _u64]), ("dhbs_std_size", _sz, [_p]),
        ("dhbs_sig_index", ctypes.c_int, [_p, _c, _sz, ctypes.POINTER(_u64)]),
        ("dhbs_encode", _sz, [_p, _c, _sz, ctypes.c_uint, _p, _sz]),
        ("dhbs_tx_init", None, [_p, ctypes.c_int, ctypes.c_uint]),
        ("dhbs_tx_coverage", ctypes.c_uint, [_p, _p, _u64]),
        ("dhbs_rx_feedback", ctypes.c_int, [_p, ctypes.c_char, _p]),
        ("dhbs_sig_tag", ctypes.c_int, [_p, _c, _sz, _c, _sz, _p]),
        ("dhbs_tx_feedback", ctypes.c_int, [_p, _c, _u64, _c]),
        ("dhbs_sizeof_params", _sz, []), ("dhbs_sizeof_rx", _sz, []), ("dhbs_sizeof_tx", _sz, []),
        ("dhbs_rx_base", _u64, [_p]), ("dhbs_rx_valid", ctypes.c_int, [_p])):
    f = getattr(_L, name)
    f.restype, f.argtypes = res, args


def mu(b, i):
    """Highest bit in which leaf indices b and i differ (-1 if equal)."""
    return _L.dhbs_mu(b, i)


class Params:
    """Parameters and public key of one XMSS / XMSS^MT / LMS / HSS key."""

    def __init__(self):
        self._buf = ctypes.create_string_buffer(_L.dhbs_sizeof_params())

    @classmethod
    def xmss(cls, name, pk):
        """name: e.g. 'XMSS-SHA2_10_256' or 'XMSSMT-SHA2_60/12_256' (SHA2, n = 32); pk: oid | root | seed."""
        p = cls()
        if _L.dhbs_init_xmss(p._buf, name.encode(), bytes(pk)):
            raise ValueError("unsupported XMSS parameter set")
        return p

    @classmethod
    def hss(cls, pk):
        """pk: RFC 8554 HSS public key (60 bytes; L = 1 is plain LMS)."""
        p = cls()
        if _L.dhbs_init_hss(p._buf, bytes(pk), len(pk)):
            raise ValueError("unsupported HSS public key")
        return p

    def packet_size(self, c):
        return _L.dhbs_size(self._buf, c)

    def signature_size(self):
        return _L.dhbs_std_size(self._buf)

    def state_bytes(self):
        return _L.dhbs_state_bytes(self._buf)

    def index(self, sig):
        v = _u64()
        if _L.dhbs_sig_index(self._buf, bytes(sig), len(sig), ctypes.byref(v)):
            raise ValueError("malformed signature")
        return v.value

    def encode(self, sig, c):
        """Delta-HBS packet of coverage c for a standard signature."""
        out = ctypes.create_string_buffer(self.packet_size(c))
        n = _L.dhbs_encode(self._buf, bytes(sig), len(sig), c, out, len(out))
        if not n:
            raise ValueError("malformed signature or coverage")
        return out.raw[:n]

    def sig_tag(self, sig, msg):
        """Feedback tag that a receiver which verified this signature sends back (16 bytes)."""
        t = ctypes.create_string_buffer(16)
        if _L.dhbs_sig_tag(self._buf, bytes(sig), len(sig), bytes(msg), len(msg), t):
            raise ValueError("malformed signature")
        return t.raw


class Receiver:
    """Compact receiver: per-layer state, verify-then-commit."""

    def __init__(self, params):
        self.params = params
        self._buf = ctypes.create_string_buffer(_L.dhbs_sizeof_rx())
        _L.dhbs_rx_init(self._buf, params._buf)

    def receive(self, packet, msg):
        return _L.dhbs_receive(self._buf, bytes(packet), len(packet), bytes(msg), len(msg))

    @property
    def base(self):
        return _L.dhbs_rx_base(self._buf) if _L.dhbs_rx_valid(self._buf) else None

    def feedback(self, kind="A"):
        """ACK ('A') or NACK ('N') frame for the current base; None before the first accepted packet."""
        out = ctypes.create_string_buffer(FB_BYTES)
        if _L.dhbs_rx_feedback(self._buf, kind.encode(), out):
            return None
        return out.raw


class Sender:
    """Coverage strategy of the signer: FULL, DELTA, RULER (arg a), WINDOW (arg w), NACK or ACK."""

    def __init__(self, params, strategy=ACK, arg=0):
        self.params = params
        self._buf = ctypes.create_string_buffer(_L.dhbs_sizeof_tx())
        _L.dhbs_tx_init(self._buf, strategy, arg)

    def coverage(self, i):
        return _L.dhbs_tx_coverage(self._buf, self.params._buf, i)

    def feedback(self, frame, next_index, expected_tag=None):
        """Applies a feedback frame; expected_tag = params.sig_tag(signature b, message b), or None on
        trusted links. Returns True if the frame was authentic and applied."""
        return _L.dhbs_tx_feedback(self._buf, bytes(frame), next_index, expected_tag) == 0


def feedback_base(frame):
    return int.from_bytes(frame[1:9], "big")

#!/usr/bin/env python3
"""Drives one Delta-HBS radio session between two IoT-LAB nodes running dhbs_radio (runs on the frontend).
The sender logic is delta_hbs.Sender (same code as the simulations). Packets reach the tx node over its
serial line; frames travel over the radio; the rx node verifies and returns ACK / NACK over the radio.
The serial lines carry only control and logging; pacing waits for the rx node to report each packet,
so the measured loss is that of the radio.
usage: radio_driver.py TX RX SET STRAT ARG FB K N OUT.csv [--chan C] [--power P] [--unicast 0|1] [--maxpl B] [--netif I]"""
import argparse, base64, csv, socket, sys, time, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(1, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))   # delta_hbs.py in the repository
import delta_hbs as D
import light

class Node:
    def __init__(self, host):
        self.s = socket.create_connection((host, 20000), timeout=10); self.s.settimeout(0.2); self.buf = b""; self.host = host
    def send(self, line):
        self.s.sendall((line + "\n").encode())
    def lines(self, wait):
        out, t0 = [], time.time()
        while True:
            while b"\n" in self.buf:
                l, self.buf = self.buf.split(b"\n", 1); out.append(l.decode(errors="replace").strip())
            if time.time() - t0 >= wait:
                return out
            try:
                d = self.s.recv(65536)
                if d: self.buf += d
            except socket.timeout:
                pass
    def expect(self, prefix, wait):
        got, t0 = [], time.time()
        while time.time() - t0 < wait:
            for l in self.lines(0.1):
                got.append(l)
                if l.startswith(prefix):
                    return l, got
        return None, got
    def cmd(self, line, wait=3):
        self.send(line); l, _ = self.expect("OK", wait)
        if l is None: raise RuntimeError(f"{self.host}: no OK for {line[:40]}")
        return l

def kv(line):
    return dict(x.split("=", 1) for x in line.split()[1:] if "=" in x)

def main():
    ap = argparse.ArgumentParser()
    for a in ("tx", "rx", "set", "strat", "arg", "fb", "k", "n", "out"): ap.add_argument(a)
    ap.add_argument("--chan", type=int); ap.add_argument("--power", type=int); ap.add_argument("--unicast", type=int, default=0)
    ap.add_argument("--maxpl", type=int); ap.add_argument("--netif", type=int, default=0); ap.add_argument("--sigs", default="sigs")
    ap.add_argument("--timeout", type=float, default=20.0); ap.add_argument("--duty", type=int, default=1000); ap.add_argument("--freq", type=int); ap.add_argument("--bitrate", type=int, default=250000)
    a = ap.parse_args()
    be = light.load(a.set, os.path.join(os.path.dirname(os.path.abspath(__file__)), a.sigs))
    arg = int(a.arg) if a.arg not in ("-", "") else None
    snd = D.Sender(be, a.strat, arg, tags=False)
    T, R = Node(a.tx), Node(a.rx)
    T.lines(0.5); R.lines(0.5)
    for nd, role in ((T, "tx"), (R, "rx")):
        nd.cmd(f"R {role}")
        if a.netif: nd.cmd(f"I {a.netif}")
        if a.chan is not None: nd.cmd(f"C {a.chan}")
        if a.power is not None: nd.cmd(f"P {a.power}")
        nd.cmd(f"Y {a.duty}")
        if a.freq: nd.cmd(f"Q {a.freq}")
        nd.cmd(f"B {a.bitrate}")
        nd.cmd("T")                                   # receive mode after the radio settings
    mp = [int(kv(nd.cmd("M 999"))["maxpl"]) for nd in (T, R)]
    maxpl = min(mp + ([a.maxpl] if a.maxpl else []))
    T.cmd(f"M {maxpl}"); R.cmd(f"M {maxpl}")
    if a.unicast:
        R.send("A"); ra, _ = R.expect("ADDR", 3); T.send("A"); ta, _ = T.expect("ADDR", 3)
        T.cmd(f"W {ra.split()[1]}"); R.cmd(f"W {ta.split()[1]}"); T.cmd("U 1"); R.cmd("U 1")
    else:
        T.cmd("U 0"); R.cmd("U 0")
    R.cmd(f"K {be.fam} {be.name or '-'} {base64.b64encode(be.pk).decode()}", wait=5)
    R.cmd(f"F {a.fb} {a.k}")
    N = min(int(a.n), len(be.sigs))
    f = open(a.out, "w", newline=""); w = csv.writer(f)
    w.writerow(["i", "seq", "c", "len", "std", "frames", "linkok", "linkfail", "tx_ms", "rx", "dec", "verify_us", "rssi", "lqi", "fb", "base_after", "tries", "fbsent"])
    t_start = time.time()
    for i in range(N):
        seq = i & 0xFF
        c = snd.coverage(i)
        p = be.encode(be.parsed(i), c); m = be.msg(i)
        data = bytes([len(m)]) + m + p
        tries = 0
        while True:
            # Session setup, as in the simulations: the first packet (a full signature) is repeated until the
            # receiver accepts it, and every attempt is counted on air; later packets are sent once.
            tries += 1
            for k in range(0, len(data), 180):
                ack = T.cmd("D " + base64.b64encode(data[k:k + 180]).decode())
            if int(ack.split()[1]) != len(data):              # the board's packet buffer must hold the whole packet
                raise RuntimeError(f"{a.tx}: packet buffer holds {ack.split()[1]} of {len(data)} bytes")
            T.send(f"S {seq}")
            td, got = T.expect(f"TXDONE seq={seq}", 1800)
            fbs = [l for l in got if l.startswith("FB ")]
            txi = kv(td) if td else {}
            rl, got = R.expect(f"RX", a.timeout)
            while rl and f"seq={seq}" not in rl:                      # stale line from an earlier packet
                rl, g2 = R.expect("RX", a.timeout); got += g2
            if rl is None:
                R.send("Z"); rl, g2 = R.expect("RXLOST", 3)
            rxi = kv(rl) if rl else {}
            if i > 0 or rxi.get("dec") == "0" or tries >= 50:
                break
        fbs += [l for l in T.lines(0.4) if l.startswith("FB ")]
        fbsent = [l.split()[1] for l in got + R.lines(0.05) if l.startswith("FBSENT")]   # feedback the receiver sent
        for l in fbs:
            parts = l.split(); kind = "ack" if parts[1] == "A" else "nack"
            snd.on_feedback((kind, int(parts[2]), None, None), i + 1)
        status = "lost" if (rl is None or rl.startswith("RXLOST")) else "ok"
        w.writerow([i, seq, c, len(p), be.fmt.std, txi.get("frames"), txi.get("linkok"), txi.get("linkfail"), txi.get("ms"),
                    status, rxi.get("dec", ""), rxi.get("us", ""), rxi.get("rssi", ""), rxi.get("lqi", ""),
                    "|".join(x.split()[1] + x.split()[2] for x in fbs), snd.base, tries, "".join(fbsent)])
        f.flush()
    f.close()
    print(f"done {a.set} {a.strat} {a.arg} fb={a.fb} N={N} in {time.time() - t_start:.0f}s")

if __name__ == "__main__":
    main()

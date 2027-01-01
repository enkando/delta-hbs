#!/usr/bin/env python3
"""Runs on the IoT-LAB frontend of the node's site. Records the node's serial output until one
complete benchmark run ('DHBS begin' ... 'DHBS end') has been seen, or until the timeout.
usage: serial_capture.py NODE OUT TIMEOUT_S"""
import socket, sys, time
node, out, timeout = sys.argv[1].split(".")[0], sys.argv[2], float(sys.argv[3])
t0, buf = time.time(), b""
s = socket.create_connection((node, 20000), timeout=10); s.settimeout(2)
with open(out, "wb") as f:
    while time.time() - t0 < timeout:
        try:
            d = s.recv(4096)
        except socket.timeout:
            continue
        if not d:
            break
        f.write(d); f.flush(); buf += d
        b = buf.find(b"DHBS begin")
        if b >= 0:
            e = buf.find(b"DHBS end", b)
            if e >= 0 and b"\n" in buf[e:]:
                break
s.close()
done = b"DHBS end" in buf[max(buf.find(b"DHBS begin"), 0):]
print("complete" if done else "TIMEOUT", node, len(buf))

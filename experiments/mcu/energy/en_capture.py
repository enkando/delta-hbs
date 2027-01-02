#!/usr/bin/env python3
"""Runs on the IoT-LAB frontend. Flashes each energy image on one M3 node in turn and records its serial output,
each line prefixed with the frontend's Unix time, until the image prints 'EN end'.
usage: en_capture.py EXP_ID NODE OUTDIR fw1.elf [fw2.elf ...]      (NODE e.g. m3-101.grenoble.iot-lab.info)"""
import os, socket, subprocess, sys, time

def flash(exp, node, fw):
    short, site = node.split(".")[0], node.split(".")[1]
    archi, num = short.rsplit("-", 1)
    r = subprocess.run(["iotlab-node", "-i", exp, "--flash", fw, "-l", f"{site},{archi},{num}"], capture_output=True, text=True)
    return r.returncode == 0 and '"0"' in r.stdout

def capture(node, out, timeout):
    t0, buf = time.time(), b""
    s = socket.create_connection((node.split(".")[0], 20000), timeout=10); s.settimeout(2)
    with open(out, "w") as f:
        while time.time() - t0 < timeout:
            try:
                d = s.recv(4096)
            except socket.timeout:
                continue
            if not d:
                break
            buf += d
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                f.write(f"{time.time():.6f} {line.decode(errors='replace').rstrip()}\n"); f.flush()
                if line.startswith(b"EN end"):
                    s.close(); return True
    s.close(); return False

if __name__ == "__main__":
    exp, node, outdir, fws = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4:]
    os.makedirs(outdir, exist_ok=True)
    for fw in fws:
        tag = os.path.basename(fw).rsplit(".", 1)[0]
        ok = flash(exp, node, fw)
        print(f"{time.strftime('%H:%M:%S')} flash {tag}: {'ok' if ok else 'FAILED'}", flush=True)
        if ok:
            done = capture(node, os.path.join(outdir, tag + ".log"), timeout=2400)
            print(f"{time.strftime('%H:%M:%S')}   {'complete' if done else 'TIMEOUT'}", flush=True)

#!/usr/bin/env python3
"""Runs the radio campaign of one node pair (on the IoT-LAB frontend of its site): every (set, strategy)
job in turn through radio_driver.py, one CSV per job; a job whose CSV is complete is skipped.
usage: campaign.py PROFILE TX RX"""
import csv, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__))
S24 = ["XMSS 10", "XMSSMT 20/2", "LMS H10", "HSS 2xH10"]
STRATS = [("full", "-", "none", 1), ("delta", "-", "none", 1), ("ruler", "2", "none", 1), ("nack", "-", "nack", 1), ("ack", "-", "ack", 4)]
PROFILES = {   # radio label, sets, strategies, signatures per job (20 where a duty cycle applies), driver options
    "m3-802154":      ("802.15.4 2.4 GHz (AT86RF231)", S24, STRATS, 60, []),
    "m3-lossy":       ("802.15.4 2.4 GHz (AT86RF231), 12 m, -3 dBm, channel 20", S24, STRATS, 60, ["--chan", "20", "--power", "-3", "--timeout", "5"]),
    "openmote-24":    ("802.15.4 2.4 GHz (CC2538)", S24, STRATS, 60, ["--netif", "0", "--bitrate", "250000"]),
    "openmote-subghz":("802.15.4 sub-GHz (AT86RF215)", S24, STRATS, 20, ["--netif", "1", "--chan", "0", "--duty", "10", "--bitrate", "50000"]),
    "dwm1001-ble":    ("BLE 1M PHY (nRF52832)", S24, STRATS, 60, ["--bitrate", "1000000"]),
    "wl55-lora":      ("LoRa SF7/125 kHz, 869.525 MHz, 10% duty cycle (SX126x)", S24, STRATS, 20, ["--freq", "869525000", "--duty", "100", "--timeout", "60"]),
}
def done(path, n):
    try:
        return sum(1 for _ in open(path)) - 1 >= n
    except OSError:
        return False
def main():
    prof, tx, rx = sys.argv[1:4]
    label, sets, strats, n, opts = PROFILES[prof]
    os.makedirs(os.path.join(HERE, "out"), exist_ok=True)
    for s in sets:
        for st, arg, fb, k in strats:
            tag = f"{prof}__{s.replace(' ', '_').replace('/', '-')}__{st}{'' if arg == '-' else arg}"
            out = os.path.join(HERE, "out", tag + ".csv")
            if done(out, n):
                print("skip", tag, flush=True); continue
            for attempt in range(3):
                t0 = time.time()
                try:
                    r = subprocess.run([sys.executable, os.path.join(HERE, "radio_driver.py"), tx, rx, s, st, arg, fb, str(k), str(n), out] + opts,
                                       capture_output=True, text=True, timeout=7200)
                except subprocess.TimeoutExpired as e:   # a session over 2 h (duty-cycled links): the attempt fails
                    r = subprocess.CompletedProcess(e.cmd, -9, str(e.stdout or ""), "timeout after 7200 s")
                ok = done(out, n)
                print(f"{time.strftime('%H:%M:%S')} {tag} attempt={attempt} ok={ok} {time.time() - t0:.0f}s start={t0:.3f} end={time.time():.3f} {r.stdout.strip()[-120:]} {r.stderr.strip()[-300:]}", flush=True)
                if ok:
                    break
                time.sleep(5)
if __name__ == "__main__":
    main()

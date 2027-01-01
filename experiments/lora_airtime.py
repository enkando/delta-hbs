"""LoRa time on air per signature (model, not hardware): Semtech SX127x time-on-air formula,
EU868 LoRaWAN maximum FRMPayload per data rate (RP002-1.0.x) and the 1% duty cycle of the g1 sub-band.
Each signature (standard or Delta-HBS packet, sequential signing, no loss) is split into LoRaWAN
frames with a 4-byte fragment header; MAC overhead is 13 bytes per frame. -> results_lora.csv"""
import csv, math
import delta_hbs as D

SETS = ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH15 n24"]
DRS = [("SF7", 7, 222), ("SF9", 9, 115), ("SF12", 12, 51)]     # EU868 DR5, DR3, DR0: max FRMPayload N
FRAG, MAC, BW, CR, PRE = 4, 13, 125e3, 1, 8


def toa(pl, sf):
    """Time on air (s) of a PHY payload of pl bytes: explicit header, CRC on, CR 4/5."""
    ts = (2 ** sf) / BW
    de = 1 if sf >= 11 else 0
    nsym = 8 + max(math.ceil((8 * pl - 4 * sf + 28 + 16) / (4 * (sf - 2 * de))) * (CR + 4), 0)
    return (PRE + 4.25) * ts + nsym * ts


def air(size, sf, nmax):
    useful = nmax - FRAG
    frames = math.ceil(size / useful)
    t, left = 0.0, size
    for _ in range(frames):
        k = min(useful, left)
        left -= k
        t += toa(MAC + FRAG + k, sf)
    return frames, t


rows = []
for name in SETS:
    f = D.FORMATS[name]
    last = 1 << min(f.H, 16)
    sizes = [f.size(D.mu(i - 1, i)) for i in range(1, last)]
    for dr, sf, nmax in DRS:
        fs, ts = air(f.std, sf, nmax)
        fd = sum(air(s, sf, nmax)[0] for s in sizes) / len(sizes)
        td = sum(air(s, sf, nmax)[1] for s in sizes) / len(sizes)
        rows.append(dict(scheme=name, dr=dr, std_frames=fs, std_air_s=ts, std_interval_s=100 * ts,
                         delta_frames=fd, delta_air_s=td, delta_interval_s=100 * td))
        print(f"{name:14s} {dr:4s} standard {fs:4d} frames {ts:8.2f} s (1 sig / {100 * ts / 60:6.1f} min)   "
              f"delta {fd:6.2f} frames {td:7.2f} s (1 sig / {100 * td / 60:5.1f} min)")
with open("results_lora.csv", "w", newline="") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
    w.writeheader()
    w.writerows(rows)

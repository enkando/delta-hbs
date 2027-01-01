"""Summarizes the radio campaign CSVs (one per job) into results_radio.csv and the paper's table rows.
Per job: packets sent, delivered (all frames arrived), verified (accepted), frames and bytes on air
(Delta-HBS packet + message + 4-byte fragment header per frame; feedback frames of 12 bytes, without tag),
bytes on air per verified signature relative to the standard signature, packet time and verification time."""
import csv, glob, os, statistics as st, sys
OUT_TEX = os.environ.get("DHBS_TABLES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tables"))
os.makedirs(OUT_TEX, exist_ok=True)
RADIO = {"m3-802154": "802.15.4, 2.4 GHz (M3)", "openmote-24": "802.15.4, 2.4 GHz (OpenMote-B)",
         "openmote-subghz": "802.15.4, sub-GHz (OpenMote-B)", "dwm1001-ble": "BLE 1M PHY (DWM1001)",
         "wl55-lora": "LoRa SF7 (Nucleo-WL55JC)"}
STRAT = {"full": "standard", "delta": "plain delta", "ruler2": "ruler 2", "nack": "NACK", "ack": "ACK/4"}
MSGLEN = 33                      # u8 length + 32-byte message carried with every packet
def job(path):
    prof, s, strat = os.path.basename(path)[:-4].split("__")
    R = list(csv.DictReader(open(path)))
    if not R:
        return None
    n = len(R); dl = sum(r["rx"] == "ok" for r in R); ver = sum(r["dec"] == "0" for r in R)
    frames = sum(int(r["frames"] or 0) for r in R)
    data_b = sum(int(r["len"]) + MSGLEN for r in R) + 4 * frames
    fb = sum(len([x for x in r["fb"].split("|") if x]) for r in R); fb_b = 12 * fb      # kind, seq, 2 spare, base (8)
    std = int(R[0]["std"])
    acc = [int(r["verify_us"]) for r in R if r["dec"] == "0" and r["verify_us"]]
    return dict(radio=prof, set=s.replace("_", " ").replace("-", "/"), strategy=STRAT.get(strat, strat), n=n, delivered=dl, verified=ver,
                frames_per_pkt=round(frames / n, 2), pkt_bytes=round(st.mean(int(r["len"]) for r in R), 1), std=std,
                bytes_per_verified=round((data_b + fb_b) / ver, 1) if ver else "", feedback_frames=fb,
                tx_ms=round(st.median(float(r["tx_ms"]) for r in R[1:]), 1) if n > 1 else "",
                verify_ms=round(st.median(acc) / 1000, 1) if acc else "")
def main():
    rows = [r for r in (job(p) for p in sorted(glob.glob(os.path.join(sys.argv[1], "*__*__*.csv")))) if r]
    with open("results_radio.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(*r.values())
    tex(rows)


def tex(rows):
    """Rows: radio x set; cells: verified % / bytes on air per verified signature relative to the standard
    signature on the same link (both measured)."""
    order = ["standard", "plain delta", "ruler 2", "NACK", "ACK/4"]
    by = {(r["radio"], r["set"], r["strategy"]): r for r in rows}
    SETS = ["XMSS 10", "XMSSMT 20/2", "LMS H10", "HSS 2xH10"]
    NAME = {"XMSS 10": "XMSS 10", "XMSSMT 20/2": "\\XMT{} 20/2", "LMS H10": "LMS H10", "HSS 2xH10": "HSS 2$\\times$H10"}
    L = []
    for prof, label in RADIO.items():
        sets = [s for s in SETS if (prof, s, "standard") in by]
        if not sets:
            continue
        L.append(f"\\multicolumn{{7}}{{@{{}}l}}{{\\emph{{{label}}}}} \\\\")
        for s in sets:
            base = by[(prof, s, "standard")]
            cells = []
            for stg in order:
                r = by.get((prof, s, stg))
                if not r or not r["verified"]:
                    cells.append("--"); continue
                v = 100 * r["verified"] / r["n"]
                cells.append(f"{v:.0f} / {100 * r['bytes_per_verified'] / base['bytes_per_verified']:.0f}" if stg != "standard"
                             else f"{v:.0f} / {r['bytes_per_verified']:,.0f}")
            n = base["n"]
            L.append(f"{NAME[s]} & {n} & " + " & ".join(cells) + " \\\\")
    open(os.path.join(OUT_TEX, "radio.tex"), "w").write("\n".join(L) + "\n")
    tot = sum(r["n"] for r in rows); ver = sum(r["verified"] for r in rows); dl = sum(r["delivered"] for r in rows)
    F = {"radiopkts": f"{tot:,}".replace(",", "{,}"), "radiover": f"{ver:,}".replace(",", "{,}"),
         "radiodl": f"{dl:,}".replace(",", "{,}"), "radiojobs": str(len(rows))}
    open(os.path.join(OUT_TEX, "radio_facts.tex"), "w").write("".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in F.items()))
    print(F)


if __name__ == "__main__":
    main()

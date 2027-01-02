"""Summarizes the radio campaign CSVs (one per job) into results_radio.csv and the paper's table rows.
Per job: packets sent, delivered (all frames arrived), verified (accepted), frames and bytes on air
(Delta-HBS packet + message + 4-byte fragment header per frame; feedback frames of 12 bytes, without tag),
bytes on air per verified signature relative to the standard signature, packet time and verification time."""
import csv, glob, math, os, statistics as st, sys
OUT_TEX = os.environ.get("DHBS_TABLES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tables"))
os.makedirs(OUT_TEX, exist_ok=True)
RADIO = {"m3-802154": "802.15.4, 2.4 GHz (M3)", "m3-lossy": "802.15.4, 2.4 GHz (M3, 12 m, -3 dBm)", "openmote-24": "802.15.4, 2.4 GHz (OpenMote-B)",
         "openmote-subghz": "802.15.4, sub-GHz (OpenMote-B)", "dwm1001-ble": "BLE 1M PHY (DWM1001)",
         "wl55-lora": "LoRa SF7 (Nucleo-WL55JC)"}
STRAT = {"full": "standard", "delta": "plain delta", "ruler2": "ruler 2", "nack": "NACK", "ack": "ACK/4"}
PAIRS = {"m3-802154": ("m3-80", "m3-81"), "m3-lossy": ("m3-10", "m3-30"), "openmote-24": ("openmoteb-9", "openmoteb-10"),
         "openmote-subghz": ("openmoteb-1", "openmoteb-2"), "dwm1001-ble": ("dwm1001-1", "dwm1001-6"),
         "wl55-lora": ("nucleo-wl55jc-1", "nucleo-wl55jc-2")}        # transmitter, receiver of each link
MSGLEN = 33                      # u8 length + 32-byte message carried with every packet
def job(path):
    prof, s, strat = os.path.basename(path)[:-4].split("__")
    R = list(csv.DictReader(open(path)))
    if not R:
        return None
    n = len(R); dl = sum(r["rx"] == "ok" for r in R); ver = sum(r["dec"] == "0" for r in R)
    tries = [int(r.get("tries") or 1) for r in R]              # session setup repeats packet 0 until accepted
    frames = sum(t * int(r["frames"] or 0) for t, r in zip(tries, R))
    data_b = sum(t * (int(r["len"]) + MSGLEN) for t, r in zip(tries, R)) + 4 * frames
    fb = sum(len([x for x in r["fb"].split("|") if x]) for r in R); fb_b = 12 * fb      # kind, seq, 2 spare, base (8)
    std = int(R[0]["std"])
    acc = [int(r["verify_us"]) for r in R if r["dec"] == "0" and r["verify_us"]]
    return dict(radio=prof, set=s.replace("_", " ").replace("-", "/"), strategy=STRAT.get(strat, strat), n=n, delivered=dl, verified=ver,
                frames_per_pkt=round(frames / n, 2), pkt_bytes=round(st.mean(int(r["len"]) for r in R), 1), std=std,
                bytes_per_verified=round((data_b + fb_b) / ver, 1) if ver else "", feedback_frames=fb,
                tx_ms=round(st.median(float(r["tx_ms"]) for r in R[1:]), 1) if n > 1 else "",
                verify_ms=round(st.median(acc) / 1000, 1) if acc else "")
def main():
    src = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "results")
    rows = [r for r in (job(p) for p in sorted(glob.glob(os.path.join(src, "*__*__*.csv")))) if r]
    with open("results_radio.csv", "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    for r in rows:
        print(*r.values())
    tex(rows, src)


def tex(rows, SRC):
    """Rows: radio x set; cells: verified % / bytes on air per verified signature relative to the standard
    session on the same link (both measured)."""
    order = ["standard", "plain delta", "ruler 2", "NACK", "ACK/4"]
    by = {(r["radio"], r["set"], r["strategy"]): r for r in rows}
    SETS = ["XMSS 10", "XMSSMT 20/2", "LMS H10", "HSS 2xH10"]
    NAME = {"XMSS 10": "XMSS 10", "XMSSMT 20/2": "\\XMT{} 20/2", "LMS H10": "LMS H10", "HSS 2xH10": "HSS 2$\\times$H10"}
    SHORTR = {"m3-802154": "2.4 GHz, M3", "m3-lossy": "2.4 GHz, M3, 12 m", "openmote-24": "2.4 GHz, OpenMote", "openmote-subghz": "868 MHz, OpenMote",
              "dwm1001-ble": "BLE PHY, DWM1001", "wl55-lora": "LoRa, WL55JC"}
    L = []
    for prof in RADIO:
        sets = [s for s in SETS if (prof, s, "standard") in by]
        for k, s in enumerate(sets):
            base = by[(prof, s, "standard")]
            cells = []
            for stg in order:
                r = by.get((prof, s, stg))
                if not r or not r["n"]:
                    cells.append("--"); continue
                v = 100 * r["verified"] / r["n"]
                if not r["verified"]:
                    cells.append(f"{v:.0f} / --")
                elif stg == "standard":
                    cells.append(f"{v:.0f} / {r['bytes_per_verified']:,.0f}".replace(",", "{,}"))
                else:
                    cells.append(f"{v:.0f} / {100 * r['bytes_per_verified'] / base['bytes_per_verified']:.0f}")
            L.append(f"{SHORTR[prof] if k == 0 else ''} & {NAME[s]} & {base['n']} & " + " & ".join(cells) + " \\\\")
    open(os.path.join(OUT_TEX, "radio.tex"), "w").write("\n".join(L) + "\n")
    tot = sum(r["n"] for r in rows); ver = sum(r["verified"] for r in rows); dl = sum(r["delivered"] for r in rows)
    F = {"radiopkts": f"{tot:,}".replace(",", "{,}"), "radiover": f"{ver:,}".replace(",", "{,}"),
         "radiodl": f"{dl:,}".replace(",", "{,}"), "radiojobs": str(len(rows))}
    # numbers quoted in the text
    RES = ("ruler 2", "NACK", "ACK/4")
    SINGLE = ("XMSS 10", "LMS H10")
    def rel(r):
        return 100 * r["bytes_per_verified"] / by[(r["radio"], r["set"], "standard")]["bytes_per_verified"]
    def rng(v, d=0):
        return (f"{min(v):.{d}f}", f"{max(v):.{d}f}") if v else ("--", "--")
    short = [r for r in rows if r["radio"] != "m3-lossy"]
    lossy = [r for r in rows if r["radio"] == "m3-lossy"]
    ok = lambda r: r["verified"] and (r["radio"], r["set"], "standard") in by
    F["radioshortdl"] = rng([100 * r["delivered"] / r["n"] for r in short], 1)[0]
    F["radiosinglelo"], F["radiosinglehi"] = rng([rel(r) for r in short if r["strategy"] in RES and r["set"] in SINGLE and ok(r)])
    F["radiomultilo"], F["radiomultihi"] = rng([rel(r) for r in short if r["strategy"] in RES and r["set"] not in SINGLE and ok(r)])
    F["radiolinks"] = str(len({r["radio"] for r in short}))
    # delivered but not verified: packets that arrived whole and could not be decoded (missing base)
    F["radiodeltarej"] = str(sum(r["delivered"] - r["verified"] for r in short if r["strategy"] == "plain delta"))
    F["radiodeltalost"] = str(sum(r["n"] - r["delivered"] for r in short if r["strategy"] == "plain delta"))
    F["radioresrej"] = str(sum(r["delivered"] - r["verified"] for r in short if r["strategy"] in RES))
    F["radioreslost"] = str(sum(r["n"] - r["delivered"] for r in short if r["strategy"] in RES))
    if lossy:
        pct = lambda r: 100 * r["verified"] / r["n"]
        F["lossystdlo"], F["lossystdhi"] = rng([pct(r) for r in lossy if r["strategy"] == "standard"])
        F["lossydeltalo"], F["lossydeltahi"] = rng([pct(r) for r in lossy if r["strategy"] == "plain delta"])
        RA = ("ruler 2", "ACK/4")
        F["lossyreslo"], F["lossyreshi"] = rng([pct(r) for r in lossy if r["strategy"] in RA])
        F["lossycostlo"], F["lossycosthi"] = rng([rel(r) for r in lossy if r["strategy"] in RA and ok(r)])
        F["lossynacklo"], F["lossynackhi"] = rng([pct(r) for r in lossy if r["strategy"] == "NACK"])
        F["lossynackcostlo"], F["lossynackcosthi"] = rng([rel(r) for r in lossy if r["strategy"] == "NACK" and ok(r)])
        F["lossydeltarej"] = str(sum(r["delivered"] - r["verified"] for r in lossy if r["strategy"] == "plain delta"))
        F["lossyresrej"] = str(sum(r["delivered"] - r["verified"] for r in lossy if r["strategy"] in RA))
        F["lossynackrej"] = str(sum(r["delivered"] - r["verified"] for r in lossy if r["strategy"] == "NACK"))
        nk = [r for r in lossy if r["strategy"] == "NACK" and r["set"] == "LMS H10"]
        if nk:
            F["lossylmsnackver"] = f'{100 * nk[0]["verified"] / nk[0]["n"]:.0f}'
            F["lossylmsnackrej"] = str(nk[0]["delivered"] - nk[0]["verified"])
    # a repeat of one session (results/repeat), reported next to the original, never in its place
    rp = os.path.join(SRC, "repeat", "m3-lossy__LMS_H10__nack.csv")
    if os.path.exists(rp):
        j = job(rp); st = by[("m3-lossy", "LMS H10", "standard")]
        F["repver"] = f'{100 * j["verified"] / j["n"]:.0f}'
        F["repcost"] = f'{100 * j["bytes_per_verified"] / st["bytes_per_verified"]:.0f}'
        F["repnacks"] = str(sum(1 for r in csv.DictReader(open(rp)) if "N" in r["fb"]))
    pos = {r["node"]: (float(r["x"]), float(r["y"]), float(r["z"])) for r in csv.DictReader(open(os.path.join(SRC, "node_positions.csv")))}
    dist = {p: math.dist(pos[a], pos[b]) for p, (a, b) in PAIRS.items()}
    sd = [dist[p] for p in {r["radio"] for r in short}]
    F["radiodistlo"], F["radiodisthi"] = f"{min(sd):.1f}", f"{max(sd):.1f}"
    F["lossydist"] = f"{dist['m3-lossy']:.0f}"
    open(os.path.join(OUT_TEX, "radio_facts.tex"), "w").write("".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in F.items()))
    print(F)


if __name__ == "__main__":
    main()

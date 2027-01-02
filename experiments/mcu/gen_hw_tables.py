"""Writes the LaTeX rows of the on-board tables from results_bench_summary.csv (parse_bench.py).
hw_boards.tex: one row per board; hw_sets.tex: one row per parameter set (times on every board)."""
import csv, os, statistics as st
OUT = os.environ.get("DHBS_TABLES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tables"))
os.makedirs(OUT, exist_ok=True)
BOARDS = [("iotlab-m3", "IoT-LAB M3", "STM32F103, Cortex-M3", 72, "802.15.4 (AT86RF231)"),
          ("openmote-b", "OpenMote-B", "CC2538, Cortex-M3", 32, "802.15.4 (CC2538), sub-GHz (AT86RF215)"),
          ("samr34-xpro", "SAMR34 Xplained", "SAMR34, Cortex-M0+", 48, "LoRa (SX1276)"),
          ("nucleo-wl55jc", "Nucleo-WL55JC", "STM32WL55, Cortex-M4", 48, "LoRa (SX126x)"),
          ("dwm1001", "DWM1001", "nRF52832, Cortex-M4F", 64, "BLE PHY, UWB (DW1000)"),
          ("a8", "IoT-LAB A8", "AM3505, Cortex-A8, Linux", 600, "802.15.4 (AT86RF231)"),
          ("rpi3", "Raspberry Pi 3", "BCM2837, Cortex-A53, Linux$^\\dagger$", 600, "802.15.4 (AT86RF233)")]
SETS = ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH5"]
NAME = {"XMSS 10": "XMSS 10", "XMSSMT 20/2": "\\XMT{} 20/2", "XMSSMT 40/4": "\\XMT{} 40/4", "XMSSMT 60/12": "\\XMT{} 60/12",
        "LMS H10": "LMS H10", "HSS 2xH10": "HSS 2$\\times$H10", "HSS 4xH5": "HSS 4$\\times$H5"}
rows = list(csv.DictReader(open("results_bench_summary.csv")))
# energy per verification (energy/parse_energy.py): standard / Delta-HBS on the two monitored platforms
EN = {(r["board"], r["set"]): r for r in csv.DictReader(open(os.path.join("energy", "results_energy.csv")))}
missing = [(b, s) for b in ("iotlab-m3", "a8") for s in ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH5"] if (b, s) not in EN]
if missing:
    raise SystemExit(f"missing energy results: {missing}")
by = {(r["board"], r["set"]): r for r in rows}
def fmt_ms(v):
    v = float(v); return f"{v:,.0f}" if v >= 100 else f"{v:.1f}"
# per-board table
out = []
for b, name, core, mhz, radio in BOARDS:
    rs = [r for r in rows if r["board"] == b]
    if rs:
        per = st.mean(float(r["us_per_block"]) for r in rs)
        stack = max(int(r["stack_used_B"] or 0) for r in rs)
        npairs = sum(int(r["pairs"]) for r in rs); mism = sum(int(r["mismatches"]) for r in rs)
        st_ = f"{stack:,}" if stack else "--"
        out.append(f"{name} & {core} & {mhz} & {radio} & {len(rs)}/7 & {npairs:,} & {mism} & {per:.2f} & {st_} \\\\\n")
    else:
        out.append(f"{name} & {core} & {mhz} & {radio} & 0/7 & -- & -- & -- & -- \\\\\n")
open(os.path.join(OUT, "hw_boards.tex"), "w").write("".join(out))
# per-set table: standard and Delta-HBS time on each board, SHA-256 blocks, state
out = []
for s in SETS:
    cells = []
    for b, *_ in BOARDS:
        r = by.get((b, s))
        cells.append(f"{fmt_ms(r['std_ms'])} / {fmt_ms(r['delta_ms'])}" if r else "--")
    anyr = next((by[(b, s)] for b, *_ in BOARDS if (b, s) in by), None)
    if anyr:
        sp = [float(by[(b, s)]["speedup"]) for b, *_ in BOARDS if (b, s) in by and b not in ("a8", "rpi3")]   # MCUs: no frequency scaling
        tail = f"{int(anyr['std_sha']):,} / {int(anyr['delta_sha']):,} & {min(sp):.2f}--{max(sp):.2f} & {int(anyr['state_B']):,}"
    else:
        tail = "-- & -- & --"
    en = " & ".join(f"{fmt_ms(EN[(b, s)]['energy_std_mJ'])} / {fmt_ms(EN[(b, s)]['energy_delta_mJ'])}" for b in ("iotlab-m3", "a8"))
    out.append(f"{NAME[s]} & " + " & ".join(cells) + f" & {tail} & {en} \\\\\n")
open(os.path.join(OUT, "hw_sets.tex"), "w").write("".join(out))
print(open(os.path.join(OUT, "hw_boards.tex")).read()); print(open(os.path.join(OUT, "hw_sets.tex")).read())
# numbers quoted in the text
mcu = [r for r in rows if r["board"] not in ("a8", "rpi3")]
per = [st.mean(float(r["us_per_block"]) for r in mcu if r["board"] == b) for b, *_ in BOARDS
       if b not in ("a8", "rpi3") and any(r["board"] == b for r in mcu)]      # per-board means, as in hw_boards.tex
wl = by[("nucleo-wl55jc", "XMSSMT 60/12")]
stack = max(int(r["stack_used_B"] or 0) for r in mcu)
F = {"hwpairs": f"{sum(int(r['pairs']) for r in rows):,}".replace(",", "{,}"),
     "hwmism": str(sum(int(r["mismatches"]) for r in rows)),
     "hwusmin": f"{min(per):.0f}", "hwusmax": f"{max(per):.0f}",
     "hwstack": f"{stack / 1024:.1f}",
     "hwwlstd": f"{float(wl['std_ms']) / 1000:.1f}", "hwwldelta": f"{float(wl['delta_ms']) / 1000:.2f}",
     "hwwlspeed": f"{float(wl['speedup']):.1f}",
     "hwspeedmax": f"{max(float(r['speedup']) for r in mcu):.0f}",
     "hwram": f"{(max(int(r['state_B']) for r in mcu) + stack) / 1024:.1f}",
     "hwstatemax": f"{max(int(r['state_B']) for r in mcu) / 1024:.1f}"}
open(os.path.join(OUT, "hw_facts.tex"), "w").write("".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in F.items()))
print(F)

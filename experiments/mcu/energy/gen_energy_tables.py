"""Writes energy_facts.tex (numbers quoted in the text) from results_energy.csv (parse_energy.py); the energy columns
of the per-set hardware table are written by ../gen_hw_tables.py."""
import csv, os
OUT = os.environ.get("DHBS_TABLES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tables"))
HERE = os.path.dirname(os.path.abspath(__file__))
SETS = ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH5"]
NAME = {"XMSS 10": "XMSS 10", "XMSSMT 20/2": "\\XMT{} 20/2", "XMSSMT 40/4": "\\XMT{} 40/4", "XMSSMT 60/12": "\\XMT{} 60/12",
        "LMS H10": "LMS H10", "HSS 2xH10": "HSS 2$\\times$H10", "HSS 4xH5": "HSS 4$\\times$H5"}
BOARDS = ["iotlab-m3", "a8"]
rows = list(csv.DictReader(open(os.path.join(HERE, "results_energy.csv"))))
by = {(r["board"], r["set"]): r for r in rows}
missing = [(b, s) for b in BOARDS for s in SETS if (b, s) not in by]
if missing:
    raise SystemExit(f"missing energy results: {missing}")
def f(v):
    v = float(v); return f"{v:,.0f}" if v >= 100 else f"{v:.1f}"
def pw(b, k):
    v = [float(r[k]) for r in rows if r["board"] == b]; return min(v), max(v)
m3b, a8b, m3i, a8i = pw("iotlab-m3", "power_delta_mW"), pw("a8", "power_delta_mW"), pw("iotlab-m3", "power_idle_mW"), pw("a8", "power_idle_mW")
F = {"enrounds": str(sum(int(r["rounds"]) for r in rows)), "enbad": str(sum(int(r["bad"]) for r in rows)),
     "enmthreebusy": f"{(m3b[0] + m3b[1]) / 2:.0f}", "enmthreeidle": f"{(m3i[0] + m3i[1]) / 2:.0f}",
     "enabusy": f"{(a8b[0] + a8b[1]) / 2 / 1000:.2f}", "enaidle": f"{(a8i[0] + a8i[1]) / 2 / 1000:.2f}",
     "enmthreesixtystd": f(by[("iotlab-m3", "XMSSMT 60/12")]["energy_std_mJ"]),
     "enmthreesixtydelta": f(by[("iotlab-m3", "XMSSMT 60/12")]["energy_delta_mJ"])}
open(os.path.join(OUT, "energy_facts.tex"), "w").write("".join(f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in F.items()))
print(F)

"""Draws the paper's result figure (figures/results.pdf) from the experiment CSVs; no number is typed by hand.
(a) expected packet size, relative to the standard signature, against the gap to the receiver's base
    (Equation 1, results_model.csv);
(b) bytes on air per verified signature with LoRaWAN-sized frames, 5% frame loss and up to 3 link-layer
    retries: standard signature and Delta-HBS with ACK/4 (results_retransmission.csv);
(c) verification time on the IoT-LAB M3 board, standard and Delta-HBS, on the same signatures
    (mcu/results_bench_summary.csv).
Also writes tables/figure_facts.tex with the numbers of panel (b) quoted in the text."""
import csv, os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.ticker import FixedLocator, NullLocator, FuncFormatter, LogLocator

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.environ.get("DHBS_FIGURES", os.path.join(HERE, "figures"))
TAB = os.environ.get("DHBS_TABLES", os.path.join(HERE, "tables"))
os.makedirs(OUT, exist_ok=True)

plt.rcParams.update({
    "font.family": "serif", "font.serif": ["Times New Roman", "Times", "STIXGeneral"], "mathtext.fontset": "stix",
    "font.size": 8, "axes.labelsize": 8, "xtick.labelsize": 7, "ytick.labelsize": 7, "legend.fontsize": 6.5,
    "axes.linewidth": 0.6, "xtick.direction": "in", "ytick.direction": "in", "xtick.top": True, "ytick.right": True,
    "xtick.major.width": 0.6, "ytick.major.width": 0.6, "xtick.minor.width": 0.4, "ytick.minor.width": 0.4,
    "xtick.major.size": 3, "ytick.major.size": 3, "xtick.minor.size": 1.5, "ytick.minor.size": 1.5,
    "lines.linewidth": 0.9, "hatch.linewidth": 0.5, "legend.frameon": True, "legend.edgecolor": "black",
    "legend.fancybox": False, "legend.framealpha": 1.0, "pdf.fonttype": 42, "axes.axisbelow": True})

def rows(path):
    return list(csv.DictReader(open(os.path.join(HERE, path))))

SHORT = {"XMSS 10": "XMSS", "XMSSMT 20/2": "MT 20/2", "XMSSMT 40/4": "MT 40/4", "XMSSMT 60/12": "MT 60/12",
         "LMS H10": "LMS", "HSS 2xH10": "HSS 2/10", "HSS 4xH15 n24": "HSS 4/15*", "HSS 4xH5": "HSS 4/5"}

fig = plt.figure(figsize=(6.3, 2.12))
axa = fig.add_axes([0.065, 0.31, 0.255, 0.665])
axb = fig.add_axes([0.40, 0.31, 0.27, 0.665])
axc = fig.add_axes([0.745, 0.31, 0.245, 0.665])

def sub(ax, text):
    fig.text((ax.get_position().x0 + ax.get_position().x1) / 2, 0.01, text, ha="center", va="bottom", fontsize=8)

# (a) expected packet / standard signature against the gap g  (black lines, distinct markers and dashes)
M = {r["scheme"]: r for r in rows("results_model.csv")}
G = [1, 2, 4, 16, 64, 256]
style = {"XMSS 10": ("o", "-", "white"), "LMS H10": ("s", "-", "white"),
         "XMSSMT 20/2": ("^", "--", "black"), "HSS 2xH10": ("v", "--", "white"),
         "XMSSMT 40/4": ("D", ":", "black"), "XMSSMT 60/12": ("o", "-.", "black"),
         "HSS 4xH15 n24": ("s", (0, (5, 1.5, 1, 1.5, 1, 1.5)), "black")}
for s, (mk, ls, fc) in style.items():
    r = M[s]
    y = [100 * float(r[f"g{g}"]) / float(r["std"]) for g in G]
    axa.plot(G, y, color="black", ls=ls, marker=mk, ms=3.2, mfc=fc, mec="black", mew=0.6, label=SHORT[s])
axa.set_xscale("log", base=2)
axa.xaxis.set_major_locator(FixedLocator(G)); axa.xaxis.set_minor_locator(NullLocator())
axa.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
axa.set_xlim(0.75, 340); axa.set_ylim(0, 105); axa.set_yticks([0, 20, 40, 60, 80, 100])
axa.set_xlabel("Gap $g$ to the receiver's base")
axa.set_ylabel("Packet / standard signature (%)")
axa.legend(loc="center", bbox_to_anchor=(0.5, 0.655), ncol=4, handlelength=1.6, borderpad=0.25,
           labelspacing=0.15, handletextpad=0.2, columnspacing=0.3, borderaxespad=0.0, fontsize=5.0)
sub(axa, "(a) Expected packet (Equation 1)")

# (b) bytes on air per verified signature: grouped bars, standard (white) / Delta-HBS ACK/4 (gray)
T = rows("results_retransmission.csv")
def pick(v, s):
    return next(float(r["air_bytes_per_verified"]) for r in T if r["variant"] == v and r["scheme"] == s
                and r["profile"] == "LoRaWAN" and r["frame_loss"] == "0.05" and r["retries"] == "3")
stateful = [("XMSS 10 n32", "XMSS 10"), ("XMSS^MT 20/2 n32", "XMSSMT 20/2"), ("XMSS^MT 40/4 n32", "XMSSMT 40/4"),
            ("XMSS^MT 60/12 n32", "XMSSMT 60/12"), ("LMS H10 W8 n32", "LMS H10"), ("HSS 2xH10 W8 n32", "HSS 2xH10"),
            ("HSS 4xH15 W8 n24", "HSS 4xH15 n24")]
stateless = [("ML-DSA-44", "ML-DSA-44"), ("Falcon-512", "Falcon-512"), ("SLH-DSA-128s", "SLH-DSA-128s")]
w = 0.38
x = np.arange(len(stateful))
axb.bar(x - w / 2, [pick(v, "full") for v, _ in stateful], w, color="white", edgecolor="black", linewidth=0.5,
        label="Standard")
axb.bar(x + w / 2, [pick(v, "ack 4") for v, _ in stateful], w, color="0.45", edgecolor="black", linewidth=0.5,
        label="Delta-HBS, ACK/4")
xs = np.arange(len(stateless)) + len(stateful) + 0.4
axb.bar(xs, [pick(v, "full") for v, _ in stateless], w, color="white", edgecolor="black", linewidth=0.5,
        hatch="//////", label="Stateless")
axb.axvline(len(stateful) - 0.3, color="black", lw=0.4, ls=(0, (2, 2)))
axb.set_yscale("log"); axb.set_ylim(300, 200000)
axb.yaxis.set_major_locator(LogLocator(base=10, numticks=6))
axb.yaxis.set_minor_locator(LogLocator(base=10, subs=np.arange(2, 10) * 0.1, numticks=20))
axb.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"$10^{{{int(round(np.log10(v)))}}}$"))
axb.set_xticks(list(x) + list(xs))
axb.set_xticklabels([SHORT[s] for _, s in stateful] + [n for _, n in stateless], rotation=55, ha="right",
                    rotation_mode="anchor", fontsize=6.3)
axb.tick_params(axis="x", which="both", top=False, length=0)
axb.set_xlim(-0.6, xs[-1] + 0.6)
axb.set_ylabel("Bytes on air / verified sig.")
axb.legend(loc="upper right", ncol=1, handlelength=1.3, borderpad=0.3, labelspacing=0.2, handletextpad=0.4,
           fontsize=5.8, borderaxespad=0.3)
sub(axb, "(b) 218-B frames, 5% loss, 3 retries")

# (c) verification time on the M3: grouped bars with the speedup on top
B = {r["set"]: r for r in rows(os.path.join("mcu", "results_bench_summary.csv")) if r["board"] == "iotlab-m3"}
sets = ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH5"]
x = np.arange(len(sets))
a = np.array([float(B[s]["std_ms"]) for s in sets]) / 1000
b = np.array([float(B[s]["delta_ms"]) for s in sets]) / 1000
axc.bar(x - w / 2, a, w, color="white", edgecolor="black", linewidth=0.5, label="Standard")
axc.bar(x + w / 2, b, w, color="0.45", edgecolor="black", linewidth=0.5, label="Delta-HBS")
for k in range(len(sets)):
    axc.text(x[k], a[k] + 0.08, f"{a[k] / b[k]:.1f}$\\times$", ha="center", va="bottom", fontsize=5.8)
axc.set_ylim(0, 5); axc.set_yticks([0, 1, 2, 3, 4, 5])
axc.set_xticks(x)
axc.set_xticklabels([SHORT[s] for s in sets], rotation=55, ha="right", rotation_mode="anchor", fontsize=6.3)
axc.tick_params(axis="x", which="both", top=False, length=0)
axc.set_xlim(-0.6, len(sets) - 0.4)
axc.set_ylabel("Verification time on the M3 (s)")
axc.legend(loc="upper left", handlelength=1.3, borderpad=0.3, labelspacing=0.2, handletextpad=0.4, fontsize=5.8,
           borderaxespad=0.3)
sub(axc, "(c) Verification on the board")

for ax in (axa, axb, axc):
    ax.get_legend().get_frame().set_linewidth(0.5)
fig.savefig(os.path.join(OUT, "results.pdf"))
fig.savefig(os.path.join(OUT, "results.png"), dpi=220)

num = lambda v: f"{v:,.0f}".replace(",", "{,}")
facts = {"figmtstd": pick("XMSS^MT 60/12 n32", "full"), "figmtack": pick("XMSS^MT 60/12 n32", "ack 4"),
         "figmldsa": pick("ML-DSA-44", "full"), "fighssack": pick("HSS 4xH15 W8 n24", "ack 4"),
         "figfalcon": pick("Falcon-512", "full")}
open(os.path.join(TAB, "figure_facts.tex"), "w").write("".join(f"\\newcommand{{\\{k}}}{{{num(v)}}}\n" for k, v in facts.items()))
print("wrote results.pdf, results.png and figure_facts.tex")

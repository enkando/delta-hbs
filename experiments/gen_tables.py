"""Writes the LaTeX tables of the paper from the experiment outputs (run from experiments/)."""
import csv
import os
from collections import defaultdict
import delta_hbs as D

OUT = os.environ.get("DHBS_TABLES", "tables") + "/"   # LaTeX rows of the paper
os.makedirs(OUT, exist_ok=True)
PAPER = ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH15 n24"]
REAL = ["XMSS 10", "XMSSMT 20/2", "XMSSMT 40/4", "XMSSMT 60/12", "LMS H10", "HSS 2xH10", "HSS 4xH5"]
SHORT = {"XMSS 10": "XMSS 10", "XMSSMT 20/2": "MT 20/2", "XMSSMT 40/4": "MT 40/4", "XMSSMT 60/12": "MT 60/12",
         "LMS H10": "LMS H10", "HSS 2xH10": "HSS 2$\\times$10", "HSS 4xH15 n24": "HSS 4$\\times$15",
         "HSS 4xH5": "HSS 4$\\times$5"}


def rows(path):
    return list(csv.DictReader(open(path, encoding="utf8")))


def num(x, dec=0):
    s = f"{x:,.{dec}f}"
    return s.replace(",", "{,}")


def write(name, lines):
    with open(OUT + name, "w", encoding="utf8") as f:
        f.write("\n".join(lines) + "\n")


def fam(k):
    return "XMSS" if k == "XMSS 10" else ("XMSS\\textsuperscript{MT}" if k.startswith("XMSSMT") else k.split()[0])


# ---- Table: sizes without loss (formats) -------------------------------------------------
MEM = {r["scheme"]: r for r in csv.DictReader(open("results_memory.csv"))}
L = []; RED = {}; MEMR = {}
for k in PAPER:
    f = D.FORMATS[k]
    last = (1 << f.H) if f.d == 1 else (1 << 16)
    avg = sum(f.size(D.mu(i - 1, i)) for i in range(1, last)) / (last - 1)
    state = f.d * (2 * f.hp + 1) * f.n + (16 * f.d if f.fam != "xmss" else 0)
    pool = MEM[k]["pool_max"]
    air = {r["scheme"]: r for r in rows("results_lora.csv") if r["dr"] == "SF7"}[k]
    RED[k] = (f.d, 100 * (1 - avg / f.std)); MEMR[k] = (state, f.std / state, int(pool) / state)
    L.append(f"{f.label} & {num(f.std)} & {num(avg)} & {100 * (1 - avg / f.std):.1f}\\% & {num(state)} & {num(int(pool))}"
             f" & {float(air['std_air_s']):.1f} & {float(air['delta_air_s']):.1f} \\\\")
write("sizes.tex", L)
multi = [v for d, v in RED.values() if d > 1]
write("size_facts.tex", [f"\\newcommand{{\\redmin}}{{{min(v for _, v in RED.values()):.1f}}}",
                         f"\\newcommand{{\\redmax}}{{{max(v for _, v in RED.values()):.1f}}}",
                         f"\\newcommand{{\\redxmss}}{{{RED['XMSS 10'][1]:.1f}}}",
                         f"\\newcommand{{\\redlms}}{{{RED['LMS H10'][1]:.1f}}}",
                         f"\\newcommand{{\\redmultilo}}{{{min(multi):.1f}}}",
                         f"\\newcommand{{\\redmultihi}}{{{max(multi):.1f}}}",
                         f"\\newcommand{{\\statemin}}{{{num(min(v[0] for v in MEMR.values()))}}}",
                         f"\\newcommand{{\\statemax}}{{{num(max(v[0] for v in MEMR.values()))}}}",
                         f"\\newcommand{{\\sigratiolo}}{{{min(v[1] for v in MEMR.values()):.1f}}}",
                         f"\\newcommand{{\\sigratiohi}}{{{max(v[1] for v in MEMR.values()):.1f}}}",
                         f"\\newcommand{{\\poolratiolo}}{{{min(v[2] for v in MEMR.values()):.1f}}}",
                         f"\\newcommand{{\\poolratiohi}}{{{max(v[2] for v in MEMR.values()):.1f}}}"])

# ---- Table: real signatures ----------------------------------------------------------------
R = rows("results_real.csv")
g = {(r["scheme"], r["session"], r["receiver"]): r for r in R}
L = []; VA, VB = [], []
for k in REAL:
    a, b = g[(k, "ACK/4", "compact")], g[(k, "ruler 2", "pool")]
    allr = [r for r in R if r["scheme"] == k]
    f = D.FORMATS.get(k) or D.FORMATS["HSS 4xH5"]
    tam = sum(int(r["tampered"]) for r in allr)
    forg = sum(int(r["forgeries"]) for r in allr)
    pz = sum(int(r["poison"]) for r in allr)
    pacc = sum(int(r["poison_acc"]) for r in allr)
    aud = sum(int(r["audit_fail"]) for r in allr)
    ver = sum(int(r["verified"]) for r in allr)
    # honest packets delivered that were verified (a modified packet that still carries the honest
    # content, because the flipped bit fell in a node the receiver did not need, is not counted)
    va = 100 * (int(a["verified"]) - int(a["tam_accepted_harmless"])) / int(a["honest"])
    vb = 100 * (int(b["verified"]) - int(b["tam_accepted_harmless"])) / int(b["honest"])
    ots = int(a["ots"]) / max(1, int(a["verified"]) + int(a["tampered"]))
    VA.append(va); VB.append(vb)
    L.append(f"{SHORT[k]} & {num(int(a['bytes']) / int(a['sent']))} & {num(f.std)} & {va:.1f} & {vb:.1f} ({b['acc_late']}) & "
             f"{tam} / {forg} & {pz} / {pacc} & {num(ver)} / {aud} & {ots:.2f} / {f.d} \\\\")
write("real.tex", L)
C = rows("results_crossval.csv")
pairs = sum(int(g[(k, "ACK/4", "compact")]["pairs"]) for k in REAL)
pair_bad = sum(int(g[(k, "ACK/4", "compact")]["pair_bad"]) for k in REAL)
fmt_bad = sum(int(g[(k, "ACK/4", "compact")]["fmt_bad"]) for k in REAL)
nsig = sum(int(g[(k, "ACK/4", "compact")]["N"]) for k in REAL)
write("real_facts.tex", [f"\\newcommand{{\\realpairs}}{{{num(pairs)}}}", f"\\newcommand{{\\realpairbad}}{{{pair_bad}}}",
                         f"\\newcommand{{\\realfmtbad}}{{{fmt_bad}}}", f"\\newcommand{{\\realsigs}}{{{num(nsig)}}}",
                         f"\\newcommand{{\\crossruns}}{{{len(C)}}}",
                         f"\\newcommand{{\\realtampered}}{{{num(sum(int(r['tampered']) for r in R))}}}",
                         f"\\newcommand{{\\realforged}}{{{num(sum(int(r['poison']) for r in R))}}}",
                         f"\\newcommand{{\\realaudited}}{{{num(sum(int(r['verified']) for r in R))}}}",
                         f"\\newcommand{{\\realharmless}}{{{sum(int(r['tam_accepted_harmless']) for r in R)}}}",
                         f"\\newcommand{{\\crossidentical}}{{{sum(1 for c in C if c['identical_decisions'] == 'True')}}}",
                         f"\\newcommand{{\\realackmin}}{{{min(VA):.1f}}}",
                         f"\\newcommand{{\\realpoollo}}{{{min(VB):.1f}}}", f"\\newcommand{{\\realpoolhi}}{{{max(VB):.1f}}}",
                         f"\\newcommand{{\\realverlo}}{{{min(VA + VB):.1f}}}", f"\\newcommand{{\\realverhi}}{{{max(VA + VB):g}}}"])

# ---- Tables from the symbolic runs -----------------------------------------------------------
def rel(r):
    """Bytes per verified signature, relative to sending standard signatures over the same channel."""
    if "rel" in r:
        return r["rel"]
    return 100 * float(r["bytes_per_verified"]) / (float(r["std"]) * int(r["sent"]) / int(r["delivered"]))


def load_grid_mean(channel):
    """Mean over seed 1 (results_grid.csv) and seeds 2-5 (results_seeds.csv)."""
    acc = defaultdict(list)
    for r in rows("results_grid.csv"):
        if r["channel"] == channel:
            acc[(r["strategy"], r["receiver"], r["scheme"])].append(r)
    for r in rows("results_seeds.csv"):
        if r["channel"].startswith(channel + " seed"):
            acc[(r["strategy"], r["receiver"], r["scheme"])].append(r)
    G = defaultdict(dict)
    for (st, rk, sc), rs in acc.items():
        G[(st, rk)][sc] = {"verified_pct": sum(float(x["verified_pct"]) for x in rs) / len(rs),
                           "rel": sum(rel(x) for x in rs) / len(rs), "n": len(rs)}
    return G


def row(label, by_scheme):
    v = [float(by_scheme[k]["verified_pct"]) for k in PAPER]
    lo, hi = min(v), max(v)
    vs = f"{lo:.1f}" if f"{lo:.1f}" == f"{hi:.1f}" else f"{lo:.1f}--{hi:.1f}"
    return f"{label} & {vs} & " + " & ".join(f"{rel(by_scheme[k]):.1f}" for k in PAPER) + " \\\\"


LAB = {"delta": "Plain delta", "key 16": "Keyframe, $K=16$", "window 4": "Window, $w=4$", "window 16": "Window, $w=16$",
       "ruler 2": "Ruler, $a=2$", "ruler 4": "Ruler, $a=4$", "NACK": "NACK", "ACK/1": "ACK every signature",
       "ACK/4": "ACK every 4", "adaptive": "Adaptive"}
STR9 = ["delta", "key 16", "window 4", "ruler 2", "ruler 4", "NACK", "ACK/1", "ACK/4", "adaptive"]


def load_grid(src, channel):
    G = defaultdict(dict)
    for r in rows(src):
        if r["channel"] == channel:
            G[(r["strategy"], r["receiver"])][r["scheme"]] = r
    return G


def block(G, strats, rk, title, ncol=9):
    L = [f"\\multicolumn{{{ncol}}}{{@{{}}l}}{{\\emph{{{title}}}}} \\\\"]
    L += [row(LAB[s], G[(s, rk)]) for s in strats]
    return L


Gb = load_grid_mean("10% bursts + reorder")
assert all(v["n"] == 5 for d in Gb.values() for v in d.values())
IC = rows("results_seeds_ci.csv")
good = [r for r in IC if r["strategy"] not in ("delta", "key 16", "window 4")]
bad_ = [r for r in IC if r["strategy"] in ("delta", "window 4")]
Ga = load_grid("results_adaptive.csv", "changing")
L = block(Gb, STR9, "compact", "10\\% burst loss and 5\\% reordering, compact receiver") + ["\\midrule"]
L += block(Gb, ["delta", "ruler 4", "NACK", "ACK/4", "adaptive"], "pool",
           "10\\% burst loss and 5\\% reordering, candidate pool")
for sname in ("window 4", "window 16", "NACK", "adaptive"):
    v = [float(Ga[(sname, "compact")][k]["verified_pct"]) for k in PAPER]
    c = [rel(Ga[(sname, "compact")][k]) for k in PAPER]
    print("changing channel", sname, f"ver {min(v):.1f}-{max(v):.1f}", "cost", " ".join(f"{x:.1f}" for x in c))
write("grid.tex", L)
G1 = load_grid("results_grid.csv", "1% ind.")
facts = []
def mm(G, s, rk, f=rel):
    v = [f(G[(s, rk)][k]) for k in PAPER]
    return min(v), max(v)
vd = [float(Gb[("delta", "compact")][k]["verified_pct"]) for k in PAPER]
facts.append(f"\\newcommand{{\\burstdeltaverlo}}{{{min(vd):.1f}}}\\newcommand{{\\burstdeltaverhi}}{{{max(vd):.1f}}}")
x = [rel(rows_) for rows_ in [load_grid("results_grid.csv", "10% ind.")[("delta", "compact")][k] for k in ("XMSS 10", "LMS H10")]]
facts.append(f"\\newcommand{{\\deltaworsexmss}}{{{x[0]:.1f}}}\\newcommand{{\\deltaworselms}}{{{x[1]:.1f}}}")
v1 = [float(G1[(s, "compact")][k]["verified_pct"]) for s in STR9 if s not in ("delta", "key 16") for k in PAPER]
facts.append(f"\\newcommand{{\\lightmin}}{{{min(v1):.1f}}}")
vr = [float(Gb[("ruler 4", "pool")][k]["verified_pct"]) for k in PAPER]
facts.append(f"\\newcommand{{\\rulerpoolver}}{{{min(vr):.1f}}}")
facts.append(f"\\newcommand{{\\cigood}}{{{max(max(float(r['verified_ci95']), float(r['cost_ci95'])) for r in good):.1f}}}")
facts.append(f"\\newcommand{{\\cibad}}{{{max(float(r['verified_ci95']) for r in bad_):.0f}}}")
write("grid_facts.tex", facts)

A = defaultdict(dict)
for r in rows("results_attacks.csv"):
    A[r["channel"]][r["scheme"]] = r
ATT = [("no attack", "No attack (5\\% loss)"), ("drops only (10%)", "Drops only (10\\% loss)"),
       ("off-path, no tags, latest", "Forged ACKs, no tags"), ("off-path, tags, latest", "Forged ACKs, tags"),
       ("off-path NACK, no tags, latest", "Forged NACKs, no tags"), ("off-path NACK, tags, latest", "Forged NACKs, tags"),
       ("on-path, tags, latest", "Drop + valid ACK (5\\%)")]
L = ["\\multicolumn{9}{@{}l}{\\emph{ACK every 4, compact receiver, 5\\% loss; forged feedback at rate 0.2 per packet}} \\\\"]
for key, lab in ATT:
    if key == "midrule":
        L += ["\\midrule", "\\multicolumn{9}{@{}l}{\\emph{Ruler, $a=2$, candidate pool, 10\\% burst loss, 5\\% reordering}} \\\\"]
        continue
    L.append(row(lab, A[key]))
write("attacks.tex", L)
mx = max(abs(float(A[f"{a} {p}"][k]["verified_pct"]) - float(A[f"{a} latest"][k]["verified_pct"]))
         for k in PAPER for a in ("off-path, no tags,", "off-path, tags,", "on-path, no tags,", "on-path, tags,") for p in ("max",))
pv = [float(A[c][k]["verified_pct"]) for c in ("poison 5%", "poison 20%") for k in PAPER]
pc = max(abs(rel(A[c][k]) - rel(A["poison 0%"][k])) for c in ("poison 5%", "poison 20%") for k in PAPER)
nk_v, nk_k = max((rel(A["off-path NACK, no tags, latest"][k]) / rel(A["no attack"][k]), k) for k in PAPER)   # forged NACKs
write("attack_facts.tex", [f"\\newcommand{{\\policydiff}}{{{mx:.1f}}}",
                           f"\\newcommand{{\\poisonverlo}}{{{min(pv):.1f}}}\\newcommand{{\\poisonverhi}}{{{max(pv):.1f}}}",
                           f"\\newcommand{{\\poisoncost}}{{{pc:.1f}}}",
                           f"\\newcommand{{\\nackinflate}}{{{100 * (nk_v - 1):.0f}}}",
                           f"\\newcommand{{\\nackinflateset}}{{{D.FORMATS[nk_k].label}}}",
                           f"\\newcommand{{\\fbrejected}}{{{num(int(A['off-path, tags, latest']['XMSS 10']['fb_rejected']))}}}",
                           f"\\newcommand{{\\forgedpackets}}{{{num(sum(int(A[c][k]['poison']) for c in ('poison 5%', 'poison 20%') for k in PAPER))}}}"])

# ---- closed-form cost model (exp_model.py) ----------------------------------------------------
L = []
for r in rows("results_model.csv"):
    L.append(f"{SHORT[r['scheme']]} & {num(int(r['std']))} & " + " & ".join(num(int(r[f'g{g}'])) for g in (1, 2, 4, 16, 64, 256)) + " \\\\")
write("model.tex", L)
V = rows("results_model_validation.csv")
Mo = {r["scheme"]: r for r in rows("results_model.csv")}
write("model_facts.tex", [f"\\newcommand{{\\modelcells}}{{{len(V)}}}",
                          f"\\newcommand{{\\modelmaxerr}}{{{100 * max(float(v['rel_error']) for v in V):.2f}}}",
                          f"\\newcommand{{\\modelmederr}}{{{100 * sorted(float(v['rel_error']) for v in V)[len(V) // 2]:.2f}}}",
                          # growth of the expected packet from g=1 to g=16, quoted in the text
                          *(f"\\newcommand{{\\model{t}}}{{{100 * (int(Mo[k]['g16']) / int(Mo[k]['g1']) - 1):.0f}}}"
                            for t, k in (("xmss", "XMSS 10"), ("mt", "XMSSMT 60/12"), ("lms", "LMS H10"), ("hss", "HSS 4xH15 n24")))])

# ---- several receivers (exp_multi.py) ---------------------------------------------------------
M = defaultdict(dict)
for r in rows("results_multi.csv"):
    M[(r["channel"], r["strategy"])][(r["scheme"], int(r["R"]))] = r
MS = ["XMSS 10", "XMSSMT 60/12", "HSS 4xH15 n24"]
L = []
for sname, lab in (("ruler 2", "Ruler, $a=2$"), ("ruler 4", "Ruler, $a=4$"), ("NACK", "NACK"), ("ACK/4", "ACK every 4"),
                   ("adaptive", "Adaptive")):
    cells = M[("10% bursts", sname)]
    v = [float(x["verified_pct"]) for x in cells.values()]
    vs = f"{min(v):.1f}" if f"{min(v):.1f}" == f"{max(v):.1f}" else f"{min(v):.1f}--{max(v):.1f}"
    L.append(f"{lab} & {vs} & " + " & ".join(f"{float(cells[(k, R)]['rel_cost']):.1f}" for k in MS for R in (1, 16, 64)) + " \\\\")
write("multi.tex", L)
ack, ada = M[("10% bursts", "ACK/4")], M[("10% bursts", "adaptive")]
write("multi_facts.tex", [
    f"\\newcommand{{\\multifbshare}}{{{float(ack[('HSS 4xH15 n24', 64)]['fb_share']):.0f}}}",
    f"\\newcommand{{\\multiackone}}{{{float(ack[('HSS 4xH15 n24', 1)]['rel_cost']):.1f}}}",
    f"\\newcommand{{\\multiacksixtyfour}}{{{float(ack[('HSS 4xH15 n24', 64)]['rel_cost']):.1f}}}",
    f"\\newcommand{{\\multiadafb}}{{{float(ada[('HSS 4xH15 n24', 64)]['fb_share']):.0f}}}"])

# ---- LoRa airtime ----------------------------------------------------------------------------
L = []
for r in rows("results_lora.csv"):
    if r["dr"] not in ("SF7", "SF12"):
        continue
    if r["dr"] == "SF7":
        cur = [SHORT[r["scheme"]]]
    cur += [r["std_frames"], f"{float(r['std_air_s']):.1f}", f"{float(r['delta_frames']):.1f}", f"{float(r['delta_air_s']):.1f}"]
    if r["dr"] == "SF12":
        L.append(" & ".join(cur) + " \\\\")
write("lora.tex", L)

# ---- bytes on air with fragmentation (resync_arq_sim.py) --------------------------------------
Aw = rows("results_retransmission.csv")
ga = {(r["variant"], r["scheme"], r["profile"], r["frame_loss"], r["retries"]): float(r["air_bytes_per_verified"]) for r in Aw}
order = [("XMSS 10 n32", "XMSS 10"), ("XMSS^MT 20/2 n32", "MT 20/2"), ("XMSS^MT 40/4 n32", "MT 40/4"),
         ("XMSS^MT 60/12 n32", "MT 60/12"), ("LMS H10 W8 n32", "LMS H10"), ("HSS 2xH10 W8 n32", "HSS 2$\\times$10"),
         ("HSS 4xH15 W8 n24", "HSS 4$\\times$15"), ("ML-DSA-44", "ML-DSA-44"), ("Falcon-512", "Falcon-512"),
         ("SLH-DSA-128s", "SLH-DSA-128s")]


def cw(v, s, p, q, R_):
    k = (v, s, p, q, R_)
    return num(ga[k]) if k in ga else "--"


STATELESS = ("ML-DSA-44", "Falcon-512", "SLH-DSA-128s")
L = []
for v, lab in order:
    if v in STATELESS:
        continue
    c = [cw(v, s, "LoRaWAN", "0.01", "0") for s in ("full", "ruler 2", "nack 1", "ack 4")] + \
        [cw(v, s, "LoRaWAN", "0.01", "3") for s in ("full", "ack 4")] + [cw(v, s, "UDP/IPv6", "0.01", "0") for s in ("full", "ack 4")]
    L.append(lab + " & " + " & ".join(c) + " \\\\")
write("wire.tex", L)
# stateless baselines: only the standard signature exists, so they get their own rows and columns
L = [lab + " & " + " & ".join([cw(v, "full", "LoRaWAN", "0.01", "0"), cw(v, "full", "LoRaWAN", "0.01", "3"),
                              cw(v, "full", "UDP/IPv6", "0.01", "0")]) + " \\\\" for v, lab in order if v in STATELESS]
write("wire_stateless.tex", L)
# ---- numbers quoted in the text ----------------------------------------------------------------
# OTS verifications per accepted signature, as in real.tex: compact with ACK/4 and pool with the ruler
def ots_per(r):
    return int(r["ots"]) / max(1, int(r["verified"]) + int(r["tampered"]))
oc = [ots_per(g[(k, "ACK/4", "compact")]) for k in REAL]
op = [ots_per(r) for r in R if r["receiver"] == "pool" and r["session"] != "ACK/4"]
# channel that changes over time (exp_sym.py adaptive), compact receiver
Ad = [r for r in rows("results_adaptive.csv") if r["receiver"] == "compact"]
def arange(st):
    v = [float(r["verified_pct"]) for r in Ad if r["strategy"] == st]
    return min(v), max(v)
def aexcess(st):
    nk = {r["scheme"]: rel(r) for r in Ad if r["strategy"] == "NACK"}
    return max(rel(r) - nk[r["scheme"]] for r in Ad if r["strategy"] == st)
w4, ad = arange("window 4"), arange("adaptive")
# LoRa time on air (lora_airtime.py), XMSS^MT 60/12
Lr = {(r["scheme"], r["dr"]): r for r in rows("results_lora.csv")}
lr7, lr12 = Lr[("XMSSMT 60/12", "SF7")], Lr[("XMSSMT 60/12", "SF12")]
# fragmentation (resync_arq_sim.py): the 128-frame signature without retransmission
Wf = [r for r in Aw if r["variant"] == "XMSS^MT 60/12 n32" and r["profile"] == "LoRaWAN" and r["frame_loss"] == "0.01" and r["retries"] == "0"]
wfull = next(r for r in Wf if r["scheme"] == "full"); wack = next(r for r in Wf if r["scheme"] == "ack 4")
write("text_facts.tex", [
    f"\\newcommand{{\\otscmin}}{{{min(oc):.2f}}}", f"\\newcommand{{\\otscmax}}{{{max(oc):.2f}}}",
    f"\\newcommand{{\\otspmin}}{{{min(op):.2f}}}", f"\\newcommand{{\\otspmax}}{{{max(op):.2f}}}",
    f"\\newcommand{{\\adwfourlo}}{{{w4[0]:.1f}}}", f"\\newcommand{{\\adwfourhi}}{{{w4[1]:.1f}}}",
    f"\\newcommand{{\\adwsixteen}}{{{aexcess('window 16'):.0f}}}",
    f"\\newcommand{{\\adlo}}{{{ad[0]:.1f}}}", f"\\newcommand{{\\adhi}}{{{ad[1]:.1f}}}",
    f"\\newcommand{{\\adexcess}}{{{aexcess('adaptive'):.1f}}}",
    f"\\newcommand{{\\wirever}}{{{float(wfull['verified_pct']):.1f}}}",
    f"\\newcommand{{\\wirefull}}{{{num(float(wfull['air_bytes_per_verified']))}}}",
    f"\\newcommand{{\\wireack}}{{{num(float(wack['air_bytes_per_verified']))}}}",
    f"\\newcommand{{\\lorastdmin}}{{{float(lr7['std_interval_s']) / 60:.0f}}}",
    f"\\newcommand{{\\loradeltamin}}{{{float(lr7['delta_interval_s']) / 60:.1f}}}",
    f"\\newcommand{{\\lorastdframes}}{{{int(lr12['std_frames'])}}}",
    f"\\newcommand{{\\lorastdair}}{{{float(lr12['std_air_s']) / 60:.0f}}}",
    f"\\newcommand{{\\loradeltaframes}}{{{float(lr12['delta_frames']):.0f}}}",
    f"\\newcommand{{\\loradeltaair}}{{{float(lr12['delta_air_s']) / 60:.1f}}}"])

for n in ("multi.tex", "multi_facts.tex", "model.tex", "model_facts.tex", "sizes.tex", "size_facts.tex", "real.tex", "real_facts.tex", "grid.tex", "grid_facts.tex", "attacks.tex", "attack_facts.tex", "lora.tex", "wire.tex", "wire_stateless.tex", "text_facts.tex"):
    print("==", n)
    print(open(OUT + n, encoding="utf8").read())

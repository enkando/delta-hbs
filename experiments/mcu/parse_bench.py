"""Parses on-board benchmark logs (paired design) into per-signature pairs and per-board summaries.
usage: python parse_bench.py LOGDIR [LOGDIR ...]   -> results_bench_pairs.csv, results_bench_summary.csv
A log holds one run: 'DHBS begin', PKT lines (Delta-HBS stream), STD lines (same signatures, full packets), 'DHBS end'.
Summary: paired means over signatures verified both ways; speedup = mean ratio std/delta with a 95% t interval."""
import csv, glob, math, os, re, statistics as st, sys

T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228, 12: 2.179,
       15: 2.131, 20: 2.086, 25: 2.060, 30: 2.042, 40: 2.021, 60: 2.000, 120: 1.980}
def t95(df):
    ks = sorted(T95); return T95[max(k for k in ks if k <= df)] if df < 1000 else 1.96
KV = re.compile(r"(\w+)=([^\s]+)")

def parse(path):
    txt = open(path, errors="replace").read()
    b = txt.rfind("DHBS begin")
    if b < 0 or txt.find("DHBS end", b) < 0:
        return None
    body = txt[b:txt.find("\n", txt.find("DHBS end", b)) + 1]
    lines = body.splitlines()
    head = dict(KV.findall(lines[0])); end = dict(KV.findall([l for l in lines if l.startswith("DHBS end")][0]))
    head["set"] = lines[0].split("set=")[1].split(" init=")[0]
    pk, sd = {}, {}
    for l in lines:
        if l.startswith("PKT "):
            d = dict(KV.findall(l))
            if d["exp"] == "0" and d["dec"] == "0":
                pk.setdefault(int(d["idx"]), d)
        elif l.startswith("STD "):
            d = dict(KV.findall(l)); sd[int(d["idx"])] = d
    first = min(pk) if pk else None
    pairs = [(i, sd[i], pk[i]) for i in sorted(sd) if i in pk and i != first]
    return head, end, pairs

def main():
    rows, summ = [], []
    for d in sys.argv[1:]:
        for f in sorted(glob.glob(os.path.join(d, "**", "*.log"), recursive=True)):
            r = parse(f)
            if not r:
                continue
            head, end, pairs = r
            board = head.get("board", "?")
            if board.startswith("linux"):                 # IoT-LAB Linux nodes: name from the log folder
                d = os.path.basename(os.path.dirname(f))
                board = "a8" if "a8" in d else "rpi3" if "rpi3" in d else d
            s = head["set"]
            for i, a, b in pairs:
                rows.append([board, s, i, b["c"], b["len"], a["len"], a["us"], b["us"], a["sha"], b["sha"]])
            if not pairs:
                continue
            ratio = [int(a["us"]) / max(int(b["us"]), 1) for _, a, b in pairs]
            n = len(ratio); m = st.mean(ratio); h = t95(n - 1) * st.stdev(ratio) / math.sqrt(n) if n > 1 else float("nan")
            us_std = [int(a["us"]) for _, a, _ in pairs]; us_del = [int(b["us"]) for _, _, b in pairs]
            sha_std = [int(a["sha"]) for _, a, _ in pairs]; sha_del = [int(b["sha"]) for _, _, b in pairs]
            per_block = sum(us_std + us_del) / max(sum(sha_std + sha_del), 1)
            ssize = int(end.get("stack_size", 0)); sfree = int(end.get("stack_free", 0))
            summ.append([board, s, n, round(st.mean(us_std) / 1000, 2), round(st.mean(us_del) / 1000, 2), round(m, 2), round(h, 2),
                         round(st.mean(sha_std)), round(st.mean(sha_del)), round(per_block, 2), end.get("mismatches"),
                         head.get("state"), head.get("rx_struct"), ssize - sfree if ssize else ""])
    with open("results_bench_pairs.csv", "w", newline="") as f:
        w = csv.writer(f); w.writerow(["board", "set", "idx", "c", "delta_len", "std_len", "std_us", "delta_us", "std_sha", "delta_sha"]); w.writerows(rows)
    with open("results_bench_summary.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["board", "set", "pairs", "std_ms", "delta_ms", "speedup", "speedup_ci95", "std_sha", "delta_sha",
                    "us_per_block", "mismatches", "state_B", "rx_struct_B", "stack_used_B"]); w.writerows(summ)
    for r in summ:
        print(*r)

if __name__ == "__main__":
    main()

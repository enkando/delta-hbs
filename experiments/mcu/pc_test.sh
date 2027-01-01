#!/bin/sh
# Cross-checks the portable C receiver against the Python receiver and the reference verifiers on the PC:
# one stream per parameter set (10% loss, 5% bit flips, 3% insufficient coverage), then the library's
# test_rx (c/tests). Needs the native build of ../build_native.sh.
set -eu
cd "$(dirname "$0")"
MAKE=${MAKE:-make}; $MAKE -s -C ../../c build/test_rx
rm -rf vectors; mkdir -p vectors
for s in "XMSS 10" "XMSSMT 20/2" "XMSSMT 40/4" "XMSSMT 60/12" "LMS H10" "HSS 2xH10" "HSS 4xH5"; do
  t=$(echo "$s" | tr ' /' '__')
  python gen_vectors.py "$s" 350 1 vectors/$t.bin > vectors/$t.bin.log
  T=../../c/build/test_rx; [ -x $T.exe ] && T=$T.exe; $T vectors/$t.bin >> vectors/$t.bin.log
done
cat vectors/*.log > results_pc.txt
python - <<'P'
import re, os
t = open("results_pc.txt").read()
pk = sum(int(x) for x in re.findall(r"\| (\d+) packets:", t)); mm = sum(int(x) for x in re.findall(r"mismatches (\d+)", t))
fails = sum(int(x) for x in re.findall(r"std ref fails (\d+)/", t)); nstd = sum(int(x) for x in re.findall(r"std ref fails \d+/(\d+)", t))
d = os.environ.get("DHBS_TABLES", os.path.join("..", "tables")); os.makedirs(d, exist_ok=True)
out = os.path.join(d, "pc_facts.tex")
open(out, "w").write(f"\\newcommand{{\\pcpackets}}{{{pk:,}}}\n\\newcommand{{\\pcmism}}{{{mm}}}\n\\newcommand{{\\pcstd}}{{{nstd}}}\n\\newcommand{{\\pcstdfail}}{{{fails}}}\n".replace(",", "{,}"))
print("packets", pk, "mismatches", mm, "std", nstd, "std fails", fails)
P

#!/bin/sh
# Regenerates every result of the paper from scratch, in order, then its tables and numbers.
# Earlier outputs are moved to old/<date>/ and never read again.
set -eu
cd "$(dirname "$0")"
OLD="old/$(date +%Y%m%d-%H%M%S)"; mkdir -p "$OLD"
mv results_*.csv logs "$OLD"/ 2>/dev/null || true
mkdir -p logs
log() { echo "$(date +%H:%M:%S) $*"; }
log native;   sh build_native.sh           > logs/log_native.txt 2>&1
log memory;   python exp_memory.py            > logs/log_memory.txt 2>&1
log lora;     python lora_airtime.py          > logs/log_lora.txt 2>&1
log real;     python exp_real.py              > logs/log_real.txt 2>&1
log crossfix; python crossfix.py              >> logs/log_real.txt 2>&1
log grid;     python exp_sym.py grid          > logs/log_grid.txt 2>&1
log attacks;  python exp_sym.py attacks       > logs/log_attacks.txt 2>&1
log adaptive; python exp_sym.py adaptive      > logs/log_adaptive.txt 2>&1
log seeds;    python exp_sym.py seeds         > logs/log_seeds.txt 2>&1
log ic;       python ic_seeds.py              > logs/log_ic.txt 2>&1
log model;    python exp_model.py             > logs/log_model.txt 2>&1
log multi;    python -u exp_multi.py          > logs/log_multi.txt 2>&1
log wire;     python resync_arq_sim.py results_retransmission.csv > logs/log_wire.txt 2>&1
log tables;   python gen_tables.py            > logs/log_tables.txt 2>&1
log figures;  python gen_figures.py           > logs/log_figures.txt 2>&1
log done

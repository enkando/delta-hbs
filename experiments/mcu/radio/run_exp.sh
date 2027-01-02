#!/bin/bash
# Waits for a submitted experiment, flashes the radio firmware, runs one campaign profile and stops the
# experiment. Runs on the frontend of the nodes' site; that site's frontend must hold IoT-LAB credentials.
# usage: run_exp.sh EXP_ID SITE ARCHI IDS ELF PROFILE TX RX     (IDS as "5+6")
set -u
ID=$1 SITE=$2 ARCHI=$3 IDS=$4 ELF=$5 PROF=$6 TX=$7 RX=$8
cd "$(dirname "$0")"; mkdir -p out
LOG=out/run_$PROF.log
iotlab-experiment wait -i "$ID" --timeout 86400 >> "$LOG" 2>&1 || exit 1
echo "$(date -u +%FT%TZ) $ID running" >> "$LOG"; sleep 20
iotlab-node -i "$ID" --flash "$ELF" -l "$SITE,$ARCHI,$IDS" >> "$LOG" 2>&1; sleep 10
python3 campaign.py "$PROF" "$TX" "$RX" >> "out/campaign_$PROF.log" 2>&1 < /dev/null
echo "$(date -u +%FT%TZ) campaign finished" >> "$LOG"
iotlab-experiment stop -i "$ID" >> "$LOG" 2>&1

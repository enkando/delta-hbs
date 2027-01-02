#!/bin/bash
# Continuation reservation for a campaign: waits for the experiment, waits until no campaign of the profile is
# running (the one of the previous reservation fails its last sessions once its nodes are gone), flashes, runs the
# campaign (it skips finished sessions) and stops the experiment. usage as run_exp.sh.
set -u
ID=$1 SITE=$2 ARCHI=$3 IDS=$4 ELF=$5 PROF=$6 TX=$7 RX=$8
cd "$(dirname "$0")"; LOG=out/run_$PROF.log
iotlab-experiment wait -i "$ID" --timeout 86400 >> "$LOG" 2>&1 || exit 1
while pgrep -f "campaign.py $PROF " > /dev/null; do sleep 30; done
echo "$(date -u +%FT%TZ) $ID running (continuation)" >> "$LOG"; sleep 20
iotlab-node -i "$ID" --flash "$ELF" -l "$SITE,$ARCHI,$IDS" >> "$LOG" 2>&1; sleep 10
python3 campaign.py "$PROF" "$TX" "$RX" >> "out/campaign_$PROF.log" 2>&1 < /dev/null
echo "$(date -u +%FT%TZ) campaign finished" >> "$LOG"
iotlab-experiment stop -i "$ID" >> "$LOG" 2>&1

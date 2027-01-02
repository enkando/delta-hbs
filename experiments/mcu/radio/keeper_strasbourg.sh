#!/bin/bash
# Keeps the Strasbourg radio campaigns going across reservations (this frontend holds no IoT-LAB credentials, so the
# reservations are submitted and the nodes flashed from the Grenoble frontend). Every minute, for each profile that
# still has sessions to run and no campaign running: if both nodes' serial ports have answered for 5 minutes in a row
# (the nodes are in a running reservation and have been flashed), start the campaign again; it skips the finished
# sessions and restarts an unfinished one from scratch. Stops when every profile is complete or at the deadline.
cd ~/dhbs/radio; DEADLINE=$1
declare -A UP
prof_done() { python3 - "$1" <<'P'
import sys, campaign as C
p = sys.argv[1]; label, sets, strats, n, opts = C.PROFILES[p]
tags = [f"{p}__{s.replace(' ', '_').replace('/', '-')}__{st}{'' if a == '-' else a}" for s in sets for st, a, fb, k in strats]
sys.exit(0 if all(C.done(f"out/{t}.csv", n) for t in tags) else 1)
P
}
while [ "$(date +%s)" -lt "$DEADLINE" ]; do
  left=0
  for spec in "openmote-24 openmoteb-13 openmoteb-14" "openmote-subghz openmoteb-5 openmoteb-6"; do
    set -- $spec; P=$1 TX=$2 RX=$3
    prof_done $P && continue; left=1
    pgrep -f "campaign.py $P " > /dev/null && { UP[$P]=0; continue; }
    if nc -z -w 3 $TX 20000 && nc -z -w 3 $RX 20000; then UP[$P]=$(( ${UP[$P]:-0} + 1 )); else UP[$P]=0; fi
    if [ "${UP[$P]}" -ge 5 ]; then
      echo "$(date -u +%FT%TZ) keeper: restart $P" >> out/keeper.log
      nohup python3 campaign.py $P $TX $RX >> out/campaign_$P.log 2>&1 < /dev/null &
      UP[$P]=0
    fi
  done
  [ $left = 0 ] && { echo "$(date -u +%FT%TZ) keeper: all profiles complete" >> out/keeper.log; exit 0; }
  sleep 60
done
echo "$(date -u +%FT%TZ) keeper: deadline" >> out/keeper.log

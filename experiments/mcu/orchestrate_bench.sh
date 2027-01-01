#!/bin/sh
# Flashes every benchmark firmware of one board (out/bench/<board>_*.elf) on its reserved node, through
# the frontend whose REST client is authorized (iotlab-auth; $IOTLAB_REST, default grenoble), and records
# one complete run from the node's site frontend (serial_capture.py, copied there by deploy_frontend.sh).
# usage: IOTLAB_USER=login orchestrate_bench.sh EXP_ID NODE_FQDN BOARD TIMEOUT_S
set -u
EXP=$1; NODE=$2; BOARD=$3; TMO=${4:-1800}
U=${IOTLAB_USER:?set IOTLAB_USER}; REST=${IOTLAB_REST:-grenoble}
K=${IOTLAB_KEY:-$HOME/.ssh/id_ed25519}; O="-i $K -o IdentitiesOnly=yes -o BatchMode=yes -o ServerAliveInterval=30"
SHORT=${NODE%%.*}; SITE=$(echo $NODE | cut -d. -f2); ARCHI=${SHORT%-*}; NUM=${SHORT##*-}
OUT="$(dirname "$0")/results_bench"; mkdir -p "$OUT"
for fw in "$(dirname "$0")"/out/bench/${BOARD}_*.elf; do
  tag=$(basename "$fw" .elf)
  [ -s "$OUT/${tag}.log" ] && grep -q "DHBS end" "$OUT/${tag}.log" && { echo "skip $tag"; continue; }
  scp -q $O "$fw" $U@$REST.iot-lab.info:dhbs/fw/ || { echo "scp fail $tag"; continue; }
  ssh $O $U@$REST.iot-lab.info "iotlab-node -i $EXP --flash dhbs/fw/$tag.elf -l $SITE,$ARCHI,$NUM" > "$OUT/${tag}.flash" 2>&1
  grep -q '"0"' "$OUT/${tag}.flash" || { echo "flash fail $tag: $(tr -d '\n' < "$OUT/${tag}.flash" | cut -c1-160)"; continue; }
  ssh $O $U@$SITE.iot-lab.info "python3 dhbs/serial_capture.py $NODE dhbs/logs/$tag.log $TMO"
  scp -q $O $U@$SITE.iot-lab.info:dhbs/logs/$tag.log "$OUT/" && grep -h "DHBS end" "$OUT/$tag.log" | head -1
done

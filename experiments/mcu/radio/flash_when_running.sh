#!/bin/bash
# For a continuation reservation of Strasbourg nodes: waits for it and flashes the radio firmware (the Strasbourg
# keeper then restarts the campaign). usage: flash_when_running.sh EXP_ID SITE ARCHI IDS ELF
set -u
ID=$1; cd "$(dirname "$0")"; LOG=out/flash_$ID.log
iotlab-experiment wait -i "$ID" --timeout 86400 >> "$LOG" 2>&1 || exit 1
sleep 20; iotlab-node -i "$ID" --flash "$5" -l "$2,$3,$4" >> "$LOG" 2>&1
echo "$(date -u +%FT%TZ) flashed" >> "$LOG"

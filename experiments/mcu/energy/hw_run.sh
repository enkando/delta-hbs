#!/bin/bash
# Runs on the Grenoble frontend: one reservation with an A8 and an M3 node (consumption monitored) and a
# Raspberry Pi 3. Linux nodes: the paired benchmark of the seven sets (with stack measurement), then on the A8
# the energy rounds; M3: the energy image of each set. Logs in ~/dhbs/hw2/, power traces in ~/.iot-lab/<id>/.
set -u
cd ~/dhbs; mkdir -p hw2; L=hw2/run.log
SETS="XMSS_10 XMSSMT_20_2 XMSSMT_40_4 XMSSMT_60_12 LMS_H10 HSS_2xH10 HSS_4xH5"
iotlab-profile adda8 -n dhbs_a8 -current -voltage -power -period 588 -avg 4 >> $L 2>&1
iotlab-profile addm3 -n dhbs_m3 -current -voltage -power -period 588 -avg 4 >> $L 2>&1
ID=$(iotlab-experiment submit -n dhbs-hw2 -d 180 -l 1,archi=a8:at86rf231+site=grenoble,,dhbs_a8 -l 1,archi=m3:at86rf231+site=grenoble,,dhbs_m3 \
     -l 1,archi=rpi3:at86rf233+site=grenoble | python3 -c 'import json,sys; print(json.load(sys.stdin)["id"])')
echo "$(date -u +%FT%TZ) id=$ID" >> $L; echo $ID > hw2/id
iotlab-experiment wait -i $ID --timeout 7200 >> $L 2>&1
iotlab-experiment get -i $ID -n > hw2/nodes.json
A8=$(python3 -c 'import json; print(" ".join("node-"+x["network_address"].split(".")[0] for x in json.load(open("hw2/nodes.json"))["items"] if x["archi"].startswith("a8")))')
RPI=$(python3 -c 'import json; print(" ".join("node-"+x["network_address"].split(".")[0] for x in json.load(open("hw2/nodes.json"))["items"] if x["archi"].startswith("rpi3")))')
M3=$(python3 -c 'import json; print(" ".join(x["network_address"] for x in json.load(open("hw2/nodes.json"))["items"] if x["archi"].startswith("m3")))')
echo "a8=$A8 rpi3=$RPI m3=$M3" >> $L
sleep 90
linux() {   # $1 node
  local n=$1 S="ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=10 root@$1"; mkdir -p hw2/$n
  for t in $(seq 1 15); do $S true 2>/dev/null && break; sleep 20; done
  scp -q -o BatchMode=yes -o StrictHostKeyChecking=no linux3/armv7_* root@$n:/tmp/ && $S "chmod +x /tmp/armv7_*" || { echo "copy to $n failed" >> $L; return; }
  for s in $SETS; do $S "/tmp/armv7_$s" > hw2/$n/p_$s.log 2>&1; rc=$?; echo "$(date -u +%T) $n $s rc=$rc" >> $L; done
  case $n in node-a8*) for s in $SETS; do
      $S "/tmp/armv7_$s energy" 2>&1 | while IFS= read -r line; do printf '%s %s\n' "$(date +%s.%N)" "$line"; done > hw2/$n/e_$s.log
      echo "$(date -u +%T) $n energy $s" >> $L; done;;
  esac
}
for n in $A8 $RPI; do linux $n & done
python3 energy/en_capture.py $ID $M3 hw2/m3 $(for s in $SETS; do echo energy/iotlab-m3_energy_$s.elf; done) >> $L 2>&1
wait
echo "$(date -u +%FT%TZ) done" >> $L
iotlab-experiment stop -i $ID >> $L 2>&1

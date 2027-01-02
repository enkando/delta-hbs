#!/bin/bash
# Runs the Linux part of the hardware campaign on the nodes of the running reservation: the paired benchmark on
# every Linux node, then (A8 only, the Linux node with a power monitor) the energy benchmark with each phase run
# M=10 times. Logs of earlier builds are moved to hw2/superseded_<date>/ first.
set -u
cd ~/dhbs; L=hw2/run.log; SETS="XMSS_10 XMSSMT_20_2 XMSSMT_40_4 XMSSMT_60_12 LMS_H10 HSS_2xH10 HSS_4xH5"; EM=10
OLD=hw2/superseded_$(date -u +%Y%m%dT%H%M%S); mkdir -p $OLD; mv hw2/node-* $OLD/ 2>/dev/null
echo "$(date -u +%FT%TZ) linux run, binaries: $(md5sum linux3/armv7_* | md5sum | cut -c1-12)" >> $L
A8=$(python3 -c 'import json; print(" ".join("node-"+x["network_address"].split(".")[0] for x in json.load(open("hw2/nodes.json"))["items"] if x["archi"].startswith("a8")))')
RPI=$(python3 -c 'import json; print(" ".join("node-"+x["network_address"].split(".")[0] for x in json.load(open("hw2/nodes.json"))["items"] if x["archi"].startswith("rpi3")))')
linux() {
  local n=$1 S="ssh -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=10 root@$1"; mkdir -p hw2/$n
  $S "rm -f /tmp/armv7_*" && scp -q -o BatchMode=yes -o StrictHostKeyChecking=no linux3/armv7_* root@$n:/tmp/ && $S "chmod +x /tmp/armv7_*; md5sum /tmp/armv7_*" > hw2/$n/md5.txt || { echo "copy to $n failed" >> $L; return; }
  for s in $SETS; do $S "/tmp/armv7_$s" > hw2/$n/p_$s.log 2>&1; rc=$?; echo "$(date -u +%T) $n $s rc=$rc" >> $L; done
  case $n in node-a8*) for s in $SETS; do
      $S "/tmp/armv7_$s energy $EM" 2>&1 | while IFS= read -r line; do printf '%s %s\n' "$(date +%s.%N)" "$line"; done > hw2/$n/e_$s.log
      echo "$(date -u +%T) $n energy $s" >> $L; done;;
  esac
}
for n in $A8 $RPI; do linux $n & done
wait; echo "$(date -u +%FT%TZ) linux run done" >> $L

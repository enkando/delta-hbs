#!/bin/sh
# Signature files for the radio driver (sigs/): XMSS / XMSS^MT from the XMSS reference code, LMS / HSS
# from ../../build_native.sh. Needs the native build first.
set -eu
cd "$(dirname "$0")"; mkdir -p sigs
python3 dump_sigs.py XMSS-SHA2_10_256 1000 sigs/xmss10.bin &
python3 dump_sigs.py XMSSMT-SHA2_20/2_256 2000 sigs/xmssmt20_2.bin &
python3 dump_sigs.py XMSSMT-SHA2_40/4_256 2000 sigs/xmssmt40_4.bin &
python3 dump_sigs.py XMSSMT-SHA2_60/12_256 2000 sigs/xmssmt60_12.bin &
wait
cp ../../build/lms_h10_w8.bin ../../build/hss_2xh10_w8.bin ../../build/hss_4xh5_w8.bin sigs/
ls -la sigs

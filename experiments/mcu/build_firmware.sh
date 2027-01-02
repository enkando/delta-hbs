#!/bin/sh
# Builds every image used on FIT IoT-LAB. Needs Linux (or WSL), arm-none-eabi-gcc, arm-linux-gnueabihf-gcc,
# Python 3 with the native build of ../build_native.sh, and RIOT 2025.10 in $RIOTBASE.
#   out/bench/<board>_<set>.elf   paired verification benchmark, five boards x seven parameter sets
#   out/energy/iotlab-m3_energy_<set>.elf   the energy benchmark (ENERGY=1) for the M3
#   out/linux/armv7_<set>         both benchmarks for the A8 and Raspberry Pi 3 Linux nodes
#   out/radio/<board>.elf         the radio firmware (one image per board, role chosen at run time)
# Vectors come from gen_mcu_vectors.py: 380 KB of packets for the 512 KB boards (L), 185 KB for the
# 256 KB boards (S), 3 MB for Linux (X). SKIP_VECTORS=1 reuses vectors already generated.
set -eu
A="$(cd "$(dirname "$0")" && pwd)"; cd "$A"
export RIOTBASE="${RIOTBASE:?set RIOTBASE to a RIOT 2025.10 checkout}"
M="$A/../../riot/modules"
sh "$A/../../riot/prep.sh"
SETS="XMSS_10 XMSSMT_20_2 XMSSMT_40_4 XMSSMT_60_12 LMS_H10 HSS_2xH10 HSS_4xH5"
name() { case $1 in XMSS_10) echo "XMSS 10";; XMSSMT_20_2) echo "XMSSMT 20/2";; XMSSMT_40_4) echo "XMSSMT 40/4";;
         XMSSMT_60_12) echo "XMSSMT 60/12";; LMS_H10) echo "LMS H10";; HSS_2xH10) echo "HSS 2xH10";; HSS_4xH5) echo "HSS 4xH5";; esac; }
dims() { case $1 in XMSS_10|LMS_H10) echo "1 10";; XMSSMT_20_2|HSS_2xH10) echo "2 10";; XMSSMT_40_4) echo "4 10";;
         XMSSMT_60_12) echo "12 5";; HSS_4xH5) echo "4 5";; esac; }
mkdir -p out/bench out/energy out/linux out/radio
cd riot_bench
if [ "${SKIP_VECTORS:-0}" != 1 ]; then
  for s in $SETS; do
    python3 ../gen_mcu_vectors.py "$(name $s)" 380000 vectors_L_$s.c
    python3 ../gen_mcu_vectors.py "$(name $s)" 185000 vectors_S_$s.c
    python3 ../gen_mcu_vectors.py "$(name $s)" 3000000 vectors_X_$s.c
  done
fi
for s in $SETS; do set -- $(dims $s)
  arm-linux-gnueabihf-gcc -O2 -static -pthread -w -I. -I$M/dhbs/include -I$M/dhbs_xmss -I$M/dhbs_hss -DDHBS_MAXD=$1 -DDHBS_MAXHP=$2 \
    -o ../out/linux/armv7_$s bench_linux.c vectors_X_$s.c $M/dhbs/dhbs_rx.c $M/dhbs/sha256.c \
    $M/dhbs_xmss/*.c $M/dhbs_hss/*.c
done
for b in iotlab-m3 openmote-b dwm1001 samr34-xpro nucleo-wl55jc; do
  case $b in samr34-xpro|nucleo-wl55jc) V=S;; *) V=L;; esac
  for s in $SETS; do set -- $(dims $s)
    make BOARD=$b SET=${V}_$s DHBS_MAXD=$1 DHBS_MAXHP=$2 BINDIRBASE=$PWD/bin_${V}_$s -j8 > /dev/null
    cp bin_${V}_$s/$b/dhbs_bench.elf ../out/bench/${b}_$s.elf
  done
done
for s in $SETS; do set -- $(dims $s)
  make BOARD=iotlab-m3 SET=L_$s ENERGY=1 DHBS_MAXD=$1 DHBS_MAXHP=$2 BINDIRBASE=$PWD/bin_E_$s -j8 > /dev/null
  cp bin_E_$s/iotlab-m3/dhbs_bench.elf ../out/energy/iotlab-m3_energy_$s.elf
done
cd ../radio/fw
for b in iotlab-m3 nucleo-wl55jc samr34-xpro openmote-b dwm1001; do
  # packet buffer: the largest radio packet (standard XMSS^MT 20/2 with its message, 4997 bytes) must fit; on the
  # OpenMote-B (32 KB of RAM) this needs at most two layers, which covers every radio set
  case $b in openmote-b) X="DHBS_MAXPKT=5120 DHBS_MAXD=2";; samr34-xpro) X="DHBS_MAXPKT=6000";; *) X="DHBS_MAXPKT=10000";; esac
  make BOARD=$b $X BINDIRBASE=$PWD/bin_$b -j8 > /dev/null
  cp bin_$b/$b/dhbs_radio.elf "$A/out/radio/$b.elf"
done
ls -la "$A"/out/*

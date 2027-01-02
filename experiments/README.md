# Reproducing the paper

This folder holds every experiment of the paper *Delta-HBS: Bandwidth-Efficient Transmission of
Stateful Hash-Based Signatures*, the raw outputs of the final run, and the scripts that turn them into
the paper's tables (`tables/`, LaTeX rows and the numbers quoted in the text). No result in the paper is
typed by hand: each comes from a file below.

The experiments use the same receiver and sender as the library (`../c`, `../riot`) and, in Python,
[`delta_hbs.py`](delta_hbs.py): the packet formats, the compact receiver (Algorithm 1), the pool
receiver, the coverage strategies and a channel simulator, over three backends: real XMSS / XMSS^MT
signatures (XMSS reference code), real LMS / HSS signatures (Cisco hash-sigs) and a symbolic backend
that models an ideal hash and runs the same receiver code, for long simulations.

## 1. Simulations and real signatures (PC)

Requirements: Python 3.10+, gcc and OpenSSL (on Windows, MSYS2 UCRT64; set `DHBS_DLL_PATH` to its
`bin` folder if it is not `C:/msys64/ucrt64/bin`).

```sh
sh run_all.sh        # about 40 minutes on a laptop; moves earlier outputs to old/<date>/
```

| Step | Script | Output | Paper |
|---|---|---|---|
| native libraries, LMS / HSS keys and signatures | `build_native.sh` | `build/` | all real-signature results |
| receiver memory | `exp_memory.py` | `results_memory.csv` | Sec. 5, memory |
| LoRa time on air (model) | `lora_airtime.py` | `results_lora.csv` | Table of sizes (LoRaWAN columns) |
| real signatures, tampering, cross-validation | `exp_real.py`, `crossfix.py` | `results_real.csv`, `results_crossval.csv` | real-signature table |
| strategies x receivers x channels | `exp_sym.py grid` | `results_grid.csv` | strategy table |
| attacks on feedback and pool | `exp_sym.py attacks` | `results_attacks.csv` | attack table |
| changing channel | `exp_sym.py adaptive` | `results_adaptive.csv` | Sec. 5, adaptive |
| four more seeds, 95% intervals | `exp_sym.py seeds`, `ic_seeds.py` | `results_seeds.csv`, `results_seeds_ci.csv` | strategy table (means and intervals) |
| cost model and its validation | `exp_model.py` | `results_model.csv`, `results_model_validation.csv` | model table |
| several receivers | `exp_multi.py` | `results_multi.csv` | multi-receiver table |
| frame retransmission, spaced ACKs, baselines | `resync_arq_sim.py` | `results_retransmission.csv` | wire table |
| tables | `gen_tables.py` | `tables/*.tex` | |
| figure | `gen_figures.py` (needs matplotlib) | `figures/results.pdf`, `tables/figure_facts.tex` | results figure |

All runs are seeded; `logs/` holds the console output of the final run.

The C receiver is checked against the Python receiver and the reference verifiers with
`mcu/pc_test.sh` (streams with loss, bit flips and insufficient coverage; output in
`mcu/results_pc.txt`).

## 2. On-board verification (FIT IoT-LAB)

Seven platforms: IoT-LAB M3 (STM32F103), OpenMote-B (CC2538), SAMR34 Xplained (Cortex-M0+),
Nucleo-WL55JC (STM32WL55), DWM1001 (nRF52832), and the A8 and Raspberry Pi 3 Linux nodes. Each image
carries a public key and a stream of real Delta-HBS packets in flash; every accepted signature is also
verified as a standard signature from an empty state, so both times come from the same signatures
(paired design), together with the number of SHA-256 compressions and the stack used.

```sh
# Linux or WSL, with arm-none-eabi-gcc, arm-linux-gnueabihf-gcc and RIOT 2025.10
RIOTBASE=/path/to/RIOT sh mcu/build_firmware.sh
# reserve one node of each board on https://www.iot-lab.info, run iotlab-auth once on a frontend, then
IOTLAB_USER=login sh mcu/deploy_frontend.sh grenoble
IOTLAB_USER=login sh mcu/orchestrate_bench.sh EXP_ID m3-4.grenoble.iot-lab.info iotlab-m3 1800
# Linux nodes: copy out/linux/armv7_* to the node and run each binary; keep its output in results_linux/<node>/
cd mcu && python parse_bench.py results_bench results_linux       # results_bench_pairs.csv, results_bench_summary.csv
python gen_hw_tables.py                                           # tables/hw_*.tex
```

Raw serial logs of the final run: `mcu/results_bench/` (boards) and `mcu/results_linux/` (Linux nodes).

### Energy

The M3 and A8 nodes have a power monitor. The energy image (`out/energy/`, built with `ENERGY=1`; on Linux, the
same binary with the argument `energy 10`) alternates idle gaps with the standard and the Delta-HBS verification of
the same signatures. `mcu/energy/hw_run.sh` reserves the nodes with a monitoring profile and runs everything from the
frontend; `linux_rerun.sh` runs the Linux part alone.

```sh
cd mcu/energy && python parse_energy.py raw > results_energy.csv && python gen_energy_tables.py   # tables/energy_facts.tex
cd .. && python gen_hw_tables.py                                                                   # energy columns
```

Serial logs and power traces (`.xz`) of the final run: `mcu/energy/raw/`.

## 3. Sessions over real radios (FIT IoT-LAB)

Pairs of boards exchange Delta-HBS sessions over IEEE 802.15.4 at 2.4 GHz (M3, OpenMote-B), IEEE
802.15.4 at 868 MHz (OpenMote-B), the BLE 1M PHY (DWM1001) and LoRa (Nucleo-WL55JC). The site frontend
runs the sender (`mcu/radio/radio_driver.py`, with the `Sender` of `delta_hbs.py`) and passes each packet
to the transmitting board over its serial line; the receiving board verifies with the compact receiver
and returns ACK / NACK frames over the radio. Firmware: `mcu/radio/fw`.

```sh
sh mcu/radio/make_sigs.sh                       # signature files for the driver
IOTLAB_USER=login sh mcu/deploy_frontend.sh grenoble
# on the frontend, with the two nodes reserved and flashed with dhbs/radio/<board>.elf:
python3 dhbs/radio/campaign.py m3-802154 m3-4 m3-5          # profiles: see campaign.py
# back on the PC, with the CSVs of dhbs/radio/out/ copied to mcu/radio/results/:
cd mcu/radio && python parse_radio.py results               # results_radio.csv, tables/radio*.tex
```

Each session signs 60 consecutive indices (20 over 868 MHz and LoRa, where duty-cycle limits apply)
with one strategy; the sender repeats the first packet of a session, a full signature, until the receiver
accepts it, and every attempt is counted on air. Profile `m3-lossy` uses two M3 nodes 12 m apart at
-3 dBm on channel 20, to obtain real losses.

The OpenMote-B firmware receives on both of its radios: run its 2.4 GHz and 868 MHz profiles one after
the other (`keeper_strasbourg.sh` does). Its image has a 5120-byte packet buffer, enough for the largest
packet of these sets (4997 bytes); the driver stops if a board cannot hold a packet.

In the measured images, the first frame a board sent after boot was followed by a 2 s wait that counted as time
on air; at a 1% duty cycle this silenced the receiver for 198 s after its first ACK. The two 868 MHz sessions it
affected were run again after that first frame, and the firmware here no longer counts the wait.

Raw per-packet CSVs and campaign logs of the final run: `mcu/radio/results/`.

* `mcu/radio/results_replaced/`: sessions that the paper does not use, with the reason for each group.
* `mcu/radio/results/repeat/`: one extra run of the lossy LMS NACK session, in whose original run no
  NACK reached the sender. The paper's table reports the original; the text reports both.

## Notes

* The measured firmware images were built from these sources before the library gained its sender
  side and a streamed XMSS message hash (which removes a 128-byte limit on messages); the receiver's
  decisions are identical (`mcu/pc_test.sh`), and the paper's messages are 32 bytes.
* Node names, sites and experiment ids in the logs are those of the final run; any free nodes of the
  same boards work.

# Radio sessions not used in the paper

* `*.csv` (this folder): sessions run before the sender repeated the first packet of a session, in which
  that packet was lost; each was run again under the rule of the paper, and the rerun is in `../results/`.
* `earlier_run/`: the `m3-802154`, `wl55-lora`, `openmote-24` and `openmote-subghz` campaigns of an
  earlier run, in which the LoRa and 868 MHz links ran only three strategies on LMS and HSS and the
  OpenMote links did not cover every set. These links were run again in full with the final
  driver (which also logs the attempts of the first packet and the feedback the receiver sent); the
  paper uses only the new sessions, in `../results/`.
* `openmote_buffer4800/`: OpenMote-B sessions with a firmware image whose packet buffer (4800 bytes, the
  board has 32 KB of RAM) was smaller than a standard XMSS^MT 20/2 packet with its message (4997 bytes).
  The firmware dropped the chunks that did not fit without reporting it, so every XMSS^MT packet arrived
  truncated and was rejected. The image now has a 5120-byte buffer, and the driver stops if the board does
  not hold the whole packet. Both OpenMote links were run again from scratch.
* `openmote_crosstalk/`: OpenMote-B sessions in which the 2.4 GHz and the 868 MHz campaigns ran at the same
  time. The firmware receives on both radios of the board, so each receiver also reassembled the other
  campaign's packets. The two campaigns now run one after the other.
* `openmote_other_pairs/`: OpenMote-B sessions on two other pairs of nodes, which delivered few packets;
  they also ran while the other campaign was running, the likely cause.
* `openmote_firstack/`: two OpenMote-B 868 MHz ACK/4 sessions (XMSS 10, XMSS^MT 20/2) in which the receiver was
  silent for 198 s after its first ACK and missed the next three packets: the firmware counted a 2 s wait after the
  first frame since boot as time on air, and applied the 1% duty cycle to it. They were run again after that frame.

# Delta-HBS

Bandwidth-efficient transmission of stateful hash-based signatures: **XMSS**, **XMSS^MT** (RFC 8391)
and **LMS**, **HSS** (RFC 8554, NIST SP 800-208).

A device that signs a stream of messages for the same verifier (telemetry, logs, commands) keeps
sending authentication-path nodes and upper-layer signatures that the verifier already checked.
Delta-HBS sends only what the verifier does not know yet. The signature scheme, the keys and the
security are unchanged: the receiver verifies every packet against the public key and commits its
state only after the packet verifies.

| Parameter set | Standard signature | Delta-HBS packet, loss-free stream (mean) |
|---|---:|---:|
| XMSS-SHA2_10_256 | 2,500 B | 2,213 B (88.5%) |
| XMSSMT-SHA2_20/2_256 | 4,963 B | 2,214 B (44.6%) |
| XMSSMT-SHA2_40/4_256 | 9,893 B | 2,216 B (22.4%) |
| XMSSMT-SHA2_60/12_256 | 27,688 B | 2,286 B (8.3%) |
| LMS SHA256_M32_H10, LMOTS W8 | 1,452 B | 1,167 B (80.4%) |
| HSS 2 levels, H10, W8 | 2,964 B | 1,169 B (39.4%) |
| HSS 4 levels, H5, W8 | 5,340 B | 1,206 B (22.6%) |

On multi-layer keys the receiver also verifies faster, because it stops at the first root it already
verified: about *d* times faster for *d* layers (12x for XMSSMT 60/12 on Cortex-M boards).
With loss, the sender chooses how much to send from the receiver's feedback (see [Protocol](#protocol)).

## Contents

| Folder | What it is |
|---|---|
| [`c/`](c) | The library: receiver and sender in portable C (no OpenSSL, no dynamic memory), tests |
| [`python/`](python) | Python binding of the library (gateways, servers, tooling) |
| [`riot/`](riot) | The library as RIOT OS external modules |
| [`experiments/`](experiments) | Everything needed to reproduce the paper: simulations, FIT IoT-LAB benchmarks and radio sessions |
| `third_party/` | The XMSS reference implementation and Cisco hash-sigs (git submodules), whose verification code the library reuses |

## Quick start

```sh
git clone --recursive https://github.com/enkando/delta-hbs.git
cd delta-hbs
make -C c            # c/build/libdhbs.a
make -C c test       # checks against the reference implementation on real signatures
```

Any C99 compiler works; on Windows, MSYS2 (UCRT64) with `mingw32-make`.

## Using the library (C)

The signer keeps a `dhbs_tx` per receiver; the receiver keeps a `dhbs_rx` per signer.

```c
#include "dhbs_tx.h"

/* both sides: parameters from the public key */
dhbs_params P;
dhbs_init_hss(&P, pk, 60);                      /* or dhbs_init_xmss(&P, "XMSSMT-SHA2_20/2_256", pk) */

/* sender: standard signature -> packet */
dhbs_tx S;  dhbs_tx_init(&S, DHBS_ACK, 0);
unsigned c = dhbs_tx_coverage(&S, &P, i);       /* i: index of the signature */
size_t len = dhbs_encode(&P, sig, siglen, c, pkt, sizeof pkt);
/* ... send pkt ... on an ACK / NACK frame from the receiver: */
dhbs_tx_feedback(&S, frame, next_index, tag_of_signature_b);   /* tag: dhbs_sig_tag() when signing */

/* receiver */
static dhbs_rx R;  dhbs_rx_init(&R, &P);
switch (dhbs_receive(&R, pkt, len, msg, msglen)) {
case DHBS_ACCEPT:  /* the message is authentic */  break;
case DHBS_REJECT:  /* forged or corrupted: state unchanged */  break;
case DHBS_MISSING: /* authentic base missing (a loss): ask for more with a NACK */  break;
}
unsigned char frame[DHBS_FB_BYTES];
dhbs_rx_feedback(&R, 'A', frame);               /* ACK ('A') or NACK ('N') for the sender */
```

`dhbs_size(&P, c)` gives the packet size and `dhbs_state_bytes(&P)` the receiver state (672 B for
XMSS 10, 4,224 B for XMSS^MT 60/12). The full API is in [`c/dhbs_rx.h`](c/dhbs_rx.h) and
[`c/dhbs_tx.h`](c/dhbs_tx.h).

## Python

```sh
make -C c shared     # c/build/libdhbs.so (dhbs.dll on Windows)
python python/test_dhbs.py
```

```python
import dhbs
P = dhbs.Params.hss(public_key)
tx, rx = dhbs.Sender(P, dhbs.ACK), dhbs.Receiver(P)
packet = P.encode(signature, tx.coverage(i))
assert rx.receive(packet, message) == dhbs.ACCEPT
tx.feedback(rx.feedback("A"), i + 1, P.sig_tag(signature, message))
```

## RIOT OS

```sh
sh riot/prep.sh      # fills riot/modules with the library and the reference verification code
```

In the application's Makefile:

```make
EXTERNAL_MODULE_DIRS += /path/to/delta-hbs/riot/modules
USEMODULE += dhbs
DHBS_MAXD = 2        # largest number of layers the application accepts
DHBS_MAXHP = 10      # largest layer height
```

[`experiments/mcu/radio/fw`](experiments/mcu/radio/fw) is a complete example: it sends and receives
Delta-HBS packets over IEEE 802.15.4, BLE, sub-GHz and LoRa radios with ACK / NACK feedback. To keep
the radio sessions of the paper simple, its feedback frames carry no tag; an application should send
the tagged frames of `dhbs_rx_feedback()`.

## Protocol

**Packet.** `c | idx | [r, XMSS only] | layers`. The coverage `c` (0 to H, the total height) says how
many authentication-path nodes travel, counted from the leaf up across the layers. With layer height
h', layers 0 to G = min(c / h', d - 1) travel with their one-time signatures (and, for HSS, the public
key of the layer below); layer G carries only the first c - G h' nodes of its path, and the layers
above it are left out. `c = H` is the standard signature, rearranged, which any receiver verifies from an
empty state. A receiver whose last verified signature (its *base*) is `b` needs
`c >= dhbs_mu(b, i)`, the highest bit in which the indices differ, and no more.

**Receiver.** It keeps, per layer, the authentication path and the nodes of its last verified
signature. A packet is verified against the public key, completed with the stored nodes where it
stops, and the state is replaced only if the root matches (verify-then-commit): a forged or corrupted
packet costs one verification and changes nothing.

**Strategies.** The sender chooses the coverage:

| Strategy | Channel | Coverage of packet *i* |
|---|---|---|
| `DHBS_FULL` | any | H (standard signatures) |
| `DHBS_DELTA` | reliable, in order | from *i* - 1 |
| `DHBS_RULER` (arg *a*) | one-way, lossy | from *i* - *a* · lowbit(*i*): most packets are small, a few cover a long past |
| `DHBS_WINDOW` (arg *w*) | one-way | from *i* - *w* |
| `DHBS_NACK` | feedback | from *i* - 1, widened to the receiver's base after a NACK |
| `DHBS_ACK` | feedback | from the last base the receiver acknowledged |

**Feedback.** `kind | base (8 bytes) | tag (16 bytes)`, with
`tag = SHA-256("DHBS-ACK" | base | leaf of signature base)[0..15]`. Only a party that verified that
signature knows the leaf, so an attacker who does not see the traffic cannot forge feedback that moves
the sender's base. The sender rejects feedback for signatures it has not sent.

## Supported parameters and limits

* XMSS / XMSS^MT with SHA2 and n = 32 (all heights and layer counts of RFC 8391 within `DHBS_MAXD` x
  `DHBS_MAXHP`); LMS / HSS with SHA-256, n = 32 (what Cisco hash-sigs implements), any LM-OTS W.
* One XMSS parameter set per program (the reference code keeps its parameters in a static
  structure); LMS / HSS keys can be mixed. Calls are not reentrant: one thread at a time.
* State and stack are fixed at compile time; measured on Cortex-M0+, M3 and M4 boards: at most 2.2 KB
  of stack per verification.

## Reproducing the paper

See [`experiments/README.md`](experiments/README.md): one script regenerates every simulation result and
table; the on-board and over-the-radio results come with the scripts that produced them on FIT IoT-LAB
and their raw logs.

## License

MIT (see [LICENSE](LICENSE)). The submodules keep their own licenses: the XMSS reference
implementation is CC0 1.0, Cisco hash-sigs is BSD-style (see `third_party/hash-sigs/license.txt`).

/* Delta-HBS sender side: turns a standard XMSS / XMSS^MT / LMS / HSS signature into a Delta-HBS
   packet, chooses the coverage of each packet from the receiver's feedback, and builds and checks
   the feedback frames. Portable C, no dynamic memory. The parameters come from dhbs_init_xmss() or
   dhbs_init_hss() (dhbs_rx.h), called with the signer's public key. */
#ifndef DHBS_TX_H
#define DHBS_TX_H
#include <stddef.h>
#include <stdint.h>
#include "dhbs_rx.h"

/* Highest bit in which leaf indices b and i differ, -1 if b == i. A packet for signature i that
   the receiver can verify from base b needs coverage c >= dhbs_mu(b, i). */
int dhbs_mu(uint64_t b, uint64_t i);

size_t dhbs_std_size(const dhbs_params *p);                      /* standard signature, in bytes */
int dhbs_sig_index(const dhbs_params *p, const unsigned char *sig, size_t siglen, uint64_t *idx);

/* Packet of coverage c (0..H) for a standard signature: writes dhbs_size(p, c) bytes to out.
   Returns that size, or 0 if the signature is malformed, c > H or cap is too small.
   c = H gives a packet that any receiver verifies from an empty state. */
size_t dhbs_encode(const dhbs_params *p, const unsigned char *sig, size_t siglen, unsigned c,
                   unsigned char *out, size_t cap);

/* Coverage strategies (Section 4 of the paper).
   DHBS_FULL   every packet complete (c = H)
   DHBS_DELTA  delta from the previous index only; no recovery after a loss
   DHBS_RULER  base i - a * lowbit(i): one-way links, parameter a (2 is a good default)
   DHBS_WINDOW base i - w, parameter w
   DHBS_NACK   delta from the previous index, widened after each NACK
   DHBS_ACK    delta from the base the receiver last acknowledged (and NACKs) */
enum { DHBS_FULL, DHBS_DELTA, DHBS_RULER, DHBS_WINDOW, DHBS_NACK, DHBS_ACK };
typedef struct {
  int strat; unsigned arg;
  int has_base; uint64_t base;          /* last acknowledged base (ACK) */
  int has_nack; uint64_t nack;          /* base reported by the last NACK, used once */
  unsigned long forged;                 /* feedback frames rejected */
} dhbs_tx;
void dhbs_tx_init(dhbs_tx *s, int strat, unsigned arg);
unsigned dhbs_tx_coverage(dhbs_tx *s, const dhbs_params *p, uint64_t i);   /* for the next packet, index i */

/* Feedback frame: kind ('A' ACK or 'N' NACK) | base b (8 bytes, big endian) | tag (16 bytes).
   tag = SHA-256("DHBS-ACK" | b | leaf of signature b)[0..15]: only a party that verified
   signature b knows that leaf, so an off-path attacker cannot forge feedback. */
#define DHBS_FB_BYTES 25
void dhbs_tag(uint64_t b, const unsigned char *leaf, unsigned n, unsigned char tag[16]);
int dhbs_rx_feedback(const dhbs_rx *r, char kind, unsigned char out[DHBS_FB_BYTES]);  /* 0, or -1 without base */
/* Tag the sender expects for signature b: verifies the signature once and keeps its leaf.
   Signers can call it when they sign and store the 16 bytes with the index. */
int dhbs_sig_tag(const dhbs_params *p, const unsigned char *sig, size_t siglen,
                 const unsigned char *m, size_t mlen, unsigned char tag[16]);
/* Applies a feedback frame. next: index of the next signature to send (feedback for b >= next is
   rejected); expected: dhbs_sig_tag() of signature b, or NULL to skip the tag check (trusted links).
   Returns 0 if applied, -1 if rejected. */
int dhbs_tx_feedback(dhbs_tx *s, const unsigned char fb[DHBS_FB_BYTES], uint64_t next,
                     const unsigned char expected[16]);
uint64_t dhbs_fb_base(const unsigned char fb[DHBS_FB_BYTES]);
/* Sizes of the state structures, for bindings that allocate them (python/dhbs.py). */
size_t dhbs_sizeof_params(void);
size_t dhbs_sizeof_rx(void);
size_t dhbs_sizeof_tx(void);
uint64_t dhbs_rx_base(const dhbs_rx *r);                  /* base of the receiver; valid only if r->valid */
int dhbs_rx_valid(const dhbs_rx *r);
#endif

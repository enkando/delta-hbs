/* Delta-HBS compact receiver (Algorithm 1 of the paper): per-layer authentication path and
   ancestors, verify-then-commit. Portable C, no dynamic memory; sizes fixed at compile time.
   Families: XMSS / XMSS^MT (reference implementation) and LMS / HSS (Cisco hash-sigs).
   Packet: c | idx | [r, XMSS only] | layers (XMSS: 0..G; HSS: G..0 with q, type and pub). */
#ifndef DHBS_RX_H
#define DHBS_RX_H
#include <stddef.h>
#include <stdint.h>
#ifndef DHBS_MAXD
#define DHBS_MAXD 12
#endif
#ifndef DHBS_MAXHP
#define DHBS_MAXHP 10
#endif
enum { DHBS_XMSS = 0, DHBS_HSS = 1 };
enum { DHBS_ACCEPT = 0, DHBS_REJECT = 1, DHBS_MISSING = 2 };
typedef struct {
  int fam; unsigned d, hp, H, n, ib, W, pub, otsw;
  unsigned char root[32], ctx[16], seed[32], lmstype[4], otstype[4];
} dhbs_params;
typedef struct {
  const dhbs_params *p; int valid; uint64_t b;
  unsigned char P[DHBS_MAXD][DHBS_MAXHP][32], Q[DHBS_MAXD][DHBS_MAXHP + 1][32], C[DHBS_MAXD][16];
} dhbs_rx;
int dhbs_init_xmss(dhbs_params *p, const char *name, const unsigned char *pk);   /* pk: oid | root | seed */
int dhbs_init_hss(dhbs_params *p, const unsigned char *pk, size_t pklen);         /* RFC 8554 public key */
void dhbs_rx_init(dhbs_rx *r, const dhbs_params *p);
size_t dhbs_size(const dhbs_params *p, unsigned c);
size_t dhbs_state_bytes(const dhbs_params *p);
int dhbs_receive(dhbs_rx *r, const unsigned char *pkt, size_t len, const unsigned char *m, size_t mlen);
extern unsigned long dhbs_ots_count;
#endif

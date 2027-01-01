/* Delta-HBS sender side (mirrors Sender in experiments/delta_hbs.py). */
#include <string.h>
#include "openssl/sha.h"
#include "dhbs_tx.h"
#include "dhbs_prim.h"

static uint32_t be32(const unsigned char *b) { return (uint32_t)b[0] << 24 | (uint32_t)b[1] << 16 | (uint32_t)b[2] << 8 | b[3]; }
static uint64_t beN(const unsigned char *b, unsigned k) { uint64_t v = 0; while (k--) v = v << 8 | *b++; return v; }
static void putN(unsigned char *b, uint64_t v, unsigned k) { while (k--) { b[k] = (unsigned char)v; v >>= 8; } }
static unsigned layer_G(const dhbs_params *p, unsigned c) { unsigned G = c / p->hp; return G > p->d - 1 ? p->d - 1 : G; }
static size_t lms_len(const dhbs_params *p) { return 8 + p->W + (size_t)p->hp * p->n; }   /* q | LM-OTS | type | path */

int dhbs_mu(uint64_t b, uint64_t i) { uint64_t x = b ^ i; int r = -1; while (x) { x >>= 1; r++; } return r; }

size_t dhbs_std_size(const dhbs_params *p) {
  if (p->fam == DHBS_XMSS) return p->ib + p->n + (size_t)p->d * (p->W + (size_t)p->hp * p->n);
  return 4 + (size_t)p->d * lms_len(p) + (size_t)(p->d - 1) * p->pub;            /* HSS: Nspk | ... */
}

int dhbs_sig_index(const dhbs_params *p, const unsigned char *sig, size_t siglen, uint64_t *idx) {
  if (siglen != dhbs_std_size(p)) return -1;
  if (p->fam == DHBS_XMSS) { *idx = beN(sig, p->ib); return 0; }
  if (be32(sig) != p->d - 1) return -1;
  uint64_t v = 0; const unsigned char *q = sig + 4;
  for (unsigned k = 0; k < p->d; k++) {                  /* top layer first */
    unsigned l = p->d - 1 - k; uint32_t qq = be32(q);
    if (qq >> p->hp) return -1;
    v |= (uint64_t)qq << (l * p->hp); q += lms_len(p) + (k + 1 < p->d ? p->pub : 0);
  }
  *idx = v; return 0;
}

size_t dhbs_encode(const dhbs_params *p, const unsigned char *sig, size_t siglen, unsigned c,
                   unsigned char *out, size_t cap) {
  uint64_t i; if (c > p->H || dhbs_sig_index(p, sig, siglen, &i)) return 0;
  size_t sz = dhbs_size(p, c); if (cap < sz) return 0;
  unsigned G = layer_G(p, c), n = p->n, hp = p->hp, full = c == p->H;
  unsigned char *o = out; *o++ = (unsigned char)c; putN(o, i, p->ib); o += p->ib;
  if (p->fam == DHBS_XMSS) {                             /* idx | r | layers 0..d-1 (WOTS+ | path) */
    const unsigned char *s = sig + p->ib;
    memcpy(o, s, n); o += n; s += n;
    for (unsigned l = 0; l <= G; l++) {
      unsigned nn = (l < G || full) ? hp : c - G * hp;
      memcpy(o, s, p->W); o += p->W; memcpy(o, s + p->W, (size_t)nn * n); o += (size_t)nn * n;
      s += p->W + (size_t)hp * n;
    }
  } else {                                               /* Nspk | layers d-1..0 (LMS | pub of the layer below) */
    const unsigned char *s = sig + 4;
    for (int k = 0; k < (int)p->d; k++) {
      unsigned l = p->d - 1 - (unsigned)k;
      if (l <= G) {
        unsigned nn = (l < G || full) ? hp : c - G * hp;
        memcpy(o, s, 8 + p->W); o += 8 + p->W;           /* q | LM-OTS | LMS type */
        memcpy(o, s + 8 + p->W, (size_t)nn * n); o += (size_t)nn * n;
        if (l >= 1) { memcpy(o, s + lms_len(p), p->pub); o += p->pub; }
      }
      s += lms_len(p) + (l >= 1 ? p->pub : 0);
    }
  }
  return (size_t)(o - out) == sz ? sz : 0;
}

void dhbs_tx_init(dhbs_tx *s, int strat, unsigned arg) { memset(s, 0, sizeof *s); s->strat = strat; s->arg = arg; }

unsigned dhbs_tx_coverage(dhbs_tx *s, const dhbs_params *p, uint64_t i) {
  unsigned H = p->H; int c;
  if (i == 0 || s->strat == DHBS_FULL) return H;
  switch (s->strat) {
  case DHBS_DELTA: return (unsigned)dhbs_mu(i - 1, i);
  case DHBS_WINDOW: return (unsigned)dhbs_mu(i > s->arg ? i - s->arg : 0, i);
  case DHBS_RULER: { uint64_t low = i & (~i + 1), back = (uint64_t)s->arg * low;
    return (unsigned)dhbs_mu(i > back ? i - back : 0, i); }
  }
  c = dhbs_mu(i - 1, i);
  if (s->strat == DHBS_ACK) c = dhbs_mu(s->has_base ? s->base : 0, i);
  if (s->has_nack) { int m = dhbs_mu(s->nack, i); if (m > c) c = m; s->has_nack = 0; }
  return c < 0 ? 0 : (unsigned)c;
}

void dhbs_tag(uint64_t b, const unsigned char *leaf, unsigned n, unsigned char tag[16]) {
  unsigned char h[32], bb[8]; SHA256_CTX c; putN(bb, b, 8);
  SHA256_Init(&c); SHA256_Update(&c, "DHBS-ACK", 8); SHA256_Update(&c, bb, 8); SHA256_Update(&c, leaf, n);
  SHA256_Final(h, &c); memcpy(tag, h, 16);
}

int dhbs_rx_feedback(const dhbs_rx *r, char kind, unsigned char out[DHBS_FB_BYTES]) {
  if (!r->valid) return -1;
  out[0] = (unsigned char)kind; putN(out + 1, r->b, 8); dhbs_tag(r->b, r->Q[0][0], r->p->n, out + 9); return 0;
}

int dhbs_sig_tag(const dhbs_params *p, const unsigned char *sig, size_t siglen,
                 const unsigned char *m, size_t mlen, unsigned char tag[16]) {
  uint64_t i; unsigned char leaf[32]; unsigned hp = p->hp;
  if (dhbs_sig_index(p, sig, siglen, &i)) return -1;
  uint64_t t = i >> hp; uint32_t pos = (uint32_t)(i & ((1u << hp) - 1));
  if (p->fam == DHBS_XMSS) {                             /* leaf of layer 0 from its WOTS+ signature */
    unsigned char mh[32]; const unsigned char *r = sig + p->ib;
    dx_digest(mh, r, p->root, i, m, mlen); dx_leaf(leaf, 0, t, pos, r + p->n, mh, p->seed);
  } else {                                               /* layer 0 is the last LMS signature */
    const unsigned char *l0 = sig + 4 + (size_t)(p->d - 1) * (lms_len(p) + p->pub);
    const unsigned char *I = p->d == 1 ? p->ctx : l0 - p->pub + 8;   /* I of the bottom tree */
    unsigned char kc[32];
    if (dh_kc(kc, I, pos, m, mlen, l0 + 4, p->W, p->otsw)) return -1;
    dhbs_hss_leaf(leaf, I, hp, pos, kc);
  }
  dhbs_tag(i, leaf, p->n, tag); return 0;
}

uint64_t dhbs_fb_base(const unsigned char fb[DHBS_FB_BYTES]) { return beN(fb + 1, 8); }

int dhbs_tx_feedback(dhbs_tx *s, const unsigned char fb[DHBS_FB_BYTES], uint64_t next, const unsigned char expected[16]) {
  uint64_t b = dhbs_fb_base(fb);
  if ((fb[0] != 'A' && fb[0] != 'N') || b >= next || (expected && memcmp(fb + 9, expected, 16))) { s->forged++; return -1; }
  s->has_base = 1; s->base = b;                          /* the latest authentic base */
  if (fb[0] == 'N') { s->has_nack = 1; s->nack = b; }
  return 0;
}

size_t dhbs_sizeof_params(void) { return sizeof(dhbs_params); }
size_t dhbs_sizeof_rx(void) { return sizeof(dhbs_rx); }
size_t dhbs_sizeof_tx(void) { return sizeof(dhbs_tx); }
uint64_t dhbs_rx_base(const dhbs_rx *r) { return r->b; }
int dhbs_rx_valid(const dhbs_rx *r) { return r->valid; }

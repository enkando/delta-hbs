/* Delta-HBS compact receiver, generic part (mirrors Compact in delta_hbs.py). */
#include <string.h>
#include "openssl/sha.h"
#include "dhbs_rx.h"
#include "dhbs_prim.h"
unsigned long dhbs_ots_count;
static unsigned char nP[DHBS_MAXD][DHBS_MAXHP][32], nQ[DHBS_MAXD][DHBS_MAXHP + 1][32], nC[DHBS_MAXD][16];
static const unsigned OTS_P[5] = {0, 265, 133, 67, 34};            /* LM-OTS p for W1, W2, W4, W8 (n=32) */
static uint32_t be32(const unsigned char *b) { return (uint32_t)b[0] << 24 | (uint32_t)b[1] << 16 | (uint32_t)b[2] << 8 | b[3]; }
static uint64_t beN(const unsigned char *b, unsigned k) { uint64_t v = 0; while (k--) v = v << 8 | *b++; return v; }
static void put32(unsigned char *b, uint32_t v) { b[0] = v >> 24; b[1] = v >> 16; b[2] = v >> 8; b[3] = v; }
static int mu(uint64_t b, uint64_t i) { uint64_t x = b ^ i; int r = -1; while (x) { x >>= 1; r++; } return r; }

int dhbs_init_xmss(dhbs_params *p, const char *name, const unsigned char *pk) {
  memset(p, 0, sizeof *p); p->fam = DHBS_XMSS;
  if (dx_init(name, &p->n, &p->d, &p->hp, &p->ib, &p->W)) return -1;
  if (p->d > DHBS_MAXD || p->hp > DHBS_MAXHP) return -2;
  p->H = p->d * p->hp; memcpy(p->root, pk + 4, p->n); memcpy(p->seed, pk + 4 + p->n, p->n); return 0;
}
int dhbs_init_hss(dhbs_params *p, const unsigned char *pk, size_t pklen) {
  static const unsigned HP[10] = {0, 0, 0, 0, 0, 5, 10, 15, 20, 25};
  memset(p, 0, sizeof *p); p->fam = DHBS_HSS; if (pklen != 60) return -1;
  uint32_t lt = be32(pk + 4), ot = be32(pk + 8); if (lt < 5 || lt > 9 || ot < 1 || ot > 4) return -1;
  p->d = be32(pk); p->hp = HP[lt]; p->n = 32; p->otsw = ot; p->H = p->d * p->hp; p->ib = (p->H + 7) / 8;
  p->W = 4 + 32 + OTS_P[ot] * 32; p->pub = p->d > 1 ? 56 : 0;
  if (p->d > DHBS_MAXD || p->hp > DHBS_MAXHP) return -2;
  memcpy(p->lmstype, pk + 4, 4); memcpy(p->otstype, pk + 8, 4); memcpy(p->ctx, pk + 12, 16); memcpy(p->root, pk + 28, 32);
  return 0;
}
void dhbs_rx_init(dhbs_rx *r, const dhbs_params *p) { memset(r, 0, sizeof *r); r->p = p; }
static unsigned layer_G(const dhbs_params *p, unsigned c) { unsigned G = c / p->hp; return G > p->d - 1 ? p->d - 1 : G; }
size_t dhbs_size(const dhbs_params *p, unsigned c) {
  unsigned G = layer_G(p, c), L = p->fam == DHBS_XMSS ? p->W : 8 + p->W;
  return 1 + p->ib + (p->fam == DHBS_XMSS ? p->n : 0) + (size_t)(G + 1) * L + (size_t)c * p->n + (size_t)G * p->pub;
}
size_t dhbs_state_bytes(const dhbs_params *p) { return p->d * (2 * p->hp + 1) * p->n + (p->fam == DHBS_HSS ? 16 * p->d : 0); }

void dhbs_hss_leaf(unsigned char *out, const unsigned char *I, unsigned hp, uint32_t pos, const unsigned char *kc) {
  unsigned char b[16 + 4 + 2 + 32]; memcpy(b, I, 16); put32(b + 16, (1u << hp) + pos); b[20] = b[21] = 0x82;
  memcpy(b + 22, kc, 32); SHA256(b, sizeof b, out);
}
static void hss_parent(unsigned char *out, const unsigned char *I, uint32_t node, const unsigned char *l, const unsigned char *r) {
  unsigned char b[16 + 4 + 2 + 64]; memcpy(b, I, 16); put32(b + 16, node); b[20] = b[21] = 0x83;
  memcpy(b + 22, l, 32); memcpy(b + 54, r, 32); SHA256(b, sizeof b, out);
}

int dhbs_receive(dhbs_rx *r, const unsigned char *b, size_t len, const unsigned char *M, size_t mlen) {
  const dhbs_params *p = r->p; unsigned n = p->n, hp = p->hp, d = p->d, H = p->H, l, j;
  const unsigned char *ots[DHBS_MAXD], *nodes[DHBS_MAXD], *pub[DHBS_MAXD + 1]; unsigned nn[DHBS_MAXD];
  if (len < 1) return DHBS_REJECT;
  unsigned c = b[0]; if (c > H || len != dhbs_size(p, c)) return DHBS_REJECT;
  uint64_t i = beN(b + 1, p->ib); if (H < 64 && (i >> H)) return DHBS_REJECT;
  unsigned G = layer_G(p, c); int full = c == H;
  /* parse */
  const unsigned char *q = b + 1 + p->ib, *rnd = q;
  for (l = 0; l <= d; l++) pub[l] = 0;
  if (p->fam == DHBS_XMSS) {
    q += n;
    for (l = 0; l <= G; l++) { nn[l] = (l < G || full) ? hp : c - G * hp; ots[l] = q; q += p->W; nodes[l] = q; q += nn[l] * n; }
  } else {
    for (int L = (int)G; L >= 0; L--) { l = (unsigned)L; nn[l] = (l < G || full) ? hp : c - G * hp;
      uint32_t qq = be32(q); ots[l] = q + 4;
      if (qq != ((i >> (l * hp)) & ((1u << hp) - 1)) || memcmp(q + 4 + p->W, p->lmstype, 4) || memcmp(ots[l], p->otstype, 4)) return DHBS_REJECT;
      nodes[l] = q + 8 + p->W; q = nodes[l] + nn[l] * n;
      if (l >= 1) { pub[l] = q; q += 56; if (memcmp(pub[l], p->lmstype, 4) || memcmp(pub[l] + 4, p->otstype, 4)) return DHBS_REJECT; } }
  }
  if (!full && (!r->valid || i == r->b || mu(r->b, i) > (int)c)) return DHBS_MISSING;
  int m = (r->valid && r->b != i) ? mu(r->b, i) : -1;
  unsigned char mh[32], up[56]; const unsigned char *msg = M; size_t msglen = mlen;
  if (p->fam == DHBS_XMSS) { dx_digest(mh, rnd, p->root, i, M, mlen); msg = mh; msglen = n; }
  const unsigned char *prev_root = 0, *prev_ctx = 0;
  for (l = 0; l <= G; l++) {
    uint64_t gp = i >> (l * hp), t = gp >> hp; uint32_t pos = (uint32_t)(gp & ((1u << hp) - 1));
    const unsigned char *ctx = 0;
    if (p->fam == DHBS_HSS) {
      if (l == d - 1) ctx = p->ctx; else if (l < G || full) ctx = pub[l + 1] + 8; else ctx = r->C[l];
      memcpy(nC[l], ctx, 16); ctx = nC[l];
    }
    if (l >= 1) {
      if (p->fam == DHBS_HSS) {
        if (memcmp(pub[l] + 24, prev_root, 32)) return DHBS_REJECT;
        memcpy(up, p->lmstype, 4); memcpy(up + 4, p->otstype, 4); memcpy(up + 8, prev_ctx, 16); memcpy(up + 24, prev_root, 32);
        msg = up; msglen = 56;
      } else { msg = prev_root; msglen = n; }
    }
    unsigned char *y = nQ[l][0]; dhbs_ots_count++;
    if (p->fam == DHBS_XMSS) dx_leaf(y, l, t, pos, ots[l], msg, p->seed);
    else { unsigned char kc[32];
      if (dh_kc(kc, ctx, pos, msg, msglen, ots[l], p->W, p->otsw)) { SHA256(ots[l], p->W, kc); kc[0] ^= 0x5a; }  /* invalid: unrelated value */
      dhbs_hss_leaf(y, ctx, hp, pos, kc); }
    for (j = 0; j < hp; j++) {
      if (j < nn[l]) memcpy(nP[l][j], nodes[l] + j * n, n);
      else if ((int)(l * hp + j) == m) memcpy(nP[l][j], r->Q[l][j], n);
      else memcpy(nP[l][j], r->P[l][j], n);
    }
    for (j = 0; j < hp; j++) {
      uint32_t k = pos >> j; const unsigned char *a = nQ[l][j], *s = nP[l][j];
      const unsigned char *L_ = (k & 1) ? s : a, *R_ = (k & 1) ? a : s;
      if (p->fam == DHBS_XMSS) dx_parent(nQ[l][j + 1], l, t, j, k >> 1, L_, R_, p->seed);
      else hss_parent(nQ[l][j + 1], ctx, (1u << (hp - j - 1)) + (k >> 1), L_, R_);
    }
    prev_root = nQ[l][hp]; prev_ctx = nC[l];
  }
  if (memcmp(prev_root, full ? p->root : r->Q[G][hp], n)) return DHBS_REJECT;
  for (l = 0; l <= G; l++) { memcpy(r->P[l], nP[l], sizeof r->P[l]); memcpy(r->Q[l], nQ[l], sizeof r->Q[l]); memcpy(r->C[l], nC[l], 16); }
  r->b = i; r->valid = 1; return DHBS_ACCEPT;
}

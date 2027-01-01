/* XMSS / XMSS^MT primitives from the reference implementation (compiled with -I xmss-reference). */
#include <string.h>
#include "xmss_commons.c"        /* for the static l_tree() */
#include "dhbs_prim.h"
#include "openssl/sha.h"
static xmss_params xp; static int xmt;      /* one XMSS parameter set per program */
static unsigned char wpk[67 * 32];
int dx_init(const char *name, unsigned *n, unsigned *d, unsigned *hp, unsigned *ib, unsigned *W) {
  uint32_t oid; xmt = !strncmp(name, "XMSSMT", 6);
  if (xmt ? xmssmt_str_to_oid(&oid, name) : xmss_str_to_oid(&oid, name)) return -1;
  if (xmt ? xmssmt_parse_oid(&xp, oid) : xmss_parse_oid(&xp, oid)) return -1;
  if (xp.func != XMSS_SHA2 || xp.n != 32 || xp.wots_sig_bytes > sizeof wpk) return -1;   /* SHA2 n=32 sets */
  *n = xp.n; *d = xp.d; *hp = xp.tree_height; *ib = xp.index_bytes; *W = xp.wots_sig_bytes; return 0;
}
void dx_digest(unsigned char *out, const unsigned char *r, const unsigned char *root, uint64_t idx,
               const unsigned char *m, size_t mlen) {
  /* H_msg of RFC 8391 for SHA2 (as hash_message() of the reference), streamed: any message length */
  unsigned char pre[4 * 32]; unsigned pl = xp.padding_len, n = xp.n; SHA256_CTX c;
  ull_to_bytes(pre, pl, 2 /* XMSS_HASH_PADDING_HASH */); memcpy(pre + pl, r, n); memcpy(pre + pl + n, root, n);
  ull_to_bytes(pre + pl + 2 * n, n, idx);
  SHA256_Init(&c); SHA256_Update(&c, pre, pl + 3 * n); SHA256_Update(&c, m, mlen); SHA256_Final(out, &c);
}
void dx_leaf(unsigned char *out, unsigned layer, uint64_t tree, uint32_t leaf, const unsigned char *ots,
             const unsigned char *msg, const unsigned char *seed) {
  uint32_t oa[8] = {0}, la[8] = {0};
  set_type(oa, XMSS_ADDR_TYPE_OTS); set_type(la, XMSS_ADDR_TYPE_LTREE);
  set_layer_addr(oa, layer); set_layer_addr(la, layer); set_tree_addr(oa, tree); set_tree_addr(la, tree);
  set_ots_addr(oa, leaf); set_ltree_addr(la, leaf);
  wots_pk_from_sig(&xp, wpk, ots, msg, seed, oa); l_tree(&xp, out, wpk, seed, la);
}
void dx_parent(unsigned char *out, unsigned layer, uint64_t tree, unsigned child_h, uint32_t parent,
               const unsigned char *l, const unsigned char *r, const unsigned char *seed) {
  uint32_t a[8] = {0}; unsigned char buf[64];
  set_type(a, XMSS_ADDR_TYPE_HASHTREE); set_layer_addr(a, layer); set_tree_addr(a, tree);
  set_tree_height(a, child_h); set_tree_index(a, parent);
  memcpy(buf, l, xp.n); memcpy(buf + xp.n, r, xp.n); thash_h(&xp, out, buf, seed, a);
}
#ifdef DHBS_PC_REFERENCE
#include <stdlib.h>
int dx_std_verify(const unsigned char *sig, const unsigned char *m, size_t mlen, const unsigned char *pk) {
  unsigned char *sm = malloc(xp.sig_bytes + mlen), *mo = malloc(xp.sig_bytes + mlen); unsigned long long ml;
  memcpy(sm, sig, xp.sig_bytes); memcpy(sm + xp.sig_bytes, m, mlen);
  int r = xmt ? xmssmt_core_sign_open(&xp, mo, &ml, sm, xp.sig_bytes + mlen, pk + 4)
              : xmss_core_sign_open(&xp, mo, &ml, sm, xp.sig_bytes + mlen, pk + 4);
  free(sm); free(mo); return r;
}
#endif
/* params.c asks the signer for the secret-key size; a verifier never uses it. */
unsigned long long xmss_xmssmt_core_sk_bytes(const xmss_params *params) { (void)params; return 0; }

/* Primitives of the XMSS reference implementation exported for the Delta-HBS receivers
   (delta_hbs.py, via ctypes): key generation and signing (fast BDS signer), the standard
   verifier, the message digest, and the leaf / internal-node computations of any layer. */
#include <stdlib.h>
#include <string.h>
#include "xmss_commons.c"
#include "xmss.h"
#ifdef _WIN32
#define EX __declspec(dllexport)
#else
#define EX __attribute__((visibility("default")))
#endif
void randombytes_seed(unsigned long long seed);
static xmss_params p; static uint32_t oid; static int mt; static unsigned char *sk;

EX int xp_init(const char *name) {
    mt = !strncmp(name, "XMSSMT", 6);
    if (mt) { if (xmssmt_str_to_oid(&oid, name)) return -1; xmssmt_parse_oid(&p, oid); }
    else { if (xmss_str_to_oid(&oid, name)) return -1; xmss_parse_oid(&p, oid); }
    return 0;
}
EX void xp_sizes(int *o) { o[0] = p.n; o[1] = p.d; o[2] = p.tree_height; o[3] = p.full_height; o[4] = p.wots_sig_bytes;
                           o[5] = p.index_bytes; o[6] = p.sig_bytes; o[7] = p.pk_bytes + 4; o[8] = p.sk_bytes + 4; }
EX int xp_keypair(unsigned long long seed, unsigned char *pk) {
    randombytes_seed(seed); free(sk); sk = malloc(p.sk_bytes + 4);
    return mt ? xmssmt_keypair(pk, sk, oid) : xmss_keypair(pk, sk, oid);
}
EX int xp_sign(const unsigned char *m, unsigned long long mlen, unsigned char *sig) {
    unsigned char *sm = malloc(p.sig_bytes + mlen); unsigned long long sl;
    int r = mt ? xmssmt_sign(sk, sm, &sl, m, mlen) : xmss_sign(sk, sm, &sl, m, mlen);
    memcpy(sig, sm, p.sig_bytes); free(sm); return r;
}
EX int xp_verify(const unsigned char *sig, const unsigned char *m, unsigned long long mlen, const unsigned char *pk) {
    unsigned char *sm = malloc(p.sig_bytes + mlen), *mo = malloc(p.sig_bytes + mlen); unsigned long long ml;
    memcpy(sm, sig, p.sig_bytes); memcpy(sm + p.sig_bytes, m, mlen);
    int r = mt ? xmssmt_sign_open(mo, &ml, sm, p.sig_bytes + mlen, pk) : xmss_sign_open(mo, &ml, sm, p.sig_bytes + mlen, pk);
    free(sm); free(mo); return r;
}
EX void xp_digest(unsigned char *out, const unsigned char *r, const unsigned char *root, unsigned long long idx,
                  const unsigned char *m, unsigned long long mlen) {
    size_t pre = p.padding_len + 3 * p.n; unsigned char *b = malloc(pre + mlen);
    memcpy(b + pre, m, mlen); hash_message(&p, out, r, root, idx, b, mlen); free(b);
}
EX void xp_leaf(unsigned char *out, unsigned layer, unsigned long long tree, unsigned leaf,
                const unsigned char *wots_sig, const unsigned char *msg, const unsigned char *seed) {
    uint32_t oa[8] = {0}, la[8] = {0}; unsigned char wpk[67 * 64];
    set_type(oa, XMSS_ADDR_TYPE_OTS); set_type(la, XMSS_ADDR_TYPE_LTREE);
    set_layer_addr(oa, layer); set_layer_addr(la, layer); set_tree_addr(oa, tree); set_tree_addr(la, tree);
    set_ots_addr(oa, leaf); set_ltree_addr(la, leaf);
    wots_pk_from_sig(&p, wpk, wots_sig, msg, seed, oa); l_tree(&p, out, wpk, seed, la);
}
EX void xp_parent(unsigned char *out, unsigned layer, unsigned long long tree, unsigned child_height, unsigned parent_index,
                  const unsigned char *left, const unsigned char *right, const unsigned char *seed) {
    uint32_t a[8] = {0}; unsigned char buf[128];
    set_type(a, XMSS_ADDR_TYPE_HASHTREE); set_layer_addr(a, layer); set_tree_addr(a, tree);
    set_tree_height(a, child_height); set_tree_index(a, parent_index);
    memcpy(buf, left, p.n); memcpy(buf + p.n, right, p.n); thash_h(&p, out, buf, seed, a);
}

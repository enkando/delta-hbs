/* Generates an HSS key and N real signatures with the Cisco hash-sigs library
   and writes them to a binary file for the Delta-HBS receivers (delta_hbs.py).
   usage: hss_dump out.bin N levels lms_type ots_type   (types as RFC 8554 codes)
   File: u32 len_pk | pk | u32 len_sig | u32 N | N x (u32 msglen | msg | sig)   */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "hss.h"

static unsigned long long rng = 0x243F6A8885A308D3ULL;   /* fixed seed: reproducible */
static bool rnd(void *out, size_t len) {
    unsigned char *p = out;
    for (size_t i = 0; i < len; i++) { rng ^= rng << 13; rng ^= rng >> 7; rng ^= rng << 17; p[i] = (unsigned char)rng; }
    return true;
}
static unsigned char priv[64];
static bool upd(unsigned char *k, size_t len, void *ctx) { (void)ctx; memcpy(priv, k, len); return true; }
static bool rd(unsigned char *k, size_t len, void *ctx) { (void)ctx; memcpy(k, priv, len); return true; }
static void w32(FILE *f, unsigned v) { unsigned char b[4] = {v >> 24, v >> 16, v >> 8, v}; fwrite(b, 1, 4, f); }

int main(int argc, char **argv) {
    if (argc < 6) { fprintf(stderr, "usage\n"); return 1; }
    int N = atoi(argv[2]); unsigned L = atoi(argv[3]);
    param_set_t lm[8], ots[8];
    for (unsigned i = 0; i < L; i++) { lm[i] = strtoul(argv[4], 0, 0); ots[i] = strtoul(argv[5], 0, 0); }
    size_t lpk = hss_get_public_key_len(L, lm, ots);
    unsigned char pk[64], aux[20000];
    if (!hss_generate_private_key(rnd, L, lm, ots, upd, 0, pk, lpk, aux, sizeof aux, 0)) { fprintf(stderr, "keygen\n"); return 1; }
    struct hss_working_key *w = hss_load_private_key(rd, 0, 1 << 20, aux, sizeof aux, 0);
    if (!w) { fprintf(stderr, "load\n"); return 1; }
    size_t ls = hss_get_signature_len_from_working_key(w);
    unsigned char *sig = malloc(ls);
    FILE *f = fopen(argv[1], "wb");
    w32(f, lpk); fwrite(pk, 1, lpk, f); w32(f, ls); w32(f, N);
    for (int i = 0; i < N; i++) {
        char msg[64]; int ml = sprintf(msg, "telemetry record %d", i);
        if (!hss_generate_signature(w, upd, 0, msg, ml, sig, ls, 0)) { fprintf(stderr, "sign %d\n", i); return 1; }
        if (!hss_validate_signature(pk, msg, ml, sig, ls, 0)) { fprintf(stderr, "verify %d\n", i); return 1; }
        w32(f, ml); fwrite(msg, 1, ml, f); fwrite(sig, 1, ls, f);
    }
    fclose(f);
    printf("levels=%u pk=%zu sig=%zu N=%d ok\n", L, lpk, ls, N);
    return 0;
}

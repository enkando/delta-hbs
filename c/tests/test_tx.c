/* Checks the C sender against the Python reference on real signatures: packets byte for byte,
   indices and feedback tags; then a session through the C receiver (every packet accepted, the
   receiver's feedback tag equal to the sender's) and feedback checks (forged tag and future base
   rejected). usage: test_tx vectors_tx.bin */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dhbs_tx.h"
static unsigned char *buf; static size_t pos;
static uint32_t u32(void) { uint32_t v; memcpy(&v, buf + pos, 4); pos += 4; return v; }
static const unsigned char *take(size_t k) { const unsigned char *p = buf + pos; pos += k; return p; }
int main(int argc, char **argv) {
  if (argc < 2) return 2;
  FILE *f = fopen(argv[1], "rb"); if (!f) return 2; fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
  buf = malloc(sz); if (fread(buf, 1, sz, f) != (size_t)sz) return 2; fclose(f);
  if (memcmp(take(4), "DHTX", 4)) return 2;
  int fam = *take(1); char name[33] = {0}; memcpy(name, take(32), 32); uint32_t pklen = u32(); const unsigned char *pk = take(pklen);
  static dhbs_params P; static dhbs_rx R; static unsigned char out[65536], fb[DHBS_FB_BYTES], tag[16];
  if (fam == 0 ? dhbs_init_xmss(&P, name, pk) : dhbs_init_hss(&P, pk, pklen)) { puts("init failed"); return 3; }
  dhbs_rx_init(&R, &P);
  uint32_t N = u32(); unsigned enc_bad = 0, idx_bad = 0, tag_bad = 0, rx_bad = 0, fbtag_bad = 0, fb_bad = 0;
  for (uint32_t i = 0; i < N; i++) {
    uint32_t ml = u32(); const unsigned char *m = take(ml); uint32_t sl = u32(); const unsigned char *s = take(sl);
    unsigned c = *take(1); uint32_t pl = u32(); const unsigned char *pkt = take(pl); const unsigned char *ptag = take(16);
    uint64_t ix; idx_bad += dhbs_sig_index(&P, s, sl, &ix) || ix != i;
    size_t n = dhbs_encode(&P, s, sl, c, out, sizeof out);
    enc_bad += n != pl || memcmp(out, pkt, pl);
    tag_bad += dhbs_sig_tag(&P, s, sl, m, ml, tag) || memcmp(tag, ptag, 16);
    rx_bad += dhbs_receive(&R, out, n, m, ml) != DHBS_ACCEPT;
    if (dhbs_rx_feedback(&R, 'A', fb) || memcmp(fb + 9, ptag, 16)) fbtag_bad++;
    dhbs_tx S; dhbs_tx_init(&S, DHBS_ACK, 0);
    fb_bad += dhbs_tx_feedback(&S, fb, i + 1, ptag) != 0 || !S.has_base || S.base != i;   /* authentic */
    fb_bad += dhbs_tx_feedback(&S, fb, i, ptag) == 0;                                     /* base not sent yet */
    fb[9] ^= 1; fb_bad += dhbs_tx_feedback(&S, fb, i + 1, ptag) == 0;                     /* forged tag */
  }
  printf("%-24s %u signatures | encode %u | index %u | sig tag %u | receive %u | rx tag %u | feedback %u\n",
         fam == 0 ? name : "HSS/LMS", N, enc_bad, idx_bad, tag_bad, rx_bad, fbtag_bad, fb_bad);
  return enc_bad || idx_bad || tag_bad || rx_bad || fbtag_bad || fb_bad;
}

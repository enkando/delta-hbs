/* Checks the portable C receiver against the Python reference decisions and the reference
   standard verifiers. usage: test_pc vectors.bin */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "dhbs_rx.h"
#include "dhbs_prim.h"
static unsigned char *buf; static size_t pos;
static uint32_t u32(void) { uint32_t v; memcpy(&v, buf + pos, 4); pos += 4; return v; }
static const unsigned char *take(size_t k) { const unsigned char *p = buf + pos; pos += k; return p; }
int main(int argc, char **argv) {
  FILE *f = fopen(argv[1], "rb"); if (!f) return 2; fseek(f, 0, SEEK_END); long sz = ftell(f); fseek(f, 0, SEEK_SET);
  buf = malloc(sz); if (fread(buf, 1, sz, f) != (size_t)sz) return 2; fclose(f);
  if (memcmp(take(4), "DHBS", 4)) return 2;
  int fam = *take(1); char name[33] = {0}; memcpy(name, take(32), 32); uint32_t pklen = u32(); const unsigned char *pk = take(pklen);
  static dhbs_params P; static dhbs_rx R;
  int e = fam == 0 ? dhbs_init_xmss(&P, name, pk) : dhbs_init_hss(&P, pk, pklen); if (e) { printf("init %d\n", e); return 3; }
  uint32_t K = u32(); int bad = 0;
  for (uint32_t k = 0; k < K; k++) {
    uint32_t ml = u32(); const unsigned char *m = take(ml); uint32_t sl = u32(); const unsigned char *s = take(sl);
    int ref = fam == 0 ? dx_std_verify(s, m, ml, pk) : dh_std_verify(pk, m, ml, s, sl);
    bad += ref != 0;
  }
  uint32_t N = u32(); int cnt[3][3] = {{0}}; unsigned long maxlen = 0;
  dhbs_rx_init(&R, &P);
  for (uint32_t k = 0; k < N; k++) {
    uint32_t ml = u32(); const unsigned char *m = take(ml); uint32_t pl = u32(); const unsigned char *p = take(pl); int exp = *take(1);
    int got = dhbs_receive(&R, p, pl, m, ml); cnt[exp][got]++; if (pl > maxlen) maxlen = pl;
  }
  int mism = N - cnt[0][0] - cnt[1][1] - cnt[2][2];
  printf("%-24s std ref fails %d/%u | %u packets: accept %d reject %d missing %d | mismatches %d | state %zu B, max pkt %lu B, OTS %lu\n",
         fam == 0 ? name : "HSS/LMS", bad, K, N, cnt[0][0], cnt[1][1], cnt[2][2], mism, dhbs_state_bytes(&P), maxlen, dhbs_ots_count);
  if (mism) for (int a = 0; a < 3; a++) for (int b = 0; b < 3; b++) if (a != b && cnt[a][b]) printf("  expected %d got %d: %d\n", a, b, cnt[a][b]);
  return bad || mism;
}

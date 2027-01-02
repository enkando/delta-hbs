/* On-board benchmark of the Delta-HBS compact receiver (RIOT OS), paired design.
   1) Stream: every packet of a Delta-HBS stream (ideal-ACK bases, 5% bit-flipped packets) goes through
      one receiver; decision checked against the reference decision.
   2) Standard: every accepted stream signature (after the first) is verified again as a full packet
      (c = H) from an empty state: the standard verification of the same signature.
   For each verification: index, time (us) and SHA-256 compression-function calls.
   With -DDHBS_ENERGY the image instead runs the energy benchmark (the first main() below). */
#include <stdio.h>
#include <string.h>
#include "ztimer.h"
#include "thread.h"
#include "openssl/sha.h"
#include "dhbs_rx.h"
#include "vectors.h"
#define MAXS 600
static dhbs_params P; static dhbs_rx R;
static uint32_t dus[MAXS], dsh[MAXS], didx[MAXS];
static int setup(void) { return dv_fam == 0 ? dhbs_init_xmss(&P, dv_name, dv_pk) : dhbs_init_hss(&P, dv_pk, dv_pklen); }
static int timed(const dv_pkt *q, uint32_t *us, uint32_t *sh) {
  unsigned long b0 = dhbs_sha_blocks; uint32_t t0 = ztimer_now(ZTIMER_USEC);
  int d = dhbs_receive(&R, q->p, q->len, q->m, q->mlen);
  *us = ztimer_now(ZTIMER_USEC) - t0; *sh = dhbs_sha_blocks - b0; return d;
}
#ifdef DHBS_ENERGY
/* Energy benchmark for the IoT-LAB consumption monitor: rounds of
     idle 2 s | K standard verifications | one full packet that sets the receiver's base | idle 2 s | the K Delta-HBS
     packets of the same signatures
   The idle gaps separate the phases in the power trace; each round prints the duration of both phases. */
#define EN_K 20
#define EN_R 5
static const dv_pkt *ens[EN_K], *end_[EN_K];
int main(void) {
  ztimer_sleep(ZTIMER_MSEC, 3000);
  int e = setup(); unsigned K = 0;
  for (unsigned k = 1; k < dv_nstream && K < EN_K; k++) {   /* first K accepted stream packets and their standard form */
    if (dv_stream[k].exp != 0) continue;
    for (unsigned j = 0; j < dv_nstd; j++) if (dv_std[j].idx == dv_stream[k].idx) { ens[K] = &dv_std[j]; end_[K] = &dv_stream[k]; K++; break; }
  }
  printf("EN begin board=%s set=%s init=%d k=%u rounds=%u\n", RIOT_BOARD, dv_set, e, K, EN_R);
  for (unsigned r = 0; !e && r < EN_R; r++) {
    unsigned bad = 0; uint32_t us, sh, ustd = 0, udel = 0;
    ztimer_sleep(ZTIMER_MSEC, 2000);
    for (unsigned j = 0; j < K; j++) { dhbs_rx_init(&R, &P); bad += timed(ens[j], &us, &sh) != 0; ustd += us; }
    dhbs_rx_init(&R, &P); bad += timed(&dv_stream[0], &us, &sh) != 0;
    ztimer_sleep(ZTIMER_MSEC, 2000);
    for (unsigned j = 0; j < K; j++) { bad += timed(end_[j], &us, &sh) != 0; udel += us; }
    printf("EN round=%u std_us=%lu delta_us=%lu k=%u bad=%u\n", r, (unsigned long)ustd, (unsigned long)udel, K, bad);
  }
  ztimer_sleep(ZTIMER_MSEC, 2000);
  printf("EN end board=%s set=%s\n", RIOT_BOARD, dv_set);
  for (;;) ztimer_sleep(ZTIMER_MSEC, 60000);
  return 0;
}
#else
int main(void) {
  ztimer_sleep(ZTIMER_MSEC, 2000);
  for (unsigned run = 0;; run++) {
    int e = setup();
    printf("DHBS begin run=%u board=%s set=%s init=%d state=%u rx_struct=%u nstream=%u nstd=%u\n", run, RIOT_BOARD, dv_set, e,
           (unsigned)dhbs_state_bytes(&P), (unsigned)sizeof R, dv_nstream, dv_nstd);
    if (e) { ztimer_sleep(ZTIMER_MSEC, 10000); continue; }
    unsigned bad = 0, nd = 0; uint32_t us, sh;
    dhbs_rx_init(&R, &P);
    for (unsigned k = 0; k < dv_nstream; k++) {
      const dv_pkt *q = &dv_stream[k]; int d = timed(q, &us, &sh); bad += d != q->exp;
      printf("PKT %u idx=%lu c=%u len=%u us=%lu sha=%lu dec=%d exp=%d\n", k, (unsigned long)q->idx, q->p[0], q->len,
             (unsigned long)us, (unsigned long)sh, d, q->exp);
      if (k > 0 && q->exp == 0 && nd < MAXS) { dus[nd] = us; dsh[nd] = sh; didx[nd] = q->idx; nd++; }
    }
    uint64_t sstd = 0, sdel = 0, hstd = 0, hdel = 0; unsigned np = 0;
    for (unsigned k = 0; k < dv_nstd; k++) {
      const dv_pkt *q = &dv_std[k]; dhbs_rx_init(&R, &P); int d = timed(q, &us, &sh); bad += d != q->exp;
      printf("STD %u idx=%lu len=%u us=%lu sha=%lu dec=%d\n", k, (unsigned long)q->idx, q->len, (unsigned long)us, (unsigned long)sh, d);
      for (unsigned j = 0; j < nd; j++) if (didx[j] == q->idx) { sstd += us; sdel += dus[j]; hstd += sh; hdel += dsh[j]; np++; break; }
    }
#ifdef DEVELHELP
    unsigned stack_free = thread_measure_stack_free(thread_get_active());
#else
    unsigned stack_free = 0;
#endif
    printf("DHBS end run=%u board=%s set=%s pairs=%u std_mean_us=%lu delta_mean_us=%lu std_mean_sha=%lu delta_mean_sha=%lu "
           "mismatches=%u stack_free=%u stack_size=%u\n", run, RIOT_BOARD, dv_set, np,
           (unsigned long)(np ? sstd / np : 0), (unsigned long)(np ? sdel / np : 0), (unsigned long)(np ? hstd / np : 0),
           (unsigned long)(np ? hdel / np : 0), bad, stack_free, (unsigned)THREAD_STACKSIZE_MAIN);
    ztimer_sleep(ZTIMER_MSEC, 5000);
  }
  return 0;
}
#endif

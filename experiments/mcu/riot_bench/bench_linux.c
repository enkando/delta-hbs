/* Linux build of the paired benchmark (IoT-LAB A8 and Raspberry Pi 3 nodes, or any host).
   1) Stream: every packet of a Delta-HBS stream (ideal-ACK bases, 5% bit-flipped packets) goes through
      one receiver; decision checked against the reference decision.
   2) Standard: every accepted stream signature (after the first) is verified again as a full packet
      (c = H) from an empty state: the standard verification of the same signature.
   For each verification: index, time (us) and SHA-256 compression-function calls.
   Stack: all verifications run in one thread with its own stack. Before verifying, a leaf function paints
   that stack below its own frame; the verifications then start from the same depth, and the deepest byte
   they wrote, measured from that frame, is the stack they used (as RIOT's thread stack measurement).
   Printing happens afterwards in the main thread, so the C library's printf is not counted. */
#include <stdio.h>
#include <string.h>
#include <time.h>
#include <sys/utsname.h>
#include <stdlib.h>
#include <pthread.h>
#include <stdint.h>
#include <unistd.h>
#include "openssl/sha.h"
#include "dhbs_rx.h"
#include "vectors.h"
#define MAXS 600
#define MAXP 4096
#define TSTACK (256 * 1024)
#define PAINT 0xA5
static dhbs_params P; static dhbs_rx R;
static uint32_t dus[MAXS], dsh[MAXS], didx[MAXS];
static uint32_t pus[MAXP], psh[MAXP], sus[MAXP], ssh[MAXP]; static int pdec[MAXP], sdec[MAXP];
static unsigned char *stk; static size_t stack_used;
static int setup(void) { return dv_fam == 0 ? dhbs_init_xmss(&P, dv_name, dv_pk) : dhbs_init_hss(&P, dv_pk, dv_pklen); }
static uint32_t now_us(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return (uint32_t)(t.tv_sec * 1000000ULL + t.tv_nsec / 1000); }
static int timed(const dv_pkt *q, uint32_t *us, uint32_t *sh) {
  unsigned long b0 = dhbs_sha_blocks; uint32_t t0 = now_us();
  int d = dhbs_receive(&R, q->p, q->len, q->m, q->mlen);
  *us = now_us() - t0; *sh = dhbs_sha_blocks - b0; return d;
}
static uintptr_t painted_from;
static __attribute__((noinline)) void paint_below(void) {   /* leaf: paints the stack below its own frame */
  volatile unsigned char mark = 0;
  uintptr_t lo = (uintptr_t)stk, top = (uintptr_t)&mark - 512;           /* 512 B covers this frame and the red zone */
  painted_from = (uintptr_t)&mark + mark;
  if (top <= lo || top >= lo + TSTACK) { painted_from = 0; return; }
  for (uintptr_t a = lo; a < top; a++) *(volatile unsigned char *)a = PAINT;
}
static void *verify_all(void *arg) {
  (void)arg;
  paint_below();                                   /* the verifications below start from the same stack depth */
  dhbs_rx_init(&R, &P);
  for (unsigned k = 0; k < dv_nstream; k++) pdec[k] = timed(&dv_stream[k], &pus[k], &psh[k]);
  for (unsigned k = 0; k < dv_nstd; k++) { dhbs_rx_init(&R, &P); sdec[k] = timed(&dv_std[k], &sus[k], &ssh[k]); }
  uintptr_t a = (uintptr_t)stk; while (painted_from && *(volatile unsigned char *)a == PAINT) a++;   /* grows down */
  stack_used = painted_from ? painted_from - a : 0;
  return NULL;
}
static void run_thread(void) {
  stk = aligned_alloc(4096, TSTACK);
  pthread_attr_t a; pthread_attr_init(&a); pthread_attr_setstack(&a, stk, TSTACK);
  pthread_t t; pthread_create(&t, &a, verify_all, NULL); pthread_join(t, NULL);
  free(stk);
}
/* Energy benchmark (argument "energy" [M]), the same rounds as the RIOT image: idle 2 s | K standard verifications |
   one full packet that sets the base | idle 2 s | the K Delta-HBS packets of the same signatures. With M > 1 each
   phase runs its K verifications M times (the Delta-HBS ones from a copy of the receiver state saved after the full
   packet), so that a phase lasts long enough for the power monitor; the count printed is K*M. */
#define EN_K 20
#define EN_R 5
static int energy(const char *board, unsigned M) {
  static const dv_pkt *ens[EN_K], *end_[EN_K]; static dhbs_rx R0; unsigned K = 0; uint32_t us, sh;
  int e = setup();
  for (unsigned k = 1; k < dv_nstream && K < EN_K; k++) {
    if (dv_stream[k].exp != 0) continue;
    for (unsigned j = 0; j < dv_nstd; j++) if (dv_std[j].idx == dv_stream[k].idx) { ens[K] = &dv_std[j]; end_[K] = &dv_stream[k]; K++; break; }
  }
  printf("EN begin board=%s set=%s init=%d k=%u m=%u rounds=%u\n", board, dv_set, e, K, M, EN_R); fflush(stdout);
  for (unsigned r = 0; !e && r < EN_R; r++) {
    unsigned bad = 0; uint32_t ustd = 0, udel = 0;
    usleep(2000000);
    for (unsigned m = 0; m < M; m++)
      for (unsigned j = 0; j < K; j++) { dhbs_rx_init(&R, &P); bad += timed(ens[j], &us, &sh) != 0; ustd += us; }
    dhbs_rx_init(&R, &P); bad += timed(&dv_stream[0], &us, &sh) != 0; R0 = R;
    usleep(2000000);
    for (unsigned m = 0; m < M; m++) {
      R = R0;
      for (unsigned j = 0; j < K; j++) { bad += timed(end_[j], &us, &sh) != 0; udel += us; }
    }
    printf("EN round=%u std_us=%lu delta_us=%lu k=%u bad=%u\n", r, (unsigned long)ustd, (unsigned long)udel, K * M, bad); fflush(stdout);
  }
  usleep(2000000);
  printf("EN end board=%s set=%s\n", board, dv_set);
  return e;
}
int main(int argc, char **argv) {
  struct utsname u; uname(&u); char board[80]; snprintf(board, sizeof board, "linux-%s", u.machine);
  if (argc > 1 && !strcmp(argv[1], "energy")) return energy(board, argc > 2 ? (unsigned)atoi(argv[2]) : 1);
  for (unsigned run = 0; run < 1; run++) {
    int e = setup();
    printf("DHBS begin run=%u board=%s set=%s init=%d state=%u rx_struct=%u nstream=%u nstd=%u\n", run, board, dv_set, e,
           (unsigned)dhbs_state_bytes(&P), (unsigned)sizeof R, dv_nstream, dv_nstd);
    if (e || dv_nstream > MAXP || dv_nstd > MAXP) return 1;
    run_thread();
    unsigned bad = 0, nd = 0;
    for (unsigned k = 0; k < dv_nstream; k++) {
      const dv_pkt *q = &dv_stream[k]; bad += pdec[k] != q->exp;
      printf("PKT %u idx=%lu c=%u len=%u us=%lu sha=%lu dec=%d exp=%d\n", k, (unsigned long)q->idx, q->p[0], q->len,
             (unsigned long)pus[k], (unsigned long)psh[k], pdec[k], q->exp);
      if (k > 0 && q->exp == 0 && nd < MAXS) { dus[nd] = pus[k]; dsh[nd] = psh[k]; didx[nd] = q->idx; nd++; }
    }
    uint64_t sstd = 0, sdel = 0, hstd = 0, hdel = 0; unsigned np = 0;
    for (unsigned k = 0; k < dv_nstd; k++) {
      const dv_pkt *q = &dv_std[k]; bad += sdec[k] != q->exp;
      printf("STD %u idx=%lu len=%u us=%lu sha=%lu dec=%d\n", k, (unsigned long)q->idx, q->len, (unsigned long)sus[k],
             (unsigned long)ssh[k], sdec[k]);
      for (unsigned j = 0; j < nd; j++) if (didx[j] == q->idx) { sstd += sus[k]; sdel += dus[j]; hstd += ssh[k]; hdel += dsh[j]; np++; break; }
    }
    unsigned stack_size = TSTACK, stack_free = (unsigned)(TSTACK - stack_used);
    printf("DHBS end run=%u board=%s set=%s pairs=%u std_mean_us=%lu delta_mean_us=%lu std_mean_sha=%lu delta_mean_sha=%lu "
           "mismatches=%u stack_free=%u stack_size=%u\n", run, board, dv_set, np,
           (unsigned long)(np ? sstd / np : 0), (unsigned long)(np ? sdel / np : 0), (unsigned long)(np ? hstd / np : 0),
           (unsigned long)(np ? hdel / np : 0), bad, stack_free, stack_size);
  }
  return 0;
}

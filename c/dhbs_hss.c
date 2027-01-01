/* LMS / HSS primitives from Cisco hash-sigs (compiled with -I hash-sigs). */
#include <stdbool.h>
#include "hss.h"
#include "lm_ots_verify.h"
#include "dhbs_prim.h"
int dh_kc(unsigned char *out, const unsigned char *I, uint32_t q, const unsigned char *m, size_t mlen,
          const unsigned char *ots, size_t olen, uint32_t otstype) {
  return lm_ots_validate_signature_compute(out, I, q, m, mlen, false, ots, olen, otstype) ? 0 : -1;
}
int dh_std_verify(const unsigned char *pk, const unsigned char *m, size_t mlen, const unsigned char *sig, size_t slen) {
  return hss_validate_signature(pk, m, mlen, sig, slen, 0) ? 0 : -1;
}

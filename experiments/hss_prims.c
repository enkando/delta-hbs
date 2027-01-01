/* Primitives of the Cisco hash-sigs library exported for the Delta-HBS receivers (delta_hbs.py):
   LM-OTS public-key candidate computation (RFC 8554, Alg. 4b) and the standard HSS verifier. */
#include <stdbool.h>
#include "hss.h"
#include "lm_ots_verify.h"
#ifdef _WIN32
#define EX __declspec(dllexport)
#else
#define EX __attribute__((visibility("default")))
#endif
EX int hp_lmots_kc(unsigned char *out, const unsigned char *I, unsigned q, const unsigned char *msg, size_t mlen,
                   const unsigned char *sig, size_t slen, unsigned ots_type) {
    return lm_ots_validate_signature_compute(out, I, q, msg, mlen, false, sig, slen, ots_type) ? 0 : -1;
}
EX int hp_verify(const unsigned char *pk, const unsigned char *msg, size_t mlen, const unsigned char *sig, size_t slen) {
    return hss_validate_signature(pk, msg, mlen, sig, slen, 0) ? 0 : -1;
}

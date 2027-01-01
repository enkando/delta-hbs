/* Internal interface between the generic receiver and the two reference libraries
   (their headers clash, so each lives in its own compilation unit). */
#ifndef DHBS_PRIM_H
#define DHBS_PRIM_H
#include <stddef.h>
#include <stdint.h>
int dx_init(const char *name, unsigned *n, unsigned *d, unsigned *hp, unsigned *ib, unsigned *W);
void dx_digest(unsigned char *out, const unsigned char *r, const unsigned char *root, uint64_t idx,
               const unsigned char *m, size_t mlen);
void dx_leaf(unsigned char *out, unsigned layer, uint64_t tree, uint32_t leaf, const unsigned char *ots,
             const unsigned char *msg, const unsigned char *seed);
void dx_parent(unsigned char *out, unsigned layer, uint64_t tree, unsigned child_h, uint32_t parent,
               const unsigned char *l, const unsigned char *r, const unsigned char *seed);
int dx_std_verify(const unsigned char *sig, const unsigned char *m, size_t mlen, const unsigned char *pk);
int dh_kc(unsigned char *out, const unsigned char *I, uint32_t q, const unsigned char *m, size_t mlen,
          const unsigned char *ots, size_t olen, uint32_t otstype);
int dh_std_verify(const unsigned char *pk, const unsigned char *m, size_t mlen, const unsigned char *sig, size_t slen);
void dhbs_hss_leaf(unsigned char *out, const unsigned char *I, unsigned hp, uint32_t pos, const unsigned char *kc);
#endif

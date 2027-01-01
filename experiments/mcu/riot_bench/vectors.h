#ifndef DHBS_VECTORS_H
#define DHBS_VECTORS_H
#include <stdint.h>
typedef struct { const uint8_t *p; uint16_t len; const uint8_t *m; uint8_t mlen; uint8_t exp; uint32_t idx; } dv_pkt;
extern const char dv_set[], dv_name[]; extern const int dv_fam;
extern const uint8_t *const dv_pk; extern const unsigned dv_pklen;
extern const dv_pkt dv_std[], dv_stream[]; extern const unsigned dv_nstd, dv_nstream;
#endif

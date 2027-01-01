/* Deterministic randombytes for reproducible experiments (NOT for real keys). */
#include "randombytes.h"
static unsigned long long s = 0x9E3779B97F4A7C15ULL;
void randombytes_seed(unsigned long long seed) { s = seed ? seed : 1; }
void randombytes(unsigned char *x, unsigned long long xlen) {
    while (xlen--) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; *x++ = (unsigned char)(s >> 24); }
}

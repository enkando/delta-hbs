/* Minimal stand-in for <openssl/sha.h>: the reference XMSS and LMS/HSS code only needs SHA-256
   (one-shot and streaming). Implemented in sha256.c, portable C, no dynamic memory. */
#ifndef DHBS_SHIM_SHA_H
#define DHBS_SHIM_SHA_H
#include <stddef.h>
#include <stdint.h>
typedef struct { uint32_t h[8]; uint64_t N; unsigned num; unsigned char data[64]; } SHA256_CTX;
int SHA256_Init(SHA256_CTX *c);
int SHA256_Update(SHA256_CTX *c, const void *in, size_t len);
int SHA256_Final(unsigned char *out, SHA256_CTX *c);
unsigned char *SHA256(const unsigned char *in, size_t len, unsigned char *out);
unsigned char *SHA512(const unsigned char *in, size_t len, unsigned char *out); /* n=64 sets: not supported */
extern unsigned long dhbs_sha_blocks;
#endif

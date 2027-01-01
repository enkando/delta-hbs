#!/bin/sh
# Builds the native helpers (shared libraries for the Python module, LMS/HSS signature generator)
# and regenerates the LMS/HSS signature files. Needs gcc and OpenSSL (MSYS2 UCRT64 on Windows).
set -eu
cd "$(dirname "$0")"
X=../third_party/xmss-reference; H=../third_party/hash-sigs; mkdir -p build
case "$(uname -s)" in MINGW*|MSYS*|CYGWIN*) SO=dll; EXE=.exe; LIBP="";; Darwin) SO=dylib; EXE=""; LIBP=lib;; *) SO=so; EXE=""; LIBP=lib;; esac
PIC=$( [ "$SO" = dll ] && echo "" || echo "-fPIC" )
gcc -O3 -shared $PIC -w -I$X -o build/${LIBP}xmss_prims.$SO xmss_prims.c randombytes_det.c $X/params.c $X/hash.c $X/fips202.c \
    $X/hash_address.c $X/wots.c $X/xmss.c $X/xmss_core_fast.c $X/utils.c -lcrypto
HS="hss_common.c hss_thread_single.c hss_verify.c hss_verify_inc.c hss_zeroize.c lm_common.c lm_ots_common.c lm_ots_verify.c lm_verify.c endian.c hash.c sha256.c"
gcc -O3 -shared $PIC -w -I$H -o build/${LIBP}hss_prims.$SO hss_prims.c $(for s in $HS; do echo $H/$s; done) -lcrypto
SRC="hss.c hss_alloc.c hss_aux.c hss_common.c hss_compute.c hss_generate.c hss_keygen.c hss_param.c hss_reserve.c hss_sign.c hss_sign_inc.c hss_thread_single.c hss_verify.c hss_verify_inc.c hss_derive.c hss_zeroize.c lm_common.c lm_ots_common.c lm_ots_sign.c lm_ots_verify.c lm_verify.c endian.c hash.c sha256.c"
gcc -O3 -w -I$H -o build/hss_dump$EXE hss_dump.c $(for s in $SRC; do echo $H/$s; done) -lcrypto
cd build
./hss_dump$EXE lms_h10_w8.bin 1024 1 6 4 &
./hss_dump$EXE hss_2xh10_w8.bin 3000 2 6 4 &
./hss_dump$EXE hss_4xh5_w8.bin 3000 4 5 4 &
wait
ls -la

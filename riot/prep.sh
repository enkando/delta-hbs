#!/bin/sh
# Fills the RIOT external modules with the library sources (c/) and the verification code of the
# two reference implementations (third_party/). Run once after cloning (with submodules).
set -eu
R="$(cd "$(dirname "$0")" && pwd)"; C="$R/../c"; X="$R/../third_party/xmss-reference"; H="$R/../third_party/hash-sigs"
M="$R/modules"
mkdir -p "$M/dhbs/include/openssl"
cp "$C/dhbs_rx.c" "$C/dhbs_tx.c" "$C/sha256.c" "$M/dhbs/"
cp "$C/dhbs_rx.h" "$C/dhbs_tx.h" "$C/dhbs_prim.h" "$M/dhbs/include/"
cp "$C/shim/openssl/sha.h" "$M/dhbs/include/openssl/"
for f in params hash hash_address utils wots fips202; do cp "$X/$f.c" "$M/dhbs_xmss/"; done
cp "$X"/*.h "$M/dhbs_xmss/"
cp "$X/xmss_commons.c" "$M/dhbs_xmss/xmss_commons.inc"           # included by dhbs_xmss.c, not compiled alone
sed 's/#include "xmss_commons.c"/#include "xmss_commons.inc"/' "$C/dhbs_xmss.c" > "$M/dhbs_xmss/dhbs_xmss.c"
for f in hss_verify lm_verify lm_ots_verify lm_ots_common lm_common hash endian hss_zeroize hss_thread_single \
         hss_common hss_param hss_aux hss_alloc hss_derive; do cp "$H/$f.c" "$M/dhbs_hss/"; done
cp "$H"/*.h "$M/dhbs_hss/"; cp "$C/dhbs_hss.c" "$M/dhbs_hss/"
echo "RIOT modules ready in $M"

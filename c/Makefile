# Delta-HBS C library: libdhbs.a (receiver and sender) and its tests.
#   make            build/libdhbs.a
#   make test       checks against the Python reference (needs the test vectors, see README)
# The library links the verification code of the two reference implementations (third_party/)
# over its own SHA-256; no OpenSSL, no dynamic memory.
XMSS   ?= ../third_party/xmss-reference
HSS    ?= ../third_party/hash-sigs
CC     ?= cc
AR     ?= ar
CFLAGS ?= -O2
DHBS_MAXD  ?= 12
DHBS_MAXHP ?= 10
O := build
CF := $(CFLAGS) -Ishim -I. -DDHBS_MAXD=$(DHBS_MAXD) -DDHBS_MAXHP=$(DHBS_MAXHP) -w
XSRC := params hash hash_address utils wots fips202
HSRC := hss_verify lm_verify lm_ots_verify lm_ots_common lm_common hash endian hss_zeroize hss_thread_single \
        hss_common hss_param hss_aux hss_alloc hss_derive
OBJ := $(O)/dhbs_rx.o $(O)/dhbs_tx.o $(O)/sha256.o $(O)/dhbs_xmss.o $(O)/dhbs_hss.o \
       $(XSRC:%=$(O)/x_%.o) $(HSRC:%=$(O)/h_%.o)

all: $(O)/libdhbs.a
# shared library for the Python binding (python/dhbs.py): make shared
ifeq ($(OS),Windows_NT)
SHLIB := $(O)/dhbs.dll
else
SHLIB := $(O)/libdhbs.so
PIC := -fPIC
endif
shared: CF += $(PIC)
shared: clean-obj $(SHLIB)
$(SHLIB): $(OBJ)
	$(CC) -shared -o $@ $^
clean-obj:
	rm -f $(O)/*.o
$(O):
	mkdir -p $(O)
$(O)/libdhbs.a: $(OBJ)
	$(AR) rcs $@ $^
$(O)/dhbs_rx.o $(O)/dhbs_tx.o $(O)/sha256.o: $(O)/%.o: %.c dhbs_rx.h dhbs_tx.h dhbs_prim.h | $(O)
	$(CC) $(CF) -c $< -o $@
$(O)/dhbs_xmss.o: dhbs_xmss.c dhbs_prim.h | $(O)
	$(CC) $(CF) -I$(XMSS) -c $< -o $@
$(O)/dhbs_hss.o: dhbs_hss.c dhbs_prim.h | $(O)
	$(CC) $(CF) -I$(HSS) -c $< -o $@
$(O)/x_%.o: $(XMSS)/%.c | $(O)
	$(CC) $(CF) -I$(XMSS) -c $< -o $@
$(O)/h_%.o: $(HSS)/%.c | $(O)
	$(CC) $(CF) -I$(HSS) -c $< -o $@

# tests: the reference standard verifiers are linked in as well (DHBS_PC_REFERENCE)
$(O)/dhbs_xmss_ref.o: dhbs_xmss.c dhbs_prim.h | $(O)
	$(CC) $(CF) -DDHBS_PC_REFERENCE -I$(XMSS) -c $< -o $@
$(O)/test_rx: tests/test_rx.c $(O)/dhbs_xmss_ref.o $(filter-out $(O)/dhbs_xmss.o,$(OBJ))
	$(CC) $(CF) -o $@ $^
$(O)/test_tx: tests/test_tx.c $(O)/libdhbs.a
	$(CC) $(CF) -o $@ $^
VECTORS ?= tests/vectors
test: $(O)/test_rx $(O)/test_tx
	@set -e; for f in $(VECTORS)/rx_*.bin; do $(O)/test_rx $$f; done; for f in $(VECTORS)/tx_*.bin; do $(O)/test_tx $$f; done
clean:
	rm -rf $(O)
.PHONY: all test clean shared clean-obj

APPLICATION = dhbs_bench
BOARD ?= iotlab-m3
RIOTBASE ?= $(HOME)/RIOT
SET ?= XMSS_10
DHBS_MAXD ?= 12
DHBS_MAXHP ?= 10
EXTERNAL_MODULE_DIRS += $(CURDIR)/../../../riot/modules      # run riot/prep.sh first
USEMODULE += dhbs ztimer ztimer_usec ztimer_msec
DEVELHELP ?= 1
QUIET ?= 1
WERROR ?= 0
CFLAGS += -I$(CURDIR)
CFLAGS += -DTHREAD_STACKSIZE_MAIN=6144 -Wno-error
ifeq ($(ENERGY),1)
  CFLAGS += -DDHBS_ENERGY
endif
SRC = main.c vectors_$(SET).c
include $(RIOTBASE)/Makefile.include

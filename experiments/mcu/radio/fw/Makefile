APPLICATION = dhbs_radio
BOARD ?= iotlab-m3
RIOTBASE ?= $(HOME)/RIOT
DHBS_MAXD ?= 4
DHBS_MAXHP ?= 10
DHBS_MAXPKT ?= 10000
GNRC_PKTBUF ?= 4096
EXTERNAL_MODULE_DIRS += $(CURDIR)/../../../../riot/modules   # run riot/prep.sh first
USEMODULE += dhbs ztimer ztimer_usec ztimer_msec base64 stdin
USEMODULE += netdev_default auto_init_gnrc_netif gnrc_netif gnrc_netapi gnrc_netreg gnrc_pktbuf gnrc_neterr
DEVELHELP ?= 1
QUIET ?= 1
WERROR ?= 0
CFLAGS += -DDHBS_MAXPKT=$(DHBS_MAXPKT)
CFLAGS += -DTHREAD_STACKSIZE_MAIN=4096 -DSTDIO_UART_RX_BUFSIZE=1024 -DCONFIG_GNRC_PKTBUF_SIZE=$(GNRC_PKTBUF) -Wno-error
SRC = main.c
ifeq ($(BOARD),dwm1001)
  USEMODULE += nrfmin          # nRF52 radio, 1 Mbit/s GFSK (the BLE 1M PHY), raw frames
endif
USEMODULE += netstats_l2
include $(RIOTBASE)/Makefile.include

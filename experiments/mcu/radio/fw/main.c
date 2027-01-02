/* Delta-HBS over real radios (RIOT, GNRC link layer, no IP).
   One image, two roles chosen over the serial line by the IoT-LAB frontend:
     tx: receives a packet from the frontend (base64 lines), splits it into link-layer frames with a
         4-byte header and sends them; prints feedback frames (ACK / NACK) that arrive over the radio.
     rx: reassembles, verifies with the compact receiver, sends ACK / NACK over the radio,
         prints one result line per packet.
   Frame: type ('D' data, 'A' ack, 'N' nack) | seq | frag | count | payload.
   Feedback payload: base index (8 bytes, big endian).
   Serial commands (one per line): R tx|rx, I netif, P dBm, C channel, U 0|1 (unicast with link ACKs),
   W peer L2 address (hex), M max payload, Y duty cycle (per mille), L list interfaces, Q frequency (Hz, LoRa), K fam name|- base64(pk), F none|ack|nack k,
   D base64 chunk (tx), S seq (tx: send buffer), Z (rx: close current packet), X (rx: new session), A (address) */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "thread.h"
#include "msg.h"
#include "mutex.h"
#include "ztimer.h"
#include "base64.h"
#include "net/gnrc.h"
#include "net/gnrc/netif.h"
#include "net/gnrc/netif/hdr.h"
#include "net/gnrc/netreg.h"
#include "net/gnrc/pktbuf.h"
#include "net/gnrc/neterr.h"
#include "net/netopt.h"
#include "dhbs_rx.h"

#ifndef DHBS_MAXPKT
#define DHBS_MAXPKT 10000
#endif
#define MSG_CLOSE 0x7701
#define MSG_RESET 0x7702

static uint8_t buf[DHBS_MAXPKT];           /* tx: packet to send; rx: reassembly */
static uint8_t have[256];
static size_t blen; static int role;        /* 0 tx, 1 rx */
static gnrc_netif_t *nif; static uint16_t maxpl = 0; static int unicast;
static uint8_t peer[8]; static size_t peerlen;
static dhbs_params P; static dhbs_rx R; static int keyok;
static int fbmode, fbk = 4;                 /* 0 none, 1 ack, 2 nack */
static unsigned duty_pm = 1000;
static int counts_ok = -1;                  /* -1 unknown, 1 netif counts TX outcomes, 0 it does not */
static uint32_t bitrate = 250000;           /* for the time-on-air wait when the netif does not count */             /* duty cycle in per mille (1000 = no limit) */
static int cur_seq = -1, cur_cnt, got, seqno, last_nack = -99; static unsigned acc;
static int16_t last_rssi; static uint8_t last_lqi;
static kernel_pid_t radio_pid;
static unsigned long n_msg, n_rcv, n_frame, n_other; static uint16_t last_type;
#include "net/netstats.h"
static char radio_stack[THREAD_STACKSIZE_MAIN + 2048];
static mutex_t lock = MUTEX_INIT;

static uint32_t l2done(void) {              /* frames the link layer has finished (success or failure) */
  netstats_t ns = {0}; gnrc_netapi_get(nif->pid, NETOPT_STATS, NETSTATS_LAYER2, &ns, sizeof ns);
  return ns.tx_success + ns.tx_failed;
}

static int send_frame(const uint8_t *data, size_t len) {
  gnrc_pktsnip_t *pkt = gnrc_pktbuf_add(NULL, data, len, GNRC_NETTYPE_UNDEF);
  if (!pkt) return -1;
  gnrc_pktsnip_t *hdr = gnrc_netif_hdr_build(NULL, 0, unicast ? peer : NULL, unicast ? peerlen : 0);
  if (!hdr) { gnrc_pktbuf_release(pkt); return -1; }
  gnrc_netif_hdr_t *nh = (gnrc_netif_hdr_t *)hdr->data;
  if (!unicast) nh->flags |= GNRC_NETIF_HDR_FLAGS_BROADCAST;
  pkt = gnrc_pkt_prepend(pkt, hdr);
  gnrc_neterr_reg(pkt);
  uint32_t d0 = l2done(), t0 = ztimer_now(ZTIMER_MSEC);
  if (gnrc_netif_send(nif, pkt) < 1) { gnrc_pktbuf_release(pkt); return -1; }
  /* Completion: the netif TX counters where the driver maintains them (at86rf2xx, sx126x); otherwise the
     neterr report followed by the frame's time on air at the configured bit rate (nrfmin, at86rf215). */
  int st = -2; msg_t m; int got_err = 0;
  while (ztimer_now(ZTIMER_MSEC) - t0 < 10000) {
    if (l2done() != d0) { st = 0; counts_ok = 1; break; }
    if (!got_err && ztimer_msg_receive_timeout(ZTIMER_MSEC, &m, 1) >= 0) {
      if (m.type == GNRC_NETERR_MSG_TYPE) { got_err = 1; st = (int)m.content.value; }
      else if (m.type == GNRC_NETAPI_MSG_TYPE_RCV) gnrc_pktbuf_release(m.content.ptr);   /* not expected here */
    }
    if (got_err && counts_ok == 0) { ztimer_sleep(ZTIMER_USEC, (uint32_t)((len + 20) * 8ULL * 1000000ULL / bitrate)); break; }
    if (got_err && counts_ok < 0 && ztimer_now(ZTIMER_MSEC) - t0 > 2000) {          /* learn: no counters */
      counts_ok = 0; t0 = ztimer_now(ZTIMER_MSEC) - (uint32_t)((len + 20) * 8ULL * 1000ULL / bitrate + 1); break;   /* this wait was not time on air */
    }
    if (!got_err) continue;
    ztimer_sleep(ZTIMER_MSEC, 1);
  }
  netopt_state_t rx = NETOPT_STATE_IDLE;       /* back to receive (LoRa transceivers fall to standby after TX) */
  gnrc_netapi_set(nif->pid, NETOPT_STATE, 0, &rx, sizeof rx);
  uint32_t busy = ztimer_now(ZTIMER_MSEC) - t0;   /* >= time on air: the duty-cycle wait is conservative */
  if (duty_pm < 1000) ztimer_sleep(ZTIMER_MSEC, busy * (1000 - duty_pm) / duty_pm);
  return st;
}

#ifndef FB_GUARD_MS
#define FB_GUARD_MS 50                      /* the sender needs a moment after its last frame to return to receive */
#endif
static void feedback(char kind) {
  if (!R.valid) return;
  ztimer_sleep(ZTIMER_MSEC, FB_GUARD_MS);
  uint8_t f[12] = {(uint8_t)kind, (uint8_t)cur_seq, 0, 1};
  for (int k = 0; k < 8; k++) f[4 + k] = (uint8_t)(R.b >> (56 - 8 * k));
  int st = send_frame(f, sizeof f);
  printf("FBSENT %c b=%lu st=%d\n", kind, (unsigned long)R.b, st);
}

static void close_packet(void) {             /* rx: finish the current packet, complete or not */
  if (cur_seq < 0) return;
  seqno++;
  if (got < cur_cnt) {
    printf("RXLOST seq=%d got=%d/%d\n", cur_seq, got, cur_cnt);
  } else {
    int dec = -1; uint32_t us = 0; unsigned long idx = 0; int c = blen ? buf[0] : -1;
    size_t ml = 0; const uint8_t *m = NULL;
    /* the message travels inside the packet: u8 mlen | msg | delta-hbs packet */
    if (blen > 1 && buf[0] + 1u < blen) { ml = buf[0]; m = buf + 1; }
    const uint8_t *pk = buf + 1 + ml; size_t pl = blen - 1 - ml;
    if (keyok && m) {
      c = pk[0]; for (unsigned k = 0; k < P.ib; k++) idx = idx << 8 | pk[1 + k];
      uint32_t t0 = ztimer_now(ZTIMER_USEC); dec = dhbs_receive(&R, pk, pl, m, ml); us = ztimer_now(ZTIMER_USEC) - t0;
    }
    printf("RX seq=%d frames=%d len=%u dec=%d idx=%lu c=%d us=%lu rssi=%d lqi=%u base=%lu\n", cur_seq, cur_cnt,
           (unsigned)pl, dec, idx, c, (unsigned long)us, last_rssi, last_lqi, (unsigned long)(R.valid ? R.b : 0));
    if (dec == DHBS_ACCEPT) { acc++; if (fbmode == 1 && acc % fbk == 0) feedback('A'); }
    if (dec == DHBS_MISSING && fbmode >= 1 && seqno - last_nack > 1) { last_nack = seqno; feedback('N'); }
  }
  cur_seq = -1; got = 0; blen = 0;
}

static void on_frame(gnrc_pktsnip_t *pkt) {
  gnrc_pktsnip_t *ns = gnrc_pktsnip_search_type(pkt, GNRC_NETTYPE_NETIF);
  if (ns) { gnrc_netif_hdr_t *h = ns->data; last_rssi = h->rssi; last_lqi = h->lqi; }
  const uint8_t *d = pkt->data; size_t len = pkt->size; n_frame++;
  if (len < 4) { n_other++; return; }
  mutex_lock(&lock);
  if (role == 0 && (d[0] == 'A' || d[0] == 'N') && len >= 12) {
    unsigned long long b = 0; for (int k = 0; k < 8; k++) b = b << 8 | d[4 + k];
    printf("FB %c %lu seq=%u rssi=%d\n", d[0], (unsigned long)b, d[1], last_rssi);
  } else if (role == 1 && d[0] == 'D') {
    int seq = d[1], fr = d[2], cnt = d[3]; size_t pl = len - 4, fpl = maxpl - 4, off = (size_t)fr * fpl;
    if (seq != cur_seq) { close_packet(); cur_seq = seq; cur_cnt = cnt; got = 0; blen = 0; memset(have, 0, sizeof have); }
    if (fr < cnt && !have[fr] && pl <= fpl && off + pl <= sizeof buf) {
      memcpy(buf + off, d + 4, pl); have[fr] = 1; got++;
      if (fr == cnt - 1) blen = off + pl;
      if (got == cnt) close_packet();
    }
  }
  mutex_unlock(&lock);
}

static void *radio_thread(void *arg) {
  (void)arg; msg_t q[16], m; msg_init_queue(q, 16);
  gnrc_netreg_entry_t e = GNRC_NETREG_ENTRY_INIT_PID(GNRC_NETREG_DEMUX_CTX_ALL, thread_getpid());
  gnrc_netreg_register(GNRC_NETTYPE_UNDEF, &e);
  while (1) {
    msg_receive(&m); n_msg++; last_type = m.type;
    if (m.type == GNRC_NETAPI_MSG_TYPE_RCV) { n_rcv++; on_frame(m.content.ptr); gnrc_pktbuf_release(m.content.ptr);
#if defined(MODULE_SX126X) || defined(MODULE_SX127X)
      netopt_state_t st = NETOPT_STATE_IDLE;   /* LoRa transceivers receive in single mode: re-arm after each frame */
      gnrc_netapi_set(nif->pid, NETOPT_STATE, 0, &st, sizeof st);
#endif
    }
    else if (m.type == MSG_CLOSE) { mutex_lock(&lock); close_packet(); mutex_unlock(&lock); }
    else if (m.type == MSG_RESET) { mutex_lock(&lock); close_packet(); dhbs_rx_init(&R, &P); seqno = 0; acc = 0; last_nack = -99; mutex_unlock(&lock); }
  }
  return NULL;
}

static void set16(netopt_t o, int16_t v) { gnrc_netapi_set(nif->pid, o, 0, &v, sizeof v); }
static uint16_t pdu(gnrc_netif_t *n) {      /* max payload; drivers that do not report it (sx126x, sx127x) take 255 */
  uint16_t v = 0; gnrc_netapi_get(n->pid, NETOPT_MAX_PDU_SIZE, 0, &v, sizeof v); return v ? v : 255;
}
static void raw_proto(void) {                 /* deliver received frames as GNRC_NETTYPE_UNDEF (no 6LoWPAN) */
  gnrc_nettype_t p = GNRC_NETTYPE_UNDEF; gnrc_netapi_set(nif->pid, NETOPT_PROTO, 0, &p, sizeof p);
}

static void tx_send(int seq) {
  size_t fpl = maxpl - 4, cnt = (blen + fpl - 1) / fpl; if (cnt == 0) cnt = 1;
  if (cnt > 255) { printf("TXDONE seq=%d err=toolong\n", seq); return; }
  uint8_t f[300]; unsigned ok = 0, fail = 0; uint32_t t0 = ztimer_now(ZTIMER_MSEC);
  netstats_t s0 = {0}, s1 = {0}; gnrc_netapi_get(nif->pid, NETOPT_STATS, NETSTATS_LAYER2, &s0, sizeof s0);
  for (size_t k = 0; k < cnt; k++) {
    size_t off = k * fpl, pl = blen - off < fpl ? blen - off : fpl;
    f[0] = 'D'; f[1] = (uint8_t)seq; f[2] = (uint8_t)k; f[3] = (uint8_t)cnt; memcpy(f + 4, buf + off, pl);
    send_frame(f, pl + 4);
  }
  gnrc_netapi_get(nif->pid, NETOPT_STATS, NETSTATS_LAYER2, &s1, sizeof s1);   /* link-layer outcome from the netif counters */
  ok = s1.tx_success - s0.tx_success; fail = s1.tx_failed - s0.tx_failed;
  printf("TXDONE seq=%d frames=%u bytes=%u linkok=%u linkfail=%u ms=%lu\n", seq, (unsigned)cnt, (unsigned)blen, ok, fail,
         (unsigned long)(ztimer_now(ZTIMER_MSEC) - t0));
  blen = 0;
}

int main(void) {
  static msg_t mq[8]; msg_init_queue(mq, 8);
  nif = gnrc_netif_iter(NULL);
  radio_pid = thread_create(radio_stack, sizeof radio_stack, THREAD_PRIORITY_MAIN - 1, 0, radio_thread, NULL, "dhbs");
  raw_proto();
  uint16_t mp = pdu(nif); maxpl = mp > 256 ? 256 : mp;
  printf("DHBSRADIO ready board=%s maxpdu=%u maxpkt=%u\n", RIOT_BOARD, mp, (unsigned)DHBS_MAXPKT);
  static char line[640];
  while (fgets(line, sizeof line, stdin)) {
    char *s = line; size_t L = strlen(s); while (L && (s[L - 1] == '\n' || s[L - 1] == '\r')) s[--L] = 0;
    if (!L) continue;
    char c = s[0]; char *a = L > 2 ? s + 2 : s + L;
    if (c == 'R') { role = !strcmp(a, "rx"); netopt_state_t rx = NETOPT_STATE_IDLE; gnrc_netapi_set(nif->pid, NETOPT_STATE, 0, &rx, sizeof rx);
                    printf("OK role=%d\n", role); }
    else if (c == 'I') { int k = atoi(a); gnrc_netif_t *n = NULL; for (int j = 0; j <= k; j++) n = gnrc_netif_iter(n);
                         if (n) { nif = n; raw_proto(); mp = pdu(nif); maxpl = mp > 256 ? 256 : mp; }
                         printf("OK netif=%d maxpdu=%u\n", n ? n->pid : -1, mp); }
    else if (c == 'P') { set16(NETOPT_TX_POWER, (int16_t)atoi(a)); printf("OK power=%d\n", atoi(a)); }
    else if (c == 'C') { uint16_t ch = (uint16_t)atoi(a); int r = gnrc_netapi_set(nif->pid, NETOPT_CHANNEL, 0, &ch, sizeof ch); printf("OK channel=%u r=%d\n", ch, r); }
    else if (c == 'U') { unicast = atoi(a); printf("OK unicast=%d\n", unicast); }
    else if (c == 'Q') { uint32_t hz = (uint32_t)strtoul(a, NULL, 10); int r = gnrc_netapi_set(nif->pid, NETOPT_CHANNEL_FREQUENCY, 0, &hz, sizeof hz);
                         printf("OK freq=%lu r=%d\n", (unsigned long)hz, r); }
    else if (c == 'G') { static netstats_t nsv; netstats_t *ns = &nsv; int r = gnrc_netapi_get(nif->pid, NETOPT_STATS, NETSTATS_LAYER2, &nsv, sizeof nsv);
                         printf("OK msgs=%lu rcv=%lu frames=%lu short=%lu lasttype=0x%x cur=%d got=%d/%d stats=%d rx=%lu txok=%lu txfail=%lu txuni=%lu txmc=%lu\n",
                                n_msg, n_rcv, n_frame, n_other, last_type, cur_seq, got, cur_cnt, r,
                                (unsigned long)(ns ? ns->rx_count : 0), (unsigned long)(ns ? ns->tx_success : 0), (unsigned long)(ns ? ns->tx_failed : 0),
                                (unsigned long)(ns ? ns->tx_unicast_count : 0), (unsigned long)(ns ? ns->tx_mcast_count : 0)); }
    else if (c == 'T') { netopt_state_t stv = NETOPT_STATE_IDLE; int r = gnrc_netapi_set(nif->pid, NETOPT_STATE, 0, &stv, sizeof stv);
                         netopt_state_t g = 0; int r2 = gnrc_netapi_get(nif->pid, NETOPT_STATE, 0, &g, sizeof g); printf("OK state_set=%d state=%d r=%d\n", r, (int)g, r2); }
    else if (c == 'V') { netopt_enable_t en = atoi(a) ? NETOPT_ENABLE : NETOPT_DISABLE; int r = gnrc_netapi_set(nif->pid, NETOPT_PROMISCUOUSMODE, 0, &en, sizeof en);
                         printf("OK promisc=%d r=%d\n", atoi(a), r); }
    else if (c == 'B') { bitrate = (uint32_t)strtoul(a, NULL, 10); if (!bitrate) bitrate = 250000; printf("OK bitrate=%lu\n", (unsigned long)bitrate); }
    else if (c == 'Y') { int v = atoi(a); duty_pm = (v >= 1 && v <= 1000) ? (unsigned)v : 1000; printf("OK duty=%u\n", duty_pm); }
    else if (c == 'L') { gnrc_netif_t *n = NULL; int j = 0;
                         while ((n = gnrc_netif_iter(n))) { uint16_t p2 = 0, ch = 0; gnrc_netapi_get(n->pid, NETOPT_MAX_PDU_SIZE, 0, &p2, sizeof p2);
                           gnrc_netapi_get(n->pid, NETOPT_CHANNEL, 0, &ch, sizeof ch); printf("NETIF %d pid=%d maxpdu=%u channel=%u\n", j++, n->pid, p2, ch); }
                         printf("OK netifs=%d\n", j); }
    else if (c == 'M') { int v = atoi(a); if (v > 8 && v <= 256 && v <= (int)mp) maxpl = v; printf("OK maxpl=%u\n", maxpl); }
    else if (c == 'W') { peerlen = gnrc_netif_addr_from_str(a, peer); printf("OK peerlen=%u\n", (unsigned)peerlen); }
    else if (c == 'A') { uint8_t ad[8]; int n = gnrc_netapi_get(nif->pid, NETOPT_ADDRESS, 0, ad, sizeof ad); char out[32];
                         printf("ADDR %s\n", n > 0 ? gnrc_netif_addr_to_str(ad, n, out) : "?"); }
    else if (c == 'F') { char md[8] = {0}; int k = 4; sscanf(a, "%7s %d", md, &k); fbmode = !strcmp(md, "ack") ? 1 : !strcmp(md, "nack") ? 2 : 0;
                         fbk = k > 0 ? k : 1; printf("OK fb=%d k=%d\n", fbmode, fbk); }
    else if (c == 'K') { int fam = atoi(a); char name[40] = {0}; char *sp = strchr(a, ' '); if (!sp) { puts("ERR"); continue; }
                         char *sp2 = strchr(sp + 1, ' '); if (!sp2) { puts("ERR"); continue; }
                         size_t nl = sp2 - sp - 1; if (nl >= sizeof name) nl = sizeof name - 1; memcpy(name, sp + 1, nl);
                         uint8_t pk[80]; size_t pl = sizeof pk; int r = base64_decode(sp2 + 1, strlen(sp2 + 1), pk, &pl);
                         int e = r ? -9 : fam == 0 ? dhbs_init_xmss(&P, name, pk) : dhbs_init_hss(&P, pk, pl);
                         mutex_lock(&lock); dhbs_rx_init(&R, &P); keyok = e == 0; seqno = 0; acc = 0; last_nack = -99; mutex_unlock(&lock);
                         printf("OK key=%d state=%u\n", e, (unsigned)dhbs_state_bytes(&P)); }
    else if (c == 'D') { size_t room = sizeof buf - blen; int r = base64_decode(a, strlen(a), buf + blen, &room);
                         if (r == 0) blen += room; printf("OK %u\n", (unsigned)blen); }
    else if (c == 'S') { tx_send(atoi(a)); }
    else if (c == 'Z') { msg_t m = {.type = MSG_CLOSE}; msg_send(&m, radio_pid); }
    else if (c == 'X') { msg_t m = {.type = MSG_RESET}; msg_send(&m, radio_pid); printf("OK reset\n"); }
    else printf("ERR %c\n", c);
  }
  return 0;
}

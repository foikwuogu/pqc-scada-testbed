/*
 * linksim - discrete-event model of a secured SCADA poll over a slow, lossy link.
 *
 * Input
 *   argv[1] scenarios file: one scenario per line
 *           <id> <dir>:<bytes>:<cpu_us> <dir>:<bytes>:<cpu_us> ...
 *           dir 0 = SCADA master (TLS client) -> outstation (TLS server), 1 = reverse.
 *           Flights are in protocol order; each starts only after the previous one has
 *           been fully received and the sender has spent <cpu_us> preparing it.
 *   argv[2] link profiles CSV: name,fwd_bps,rev_bps,owd_ms,mss,l2_bytes,half_duplex[,label]
 *           fwd = master -> outstation, rev = outstation -> master.
 *   argv[3] loss rates, comma separated (per-packet, both directions, data and ACKs)
 *   argv[4] Monte Carlo runs per lossy cell
 *   argv[5] CPU scale factor applied to every cpu_us (1 = as measured)
 *
 * Output (stdout, CSV), one row per scenario x profile x loss:
 *   scenario,profile,loss,runs,median_ms,p95_ms,mean_ms,fail10,fail30,mean_wire_bytes,
 *   mean_retx,first_ms,p25_ms,p75_ms,median_lo_ms,median_hi_ms,fail30_lo,fail30_hi
 *   first_ms is the time of a loss-free run; fail10 / fail30 are the shares of runs not
 *   finished within 10 s / 30 s. median_lo/hi: distribution-free 95% confidence interval
 *   for the median from order statistics (ranks n/2 -/+ 1.96 sqrt(n)/2); fail30_lo/hi:
 *   Wilson 95% score interval for the 30 s failure probability.
 *
 * TCP model (deliberately simple, documented in docs/LIMITATIONS.md):
 *   - SYN / SYN-ACK exchange; SYN retransmitted at 1, 2, 4, ... s (6 tries), SYN-ACK
 *     retransmitted by the server at 1, 2, 4, ... s; the third ACK rides on the first flight.
 *   - Per direction: initial window 10 segments, slow start, congestion avoidance,
 *     cumulative ACK for every segment, RTO per RFC 6298 (initial 1 s, min 200 ms, max 60 s,
 *     exponential backoff, Linux-style 200 ms floor on the variance term), TCP timestamps
 *     (an RTT sample on every ACK, as Linux does) and Eifel spurious-timeout detection
 *     (RFC 3522: a timeout is undone if the next ACK echoes a pre-timeout timestamp);
 *     otherwise go-back-N from the first unacknowledged segment after a timeout. No SACK, fast retransmit, delayed ACK or Nagle.
 *   - Half-duplex profiles share one transmitter between directions (data and ACKs contend).
 *   - Each packet costs (payload + 52 B TCP/IPv4 with timestamps + l2_bytes) on the wire and
 *     is lost independently with probability p after using the link.
 *   - A run is capped at 120 s.
 *
 * Sensitivity options (environment; all off by default, so default output is unchanged):
 *   LS_SACK=1        SACK-based loss recovery: fast retransmit on the third duplicate ACK,
 *                    holes repaired one per ACK (RFC 6675, simplified), and after a timeout
 *                    only un-SACKed segments are resent (instead of go-back-N).
 *   LS_GE_BURST=B    bursty loss: simple Gilbert chain per direction with the same mean loss
 *                    and a mean burst of B packets (B > 1).
 *   LS_AIRLOSS=0     a lost packet uses no airtime (as with netem); default 1 = it does.
 *   LS_PKT_OVH_MS=T  extra channel time per packet (radio keying / turnaround).
 *   LS_IW=N          initial window (default 10);  LS_RTOMIN=ms (default 200).
 *   LS_DUMP=1        print one row per run (scenario,profile,loss,run,t_ms; t_ms = -1 if
 *                    the run passed the 120 s cap) instead of the summary.
 * MIT licence.
 */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#include <stdint.h>

#define MAXF 16
#define MAXSEG 512
#define TCPIP 52.0
#define CAP_MS 120000.0

typedef struct { int dir; double bytes, cpu_us; } flight_t;
typedef struct { char id[160]; int nf; flight_t f[MAXF]; } scen_t;
typedef struct { char name[64]; double bps[2], owd_ms, l2; int mss, half; } prof_t;

/* xoshiro128+ style generator, seeded per (profile, loss, run): common random numbers. */
static uint64_t rs[2];
static uint64_t rnext(void) { uint64_t s1 = rs[0], s0 = rs[1]; rs[0] = s0; s1 ^= s1 << 23; rs[1] = s1 ^ s0 ^ (s1 >> 17) ^ (s0 >> 26); return rs[1] + s0; }
static double runif(void) { return (rnext() >> 11) * (1.0 / 9007199254740992.0); }
static void rseed(uint64_t a) { uint64_t z = a + 0x9E3779B97F4A7C15ULL; for (int i = 0; i < 2; i++) { z += 0x9E3779B97F4A7C15ULL; uint64_t x = z; x = (x ^ (x >> 30)) * 0xBF58476D1CE4E5B9ULL; x = (x ^ (x >> 27)) * 0x94D049BB133111EBULL; rs[i] = x ^ (x >> 31); } }

/* ---- per-run state ---- */
static double P;                       /* loss probability */
static int o_sack, o_air = 1, o_iw = 10; static double o_burst, o_ovh, o_rtomin = 200;
static int ge_bad[2];
static int lost_draw(int dir) {
    if (o_burst > 1 && P > 0) {            /* simple Gilbert: lose every packet in the bad state */
        double r = 1.0 / o_burst, pg = r * P / (1 - P);
        if (ge_bad[dir]) { if (runif() < r) ge_bad[dir] = 0; } else if (runif() < pg) ge_bad[dir] = 1;
        return ge_bad[dir];
    }
    return runif() < P;
}
static double link_free[2];            /* time each direction's transmitter is next idle (ms) */
static double wire_bytes; static int retx_count;
typedef struct { double cwnd, ssthresh, srtt, rttvar, rto; int have_rtt; } tcp_t;
static tcp_t tcp[2];

static double tx(int dir, double now, double bytes, const prof_t *pr, int *lost) {
    int ch = pr->half ? 0 : dir;       /* half duplex: one shared channel for both directions */
    double start = now > link_free[ch] ? now : link_free[ch];
    double done = start + o_ovh + (bytes + TCPIP + pr->l2) * 8.0 / pr->bps[dir] * 1000.0;
    *lost = lost_draw(dir);
    if (*lost && !o_air) done = start;    /* netem-like: the lost packet never used the channel */
    link_free[ch] = done; wire_bytes += bytes + TCPIP + pr->l2;
    return done + pr->owd_ms;          /* arrival time if not lost */
}
static void rtt_sample(tcp_t *t, double r) {
    if (!t->have_rtt) { t->srtt = r; t->rttvar = r / 2; t->have_rtt = 1; }
    else { t->rttvar = 0.75 * t->rttvar + 0.25 * fabs(t->srtt - r); t->srtt = 0.875 * t->srtt + 0.125 * r; }
    /* Linux-style: RTO = SRTT + max(4 RTTVAR, 200 ms), bounded to [200 ms, 60 s]. */
    t->rto = t->srtt + fmax(200.0, 4 * t->rttvar); if (t->rto < o_rtomin) t->rto = o_rtomin; if (t->rto > 60000) t->rto = 60000;
}

/* ---- tiny event heap ---- */
typedef struct { double t; int type, seg, ack; double ts; } ev_t;   /* type 0 data@rcv, 1 ack@snd, 2 rto; ts = timestamp echo */
static ev_t heap[8192]; static int hn;
static void push(ev_t e) { if (hn >= 8192) return; int i = hn++; heap[i] = e; while (i && heap[(i - 1) / 2].t > heap[i].t) { ev_t x = heap[i]; heap[i] = heap[(i - 1) / 2]; heap[(i - 1) / 2] = x; i = (i - 1) / 2; } }
static ev_t pop(void) { ev_t r = heap[0]; heap[0] = heap[--hn]; int i = 0; for (;;) { int l = 2 * i + 1, m = i; if (l < hn && heap[l].t < heap[m].t) m = l; if (l + 1 < hn && heap[l + 1].t < heap[m].t) m = l + 1; if (m == i) break; ev_t x = heap[i]; heap[i] = heap[m]; heap[m] = x; i = m; } return r; }

/* One flight of `bytes` from `dir` starting at `t0`. Returns the time the receiver holds it all. */
static double flight(int dir, double t0, double bytes, const prof_t *pr) {
    int mss = pr->mss, n = (int)ceil(bytes / mss); if (n < 1) n = 1; if (n > MAXSEG) n = MAXSEG;
    double segsz[MAXSEG]; for (int i = 0; i < n; i++) segsz[i] = (i < n - 1) ? mss : bytes - (double)mss * (n - 1);
    static double sent_at[MAXSEG]; static int got[MAXSEG], sacked[MAXSEG], rtx_rec[MAXSEG];
    for (int i = 0; i < n; i++) { sent_at[i] = -1; got[i] = 0; sacked[i] = 0; rtx_rec[i] = 0; }
    int dupacks = 0, in_rec = 0, recover = 0, hi_sack = -1;
    tcp_t *t = &tcp[dir]; int rdir = 1 - dir;
    int una = 0, nxt = 0, cum = 0, timer_gen = 0, high = 0, frto = 0; double backoff = 1, save_cwnd = 0, save_ss = 0, rto_at = 0;
    hn = 0;
    double now = t0;
    #define SEND_MORE() while (o_sack && nxt < n && sacked[nxt]) nxt++; \
        while (nxt < n && nxt - una < (int)t->cwnd) { int lost; \
        if (sent_at[nxt] >= 0) { retx_count++; } sent_at[nxt] = now; \
        double arr = tx(dir, now, segsz[nxt], pr, &lost); if (!lost) push((ev_t){arr, 0, nxt, 0, now}); nxt++; \
        while (o_sack && nxt < n && sacked[nxt]) { nxt++; } if (nxt > high) high = nxt; }
    #define RTX_ONE(i) do { int lost_; retx_count++; sent_at[i] = now; rtx_rec[i] = 1; \
        double arr_ = tx(dir, now, segsz[i], pr, &lost_); if (!lost_) push((ev_t){arr_, 0, i, 0, now}); } while (0)
    SEND_MORE();
    push((ev_t){now + t->rto * backoff, 2, 0, ++timer_gen, 0});
    while (hn) {
        ev_t e = pop(); now = e.t;
        if (now - t0 > CAP_MS) return INFINITY;
        if (e.type == 0) {                         /* data segment reaches receiver */
            got[e.seg] = 1; while (cum < n && got[cum]) cum++;
            if (cum == n) return now;              /* the flight is complete at the receiver */
            int lost; double arr = tx(rdir, now, 0, pr, &lost);
            if (!lost) push((ev_t){arr, 1, e.seg, cum, e.ts});   /* ACK echoes the segment's timestamp */
        } else if (e.type == 1) {                  /* cumulative ACK reaches sender */
            if (o_sack) { sacked[e.seg] = 1; if (e.seg > hi_sack) hi_sack = e.seg; }
            if (o_sack && e.ack <= una && una < n) {  /* duplicate ACK carrying a SACK block */
                dupacks++;
                if (!in_rec && dupacks >= 3) {     /* fast retransmit, enter recovery */
                    in_rec = 1; recover = high; t->ssthresh = fmax(t->cwnd / 2, 2); t->cwnd = t->ssthresh;
                    RTX_ONE(una);
                    push((ev_t){now + t->rto * backoff, 2, 0, ++timer_gen, 0});
                } else if (in_rec) {               /* repair the next hole below the highest SACK */
                    for (int i = una; i < hi_sack; i++) if (!sacked[i] && !rtx_rec[i]) { RTX_ONE(i); break; }
                }
                continue;
            }
            if (e.ack > una) {
                dupacks = 0;
                if (o_sack) { for (int i = una; i < e.ack; i++) sacked[i] = 1;
                    if (in_rec && e.ack >= recover) { in_rec = 0; for (int i = 0; i < n; i++) rtx_rec[i] = 0; }
                    else if (in_rec) { for (int i = e.ack; i < hi_sack; i++) if (!sacked[i] && !rtx_rec[i]) { RTX_ONE(i); break; } } }
                int newly = e.ack - una;
                if (frto) {                        /* Eifel detection (RFC 3522) via timestamps */
                    frto = 0;
                    if (e.ts < rto_at) {            /* ACK was for the original transmission: spurious */
                        t->cwnd = save_cwnd; t->ssthresh = save_ss; if (nxt < high) nxt = high;
                    }
                }
                rtt_sample(t, now - e.ts);         /* timestamps give an RTT sample on every ACK */
                una = e.ack; if (nxt < una) nxt = una; backoff = 1;
                for (int k = 0; k < newly; k++) t->cwnd += (t->cwnd < t->ssthresh) ? 1.0 : 1.0 / t->cwnd;
                SEND_MORE();
                push((ev_t){now + t->rto * backoff, 2, 0, ++timer_gen, 0});
            }
        } else if (e.type == 2 && e.ack == timer_gen) { /* retransmission timeout */
            if (una >= n) continue;
            if (!frto) { save_cwnd = t->cwnd; save_ss = t->ssthresh; }
            t->ssthresh = fmax(t->cwnd / 2, 2); t->cwnd = 1; backoff *= 2; if (t->rto * backoff > 60000) backoff = 60000 / t->rto;
            frto = 1; rto_at = now;
            if (o_sack) { in_rec = 0; dupacks = 0; for (int i = 0; i < n; i++) rtx_rec[i] = 0; }
            nxt = una; SEND_MORE();
            push((ev_t){now + t->rto * backoff, 2, 0, ++timer_gen, 0});
        }
    }
    return INFINITY;
}

/* TCP three-way handshake; returns the time the client can send its first flight. */
static double syn_exchange(const prof_t *pr, double *rtt) {
    double syn_t[8] = {0, 1000, 3000, 7000, 15000, 31000, 63000, 127000};
    double best = INFINITY; double first_srv = INFINITY;
    for (int k = 0; k < 7; k++) {
        if (syn_t[k] >= best) break;
        int lost; double a = tx(0, syn_t[k], 0, pr, &lost);
        if (lost) continue;
        if (a < first_srv) first_srv = a;
        /* server answers this SYN; it also retransmits SYN-ACK on its own timer */
        double s = a;
        for (int j = 0; j < 6 && s < best; j++) {
            int l2; double b = tx(1, s, 0, pr, &l2);
            if (!l2 && b < best) { best = b; *rtt = (j == 0 && k == 0) ? b : -1; }
            s += 1000.0 * (1 << j);
        }
    }
    (void)first_srv;
    return best;
}

static int cmpd(const void *a, const void *b) { double x = *(const double *)a, y = *(const double *)b; return (x > y) - (x < y); }

static double run_once(const scen_t *sc, const prof_t *pr, double cpu_scale) {
    link_free[0] = link_free[1] = 0; wire_bytes = 0; retx_count = 0;
    for (int d = 0; d < 2; d++) { tcp[d] = (tcp_t){o_iw, 1e9, 0, 0, 1000, 0}; ge_bad[d] = 0; }
    double rtt = -1, now = syn_exchange(pr, &rtt);
    if (!isfinite(now) || now > CAP_MS) return INFINITY;
    if (rtt > 0) { rtt_sample(&tcp[0], rtt); rtt_sample(&tcp[1], rtt); }
    for (int i = 0; i < sc->nf; i++) {
        now += sc->f[i].cpu_us * cpu_scale / 1000.0;
        now = flight(sc->f[i].dir, now, sc->f[i].bytes, pr);
        if (!isfinite(now) || now > CAP_MS) return INFINITY;
    }
    return now;
}

int main(int argc, char **argv) {
    if (argc < 6) { fprintf(stderr, "usage: linksim scenarios.txt profiles.csv losses runs cpu_scale\n"); return 2; }
    static scen_t sc[4096]; int ns = 0; char line[8192];
    FILE *f = fopen(argv[1], "r"); if (!f) { perror("scenarios"); return 1; }
    while (fgets(line, sizeof line, f) && ns < 4096) {
        char *tok = strtok(line, " \t\n"); if (!tok || tok[0] == '#') continue;
        snprintf(sc[ns].id, sizeof sc[ns].id, "%s", tok); sc[ns].nf = 0;
        while ((tok = strtok(NULL, " \t\n")) && sc[ns].nf < MAXF) {
            flight_t *fl = &sc[ns].f[sc[ns].nf++]; sscanf(tok, "%d:%lf:%lf", &fl->dir, &fl->bytes, &fl->cpu_us);
        }
        ns++;
    }
    fclose(f);
    prof_t pr[32]; int np = 0;
    f = fopen(argv[2], "r"); if (!f) { perror("profiles"); return 1; }
    while (fgets(line, sizeof line, f) && np < 32) {
        if (line[0] == '#' || !strncmp(line, "name", 4)) continue;
        prof_t *p = &pr[np];
        if (sscanf(line, "%63[^,],%lf,%lf,%lf,%d,%lf,%d", p->name, &p->bps[0], &p->bps[1], &p->owd_ms, &p->mss, &p->l2, &p->half) == 7) np++;
    }
    fclose(f);
    if (getenv("LSDEBUG")) for (int i = 0; i < np; i++) fprintf(stderr, "%s half=%d mss=%d\n", pr[i].name, pr[i].half, pr[i].mss);
    double losses[16]; int nl = 0; char *ls = strdup(argv[3]); if (!ls) { perror("strdup"); return 1; }
    for (char *t = strtok(ls, ","); t && nl < 16; t = strtok(NULL, ",")) losses[nl++] = atof(t);
    int runs = atoi(argv[4]); double cpu_scale = atof(argv[5]);
    #define ENVD(n, v) do { const char *e_ = getenv(n); if (e_ && *e_) v = atof(e_); } while (0)
    { double x = 0; ENVD("LS_SACK", x); o_sack = x > 0; x = 1; ENVD("LS_AIRLOSS", x); o_air = x > 0;
      x = 10; ENVD("LS_IW", x); o_iw = (int)x; ENVD("LS_GE_BURST", o_burst); ENVD("LS_PKT_OVH_MS", o_ovh); ENVD("LS_RTOMIN", o_rtomin); }
    int dump = getenv("LS_DUMP") != NULL;
    if (runs < 1 || runs > 10000000 || !(cpu_scale > 0) || nl < 1 || np < 1 || ns < 1) {
        fprintf(stderr, "linksim: need runs >= 1, cpu_scale > 0, and at least one loss rate, profile and scenario\n"); return 2;
    }
    for (int i = 0; i < np; i++) if (!(pr[i].bps[0] > 0 && pr[i].bps[1] > 0) || pr[i].mss < 1) { fprintf(stderr, "linksim: bad profile %s\n", pr[i].name); return 2; }
    for (int i = 0; i < nl; i++) if (losses[i] < 0 || losses[i] >= 1) { fprintf(stderr, "linksim: loss must be in [0, 1)\n"); return 2; }
    double *times = malloc(sizeof(double) * (size_t)runs); if (!times) { perror("malloc"); return 1; }
    if (dump) printf("scenario,profile,loss,run,t_ms\n");
    else printf("scenario,profile,loss,runs,median_ms,p95_ms,mean_ms,fail10,fail30,mean_wire_bytes,mean_retx,first_ms,p25_ms,p75_ms,median_lo_ms,median_hi_ms,fail30_lo,fail30_hi\n");
    for (int s = 0; s < ns; s++) for (int p = 0; p < np; p++) {
        P = 0; rseed(1); double first = run_once(&sc[s], &pr[p], cpu_scale);
        for (int l = 0; l < nl; l++) {
            P = losses[l]; int R = P > 0 ? runs : 1; double wsum = 0, rsum = 0, tsum = 0; int f10 = 0, f30 = 0, fin = 0;
            for (int r = 0; r < R; r++) {
                rseed(((uint64_t)p << 40) ^ ((uint64_t)l << 32) ^ (uint64_t)r);
                double t = run_once(&sc[s], &pr[p], cpu_scale);
                times[r] = t; wsum += wire_bytes; rsum += retx_count;
                if (dump) printf("%s,%s,%.4f,%d,%.1f\n", sc[s].id, pr[p].name, P, r, isfinite(t) ? t : -1.0);
                if (!(t <= 10000)) f10++;
                if (!(t <= 30000)) f30++; else { tsum += t; fin++; }
            }
            qsort(times, R, sizeof(double), cmpd);
            double med = times[R / 2], p95 = times[(int)floor(0.95 * (R - 1))];
            double q25 = times[(int)floor(0.25 * (R - 1))], q75 = times[(int)floor(0.75 * (R - 1))];
            int jl = (int)floor(R / 2.0 - 1.96 * sqrt((double)R) / 2.0), ju = (int)ceil(R / 2.0 + 1.96 * sqrt((double)R) / 2.0);
            if (jl < 0) jl = 0;
            if (ju > R - 1) ju = R - 1;
            double mlo = times[jl], mhi = times[ju];
            double ph = (double)f30 / R, z = 1.96, den = 1 + z * z / R, cen = (ph + z * z / (2.0 * R)) / den,
                   hw = z * sqrt(ph * (1 - ph) / R + z * z / (4.0 * R * R)) / den;
            double wlo = R > 1 ? fmax(0, cen - hw) : ph, whi = R > 1 ? fmin(1, cen + hw) : ph;
            #define FIN(x) (isfinite(x) ? (x) : -1)
            if (!dump) printf("%s,%s,%.4f,%d,%.1f,%.1f,%.1f,%.4f,%.4f,%.0f,%.3f,%.1f,%.1f,%.1f,%.1f,%.1f,%.4f,%.4f\n", sc[s].id, pr[p].name, P, R,
                   FIN(med), FIN(p95), fin ? tsum / fin : -1,
                   (double)f10 / R, (double)f30 / R, wsum / R, rsum / R, first, FIN(q25), FIN(q75), FIN(mlo), FIN(mhi), wlo, whi);
        }
    }
    return 0;
}

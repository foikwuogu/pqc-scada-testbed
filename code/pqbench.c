/*
 * pqbench - post-quantum TLS 1.3 handshake benchmark for SCADA links.
 *
 * Modes
 *   pqbench certs  --dir DIR --sig SIG
 *       Build a two-level PKI for one signature algorithm: root CA, intermediate CA,
 *       server (outstation/RTU) leaf and client (SCADA master) leaf.
 *   pqbench mem    --dir DIR --sig SIG --group G [--iters N] [--mtls 0|1] [--tickets N]
 *                  [--ticket-mode stateless|stateful]
 *       Run full and resumed handshakes in one process over memory BIOs. Records the
 *       exact bytes of every handshake flight, CPU time per side, peak OpenSSL heap per
 *       side, and TLS record sizes for Modbus/TCP and DNP3 frames. One JSON line per run.
 *   pqbench server --dir DIR --sig SIG --group G --port P [--app modbus|dnp3] [--mtls 0|1]
 *   pqbench client --dir DIR --sig SIG --group G --host H --port P [--iters N]
 *                  [--app modbus|dnp3] [--mtls 0|1] [--resume 0|1] [--timeout-ms T]
 *       Real TCP, for Phase B runs over tc netem. The client reports the wall time from
 *       connect() to the first secured poll response, and success or failure, per run.
 *
 * SIG   : rsa2048 | ecdsa-p256 | mldsa44 | mldsa65 | mldsa87
 * GROUP : any TLS group OpenSSL accepts, e.g. x25519, secp256r1, X25519MLKEM768,
 *         SecP256r1MLKEM768, MLKEM512, MLKEM768, MLKEM1024
 *
 * Requires OpenSSL >= 3.5 (native ML-KEM and ML-DSA). MIT licence.
 */
#define _GNU_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include <errno.h>
#include <unistd.h>
#include <fcntl.h>
#include <signal.h>
#include <sys/stat.h>
#include <sys/socket.h>
#include <sys/time.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>
#include <netdb.h>
#include <openssl/ssl.h>
#include <openssl/err.h>
#include <openssl/x509v3.h>
#include <openssl/evp.h>
#include <openssl/pem.h>
#include <openssl/rand.h>
#include <openssl/crypto.h>

/* ---------- counting allocator: peak OpenSSL heap per side ---------- */
typedef struct { size_t n; size_t role; } hdr_t;     /* 16 bytes keeps alignment */
static int g_role = 0;                                /* 0 other, 1 client, 2 server */
static size_t g_live[3], g_peak[3];
static void *cm(size_t n, const char *f, int l) {
    (void)f; (void)l;
    hdr_t *h = malloc(sizeof(hdr_t) + n); if (!h) return NULL;
    h->n = n; h->role = (size_t)g_role; g_live[g_role] += n;
    if (g_live[g_role] > g_peak[g_role]) g_peak[g_role] = g_live[g_role];
    return h + 1;
}
static void cf(void *p, const char *f, int l) {
    (void)f; (void)l; if (!p) return;
    hdr_t *h = ((hdr_t *)p) - 1; g_live[h->role] -= h->n; free(h);
}
static void *cr(void *p, size_t n, const char *f, int l) {
    if (!p) return cm(n, f, l);
    if (!n) { cf(p, f, l); return NULL; }
    hdr_t *h = ((hdr_t *)p) - 1; size_t old = h->n, r = h->role;
    hdr_t *nh = realloc(h, sizeof(hdr_t) + n); if (!nh) return NULL;
    g_live[r] = g_live[r] - old + n; if (g_live[r] > g_peak[r]) g_peak[r] = g_live[r];
    nh->n = n; return nh + 1;
}

static double cpu_us(void) {
    struct timespec t; clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &t);
    return t.tv_sec * 1e6 + t.tv_nsec / 1e3;
}
static double wall_us(void) {
    struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1e6 + t.tv_nsec / 1e3;
}
static void die(const char *m) { fprintf(stderr, "pqbench: %s\n", m); ERR_print_errors_fp(stderr); exit(1); }

/* ---------- argument helpers ---------- */
static int g_argc; static char **g_argv;
static const char *arg(const char *k, const char *def) {
    for (int i = 2; i < g_argc - 1; i++) if (!strcmp(g_argv[i], k)) return g_argv[i + 1];
    return def;
}

/* ---------- PKI ---------- */
static EVP_PKEY *keygen(const char *sig) {
    EVP_PKEY *k = NULL;
    if (!strcmp(sig, "ecdsa-p256")) k = EVP_PKEY_Q_keygen(NULL, NULL, "EC", "P-256");
    else if (!strcmp(sig, "rsa2048")) k = EVP_PKEY_Q_keygen(NULL, NULL, "RSA", (size_t)2048);
    else if (!strcmp(sig, "mldsa44")) k = EVP_PKEY_Q_keygen(NULL, NULL, "ML-DSA-44");
    else if (!strcmp(sig, "mldsa65")) k = EVP_PKEY_Q_keygen(NULL, NULL, "ML-DSA-65");
    else if (!strcmp(sig, "mldsa87")) k = EVP_PKEY_Q_keygen(NULL, NULL, "ML-DSA-87");
    if (!k) die("key generation failed (unknown --sig?)");
    return k;
}
static const EVP_MD *md_for(EVP_PKEY *k) {
    return (EVP_PKEY_is_a(k, "EC") || EVP_PKEY_is_a(k, "RSA")) ? EVP_sha256() : NULL;
}
static void add_ext(X509 *x, X509 *iss, int nid, const char *v) {
    X509V3_CTX c; X509V3_set_ctx_nodb(&c); X509V3_set_ctx(&c, iss, x, NULL, NULL, 0);
    X509_EXTENSION *e = X509V3_EXT_conf_nid(NULL, &c, nid, v);
    if (!e) { die("extension"); } X509_add_ext(x, e, -1); X509_EXTENSION_free(e);
}
static X509 *mkcert(EVP_PKEY *key, EVP_PKEY *ikey, X509 *issuer, const char *cn,
                    int kind /*0 root 1 intermediate 2 server leaf 3 client leaf*/, long serial) {
    X509 *x = X509_new();
    X509_set_version(x, 2);
    ASN1_INTEGER_set(X509_get_serialNumber(x), serial);
    X509_gmtime_adj(X509_getm_notBefore(x), 0);
    X509_gmtime_adj(X509_getm_notAfter(x), (long)60 * 60 * 24 * 365 * (kind < 2 ? 20 : 2));
    X509_NAME *n = X509_get_subject_name(x);
    X509_NAME_add_entry_by_txt(n, "O", MBSTRING_ASC, (const unsigned char *)"PQC SCADA Test Bed", -1, -1, 0);
    X509_NAME_add_entry_by_txt(n, "CN", MBSTRING_ASC, (const unsigned char *)cn, -1, -1, 0);
    X509_set_issuer_name(x, issuer ? X509_get_subject_name(issuer) : n);
    X509_set_pubkey(x, key);
    X509 *iss = issuer ? issuer : x;
    if (kind <= 1) {
        add_ext(x, iss, NID_basic_constraints, kind == 0 ? "critical,CA:TRUE" : "critical,CA:TRUE,pathlen:0");
        add_ext(x, iss, NID_key_usage, "critical,keyCertSign,cRLSign");
    } else {
        add_ext(x, iss, NID_basic_constraints, "critical,CA:FALSE");
        add_ext(x, iss, NID_key_usage, "critical,digitalSignature");
        add_ext(x, iss, NID_ext_key_usage, kind == 2 ? "serverAuth" : "clientAuth");
        add_ext(x, iss, NID_subject_alt_name, kind == 2 ? "DNS:rtu-001.pipeline.example" : "DNS:scada-master.pipeline.example");
    }
    add_ext(x, iss, NID_subject_key_identifier, "hash");
    if (issuer) add_ext(x, iss, NID_authority_key_identifier, "keyid:always");
    EVP_PKEY *sk = ikey ? ikey : key;
    if (!X509_sign(x, sk, md_for(sk))) die("X509_sign");
    return x;
}
static void wpem_cert(const char *dir, const char *name, X509 *x) {
    char p[1024]; snprintf(p, sizeof p, "%s/%s", dir, name);
    FILE *f = fopen(p, "w"); if (!f) die("open cert file"); PEM_write_X509(f, x); fclose(f);
}
static void wpem_key(const char *dir, const char *name, EVP_PKEY *k) {
    char p[1024]; snprintf(p, sizeof p, "%s/%s", dir, name);
    /* Private keys are created owner-only (0600), whatever the umask. */
    int fd = open(p, O_WRONLY | O_CREAT | O_TRUNC, 0600); if (fd < 0) die("open key file");
    if (fchmod(fd, 0600)) die("chmod key file");
    FILE *f = fdopen(fd, "w"); if (!f) die("open key file");
    PEM_write_PrivateKey(f, k, NULL, NULL, 0, NULL, NULL); fclose(f);
}
static int mode_certs(void) {
    const char *dir = arg("--dir", "certs"), *sig = arg("--sig", "ecdsa-p256");
    char d[1024]; snprintf(d, sizeof d, "%s/%s", dir, sig); mkdir(dir, 0755); mkdir(d, 0755);
    EVP_PKEY *rk = keygen(sig), *ik = keygen(sig), *sk = keygen(sig), *ck = keygen(sig);
    X509 *root = mkcert(rk, NULL, NULL, "PQC SCADA Root CA", 0, 1);
    X509 *inter = mkcert(ik, rk, root, "PQC SCADA Issuing CA", 1, 2);
    X509 *srv = mkcert(sk, ik, inter, "rtu-001.pipeline.example", 2, 3);
    X509 *cli = mkcert(ck, ik, inter, "scada-master.pipeline.example", 3, 4);
    wpem_cert(d, "root.pem", root); wpem_cert(d, "inter.pem", inter);
    wpem_cert(d, "server.pem", srv); wpem_cert(d, "client.pem", cli);
    wpem_key(d, "server.key", sk); wpem_key(d, "client.key", ck);
    int ders[4]; X509 *all[4] = {root, inter, srv, cli};
    for (int i = 0; i < 4; i++) ders[i] = i2d_X509(all[i], NULL);
    printf("{\"sig\":\"%s\",\"der_bytes\":{\"root\":%d,\"intermediate\":%d,\"server_leaf\":%d,\"client_leaf\":%d}}\n",
           sig, ders[0], ders[1], ders[2], ders[3]);
    return 0;
}

/* ---------- TLS contexts ---------- */
static X509 *load_cert(const char *d, const char *n) {
    char p[2100]; snprintf(p, sizeof p, "%s/%s", d, n); FILE *f = fopen(p, "r");
    if (!f) { die("missing certificate (run: pqbench certs)"); } X509 *x = PEM_read_X509(f, NULL, NULL, NULL); fclose(f);
    if (!x) die("unreadable certificate");
    return x;
}
static EVP_PKEY *load_key(const char *d, const char *n) {
    char p[2100]; snprintf(p, sizeof p, "%s/%s", d, n); FILE *f = fopen(p, "r");
    if (!f) { die("missing key"); } EVP_PKEY *k = PEM_read_PrivateKey(f, NULL, NULL, NULL); fclose(f);
    if (!k) die("unreadable private key");
    return k;
}
static int g_stateful = 0;   /* 1: server keeps sessions and issues short stateful tickets */
static SSL_CTX *mkctx(int server, const char *dir, const char *sig, const char *group, int mtls, int tickets) {
    char d[1024]; snprintf(d, sizeof d, "%s/%s", dir, sig);
    SSL_CTX *c = SSL_CTX_new(server ? TLS_server_method() : TLS_client_method());
    if (!c) die("SSL_CTX_new");
    SSL_CTX_set_min_proto_version(c, TLS1_3_VERSION); SSL_CTX_set_max_proto_version(c, TLS1_3_VERSION);
    if (SSL_CTX_set1_groups_list(c, group) != 1) die("group not supported");
    X509_STORE *st = SSL_CTX_get_cert_store(c); if (X509_STORE_add_cert(st, load_cert(d, "root.pem")) != 1) die("trust anchor");
    if (server || mtls) {
        X509 *leaf = load_cert(d, server ? "server.pem" : "client.pem");
        if (SSL_CTX_use_certificate(c, leaf) != 1) die("use cert");
        if (SSL_CTX_add1_chain_cert(c, load_cert(d, "inter.pem")) != 1) die("chain");
        if (SSL_CTX_use_PrivateKey(c, load_key(d, server ? "server.key" : "client.key")) != 1) die("use key");
    }
    if (server) {
        SSL_CTX_set_verify(c, mtls ? (SSL_VERIFY_PEER | SSL_VERIFY_FAIL_IF_NO_PEER_CERT) : SSL_VERIFY_NONE, NULL);
        SSL_CTX_set_num_tickets(c, (size_t)tickets);
        SSL_CTX_set_session_cache_mode(c, SSL_SESS_CACHE_SERVER);
        SSL_CTX_set_session_id_context(c, (const unsigned char *)"pqbench", 7);
        if (g_stateful) SSL_CTX_set_options(c, SSL_OP_NO_TICKET);  /* TLS 1.3: stateful tickets */
    } else {
        SSL_CTX_set_verify(c, SSL_VERIFY_PEER, NULL);
        SSL_CTX_set_session_cache_mode(c, SSL_SESS_CACHE_CLIENT | SSL_SESS_CACHE_NO_INTERNAL_STORE);
    }
    return c;
}

/* ---------- SCADA application frames ---------- */
static uint16_t crc_dnp(const uint8_t *b, size_t n) {
    uint16_t c = 0;
    for (size_t i = 0; i < n; i++) { c ^= b[i]; for (int k = 0; k < 8; k++) c = (c & 1) ? (c >> 1) ^ 0xA6BC : c >> 1; }
    return (uint16_t)~c;
}
/* DNP3 link-layer frame with 16-byte user-data blocks, each followed by a CRC. */
static size_t dnp3_frame(uint8_t *out, const uint8_t *ud, size_t udlen, uint8_t ctrl) {
    uint8_t h[8] = {0x05, 0x64, (uint8_t)(5 + udlen), ctrl, 0x0A, 0x00, 0x01, 0x00}; /* dst 10, src 1 */
    size_t o = 0; memcpy(out, h, 8); o = 8; uint16_t c = crc_dnp(h, 8); out[o++] = c & 0xFF; out[o++] = c >> 8;
    for (size_t i = 0; i < udlen; i += 16) {
        size_t m = udlen - i < 16 ? udlen - i : 16; memcpy(out + o, ud + i, m);
        c = crc_dnp(ud + i, m); o += m; out[o++] = c & 0xFF; out[o++] = c >> 8;
    }
    return o;
}
/* Integrity poll: READ class 0,1,2,3 (g60v1..v4, qualifier 06). */
static size_t dnp3_request(uint8_t *out) {
    uint8_t ud[] = {0xC0, 0xC0, 0x01, 60, 2, 0x06, 60, 3, 0x06, 60, 4, 0x06, 60, 1, 0x06};
    return dnp3_frame(out, ud, sizeof ud, 0xC4);
}
/* Response: 32 analog inputs (g30v1, 32-bit with flag) + 16 binary inputs (g1v2). */
static size_t dnp3_response(uint8_t *out) {
    uint8_t ud[256]; size_t n = 0;
    ud[n++] = 0xC0; ud[n++] = 0xC0; ud[n++] = 0x81; ud[n++] = 0x00; ud[n++] = 0x00;
    ud[n++] = 30; ud[n++] = 1; ud[n++] = 0x00; ud[n++] = 0; ud[n++] = 31;
    for (int i = 0; i < 32; i++) { ud[n++] = 0x01; uint32_t v = 1000 + 7 * i; memcpy(ud + n, &v, 4); n += 4; }
    ud[n++] = 1; ud[n++] = 2; ud[n++] = 0x00; ud[n++] = 0; ud[n++] = 15;
    for (int i = 0; i < 16; i++) ud[n++] = (i & 1) ? 0x81 : 0x01;
    return dnp3_frame(out, ud, n, 0x44);
}
/* Modbus/TCP FC03 read 10 holding registers, and its response. */
static size_t modbus_request(uint8_t *out) {
    uint8_t f[] = {0x00, 0x01, 0x00, 0x00, 0x00, 0x06, 0x01, 0x03, 0x00, 0x00, 0x00, 0x0A};
    memcpy(out, f, sizeof f); return sizeof f;
}
static size_t modbus_response(uint8_t *out) {
    uint8_t f[29] = {0x00, 0x01, 0x00, 0x00, 0x00, 23, 0x01, 0x03, 20};
    for (int i = 0; i < 10; i++) { f[9 + 2 * i] = 0; f[10 + 2 * i] = (uint8_t)(i * 3); }
    memcpy(out, f, sizeof f); return sizeof f;
}

/* ---------- in-memory handshake ---------- */
typedef struct { int dir; size_t bytes; double cpu_us; int post; } flight_t;
static size_t move(BIO *from, BIO *to) {
    size_t total = 0; char buf[16384]; int n;
    while ((n = BIO_read(from, buf, sizeof buf)) > 0) { BIO_write(to, buf, n); total += (size_t)n; }
    return total;
}
static void group_name(SSL *s, char *out, size_t n) {
    int g = SSL_get_negotiated_group(s);
    const char *nm = SSL_group_to_name(s, g);
    snprintf(out, n, "%s", nm ? nm : "unknown");
}
static int one_mem(SSL_CTX *cc, SSL_CTX *sc, SSL_SESSION **sess, int resume, FILE *out,
                   const char *sig, const char *group, int mtls, int iter) {
    SSL *c = SSL_new(cc), *s = SSL_new(sc);
    BIO *ci = BIO_new(BIO_s_mem()), *co = BIO_new(BIO_s_mem()), *si = BIO_new(BIO_s_mem()), *so = BIO_new(BIO_s_mem());
    SSL_set_bio(c, ci, co); SSL_set_bio(s, si, so);
    SSL_set_connect_state(c); SSL_set_accept_state(s);
    SSL_set_tlsext_host_name(c, "rtu-001.pipeline.example");
    SSL_set1_host(c, "rtu-001.pipeline.example");
    if (resume && *sess) SSL_set_session(c, *sess);
    flight_t fl[32]; int nf = 0; double cpuc = 0, cpus = 0;
    size_t basec = g_live[1], bases = g_live[2]; g_peak[1] = g_live[1]; g_peak[2] = g_live[2];
    double w0 = wall_us();
    int cdone = 0, sdone = 0, guard = 0;
    while (guard++ < 40) {
        if (!cdone || BIO_pending(co)) {
            g_role = 1; double t = cpu_us(); int r = SSL_do_handshake(c); double dt = cpu_us() - t; cpuc += dt; g_role = 0;
            if (r == 1) cdone = 1; else if (SSL_get_error(c, r) != SSL_ERROR_WANT_READ) { fprintf(stderr, "client hs error\n"); ERR_print_errors_fp(stderr); return 0; }
            size_t m = move(co, si); if (m && nf < 32) fl[nf++] = (flight_t){0, m, dt, 0};
        }
        if (!sdone || BIO_pending(so)) {
            g_role = 2; double t = cpu_us(); int r = SSL_do_handshake(s); double dt = cpu_us() - t; cpus += dt; g_role = 0;
            if (r == 1) sdone = 1; else if (SSL_get_error(s, r) != SSL_ERROR_WANT_READ) { fprintf(stderr, "server hs error\n"); ERR_print_errors_fp(stderr); return 0; }
            size_t m = move(so, ci); if (m && nf < 32) fl[nf++] = (flight_t){1, m, dt, sdone};
        }
        if (cdone && sdone && !BIO_pending(co) && !BIO_pending(so)) break;
    }
    double hs_wall = wall_us() - w0;
    size_t peakc = g_peak[1] - basec, peaks = g_peak[2] - bases;
    int reused = SSL_session_reused(c);
    char ng[64]; group_name(c, ng, sizeof ng);
    int psig = 0; SSL_get_peer_signature_type_nid(c, &psig);
    /* Application exchange: client request -> server response, for both protocols. */
    uint8_t buf[4096], app[512]; size_t rec[4]; size_t plain[4];
    size_t n;
    n = modbus_request(app); plain[0] = n; SSL_write(c, app, (int)n); rec[0] = move(co, si); SSL_read(s, buf, sizeof buf);
    n = modbus_response(app); plain[1] = n; SSL_write(s, app, (int)n); rec[1] = move(so, ci);
    /* The client's first read also consumes any NewSessionTicket the server sent. */
    SSL_read(c, buf, sizeof buf);
    n = dnp3_request(app); plain[2] = n; SSL_write(c, app, (int)n); rec[2] = move(co, si); SSL_read(s, buf, sizeof buf);
    n = dnp3_response(app); plain[3] = n; SSL_write(s, app, (int)n); rec[3] = move(so, ci); SSL_read(c, buf, sizeof buf);
    if (!resume) { SSL_SESSION *ns = SSL_get1_session(c); if (*sess) SSL_SESSION_free(*sess); *sess = ns; }
    fprintf(out, "{\"sig\":\"%s\",\"group\":\"%s\",\"mode\":\"%s\",\"tickets\":\"%s\",\"mtls\":%d,\"iter\":%d,\"reused\":%d,"
                 "\"neg_group\":\"%s\",\"peer_sig\":\"%s\",\"cpu_client_us\":%.1f,\"cpu_server_us\":%.1f,"
                 "\"hs_wall_us\":%.1f,\"peak_heap_client\":%zu,\"peak_heap_server\":%zu,\"flights\":[",
            sig, group, resume ? "resumed" : "full", g_stateful ? "stateful" : "stateless", mtls, iter, reused, ng, psig ? OBJ_nid2sn(psig) : "none",
            cpuc, cpus, hs_wall, peakc, peaks);
    for (int i = 0; i < nf; i++)
        fprintf(out, "%s[%d,%zu,%.1f,%d]", i ? "," : "", fl[i].dir, fl[i].bytes, fl[i].cpu_us, fl[i].post);
    fprintf(out, "],\"app\":{\"modbus_req\":[%zu,%zu],\"modbus_resp\":[%zu,%zu],\"dnp3_req\":[%zu,%zu],\"dnp3_resp\":[%zu,%zu]}}\n",
            plain[0], rec[0], plain[1], rec[1], plain[2], rec[2], plain[3], rec[3]);
    /* Clean close_notify in both directions; OpenSSL marks a session non-resumable
       if the connection is freed without one. */
    SSL_shutdown(c); move(co, si); SSL_shutdown(s); move(so, ci); SSL_shutdown(c);
    SSL_free(c); SSL_free(s);
    return 1;
}
static int mode_mem(void) {
    const char *dir = arg("--dir", "certs"), *sig = arg("--sig", "ecdsa-p256"), *group = arg("--group", "x25519");
    int iters = atoi(arg("--iters", "100")), mtls = atoi(arg("--mtls", "1")), tickets = atoi(arg("--tickets", "1"));
    if (iters < 0 || tickets < 0) die("--iters and --tickets must be >= 0");
    int warm = 5;
    g_stateful = !strcmp(arg("--ticket-mode", "stateless"), "stateful");
    SSL_CTX *cc = mkctx(0, dir, sig, group, mtls, tickets), *sc = mkctx(1, dir, sig, group, mtls, tickets);
    SSL_SESSION *sess = NULL; FILE *null = fopen("/dev/null", "w");
    for (int i = 0; i < warm; i++) { one_mem(cc, sc, &sess, 0, null, sig, group, mtls, -1); one_mem(cc, sc, &sess, 1, null, sig, group, mtls, -1); }
    for (int i = 0; i < iters; i++) {
        if (!one_mem(cc, sc, &sess, 0, stdout, sig, group, mtls, i)) return 1;
        if (!one_mem(cc, sc, &sess, 1, stdout, sig, group, mtls, i)) return 1;
    }
    return 0;
}

/* ---------- real TCP (Phase B) ---------- */
static size_t g_sock_tx, g_sock_rx;
static long bio_cb(BIO *b, int oper, const char *argp, size_t len, int argi, long argl, int ret, size_t *processed) {
    (void)b; (void)argp; (void)len; (void)argi; (void)argl;
    if (ret > 0 && processed) {
        if (oper == (BIO_CB_WRITE | BIO_CB_RETURN)) g_sock_tx += *processed;
        if (oper == (BIO_CB_READ | BIO_CB_RETURN)) g_sock_rx += *processed;
    }
    return ret;
}
static int read_full(SSL *s, uint8_t *b, size_t want) {
    size_t got = 0;
    while (got < want) { int r = SSL_read(s, b + got, (int)(want - got)); if (r <= 0) return 0; got += (size_t)r; }
    return 1;
}
static int mode_server(void) {
    const char *dir = arg("--dir", "certs"), *sig = arg("--sig", "ecdsa-p256"), *group = arg("--group", "x25519");
    const char *appm = arg("--app", "dnp3"); int port = atoi(arg("--port", "20000")), mtls = atoi(arg("--mtls", "1"));
    g_stateful = !strcmp(arg("--ticket-mode", "stateless"), "stateful");
    SSL_CTX *sc = mkctx(1, dir, sig, group, mtls, atoi(arg("--tickets", "1")));
    /* A client that disconnects while the server writes must not kill the server (SIGPIPE). */
    signal(SIGPIPE, SIG_IGN);
    if (port < 1 || port > 65535) die("--port must be 1-65535");
    int one = 1, zero = 0;
    /* Dual-stack listener where IPv6 exists; plain IPv4 otherwise. */
    int ls = socket(AF_INET6, SOCK_STREAM, 0);
    if (ls >= 0) {
        setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
        setsockopt(ls, IPPROTO_IPV6, IPV6_V6ONLY, &zero, sizeof zero);
        struct sockaddr_in6 a = {0}; a.sin6_family = AF_INET6; a.sin6_port = htons((uint16_t)port); a.sin6_addr = in6addr_any;
        if (bind(ls, (struct sockaddr *)&a, sizeof a) || listen(ls, 16)) { close(ls); ls = -1; }
    }
    if (ls < 0) {
        ls = socket(AF_INET, SOCK_STREAM, 0); if (ls < 0) die("socket");
        setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
        struct sockaddr_in a4 = {0}; a4.sin_family = AF_INET; a4.sin_port = htons((uint16_t)port); a4.sin_addr.s_addr = htonl(INADDR_ANY);
        if (bind(ls, (struct sockaddr *)&a4, sizeof a4) || listen(ls, 16)) die("bind/listen");
    }
    fprintf(stderr, "pqbench server: %s %s %s on port %d\n", sig, group, appm, port);
    uint8_t req[512], resp[512];
    size_t rqn = !strcmp(appm, "modbus") ? modbus_request(req) : dnp3_request(req);
    size_t rsn = !strcmp(appm, "modbus") ? modbus_response(resp) : dnp3_response(resp);
    for (;;) {
        int fd = accept(ls, NULL, NULL); if (fd < 0) continue;
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        struct timeval tv = {60, 0}; setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv);
        SSL *s = SSL_new(sc); SSL_set_fd(s, fd);
        if (SSL_accept(s) == 1) {
            uint8_t in[512];
            if (read_full(s, in, rqn)) SSL_write(s, resp, (int)rsn);
            SSL_shutdown(s);
        } else ERR_clear_error();
        SSL_free(s); close(fd);
    }
    return 0;
}
static int mode_client(void) {
    const char *dir = arg("--dir", "certs"), *sig = arg("--sig", "ecdsa-p256"), *group = arg("--group", "x25519");
    const char *host = arg("--host", "127.0.0.1"), *appm = arg("--app", "dnp3"), *port = arg("--port", "20000");
    const char *label = arg("--label", "");
    for (const char *q = label; *q; q++) if (*q == '"' || *q == '\\' || (unsigned char)*q < 0x20) die("--label must not contain quotes, backslashes or control characters");
    int iters = atoi(arg("--iters", "20")), mtls = atoi(arg("--mtls", "1")), resume = atoi(arg("--resume", "0"));
    int tmo = atoi(arg("--timeout-ms", "30000"));
    if (iters < 0 || tmo <= 0) die("--iters must be >= 0 and --timeout-ms > 0");
    signal(SIGPIPE, SIG_IGN);
    SSL_CTX *cc = mkctx(0, dir, sig, group, mtls, 1);
    uint8_t req[512], resp[512];
    size_t rqn = !strcmp(appm, "modbus") ? modbus_request(req) : dnp3_request(req);
    size_t rsn = !strcmp(appm, "modbus") ? modbus_response(resp) : dnp3_response(resp);
    SSL_SESSION *sess = NULL;
    struct addrinfo hints = {0}, *ai; hints.ai_socktype = SOCK_STREAM;
    if (getaddrinfo(host, port, &hints, &ai)) die("resolve host");
    for (int i = -1; i < iters; i++) {           /* i = -1 primes a session when resuming */
        int want_resume = resume && i >= 0;
        g_sock_tx = g_sock_rx = 0;
        double t0 = wall_us(), c0 = cpu_us();
        int fd = socket(ai->ai_family, SOCK_STREAM, 0), one = 1, ok = 0; const char *why = "ok";
        if (fd < 0) die("socket");
        struct timeval tv = {tmo / 1000, (tmo % 1000) * 1000};
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &tv, sizeof tv); setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &tv, sizeof tv);
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        double t_conn = 0, t_hs = 0, t_resp = 0; int reused = 0;
        SSL *s = NULL;
        if (connect(fd, ai->ai_addr, ai->ai_addrlen)) why = "connect";
        else {
            t_conn = wall_us() - t0;
            s = SSL_new(cc); BIO *b = BIO_new_socket(fd, BIO_NOCLOSE); BIO_set_callback_ex(b, bio_cb); SSL_set_bio(s, b, b);
            SSL_set_tlsext_host_name(s, "rtu-001.pipeline.example"); SSL_set1_host(s, "rtu-001.pipeline.example");
            if (want_resume && sess) SSL_set_session(s, sess);
            if (SSL_connect(s) != 1) why = "handshake";
            else {
                t_hs = wall_us() - t0; reused = SSL_session_reused(s);
                uint8_t in[512];
                if (SSL_write(s, req, (int)rqn) <= 0) why = "write";
                else if (!read_full(s, in, rsn)) why = "response";
                else { t_resp = wall_us() - t0; ok = 1; }
            }
        }
        double total = wall_us() - t0;
        if (ok && total > tmo * 1000.0) { ok = 0; why = "timeout"; }
        /* Keep the newest ticket after every successful connection, as clients do. */
        if (s && ok) { SSL_SESSION *ns = SSL_get1_session(s); if (sess) SSL_SESSION_free(sess); sess = ns; }
        if (i >= 0)
            printf("{\"label\":\"%s\",\"sig\":\"%s\",\"group\":\"%s\",\"app\":\"%s\",\"mtls\":%d,\"mode\":\"%s\",\"iter\":%d,"
                   "\"ok\":%d,\"why\":\"%s\",\"reused\":%d,\"t_connect_ms\":%.2f,\"t_handshake_ms\":%.2f,"
                   "\"t_first_poll_ms\":%.2f,\"cpu_client_us\":%.1f,\"tls_tx\":%zu,\"tls_rx\":%zu}\n",
                   label, sig, group, appm, mtls, want_resume ? "resumed" : "full", i, ok, why, reused,
                   t_conn / 1000, t_hs / 1000, t_resp / 1000, cpu_us() - c0, g_sock_tx, g_sock_rx);
        fflush(stdout);
        if (s) { SSL_shutdown(s); SSL_free(s); }
        close(fd); ERR_clear_error();
    }
    return 0;
}

int main(int argc, char **argv) {
    g_argc = argc; g_argv = argv;
    if (argc < 2) { fprintf(stderr, "usage: pqbench certs|mem|server|client [options]\n"); return 2; }
    if (!strcmp(argv[1], "mem")) CRYPTO_set_mem_functions(cm, cr, cf);
    if (!strcmp(argv[1], "frames")) {          /* hex dump of the four SCADA frames, for code/09_frame_check.py */
        uint8_t f[512]; size_t n; const char *nm[4] = {"dnp3_request", "dnp3_response", "modbus_request", "modbus_response"};
        for (int k = 0; k < 4; k++) { n = k == 0 ? dnp3_request(f) : k == 1 ? dnp3_response(f) : k == 2 ? modbus_request(f) : modbus_response(f);
            printf("%s ", nm[k]); for (size_t i = 0; i < n; i++) printf("%02x", f[i]); printf("\n"); }
        return 0;
    }
    if (!strcmp(argv[1], "certs")) return mode_certs();
    if (!strcmp(argv[1], "mem")) return mode_mem();
    if (!strcmp(argv[1], "server")) return mode_server();
    if (!strcmp(argv[1], "client")) return mode_client();
    fprintf(stderr, "unknown mode %s\n", argv[1]); return 2;
}

/*
 * hs_bench: TLS 1.3 full-handshake benchmark (client + server in one binary).
 *
 * Measures, per handshake:
 *   - wall time: TCP connect, TLS handshake, first application round trip
 *   - CPU time of the handshake on each side (CLOCK_THREAD_CPUTIME_ID)
 *   - peak heap used by OpenSSL during the handshake on each side
 *     (CRYPTO_set_mem_functions hook)
 *   - TLS-layer bytes sent / received on each side (BIO callback)
 *   - negotiated group, peer signature algorithm, cipher
 *
 * Server forks one child per connection so that a stalled handshake (loss,
 * timeout) never blocks the next one. The child sends its own measurements
 * back to the client over the TLS channel, so the client writes one CSV row
 * with both sides.
 *
 * Build: make   (needs OpenSSL >= 3.5, or OpenSSL 3.x + oqs-provider)
 */
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <getopt.h>
#include <netdb.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <arpa/inet.h>
#include <poll.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#include <openssl/crypto.h>
#include <openssl/err.h>
#include <openssl/provider.h>
#include <openssl/ssl.h>
#include <openssl/evp.h>
#include <openssl/objects.h>

/* ------------------------------------------------------------------ */
/* Heap accounting through OpenSSL's allocator hooks                   */
/* ------------------------------------------------------------------ */
#define HDR 16
static size_t mem_cur, mem_peak;

static void *m_malloc(size_t n, const char *f, int l)
{
    (void)f; (void)l;
    unsigned char *p = malloc(n + HDR);
    if (!p) return NULL;
    *(size_t *)p = n;
    mem_cur += n;
    if (mem_cur > mem_peak) mem_peak = mem_cur;
    return p + HDR;
}
static void m_free(void *q, const char *f, int l)
{
    (void)f; (void)l;
    if (!q) return;
    unsigned char *p = (unsigned char *)q - HDR;
    mem_cur -= *(size_t *)p;
    free(p);
}
static void *m_realloc(void *q, size_t n, const char *f, int l)
{
    if (!q) return m_malloc(n, f, l);
    if (n == 0) { m_free(q, f, l); return NULL; }
    unsigned char *p = (unsigned char *)q - HDR;
    size_t old = *(size_t *)p;
    unsigned char *np = realloc(p, n + HDR);
    if (!np) return NULL;
    *(size_t *)np = n;
    mem_cur = mem_cur - old + n;
    if (mem_cur > mem_peak) mem_peak = mem_cur;
    return np + HDR;
}

/* ------------------------------------------------------------------ */
static double now_ms(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC, &ts);
    return ts.tv_sec * 1e3 + ts.tv_nsec / 1e6;
}
static double cpu_us(void)
{
    struct timespec ts;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID, &ts);
    return ts.tv_sec * 1e6 + ts.tv_nsec / 1e3;
}

/* TLS-layer byte counters */
static long long tls_in, tls_out;
static long bio_cb(BIO *b, int oper, const char *argp, size_t len, int argi,
                   long argl, int ret, size_t *processed)
{
    (void)b; (void)argp; (void)len; (void)argi; (void)argl;
    if (ret > 0 && processed) {
        if (oper == (BIO_CB_READ | BIO_CB_RETURN)) tls_in += *processed;
        if (oper == (BIO_CB_WRITE | BIO_CB_RETURN)) tls_out += *processed;
    }
    return ret;
}

static void die(const char *m)
{
    fprintf(stderr, "hs_bench: %s\n", m);
    ERR_print_errors_fp(stderr);
    exit(2);
}

/* options */
static const char *o_mode, *o_host = "127.0.0.1", *o_cert, *o_key, *o_ca,
                  *o_groups = "X25519", *o_provider = "default",
                  *o_label = "", *o_sigalgs;
static int o_port = 4433, o_n = 10, o_mtls = 0, o_reqlen = 64, o_send_root = 0, o_nagle = 0, o_resume = 0;
static double o_timeout = 30.0, o_gap = 0.0;

static void load_providers(void)
{
    if (strcmp(o_provider, "oqs") == 0) {
        if (!OSSL_PROVIDER_load(NULL, "default")) die("load default provider");
        if (!OSSL_PROVIDER_load(NULL, "oqsprovider")) die("load oqsprovider (set OPENSSL_MODULES)");
        /* prefer oqsprovider implementations where both offer one */
        if (!EVP_set_default_properties(NULL, "?provider=oqsprovider"))
            die("set default properties");
    }
}

static SSL_CTX *make_ctx(int server)
{
    SSL_CTX *ctx = SSL_CTX_new(server ? TLS_server_method() : TLS_client_method());
    if (!ctx) die("SSL_CTX_new");
    SSL_CTX_set_min_proto_version(ctx, TLS1_3_VERSION);
    SSL_CTX_set_max_proto_version(ctx, TLS1_3_VERSION);
    if (!SSL_CTX_set1_groups_list(ctx, o_groups)) die("unknown group list");
    if (o_sigalgs && !SSL_CTX_set1_sigalgs_list(ctx, o_sigalgs)) die("bad sigalgs");
    if (o_resume) {
        /* PSK resumption (mitigation run): the server issues one stateless ticket per
         * connection; the client keeps it and offers it on the next connection */
        SSL_CTX_set_session_cache_mode(ctx, server ? SSL_SESS_CACHE_OFF
                                                   : SSL_SESS_CACHE_CLIENT | SSL_SESS_CACHE_NO_INTERNAL_STORE);
        /* a verifying server refuses to resume without a session id context */
        if (server) SSL_CTX_set_session_id_context(ctx, (const unsigned char *)"hs_bench", 8);
    } else {
        /* full handshakes only: no tickets, no session cache */
        SSL_CTX_set_session_cache_mode(ctx, SSL_SESS_CACHE_OFF);
        SSL_CTX_set_options(ctx, SSL_OP_NO_TICKET);
    }
    /* send exactly the chain in the cert file (the leaf): do not let OpenSSL
     * append the trust anchor from the verify store */
    if (!o_send_root) SSL_CTX_set_mode(ctx, SSL_MODE_NO_AUTO_CHAIN);
    if (server) SSL_CTX_set_num_tickets(ctx, o_resume ? 1 : 0);
    if (o_cert && SSL_CTX_use_certificate_chain_file(ctx, o_cert) != 1) die("load cert");
    if (o_key && SSL_CTX_use_PrivateKey_file(ctx, o_key, SSL_FILETYPE_PEM) != 1) die("load key");
    if (o_ca && SSL_CTX_load_verify_locations(ctx, o_ca, NULL) != 1) die("load CA");
    if (server) {
        if (o_mtls)
            SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER | SSL_VERIFY_FAIL_IF_NO_PEER_CERT, NULL);
    } else {
        SSL_CTX_set_verify(ctx, SSL_VERIFY_PEER, NULL);
    }
    return ctx;
}

/* Drive an SSL operation on a non-blocking socket until done or deadline. */
enum { OP_CONNECT, OP_ACCEPT, OP_READ, OP_WRITE };
static int drive(SSL *ssl, int fd, int op, void *buf, int len, double deadline, int *err)
{
    for (;;) {
        int r;
        switch (op) {
        case OP_CONNECT: r = SSL_connect(ssl); break;
        case OP_ACCEPT:  r = SSL_accept(ssl); break;
        case OP_READ:    r = SSL_read(ssl, buf, len); break;
        default:         r = SSL_write(ssl, buf, len); break;
        }
        if (r > 0) return r;
        int e = SSL_get_error(ssl, r);
        short ev;
        if (e == SSL_ERROR_WANT_READ) ev = POLLIN;
        else if (e == SSL_ERROR_WANT_WRITE) ev = POLLOUT;
        else { *err = e; return -1; }
        double left = deadline - now_ms();
        if (left <= 0) { *err = -100; return -1; }  /* timeout */
        struct pollfd p = { fd, ev, 0 };
        int pr = poll(&p, 1, (int)(left + 1));
        if (pr == 0) { *err = -100; return -1; }
        if (pr < 0 && errno != EINTR) { *err = -101; return -1; }
    }
}

static int set_nb(int fd)
{
    return fcntl(fd, F_SETFL, fcntl(fd, F_GETFL) | O_NONBLOCK);
}

/* ------------------------------------------------------------------ */
static void serve_one(SSL_CTX *ctx, int fd)
{
    int one = 1;
    if (!o_nagle) setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
    set_nb(fd);
    SSL *ssl = SSL_new(ctx);
    SSL_set_fd(ssl, fd);
    BIO_set_callback_ex(SSL_get_rbio(ssl), bio_cb);
    double deadline = now_ms() + o_timeout * 1000 + 5000;
    int err = 0;

    mem_peak = mem_cur;
    size_t base = mem_cur;
    tls_in = tls_out = 0;
    double c0 = cpu_us();
    int ok = drive(ssl, fd, OP_ACCEPT, NULL, 0, deadline, &err) > 0;
    double c1 = cpu_us();
    size_t peak = mem_peak - base;
    long long hin = tls_in, hout = tls_out;
    if (!ok) goto out;

    char req[4096];
    int n = drive(ssl, fd, OP_READ, req, sizeof req, deadline, &err);
    if (n <= 0) goto out;
    char resp[512];
    int rl = snprintf(resp, sizeof resp, "srv_cpu_us=%.0f srv_peak_heap=%zu srv_hs_in=%lld srv_hs_out=%lld\n",
                      c1 - c0, peak, hin, hout);
    /* pad response to the request length so the app exchange is symmetric */
    if (rl < n && n < (int)sizeof resp) { memset(resp + rl, ' ', n - rl); rl = n; }
    drive(ssl, fd, OP_WRITE, resp, rl, deadline, &err);
    SSL_shutdown(ssl);
out:
    SSL_free(ssl);
    close(fd);
}

static int run_server(void)
{
    SSL_CTX *ctx = make_ctx(1);
    int ls = socket(AF_INET, SOCK_STREAM, 0);
    int one = 1;
    setsockopt(ls, SOL_SOCKET, SO_REUSEADDR, &one, sizeof one);
    struct sockaddr_in a = { .sin_family = AF_INET, .sin_port = htons(o_port),
                             .sin_addr.s_addr = htonl(INADDR_ANY) };
    if (bind(ls, (void *)&a, sizeof a) < 0) die("bind");
    if (listen(ls, 64) < 0) die("listen");
    signal(SIGCHLD, SIG_IGN);
    fprintf(stderr, "hs_bench server on :%d groups=%s mtls=%d\n", o_port, o_groups, o_mtls);
    for (;;) {
        int fd = accept(ls, NULL, NULL);
        if (fd < 0) { if (errno == EINTR) continue; die("accept"); }
        pid_t pid = fork();
        if (pid == 0) { close(ls); serve_one(ctx, fd); _exit(0); }
        close(fd);
    }
}

/* ------------------------------------------------------------------ */
static const char *errname(int e)
{
    switch (e) {
    case 0: return "";
    case -100: return "timeout";
    case -101: return "poll";
    case -102: return "connect";
    case -103: return "bad_response";
    case SSL_ERROR_SSL: return "ssl_error";
    case SSL_ERROR_SYSCALL: return "syscall";
    case SSL_ERROR_ZERO_RETURN: return "closed";
    default: return "other";
    }
}

static int run_client(void)
{
    SSL_CTX *ctx = make_ctx(0);
    struct addrinfo hints = { .ai_socktype = SOCK_STREAM }, *ai;
    char ps[16];
    snprintf(ps, sizeof ps, "%d", o_port);
    if (getaddrinfo(o_host, ps, &hints, &ai)) die("resolve");

    printf("label,i,ok,error,local_port,tcp_ms,tls_ms,handshake_ms,app_rtt_ms,total_ms,"
           "cli_cpu_us,cli_peak_heap,cli_hs_out,cli_hs_in,srv_cpu_us,srv_peak_heap,"
           "srv_hs_out,srv_hs_in,group,peer_sigalg,cipher,resumed\n");
    fflush(stdout);
    char req[4096];
    if (o_reqlen > (int)sizeof req) o_reqlen = sizeof req;
    memset(req, 'Q', o_reqlen);

    SSL_SESSION *sess = NULL;
    /* with --resume, connection -1 is an unreported full handshake that obtains the first ticket */
    for (int i = o_resume ? -1 : 0; i < o_n; i++) {
        int err = 0, ok = 0, lport = 0, reused = 0;
        double t_tcp = -1, t_tls = -1, t_app = -1;
        double scpu = -1; long long speak = -1, sout = -1, sin_ = -1;
        double ccpu = -1; size_t cpeak = 0;
        const char *grp = "", *sig = "", *cip = "";
        tls_in = tls_out = 0;
        SSL *ssl = NULL;

        int fd = socket(ai->ai_family, SOCK_STREAM, 0);
        int one = 1;
        if (!o_nagle) setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof one);
        set_nb(fd);
        double t0 = now_ms(), deadline = t0 + o_timeout * 1000;
        int r = connect(fd, ai->ai_addr, ai->ai_addrlen);
        if (r < 0 && errno != EINPROGRESS) { err = -102; goto done; }
        if (r < 0) {
            struct pollfd p = { fd, POLLOUT, 0 };
            int pr = poll(&p, 1, (int)(o_timeout * 1000));
            if (pr == 0) { err = -100; goto done; }
            int so = 0; socklen_t sl = sizeof so;
            getsockopt(fd, SOL_SOCKET, SO_ERROR, &so, &sl);
            if (so) { err = -102; goto done; }
        }
        t_tcp = now_ms();
        {
            struct sockaddr_storage la; socklen_t ll = sizeof la;
            getsockname(fd, (void *)&la, &ll);
            lport = ntohs(la.ss_family == AF_INET ? ((struct sockaddr_in *)&la)->sin_port
                                                  : ((struct sockaddr_in6 *)&la)->sin6_port);
        }
        ssl = SSL_new(ctx);
        SSL_set_fd(ssl, fd);
        if (o_resume && sess) SSL_set_session(ssl, sess);
        BIO_set_callback_ex(SSL_get_rbio(ssl), bio_cb);
        mem_peak = mem_cur;
        size_t base = mem_cur;
        double c0 = cpu_us();
        if (drive(ssl, fd, OP_CONNECT, NULL, 0, deadline, &err) <= 0) goto done;
        ccpu = cpu_us() - c0;
        cpeak = mem_peak - base;
        t_tls = now_ms();
        long long hout = tls_out, hin = tls_in;
        grp = SSL_get0_group_name(ssl); if (!grp) grp = "";
#if OPENSSL_VERSION_NUMBER >= 0x30500000L
        SSL_get0_peer_signature_name(ssl, &sig); if (!sig) sig = "";
#else   /* OpenSSL 3.4: no name API; provider algorithms may have no NID */
        { int snid = NID_undef; SSL_get_peer_signature_type_nid(ssl, &snid);
          sig = snid != NID_undef ? OBJ_nid2sn(snid) : "provider"; }
#endif
        cip = SSL_get_cipher_name(ssl);

        if (drive(ssl, fd, OP_WRITE, req, o_reqlen, deadline, &err) <= 0) goto done;
        char resp[4096]; int got = 0;
        while (got < o_reqlen || !memchr(resp, '\n', got)) {
            int n = drive(ssl, fd, OP_READ, resp + got, sizeof resp - 1 - got, deadline, &err);
            if (n <= 0) break;
            got += n;
            if (got >= (int)sizeof resp - 1) break;
        }
        resp[got] = 0;
        t_app = now_ms();
        if (sscanf(resp, "srv_cpu_us=%lf srv_peak_heap=%lld srv_hs_in=%lld srv_hs_out=%lld",
                   &scpu, &speak, &sin_, &sout) != 4) { if (!err) err = -103; goto done; }
        ok = 1; err = 0;
        reused = SSL_session_reused(ssl);
        if (o_resume) {   /* TLS 1.3 tickets are single use: keep the newest one */
            SSL_SESSION *ns = SSL_get1_session(ssl);
            if (ns && SSL_SESSION_is_resumable(ns)) { if (sess) SSL_SESSION_free(sess); sess = ns; }
            else if (ns) SSL_SESSION_free(ns);
        }
        /* report handshake bytes only (exclude the app exchange) */
        tls_out = hout; tls_in = hin;
        SSL_shutdown(ssl);
    done:
        if (err && getenv("HS_DEBUG")) ERR_print_errors_fp(stderr);
        if (i < 0) { if (ssl) SSL_free(ssl); close(fd); ERR_clear_error(); continue; }
        printf("%s,%d,%d,%s,%d,%.3f,%.3f,%.3f,%.3f,%.3f,%.1f,%zu,%lld,%lld,%.1f,%lld,%lld,%lld,%s,%s,%s,%d\n",
               o_label, i, ok, errname(err), lport,
               t_tcp >= 0 ? t_tcp - t0 : -1,
               t_tls >= 0 ? t_tls - t_tcp : -1,
               t_tls >= 0 ? t_tls - t0 : -1,
               (ok && t_app >= 0) ? t_app - t_tls : -1,
               now_ms() - t0,
               ccpu, cpeak, ok ? tls_out : -1, ok ? tls_in : -1,
               scpu, speak, sout, sin_, grp, sig, cip, reused);
        fflush(stdout);
        if (ssl) SSL_free(ssl);
        close(fd);
        ERR_clear_error();
        if (o_gap > 0) usleep((useconds_t)(o_gap * 1e6));
    }
    if (sess) SSL_SESSION_free(sess);
    freeaddrinfo(ai);
    return 0;
}

static void usage(void)
{
    fprintf(stderr,
        "usage: hs_bench server --port P --cert C --key K [--ca CA --mtls] [--groups G]\n"
        "       hs_bench client --host H --port P --ca CA [--cert C --key K] [--groups G]\n"
        "                       [--n N] [--timeout S] [--label L] [--reqlen B] [--gap S]\n"
        "common: --provider default|oqs   --sigalgs LIST\n"
        "        --send-root (also send the root CA cert)   --nagle (leave Nagle on)\n"
        "        --resume (PSK resumption from a session ticket; both sides)\n");
    exit(1);
}

int main(int argc, char **argv)
{
    CRYPTO_set_mem_functions(m_malloc, m_realloc, m_free);
    if (argc < 2) usage();
    o_mode = argv[1];
    static struct option lo[] = {
        {"host", 1, 0, 'h'}, {"port", 1, 0, 'p'}, {"cert", 1, 0, 'c'}, {"key", 1, 0, 'k'},
        {"ca", 1, 0, 'a'}, {"mtls", 0, 0, 'm'}, {"groups", 1, 0, 'g'}, {"n", 1, 0, 'n'},
        {"timeout", 1, 0, 't'}, {"label", 1, 0, 'l'}, {"provider", 1, 0, 'P'},
        {"sigalgs", 1, 0, 's'}, {"reqlen", 1, 0, 'r'}, {"gap", 1, 0, 'G'},
        {"send-root", 0, 0, 'R'}, {"nagle", 0, 0, 'N'}, {"resume", 0, 0, 'S'}, {0, 0, 0, 0}};
    int c;
    optind = 2;
    while ((c = getopt_long(argc, argv, "", lo, NULL)) != -1) {
        switch (c) {
        case 'h': o_host = optarg; break;
        case 'p': o_port = atoi(optarg); break;
        case 'c': o_cert = optarg; break;
        case 'k': o_key = optarg; break;
        case 'a': o_ca = optarg; break;
        case 'm': o_mtls = 1; break;
        case 'g': o_groups = optarg; break;
        case 'n': o_n = atoi(optarg); break;
        case 't': o_timeout = atof(optarg); break;
        case 'l': o_label = optarg; break;
        case 'P': o_provider = optarg; break;
        case 's': o_sigalgs = optarg; break;
        case 'r': o_reqlen = atoi(optarg); break;
        case 'G': o_gap = atof(optarg); break;
        case 'R': o_send_root = 1; break;
        case 'N': o_nagle = 1; break;
        case 'S': o_resume = 1; break;
        default: usage();
        }
    }
    load_providers();
    if (strcmp(o_mode, "server") == 0) return run_server();
    if (strcmp(o_mode, "client") == 0) return run_client();
    usage();
}

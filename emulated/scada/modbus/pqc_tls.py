"""Shared TLS setup for the Modbus/TLS master and RTU.

Python 3.13's ssl module has no API to choose TLS key-exchange groups or
signature algorithms, so we write a small openssl.cnf with a
[system_default_sect] (Groups, SignatureAlgorithms) and point OPENSSL_CONF at
it BEFORE ssl is imported. Python then links to the PQC OpenSSL 3.5 through
LD_LIBRARY_PATH (common/env.sh): same libssl.so.3 soname, so no rebuild of
Python is needed.
"""
import os, sys, tempfile, pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]   # repository root (certs/ lives there)
PREFIX = os.environ.get("PQC_PREFIX", "/opt/pqc")

# Key-exchange profiles the benchmark compares.
GROUPS = {
    "ecdhe":     "X25519",            # classical baseline 1
    "p256":      "secp256r1",         # classical baseline 2 (ECDHE P-256, common on field devices)
    "hybrid":    "X25519MLKEM768",    # what browsers ship
    "mlkem512":  "MLKEM512",
    "mlkem768":  "MLKEM768",          # pure PQ
    "mlkem1024": "MLKEM1024",
}
# Signature algorithms offered, kept short on purpose: with oqs-provider
# loaded, OpenSSL's default list grows to ~60 entries and bloats ClientHello.
SIGALGS = {
    "ecdsa-p256":   "ECDSA+SHA256",
    "mldsa44":      "mldsa44",
    "mldsa65":      "mldsa65",
    "p256_mldsa44": "p256_mldsa44",
}


def configure(group: str, sigalg: str, load_oqs: bool = None) -> None:
    """Must run before `import ssl` anywhere in the process."""
    # OpenSSL reads its config once, when libcrypto first initialises: that is
    # when _ssl or _hashlib load (asyncio imports ssl, so import asyncio after this).
    loaded = [m for m in ("_ssl", "_hashlib") if m in sys.modules]
    if loaded:
        raise RuntimeError(f"pqc_tls.configure() must run before {loaded} are imported")
    if load_oqs is None:
        load_oqs = sigalg == "p256_mldsa44" or GROUPS.get(group, group) not in GROUPS.values()
    oqs = (f"oqsprovider = oqs_sect\n[oqs_sect]\nactivate = 1\n"
           f"module = {PREFIX}/lib/ossl-modules/oqsprovider.so\n") if load_oqs else ""
    cnf = f"""openssl_conf = openssl_init
[openssl_init]
providers = provider_sect
ssl_conf = ssl_sect
[provider_sect]
default = default_sect
{oqs}[default_sect]
activate = 1
[ssl_sect]
system_default = system_default_sect
[system_default_sect]
MinProtocol = TLSv1.3
Groups = {GROUPS.get(group, group)}
SignatureAlgorithms = {SIGALGS.get(sigalg, sigalg)}
"""
    fd, path = tempfile.mkstemp(prefix="pqc-", suffix=".cnf")
    os.write(fd, cnf.encode()); os.close(fd)
    os.environ["OPENSSL_CONF"] = path


def _no_auto_chain(ctx):
    """SSL_CTX_set_mode(SSL_MODE_NO_AUTO_CHAIN): send only our leaf cert, not the root CA
    OpenSSL would otherwise pull from the verify store (~4 KB per side with ML-DSA-44).
    Python has no API for it, so reach the SSL_CTX* via ctypes. CPython-specific:
    PySSLContext stores SSL_CTX* right after PyObject_HEAD."""
    import ctypes
    lib = ctypes.CDLL(f"{PREFIX}/lib/libssl.so.3")
    lib.SSL_CTX_ctrl.restype = ctypes.c_long
    lib.SSL_CTX_ctrl.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long, ctypes.c_void_p]
    SSL_CTRL_MODE, SSL_MODE_NO_AUTO_CHAIN = 33, 0x8
    ssl_ctx = ctypes.c_void_p.from_address(id(ctx) + ctypes.sizeof(ctypes.c_ssize_t) * 2).value
    mode = lib.SSL_CTX_ctrl(ssl_ctx, SSL_CTRL_MODE, SSL_MODE_NO_AUTO_CHAIN, None)
    if not mode & SSL_MODE_NO_AUTO_CHAIN:
        raise RuntimeError("could not set SSL_MODE_NO_AUTO_CHAIN")


def context(role: str, sigalg: str, certdir: str = None, tickets: int = 0):
    """role: 'server' (RTU/outstation) or 'client' (master). Mutual TLS.

    tickets: TLS 1.3 session tickets the server sends after the handshake.
    OpenSSL's default is 2, and with mutual TLS each stateless ticket carries
    the client's certificate: about +4 KB per ticket with ML-DSA-44, +5.5 KB with
    ML-DSA-65, sent on every connection. Default 0 here (same as OpenDNP3);
    set >0 only to test session resumption.
    """
    import ssl
    d = pathlib.Path(certdir or ROOT / "certs" / sigalg)
    if role == "server":
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(d / "server.crt", d / "server.key")
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.num_tickets = tickets
    else:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.load_cert_chain(d / "client.crt", d / "client.key")
        ctx.check_hostname = True
    ctx.load_verify_locations(d / "ca.crt")
    if os.environ.get("PQC_SEND_CA") != "1":
        _no_auto_chain(ctx)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    return ctx


def openssl_version():
    import ssl
    return ssl.OPENSSL_VERSION

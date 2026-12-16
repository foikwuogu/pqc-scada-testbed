"""Shared TLS set-up for the Modbus/TLS master and RTU (pymodbus).

Python's ssl module has no API for TLS 1.3 key-exchange groups or signature algorithms, so
configure() writes a small openssl.cnf ([system_default_sect] Groups / SignatureAlgorithms) and
points OPENSSL_CONF at it BEFORE ssl is imported. Python must be linked against (or run with
LD_LIBRARY_PATH pointing at) an OpenSSL >= 3.5, which provides ML-KEM and ML-DSA natively;
context() refuses to run on an older library.

Certificates come from `bin/pqbench certs` + scada/prep_certs.sh (same PKI as Phases A and B):
certs/<sig>/root.pem (trust anchor), <role>-chain.pem (leaf + intermediate), <role>.key.
Loading an explicit chain means OpenSSL sends exactly leaf + intermediate and never adds the
root from the verify store, so no SSL_MODE_NO_AUTO_CHAIN workaround is needed.
"""
import os
import pathlib
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parents[2]

SIGALGS = {
    "ecdsa-p256": "ECDSA+SHA256",
    "rsa2048": "rsa_pss_rsae_sha256",
    "mldsa44": "mldsa44",
    "mldsa65": "mldsa65",
    "mldsa87": "mldsa87",
}
SERVER_NAME = "rtu-001.pipeline.example"   # SAN of the outstation leaf made by `pqbench certs`
_SAFE = set("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789_+:-")


def _check(value: str, what: str) -> str:
    # The value is written into an OpenSSL config file: allow only algorithm-name characters.
    if not value or not set(value) <= _SAFE:
        raise ValueError(f"invalid {what}: {value!r}")
    return value


def configure(group: str, sig: str) -> None:
    """Select the TLS group and signature algorithm. Must run before `import ssl`/`asyncio`."""
    loaded = [m for m in ("_ssl", "_hashlib") if m in sys.modules]
    if loaded:
        raise RuntimeError(f"pqc_tls.configure() must run before {loaded} are imported")
    cnf = (
        "openssl_conf = openssl_init\n[openssl_init]\nssl_conf = ssl_sect\n"
        "[ssl_sect]\nsystem_default = system_default_sect\n"
        "[system_default_sect]\nMinProtocol = TLSv1.3\n"
        f"Groups = {_check(group, 'group')}\n"
        f"SignatureAlgorithms = {_check(SIGALGS.get(sig, sig), 'signature algorithm')}\n"
    )
    fd, path = tempfile.mkstemp(prefix="pqc-", suffix=".cnf")   # mode 0600
    with os.fdopen(fd, "w") as fh:
        fh.write(cnf)
    os.environ["OPENSSL_CONF"] = path


def _pinned_context_class():
    import ssl

    class PinnedNameContext(ssl.SSLContext):
        """Client context that always checks the outstation's certificate name.

        pymodbus connects by IP address and passes that address as the TLS server name; the
        outstation certificate names rtu-001.pipeline.example. This keeps hostname verification
        on (check_hostname=True) and verifies against the certificate's DNS name instead.
        """

        def wrap_bio(self, incoming, outgoing, server_side=False, server_hostname=None, session=None):
            return super().wrap_bio(incoming, outgoing, server_side=server_side,
                                    server_hostname=None if server_side else SERVER_NAME, session=session)

        def wrap_socket(self, sock, server_side=False, do_handshake_on_connect=True,
                        suppress_ragged_eofs=True, server_hostname=None, session=None):
            return super().wrap_socket(sock, server_side=server_side,
                                       do_handshake_on_connect=do_handshake_on_connect,
                                       suppress_ragged_eofs=suppress_ragged_eofs,
                                       server_hostname=None if server_side else SERVER_NAME, session=session)
    return PinnedNameContext


def _PinnedNameContext(protocol):
    return _pinned_context_class()(protocol)


def context(role: str, sig: str, certdir: str = None, tickets: int = 0):
    """role: 'server' (RTU) or 'client' (master). Mutual TLS 1.3.

    tickets: session tickets the server sends. Default 0, as in OpenDNP3 and the paper's
    full-handshake runs: with mutual TLS each stateless ticket carries the client certificate.
    """
    import ssl
    if ssl.OPENSSL_VERSION_INFO < (3, 5):
        raise RuntimeError(f"{ssl.OPENSSL_VERSION}: ML-KEM / ML-DSA need OpenSSL >= 3.5 "
                           "(set LD_LIBRARY_PATH to its lib directory)")
    d = pathlib.Path(certdir or ROOT / "certs") / sig
    if role == "server":
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.verify_mode = ssl.CERT_REQUIRED
        ctx.num_tickets = tickets
    else:
        ctx = _PinnedNameContext(ssl.PROTOCOL_TLS_CLIENT)  # verifies the chain and the host name
    ctx.minimum_version = ssl.TLSVersion.TLSv1_3
    ctx.load_cert_chain(d / f"{role}-chain.pem", d / f"{role}.key")
    ctx.load_verify_locations(d / "root.pem")
    return ctx



def openssl_version() -> str:
    import ssl
    return ssl.OPENSSL_VERSION

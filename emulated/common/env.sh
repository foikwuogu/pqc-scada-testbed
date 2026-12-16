# shellcheck shell=bash
# Source this before building or running anything: puts the PQC OpenSSL first.
#   source common/env.sh
# PQC_OQS=0 (default): OpenSSL 3.5's own ML-KEM/ML-DSA only. All published results use this.
# PQC_OQS=1: also load oqs-provider (composite p256_mldsa44, x25519_mlkem512, ...). Adds ~15 ms
#            per TLS context and a ~60-entry default signature list, so leave it off for timing runs.
export PQC_PREFIX=${PQC_PREFIX:-/opt/pqc}
export PATH="$PQC_PREFIX/bin:$PATH"
export LD_LIBRARY_PATH="$PQC_PREFIX/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
if [ "${PQC_OQS:-0}" = 1 ]; then
  export OPENSSL_CONF="$PQC_PREFIX/ssl/openssl-pqc.cnf"
else
  export OPENSSL_CONF="$PQC_PREFIX/ssl/openssl-native.cnf"
fi
export OPENSSL_MODULES="$PQC_PREFIX/lib/ossl-modules"

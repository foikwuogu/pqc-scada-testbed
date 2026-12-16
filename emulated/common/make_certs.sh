#!/usr/bin/env bash
# One small PKI per signature algorithm, shared by the handshake benchmark and DNP3/Modbus:
#   <out>/<alg>/ca.crt            self-signed root, same algorithm as the leaves (pre-installed on both ends)
#   <out>/<alg>/server.crt/.key   RTU / outstation (TLS server)
#   <out>/<alg>/client.crt/.key   master (TLS client; mutual TLS as IEC 62351-3 requires)
# Usage: common/make_certs.sh [outdir=certs]
#   ALGS="ecdsa-p256 mldsa44 mldsa65"   (also mldsa87, ed25519, p256_mldsa44 = composite, needs oqs-provider)
#   SAN_EXTRA="IP:192.168.1.20"          add your own RTU/master addresses (Modbus/TLS checks the RTU's IP)
#   OQS_NAMES=1                          oqs-provider algorithm names (OpenSSL 3.4 + oqs-provider backend)
# Default SANs cover the namespace testbed (10.9.0.1/.2) and 10.10.0.1/.2 for two lab hosts (an assumption).
set -euo pipefail
OUT=${1:-certs}
OPENSSL=${OPENSSL:-${PQC_PREFIX:-/opt/pqc}/bin/openssl}
[ -x "$OPENSSL" ] || OPENSSL=openssl
ALGS=${ALGS:-"ecdsa-p256 mldsa44 mldsa65"}
DAYS=${DAYS:-3650}
SAN="DNS:localhost,IP:127.0.0.1,IP:10.9.0.1,IP:10.9.0.2,IP:10.10.0.1,IP:10.10.0.2${SAN_EXTRA:+,$SAN_EXTRA}"

genkey() {  # alg file
  case $1 in
    ecdsa-p256)   "$OPENSSL" genpkey -algorithm EC -pkeyopt ec_paramgen_curve:P-256 -out "$2" ;;
    ed25519)      "$OPENSSL" genpkey -algorithm ED25519 -out "$2" ;;
    mldsa44|mldsa65|mldsa87)
      if [ -n "${OQS_NAMES:-}" ]; then "$OPENSSL" genpkey -algorithm "$1" -out "$2"
      else "$OPENSSL" genpkey -algorithm "ML-DSA-${1#mldsa}" -out "$2"; fi ;;
    p256_mldsa44) "$OPENSSL" genpkey -algorithm p256_mldsa44 -out "$2" ;;
    *) echo "unknown algorithm $1" >&2; exit 1 ;;
  esac
}

for alg in $ALGS; do
  d="$OUT/$alg"; mkdir -p "$d"
  DGST=(); [ "$alg" = ecdsa-p256 ] && DGST=(-sha256)   # ML-DSA/EdDSA sign the message directly
  genkey "$alg" "$d/ca.key"
  "$OPENSSL" req -x509 -new -key "$d/ca.key" ${DGST[@]+"${DGST[@]}"} -out "$d/ca.crt" -days $DAYS \
    -subj "/O=PQC SCADA testbed/CN=Testbed Root CA ($alg)" \
    -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=critical,keyCertSign,cRLSign"
  for role in server client; do
    genkey "$alg" "$d/$role.key"
    if [ $role = server ]; then cn="rtu01.testbed.local"; eku=serverAuth
    else cn="master01.testbed.local"; eku=clientAuth; fi
    "$OPENSSL" req -new -key "$d/$role.key" -out "$d/$role.csr" -subj "/O=PQC SCADA testbed/CN=$cn"
    printf "basicConstraints=critical,CA:FALSE\nkeyUsage=critical,digitalSignature\nextendedKeyUsage=%s\nsubjectAltName=DNS:%s,%s\n" \
      "$eku" "$cn" "$SAN" > "$d/$role.ext"
    "$OPENSSL" x509 -req -in "$d/$role.csr" -CA "$d/ca.crt" -CAkey "$d/ca.key" -CAcreateserial ${DGST[@]+"${DGST[@]}"} \
      -days $DAYS -out "$d/$role.crt" -extfile "$d/$role.ext" 2>/dev/null
    rm -f "$d/$role.csr" "$d/$role.ext"
  done
  "$OPENSSL" verify -CAfile "$d/ca.crt" "$d/server.crt" "$d/client.crt" >/dev/null
  printf "%-12s DER bytes: root %5d, server leaf %5d, client leaf %5d\n" "$alg" \
    "$("$OPENSSL" x509 -in "$d/ca.crt" -outform DER | wc -c)" \
    "$("$OPENSSL" x509 -in "$d/server.crt" -outform DER | wc -c)" \
    "$("$OPENSSL" x509 -in "$d/client.crt" -outform DER | wc -c)"
done

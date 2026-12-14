#!/usr/bin/env bash
# Phase A: real TLS 1.3 handshakes over in-memory transport. Writes data/raw/phaseA_handshakes.jsonl
# and data/raw/cert_sizes.jsonl, plus data/raw/ENVIRONMENT.txt describing the machine and library.
set -euo pipefail
cd "$(dirname "$0")/.."
ITERS="${ITERS:-200}"
SIGS="${SIGS:-rsa2048 ecdsa-p256 mldsa44 mldsa65}"
GROUPS_="${GROUPS_:-x25519 secp256r1 X25519MLKEM768 SecP256r1MLKEM768 MLKEM512 MLKEM768 MLKEM1024}"
OUT=data/raw/phaseA_handshakes.jsonl; : > "$OUT"; : > data/raw/cert_sizes.jsonl
for s in $SIGS; do ./bin/pqbench certs --dir certs --sig "$s" >> data/raw/cert_sizes.jsonl; done
for s in $SIGS; do for g in $GROUPS_; do for t in stateless stateful; do for m in 1 0; do
  ./bin/pqbench mem --dir certs --sig "$s" --group "$g" --iters "$ITERS" --mtls "$m" --ticket-mode "$t" >> "$OUT"
done; done; done; echo "done $s"; done
{
  echo "date_utc: $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  echo "kernel: $(uname -srm)"
  echo "cpu: $(grep -m1 'model name' /proc/cpuinfo | cut -d: -f2- | sed 's/^ //')"
  echo "cpus: $(nproc)"
  echo "openssl_library: $(ldd bin/pqbench | grep -o '/[^ ]*libssl[^ ]*' | head -1)"
  echo "iterations_per_config: $ITERS (plus 5 warm-up pairs discarded)"
} > data/raw/ENVIRONMENT.txt
wc -l "$OUT"

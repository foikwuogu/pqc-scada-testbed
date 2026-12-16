#!/usr/bin/env bash
# Make the PKI for the real SCADA stacks: `bin/pqbench certs` (root -> intermediate -> leaf, as in
# Phases A and B) plus chain files (leaf + intermediate) and private keys readable only by the owner.
# Usage: scada/prep_certs.sh [CERTDIR] [SIG ...]     default: certs ecdsa-p256 mldsa44 mldsa65
set -euo pipefail
cd "$(dirname "$0")/.."
DIR="${1:-certs}"; shift || true
SIGS="${*:-ecdsa-p256 mldsa44 mldsa65}"
[ -x bin/pqbench ] || { echo "build first: make" >&2; exit 1; }
for s in $SIGS; do
  [ -f "$DIR/$s/server.key" ] || ./bin/pqbench certs --dir "$DIR" --sig "$s" > /dev/null
  for r in server client; do cat "$DIR/$s/$r.pem" "$DIR/$s/inter.pem" > "$DIR/$s/$r-chain.pem"; done
  chmod 600 "$DIR/$s/"*.key
done
echo "certificates ready in $DIR/ for: $SIGS"

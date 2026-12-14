#!/usr/bin/env bash
# CPU sensitivity (modeled): how much slower could the outstation and master CPUs be before
# handshake computation, rather than the link, sets the time to the first secured poll?
# Re-runs the loss-free model with every measured cpu_us multiplied by 1, 10 and 50.
# Writes data/processed/cpu_sensitivity.csv.
set -euo pipefail
cd "$(dirname "$0")/.."
S=data/processed/scenarios.txt; T=$(mktemp)
grep -E '^(ecdsa-p256|mldsa44|mldsa65)\|(x25519|X25519MLKEM768|MLKEM768)\|full\|stateless\|mtls1\|dnp3 |^mldsa44\|X25519MLKEM768\|resumed\|stateful\|mtls1\|dnp3 ' "$S" > "$T"
{ echo "cpu_scale,scenario,profile,t0_ms"
  for k in 1 10 50; do
    ./bin/linksim "$T" code/link_profiles.csv 0 1 "$k" | tail -n +2 | awk -F, -v k="$k" '{print k","$1","$2","$12}'
  done; } > data/processed/cpu_sensitivity.csv
rm -f "$T"; echo "rows: $(($(wc -l < data/processed/cpu_sensitivity.csv) - 1))"

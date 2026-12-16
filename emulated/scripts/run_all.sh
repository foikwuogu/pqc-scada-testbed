#!/usr/bin/env bash
# One command for the whole experiment: certificates, handshake matrix, DNP3/Modbus runs,
# summaries, figures and the Zenodo data package.
#   sudo -E scripts/run_all.sh            # full run, ~3 h on 4 vCPUs (the 12.5 kHz radio dominates)
#   sudo -E QUICK=1 scripts/run_all.sh    # ~10 min smoke run with few samples (not for publication)
#   OUT=results/run2 sudo -E scripts/run_all.sh
# Design (see README "Method"): low-latency profiles run first, alone or with little parallelism,
# because CPU contention on the host shows up directly in their 10-50 ms timings. Narrowband radio
# and GEO cells are dominated by serialisation and propagation delay, so they run in parallel.
set -euo pipefail
cd "$(dirname "$0")/.."
source common/env.sh
[ "$(id -u)" = 0 ] || { echo "needs root for network namespaces: sudo -E $0" >&2; exit 1; }
OUT=${OUT:-results}
PY=${PQC_PY:-.venv/bin/python}
FAST=microwave_licensed,private_lte,lte_public,lte450
SLOW=radio900_25k,radio_12k5,satellite_geo
[ -f certs/mldsa65/server.crt ] || common/make_certs.sh certs
if [ -n "$(ls -A "$OUT/handshake" "$OUT/scada" 2>/dev/null)" ] && [ -z "${APPEND:-}" ]; then
  echo "$OUT/handshake or $OUT/scada is not empty. Move it away (or APPEND=1 to add to it)." >&2; exit 1
fi
mkdir -p "$OUT/handshake" "$OUT/scada"
HS="$PY handshake/run_bench.py --out $OUT/handshake"
SC="$PY scada/run_scada.py --out $OUT/scada"
log() { echo "== $(date -u +%H:%M:%SZ) $*"; }

variants() {   # decided when the phase starts, so a backend built meanwhile is included
  local v=baseline,resume,fullchain,nagle,initcwnd20
  [ -x handshake/src/hs_bench34 ] && [ -f certs-oqs34/mldsa65/server.crt ] && v=$v,ossl34
  echo $v
}

if [ -n "${QUICK:-}" ]; then
  log "quick run (few samples: checks the pipeline, not for publication)"
  $HS --profiles lte_public,radio900_25k --sweep 0,5 --n 5 --n-slow 3 --n-sweep 3 --n-sweep-slow 2 --jobs 4 --split-kem
  $SC --profiles lte_public,radio900_25k --sweep 0,5 --connects 2 --jobs 6
  $HS --profiles lte_public --variants "$(variants)" --n 3 --kems x25519,x25519mlkem768 --jobs 6
else
  # at least 30 repetitions per test case everywhere (design document, section 3)
  log "1/6 handshake, low-latency links, nominal loss (one cell at a time, 100 per combination)"
  $HS --profiles $FAST --sweep '' --n 100 --jobs 1
  log "2/6 handshake, low-latency links, loss sweep (30 per combination)"
  $HS --profiles $FAST --no-nominal --n-sweep 30 --jobs 4 --split-kem
  log "3/6 DNP3 + Modbus, low-latency links, nominal loss (30 connections per combination)"
  $SC --profiles $FAST --sweep '' --jobs 3
  log "4/6 DNP3 + Modbus, low-latency links, loss sweep"
  $SC --profiles $FAST --no-nominal --jobs 6
  log "5/6 handshake + DNP3/Modbus, narrowband radio and GEO, nominal + sweep (in parallel)"
  $HS --profiles $SLOW --n-slow 30 --n 30 --n-sweep-slow 30 --n-sweep 30 --n-profile radio_12k5=40 \
      --split-kem --jobs 20 &
  hs=$!
  $SC --profiles $SLOW --jobs 20 &
  sc=$!
  wait $hs; wait $sc
  V=$(variants)
  log "6/6 mitigations and backends ($V), nominal loss"
  $HS --profiles $FAST --variants "$V" --n 50 --jobs 1
  $HS --profiles $SLOW --variants "$V" --n-slow 30 --n 30 --split-kem --jobs 24
fi
log "summaries, figures, data package"
$PY handshake/summarize.py "$OUT/handshake"
$PY scada/summarize_scada.py "$OUT/scada"
$PY analysis/make_figures.py --results "$OUT" --out "$OUT/figures"
scripts/package_zenodo.sh "$OUT"
log "done: $OUT"

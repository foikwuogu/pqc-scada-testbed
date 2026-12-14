#!/usr/bin/env bash
# Phase A (modeled): run every scenario over every link profile and loss rate.
# Writes data/processed/linkmodel.csv. Two worker processes; results are deterministic
# (seeded per profile, loss rate and run), so the split does not change any number.
set -euo pipefail
cd "$(dirname "$0")/.."
LOSSES="${LOSSES:-0,0.005,0.01,0.02,0.05,0.10}"
RUNS="${RUNS:-2000}"
CPU_SCALE="${CPU_SCALE:-1}"
S=data/processed/scenarios.txt
n=$(wc -l < "$S"); half=$(( (n + 1) / 2 ))
head -n "$half" "$S" > /tmp/scen_a.txt; tail -n +"$((half + 1))" "$S" > /tmp/scen_b.txt
./bin/linksim /tmp/scen_a.txt code/link_profiles.csv "$LOSSES" "$RUNS" "$CPU_SCALE" > /tmp/lm_a.csv &
./bin/linksim /tmp/scen_b.txt code/link_profiles.csv "$LOSSES" "$RUNS" "$CPU_SCALE" > /tmp/lm_b.csv &
wait
{ cat /tmp/lm_a.csv; tail -n +2 /tmp/lm_b.csv; } > data/processed/linkmodel.csv
echo "rows: $(($(wc -l < data/processed/linkmodel.csv) - 1))"

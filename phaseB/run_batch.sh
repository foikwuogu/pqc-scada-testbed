#!/usr/bin/env bash
# Run cells from phaseB/cells.txt in order, skipping finished ones, within a time budget.
# A cell's rows are appended to OUT only when the whole cell finishes.
# Usage: phaseB/run_batch.sh OUT.jsonl BUDGET_SECONDS
cd "$(dirname "$0")/.." || exit 1
OUT="$1"; BUDGET="${2:-160}"; START=$(date +%s); mkdir -p phaseB/done
declare -A PER=( [lte-cat1]=1 [leo]=1 [private-lte]=1 [microwave-licensed]=1 [lte450]=1 [lte-m]=2 [geo-vsat]=4 [radio-19k2]=20 [radio-9k6]=40 )
n=0
while read -r P L S G R T N; do
  key="$P-$L-$S-$G-$R-$T"; [ -f "phaseB/done/$key" ] && continue
  per=${PER[$P]}; [ "$R" = 1 ] && per=$(( per / 3 + 1 ))
  est=$(( N * per )); el=$(( $(date +%s) - START ))
  if [ $(( el + est )) -gt "$BUDGET" ]; then [ "$n" -eq 0 ] && N=$(( (BUDGET) / per )); [ "$n" -gt 0 ] && break; [ "$N" -lt 1 ] && N=1; fi
  tmp=$(mktemp)
  if PQ_TIMEOUT_MS=75000 phaseB/run_cell_userns.sh "$P" "$L" "$S" "$G" "$R" "$T" "$N" "$tmp"; then cat "$tmp" >> "$OUT"; touch "phaseB/done/$key"; fi
  rm -f "$tmp"; n=$((n+1))
done < phaseB/cells.txt
echo "cells run this call: $n; done total: $(ls phaseB/done | wc -l) / $(wc -l < phaseB/cells.txt)"

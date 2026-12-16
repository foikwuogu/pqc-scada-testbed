#!/usr/bin/env bash
# Like run_batch.sh, but keyed by line number so a cell may be split over several lines
# (to fit time slices). Usage: phaseB/run_batch_lines.sh CELLS OUT.jsonl BUDGET_SECONDS
cd "$(dirname "$0")/.." || exit 1
CELLS="$1"; OUT="$2"; BUDGET="${3:-160}"; START=$(date +%s); D="phaseB/done_$(basename "$CELLS" .txt)"; mkdir -p "$D"
declare -A PER=( [lte-cat1]=1 [leo]=1 [private-lte]=1 [microwave-licensed]=1 [lte450]=1 [lte-m]=2 [geo-vsat]=4 [radio-19k2]=20 [radio-9k6]=38 )
i=0; n=0
while read -r P L S G R T N; do
  i=$((i+1)); [ -z "$P" ] && continue; [ -f "$D/$i" ] && continue
  per=${PER[$P]}; [ "$R" = 1 ] && per=$(( per / 3 + 1 )); [ "$S" = ecdsa-p256 ] && per=$(( per / 4 + 1 ))
  el=$(( $(date +%s) - START )); [ "$n" -gt 0 ] && [ $(( el + N * per )) -gt "$BUDGET" ] && break
  tmp=$(mktemp)
  if PQ_TIMEOUT_MS=75000 phaseB/run_cell_userns.sh "$P" "$L" "$S" "$G" "$R" "$T" "$N" "$tmp"; then cat "$tmp" >> "$OUT"; touch "$D/$i"; fi
  rm -f "$tmp"; n=$((n+1))
done < "$CELLS"
echo "lines run: $n; done: $(ls "$D" | wc -l) / $(grep -c . "$CELLS")"

#!/usr/bin/env bash
# Run up to J not-yet-done lines of CELLS at once, each in its own unprivileged network
# namespace pair (cells do not share links). Results go to phaseB/parts_<cells>/<line>.jsonl.
# Usage: phaseB/run_parallel_lines.sh CELLS J
cd "$(dirname "$0")/.." || exit 1
CELLS="$1"; J="${2:-4}"; B="$(basename "$CELLS" .txt)"; D="phaseB/done_$B"; O="phaseB/parts_$B"; mkdir -p "$D" "$O"
i=0; k=0
while read -r P L S G R T N; do
  i=$((i+1)); [ -z "$P" ] && continue; [ -f "$D/$i" ] && continue; [ "$k" -ge "$J" ] && break
  ( tmp=$(mktemp); if PQ_TIMEOUT_MS=75000 phaseB/run_cell_userns.sh "$P" "$L" "$S" "$G" "$R" "$T" "$N" "$tmp"; then mv "$tmp" "$O/$i.jsonl"; touch "$D/$i"; else rm -f "$tmp"; fi ) &
  k=$((k+1))
done < "$CELLS"
wait; echo "started $k; done $(ls "$D" | wc -l) / $(grep -c . "$CELLS")"

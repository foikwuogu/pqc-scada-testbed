#!/usr/bin/env bash
# Run the Phase C cells in CELLS (default scada/cells.txt) one after another, resumably: a finished
# line is marked in scada/done_<cells>/ and skipped next time. Rows go to OUT.
# Usage: scada/run_matrix.sh OUT.jsonl [CELLS]
#   PQ_SHAPE=0 scada/run_matrix.sh data/raw/phaseC_loopback.jsonl scada/cells_loopback.txt   (no netem)
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$1"; CELLS="${2:-scada/cells.txt}"
# PQ_DONE_DIR moves the markers (the Docker container keeps them in data/, which survives the container)
D="${PQ_DONE_DIR:-scada}/done_$(basename "$CELLS" .txt)"; mkdir -p "$D"
i=0
while read -r PROTO P L S G N; do
  i=$((i + 1)); [ -z "${PROTO:-}" ] && continue; [ -f "$D/$i" ] && continue
  tmp=$(mktemp)
  if scada/run_cell_userns.sh "$PROTO" "$P" "$L" "$S" "$G" "$N" "$tmp" < /dev/null; then cat "$tmp" >> "$OUT"; touch "$D/$i"; fi
  rm -f "$tmp"; echo "line $i: $PROTO $P loss=$L $S $G"
done < "$CELLS"
echo "done: $(find "$D" -type f | wc -l) / $(grep -c . "$CELLS") lines"

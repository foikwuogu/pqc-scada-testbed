#!/usr/bin/env bash
# Run phaseB/cells_emu.txt through phaseB/run_cell_linkemu.sh, several jobs at once, resumable.
# Needs root (run it in the Docker container: docker compose run --rm testbed emu-matrix).
# Usage: phaseB/run_emu_matrix.sh OUT.jsonl [CELLS] [PARALLEL]
# Each job writes its own part file; finished parts are concatenated into OUT in file order.
set -euo pipefail
cd "$(dirname "$0")/.."
OUT="$1"; CELLS="${2:-phaseB/cells_emu.txt}"; PAR="${3:-${PQ_PARALLEL:-12}}"
PARTS="data/raw/parts_$(basename "${OUT%.jsonl}")"; mkdir -p "$PARTS" /run/netns
job() {
  local i="$1"; shift
  local p; p="$PARTS/$(printf %04d "$i").jsonl"
  [ -s "$p" ] && [ "$(wc -l < "$p")" -ge "$5" ] && return 0
  rm -f "$p.tmp"
  if PQ_DUPLEX="$6" PQ_BURST="$7" PQ_TURN_MS="$8" PQ_AIRLOSS="$9" PQ_CC="${10:-cubic}" PQ_SYSCTL="${11:-}" PQ_SEED=$((1000 + i)) \
     phaseB/run_cell_linkemu.sh "$1" "$2" "$3" "$4" "$5" "$p.tmp" < /dev/null; then mv "$p.tmp" "$p"
  else echo "job $i failed: $*" >&2; fi
}
export -f job; export PARTS
grep -v '^#' "$CELLS" | grep -n . | sed 's/:/ /' | xargs -P "$PAR" -L 1 bash -c 'job "$@"' _
n=$(grep -vc '^#' "$CELLS"); have=$(find "$PARTS" -name '*.jsonl' | wc -l)
echo "jobs done: $have / $n"
cat "$PARTS"/*.jsonl > "$OUT"; echo "wrote $(wc -l < "$OUT") rows to $OUT"

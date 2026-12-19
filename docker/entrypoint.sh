#!/usr/bin/env bash
# Commands of the test bed container (docker compose run --rm testbed <command> ...):
#   help                                  this text
#   check                                 is netem usable here? (scada/check_env.sh)
#   smoke                                 18 real DNP3 / Modbus connections on loopback, no netem
#   netem-smoke                           6 short cells over shaped links (private LTE, LTE 450, 1% loss)
#   cell PROTO PROFILE LOSS SIG GROUP N   one Phase C cell, rows appended to data/raw/phaseC_<host>.jsonl
#   matrix [CELLS]                        the whole plan (default scada/cells.txt), resumable
#   summarize                             data/raw/phaseC_<host>.jsonl -> data/processed/phaseC_summary.csv
#   emu-cell PROFILE LOSS SIG GROUP N     one cell over the half-duplex / burst-loss emulator -> data/raw/emu_<host>.jsonl
#                                         (PQ_DUPLEX, PQ_BURST, PQ_TURN_MS, PQ_AIRLOSS: see phaseB/run_cell_linkemu.sh)
#   emu-matrix [CELLS] [PARALLEL]         phaseB/cells_emu.txt (145 jobs, about 1-2 h), resumable
#   bash | any other command              run it inside the container
set -euo pipefail
cd /testbed
mkdir -p data/raw data/processed
HOSTTAG="${PQ_HOST:-docker-$(uname -m)}"
OUT="data/raw/phaseC_${HOSTTAG}.jsonl"
export PQ_DONE_DIR=data/raw/phaseC_progress_${HOSTTAG}
cmd="${1:-help}"; [ $# -gt 0 ] && shift
case "$cmd" in
  help|-h|--help) sed -n '2,13p' "$0" | sed 's/^# \{0,1\}//' ;;
  check) exec scada/check_env.sh ;;
  smoke)
    printf '%s\n' "dnp3 loopback 0 ecdsa-p256 x25519 3" "dnp3 loopback 0 mldsa44 X25519MLKEM768 3" \
      "dnp3 loopback 0 mldsa65 MLKEM768 3" "modbus loopback 0 ecdsa-p256 x25519 3" \
      "modbus loopback 0 mldsa44 X25519MLKEM768 3" "modbus loopback 0 mldsa65 MLKEM768 3" > /tmp/smoke.txt
    rm -f /tmp/smoke.jsonl; PQ_DONE_DIR=/tmp PQ_SHAPE=0 PQ_POLLS=2 scada/run_matrix.sh /tmp/smoke.jsonl /tmp/smoke.txt
    rm -rf /tmp/done_smoke
    python3 scada/summarize.py /tmp/smoke.jsonl --out /tmp/smoke.csv ;;
  netem-smoke)
    scada/check_env.sh > /dev/null || { scada/check_env.sh; exit 1; }
    printf '%s\n' "dnp3 private-lte 1 ecdsa-p256 x25519 3" "dnp3 private-lte 1 mldsa44 X25519MLKEM768 3" \
      "dnp3 lte450 1 mldsa65 MLKEM768 3" "modbus private-lte 1 ecdsa-p256 x25519 3" \
      "modbus private-lte 1 mldsa44 X25519MLKEM768 3" "modbus lte450 1 mldsa65 MLKEM768 3" > /tmp/nsmoke.txt
    rm -f /tmp/nsmoke.jsonl; PQ_DONE_DIR=/tmp PQ_POLLS=2 scada/run_matrix.sh /tmp/nsmoke.jsonl /tmp/nsmoke.txt
    rm -rf /tmp/done_nsmoke
    python3 scada/summarize.py /tmp/nsmoke.jsonl --out /tmp/nsmoke.csv ;;
  cell)
    [ $# -eq 6 ] || { echo "usage: cell PROTO PROFILE LOSS SIG GROUP N" >&2; exit 2; }
    scada/run_cell_userns.sh "$@" "$OUT"; echo "appended to $OUT" ;;
  matrix) scada/run_matrix.sh "$OUT" "${1:-scada/cells.txt}" ;;
  summarize) python3 scada/summarize.py "${@:-$OUT}" ;;
  emu-cell)
    [ $# -eq 5 ] || { echo "usage: emu-cell PROFILE LOSS SIG GROUP N" >&2; exit 2; }
    mkdir -p /run/netns; phaseB/run_cell_linkemu.sh "$@" "data/raw/emu_${HOSTTAG}.jsonl"; echo "appended to data/raw/emu_${HOSTTAG}.jsonl" ;;
  emu-matrix) mkdir -p /run/netns; phaseB/run_emu_matrix.sh "data/raw/emu_${HOSTTAG}.jsonl" "${1:-phaseB/cells_emu.txt}" "${2:-12}" ;;
  *) exec "$cmd" "$@" ;;
esac

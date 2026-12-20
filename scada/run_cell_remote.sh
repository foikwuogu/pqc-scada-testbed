#!/usr/bin/env bash
# Phase C across a REAL link between two hosts: a laptop and a Raspberry Pi on Ethernet, two
# network namespaces joined by a srsRAN virtual LTE link, or two machines on a cabled LTE /
# 450 MHz radio link (docs/HARDWARE_GUIDE.md). Unlike run_cell_userns.sh this script makes no
# namespaces and no netem queues: the link is whatever joins the two hosts. To put an emulated
# profile on a wired link, shape it first with phaseB/shape_host.sh on both hosts.
# Both hosts must use the same PKI: copy one certs/ folder to the other (see the guide).
#
# Usage:
#   RTU / outstation (TLS server). Start it first; stop it with Ctrl+C (or kill) once the master is
#   done, and it appends one line with its CPU seconds and peak RSS:
#     scada/run_cell_remote.sh outstation PROTO PROFILE LOSS_PCT SIG GROUP OUT.jsonl
#   master (TLS client):
#     scada/run_cell_remote.sh master PROTO PROFILE LOSS_PCT SIG GROUP CONNECTS OUT.jsonl RTU_ADDRESS
#   PROTO    dnp3 | modbus
#   PROFILE  a free name for the real link, e.g. pi-ethernet, zmq-lte, b8-cabled, b31-cabled
#   LOSS_PCT the loss you added with netem (0 on an unshaped link)
#   e.g. Pi:     scada/run_cell_remote.sh outstation dnp3 b31-cabled 0 mldsa44 X25519MLKEM768 data/raw/phaseC_pi-rtu.jsonl
#        laptop: scada/run_cell_remote.sh master dnp3 b31-cabled 0 mldsa44 X25519MLKEM768 30 data/raw/phaseC_lab-master.jsonl 10.45.0.2
#
# The rows have the same fields and label (PROFILE|lossL) as run_cell_userns.sh, so scada/summarize.py
# reads both hosts' files together and joins the outstation's CPU / memory to the master's cell:
#   python3 scada/summarize.py data/raw/phaseC_lab-master.jsonl data/raw/phaseC_pi-rtu.jsonl --out data/processed/phaseC_hw_summary.csv
# Env: PQ_TIMEOUT_MS (per connect / request, default 60000), PQ_POLLS (polls per connection, default 5),
#      PQ_IFACE    master only: network interface whose kernel tx / rx byte counters are recorded as
#                  the bytes on the link (netem_bytes_fwd / _rev; they include any other traffic on it)
#      PQ_DNP3_PORT (default 20001), PQ_MODBUS_PORT (default 8802)
set -euo pipefail
cd "$(dirname "$0")/.."
usage() { sed -n '9,19p' "$0" | sed 's/^# \{0,1\}//' >&2; exit 2; }
[ $# -ge 1 ] || usage
ROLE="$1"; shift
case "$ROLE" in
  outstation) [ $# -eq 6 ] || usage; PROTO="$1"; P="$2"; L="$3"; SIG="$4"; GRP="$5"; OUT="$6" ;;
  master)     [ $# -eq 8 ] || usage; PROTO="$1"; P="$2"; L="$3"; SIG="$4"; GRP="$5"; N="$6"; OUT="$7"; RTU="$8"
              [[ "$N" =~ ^[0-9]+$ ]] || { echo "bad connection count $N" >&2; exit 2; }
              [[ "$RTU" =~ ^[A-Za-z0-9.:_-]+$ ]] || { echo "bad RTU address $RTU" >&2; exit 2; } ;;
  *) usage ;;
esac
case "$PROTO" in dnp3|modbus) ;; *) echo "PROTO must be dnp3 or modbus" >&2; exit 2 ;; esac
[[ "$L" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo "bad loss $L" >&2; exit 2; }
[[ "$P" =~ ^[A-Za-z0-9._-]+$ ]] || { echo "PROFILE may use letters, digits, . _ - only" >&2; exit 2; }
[ -f "certs/$SIG/server-chain.pem" ] || { echo "certs/$SIG/ missing: copy the same certs/ folder to both hosts (docs/HARDWARE_GUIDE.md)" >&2; exit 1; }
TMO="${PQ_TIMEOUT_MS:-60000}"; POLLS="${PQ_POLLS:-5}"
DPORT="${PQ_DNP3_PORT:-20001}"; MPORT="${PQ_MODBUS_PORT:-8802}"
mkdir -p "$(dirname "$OUT")"
WORK=$(mktemp -d); trap 'rm -rf "$WORK"' EXIT
TIMEP=(); [ -x /usr/bin/time ] && TIMEP=(/usr/bin/time -f "%U %S %M" -o "$WORK/time")
rd() { [ -s "$1" ] && awk 'END {printf "%.3f,%d", $1 + $2, $3}' "$1" || echo "null,null"; }

if [ "$ROLE" = outstation ]; then
  if [ "$PROTO" = dnp3 ]; then
    SRV=(./bin/dnp3-outstation --group "$GRP" --sig "$SIG" --port "$DPORT" --certdir certs)
  else
    SRV=(python3 scada/modbus/rtu.py --host 0.0.0.0 --port "$MPORT" --group "$GRP" --sig "$SIG" --certdir certs)
  fi
  # The server records its own PID so that it, not GNU time, is stopped; GNU time then still reports.
  "${TIMEP[@]}" sh -c 'echo $$ > "$0"; exec "$@"' "$WORK/srv.pid" "${SRV[@]}" > "$WORK/srv.log" 2>&1 &
  S=$!
  stop() { kill "$(cat "$WORK/srv.pid" 2>/dev/null)" 2>/dev/null || true; }
  trap stop INT TERM
  echo "outstation $PROTO $SIG $GRP listening on port $([ "$PROTO" = dnp3 ] && echo "$DPORT" || echo "$MPORT"); Ctrl+C when the master is done" >&2
  # A trapped signal interrupts wait before GNU time has written its report: wait again until it exits.
  while kill -0 "$S" 2>/dev/null; do wait "$S" 2>/dev/null || true; done
  trap - INT TERM
  IFS=, read -r SC SR <<< "$(rd "$WORK/time")"
  printf '{"outstation_cell":true,"label":"%s|loss%s","proto":"%s","sig":"%s","group":"%s","cpu_s_outstation":%s,"maxrss_kb_outstation":%s,"host":"%s","kernel":"%s"}\n' \
    "$P" "$L" "$PROTO" "$SIG" "$GRP" "$SC" "$SR" "$(uname -m)" "$(uname -r)" >> "$OUT"
  echo "outstation stopped: cpu_s=$SC maxrss_kb=$SR -> $OUT" >&2
  exit 0
fi

if [ "$PROTO" = dnp3 ]; then
  CLI=(./bin/dnp3-master --host "$RTU" --port "$DPORT" --group "$GRP" --sig "$SIG" --certdir certs
       --connects "$N" --polls "$POLLS" --timeout-ms "$TMO" --label "$P|loss$L")
else
  CLI=(python3 scada/modbus/master.py --host "$RTU" --port "$MPORT" --group "$GRP" --sig "$SIG" --certdir certs
       --connects "$N" --polls "$POLLS" --timeout "$((TMO / 1000))" --label "$P|loss$L")
fi
ctr() { cat "/sys/class/net/$PQ_IFACE/statistics/$1"; }
if [ -n "${PQ_IFACE:-}" ]; then
  [ -r "/sys/class/net/$PQ_IFACE/statistics/tx_bytes" ] || { echo "no interface $PQ_IFACE" >&2; exit 1; }
  TX0=$(ctr tx_bytes); RX0=$(ctr rx_bytes)
fi
# The master exits 2 when some connections failed: those rows ("ok": false) are part of the
# measurement, so they are kept. Any other non-zero exit is a setup error.
rc=0
"${TIMEP[@]}" "${CLI[@]}" 2> "$WORK/cli.err" | { grep '^{' || true; } | { grep -v '"summary"' || true; } >> "$OUT" || rc=$?
if [ "$rc" != 0 ] && [ "$rc" != 2 ]; then
  echo "master failed (exit $rc):" >&2; tail -5 "$WORK/cli.err" >&2; exit "$rc"
fi
FWDB=null; REVB=null
if [ -n "${PQ_IFACE:-}" ]; then FWDB=$(( $(ctr tx_bytes) - TX0 )); REVB=$(( $(ctr rx_bytes) - RX0 )); fi
IFS=, read -r CC CR <<< "$(rd "$WORK/time")"
printf '{"cell":true,"label":"%s|loss%s","proto":"%s","sig":"%s","group":"%s","connects":%s,"netem_bytes_fwd":%s,"netem_bytes_rev":%s,"cpu_s_master":%s,"maxrss_kb_master":%s,"cpu_s_outstation":null,"maxrss_kb_outstation":null,"host":"%s","kernel":"%s","link":"real","rtu":"%s"}\n' \
  "$P" "$L" "$PROTO" "$SIG" "$GRP" "$N" "$FWDB" "$REVB" "$CC" "$CR" "$(uname -m)" "$(uname -r)" "$RTU" >> "$OUT"
echo "master done: $N connections, exit $rc -> $OUT" >&2
exit 0

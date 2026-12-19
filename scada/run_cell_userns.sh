#!/usr/bin/env bash
# Phase C: one cell of REAL SCADA traffic (OpenDNP3 or pymodbus over post-quantum TLS 1.3) over
# real kernel TCP shaped by tc netem, in unprivileged user + network namespaces (no sudo).
# Same topology and shaping as phaseB/run_cell_userns.sh: master (TLS client) in namespace A,
# outstation / RTU (TLS server) in child namespace B, veth pair, netem on each egress with the
# profile's rate, one-way delay, loss and MTU = MSS + 52 (full duplex; see docs/LIMITATIONS.md).
#
# Usage: scada/run_cell_userns.sh PROTO PROFILE LOSS_PCT SIG GROUP CONNECTS OUT.jsonl
#   PROTO  dnp3 | modbus
#   e.g.   scada/run_cell_userns.sh dnp3 private-lte 1 mldsa44 X25519MLKEM768 30 data/raw/phaseC_me.jsonl
# Env: PQ_TIMEOUT_MS (per connect / request, default 60000), PQ_POLLS (polls per connection, default 5)
#      PQ_SHAPE=0  no veth / netem: both ends on 127.0.0.1 inside one private namespace (smoke test
#                  and CI; PROFILE is then only a label, use "loopback")
#
# Output: one JSON line per connection from the master (label = PROFILE|lossL), then one "cell" line
# with the bytes netem carried in each direction (tc -s), and CPU seconds and peak RSS of the
# master and the outstation (GNU time, when /usr/bin/time exists).
set -euo pipefail
cd "$(dirname "$0")/.."
# Shaped runs re-execute inside a private user + network namespace. Ubuntu 23.10 and later
# restrict unprivileged user namespaces by AppArmor; there, allow them with
#   sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0
# PQ_SHAPE=0 needs no namespace (loopback only).
# As root (a Linux host with sudo, or the --privileged Docker container in docker/) a plain network
# namespace is enough, so no user namespace is needed.
if [ "${PQ_INNER:-0}" != 1 ] && [ "${PQ_SHAPE:-1}" = 1 ]; then
  if [ "$(id -u)" = 0 ] && unshare -n true 2>/dev/null; then NS=(unshare -n)
  elif unshare -rn true 2>/dev/null; then NS=(unshare -rn)
  else
    echo "cannot create a network namespace: unprivileged user namespaces are not available (see the comment in $0), or run as root / in the Docker container (docs/RUN_ANYWHERE.md)" >&2; exit 1
  fi
  exec env PQ_INNER=1 "${NS[@]}" bash "$0" "$@"
fi
PROTO="$1"; P="$2"; L="$3"; SIG="$4"; GRP="$5"; N="$6"; OUT="$7"
TMO="${PQ_TIMEOUT_MS:-60000}"; POLLS="${PQ_POLLS:-5}"
case "$PROTO" in dnp3|modbus) ;; *) echo "PROTO must be dnp3 or modbus" >&2; exit 2 ;; esac
[[ "$L" =~ ^[0-9]+(\.[0-9]+)?$ ]] || { echo "bad loss $L" >&2; exit 2; }
[[ "$N" =~ ^[0-9]+$ ]] || { echo "bad connection count $N" >&2; exit 2; }
SHAPE="${PQ_SHAPE:-1}"
field() { awk -F, -v n="$P" -v c="$1" 'NR>1 && $1==n {print $c}' code/link_profiles.csv; }
if [ "$SHAPE" = 1 ]; then
  FWD=$(field 2); REV=$(field 3); OWD=$(field 4)
  [ -n "$FWD" ] || { echo "unknown profile $P" >&2; exit 1; }
  MTU=$(( $(field 5) + 52 ))
fi
[ -f "certs/$SIG/server-chain.pem" ] || scada/prep_certs.sh certs "$SIG" > /dev/null
WORK=$(mktemp -d); B=""
# On any exit, also stop namespace B's placeholder process (|| true: errexit is on in the trap too)
trap 'rm -rf "$WORK"; if [ -n "$B" ]; then kill "$B" 2>/dev/null || true; fi' EXIT
TIMEP=(); [ -x /usr/bin/time ] && TIMEP=(/usr/bin/time -f "%U %S %M" -o)

if [ "$SHAPE" = 1 ]; then
  ip link set lo up
  unshare -n sleep 100000 & B=$!
  sleep 0.2
  ip link add vm type veth peer name vo
  ip link set vo netns "$B"
  ip addr add 10.77.0.1/24 dev vm; ip link set vm mtu "$MTU" up
  nsenter -t "$B" -n sh -c "ip link set lo up; ip addr add 10.77.0.2/24 dev vo; ip link set vo mtu $MTU up"
  tc qdisc replace dev vm root netem rate "${FWD}bit" delay "${OWD}ms" loss "${L}%" limit 10000
  nsenter -t "$B" -n tc qdisc replace dev vo root netem rate "${REV}bit" delay "${OWD}ms" loss "${L}%" limit 10000
  HOST=10.77.0.2; INB=(nsenter -t "$B" -n)
else
  HOST=127.0.0.1; INB=()
fi

if [ "$PROTO" = dnp3 ]; then
  SRV=(./bin/dnp3-outstation --group "$GRP" --sig "$SIG" --port 20001 --certdir certs)
  CLI=(./bin/dnp3-master --host "$HOST" --port 20001 --group "$GRP" --sig "$SIG" --certdir certs
       --connects "$N" --polls "$POLLS" --timeout-ms "$TMO" --label "$P|loss$L")
else
  SRV=(python3 scada/modbus/rtu.py --host 0.0.0.0 --port 8802 --group "$GRP" --sig "$SIG" --certdir certs)
  CLI=(python3 scada/modbus/master.py --host "$HOST" --port 8802 --group "$GRP" --sig "$SIG" --certdir certs
       --connects "$N" --polls "$POLLS" --timeout "$((TMO / 1000))" --label "$P|loss$L")
fi
srv_time=(); cli_time=()
[ ${#TIMEP[@]} -gt 0 ] && srv_time=("${TIMEP[@]}" "$WORK/srv.time") && cli_time=("${TIMEP[@]}" "$WORK/cli.time")
# The server records its own PID so that it, not GNU time or nsenter, is stopped at the end.
"${INB[@]}" "${srv_time[@]}" sh -c 'echo $$ > "$0"; exec "$@"' "$WORK/srv.pid" "${SRV[@]}" > "$WORK/srv.log" 2>&1 &
S=$!
sleep "${PQ_SERVER_WAIT:-2}"
# The master exits 2 when some connections failed. Those connections are rows with "ok": false and
# are part of the measurement, so the cell is kept; any other non-zero exit (setup error) aborts it.
# (Before this, errexit dropped every cell with a failed connection and run_matrix.sh retried it.)
rc=0
"${cli_time[@]}" "${CLI[@]}" 2> "$WORK/cli.err" | { grep '^{' || true; } | { grep -v '"summary"' || true; } >> "$OUT" || rc=$?
if [ "$rc" != 0 ] && [ "$rc" != 2 ]; then
  echo "master failed (exit $rc):" >&2; tail -5 "$WORK/cli.err" >&2; exit "$rc"
fi
# Stop the outstation itself, so GNU time still writes its report, then wait for the wrapper.
kill "$(cat "$WORK/srv.pid" 2>/dev/null)" 2>/dev/null || true; wait "$S" 2>/dev/null || true
FWDB=null; REVB=null
if [ "$SHAPE" = 1 ]; then
  FWDB=$(tc -s qdisc show dev vm | awk '/Sent/ {print $2; exit}')
  REVB=$("${INB[@]}" tc -s qdisc show dev vo | awk '/Sent/ {print $2; exit}')
fi
rd() { [ -s "$1" ] && awk 'END {printf "%.3f,%d", $1 + $2, $3}' "$1" || echo "null,null"; }
IFS=, read -r CC CR <<< "$(rd "$WORK/cli.time")"; IFS=, read -r SC SR <<< "$(rd "$WORK/srv.time")"
printf '{"cell":true,"label":"%s|loss%s","proto":"%s","sig":"%s","group":"%s","connects":%s,"netem_bytes_fwd":%s,"netem_bytes_rev":%s,"cpu_s_master":%s,"maxrss_kb_master":%s,"cpu_s_outstation":%s,"maxrss_kb_outstation":%s,"host":"%s","kernel":"%s"}\n' \
  "$P" "$L" "$PROTO" "$SIG" "$GRP" "$N" "${FWDB:-null}" "${REVB:-null}" "$CC" "$CR" "$SC" "$SR" \
  "$(uname -m)" "$(uname -r)" >> "$OUT"
exit 0

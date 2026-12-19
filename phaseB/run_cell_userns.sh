#!/usr/bin/env bash
# Rootless Phase B: one measurement cell over real kernel TCP shaped by tc netem, using
# unprivileged user + network namespaces (no sudo needed; needs a kernel that allows
# unprivileged user namespaces, which Ubuntu and Debian do by default).
#
# Ubuntu 23.10+: unprivileged user namespaces need  sudo sysctl kernel.apparmor_restrict_unprivileged_userns=0
# Usage: phaseB/run_cell_userns.sh PROFILE LOSS_PCT SIG GROUP RESUME TICKETS ITERS OUT.jsonl
#   e.g. phaseB/run_cell_userns.sh radio-9k6 1 mldsa44 X25519MLKEM768 0 stateless 5 data/raw/phaseB_x.jsonl
#
# Topology: the master (TLS client) runs in namespace A; the outstation (TLS server) runs in a
# child namespace B; a veth pair joins them. Each end is shaped with netem in its egress
# direction (A->B forward rate, B->A reverse rate), with the profile's one-way delay, loss and
# MTU = MSS + 52. netem cannot emulate half duplex; compare.py compares with the full-duplex model.
set -euo pipefail
cd "$(dirname "$0")/.."
# As root (sudo, or the --privileged Docker container in docker/) a plain network namespace is enough.
if [ "${PQ_INNER:-0}" != 1 ]; then
  if [ "$(id -u)" = 0 ] && unshare -n true 2>/dev/null; then NS=(unshare -n)
  elif unshare -rn true 2>/dev/null; then NS=(unshare -rn)
  else
    echo "cannot create a network namespace: unprivileged user namespaces are not available (see the comment in $0), or run as root / in the Docker container (docs/RUN_ANYWHERE.md)" >&2; exit 1
  fi
  exec env PQ_INNER=1 "${NS[@]}" bash "$0" "$@"
fi
P="$1"; L="$2"; SIG="$3"; GRP="$4"; RES="$5"; TK="$6"; N="$7"; OUT="$8"
field() { awk -F, -v n="$P" -v c="$1" 'NR>1 && $1==n {print $c}' code/link_profiles.csv; }
FWD=$(field 2); REV=$(field 3); OWD=$(field 4); MTU=$(( $(field 5) + 52 ))
[ -n "$FWD" ] || { echo "unknown profile $P" >&2; exit 1; }
[ -d "certs/$SIG" ] || ./bin/pqbench certs --dir certs --sig "$SIG" > /dev/null

ip link set lo up
unshare -n sleep 100000 & B=$!
sleep 0.2
ip link add vm type veth peer name vo
ip link set vo netns "$B"
ip addr add 10.77.0.1/24 dev vm; ip link set vm mtu "$MTU" up
nsenter -t "$B" -n sh -c "ip link set lo up; ip addr add 10.77.0.2/24 dev vo; ip link set vo mtu $MTU up"
tc qdisc replace dev vm root netem rate "${FWD}bit" delay "${OWD}ms" loss "${L}%" limit 10000
nsenter -t "$B" -n tc qdisc replace dev vo root netem rate "${REV}bit" delay "${OWD}ms" loss "${L}%" limit 10000

nsenter -t "$B" -n ./bin/pqbench server --dir certs --sig "$SIG" --group "$GRP" --port 20000 --app dnp3 --ticket-mode "$TK" 2>/dev/null &
S=$!
sleep 0.5
./bin/pqbench client --dir certs --sig "$SIG" --group "$GRP" --host 10.77.0.2 --port 20000 --app dnp3 \
  --iters "$N" --resume "$RES" --timeout-ms "${PQ_TIMEOUT_MS:-90000}" --label "$P|loss$L|$TK" >> "$OUT"
kill "$S" "$B" 2>/dev/null || true

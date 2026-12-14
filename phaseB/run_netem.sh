#!/usr/bin/env bash
# Phase B on ONE Linux machine (laptop, VM, WSL2 with netem, or a single Raspberry Pi):
# two network namespaces joined by a veth pair, each end shaped with tc netem to a link
# profile, the outstation (TLS server) in one namespace and the SCADA master (TLS client)
# in the other. Real kernel TCP, real OpenSSL, real ML-KEM / ML-DSA.
#
# Usage (as root):  sudo phaseB/run_netem.sh [profiles] [loss rates] [iterations]
#   e.g.            sudo phaseB/run_netem.sh "radio-9k6 lte-m geo-vsat" "0 1 5" 30
# Output:           data/raw/phaseB_<hostname>_<date>.jsonl
#
# Notes
#  - netem shapes each direction separately; it cannot reproduce a half-duplex radio, so
#    the radio results here are a full-duplex lower bound (see docs/LIMITATIONS.md).
#  - Each connection is fresh (new TCP connection, new TLS handshake) unless resume=1.
set -euo pipefail
cd "$(dirname "$0")/.."
PROFILES="${1:-radio-9k6 radio-19k2 lte-m lte-cat1 geo-vsat leo}"
LOSSES="${2:-0 1 2 5}"
ITERS="${3:-30}"
CONFIGS="${CONFIGS:-ecdsa-p256:x25519 ecdsa-p256:X25519MLKEM768 mldsa44:X25519MLKEM768 mldsa65:X25519MLKEM768}"
OUT="data/raw/phaseB_$(hostname)_$(date -u +%Y%m%dT%H%MZ).jsonl"
[ "$(id -u)" = 0 ] || { echo "run as root (sudo)"; exit 1; }
command -v tc >/dev/null || { echo "install iproute2 (tc)"; exit 1; }
modprobe sch_netem 2>/dev/null || true
[ -x bin/pqbench ] || { echo "build first: make"; exit 1; }
for s in $(echo "$CONFIGS" | tr ' ' '\n' | cut -d: -f1 | sort -u); do
  [ -d "certs/$s" ] || ./bin/pqbench certs --dir certs --sig "$s" >/dev/null
done

cleanup() { ip netns del pqm 2>/dev/null || true; ip netns del pqo 2>/dev/null || true; pkill -f "pqbench server" 2>/dev/null || true; }
trap cleanup EXIT
cleanup
ip netns add pqm; ip netns add pqo
ip link add vm type veth peer name vo
ip link set vm netns pqm; ip link set vo netns pqo
ip -n pqm addr add 10.77.0.1/24 dev vm; ip -n pqo addr add 10.77.0.2/24 dev vo
ip -n pqm link set vm up; ip -n pqo link set vo up; ip -n pqm link set lo up; ip -n pqo link set lo up

field() { awk -F, -v n="$1" -v c="$2" 'NR>1 && $1==n {print $c}' code/link_profiles.csv; }
shape() { # profile loss%
  local p="$1" l="$2" fwd rev owd mtu
  fwd=$(field "$p" 2); rev=$(field "$p" 3); owd=$(field "$p" 4); mtu=$(( $(field "$p" 5) + 52 ))
  ip -n pqm link set vm mtu "$mtu"; ip -n pqo link set vo mtu "$mtu"
  # master -> outstation leaves vm; outstation -> master leaves vo
  ip netns exec pqm tc qdisc replace dev vm root netem rate "${fwd}bit" delay "${owd}ms" loss "${l}%" limit 10000
  ip netns exec pqo tc qdisc replace dev vo root netem rate "${rev}bit" delay "${owd}ms" loss "${l}%" limit 10000
}

PORT=20000
for cfg in $CONFIGS; do
  sig=${cfg%%:*}; grp=${cfg##*:}
  for res in 0 1; do
    for tk in stateless stateful; do
      [ "$res" = 0 ] && [ "$tk" = stateful ] && continue
      PORT=$((PORT + 1))
      ip netns exec pqo ./bin/pqbench server --dir certs --sig "$sig" --group "$grp" --port "$PORT" --app dnp3 --ticket-mode "$tk" 2>/dev/null &
      sleep 0.5
      for p in $PROFILES; do for l in $LOSSES; do
        shape "$p" "$l"
        ip netns exec pqm ./bin/pqbench client --dir certs --sig "$sig" --group "$grp" --host 10.77.0.2 --port "$PORT" \
          --app dnp3 --iters "$ITERS" --resume "$res" --timeout-ms 30000 --label "$p|loss$l|$tk" >> "$OUT"
        echo "done $sig $grp resume=$res $tk $p loss=$l%"
      done; done
      pkill -f "pqbench server.*--port $PORT" || true
    done
  done
done
echo "results: $OUT"

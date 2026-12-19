#!/usr/bin/env bash
# One Phase B cell over the user-space link emulator (emulated/common/linkemu.py) instead of
# tc netem. Real Linux TCP and real OpenSSL TLS 1.3 (bin/pqbench), as in Phase B, but the
# emulator can do what netem cannot: a half-duplex channel shared by both directions, a
# per-packet turnaround (keying) time, link-layer framing bytes, lost frames that still use
# airtime, and bursty (Gilbert) loss. It is an emulator, not a radio: no channel contention
# between stations, no link-layer ARQ, no real modem timing.
#
# Needs root (ip netns, /dev/net/tun): run inside the Docker container, e.g.
#   docker compose run --rm testbed hdcell radio-9k6 5 mldsa44 X25519MLKEM768 10
# Usage: phaseB/run_cell_linkemu.sh PROFILE LOSS_PCT SIG GROUP ITERS OUT.jsonl
# Environment (defaults in brackets):
#   PQ_DUPLEX   half | full            [the profile's half_duplex column]
#   PQ_BURST    mean loss-burst length in packets; 1 = independent loss   [1]
#   PQ_TURN_MS  per-packet turnaround / keying time, ms                   [0]
#   PQ_AIRLOSS  1 = a lost frame still uses airtime (like a radio), 0 = like netem   [1]
#   PQ_SEED     emulator loss seed                                         [cell hash]
#   PQ_CC       TCP congestion control in both namespaces                 [cubic, as in Phases B and C]
set -euo pipefail
cd "$(dirname "$0")/.."
P="$1"; L="$2"; SIG="$3"; GRP="$4"; N="$5"; OUT="$6"
PQB="${PQBENCH:-./bin/pqbench}"; CERTS="${PQ_CERTS:-certs}"
field() { awk -F, -v n="$P" -v c="$1" 'NR>1 && $1==n {print $c}' code/link_profiles.csv; }
FWD=$(field 2); REV=$(field 3); OWD=$(field 4); MSS=$(field 5); L2=$(field 6); HD=$(field 7)
[ -n "$FWD" ] || { echo "unknown profile $P" >&2; exit 1; }
DUP="${PQ_DUPLEX:-$([ "$HD" = 1 ] && echo half || echo full)}"
BURST="${PQ_BURST:-1}"; TURN="${PQ_TURN_MS:-0}"; AIR="${PQ_AIRLOSS:-1}"
SEED="${PQ_SEED:-$(printf '%s' "$P|$L|$SIG|$GRP|$DUP|$BURST|$TURN|$AIR" | cksum | cut -d' ' -f1)}"
[ -d "$CERTS/$SIG" ] || "$PQB" certs --dir "$CERTS" --sig "$SIG" > /dev/null

TAG="le$$"; TMP=$(mktemp -d)
cleanup() {
  [ -n "${S:-}" ] && kill "$S" 2>/dev/null || true
  [ -n "${E:-}" ] && kill "$E" 2>/dev/null && wait "$E" 2>/dev/null || true
  ip netns del "$TAG-cli" 2>/dev/null || true; ip netns del "$TAG-srv" 2>/dev/null || true
  rm -rf "$TMP"
}
trap cleanup EXIT
python3 - "$TMP/prof.json" <<PY
import json, sys
hd = "$DUP" == "half"
d = lambda bps: {"rate_kbit": bps / 1000.0, "delay_ms": $OWD, "jitter_ms": 0, "loss_pct": 0}
json.dump({"profiles": {"$P": {"master_to_rtu": d($FWD), "rtu_to_master": d($REV), "half_duplex": hd,
           "per_packet_overhead_ms": $TURN, "queue_bytes": 10000 * 1500, "l2_bytes": $L2,
           "loss_after_tx": "$AIR" == "1"}}}, open(sys.argv[1], "w"))
PY
ip netns add "$TAG-cli"; ip netns add "$TAG-srv"
ip -n "$TAG-cli" link set lo up; ip -n "$TAG-srv" link set lo up
python3 emulated/common/linkemu.py --cli-ns "$TAG-cli" --srv-ns "$TAG-srv" --profile "$TMP/prof.json" \
  --name "$P" --loss "$L" --ge-burst "$BURST" --seed "$SEED" --server-ports 20000 \
  --ready-file "$TMP/ready" 2> "$TMP/emu.log" &
E=$!
for _ in $(seq 50); do [ -f "$TMP/ready" ] && break; sleep 0.1; done
[ -f "$TMP/ready" ] || { cat "$TMP/emu.log" >&2; exit 1; }
MTU=$(( MSS + 52 ))
ip -n "$TAG-cli" addr add 10.9.0.1 peer 10.9.0.2 dev emu0; ip -n "$TAG-cli" link set emu0 up mtu "$MTU"
ip -n "$TAG-srv" addr add 10.9.0.2 peer 10.9.0.1 dev emu0; ip -n "$TAG-srv" link set emu0 up mtu "$MTU"
# congestion control: new namespaces inherit the host default, which need not be CUBIC
for ns in "$TAG-cli" "$TAG-srv"; do
  ip netns exec "$ns" sysctl -qw "net.ipv4.tcp_congestion_control=${PQ_CC:-cubic}" 2>/dev/null ||
    echo "warning: cannot set ${PQ_CC:-cubic} in $ns; using $(ip netns exec "$ns" sysctl -n net.ipv4.tcp_congestion_control)" >&2
done
CC=$(ip netns exec "$TAG-cli" sysctl -n net.ipv4.tcp_congestion_control)
# optional TCP variants for the sensitivity runs, per namespace (e.g. PQ_SYSCTL="net.ipv4.tcp_sack=0")
for kv in ${PQ_SYSCTL:-}; do
  ip netns exec "$TAG-cli" sysctl -qw "$kv"; ip netns exec "$TAG-srv" sysctl -qw "$kv"
done
ip netns exec "$TAG-srv" "$PQB" server --dir "$CERTS" --sig "$SIG" --group "$GRP" --port 20000 --app dnp3 \
  --ticket-mode stateless 2>/dev/null &
S=$!
sleep 0.5
LABEL="$P|loss$L|emu-$DUP|burst$BURST|turn$TURN|air$AIR|$CC${PQ_SYSCTL:+|$PQ_SYSCTL}"
ip netns exec "$TAG-cli" "$PQB" client --dir "$CERTS" --sig "$SIG" --group "$GRP" --host 10.9.0.2 --port 20000 \
  --app dnp3 --iters "$N" --resume 0 --timeout-ms "${PQ_TIMEOUT_MS:-90000}" --label "$LABEL" >> "$OUT"

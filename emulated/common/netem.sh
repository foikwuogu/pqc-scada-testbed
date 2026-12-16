#!/usr/bin/env bash
# Apply a link profile from profiles.json with real Linux tc netem.
# Use this on the Raspberry Pis (or any Linux host whose kernel has sch_netem).
# Each host shapes its own egress, so run it on both ends:
#
#   on the master Pi:  sudo common/netem.sh apply eth0 radio900_25k master [loss%]
#   on the RTU Pi:     sudo common/netem.sh apply eth0 radio900_25k rtu    [loss%]
#   either:            sudo common/netem.sh clear eth0
#   preview only:      common/netem.sh show radio900_25k rtu
#
# Mapping from profiles.json to netem:
#   delay_ms/jitter_ms -> "delay D J", rate_kbit -> "rate", loss_pct -> "loss",
#   per_packet_overhead_ms -> netem's rate PACKETOVERHEAD (converted to bytes),
#   queue_bytes -> "limit" in packets (queue_bytes/1500).
# Not reproducible with netem: half_duplex (both directions sharing one channel).
# linkemu.py models that; with netem the radio profiles are slightly optimistic.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
PROFILES=${PROFILES:-$ROOT/profiles.json}

netem_args() {  # profile side [loss]
  python3 - "$PROFILES" "$1" "$2" "${3:-}" <<'EOF'
import json, sys
f, name, side, loss = sys.argv[1:5]
p = json.load(open(f))["profiles"][name]
d = p["master_to_rtu" if side == "master" else "rtu_to_master"]
loss = float(loss) if loss else d.get("loss_pct", 0.0)
rate = d["rate_kbit"]
ovh_bytes = int(p.get("per_packet_overhead_ms", 0) * rate / 8)   # kbit/s * ms / 8 = bytes
limit = max(10, int(p.get("queue_bytes", 64000) / 1500))
args = f"delay {d['delay_ms']}ms"
if d.get("jitter_ms"):
    args += f" {d['jitter_ms']}ms"
args += f" rate {rate}kbit"
if ovh_bytes:
    args += f" {ovh_bytes}"
if loss > 0:
    args += f" loss {loss}%"
args += f" limit {limit}"
print(args)
EOF
}

case ${1:-} in
  apply)
    iface=$2; prof=$3; side=$4; loss=${5:-}
    args=$(netem_args "$prof" "$side" "$loss")
    tc qdisc del dev "$iface" root 2>/dev/null || true
    tc qdisc add dev "$iface" root netem $args
    echo "$iface: netem $args"
    ;;
  show)
    echo "tc qdisc add dev IFACE root netem $(netem_args "$2" "$3" "${4:-}")" ;;
  clear)
    tc qdisc del dev "$2" root 2>/dev/null || true ;;
  *)
    sed -n '2,20p' "$0"; exit 1 ;;
esac
